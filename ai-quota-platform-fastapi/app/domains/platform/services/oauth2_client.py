"""Reusable OAuth2/OIDC authorization-code client with PKCE support.

可复用的 OAuth2/OIDC 授权码客户端，强制 PKCE S256。
调用方：platform/api/auth.py 的企业 SSO 登录；不用于上游账号授权。
所有外部 URL 必须 HTTPS、命中 OAUTH_ALLOWED_HOSTS，并拒绝私网/回环解析，降低 SSRF 风险。
"""

# 模块说明：实现 oauth2_client 的职责、边界和可观察行为。

# 装配 base64 依赖，使 oauth2_client 使用标准接口完成其职责
import base64

# 装配 dataclass 依赖，使 oauth2_client 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 hashlib 依赖，使 oauth2_client 使用标准接口完成其职责
import hashlib

# 装配 ipaddress 依赖，使 oauth2_client 使用标准接口完成其职责
import ipaddress

# 装配 secrets 依赖，使 oauth2_client 使用标准接口完成其职责
import secrets

# 装配 socket 依赖，使 oauth2_client 使用标准接口完成其职责
import socket

# 装配 Any, ClassVar 依赖，使 oauth2_client 使用标准接口完成其职责
from typing import Any, ClassVar

# 装配 urlencode, urlparse 依赖，使 oauth2_client 使用标准接口完成其职责
from urllib.parse import urlencode, urlparse

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 依赖 jwt 的正式接口处理登录令牌的签名和载荷
import jwt as pyjwt

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings


# 业务意图：将上游 OAuth 失败映射为稳定的 message_key，供 API 转 HTTP 状态码。
class OAuth2Error(Exception):
    """将上游 OAuth 失败映射为稳定的 message_key，供 API 转 HTTP 状态码。"""

    # 业务意图：保存错误码与建议 HTTP 状态码。
    def __init__(self, message_key: str, status_code: int = 400):
        """保存错误码与建议 HTTP 状态码。"""
        # 准备 self.message_key，作为当前流程的中间状态或输出数据。
        self.message_key = message_key
        # 准备 self.status_code，作为当前流程的中间状态或输出数据。
        self.status_code = status_code
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(message_key)


# 业务意图：一次 OAuth/OIDC 客户端配置，字段对应授权服务器元数据。
@dataclass(frozen=True)
class OAuth2Config:
    """一次 OAuth/OIDC 客户端配置，字段对应授权服务器元数据。"""

    # 准备 client_id，作为当前流程的中间状态或输出数据。
    client_id: str
    # 准备 client_secret，作为当前流程的中间状态或输出数据。
    client_secret: str | None
    # 准备 scopes，作为当前流程的中间状态或输出数据。
    scopes: str
    # 准备 redirect_uri，作为当前流程的中间状态或输出数据。
    redirect_uri: str
    # 准备 issuer_url，作为当前流程的中间状态或输出数据。
    issuer_url: str | None = None
    # 准备 discovery_url，作为当前流程的中间状态或输出数据。
    discovery_url: str | None = None
    # 准备 authorization_endpoint，作为当前流程的中间状态或输出数据。
    authorization_endpoint: str | None = None
    # 准备 token_endpoint，作为当前流程的中间状态或输出数据。
    token_endpoint: str | None = None
    # 准备 userinfo_endpoint，作为当前流程的中间状态或输出数据。
    userinfo_endpoint: str | None = None
    # 准备 jwks_uri，作为当前流程的中间状态或输出数据。
    jwks_uri: str | None = None
    # 准备 subject_claim，作为当前流程的中间状态或输出数据。
    subject_claim: str = "sub"
    # 准备 email_claim，作为当前流程的中间状态或输出数据。
    email_claim: str = "email"


# 业务意图：token 端点成功响应的规范化结果。
@dataclass(frozen=True)
class OAuth2TokenSet:
    """token 端点成功响应的规范化结果。

    raw 保留上游原文，便于调用方读取非标准字段。
    """

    # 准备 access_token，作为当前流程的中间状态或输出数据。
    access_token: str
    # 准备 refresh_token，作为当前流程的中间状态或输出数据。
    refresh_token: str | None
    # 准备 id_token，作为当前流程的中间状态或输出数据。
    id_token: str | None
    # 准备 expires_in，作为当前流程的中间状态或输出数据。
    expires_in: int | None
    # 准备 token_type，作为当前流程的中间状态或输出数据。
    token_type: str
    # 准备 raw，作为当前流程的中间状态或输出数据。
    raw: dict[str, Any]


# 业务意图：从 id_token / userinfo 解析出的主体与邮箱。
@dataclass(frozen=True)
class OAuth2Identity:
    """从 id_token / userinfo 解析出的主体与邮箱。"""

    # 准备 subject，作为当前流程的中间状态或输出数据。
    subject: str
    # 准备 email，作为当前流程的中间状态或输出数据。
    email: str | None
    # 准备 claims，作为当前流程的中间状态或输出数据。
    claims: dict[str, Any]


# 员工 SSO 使用提供方无关的 OAuth2/OIDC 授权码客户端。
class OAuth2Client:
    """Provider-neutral OAuth2/OIDC authorization-code client for employee SSO.

    id_token 只接受 RS256/PS256/ES256，拒绝对称算法。
    """

    # 准备 ALLOWED_ID_TOKEN_ALGORITHMS，作为当前流程的中间状态或输出数据。
    ALLOWED_ID_TOKEN_ALGORITHMS: ClassVar[set[str]] = {"RS256", "PS256", "ES256"}

    # 业务意图：保存配置与上游 HTTP 超时秒数。
    def __init__(self, config: OAuth2Config, *, timeout_seconds: int = 15):
        """保存配置与上游 HTTP 超时秒数。"""
        # 准备 self.config，作为当前流程的中间状态或输出数据。
        self.config = config
        # 准备 self.timeout_seconds，作为当前流程的中间状态或输出数据。
        self.timeout_seconds = timeout_seconds

    # 业务意图：读取 settings.OAUTH_ALLOWED_HOSTS，逗号分隔并规范化为小写主机名。
    @staticmethod
    def _allowed_hosts() -> set[str]:
        """读取 settings.OAUTH_ALLOWED_HOSTS，逗号分隔并规范化为小写主机名。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {host.strip().lower().rstrip(".") for host in settings.OAUTH_ALLOWED_HOSTS.split(",") if host.strip()}

    # 业务意图：校验外部端点，阻止 SSRF。
    @classmethod
    def _validate_https_url(cls, value: str | None, field: str) -> str | None:
        """校验外部端点，阻止 SSRF。

        空值直接返回。要求 https、有主机名、URL 不含 userinfo；主机必须在允许名单中。
        若主机是字面 IP，拒绝私网/回环/链路本地/保留地址；否则解析 DNS 后对每个地址做同样检查。
        """
        # 根据 not value 选择对应业务分支。
        if not value:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 调用 urlparse 获取 parsed，供后续业务分支继续处理。
        parsed = urlparse(value)
        # 禁止 http、凭据嵌入 URL，以及不在允许名单中的主机。
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise OAuth2Error("SSO_ENDPOINT_INVALID", 400)
        # 调用 rstrip 获取 hostname，供后续业务分支继续处理。
        hostname = parsed.hostname.lower().rstrip(".")
        # 根据 hostname not in cls._allowed_hosts() 选择对应业务分支。
        if hostname not in cls._allowed_hosts():
            # 显式终止当前流程并向上层传递可识别的错误。
            raise OAuth2Error("SSO_ENDPOINT_INVALID", 400)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 字面 IP 与 DNS 解析结果都要拦内网，避免允许名单主机名指向 127.0.0.1。
            ip = ipaddress.ip_address(hostname)
            # 根据 ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved 选择对应业务分支。
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise OAuth2Error("SSO_ENDPOINT_INVALID", 400)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except ValueError:
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 getaddrinfo 获取 infos，供后续业务分支继续处理。
                infos = socket.getaddrinfo(hostname, None, family=socket.AF_UNSPEC, type=socket.SOCK_STREAM)
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except socket.gaierror:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise OAuth2Error("SSO_ENDPOINT_INVALID", 400) from None
            # 遍历 infos，逐项执行当前集合的处理逻辑。
            for _, _, _, _, sockaddr in infos:
                # 调用 ip_address 获取 resolved_ip，供后续业务分支继续处理。
                resolved_ip = ipaddress.ip_address(sockaddr[0])
                # 根据 resolved_ip.is_private or resolved_ip.is_loopback or resolved_ip.is_link_local 选择对应业务分支。
                if resolved_ip.is_private or resolved_ip.is_loopback or resolved_ip.is_link_local:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise OAuth2Error("SSO_ENDPOINT_INVALID", 400) from None
                # 根据 resolved_ip.is_reserved 选择对应业务分支。
                if resolved_ip.is_reserved:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise OAuth2Error("SSO_ENDPOINT_INVALID", 400) from None
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value

    # 业务意图：解析授权/token/userinfo/jwks 端点。
    async def resolve_metadata(self, client: httpx.AsyncClient) -> dict[str, Any]:
        """解析授权/token/userinfo/jwks 端点。

        优先用配置覆盖；否则拉 issuer/.well-known/openid-configuration。
        发现文档中的 issuer 必须与配置一致。授权与 token 端点必填；
        userinfo 与 jwks 至少要有一个，否则无法建立身份。

        Raises:
            OAuth2Error: 发现失败、issuer 不一致或端点不完整。
        """
        # 准备 metadata，作为当前流程的中间状态或输出数据。
        metadata: dict[str, Any] = {}
        # 准备 discovery_url，作为当前流程的中间状态或输出数据。
        discovery_url = self.config.discovery_url
        # 根据 not discovery_url and self.config.issuer_url 选择对应业务分支。
        if not discovery_url and self.config.issuer_url:
            # 准备 discovery_url，作为当前流程的中间状态或输出数据。
            discovery_url = f"{self.config.issuer_url.rstrip('/')}/.well-known/openid-configuration"
        # 根据 discovery_url 选择对应业务分支。
        if discovery_url:
            # 调用 _validate_https_url 完成当前阶段的外部交互或状态处理。
            self._validate_https_url(discovery_url, "discovery_url")
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 get 获取 response，供后续业务分支继续处理。
                response = await client.get(discovery_url)
                # 调用 raise_for_status 完成当前阶段的外部交互或状态处理。
                response.raise_for_status()
                # 调用 json 获取 metadata，供后续业务分支继续处理。
                metadata = response.json()
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except (httpx.HTTPError, ValueError) as exc:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise OAuth2Error("SSO_DISCOVERY_FAILED", 502) from exc
            # 调用 rstrip 获取 issuer_from_meta，供后续业务分支继续处理。
            issuer_from_meta = str(metadata.get("issuer", "")).rstrip("/")
            # 防止被劫持的发现文档把后续请求指到另一个 issuer。
            if self.config.issuer_url and issuer_from_meta != self.config.issuer_url.rstrip("/"):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise OAuth2Error("SSO_DISCOVERY_INVALID", 502)

        # 准备 resolved，作为当前流程的中间状态或输出数据。
        resolved = {
            "issuer": metadata.get("issuer") or self.config.issuer_url,
            "authorization_endpoint": self.config.authorization_endpoint or metadata.get("authorization_endpoint"),
            "token_endpoint": self.config.token_endpoint or metadata.get("token_endpoint"),
            "userinfo_endpoint": self.config.userinfo_endpoint or metadata.get("userinfo_endpoint"),
            "jwks_uri": self.config.jwks_uri or metadata.get("jwks_uri"),
        }
        # 遍历 ('authorization_endpoint', 'token_endpoint')，逐项执行当前集合的处理逻辑。
        for field in ("authorization_endpoint", "token_endpoint"):
            # 根据 not self._validate_https_url(resolved.get(field), field) 选择对应业务分支。
            if not self._validate_https_url(resolved.get(field), field):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise OAuth2Error("SSO_CONFIG_INCOMPLETE", 400)
        # 遍历 ('userinfo_endpoint', 'jwks_uri')，逐项执行当前集合的处理逻辑。
        for field in ("userinfo_endpoint", "jwks_uri"):
            # 调用 _validate_https_url 完成当前阶段的外部交互或状态处理。
            self._validate_https_url(resolved.get(field), field)
        # 根据 not resolved['userinfo_endpoint'] and (not resolved['jwks_uri']) 选择对应业务分支。
        if not resolved["userinfo_endpoint"] and not resolved["jwks_uri"]:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise OAuth2Error("SSO_CONFIG_INCOMPLETE", 400)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return resolved

    # 业务意图：生成 PKCE verifier/challenge 对，challenge 为 S256 后去掉填充的 base64url。
    @staticmethod
    def create_pkce_pair() -> tuple[str, str]:
        """生成 PKCE verifier/challenge 对，challenge 为 S256 后去掉填充的 base64url。"""
        # 调用 token_urlsafe 获取 verifier，供后续业务分支继续处理。
        verifier = secrets.token_urlsafe(64)
        # 调用 decode 获取 challenge，供后续业务分支继续处理。
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return verifier, challenge

    # 业务意图：拼授权码流程 URL，固定带 state、nonce 与 S256 code_challenge。
    def authorization_url(
        self,
        metadata: dict[str, Any],
        *,
        state: str,
        code_challenge: str,
        nonce: str,
    ) -> str:
        """拼授权码流程 URL，固定带 state、nonce 与 S256 code_challenge。"""
        # 调用 urlencode 获取 query，供后续业务分支继续处理。
        query = urlencode(
            {
                "response_type": "code",
                "client_id": self.config.client_id,
                "redirect_uri": self.config.redirect_uri,
                "scope": self.config.scopes,
                "state": state,
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
                "nonce": nonce,
            }
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return f"{metadata['authorization_endpoint']}?{query}"

    # 业务意图：用授权码换 token，附带 code_verifier；配置了 client_secret 才放入表单。
    async def exchange_code(
        self,
        client: httpx.AsyncClient,
        metadata: dict[str, Any],
        *,
        code: str,
        code_verifier: str,
    ) -> OAuth2TokenSet:
        """用授权码换 token，附带 code_verifier；配置了 client_secret 才放入表单。"""
        # 准备 data，作为当前流程的中间状态或输出数据。
        data = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self.config.redirect_uri,
            "client_id": self.config.client_id,
            "code_verifier": code_verifier,
        }
        # 根据 self.config.client_secret 选择对应业务分支。
        if self.config.client_secret:
            # 准备 data['client_secret']，作为当前流程的中间状态或输出数据。
            data["client_secret"] = self.config.client_secret
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self._token_request(client, metadata["token_endpoint"], data)

    # 业务意图：向 token 端点发表单请求并规范化响应。
    async def _token_request(
        self,
        client: httpx.AsyncClient,
        endpoint: str,
        data: dict[str, str],
    ) -> OAuth2TokenSet:
        """向 token 端点发表单请求并规范化响应。

        HTTP 非成功视为换票失败；缺少 access_token 视为上游响应非法。
        expires_in 无法转 int 时记为 None，不阻断登录。
        """
        # 调用 _validate_https_url 完成当前阶段的外部交互或状态处理。
        self._validate_https_url(endpoint, "token_endpoint")
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 post 获取 response，供后续业务分支继续处理。
            response = await client.post(endpoint, data=data, headers={"Accept": "application/json"})
            # 根据 not response.is_success 选择对应业务分支。
            if not response.is_success:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise OAuth2Error("OAUTH_TOKEN_EXCHANGE_FAILED", 401)
            # 调用 json 获取 payload，供后续业务分支继续处理。
            payload = response.json()
            # 调用 get 获取 access_token，供后续业务分支继续处理。
            access_token = payload.get("access_token")
            # 根据 not isinstance(access_token, str) or not access_token 选择对应业务分支。
            if not isinstance(access_token, str) or not access_token:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise OAuth2Error("OAUTH_UPSTREAM_RESPONSE_INVALID", 502)
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 准备 expires_in，作为当前流程的中间状态或输出数据。
                expires_in = int(payload["expires_in"]) if payload.get("expires_in") is not None else None
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except (TypeError, ValueError):
                # 准备 expires_in，作为当前流程的中间状态或输出数据。
                expires_in = None
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return OAuth2TokenSet(
                access_token=access_token,
                refresh_token=payload.get("refresh_token"),
                id_token=payload.get("id_token"),
                expires_in=expires_in,
                token_type=str(payload.get("token_type") or "Bearer"),
                raw=payload,
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except OAuth2Error:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (httpx.HTTPError, ValueError) as exc:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise OAuth2Error("OAUTH_UPSTREAM_UNAVAILABLE", 502) from exc

    # 业务意图：从 id_token 与可选 userinfo 组装身份。
    async def identity_from_tokens(
        self,
        client: httpx.AsyncClient,
        metadata: dict[str, Any],
        tokens: OAuth2TokenSet,
        *,
        nonce: str | None,
        fetch_userinfo: bool = True,
    ) -> OAuth2Identity:
        """从 id_token 与可选 userinfo 组装身份。

        若两者都有 sub，必须一致，防止把 userinfo 绑到另一个主体。
        subject_claim 为空则视为 token 非法。
        """
        # 准备 claims，作为当前流程的中间状态或输出数据。
        claims: dict[str, Any] = {}
        # 准备 id_token_subject，作为当前流程的中间状态或输出数据。
        id_token_subject: str | None = None
        # 根据 tokens.id_token 选择对应业务分支。
        if tokens.id_token:
            # 调用 update 完成当前阶段的外部交互或状态处理。
            claims.update(await self._validate_id_token(client, metadata, tokens.id_token, nonce=nonce))
            # 根据 claims.get('sub') is not None 选择对应业务分支。
            if claims.get("sub") is not None:
                # 调用 str 获取 id_token_subject，供后续业务分支继续处理。
                id_token_subject = str(claims["sub"])
        # 准备 userinfo_endpoint，作为当前流程的中间状态或输出数据。
        userinfo_endpoint = metadata.get("userinfo_endpoint") if fetch_userinfo else None
        # 根据 userinfo_endpoint 选择对应业务分支。
        if userinfo_endpoint:
            # 调用 _validate_https_url 完成当前阶段的外部交互或状态处理。
            self._validate_https_url(userinfo_endpoint, "userinfo_endpoint")
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 get 获取 response，供后续业务分支继续处理。
                response = await client.get(
                    userinfo_endpoint,
                    headers={"Authorization": f"Bearer {tokens.access_token}", "Accept": "application/json"},
                )
                # 调用 raise_for_status 完成当前阶段的外部交互或状态处理。
                response.raise_for_status()
                # 调用 json 获取 userinfo，供后续业务分支继续处理。
                userinfo = response.json()
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except (httpx.HTTPError, ValueError) as exc:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise OAuth2Error("OAUTH_USERINFO_FAILED", 502) from exc
            # 根据 isinstance(userinfo, dict) 选择对应业务分支。
            if isinstance(userinfo, dict):
                # 根据 id_token_subject is not None and userinfo.get('sub') is not None and (str(userinf… 选择对应业务分支。
                if (
                    # id_token 与 userinfo 的 sub 不一致时直接失败，而不是静默覆盖。
                    id_token_subject is not None
                    and userinfo.get("sub") is not None
                    and str(userinfo["sub"]) != id_token_subject
                ):
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise OAuth2Error("OAUTH_ID_TOKEN_INVALID", 401)
                # userinfo 覆盖邮箱时必须同时提供该邮箱的验证证明，不能继承另一邮箱的声明。
                if self.config.email_claim in userinfo:
                    # 经 userinfo.get 取得 claims['email_verified']，供 identity_from_tokens 后续步骤使用
                    claims["email_verified"] = userinfo.get("email_verified", False)
                # 依据 userinfo 区分处理路径，保证 identity_from_tokens 只执行适用分支
                elif "email_verified" in userinfo:
                    # 不带邮箱的验证标记不能给 id_token 中的另一份邮箱声明补充证明。
                    userinfo = {key: value for key, value in userinfo.items() if key != "email_verified"}
                # 合并同一 subject 的身份声明，缺失证明按未验证处理。
                claims.update(userinfo)

        # 调用 get 获取 subject，供后续业务分支继续处理。
        subject = claims.get(self.config.subject_claim)
        # 根据 subject is None or str(subject).strip() == '' 选择对应业务分支。
        if subject is None or str(subject).strip() == "":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise OAuth2Error("OAUTH_ID_TOKEN_INVALID", 401)
        # 调用 get 获取 email，供后续业务分支继续处理。
        email = claims.get(self.config.email_claim)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return OAuth2Identity(
            subject=str(subject),
            email=str(email) if email else None,
            claims=claims,
        )

    # 业务意图：用 JWKS 验 id_token 签名与标准声明。
    async def _validate_id_token(
        self,
        client: httpx.AsyncClient,
        metadata: dict[str, Any],
        id_token: str,
        *,
        nonce: str | None,
    ) -> dict[str, Any]:
        """用 JWKS 验 id_token 签名与标准声明。

        要求 exp/iat/iss/aud/sub；aud 必须是 client_id；时钟偏移允许 30 秒。
        若调用方传入 nonce，必须与声明一致。
        """
        # 调用 get 获取 jwks_uri，供后续业务分支继续处理。
        jwks_uri = metadata.get("jwks_uri")
        # 调用 get 获取 issuer，供后续业务分支继续处理。
        issuer = metadata.get("issuer")
        # 根据 not jwks_uri or not issuer 选择对应业务分支。
        if not jwks_uri or not issuer:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise OAuth2Error("OAUTH_ID_TOKEN_INVALID", 401)
        # 调用 _validate_https_url 完成当前阶段的外部交互或状态处理。
        self._validate_https_url(jwks_uri, "jwks_uri")
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 get 获取 response，供后续业务分支继续处理。
            response = await client.get(jwks_uri)
            # 调用 raise_for_status 完成当前阶段的外部交互或状态处理。
            response.raise_for_status()
            # 调用 json 获取 jwks，供后续业务分支继续处理。
            jwks = response.json()
            # 调用 get_unverified_header 获取 header，供后续业务分支继续处理。
            header = pyjwt.get_unverified_header(id_token)
            # 调用 get 获取 algorithm，供后续业务分支继续处理。
            algorithm = header.get("alg")
            # 拒绝 HS256 等对称算法，避免被换成共享密钥伪造。
            if algorithm not in self.ALLOWED_ID_TOKEN_ALGORITHMS:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise pyjwt.InvalidAlgorithmError("unsupported id-token algorithm")
            # 调用 get 获取 kid，供后续业务分支继续处理。
            kid = header.get("kid")
            # 准备 keys，作为当前流程的中间状态或输出数据。
            keys = jwks.get("keys") if isinstance(jwks, dict) else None
            # 调用 next 获取 jwk_data，供后续业务分支继续处理。
            jwk_data = next(
                (item for item in keys or [] if isinstance(item, dict) and item.get("kid") == kid),
                None,
            )
            # 根据 not jwk_data 选择对应业务分支。
            if not jwk_data:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise pyjwt.InvalidTokenError("unknown signing key")
            # 准备 key，作为当前流程的中间状态或输出数据。
            key = pyjwt.PyJWK.from_dict(jwk_data).key
            # PyJWT 验签成功后返回声明字典，显式标注类型避免 Any 泄漏到返回值。
            claims: dict[str, Any] = pyjwt.decode(
                id_token,
                key,
                algorithms=[algorithm],
                audience=self.config.client_id,
                issuer=issuer,
                leeway=30,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
            # 根据 nonce is not None and claims.get('nonce') != nonce 选择对应业务分支。
            if nonce is not None and claims.get("nonce") != nonce:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise pyjwt.InvalidTokenError("nonce mismatch")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return claims
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (httpx.HTTPError, ValueError, pyjwt.PyJWTError) as exc:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise OAuth2Error("OAUTH_ID_TOKEN_INVALID", 401) from exc


# 业务意图：构造禁止跟随重定向的 HTTP 客户端，避免 302 把 token 打到内网。
def oauth_http_client(timeout_seconds: int = 15) -> httpx.AsyncClient:
    """构造禁止跟随重定向的 HTTP 客户端，避免 302 把 token 打到内网。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return httpx.AsyncClient(timeout=timeout_seconds, follow_redirects=False)
