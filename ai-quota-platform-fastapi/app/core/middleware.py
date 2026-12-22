"""
FastAPI 请求追踪与日志中间件模块。

该模块提供四个 ASGI 中间件：TraceMiddleware 负责从请求头提取或生成
trace_id，注入到上下文变量并写入响应头，实现全链路追踪；RequestLogMiddleware
负责记录所有 HTTP 请求及 SSE 的完整处理结果；
SecurityHeadersMiddleware 负责添加安全响应头；
HTTPSRedirectMiddleware 负责强制 HTTPS 重定向。

Trace 由应用栈最外层装配，覆盖容量保护、请求体校验、限流和框架 500；其余中间件可短路后续链路。
"""

# 模块说明：实现 middleware 的职责、边界和可观察行为。

# 只接受适合响应头和日志的有限长度编号；无效输入使用服务端生成值。
import re

# 装配 ClassVar, cast 依赖，使 middleware 使用标准接口完成其职责
from typing import ClassVar, cast

# 装配 uuid 依赖，使 middleware 使用标准接口完成其职责
import uuid

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Request

# 装配 MutableHeaders 依赖，使 middleware 使用标准接口完成其职责
from starlette.datastructures import MutableHeaders

# 装配 RedirectResponse, Response 依赖，使 middleware 使用标准接口完成其职责
from starlette.responses import RedirectResponse, Response

# 装配 ASGIApp, Message, Receive, Scope, Send 依赖，使 middleware 使用标准接口完成其职责
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# Timings share the outer trace lifetime, including early capacity/input rejections.
from app.core import performance

# 复用共享边界 app.core.health，避免在本模块复制其规则
from app.core.health import is_probe_request

# 复用共享边界 app.core.log_context，避免在本模块复制其规则
from app.core.log_context import trace_id_context

# Keep the existing public import for callers while completion observation lives outside early rejection middleware.
from app.core.request_logging import RequestLogMiddleware as RequestLogMiddleware


# HTTP-only adapters preserve the original receive/send flow for SSE and non-HTTP scopes.
class _HTTPMiddleware:
    """Share application storage without creating child tasks or stream queues."""

    # 定义函数 __init__，接收 self, app
    def __init__(self, app: ASGIApp) -> None:
        # No task or per-request state is retained on the shared middleware instance.
        self.app = app


class LanguageMiddleware(_HTTPMiddleware):
    """Select language for the entire response and reset it on every exit path."""

    # 定义异步函数 __call__，接收 self, scope, receive, send
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Lifespan/WebSocket traffic must pass through unchanged.
        if scope["type"] != "http":
            # 等待 self.app 完成 __call__ 此阶段的边界操作
            await self.app(scope, receive, send)
            # 在 __call__ 此路径结束处理，避免落入后续不适用的操作
            return

        # Preserve query, Accept-Language and default precedence without a child task boundary.
        from app.core.response import _current_language

        # 复用共享边界 app.i18n，避免在本模块复制其规则
        from app.i18n import DEFAULT_LANGUAGE, Language

        # 经 Request 取得 request，供 __call__ 后续步骤使用
        request = Request(scope)
        # 经 request.query_params.get 取得 language，供 __call__ 后续步骤使用
        language = request.query_params.get("lang")
        # 依据 language、value.value、Language 区分处理路径，保证 __call__ 只执行适用分支
        if language not in {value.value for value in Language}:
            # 保存 language 的阶段状态，供 __call__ 后续判断与输出复用
            language = (
                Language.ENGLISH.value
                if "en" in request.headers.get("accept-language", "").lower()
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else DEFAULT_LANGUAGE.value
            )
        # 经 _current_language.set 取得 token，供 __call__ 后续步骤使用
        token = _current_language.set(language)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # Streaming generators and their finalizers observe the same language as the endpoint.
            await self.app(scope, receive, send)
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Cancellation, errors and reuse of the caller task cannot leak request-local language.
            _current_language.reset(token)


class HTTPSRedirectMiddleware(_HTTPMiddleware):
    """Keep the existing probe/local-client exemptions and 301 target."""

    # 定义异步函数 __call__，接收 self, scope, receive, send
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # HTTP policy does not reinterpret WebSocket or lifespan messages.
        if scope["type"] != "http":
            # 等待 self.app 完成 __call__ 此阶段的边界操作
            await self.app(scope, receive, send)
            # 在 __call__ 此路径结束处理，避免落入后续不适用的操作
            return
        # Proxy trust remains Uvicorn's responsibility; only its normalized scope is used here.
        request = Request(scope)
        # 依据 is_probe_request、request、request.url.scheme、request.client、reque… 区分处理路径，保证 __call__ 只执行适用分支
        if (
            is_probe_request(request)
            or request.url.scheme == "https"
            or (request.client is not None and request.client.host in ("127.0.0.1", "::1", "localhost"))
        ):
            # 等待 self.app 完成 __call__ 此阶段的边界操作
            await self.app(scope, receive, send)
            # 在 __call__ 此路径结束处理，避免落入后续不适用的操作
            return
        # Redirect before invoking the application, preserving path and query bytes through Starlette's URL.
        response = RedirectResponse(str(request.url).replace("http://", "https://", 1), status_code=301)
        # 等待 response 完成 __call__ 此阶段的边界操作
        await response(scope, receive, send)


class SecurityHeadersMiddleware(_HTTPMiddleware):
    """Edit only response-start headers; SSE body messages pass through directly."""

    # 定义异步函数 __call__，接收 self, scope, receive, send
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Non-HTTP transports have independent handshake contracts.
        if scope["type"] != "http":
            # 等待 self.app 完成 __call__ 此阶段的边界操作
            await self.app(scope, receive, send)
            # 在 __call__ 此路径结束处理，避免落入后续不适用的操作
            return

        # 定义异步函数 secure_send，接收 message
        async def secure_send(message: Message) -> None:
            # Reuse the original header policy without buffering any body or waiting for stream completion.
            if message["type"] == "http.response.start":
                # 经 MutableHeaders 取得 headers，供 secure_send 后续步骤使用
                headers = MutableHeaders(scope=message)
                # 通过 headers.update 维护 secure_send 的阶段集合，使后续成员处理基于最新状态
                headers.update(
                    {
                        "X-Content-Type-Options": "nosniff",
                        "X-Frame-Options": "DENY",
                        "X-XSS-Protection": "1; mode=block",
                        "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
                        "Content-Security-Policy": "default-src 'self'",
                        "Referrer-Policy": "strict-origin-when-cross-origin",
                        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
                    }
                )
                # 依据 headers 区分处理路径，保证 secure_send 只执行适用分支
                if "server" in headers:
                    # 删除 headers['server']
                    del headers["server"]
            # Awaiting the original sender preserves backpressure and disconnect failures.
            await send(message)

        # 等待 self.app 完成 __call__ 此阶段的边界操作
        await self.app(scope, receive, secure_send)


# 业务意图：注入 TraceID 到请求上下文和响应头的 ASGI 中间件。
class TraceMiddleware:
    """Trace the complete HTTP lifetime, including early rejects and framework errors."""

    def __init__(self, app: ASGIApp) -> None:
        """Wrap the complete application without buffering request or response bytes."""
        # 纯 ASGI 包装不会引入 BaseHTTPMiddleware 的额外上下文边界。
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Share one identifier between request state, logs, error bodies and headers."""
        # 生命周期和 WebSocket 不使用 HTTP 错误响应契约。
        if scope["type"] != "http":
            # 等待 self.app 完成 __call__ 此阶段的边界操作
            await self.app(scope, receive, send)
            # 在 __call__ 此路径结束处理，避免落入后续不适用的操作
            return
        # 限长与字符白名单同时满足审计字段和日志单行约束，兼容已有调用方编号。
        supplied = Request(scope).headers.get("X-Trace-ID", "")
        # 保存 trace_id 的阶段状态，供 __call__ 后续判断与输出复用
        trace_id = supplied if re.fullmatch(r"[A-Za-z0-9_.:-]{1,64}", supplied) else uuid.uuid4().hex[:12]
        # 保存 scope.setdefault('state', {})['trace_id'] 的阶段状态，供 __call__ 后续判断与输出复用
        scope.setdefault("state", {})["trace_id"] = trace_id
        # Track client-visible SSE occupancy from successful headers through full response cleanup.
        streaming = False

        async def traced_send(message: Message) -> None:
            """Attach the same identifier even when inner middleware returns immediately."""
            # Header classification is local state, never a metric label from client input.
            nonlocal streaming
            # 在实际发出响应头时设置，框架生成的 500 也经过此处。
            if message["type"] == "http.response.start":
                # 保存 MutableHeaders(scope=message)['X-Trace-ID'] 的阶段状态，供 traced_send 后续判断与输出复用
                MutableHeaders(scope=message)["X-Trace-ID"] = trace_id
                # Audit may refine this classification after the stream actually terminates.
                if message["status"] >= 400:
                    # 调用 performance.request_outcome 完成 traced_send 此阶段的边界操作
                    performance.request_outcome("rejected" if message["status"] < 500 else "failed")
            # 等待 send 完成 traced_send 此阶段的边界操作
            await send(message)
            # Count only bytes accepted by the ASGI send boundary, including buffered validation responses.
            if message["type"] == "http.response.start" and not streaming:
                # 经 dict(…).get 取得 content_type，供 traced_send 后续步骤使用
                content_type = dict(message.get("headers", [])).get(b"content-type", b"")
                # 依据 content_type.startswith 区分处理路径，保证 traced_send 只执行适用分支
                if content_type.startswith(b"text/event-stream"):
                    # 保存 streaming 的阶段状态，供 traced_send 后续判断与输出复用
                    streaming = True
                    # 调用 performance.count 完成 traced_send 此阶段的边界操作
                    performance.count("sse.active")
            # 依据 streaming、message 区分处理路径，保证 traced_send 只执行适用分支
            elif message["type"] == "http.response.body" and streaming:
                # 调用 performance.count 完成 traced_send 此阶段的边界操作
                performance.count("sse.forwarded_bytes", len(message.get("body", b"")))

        # 保持上下文直到流结束和后台清理完成；异常与取消后恢复原值。
        with trace_id_context(trace_id), performance.request_scope(trace_id):
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 等待 self.app 完成 __call__ 此阶段的边界操作
                await self.app(scope, receive, traced_send)
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # Error and cancellation paths return the gauge exactly once.
                if streaming:
                    # 调用 performance.count 完成 __call__ 此阶段的边界操作
                    performance.count("sse.active", -1)


class _RequestCheckMiddleware(_HTTPMiddleware):
    """Run bounded request checks once, then delegate the original ASGI flow."""

    # 定义异步函数 check，接收 self, request
    async def check(self, request: Request) -> Response | None:
        # Subclasses either provide a short-circuit response or allow the request.
        raise NotImplementedError

    # 定义异步函数 __call__，接收 self, scope, receive, send
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Policy checks only apply to HTTP requests.
        if scope["type"] != "http":
            # 等待 self.app 完成 __call__ 此阶段的边界操作
            await self.app(scope, receive, send)
            # 在 __call__ 此路径结束处理，避免落入后续不适用的操作
            return
        # 经 Request 取得 request，供 __call__ 后续步骤使用
        request = Request(scope, receive)
        # 异步调用完成后保留 response，供 __call__ 后续步骤使用
        response = await self.check(request)
        # 依据 response 区分处理路径，保证 __call__ 只执行适用分支
        if response is not None:
            # Preserve early error headers/status without entering the downstream application.
            await response(scope, receive, send)
            # 在 __call__ 此路径结束处理，避免落入后续不适用的操作
            return
        # Only the management-comment compatibility path may have consumed the bounded body.
        cached = getattr(request, "_body", None)
        # 依据 cached 区分处理路径，保证 __call__ 只执行适用分支
        if cached is None:
            # 等待 self.app 完成 __call__ 此阶段的边界操作
            await self.app(scope, receive, send)
            # 在 __call__ 此路径结束处理，避免落入后续不适用的操作
            return
        # 保存 pending 的阶段状态，供 __call__ 后续判断与输出复用
        pending = True

        # 定义异步函数 replay，封装此处处理步骤
        async def replay() -> Message:
            # 复用并允许修改外层函数的状态 pending
            nonlocal pending
            # Replay admitted bytes exactly once; subsequent reads retain real disconnect semantics.
            if pending:
                # 保存 pending 的阶段状态，供 replay 后续判断与输出复用
                pending = False
                # 将 cached 交还调用方，作为 replay 的处理结果
                return {"type": "http.request", "body": cached, "more_body": False}
            # 将 receive 交还调用方，作为 replay 的处理结果
            return await receive()

        # 等待 self.app 完成 __call__ 此阶段的边界操作
        await self.app(scope, replay, send)


# 业务意图：全局速率限制中间件。
class GlobalRateLimitMiddleware(_RequestCheckMiddleware):
    """
    全局速率限制中间件。

    基于客户端 IP 进行全局限流，防止恶意请求或爬虫滥用 API。
    豁免路径（健康检查、文档）和 CORS 预检请求不受限制。
    Redis 不可用时自动降级为内存限流。
    """

    # 准备 EXEMPT_PATHS，作为当前流程的中间状态或输出数据。
    EXEMPT_PATHS: ClassVar[set[str]] = {"/openapi.json", "/docs", "/redoc"}

    # 业务意图：按客户端 IP 全局限流，豁免健康检查、文档和 CORS 预检。
    async def check(self, request: Request) -> Response | None:
        """按客户端 IP 全局限流，豁免健康检查、文档和 CORS 预检。"""

        # 豁免路径和 CORS 预检请求
        if is_probe_request(request) or request.url.path in self.EXEMPT_PATHS or request.method == "OPTIONS":
            # 预检和运维探针不受业务限流影响。
            return None

        # 限流运行在路由异常处理器之外，需要在此保留池繁忙的 503 与重试响应头。
        from fastapi import HTTPException

        # 复用共享边界 app.core.config，避免在本模块复制其规则
        from app.core.config import settings

        # 复用共享边界 app.core.ip_utils，避免在本模块复制其规则
        from app.core.ip_utils import get_client_ip

        # 复用共享边界 app.core.request_body，避免在本模块复制其规则
        from app.core.request_body import InputBoundaryError, input_error_response

        # 复用共享边界 app.core.response，避免在本模块复制其规则
        from app.core.response import error

        # 复用共享边界 app.utils.redis_client，避免在本模块复制其规则
        from app.utils.redis_client import rate_limit_check

        # 准备 client_ip，作为当前流程的中间状态或输出数据。
        client_ip = get_client_ip(request) or "unknown"
        # 准备 key，作为当前流程的中间状态或输出数据。
        key = f"global_rate_limit:{client_ip}"

        # 排队超时属于后端繁忙，不应误报用户超过请求速率或落入通用 500。
        try:
            # 异步调用完成后保留 allowed，供 check 后续步骤使用
            allowed = await rate_limit_check(
                key,
                settings.GLOBAL_RATE_LIMIT_PER_MINUTE,
                60,
            )
        # 捕获此处列出的异常，按该分支的规则处理失败
        except HTTPException as exc:
            # 此时语言中间件尚未执行；复用入口错误渲染，保留语言、追踪编号及模型协议格式。
            response = input_error_response(request, InputBoundaryError(exc.detail, exc.status_code))
            # 通过 response.headers.update 维护 check 的阶段集合，使后续成员处理基于最新状态
            response.headers.update(exc.headers or {})
            # 将 cast、Response、response 交还调用方，作为 check 的处理结果
            return cast(Response, response)

        # 根据 not allowed 选择对应业务分支。
        if not allowed:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return cast(Response, error("COMMON_RATE_LIMITED", 429))

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None


# 业务意图：操作注释检查中间件：所有管理操作强制填写注释。
class OperationCommentMiddleware(_RequestCheckMiddleware):
    """
    操作注释检查中间件：所有管理操作强制填写注释。

    对写操作（POST/PUT/PATCH/DELETE）优先检查 X-Operation-Comment 请求头，
    并兼容请求体中的 comment 字段。使用请求头可避免严格 Pydantic Schema
    因额外的 comment 字段拒绝原本合法的业务请求。
    排除认证、历史记录、审计日志等只读或特殊路由。
    """

    # 需要检查注释的路由前缀
    CHECKED_PREFIXES: ClassVar[list[str]] = ["/api/v1/"]

    # 排除的路由（不需要注释）
    EXCLUDED_PATHS: ClassVar[list[str]] = [
        "/api/v1/auth/",
        "/api/v1/operation-history",
        "/api/v1/audit/logs",
        "/api/v1/usage/logs",
        "/api/v1/user/language",
        "/api/v1/user/preferences/",
        "/api/v1/languages",
        "/api/v1/operations/sla/probes",
    ]

    # 高频诊断操作不属于配置变更，无需填写业务操作注释。
    EXCLUDED_PATH_SUFFIXES: ClassVar[list[str]] = [
        "/health",
        "/test",
        "/sync",
    ]

    # 排除的 HTTP 方法
    EXCLUDED_METHODS: ClassVar[list[str]] = ["GET", "OPTIONS", "HEAD"]

    # GET/HEAD/OPTIONS 不是配置变更，不强制注释。
    async def check(self, request: Request) -> Response | None:
        """写操作强制操作注释；无注释时直接 400 短路。"""

        # 只检查写操作
        if request.method in self.EXCLUDED_METHODS:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None

        # 检查是否在排除列表中
        path = request.url.path
        # 根据 not any((path.startswith(prefix) for prefix in self.CHECKED_PREFIXES)) 选择对应业务分支。
        if not any(path.startswith(prefix) for prefix in self.CHECKED_PREFIXES):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None

        # 根据 any((path.startswith(prefix) for prefix in self.EXCLUDED_PATHS)) 选择对应业务分支。
        if any(path.startswith(prefix) for prefix in self.EXCLUDED_PATHS):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None

        # 检查是否需要注释
        from app.core.config import settings

        # 复用共享边界 app.core.request_body，避免在本模块复制其规则
        from app.core.request_body import InputBoundaryError, input_error_response

        # 根据 settings.OPERATION_COMMENT_REQUIRED 选择对应业务分支。
        if settings.OPERATION_COMMENT_REQUIRED:
            # 调用 strip 获取 comment，供后续业务分支继续处理。
            comment = request.headers.get("X-Operation-Comment", "").strip()
            # 根据 not comment 选择对应业务分支。
            if not comment:
                # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
                try:

                    # 调用 json 获取 body，供后续业务分支继续处理。
                    # 注释兼容路径也必须复用请求体预算。
                    from app.core.request_body import read_request_json

                    # 异步调用完成后保留 body，供 check 后续步骤使用
                    body = await read_request_json(request)
                    # 根据 isinstance(body, dict) 选择对应业务分支。
                    if isinstance(body, dict):
                        # 调用 strip 获取 comment，供后续业务分支继续处理。
                        comment = str(body.get("comment") or "").strip()
                # 捕获当前阶段的失败并按统一错误语义向上层传递。
                except InputBoundaryError as exc:
                    # 不把真实的 413 / 408 / 415 吞成“缺少操作注释”。
                    return cast(Response, input_error_response(request, exc))
                # 捕获此处列出的异常，按该分支的规则处理失败
                except (ValueError, RecursionError):
                    # 无请求体或非 JSON 写操作可以通过请求头提供注释。
                    comment = ""
            # 根据 not comment 选择对应业务分支。
            if not comment:

                # 复用共享边界 app.core.response，避免在本模块复制其规则
                from app.core.response import error

                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return cast(Response, error("COMMENT_REQUIRED", 400))
            # 准备 request.state.operation_comment，作为当前流程的中间状态或输出数据。
            request.state.operation_comment = comment

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
