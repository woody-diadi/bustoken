"""覆盖测试模块 test be08 http transports 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_http_transports 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 asyncio 依赖，使 test_be08_http_transports 使用标准接口完成其职责
import asyncio

# 装配 UTC, datetime 依赖，使 test_be08_http_transports 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 socket 依赖，使 test_be08_http_transports 使用标准接口完成其职责
import socket

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_be08_http_transports 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.supply.quota_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.quota_runtime.contracts import (
    QuotaCredentialHandle,
    QuotaTransportError,
    QuotaTransportRequest,
    QuotaTransportSecurityError,
    QuotaTransportTimeoutError,
    QuotaTransportUnavailableError,
)

# 复用真实实现 app.domains.supply.quota_runtime.http_transport，避免在本模块复制其规则
from app.domains.supply.quota_runtime.http_transport import (
    HttpQuotaTransport,
    _json_object,
    _lookup_host_ips,
    _render_headers,
    _resolve_public_ips,
    _scope,
    normalize_outbound_proxy_url,
)


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 8, 12, tzinfo=UTC)


# 业务意图：验证 方法 test_quota_transport_pure_security_helpers 覆盖的业务场景、约束条件和异常边界。
def test_quota_transport_pure_security_helpers() -> None:
    """验证 方法 test_quota_transport_pure_security_helpers 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _scope("system").scope_key == "system"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _scope("enterprise:7").scope_key == "enterprise:7"
    # 遍历 ('', 'enterprise:0', 'org:7', 'enterprise:x')，逐项执行当前集合的处理逻辑。
    for invalid in ("", "enterprise:0", "org:7", "enterprise:x"):
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(QuotaTransportSecurityError):
            # 调用 _scope 完成当前阶段的外部交互或状态处理。
            _scope(invalid)

    # 调用 _render_headers 获取 api_headers，供后续业务分支继续处理。
    api_headers = _render_headers(
        {"X-Key": "{{credential.api_key}}"},
        external_account_id="acct",
        secret=bytearray(b"api-secret"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert api_headers["X-Key"] == "api-secret"
    # 调用 _render_headers 获取 duplicate_accept，供后续业务分支继续处理。
    duplicate_accept = _render_headers(
        {"accept": "first", "Accept": "second"},
        external_account_id="acct",
        secret=bytearray(b"api-secret"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert duplicate_accept["Accept"] == "second" and "accept" not in duplicate_accept
    # 遍历 [({1: 'bad'}, bytearray(b'key')), ({'X': '{{unknown}}'}, bytearray(b'ke…，逐项执行当前集合的处理逻辑。
    for templates, secret in [
        ({1: "bad"}, bytearray(b"key")),
        ({"X": "{{unknown}}"}, bytearray(b"key")),
        ({"Authorization": "Bearer {{credential.access_token}}"}, bytearray(b"key")),
        ({"X": "bad\nvalue"}, bytearray(b"key")),
        ({"X": "ok"}, bytearray(b"\xff")),
    ]:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(QuotaTransportSecurityError):
            # 调用 _render_headers 完成当前阶段的外部交互或状态处理。
            _render_headers(templates, external_account_id="acct", secret=secret)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert _json_object(b"") is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _json_object(b"bad") is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _json_object(b"[]") is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _json_object(b'{"ok":true}') == {"ok": True}


# 业务意图：验证 方法 test_public_ip_resolution_and_destination_validation 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_public_ip_resolution_and_destination_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    """验证 方法 test_public_ip_resolution_and_destination_validation 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await _resolve_public_ips("8.8.8.8") == {"8.8.8.8"}
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(QuotaTransportSecurityError):
        # 调用 _resolve_public_ips 完成当前阶段的外部交互或状态处理。
        await _resolve_public_ips("127.0.0.1")

    # 调用 get_running_loop 获取 loop，供后续业务分支继续处理。
    loop = asyncio.get_running_loop()

    # 业务意图：为测试场景构造 方法 public_info 所需的输入、状态或替身。
    async def public_info(*_args, **_kwargs):
        """为测试场景构造 方法 public_info 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("8.8.4.4", 0))]

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(loop, "getaddrinfo", public_info)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await _resolve_public_ips("api.example.test") == {"8.8.4.4"}

    # 业务意图：为测试场景构造 方法 unavailable 所需的输入、状态或替身。
    async def unavailable(*_args, **_kwargs):
        """为测试场景构造 方法 unavailable 所需的输入、状态或替身。"""
        # 显式终止当前流程并向上层传递可识别的错误。
        raise socket.gaierror

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(loop, "getaddrinfo", unavailable)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(QuotaTransportUnavailableError):
        # 调用 _resolve_public_ips 完成当前阶段的外部交互或状态处理。
        await _resolve_public_ips("missing.example.test")

    # 调用 HttpQuotaTransport 获取 transport，供后续业务分支继续处理。
    transport = HttpQuotaTransport(
        session_factory=lambda: None,
        key_provider=None,
        fingerprinter=None,
        operation_urls={"quota": "https://api.example.test/quota"},
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        "app.domains.supply.quota_runtime.http_transport._resolve_public_ips",
        lambda _host: _async_value({"8.8.4.4"}),
    )
    # 调用 _validate_destination 完成当前阶段的外部交互或状态处理。
    await transport._validate_destination("https://api.example.test/quota", ("8.8.4.4",), fixed=True)
    # 遍历 ('http://api.example.test/quota', 'https://user@api.example.test/quota'…，逐项执行当前集合的处理逻辑。
    for url in (
        "http://api.example.test/quota",
        "https://user@api.example.test/quota",
        "https://api.example.test/quota#fragment",
        "https://changed.example.test/quota",
    ):
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(QuotaTransportSecurityError):
            # 调用 _validate_destination 完成当前阶段的外部交互或状态处理。
            await transport._validate_destination(url, (), fixed=True)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(QuotaTransportSecurityError):
        # 调用 _validate_destination 完成当前阶段的外部交互或状态处理。
        await transport._validate_destination("https://api.example.test/quota", ("1.1.1.1",), fixed=True)


# 业务意图：为测试场景构造 方法 _async_value 所需的输入、状态或替身。
async def _async_value(value):
    """为测试场景构造 方法 _async_value 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：封装测试场景使用的类型 _Response 状态、数据或协议替身。
class _Response:
    """封装测试场景使用的类型 _Response 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, chunks=(b'{"ok":true}',), status=200):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.chunks，作为当前流程的中间状态或输出数据。
        self.chunks = chunks
        # 准备 self.status_code，作为当前流程的中间状态或输出数据。
        self.status_code = status
        # 准备 self.headers，作为当前流程的中间状态或输出数据。
        self.headers = {"content-type": "application/json", "authorization": "secret", "x-request-id": "r"}

    # 业务意图：为测试场景构造 方法 __aenter__ 所需的输入、状态或替身。
    async def __aenter__(self):
        """为测试场景构造 方法 __aenter__ 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 __aexit__ 所需的输入、状态或替身。
    async def __aexit__(self, *_args):
        """为测试场景构造 方法 __aexit__ 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False

    # 业务意图：为测试场景构造 方法 aiter_bytes 所需的输入、状态或替身。
    async def aiter_bytes(self):
        """为测试场景构造 方法 aiter_bytes 所需的输入、状态或替身。"""
        # 遍历 self.chunks，逐项执行当前集合的处理逻辑。
        for chunk in self.chunks:
            # 执行当前表达式，保持其副作用和初始化时序。
            yield chunk


# 业务意图：封装测试场景使用的类型 _HttpClient 状态、数据或协议替身。
class _HttpClient:
    """封装测试场景使用的类型 _HttpClient 状态、数据或协议替身。"""

    # 调用 _Response 获取 response，供后续业务分支继续处理。
    response = _Response()
    # 准备 error，作为当前流程的中间状态或输出数据。
    error = None
    # 准备 last_kwargs，作为当前流程的中间状态或输出数据。
    last_kwargs = None

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, **kwargs):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 type(self).last_kwargs，作为当前流程的中间状态或输出数据。
        type(self).last_kwargs = kwargs

    # 业务意图：为测试场景构造 方法 __aenter__ 所需的输入、状态或替身。
    async def __aenter__(self):
        """为测试场景构造 方法 __aenter__ 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 __aexit__ 所需的输入、状态或替身。
    async def __aexit__(self, *_args):
        """为测试场景构造 方法 __aexit__ 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False

    # 业务意图：为测试场景构造 方法 stream 所需的输入、状态或替身。
    def stream(self, *_args, **_kwargs):
        """为测试场景构造 方法 stream 所需的输入、状态或替身。"""
        # 根据 self.error 选择对应业务分支。
        if self.error:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise self.error("failure")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.response


# 业务意图：为测试场景构造 方法 _quota_request 所需的输入、状态或替身。
def _quota_request(**changes):
    """为测试场景构造 方法 _quota_request 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "operation": "quota",
        "method": "GET",
        "url": "https://api.example.test/quota",
        "account_id": 1,
        "external_account_id": "acct",
        "credential_handle": QuotaCredentialHandle("system", 2, "api_key", 1),
        "timeout_ms": 1000,
        "max_response_bytes": 100,
        "header_templates": {"X-Key": "{{credential.api_key}}"},
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(changes)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return QuotaTransportRequest(**values)


# 业务意图：验证 方法 test_quota_send_success_bounds_and_network_errors 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_quota_send_success_bounds_and_network_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    """验证 方法 test_quota_send_success_bounds_and_network_errors 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 HttpQuotaTransport 获取 transport，供后续业务分支继续处理。
    transport = HttpQuotaTransport(
        session_factory=lambda: None,
        key_provider=None,
        fingerprinter=None,
        operation_urls={"quota": "https://api.example.test/quota"},
    )
    # 调用 bytearray 获取 secret，供后续业务分支继续处理。
    secret = bytearray(b"api-secret")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    # The validation double must return the IPs now consumed by the real connection setup.
    monkeypatch.setattr(transport, "_validate_destination", lambda *_a, **_k: _async_value(("8.8.4.4",)))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(transport, "_resolve_secret", lambda _h: _async_value(secret))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr("app.domains.supply.quota_runtime.http_transport.httpx.AsyncClient", _HttpClient)
    # 调用 send 获取 response，供后续业务分支继续处理。
    response = await transport.send(_quota_request())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.payload == {"ok": True} and "authorization" not in response.headers
    # 保证内部不变量成立，避免无效状态继续传播。
    assert secret == bytearray()

    # 调用 _quota_request 获取 unsafe_redirect，供后续业务分支继续处理。
    unsafe_redirect = _quota_request()
    # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
    object.__setattr__(unsafe_redirect, "follow_redirects", True)
    # 遍历 (unsafe_redirect,)，逐项执行当前集合的处理逻辑。
    for request in (unsafe_redirect,):
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(QuotaTransportSecurityError):
            # 调用 send 完成当前阶段的外部交互或状态处理。
            await transport.send(request)

    # 调用 _Response 获取 _HttpClient.response，供后续业务分支继续处理。
    _HttpClient.response = _Response((b"too-large",))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(QuotaTransportError):
        # 调用 send 完成当前阶段的外部交互或状态处理。
        await transport.send(_quota_request(max_response_bytes=2))
    # 遍历 [(httpx.ReadTimeout, QuotaTransportTimeoutError), (httpx.ConnectError,…，逐项执行当前集合的处理逻辑。
    for error, expected in [
        (httpx.ReadTimeout, QuotaTransportTimeoutError),
        (httpx.ConnectError, QuotaTransportUnavailableError),
        (httpx.RemoteProtocolError, QuotaTransportUnavailableError),
    ]:
        # 准备 _HttpClient.error，作为当前流程的中间状态或输出数据。
        _HttpClient.error = error
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(expected):
            # 调用 send 完成当前阶段的外部交互或状态处理。
            await transport.send(_quota_request())
    # 准备 _HttpClient.error，作为当前流程的中间状态或输出数据。
    _HttpClient.error = None


# 业务意图：验证 方法 test_normalize_outbound_proxy_url_accepts_http_https_only 覆盖的业务场景、约束条件和异常边界。
def test_normalize_outbound_proxy_url_accepts_http_https_only() -> None:
    """验证 方法 test_normalize_outbound_proxy_url_accepts_http_https_only 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert normalize_outbound_proxy_url("") is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert normalize_outbound_proxy_url("  http://127.0.0.1:7890  ") == "http://127.0.0.1:7890"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="quota_source_outbound_proxy_invalid"):
        # 调用 normalize_outbound_proxy_url 完成当前阶段的外部交互或状态处理。
        normalize_outbound_proxy_url("socks5://127.0.0.1:7891")


# 业务意图：验证 方法 test_lookup_keeps_private_ips_for_validator 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_lookup_keeps_private_ips_for_validator() -> None:
    """验证 方法 test_lookup_keeps_private_ips_for_validator 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await _lookup_host_ips("127.0.0.1") == {"127.0.0.1"}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await _lookup_host_ips("198.18.0.182") == {"198.18.0.182"}
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(QuotaTransportSecurityError):
        # 调用 _resolve_public_ips 完成当前阶段的外部交互或状态处理。
        await _resolve_public_ips("198.18.0.182")


# 业务意图：验证 方法 test_outbound_proxy_skips_destination_dns 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_outbound_proxy_skips_destination_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    """验证 方法 test_outbound_proxy_skips_destination_dns 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 HttpQuotaTransport 获取 transport，供后续业务分支继续处理。
    transport = HttpQuotaTransport(
        session_factory=lambda: None,
        key_provider=None,
        fingerprinter=None,
        operation_urls={"quota": "https://api.example.test/quota"},
        outbound_proxy_url="http://127.0.0.1:7890",
    )

    # 业务意图：为测试场景构造 方法 fail_lookup 所需的输入、状态或替身。
    async def fail_lookup(_hostname: str):
        """为测试场景构造 方法 fail_lookup 所需的输入、状态或替身。"""
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AssertionError("destination DNS must not run when an outbound proxy is configured")

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        "app.domains.supply.quota_runtime.http_transport._resolve_public_ips",
        fail_lookup,
    )
    # 调用 _validate_destination 完成当前阶段的外部交互或状态处理。
    await transport._validate_destination("https://api.example.test/quota", (), fixed=True)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(QuotaTransportSecurityError):
        # 调用 _validate_destination 完成当前阶段的外部交互或状态处理。
        await transport._validate_destination("https://127.0.0.1/quota", (), fixed=False)


# 业务意图：验证 方法 test_quota_send_uses_configured_outbound_proxy 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_quota_send_uses_configured_outbound_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    """验证 方法 test_quota_send_uses_configured_outbound_proxy 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 HttpQuotaTransport 获取 transport，供后续业务分支继续处理。
    transport = HttpQuotaTransport(
        session_factory=lambda: None,
        key_provider=None,
        fingerprinter=None,
        operation_urls={"quota": "https://api.example.test/quota"},
        outbound_proxy_url="http://127.0.0.1:7890",
    )
    # 调用 bytearray 获取 secret，供后续业务分支继续处理。
    secret = bytearray(b"api-secret")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    # Proxy validation deliberately returns no locally pinned destination addresses.
    monkeypatch.setattr(transport, "_validate_destination", lambda *_a, **_k: _async_value(()))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(transport, "_resolve_secret", lambda _h: _async_value(secret))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr("app.domains.supply.quota_runtime.http_transport.httpx.AsyncClient", _HttpClient)
    # 准备 _HttpClient.error，作为当前流程的中间状态或输出数据。
    _HttpClient.error = None
    # 调用 _Response 获取 _HttpClient.response，供后续业务分支继续处理。
    _HttpClient.response = _Response()
    # 调用 send 完成当前阶段的外部交互或状态处理。
    await transport.send(_quota_request())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _HttpClient.last_kwargs["proxy"] == "http://127.0.0.1:7890"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _HttpClient.last_kwargs["trust_env"] is False
