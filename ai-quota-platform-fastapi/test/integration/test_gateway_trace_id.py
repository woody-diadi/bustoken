"""API-key failures expose one request identifier through the real HTTP middleware stack."""

# Use in-process HTTP and controlled service failures; no live model, Redis or database is contacted.
from __future__ import annotations

# 装配 asyncio 依赖，使 test_gateway_trace_id 使用标准接口完成其职责
import asyncio

# 装配 AsyncIterator 依赖，使 test_gateway_trace_id 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 json 依赖，使 test_gateway_trace_id 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_gateway_trace_id 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_gateway_trace_id 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_gateway_trace_id 使用标准接口完成其职责
import pytest

# 装配 main 依赖，使 test_gateway_trace_id 使用标准接口完成其职责
from app import main

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import capacity

# 复用真实实现 app.core.log_context，避免在本模块复制其规则
from app.core.log_context import get_trace_id, trace_id_context

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import gateway_streaming, proxy_api

# 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import GatewayError, UpstreamResponseError

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit

# 复用真实实现 app.utils，避免在本模块复制其规则
from app.utils import redis_client


# The same contracts apply to streamed requests rejected before headers are sent.
PROTOCOLS = [
    ("/v1/chat/completions", "openai_chat"),
    ("/v1/messages", "anthropic_messages"),
    ("/v1/responses", "openai_responses"),
]
# 为 gateway_trace_id 准备 pytestmark 场景数据
pytestmark = pytest.mark.integration


@pytest.fixture
def application(monkeypatch: pytest.MonkeyPatch) -> FastAPI:
    """Keep production routing and middleware while isolating external dependencies."""
    # Saturation and rate-limit tests receive their own process budget and audit sink.
    monkeypatch.setattr(main, "PROCESS_ROLE", "gateway")
    # 为 application 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setenv("BUSTOKEN_PROCESS_ROLE", "gateway")
    # 为 application 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main.settings, "DEBUG", False)
    # 为 application 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(capacity, "request_capacity", capacity.RequestCapacity())
    # 为 application 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "rate_limit_check", AsyncMock(return_value=True))
    # 为 application 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(request_audit, "emit", AsyncMock())
    # 为 application 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "build_runtime", AsyncMock(return_value={}))
    # 将 main.create_app 交还调用方，作为 application 的处理结果
    return main.create_app()


def request_options(protocol: str, *, stream: bool = False) -> dict:
    """Build a syntactically valid request without using any real credential."""
    # Both credential styles are intentionally exercised, including Anthropic's version header.
    if protocol == "anthropic_messages":
        # 将 stream 交还调用方，作为 request_options 的处理结果
        return {
            "headers": {"x-api-key": "test-key", "anthropic-version": "2023-06-01"},
            "json": {"model": "test-model", "messages": [], "max_tokens": 1, "stream": stream},
        }
    # 为 request_options 准备 body 场景数据
    body = {"model": "test-model", "stream": stream}
    # 通过 body.update 维护 request_options 的阶段集合，使后续成员处理基于最新状态
    body.update({"input": "hi"} if protocol == "openai_responses" else {"messages": []})
    # 将 body 交还调用方，作为 request_options 的处理结果
    return {"headers": {"Authorization": "Bearer test-key"}, "json": body}


def assert_trace(response: httpx.Response) -> str:
    """Verify body/header agreement and the content length seen by an API client."""
    # The body must be usable without access to headers, including through a wrapped SDK error.
    trace_id = response.json()["trace_id"]
    # 核对 trace_id、response.headers 满足 assert_trace 的预期契约
    assert trace_id and trace_id == response.headers["x-trace-id"]
    # 核对 len、response.content、int、response.headers 满足 assert_trace 的预期契约
    assert len(response.content) == int(response.headers["content-length"])
    # 将 trace_id 交还调用方，作为 assert_trace 的处理结果
    return trace_id


@pytest.mark.parametrize(("path", "protocol"), PROTOCOLS)
@pytest.mark.parametrize("stream", [False, True])
async def test_credentials_and_body_validation_have_trace(
    application: FastAPI, path: str, protocol: str, stream: bool
) -> None:
    """Failures before runtime construction carry an identifier for all model protocols."""
    # Missing credentials and malformed JSON must still be handled without creating runtime services.
    options = request_options(protocol, stream=stream)
    # 通过 options[索引].pop 维护 test_credentials_and_body_validation_have_trace 的阶段集合，使后续成员处理基于最新状态
    options["headers"].pop("x-api-key" if protocol == "anthropic_messages" else "Authorization")
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="https://test") as client:
        # 为 credentials_and_body_validation_have_trace 准备 missing 场景数据
        missing = await client.post(path, **options)
        # 核对 missing.status_code、missing.json 满足 credentials_and_body_validation_have_trace 的预期契约
        assert missing.status_code == 401 and missing.json()["error"]["code"] == "missing_access_key"
        # 为 credentials_and_body_validation_have_trace 准备 first 场景数据
        first = assert_trace(missing)
        # 为 credentials_and_body_validation_have_trace 准备 invalid 场景数据
        invalid = await client.post(path, headers=request_options(protocol)["headers"], content=b"{")
        # 核对 invalid.status_code、invalid.json 满足 credentials_and_body_validation_have_trace 的预期契约
        assert invalid.status_code == 400 and invalid.json()["error"]["code"] == "invalid_json"
        # 核对 first、assert_trace、invalid 满足 credentials_and_body_validation_have_trace 的预期契约
        assert assert_trace(invalid) != first
    # 核对 credentials_and_body_validation_have_trace 的调用或失败契约，防止仅返回成功而漏验副作用
    proxy_api.build_runtime.assert_not_awaited()


@pytest.mark.parametrize(("path", "protocol"), PROTOCOLS)
@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize(
    ("status", "code"),
    [
        (401, "invalid_access_key"),
        (403, "access_denied"),
        (402, "quota_exceeded"),
        (429, "user_rate_exceeded"),
        (503, "gateway_attempt_unavailable"),
    ],
)
async def test_gateway_rejection_keeps_code_and_trace(
    application: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    protocol: str,
    stream: bool,
    status: int,
    code: str,
) -> None:
    """Service failures retain their status and error code with the same trace used inside the request."""
    # Observe the context inside the gateway so response-only random identifiers cannot pass.
    observed: list[str] = []

    async def reject(**kwargs: object) -> None:
        """Represent the real authentication, quota or provider-selection rejection boundary."""
        # Await across a task scheduling point before recording the identifier.
        await asyncio.sleep(0)
        # 通过 observed.append 维护 reject 的阶段集合，使后续成员处理基于最新状态
        observed.append(get_trace_id())
        # 终止 reject 此条失败路径，将异常交给调用方决定后续处理
        raise GatewayError(code, status_code=status)

    # 为 gateway_rejection_keeps_code_and_trace 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        proxy_api, "GatewayOrchestrator", lambda runtime: SimpleNamespace(handle_non_stream=reject, open_stream=reject)
    )
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="https://test") as client:
        # 保留 response 的实际执行结果，供 gateway_rejection_keeps_code_and_trace 核对行为
        response = await client.post(path, **request_options(protocol, stream=stream))
    # 核对 response.status_code、status、code、response.json 满足 gateway_rejection_keeps_code_and_trace 的预期契约
    assert response.status_code == status and response.json()["error"]["code"] == code
    # 核对 observed、assert_trace、response 满足 gateway_rejection_keeps_code_and_trace 的预期契约
    assert observed == [assert_trace(response)]
    # 依据 code 区分处理路径，保证 test_gateway_rejection_keeps_code_and_trace 只执行适用分支
    if code == "user_rate_exceeded":
        # Retry metadata is part of the existing client backoff contract.
        assert response.headers["retry-after"]


@pytest.mark.parametrize(("path", "protocol"), PROTOCOLS)
@pytest.mark.parametrize("failure", ["rate", "size", "encoding", "capacity"])
async def test_early_rejects_have_trace(
    application: FastAPI, monkeypatch: pytest.MonkeyPatch, path: str, protocol: str, failure: str
) -> None:
    """Rejections outside business routing still receive the entry identifier."""
    # Exercise each actual short-circuit middleware, not just its response helper.
    options = request_options(protocol)
    # 为 early_rejects_have_trace 准备 expected 场景数据
    expected = {"rate": 429, "size": 413, "encoding": 415, "capacity": 503}[failure]
    # 为 early_rejects_have_trace 准备 budget 场景数据
    budget = capacity.request_capacity
    # 依据 failure 区分处理路径，保证 test_early_rejects_have_trace 只执行适用分支
    if failure == "rate":
        # 为 early_rejects_have_trace 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(redis_client, "rate_limit_check", AsyncMock(return_value=False))
    # 依据 failure 区分处理路径，保证 test_early_rejects_have_trace 只执行适用分支
    elif failure == "size":
        # 为 early_rejects_have_trace 准备 options['headers']['Content-Length'] 场景数据
        options["headers"]["Content-Length"] = str(main.settings.REQUEST_MODEL_MAX_BYTES + 1)
    # 依据 failure 区分处理路径，保证 test_early_rejects_have_trace 只执行适用分支
    elif failure == "encoding":
        # 为 early_rejects_have_trace 准备 options['headers']['Content-Encoding'] 场景数据
        options["headers"]["Content-Encoding"] = "gzip"
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 early_rejects_have_trace 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(capacity.settings, "REQUEST_MAX_CONCURRENT", 1)
        # 核对 budget.acquire 满足 early_rejects_have_trace 的预期契约
        assert budget.acquire(1)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="https://test") as client:
            # 保留 response 的实际执行结果，供 early_rejects_have_trace 核对行为
            response = await client.post(path, **options)
        # 核对 response.status_code、expected 满足 early_rejects_have_trace 的预期契约
        assert response.status_code == expected
        # 核对 early_rejects_have_trace 的调用或失败契约，防止仅返回成功而漏验副作用
        assert_trace(response)
        # 核对 early_rejects_have_trace 的调用或失败契约，防止仅返回成功而漏验副作用
        proxy_api.build_runtime.assert_not_awaited()
        # 依据 failure 区分处理路径，保证 test_early_rejects_have_trace 只执行适用分支
        if failure == "capacity":
            # Overload still rejects without creating expensive audit work.
            request_audit.emit.assert_not_awaited()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Release the artificial live request even if a contract assertion fails.
        if failure == "capacity":
            # 调用 budget.release 完成 test_early_rejects_have_trace 此阶段的边界操作
            budget.release(streaming=False)


@pytest.mark.parametrize(("path", "protocol"), PROTOCOLS)
async def test_unhandled_500_uses_original_context(
    application: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    path: str,
    protocol: str,
) -> None:
    """The outer 500 handler shares the request's body/header/log identity and hides exception details."""
    # Both the failing business call and the error logger must see the exact client-supplied ID.
    seen: list[str] = []

    async def fail() -> None:
        """Raise a private failure before gateway construction."""
        # 通过 seen.append 维护 fail 的阶段集合，使后续成员处理基于最新状态
        seen.append(get_trace_id())
        # 终止 fail 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("private-database-details")

    # 为 unhandled_500_uses_original_context 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "build_runtime", fail)
    # The final request boundary now emits the stack; inspect the real record instead of the old handler call.
    options = request_options(protocol)
    # 为 unhandled_500_uses_original_context 准备 options['headers']['X-Trace-ID'] 场景数据
    options["headers"]["X-Trace-ID"] = "opencode-trace-500"
    # 把资源使用限定在 trace_id_context('caller-context') 内，退出时交还上下文管理器收尾
    with trace_id_context("caller-context"):
        # The error middleware re-raises after sending its response; HTTPX captures the actual wire result.
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application, raise_app_exceptions=False), base_url="https://test"
        ) as client:
            # 保留 response 的实际执行结果，供 unhandled_500_uses_original_context 核对行为
            response = await client.post(path, **options)
        # 核对 get_trace_id 满足 unhandled_500_uses_original_context 的预期契约
        assert get_trace_id() == "caller-context"
    # 核对 response.status_code 满足 unhandled_500_uses_original_context 的预期契约
    assert response.status_code == 500
    # 核对 assert_trace、response 满足 unhandled_500_uses_original_context 的预期契约
    assert assert_trace(response) == "opencode-trace-500"
    # 核对 seen 满足 unhandled_500_uses_original_context 的预期契约
    assert seen == ["opencode-trace-500"]
    # 请求编号与异常链同时保留，不能为了隐藏客户端详情而丢弃服务端诊断。
    diagnostics = [
        record
        for record in caplog.records
        if record.name == "app.request_errors" and getattr(record, "event", None) == "request.result"
    ]
    # 核对 len、diagnostics 满足 unhandled_500_uses_original_context 的预期契约
    assert len(diagnostics) == 1
    # 核对 getattr、diagnostics 满足 unhandled_500_uses_original_context 的预期契约
    assert getattr(diagnostics[0], "trace_id", None) == "opencode-trace-500"
    # 核对 diagnostics[索引].exc_info、RuntimeError、diagnostics 满足 unhandled_500_uses_original_context 的预期契约
    assert diagnostics[0].exc_info is not None and diagnostics[0].exc_info[0] is RuntimeError
    # 核对 response.text 满足 unhandled_500_uses_original_context 的预期契约
    assert "private-database-details" not in response.text


@pytest.mark.parametrize(("path", "protocol"), PROTOCOLS)
@pytest.mark.parametrize(
    "body",
    [
        b'{"error":{"message":"provider limited","code":"limit"},"request_id":"upstream-id"}',
        b"provider temporarily unavailable",
    ],
)
async def test_upstream_errors_include_local_trace(
    application: FastAPI, monkeypatch: pytest.MonkeyPatch, path: str, protocol: str, body: bytes
) -> None:
    """Structured and non-JSON upstream failures remain traceable without losing status or retry hints."""
    # Provider-owned request_id stays separate from the system's trace_id.
    failure = UpstreamResponseError(
        429, body, {"retry-after": "7", "content-type": "text/plain", "set-cookie": "private=1"}
    )
    # 为 upstream_errors_include_local_trace 准备 gateway 场景数据
    gateway = SimpleNamespace(handle_non_stream=AsyncMock(side_effect=failure))
    # 为 upstream_errors_include_local_trace 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "GatewayOrchestrator", lambda runtime: gateway)
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="https://test") as client:
        # 保留 response 的实际执行结果，供 upstream_errors_include_local_trace 核对行为
        response = await client.post(path, **request_options(protocol))
    # 核对 response.status_code、response.headers 满足 upstream_errors_include_local_trace 的预期契约
    assert response.status_code == 429 and response.headers["retry-after"] == "7"
    # 核对 response.headers 满足 upstream_errors_include_local_trace 的预期契约
    assert "set-cookie" not in response.headers
    # 核对 upstream_errors_include_local_trace 的调用或失败契约，防止仅返回成功而漏验副作用
    assert_trace(response)
    # 依据 body.startswith 区分处理路径，保证 test_upstream_errors_include_local_trace 只执行适用分支
    if body.startswith(b"{"):
        # Existing provider fields are preserved; only the local identifier is added.
        original = json.loads(body)
        # 核对 original、key、value、response.json(…).items、response.json 满足 upstream_errors_include_local_trace 的预期契约
        assert {key: value for key, value in response.json().items() if key != "trace_id"} == original
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 body.decode、response.json 满足 upstream_errors_include_local_trace 的预期契约
        assert response.json()["error"]["message"] == body.decode()


@pytest.mark.parametrize(("path", "protocol"), PROTOCOLS)
async def test_stream_failure_sends_trace_and_closes_source(
    application: FastAPI, monkeypatch: pytest.MonkeyPatch, path: str, protocol: str
) -> None:
    """Errors after HTTP headers use SSE while preserving prior bytes and cleanup."""
    # A partial successful output must remain unchanged and the resource must close before returning.
    closed: list[bool] = []
    # 为 stream_failure_sends_trace_and_closes_source 准备 original 场景数据
    original = b'data: {"content":"first chunk"}\n\n'

    async def chunks() -> AsyncIterator[bytes]:
        """Fail after one chunk and record that the stream resource has been released."""
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 向调用方逐项交付 original
            yield original
            # 终止 chunks 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("private-stream-details")
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 通过 closed.append 维护 chunks 的阶段集合，使后续成员处理基于最新状态
            closed.append(True)

    # 为 stream_failure_sends_trace_and_closes_source 准备 gateway 场景数据
    gateway = SimpleNamespace(open_stream=AsyncMock(return_value=SimpleNamespace(iter_bytes=chunks)))
    # 为 stream_failure_sends_trace_and_closes_source 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "GatewayOrchestrator", lambda runtime: gateway)
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="https://test") as client:
        # 保留 response 的实际执行结果，供 stream_failure_sends_trace_and_closes_source 核对行为
        response = await client.post(path, **request_options(protocol, stream=True))
    # 核对 response.status_code、response.content.startswith、original 满足 stream_failure_sends_trace_and_closes_source 的预期契约
    assert response.status_code == 200 and response.content.startswith(original)
    # 恢复 event 的结构化输入，后续逻辑只处理解析后的数据形状
    event = json.loads([line[6:] for line in response.text.splitlines() if line.startswith("data: ")][-1])
    # 核对 event、response.headers 满足 stream_failure_sends_trace_and_closes_source 的预期契约
    assert event["trace_id"] == response.headers["x-trace-id"]
    # 核对 event、protocol 满足 stream_failure_sends_trace_and_closes_source 的预期契约
    assert (event if protocol == "openai_responses" else event["error"])["code"] == "gateway_stream_failed"
    # 核对 closed、response.text 满足 stream_failure_sends_trace_and_closes_source 的预期契约
    assert closed == [True] and "private-stream-details" not in response.text
    # 核对 stream_failure_sends_trace_and_closes_source 的调用或失败契约，防止仅返回成功而漏验副作用
    request_audit.emit.assert_any_await(gateway_status="failed", reason="gateway_stream_failed")


async def test_stream_close_propagates_without_fake_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Closing a client stream is cancellation, not a new SSE server failure."""
    # Closing the wrapper must synchronously close the nested generator and keep audit errors quiet.
    closed: list[bool] = []

    async def chunks() -> AsyncIterator[bytes]:
        """Hold an unfinished stream until its downstream consumer closes it."""
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 向调用方逐项交付 b'data: first\n\n'
            yield b"data: first\n\n"
            # 等待 asyncio.Event(…).wait 完成 chunks 此阶段的边界操作
            await asyncio.Event().wait()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 通过 closed.append 维护 chunks 的阶段集合，使后续成员处理基于最新状态
            closed.append(True)

    # 为 stream_close_propagates_without_fake_error 准备 emit 场景数据
    emit = AsyncMock()
    # 为 stream_close_propagates_without_fake_error 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(request_audit, "emit", emit)
    # 为 stream_close_propagates_without_fake_error 准备 iterator 场景数据
    iterator = proxy_api._stream_bytes_with_errors(SimpleNamespace(iter_bytes=chunks), "openai_chat")
    # 核对 anext、iterator 满足 stream_close_propagates_without_fake_error 的预期契约
    assert await anext(iterator) == b"data: first\n\n"
    # 完成 iterator.aclose 的资源收尾，避免 test_stream_close_propagates_without_fake_error 结束后继续占用该资源
    await iterator.aclose()
    # 核对 closed 满足 stream_close_propagates_without_fake_error 的预期契约
    assert closed == [True]
    # 核对 stream_close_propagates_without_fake_error 的调用或失败契约，防止仅返回成功而漏验副作用
    emit.assert_not_awaited()


def test_policy_sse_error_reuses_context() -> None:
    """A locally generated content-policy error carries the same identifier as other failures."""
    # This exercises the production event constructor after the HTTP response has already begun.
    with trace_id_context("policy-trace"):
        # 为 policy_sse_error_reuses_context 准备 data 场景数据
        data = gateway_streaming._policy_error_event("content_stream_too_large")
    # 恢复 payload 的结构化输入，后续逻辑只处理解析后的数据形状
    payload = json.loads(data.splitlines()[0][6:])
    # 核对 payload 满足 policy_sse_error_reuses_context 的预期契约
    assert payload["trace_id"] == "policy-trace"
    # 核对 payload 满足 policy_sse_error_reuses_context 的预期契约
    assert payload["error"]["code"] == "content_stream_too_large"


async def test_concurrent_ids_and_success_payloads(application: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    """Parallel API calls keep separate trace contexts without modifying successful model output."""
    # Yield in the gateway while both requests are active to catch shared/global-state implementations.
    seen: list[tuple[str, str]] = []
    # 为 concurrent_ids_and_success_payloads 准备 payload 场景数据
    payload = {"id": "successful-model-response", "choices": []}

    async def succeed(**kwargs: object) -> SimpleNamespace:
        """Observe context before and after scheduling another request."""
        # 为 succeed 准备 initial 场景数据
        initial = get_trace_id()
        # 等待 asyncio.sleep 完成 succeed 此阶段的边界操作
        await asyncio.sleep(0)
        # 通过 seen.append 维护 succeed 的阶段集合，使后续成员处理基于最新状态
        seen.append((initial, get_trace_id()))
        # 将 SimpleNamespace、payload 交还调用方，作为 succeed 的处理结果
        return SimpleNamespace(data=payload, status_code=200, headers={})

    # 为 concurrent_ids_and_success_payloads 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "GatewayOrchestrator", lambda runtime: SimpleNamespace(handle_non_stream=succeed))
    # 把资源使用限定在 trace_id_context('outer') 内，退出时交还上下文管理器收尾
    with trace_id_context("outer"):
        # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="https://test") as client:
            # 保留 responses 的实际执行结果，供 concurrent_ids_and_success_payloads 核对行为
            responses = await asyncio.gather(
                *[
                    client.post(
                        "/v1/chat/completions",
                        headers={"Authorization": "Bearer test-key", "X-Trace-ID": identity},
                        json={"model": "m", "messages": []},
                    )
                    for identity in ("trace-a", "trace-b")
                ]
            )
        # 核对 get_trace_id 满足 concurrent_ids_and_success_payloads 的预期契约
        assert get_trace_id() == "outer"
    # 核对 response.headers、responses 满足 concurrent_ids_and_success_payloads 的预期契约
    assert {response.headers["x-trace-id"] for response in responses} == {"trace-a", "trace-b"}
    # 核对 set、seen 满足 concurrent_ids_and_success_payloads 的预期契约
    assert set(seen) == {("trace-a", "trace-a"), ("trace-b", "trace-b")}
    # 核对 all、payload、response、responses、response.json 满足 concurrent_ids_and_success_payloads 的预期契约
    assert all(response.json() == payload for response in responses)


@pytest.mark.parametrize("supplied", ["", "has spaces", "x" * 65])
async def test_invalid_trace_header_is_replaced(application: FastAPI, supplied: str) -> None:
    """Invalid caller identifiers cannot create malformed logs, headers or oversized audit values."""
    # Reject credentials before any service call while exercising real entry ID generation.
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="https://test") as client:
        # 保留 response 的实际执行结果，供 invalid_trace_header_is_replaced 核对行为
        response = await client.post("/v1/chat/completions", headers={"X-Trace-ID": supplied}, json={})
    # 为 invalid_trace_header_is_replaced 准备 trace_id 场景数据
    trace_id = assert_trace(response)
    # 核对 trace_id、supplied、len 满足 invalid_trace_header_is_replaced 的预期契约
    assert trace_id != supplied and len(trace_id) == 12


@pytest.mark.parametrize(("path", "protocol"), PROTOCOLS)
@pytest.mark.parametrize("chunk_size", [1, 17])
async def test_provider_sse_error_is_traced_across_chunks(
    application: FastAPI, monkeypatch: pytest.MonkeyPatch, path: str, protocol: str, chunk_size: int
) -> None:
    """Provider errors split across TCP chunks retain event metadata and gain the local trace."""
    # Multi-line data, CRLF and UTF-8 splitting must not corrupt successful text or provider details.
    original = b': heartbeat\r\n\r\ndata: {"delta":"ok"}\r\n\r\n'
    # 为 provider_sse_error_is_traced_across_chunks 准备 failure 场景数据
    failure = 'event: error\r\nid: provider-event\r\ndata: {"type":"error",\r\ndata: "error":{"message":"供应商繁忙","code":"busy"}}\r\n\r\n'.encode()
    # 为 provider_sse_error_is_traced_across_chunks 准备 wire 场景数据
    wire = original + failure

    async def chunks() -> AsyncIterator[bytes]:
        """Return arbitrary fragments rather than convenient complete SSE events."""
        # 逐轮处理 range、chunk_size、len、wire，使 chunks 按声明的范围推进
        for offset in range(0, len(wire), chunk_size):
            # 向调用方逐项交付 wire[offset:offset + chunk_size]
            yield wire[offset : offset + chunk_size]

    # 为 provider_sse_error_is_traced_across_chunks 准备 gateway 场景数据
    gateway = SimpleNamespace(open_stream=AsyncMock(return_value=SimpleNamespace(iter_bytes=chunks)))
    # 为 provider_sse_error_is_traced_across_chunks 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "GatewayOrchestrator", lambda runtime: gateway)
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="https://test") as client:
        # 保留 response 的实际执行结果，供 provider_sse_error_is_traced_across_chunks 核对行为
        response = await client.post(path, **request_options(protocol, stream=True))
    # 核对 response.content.startswith、original 满足 provider_sse_error_is_traced_across_chunks 的预期契约
    assert response.content.startswith(original)
    # 核对 response.content 满足 provider_sse_error_is_traced_across_chunks 的预期契约
    assert b"event: error\r\nid: provider-event\r\n" in response.content
    # 恢复 event 的结构化输入，后续逻辑只处理解析后的数据形状
    event = json.loads([line[6:] for line in response.text.splitlines() if line.startswith("data: ")][-1])
    # 核对 event、response.headers 满足 provider_sse_error_is_traced_across_chunks 的预期契约
    assert event["trace_id"] == response.headers["x-trace-id"]
    # 核对 event 满足 provider_sse_error_is_traced_across_chunks 的预期契约
    assert event["error"] == {"message": "供应商繁忙", "code": "busy"}


@pytest.mark.parametrize(("path", "protocol"), PROTOCOLS)
async def test_input_timeout_has_trace(
    application: FastAPI, monkeypatch: pytest.MonkeyPatch, path: str, protocol: str
) -> None:
    """A body receive timeout occurs before business routing but still returns the entry ID."""

    # The stream never produces a byte, so the configured deadline deterministically owns the failure.
    class StalledBody(httpx.AsyncByteStream):
        """Wait for cancellation by the server's request body deadline."""

        async def __aiter__(self) -> AsyncIterator[bytes]:
            """Hold input until the real receive middleware cancels this read."""
            # 等待 asyncio.Event(…).wait 完成 __aiter__ 此阶段的边界操作
            await asyncio.Event().wait()
            # 向调用方逐项交付 b''
            yield b""

    # 为 input_timeout_has_trace 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main.settings, "REQUEST_BODY_TIMEOUT_SECONDS", 0.01)
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="https://test") as client:
        # 保留 response 的实际执行结果，供 input_timeout_has_trace 核对行为
        response = await client.post(path, headers=request_options(protocol)["headers"], content=StalledBody())
    # 核对 response.status_code 满足 input_timeout_has_trace 的预期契约
    assert response.status_code == 408
    # 核对 input_timeout_has_trace 的调用或失败契约，防止仅返回成功而漏验副作用
    assert_trace(response)
    # 核对 input_timeout_has_trace 的调用或失败契约，防止仅返回成功而漏验副作用
    proxy_api.build_runtime.assert_not_awaited()


@pytest.mark.parametrize("path", ["/v1/unknown-model-route", "/v1/chat/completions"])
async def test_framework_route_error_has_trace(application: FastAPI, path: str) -> None:
    """Wrong routes and methods used by API clients remain traceable."""
    # Neither framework failure executes authentication or model dispatch.
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="https://test") as client:
        # 保留 response 的实际执行结果，供 framework_route_error_has_trace 核对行为
        response = await client.get(path, headers={"Authorization": "Bearer test-key"})
    # 核对 response.status_code 满足 framework_route_error_has_trace 的预期契约
    assert response.status_code in {404, 405}
    # 核对 framework_route_error_has_trace 的调用或失败契约，防止仅返回成功而漏验副作用
    assert_trace(response)


async def test_stream_disconnect_cleanup_failure_is_not_sent_as_sse(monkeypatch: pytest.MonkeyPatch) -> None:
    """A cleanup failure during client disconnect must propagate without yielding to a closed client."""

    # This guards the nested aclosing path where cleanup could otherwise replace GeneratorExit.
    async def chunks() -> AsyncIterator[bytes]:
        """Raise while closing the original stream resource."""
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 向调用方逐项交付 b'data: first\n\n'
            yield b"data: first\n\n"
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 终止 chunks 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("cleanup failed")

    # 为 stream_disconnect_cleanup_failure_is_not_sent_as_sse 准备 emit 场景数据
    emit = AsyncMock()
    # 为 stream_disconnect_cleanup_failure_is_not_sent_as_sse 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(request_audit, "emit", emit)
    # 为 stream_disconnect_cleanup_failure_is_not_sent_as_sse 准备 iterator 场景数据
    iterator = proxy_api._stream_bytes_with_errors(SimpleNamespace(iter_bytes=chunks), "openai_chat")
    # 核对 anext、iterator 满足 stream_disconnect_cleanup_failure_is_not_sent_as_sse 的预期契约
    assert await anext(iterator) == b"data: first\n\n"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 stream_disconnect_cleanup_failure_is_not_sent_as_sse 通过
    with pytest.raises(RuntimeError, match="cleanup failed"):
        # 完成 iterator.aclose 的资源收尾，避免 test_stream_disconnect_cleanup_failure_is_not_sent_as_sse 结束后继续占用该资源
        await iterator.aclose()
    # 核对 stream_disconnect_cleanup_failure_is_not_sent_as_sse 的调用或失败契约，防止仅返回成功而漏验副作用
    emit.assert_not_awaited()


@pytest.mark.parametrize(
    ("payload", "is_error"),
    [
        ({"error": {}}, True),
        ({"type": "response.failed", "response": {"error": {"message": "failed"}}}, True),
        ({"error": None, "choices": []}, False),
        ({"type": [], "delta": "valid passthrough"}, False),
    ],
)
async def test_sse_trace_does_not_rewrite_success_data(
    application: FastAPI, monkeypatch: pytest.MonkeyPatch, payload: dict, is_error: bool
) -> None:
    """Unnamed error events gain a trace while successful provider event bytes stay identical."""
    # Preserve original JSON whitespace as well as UTF-8 content for non-error events.
    original = b"data: " + json.dumps(payload, indent=0).encode().replace(b"\n", b" ") + b"\n\n"

    async def chunks() -> AsyncIterator[bytes]:
        """Serve one provider event through the real streaming response adapter."""
        # 向调用方逐项交付 original
        yield original

    # 为 sse_trace_does_not_rewrite_success_data 准备 gateway 场景数据
    gateway = SimpleNamespace(open_stream=AsyncMock(return_value=SimpleNamespace(iter_bytes=chunks)))
    # 为 sse_trace_does_not_rewrite_success_data 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "GatewayOrchestrator", lambda runtime: gateway)
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="https://test") as client:
        # 保留 response 的实际执行结果，供 sse_trace_does_not_rewrite_success_data 核对行为
        response = await client.post("/v1/chat/completions", **request_options("openai_chat", stream=True))
    # 依据 is_error 区分处理路径，保证 test_sse_trace_does_not_rewrite_success_data 只执行适用分支
    if is_error:
        # 恢复 event 的结构化输入，后续逻辑只处理解析后的数据形状
        event = json.loads(response.content.splitlines()[0][6:])
        # 核对 event、response.headers 满足 sse_trace_does_not_rewrite_success_data 的预期契约
        assert event["trace_id"] == response.headers["x-trace-id"]
        # 核对 payload、key、value、event.items 满足 sse_trace_does_not_rewrite_success_data 的预期契约
        assert {key: value for key, value in event.items() if key != "trace_id"} == payload
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 response.content、original 满足 sse_trace_does_not_rewrite_success_data 的预期契约
        assert response.content == original


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("error", "  供应商繁忙，请稍后重试  "),
        ("response.failed", '["upstream rejected", {"code":"provider_code"}]'),
        ("error", "null"),
    ],
)
async def test_named_non_object_sse_error_preserves_detail_and_trace(name: str, data: str) -> None:
    """明确具名的非对象错误不能因为无法直接添加 JSON 字段而缺失 trace_id。"""
    # 错误帧跨字节边界到达，正常心跳、事件名和上游事件 id 保持原样。
    original = b": keepalive\n\n"
    # 为 named_non_object_sse_error_preserves_detail_and_trace 准备 failure 场景数据
    failure = f"event: {name}\nid: upstream-event\ndata: {data}\n\n".encode()

    async def chunks() -> AsyncIterator[bytes]:
        """切开多字节字符，证明错误原文不会被按网络分包分别解码。"""
        # 重用生产 SSE 装饰器，检查具名文本错误和正常数据的边界。
        for value in original + failure:
            # 向调用方逐项交付 bytes([value])
            yield bytes([value])

    # 把资源使用限定在 trace_id_context('trace-non-json') 内，退出时交还上下文管理器收尾
    with trace_id_context("trace-non-json"):
        # 保留 actual 的实际执行结果，供 named_non_object_sse_error_preserves_detail_and_trace 核对行为
        actual = b"".join([chunk async for chunk in proxy_api._traced_sse_chunks(chunks())])
    # 核对 actual.startswith、original、JoinedStr.encode、name 满足 named_non_object_sse_error_preserves_detail_and_trace 的预期契约
    assert actual.startswith(original + f"event: {name}\nid: upstream-event\n".encode())
    # 恢复 payload 的结构化输入，后续逻辑只处理解析后的数据形状
    payload = json.loads(next(line[6:] for line in actual.splitlines() if line.startswith(b"data: ")))
    # 核对 data、payload 满足 named_non_object_sse_error_preserves_detail_and_trace 的预期契约
    assert payload["error"]["message"] == data
    # 核对 payload 满足 named_non_object_sse_error_preserves_detail_and_trace 的预期契约
    assert payload["trace_id"] == "trace-non-json"
