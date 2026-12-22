"""Bound HTTP input before middleware, JSON decoding and multipart parsing."""

# Core input policy is shared by ASGI admission and explicit business readers.
from __future__ import annotations

# 装配 deque 依赖，使 request_body 使用标准接口完成其职责
from collections import deque

# 装配 dataclass 依赖，使 request_body 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 json 依赖，使 request_body 使用标准接口完成其职责
import json

# 装配 re 依赖，使 request_body 使用标准接口完成其职责
import re

# 装配 SpooledTemporaryFile 依赖，使 request_body 使用标准接口完成其职责
from tempfile import SpooledTemporaryFile

# 装配 Lock 依赖，使 request_body 使用标准接口完成其职责
from threading import Lock

# 装配 time 依赖，使 request_body 使用标准接口完成其职责
import time

# 装配 Any, Literal 依赖，使 request_body 使用标准接口完成其职责
from typing import Any, Literal

# 装配 anyio 依赖，使 request_body 使用标准接口完成其职责
import anyio

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Request

# 装配 ClientDisconnect 依赖，使 request_body 使用标准接口完成其职责
from starlette.requests import ClientDisconnect

# 装配 JSONResponse 依赖，使 request_body 使用标准接口完成其职责
from starlette.responses import JSONResponse

# 装配 ASGIApp, Message, Receive, Scope, Send 依赖，使 request_body 使用标准接口完成其职责
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# Diagnostic counters do not change the slot or retained-byte ownership rules.
from app.core import performance

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 接收阶段与路由内主动读取共享预期拒绝日志，不输出原始请求体。
from app.core.request_errors import log_request_exception

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import error, with_trace_id

# 复用共享边界 app.i18n，避免在本模块复制其规则
from app.i18n import DEFAULT_LANGUAGE, Language, get_message


# Limits follow actual routes, never a client-supplied content type or length.
GATEWAY_PROTOCOLS = {
    "/v1/chat/completions": "openai_chat",
    "/v1/messages": "anthropic_messages",
    "/v1/responses": "openai_responses",
}
# 经 re.compile 取得 _BRAND_UPLOAD，供 request_body 后续步骤使用
_BRAND_UPLOAD = re.compile(r"/api/v1/(?:enterprise|platform|enterprises/[^/]+)/branding/assets")
# 保存 _PREVIEW_UPLOAD 的阶段状态，供 request_body 后续判断与输出复用
_PREVIEW_UPLOAD = "/api/v1/content-safety/previews/files"
# 分块读取固定为 64 KiB，限制每次读取带来的短时内存占用；总量另由输入预算约束。
_CHUNK_BYTES = 64 * 1024
# 将输入席位、等待队列与字节责任的共享计数更新串行化，避免并发漏记或重复释放。
_admission_lock = Lock()
# 只统计已取得输入处理席位的请求；等待者尚未读取请求体。
_active_inputs = 0
# Only an event and a lease wait here; queued requests have not read or buffered their bodies.
_input_waiters: deque[tuple[_InputLease, anyio.Event]] = deque()
# Stages share the original process-wide limit; handing off never opens an extra admission slot.
_input_stages = {"receive": 0, "prepare": 0}
# Byte responsibility outlives the pre-header slot because parsed input can remain referenced by SSE.
_retained_input_bytes = 0
# 记录保留字节的峰值用于诊断；峰值不参与当前责任的释放或准入判定。
_peak_input_bytes = 0
# 单独累计字节预算拒绝次数，供运维区分容量不足与其他输入错误。
_byte_budget_rejections = 0
# 保存 _INPUT_DEADLINE 的阶段状态，供 request_body 后续判断与输出复用
_INPUT_DEADLINE = "bustoken.input_deadline"


def input_snapshot(max_concurrent: int, max_bytes: int) -> dict[str, int]:
    """Expose aggregate input responsibility without retaining identities or request payloads."""
    # Sampling shares the admission lock so concurrent releases cannot produce inconsistent byte totals.
    with _admission_lock:
        # 将 max_concurrent、_active_inputs、settings.REQUEST_BODY_M… 交还调用方，作为 input_snapshot 的处理结果
        return {
            "limit": max_concurrent,
            "active": _active_inputs,
            "queued": len(_input_waiters),
            "queue_limit": settings.REQUEST_BODY_MAX_QUEUED,
            "receiving": _input_stages["receive"],
            "preparing": _input_stages["prepare"],
            "byte_limit": max_bytes,
            "reserved_bytes": _retained_input_bytes,
            "peak_bytes": _peak_input_bytes,
            "byte_rejections_total": _byte_budget_rejections,
        }


def _input_time_remaining(scope: Scope) -> float:
    """Share one monotonic deadline across network reception and the first body replay."""
    # Isolated routers establish the deadline at their first explicit read; middleware establishes it earlier.
    now = anyio.current_time()
    # 经 scope.setdefault 取得 deadline，供 _input_time_remaining 后续步骤使用
    deadline = scope.setdefault(_INPUT_DEADLINE, now + settings.REQUEST_BODY_TIMEOUT_SECONDS)
    # 将 max、now、float、deadline 交还调用方，作为 _input_time_remaining 的处理结果
    return max(0.0, float(deadline) - now)


class InputBoundaryError(Exception):
    """A stable input rejection, separate from invalid JSON or domain failures."""

    def __init__(self, code: str, status_code: int, *, max_bytes: int | None = None) -> None:
        """Retain machine-readable status and the applicable byte limit."""
        # Do not include raw body, credentials or parser exceptions in errors.
        self.code, self.status_code, self.max_bytes = code, status_code, max_bytes
        # 调用 super(…).__init__ 完成 __init__ 此阶段的边界操作
        super().__init__(code)


def body_limit(scope: Scope) -> int:
    """Select a configured total input limit, including multipart overhead."""
    # Trailing slash redirects cannot obtain a different resource budget.
    path = scope.get("path", "").rstrip("/")
    # 根据 path、GATEWAY_PROTOCOLS 识别可提前完成的路径，避免继续执行后续步骤
    if path in GATEWAY_PROTOCOLS:
        # 将 settings.REQUEST_MODEL_MAX_BYTES 交还调用方，作为 body_limit 的处理结果
        return settings.REQUEST_MODEL_MAX_BYTES
    # 根据 _BRAND_UPLOAD.fullmatch、path 识别可提前完成的路径，避免继续执行后续步骤
    if _BRAND_UPLOAD.fullmatch(path):
        # 将 settings.REQUEST_BRANDING_MAX_BYTES 交还调用方，作为 body_limit 的处理结果
        return settings.REQUEST_BRANDING_MAX_BYTES
    # 根据 path、_PREVIEW_UPLOAD 识别可提前完成的路径，避免继续执行后续步骤
    if path == _PREVIEW_UPLOAD:
        # 将 settings.REQUEST_PREVIEW_MAX_BYTES 交还调用方，作为 body_limit 的处理结果
        return settings.REQUEST_PREVIEW_MAX_BYTES
    # 将 settings.REQUEST_BODY_MAX_BYTES 交还调用方，作为 body_limit 的处理结果
    return settings.REQUEST_BODY_MAX_BYTES


def input_error_response(request: Request, exc: InputBoundaryError) -> JSONResponse:
    """Render management or model protocol errors, even before language middleware."""
    # 此处是两种输入拒绝路径的唯一响应边界，避免重复记日志。
    log_request_exception(request, exc)
    # Match the existing query/header language precedence without leaking ContextVars.
    lang = request.query_params.get("lang")
    # 依据 lang、value.value、Language 区分处理路径，保证 input_error_response 只执行适用分支
    if lang not in {value.value for value in Language}:
        # 保存 lang 的阶段状态，供 input_error_response 后续判断与输出复用
        lang = "en" if "en" in request.headers.get("accept-language", "").lower() else DEFAULT_LANGUAGE.value
    # 保存 details 的阶段状态，供 input_error_response 后续判断与输出复用
    details = {} if exc.max_bytes is None else {"max_bytes": exc.max_bytes}
    # 经 GATEWAY_PROTOCOLS.get 取得 protocol，供 input_error_response 后续步骤使用
    protocol = GATEWAY_PROTOCOLS.get(request.url.path.rstrip("/"))
    # 依据 protocol 区分处理路径，保证 input_error_response 只执行适用分支
    if protocol:
        # Preserve the protocol envelope and accounting version on early rejects.
        message = get_message(exc.code, lang=lang, max_bytes=exc.max_bytes)
        # 为 input_error_response 固定 content 的成员与顺序，后续处理以此集合为边界
        content: dict[str, Any] = {
            "error": {
                "type": "api_error" if protocol == "anthropic_messages" else "gateway_error",
                "message": message,
                "code": exc.code,
                **({"details": details} if details else {}),
            }
        }
        # 依据 protocol 区分处理路径，保证 input_error_response 只执行适用分支
        if protocol == "anthropic_messages":
            # 保存 content['type'] 的阶段状态，供 input_error_response 后续判断与输出复用
            content["type"] = "error"
        # 接收阶段和容量保护都复用最外层编号，不依赖业务路由是否已经执行。
        response = JSONResponse(
            with_trace_id(content), status_code=exc.status_code, headers={"X-Bustoken-Accounting-Version": "1"}
        )
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # Management callers retain the translated code/message/data envelope.
        response = error(exc.code, exc.status_code, data=details, lang=lang, **details)
    # 依据 exc.status_code 区分处理路径，保证 input_error_response 只执行适用分支
    if exc.status_code == 429:
        # 保存 response.headers['Retry-After'] 的阶段状态，供 input_error_response 后续判断与输出复用
        response.headers["Retry-After"] = "1"
    # 将 response 交还调用方，作为 input_error_response 的处理结果
    return response


def input_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Adapt Starlette's general exception handler signature to input failures."""
    # Registration guarantees this type; unrelated exceptions must never be relabeled.
    if not isinstance(exc, InputBoundaryError):
        # 终止 input_exception_handler 此条失败路径，将异常交给调用方决定后续处理
        raise exc
    # 将 input_error_response、request、exc 交还调用方，作为 input_exception_handler 的处理结果
    return input_error_response(request, exc)


def _declared_length(request: Request, maximum: int) -> int | None:
    """Reject unsupported encoding and ambiguous framing without consuming input."""
    # Compressed bodies are unsupported; no implicit decompression budget exists.
    encodings = request.headers.getlist("content-encoding")
    # 用 encodings、len、encodings[索引].strip(…).lower、encodings[索引].strip 守住此处前置约束，不满足合法路径时立即拒绝继续
    if encodings and (len(encodings) != 1 or encodings[0].strip().lower() != "identity"):
        # 终止 _declared_length 此条失败路径，将异常交给调用方决定后续处理
        raise InputBoundaryError("REQUEST_ENCODING_UNSUPPORTED", 415)
    # 经 request.headers.getlist 取得 lengths，供 _declared_length 后续步骤使用
    lengths = request.headers.getlist("content-length")
    # 经 request.headers.getlist 取得 transfers，供 _declared_length 后续步骤使用
    transfers = request.headers.getlist("transfer-encoding")
    # 用 transfers、lengths、len、transfers[索引].strip(…).lower、transfers[索引]… 守住此处前置约束，不满足合法路径时立即拒绝继续
    if transfers and (lengths or len(transfers) != 1 or transfers[0].strip().lower() != "chunked"):
        # 终止 _declared_length 此条失败路径，将异常交给调用方决定后续处理
        raise InputBoundaryError("REQUEST_LENGTH_INVALID", 400)
    # 根据 lengths 识别可提前完成的路径，避免继续执行后续步骤
    if not lengths:
        # 将 此分支约定的值 交还调用方，作为 _declared_length 的处理结果
        return None
    # Bound integer parsing as well as values; duplicate lengths are ambiguous.
    value = lengths[0].strip()
    # 用 len、lengths、re.fullmatch、value 守住此处前置约束，不满足合法路径时立即拒绝继续
    if len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,20}", value):
        # 终止 _declared_length 此条失败路径，将异常交给调用方决定后续处理
        raise InputBoundaryError("REQUEST_LENGTH_INVALID", 400)
    # 经 int 取得 length，供 _declared_length 后续步骤使用
    length = int(value)
    # 用 length、maximum 守住此处前置约束，不满足合法路径时立即拒绝继续
    if length > maximum:
        # 终止 _declared_length 此条失败路径，将异常交给调用方决定后续处理
        raise InputBoundaryError("REQUEST_BODY_TOO_LARGE", 413, max_bytes=maximum)
    # 将 length 交还调用方，作为 _declared_length 的处理结果
    return length


async def read_request_bytes(request: Request, *, max_bytes: int | None = None) -> bytes:
    """Read bounded original bytes, also safe in isolated routers without admission."""
    # stream() reuses Starlette's existing body cache; callers share this cache too.
    maximum = body_limit(request.scope) if max_bytes is None else max_bytes
    # 经 _declared_length 取得 declared，供 read_request_bytes 后续步骤使用
    declared = _declared_length(request, maximum)
    # 经 getattr 取得 cached，供 read_request_bytes 后续步骤使用
    cached = getattr(request, "_body", None)
    # 依据 cached 区分处理路径，保证 read_request_bytes 只执行适用分支
    if cached is not None:
        # 用 maximum、len、cached 守住此处前置约束，不满足合法路径时立即拒绝继续
        if len(cached) > maximum:
            # 终止 read_request_bytes 此条失败路径，将异常交给调用方决定后续处理
            raise InputBoundaryError("REQUEST_BODY_TOO_LARGE", 413, max_bytes=maximum)
        # 用 declared、len、cached 守住此处前置约束，不满足合法路径时立即拒绝继续
        if declared is not None and len(cached) != declared:
            # 终止 read_request_bytes 此条失败路径，将异常交给调用方决定后续处理
            raise InputBoundaryError("REQUEST_LENGTH_INVALID", 400)
        # 将 bytes、cached 交还调用方，作为 read_request_bytes 的处理结果
        return bytes(cached)
    # Keep one immutable chunk directly; fragmented bodies still use one bounded accumulator.
    payload: bytes | bytearray = b""
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 anyio.fail_after(_input_time_remaining(request.sc… 内，退出时交还上下文管理器收尾
        with anyio.fail_after(_input_time_remaining(request.scope)):
            # 逐轮处理 request.stream，使 read_request_bytes 按声明的范围推进
            async for chunk in request.stream():
                # 用 maximum、len、payload、chunk 守住此处前置约束，不满足合法路径时立即拒绝继续
                if len(payload) + len(chunk) > maximum:
                    # 终止 read_request_bytes 此条失败路径，将异常交给调用方决定后续处理
                    raise InputBoundaryError("REQUEST_BODY_TOO_LARGE", 413, max_bytes=maximum)
                # Empty framing (including Starlette's final chunk) must not force a copy.
                if not chunk:
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
                # 依据 payload 区分处理路径，保证 read_request_bytes 只执行适用分支
                if not payload:
                    # 经 bytes 取得 payload，供 read_request_bytes 后续步骤使用
                    payload = bytes(chunk)
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # Promote only when a second nonempty chunk requires concatenation.
                    if isinstance(payload, bytes):
                        # 经 bytearray 取得 payload，供 read_request_bytes 后续步骤使用
                        payload = bytearray(payload)
                    # 通过 payload.extend 维护 read_request_bytes 的阶段集合，使后续成员处理基于最新状态
                    payload.extend(chunk)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except TimeoutError as exc:
        # 终止 read_request_bytes 此条失败路径，将异常交给调用方决定后续处理
        raise InputBoundaryError("REQUEST_BODY_TIMEOUT", 408) from exc
    # Never authenticate a signature over a truncated or differently framed body.
    if declared is not None and len(payload) != declared:
        # 终止 read_request_bytes 此条失败路径，将异常交给调用方决定后续处理
        raise InputBoundaryError("REQUEST_LENGTH_INVALID", 400)
    # 经 bytes 取得 request._body，供 read_request_bytes 后续步骤使用
    request._body = bytes(payload)
    # 将 request._body 交还调用方，作为 read_request_bytes 的处理结果
    return request._body


async def read_request_json(request: Request, *, max_bytes: int | None = None) -> Any:
    """Decode only admitted bytes; preserve the caller's invalid-JSON semantics."""
    # Parse once per Request; OA first reads the same exact bytes for HMAC.
    raw = await read_request_bytes(request, max_bytes=max_bytes)
    # 依据 hasattr、request 区分处理路径，保证 read_request_json 只执行适用分支
    if not hasattr(request, "_json"):
        # 恢复 request._json 的结构化输入，后续逻辑只处理解析后的数据形状
        request._json = json.loads(raw)
    # 将 request._json 交还调用方，作为 read_request_json 的处理结果
    return request._json


@dataclass
class _InputLease:
    """Release admission once, across early response, exception and cancellation."""

    # Shared process counter also covers multiple app instances in one worker.
    held: bool = False
    # Content-Length can reserve up front; unknown-length bodies reserve cumulatively before each write.
    reserved_bytes: int = 0
    # Zero denotes disabled observation; the lease already owns the slot lifetime.
    acquired_at: float = 0.0
    # Phase timers split the existing hold time without changing slot or byte-budget lifetimes.
    stage: Literal["receive", "prepare"] = "receive"
    # 保存 stage_started_at 的阶段状态，供 request_body 后续判断与输出复用
    stage_started_at: float = 0.0
    # Response metadata proves actual queue admission rather than trusting a client-supplied flag.
    queued: bool = False
    # 保存 queue_wait_seconds 的阶段状态，供 request_body 后续判断与输出复用
    queue_wait_seconds: float = 0.0

    def _acquire_locked(self, *, mark_request: bool = True) -> None:
        """Transfer one free slot while the shared admission lock is held."""
        # Grant ownership before waking a waiter so newcomers cannot steal the released slot.
        global _active_inputs
        # 推进 _active_inputs 的累计状态，让后续判定包含本轮处理结果
        _active_inputs += 1
        # 保存 self.stage 的阶段状态，供 _acquire_locked 后续判断与输出复用
        self.stage = "receive"
        # 推进 _input_stages[self.stage] 的累计状态，让后续判定包含本轮处理结果
        _input_stages[self.stage] += 1
        # 保存 self.held 的阶段状态，供 _acquire_locked 后续判断与输出复用
        self.held = True
        # 依据 performance.enabled 区分处理路径，保证 _acquire_locked 只执行适用分支
        if performance.enabled():
            # 为 self.acquired_at 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
            self.acquired_at = time.perf_counter()
            # 保存 self.stage_started_at 的阶段状态，供 _acquire_locked 后续判断与输出复用
            self.stage_started_at = self.acquired_at
            # 调用 performance.count 完成 _acquire_locked 此阶段的边界操作
            performance.count("input.acquired")
            # FIFO handoff runs in the previous owner's task; mark the new trace only when it resumes.
            if mark_request:
                # 调用 performance.mark 完成 _acquire_locked 此阶段的边界操作
                performance.mark("input.acquired")

    def acquire(self) -> None:
        """Fail immediately instead of queuing bodies in application memory."""
        # 计数更新必须原子完成；计数路径不等待异步资源。
        with _admission_lock:
            # 依据 self.held 区分处理路径，保证 acquire 只执行适用分支
            if not self.held:
                # 依据 _input_waiters、_active_inputs、settings.REQUEST_BODY_MAX_CONCURRE… 区分处理路径，保证 acquire 只执行适用分支
                if _active_inputs >= settings.REQUEST_BODY_MAX_CONCURRENT or _input_waiters:
                    # Count rejected acquisitions without creating a waiting queue.
                    performance.count("input.busy")
                    # Attribute saturation to current owners, not to the rejected body's size.
                    stage = (
                        "mixed"
                        if all(_input_stages.values())
                        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                        else ("receive" if _input_stages["receive"] else "prepare")
                    )
                    # 调用 performance.count 完成 acquire 此阶段的边界操作
                    performance.count(f"input.busy.{stage}")
                    # 终止 acquire 此条失败路径，将异常交给调用方决定后续处理
                    raise InputBoundaryError("REQUEST_BODY_BUSY", 429)
                # 调用 self._acquire_locked 完成 acquire 此阶段的边界操作
                self._acquire_locked()

    async def acquire_or_wait(self, scope: Scope) -> None:
        """Wait in a bounded FIFO without consuming input, a database connection or an upstream slot."""
        # One body deadline starts before queuing; waiting cannot reset the original receive deadline.
        remaining = min(settings.REQUEST_BODY_QUEUE_TIMEOUT_SECONDS, _input_time_remaining(scope))
        # 在 _admission_lock 的协调范围内处理共享状态，避免未受控的并发交错
        with _admission_lock:
            # 根据 self.held 识别可提前完成的路径，避免继续执行后续步骤
            if self.held:
                # 在 acquire_or_wait 此路径结束处理，避免落入后续不适用的操作
                return
            # 依据 _active_inputs、settings.REQUEST_BODY_MAX_CONCURRENT、_input_waite… 区分处理路径，保证 acquire_or_wait 只执行适用分支
            if _active_inputs < settings.REQUEST_BODY_MAX_CONCURRENT and not _input_waiters:
                # 调用 self._acquire_locked 完成 acquire_or_wait 此阶段的边界操作
                self._acquire_locked()
                # 在 acquire_or_wait 此路径结束处理，避免落入后续不适用的操作
                return
            # A full queue still rejects promptly; no unbounded number of waiting request tasks is retained.
            if len(_input_waiters) >= settings.REQUEST_BODY_MAX_QUEUED:
                # 调用 performance.count 完成 acquire_or_wait 此阶段的边界操作
                performance.count("input.queue_full")
                # 调用 performance.count 完成 acquire_or_wait 此阶段的边界操作
                performance.count("input.busy")
                # 终止 acquire_or_wait 此条失败路径，将异常交给调用方决定后续处理
                raise InputBoundaryError("REQUEST_INPUT_QUEUE_FULL", 429)
            # 为 acquire_or_wait 固定 waiter 的成员与顺序，后续处理以此集合为边界
            waiter = (self, anyio.Event())
            # 通过 _input_waiters.append 维护 acquire_or_wait 的阶段集合，使后续成员处理基于最新状态
            _input_waiters.append(waiter)
            # 保存 self.queued 的阶段状态，供 acquire_or_wait 后续判断与输出复用
            self.queued = True
            # 调用 performance.count 完成 acquire_or_wait 此阶段的边界操作
            performance.count("input.queued")
        # 为 started 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
        started = time.perf_counter()
        # Cleanup distinguishes a delivered permit from cancellation racing with FIFO handoff.
        acquired = False
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # A cancelled or timed-out waiter must return a concurrently granted permit exactly once.
            with anyio.fail_after(remaining):
                # 等待 waiter[索引].wait 完成 acquire_or_wait 此阶段的边界操作
                await waiter[1].wait()
            # 保存 acquired 的阶段状态，供 acquire_or_wait 后续判断与输出复用
            acquired = True
            # 调用 performance.mark 完成 acquire_or_wait 此阶段的边界操作
            performance.mark("input.acquired")
        # 捕获此处列出的异常，按该分支的规则处理失败
        except TimeoutError as exc:
            # 调用 performance.count 完成 acquire_or_wait 此阶段的边界操作
            performance.count("input.queue_timeout")
            # Count an input rejection only if no permit was granted on the deadline's loop turn.
            if not self.held:
                # 调用 performance.count 完成 acquire_or_wait 此阶段的边界操作
                performance.count("input.busy")
            # 终止 acquire_or_wait 此条失败路径，将异常交给调用方决定后续处理
            raise InputBoundaryError("REQUEST_INPUT_QUEUE_TIMEOUT", 429) from exc
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Removing an abandoned head wakes the next eligible request without polling or another timer.
            self.queue_wait_seconds = time.perf_counter() - started
            # 调用 performance.observe 完成 acquire_or_wait 此阶段的边界操作
            performance.observe("input.wait", self.queue_wait_seconds)
            # 在 _admission_lock 的协调范围内处理共享状态，避免未受控的并发交错
            with _admission_lock:
                # 依据 waiter、_input_waiters 区分处理路径，保证 acquire_or_wait 只执行适用分支
                if waiter in _input_waiters:
                    # 通过 _input_waiters.remove 维护 acquire_or_wait 的阶段集合，使后续成员处理基于最新状态
                    _input_waiters.remove(waiter)
                # 调用 _grant_waiters_locked 完成 acquire_or_wait 此阶段的边界操作
                _grant_waiters_locked()
            # Remove the queue entry before returning a permit, so an abandoned waiter cannot be regranted.
            if not acquired:
                # 调用 self.release 完成 acquire_or_wait 此阶段的边界操作
                self.release()

    def queue_headers(self) -> dict[str, str]:
        """Expose only actual queue residence, with no identities or body metadata."""
        # Nonqueued responses cannot opt into the relaxed first-content objective.
        return (
            {"X-Bustoken-Input-Queued": "1", "X-Bustoken-Queue-Wait-Seconds": f"{self.queue_wait_seconds:.6f}"}
            if self.queued
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else {}
        )

    def begin_prepare(self) -> None:
        """Atomically transfer the same permit from network reception to application preparation."""
        # A full body is still charged until headers: releasing here would silently double effective concurrency.
        with _admission_lock:
            # 根据 self.held、self.stage 识别可提前完成的路径，避免继续执行后续步骤
            if not self.held or self.stage == "prepare":
                # 在 begin_prepare 此路径结束处理，避免落入后续不适用的操作
                return
            # 推进 _input_stages['receive'] 的累计状态，让后续判定包含本轮处理结果
            _input_stages["receive"] -= 1
            # 推进 _input_stages['prepare'] 的累计状态，让后续判定包含本轮处理结果
            _input_stages["prepare"] += 1
            # 保存 self.stage 的阶段状态，供 begin_prepare 后续判断与输出复用
            self.stage = "prepare"
            # 依据 self.stage_started_at 区分处理路径，保证 begin_prepare 只执行适用分支
            if self.stage_started_at:
                # 为 now 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
                now = time.perf_counter()
                # 调用 performance.observe 完成 begin_prepare 此阶段的边界操作
                performance.observe("input.receive", now - self.stage_started_at)
                # 保存 self.stage_started_at 的阶段状态，供 begin_prepare 后续判断与输出复用
                self.stage_started_at = now

    def reserve(self, size: int) -> None:
        """Reject bytes before buffering or parsing, without allocating a waiting request."""
        # Count both in-memory and spooled originals as a conservative responsibility for their later readers.
        global _retained_input_bytes, _peak_input_bytes, _byte_budget_rejections
        # 在 _admission_lock 的协调范围内处理共享状态，避免未受控的并发交错
        with _admission_lock:
            # 经 max 取得 extra，供 reserve 后续步骤使用
            extra = max(0, size - self.reserved_bytes)
            # 依据 settings.REQUEST_BODY_MAX_BUFFERED_BYTES、_retained_input_bytes、e… 区分处理路径，保证 reserve 只执行适用分支
            if _retained_input_bytes + extra > settings.REQUEST_BODY_MAX_BUFFERED_BYTES:
                # 推进 _byte_budget_rejections 的累计状态，让后续判定包含本轮处理结果
                _byte_budget_rejections += 1
                # 终止 reserve 此条失败路径，将异常交给调用方决定后续处理
                raise InputBoundaryError("REQUEST_BODY_BUDGET_EXCEEDED", 429)
            # 推进 _retained_input_bytes 的累计状态，让后续判定包含本轮处理结果
            _retained_input_bytes += extra
            # 推进 self.reserved_bytes 的累计状态，让后续判定包含本轮处理结果
            self.reserved_bytes += extra
            # 经 max 取得 _peak_input_bytes，供 reserve 后续步骤使用
            _peak_input_bytes = max(_peak_input_bytes, _retained_input_bytes)

    def release(self, *, release_bytes: bool = True) -> None:
        """Return the process slot without an await or cancellation window."""
        # 计数更新必须原子完成；计数路径不等待异步资源。
        global _active_inputs, _retained_input_bytes
        # 在 _admission_lock 的协调范围内处理共享状态，避免未受控的并发交错
        with _admission_lock:
            # 依据 self.held 区分处理路径，保证 release 只执行适用分支
            if self.held:
                # 保存 self.held 的阶段状态，供 release 后续判断与输出复用
                self.held = False
                # 推进 _active_inputs 的累计状态，让后续判定包含本轮处理结果
                _active_inputs -= 1
                # 推进 _input_stages[self.stage] 的累计状态，让后续判定包含本轮处理结果
                _input_stages[self.stage] -= 1
                # Header release ends input preparation, not retained-body byte responsibility.
                if self.acquired_at:
                    # Last-stage completion and total hold share one clock read; early exits remain measurable.
                    now = time.perf_counter()
                    # 调用 performance.observe 完成 release 此阶段的边界操作
                    performance.observe(f"input.{self.stage}", now - self.stage_started_at)
                    # 调用 performance.observe 完成 release 此阶段的边界操作
                    performance.observe("input.hold", now - self.acquired_at)
                    # 调用 performance.count 完成 release 此阶段的边界操作
                    performance.count("input.released")
                    # 调用 performance.mark 完成 release 此阶段的边界操作
                    performance.mark("input.released")
                    # 保存 self.acquired_at 的阶段状态，供 release 后续判断与输出复用
                    self.acquired_at = 0.0
                    # 保存 self.stage_started_at 的阶段状态，供 release 后续判断与输出复用
                    self.stage_started_at = 0.0
            # Headers return only the preparation slot; request exit returns the retained byte responsibility.
            if release_bytes:
                # 推进 _retained_input_bytes 的累计状态，让后续判定包含本轮处理结果
                _retained_input_bytes -= self.reserved_bytes
                # 保存 self.reserved_bytes 的阶段状态，供 release 后续判断与输出复用
                self.reserved_bytes = 0
            # FIFO handoff reserves only the existing preparation capacity, never an extra active slot.
            _grant_waiters_locked()


def _grant_waiters_locked() -> None:
    """Hand released preparation slots to queued requests under the admission lock."""
    # Setting an AnyIO event does not await; each recipient already owns its permit when it resumes.
    while _input_waiters and _active_inputs < settings.REQUEST_BODY_MAX_CONCURRENT:
        # 经 _input_waiters.popleft 取得 (lease, event)，供 _grant_waiters_locked 后续步骤使用
        lease, event = _input_waiters.popleft()
        # 调用 lease._acquire_locked 完成 _grant_waiters_locked 此阶段的边界操作
        lease._acquire_locked(mark_request=False)
        # 调用 event.set 完成 _grant_waiters_locked 此阶段的边界操作
        event.set()


class RequestBodyLimitMiddleware:
    """Preflight complete bounded input before any application parser can run."""

    def __init__(self, app: ASGIApp) -> None:
        """Wrap the application inside audit but outside all body consumers."""
        # Shared process admission applies across app instances; an idle queue holds no loop-bound objects.
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Receive with a deadline, replay bounded chunks, then free all resources."""
        # Lifespan and WebSocket streams have independent framing and policies.
        if scope["type"] != "http":
            # 等待 self.app 完成 __call__ 此阶段的边界操作
            await self.app(scope, receive, send)
            # 在 __call__ 此路径结束处理，避免落入后续不适用的操作
            return
        # 经 Request 取得 request，供 __call__ 后续步骤使用
        request = Request(scope)
        # 经 _InputLease 取得 lease，供 __call__ 后续步骤使用
        lease = _InputLease()
        # 保存 started 的阶段状态，供 __call__ 后续判断与输出复用
        started = False
        # 保存 buffer 的阶段状态，供 __call__ 后续判断与输出复用
        buffer: anyio.AsyncFile[bytes] | None = None
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 经 body_limit 取得 maximum，供 __call__ 后续步骤使用
            maximum = body_limit(scope)
            # 经 _declared_length 取得 declared，供 __call__ 后续步骤使用
            declared = _declared_length(request, maximum)
            # Bodyless reads remain usable when upload/model admission is saturated.
            if (
                scope.get("method") not in {"GET", "HEAD", "OPTIONS"}
                or declared
                or request.headers.get("transfer-encoding")
            ):
                # Only model endpoints queue; management/upload paths retain their immediate admission policy.
                if scope.get("path", "").rstrip("/") in GATEWAY_PROTOCOLS:
                    # 等待 lease.acquire_or_wait 完成 __call__ 此阶段的边界操作
                    await lease.acquire_or_wait(scope)
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 调用 lease.acquire 完成 __call__ 此阶段的边界操作
                    lease.acquire()
            # Known oversized aggregate input is refused before reading even its first network event.
            if declared:
                # 调用 lease.reserve 完成 __call__ 此阶段的边界操作
                lease.reserve(declared)
            # Spill beyond 64 KiB to an automatically deleted private temporary file.
            spool = SpooledTemporaryFile(max_size=_CHUNK_BYTES, mode="w+b")  # noqa: SIM115 -- shielded finally owns close
            # 经 anyio.wrap_file 取得 buffer，供 __call__ 后续步骤使用
            buffer = anyio.wrap_file(spool)
            # Explicit rollover happens once, before a large event can inflate the memory spool.
            on_disk = False
            # 保存 total 的阶段状态，供 __call__ 后续判断与输出复用
            total = 0
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 把资源使用限定在 anyio.fail_after(_input_time_remaining(scope)) 内，退出时交还上下文管理器收尾
                with anyio.fail_after(_input_time_remaining(scope)):
                    # 逐轮处理 此处限定的输入，使 __call__ 按声明的范围推进
                    while True:
                        # 异步调用完成后保留 event，供 __call__ 后续步骤使用
                        event = await receive()
                        # 根据 event 识别可提前完成的路径，避免继续执行后续步骤
                        if event["type"] == "http.disconnect":
                            # 在 __call__ 此路径结束处理，避免落入后续不适用的操作
                            return
                        # 经 event.get 取得 chunk，供 __call__ 后续步骤使用
                        chunk = event.get("body", b"")
                        # 用 maximum、total、len、chunk 守住此处前置约束，不满足合法路径时立即拒绝继续
                        if total + len(chunk) > maximum:
                            # 终止 __call__ 此条失败路径，将异常交给调用方决定后续处理
                            raise InputBoundaryError("REQUEST_BODY_TOO_LARGE", 413, max_bytes=maximum)
                        # 依据 chunk 区分处理路径，保证 __call__ 只执行适用分支
                        if chunk:
                            # 调用 lease.acquire 完成 __call__ 此阶段的边界操作
                            lease.acquire()
                            # 推进 total 的累计状态，让后续判定包含本轮处理结果
                            total += len(chunk)
                            # Unknown or understated lengths cannot bypass the shared byte budget.
                            lease.reserve(total)
                            # Disk creation and copying the <=64 KiB prefix stay in the worker.
                            if total > _CHUNK_BYTES and not on_disk:
                                # 等待 anyio.to_thread.run_sync 完成 __call__ 此阶段的边界操作
                                await anyio.to_thread.run_sync(spool.rollover)
                                # 保存 on_disk 的阶段状态，供 __call__ 后续判断与输出复用
                                on_disk = True
                            # The event already owns these bytes; write it once without slicing.
                            await buffer.write(chunk)
                        # 依据 event.get 区分处理路径，保证 __call__ 只执行适用分支
                        if not event.get("more_body", False):
                            # 结束当前循环，继续执行循环后的步骤
                            break
                    # 用 declared、total 守住此处前置约束，不满足合法路径时立即拒绝继续
                    if declared is not None and total != declared:
                        # 终止 __call__ 此条失败路径，将异常交给调用方决定后续处理
                        raise InputBoundaryError("REQUEST_LENGTH_INVALID", 400)
                    # 等待 buffer.seek 完成 __call__ 此阶段的边界操作
                    await buffer.seek(0)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except TimeoutError as exc:
                # 终止 __call__ 此条失败路径，将异常交给调用方决定后续处理
                raise InputBoundaryError("REQUEST_BODY_TIMEOUT", 408) from exc
            # Do not retain the final network event throughout a long response.
            del event, chunk
            # Handoff occurs before downstream middleware/audit work; no await can observe an uncharged request.
            lease.begin_prepare()
            # Replaying preserves raw bytes and leaves later disconnect reads intact.
            remaining, finished = total, False
            # 经 anyio.Lock 取得 replay_lock，供 __call__ 后续步骤使用
            replay_lock = anyio.Lock()

            async def replay() -> Message:
                """Serve the admitted body once, then listen to the real connection."""
                # 复用并允许修改外层函数的状态 remaining, finished
                nonlocal remaining, finished
                # 在 replay_lock 的协调范围内处理共享状态，避免未受控的并发交错
                async with replay_lock:
                    # 依据 finished 区分处理路径，保证 replay 只执行适用分支
                    if not finished:
                        # 核对 buffer 满足 replay 的预期契约
                        assert buffer is not None
                        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                        try:
                            # Framework body()/multipart readers must share the same deadline as explicit readers.
                            with anyio.fail_after(_input_time_remaining(scope)):
                                # 保存 chunk 的本次读取快照，后续校验以同一份输入为准
                                chunk = await buffer.read(min(_CHUNK_BYTES, remaining))
                        # 捕获此处列出的异常，按该分支的规则处理失败
                        except TimeoutError as exc:
                            # 终止 replay 此条失败路径，将异常交给调用方决定后续处理
                            raise InputBoundaryError("REQUEST_BODY_TIMEOUT", 408) from exc
                        # 推进 remaining 的累计状态，让后续判定包含本轮处理结果
                        remaining -= len(chunk)
                        # 保存 finished 的阶段状态，供 replay 后续判断与输出复用
                        finished = remaining == 0
                        # 依据 finished 区分处理路径，保证 replay 只执行适用分支
                        if finished:
                            # 完成 buffer.aclose 的资源收尾，避免 replay 结束后继续占用该资源
                            await buffer.aclose()
                        # 将 chunk、finished 交还调用方，作为 replay 的处理结果
                        return {"type": "http.request", "body": chunk, "more_body": not finished}
                # 将 receive 交还调用方，作为 replay 的处理结果
                return await receive()

            async def observed_send(message: Message) -> None:
                """End admission at headers so a long SSE stream does not hold a slot."""
                # 复用并允许修改外层函数的状态 started, finished
                nonlocal started, finished
                # 依据 message 区分处理路径，保证 observed_send 只执行适用分支
                if message["type"] == "http.response.start":
                    # Evidence is generated by this middleware and cannot be spoofed by request headers.
                    message = {
                        **message,
                        "headers": [
                            *message.get("headers", []),
                            *((key.lower().encode(), value.encode()) for key, value in lease.queue_headers().items()),
                        ],
                    }
                    # 保存 started 的阶段状态，供 observed_send 后续判断与输出复用
                    started = True
                    # 调用 lease.release 完成 observed_send 此阶段的边界操作
                    lease.release(release_bytes=False)
                    # A route that answered without reading must not retain a spool during SSE.
                    async with replay_lock:
                        # 保存 finished 的阶段状态，供 observed_send 后续判断与输出复用
                        finished = True
                        # 核对 buffer 满足 observed_send 的预期契约
                        assert buffer is not None
                        # Replay may have already closed it; avoid another worker close job.
                        if not buffer.wrapped.closed:
                            # 完成 buffer.aclose 的资源收尾，避免 observed_send 结束后继续占用该资源
                            await buffer.aclose()
                # 等待 send 完成 observed_send 此阶段的边界操作
                await send(message)

            # 等待 self.app 完成 __call__ 此阶段的边界操作
            await self.app(scope, replay, observed_send)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except InputBoundaryError as exc:
            # Early failures never reach business code or get swallowed as bad JSON.
            if started:
                # 终止 __call__ 此条失败路径，将异常交给调用方决定后续处理
                raise
            # Release before sending a rejection, including when the client stops reading.
            lease.release()
            # A failed close remains eligible for the shielded retry in finally.
            if buffer is not None and not buffer.wrapped.closed:
                # 把资源使用限定在 anyio.CancelScope(shield=True) 内，退出时交还上下文管理器收尾
                with anyio.CancelScope(shield=True):
                    # 完成 buffer.aclose 的资源收尾，避免 __call__ 结束后继续占用该资源
                    await buffer.aclose()
            # 经 input_error_response 取得 response，供 __call__ 后续步骤使用
            response = input_error_response(request, exc)
            # Timed-out requests retain queue evidence even though no route or upstream was reached.
            response.headers.update(lease.queue_headers())
            # 依据 scope.get 区分处理路径，保证 __call__ 只执行适用分支
            if scope.get("http_version") in {"1.0", "1.1"}:
                # 保存 response.headers['Connection'] 的阶段状态，供 __call__ 后续判断与输出复用
                response.headers["Connection"] = "close"
            # 等待 response 完成 __call__ 此阶段的边界操作
            await response(scope, receive, send)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except ClientDisconnect:
            # Incomplete bodies cannot proceed to parsing or domain mutations.
            return
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # Successful replay/headers/error cleanup already released the owned file.
                if buffer is not None and not buffer.wrapped.closed:
                    # 把资源使用限定在 anyio.CancelScope(shield=True) 内，退出时交还上下文管理器收尾
                    with anyio.CancelScope(shield=True):
                        # 完成 buffer.aclose 的资源收尾，避免 __call__ 结束后继续占用该资源
                        await buffer.aclose()
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # Keep retained input budget through resource cleanup; even a close failure returns it exactly once.
                lease.release()
