"""Exercise actual proxy HTTP input with isolated runtime and upstream substitutes."""

# Real FastAPI routing/JSON decoding remains in the test; no production services are contacted.
import json

# 装配 SimpleNamespace 依赖，使 test_gateway_protocol_payload 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_gateway_protocol_payload 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_gateway_protocol_payload 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_gateway_protocol_payload 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import proxy_api

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import outbound_payload_hash, request_payload_hash


# All supported proxy protocols must share finite-number validation and preserve their error envelope.
PROTOCOL_CASES = [
    ("/v1/chat/completions", {"model": "audit", "messages": []}, {"Authorization": "Bearer test-key"}),
    ("/v1/responses", {"model": "audit", "input": "hello"}, {"Authorization": "Bearer test-key"}),
    (
        "/v1/messages",
        {"model": "audit", "messages": [], "max_tokens": 8},
        {"x-api-key": "test-key", "anthropic-version": "2023-06-01"},
    ),
]


# Raw JSON literals cover non-standard constants and valid exponent syntax overflowing to infinity.
@pytest.mark.parametrize(("path", "base", "headers"), PROTOCOL_CASES)
@pytest.mark.parametrize("literal", ["NaN", "Infinity", "-Infinity", "1e309", "-1e309"])
async def test_nonfinite_http_input_rejected_before_runtime(
    monkeypatch: pytest.MonkeyPatch, path: str, base: dict[str, Any], headers: dict[str, str], literal: str
) -> None:
    """Return a protocol 400 before authentication/runtime resources or upstream work."""
    # Only the real router is mounted; constructing production runtime must never be reached.
    app = FastAPI()
    # 调用 app.include_router 完成 test_nonfinite_http_input_rejected_before_runtime 此阶段的边界操作
    app.include_router(proxy_api.router)
    # 为 nonfinite_http_input_rejected_before_runtime 准备 runtime 场景数据
    runtime = AsyncMock(side_effect=AssertionError("invalid input reached runtime"))
    # 为 nonfinite_http_input_rejected_before_runtime 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "build_runtime", runtime)
    # 为 nonfinite_http_input_rejected_before_runtime 准备 raw 场景数据
    raw = json.dumps(base)[:-1] + ', "private-marker":{"values":[' + literal + "]}}"
    # Send bytes because compliant HTTP client JSON encoders already reject NaN/Infinity.
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 保留 response 的实际执行结果，供 nonfinite_http_input_rejected_before_runtime 核对行为
        response = await client.post(path, content=raw, headers={**headers, "Content-Type": "application/json"})
    # 核对 response.status_code 满足 nonfinite_http_input_rejected_before_runtime 的预期契约
    assert response.status_code == 400
    # 核对 response.json 满足 nonfinite_http_input_rejected_before_runtime 的预期契约
    assert response.json()["error"]["code"] == "invalid_request_body"
    # 核对 response.headers 满足 nonfinite_http_input_rejected_before_runtime 的预期契约
    assert response.headers["X-Bustoken-Accounting-Version"] == "1"
    # 核对 response.text 满足 nonfinite_http_input_rejected_before_runtime 的预期契约
    assert "private-marker" not in response.text
    # 核对 nonfinite_http_input_rejected_before_runtime 的调用或失败契约，防止仅返回成功而漏验副作用
    runtime.assert_not_awaited()
    # Anthropic's top-level error type is part of its client compatibility contract.
    if path == "/v1/messages":
        # 核对 response.json 满足 nonfinite_http_input_rejected_before_runtime 的预期契约
        assert response.json()["type"] == "error"


@pytest.mark.parametrize(("path", "base", "headers"), PROTOCOL_CASES)
async def test_finite_http_payload_reaches_both_digests_unchanged(
    monkeypatch: pytest.MonkeyPatch, path: str, base: dict[str, Any], headers: dict[str, str]
) -> None:
    """Exercise request decoding and both production digest functions with finite decimals."""
    # The substitute owns only external execution; actual payload parsers and hashes remain real.
    payload = {**base, "temperature": 0.7, "top_p": 0.9, "metadata": {"values": [0.25]}}
    # 为 finite_http_payload_reaches_both_digests_unchanged 准备 seen 场景数据
    seen: list[dict[str, Any]] = []

    async def handle_non_stream(**kwargs: Any) -> SimpleNamespace:
        """Capture the parsed request and perform both real digest computations."""
        # Preserve numeric types and verify route-specific provider model rewriting before outbound hashing.
        body = kwargs["body"]
        # 通过 seen.append 维护 handle_non_stream 的阶段集合，使后续成员处理基于最新状态
        seen.append(body)
        # 为 handle_non_stream 准备 incoming 场景数据
        incoming = request_payload_hash(body)
        # 为 handle_non_stream 准备 outgoing 场景数据
        outgoing = outbound_payload_hash({**body, "model": "provider-model"})
        # 将 SimpleNamespace、incoming、outgoing 交还调用方，作为 handle_non_stream 的处理结果
        return SimpleNamespace(
            data={"id": "result", "input_hash": incoming, "output_hash": outgoing}, status_code=200, headers={}
        )

    # Replace runtime construction rather than touching the database/session configuration.
    app = FastAPI()
    # 调用 app.include_router 完成 test_finite_http_payload_reaches_both_digests_unchanged 此阶段的边界操作
    app.include_router(proxy_api.router)
    # 为 finite_http_payload_reaches_both_digests_unchanged 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "build_runtime", AsyncMock(return_value={}))
    # 为 finite_http_payload_reaches_both_digests_unchanged 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        proxy_api, "GatewayOrchestrator", lambda _: SimpleNamespace(handle_non_stream=handle_non_stream)
    )
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=app), bas… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 保留 response 的实际执行结果，供 finite_http_payload_reaches_both_digests_unchanged 核对行为
        response = await client.post(path, json=payload, headers=headers)
    # 核对 response.status_code 满足 finite_http_payload_reaches_both_digests_unchanged 的预期契约
    assert response.status_code == 200
    # 核对 isinstance、float、seen 满足 finite_http_payload_reaches_both_digests_unchanged 的预期契约
    assert seen[0]["temperature"] == 0.7 and isinstance(seen[0]["temperature"], float)
    # 核对 seen 满足 finite_http_payload_reaches_both_digests_unchanged 的预期契约
    assert seen[0]["top_p"] == 0.9
    # 核对 seen 满足 finite_http_payload_reaches_both_digests_unchanged 的预期契约
    assert seen[0]["metadata"] == {"values": [0.25]}
    # 核对 len、response.json 满足 finite_http_payload_reaches_both_digests_unchanged 的预期契约
    assert len(response.json()["input_hash"]) == len(response.json()["output_hash"]) == 64
