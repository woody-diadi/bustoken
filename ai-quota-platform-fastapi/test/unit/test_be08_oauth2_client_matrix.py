"""覆盖测试模块 test be08 oauth2 client matrix 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_oauth2_client_matrix 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 SimpleNamespace 依赖，使 test_be08_oauth2_client_matrix 使用标准接口完成其职责
from types import SimpleNamespace

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 依赖 jwt 的正式接口处理登录令牌的签名和载荷
import jwt

# 装配 pytest 依赖，使 test_be08_oauth2_client_matrix 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.platform.services.oauth2_client，避免在本模块复制其规则
from app.domains.platform.services.oauth2_client import (
    OAuth2Client,
    OAuth2Config,
    OAuth2Error,
    OAuth2TokenSet,
    oauth_http_client,
)


# 业务意图：为测试场景构造 方法 _config 所需的输入、状态或替身。
def _config(**changes):
    """为测试场景构造 方法 _config 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "client_id": "client",
        "client_secret": "secret",
        "scopes": "openid profile",
        "redirect_uri": "https://app.example.com/callback",
        "issuer_url": "https://idp.example.com",
        "discovery_url": "https://idp.example.com/discovery",
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(changes)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return OAuth2Config(**values)


# 业务意图：封装测试场景使用的类型 _Response 状态、数据或协议替身。
class _Response:
    """封装测试场景使用的类型 _Response 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, payload=None, *, success=True, error=None):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.payload，作为当前流程的中间状态或输出数据。
        self.payload = payload or {}
        # 准备 self.is_success，作为当前流程的中间状态或输出数据。
        self.is_success = success
        # 准备 self.error，作为当前流程的中间状态或输出数据。
        self.error = error

    # 业务意图：为测试场景构造 方法 raise_for_status 所需的输入、状态或替身。
    def raise_for_status(self):
        """为测试场景构造 方法 raise_for_status 所需的输入、状态或替身。"""
        # 根据 self.error 选择对应业务分支。
        if self.error:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise self.error

    # 业务意图：为测试场景构造 方法 json 所需的输入、状态或替身。
    def json(self):
        """为测试场景构造 方法 json 所需的输入、状态或替身。"""
        # 根据 isinstance(self.payload, Exception) 选择对应业务分支。
        if isinstance(self.payload, Exception):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise self.payload
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.payload


# 业务意图：封装测试场景使用的类型 _Client 状态、数据或协议替身。
class _Client:
    """封装测试场景使用的类型 _Client 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, *, gets=(), posts=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.gets，供后续业务分支继续处理。
        self.gets = list(gets)
        # 调用 list 获取 self.posts，供后续业务分支继续处理。
        self.posts = list(posts)
        # 准备 self.calls，作为当前流程的中间状态或输出数据。
        self.calls = []

    # 业务意图：为测试场景构造 方法 get 所需的输入、状态或替身。
    async def get(self, url, **kwargs):
        """为测试场景构造 方法 get 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.calls.append(("get", url, kwargs))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.gets.pop(0)

    # 业务意图：为测试场景构造 方法 post 所需的输入、状态或替身。
    async def post(self, url, **kwargs):
        """为测试场景构造 方法 post 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.calls.append(("post", url, kwargs))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.posts.pop(0)


# 业务意图：为测试场景构造 方法 allowed 所需的输入、状态或替身。
@pytest.fixture
def allowed(monkeypatch: pytest.MonkeyPatch):
    """为测试场景构造 方法 allowed 所需的输入、状态或替身。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        "app.domains.platform.services.oauth2_client.settings.OAUTH_ALLOWED_HOSTS",
        "idp.example.com, app.example.com",
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        "app.domains.platform.services.oauth2_client.socket.getaddrinfo",
        lambda *_a, **_k: [(2, 1, 6, "", ("8.8.8.8", 0))],
    )


# 业务意图：验证 方法 test_oauth_url_validation_pkce_and_authorization_url 覆盖的业务场景、约束条件和异常边界。
def test_oauth_url_validation_pkce_and_authorization_url(allowed, monkeypatch: pytest.MonkeyPatch) -> None:
    """验证 方法 test_oauth_url_validation_pkce_and_authorization_url 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert OAuth2Client._allowed_hosts() == {"idp.example.com", "app.example.com"}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert OAuth2Client._validate_https_url(None, "field") is None
    # 遍历 ('http://idp.example.com/token', 'https://user@idp.example.com/token',…，逐项执行当前集合的处理逻辑。
    for invalid in (
        "http://idp.example.com/token",
        "https://user@idp.example.com/token",
        "https://attacker.example.com/token",
        "https://127.0.0.1/token",
    ):
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(OAuth2Error, match="SSO_ENDPOINT_INVALID"):
            # 调用 _validate_https_url 完成当前阶段的外部交互或状态处理。
            OAuth2Client._validate_https_url(invalid, "field")

    # 业务意图：为测试场景构造 方法 unavailable 所需的输入、状态或替身。
    def unavailable(*_args, **_kwargs):
        """为测试场景构造 方法 unavailable 所需的输入、状态或替身。"""

        # 装配 socket 依赖，使 unavailable 使用标准接口完成其职责
        import socket

        # 显式终止当前流程并向上层传递可识别的错误。
        raise socket.gaierror

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr("app.domains.platform.services.oauth2_client.socket.getaddrinfo", unavailable)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(OAuth2Error, match="SSO_ENDPOINT_INVALID"):
        # 调用 _validate_https_url 完成当前阶段的外部交互或状态处理。
        OAuth2Client._validate_https_url("https://idp.example.com/token", "field")

    # 调用 create_pkce_pair 获取 (verifier, challenge)，供后续业务分支继续处理。
    verifier, challenge = OAuth2Client.create_pkce_pair()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(verifier) > 40 and len(challenge) == 43
    # 调用 authorization_url 获取 url，供后续业务分支继续处理。
    url = OAuth2Client(_config()).authorization_url(
        {"authorization_endpoint": "https://idp.example.com/authorize"},
        state="state",
        code_challenge=challenge,
        nonce="nonce",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "code_challenge_method=S256" in url and "state=state" in url


# 业务意图：验证 方法 test_resolve_metadata_discovery_and_config_failures 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_resolve_metadata_discovery_and_config_failures(allowed) -> None:
    """验证 方法 test_resolve_metadata_discovery_and_config_failures 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 metadata，作为当前流程的中间状态或输出数据。
    metadata = {
        "issuer": "https://idp.example.com/",
        "authorization_endpoint": "https://idp.example.com/authorize",
        "token_endpoint": "https://idp.example.com/token",
        "userinfo_endpoint": "https://idp.example.com/userinfo",
        "jwks_uri": "https://idp.example.com/jwks",
    }
    # 调用 resolve_metadata 获取 resolved，供后续业务分支继续处理。
    resolved = await OAuth2Client(_config()).resolve_metadata(_Client(gets=[_Response(metadata)]))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert resolved["token_endpoint"].endswith("/token")

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(OAuth2Error, match="SSO_DISCOVERY_INVALID"):
        # 调用 resolve_metadata 完成当前阶段的外部交互或状态处理。
        await OAuth2Client(_config()).resolve_metadata(
            _Client(gets=[_Response({**metadata, "issuer": "https://other.example.com"})])
        )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(OAuth2Error, match="SSO_DISCOVERY_FAILED"):
        # 调用 resolve_metadata 完成当前阶段的外部交互或状态处理。
        await OAuth2Client(_config()).resolve_metadata(_Client(gets=[_Response(ValueError("bad json"))]))
    # 调用 OAuth2Client 获取 incomplete，供后续业务分支继续处理。
    incomplete = OAuth2Client(
        _config(
            issuer_url=None,
            discovery_url=None,
            authorization_endpoint="https://idp.example.com/authorize",
            token_endpoint="https://idp.example.com/token",
        )
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(OAuth2Error, match="SSO_CONFIG_INCOMPLETE"):
        # 调用 resolve_metadata 完成当前阶段的外部交互或状态处理。
        await incomplete.resolve_metadata(_Client())


# 业务意图：验证员工 SSO 授权码换票及上游响应校验。
@pytest.mark.asyncio
async def test_token_exchange_and_response_validation(allowed) -> None:
    """验证员工 SSO 授权码换票、请求参数和上游响应校验。"""
    # 调用 OAuth2Client 获取 client，供后续业务分支继续处理。
    client = OAuth2Client(_config())
    # 准备 metadata，作为当前流程的中间状态或输出数据。
    metadata = {"token_endpoint": "https://idp.example.com/token"}
    # 调用 _Response 获取 response，供后续业务分支继续处理。
    response = _Response(
        {
            "access_token": "access",
            "refresh_token": "refresh",
            "id_token": "id",
            "expires_in": "60",
            "token_type": "Bearer",
        }
    )
    # 调用 _Client 获取 http，供后续业务分支继续处理。
    http = _Client(posts=[response])
    # 调用 exchange_code 获取 exchanged，供后续业务分支继续处理。
    exchanged = await client.exchange_code(http, metadata, code="code", code_verifier="verifier")
    # 授权码换票返回登录所需令牌，并按配置传递客户端凭据。
    assert exchanged.expires_in == 60 and exchanged.access_token == "access"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert http.calls[0][2]["data"]["client_secret"] == "secret"

    # 调用 _token_request 获取 invalid_expiry，供后续业务分支继续处理。
    invalid_expiry = await client._token_request(
        _Client(posts=[_Response({"access_token": "access", "expires_in": "bad"})]),
        metadata["token_endpoint"],
        {},
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert invalid_expiry.expires_in is None and invalid_expiry.token_type == "Bearer"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(OAuth2Error, match="OAUTH_TOKEN_EXCHANGE_FAILED"):
        # 调用 _token_request 完成当前阶段的外部交互或状态处理。
        await client._token_request(_Client(posts=[_Response({}, success=False)]), metadata["token_endpoint"], {})
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(OAuth2Error, match="OAUTH_UPSTREAM_RESPONSE_INVALID"):
        # 调用 _token_request 完成当前阶段的外部交互或状态处理。
        await client._token_request(_Client(posts=[_Response({"access_token": ""})]), metadata["token_endpoint"], {})
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(OAuth2Error, match="OAUTH_UPSTREAM_UNAVAILABLE"):
        # 调用 _token_request 完成当前阶段的外部交互或状态处理。
        await client._token_request(_Client(posts=[_Response(ValueError("bad"))]), metadata["token_endpoint"], {})


# 业务意图：验证 方法 test_identity_userinfo_and_id_token_validation 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_identity_userinfo_and_id_token_validation(allowed, monkeypatch: pytest.MonkeyPatch) -> None:
    """验证 方法 test_identity_userinfo_and_id_token_validation 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 OAuth2Client 获取 client，供后续业务分支继续处理。
    client = OAuth2Client(_config())
    # 准备 metadata，作为当前流程的中间状态或输出数据。
    metadata = {
        "issuer": "https://idp.example.com",
        "userinfo_endpoint": "https://idp.example.com/userinfo",
        "jwks_uri": "https://idp.example.com/jwks",
    }
    # 调用 OAuth2TokenSet 获取 tokens，供后续业务分支继续处理。
    tokens = OAuth2TokenSet("access", None, "id-token", 60, "Bearer", {})
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        client,
        "_validate_id_token",
        lambda *_a, **_k: _async_value({"sub": "subject", "email": "id@example.com"}),
    )
    # 调用 identity_from_tokens 获取 identity，供后续业务分支继续处理。
    identity = await client.identity_from_tokens(
        _Client(gets=[_Response({"sub": "subject", "name": "User"})]),
        metadata,
        tokens,
        nonce="nonce",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert identity.subject == "subject" and identity.email == "id@example.com"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(OAuth2Error, match="OAUTH_ID_TOKEN_INVALID"):
        # 调用 identity_from_tokens 完成当前阶段的外部交互或状态处理。
        await client.identity_from_tokens(_Client(gets=[_Response({"sub": "different"})]), metadata, tokens, nonce=None)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(OAuth2Error, match="OAUTH_USERINFO_FAILED"):
        # 调用 identity_from_tokens 完成当前阶段的外部交互或状态处理。
        await client.identity_from_tokens(_Client(gets=[_Response(ValueError("bad"))]), metadata, tokens, nonce=None)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(OAuth2Error, match="OAUTH_ID_TOKEN_INVALID"):
        # 调用 identity_from_tokens 完成当前阶段的外部交互或状态处理。
        await OAuth2Client(_config()).identity_from_tokens(
            _Client(),
            metadata,
            OAuth2TokenSet("access", None, None, 60, "Bearer", {}),
            nonce=None,
            fetch_userinfo=False,
        )

    # 调用 OAuth2Client 获取 real_client，供后续业务分支继续处理。
    real_client = OAuth2Client(_config())
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(jwt, "get_unverified_header", lambda _token: {"alg": "RS256", "kid": "k1"})
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(jwt.PyJWK, "from_dict", lambda _value: SimpleNamespace(key="key"))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        jwt,
        "decode",
        lambda *_a, **_k: {"sub": "subject", "nonce": "nonce"},
    )
    # 调用 _validate_id_token 获取 claims，供后续业务分支继续处理。
    claims = await real_client._validate_id_token(
        _Client(gets=[_Response({"keys": [{"kid": "k1"}]})]),
        metadata,
        "id-token",
        nonce="nonce",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert claims["sub"] == "subject"
    # 遍历 [({'keys': []}, {'alg': 'RS256', 'kid': 'missing'}), ({'keys': [{'kid':…，逐项执行当前集合的处理逻辑。
    for jwks, header in [
        ({"keys": []}, {"alg": "RS256", "kid": "missing"}),
        ({"keys": [{"kid": "k1"}]}, {"alg": "HS256", "kid": "k1"}),
    ]:
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        monkeypatch.setattr(jwt, "get_unverified_header", lambda _token, value=header: value)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(OAuth2Error, match="OAUTH_ID_TOKEN_INVALID"):
            # 调用 _validate_id_token 完成当前阶段的外部交互或状态处理。
            await real_client._validate_id_token(_Client(gets=[_Response(jwks)]), metadata, "id-token", nonce=None)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(OAuth2Error, match="OAUTH_ID_TOKEN_INVALID"):
        # 调用 _validate_id_token 完成当前阶段的外部交互或状态处理。
        await real_client._validate_id_token(_Client(), {}, "id-token", nonce=None)


# 业务意图：为测试场景构造 方法 _async_value 所需的输入、状态或替身。
async def _async_value(value):
    """为测试场景构造 方法 _async_value 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：验证 方法 test_oauth_http_client_is_redirect_safe 覆盖的业务场景、约束条件和异常边界。
def test_oauth_http_client_is_redirect_safe() -> None:
    """验证 方法 test_oauth_http_client_is_redirect_safe 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 oauth_http_client 获取 client，供后续业务分支继续处理。
    client = oauth_http_client(3)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert isinstance(client, httpx.AsyncClient)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not client.follow_redirects
