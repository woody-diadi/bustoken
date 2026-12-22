"""Exercise Chat stream-option structure at HTTP and provider-adapter boundaries."""

# Keep JSON decoding, language detection, protocol responses and digests real while isolating external services.
from collections.abc import AsyncIterator

# 装配 deepcopy 依赖，使 test_gateway_stream_options 使用标准接口完成其职责
from copy import deepcopy

# 装配 SimpleNamespace 依赖，使 test_gateway_stream_options 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_gateway_stream_options 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock, Mock 依赖，使 test_gateway_stream_options 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_gateway_stream_options 使用标准接口完成其职责
import pytest

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import LanguageMiddleware

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import proxy_api

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import outbound_payload_hash, request_payload_hash

# 复用真实实现 app.domains.accounting.upstream_http，避免在本模块复制其规则
from app.domains.accounting.upstream_http import adapt_outbound_body


# Invalid containers include pair arrays that dict() would otherwise silently accept.
INVALID_OPTIONS: list[tuple[str, Any]] = [
    ("false", False),
    ("true", True),
    ("zero", 0),
    ("one", 1),
    ("negative", -1),
    ("zero_float", 0.0),
    ("one_float", 1.0),
    ("fraction", 0.5),
    ("empty_text", ""),
    ("false_text", "false"),
    ("object_text", "{}"),
    ("private_text", "private-option-marker"),
    ("empty_array", []),
    ("array", [1]),
    ("usage_pairs", [["include_usage", True]]),
    ("extra_pairs", [["extra", 1]]),
]

# Booleans are the only non-null values accepted for the known nested switch.
INVALID_USAGE: list[tuple[str, Any]] = [
    ("zero", 0),
    ("one", 1),
    ("negative", -1),
    ("zero_float", 0.0),
    ("one_float", 1.0),
    ("fraction", 0.5),
    ("empty_text", ""),
    ("false_text", "false"),
    ("true_text", "true"),
    ("private_text", "private-option-marker"),
    ("empty_array", []),
    ("array", [False]),
    ("empty_object", {}),
    ("object", {"private-option-marker": True}),
]
# 为 gateway_stream_options 准备 INVALID_CASES 场景数据
INVALID_CASES = [pytest.param(value, id="options_" + name) for name, value in INVALID_OPTIONS] + [
    pytest.param({"include_usage": value}, id="usage_" + name) for name, value in INVALID_USAGE
]

# All four valid stream states must apply the same Chat option rules, even when not opening a stream.
STREAM_CASES = [
    pytest.param({}, False, id="stream_missing"),
    pytest.param({"stream": None}, False, id="stream_null"),
    pytest.param({"stream": False}, False, id="stream_false"),
    pytest.param({"stream": True}, True, id="stream_true"),
]

# Static translated text must be returned instead of raw exception details or the user's rejected value.
ERROR_MESSAGES = {
    "en": "stream_options must be an object or null, and its include_usage field must be a boolean or null.",
    "zh-CN": "stream_options 必须是对象或 null，其中 include_usage 必须是布尔值或 null。",
}


@pytest.mark.parametrize("options", INVALID_CASES)
@pytest.mark.parametrize(("stream_fields", "_streaming"), STREAM_CASES)
@pytest.mark.parametrize("language", ["en", "zh-CN"])
async def test_invalid_chat_options_rejected_before_runtime(
    monkeypatch: pytest.MonkeyPatch,
    options: Any,
    stream_fields: dict[str, Any],
    _streaming: bool,
    language: str,
) -> None:
    """Reject invalid structure before runtime/admission and localize via Accept-Language."""
    # Any call to production runtime or gateway admission fails before it can touch shared services.
    app = FastAPI()
    # 调用 app.add_middleware 完成 test_invalid_chat_options_rejected_before_runtime 此阶段的边界操作
    app.add_middleware(LanguageMiddleware)
    # 调用 app.include_router 完成 test_invalid_chat_options_rejected_before_runtime 此阶段的边界操作
    app.include_router(proxy_api.router)
    # 为 invalid_chat_options_rejected_before_runtime 准备 runtime 场景数据
    runtime = AsyncMock(side_effect=AssertionError("invalid options reached runtime"))
    # 为 invalid_chat_options_rejected_before_runtime 准备 gateway_factory 场景数据
    gateway_factory = Mock(side_effect=AssertionError("invalid options reached gateway"))
    # 为 invalid_chat_options_rejected_before_runtime 准备 audit 场景数据
    audit = AsyncMock()
    # 为 invalid_chat_options_rejected_before_runtime 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "build_runtime", runtime)
    # 为 invalid_chat_options_rejected_before_runtime 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "GatewayOrchestrator", gateway_factory)
    # 为 invalid_chat_options_rejected_before_runtime 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api.request_audit, "emit", audit)

    # Send real JSON and the language header through the production middleware and router.
    payload = {"model": "audit", "messages": [], **stream_fields, "stream_options": options}
    # 为 invalid_chat_options_rejected_before_runtime 准备 headers 场景数据
    headers = {"Authorization": "Bearer test-key", "Accept-Language": language}
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=app), bas… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 保留 response 的实际执行结果，供 invalid_chat_options_rejected_before_runtime 核对行为
        response = await client.post("/v1/chat/completions", json=payload, headers=headers)
    # 核对 response.status_code 满足 invalid_chat_options_rejected_before_runtime 的预期契约
    assert response.status_code == 400
    # 核对 response.json、ERROR_MESSAGES、language 满足 invalid_chat_options_rejected_before_runtime 的预期契约
    assert response.json()["error"] == {
        "code": "stream_options_invalid",
        "type": "gateway_error",
        "message": ERROR_MESSAGES[language],
    }
    # 核对 response.headers[索引].startswith、response.headers 满足 invalid_chat_options_rejected_before_runtime 的预期契约
    assert response.headers["content-type"].startswith("application/json")
    # 核对 response.headers 满足 invalid_chat_options_rejected_before_runtime 的预期契约
    assert response.headers["X-Bustoken-Accounting-Version"] == "1"
    # 核对 response.text 满足 invalid_chat_options_rejected_before_runtime 的预期契约
    assert "private-option-marker" not in response.text and "test-key" not in response.text

    # The stream flag cannot bypass validation; only credentials/body/rejection audit stages may run.
    runtime.assert_not_awaited()
    # 核对 invalid_chat_options_rejected_before_runtime 的调用或失败契约，防止仅返回成功而漏验副作用
    gateway_factory.assert_not_called()
    # 核对 call.kwargs、audit.await_args_list 满足 invalid_chat_options_rejected_before_runtime 的预期契约
    assert [call.kwargs for call in audit.await_args_list] == [
        {"stage": "credentials"},
        {"stage": "body"},
        {"reason": "stream_options_invalid"},
    ]


@pytest.mark.parametrize("options", INVALID_CASES)
@pytest.mark.parametrize("streaming", [False, True])
def test_direct_adapter_rejects_invalid_options_without_mutation(options: Any, streaming: bool) -> None:
    """Internal callers must not regain implicit dict coercion by bypassing HTTP validation."""
    # Compare the complete original input after rejection, including invalid nested values.
    body = {"model": "audit", "messages": [], "stream_options": deepcopy(options)}
    # 为 direct_adapter_rejects_invalid_options_without_mutation 准备 expected 场景数据
    expected = deepcopy(body)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 direct_adapter_rejects_invalid_options_without_mutation 通过
    with pytest.raises(ValueError, match="stream_options") as caught:
        # 调用 adapt_outbound_body 完成 test_direct_adapter_rejects_invalid_options_without_mutation 此阶段的边界操作
        adapt_outbound_body(body, protocol="openai_chat", provider_model_name="provider", stream=streaming)
    # 核对 body、expected 满足 direct_adapter_rejects_invalid_options_without_mutation 的预期契约
    assert body == expected
    # 核对 str、caught.value 满足 direct_adapter_rejects_invalid_options_without_mutation 的预期契约
    assert "private-option-marker" not in str(caught.value)


async def _stream_bytes() -> AsyncIterator[bytes]:
    """Provide a deterministic event through the real SSE response wrapper."""
    # No provider connection is opened while the client still observes a genuine streaming response.
    yield b"data: [DONE]\n\n"


def _gateway(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Replace external execution while preserving the actual proxy body and dispatch selection."""
    # Both dispatch modes expose the exact request body that would be admitted and hashed.
    gateway = SimpleNamespace(
        handle_non_stream=AsyncMock(return_value=SimpleNamespace(data={"id": "f14-json"}, status_code=200, headers={})),
        open_stream=AsyncMock(return_value=SimpleNamespace(iter_bytes=_stream_bytes)),
    )
    # 为 _gateway 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "build_runtime", AsyncMock(return_value={}))
    # 为 _gateway 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "GatewayOrchestrator", lambda _: gateway)
    # 将 gateway 交还调用方，作为 _gateway 的处理结果
    return gateway


@pytest.mark.parametrize(("stream_fields", "streaming"), STREAM_CASES)
@pytest.mark.parametrize(
    "options_fields",
    [
        pytest.param({}, id="options_missing"),
        pytest.param({"stream_options": None}, id="options_null"),
        pytest.param({"stream_options": {}}, id="options_empty"),
        pytest.param({"stream_options": {"include_usage": None}}, id="usage_null"),
        pytest.param({"stream_options": {"include_usage": False}}, id="usage_false"),
        pytest.param({"stream_options": {"include_usage": True}}, id="usage_true"),
        pytest.param({"stream_options": {"vendor": {"values": [0.7, None]}}}, id="extension"),
        pytest.param({"stream_options": {"include_usage": False, "vendor": ["keep"]}}, id="usage_extension"),
    ],
)
async def test_valid_chat_options_keep_request_identity_and_extensions(
    monkeypatch: pytest.MonkeyPatch,
    stream_fields: dict[str, Any],
    streaming: bool,
    options_fields: dict[str, Any],
) -> None:
    """Retain missing/null/object input and change include_usage only in the outbound stream copy."""
    # Finite inference decimals and nested extension fields must survive validation and both digest functions.
    payload = {"model": "audit", "messages": [], "temperature": 0.7, **stream_fields, **deepcopy(options_fields)}
    # 为 valid_chat_options_keep_request_identity_and_extensions 准备 expected 场景数据
    expected = deepcopy(payload)
    # 为 valid_chat_options_keep_request_identity_and_extensions 准备 input_hash 场景数据
    input_hash = request_payload_hash(expected)
    # 为 valid_chat_options_keep_request_identity_and_extensions 准备 outbound_hash 场景数据
    outbound_hash = outbound_payload_hash(expected)
    # 为 valid_chat_options_keep_request_identity_and_extensions 准备 gateway 场景数据
    gateway = _gateway(monkeypatch)
    # 为 valid_chat_options_keep_request_identity_and_extensions 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 test_valid_chat_options_keep_request_identity_and_extensions 此阶段的边界操作
    app.include_router(proxy_api.router)
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=app), bas… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 保留 response 的实际执行结果，供 valid_chat_options_keep_request_identity_and_extensions 核对行为
        response = await client.post(
            "/v1/chat/completions",
            json=payload,
            headers={"Authorization": "Bearer test-key", "Idempotency-Key": "f14-retry"},
        )

    # Routing, response mode and the original idempotency key remain compatible with F13.
    assert response.status_code == 200
    # 为 valid_chat_options_keep_request_identity_and_extensions 准备 selected 场景数据
    selected = gateway.open_stream if streaming else gateway.handle_non_stream
    # 为 valid_chat_options_keep_request_identity_and_extensions 准备 rejected 场景数据
    rejected = gateway.handle_non_stream if streaming else gateway.open_stream
    # 核对 valid_chat_options_keep_request_identity_and_extensions 的调用或失败契约，防止仅返回成功而漏验副作用
    selected.assert_awaited_once()
    # 核对 valid_chat_options_keep_request_identity_and_extensions 的调用或失败契约，防止仅返回成功而漏验副作用
    rejected.assert_not_awaited()
    # 核对 selected.await_args.kwargs 满足 valid_chat_options_keep_request_identity_and_extensions 的预期契约
    assert selected.await_args.kwargs["idempotency_key"] == "f14-retry"
    # 为 valid_chat_options_keep_request_identity_and_extensions 准备 body 场景数据
    body = selected.await_args.kwargs["body"]
    # 核对 body、expected 满足 valid_chat_options_keep_request_identity_and_extensions 的预期契约
    assert body == expected
    # 核对 input_hash、request_payload_hash、body 满足 valid_chat_options_keep_request_identity_and_extensions 的预期契约
    assert request_payload_hash(body) == input_hash
    # 核对 outbound_hash、outbound_payload_hash、body 满足 valid_chat_options_keep_request_identity_and_extensions 的预期契约
    assert outbound_payload_hash(body) == outbound_hash

    # A valid object is copied before injecting usage, while non-streaming options retain their exact shape.
    adapted = adapt_outbound_body(body, protocol="openai_chat", provider_model_name="provider", stream=streaming)
    # 依据 streaming 区分处理路径，保证 test_valid_chat_options_keep_request_identity_and_extensions 只执行适用分支
    if streaming:
        # 为 valid_chat_options_keep_request_identity_and_extensions 准备 expected_options 场景数据
        expected_options = deepcopy(expected.get("stream_options"))
        # 依据 expected_options 区分处理路径，保证 test_valid_chat_options_keep_request_identity_and_extensions 只执行适用分支
        if expected_options is None:
            # 为 valid_chat_options_keep_request_identity_and_extensions 准备 expected_options 场景数据
            expected_options = {}
        # 为 valid_chat_options_keep_request_identity_and_extensions 准备 expected_options['include_usage'] 场景数据
        expected_options["include_usage"] = True
        # 核对 expected_options、adapted 满足 valid_chat_options_keep_request_identity_and_extensions 的预期契约
        assert adapted["stream_options"] == expected_options
        # 核对 adapted、body.get 满足 valid_chat_options_keep_request_identity_and_extensions 的预期契约
        assert adapted["stream_options"] is not body.get("stream_options")
        # 核对 response.headers[索引].startswith、response.headers 满足 valid_chat_options_keep_request_identity_and_extension…
        assert response.headers["content-type"].startswith("text/event-stream")
        # 核对 response.content 满足 valid_chat_options_keep_request_identity_and_extensions 的预期契约
        assert response.content == b"data: [DONE]\n\n"
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 adapted、expected 满足 valid_chat_options_keep_request_identity_and_extensions 的预期契约
        assert ("stream_options" in adapted) is ("stream_options" in expected)
        # 核对 adapted.get、expected.get 满足 valid_chat_options_keep_request_identity_and_extensions 的预期契约
        assert adapted.get("stream_options") == expected.get("stream_options")
        # 核对 response.json 满足 valid_chat_options_keep_request_identity_and_extensions 的预期契约
        assert response.json() == {"id": "f14-json"}
    # 核对 body、expected、input_hash、request_payload_hash 满足 valid_chat_options_keep_request_identity_and_extensions 的预期契约
    assert body == expected and request_payload_hash(body) == input_hash
    # 核对 outbound_hash、outbound_payload_hash、body 满足 valid_chat_options_keep_request_identity_and_extensions 的预期契约
    assert outbound_payload_hash(body) == outbound_hash


@pytest.mark.parametrize(
    ("path", "protocol", "base", "headers"),
    [
        (
            "/v1/responses",
            "openai_responses",
            {"model": "audit", "input": "hello"},
            {"Authorization": "Bearer test-key"},
        ),
        (
            "/v1/messages",
            "anthropic_messages",
            {"model": "audit", "messages": [], "max_tokens": 8},
            {"x-api-key": "test-key", "anthropic-version": "2023-06-01"},
        ),
    ],
)
@pytest.mark.parametrize("options", [1, [1], {"include_usage": "vendor-value"}])
@pytest.mark.parametrize("streaming", [False, True])
async def test_other_protocols_retain_existing_option_passthrough(
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    protocol: str,
    base: dict[str, Any],
    headers: dict[str, str],
    options: Any,
    streaming: bool,
) -> None:
    """Limit Chat-specific validation to the protocol whose adapter owns these options."""
    # Other protocols keep vendor-specific passthrough behavior without applying Chat's include_usage contract.
    gateway = _gateway(monkeypatch)
    # 为 other_protocols_retain_existing_option_passthrough 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 test_other_protocols_retain_existing_option_passthrough 此阶段的边界操作
    app.include_router(proxy_api.router)
    # 为 other_protocols_retain_existing_option_passthrough 准备 payload 场景数据
    payload = {**base, "stream": streaming, "stream_options": deepcopy(options)}
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=app), bas… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 保留 response 的实际执行结果，供 other_protocols_retain_existing_option_passthrough 核对行为
        response = await client.post(path, json=payload, headers=headers)
    # 核对 response.status_code 满足 other_protocols_retain_existing_option_passthrough 的预期契约
    assert response.status_code == 200
    # 为 other_protocols_retain_existing_option_passthrough 准备 selected 场景数据
    selected = gateway.open_stream if streaming else gateway.handle_non_stream
    # 核对 other_protocols_retain_existing_option_passthrough 的调用或失败契约，防止仅返回成功而漏验副作用
    selected.assert_awaited_once()
    # 为 other_protocols_retain_existing_option_passthrough 准备 body 场景数据
    body = selected.await_args.kwargs["body"]
    # 为 other_protocols_retain_existing_option_passthrough 准备 before 场景数据
    before = deepcopy(body)
    # 为 other_protocols_retain_existing_option_passthrough 准备 adapted 场景数据
    adapted = adapt_outbound_body(body, protocol=protocol, provider_model_name="provider", stream=streaming)
    # 核对 body、before、options、adapted 满足 other_protocols_retain_existing_option_passthrough 的预期契约
    assert body == before and adapted["stream_options"] == options
