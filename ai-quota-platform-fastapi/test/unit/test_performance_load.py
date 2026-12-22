"""Check real HTTP framing, content timing, and immutable demand accounting."""

# A small local TCP server isolates driver correctness from application and MySQL performance.
from __future__ import annotations

# 装配 asyncio 依赖，使 test_performance_load 使用标准接口完成其职责
import asyncio

# 装配 UTC, datetime, timedelta 依赖，使 test_performance_load 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 ipaddress 依赖，使 test_performance_load 使用标准接口完成其职责
import ipaddress

# 装配 json 依赖，使 test_performance_load 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_performance_load 使用标准接口完成其职责
from pathlib import Path

# 装配 ssl 依赖，使 test_performance_load 使用标准接口完成其职责
import ssl

# 依赖 cryptography 的正式接口处理加密材料与真实性校验
from cryptography import x509

# 依赖 cryptography 的正式接口处理加密材料与真实性校验
from cryptography.hazmat.primitives import hashes, serialization

# 依赖 cryptography 的正式接口处理加密材料与真实性校验
from cryptography.hazmat.primitives.asymmetric import ec

# 依赖 cryptography 的正式接口处理加密材料与真实性校验
from cryptography.x509.oid import NameOID

# 装配 pytest 依赖，使 test_performance_load 使用标准接口完成其职责
import pytest

# 复用真实实现 tools.performance_load，避免在本模块复制其规则
from tools.performance_load import consume_sse, execute, request_stream


@pytest.mark.asyncio
async def test_raw_headers_precede_content_and_chunked_eof() -> None:
    """HTTP header receipt must not be relabeled as first effective content."""

    # Deliberately fragment both transport chunks and SSE fields across writes.
    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        # 等待 reader.readuntil 完成 serve 此阶段的边界操作
        await reader.readuntil(b"\r\n\r\n")
        # Queue evidence comes from response headers; it must not reset the transport/content clock.
        writer.write(
            b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n"
            b"X-Bustoken-Input-Queued: 1\r\nX-Bustoken-Queue-Wait-Seconds: 0.001\r\n\r\n"
        )
        # 等待 writer.drain 完成 serve 此阶段的边界操作
        await writer.drain()
        # 等待 asyncio.sleep 完成 serve 此阶段的边界操作
        await asyncio.sleep(0.05)
        # 为 serve 准备 payload 场景数据
        payload = (
            b'data: {"choices":[{"delta":{"content":"ok"}}]}\n\n'
            b'data: {"choices":[{"finish_reason":"stop"}],"usage":'
            b'{"prompt_tokens":16,"completion_tokens":8,"total_tokens":24}}\n\n'
            b"data: [DONE]\n\n"
        )
        # 逐轮处理 payload，使 serve 按声明的范围推进
        for piece in (payload[:17], payload[17:]):
            # 通过 writer.write 交付 serve 的输出，使调用方或后续步骤取得结果
            writer.write(f"{len(piece):x}\r\n".encode() + piece + b"\r\n")
        # 通过 writer.write 交付 serve 的输出，使调用方或后续步骤取得结果
        writer.write(b"0\r\n\r\n")
        # 等待 writer.drain 完成 serve 此阶段的边界操作
        await writer.drain()
        # 完成 writer.close 的资源收尾，避免 serve 结束后继续占用该资源
        writer.close()
        # 等待 writer.wait_closed 完成 serve 此阶段的边界操作
        await writer.wait_closed()

    # 为 raw_headers_precede_content_and_chunked_eof 准备 server 场景数据
    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    # 把资源使用限定在 server 内，退出时交还上下文管理器收尾
    async with server:
        # 保留 result 的实际执行结果，供 raw_headers_precede_content_and_chunked_eof 核对行为
        result = await request_stream(
            f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}/v1", "synthetic", 1, 1, None
        )
    # 核对 result 满足 raw_headers_precede_content_and_chunked_eof 的预期契约
    assert result["strict_success"] and result["natural_eof"]
    # 核对 result 满足 raw_headers_precede_content_and_chunked_eof 的预期契约
    assert result["input_queued"] is True and result["queue_wait_seconds"] == 0.001
    # 核对 result 满足 raw_headers_precede_content_and_chunked_eof 的预期契约
    assert result["content_ttft_seconds"] > result["ttfb_seconds"] + 0.03
    # 核对 json.dumps、result 满足 raw_headers_precede_content_and_chunked_eof 的预期契约
    assert "synthetic" not in json.dumps(result)


def test_role_only_and_error_frames_are_not_content() -> None:
    """A role frame and terminal usage alone cannot produce a successful content latency."""
    # Sensitive bodies are consumed, but reports contain only the fixed protocol facts.
    row = {"content_events": 0}
    # 调用 consume_sse 完成 test_role_only_and_error_frames_are_not_content 此阶段的边界操作
    consume_sse(b'data: {"choices":[{"delta":{"role":"assistant"}}]}', row, 0.1)
    # 调用 consume_sse 完成 test_role_only_and_error_frames_are_not_content 此阶段的边界操作
    consume_sse(b'data: {"error":{"message":"private"}}', row, 0.2)
    # 核对 row 满足 role_only_and_error_frames_are_not_content 的预期契约
    assert row == {"content_events": 0, "stream_error": True}


@pytest.mark.parametrize("trusted", [True, False])
async def test_https_driver_requires_trusted_certificate(tmp_path: Path, trusted: bool) -> None:
    """A verified TLS stream retains natural EOF accounting; an untrusted server never counts as success."""
    # Generate a short-lived test-only certificate for the owned loopback endpoint, never a deployment key.
    key = ec.generate_private_key(ec.SECP256R1())
    # 为 https_driver_requires_trusted_certificate 准备 name 场景数据
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    # 为 https_driver_requires_trusted_certificate 准备 cert 场景数据
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(datetime.now(UTC) - timedelta(minutes=1))
        .not_valid_after(datetime.now(UTC) + timedelta(hours=1))
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
        .sign(key, hashes.SHA256())
    )
    # 为 https_driver_requires_trusted_certificate 准备 (certificate, private_key) 场景数据
    certificate, private_key = tmp_path / "test.crt", tmp_path / "test.key"
    # 通过 certificate.write_bytes 交付 test_https_driver_requires_trusted_certificate 的输出，使调用方或后续步骤取得结果
    certificate.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    # 通过 private_key.write_bytes 交付 test_https_driver_requires_trusted_certificate 的输出，使调用方或后续步骤取得结果
    private_key.write_bytes(
        key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    # 为 https_driver_requires_trusted_certificate 准备 server_context 场景数据
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    # 调用 server_context.load_cert_chain 完成 test_https_driver_requires_trusted_certificate 此阶段的边界操作
    server_context.load_cert_chain(certificate, private_key)
    # 为 https_driver_requires_trusted_certificate 准备 client_context 场景数据
    client_context = ssl.create_default_context(cafile=certificate) if trusted else ssl.create_default_context()

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """Return real SSE over TLS with an explicit HTTP EndOfMessage boundary."""
        # No application or database dependency is required to validate the driver's network evidence.
        await reader.readuntil(b"\r\n\r\n")
        # 为 serve 准备 payload 场景数据
        payload = (
            b'data: {"choices":[{"delta":{"content":"ok"}}]}\n\n'
            b'data: {"choices":[{"finish_reason":"stop"}],"usage":'
            b'{"prompt_tokens":16,"completion_tokens":8,"total_tokens":24}}\n\n'
            b"data: [DONE]\n\n"
        )
        # 通过 writer.write 交付 serve 的输出，使调用方或后续步骤取得结果
        writer.write(f"HTTP/1.1 200 OK\r\nContent-Length: {len(payload)}\r\n\r\n".encode() + payload)
        # 等待 writer.drain 完成 serve 此阶段的边界操作
        await writer.drain()
        # 完成 writer.close 的资源收尾，避免 serve 结束后继续占用该资源
        writer.close()
        # 等待 writer.wait_closed 完成 serve 此阶段的边界操作
        await writer.wait_closed()

    # 把资源使用限定在 await asyncio.start_server(serve, '127.0.0.1', 0,… 内，退出时交还上下文管理器收尾
    async with await asyncio.start_server(serve, "127.0.0.1", 0, ssl=server_context) as server:
        # 保留 result 的实际执行结果，供 https_driver_requires_trusted_certificate 核对行为
        result = await request_stream(
            f"https://127.0.0.1:{server.sockets[0].getsockname()[1]}/v1", "synthetic", 1, 1, None, client_context
        )
    # 核对 trusted、result 满足 https_driver_requires_trusted_certificate 的预期契约
    assert result["strict_success"] is trusted
    # 依据 trusted 区分处理路径，保证 test_https_driver_requires_trusted_certificate 只执行适用分支
    if trusted:
        # 核对 result 满足 https_driver_requires_trusted_certificate 的预期契约
        assert result["natural_eof"] and result["content_events"] == 1
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 result、result.get 满足 https_driver_requires_trusted_certificate 的预期契约
        assert result["error_type"] == "SSLCertVerificationError" and not result.get("natural_eof")


@pytest.mark.asyncio
async def test_continuous_boundary_keeps_inflight_slots(monkeypatch: pytest.MonkeyPatch) -> None:
    """The next phase must inherit occupied user slots instead of resetting capacity."""

    # All first-phase requests outlive the phase boundary; the sixth request must remain skipped.
    async def slow_request(*args: object) -> dict:
        # 等待 asyncio.sleep 完成 slow_request 此阶段的边界操作
        await asyncio.sleep(0.05)
        # 将 此分支约定的值 交还调用方，作为 slow_request 的处理结果
        return {"strict_success": True, "natural_eof": True, "status": 200}

    # 为 continuous_boundary_keeps_inflight_slots 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr("tools.performance_load.request_stream", slow_request)
    # 按此处筛选与映射规则准备 events，限定后续处理的数据范围
    events = [{"at_seconds": 0, "user": 0, "mixed_seconds": 1} for _ in range(5)]
    # 通过 events.append 维护 test_continuous_boundary_keeps_inflight_slots 的阶段集合，使后续成员处理基于最新状态
    events.append({"at_seconds": 0.02, "user": 0, "mixed_seconds": 1})
    # 为 continuous_boundary_keeps_inflight_slots 准备 run 场景数据
    run = {
        "run_id": "test",
        "seconds_per_step": 0.01,
        "users": [1, 2, 3],
        "model": "mixed",
        "event_hz": 1,
        "idempotency": "absent",
        "user_cap": 5,
        "trajectory": "continuous",
    }
    # 保留 result 的实际执行结果，供 continuous_boundary_keeps_inflight_slots 核对行为
    result = await execute(run, events, ["a", "b", "c"], "http://unused")
    # 核对 result 满足 continuous_boundary_keeps_inflight_slots 的预期契约
    assert (result["demand"], result["sent"], result["user_cap_skipped"]) == (6, 5, 1)
    # 核对 result 满足 continuous_boundary_keeps_inflight_slots 的预期契约
    assert result["phases"][2]["sent"] == 0
