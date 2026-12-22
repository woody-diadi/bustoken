"""覆盖测试模块 test be08 proxy api matrix 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_proxy_api_matrix 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 json 依赖，使 test_be08_proxy_api_matrix 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_be08_proxy_api_matrix 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_be08_proxy_api_matrix 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_be08_proxy_api_matrix 使用标准接口完成其职责
import pytest

# 装配 Request 依赖，使 test_be08_proxy_api_matrix 使用标准接口完成其职责
from starlette.requests import Request

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import proxy_api

# 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import GatewayError, UpstreamResponseError

# 复用真实实现 app.domains.runtime，避免在本模块复制其规则
from app.domains.runtime import DomainRuntimeError


# 业务意图：为测试场景构造 方法 _request 所需的输入、状态或替身。
def _request(payload, headers=None):
    """为测试场景构造 方法 _request 所需的输入、状态或替身。"""
    # 准备 body，作为当前流程的中间状态或输出数据。
    body = json.dumps(payload).encode() if not isinstance(payload, bytes) else payload
    # 准备 raw_headers，作为当前流程的中间状态或输出数据。
    raw_headers = [(key.lower().encode(), value.encode()) for key, value in (headers or {}).items()]
    # 准备 sent，作为当前流程的中间状态或输出数据。
    sent = False

    # 业务意图：为测试场景构造 方法 receive 所需的输入、状态或替身。
    async def receive():
        """为测试场景构造 方法 receive 所需的输入、状态或替身。"""
        # 明确当前作用域对外部状态的读写边界。
        nonlocal sent
        # 根据 sent 选择对应业务分支。
        if sent:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return {"type": "http.disconnect"}
        # 准备 sent，作为当前流程的中间状态或输出数据。
        sent = True
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"type": "http.request", "body": body, "more_body": False}

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/",
            "headers": raw_headers,
            "client": ("127.0.0.1", 1234),
        },
        receive,
    )


# 业务意图：验证 方法 test_api_key_protocol_matrix 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize(
    ("protocol", "headers", "expected"),
    [
        ("openai_chat", {"Authorization": "Bearer bt2_key"}, "bt2_key"),
        ("openai_responses", {"Authorization": "Bearer value"}, "value"),
        ("anthropic_messages", {"x-api-key": "anthropic-key"}, "anthropic-key"),
    ],
)
def test_api_key_protocol_matrix(protocol, headers, expected) -> None:
    """验证 方法 test_api_key_protocol_matrix 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert proxy_api._api_key(_request({}, headers), protocol) == expected
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayError, match="missing API key"):
        # 调用 _api_key 完成当前阶段的外部交互或状态处理。
        proxy_api._api_key(_request({}, {}), protocol)


# 业务意图：验证 方法 test_body_protocol_validation_matrix 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_body_protocol_validation_matrix() -> None:
    """验证 方法 test_body_protocol_validation_matrix 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayError, match="valid JSON"):
        # 调用 _body 完成当前阶段的外部交互或状态处理。
        await proxy_api._body(_request(b"{"), "openai_chat")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayError, match="object"):
        # 调用 _body 完成当前阶段的外部交互或状态处理。
        await proxy_api._body(_request([]), "openai_chat")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayError, match="model is required"):
        # 调用 _body 完成当前阶段的外部交互或状态处理。
        await proxy_api._body(_request({}), "openai_chat")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayError, match="messages must be an array"):
        # 调用 _body 完成当前阶段的外部交互或状态处理。
        await proxy_api._body(_request({"model": "gpt-5"}), "openai_chat")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayError, match="anthropic-version"):
        # 调用 _body 完成当前阶段的外部交互或状态处理。
        await proxy_api._body(
            _request({"model": "claude", "messages": [], "max_tokens": 2}),
            "anthropic_messages",
        )
    # 调用 _body 获取 anthropic，供后续业务分支继续处理。
    anthropic = await proxy_api._body(
        _request(
            {"model": "claude", "messages": [], "max_tokens": 2},
            {"anthropic-version": "2023-06-01"},
        ),
        "anthropic_messages",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert anthropic["anthropic_version"] == "2023-06-01"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayError, match="input is required"):
        # 调用 _body 完成当前阶段的外部交互或状态处理。
        await proxy_api._body(_request({"model": "gpt-5"}), "openai_responses")


# 业务意图：验证 方法 test_dispatch_nonstream_stream_and_protocol_routes 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_dispatch_nonstream_stream_and_protocol_routes(monkeypatch) -> None:
    """验证 方法 test_dispatch_nonstream_stream_and_protocol_routes 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 stream，供后续业务分支继续处理。
    stream = SimpleNamespace(iter_bytes=lambda: _bytes())
    # 调用 SimpleNamespace 获取 gateway，供后续业务分支继续处理。
    gateway = SimpleNamespace(
        handle_non_stream=AsyncMock(
            return_value=SimpleNamespace(data={"id": "result"}, status_code=201, headers={"x-request-id": "one"})
        ),
        open_stream=AsyncMock(return_value=stream),
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(proxy_api, "build_runtime", AsyncMock(return_value={}))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(proxy_api, "GatewayOrchestrator", lambda _runtime: gateway)

    # 准备 headers，作为当前流程的中间状态或输出数据。
    headers = {"Authorization": "Bearer key", "Idempotency-Key": "idem"}
    # 调用 chat_completions 获取 nonstream，供后续业务分支继续处理。
    nonstream = await proxy_api.chat_completions(_request({"model": "gpt-5", "messages": []}, headers))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert nonstream.status_code == 201
    # 保证内部不变量成立，避免无效状态继续传播。
    assert nonstream.headers["x-bustoken-accounting-version"] == "1"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert gateway.handle_non_stream.await_args.kwargs["idempotency_key"] == "idem"

    # 调用 openai_responses 获取 streaming，供后续业务分支继续处理。
    streaming = await proxy_api.openai_responses(_request({"model": "gpt-5", "input": "hi", "stream": True}, headers))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert streaming.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert streaming.headers["x-accel-buffering"] == "no"

    # 调用 anthropic_messages 获取 anthropic，供后续业务分支继续处理。
    anthropic = await proxy_api.anthropic_messages(
        _request(
            {"model": "claude", "messages": [], "max_tokens": 2},
            {"x-api-key": "key", "anthropic-version": "2023-06-01"},
        )
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert anthropic.status_code == 201


# 业务意图：验证 方法 test_each_gateway_protocol_supports_stream_and_nonstream 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize(
    ("handler_name", "protocol", "payload", "headers"),
    [
        (
            "chat_completions",
            "openai_chat",
            {"model": "gpt-5", "messages": []},
            {"Authorization": "Bearer bt2_openai"},
        ),
        (
            "anthropic_messages",
            "anthropic_messages",
            {"model": "claude", "messages": [], "max_tokens": 2},
            {
                "x-api-key": "bt2_anthropic",
                "anthropic-version": "2023-06-01",
            },
        ),
        (
            "openai_responses",
            "openai_responses",
            {"model": "gpt-5", "input": "hello"},
            {"Authorization": "Bearer bt2_responses"},
        ),
    ],
)
async def test_each_gateway_protocol_supports_stream_and_nonstream(
    monkeypatch,
    stream,
    handler_name,
    protocol,
    payload,
    headers,
) -> None:
    """验证 方法 test_each_gateway_protocol_supports_stream_and_nonstream 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 gateway_stream，供后续业务分支继续处理。
    gateway_stream = SimpleNamespace(iter_bytes=lambda: _bytes())
    # 调用 SimpleNamespace 获取 gateway，供后续业务分支继续处理。
    gateway = SimpleNamespace(
        handle_non_stream=AsyncMock(return_value=SimpleNamespace(data={"id": protocol}, status_code=200, headers={})),
        open_stream=AsyncMock(return_value=gateway_stream),
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(proxy_api, "build_runtime", AsyncMock(return_value={}))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(proxy_api, "GatewayOrchestrator", lambda _runtime: gateway)
    # 调用 getattr 获取 handler，供后续业务分支继续处理。
    handler = getattr(proxy_api, handler_name)

    # 调用 handler 获取 response，供后续业务分支继续处理。
    response = await handler(
        _request(
            {**payload, "stream": stream},
            {**headers, "Idempotency-Key": f"idem-{protocol}-{stream}"},
        )
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 准备 selected，作为当前流程的中间状态或输出数据。
    selected = gateway.open_stream if stream else gateway.handle_non_stream
    # 准备 rejected，作为当前流程的中间状态或输出数据。
    rejected = gateway.handle_non_stream if stream else gateway.open_stream
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    selected.assert_awaited_once()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    rejected.assert_not_awaited()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert selected.await_args.kwargs["protocol"] == protocol


# 业务意图：为测试场景构造 方法 _bytes 所需的输入、状态或替身。
async def _bytes():
    """为测试场景构造 方法 _bytes 所需的输入、状态或替身。"""
    # 执行当前表达式，保持其副作用和初始化时序。
    yield b"data: [DONE]\n\n"


# 业务意图：验证 方法 test_dispatch_safe_domain_errors 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("error", "protocol", "status"),
    [
        (GatewayError("user_rate_exceeded", status_code=429), "openai_chat", 429),
        (GatewayError("bad_key", status_code=401), "anthropic_messages", 401),
        (DomainRuntimeError("runtime_down", status_code=503), "openai_chat", 503),
    ],
)
async def test_dispatch_safe_domain_errors(monkeypatch, error, protocol, status) -> None:
    """验证 方法 test_dispatch_safe_domain_errors 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(proxy_api, "build_runtime", AsyncMock(side_effect=error))
    # 准备 headers，作为当前流程的中间状态或输出数据。
    headers = (
        {"x-api-key": "key", "anthropic-version": "2023-06-01"}
        if protocol == "anthropic_messages"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else {"Authorization": "Bearer key"}
    )
    # 准备 body，作为当前流程的中间状态或输出数据。
    body = (
        {"model": "claude", "messages": [], "max_tokens": 2}
        if protocol == "anthropic_messages"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else {"model": "gpt-5", "messages": []}
    )
    # 调用 _dispatch 获取 response，供后续业务分支继续处理。
    response = await proxy_api._dispatch(_request(body, headers), protocol)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == status
    # 根据 error.code == 'user_rate_exceeded' 选择对应业务分支。
    if error.code == "user_rate_exceeded":
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.headers["retry-after"] == "60"


# 业务意图：验证 方法 test_dispatch_preserves_safe_upstream_error 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_dispatch_preserves_safe_upstream_error(monkeypatch) -> None:
    """验证 方法 test_dispatch_preserves_safe_upstream_error 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 gateway，供后续业务分支继续处理。
    gateway = SimpleNamespace(
        handle_non_stream=AsyncMock(
            side_effect=UpstreamResponseError(
                429,
                b'{"error":"limited"}',
                {"content-type": "application/json; charset=utf-8", "retry-after": "3"},
            )
        )
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(proxy_api, "build_runtime", AsyncMock(return_value={}))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(proxy_api, "GatewayOrchestrator", lambda _runtime: gateway)
    # 调用 _dispatch 获取 response，供后续业务分支继续处理。
    response = await proxy_api._dispatch(
        _request(
            {"model": "gpt-5", "messages": []},
            {"Authorization": "Bearer key"},
        ),
        "openai_chat",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 429
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.headers["retry-after"] == "3"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.body == b'{"error":"limited"}'
