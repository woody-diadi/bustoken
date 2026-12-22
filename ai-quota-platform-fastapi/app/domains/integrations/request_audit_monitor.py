"""Database-independent delivery counters and rate-limited outage/recovery notices.

External monitoring must scrape each producer (or collect its service logs). Shared
status files are best effort; losing both storage paths cannot promise a durable gap
ledger. Counters never depend on the optional performance instrumentation switch.
"""

# 装配 asyncio 依赖，使 request_audit_monitor 使用标准接口完成其职责
import asyncio

# 装配 Counter 依赖，使 request_audit_monitor 使用标准接口完成其职责
from collections import Counter

# 装配 suppress 依赖，使 request_audit_monitor 使用标准接口完成其职责
from contextlib import suppress

# 装配 UTC, datetime 依赖，使 request_audit_monitor 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 json 依赖，使 request_audit_monitor 使用标准接口完成其职责
import json

# 装配 logging 依赖，使 request_audit_monitor 使用标准接口完成其职责
import logging

# 装配 os 依赖，使 request_audit_monitor 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 request_audit_monitor 使用标准接口完成其职责
from pathlib import Path

# 装配 threading 依赖，使 request_audit_monitor 使用标准接口完成其职责
import threading

# 装配 time 依赖，使 request_audit_monitor 使用标准接口完成其职责
import time

# 装配 Any 依赖，使 request_audit_monitor 使用标准接口完成其职责
from typing import Any

# 装配 uuid4 依赖，使 request_audit_monitor 使用标准接口完成其职责
from uuid import uuid4

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.request_logging，避免在本模块复制其规则
from app.core.request_logging import log_event


# 经 logging.getLogger 取得 logger，供 request_audit_monitor 后续步骤使用
logger = logging.getLogger(__name__)
# 保存 _instance 的阶段状态，供 request_audit_monitor 后续判断与输出复用
_instance = f"{os.getpid()}-{uuid4().hex[:12]}"
# 经 threading.Lock 取得 _lock，供 request_audit_monitor 后续步骤使用
_lock = threading.Lock()
# 经 threading.Lock 取得 _checkpoint_lock，供 request_audit_monitor 后续步骤使用
_checkpoint_lock = threading.Lock()
# 经 Counter 取得 _counts，供 request_audit_monitor 后续步骤使用
_counts: Counter = Counter()
# 保存 _state 的阶段状态，供 request_audit_monitor 后续判断与输出复用
_state = "unknown"
# 保存 _since 的阶段状态，供 request_audit_monitor 后续判断与输出复用
_since: str | None = None
# 保存 _last_notice 的阶段状态，供 request_audit_monitor 后续判断与输出复用
_last_notice = 0.0
# 为 request_audit_monitor 固定 _notice_times 的成员与顺序，后续处理以此集合为边界
_notice_times: dict[str, float] = {}
# 保存 _incident_since 的阶段状态，供 request_audit_monitor 后续判断与输出复用
_incident_since: str | None = None
# 保存 _incident_started 的阶段状态，供 request_audit_monitor 后续判断与输出复用
_incident_started = 0.0
# 保存 _last_recovery 的阶段状态，供 request_audit_monitor 后续判断与输出复用
_last_recovery: dict | None = None
# 保存 _pending_recovery 的阶段状态，供 request_audit_monitor 后续判断与输出复用
_pending_recovery = False
# 保存 _last_gap 的阶段状态，供 request_audit_monitor 后续判断与输出复用
_last_gap: dict | None = None
# 保存 _checkpoint_revision 的阶段状态，供 request_audit_monitor 后续判断与输出复用
_checkpoint_revision = 0
# 为 request_audit_monitor 固定 _checkpoint_tasks 的成员与顺序，后续处理以此集合为边界
_checkpoint_tasks: dict[asyncio.AbstractEventLoop, asyncio.Task] = {}


# 定义函数 count_duplicate，封装此处处理步骤
def count_duplicate() -> None:
    # 在 _lock 的协调范围内处理共享状态，避免未受控的并发交错
    with _lock:
        # 推进 _counts['duplicates'] 的累计状态，让后续判定包含本轮处理结果
        _counts["duplicates"] += 1


# 定义函数 count_consumed，接收 projected, recovered
def count_consumed(*, projected: int, recovered: int) -> None:
    # 在 _lock 的协调范围内处理共享状态，避免未受控的并发交错
    with _lock:
        # 推进 _counts['consumed'] 的累计状态，让后续判定包含本轮处理结果
        _counts["consumed"] += projected
        # 推进 _counts['spool_recovered'] 的累计状态，让后续判定包含本轮处理结果
        _counts["spool_recovered"] += recovered


def record_delivery(state: str, snapshot: dict, **errors: str) -> dict | None:
    """Bounded process counters survive database failures; log transitions and reminders."""
    # 明确修改模块级状态 _state, _since, _last_notice, _last_gap, _checkpoint_revision
    global _state, _since, _last_notice, _last_gap, _checkpoint_revision
    # 明确修改模块级状态 _incident_since, _incident_started, _last_recovery, _pending_recovery
    global _incident_since, _incident_started, _last_recovery, _pending_recovery
    # 为 now 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
    now = time.monotonic()
    # 在 _lock 的协调范围内处理共享状态，避免未受控的并发交错
    with _lock:
        # 推进 _counts[state] 的累计状态，让后续判定包含本轮处理结果
        _counts[state] += 1
        # 保存 changed 的阶段状态，供 record_delivery 后续判断与输出复用
        changed = state != _state
        # 保存 previous 的阶段状态，供 record_delivery 后续判断与输出复用
        previous = _state
        # 依据 changed 区分处理路径，保证 record_delivery 只执行适用分支
        if changed:
            # 经 datetime.now(…).isoformat 取得 _since，供 record_delivery 后续步骤使用
            _since = datetime.now(UTC).isoformat()
        # 依据 state、_incident_since 区分处理路径，保证 record_delivery 只执行适用分支
        if state != "database" and _incident_since is None:
            # 经 datetime.now(…).isoformat 取得 _incident_since，供 record_delivery 后续步骤使用
            _incident_since = datetime.now(UTC).isoformat()
            # 保存 _incident_started 的阶段状态，供 record_delivery 后续判断与输出复用
            _incident_started = now
        # 保存 recovered 的阶段状态，供 record_delivery 后续判断与输出复用
        recovered = state == "database" and _incident_since is not None
        # 依据 recovered 区分处理路径，保证 record_delivery 只执行适用分支
        if recovered:
            # 为 record_delivery 固定 _last_recovery 的成员与顺序，后续处理以此集合为边界
            _last_recovery = {
                "since": _incident_since,
                "recovered_at": datetime.now(UTC).isoformat(),
                "duration_seconds": max(0, now - _incident_started),
            }
            # 保存 _incident_since 的阶段状态，供 record_delivery 后续判断与输出复用
            _incident_since = None
            # 保存 _pending_recovery 的阶段状态，供 record_delivery 后续判断与输出复用
            _pending_recovery = True
        # 依据 state 区分处理路径，保证 record_delivery 只执行适用分支
        elif state != "database":
            # 保存 _pending_recovery 的阶段状态，供 record_delivery 后续判断与输出复用
            _pending_recovery = False
        # 保存 _state 的阶段状态，供 record_delivery 后续判断与输出复用
        _state = state
        # 依据 state 区分处理路径，保证 record_delivery 只执行适用分支
        if state == "unavailable":
            # 推进 _counts['gaps'] 的累计状态，让后续判定包含本轮处理结果
            _counts["gaps"] += 1
            # 为 record_delivery 固定 _last_gap 的成员与顺序，后续处理以此集合为边界
            _last_gap = {
                "event_id": snapshot.get("_delivery", {}).get("event_id") or f"{snapshot['id']}:{snapshot['sequence']}",
                "trace_id": snapshot.get("trace_id"),
                "request_id": snapshot.get("request_id"),
                "enterprise_id": snapshot.get("enterprise_id"),
                "occurred_at": snapshot.get("updated_at") or snapshot.get("created_at"),
            }
        # Limit each severity/recovery independently: flapping cannot flood logs,
        # while the first critical escalation is never hidden by a recent warning.
        notice_due = now - _notice_times.get(state, float("-inf")) >= settings.REQUEST_AUDIT_ALERT_INTERVAL_SECONDS
        # 保存 notify 的阶段状态，供 record_delivery 后续判断与输出复用
        notify = notice_due and (changed or state != "database" or _pending_recovery)
        # 依据 notify 区分处理路径，保证 record_delivery 只执行适用分支
        if notify:
            # 保存 _last_notice 的阶段状态，供 record_delivery 后续判断与输出复用
            _last_notice = now
            # 保存 _notice_times[state] 的阶段状态，供 record_delivery 后续判断与输出复用
            _notice_times[state] = now
            # 保存 name 的阶段状态，供 record_delivery 后续判断与输出复用
            name = (
                "audit.recording.unavailable"
                if state == "unavailable"
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else ("audit.spool.fallback" if state == "spool" else "audit.database.recovered")
            )
            # 保存 level 的阶段状态，供 record_delivery 后续判断与输出复用
            level = (
                logging.CRITICAL if state == "unavailable" else logging.WARNING if state == "spool" else logging.INFO
            )
            # 依据 state 区分处理路径，保证 record_delivery 只执行适用分支
            if state == "unavailable":
                # 保存 message 的阶段状态，供 record_delivery 后续判断与输出复用
                message = "Request audit persistence unavailable; "
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 保存 message 的阶段状态，供 record_delivery 后续判断与输出复用
                message = ""
            # 经 dict 取得 error_fields，供 record_delivery 后续步骤使用
            error_fields: dict[str, Any] = dict(errors)
            # 调用 log_event 完成 record_delivery 此阶段的边界操作
            log_event(
                name,
                level=level,
                instance_id=_instance,
                previous=previous,
                recording=state,
                since=_since,
                incident_since=_incident_since,
                duration_seconds=max(0, now - _incident_started) if _incident_since else None,
                recovery=_last_recovery if state == "database" and _pending_recovery else None,
                counters=dict(_counts),
                message=message.strip(),
                audit_id=snapshot["id"],
                sequence=snapshot["sequence"],
                durable=state != "unavailable",
                **error_fields,
            )
            # Keep searchable event/fields extras and only safe gap identifiers.
            if state == "unavailable":
                # 调用 log_event 完成 record_delivery 此阶段的边界操作
                log_event("audit.recording.gap", level=logging.CRITICAL, instance_id=_instance, last_gap=_last_gap)
            # 依据 state 区分处理路径，保证 record_delivery 只执行适用分支
            if state == "database":
                # 保存 _pending_recovery 的阶段状态，供 record_delivery 后续判断与输出复用
                _pending_recovery = False
        # 依据 changed、notify 区分处理路径，保证 record_delivery 只执行适用分支
        if changed or notify:
            # 推进 _checkpoint_revision 的累计状态，让后续判定包含本轮处理结果
            _checkpoint_revision += 1
            # 将 _snapshot_locked 交还调用方，作为 record_delivery 的处理结果
            return _snapshot_locked()
    # 将 此分支约定的值 交还调用方，作为 record_delivery 的处理结果
    return None


async def observe_delivery(state: str, snapshot: dict, **errors: str) -> None:
    """Record counters immediately; a stalled monitor disk never delays business."""
    # 经 record_delivery 取得 checkpoint，供 observe_delivery 后续步骤使用
    checkpoint = record_delivery(state, snapshot, **errors)
    # 根据 checkpoint 识别可提前完成的路径，避免继续执行后续步骤
    if checkpoint is None:
        # 在 observe_delivery 此路径结束处理，避免落入后续不适用的操作
        return
    # 经 asyncio.get_running_loop 取得 loop，供 observe_delivery 后续步骤使用
    loop = asyncio.get_running_loop()
    # 根据 loop、_checkpoint_tasks 识别可提前完成的路径，避免继续执行后续步骤
    if loop in _checkpoint_tasks:
        # The active worker will pick up the latest revision without another task.
        return
    # 保存 directory 的阶段状态，供 observe_delivery 后续判断与输出复用
    directory = Path(settings.REQUEST_AUDIT_SPOOL_DIRECTORY) / ".status"

    # 定义异步函数 flush_latest，封装此处处理步骤
    async def flush_latest() -> None:
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 逐轮处理 此处限定的输入，使 flush_latest 按声明的范围推进
            while True:
                # 在 _lock 的协调范围内处理共享状态，避免未受控的并发交错
                with _lock:
                    # 保存 revision 的阶段状态，供 flush_latest 后续判断与输出复用
                    revision = _checkpoint_revision
                    # 经 _snapshot_locked 取得 data，供 flush_latest 后续步骤使用
                    data = _snapshot_locked()
                # 等待 asyncio.to_thread 完成 flush_latest 此阶段的边界操作
                await asyncio.to_thread(_write_status, data, directory)
                # 在 _lock 的协调范围内处理共享状态，避免未受控的并发交错
                with _lock:
                    # 依据 revision、_checkpoint_revision 区分处理路径，保证 flush_latest 只执行适用分支
                    if revision == _checkpoint_revision:
                        # 结束当前循环，继续执行循环后的步骤
                        break
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 通过 _checkpoint_tasks.pop 维护 flush_latest 的阶段集合，使后续成员处理基于最新状态
            _checkpoint_tasks.pop(loop, None)

    # 经 asyncio.create_task 取得 task，供 observe_delivery 后续步骤使用
    task = asyncio.create_task(flush_latest(), name="audit-monitor-checkpoint")
    # 保存 _checkpoint_tasks[loop] 的阶段状态，供 observe_delivery 后续判断与输出复用
    _checkpoint_tasks[loop] = task
    # 调用 task.add_done_callback 完成 observe_delivery 此阶段的边界操作
    task.add_done_callback(lambda done: done.exception() if not done.cancelled() else None)


def _write_status(data: dict, directory: Path) -> None:
    """A single bounded monitor worker writes best-effort status, never audit receipts."""
    # 在 _checkpoint_lock 的协调范围内处理共享状态，避免未受控的并发交错
    with _checkpoint_lock:
        # 调用 _write_status_file 完成 _write_status 此阶段的边界操作
        _write_status_file(data, directory)


def _write_status_file(data: dict, directory: Path) -> None:
    """Best effort compact status; failure reporting cannot recursively require persistence."""
    # 保存 temporary 的阶段状态，供 _write_status_file 后续判断与输出复用
    temporary = directory / f"{_instance}.tmp"
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 调用 directory.mkdir 完成 _write_status_file 此阶段的边界操作
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        # 保存 target 的阶段状态，供 _write_status_file 后续判断与输出复用
        target = directory / f"{_instance}.json"
        # Retain prior outage evidence, but never grow restart checkpoints without bound.
        if not target.exists() and sum(1 for _ in directory.glob("*.json")) >= 1000:
            # 终止 _write_status_file 此条失败路径，将异常交给调用方决定后续处理
            raise OSError("audit_status_capacity_exhausted")
        # 经 os.open 取得 descriptor，供 _write_status_file 后续步骤使用
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        # 把资源使用限定在 os.fdopen(descriptor, 'w') 内，退出时交还上下文管理器收尾
        with os.fdopen(descriptor, "w") as output:
            # 通过 json.dump 交付 _write_status_file 的输出，使调用方或后续步骤取得结果
            json.dump(data, output)
            # 调用 output.flush 执行其约定操作
            output.flush()
            # 调用 os.fsync 完成 _write_status_file 此阶段的边界操作
            os.fsync(output.fileno())
        # 调用 os.replace 完成 _write_status_file 此阶段的边界操作
        os.replace(temporary, directory / f"{_instance}.json")
        # 经 os.open 取得 descriptor，供 _write_status_file 后续步骤使用
        descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 调用 os.fsync 完成 _write_status_file 此阶段的边界操作
            os.fsync(descriptor)
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 os.close 的资源收尾，避免 _write_status_file 结束后继续占用该资源
            os.close(descriptor)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except OSError:
        # 记录 _write_status_file 此路径的可观察结果，供问题定位与运行追踪使用
        logger.error("audit.monitor.status_unavailable instance=%s", _instance)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 把资源使用限定在 suppress(OSError) 内，退出时交还上下文管理器收尾
        with suppress(OSError):
            # 调用 temporary.unlink 完成 _write_status_file 此阶段的边界操作
            temporary.unlink(missing_ok=True)


# 定义函数 _snapshot_locked，封装此处处理步骤
def _snapshot_locked() -> dict:
    # 将 _instance、_state、_since、_incident_since、_last_recovery 交还调用方，作为 _snapshot_locked 的处理结果
    return {
        "instance_id": _instance,
        "recording": _state,
        "since": _since,
        "incident_since": _incident_since,
        "duration_seconds": max(0, time.monotonic() - _incident_started) if _incident_since else 0,
        "last_recovery": _last_recovery,
        "counts": dict(_counts),
        "last_gap": _last_gap,
        "scope": "process_lifetime",
        "observed_at": datetime.now(UTC).isoformat(),
    }


def audit_health_snapshot(*, include_spool: bool = True) -> dict:
    """Scrape without a database; counters describe this producer, not all deployments."""
    # 在 _lock 的协调范围内处理共享状态，避免未受控的并发交错
    with _lock:
        # 经 _snapshot_locked 取得 result，供 audit_health_snapshot 后续步骤使用
        result = _snapshot_locked()
    # 根据 include_spool 识别可提前完成的路径，避免继续执行后续步骤
    if not include_spool:
        # 将 result 交还调用方，作为 audit_health_snapshot 的处理结果
        return result
    # 经 Path 取得 directory，供 audit_health_snapshot 后续步骤使用
    directory = Path(settings.REQUEST_AUDIT_SPOOL_DIRECTORY)
    # 保存 count, size 的阶段状态，供 audit_health_snapshot 后续判断与输出复用
    count = size = 0
    # 保存 oldest 的阶段状态，供 audit_health_snapshot 后续判断与输出复用
    oldest = None
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 逐轮处理 directory.glob，使 audit_health_snapshot 按声明的范围推进
        for item in directory.glob("*.json"):
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 经 item.stat 取得 stat，供 audit_health_snapshot 后续步骤使用
                stat = item.stat()
            # 捕获此处列出的异常，按该分支的规则处理失败
            except FileNotFoundError:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 推进 count 的累计状态，让后续判定包含本轮处理结果
            count += 1
            # 推进 size 的累计状态，让后续判定包含本轮处理结果
            size += stat.st_size
            # 保存 oldest 的阶段状态，供 audit_health_snapshot 后续判断与输出复用
            oldest = stat.st_mtime if oldest is None else min(oldest, stat.st_mtime)
        # 为 audit_health_snapshot 固定 result['spool'] 的成员与顺序，后续处理以此集合为边界
        result["spool"] = {
            "files": count,
            "bytes": size,
            "oldest_age_seconds": max(0, time.time() - oldest) if oldest else 0,
        }
    # 捕获此处列出的异常，按该分支的规则处理失败
    except OSError:
        # 为 audit_health_snapshot 固定 result['spool'] 的成员与顺序，后续处理以此集合为边界
        result["spool"] = {"state": "unavailable"}
    # 将 result 交还调用方，作为 audit_health_snapshot 的处理结果
    return result


def shared_recording_status() -> dict:
    """Administrative status includes retained producer gaps; stale timestamps stay explicit."""
    # 经 audit_health_snapshot 取得 result，供 shared_recording_status 后续步骤使用
    result = audit_health_snapshot()
    # 为 shared_recording_status 固定 instances 的成员与顺序，后续处理以此集合为边界
    instances: list[dict[str, Any]] = []
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 逐轮处理 BinOp.glob、Path、settings.REQUEST_AUDIT_SPOOL_DIRECTORY，使 shared_recording_status 按声明的范围推进
        for path in (Path(settings.REQUEST_AUDIT_SPOOL_DIRECTORY) / ".status").glob("*.json"):
            # 依据 len、instances 区分处理路径，保证 shared_recording_status 只执行适用分支
            if len(instances) >= 1000:
                # 结束当前循环，继续执行循环后的步骤
                break
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 依据 path.stat(…).st_size、path.stat 区分处理路径，保证 shared_recording_status 只执行适用分支
                if path.stat().st_size <= 16384:
                    # 通过 instances.append 维护 shared_recording_status 的阶段集合，使后续成员处理基于最新状态
                    instances.append(json.loads(path.read_text()))
            # 捕获此处列出的异常，按该分支的规则处理失败
            except (OSError, ValueError):
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
    # 捕获此处列出的异常，按该分支的规则处理失败
    except OSError:
        # 此分支无需额外操作，保留合法的空语句体
        pass
    # 保存 result['instances'] 的阶段状态，供 shared_recording_status 后续判断与输出复用
    result["instances"] = instances
    # 保存 result['status_limit'] 的阶段状态，供 shared_recording_status 后续判断与输出复用
    result["status_limit"] = 1000
    # 保存 result['durable_gap_ledger_guaranteed'] 的阶段状态，供 shared_recording_status 后续判断与输出复用
    result["durable_gap_ledger_guaranteed"] = False
    # 将 result 交还调用方，作为 shared_recording_status 的处理结果
    return result
