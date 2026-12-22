"""CR-04: exercise real HTTPX connections while replacing only DNS and socket I/O."""

# Socket-boundary doubles keep DNS, credentials and remote services out of these regressions.
from __future__ import annotations

# 装配 Callable 依赖，使 test_quota_transport_ip_pinning 使用标准接口完成其职责
from collections.abc import Callable

# 装配 UTC, datetime, timedelta 依赖，使 test_quota_transport_ip_pinning 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Path 依赖，使 test_quota_transport_ip_pinning 使用标准接口完成其职责
from pathlib import Path

# 装配 ssl 依赖，使 test_quota_transport_ip_pinning 使用标准接口完成其职责
import ssl

# 装配 Any 依赖，使 test_quota_transport_ip_pinning 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_quota_transport_ip_pinning 使用标准接口完成其职责
from unittest.mock import AsyncMock

# HTTPX and HTTPCore retain their real request, pool, TLS and HTTP/1.1 orchestration.
from cryptography import x509

# 依赖 cryptography 的正式接口处理加密材料与真实性校验
from cryptography.hazmat.primitives import hashes, serialization

# 依赖 cryptography 的正式接口处理加密材料与真实性校验
from cryptography.hazmat.primitives.asymmetric import ec

# 依赖 cryptography 的正式接口处理加密材料与真实性校验
from cryptography.x509.oid import NameOID

# 装配 httpcore 依赖，使 test_quota_transport_ip_pinning 使用标准接口完成其职责
import httpcore

# 装配 AutoBackend 依赖，使 test_quota_transport_ip_pinning 使用标准接口完成其职责
from httpcore._backends.auto import AutoBackend

# 装配 AsyncNetworkStream 依赖，使 test_quota_transport_ip_pinning 使用标准接口完成其职责
from httpcore._backends.base import AsyncNetworkStream

# 装配 pytest 依赖，使 test_quota_transport_ip_pinning 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.supply.quota_runtime，避免在本模块复制其规则
from app.domains.supply.quota_runtime import http_transport

# 复用真实实现 app.domains.supply.quota_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.quota_runtime.contracts import (
    QuotaTransportRequest,
    QuotaTransportSecurityError,
    QuotaTransportTimeoutError,
    QuotaTransportUnavailableError,
)


class _Stream(AsyncNetworkStream):
    """Record TLS identity and wire bytes without opening a socket."""

    def __init__(self, *, proxy: bool = False) -> None:
        """Prepare one bounded quota response and an optional proxy CONNECT response."""
        # Separate tunnel and origin reads so the real proxy state machine performs both exchanges.
        body = b'{"remaining":7}'
        # 保留 response 的实际执行结果，供 __init__ 核对行为
        response = b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(body) + body
        # 保留 self.responses 的实际执行结果，供 __init__ 核对行为
        self.responses = ([b"HTTP/1.1 200 Connection Established\r\n\r\n"] if proxy else []) + [response]
        # 为 __init__ 准备 self.written 场景数据
        self.written = bytearray()
        # 为 __init__ 准备 self.closed 场景数据
        self.closed = False
        # 为 __init__ 准备 self.tls_names 场景数据
        self.tls_names: list[str | None] = []
        # 为 __init__ 准备 self.read_error 场景数据
        self.read_error: Exception | None = None
        # 为 __init__ 准备 self.tls_check 场景数据
        self.tls_check: Callable[[ssl.SSLContext, str | None], None] | None = None

    async def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
        """Deliver HTTP bytes or simulate a failure after dispatch."""
        # Read failures happen after request transmission and must never trigger IP fallback.
        if self.read_error is not None:
            # 终止 read 此条失败路径，将异常交给调用方决定后续处理
            raise self.read_error
        # 将 self.responses、self.responses.pop 交还调用方，作为 read 的处理结果
        return self.responses.pop(0) if self.responses else b""

    async def write(self, buffer: bytes, timeout: float | None = None) -> None:
        """Capture headers, target and body passed by the real HTTP encoder."""
        # Wire bytes expose Host rewriting and accidental duplicate dispatch.
        self.written.extend(buffer)

    async def aclose(self) -> None:
        """Record deterministic connection cleanup."""
        # The owning client's context must close the stream on success and failure.
        self.closed = True

    async def start_tls(
        self,
        ssl_context: ssl.SSLContext,
        server_hostname: str | None = None,
        timeout: float | None = None,
    ) -> AsyncNetworkStream:
        """Check the production TLS context and optionally run an in-memory handshake."""
        # Pinning TCP must not disable chain validation or verification of the original hostname.
        assert ssl_context.verify_mode == ssl.CERT_REQUIRED
        # 核对 ssl_context.check_hostname 满足 start_tls 的预期契约
        assert ssl_context.check_hostname is True
        # 通过 self.tls_names.append 维护 start_tls 的阶段集合，使后续成员处理基于最新状态
        self.tls_names.append(server_hostname)
        # 依据 self.tls_check 区分处理路径，保证 start_tls 只执行适用分支
        if self.tls_check is not None:
            # 调用 self.tls_check 完成 start_tls 此阶段的边界操作
            self.tls_check(ssl_context, server_hostname)
        # 将 self 交还调用方，作为 start_tls 的处理结果
        return self


class _NetworkProbe:
    """Observe actual connection arguments and provide controlled DNS answers."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, addresses: tuple[str, ...]) -> None:
        """Install request-local DNS and socket doubles."""
        # A later DNS answer is private, reproducing the premise of rebinding without network access.
        self.addresses = addresses
        # 为 __init__ 准备 self.resolutions 场景数据
        self.resolutions: list[str] = []
        # 为 __init__ 准备 self.connections 场景数据
        self.connections: list[tuple[str, int]] = []
        # 为 __init__ 准备 self.failures 场景数据
        self.failures: dict[str, Exception] = {}
        # 为 __init__ 准备 self.stream 场景数据
        self.stream = _Stream()

        async def lookup(hostname: str) -> set[str]:
            """Return public addresses once, then a malicious changed answer."""
            # Production public-address validation still processes these raw lookup results.
            self.resolutions.append(hostname)
            # 将 set、addresses、len、self.resolutions 交还调用方，作为 lookup 的处理结果
            return set(addresses) if len(self.resolutions) == 1 else {"127.0.0.1"}

        async def connect(
            _backend: AutoBackend,
            host: str,
            port: int,
            timeout: float | None = None,
            local_address: str | None = None,
            socket_options: Any = None,
        ) -> AsyncNetworkStream:
            """Stop at the network boundary and return only an in-memory stream."""
            # Record even unsafe destinations so a missing pin fails visibly without opening sockets.
            self.connections.append((host, port))
            # 用 host、self.failures 守住此处前置约束，不满足合法路径时立即拒绝继续
            if host in self.failures:
                # 终止 connect 此条失败路径，将异常交给调用方决定后续处理
                raise self.failures[host]
            # 将 self.stream 交还调用方，作为 connect 的处理结果
            return self.stream

        # Keep validation, HTTPX, its real transport, pool and TLS dispatch unchanged.
        monkeypatch.setattr(http_transport, "_lookup_host_ips", lookup)
        # 为 __init__ 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(AutoBackend, "connect_tcp", connect)


def _transport(*, proxy: str | None = None) -> http_transport.HttpQuotaTransport:
    """Construct the production quota transport without database credentials."""
    # A missing credential handle avoids Vault reads; the session factory must never be used.
    return http_transport.HttpQuotaTransport(
        session_factory=AsyncMock(),
        key_provider=None,
        fingerprinter=None,
        operation_urls={},
        outbound_proxy_url=proxy,
    )


def _request(
    *,
    url: str = "https://quota.example.test/quota?window=5h",
    approved_ips: tuple[str, ...] = (),
    method: str = "GET",
) -> QuotaTransportRequest:
    """Create a valid request that reaches destination validation and real HTTPX."""
    # Synthetic metadata contains no production credentials or business identifiers.
    return QuotaTransportRequest(
        operation="quota",
        method=method,
        url=url,
        account_id=1,
        external_account_id="test-account",
        credential_handle=None,
        timeout_ms=1000,
        max_response_bytes=100,
        approved_ips=approved_ips,
    )


@pytest.mark.parametrize("address", ["8.8.8.8", "2606:4700:4700::1111"])
@pytest.mark.parametrize("method", ["GET", "POST"])
@pytest.mark.parametrize("port", [443, 8443])
async def test_direct_connection_uses_validated_ip_and_original_https_identity(
    monkeypatch: pytest.MonkeyPatch, address: str, method: str, port: int
) -> None:
    """Pin IPv4/IPv6 while preserving the hostname, port, path and query."""
    # A changed second DNS answer must never participate in this connection.
    probe = _NetworkProbe(monkeypatch, (address,))
    # 为 direct_connection_uses_validated_ip_and_original_https_identity 准备 url 场景数据
    url = f"https://quota.example.test:{port}/quota?window=5h"
    # 保留 result 的实际执行结果，供 direct_connection_uses_validated_ip_and_original_https_identity 核对行为
    result = await _transport().send(_request(url=url, approved_ips=(address,), method=method))
    # These assertions run below the real client, so a domain URL without effective pinning fails.
    assert result.payload == {"remaining": 7}
    # 核对 probe.connections、address、port 满足 direct_connection_uses_validated_ip_and_original_https_identity 的预期契约
    assert probe.connections == [(address, port)]
    # 核对 probe.resolutions 满足 direct_connection_uses_validated_ip_and_original_https_identity 的预期契约
    assert probe.resolutions == ["quota.example.test"]
    # 核对 probe.stream.tls_names 满足 direct_connection_uses_validated_ip_and_original_https_identity 的预期契约
    assert probe.stream.tls_names == ["quota.example.test"]
    # 为 direct_connection_uses_validated_ip_and_original_https_identity 准备 authority 场景数据
    authority = "quota.example.test" + (f":{port}" if port != 443 else "")
    # 核对 probe.stream.written、JoinedStr.encode、authority 满足 direct_connection_uses_validated_ip_and_original_https_iden…
    assert f"Host: {authority}\r\n".encode() in probe.stream.written
    # 核对 probe.stream.written、JoinedStr.encode、method 满足 direct_connection_uses_validated_ip_and_original_https_identit…
    assert f"{method} /quota?window=5h HTTP/1.1\r\n".encode() in probe.stream.written
    # 核对 probe.stream.closed 满足 direct_connection_uses_validated_ip_and_original_https_identity 的预期契约
    assert probe.stream.closed


@pytest.mark.parametrize("connect_error", [httpcore.ConnectError, httpcore.ConnectTimeout])
async def test_connection_fallback_stays_inside_validated_addresses(
    monkeypatch: pytest.MonkeyPatch, connect_error: type[Exception]
) -> None:
    """Try another approved address only when the first connection cannot be established."""
    # Mixed address families retain failover without asking DNS for an unapproved destination.
    addresses = ("1.1.1.1", "2606:4700:4700::1111")
    # 为 connection_fallback_stays_inside_validated_addresses 准备 probe 场景数据
    probe = _NetworkProbe(monkeypatch, addresses)
    # 为 connection_fallback_stays_inside_validated_addresses 准备 probe.failures[addresses[0]] 场景数据
    probe.failures[addresses[0]] = connect_error("synthetic connect failure")
    # 保留 result 的实际执行结果，供 connection_fallback_stays_inside_validated_addresses 核对行为
    result = await _transport().send(_request(approved_ips=addresses))
    # The first failed connect sends no HTTP request; the successful address gets exactly one.
    assert result.payload == {"remaining": 7}
    # 核对 probe.connections、address、addresses 满足 connection_fallback_stays_inside_validated_addresses 的预期契约
    assert probe.connections == [(address, 443) for address in addresses]
    # 核对 probe.resolutions 满足 connection_fallback_stays_inside_validated_addresses 的预期契约
    assert probe.resolutions == ["quota.example.test"]
    # 核对 probe.stream.written.count 满足 connection_fallback_stays_inside_validated_addresses 的预期契约
    assert probe.stream.written.count(b"GET /quota?window=5h HTTP/1.1") == 1


async def test_all_connect_failures_never_fall_back_to_domain(monkeypatch: pytest.MonkeyPatch) -> None:
    """Return an unavailable result when every approved address refuses the connection."""
    # Failure exhaustion must not trigger an ordinary domain connection or refresh DNS.
    addresses = ("1.1.1.1", "8.8.8.8")
    # 为 all_connect_failures_never_fall_back_to_domain 准备 probe 场景数据
    probe = _NetworkProbe(monkeypatch, addresses)
    # 按此处筛选与映射规则准备 probe.failures，限定后续处理的数据范围
    probe.failures = {address: httpcore.ConnectError("synthetic refusal") for address in addresses}
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 all_connect_failures_never_fall_back_to_domain 通过
    with pytest.raises(QuotaTransportUnavailableError):
        # 等待 _transport(…).send 完成 test_all_connect_failures_never_fall_back_to_domain 此阶段的边界操作
        await _transport().send(_request(approved_ips=addresses))
    # 核对 probe.connections、address、addresses 满足 all_connect_failures_never_fall_back_to_domain 的预期契约
    assert probe.connections == [(address, 443) for address in addresses]
    # 核对 probe.resolutions 满足 all_connect_failures_never_fall_back_to_domain 的预期契约
    assert probe.resolutions == ["quota.example.test"]
    # 核对 probe.stream.written 满足 all_connect_failures_never_fall_back_to_domain 的预期契约
    assert not probe.stream.written


async def test_address_fallback_shares_original_connect_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    """Do not multiply the configured timeout by the number of approved addresses."""
    # Advance the transport clock only after the first failed connect consumes its budget.
    probe = _NetworkProbe(monkeypatch, ("1.1.1.1", "8.8.8.8"))
    # 为 address_fallback_shares_original_connect_timeout 准备 probe.failures['1.1.1.1'] 场景数据
    probe.failures["1.1.1.1"] = httpcore.ConnectTimeout("synthetic connect timeout")
    # 为 address_fallback_shares_original_connect_timeout 准备 ticks 场景数据
    ticks = iter((0.0, 0.0, 2.0))
    # 为 address_fallback_shares_original_connect_timeout 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(http_transport, "monotonic", lambda: next(ticks))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 address_fallback_shares_original_connect_timeout 通过
    with pytest.raises(QuotaTransportTimeoutError):
        # 等待 _transport(…).send 完成 test_address_fallback_shares_original_connect_timeout 此阶段的边界操作
        await _transport().send(_request())
    # 核对 probe.connections 满足 address_fallback_shares_original_connect_timeout 的预期契约
    assert probe.connections == [("1.1.1.1", 443)]
    # 核对 probe.stream.written 满足 address_fallback_shares_original_connect_timeout 的预期契约
    assert not probe.stream.written


@pytest.mark.parametrize("address", ["8.8.8.8", "2606:4700:4700::1111"])
async def test_public_literal_ip_retains_original_authority(monkeypatch: pytest.MonkeyPatch, address: str) -> None:
    """Keep valid IP-literal URLs usable, including IPv6 bracket syntax."""
    # A literal address remains its own TLS identity and must not acquire a domain fallback.
    probe = _NetworkProbe(monkeypatch, (address,))
    # 为 public_literal_ip_retains_original_authority 准备 authority 场景数据
    authority = f"[{address}]" if ":" in address else address
    # 保留 result 的实际执行结果，供 public_literal_ip_retains_original_authority 核对行为
    result = await _transport().send(_request(url=f"https://{authority}/quota"))
    # 核对 result.payload 满足 public_literal_ip_retains_original_authority 的预期契约
    assert result.payload == {"remaining": 7}
    # 核对 probe.connections、address 满足 public_literal_ip_retains_original_authority 的预期契约
    assert probe.connections == [(address, 443)]
    # 核对 probe.stream.tls_names、address 满足 public_literal_ip_retains_original_authority 的预期契约
    assert probe.stream.tls_names == [address]
    # 核对 probe.stream.written、JoinedStr.encode、authority 满足 public_literal_ip_retains_original_authority 的预期契约
    assert f"Host: {authority}\r\n".encode() in probe.stream.written


@pytest.mark.parametrize("addresses", [(), ("127.0.0.1",), ("10.0.0.1",), ("::1",), ("8.8.8.8", "10.0.0.1")])
async def test_unsafe_dns_is_rejected_before_credentials_or_connection(
    monkeypatch: pytest.MonkeyPatch, addresses: tuple[str, ...]
) -> None:
    """Reject empty, private and mixed public/private answers before reading credentials."""
    # Security checks remain real while a secret-read spy exposes incorrect ordering.
    probe = _NetworkProbe(monkeypatch, addresses)
    # 为 unsafe_dns_is_rejected_before_credentials_or_connection 准备 transport 场景数据
    transport = _transport()
    # 为 unsafe_dns_is_rejected_before_credentials_or_connection 准备 read_secret 场景数据
    read_secret = AsyncMock(return_value=bytearray(b"synthetic-secret"))
    # 为 unsafe_dns_is_rejected_before_credentials_or_connection 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(transport, "_resolve_secret", read_secret)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 unsafe_dns_is_rejected_before_credentials_or_connection 通过
    with pytest.raises(QuotaTransportSecurityError):
        # 等待 transport.send 完成 test_unsafe_dns_is_rejected_before_credentials_or_connection 此阶段的边界操作
        await transport.send(_request())
    # Neither credentials nor any connection are available to an unapproved destination.
    read_secret.assert_not_awaited()
    # 核对 probe.connections 满足 unsafe_dns_is_rejected_before_credentials_or_connection 的预期契约
    assert probe.connections == []


async def test_changed_public_answer_outside_approved_set_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reject a fresh public address when the source approved a different set."""
    # A public address is not sufficient when the earlier source validation froze another target.
    probe = _NetworkProbe(monkeypatch, ("1.1.1.1",))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 changed_public_answer_outside_approved_set_is_rejected 通过
    with pytest.raises(QuotaTransportSecurityError):
        # 等待 _transport(…).send 完成 test_changed_public_answer_outside_approved_set_is_rejected 此阶段的边界操作
        await _transport().send(_request(approved_ips=("8.8.8.8",)))
    # 核对 probe.connections 满足 changed_public_answer_outside_approved_set_is_rejected 的预期契约
    assert probe.connections == []


async def test_read_failure_does_not_repeat_a_dispatched_request(monkeypatch: pytest.MonkeyPatch) -> None:
    """Preserve failure and secret cleanup without trying another IP after transmission."""
    # A read failure cannot prove that a POST was never consumed by the upstream.
    probe = _NetworkProbe(monkeypatch, ("1.1.1.1", "8.8.8.8"))
    # 为 read_failure_does_not_repeat_a_dispatched_request 准备 probe.stream.read_error 场景数据
    probe.stream.read_error = httpcore.ReadError("synthetic response failure")
    # 为 read_failure_does_not_repeat_a_dispatched_request 准备 transport 场景数据
    transport = _transport()
    # 为 read_failure_does_not_repeat_a_dispatched_request 准备 secret 场景数据
    secret = bytearray(b"synthetic-secret")
    # 为 read_failure_does_not_repeat_a_dispatched_request 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(transport, "_resolve_secret", AsyncMock(return_value=secret))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 read_failure_does_not_repeat_a_dispatched_request 通过
    with pytest.raises(QuotaTransportUnavailableError):
        # 等待 transport.send 完成 test_read_failure_does_not_repeat_a_dispatched_request 此阶段的边界操作
        await transport.send(_request(method="POST"))
    # Exactly one endpoint receives the request and the existing finally block clears the secret.
    assert probe.connections == [("1.1.1.1", 443)]
    # 核对 probe.stream.written.count 满足 read_failure_does_not_repeat_a_dispatched_request 的预期契约
    assert probe.stream.written.count(b"POST /quota?window=5h HTTP/1.1") == 1
    # 核对 secret、bytearray 满足 read_failure_does_not_repeat_a_dispatched_request 的预期契约
    assert secret == bytearray()
    # 核对 probe.stream.closed 满足 read_failure_does_not_repeat_a_dispatched_request 的预期契约
    assert probe.stream.closed


async def test_configured_proxy_keeps_remote_resolution_and_original_connect_target(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise the real HTTP CONNECT path without applying direct-mode IP pinning."""
    # The socket double represents an explicitly configured trusted proxy, never a real local service.
    probe = _NetworkProbe(monkeypatch, ())
    # 为 configured_proxy_keeps_remote_resolution_and_original_connect_target 准备 probe.stream 场景数据
    probe.stream = _Stream(proxy=True)
    # 保留 result 的实际执行结果，供 configured_proxy_keeps_remote_resolution_and_original_connect_target 核对行为
    result = await _transport(proxy="http://127.0.0.1:7890").send(_request())
    # Only the proxy is connected locally; the original hostname stays in CONNECT, TLS and Host.
    assert result.payload == {"remaining": 7}
    # 核对 probe.connections 满足 configured_proxy_keeps_remote_resolution_and_original_connect_target 的预期契约
    assert probe.connections == [("127.0.0.1", 7890)]
    # 核对 probe.resolutions 满足 configured_proxy_keeps_remote_resolution_and_original_connect_target 的预期契约
    assert probe.resolutions == []
    # 核对 probe.stream.written 满足 configured_proxy_keeps_remote_resolution_and_original_connect_target 的预期契约
    assert b"CONNECT quota.example.test:443 HTTP/1.1\r\n" in probe.stream.written
    # 核对 probe.stream.written 满足 configured_proxy_keeps_remote_resolution_and_original_connect_target 的预期契约
    assert b"Host: quota.example.test\r\n" in probe.stream.written
    # 核对 probe.stream.tls_names 满足 configured_proxy_keeps_remote_resolution_and_original_connect_target 的预期契约
    assert probe.stream.tls_names == ["quota.example.test"]
    # 核对 probe.stream.closed 满足 configured_proxy_keeps_remote_resolution_and_original_connect_target 的预期契约
    assert probe.stream.closed


def _server_certificate(tmp_path: Path, hostname: str) -> tuple[ssl.SSLContext, str]:
    """Create a disposable certificate for an entirely in-memory TLS peer."""
    # This test-only identity is trusted explicitly below and never added to the machine's trust store.
    key = ec.generate_private_key(ec.SECP256R1())
    # 为 _server_certificate 准备 name 场景数据
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, hostname)])
    # 为 now 捕获时间基准，后续时间比较复用这一时点
    now = datetime.now(UTC)
    # 为 _server_certificate 准备 certificate 场景数据
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(hostname)]), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    # SSLContext loads key material from pytest's temporary directory, never from production secrets.
    certificate_pem = certificate.public_bytes(serialization.Encoding.PEM)
    # 为 _server_certificate 准备 (certificate_path, key_path) 场景数据
    certificate_path, key_path = tmp_path / "peer.pem", tmp_path / "peer.key"
    # 通过 certificate_path.write_bytes 交付 _server_certificate 的输出，使调用方或后续步骤取得结果
    certificate_path.write_bytes(certificate_pem)
    # 通过 key_path.write_bytes 交付 _server_certificate 的输出，使调用方或后续步骤取得结果
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    # 为 _server_certificate 准备 server_context 场景数据
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    # 调用 server_context.load_cert_chain 完成 _server_certificate 此阶段的边界操作
    server_context.load_cert_chain(certificate_path, key_path)
    # 将 server_context、certificate_pem.decode 交还调用方，作为 _server_certificate 的处理结果
    return server_context, certificate_pem.decode("ascii")


def _tls_handshake(
    client_context: ssl.SSLContext,
    server_context: ssl.SSLContext,
    hostname: str | None,
    certificate_pem: str,
) -> None:
    """Let OpenSSL verify a real peer certificate with no sockets or external trust changes."""
    # Trust this peer's test CA while preserving production hostname and chain-verification flags.
    client_context.load_verify_locations(cadata=certificate_pem)
    # 按此处筛选与映射规则准备 (client_in, client_out, server_in, server_out)，限定后续处理的数据范围
    client_in, client_out, server_in, server_out = (ssl.MemoryBIO() for _ in range(4))
    # 为 _tls_handshake 准备 client 场景数据
    client = client_context.wrap_bio(client_in, client_out, server_hostname=hostname)
    # 为 _tls_handshake 准备 server 场景数据
    server = server_context.wrap_bio(server_in, server_out, server_side=True)
    # 为 _tls_handshake 准备 client_done, server_done 场景数据
    client_done = server_done = False
    # 逐轮处理 range，使 _tls_handshake 按声明的范围推进
    for _ in range(10):
        # Exchange only TLS handshake records; a mismatch must fail before any HTTP headers are written.
        try:
            # 调用 client.do_handshake 完成 _tls_handshake 此阶段的边界操作
            client.do_handshake()
            # 为 _tls_handshake 准备 client_done 场景数据
            client_done = True
        # 捕获此处列出的异常，按该分支的规则处理失败
        except ssl.SSLWantReadError:
            # 此分支无需额外操作，保留合法的空语句体
            pass
        # 捕获此处列出的异常，按该分支的规则处理失败
        except ssl.SSLCertVerificationError as error:
            # Model the network backend's real TLS-error mapping without inventing a verification result.
            raise httpcore.ConnectError("certificate verification failed") from error
        # 通过 server_in.write 交付 _tls_handshake 的输出，使调用方或后续步骤取得结果
        server_in.write(client_out.read())
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 调用 server.do_handshake 完成 _tls_handshake 此阶段的边界操作
            server.do_handshake()
            # 为 _tls_handshake 准备 server_done 场景数据
            server_done = True
        # 捕获此处列出的异常，按该分支的规则处理失败
        except ssl.SSLWantReadError:
            # 此分支无需额外操作，保留合法的空语句体
            pass
        # 通过 client_in.write 交付 _tls_handshake 的输出，使调用方或后续步骤取得结果
        client_in.write(server_out.read())
        # 根据 client_done、server_done 识别可提前完成的路径，避免继续执行后续步骤
        if client_done and server_done:
            # 在 _tls_handshake 此路径结束处理，避免落入后续不适用的操作
            return
    # A bounded loop prevents a broken test peer from hanging the regression suite.
    raise AssertionError("in-memory TLS handshake did not finish")


@pytest.mark.parametrize("valid_hostname", [True, False])
async def test_real_tls_verifies_original_domain_before_sending_http(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, valid_hostname: bool
) -> None:
    """Accept the original domain's certificate and reject a trusted certificate for another domain."""
    # DNS pinning changes only TCP: certificate matching and actual TLS SNI still use the domain.
    probe = _NetworkProbe(monkeypatch, ("8.8.8.8",))
    # 为 real_tls_verifies_original_domain_before_sending_http 准备 certificate_host 场景数据
    certificate_host = "quota.example.test" if valid_hostname else "unrelated.example.test"
    # 为 real_tls_verifies_original_domain_before_sending_http 准备 (server_context, certificate_pem) 场景数据
    server_context, certificate_pem = _server_certificate(tmp_path, certificate_host)
    # 保留 observed_sni 的实际执行结果，供 real_tls_verifies_original_domain_before_sending_http 核对行为
    observed_sni: list[str | None] = []
    # 调用 server_context.set_servername_callback 完成 test_real_tls_verifies_original_domain_before_sending_http 此阶段的边界操作
    server_context.set_servername_callback(lambda _socket, hostname, _context: observed_sni.append(hostname))
    # 为 test_real_tls_verifies_original_domain_before_sending_http 绑定 probe.stream.tls_check 回调，使后续调用复用同一处理规则
    probe.stream.tls_check = lambda context, hostname: _tls_handshake(
        context, server_context, hostname, certificate_pem
    )
    # 依据 valid_hostname 区分处理路径，保证 test_real_tls_verifies_original_domain_before_sending_http 只执行适用分支
    if valid_hostname:
        # Successful TLS permits the real HTTP encoder to send the quota request.
        result = await _transport().send(_request())
        # 核对 result.payload 满足 real_tls_verifies_original_domain_before_sending_http 的预期契约
        assert result.payload == {"remaining": 7}
        # 核对 probe.stream.written 满足 real_tls_verifies_original_domain_before_sending_http 的预期契约
        assert b"Host: quota.example.test\r\n" in probe.stream.written
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # Even a trusted peer is refused when its certificate does not identify the original domain.
        with pytest.raises(QuotaTransportUnavailableError):
            # 等待 _transport(…).send 完成 test_real_tls_verifies_original_domain_before_sending_http 此阶段的边界操作
            await _transport().send(_request())
        # 核对 probe.stream.written 满足 real_tls_verifies_original_domain_before_sending_http 的预期契约
        assert not probe.stream.written
    # 核对 probe.connections 满足 real_tls_verifies_original_domain_before_sending_http 的预期契约
    assert probe.connections == [("8.8.8.8", 443)]
    # 核对 observed_sni 满足 real_tls_verifies_original_domain_before_sending_http 的预期契约
    assert observed_sni == ["quota.example.test"]
