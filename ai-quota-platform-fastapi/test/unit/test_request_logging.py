"""Observable HTTP/business outcomes, streaming completion and credential-safe diagnostics."""

# Real ASGI/error adapters are exercised with in-memory transport and audit persistence.
import asyncio

# 装配 AsyncIterator 依赖，使 test_request_logging 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 json 依赖，使 test_request_logging 使用标准接口完成其职责
import json

# 装配 logging 依赖，使 test_request_logging 使用标准接口完成其职责
import logging

# 装配 Path 依赖，使 test_request_logging 使用标准接口完成其职责
from pathlib import Path

# 装配 Any, cast 依赖，使 test_request_logging 使用标准接口完成其职责
from typing import Any, cast

# 装配 AsyncMock 依赖，使 test_request_logging 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Depends, HTTPException

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.exceptions import RequestValidationError

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import RedirectResponse, Response

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_request_logging 使用标准接口完成其职责
import pytest

# 装配 Request 依赖，使 test_request_logging 使用标准接口完成其职责
from starlette.requests import Request

# 装配 Message, Receive, Scope, Send 依赖，使 test_request_logging 使用标准接口完成其职责
from starlette.types import Message, Receive, Scope, Send

# 复用真实实现 app.core.api_response，避免在本模块复制其规则
from app.core.api_response import error_response

# 复用真实实现 app.core.capacity，避免在本模块复制其规则
from app.core.capacity import CapacityFastAPI

# 复用真实实现 app.core.exceptions，避免在本模块复制其规则
from app.core.exceptions import (
    global_exception_handler,
    http_exception_handler,
    request_validation_error_handler,
    supply_api_error_handler,
)

# 复用真实实现 app.core.log_safety，避免在本模块复制其规则
from app.core.log_safety import safe_error_body

# 复用真实实现 app.core.logging_config，避免在本模块复制其规则
from app.core.logging_config import AccessCompletionFilter, LogFormatter

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import GlobalRateLimitMiddleware, RequestLogMiddleware, TraceMiddleware

# 复用真实实现 app.core.request_logging，避免在本模块复制其规则
from app.core.request_logging import RequestLogContext, bind_request, current, request_step

# 复用真实实现 app.core.response，避免在本模块复制其规则
from app.core.response import success

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit as audit

# 复用真实实现 app.domains.integrations.request_audit_middleware，避免在本模块复制其规则
from app.domains.integrations.request_audit_middleware import RequestAuditMiddleware

# 复用真实实现 app.domains.integrations.response_capture，避免在本模块复制其规则
from app.domains.integrations.response_capture import ResponseCapture

# 复用真实实现 app.domains.supply.api_support，避免在本模块复制其规则
from app.domains.supply.api_support import SupplyApiError


class EventRecord(logging.LogRecord):
    """Describe the structured extras provided by the production event logger."""

    # 固定 fields 的字段类型边界，供构造与后续校验保持一致
    fields: dict[str, Any]


def events(caplog: pytest.LogCaptureFixture, name: str) -> list[EventRecord]:
    """Select structured events instead of depending on incidental formatter text."""
    # 将 cast、EventRecord、record、caplog.records、name 交还调用方，作为 events 的处理结果
    return [cast(EventRecord, record) for record in caplog.records if getattr(record, "event", None) == name]


def application() -> CapacityFastAPI:
    """Use the production outer middleware order without startup, Redis or database connections."""
    # 为 application 准备 app 场景数据
    app = CapacityFastAPI()
    # 为 application 准备 app.state.cors_origins 场景数据
    app.state.cors_origins = ["https://browser.test"]
    # 调用 app.add_exception_handler 完成 application 此阶段的边界操作
    app.add_exception_handler(Exception, global_exception_handler)
    # 调用 app.add_exception_handler 完成 application 此阶段的边界操作
    app.add_exception_handler(HTTPException, http_exception_handler)
    # 调用 app.add_exception_handler 完成 application 此阶段的边界操作
    app.add_exception_handler(SupplyApiError, supply_api_error_handler)
    # 将 app 交还调用方，作为 application 的处理结果
    return app


@pytest.mark.parametrize(
    "status", [200, 201, 202, 204, 304, 307, 400, 401, 403, 404, 409, 413, 422, 429, 500, 502, 503, 504]
)
async def test_every_http_class_has_one_terminal_summary(status: int, caplog: pytest.LogCaptureFixture) -> None:
    """Access summaries use the actual emitted status and business diagnostics retain direct-return reasons."""
    # 调用 caplog.set_level 完成 test_every_http_class_has_one_terminal_summary 此阶段的边界操作
    caplog.set_level(logging.INFO)
    # 为 every_http_class_has_one_terminal_summary 准备 app 场景数据
    app = application()

    # 定义异步函数 endpoint，接收 request
    @app.get("/api/v1/probe")
    async def endpoint(request: Request) -> Response:
        # Exercise both response families that previously bypassed exception logging.
        if status >= 400:
            # 将 error_response、request、status 交还调用方，作为 endpoint 的处理结果
            return error_response(request, "synthetic_rejected", "safe message", status_code=status)
        # 将 Response、status 交还调用方，作为 endpoint 的处理结果
        return Response(status_code=status)

    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 保留 response 的实际执行结果，供 every_http_class_has_one_terminal_summary 核对行为
        response = await client.get("/api/v1/probe")
    # 为 every_http_class_has_one_terminal_summary 准备 (summary,) 场景数据
    (summary,) = events(caplog, "request.finished")
    # 核对 response.status_code、status、summary.fields 满足 every_http_class_has_one_terminal_summary 的预期契约
    assert response.status_code == summary.fields["http_status"] == status
    # 核对 summary.fields 满足 every_http_class_has_one_terminal_summary 的预期契约
    assert summary.fields["response_complete"] is True
    # 核对 summary.fields 满足 every_http_class_has_one_terminal_summary 的预期契约
    assert summary.fields["route"] == "/api/v1/probe"
    # 核对 summary.fields 满足 every_http_class_has_one_terminal_summary 的预期契约
    assert summary.fields["peer_ip"] == "127.0.0.1" and summary.fields["http_version"] == "1.1"
    # 核对 summary.fields 满足 every_http_class_has_one_terminal_summary 的预期契约
    assert summary.fields["duration_ms"] >= summary.fields["header_ms"]
    # 依据 status 区分处理路径，保证 test_every_http_class_has_one_terminal_summary 只执行适用分支
    if status >= 400:
        # 为 every_http_class_has_one_terminal_summary 准备 (diagnostic,) 场景数据
        (diagnostic,) = events(caplog, "request.result")
        # 核对 diagnostic.fields 满足 every_http_class_has_one_terminal_summary 的预期契约
        assert diagnostic.fields["reason"] == "synthetic_rejected"
        # 核对 diagnostic.levelno、logging.ERROR、status、logging.INFO、logging.WAR… 满足 every_http_class_has_one_terminal_sum…
        assert diagnostic.levelno == (
            logging.ERROR if status >= 500 else logging.INFO if status == 404 else logging.WARNING
        )
    # 核对 current.get 满足 every_http_class_has_one_terminal_summary 的预期契约
    assert current.get() is None


async def test_early_limit_and_framework_500_are_observed(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """The observer surrounds both middleware short-circuits and the framework's final 500 sender."""
    # 调用 caplog.set_level 完成 test_early_limit_and_framework_500_are_observed 此阶段的边界操作
    caplog.set_level(logging.INFO)
    # 为 early_limit_and_framework_500_are_observed 准备 app 场景数据
    app = application()
    # 调用 app.add_middleware 完成 test_early_limit_and_framework_500_are_observed 此阶段的边界操作
    app.add_middleware(GlobalRateLimitMiddleware)
    # 为 early_limit_and_framework_500_are_observed 准备 allowed 场景数据
    allowed = AsyncMock(return_value=False)
    # 为 early_limit_and_framework_500_are_observed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr("app.utils.redis_client.rate_limit_check", allowed)

    # 定义异步函数 endpoint，封装此处处理步骤
    @app.get("/api/v1/probe")
    async def endpoint() -> Response:
        # 终止 endpoint 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("password=FAKE_PASSWORD")

    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
    ) as client:
        # 核对 Await.status_code、client.get 满足 early_limit_and_framework_500_are_observed 的预期契约
        assert (await client.get("/api/v1/probe")).status_code == 429
        # 为 early_limit_and_framework_500_are_observed 准备 allowed.return_value 场景数据
        allowed.return_value = True
        # 核对 Await.status_code、client.get 满足 early_limit_and_framework_500_are_observed 的预期契约
        assert (await client.get("/api/v1/probe")).status_code == 500
    # 为 early_limit_and_framework_500_are_observed 准备 summaries 场景数据
    summaries = events(caplog, "request.finished")
    # 核对 item、summaries、item.fields 满足 early_limit_and_framework_500_are_observed 的预期契约
    assert [(item.fields["http_status"], item.fields["reason"]) for item in summaries] == [
        (429, "COMMON_RATE_LIMITED"),
        (500, "RuntimeError"),
    ]
    # The stack is available once in the application diagnostics, redacted by the actual file formatter.
    stacks = [record for record in caplog.records if record.name == "app.request_errors" and record.exc_info]
    # 核对 len、stacks、LogFormatter(…).format、LogFormatter 满足 early_limit_and_framework_500_are_observed 的预期契约
    assert len(stacks) == 1 and "FAKE_PASSWORD" not in LogFormatter().format(stacks[0])


async def test_source_status_and_effective_status_are_distinct(caplog: pytest.LogCaptureFixture) -> None:
    """Logging does not silently change the supply adapter's existing wire contract."""
    # 调用 caplog.set_level 完成 test_source_status_and_effective_status_are_distinct 此阶段的边界操作
    caplog.set_level(logging.INFO)
    # 为 source_status_and_effective_status_are_distinct 准备 app 场景数据
    app = application()

    # 定义异步函数 endpoint，封装此处处理步骤
    @app.get("/api/v1/probe")
    async def endpoint() -> Response:
        # 终止 endpoint 此条失败路径，将异常交给调用方决定后续处理
        raise SupplyApiError("synthetic_unavailable", "safe message", status_code=503)

    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 保留 response 的实际执行结果，供 source_status_and_effective_status_are_distinct 核对行为
        response = await client.get("/api/v1/probe")
    # 为 source_status_and_effective_status_are_distinct 准备 (summary,) 场景数据
    (summary,) = events(caplog, "request.finished")
    # 核对 response.status_code、summary.fields 满足 source_status_and_effective_status_are_distinct 的预期契约
    assert response.status_code == summary.fields["http_status"] == 400
    # 核对 summary.fields 满足 source_status_and_effective_status_are_distinct 的预期契约
    assert summary.fields["source_status"] == 503
    # 核对 summary.fields 满足 source_status_and_effective_status_are_distinct 的预期契约
    assert summary.fields["outcome"] == "failed"


async def test_success_envelope_does_not_hide_dependency_cleanup_failure(caplog: pytest.LogCaptureFixture) -> None:
    """A prepared 200 response cannot claim transaction success when dependency cleanup fails afterward."""
    # Exercise the framework's real yield-dependency cleanup rather than logging a synthetic final result.
    caplog.set_level(logging.INFO)
    # 为 success_envelope_does_not_hide_dependency_cleanup_failure 准备 app 场景数据
    app = application()

    # 定义异步函数 transaction，封装此处处理步骤
    async def transaction() -> AsyncIterator[None]:
        # 向调用方逐项交付 空值
        yield
        # 终止 transaction 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("synthetic_commit_failure")

    # 定义异步函数 endpoint，封装此处处理步骤
    @app.post("/api/v1/probe", dependencies=[Depends(transaction)])
    async def endpoint() -> Response:
        # 调用 bind_request 完成 endpoint 此阶段的边界操作
        bind_request(action="resource.update", stage="mutation")
        # 将 success 交还调用方，作为 endpoint 的处理结果
        return success()

    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
    ) as client:
        # 保留 response 的实际执行结果，供 success_envelope_does_not_hide_dependency_cleanup_failure 核对行为
        response = await client.post("/api/v1/probe")
    # 为 success_envelope_does_not_hide_dependency_cleanup_failure 准备 (summary,) 场景数据
    (summary,) = events(caplog, "request.finished")
    # 核对 response.status_code、summary.fields 满足 success_envelope_does_not_hide_dependency_cleanup_failure 的预期契约
    assert summary.fields["http_status"] == response.status_code
    # 核对 summary.fields 满足 success_envelope_does_not_hide_dependency_cleanup_failure 的预期契约
    assert summary.fields["outcome"] == "failed" and summary.fields["source_status"] == 500
    # 核对 events(…)[索引].levelno、logging.ERROR、events、caplog 满足 success_envelope_does_not_hide_dependency_cleanup_failure…
    assert events(caplog, "request.result")[0].levelno == logging.ERROR


async def test_200_decisions_and_concurrent_request_isolation(caplog: pytest.LogCaptureFixture) -> None:
    """A challenge is distinguishable from success, with no identity/reason leaking between tasks."""
    # 调用 caplog.set_level 完成 test_200_decisions_and_concurrent_request_isolation 此阶段的边界操作
    caplog.set_level(logging.INFO)
    # 为 200_decisions_and_concurrent_request_isolation 准备 app 场景数据
    app = application()

    # 定义异步函数 endpoint，接收 identity
    @app.post("/api/v1/probe/{identity}")
    async def endpoint(identity: int) -> Response:
        # 调用 bind_request 完成 endpoint 此阶段的边界操作
        bind_request(user_id=identity, enterprise_id=identity + 10, action="auth.login")
        # 调用 request_step 完成 endpoint 此阶段的边界操作
        request_step("password_verified")
        # 等待 asyncio.sleep 完成 endpoint 此阶段的边界操作
        await asyncio.sleep(0)
        # 根据 identity 识别可提前完成的路径，避免继续执行后续步骤
        if identity == 1:
            # 将 success 交还调用方，作为 endpoint 的处理结果
            return success(data={"two_factor_required": True, "challenge_token": "FAKE_CHALLENGE"})
        # 将 success 交还调用方，作为 endpoint 的处理结果
        return success(data={"token": "FAKE_TOKEN"}, message_key="COMMON_LOGIN_SUCCESS")

    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 等待 asyncio.gather 完成 test_200_decisions_and_concurrent_request_isolation 此阶段的边界操作
        await asyncio.gather(client.post("/api/v1/probe/1"), client.post("/api/v1/probe/2"))
    # 按此处筛选与映射规则准备 results，限定后续处理的数据范围
    results = {item.fields["user_id"]: item.fields for item in events(caplog, "request.finished")}
    # 核对 results 满足 200_decisions_and_concurrent_request_isolation 的预期契约
    assert results[1]["outcome"] == "challenge_required" and results[1]["reason"] == "second_factor_required"
    # 核对 results 满足 200_decisions_and_concurrent_request_isolation 的预期契约
    assert results[2]["outcome"] == "completed" and results[2]["reason"] == "COMMON_LOGIN_SUCCESS"
    # 核对 len、events、caplog 满足 200_decisions_and_concurrent_request_isolation 的预期契约
    assert len(events(caplog, "request.step")) == 2
    # 核对 caplog.text 满足 200_decisions_and_concurrent_request_isolation 的预期契约
    assert "FAKE_CHALLENGE" not in caplog.text and "FAKE_TOKEN" not in caplog.text
    # 核对 current.get 满足 200_decisions_and_concurrent_request_isolation 的预期契约
    assert current.get() is None


@pytest.mark.parametrize("mode", ["completed", "error", "policy", "exception", "disconnect", "send_failure"])
async def test_stream_end_is_independent_of_headers_and_billing(
    mode: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Real audit/send observation captures explicit error frames, failure and disconnect without buffering the stream."""
    # 调用 caplog.set_level 完成 test_stream_end_is_independent_of_headers_and_billing 此阶段的边界操作
    caplog.set_level(logging.INFO)
    # 为 stream_end_is_independent_of_headers_and_billing 准备 snapshots 场景数据
    snapshots = []

    # 定义异步函数 persist，接收 snapshot
    async def persist(snapshot: dict[str, Any]) -> None:
        # 通过 snapshots.append 维护 persist 的阶段集合，使后续成员处理基于最新状态
        snapshots.append(dict(snapshot))

    # 为 stream_end_is_independent_of_headers_and_billing 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "persist", persist)

    # 定义异步函数 downstream，接收 scope, receive, send
    async def downstream(scope: Scope, receive: Receive, send: Send) -> None:
        # 等待 audit.emit 完成 downstream 此阶段的边界操作
        await audit.emit(streaming=True, gateway_status="accounted", stage="settlement")
        # 等待 send 完成 downstream 此阶段的边界操作
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"text/event-stream")]})
        # A stream has no completion summary while the body is still being sent.
        assert not events(caplog, "request.finished")
        # 等待 send 完成 downstream 此阶段的边界操作
        await send(
            {"type": "http.response.body", "body": b'data: {"delta":"PRIVATE_MODEL_CONTENT"}\n\n', "more_body": True}
        )
        # 用 mode 守住此处前置约束，不满足合法路径时立即拒绝继续
        if mode == "exception":
            # 终止 downstream 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("synthetic_stream_failure")
        # 依据 mode 区分处理路径，保证 downstream 只执行适用分支
        if mode == "disconnect":
            # 等待 receive 完成 downstream 此阶段的边界操作
            await receive()
            # 在 downstream 此路径结束处理，避免落入后续不适用的操作
            return
        # 依据 mode 区分处理路径，保证 downstream 只执行适用分支
        if mode in {"error", "policy"}:
            # 为 downstream 准备 payload 场景数据
            payload = {
                "error": {
                    "code": "synthetic_error",
                    "type": "content_policy_error" if mode == "policy" else "api_error",
                }
            }
            # 为 downstream 准备 frame 场景数据
            frame = b"event: error\ndata: " + json.dumps(payload).encode() + b"\n\n"
            # Split an error across transport chunks to exercise actual SSE parsing boundaries.
            for chunk in (frame[:13], frame[13:]):
                # 等待 send 完成 downstream 此阶段的边界操作
                await send({"type": "http.response.body", "body": chunk, "more_body": True})
        # 等待 send 完成 downstream 此阶段的边界操作
        await send({"type": "http.response.body", "body": b"", "more_body": False})

    # 定义异步函数 send，接收 message
    async def send(message: Message) -> None:
        # 用 mode、message 守住此处前置约束，不满足合法路径时立即拒绝继续
        if mode == "send_failure" and message["type"] == "http.response.body":
            # 终止 send 此条失败路径，将异常交给调用方决定后续处理
            raise OSError("synthetic_peer_closed")

    # 为 stream_end_is_independent_of_headers_and_billing 准备 scope 场景数据
    scope: Scope = {
        "type": "http",
        "path": "/v1/chat/completions",
        "method": "POST",
        "headers": [],
        "query_string": b"",
    }
    # 为 stream_end_is_independent_of_headers_and_billing 准备 app 场景数据
    app = TraceMiddleware(RequestLogMiddleware(RequestAuditMiddleware(downstream)))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 app 完成 test_stream_end_is_independent_of_headers_and_billing 此阶段的边界操作
        await app(scope, AsyncMock(return_value={"type": "http.disconnect"}), send)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (OSError, RuntimeError):
        # 核对 mode 满足 stream_end_is_independent_of_headers_and_billing 的预期契约
        assert mode in {"exception", "send_failure"}
    # 为 stream_end_is_independent_of_headers_and_billing 准备 (summary,) 场景数据
    (summary,) = events(caplog, "request.finished")
    # 为 stream_end_is_independent_of_headers_and_billing 准备 expected 场景数据
    expected = {
        "error": "failed",
        "policy": "rejected",
        "exception": "failed",
        "disconnect": "disconnected",
        "send_failure": "disconnected",
    }.get(mode, "completed")
    # 核对 expected、summary.fields 满足 stream_end_is_independent_of_headers_and_billing 的预期契约
    assert summary.fields["http_status"] == 200 and summary.fields["outcome"] == expected
    # 核对 expected、snapshots 满足 stream_end_is_independent_of_headers_and_billing 的预期契约
    assert snapshots[-1]["status"] == expected and snapshots[-1]["gateway_status"] == "accounted"
    # 核对 len、events、caplog 满足 stream_end_is_independent_of_headers_and_billing 的预期契约
    assert len(events(caplog, "request.started")) == 1
    # 核对 json.dumps、snapshots 满足 stream_end_is_independent_of_headers_and_billing 的预期契约
    assert "PRIVATE_MODEL_CONTENT" not in json.dumps(snapshots)
    # 核对 caplog.text 满足 stream_end_is_independent_of_headers_and_billing 的预期契约
    assert "PRIVATE_MODEL_CONTENT" not in caplog.text


async def test_safe_redirect_and_ticket_template(caplog: pytest.LogCaptureFixture) -> None:
    """Both matched and early paths hide SSO tickets; redirect targets omit query credentials."""
    # 调用 caplog.set_level 完成 test_safe_redirect_and_ticket_template 此阶段的边界操作
    caplog.set_level(logging.INFO)
    # 为 safe_redirect_and_ticket_template 准备 app 场景数据
    app = application()

    # 定义异步函数 endpoint，接收 ticket
    @app.get("/api/v1/auth/sso/session/{ticket}")
    async def endpoint(ticket: str) -> Response:
        # 将 RedirectResponse 交还调用方，作为 endpoint 的处理结果
        return RedirectResponse("https://frontend.test/login?sso_ticket=FAKE_REDIRECT", status_code=303)

    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 等待 client.get 完成 test_safe_redirect_and_ticket_template 此阶段的边界操作
        await client.get("/api/v1/auth/sso/session/FAKE_TICKET")
    # 按此处筛选与映射规则准备 relevant，限定后续处理的数据范围
    relevant = [item for item in caplog.records if getattr(item, "event", "").startswith("request.")]
    # 核对 all、item、relevant、item.getMessage 满足 safe_redirect_and_ticket_template 的预期契约
    assert all("FAKE_" not in item.getMessage() for item in relevant)
    # 核对 events(…)[索引].fields[索引].endswith、events(…)[索引].fields、events、ca… 满足 safe_redirect_and_ticket_template 的预期契约
    assert events(caplog, "request.finished")[0].fields["route"].endswith("/{ticket}")
    # 核对 events(…)[索引].fields、events、caplog 满足 safe_redirect_and_ticket_template 的预期契约
    assert events(caplog, "request.redirect")[0].fields["target"] == "https://frontend.test/login"


@pytest.mark.parametrize("kind", ["json", "sse", "text"])
def test_error_evidence_redacts_credentials_but_preserves_reason(kind: str) -> None:
    """Audit evidence is protected independently of application response bytes."""
    # 为 error_evidence_redacts_credentials_but_preserves_reason 准备 payload 场景数据
    payload = {
        "error": {
            "code": "provider_unavailable",
            "message": "api_key=FAKE_MESSAGE",
            "refresh_token": "FAKE_TOKEN",
            "password": "FAKE_PASSWORD",
            "headers": {"x-api-key": "FAKE_HEADER_KEY"},
        }
    }
    # 依据 kind 区分处理路径，保证 test_error_evidence_redacts_credentials_but_preserves_reason 只执行适用分支
    if kind == "json":
        # 为 error_evidence_redacts_credentials_but_preserves_reason 准备 (body, content_type) 场景数据
        body, content_type = json.dumps(payload), "application/json"
    # 依据 kind 区分处理路径，保证 test_error_evidence_redacts_credentials_but_preserves_reason 只执行适用分支
    elif kind == "sse":
        # 为 error_evidence_redacts_credentials_but_preserves_reason 准备 (body, content_type) 场景数据
        body, content_type = "event: error\ndata: " + json.dumps(payload) + "\n\n", "text/event-stream"
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 error_evidence_redacts_credentials_but_preserves_reason 准备 (body, content_type) 场景数据
        body, content_type = "provider_unavailable api_key=FAKE_MESSAGE", "text/plain"
    # 为 error_evidence_redacts_credentials_but_preserves_reason 准备 capture 场景数据
    capture = ResponseCapture(content_type=content_type)
    # 通过 capture.append 维护 test_error_evidence_redacts_credentials_but_preserves_reason 的阶段集合，使后续成员处理基于最新状态
    capture.append(body.encode())
    # 为 error_evidence_redacts_credentials_but_preserves_reason 准备 snapshot 场景数据
    snapshot = capture.snapshot(complete=True)
    # 核对 snapshot 满足 error_evidence_redacts_credentials_but_preserves_reason 的预期契约
    assert snapshot is not None
    # 核对 snapshot 满足 error_evidence_redacts_credentials_but_preserves_reason 的预期契约
    assert "FAKE_" not in snapshot["body"] and "provider_unavailable" in snapshot["body"]
    # 核对 snapshot、len、body.encode 满足 error_evidence_redacts_credentials_but_preserves_reason 的预期契约
    assert snapshot["total_bytes"] == len(body.encode()) and snapshot["complete"] is True


@pytest.mark.parametrize("newline", ["\n", "\r", "\r\n"])
def test_multiline_sse_and_truncated_json_keep_error_code_without_private_data(newline: str) -> None:
    """Chunk bounds and SSE line conventions must not bypass the diagnostic redaction boundary."""
    # 为 multiline_sse_and_truncated_json_keep_error_code_without_private_data 准备 lines 场景数据
    lines = [
        "event: error",
        'data: {"error":{"code":"provider_error",',
        'data: "messages":[{"content":"FAKE_PROMPT"}], "refresh_token":"FAKE_TOKEN"}}',
        "",
        "",
    ]
    # 为 multiline_sse_and_truncated_json_keep_error_code_without_private_data 准备 body 场景数据
    body = newline.join(lines)
    # 为 multiline_sse_and_truncated_json_keep_error_code_without_private_data 准备 cleaned 场景数据
    cleaned = safe_error_body(body, "text/event-stream")
    # 核对 cleaned 满足 multiline_sse_and_truncated_json_keep_error_code_without_private_data 的预期契约
    assert "FAKE_" not in cleaned and "provider_error" in cleaned
    # 核对 cleaned.endswith、newline 满足 multiline_sse_and_truncated_json_keep_error_code_without_private_data 的预期契约
    assert cleaned.endswith(newline * 2)
    # An incomplete structured value must not leave the remainder of a prompt in the audit snapshot.
    partial = '{"error":{"code":"provider_error", "messages":[{"content":"FAKE_PROMPT'
    # 为 multiline_sse_and_truncated_json_keep_error_code_without_private_data 准备 cleaned 场景数据
    cleaned = safe_error_body(partial, "application/json")
    # 核对 cleaned 满足 multiline_sse_and_truncated_json_keep_error_code_without_private_data 的预期契约
    assert "FAKE_" not in cleaned and "provider_error" in cleaned


def test_httpx_and_native_access_redaction_does_not_mutate_records() -> None:
    """Existing file handlers retain their destinations and receive protected messages."""
    # 为 httpx_and_native_access_redaction_does_not_mutate_records 准备 formatter 场景数据
    formatter = LogFormatter()
    # 为 httpx_and_native_access_redaction_does_not_mutate_records 准备 cases 场景数据
    cases = [
        (
            "httpx",
            'HTTP Request: %s %s "%s %s"',
            ("POST", "https://user:FAKE_PASSWORD@provider.test/v1?api_key=FAKE_KEY", "HTTP/1.1", 503),
        ),
        (
            "uvicorn.access",
            '%s - "%s %s HTTP/%s" %d',
            ("127.0.0.1", "POST", "/api/v1/auth/sso/session/FAKE_TICKET?code=FAKE_CODE", "1.1", 200),
        ),
    ]
    # 逐轮处理 cases，使 test_httpx_and_native_access_redaction_does_not_mutate_records 按声明的范围推进
    for name, message, args in cases:
        # 为 httpx_and_native_access_redaction_does_not_mutate_records 准备 record 场景数据
        record = logging.LogRecord(name, logging.INFO, __file__, 1, message, args, None)
        # 为 httpx_and_native_access_redaction_does_not_mutate_records 准备 rendered 场景数据
        rendered = formatter.format(record)
        # 核对 rendered 满足 httpx_and_native_access_redaction_does_not_mutate_records 的预期契约
        assert "FAKE_" not in rendered
        # Existing log collectors rely on Formatter's derived fields while the original format arguments remain intact.
        assert record.message in rendered and record.asctime in rendered
        # 核对 record.message 满足 httpx_and_native_access_redaction_does_not_mutate_records 的预期契约
        assert "FAKE_" not in record.message
        # 核对 record.msg、message、record.args、args 满足 httpx_and_native_access_redaction_does_not_mutate_records 的预期契约
        assert record.msg == message and record.args == args


def test_native_access_filter_only_removes_observed_header_summary() -> None:
    """Protocol errors outside the application and explicit lifecycle events must remain visible."""
    # 为 native_access_filter_only_removes_observed_header_summary 准备 native 场景数据
    native = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, '%s - "%s %s HTTP/%s" %d', (), None)
    # 为 native_access_filter_only_removes_observed_header_summary 准备 structured 场景数据
    structured = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, "event=request.finished", (), None)
    # 为 native_access_filter_only_removes_observed_header_summary 准备 policy 场景数据
    policy = AccessCompletionFilter()
    # 核对 policy.filter、native 满足 native_access_filter_only_removes_observed_header_summary 的预期契约
    assert policy.filter(native)
    # 为 native_access_filter_only_removes_observed_header_summary 准备 token 场景数据
    token = current.set(RequestLogContext())
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 核对 policy.filter、structured、native 满足 native_access_filter_only_removes_observed_header_summary 的预期契约
        assert not policy.filter(native) and policy.filter(structured)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 current.reset 完成 test_native_access_filter_only_removes_observed_header_summary 此阶段的边界操作
        current.reset(token)


def test_exception_formatter_hides_positional_sql_parameters() -> None:
    """Database tracebacks retain their stack and exception class without positional credential values."""
    # Parameter values are not always labeled, so the complete parameter rendering must be masked.
    error = RuntimeError(
        "INSERT INTO example (secret) VALUES (%s)\n[parameters: ('FAKE_PARAMETER',)]\n(database detail)"
    )
    # 为 exception_formatter_hides_positional_sql_parameters 准备 record 场景数据
    record = logging.LogRecord(
        "app.database", logging.ERROR, __file__, 1, "write failed", (), (type(error), error, None)
    )
    # 为 exception_formatter_hides_positional_sql_parameters 准备 rendered 场景数据
    rendered = LogFormatter().format(record)
    # 核对 rendered 满足 exception_formatter_hides_positional_sql_parameters 的预期契约
    assert "FAKE_PARAMETER" not in rendered
    # 核对 rendered 满足 exception_formatter_hides_positional_sql_parameters 的预期契约
    assert "RuntimeError" in rendered and "database detail" in rendered


async def test_audit_fallback_recovery_and_total_failure_have_causes(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Durable fallback is visible without per-stage warning spam or leaking exception messages."""

    # 复用真实实现 app.domains.integrations，避免在本模块复制其规则
    from app.domains.integrations import request_audit_monitor

    # 为 audit_fallback_recovery_and_total_failure_have_causes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(request_audit_monitor, "_notice_times", {})
    # 为 audit_fallback_recovery_and_total_failure_have_causes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(request_audit_monitor, "_state", "database")
    # 为 audit_fallback_recovery_and_total_failure_have_causes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(request_audit_monitor, "_incident_since", None)
    # 调用 caplog.set_level 完成 test_audit_fallback_recovery_and_total_failure_have_causes 此阶段的边界操作
    caplog.set_level(logging.INFO)
    # 为 audit_fallback_recovery_and_total_failure_have_causes 准备 persist 场景数据
    persist = AsyncMock(side_effect=TimeoutError("password=FAKE_DB_PASSWORD"))
    # 为 audit_fallback_recovery_and_total_failure_have_causes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "persist", persist)
    # 为 audit_fallback_recovery_and_total_failure_have_causes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "spool", lambda snapshot: None)
    # 为 audit_fallback_recovery_and_total_failure_have_causes 准备 context 场景数据
    context = audit.AuditContext({"id": "synthetic_audit", "sequence": 0})
    # 为 audit_fallback_recovery_and_total_failure_have_causes 准备 token 场景数据
    token = audit.current.set(context)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 audit.emit 完成 test_audit_fallback_recovery_and_total_failure_have_causes 此阶段的边界操作
        await audit.emit()
        # 等待 audit.emit 完成 test_audit_fallback_recovery_and_total_failure_have_causes 此阶段的边界操作
        await audit.emit()
        # 核对 len、events、caplog 满足 audit_fallback_recovery_and_total_failure_have_causes 的预期契约
        assert len(events(caplog, "audit.spool.fallback")) == 1
        # 为 audit_fallback_recovery_and_total_failure_have_causes 准备 persist.side_effect 场景数据
        persist.side_effect = None
        # 等待 audit.emit 完成 test_audit_fallback_recovery_and_total_failure_have_causes 此阶段的边界操作
        await audit.emit()
        # 核对 len、events、caplog 满足 audit_fallback_recovery_and_total_failure_have_causes 的预期契约
        assert len(events(caplog, "audit.database.recovered")) == 1
        # 为 audit_fallback_recovery_and_total_failure_have_causes 准备 persist.side_effect 场景数据
        persist.side_effect = TimeoutError("FAKE_DB_PASSWORD")

        # 定义函数 unavailable，接收 snapshot
        def unavailable(snapshot: dict[str, Any]) -> None:
            # 终止 unavailable 此条失败路径，将异常交给调用方决定后续处理
            raise OSError("FAKE_DISK_SECRET")

        # 为 audit_fallback_recovery_and_total_failure_have_causes 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(audit, "spool", unavailable)
        # 等待 audit.emit 完成 test_audit_fallback_recovery_and_total_failure_have_causes 此阶段的边界操作
        await audit.emit()
        # 核对 context.recording_failed 满足 audit_fallback_recovery_and_total_failure_have_causes 的预期契约
        assert context.recording_failed
        # 核对 caplog.text 满足 audit_fallback_recovery_and_total_failure_have_causes 的预期契约
        assert "database_error=TimeoutError spool_error=OSError" in caplog.text
        # 核对 caplog.text 满足 audit_fallback_recovery_and_total_failure_have_causes 的预期契约
        assert "FAKE_" not in caplog.text
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 audit.current.reset 完成 test_audit_fallback_recovery_and_total_failure_have_causes 此阶段的边界操作
        audit.current.reset(token)


async def test_upstream_failure_then_200_retains_attempt_and_retry_reasons(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """The production adapter/state machine/API keep evidence of a transient failure behind final HTTP 200."""

    # 复用真实实现 test.unit.test_gateway_transport_failures，避免在本模块复制其规则
    from test.unit.test_gateway_transport_failures import _invoke_api

    # 调用 caplog.set_level 完成 test_upstream_failure_then_200_retains_attempt_and_retry_reasons 此阶段的边界操作
    caplog.set_level(logging.INFO)
    # 为 upstream_failure_then_200_retains_attempt_and_retry_reasons 准备 calls 场景数据
    calls = 0

    # 定义函数 transport，接收 request
    def transport(request: httpx.Request) -> httpx.Response:
        # 复用并允许修改外层函数的状态 calls
        nonlocal calls
        # 推进 calls 的累计状态，让后续判定包含本轮处理结果
        calls += 1
        # 用 calls 守住此处前置约束，不满足合法路径时立即拒绝继续
        if calls == 1:
            # 终止 transport 此条失败路径，将异常交给调用方决定后续处理
            raise httpx.ConnectError("password=FAKE_PROVIDER_SECRET", request=request)
        # 将 httpx.Response 交还调用方，作为 transport 的处理结果
        return httpx.Response(
            200,
            json={
                "id": "synthetic",
                "model": "provider-model",
                "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
            },
        )

    # 保留 (response, _, _) 的实际执行结果，供 upstream_failure_then_200_retains_attempt_and_retry_reasons 核对行为
    response, _, _ = await _invoke_api(monkeypatch, transport, protocol="openai_chat", max_attempts=2)
    # 为 upstream_failure_then_200_retains_attempt_and_retry_reasons 准备 attempts 场景数据
    attempts = events(caplog, "upstream.finished")
    # 核对 response.status_code、calls、len、attempts 满足 upstream_failure_then_200_retains_attempt_and_retry_reasons 的预期契约
    assert response.status_code == 200 and calls == len(attempts) == 2
    # 核对 attempts[索引].fields、attempts 满足 upstream_failure_then_200_retains_attempt_and_retry_reasons 的预期契约
    assert attempts[0].fields["reason"] == "upstream_connect_failed"
    # 核对 attempts[索引].fields、attempts 满足 upstream_failure_then_200_retains_attempt_and_retry_reasons 的预期契约
    assert attempts[0].fields["cause_type"] == "ConnectError"
    # 核对 attempts[索引].fields、attempts 满足 upstream_failure_then_200_retains_attempt_and_retry_reasons 的预期契约
    assert attempts[1].fields["upstream_status"] == 200
    # 核对 events(…)[索引].fields、events、caplog 满足 upstream_failure_then_200_retains_attempt_and_retry_reasons 的预期契约
    assert events(caplog, "upstream.retry_decision")[0].fields["will_retry"] is True
    # 核对 item.fields、events、caplog 满足 upstream_failure_then_200_retains_attempt_and_retry_reasons 的预期契约
    assert [item.fields["decision"] for item in events(caplog, "upstream.retry_decision")] == [
        "retry_scheduled",
        "attempt_terminal",
    ]
    # 核对 caplog.text 满足 upstream_failure_then_200_retains_attempt_and_retry_reasons 的预期契约
    assert "FAKE_PROVIDER_SECRET" not in caplog.text


async def test_http_200_provider_error_has_failed_attempt_and_terminal_reason(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Production HTTP adaptation, audit and access summaries retain an error even when the wire status is 200."""

    # 复用真实实现 test.unit，避免在本模块复制其规则
    from test.unit import test_gateway_transport_failures as gateway_tests

    # The gateway retains its existing usage handling; observability separately identifies the explicit error.
    caplog.set_level(logging.INFO)
    # 为 http_200_provider_error_has_failed_attempt_and_terminal_reason 准备 payload 场景数据
    payload = {
        "error": {"code": "provider_overloaded", "message": "api_key=FAKE_PROVIDER_KEY"},
        "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
    }
    # 为 http_200_provider_error_has_failed_attempt_and_terminal_reason 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway_tests, "FastAPI", application)
    # 为 http_200_provider_error_has_failed_attempt_and_terminal_reason 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "persist", AsyncMock())

    # 定义函数 transport，接收 request
    def transport(request: httpx.Request) -> httpx.Response:
        # 将 httpx.Response、payload 交还调用方，作为 transport 的处理结果
        return httpx.Response(200, json=payload)

    # 保留 (response, _, _) 的实际执行结果，供 http_200_provider_error_has_failed_attempt_and_terminal_reason 核对行为
    response, _, _ = await gateway_tests._invoke_api(monkeypatch, transport, protocol="openai_chat", max_attempts=1)
    # 为 http_200_provider_error_has_failed_attempt_and_terminal_reason 准备 (attempt,) 场景数据
    (attempt,) = events(caplog, "upstream.finished")
    # 为 http_200_provider_error_has_failed_attempt_and_terminal_reason 准备 (summary,) 场景数据
    (summary,) = events(caplog, "request.finished")
    # 核对 response.status_code、attempt.fields、summary.fields 满足 http_200_provider_error_has_failed_attempt_and_terminal_…
    assert attempt.fields["upstream_status"] == 200
    assert response.status_code == summary.fields["http_status"] == 502
    assert "FAKE_PROVIDER_KEY" not in response.text
    assert response.json()["error"]["code"] == "provider_overloaded"
    # 核对 attempt.fields、summary.fields 满足 http_200_provider_error_has_failed_attempt_and_terminal_reason 的预期契约
    assert attempt.fields["outcome"] == summary.fields["outcome"] == "failed"
    # 核对 attempt.fields、summary.fields 满足 http_200_provider_error_has_failed_attempt_and_terminal_reason 的预期契约
    assert attempt.fields["reason"] == summary.fields["reason"] == "provider_overloaded"
    # 核对 caplog.text 满足 http_200_provider_error_has_failed_attempt_and_terminal_reason 的预期契约
    assert "FAKE_PROVIDER_KEY" not in caplog.text


async def test_validation_fields_never_include_rejected_input(caplog: pytest.LogCaptureFixture) -> None:
    """Pydantic diagnostics retain field/type evidence without logging credential input or validator context."""
    # Invoke the real validation exception handler with a deliberately sensitive rejected value.
    caplog.set_level(logging.INFO)
    # 为 validation_fields_never_include_rejected_input 准备 app 场景数据
    app = application()
    # 调用 app.add_exception_handler 完成 test_validation_fields_never_include_rejected_input 此阶段的边界操作
    app.add_exception_handler(RequestValidationError, request_validation_error_handler)

    # 定义异步函数 endpoint，封装此处处理步骤
    @app.post("/api/v1/probe")
    async def endpoint() -> Response:
        # 终止 endpoint 此条失败路径，将异常交给调用方决定后续处理
        raise RequestValidationError(
            [
                {
                    "loc": ("body", "password"),
                    "type": "value_error",
                    "input": "FAKE_PASSWORD",
                    "ctx": {"error": "FAKE_CTX"},
                }
            ]
        )

    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 保留 response 的实际执行结果，供 validation_fields_never_include_rejected_input 核对行为
        response = await client.post("/api/v1/probe")
    # 核对 response.status_code 满足 validation_fields_never_include_rejected_input 的预期契约
    assert response.status_code == 422
    # 核对 response.text 满足 validation_fields_never_include_rejected_input 的预期契约
    assert "FAKE_" not in response.text
    # 核对 response.json 满足 validation_fields_never_include_rejected_input 的预期契约
    assert "input" not in response.json()["detail"][0]
    # 核对 response.json 满足 validation_fields_never_include_rejected_input 的预期契约
    assert "ctx" not in response.json()["detail"][0]
    # 核对 events(…)[索引].fields、events、caplog 满足 validation_fields_never_include_rejected_input 的预期契约
    assert events(caplog, "request.validation")[0].fields["errors"] == [
        {"location": ["body", "password"], "type": "value_error"}
    ]
    # 核对 caplog.text 满足 validation_fields_never_include_rejected_input 的预期契约
    assert "FAKE_" not in caplog.text


@pytest.mark.parametrize("body", [{}, {"token": "FAKE_ACCESS", "refresh_token": "FAKE_REFRESH"}])
async def test_logout_logs_committed_revocation_only_for_verified_session(
    body: dict[str, Any], caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Untrusted input must neither select the target nor be logged."""
    from app.domains.platform.api import auth

    caplog.set_level(logging.INFO)
    app = application()
    db = AsyncMock()
    revoke = AsyncMock()
    monkeypatch.setattr(auth.AuthService, "revoke_session", revoke)
    access = {"user_id": 7, "jti": "actual", "family": "FAKE_FAMILY", "exp": 3000000000}

    @app.post("/api/v1/auth/logout")
    async def endpoint(request: Request) -> Any:
        request.state.verified_session = access
        return await auth.logout(request=request, current_user=auth.User(id=7), db=db)

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.post("/api/v1/auth/logout", json=body)).status_code == 200
    revoke.assert_awaited_once_with(db, user_id=7, access=access)
    assert [item.fields["outcome"] for item in events(caplog, "request.step")] == ["committed", "committed"]
    assert "FAKE_" not in caplog.text


def test_completed_request_events_follow_real_yaml_file_routes(tmp_path: Path) -> None:
    """Configured file handlers receive SSE lifecycle, rejection and failure diagnostics at the intended levels."""

    # 复用真实实现 test.unit.test_logging_config，避免在本模块复制其规则
    from test.unit.test_logging_config import run_python

    # Isolate real logging configuration from pytest's global capture handlers; only filenames are redirected.
    run_python(
        """
import asyncio
import logging
import logging.config
from pathlib import Path
import sys
import httpx
import yaml
from fastapi.responses import StreamingResponse
from starlette.requests import Request
from app.core.api_response import error_response
from app.core.logging_config import configure_logging
from app.core.request_logging import record_response
from test.unit.test_request_logging import application

directory = Path(sys.argv[1])
config = yaml.safe_load(Path('logging.yaml').read_text(encoding='utf-8'))
for handler in config['handlers'].values():
    if 'filename' in handler:
        handler['filename'] = str(directory / Path(handler['filename']).name)
logging.config.dictConfig(config)
configure_logging()
app = application()

@app.post('/api/v1/reject')
async def reject(request: Request):
    return error_response(request, 'synthetic_rejected', 'safe message', status_code=400)

@app.get('/api/v1/stream')
async def stream():
    async def frames():
        record_response(200, 'synthetic_stream_error', outcome='failed')
        yield b'data: {"error":{"code":"synthetic_stream_error"}}\\n\\n'
    return StreamingResponse(frames(), media_type='text/event-stream')

@app.get('/api/v1/crash')
async def crash():
    raise RuntimeError('password=FAKE_PRIVATE_VALUE')

async def exercise():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False), base_url='http://test') as client:
        await client.post('/api/v1/reject')
        await client.get('/api/v1/stream')
        await client.get('/api/v1/crash')
asyncio.run(exercise())
logging.shutdown()
""",
        str(tmp_path),
    )
    # Transport summaries stay in access.log; business diagnostics go to app.log and ERRORs also to error.log.
    access_log = (tmp_path / "access.log").read_text(encoding="utf-8")
    # 保存 app_log 的本次读取快照，后续校验以同一份输入为准
    app_log = (tmp_path / "app.log").read_text(encoding="utf-8")
    # 保存 error_log 的本次读取快照，后续校验以同一份输入为准
    error_log = (tmp_path / "error.log").read_text(encoding="utf-8")
    # 核对 access_log.count 满足 completed_request_events_follow_real_yaml_file_routes 的预期契约
    assert access_log.count("event=request.finished") == 3 and access_log.count("event=request.started") == 1
    # 核对 app_log 满足 completed_request_events_follow_real_yaml_file_routes 的预期契约
    assert "event=request.finished" not in app_log
    # 核对 app_log、error_log 满足 completed_request_events_follow_real_yaml_file_routes 的预期契约
    assert "synthetic_rejected" in app_log and "synthetic_rejected" not in error_log
    # 核对 error_log 满足 completed_request_events_follow_real_yaml_file_routes 的预期契约
    assert "synthetic_stream_error" in error_log and "RuntimeError" in error_log
    # 核对 error_log、access_log、app_log 满足 completed_request_events_follow_real_yaml_file_routes 的预期契约
    assert "FAKE_PRIVATE_VALUE" not in access_log + app_log + error_log
