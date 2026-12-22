"""Process-wide, non-queued admission held for the complete ASGI request lifetime."""

# Admission happens before input parsing, durable audit, quota reservation and dispatch.
from __future__ import annotations

# 装配 Lock 依赖，使 capacity 使用标准接口完成其职责
from threading import Lock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 装配 CORSMiddleware 依赖，使 capacity 使用标准接口完成其职责
from starlette.middleware.cors import CORSMiddleware

# 装配 Request 依赖，使 capacity 使用标准接口完成其职责
from starlette.requests import Request

# 装配 ASGIApp, Message, Receive, Scope, Send 依赖，使 capacity 使用标准接口完成其职责
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.health，避免在本模块复制其规则
from app.core.health import is_probe_request

# 追踪在容量保护之前建立，拒绝请求无需进入业务层也能返回可定位的编号。
from app.core.middleware import RequestLogMiddleware, TraceMiddleware

# 复用共享边界 app.core.request_body，避免在本模块复制其规则
from app.core.request_body import InputBoundaryError, input_error_response


class RequestCapacity:
    """Keep bounded counters shared by all app instances in one worker process."""

    def __init__(self) -> None:
        """Create counters without retaining requests, identities or event-loop objects."""
        # A short synchronous lock also supports multiple event loops in test/embedding hosts.
        self._lock = Lock()
        # 保存 self._active, self._streams, self._peak, self._rejected 的阶段状态，供 __init__ 后续判断与输出复用
        self._active = self._streams = self._peak = self._rejected = 0

    def acquire(self, limit: int) -> bool:
        """Reserve immediately or refuse; never allocate a waiting task or queue."""
        # Check and increment are atomic, so concurrent arrivals cannot oversubscribe.
        with self._lock:
            # 依据 self._active、limit 区分处理路径，保证 acquire 只执行适用分支
            if self._active >= limit:
                # 推进 self._rejected 的累计状态，让后续判定包含本轮处理结果
                self._rejected += 1
                # 将 此分支约定的值 交还调用方，作为 acquire 的处理结果
                return False
            # 推进 self._active 的累计状态，让后续判定包含本轮处理结果
            self._active += 1
            # 经 max 取得 self._peak，供 acquire 后续步骤使用
            self._peak = max(self._peak, self._active)
            # 将 此分支约定的值 交还调用方，作为 acquire 的处理结果
            return True

    def start_stream(self) -> None:
        """Count SSE only after response headers identify the actual response type."""
        # Streaming is a subset of admitted requests, never a second admission budget.
        with self._lock:
            # 推进 self._streams 的累计状态，让后续判定包含本轮处理结果
            self._streams += 1

    def release(self, *, streaming: bool) -> None:
        """Release exactly once from the owning ASGI call's finally block."""
        # No await means cancellation cannot strand a slot halfway through release.
        with self._lock:
            # 推进 self._active 的累计状态，让后续判定包含本轮处理结果
            self._active -= 1
            # 推进 self._streams 的累计状态，让后续判定包含本轮处理结果
            self._streams -= int(streaming)

    def snapshot(self, limit: int) -> dict[str, int]:
        """Return aggregate operational counters without exposing request data."""
        # A coherent snapshot allows saturation and recovery to be checked in logs.
        with self._lock:
            # 将 limit、self._active、self._streams、self._peak、self._rej… 交还调用方，作为 snapshot 的处理结果
            return {
                "limit": limit,
                "active": self._active,
                "sse_active": self._streams,
                "peak": self._peak,
                "rejected_total": self._rejected,
                "waiting": 0,
            }


# All middleware instances in this process share the same capacity and counters.
request_capacity = RequestCapacity()


class RequestCapacityMiddleware:
    """Reject excess traffic before any business work, preserving protocol errors."""

    def __init__(self, app: ASGIApp, capacity: RequestCapacity | None = None) -> None:
        """Allow isolated budgets in tests while production uses a process-wide budget."""
        # Do not read configuration at import time or retain request scopes.
        self.app = app
        # 保存 self.capacity 的阶段状态，供 __init__ 后续判断与输出复用
        self.capacity = request_capacity if capacity is None else capacity

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Hold admission through send backpressure, disconnect cleanup and finalization."""
        # Lifespan must start even when traffic is saturated; only registered probes bypass admission.
        if scope["type"] not in {"http", "websocket"}:
            # 等待 self.app 完成 __call__ 此阶段的边界操作
            await self.app(scope, receive, send)
            # 在 __call__ 此路径结束处理，避免落入后续不适用的操作
            return
        # 依据 is_probe_request、scope、Request 区分处理路径，保证 __call__ 只执行适用分支
        if scope["type"] == "http" and is_probe_request(Request(scope)):
            # 等待 self.app 完成 __call__ 此阶段的边界操作
            await self.app(scope, receive, send)
            # 在 __call__ 此路径结束处理，避免落入后续不适用的操作
            return
        # 依据 self.capacity.acquire、settings.REQUEST_MAX_CONCURRENT 区分处理路径，保证 __call__ 只执行适用分支
        if not self.capacity.acquire(settings.REQUEST_MAX_CONCURRENT):
            # No input read or database audit on rejection: bursts must not generate more expensive work.
            if scope["type"] == "websocket":
                # 等待 send 完成 __call__ 此阶段的边界操作
                await send({"type": "websocket.close", "code": 1013})
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 经 input_error_response 取得 response，供 __call__ 后续步骤使用
                response = input_error_response(Request(scope), InputBoundaryError("REQUEST_CAPACITY_EXCEEDED", 503))
                # 保存 response.headers['Retry-After'] 的阶段状态，供 __call__ 后续判断与输出复用
                response.headers["Retry-After"] = "1"
                # 保存 response.headers['Cache-Control'] 的阶段状态，供 __call__ 后续判断与输出复用
                response.headers["Cache-Control"] = "no-store"
                # 等待 response 完成 __call__ 此阶段的边界操作
                await response(scope, receive, send)
            # 在 __call__ 此路径结束处理，避免落入后续不适用的操作
            return
        # 保存 streaming 的阶段状态，供 __call__ 后续判断与输出复用
        streaming = False

        async def observed_send(message: Message) -> None:
            """Observe SSE without buffering body chunks or releasing at response start."""
            # 复用并允许修改外层函数的状态 streaming
            nonlocal streaming
            # A duplicate start must not double-count; disconnected sends still release in finally.
            if message["type"] == "http.response.start" and not streaming:
                # 经 any 取得 streaming，供 observed_send 后续步骤使用
                streaming = any(
                    key.lower() == b"content-type" and value.lower().split(b";", 1)[0].strip() == b"text/event-stream"
                    for key, value in message.get("headers", [])
                )
                # 依据 streaming 区分处理路径，保证 observed_send 只执行适用分支
                if streaming:
                    # 调用 self.capacity.start_stream 完成 observed_send 此阶段的边界操作
                    self.capacity.start_stream()
            # 等待 send 完成 observed_send 此阶段的边界操作
            await send(message)

        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # Holding through app return also bounds request-owned background cleanup after the final body.
            await self.app(scope, receive, observed_send)
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Success, exceptions, disconnect and task cancellation all use this single release path.
            self.capacity.release(streaming=streaming)


class CapacityFastAPI(FastAPI):
    """Keep complete response handling, including framework-generated 500s, inside admission."""

    def build_middleware_stack(self) -> ASGIApp:
        """Place one capacity boundary outside Starlette errors and inside browser CORS."""

        # 审计必须包住最终 500 响应的生成；容量拒绝仍在审计之外，避免过载时写库。
        from app.domains.integrations.request_audit_middleware import RequestAuditMiddleware

        # 经 super(…).build_middleware_stack 取得 inner，供 build_middleware_stack 后续步骤使用
        inner = super().build_middleware_stack()
        # 依据 getattr、self.state 区分处理路径，保证 build_middleware_stack 只执行适用分支
        if getattr(self.state, "request_audit_enabled", True):
            # 经 RequestAuditMiddleware 取得 inner，供 build_middleware_stack 后续步骤使用
            inner = RequestAuditMiddleware(inner)
        # 经 RequestCapacityMiddleware 取得 protected，供 build_middleware_stack 后续步骤使用
        protected = RequestCapacityMiddleware(inner)
        # Reuse the framework CORS implementation for both admitted and early-rejected responses.
        cors = CORSMiddleware(
            protected,
            allow_origins=self.state.cors_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
            allow_headers=[
                "Authorization",
                "Content-Type",
                "X-Requested-With",
                "X-Operation-Comment",
                "Idempotency-Key",
                "X-API-Key",
                "Anthropic-Version",
                "Anthropic-Beta",
                "X-OpenCode-Session",
            ],
            expose_headers=["X-Trace-ID", "Retry-After"],
        )
        # 放在框架错误处理和所有提前拒绝之外，响应体与日志共用入口编号。
        # Observe CORS/capacity short-circuits and framework 500s, retaining trace context through final logging.
        return TraceMiddleware(RequestLogMiddleware(cors))
