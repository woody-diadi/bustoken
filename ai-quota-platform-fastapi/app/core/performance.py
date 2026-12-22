"""Optional, bounded per-worker timings; never retain payloads, keys or SQL parameters."""

# Only monotonic clocks and in-memory aggregates run on the request path.
from __future__ import annotations

# 装配 asyncio 依赖，使 performance 使用标准接口完成其职责
import asyncio

# 装配 deque 依赖，使 performance 使用标准接口完成其职责
from collections import deque

# 装配 Callable, Coroutine, Iterator 依赖，使 performance 使用标准接口完成其职责
from collections.abc import Callable, Coroutine, Iterator

# 装配 contextmanager 依赖，使 performance 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 ContextVar 依赖，使 performance 使用标准接口完成其职责
from contextvars import ContextVar

# 装配 dataclass, field 依赖，使 performance 使用标准接口完成其职责
from dataclasses import dataclass, field

# 装配 wraps 依赖，使 performance 使用标准接口完成其职责
from functools import wraps

# 装配 hashlib 依赖，使 performance 使用标准接口完成其职责
import hashlib

# 装配 math 依赖，使 performance 使用标准接口完成其职责
import math

# 装配 time 依赖，使 performance 使用标准接口完成其职责
import time

# 装配 Any, ParamSpec, TypeVar 依赖，使 performance 使用标准接口完成其职责
from typing import Any, ParamSpec, TypeVar

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings


# Fixed labels bound memory regardless of tenant count, SQL text or client identifiers.
STAGES = frozenset(
    {
        "request",
        "input.hold",
        # Queue residence is separate from active ownership, but remains part of client-observed TTFT.
        "input.wait",
        # Separate network reception from pre-header business work while retaining comparable total hold.
        "input.receive",
        "input.prepare",
        "auth",
        "routing",
        "admission",
        "attempt.prepare",
        "quota.reserve",
        "provider.slot",
        "upstream.open",
        "stream.settle",
        "stream.fail",
        "stream.disconnect",
        "audit.persist",
        "audit.spool",
        "outbox.pass",
        "aggregation.day",
        "snapshot.load",
        "integrity.verify",
        "db.acquire",
        "db.queue_wait",
        "db.hold",
        "db.sql",
        "db.transaction_before_finalize",
        "api.loop_lag",
    }
)
# 经 frozenset 取得 COUNTERS，供 performance 后续步骤使用
COUNTERS = frozenset(
    {
        "input.acquired",
        "input.released",
        "input.busy",
        # Bounded queue dispositions never share the active-input counters.
        "input.queued",
        "input.queue_full",
        "input.queue_timeout",
        # Fixed ownership labels avoid high-cardinality tenant/request metrics.
        "input.busy.receive",
        "input.busy.prepare",
        "input.busy.mixed",
        "sse.active",
        "sse.content_events",
        "sse.forwarded_bytes",
        "outbox.completed",
        "outbox.fallback",
        "outbox.failed",
        "audit.fallback",
        "audit.failed",
        "audit.commit_batches",
        "audit.committed_events",
        "audit.batch_conflicts",
        "audit.projection_batches",
        "audit.projected_events",
        "aggregation.days",
        "aggregation.hours",
        "aggregation.fact_pages",
        "aggregation.facts",
        "aggregation.cost_pages",
        "aggregation.cost_groups",
        "snapshot.hit",
        "snapshot.miss",
        "snapshot.bypass",
        # Reload protection is independently observable from underlying SQL failures.
        "snapshot.busy",
        "snapshot.timeout",
        "integrity.events",
        "trace.dropped",
    }
)
# 经 frozenset 取得 MARKS，供 performance 后续步骤使用
MARKS = frozenset(
    {
        "input.acquired",
        "input.released",
        "upstream.first_content",
        "upstream.finish",
        "upstream.usage",
        "upstream.done",
        "upstream.eof",
        "settlement.done",
    }
)
# 为 performance 固定 BUCKETS 的成员与顺序，后续处理以此集合为边界
BUCKETS = (0.0001, 0.0005, 0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1.0, 5.0, 15.0, 60.0, 180.0)
# 经 ParamSpec 取得 P，供 performance 后续步骤使用
P = ParamSpec("P")
# 经 TypeVar 取得 R，供 performance 后续步骤使用
R = TypeVar("R")


@dataclass
class RequestTiming:
    """Retain bounded timing metadata for one request, shared with its owned child tasks."""

    # Identifiers are digests only; completed scopes reject late child-task observations.
    trace_hash: str
    # 经 field 取得 started，供 performance 后续步骤使用
    started: float = field(default_factory=time.perf_counter)
    # 保存 request_hash 的阶段状态，供 performance 后续判断与输出复用
    request_hash: str | None = None
    # 保存 outcome 的阶段状态，供 performance 后续判断与输出复用
    outcome: str = "completed"
    # 经 field 取得 spans，供 performance 后续步骤使用
    spans: dict[str, float] = field(default_factory=dict)
    # 经 field 取得 marks，供 performance 后续步骤使用
    marks: dict[str, float] = field(default_factory=dict)
    # 保存 closed 的阶段状态，供 performance 后续判断与输出复用
    closed: bool = False


# Each process owns its aggregates; resource logs already provide pid and role.
current: ContextVar[RequestTiming | None] = ContextVar("performance_request", default=None)
# 为 performance 固定 _histograms 的成员与顺序，后续处理以此集合为边界
_histograms: dict[str, dict[str, Any]] = {}
# 为 performance 固定 _counters 的成员与顺序，后续处理以此集合为边界
_counters: dict[str, int] = {}
# 经 deque 取得 _traces，供 performance 后续步骤使用
_traces: deque[dict[str, Any]] = deque(maxlen=128)
# 保存 _last_cpu 的阶段状态，供 performance 后续判断与输出复用
_last_cpu: tuple[float, float] | None = None


def enabled() -> bool:
    """Keep the disabled path free of clocks, hashing and allocations."""
    # 将 bool、settings.PERFORMANCE_OBSERVATION_ENABLED 交还调用方，作为 enabled 的处理结果
    return bool(settings.PERFORMANCE_OBSERVATION_ENABLED)


def observe(stage: str, seconds: float, *, pool: str = "none", outcome: str = "ok") -> None:
    """Add one observation using fixed, non-cumulative histogram buckets in seconds."""
    # Reject accidental dynamic labels instead of creating high-cardinality series.
    if not enabled() or stage not in STAGES or pool not in {"none", "main", "audit", "poller", "licensing"}:
        # 在 observe 此路径结束处理，避免落入后续不适用的操作
        return
    # 根据 outcome、math.isfinite、seconds 识别可提前完成的路径，避免继续执行后续步骤
    if outcome not in {"ok", "error", "cancelled"} or not math.isfinite(seconds):
        # 在 observe 此路径结束处理，避免落入后续不适用的操作
        return
    # 保存 key 的阶段状态，供 observe 后续判断与输出复用
    key = f"{stage}:{pool}:{outcome}"
    # 经 _histograms.get 取得 histogram，供 observe 后续步骤使用
    histogram = _histograms.get(key)
    # 依据 histogram 区分处理路径，保证 observe 只执行适用分支
    if histogram is None:
        # 为 observe 固定 histogram 的成员与顺序，后续处理以此集合为边界
        histogram = {"count": 0, "sum_seconds": 0.0, "max_seconds": 0.0, "buckets": [0] * (len(BUCKETS) + 1)}
        # 保存 _histograms[key] 的阶段状态，供 observe 后续判断与输出复用
        _histograms[key] = histogram
    # One event loop thread owns these synchronous updates, including SQLAlchemy greenlet callbacks.
    seconds = max(0.0, seconds)
    # 推进 histogram['count'] 的累计状态，让后续判定包含本轮处理结果
    histogram["count"] += 1
    # 推进 histogram['sum_seconds'] 的累计状态，让后续判定包含本轮处理结果
    histogram["sum_seconds"] += seconds
    # 经 max 取得 histogram['max_seconds']，供 observe 后续步骤使用
    histogram["max_seconds"] = max(histogram["max_seconds"], seconds)
    # 经 next 取得 index，供 observe 后续步骤使用
    index = next((i for i, bound in enumerate(BUCKETS) if seconds <= bound), len(BUCKETS))
    # 推进 histogram['buckets'][index] 的累计状态，让后续判定包含本轮处理结果
    histogram["buckets"][index] += 1
    # 经 current.get 取得 trace，供 observe 后续步骤使用
    trace = current.get()
    # 依据 trace、trace.closed 区分处理路径，保证 observe 只执行适用分支
    if trace is not None and not trace.closed:
        # 保存 trace.spans[key] 的阶段状态，供 observe 后续判断与输出复用
        trace.spans[key] = trace.spans.get(key, 0.0) + seconds


def count(name: str, amount: int = 1) -> None:
    """Increment a fixed counter; sse.active is a live gauge."""
    # No per-request identifiers, providers or SQL strings can become labels.
    if enabled() and name in COUNTERS:
        # 保存 _counters[name] 的阶段状态，供 count 后续判断与输出复用
        _counters[name] = _counters.get(name, 0) + amount


def mark(name: str) -> None:
    """Record the first occurrence as seconds since server arrival."""
    # A retry may produce repeated marks; retain the first occurrence consistently.
    if enabled() and name in MARKS:
        # 经 current.get 取得 trace，供 mark 后续步骤使用
        trace = current.get()
        # 依据 trace、trace.closed、name、trace.marks 区分处理路径，保证 mark 只执行适用分支
        if trace is not None and not trace.closed and name not in trace.marks:
            # 保存 trace.marks[name] 的阶段状态，供 mark 后续判断与输出复用
            trace.marks[name] = time.perf_counter() - trace.started


def bind_request(request_id: str) -> None:
    """Link the pre-auth trace to a durable request using only its SHA-256 digest."""
    # Early rejects keep request_hash=null rather than inventing an accounting request.
    if enabled() and (trace := current.get()) is not None and not trace.closed:
        # 经 hashlib.sha256(…).hexdigest 取得 trace.request_hash，供 bind_request 后续步骤使用
        trace.request_hash = hashlib.sha256(request_id.encode()).hexdigest()


def content_event(payload: dict[str, Any], protocol: str) -> None:
    """Inspect already-decoded SSE data; role, usage and terminal frames are not content."""
    # This adds no second JSON decode and retains none of the inspected text.
    if not enabled():
        # 在 content_event 此路径结束处理，避免落入后续不适用的操作
        return
    # Protocol termination, usage evidence and transport EOF are independent observations, never settlement signals.
    usage = isinstance(payload.get("usage"), dict)
    # 保存 finished 的阶段状态，供 content_event 后续判断与输出复用
    finished = False
    # 保存 content 的阶段状态，供 content_event 后续判断与输出复用
    content = False
    # 依据 protocol 区分处理路径，保证 content_event 只执行适用分支
    if protocol == "openai_chat":
        # 经 payload.get 取得 choices，供 content_event 后续步骤使用
        choices = payload.get("choices")
        # 依据 isinstance、choices、list 区分处理路径，保证 content_event 只执行适用分支
        if isinstance(choices, list):
            # 经 any 取得 finished，供 content_event 后续步骤使用
            finished = any(isinstance(choice, dict) and choice.get("finish_reason") is not None for choice in choices)
            # 经 any 取得 content，供 content_event 后续步骤使用
            content = any(
                isinstance(choice, dict)
                and isinstance(delta := choice.get("delta"), dict)
                and bool(delta.get("content") or delta.get("tool_calls") or delta.get("function_call"))
                for choice in choices
            )
    # 依据 protocol 区分处理路径，保证 content_event 只执行适用分支
    elif protocol == "anthropic_messages":
        # 经 payload.get 取得 message，供 content_event 后续步骤使用
        message = payload.get("message")
        # 保存 usage 的阶段状态，供 content_event 后续判断与输出复用
        usage = usage or (isinstance(message, dict) and isinstance(message.get("usage"), dict))
        # 保存 finished 的阶段状态，供 content_event 后续判断与输出复用
        finished = payload.get("type") == "message_stop"
        # 经 payload.get 取得 delta，供 content_event 后续步骤使用
        delta = payload.get("delta")
        # 保存 content 的阶段状态，供 content_event 后续判断与输出复用
        content = (
            payload.get("type") == "content_block_delta"
            and isinstance(delta, dict)
            and bool(delta.get("text") or delta.get("partial_json") or delta.get("thinking"))
        )
    # 依据 protocol 区分处理路径，保证 content_event 只执行适用分支
    elif protocol == "openai_responses":
        # 经 payload.get 取得 response，供 content_event 后续步骤使用
        response = payload.get("response")
        # 保存 usage 的阶段状态，供 content_event 后续判断与输出复用
        usage = usage or (isinstance(response, dict) and isinstance(response.get("usage"), dict))
        # Telemetry must not make malformed provider event names fatal to the relay.
        event_type = payload.get("type")
        # 保存 finished 的阶段状态，供 content_event 后续判断与输出复用
        finished = isinstance(event_type, str) and event_type in {
            "response.completed",
            "response.failed",
            "response.incomplete",
        }
        # 保存 content 的阶段状态，供 content_event 后续判断与输出复用
        content = (
            isinstance(event_type, str)
            and event_type
            in {
                "response.output_text.delta",
                "response.function_call_arguments.delta",
            }
            and bool(payload.get("delta"))
        )
    # 依据 usage 区分处理路径，保证 content_event 只执行适用分支
    if usage:
        # 调用 mark 完成 content_event 此阶段的边界操作
        mark("upstream.usage")
    # 依据 finished 区分处理路径，保证 content_event 只执行适用分支
    if finished:
        # 调用 mark 完成 content_event 此阶段的边界操作
        mark("upstream.finish")
    # 依据 content 区分处理路径，保证 content_event 只执行适用分支
    if content:
        # 调用 count 完成 content_event 此阶段的边界操作
        count("sse.content_events")
        # 调用 mark 完成 content_event 此阶段的边界操作
        mark("upstream.first_content")


def request_outcome(outcome: str) -> None:
    """Preserve the audit's terminal classification without retaining its error text."""
    # Unexpected codes do not create arbitrary labels or leak exception messages.
    if (
        enabled()
        and outcome in {"completed", "rejected", "failed", "disconnected", "indeterminate"}
        and (trace := current.get()) is not None
        and not trace.closed
    ):
        # 保存 trace.outcome 的阶段状态，供 request_outcome 后续判断与输出复用
        trace.outcome = outcome


@contextmanager
def phase(stage: str, *, pool: str = "none") -> Iterator[None]:
    """Time existing work without adding awaits or changing exception/cancellation behavior."""
    # Configuration is fixed for a process lifetime; callers never change it mid-request.
    if not enabled():
        # 向调用方逐项交付 空值
        yield
        # 在 phase 此路径结束处理，避免落入后续不适用的操作
        return
    # 为 phase 固定 (started, outcome) 的成员与顺序，后续处理以此集合为边界
    started, outcome = time.perf_counter(), "ok"
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 空值
        yield
    # 捕获此处列出的异常，按该分支的规则处理失败
    except BaseException as exc:
        # 保存 outcome 的阶段状态，供 phase 后续判断与输出复用
        outcome = "cancelled" if isinstance(exc, (asyncio.CancelledError, GeneratorExit)) else "error"
        # 终止 phase 此条失败路径，将异常交给调用方决定后续处理
        raise
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 observe 完成 phase 此阶段的边界操作
        observe(stage, time.perf_counter() - started, pool=pool, outcome=outcome)


def timed(stage: str) -> Callable[[Callable[P, Coroutine[Any, Any, R]]], Callable[P, Coroutine[Any, Any, R]]]:
    """Wrap an async operation while retaining its signature and exception identity."""

    def decorate(operation: Callable[P, Coroutine[Any, Any, R]]) -> Callable[P, Coroutine[Any, Any, R]]:
        """Bind a fixed stage to one existing async boundary."""

        # 定义异步函数 measured，封装此处处理步骤
        @wraps(operation)
        async def measured(*args: P.args, **kwargs: P.kwargs) -> R:
            # Disabled calls bypass context-manager allocation entirely.
            if not enabled():
                # 将 operation、args、kwargs 交还调用方，作为 measured 的处理结果
                return await operation(*args, **kwargs)
            # 把资源使用限定在 phase(stage) 内，退出时交还上下文管理器收尾
            with phase(stage):
                # 将 operation、args、kwargs 交还调用方，作为 measured 的处理结果
                return await operation(*args, **kwargs)

        # 将 measured 交还调用方，作为 decorate 的处理结果
        return measured

    # 将 decorate 交还调用方，作为 timed 的处理结果
    return decorate


@contextmanager
def request_scope(trace_id: str) -> Iterator[None]:
    """Finish bounded traces in memory; resource sampling owns all diagnostic log I/O."""
    # A failed unsampled request is still retained, up to the explicit per-worker queue bound.
    if not enabled():
        # 向调用方逐项交付 空值
        yield
        # 在 request_scope 此路径结束处理，避免落入后续不适用的操作
        return
    # 经 RequestTiming 取得 trace，供 request_scope 后续步骤使用
    trace = RequestTiming(hashlib.sha256(trace_id.encode()).hexdigest())
    # 经 current.set 取得 token，供 request_scope 后续步骤使用
    token = current.set(trace)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 phase('request') 内，退出时交还上下文管理器收尾
        with phase("request"):
            # 向调用方逐项交付 空值
            yield
    # 捕获此处列出的异常，按该分支的规则处理失败
    except BaseException as exc:
        # 保存 trace.outcome 的阶段状态，供 request_scope 后续判断与输出复用
        trace.outcome = "disconnected" if isinstance(exc, (asyncio.CancelledError, GeneratorExit)) else "failed"
        # 终止 request_scope 此条失败路径，将异常交给调用方决定后续处理
        raise
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Stable digest sampling needs neither shared PRNG state nor raw identifying labels.
        sampled = int(trace.trace_hash[:8], 16) / 2**32 < settings.PERFORMANCE_TRACE_SAMPLE_RATE
        # 依据 sampled、trace.outcome 区分处理路径，保证 request_scope 只执行适用分支
        if sampled or trace.outcome != "completed":
            # 依据 _traces.maxlen、len 区分处理路径，保证 request_scope 只执行适用分支
            if len(_traces) == _traces.maxlen:
                # 调用 count 完成 request_scope 此阶段的边界操作
                count("trace.dropped")
            # 通过 _traces.append 维护 request_scope 的阶段集合，使后续成员处理基于最新状态
            _traces.append(
                {
                    "trace_hash": trace.trace_hash,
                    "request_hash": trace.request_hash,
                    "outcome": trace.outcome,
                    "spans_seconds": dict(trace.spans),
                    "marks_seconds": dict(trace.marks),
                }
            )
        # 保存 trace.closed 的阶段状态，供 request_scope 后续判断与输出复用
        trace.closed = True
        # 调用 current.reset 完成 request_scope 此阶段的边界操作
        current.reset(token)


async def monitor_loop() -> None:
    """Measure this API/Poller event loop, independently of the load generator."""
    # No catch-up burst: each interval starts after the preceding sample completes.
    interval = settings.PERFORMANCE_LOOP_INTERVAL_SECONDS
    # 逐轮处理 此处限定的输入，使 monitor_loop 按声明的范围推进
    while True:
        # 为 started 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
        started = time.perf_counter()
        # 等待 asyncio.sleep 完成 monitor_loop 此阶段的边界操作
        await asyncio.sleep(interval)
        # 调用 observe 完成 monitor_loop 此阶段的边界操作
        observe("api.loop_lag", max(0.0, time.perf_counter() - started - interval))


def snapshot() -> dict[str, Any] | None:
    """Copy aggregate counters and drain at most 128 completed traces for private resource logs."""
    # CPU is core-seconds per wall second, not a percentage of an assumed host/cgroup budget.
    global _last_cpu
    # 根据 enabled 识别可提前完成的路径，避免继续执行后续步骤
    if not enabled():
        # 将 此分支约定的值 交还调用方，作为 snapshot 的处理结果
        return None
    # 为 snapshot 固定 (now, cpu) 的成员与顺序，后续处理以此集合为边界
    now, cpu = time.perf_counter(), time.process_time()
    # 保存 cores 的阶段状态，供 snapshot 后续判断与输出复用
    cores = None if _last_cpu is None else (cpu - _last_cpu[1]) / max(now - _last_cpu[0], 1e-9)
    # 为 snapshot 固定 _last_cpu 的成员与顺序，后续处理以此集合为边界
    _last_cpu = now, cpu
    # 经 list 取得 traces，供 snapshot 后续步骤使用
    traces = list(_traces)
    # 通过 _traces.clear 维护 snapshot 的阶段集合，使后续成员处理基于最新状态
    _traces.clear()
    # 将 cores、traces、key、dict、_counters 交还调用方，作为 snapshot 的处理结果
    return {
        "bucket_upper_seconds": [*BUCKETS, None],
        "bucket_mode": "non_cumulative",
        "process_cpu_cores": cores,
        "histograms": {key: {**value, "buckets": list(value["buckets"])} for key, value in _histograms.items()},
        "counters": dict(_counters),
        "traces": traces,
    }
