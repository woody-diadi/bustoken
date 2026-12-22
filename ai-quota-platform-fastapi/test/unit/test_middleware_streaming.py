"""SSE middleware preserves backpressure, task context, body replay and cleanup."""

# Real ASGI messages exercise behavior hidden by buffered HTTP test clients.
import asyncio

# 装配 pytest 依赖，使 test_middleware_streaming 使用标准接口完成其职责
import pytest

# 装配 Request 依赖，使 test_middleware_streaming 使用标准接口完成其职责
from starlette.requests import Request

# 装配 Response 依赖，使 test_middleware_streaming 使用标准接口完成其职责
from starlette.responses import Response

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import middleware as mw

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.core.response，避免在本模块复制其规则
from app.core.response import _current_language

# 复用真实实现 app.utils，避免在本模块复制其规则
from app.utils import redis_client

# 复用真实实现 test.support.asgi_middleware，避免在本模块复制其规则
from test.support.asgi_middleware import dispatch


# 定义函数 scope，封装此处处理步骤
def scope(**changes):
    # Use an external HTTPS client so redirect policy does not rely on a localhost exemption.
    return dict(
        type="http",
        method="POST",
        path="/v1/chat/completions",
        scheme="https",
        query_string=b"lang=en",
        headers=[(b"host", b"example.test")],
        client=("192.0.2.1", 1),
        server=("example.test", 443),
        **changes,
    )


# 验证 streaming_stack_preserves_backpressure_context_and_finalizers 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize("failure", [None, OSError, asyncio.CancelledError])
async def test_streaming_stack_preserves_backpressure_context_and_finalizers(monkeypatch, failure):
    # A fake rate backend avoids unrelated Redis activity while retaining the actual policy wrapper.
    async def allowed(*args):
        # 将 此分支约定的值 交还调用方，作为 allowed 的处理结果
        return True

    # 为 streaming_stack_preserves_backpressure_context_and_finalizers 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "rate_limit_check", allowed)
    # 为 streaming_stack_preserves_backpressure_context_and_finalizers 准备 original_language 场景数据
    original_language = _current_language.get()
    # 为 streaming_stack_preserves_backpressure_context_and_finalizers 准备 task 场景数据
    task = asyncio.current_task()
    # 为 streaming_stack_preserves_backpressure_context_and_finalizers 准备 received 场景数据
    received = []
    # 为 streaming_stack_preserves_backpressure_context_and_finalizers 准备 finalized 场景数据
    finalized = []
    # 为 streaming_stack_preserves_backpressure_context_and_finalizers 准备 blocking_send 场景数据
    blocking_send = asyncio.Event()
    # 为 streaming_stack_preserves_backpressure_context_and_finalizers 准备 release_send 场景数据
    release_send = asyncio.Event()

    # 定义异步函数 receive，封装此处处理步骤
    async def receive():
        # None of these SSE wrappers should prefetch receive or create a disconnect listener.
        raise AssertionError("unexpected receive")

    # 定义异步函数 app，接收 asgi_scope, asgi_receive, send
    async def app(asgi_scope, asgi_receive, send):
        # No task groups or context copies are introduced between the endpoint and caller.
        assert asyncio.current_task() is task and _current_language.get() == "en"
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 send 完成 app 此阶段的边界操作
            await send({"type": "http.response.start", "status": 200, "headers": [(b"server", b"private")]})
            # 逐轮处理 此处限定的输入，使 app 按声明的范围推进
            for chunk in (b"data: one\n\n", b"data: two\n\n"):
                # 等待 send 完成 app 此阶段的边界操作
                await send({"type": "http.response.body", "body": chunk, "more_body": True})
            # 等待 send 完成 app 此阶段的边界操作
            await send({"type": "http.response.body", "body": b"", "more_body": False})
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Finalizers still run in the request language even when sending fails or is cancelled.
            finalized.append(_current_language.get())

    # 定义异步函数 send，接收 message
    async def send(message):
        # The first body's blocked sender must also block production of the second body.
        received.append(message)
        # 依据 message.get 区分处理路径，保证 send 只执行适用分支
        if message.get("body") == b"data: one\n\n":
            # 调用 blocking_send.set 完成 send 此阶段的边界操作
            blocking_send.set()
            # 等待 release_send.wait 完成 send 此阶段的边界操作
            await release_send.wait()
            # 用 failure 守住此处前置约束，不满足合法路径时立即拒绝继续
            if failure:
                # 终止 send 此条失败路径，将异常交给调用方决定后续处理
                raise failure()

    # 定义异步函数 release，封装此处处理步骤
    async def release():
        # Independent test task observes the blocked sender without adding production-side tasks.
        await blocking_send.wait()
        # 核对 len、received 满足 release 的预期契约
        assert len(received) == 2
        # 调用 release_send.set 完成 release 此阶段的边界操作
        release_send.set()

    # 为 streaming_stack_preserves_backpressure_context_and_finalizers 准备 wrapper 场景数据
    wrapper = app
    # 逐轮处理 mw.RequestLogMiddleware、mw.LanguageMiddleware、mw.SecurityHead…，使 test_streaming_stack_preserves_backpressure…
    for kind in (
        mw.RequestLogMiddleware,
        mw.LanguageMiddleware,
        mw.SecurityHeadersMiddleware,
        mw.GlobalRateLimitMiddleware,
        mw.OperationCommentMiddleware,
        mw.HTTPSRedirectMiddleware,
    ):
        # 为 streaming_stack_preserves_backpressure_context_and_finalizers 准备 wrapper 场景数据
        wrapper = kind(wrapper)
    # 为 streaming_stack_preserves_backpressure_context_and_finalizers 准备 observer 场景数据
    observer = asyncio.create_task(release())
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Failure type must propagate intact, rather than an ExceptionGroup from a relay task.
        if failure:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 streaming_stack_preserves_backpressure_context_and_finalizers 通过
            with pytest.raises(failure):
                # 等待 wrapper 完成 test_streaming_stack_preserves_backpressure_context_and_finalizers 此阶段的边界操作
                await wrapper(scope(), receive, send)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 等待 wrapper 完成 test_streaming_stack_preserves_backpressure_context_and_finalizers 此阶段的边界操作
            await wrapper(scope(), receive, send)
            # 核对 Constant.join、message.get、received 满足 streaming_stack_preserves_backpressure_context_and_finalizers 的预…
            assert b"".join(message.get("body", b"") for message in received) == b"data: one\n\ndata: two\n\n"
        # 核对 finalized、original_language、_current_language.get 满足 streaming_stack_preserves_backpressure_context_and_fi…
        assert finalized == ["en"] and _current_language.get() == original_language
        # 核对 dict、received 满足 streaming_stack_preserves_backpressure_context_and_finalizers 的预期契约
        assert b"server" not in dict(received[0]["headers"])
        # 核对 dict、received 满足 streaming_stack_preserves_backpressure_context_and_finalizers 的预期契约
        assert dict(received[0]["headers"])[b"x-frame-options"] == b"DENY"
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Always collect the test-only observer so failures cannot leak tasks into later tests.
        await observer


# 验证 comment_body_is_replayed_once_to_fresh_request 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_comment_body_is_replayed_once_to_fresh_request(monkeypatch):
    # The management compatibility path may inspect JSON before a router creates another Request.
    monkeypatch.setattr(settings, "OPERATION_COMMENT_REQUIRED", True)
    # 为 comment_body_is_replayed_once_to_fresh_request 准备 raw 场景数据
    raw = b'{"comment":"approved", "name":"untouched"}'
    # 为 comment_body_is_replayed_once_to_fresh_request 准备 messages 场景数据
    messages = iter(
        [
            {"type": "http.request", "body": raw[:9], "more_body": True},
            {"type": "http.request", "body": raw[9:], "more_body": False},
            {"type": "http.disconnect"},
        ]
    )

    # 定义异步函数 receive，封装此处处理步骤
    async def receive():
        # A second read after replay must consume the real disconnect, not a fabricated empty request forever.
        return next(messages)

    # 定义异步函数 endpoint，接收 request
    async def endpoint(request):
        # Exact input bytes and operation metadata survive the middleware-created Request boundary.
        assert await request.body() == raw
        # 核对 request.state.operation_comment 满足 endpoint 的预期契约
        assert request.state.operation_comment == "approved"
        # 核对 request.receive 满足 endpoint 的预期契约
        assert await request.receive() == {"type": "http.disconnect"}
        # 将 Response 交还调用方，作为 endpoint 的处理结果
        return Response(status_code=204)

    # 为 comment_body_is_replayed_once_to_fresh_request 准备 request_scope 场景数据
    request_scope = scope()
    # 为 comment_body_is_replayed_once_to_fresh_request 准备 request_scope['path'] 场景数据
    request_scope["path"] = "/api/v1/projects"
    # 核对 Await.status_code、dispatch、mw.OperationCommentMiddleware、endpoin… 满足 comment_body_is_replayed_once_to_fresh_re…
    assert (await dispatch(mw.OperationCommentMiddleware, Request(request_scope, receive), endpoint)).status_code == 204


# 验证 non_http_passthrough 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "kind",
    [
        mw.LanguageMiddleware,
        mw.RequestLogMiddleware,
        mw.SecurityHeadersMiddleware,
        mw.GlobalRateLimitMiddleware,
        mw.OperationCommentMiddleware,
        mw.HTTPSRedirectMiddleware,
    ],
)
@pytest.mark.parametrize("transport", ["lifespan", "websocket"])
async def test_non_http_passthrough(kind, transport):
    # Non-HTTP scopes need no headers, request method or HTTP-specific receive semantics.
    received_scope = {"type": transport}
    # 为 non_http_passthrough 准备 callbacks 场景数据
    callbacks = []

    # 定义异步函数 app，接收 current_scope, receive, send
    async def app(current_scope, receive, send):
        # 通过 callbacks.append 维护 app 的阶段集合，使后续成员处理基于最新状态
        callbacks.append(current_scope)

    # 等待 kind(…) 完成 test_non_http_passthrough 此阶段的边界操作
    await kind(app)(received_scope, None, None)
    # 核对 callbacks、received_scope 满足 non_http_passthrough 的预期契约
    assert callbacks == [received_scope]
