"""生产环境声明式额度来源的 HTTP 传输层.

负责安全解析凭据、渲染请求头、发起非重定向 HTTPS 请求并有界读取响应体。
本模块不负责额度业务结算；仅向上游拉取观测数据。
"""

# 模块说明：实现 http_transport 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 http_transport 使用标准接口完成其职责
import asyncio

# 装配 AsyncGenerator, Mapping 依赖，使 http_transport 使用标准接口完成其职责
from collections.abc import AsyncGenerator, Mapping

# Explicitly finish response generators on errors as well as normal EOF.
from contextlib import aclosing

# 装配 UTC, datetime 依赖，使 http_transport 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 ipaddress 依赖，使 http_transport 使用标准接口完成其职责
import ipaddress

# 装配 json 依赖，使 http_transport 使用标准接口完成其职责
import json

# 装配 socket 依赖，使 http_transport 使用标准接口完成其职责
import socket

# Multiple approved IPs share one connection-time budget.
from time import monotonic

# 装配 Any, cast 依赖，使 http_transport 使用标准接口完成其职责
from typing import Any, cast

# 装配 urlsplit 依赖，使 http_transport 使用标准接口完成其职责
from urllib.parse import urlsplit

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用共享边界 app.domains.credentials，避免在本模块复制其规则
from app.domains.credentials import (
    CredentialScope,
    CredentialSecretBinding,
    CredentialSecretReference,
    SqlAlchemyCredentialRepository,
)

# 复用共享边界 app.domains.credentials.vault，避免在本模块复制其规则
from app.domains.credentials.vault import CredentialVault

# 装配 QuotaCredentialHandle, QuotaTransportRequest, QuotaTransportResponse, QuotaTransportResponseTooLargeError, Quo…
from .contracts import (
    QuotaCredentialHandle,
    QuotaTransportRequest,
    QuotaTransportResponse,
    QuotaTransportResponseTooLargeError,
    QuotaTransportSecurityError,
    QuotaTransportTimeoutError,
    QuotaTransportUnavailableError,
)


# 准备 _UTC，作为当前流程的中间状态或输出数据。
_UTC = UTC
# 准备 _PLACEHOLDERS，作为当前流程的中间状态或输出数据。
_PLACEHOLDERS = {
    "{{credential.api_key}}",
    "{{account.external_id}}",
}

# 允许写入请求头模板的占位符；其余 {{...}} 一律拒绝，防止凭证泄漏或 CRLF 注入


class _PinnedIPTransport(httpx.AsyncHTTPTransport):
    """Connect only to this request's validated IPs while retaining its HTTPS identity."""

    def __init__(self, addresses: tuple[str, ...]) -> None:
        """Freeze the approved destinations in a transport owned by one quota request."""
        # Keep normal certificate verification and prevent environment proxies from bypassing pinning.
        super().__init__(trust_env=False)
        # 保存 self._addresses 的阶段状态，供 __init__ 后续判断与输出复用
        self._addresses = addresses

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        """Send through an approved IP and retry only failures before HTTP dispatch."""
        # Host and TLS identity remain the original authority even though TCP uses a numeric IP.
        headers = request.headers.copy()
        # 经 request.url.netloc.decode 取得 headers['Host']，供 handle_async_request 后续步骤使用
        headers["Host"] = request.url.netloc.decode("ascii")
        # 经 request.extensions.get(…).get 取得 connect_timeout，供 handle_async_request 后续步骤使用
        connect_timeout = request.extensions.get("timeout", {}).get("connect")
        # 保存 deadline 的阶段状态，供 handle_async_request 后续判断与输出复用
        deadline = monotonic() + connect_timeout if connect_timeout is not None else None
        # 逐轮处理 enumerate、self._addresses，使 handle_async_request 按声明的范围推进
        for index, address in enumerate(self._addresses):
            # Preserve read/write limits and shrink the connect budget across address fallback.
            extensions = {**request.extensions, "sni_hostname": request.url.raw_host.decode("ascii")}
            # 依据 deadline 区分处理路径，保证 handle_async_request 只执行适用分支
            if deadline is not None:
                # 保存 remaining 的阶段状态，供 handle_async_request 后续判断与输出复用
                remaining = deadline - monotonic()
                # 用 remaining 守住此处前置约束，不满足合法路径时立即拒绝继续
                if remaining <= 0:
                    # 终止 handle_async_request 此条失败路径，将异常交给调用方决定后续处理
                    raise httpx.ConnectTimeout("Quota destination connection timed out", request=request)
                # 为 handle_async_request 固定 extensions['timeout'] 的成员与顺序，后续处理以此集合为边界
                extensions["timeout"] = {**request.extensions.get("timeout", {}), "connect": remaining}
            # A literal address prevents the HTTP backend from resolving the original domain again.
            pinned_request = httpx.Request(
                request.method,
                request.url.copy_with(host=address),
                headers=headers,
                stream=request.stream,
                extensions=extensions,
            )
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 将 super(…).handle_async_request、pinned_request、super 交还调用方，作为 handle_async_request 的处理结果
                return await super().handle_async_request(pinned_request)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except (httpx.ConnectError, httpx.ConnectTimeout):
                # Only connect failures are safe to retry; read/write failures may have consumed a POST.
                if index == len(self._addresses) - 1:
                    # 终止 handle_async_request 此条失败路径，将异常交给调用方决定后续处理
                    raise
        # An empty approval set must never fall back to an ordinary hostname connection.
        raise QuotaTransportSecurityError()


class HttpQuotaTransport:
    """只读配额 HTTP 传输层：禁止重定向、限制响应体，并只从 Vault 读取密钥。"""

    # 中文说明：禁止跟随重定向、限制响应体大小；密钥仅经 Vault 读取。

    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        key_provider: Any,
        fingerprinter: Any,
        operation_urls: Mapping[str, str],
        outbound_proxy_url: str | None = None,
    ) -> None:
        """注入数据库会话工厂、密钥提供方、指纹器和固定 operation URL。"""
        # 准备 self._session_factory，作为当前流程的中间状态或输出数据。
        self._session_factory = session_factory
        # 准备 self._key_provider，作为当前流程的中间状态或输出数据。
        self._key_provider = key_provider
        # 准备 self._fingerprinter，作为当前流程的中间状态或输出数据。
        self._fingerprinter = fingerprinter
        # 调用 dict 获取 self._operation_urls，供后续业务分支继续处理。
        self._operation_urls = dict(operation_urls)
        # 调用 normalize_outbound_proxy_url 获取 self.outbound_proxy_url，供后续业务分支继续处理。
        self.outbound_proxy_url = normalize_outbound_proxy_url(outbound_proxy_url)
        # 调用 set 获取 fixed_hosts，供后续业务分支继续处理。
        fixed_hosts: set[str] = set()
        # 预先收集固定 operation URL 的主机；send(fixed=True) 时只允许命中这些主机。
        for value in self._operation_urls.values():
            # 准备 host，作为当前流程的中间状态或输出数据。
            host = urlsplit(value).hostname
            # 无法从配置 URL 解析出 host 时不加入白名单，真正发送时由目的地校验拒绝。
            if host:
                # 调用 add 完成当前阶段的外部交互或状态处理。
                fixed_hosts.add(host.lower().rstrip("."))
        # 准备 self._fixed_hosts，作为当前流程的中间状态或输出数据。
        self._fixed_hosts = fixed_hosts
        # fixed=True 时仅允许这些 host，防止调用方改 URL 绕过

    # 业务意图：发送额度探测请求并返回安全脱敏后的响应.
    async def send(self, request: QuotaTransportRequest) -> QuotaTransportResponse:
        """发送额度探测请求并返回安全脱敏后的响应.

        生命周期：校验目的地 -> 解析密钥 -> 渲染头 -> 流式读体 -> 清零密钥。

        Args:
            request: 传输请求契约。

        Returns:
            含 status/payload/受限 headers 的响应。

        Raises:
            QuotaTransportSecurityError: 目的地/密钥/模板不安全。
            QuotaTransportTimeoutError: 上游超时。
            QuotaTransportUnavailableError: 网络/协议不可用。
            QuotaTransportResponseTooLargeError: 响应体超过上限。
        """
        # 请求契约默认禁止重定向；即使外部对象绕过构造校验，也在传输入口再次拦截。
        if request.follow_redirects:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaTransportSecurityError()
        # 显式 URL 优先；未显式给出时按 operation 查找固定 URL，二者都为空则不能发送。
        url = request.url or self._operation_urls.get(request.operation)
        # 缺少可验证目的地时提前结束，避免把请求发送到隐含或默认地址。
        if not url:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaTransportSecurityError()
        # 先验证 scheme/host/DNS，再读取密钥和创建 HTTP 客户端，缩短敏感数据生命周期。
        addresses = await self._validate_destination(url, request.approved_ips, fixed=request.url is None)
        # 调用 _resolve_secret 获取 secret，供后续业务分支继续处理。
        secret = await self._resolve_secret(request.credential_handle)
        # secret 在整个渲染/发送过程外层受 finally 保护，正常和异常路径都会清零。
        try:
            # 调用 _render_headers 获取 headers，供后续业务分支继续处理。
            headers = _render_headers(
                request.header_templates,
                external_account_id=request.external_account_id,
                secret=secret,
            )
            # 调用 Timeout 获取 timeout，供后续业务分支继续处理。
            timeout = httpx.Timeout(request.timeout_ms / 1000)
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 准备 client_kwargs，作为当前流程的中间状态或输出数据。
                client_kwargs: dict[str, Any] = {
                    "timeout": timeout,
                    "follow_redirects": False,
                    "trust_env": False,
                }
                # 仅在显式配置代理时写入 proxy；直连路径不读取环境代理设置。
                if self.outbound_proxy_url:
                    # 准备 client_kwargs['proxy']，作为当前流程的中间状态或输出数据。
                    client_kwargs["proxy"] = self.outbound_proxy_url
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 直连仅使用本次校验结果；每次查询独享连接池，不跨请求复用旧批准地址。
                    client_kwargs["transport"] = _PinnedIPTransport(addresses)
                # 客户端和流式响应由 async with 管理，离开块时关闭连接和响应资源。
                async with (
                    httpx.AsyncClient(**client_kwargs) as client,
                    client.stream(request.method, url, headers=headers) as response,
                ):
                    # 调用 bytearray 获取 body，供后续业务分支继续处理。
                    body = bytearray()
                    # HTTPX returns an async generator; expose its close contract despite the broader annotation.
                    async with aclosing(cast(AsyncGenerator[bytes, None], response.aiter_bytes())) as chunks:
                        # 逐轮处理 chunks，使 send 按声明的范围推进
                        async for chunk in chunks:
                            # Reject oversized data before copying it into the retained body.
                            if len(body) + len(chunk) > request.max_response_bytes:
                                # 终止 send 此条失败路径，将异常交给调用方决定后续处理
                                raise QuotaTransportResponseTooLargeError()
                            # Only bounded bytes are parsed as the quota response.
                            body.extend(chunk)
                    # 调用 _json_object 获取 payload，供后续业务分支继续处理。
                    payload = _json_object(bytes(body))
                    # 只复制白名单响应头，payload 非对象时由契约保留为 None。
                    return QuotaTransportResponse(
                        status_code=response.status_code,
                        payload=payload,
                        headers={
                            name: value
                            for name, value in response.headers.items()
                            if name.lower() in {"content-type", "retry-after", "x-request-id"}
                        },
                        observed_at=datetime.now(_UTC),
                        body_size_bytes=len(body),
                    )
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except httpx.TimeoutException:
                # httpx 超时统一转换为可重试 timeout，不把第三方异常类型泄露给 source 层。
                raise QuotaTransportTimeoutError() from None
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except (httpx.NetworkError, httpx.ProtocolError):
                # 网络连接或 HTTP 协议失败统一归为 unavailable，并保留可重试语义。
                raise QuotaTransportUnavailableError() from None
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 无论成功、超限、超时还是其他异常，都清零可变密钥缓冲区。
            secret.clear()

    # 业务意图：按 send 使用的同一公网 IP 策略解析 hostname，返回排序后的 IP 元组。
    async def resolve(self, hostname: str) -> tuple[str, ...]:
        """按 send 使用的同一公网 IP 策略解析 hostname，返回排序后的 IP 元组。"""

        # 与 send 时相同的公网 IP 策略，供校验器和连接前检查复用。
        return tuple(sorted(await _lookup_host_ips(hostname)))

    # 业务意图：从 Vault 读取密钥字节；无 handle 时返回空 bytearray.
    async def _resolve_secret(self, handle: QuotaCredentialHandle | None) -> bytearray:
        """从 Vault 读取密钥字节；无 handle 时返回空 bytearray.

        Args:
            handle: 凭据句柄（含 scope/version）；None 表示无需鉴权。

        Returns:
            可变字节缓冲，调用方负责 clear。

        Raises:
            QuotaTransportSecurityError: 用途未知、读失败或版本不匹配。
        """
        # 无凭据句柄代表认证方案为 none，返回空缓冲供模板渲染而不访问 Vault。
        if handle is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return bytearray()
        # 当前传输只允许 provider API Key 用途；其他 purpose 不能被猜测或复用。
        if handle.purpose == "api_key":
            # 调用 CredentialSecretBinding 获取 binding，供后续业务分支继续处理。
            binding = CredentialSecretBinding("provider_api_key", "api_key")
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 未知用途可能把不同域的秘密带入请求，直接转为安全错误并结束读取。
            raise QuotaTransportSecurityError()
        # 调用 _scope 获取 scope，供后续业务分支继续处理。
        scope = _scope(handle.scope_key)
        # 调用 CredentialSecretReference 获取 reference，供后续业务分支继续处理。
        reference = CredentialSecretReference(
            scope=scope,
            credential_id=handle.credential_id,
            binding=binding,
        )
        # 会话只覆盖本次 Vault 读取；退出 async with 后数据库资源立即关闭。
        async with self._session_factory() as session:
            # 调用 CredentialVault 获取 vault，供后续业务分支继续处理。
            vault = CredentialVault(
                SqlAlchemyCredentialRepository(session),
                self._key_provider,
                self._fingerprinter,
            )
            # Vault 读取、版本校验和明文揭示统一纳入异常转换，避免向 transport 暴露凭证细节。
            try:
                # 调用 read_secret 获取 read，供后续业务分支继续处理。
                read = await vault.read_secret(reference, expected_version=handle.version)
                # expected_version 保证密钥轮换后旧句柄不可用，防止旧句柄重放。
                try:
                    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                    return bytearray(read.secret.reveal_bytes())
                # 处理前置分支未命中后的兜底路径，并完成必要收尾。
                finally:
                    # 即使 reveal_bytes 或 bytearray 构造失败，也要关闭 Vault 返回的敏感对象。
                    read.close()
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except Exception:
                # 读取失败、版本冲突或 Vault 其他异常统一隐藏为安全错误。
                raise QuotaTransportSecurityError() from None

    # 业务意图：校验 HTTPS 目的地与 DNS 解析结果是否在允许范围内.
    async def _validate_destination(
        self,
        url: str,
        approved_ips: tuple[str, ...],
        *,
        fixed: bool,
    ) -> tuple[str, ...]:
        """校验 HTTPS 目的地与 DNS 解析结果是否在允许范围内.

        Args:
            url: 完整 URL。
            approved_ips: 校验阶段预解析的公网 IP 集合；空则只校验公网可达。
            fixed: True 时 host 必须落在 operation_urls 固定白名单。

        Returns:
            本次直连允许使用的公网 IP；代理模式返回空元组，由显式代理解析目的地。

        Raises:
            QuotaTransportSecurityError: scheme/host/凭证内嵌/非公网 IP 等不安全因素。
        """
        # 调用 urlsplit 获取 parsed，供后续业务分支继续处理。
        parsed = urlsplit(url)
        # 只接受 HTTPS、带 host 且不含认证信息或 fragment 的 URL，避免凭证随 URL 泄露。
        if (
            parsed.scheme.lower() != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.fragment
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaTransportSecurityError()
        # 调用 rstrip 获取 host，供后续业务分支继续处理。
        host = parsed.hostname.lower().rstrip(".")
        # fixed 来源必须命中初始化时从 operation URL 收集的主机白名单。
        if fixed and host not in self._fixed_hosts:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaTransportSecurityError()
        # 使用代理时由代理负责解析远端；此处仍拒绝字面私网 host，并在检查后提前返回。
        if self.outbound_proxy_url:
            # 调用 _reject_literal_private_host 完成当前阶段的外部交互或状态处理。
            _reject_literal_private_host(host)
            # 代理负责远端解析，空结果只允许与上面的显式 proxy 分支配合使用。
            return ()
        # 直连时解析所有地址并要求公网；approved_ips 非空时还必须是预批准集合的子集。
        resolved = await _resolve_public_ips(host)
        # DNS 结果超出预解析批准集合说明目的地可能发生 rebinding，拒绝发送。
        if approved_ips and not resolved.issubset(set(approved_ips)):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaTransportSecurityError()
        # 把实际通过校验的地址传给连接层，避免 DNS 校验后再次按域名建连。
        return tuple(sorted(resolved))


# 业务意图：将 scope_key 映射为 CredentialScope.
def _scope(scope_key: str) -> CredentialScope:
    """将 scope_key 映射为 CredentialScope.

    Args:
        scope_key: ``system`` 或 ``enterprise:<正整数>``。

    Returns:
        对应的 CredentialScope。

    Raises:
        QuotaTransportSecurityError: 格式非法。
    """
    # system 是唯一不带数值的合法 scope_key，直接映射到系统凭证作用域。
    if scope_key == "system":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return CredentialScope.system()
    # 调用 partition 获取 (prefix, separator, value)，供后续业务分支继续处理。
    prefix, separator, value = scope_key.partition(":")
    # 企业 scope 必须严格是 enterprise:<positive integer>，否则拒绝跨 scope 读取。
    if prefix != "enterprise" or separator != ":" or not value.isdigit() or int(value) <= 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise QuotaTransportSecurityError()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return CredentialScope.enterprise(int(value))


# 业务意图：清理 HTTP/HTTPS 出站代理 URL；未设置或空白值返回 None。
def normalize_outbound_proxy_url(value: str | None) -> str | None:
    """清理 HTTP/HTTPS 出站代理 URL；未设置或空白值返回 None。"""
    # None 表示没有代理配置，保持直连行为。
    if value is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 调用 strip 获取 text，供后续业务分支继续处理。
    text = str(value).strip()
    # 空白配置等同于未设置，不创建无效代理客户端参数。
    if not text:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 调用 urlsplit 获取 parsed，供后续业务分支继续处理。
    parsed = urlsplit(text)
    # 代理必须是 HTTP(S) 且不带 host 缺失或 fragment，避免把任意 URL 交给客户端。
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname or parsed.fragment:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("quota_source_outbound_proxy_invalid")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return text


# 业务意图：拒绝 localhost 和字面形式的非公网目的地 IP。
def _reject_literal_private_host(hostname: str) -> None:
    """拒绝 localhost 和字面形式的非公网目的地 IP。"""
    # localhost 名称即使不能解析为 IP，也明确属于不允许的本地目标。
    if hostname in {"localhost", "localhost.localdomain"}:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise QuotaTransportSecurityError()
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 ip_address 获取 address，供后续业务分支继续处理。
        address = ipaddress.ip_address(hostname)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError:
        # 非字面 IP 时由后续代理/解析策略处理，此函数只负责字面地址检查。
        return
    # 私网、组播或未指定地址不代表可安全访问的公网目的地。
    if not address.is_global or address.is_multicast or address.is_unspecified:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise QuotaTransportSecurityError()


# 业务意图：解析 hostname 或字面 IP，但不在本函数内应用公网地址策略。
async def _lookup_host_ips(hostname: str) -> set[str]:
    """解析 hostname 或字面 IP，但不在本函数内应用公网地址策略。"""
    # 字面 IP 无需 DNS；解析成功后以规范字符串集合返回。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {str(ipaddress.ip_address(hostname))}
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError:
        # 非字面地址进入异步 DNS 查询，网络失败转换为 transport unavailable。
        try:
            # 调用 get_running_loop 获取 loop，供后续业务分支继续处理。
            loop = asyncio.get_running_loop()
            # 调用 getaddrinfo 获取 infos，供后续业务分支继续处理。
            infos = await loop.getaddrinfo(
                hostname,
                None,
                family=socket.AF_UNSPEC,
                type=socket.SOCK_STREAM,
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except OSError:
            # DNS/系统 socket 错误表示暂时不可用，由上层决定重试。
            raise QuotaTransportUnavailableError() from None
        # getaddrinfo 可能返回多个地址，提取地址槽并去重。
        return {str(ipaddress.ip_address(item[4][0])) for item in infos}


# 业务意图：解析主机名为公网 IP 集合；私网/环回等一律拒绝.
async def _resolve_public_ips(hostname: str) -> set[str]:
    """解析主机名为公网 IP 集合；私网/环回等一律拒绝.

    Args:
        hostname: 主机名或字面 IP。

    Returns:
        IP 字符串集合。

    Raises:
        QuotaTransportUnavailableError: DNS 失败。
        QuotaTransportSecurityError: 解析为空或含非公网地址。
    """
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {ipaddress.ip_address(item) for item in await _lookup_host_ips(hostname)}
    # 空解析结果或任一私网/环回/链路本地/组播/保留/未指定地址都使直连不安全。
    if not values or any(
        value.is_private
        or value.is_loopback
        or value.is_link_local
        or value.is_multicast
        or value.is_reserved
        or value.is_unspecified
        for value in values
    ):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise QuotaTransportSecurityError()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {str(value) for value in values}


# 业务意图：用 API Key 占位符渲染只读查询请求头.
def _render_headers(
    templates: Mapping[str, str],
    *,
    external_account_id: str,
    secret: bytearray,
) -> dict[str, str]:
    """用 API Key 占位符渲染只读查询请求头.

    残留未替换占位符或含 CRLF 则拒绝。

    Args:
        templates: 头名 -> 含占位符的模板。
        external_account_id: 外部账号 ID。
        secret: 密钥字节。

    Returns:
        已渲染的请求头（默认含 Accept: application/json）。

    Raises:
        QuotaTransportSecurityError: 模板非法或密钥无法解码。
    """
    # 明文密钥必须能按 UTF-8 解码；无法解码时不把原始字节带入 Header。
    try:
        # 调用 decode 获取 api_key，供后续业务分支继续处理。
        api_key = bytes(secret).decode("utf-8")
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except UnicodeDecodeError:
        # 非 UTF-8 密钥无法形成合法 Header，转换为安全错误并结束渲染。
        raise QuotaTransportSecurityError() from None
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "{{credential.api_key}}": api_key,
        "{{account.external_id}}": external_account_id,
    }
    # 准备 headers，作为当前流程的中间状态或输出数据。
    headers: dict[str, str] = {"Accept": "application/json"}
    # 逐个渲染调用方配置的 Header；每个占位符只能替换为当前请求的安全值。
    for name, template in templates.items():
        # Header 名和值必须是字符串，拒绝任意对象的隐式序列化。
        if not isinstance(name, str) or not isinstance(template, str):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaTransportSecurityError()
        # 准备 value，作为当前流程的中间状态或输出数据。
        value = template
        # 只替换白名单占位符；未登记的花括号在后续检查中被拒绝。
        for placeholder in _PLACEHOLDERS:
            # 调用 replace 获取 value，供后续业务分支继续处理。
            value = value.replace(placeholder, values[placeholder])
        # 残留模板、换行或回车都可能造成注入或把凭证发送到错误的 Header，统一拒绝。
        if "{{" in value or "}}" in value or any(character in value for character in "\r\n"):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaTransportSecurityError()
        # 调用 get 获取 canonical_name，供后续业务分支继续处理。
        canonical_name = {
            "accept": "Accept",
            "content-type": "Content-Type",
        }.get(name.lower(), name)
        # 准备 headers[canonical_name]，作为当前流程的中间状态或输出数据。
        headers[canonical_name] = value
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return headers


# 业务意图：将响应体解析为 JSON 对象；非对象或非法 JSON 返回 None。
def _json_object(body: bytes) -> dict[str, Any] | None:
    """将响应体解析为 JSON 对象；非对象或非法 JSON 返回 None。

    Args:
        body: 原始响应体。

    Returns:
        dict 或 None（空体/非 dict/解析失败）。
    """
    # 空响应没有 JSON 对象，按 None 返回而不调用解析器。
    if not body:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 只把可解码且语法合法的 JSON 交给对象类型检查，解析失败按无 payload 处理。
    try:
        # 调用 loads 获取 payload，供后续业务分支继续处理。
        payload = json.loads(body)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (UnicodeDecodeError, json.JSONDecodeError):
        # 非 UTF-8 或非 JSON 响应仍可由 status_code 处理，不向 transport 抛出解析异常。
        return None
    # 顶层必须是 dict；数组/标量不符合 QuotaTransportResponse 的 payload 契约。
    return payload if isinstance(payload, dict) else None


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["HttpQuotaTransport", "normalize_outbound_proxy_url"]
