"""Controlled local-inference adapters and SSRF-resistant HTTP transport.

受控本地推理适配器与抗 SSRF 的 HTTP 传输层。

与上游公网代理不同：本地推理面向企业内网 Ollama/vLLM/LocalAI 等节点，
必须在 DNS 解析后校验 IP、端口、scheme 与 host 模式，禁止打到云元数据地址，
并限制响应体大小与超时，防止配置错误演变为内网扫描通道。
"""

# 模块说明：实现 local_inference_runtime 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 local_inference_runtime 使用标准接口完成其职责
import asyncio

# 装配 Awaitable, Callable, Mapping, Sequence 依赖，使 local_inference_runtime 使用标准接口完成其职责
from collections.abc import Awaitable, Callable, Mapping, Sequence

# 装配 suppress 依赖，使 local_inference_runtime 使用标准接口完成其职责
from contextlib import suppress

# 装配 dataclass 依赖，使 local_inference_runtime 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 UTC, datetime 依赖，使 local_inference_runtime 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 fnmatch 依赖，使 local_inference_runtime 使用标准接口完成其职责
from fnmatch import fnmatch

# 装配 ipaddress 依赖，使 local_inference_runtime 使用标准接口完成其职责
import ipaddress

# 装配 json 依赖，使 local_inference_runtime 使用标准接口完成其职责
import json

# 装配 socket 依赖，使 local_inference_runtime 使用标准接口完成其职责
import socket

# 装配 ssl 依赖，使 local_inference_runtime 使用标准接口完成其职责
import ssl

# 装配 monotonic 依赖，使 local_inference_runtime 使用标准接口完成其职责
from time import monotonic

# 装配 Any 依赖，使 local_inference_runtime 使用标准接口完成其职责
from typing import Any

# 装配 urlsplit, urlunsplit 依赖，使 local_inference_runtime 使用标准接口完成其职责
from urllib.parse import urlsplit, urlunsplit

# 复用共享边界 app.utils.inference_parameters，避免在本模块复制其规则
from app.utils.inference_parameters import validate_inference_parameters, validate_inference_timeout


# 调用 frozenset 获取 LOCAL_PROVIDER_TYPES，供后续业务分支继续处理。
LOCAL_PROVIDER_TYPES = frozenset({"ollama", "vllm_openai", "localai_openai", "openai_compatible_local"})
# 调用 frozenset 获取 _SENSITIVE_CONFIG_TOKENS，供后续业务分支继续处理。
_SENSITIVE_CONFIG_TOKENS = frozenset(
    {"api_key", "apikey", "authorization", "bearer", "token", "secret", "credential", "password"}
)
# 云厂商实例元数据地址：无论策略如何都必须拒绝，防止 SSRF 凭据窃取
_METADATA_ADDRESSES = frozenset({ipaddress.ip_address("169.254.169.254"), ipaddress.ip_address("fd00:ec2::254")})


# 业务意图：本地推理领域错误，携带稳定 code 与可安全展示的消息。
class LocalInferenceError(RuntimeError):
    """本地推理领域错误，携带稳定 code 与可安全展示的消息。"""

    # 业务意图：初始化本地推理错误。
    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 400,
        retryable: bool = False,
    ) -> None:
        """初始化本地推理错误。

        Args:
            code: 稳定错误码。
            message: 可对前端展示的安全消息。
            status_code: HTTP 映射状态码。
            retryable: 是否建议重试。
        """
        # 准备 self.code，作为当前流程的中间状态或输出数据。
        self.code = code
        # 准备 self.safe_message，作为当前流程的中间状态或输出数据。
        self.safe_message = message
        # 准备 self.status_code，作为当前流程的中间状态或输出数据。
        self.status_code = status_code
        # 准备 self.retryable，作为当前流程的中间状态或输出数据。
        self.retryable = retryable
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(message)


# 业务意图：网络策略的不可变快照，供请求期校验使用。
@dataclass(frozen=True)
class NetworkPolicySnapshot:
    """网络策略的不可变快照，供请求期校验使用。"""

    # 准备 allowed_cidrs，作为当前流程的中间状态或输出数据。
    allowed_cidrs: tuple[str, ...]
    # 准备 allowed_host_patterns，作为当前流程的中间状态或输出数据。
    allowed_host_patterns: tuple[str, ...]
    # 准备 allowed_dns_suffixes，作为当前流程的中间状态或输出数据。
    allowed_dns_suffixes: tuple[str, ...]
    # 准备 allowed_ports，作为当前流程的中间状态或输出数据。
    allowed_ports: tuple[int, ...]
    # 准备 allowed_schemes，作为当前流程的中间状态或输出数据。
    allowed_schemes: tuple[str, ...]
    # 准备 allow_loopback，作为当前流程的中间状态或输出数据。
    allow_loopback: bool = False

    # 业务意图：从 ORM/配置对象构造策略快照。
    @classmethod
    def from_model(cls, value: Any) -> NetworkPolicySnapshot:
        """从 ORM/配置对象构造策略快照。

        Args:
            value: 含 allowed_* 字段的对象。

        Returns:
            NetworkPolicySnapshot。
        """
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return cls(
            allowed_cidrs=tuple(value.allowed_cidrs or ()),
            allowed_host_patterns=tuple(value.allowed_host_patterns or ()),
            allowed_dns_suffixes=tuple(value.allowed_dns_suffixes or ()),
            allowed_ports=tuple(int(port) for port in (value.allowed_ports or ())),
            allowed_schemes=tuple(str(item).lower() for item in (value.allowed_schemes or ())),
            allow_loopback=bool(value.allow_loopback),
        )


# 业务意图：受控 HTTP 调用的响应快照。
@dataclass(frozen=True)
class ControlledHttpResponse:
    """受控 HTTP 调用的响应快照。"""

    # 准备 status_code，作为当前流程的中间状态或输出数据。
    status_code: int
    # 准备 headers，作为当前流程的中间状态或输出数据。
    headers: Mapping[str, str]
    # 准备 body，作为当前流程的中间状态或输出数据。
    body: bytes
    # 准备 latency_ms，作为当前流程的中间状态或输出数据。
    latency_ms: int
    # 准备 remote_ip，作为当前流程的中间状态或输出数据。
    remote_ip: str

    # 业务意图：将响应体解析为 JSON。
    def json(self) -> Any:
        """将响应体解析为 JSON。

        Returns:
            解析后的对象。

        Raises:
            LocalInferenceError: 非 UTF-8 或 JSON 非法。
        """
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 先按 UTF-8 解码，再解析 JSON；任一阶段失败都说明上游协议不匹配。
            return json.loads(self.body.decode("utf-8"))
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (UnicodeDecodeError, ValueError):
            # 不把底层解码/解析细节暴露给调用方，统一返回安全的协议错误。
            raise LocalInferenceError(
                "LOCAL_PROTOCOL_MISMATCH",
                "目标返回了无法解析的 JSON",
                status_code=502,
            ) from None


# 准备 Resolver，作为当前流程的中间状态或输出数据。
Resolver = Callable[[str, int], Awaitable[Sequence[str]]]


# 业务意图：异步解析主机名为 IP 列表。
async def _resolve(hostname: str, port: int) -> tuple[str, ...]:
    """异步解析主机名为 IP 列表。

    Args:
        hostname: 主机名。
        port: 端口（影响 getaddrinfo）。

    Returns:
        IP 字符串元组。

    Raises:
        LocalInferenceError: DNS 失败。
    """
    # 调用 get_running_loop 获取 loop，供后续业务分支继续处理。
    loop = asyncio.get_running_loop()
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 通过事件循环的 getaddrinfo 获取 IPv4/IPv6 流式连接地址。
        rows = await loop.getaddrinfo(
            hostname,
            port,
            family=socket.AF_UNSPEC,
            type=socket.SOCK_STREAM,
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except socket.gaierror:
        # DNS 解析失败时目标无法完成策略校验，按 endpoint 不允许结束。
        raise LocalInferenceError(
            "LOCAL_ENDPOINT_NOT_ALLOWED",
            "目标主机无法解析",
            status_code=422,
        ) from None
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return tuple(sorted({str(ipaddress.ip_address(row[4][0])) for row in rows}))


# 业务意图：规范化本地推理 endpoint URL。
def normalize_endpoint(provider_type: str, value: str) -> str:
    """规范化本地推理 endpoint URL。

    补全缺省端口、去除危险 userinfo，并校验 scheme。

    Args:
        provider_type: 本地供应商类型。
        value: 原始 endpoint。

    Returns:
        规范化 URL 字符串。
    """
    # 先限制供应商类型，避免未登记适配器借用本地 HTTP 通道。
    if provider_type not in LOCAL_PROVIDER_TYPES:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise LocalInferenceError("LOCAL_PROTOCOL_MISMATCH", "不支持的本地推理协议")
    # 调用 urlsplit 获取 parsed，供后续业务分支继续处理。
    parsed = urlsplit(str(value).strip())
    # URL 必须是 HTTP(S)、带主机且不含 userinfo/query/fragment，防止携带秘密或绕过路径校验。
    if (
        parsed.scheme.lower() not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise LocalInferenceError(
            "LOCAL_ENDPOINT_NOT_ALLOWED",
            "Endpoint 必须是不含凭据和查询参数的 HTTP(S) 地址",
        )
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 端口属性解析会主动拒绝非数字或超范围端口。
        port = parsed.port
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError:
        # 非法端口直接转为稳定 endpoint 错误。
        raise LocalInferenceError("LOCAL_ENDPOINT_NOT_ALLOWED", "Endpoint 端口无效") from None
    # 调用 rstrip 获取 host，供后续业务分支继续处理。
    host = parsed.hostname.lower().rstrip(".")
    # 准备 netloc，作为当前流程的中间状态或输出数据。
    netloc = f"[{host}]" if ":" in host else host
    # 只有显式端口才写入 netloc，默认端口保持 URL 简洁。
    if port is not None:
        # 准备 netloc，作为当前流程的中间状态或输出数据。
        netloc = f"{netloc}:{port}"
    # 准备 path，作为当前流程的中间状态或输出数据。
    path = "/" + "/".join(part for part in parsed.path.split("/") if part)
    # 根路径不保留多余斜杠，后续按 provider 规则补齐 API 前缀。
    if path == "/":
        # 准备 path，作为当前流程的中间状态或输出数据。
        path = ""
    # 根据 provider_type != 'ollama' and (not path.endswith('/v1')) 选择对应业务分支。
    if provider_type != "ollama" and not path.endswith("/v1"):
        # OpenAI 兼容节点统一挂在 /v1 下，已有前缀不重复添加。
        path = f"{path}/v1" if path else "/v1"
    # 根据 provider_type == 'ollama' and path.endswith('/v1') 选择对应业务分支。
    if provider_type == "ollama" and path.endswith("/v1"):
        # Ollama 原生路径不使用 OpenAI 的 /v1 前缀，规范化时移除它。
        path = path[:-3]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return urlunsplit((parsed.scheme.lower(), netloc, path.rstrip("/"), "", ""))


# 业务意图：校验适配器配置，拒绝敏感密钥混入 config。
def validate_adapter_config(value: Any) -> dict[str, Any]:
    """校验适配器配置，拒绝敏感密钥混入 config。

    Args:
        value: 待校验的适配器配置；允许为 None 或字典。

    Raises:
        LocalInferenceError: 类型不支持或配置含敏感 token。
    """
    # 缺省配置表示使用适配器内置路径，直接返回空映射。
    if value is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {}
    # 非字典无法按字段名检查，拒绝而不是尝试强制转换。
    if not isinstance(value, dict):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise LocalInferenceError("LOCAL_PROTOCOL_MISMATCH", "适配器配置必须是对象")

    # 业务意图：处理 方法 visit 对应的领域操作、校验或转换。
    def visit(item: Any, path: str) -> None:
        # 递归检查嵌套对象和列表中的键名，防止秘密通过深层配置逃逸。
        """处理 方法 visit 对应的领域操作、校验或转换。"""
        # 根据 isinstance(item, dict) 选择对应业务分支。
        if isinstance(item, dict):
            # 每个对象键都归一化后与敏感 token 比较，再继续遍历其值。
            for key, nested in item.items():
                # 调用 replace 获取 normalized，供后续业务分支继续处理。
                normalized = str(key).casefold().replace("-", "_")
                # 命中敏感关键词时必须改用凭据服务，立即终止整个配置校验。
                if any(token in normalized for token in _SENSITIVE_CONFIG_TOKENS):
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise LocalInferenceError(
                        "LOCAL_AUTH_FAILED",
                        f"敏感配置 {path + str(key)} 必须使用凭据服务",
                    )
                # 调用 visit 完成当前阶段的外部交互或状态处理。
                visit(nested, f"{path}{key}.")
        # 根据 isinstance(item, list) 选择对应业务分支。
        elif isinstance(item, list):
            # 列表项没有键名，按索引递归检查每个嵌套值。
            for index, nested in enumerate(item):
                # 调用 visit 完成当前阶段的外部交互或状态处理。
                visit(nested, f"{path}{index}.")

    # 调用 visit 完成当前阶段的外部交互或状态处理。
    visit(value, "")
    # 准备 allowed，作为当前流程的中间状态或输出数据。
    allowed = {"health_path", "models_path", "inference_path"}
    # 准备 unknown，作为当前流程的中间状态或输出数据。
    unknown = set(value) - allowed
    # 顶层只能配置三个相对路径，其他字段可能携带未审计的连接行为。
    if unknown:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise LocalInferenceError(
            "LOCAL_PROTOCOL_MISMATCH",
            f"适配器配置包含未授权字段: {', '.join(sorted(unknown))}",
        )
    # 每个受控路径必须以单斜杠开头且不能以 // 开头，避免形成绝对外部 URL。
    for key, item in value.items():
        # 根据 not isinstance(item, str) or not item.startswith('/') or item.startswith('//') 选择对应业务分支。
        if not isinstance(item, str) or not item.startswith("/") or item.startswith("//"):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_PROTOCOL_MISMATCH", f"{key} 必须是受控绝对路径")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return dict(value)


# 业务意图：按 scheme 返回默认端口。
def _default_port(scheme: str) -> int:
    """按 scheme 返回默认端口。"""
    # HTTPS 默认 443，其余受支持的 HTTP scheme 默认 80。
    return 443 if scheme == "https" else 80


# 业务意图：检查 host 是否匹配允许的模式或 DNS 后缀。
def _host_allowed(hostname: str, policy: NetworkPolicySnapshot) -> bool:
    """检查 host 是否匹配允许的模式或 DNS 后缀。"""
    # 通配符 host pattern 命中即可放行主机名，不再检查后缀列表。
    if any(fnmatch(hostname, pattern.lower().rstrip(".")) for pattern in policy.allowed_host_patterns):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return True
    # 否则要求主机等于后缀本身，或以点分标签结束，避免 example.com.evil 误匹配。
    return any(
        hostname == suffix.lower().lstrip(".").rstrip(".")
        or hostname.endswith(f".{suffix.lower().lstrip('.').rstrip('.')}")
        for suffix in policy.allowed_dns_suffixes
    )


# 业务意图：检查解析后的 IP 是否落在允许 CIDR，并拦截元数据地址。
def _address_allowed(
    address: ipaddress.IPv4Address | ipaddress.IPv6Address,
    policy: NetworkPolicySnapshot,
) -> bool:
    """检查解析后的 IP 是否落在允许 CIDR，并拦截元数据地址。"""
    # 元数据、链路本地、未指定和组播地址始终拒绝，不受 CIDR 配置影响。
    if address in _METADATA_ADDRESSES or address.is_link_local or address.is_unspecified or address.is_multicast:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False
    # loopback 只有策略显式允许时才可访问，默认阻止本机服务探测。
    if address.is_loopback and not policy.allow_loopback:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False
    # 调用 tuple 获取 networks，供后续业务分支继续处理。
    networks = tuple(ipaddress.ip_network(value, strict=False) for value in policy.allowed_cidrs)
    # 地址必须命中任一允许 CIDR，空 CIDR 集合自然不会放行。
    return any(address in network for network in networks)


# 业务意图：对 URL 做完整 SSRF 护栏校验（scheme/port/host/IP）。
def _validate_target(
    url: str,
    policy: NetworkPolicySnapshot,
    resolved: Sequence[str],
) -> tuple[str, int]:
    """对 URL 做完整 SSRF 护栏校验（scheme/port/host/IP）。

    Args:
        url: 目标 URL。
        policy: 网络策略快照。
        resolved: 已完成 DNS 解析的 IP 字符串序列。

    Returns:
        规范化后的主机名和端口。
    """
    # 调用 urlsplit 获取 parsed，供后续业务分支继续处理。
    parsed = urlsplit(url)
    # 调用 lower 获取 scheme，供后续业务分支继续处理。
    scheme = parsed.scheme.lower()
    # 调用 rstrip 获取 hostname，供后续业务分支继续处理。
    hostname = (parsed.hostname or "").lower().rstrip(".")
    # 准备 port，作为当前流程的中间状态或输出数据。
    port = parsed.port or _default_port(scheme)
    # scheme 和端口必须同时在策略白名单内，否则不进入 DNS/IP 校验。
    if scheme not in policy.allowed_schemes or port not in policy.allowed_ports:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise LocalInferenceError(
            "LOCAL_ENDPOINT_NOT_ALLOWED",
            "Endpoint 协议或端口未获网络策略授权",
            status_code=403,
        )
    # 根据 not _host_allowed(hostname, policy) 选择对应业务分支。
    if not _host_allowed(hostname, policy):
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 未命中 host 规则时，仅允许字面 IP 继续由地址策略决定；普通域名直接拒绝。
            ipaddress.ip_address(hostname)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except ValueError:
            # 域名既不匹配模式/后缀，也无法作为字面 IP，结束为未授权主机。
            raise LocalInferenceError(
                "LOCAL_ENDPOINT_NOT_ALLOWED",
                "Endpoint 主机未获网络策略授权",
                status_code=403,
            ) from None
    # 解析结果为空表示没有可连接地址，不能继续建立连接。
    if not resolved:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise LocalInferenceError(
            "LOCAL_ENDPOINT_NOT_ALLOWED",
            "Endpoint 没有可用地址",
            status_code=422,
        )
    # 逐个检查 resolver 返回的地址；任一地址不在策略内就拒绝整个 endpoint。
    for raw in resolved:
        # 调用 ip_address 获取 address，供后续业务分支继续处理。
        address = ipaddress.ip_address(raw)
        # 未授权地址按元数据/普通 endpoint 分为两类稳定错误码。
        if not _address_allowed(address, policy):
            # 准备 code，作为当前流程的中间状态或输出数据。
            code = (
                "LOCAL_ENDPOINT_METADATA_BLOCKED"
                if address in _METADATA_ADDRESSES or address.is_link_local
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else "LOCAL_ENDPOINT_NOT_ALLOWED"
            )
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError(code, "Endpoint 解析到未授权地址", status_code=403)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return hostname, port


# 业务意图：仅连接到已通过策略校验 IP 的 HTTP/1.1 客户端。
class ControlledHttpClient:
    """仅连接到已通过策略校验 IP 的 HTTP/1.1 客户端。"""

    # 业务意图：注入网络策略与可选自定义 resolver。
    def __init__(self, resolver: Resolver | None = None) -> None:
        """注入网络策略与可选自定义 resolver。"""
        # 准备 self._resolver，作为当前流程的中间状态或输出数据。
        self._resolver = resolver or _resolve

    # 业务意图：按调用方的总超时预算执行 DNS、连接和完整响应读取，超时统一归类。
    async def request(
        self,
        *,
        method: str,
        url: str,
        policy: NetworkPolicySnapshot,
        headers: Mapping[str, str] | None = None,
        json_body: Mapping[str, Any] | None = None,
        timeout_ms: int = 5000,
        max_response_bytes: int = 512 * 1024,
    ) -> ControlledHttpResponse:
        """按调用方的总超时预算执行 DNS、连接和完整响应读取，超时统一归类。"""
        # 调用 validate_inference_timeout 完成当前阶段的外部交互或状态处理。
        validate_inference_timeout(timeout_ms)
        # 准备 timeout，作为当前流程的中间状态或输出数据。
        timeout = timeout_ms / 1000
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return await asyncio.wait_for(
                self._request(
                    method=method,
                    url=url,
                    policy=policy,
                    headers=headers,
                    json_body=json_body,
                    timeout_ms=timeout_ms,
                    max_response_bytes=max_response_bytes,
                    deadline=monotonic() + timeout,
                ),
                timeout=timeout,
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except TimeoutError:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError(
                "LOCAL_ENDPOINT_TIMEOUT", "本地推理请求超时", status_code=504, retryable=True
            ) from None

    # 业务意图：在策略护栏下发起 HTTP 请求。
    async def _request(
        self,
        *,
        method: str,
        url: str,
        policy: NetworkPolicySnapshot,
        headers: Mapping[str, str] | None,
        json_body: Mapping[str, Any] | None,
        timeout_ms: int,
        max_response_bytes: int,
        deadline: float,
    ) -> ControlledHttpResponse:
        """在策略护栏下发起 HTTP 请求。

        先校验目标，再连接；限制超时与最大响应字节。

        Args:
            method: HTTP 方法。
            url: 目标 URL。
            headers: 请求头。
            json_body: 可选 JSON 体。
            timeout_ms: 超时毫秒数，内部限制在安全范围。
            max_response_bytes: 最大响应体字节数。

        Returns:
            ControlledHttpResponse。
        """
        # 调用 urlsplit 获取 parsed，供后续业务分支继续处理。
        parsed = urlsplit(url)
        # 准备 hostname，作为当前流程的中间状态或输出数据。
        hostname = parsed.hostname or ""
        # 准备 port，作为当前流程的中间状态或输出数据。
        port = parsed.port or _default_port(parsed.scheme.lower())
        # 第一次解析用于策略校验并确定本次连接的候选地址。
        first = tuple(sorted(set(await self._resolver(hostname, port))))
        # 调用 _validate_target 完成当前阶段的外部交互或状态处理。
        _validate_target(url, policy, first)
        # 连接前再次解析；两次集合不同说明存在 DNS rebinding，必须终止请求。
        second = tuple(sorted(set(await self._resolver(hostname, port))))
        # 根据 first != second 选择对应业务分支。
        if first != second:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError(
                "LOCAL_ENDPOINT_DNS_CHANGED",
                "Endpoint DNS 在连接前发生变化",
                status_code=409,
            )
        # 准备 remote_ip，作为当前流程的中间状态或输出数据。
        remote_ip = second[0]
        # 准备 timeout，作为当前流程的中间状态或输出数据。
        timeout = timeout_ms / 1000
        # 准备 ssl_context，作为当前流程的中间状态或输出数据。
        ssl_context = ssl.create_default_context() if parsed.scheme.lower() == "https" else None
        # 调用 monotonic 获取 started，供后续业务分支继续处理。
        started = monotonic()
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 建立到已校验 remote_ip 的连接，TLS 时仍使用原 hostname 做证书校验。
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(
                    remote_ip,
                    port,
                    ssl=ssl_context,
                    server_hostname=hostname if ssl_context else None,
                    limit=64 * 1024,
                ),
                timeout=timeout,
            )
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 请求体仅在调用方提供 JSON 时编码，否则发送空 body。
                body = (
                    b""
                    if json_body is None
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else json.dumps(
                        json_body,
                        ensure_ascii=False,
                        separators=(",", ":"),
                    ).encode("utf-8")
                )
                # 准备 request_headers，作为当前流程的中间状态或输出数据。
                request_headers = {
                    "Host": hostname if port == _default_port(parsed.scheme.lower()) else f"{hostname}:{port}",
                    "Accept": "application/json",
                    "Accept-Encoding": "identity",
                    "Connection": "close",
                    **dict(headers or {}),
                }
                # 准备 forbidden，作为当前流程的中间状态或输出数据。
                forbidden = {
                    "host",
                    "forwarded",
                    "x-forwarded-for",
                    "proxy-authorization",
                    "proxy-authenticate",
                }
                # 禁止调用方覆盖 Host/代理控制头，避免伪造路由或转发身份。
                if any(name.casefold() in forbidden for name in (headers or {})):
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise LocalInferenceError(
                        "LOCAL_ENDPOINT_NOT_ALLOWED",
                        "请求头包含禁止覆盖的字段",
                    )
                # 有 body 才添加 JSON 类型和长度头，保持无 body 请求的协议形态。
                if body:
                    # 准备 request_headers['Content-Type']，作为当前流程的中间状态或输出数据。
                    request_headers["Content-Type"] = "application/json"
                    # 调用 str 获取 request_headers['Content-Length']，供后续业务分支继续处理。
                    request_headers["Content-Length"] = str(len(body))
                # 准备 path，作为当前流程的中间状态或输出数据。
                path = parsed.path or "/"
                # 准备 request，作为当前流程的中间状态或输出数据。
                request = [f"{method.upper()} {path} HTTP/1.1\r\n"]
                # 调用 extend 完成当前阶段的外部交互或状态处理。
                request.extend(f"{name}: {value}\r\n" for name, value in request_headers.items())
                # 调用 write 完成当前阶段的外部交互或状态处理。
                writer.write("".join(request).encode("ascii") + b"\r\n" + body)
                # 调用 wait_for 完成当前阶段的外部交互或状态处理。
                await asyncio.wait_for(writer.drain(), timeout=timeout)
                # 调用 wait_for 获取 status_line，供后续业务分支继续处理。
                status_line = await asyncio.wait_for(reader.readline(), timeout=timeout)
                # 调用 split 获取 parts，供后续业务分支继续处理。
                parts = status_line.decode("iso-8859-1").strip().split(" ", 2)
                # 状态行至少要有数字状态码，否则无法安全解析后续响应。
                if len(parts) < 2 or not parts[1].isdigit():
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise LocalInferenceError(
                        "LOCAL_PROTOCOL_MISMATCH",
                        "目标未返回有效 HTTP 响应",
                        status_code=502,
                    )
                # 准备 response_headers，作为当前流程的中间状态或输出数据。
                response_headers: dict[str, str] = {}
                # 准备 header_bytes，作为当前流程的中间状态或输出数据。
                header_bytes = 0
                # 逐行读取响应头，累计长度并在空行/EOF 处结束 header 区段。
                while True:
                    # 调用 wait_for 获取 line，供后续业务分支继续处理。
                    line = await asyncio.wait_for(reader.readline(), timeout=timeout)
                    # 调用 len 获取 header_bytes，供后续业务分支继续处理。
                    header_bytes += len(line)
                    # 响应头超过 64 KiB 时立即拒绝，避免无界内存增长。
                    if header_bytes > 64 * 1024:
                        # 显式终止当前流程并向上层传递可识别的错误。
                        raise LocalInferenceError(
                            "LOCAL_PROTOCOL_MISMATCH",
                            "响应头过大",
                            status_code=502,
                        )
                    # CRLF、LF 或 EOF 表示响应头结束，下一步读取 body。
                    if line in {b"\r\n", b"\n", b""}:
                        # 根据当前条件调整循环控制流。
                        break
                    # 调用 partition 获取 (name, separator, value)，供后续业务分支继续处理。
                    name, separator, value = line.decode("iso-8859-1").partition(":")
                    # 每个非空 header 行必须包含冒号分隔符。
                    if not separator:
                        # 显式终止当前流程并向上层传递可识别的错误。
                        raise LocalInferenceError(
                            "LOCAL_PROTOCOL_MISMATCH",
                            "响应头格式无效",
                            status_code=502,
                        )
                    # 调用 strip 获取 response_headers[name.casefold().strip()]，供后续业务分支继续处理。
                    response_headers[name.casefold().strip()] = value.strip()
                # 本地推理客户端不跟随重定向，防止策略校验后的 host 被替换。
                if 300 <= int(parts[1]) < 400:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise LocalInferenceError(
                        "LOCAL_ENDPOINT_NOT_ALLOWED",
                        "本地推理请求不允许重定向",
                        status_code=502,
                    )
                # 调用 _read_body 获取 response_body，供后续业务分支继续处理。
                response_body = await self._read_body(
                    reader,
                    response_headers,
                    max_response_bytes,
                    timeout,
                )
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return ControlledHttpResponse(
                    status_code=int(parts[1]),
                    headers=response_headers,
                    body=response_body,
                    latency_ms=max(0, int((monotonic() - started) * 1000)),
                    remote_ip=remote_ip,
                )
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            finally:
                # 无论读取成功或失败都关闭连接，避免遗留 socket 占用资源。
                writer.close()
                # 调用 current_task 获取 task，供后续业务分支继续处理。
                task = asyncio.current_task()
                # 准备 remaining，作为当前流程的中间状态或输出数据。
                remaining = deadline - monotonic()
                # 根据 remaining > 0 and (not (task and task.cancelling())) 选择对应业务分支。
                if remaining > 0 and not (task and task.cancelling()):
                    # 在受控上下文中执行操作，退出时自动释放或提交资源。
                    with suppress(asyncio.TimeoutError, ConnectionError, OSError):
                        # 调用 wait_for 完成当前阶段的外部交互或状态处理。
                        await asyncio.wait_for(writer.wait_closed(), timeout=remaining)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except LocalInferenceError:
            # 已分类的领域错误保持原始 code/status，不重复包装。
            raise
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except TimeoutError:
            # 连接、写入或读取超时均按可重试 endpoint timeout 返回。
            raise LocalInferenceError(
                "LOCAL_ENDPOINT_TIMEOUT",
                "本地推理请求超时",
                status_code=504,
                retryable=True,
            ) from None
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (ConnectionError, OSError, ssl.SSLError):
            # 网络/ TLS 建连错误统一映射为可重试的 endpoint unavailable。
            raise LocalInferenceError(
                "LOCAL_ENDPOINT_UNAVAILABLE",
                "本地推理 Endpoint 不可用",
                status_code=502,
                retryable=True,
            ) from None

    # 业务意图：读取响应体并强制 max_body_bytes 上限。
    async def _read_body(
        self,
        reader: asyncio.StreamReader,
        headers: Mapping[str, str],
        maximum: int,
        timeout: float,
    ) -> bytes:
        """读取响应体并强制 max_body_bytes 上限。"""
        # chunked 响应按块读取并在每次追加前检查总长度。
        if headers.get("transfer-encoding", "").casefold() == "chunked":
            # 调用 bytearray 获取 body，供后续业务分支继续处理。
            body = bytearray()
            # 每轮读取一个块大小行，再读取对应 payload 和尾随 CRLF。
            while True:
                # 调用 wait_for 获取 line，供后续业务分支继续处理。
                line = await asyncio.wait_for(reader.readline(), timeout=timeout)
                # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
                try:
                    # 只取分号前的十六进制大小，允许 chunk extension。
                    size = int(line.split(b";", 1)[0], 16)
                # 捕获当前阶段的失败并按统一错误语义向上层传递。
                except ValueError:
                    # 块大小无法解析时结束读取并报告协议错误。
                    raise LocalInferenceError(
                        "LOCAL_PROTOCOL_MISMATCH",
                        "分块响应格式无效",
                        status_code=502,
                    ) from None
                # 0 大小块表示 body 结束，额外消费尾随行后返回累计内容。
                if size == 0:
                    # 调用 wait_for 完成当前阶段的外部交互或状态处理。
                    await asyncio.wait_for(reader.readline(), timeout=timeout)
                    # 根据当前条件调整循环控制流。
                    break
                # 当前累计长度加本块超过上限时拒绝，避免读取超大响应。
                if len(body) + size > maximum:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise LocalInferenceError(
                        "LOCAL_RESPONSE_TOO_LARGE",
                        "本地推理响应超过大小限制",
                        status_code=502,
                    )
                # 调用 extend 完成当前阶段的外部交互或状态处理。
                body.extend(await asyncio.wait_for(reader.readexactly(size), timeout=timeout))
                # 调用 wait_for 完成当前阶段的外部交互或状态处理。
                await asyncio.wait_for(reader.readexactly(2), timeout=timeout)
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return bytes(body)
        # 调用 get 获取 content_length，供后续业务分支继续处理。
        content_length = headers.get("content-length")
        # 有 Content-Length 时按声明长度读取，并先校验长度格式和上限。
        if content_length is not None:
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 长度必须是十进制整数。
                size = int(content_length)
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except ValueError:
                # 非法长度无法确定 body 边界，按协议错误结束。
                raise LocalInferenceError(
                    "LOCAL_PROTOCOL_MISMATCH",
                    "响应长度无效",
                    status_code=502,
                ) from None
            # 声明长度超过上限时不读取 body。
            if size > maximum:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise LocalInferenceError(
                    "LOCAL_RESPONSE_TOO_LARGE",
                    "本地推理响应超过大小限制",
                    status_code=502,
                )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return await asyncio.wait_for(reader.readexactly(size), timeout=timeout)
        # 没有长度信息时最多多读一个字节，用于检测是否超过上限。
        payload = await asyncio.wait_for(reader.read(maximum + 1), timeout=timeout)
        # 实际读取超过上限时拒绝，否则返回连接关闭前收到的内容。
        if len(payload) > maximum:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError(
                "LOCAL_RESPONSE_TOO_LARGE",
                "本地推理响应超过大小限制",
                status_code=502,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return payload


# 业务意图：本地推理节点适配器：探测、发现模型与试推理。
class LocalInferenceAdapter:
    """本地推理节点适配器：探测、发现模型与试推理。"""

    # 业务意图：绑定账户 endpoint、类型、配置、客户端与鉴权头。
    def __init__(
        self,
        provider_type: str,
        endpoint: str,
        policy: NetworkPolicySnapshot,
        *,
        config: Mapping[str, Any] | None = None,
        client: ControlledHttpClient | None = None,
        headers: Mapping[str, str] | None = None,
        timeout_ms: int = 5000,
    ) -> None:
        """绑定账户 endpoint、类型、配置、客户端与鉴权头。"""
        # 准备 self.provider_type，作为当前流程的中间状态或输出数据。
        self.provider_type = provider_type
        # 调用 normalize_endpoint 获取 self.endpoint，供后续业务分支继续处理。
        self.endpoint = normalize_endpoint(provider_type, endpoint)
        # 准备 self.policy，作为当前流程的中间状态或输出数据。
        self.policy = policy
        # 调用 validate_adapter_config 获取 self.config，供后续业务分支继续处理。
        self.config = validate_adapter_config(dict(config or {}))
        # 准备 self.client，作为当前流程的中间状态或输出数据。
        self.client = client or ControlledHttpClient()
        # 调用 dict 获取 self.headers，供后续业务分支继续处理。
        self.headers = dict(headers or {})
        # 调用 min 获取 self.timeout_ms，供后续业务分支继续处理。
        self.timeout_ms = min(max(int(timeout_ms), 100), 30000)

    # 业务意图：拼接节点上的相对路径为绝对 URL。
    def _url(self, operation: str) -> str:
        """拼接节点上的相对路径为绝对 URL。"""
        # 准备 defaults，作为当前流程的中间状态或输出数据。
        defaults = {
            "ollama": {
                "health": "/api/version",
                "models": "/api/tags",
                "inference": "/api/generate",
            },
            "vllm_openai": {
                "health": "/models",
                "models": "/models",
                "inference": "/chat/completions",
            },
            "localai_openai": {
                "health": "/models",
                "models": "/models",
                "inference": "/chat/completions",
            },
            "openai_compatible_local": {
                "health": "/models",
                "models": "/models",
                "inference": "/chat/completions",
            },
        }[self.provider_type]
        # 配置可覆盖内置路径；未配置时按供应商协议选择默认 endpoint。
        path = self.config.get(f"{operation}_path") or defaults[operation]
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return f"{self.endpoint.rstrip('/')}{path}"

    # 业务意图：探测节点健康状态与基础可达性。
    async def probe(self) -> dict[str, Any]:
        """探测节点健康状态与基础可达性。

        Returns:
            含 status/latency/detail 的探测结果。
        """
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 健康探测使用较短超时和小响应上限，避免探测任务长期占用资源。
            response = await self.client.request(
                method="GET",
                url=self._url("health"),
                policy=self.policy,
                headers=self.headers,
                timeout_ms=min(self.timeout_ms, 5000),
                max_response_bytes=128 * 1024,
            )
            # 401/403 说明节点可达但凭据被拒绝，记录 unauthorized 而非网络不可用。
            if response.status_code in {401, 403}:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return self._probe_result(
                    "unauthorized",
                    response,
                    "LOCAL_AUTH_FAILED",
                    "认证失败",
                )
            # 5xx 是可暂时恢复的节点故障，标记 degraded 并允许后续重试。
            if response.status_code >= 500:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return self._probe_result(
                    "degraded",
                    response,
                    "LOCAL_ENDPOINT_UNAVAILABLE",
                    "Endpoint 暂时不可用",
                    True,
                )
            # 其他 4xx 表示协议或配置不匹配，不按健康节点使用。
            if response.status_code >= 400:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return self._probe_result(
                    "protocol_mismatch",
                    response,
                    "LOCAL_PROTOCOL_MISMATCH",
                    "协议探测失败",
                )
            # 2xx/3xx 必须还能够解析 JSON，才能判定协议健康。
            response.json()
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._probe_result(
                "healthy",
                response,
                "LOCAL_ENDPOINT_OK",
                "连接成功",
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except LocalInferenceError as exc:
            # 传输/协议领域错误按 retryable 和认证错误映射统一探测状态。
            status = "unavailable" if exc.retryable else "protocol_mismatch"
            # 认证错误优先覆盖 retryable 推断，明确显示为 unauthorized。
            if exc.code == "LOCAL_AUTH_FAILED":
                # 准备 status，作为当前流程的中间状态或输出数据。
                status = "unauthorized"
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return {
                "status": status,
                "checked_at": datetime.now(UTC).isoformat(),
                "latency_ms": None,
                "diagnostic_code": exc.code,
                "safe_message": exc.safe_message,
                "retryable": exc.retryable,
            }

    # 业务意图：将原始探测响应规整为统一结果结构。
    def _probe_result(
        self,
        status: str,
        response: ControlledHttpResponse,
        code: str,
        message: str,
        retryable: bool = False,
    ) -> dict[str, Any]:
        """将原始探测响应规整为统一结果结构。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "status": status,
            "checked_at": datetime.now(UTC).isoformat(),
            "latency_ms": response.latency_ms,
            "diagnostic_code": code,
            "safe_message": message,
            "retryable": retryable,
        }

    # 业务意图：从节点发现可用模型列表。
    async def discover_models(self) -> list[dict[str, Any]]:
        """从节点发现可用模型列表。

        Returns:
            规范化后的模型描述列表。
        """
        # 模型发现允许稍长超时，但仍限制响应体大小。
        response = await self.client.request(
            method="GET",
            url=self._url("models"),
            policy=self.policy,
            headers=self.headers,
            timeout_ms=min(self.timeout_ms, 10000),
            max_response_bytes=512 * 1024,
        )
        # 认证失败不会重试发现请求，直接要求修复凭据。
        if response.status_code in {401, 403}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_AUTH_FAILED", "认证失败", status_code=401)
        # 其他错误映射为同步失败，只有 5xx 具备可重试语义。
        if response.status_code >= 400:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError(
                "LOCAL_MODEL_SYNC_FAILED",
                "模型发现失败",
                status_code=502,
                retryable=response.status_code >= 500,
            )
        # 调用 json 获取 payload，供后续业务分支继续处理。
        payload = response.json()
        # Ollama 使用 models 字段，OpenAI 兼容节点使用 data 字段。
        if self.provider_type == "ollama" and isinstance(payload, dict):
            # 调用 get 获取 raw_items，供后续业务分支继续处理。
            raw_items = payload.get("models")
        # 根据 isinstance(payload, dict) 选择对应业务分支。
        elif isinstance(payload, dict):
            # 调用 get 获取 raw_items，供后续业务分支继续处理。
            raw_items = payload.get("data")
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 准备 raw_items，作为当前流程的中间状态或输出数据。
            raw_items = None
        # 顶层列表缺失或类型不符时无法建立本地模型映射。
        if not isinstance(raw_items, list):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError(
                "LOCAL_PROTOCOL_MISMATCH",
                "模型列表格式不受支持",
                status_code=502,
            )
        # 准备 items，作为当前流程的中间状态或输出数据。
        items: list[dict[str, Any]] = []
        # 调用 set 获取 seen，供后续业务分支继续处理。
        seen: set[str] = set()
        # 最多处理 1000 个远端条目，逐项归一化并去重。
        for raw in raw_items[:1000]:
            # Ollama 可直接返回字符串模型名。
            if isinstance(raw, str):
                # 调用 strip 获取 remote_id，供后续业务分支继续处理。
                remote_id = raw.strip()
                # 准备 metadata，作为当前流程的中间状态或输出数据。
                metadata = {}
            # 根据 isinstance(raw, dict) 选择对应业务分支。
            elif isinstance(raw, dict):
                # 调用 strip 获取 remote_id，供后续业务分支继续处理。
                remote_id = str(
                    raw.get("name") if self.provider_type == "ollama" else raw.get("id") or raw.get("name") or ""
                ).strip()
                # 准备 metadata，作为当前流程的中间状态或输出数据。
                metadata = {str(key): value for key, value in raw.items() if key not in {"id", "name"}}
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 其他条目类型无法确定远端模型 ID，跳过并继续处理后续条目。
                continue
            # 空名、过长名称和重复名称不进入结果，避免覆盖既有绑定。
            if not remote_id or len(remote_id) > 128 or remote_id in seen:
                # 根据当前条件调整循环控制流。
                continue
            # 调用 add 完成当前阶段的外部交互或状态处理。
            seen.add(remote_id)
            # 调用 append 完成当前阶段的外部交互或状态处理。
            items.append(
                {
                    "remote_model_id": remote_id,
                    "display_name": remote_id,
                    "capabilities": {
                        "chat": self.provider_type != "ollama" or "embed" not in remote_id.casefold(),
                        "embeddings": "embed" in remote_id.casefold(),
                    },
                    "metadata": metadata or None,
                }
            )
        # 一个有效模型都没有时同步没有可用结果，结束为可诊断的同步失败。
        if not items:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError(
                "LOCAL_MODEL_SYNC_FAILED",
                "未发现可用模型",
                status_code=502,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return items

    # 业务意图：连通性测试保留 15 秒上限、固定温度及 2000 字符的结果展示摘要。
    async def test_inference(
        self,
        *,
        model: str,
        prompt: str,
        max_output_tokens: int,
    ) -> dict[str, Any]:
        """连通性测试保留 15 秒上限、固定温度及 2000 字符的结果展示摘要。"""
        # 调用 infer 获取 result，供后续业务分支继续处理。
        result = await self.infer(
            model=model,
            prompt=prompt,
            max_output_tokens=max_output_tokens,
            temperature=0,
            timeout_ms=min(self.timeout_ms, 15000),
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {**result, "output": result["output"][:2000], "truncated": len(result["output"]) > 2000}

    # 业务意图：按显式参数执行推理，在响应体大小限制内返回完整文本和用量。
    async def infer(
        self,
        *,
        model: str,
        prompt: str,
        max_output_tokens: int,
        temperature: float,
        timeout_ms: int,
        audit_response: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """按显式参数执行推理，在响应体大小限制内返回完整文本和用量。

        Args:
            model: 模型名。
            prompt: 提示词。
            audit_response: 可选的内部审计接收器，在解析和输出截断前接收响应；不进入返回值。

        Returns:
            完整推理结果。
        """
        # 调用 validate_inference_parameters 完成当前阶段的外部交互或状态处理。
        validate_inference_parameters(
            timeout_ms=timeout_ms, temperature=temperature, max_output_tokens=max_output_tokens
        )
        # Ollama 与 OpenAI 兼容节点使用不同请求体，分支只选择协议格式。
        if self.provider_type == "ollama":
            # 准备 body，作为当前流程的中间状态或输出数据。
            body = {
                "model": model,
                "prompt": prompt,
                "stream": False,
                "options": {"num_predict": max_output_tokens, "temperature": temperature},
            }
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 准备 body，作为当前流程的中间状态或输出数据。
            body = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": max_output_tokens,
                "temperature": temperature,
                "stream": False,
            }
        # 正式审核使用自身参数；响应体大小护栏对所有调用保留。
        response = await self.client.request(
            method="POST",
            url=self._url("inference"),
            policy=self.policy,
            headers=self.headers,
            json_body=body,
            timeout_ms=timeout_ms,
            max_response_bytes=256 * 1024,
        )
        # 根据 audit_response is not None 选择对应业务分支。
        if audit_response is not None:
            # 内容安全接收完整证据和用量；连通性测试不使用此接收器。
            audit_response.update(
                {"http_status": response.status_code, "body": response.body.decode("utf-8", errors="replace")}
            )
            # Capture counters before error/output validation and truncation. Missing is not zero.
            try:
                # 调用 json 获取 raw_payload，供后续业务分支继续处理。
                raw_payload = response.json()
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except ValueError:
                # 准备 raw_payload，作为当前流程的中间状态或输出数据。
                raw_payload = None
            # 准备 raw_usage，作为当前流程的中间状态或输出数据。
            raw_usage = (
                raw_payload
                if self.provider_type == "ollama"
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else (raw_payload.get("usage") if isinstance(raw_payload, dict) else None)
            )
            # 根据 isinstance(raw_usage, dict) 选择对应业务分支。
            if isinstance(raw_usage, dict):
                # 准备 audit_response['usage']，作为当前流程的中间状态或输出数据。
                audit_response["usage"] = {
                    "input_tokens": raw_usage.get(
                        "prompt_eval_count" if self.provider_type == "ollama" else "prompt_tokens"
                    ),
                    "output_tokens": raw_usage.get(
                        "eval_count" if self.provider_type == "ollama" else "completion_tokens"
                    ),
                }
        # 认证错误优先报告凭据问题。
        if response.status_code in {401, 403}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_AUTH_FAILED", "认证失败", status_code=401)
        # 其他错误按 5xx 可重试、其余不可重试处理。
        if response.status_code >= 400:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError(
                "LOCAL_INFERENCE_FAILED",
                "推理测试失败",
                status_code=502,
                retryable=response.status_code >= 500,
            )
        # 调用 json 获取 payload，供后续业务分支继续处理。
        payload = response.json()
        # 按供应商协议提取输出和 token 统计。
        if self.provider_type == "ollama":
            # 准备 output，作为当前流程的中间状态或输出数据。
            output = payload.get("response") if isinstance(payload, dict) else None
            # 准备 prompt_tokens，作为当前流程的中间状态或输出数据。
            prompt_tokens = payload.get("prompt_eval_count", 0) if isinstance(payload, dict) else 0
            # 准备 completion_tokens，作为当前流程的中间状态或输出数据。
            completion_tokens = payload.get("eval_count", 0) if isinstance(payload, dict) else 0
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 准备 choices，作为当前流程的中间状态或输出数据。
            choices = payload.get("choices") if isinstance(payload, dict) else None
            # 只使用首个 choice；缺失或非对象时保留空字典，最终由 output 校验报错。
            first = choices[0] if isinstance(choices, list) and choices else {}
            # 准备 message，作为当前流程的中间状态或输出数据。
            message = first.get("message") if isinstance(first, dict) else {}
            # 准备 output，作为当前流程的中间状态或输出数据。
            output = message.get("content") if isinstance(message, dict) else None
            # 准备 usage，作为当前流程的中间状态或输出数据。
            usage = payload.get("usage") if isinstance(payload, dict) else {}
            # 准备 prompt_tokens，作为当前流程的中间状态或输出数据。
            prompt_tokens = usage.get("prompt_tokens", 0) if isinstance(usage, dict) else 0
            # 准备 completion_tokens，作为当前流程的中间状态或输出数据。
            completion_tokens = usage.get("completion_tokens", 0) if isinstance(usage, dict) else 0
        # 输出必须是字符串，防止把结构化错误对象当作成功文本返回。
        if not isinstance(output, str):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError(
                "LOCAL_PROTOCOL_MISMATCH",
                "推理响应格式不受支持",
                status_code=502,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "output": output,
            "truncated": False,
            "latency_ms": response.latency_ms,
            "prompt_tokens": int(prompt_tokens or 0),
            "completion_tokens": int(completion_tokens or 0),
        }


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "LOCAL_PROVIDER_TYPES",
    "ControlledHttpClient",
    "LocalInferenceAdapter",
    "LocalInferenceError",
    "NetworkPolicySnapshot",
    "normalize_endpoint",
    "validate_adapter_config",
]
