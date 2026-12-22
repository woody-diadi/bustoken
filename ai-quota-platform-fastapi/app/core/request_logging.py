"""Request outcomes and business steps, independent of response bodies and log destinations."""

# A mutable per-request context survives ASGI child tasks without leaking into another request.
from __future__ import annotations

# 装配 asyncio 依赖，使 request_logging 使用标准接口完成其职责
import asyncio

# 装配 ContextVar 依赖，使 request_logging 使用标准接口完成其职责
from contextvars import ContextVar

# 装配 dataclass, field 依赖，使 request_logging 使用标准接口完成其职责
from dataclasses import dataclass, field

# 装配 json 依赖，使 request_logging 使用标准接口完成其职责
import json

# 装配 logging 依赖，使 request_logging 使用标准接口完成其职责
import logging

# 装配 re 依赖，使 request_logging 使用标准接口完成其职责
import re

# 装配 time 依赖，使 request_logging 使用标准接口完成其职责
import time

# 装配 TracebackType 依赖，使 request_logging 使用标准接口完成其职责
from types import TracebackType

# 装配 Any 依赖，使 request_logging 使用标准接口完成其职责
from typing import Any

# 装配 Request 依赖，使 request_logging 使用标准接口完成其职责
from starlette.requests import Request

# 装配 ASGIApp, Message, Receive, Scope, Send 依赖，使 request_logging 使用标准接口完成其职责
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# 复用共享边界 app.core.log_context，避免在本模块复制其规则
from app.core.log_context import get_trace_id

# 复用共享边界 app.core.log_safety，避免在本模块复制其规则
from app.core.log_safety import redact_value, safe_url


# Only bounded identifiers and summary counts may be copied out of a response or audit event.
_FIELDS = frozenset(
    {
        "action",
        "stage",
        "user_id",
        "enterprise_id",
        "access_key_id",
        "request_id",
        "audit_id",
        "job_id",
        "resource_type",
        "resource_id",
        "result_count",
        "success_count",
        "failed_count",
        "replayed",
        "gateway_status",
    }
)
# 经 re.compile 取得 _CODE，供 request_logging 后续步骤使用
_CODE = re.compile(r"[A-Za-z0-9_.:-]{1,128}")
# 经 re.compile 取得 _ATOM，供 request_logging 后续步骤使用
_ATOM = re.compile(r"[A-Za-z0-9_.:/{}-]+")
# 为 request_logging 固定 _QUIET_401 的成员与顺序，后续处理以此集合为边界
_QUIET_401 = {"AUTH_TOKEN_INVALID", "AUTH_TOKEN_EXPIRED", "AUTH_TOKEN_REQUIRED", "AUTH_TOKEN_MISSING", "HTTPException"}


@dataclass
class RequestLogContext:
    """Retain metadata and one diagnostic exception until the actual response lifecycle ends."""

    # Raw request bodies, tokens and provider payloads must never be retained here.
    fields: dict[str, Any] = field(default_factory=dict)
    # 保存 reason 的阶段状态，供 request_logging 后续判断与输出复用
    reason: str | None = None
    # 保存 outcome 的阶段状态，供 request_logging 后续判断与输出复用
    outcome: str | None = None
    # 保存 source_status 的阶段状态，供 request_logging 后续判断与输出复用
    source_status: int | None = None
    # 保存 exception 的阶段状态，供 request_logging 后续判断与输出复用
    exception: tuple[type[BaseException], BaseException, TracebackType | None] | None = None
    # 保存 closed 的阶段状态，供 request_logging 后续判断与输出复用
    closed: bool = False


# 经 ContextVar 取得 current，供 request_logging 后续步骤使用
current: ContextVar[RequestLogContext | None] = ContextVar("request_log_context", default=None)


def safe_code(value: Any, fallback: str) -> str:
    """Accept stable codes, never arbitrary user/provider error text."""
    # 将 value、fallback、isinstance、str、_CODE.fullmatch 交还调用方，作为 safe_code 的处理结果
    return value if isinstance(value, str) and _CODE.fullmatch(value) else fallback


def log_event(
    event: str,
    *,
    level: int = logging.INFO,
    logger: str = "app.events",
    exc_info: tuple[type[BaseException], BaseException, TracebackType | None] | None = None,
    **fields: Any,
) -> None:
    """Write searchable structured fields through existing configured handlers."""
    # Sanitization also applies before logging, so custom handlers cannot expose raw event fields.
    cleaned = redact_value(fields)
    # 为 log_event 固定 parts 的成员与顺序，后续处理以此集合为边界
    parts = []
    # 逐轮处理 cleaned.items，使 log_event 按声明的范围推进
    for key, value in cleaned.items():
        # 保存 rendered 的阶段状态，供 log_event 后续判断与输出复用
        rendered = (
            str(value) if isinstance(value, str) and _ATOM.fullmatch(value) else json.dumps(value, ensure_ascii=False)
        )
        # 通过 parts.append 维护 log_event 的阶段集合，使后续成员处理基于最新状态
        parts.append(f"{key}={rendered}")
    # 调用 logging.getLogger(…).log 完成 log_event 此阶段的边界操作
    logging.getLogger(logger).log(
        level,
        "event=%s %s",
        event,
        " ".join(parts),
        exc_info=exc_info,
        extra={"event": event, "fields": cleaned, "trace_id": get_trace_id() or "-"},
    )


def bind_request(**fields: Any) -> None:
    """Attach safe business identity/phase data without emitting a premature success event."""
    # Background tasks inheriting a completed context must not mutate its terminal result.
    context = current.get()
    # 根据 context.closed 识别可提前完成的路径，避免继续执行后续步骤
    if context is None or context.closed:
        # 在 bind_request 此路径结束处理，避免落入后续不适用的操作
        return
    # 逐轮处理 fields.items，使 bind_request 按声明的范围推进
    for name, value in fields.items():
        # 依据 name、_FIELDS、value、isinstance、str 区分处理路径，保证 bind_request 只执行适用分支
        if name in _FIELDS and value is not None and isinstance(value, (str, int, bool)):
            # 保存 context.fields[name] 的阶段状态，供 bind_request 后续判断与输出复用
            context.fields[name] = value[:128] if isinstance(value, str) else value


def record_response(status: int, reason: Any = None, *, outcome: str | None = None) -> None:
    """Keep response semantics until the actual HTTP status is available at ASGI send."""
    # 经 current.get 取得 context，供 record_response 后续步骤使用
    context = current.get()
    # 根据 context.closed 识别可提前完成的路径，避免继续执行后续步骤
    if context is None or context.closed:
        # 在 record_response 此路径结束处理，避免落入后续不适用的操作
        return
    # A later response envelope must not erase the more precise exception/stream failure reason.
    if reason is not None:
        # 经 safe_code 取得 context.reason，供 record_response 后续步骤使用
        context.reason = safe_code(reason, context.reason or f"http_{status}")
    # A prepared success envelope must not hide a later failure during dependency/transaction cleanup.
    if context.source_status is None or (context.source_status < 400 <= status):
        # 保存 context.source_status 的阶段状态，供 record_response 后续判断与输出复用
        context.source_status = status
    # 依据 outcome 区分处理路径，保证 record_response 只执行适用分支
    if outcome is not None:
        # 保存 context.outcome 的阶段状态，供 record_response 后续判断与输出复用
        context.outcome = outcome


def record_exception(status: int, reason: str, exc: BaseException) -> bool:
    """Defer request exception logging to the final boundary; report whether a context exists."""
    # 经 current.get 取得 context，供 record_exception 后续步骤使用
    context = current.get()
    # 根据 context.closed 识别可提前完成的路径，避免继续执行后续步骤
    if context is None or context.closed:
        # 将 此分支约定的值 交还调用方，作为 record_exception 的处理结果
        return False
    # 调用 record_response 完成 record_exception 此阶段的边界操作
    record_response(status, reason)
    # 保存 context.source_status 的阶段状态，供 record_exception 后续判断与输出复用
    context.source_status = status
    # Expected rejections need a reason, while system failures retain the original exception chain.
    if status >= 500:
        # 为 record_exception 固定 context.exception 的成员与顺序，后续处理以此集合为边界
        context.exception = (type(exc), exc, exc.__traceback__)
    # 将 此分支约定的值 交还调用方，作为 record_exception 的处理结果
    return True


def response_metadata(data: Any, status: int = 200, reason: str | None = None) -> None:
    """Extract only known result flags/counts, never arbitrary response or authentication data."""
    # 调用 record_response 完成 response_metadata 此阶段的边界操作
    record_response(status, reason)
    # 依据 isinstance、data、dict 区分处理路径，保证 response_metadata 只执行适用分支
    if not isinstance(data, dict):
        # 依据 isinstance、data、list 区分处理路径，保证 response_metadata 只执行适用分支
        if isinstance(data, list):
            # 调用 bind_request 完成 response_metadata 此阶段的边界操作
            bind_request(result_count=len(data))
        # 在 response_metadata 此路径结束处理，避免落入后续不适用的操作
        return
    # Token-bearing user/session envelopes contribute only internal identity and challenge state.
    user = data.get("user")
    # 依据 isinstance、user、dict 区分处理路径，保证 response_metadata 只执行适用分支
    if isinstance(user, dict):
        # 调用 bind_request 完成 response_metadata 此阶段的边界操作
        bind_request(user_id=user.get("id"), enterprise_id=user.get("enterprise_id"))
    # 逐轮处理 此处限定的输入，使 response_metadata 按声明的范围推进
    for key in ("job_id", "success_count", "failed_count", "replayed"):
        # 经 data.get 取得 value，供 response_metadata 后续步骤使用
        value = data.get(key)
        # 依据 isinstance、value、int、bool、key 区分处理路径，保证 response_metadata 只执行适用分支
        if isinstance(value, (int, bool)) or (key == "job_id" and isinstance(value, str)):
            # 调用 bind_request 完成 response_metadata 此阶段的边界操作
            bind_request(**{key: value})
    # 逐轮处理 此处限定的输入，使 response_metadata 按声明的范围推进
    for key in ("items", "results"):
        # 依据 isinstance、list、data.get、key 区分处理路径，保证 response_metadata 只执行适用分支
        if isinstance(data.get(key), list):
            # 调用 bind_request 完成 response_metadata 此阶段的边界操作
            bind_request(result_count=len(data[key]))
            # 结束当前循环，继续执行循环后的步骤
            break
    # 依据 status 区分处理路径，保证 response_metadata 只执行适用分支
    if status >= 400:
        # 调用 record_response 完成 response_metadata 此阶段的边界操作
        record_response(status, data.get("error_code") or reason)
    # 依据 data.get 区分处理路径，保证 response_metadata 只执行适用分支
    elif data.get("two_factor_required") is True:
        # 调用 record_response 完成 response_metadata 此阶段的边界操作
        record_response(status, "second_factor_required", outcome="challenge_required")
    # 依据 data.get 区分处理路径，保证 response_metadata 只执行适用分支
    elif data.get("availability") in ("not_authorized", "unavailable"):
        # 调用 record_response 完成 response_metadata 此阶段的边界操作
        record_response(status, data.get("reason_code") or "feature_unavailable", outcome="unavailable")
    # 依据 isinstance、int、data.get 区分处理路径，保证 response_metadata 只执行适用分支
    elif isinstance(data.get("failed_count"), int) and data["failed_count"] > 0:
        # 调用 record_response 完成 response_metadata 此阶段的边界操作
        record_response(status, "batch_partial_failure", outcome="partial")
    # 依据 data.get 区分处理路径，保证 response_metadata 只执行适用分支
    elif data.get("replayed") is True:
        # 调用 record_response 完成 response_metadata 此阶段的边界操作
        record_response(status, "idempotent_replay", outcome="replayed")


def request_step(stage: str, *, outcome: str = "completed", reason: str | None = None, **fields: Any) -> None:
    """Record a completed decision step, without claiming the overall request has committed."""
    # 调用 bind_request 完成 request_step 此阶段的边界操作
    bind_request(stage=stage, **fields)
    # 经 current.get 取得 context，供 request_step 后续步骤使用
    context = current.get()
    # 调用 log_event 完成 request_step 此阶段的边界操作
    log_event(
        "request.step",
        **({**context.fields} if context else {**fields, "stage": stage}),
        outcome=outcome,
        reason=reason,
    )


def result_level(status: int | None, outcome: str, reason: str | None) -> int:
    """Classify application outcomes separately from transport status and billing state."""
    # 根据 outcome 识别可提前完成的路径，避免继续执行后续步骤
    if outcome == "disconnected":
        # 将 logging.INFO 交还调用方，作为 result_level 的处理结果
        return logging.INFO
    # 根据 outcome、status 识别可提前完成的路径，避免继续执行后续步骤
    if (status is not None and status >= 500) or outcome == "failed":
        # 将 logging.ERROR 交还调用方，作为 result_level 的处理结果
        return logging.ERROR
    # 依据 outcome 区分处理路径，保证 result_level 只执行适用分支
    if outcome in {"partial", "indeterminate", "degraded", "rejected"}:
        # 根据 status、reason、_QUIET_401 识别可提前完成的路径，避免继续执行后续步骤
        if status == 404 or (status == 401 and reason in _QUIET_401):
            # 将 logging.INFO 交还调用方，作为 result_level 的处理结果
            return logging.INFO
        # 将 logging.WARNING 交还调用方，作为 result_level 的处理结果
        return logging.WARNING
    # 将 logging.INFO 交还调用方，作为 result_level 的处理结果
    return logging.INFO


class RequestLogMiddleware:
    """Observe response completion without buffering JSON bodies or SSE chunks."""

    # 定义函数 __init__，接收 self, app
    def __init__(self, app: ASGIApp) -> None:
        # 保存 self.app 的阶段状态，供 __init__ 后续判断与输出复用
        self.app = app

    # 定义异步函数 __call__，接收 self, scope, receive, send
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Preserve ASGI lifespan/websocket behavior.
        if scope["type"] != "http":
            # 等待 self.app 完成 __call__ 此阶段的边界操作
            await self.app(scope, receive, send)
            # 在 __call__ 此路径结束处理，避免落入后续不适用的操作
            return
        # 经 Request 取得 request，供 __call__ 后续步骤使用
        request = Request(scope)
        # 经 RequestLogContext 取得 context，供 __call__ 后续步骤使用
        context = RequestLogContext()
        # 经 current.set 取得 token，供 __call__ 后续步骤使用
        token = current.set(context)
        # 为 started 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
        started = time.perf_counter()
        # 保存 status 的阶段状态，供 __call__ 后续判断与输出复用
        status: int | None = None
        # 保存 header_ms 的阶段状态，供 __call__ 后续判断与输出复用
        header_ms: int | None = None
        # 保存 first_byte_ms 的阶段状态，供 __call__ 后续判断与输出复用
        first_byte_ms: int | None = None
        # 保存 body_bytes 的阶段状态，供 __call__ 后续判断与输出复用
        body_bytes = 0
        # 保存 streaming, completed, disconnected 的阶段状态，供 __call__ 后续判断与输出复用
        streaming = completed = disconnected = False
        # 保存 failure 的阶段状态，供 __call__ 后续判断与输出复用
        failure: BaseException | None = None
        # 保存 request.state.user_agent 的阶段状态，供 __call__ 后续判断与输出复用
        request.state.user_agent = request.headers.get("user-agent", "")[:256]
        # 保存 request.state.trace_id 的阶段状态，供 __call__ 后续判断与输出复用
        request.state.trace_id = get_trace_id() or getattr(request.state, "trace_id", "")

        # 定义异步函数 observed_receive，封装此处处理步骤
        async def observed_receive() -> Message:
            # 复用并允许修改外层函数的状态 disconnected
            nonlocal disconnected
            # Ignore the framework's normal disconnect listener after a complete body.
            message = await receive()
            # 依据 completed、message 区分处理路径，保证 observed_receive 只执行适用分支
            if message["type"] == "http.disconnect" and not completed:
                # 保存 disconnected 的阶段状态，供 observed_receive 后续判断与输出复用
                disconnected = True
            # 将 message 交还调用方，作为 observed_receive 的处理结果
            return message

        # 定义异步函数 observed_send，接收 message
        async def observed_send(message: Message) -> None:
            # 复用并允许修改外层函数的状态 status, streaming, header_ms, first_byte_ms, body_bytes, completed, disconnected
            nonlocal status, streaming, header_ms, first_byte_ms, body_bytes, completed, disconnected
            # Preserve existing state fields; response_time_ms has always meant response-start latency.
            if message["type"] == "http.response.start":
                # 保存 status 的阶段状态，供 observed_send 后续判断与输出复用
                status = message["status"]
                # 经 int 取得 header_ms，供 observed_send 后续步骤使用
                header_ms = int((time.perf_counter() - started) * 1000)
                # 保存 request.state.response_status 的阶段状态，供 observed_send 后续判断与输出复用
                request.state.response_status = status
                # 保存 request.state.response_time_ms 的阶段状态，供 observed_send 后续判断与输出复用
                request.state.response_time_ms = header_ms
                # 经 dict 取得 headers，供 observed_send 后续步骤使用
                headers = dict(message.get("headers", []))
                # 经 headers.get(…).startswith 取得 streaming，供 observed_send 后续步骤使用
                streaming = headers.get(b"content-type", b"").startswith(b"text/event-stream")
                # 依据 status、headers 区分处理路径，保证 observed_send 只执行适用分支
                if 300 <= status < 400 and b"location" in headers:
                    # 调用 log_event 完成 observed_send 此阶段的边界操作
                    log_event(
                        "request.redirect", status=status, target=safe_url(headers[b"location"].decode("latin-1"))
                    )
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 等待 send 完成 observed_send 此阶段的边界操作
                await send(message)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except OSError:
                # 保存 disconnected 的阶段状态，供 observed_send 后续判断与输出复用
                disconnected = True
                # 终止 observed_send 此条失败路径，将异常交给调用方决定后续处理
                raise
            # Count only bytes accepted by the transport; preserve natural backpressure and cancellation.
            if message["type"] == "http.response.body":
                # 经 len 取得 size，供 observed_send 后续步骤使用
                size = len(message.get("body", b""))
                # 推进 body_bytes 的累计状态，让后续判定包含本轮处理结果
                body_bytes += size
                # 依据 size、first_byte_ms 区分处理路径，保证 observed_send 只执行适用分支
                if size and first_byte_ms is None:
                    # 经 int 取得 first_byte_ms，供 observed_send 后续步骤使用
                    first_byte_ms = int((time.perf_counter() - started) * 1000)
                # 保存 completed 的阶段状态，供 observed_send 后续判断与输出复用
                completed = not message.get("more_body", False)
            # 依据 streaming、message 区分处理路径，保证 observed_send 只执行适用分支
            elif message["type"] == "http.response.start" and streaming:
                # 调用 log_event 完成 observed_send 此阶段的边界操作
                log_event(
                    "request.started",
                    logger="uvicorn.access",
                    method=request.method,
                    route=self._route(request),
                    peer_ip=request.client.host if request.client else None,
                    http_version=scope.get("http_version"),
                    http_status=status,
                    streaming=True,
                    header_ms=header_ms,
                )

        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 self.app 完成 __call__ 此阶段的边界操作
            await self.app(scope, observed_receive, observed_send)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except BaseException as exc:
            # 保存 failure 的阶段状态，供 __call__ 后续判断与输出复用
            failure = exc
            # 终止 __call__ 此条失败路径，将异常交给调用方决定后续处理
            raise
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 固定 reason 的字段类型边界，供构造与后续校验保持一致
                reason: str | None
                # Client cancellation, HTTP result and business failure remain distinct dimensions.
                if disconnected or isinstance(failure, (asyncio.CancelledError, GeneratorExit)):
                    # 为 __call__ 固定 (outcome, reason) 的成员与顺序，后续处理以此集合为边界
                    outcome, reason = "disconnected", "client_disconnected"
                # 依据 failure、completed 区分处理路径，保证 __call__ 只执行适用分支
                elif failure is not None or not completed:
                    # 为 __call__ 固定 (outcome, reason) 的成员与顺序，后续处理以此集合为边界
                    outcome, reason = "failed", context.reason or "response_interrupted"
                    # 依据 failure、context.exception 区分处理路径，保证 __call__ 只执行适用分支
                    if failure is not None and context.exception is None:
                        # 为 __call__ 固定 context.exception 的成员与顺序，后续处理以此集合为边界
                        context.exception = (type(failure), failure, failure.__traceback__)
                # 依据 context.exception 区分处理路径，保证 __call__ 只执行适用分支
                elif context.exception is not None:
                    # A server failure remapped to 400/200 still failed; only the wire status follows the adapter.
                    outcome, reason = "failed", context.reason or context.exception[0].__name__
                # 依据 status 区分处理路径，保证 __call__ 只执行适用分支
                elif status is not None and status >= 400:
                    # 保存 outcome 的阶段状态，供 __call__ 后续判断与输出复用
                    outcome = "failed" if status >= 500 else "rejected"
                    # 保存 reason 的阶段状态，供 __call__ 后续判断与输出复用
                    reason = context.reason or (
                        "cors_preflight_rejected" if request.method == "OPTIONS" else f"http_{status}"
                    )
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 保存 outcome 的阶段状态，供 __call__ 后续判断与输出复用
                    outcome = (
                        context.outcome
                        or {202: "accepted", 304: "not_modified"}.get(status or 0)
                        or ("redirected" if status is not None and 300 <= status < 400 else "completed")
                    )
                    # 保存 reason 的阶段状态，供 __call__ 后续判断与输出复用
                    reason = context.reason
                # 为 __call__ 固定 fields 的成员与顺序，后续处理以此集合为边界
                fields = {
                    "action": getattr(request.scope.get("route"), "name", None) or request.method,
                    "stage": "response",
                    **context.fields,
                    "method": request.method,
                    "route": self._route(request),
                    # Preserve native access-log transport identity without trusting arbitrary forwarding headers.
                    "peer_ip": request.client.host if request.client else None,
                    "peer_port": request.client.port if request.client else None,
                    "http_version": scope.get("http_version"),
                    "http_status": status,
                    "source_status": context.source_status,
                    "outcome": outcome,
                    "reason": reason,
                    "streaming": streaming,
                    "header_ms": header_ms,
                    "first_byte_ms": first_byte_ms,
                    "duration_ms": int((time.perf_counter() - started) * 1000),
                    "body_bytes": body_bytes,
                    "response_complete": completed,
                }
                # 调用 log_event 完成 __call__ 此阶段的边界操作
                log_event("request.finished", logger="uvicorn.access", **fields)
                # 经 result_level 取得 level，供 __call__ 后续步骤使用
                level = result_level(status, outcome, reason)
                # Emit a single result/stack diagnostic, including source failures remapped to a 4xx response.
                exception = context.exception if outcome != "disconnected" else None
                # 依据 exception 区分处理路径，保证 __call__ 只执行适用分支
                if exception is not None:
                    # 保存 level 的阶段状态，供 __call__ 后续判断与输出复用
                    level = logging.ERROR
                    # 保存 fields['error_type'] 的阶段状态，供 __call__ 后续判断与输出复用
                    fields["error_type"] = exception[0].__name__
                # 依据 context.fields、context.reason、level、logging.WARNING、request.meth… 区分处理路径，保证 __call__ 只执行适用分支
                if (
                    level >= logging.WARNING
                    or context.fields
                    or context.reason
                    or request.method not in {"GET", "HEAD", "OPTIONS"}
                ):
                    # 调用 log_event 完成 __call__ 此阶段的边界操作
                    log_event(
                        "request.result",
                        level=level,
                        logger="app.request_errors" if level >= logging.WARNING else "app.events",
                        exc_info=exception,
                        **fields,
                    )
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 保存 context.closed 的阶段状态，供 __call__ 后续判断与输出复用
                context.closed = True
                # 调用 current.reset 完成 __call__ 此阶段的边界操作
                current.reset(token)

    @staticmethod
    def _route(request: Request) -> str:
        """Prefer the matched template; early rejects still hide one-time ticket paths."""
        # 将 str、getattr、safe_url、request.url.path、request.scope.g… 交还调用方，作为 _route 的处理结果
        return str(getattr(request.scope.get("route"), "path", None) or safe_url(request.url.path))
