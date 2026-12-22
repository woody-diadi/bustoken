"""Verify stream types at the real HTTP boundary without opening runtime resources."""

# Keep HTTP decoding, protocol envelopes, SSE rendering and payload digests real.
from collections.abc import AsyncIterator

# 装配 deepcopy 依赖，使 test_gateway_stream_boundary 使用标准接口完成其职责
from copy import deepcopy

# 装配 SimpleNamespace 依赖，使 test_gateway_stream_boundary 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_gateway_stream_boundary 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock, Mock 依赖，使 test_gateway_stream_boundary 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_gateway_stream_boundary 使用标准接口完成其职责
import pytest

# 复用真实实现 app.core.response，避免在本模块复制其规则
from app.core.response import _current_language

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import proxy_api

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import outbound_payload_hash, request_payload_hash

# 复用真实实现 app.domains.accounting.upstream_http，避免在本模块复制其规则
from app.domains.accounting.upstream_http import adapt_outbound_body


# Each protocol keeps its existing required fields and authentication headers.
PROTOCOL_CASES = [
    pytest.param(
        "/v1/chat/completions",
        "openai_chat",
        {"model": "audit", "messages": []},
        {"Authorization": "Bearer test-key"},
        id="chat",
    ),
    pytest.param(
        "/v1/responses",
        "openai_responses",
        {"model": "audit", "input": "hello"},
        {"Authorization": "Bearer test-key"},
        id="responses",
    ),
    pytest.param(
        "/v1/messages",
        "anthropic_messages",
        {"model": "audit", "messages": [], "max_tokens": 8},
        {"x-api-key": "test-key", "anthropic-version": "2023-06-01"},
        id="anthropic",
    ),
]

# Include both truthy and falsy values: neither Python truthiness nor equality to bool is valid input checking.
INVALID_STREAM_CASES = [
    pytest.param("", id="empty_text"),
    pytest.param("false", id="false_text"),
    pytest.param("true", id="true_text"),
    pytest.param("0", id="zero_text"),
    pytest.param("1", id="one_text"),
    pytest.param("null", id="null_text"),
    pytest.param(" ", id="blank_text"),
    pytest.param("private-stream-marker", id="private_text"),
    pytest.param(0, id="zero_integer"),
    pytest.param(1, id="one_integer"),
    pytest.param(-1, id="negative_integer"),
    pytest.param(0.0, id="zero_float"),
    pytest.param(1.0, id="one_float"),
    pytest.param(0.5, id="fraction"),
    pytest.param([], id="empty_array"),
    pytest.param([False], id="array"),
    pytest.param({}, id="empty_object"),
    pytest.param({"private-stream-marker": False}, id="object"),
]

# Assert actual translated copy rather than accepting an untranslated error-code fallback.
ERROR_MESSAGES = {
    "en": "stream must be a boolean or null; omitted or null selects a non-streaming response.",
    "zh-CN": "stream 必须是布尔值或 null；省略或 null 表示非流式请求。",
}


@pytest.mark.parametrize(("path", "protocol", "base", "headers"), PROTOCOL_CASES)
@pytest.mark.parametrize("value", INVALID_STREAM_CASES)
@pytest.mark.parametrize("language", ["en", "zh-CN"])
async def test_invalid_stream_rejected_before_runtime(
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    protocol: str,
    base: dict[str, Any],
    headers: dict[str, str],
    value: Any,
    language: str,
) -> None:
    """Reject wrong JSON types with a localized protocol 400 before admission or upstream work."""
    # Mount the actual router; any attempt to construct runtime dependencies makes this test fail.
    app = FastAPI()
    # 调用 app.include_router 完成 test_invalid_stream_rejected_before_runtime 此阶段的边界操作
    app.include_router(proxy_api.router)
    # 为 invalid_stream_rejected_before_runtime 准备 runtime 场景数据
    runtime = AsyncMock(side_effect=AssertionError("invalid stream reached runtime"))
    # 为 invalid_stream_rejected_before_runtime 准备 gateway_factory 场景数据
    gateway_factory = Mock(side_effect=AssertionError("invalid stream reached admission"))
    # 为 invalid_stream_rejected_before_runtime 准备 audit 场景数据
    audit = AsyncMock()
    # 为 invalid_stream_rejected_before_runtime 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "build_runtime", runtime)
    # 为 invalid_stream_rejected_before_runtime 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "GatewayOrchestrator", gateway_factory)
    # 为 invalid_stream_rejected_before_runtime 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api.request_audit, "emit", audit)

    # Isolate the language context so parameterized cases cannot leak their locale to other tests.
    token = _current_language.set(language)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=app), bas… 内，退出时交还上下文管理器收尾
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 保留 response 的实际执行结果，供 invalid_stream_rejected_before_runtime 核对行为
            response = await client.post(path, json={**base, "stream": value}, headers=headers)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 _current_language.reset 完成 test_invalid_stream_rejected_before_runtime 此阶段的边界操作
        _current_language.reset(token)

    # The error body keeps protocol shape and never echoes the rejected value or credential.
    assert response.status_code == 400
    # 为 invalid_stream_rejected_before_runtime 准备 content 场景数据
    content = response.json()
    # 核对 content、ERROR_MESSAGES、language、protocol 满足 invalid_stream_rejected_before_runtime 的预期契约
    assert content["error"] == {
        "code": "stream_invalid",
        "message": ERROR_MESSAGES[language],
        "type": "api_error" if protocol == "anthropic_messages" else "gateway_error",
    }
    # 核对 protocol、content.get 满足 invalid_stream_rejected_before_runtime 的预期契约
    assert (content.get("type") == "error") is (protocol == "anthropic_messages")
    # 核对 response.headers[索引].startswith、response.headers 满足 invalid_stream_rejected_before_runtime 的预期契约
    assert response.headers["content-type"].startswith("application/json")
    # 核对 response.headers 满足 invalid_stream_rejected_before_runtime 的预期契约
    assert response.headers["X-Bustoken-Accounting-Version"] == "1"
    # 核对 response.text 满足 invalid_stream_rejected_before_runtime 的预期契约
    assert "private-stream-marker" not in response.text and "test-key" not in response.text
    # 核对 invalid_stream_rejected_before_runtime 的调用或失败契约，防止仅返回成功而漏验副作用
    runtime.assert_not_awaited()
    # 核对 invalid_stream_rejected_before_runtime 的调用或失败契约，防止仅返回成功而漏验副作用
    gateway_factory.assert_not_called()
    # 核对 call.kwargs、audit.await_args_list 满足 invalid_stream_rejected_before_runtime 的预期契约
    assert [call.kwargs for call in audit.await_args_list] == [
        {"stage": "credentials"},
        {"stage": "body"},
        {"reason": "stream_invalid"},
    ]


async def _stream_bytes() -> AsyncIterator[bytes]:
    """Return one deterministic event through the production SSE response wrapper."""
    # The fake owns only the external provider, while the route still consumes and renders the stream.
    yield b'data: {"id":"f13-stream"}\n\n'


@pytest.mark.parametrize(("path", "protocol", "base", "headers"), PROTOCOL_CASES)
@pytest.mark.parametrize(
    ("stream_fields", "streaming"),
    [
        pytest.param({}, False, id="missing"),
        pytest.param({"stream": None}, False, id="null"),
        pytest.param({"stream": False}, False, id="false"),
        pytest.param({"stream": True}, True, id="true"),
    ],
)
async def test_valid_stream_preserves_dispatch_audit_and_request_identity(
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    protocol: str,
    base: dict[str, Any],
    headers: dict[str, str],
    stream_fields: dict[str, Any],
    streaming: bool,
) -> None:
    """Preserve omitted/null/boolean bodies and send the same boolean to routing and audit."""
    # Runtime and provider work are substitutes; float parameters protect the earlier F01 digest contract.
    payload = {**base, **stream_fields, "temperature": 0.7, "metadata": {"value": None}}
    # 为 valid_stream_preserves_dispatch_audit_and_request_identity 准备 expected 场景数据
    expected = deepcopy(payload)
    # 依据 protocol 区分处理路径，保证 test_valid_stream_preserves_dispatch_audit_and_request_identity 只执行适用分支
    if protocol == "anthropic_messages":
        # 为 valid_stream_preserves_dispatch_audit_and_request_identity 准备 expected['anthropic_version'] 场景数据
        expected["anthropic_version"] = headers["anthropic-version"]
    # 为 valid_stream_preserves_dispatch_audit_and_request_identity 准备 runtime 场景数据
    runtime = AsyncMock(return_value={})
    # 为 valid_stream_preserves_dispatch_audit_and_request_identity 准备 gateway 场景数据
    gateway = SimpleNamespace(
        handle_non_stream=AsyncMock(return_value=SimpleNamespace(data={"id": "f13-json"}, status_code=200, headers={})),
        open_stream=AsyncMock(return_value=SimpleNamespace(iter_bytes=_stream_bytes)),
    )
    # 为 valid_stream_preserves_dispatch_audit_and_request_identity 准备 gateway_factory 场景数据
    gateway_factory = Mock(return_value=gateway)
    # 为 valid_stream_preserves_dispatch_audit_and_request_identity 准备 audit 场景数据
    audit = AsyncMock()
    # 为 valid_stream_preserves_dispatch_audit_and_request_identity 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "build_runtime", runtime)
    # 为 valid_stream_preserves_dispatch_audit_and_request_identity 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "GatewayOrchestrator", gateway_factory)
    # 为 valid_stream_preserves_dispatch_audit_and_request_identity 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api.request_audit, "emit", audit)
    # 为 valid_stream_preserves_dispatch_audit_and_request_identity 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 test_valid_stream_preserves_dispatch_audit_and_request_identity 此阶段的边界操作
    app.include_router(proxy_api.router)

    # Send actual JSON through the route and retain the original idempotency header.
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 保留 response 的实际执行结果，供 valid_stream_preserves_dispatch_audit_and_request_identity 核对行为
        response = await client.post(path, json=payload, headers={**headers, "Idempotency-Key": "f13-retry"})
    # 核对 response.status_code 满足 valid_stream_preserves_dispatch_audit_and_request_identity 的预期契约
    assert response.status_code == 200
    # 核对 response.headers 满足 valid_stream_preserves_dispatch_audit_and_request_identity 的预期契约
    assert response.headers["X-Bustoken-Accounting-Version"] == "1"
    # 核对 valid_stream_preserves_dispatch_audit_and_request_identity 的调用或失败契约，防止仅返回成功而漏验副作用
    runtime.assert_awaited_once()
    # 核对 valid_stream_preserves_dispatch_audit_and_request_identity 的调用或失败契约，防止仅返回成功而漏验副作用
    gateway_factory.assert_called_once_with({})
    # 为 valid_stream_preserves_dispatch_audit_and_request_identity 准备 selected 场景数据
    selected = gateway.open_stream if streaming else gateway.handle_non_stream
    # 为 valid_stream_preserves_dispatch_audit_and_request_identity 准备 rejected 场景数据
    rejected = gateway.handle_non_stream if streaming else gateway.open_stream
    # 核对 valid_stream_preserves_dispatch_audit_and_request_identity 的调用或失败契约，防止仅返回成功而漏验副作用
    selected.assert_awaited_once()
    # 核对 valid_stream_preserves_dispatch_audit_and_request_identity 的调用或失败契约，防止仅返回成功而漏验副作用
    rejected.assert_not_awaited()
    # 核对 protocol、selected.await_args.kwargs 满足 valid_stream_preserves_dispatch_audit_and_request_identity 的预期契约
    assert selected.await_args.kwargs["protocol"] == protocol
    # 核对 selected.await_args.kwargs 满足 valid_stream_preserves_dispatch_audit_and_request_identity 的预期契约
    assert selected.await_args.kwargs["idempotency_key"] == "f13-retry"
    # 核对 call.kwargs、audit.await_args_list、streaming、call.kwargs.get 满足 valid_stream_preserves_dispatch_audit_and_reque…
    assert [call.kwargs for call in audit.await_args_list if call.kwargs.get("stage") == "runtime"] == [
        {"stage": "runtime", "request_model": "audit", "streaming": streaming}
    ]

    # Null must not become false and an omitted field must not be inserted before request hashing.
    body = selected.await_args.kwargs["body"]
    # 核对 body、expected 满足 valid_stream_preserves_dispatch_audit_and_request_identity 的预期契约
    assert body == expected
    # 核对 body、stream_fields 满足 valid_stream_preserves_dispatch_audit_and_request_identity 的预期契约
    assert ("stream" in body) is ("stream" in stream_fields)
    # 核对 body.get、stream_fields.get 满足 valid_stream_preserves_dispatch_audit_and_request_identity 的预期契约
    assert body.get("stream") is stream_fields.get("stream")
    # 核对 request_payload_hash、body、expected 满足 valid_stream_preserves_dispatch_audit_and_request_identity 的预期契约
    assert request_payload_hash(body) == request_payload_hash(expected)
    # 核对 outbound_payload_hash、body、expected 满足 valid_stream_preserves_dispatch_audit_and_request_identity 的预期契约
    assert outbound_payload_hash(body) == outbound_payload_hash(expected)

    # The existing provider adapter alone normalizes its copy; it must not mutate the identity-bearing body.
    adapted = adapt_outbound_body(body, protocol=protocol, provider_model_name="provider-model", stream=streaming)
    # 核对 streaming、adapted 满足 valid_stream_preserves_dispatch_audit_and_request_identity 的预期契约
    assert adapted["stream"] is streaming
    # 核对 body、expected、request_payload_hash 满足 valid_stream_preserves_dispatch_audit_and_request_identity 的预期契约
    assert body == expected and request_payload_hash(body) == request_payload_hash(expected)
    # 依据 streaming 区分处理路径，保证 test_valid_stream_preserves_dispatch_audit_and_request_identity 只执行适用分支
    if streaming:
        # 核对 response.headers[索引].startswith、response.headers 满足 valid_stream_preserves_dispatch_audit_and_request_iden…
        assert response.headers["content-type"].startswith("text/event-stream")
        # 核对 response.content 满足 valid_stream_preserves_dispatch_audit_and_request_identity 的预期契约
        assert response.content == b'data: {"id":"f13-stream"}\n\n'
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 response.headers[索引].startswith、response.headers 满足 valid_stream_preserves_dispatch_audit_and_request_iden…
        assert response.headers["content-type"].startswith("application/json")
        # 核对 response.json 满足 valid_stream_preserves_dispatch_audit_and_request_identity 的预期契约
        assert response.json() == {"id": "f13-json"}
