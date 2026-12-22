"""Request-local safe metadata with durable, idempotent asynchronous delivery."""

# 模块说明：实现 request_audit 的职责、边界和可观察行为。

# 装配 asyncio 依赖，使 request_audit 使用标准接口完成其职责
import asyncio

# 装配 AsyncIterator 依赖，使 request_audit 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 asynccontextmanager 依赖，使 request_audit 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 装配 ContextVar 依赖，使 request_audit 使用标准接口完成其职责
from contextvars import ContextVar

# 装配 deepcopy 依赖，使 request_audit 使用标准接口完成其职责
from copy import deepcopy

# 装配 dataclass, field 依赖，使 request_audit 使用标准接口完成其职责
from dataclasses import dataclass, field

# 装配 heapq 依赖，使 request_audit 使用标准接口完成其职责
import heapq

# 装配 groupby 依赖，使 request_audit 使用标准接口完成其职责
from itertools import groupby

# 装配 json 依赖，使 request_audit 使用标准接口完成其职责
import json

# 装配 logging 依赖，使 request_audit 使用标准接口完成其职责
import logging

# 装配 os 依赖，使 request_audit 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 request_audit 使用标准接口完成其职责
from pathlib import Path

# 装配 re 依赖，使 request_audit 使用标准接口完成其职责
import re

# 装配 Any, cast 依赖，使 request_audit 使用标准接口完成其职责
from typing import Any, cast

# 装配 uuid4 依赖，使 request_audit 使用标准接口完成其职责
from uuid import uuid4

# Core INSERT retains column defaults without allocating an ORM object that no caller observes.
from sqlalchemy import Table, insert, select, tuple_, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import CursorResult

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import IntegrityError

# 复用共享边界 app.background.item_logging，避免在本模块复制其规则
from app.background.item_logging import item_scope

# 复用共享边界 app.background.results，避免在本模块复制其规则
from app.background.results import record_pass_counts

# Optional timing retains only fixed labels and identifier digests.
from app.core import performance

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 在线审计写入使用预留池；后台投影读取继续使用当前进程主池。
from app.core.database import async_session, request_audit_session

# 复用共享边界 app.core.event_context，避免在本模块复制其规则
from app.core.event_context import event_context, event_envelope

# Delivery failures remain observable when optional performance counters are disabled.
from app.core.request_logging import bind_request, log_event, record_response, safe_code

# 复用共享边界 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit_monitor as monitor

# 复用共享边界 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEntry, RequestAuditEvent

# Mutable projections use conditional writes; immutable event delivery retains its strict conflict checks.
from app.domains.integrations.request_audit_projection import project_snapshots

# 复用共享边界 app.domains.integrations.request_audit_writer，避免在本模块复制其规则
from app.domains.integrations.request_audit_writer import AuditWriter

# 同一可变请求上下文同时跨越映射执行和实际 ASGI 发送任务。
from app.domains.integrations.response_capture import ResponseCapture

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import utc_naive_now


# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger(__name__)
# 调用 ContextVar 获取 current，供后续业务分支继续处理。
current: ContextVar["AuditContext | None"] = ContextVar("request_audit", default=None)
# Bind each immutable delivery separately while reusing the insert shape and normal UTC/JSON column handling.
_INSERT_AUDIT_EVENT = insert(cast(Table, RequestAuditEvent.__table__))
# Lifespan and request tasks are siblings; a ContextVar cannot register an API-wide writer.
_writers: dict[asyncio.AbstractEventLoop, AuditWriter] = {}
# Only deterministic content-evidence failures are isolated. Database errors,
# cancellation and unexpected programming failures must still abort the pass.
_CONTENT_EVIDENCE_ERRORS = frozenset(
    {
        "content_chain_head_invalid",
        "content_chain_tail_invalid",
        "content_event_identity_conflict",
        "content_event_source_identity_conflict",
    }
)
# 仅在模型加载后生成不可变字段名集合；共享白名单不保存任何请求数据。
_ALLOWED_METADATA_FIELDS = frozenset(column.name for column in RequestAuditEntry.__table__.columns) - {
    "id",
    "sequence",
    "created_at",
}


# 业务意图：Mutable context survives ASGI task boundaries without trusting client IDs.
@dataclass
class AuditContext:
    """Mutable context survives ASGI task boundaries without trusting client IDs."""

    # 准备 snapshot，作为当前流程的中间状态或输出数据。
    snapshot: dict[str, Any]
    # 调用 field 获取 lock，供后续业务分支继续处理。
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    # 准备 recording_failed，作为当前流程的中间状态或输出数据。
    recording_failed: bool = False
    # Report a fallback transition once per request instead of once per audit stage.
    using_spool: bool = False
    # Preserve an explicit error-envelope reason independently of the gateway's accounting outcome.
    gap_count: int = 0
    # 保存 first_gap_sequence 的阶段状态，供 request_audit 后续判断与输出复用
    first_gap_sequence: int | None = None
    # 保存 last_gap_sequence 的阶段状态，供 request_audit 后续判断与输出复用
    last_gap_sequence: int | None = None
    # 保存 error_reason 的阶段状态，供 request_audit 后续判断与输出复用
    error_reason: str | None = None
    # 仅错误响应在终态加入持久事件；正常正文始终不进入请求审计或磁盘兜底。
    upstream_capture: ResponseCapture = field(default_factory=ResponseCapture)
    # 经 field 取得 client_capture，供 request_audit 后续步骤使用
    client_capture: ResponseCapture = field(default_factory=ResponseCapture)
    # 经 field 取得 mapped_rule_ids，供 request_audit 后续步骤使用
    mapped_rule_ids: list[int] = field(default_factory=list)
    # 保存 response_provider_id 的阶段状态，供 request_audit 后续判断与输出复用
    response_provider_id: int | None = None
    # 保存 error_response 的阶段状态，供 request_audit 后续判断与输出复用
    error_response: bool = False
    # Internal evidence-commit marker, never accepted through emit's metadata
    # allowlist. HTTP completion and financial completion remain separate facts.
    settlement_handoff: tuple[str, int] | None = None


def mark_settlement_handoff(*, request_id: str, attempt_no: int) -> None:
    """Record only a committed terminal-evidence handoff for this HTTP request."""
    # 经 current.get 取得 context，供 mark_settlement_handoff 后续步骤使用
    context = current.get()
    # 依据 context、request_id、context.snapshot.get 区分处理路径，保证 mark_settlement_handoff 只执行适用分支
    if context is not None and context.snapshot.get("request_id") == request_id:
        # 为 mark_settlement_handoff 固定 context.settlement_handoff 的成员与顺序，后续处理以此集合为边界
        context.settlement_handoff = (request_id, attempt_no)


def observe_upstream_response(
    body: bytes,
    *,
    content_type: str = "application/json",
    provider_id: int | None = None,
    mapped_rule_ids: list[int] | None = None,
    status_code: int = 200,
) -> None:
    """Capture only a known error response after trace decoration and before message mapping."""
    # 这里只在内存追加；中间件终态事件沿用既有数据库/持久卷兜底交付机制。
    # HTTP 200 can carry an explicit error envelope, independently of accounting state.
    if not content_type.startswith("text/event-stream"):
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 恢复 payload 的结构化输入，后续逻辑只处理解析后的数据形状
            payload = json.loads(body)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except (ValueError, UnicodeDecodeError, RecursionError):
            # 保存 payload 的阶段状态，供 observe_upstream_response 后续判断与输出复用
            payload = None
        # 保存 detail 的阶段状态，供 observe_upstream_response 后续判断与输出复用
        detail = payload.get("error") if isinstance(payload, dict) else None
        # 经 safe_code 取得 reason，供 observe_upstream_response 后续步骤使用
        reason = safe_code(detail.get("code") if isinstance(detail, dict) else None, "upstream_response_error")
        # 调用 record_response 完成 observe_upstream_response 此阶段的边界操作
        record_response(status_code, reason, outcome="failed")
    # 经 current.get 取得 context，供 observe_upstream_response 后续步骤使用
    context = current.get()
    # 根据 context 识别可提前完成的路径，避免继续执行后续步骤
    if context is None:
        # 在 observe_upstream_response 此路径结束处理，避免落入后续不适用的操作
        return
    # 依据 content_type.startswith 区分处理路径，保证 observe_upstream_response 只执行适用分支
    if not content_type.startswith("text/event-stream"):
        # 保存 context.error_reason 的阶段状态，供 observe_upstream_response 后续判断与输出复用
        context.error_reason = reason
    # 保存 context.error_response 的阶段状态，供 observe_upstream_response 后续判断与输出复用
    context.error_response = True
    # 通过 context.upstream_capture.append 维护 observe_upstream_response 的阶段集合，使后续成员处理基于最新状态
    context.upstream_capture.append(body, content_type=content_type)
    # 依据 provider_id 区分处理路径，保证 observe_upstream_response 只执行适用分支
    if provider_id is not None:
        # 保存 context.response_provider_id 的阶段状态，供 observe_upstream_response 后续判断与输出复用
        context.response_provider_id = provider_id
    # 逐轮处理 mapped_rule_ids，使 observe_upstream_response 按声明的范围推进
    for rule_id in mapped_rule_ids or ():
        # 依据 rule_id、context.mapped_rule_ids 区分处理路径，保证 observe_upstream_response 只执行适用分支
        if rule_id not in context.mapped_rule_ids:
            # 通过 context.mapped_rule_ids.append 维护 observe_upstream_response 的阶段集合，使后续成员处理基于最新状态
            context.mapped_rule_ids.append(rule_id)


# 业务意图：Commit an arrival event, accepting only identical redelivery of its stable ID.
# Time the existing boundary without changing its transaction or exception semantics.
@performance.timed("audit.persist")
async def persist(snapshot: dict) -> None:
    """Commit an arrival event, accepting only identical redelivery of its stable ID."""
    # 用 settings.REQUEST_AUDIT_EVENT_MAX_BYTES、len、json.dumps(…).encode、… 守住此处前置约束，不满足合法路径时立即拒绝继续
    if (
        len(json.dumps(snapshot, ensure_ascii=False, allow_nan=False).encode("utf-8"))
        > settings.REQUEST_AUDIT_EVENT_MAX_BYTES
    ):
        # 终止 persist 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("audit_event_too_large")
    # Pollers and callers outside API lifespan retain the original independent transaction.
    writer = _writers.get(asyncio.get_running_loop())
    # 保存 receipt 的阶段状态，供 persist 后续判断与输出复用
    receipt = writer.submit(snapshot) if writer is not None else None
    # 依据 receipt 区分处理路径，保证 persist 只执行适用分支
    if receipt is not None:
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 asyncio.shield 完成 persist 此阶段的边界操作
            await asyncio.shield(receipt)
            # 在 persist 此路径结束处理，避免落入后续不适用的操作
            return
        # 捕获此处列出的异常，按该分支的规则处理失败
        except asyncio.CancelledError:
            # emit's existing timeout spools this ID; never cancel another caller's shared commit.
            if not receipt.cancel() and not receipt.cancelled():
                # A transaction may have failed on the same loop turn as the caller's deadline.
                receipt.exception()
            # 终止 persist 此条失败路径，将异常交给调用方决定后续处理
            raise
        # 捕获此处列出的异常，按该分支的规则处理失败
        except IntegrityError:
            # The whole batch rolled back. Verify duplicates separately so a conflict cannot poison peers.
            performance.count("audit.batch_conflicts")
    # 等待 _persist_single 完成 persist 此阶段的边界操作
    await _persist_single(snapshot)


async def _persist_single(snapshot: dict) -> None:
    """Keep strict identical-redelivery checks on the direct and batch-conflict paths."""
    # 保留原独立事务；API 准入持有主池连接时不再向同一池申请第二条连接。
    async with request_audit_session() as db:
        # The owned session has no other pending objects; insert and commit remain one independent transaction.
        try:
            # Keep INSERT errors inside the original identical-redelivery handler; never use IGNORE or an upsert.
            await db.execute(
                _INSERT_AUDIT_EVENT,
                {
                    "entry_id": snapshot["id"],
                    "sequence": snapshot["sequence"],
                    "enterprise_id": snapshot.get("enterprise_id"),
                    "snapshot": snapshot,
                },
            )
            # Acknowledgement still waits for the same durable database commit before emit can return.
            await db.commit()
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except IntegrityError:
            # 调用 rollback 完成当前阶段的外部交互或状态处理。
            await db.rollback()
            # 调用 get 获取 existing，供后续业务分支继续处理。
            existing = await db.get(RequestAuditEvent, (snapshot["id"], snapshot["sequence"]))
            # 根据 existing is None or existing.snapshot != snapshot 选择对应业务分支。
            if existing is None or existing.snapshot != snapshot:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise
            # 调用 monitor.count_duplicate 完成 _persist_single 此阶段的边界操作
            monitor.count_duplicate()


async def _persist_batch(snapshots: list[dict[str, Any]]) -> None:
    """Commit immutable events together, acknowledging none on partial execution or rollback."""
    # All producers lock full primary keys in the same order; no IGNORE/upsert masks a conflicting event.
    records = [
        {
            "entry_id": item["id"],
            "sequence": item["sequence"],
            "enterprise_id": item.get("enterprise_id"),
            "snapshot": item,
        }
        for item in sorted(snapshots, key=lambda item: (item["id"], item["sequence"]))
    ]
    # Bound work even after every waiting emit has timed out and switched to durable spool.
    async with asyncio.timeout(settings.REQUEST_AUDIT_DB_TIMEOUT_SECONDS), request_audit_session() as db:
        # 等待 db.execute 完成 _persist_batch 此阶段的边界操作
        await db.execute(_INSERT_AUDIT_EVENT, records)
        # 提交事务，使本次数据库变更生效
        await db.commit()
    # 调用 performance.count 完成 _persist_batch 此阶段的边界操作
    performance.count("audit.commit_batches")
    # 调用 performance.count 完成 _persist_batch 此阶段的边界操作
    performance.count("audit.committed_events", len(records))


@asynccontextmanager
async def audit_delivery() -> AsyncIterator[None]:
    """Own one writer per API loop and finish its work before database pool shutdown."""
    # 经 asyncio.get_running_loop 取得 loop，供 audit_delivery 后续步骤使用
    loop = asyncio.get_running_loop()
    # A nested lifespan shares ownership rather than replacing a writer with outstanding receipts.
    if loop in _writers:
        # 向调用方逐项交付 空值
        yield
        # 在 audit_delivery 此路径结束处理，避免落入后续不适用的操作
        return
    # 经 AuditWriter 取得 writer，供 audit_delivery 后续步骤使用
    writer = AuditWriter(_persist_batch)
    # 保存 _writers[loop] 的阶段状态，供 audit_delivery 后续判断与输出复用
    _writers[loop] = writer
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 空值
        yield
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 完成 writer.close 的资源收尾，避免 audit_delivery 结束后继续占用该资源
            await writer.close()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 通过 _writers.pop 维护 audit_delivery 的阶段集合，使后续成员处理基于最新状态
            _writers.pop(loop, None)


# 定义函数 _fsync_directory，接收 directory
def _fsync_directory(directory: Path) -> None:
    # 经 os.open 取得 descriptor，供 _fsync_directory 后续步骤使用
    descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 调用 os.fsync 完成 _fsync_directory 此阶段的边界操作
        os.fsync(descriptor)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 os.close 的资源收尾，避免 _fsync_directory 结束后继续占用该资源
        os.close(descriptor)


def spool(snapshot: dict) -> None:
    """Acknowledge only after file AND directory fsync; never overwrite a stable identity."""

    # 装配 fcntl 依赖，使 spool 使用标准接口完成其职责
    import fcntl

    # 为 spool 固定 (identifier, sequence) 的成员与顺序，后续处理以此集合为边界
    identifier, sequence = snapshot["id"], snapshot["sequence"]
    # 用 int、sequence、re.fullmatch、identifier、type 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", identifier) or type(sequence) is not int or sequence < 0:
        # 终止 spool 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("invalid_audit_identity")
    # 经 json.dumps(…).encode 取得 encoded，供 spool 后续步骤使用
    encoded = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, allow_nan=False).encode("utf-8")
    # 用 settings.REQUEST_AUDIT_EVENT_MAX_BYTES、len、encoded 守住此处前置约束，不满足合法路径时立即拒绝继续
    if len(encoded) > settings.REQUEST_AUDIT_EVENT_MAX_BYTES:
        # 终止 spool 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("audit_event_too_large")
    # 经 Path(…).resolve 取得 directory，供 spool 后续步骤使用
    directory = Path(settings.REQUEST_AUDIT_SPOOL_DIRECTORY).resolve()
    # 调用 directory.mkdir 完成 spool 此阶段的边界操作
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    # 调用 _fsync_directory 完成 spool 此阶段的边界操作
    _fsync_directory(directory.parent)
    # 保存 target 的阶段状态，供 spool 后续判断与输出复用
    target = directory / f"{identifier}-{sequence:08d}.json"
    # 保存 temporary 的阶段状态，供 spool 后续判断与输出复用
    temporary = directory / f"{uuid4().hex}.tmp"
    # Producers serialize the capacity reservation and publication across processes.
    with (directory / ".delivery.lock").open("a") as lock:
        # 调用 fcntl.flock 完成 spool 此阶段的边界操作
        fcntl.flock(lock, fcntl.LOCK_EX)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 保存 existing 的本次读取快照，后续校验以同一份输入为准
            existing = target.read_bytes()
        # 捕获此处列出的异常，按该分支的规则处理失败
        except FileNotFoundError:
            # A consumer may acknowledge/delete between the producer probe and read.
            existing = None
        # 依据 existing 区分处理路径，保证 spool 只执行适用分支
        if existing is not None:
            # 用 snapshot、json.loads、existing 守住此处前置约束，不满足合法路径时立即拒绝继续
            if json.loads(existing) != snapshot:
                # 终止 spool 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("audit_event_identity_conflict")
            # 调用 _fsync_directory 完成 spool 此阶段的边界操作
            _fsync_directory(directory)
            # 在 spool 此路径结束处理，避免落入后续不适用的操作
            return
        # 保存 count, size 的阶段状态，供 spool 后续判断与输出复用
        count = size = 0
        # 逐轮处理 directory.iterdir，使 spool 按声明的范围推进
        for item in directory.iterdir():
            # 依据 item.suffix 区分处理路径，保证 spool 只执行适用分支
            if item.suffix not in {".json", ".tmp"}:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 推进 size 的累计状态，让后续判定包含本轮处理结果
                size += item.stat().st_size
                # 推进 count 的累计状态，让后续判定包含本轮处理结果
                count += 1
            # 捕获此处列出的异常，按该分支的规则处理失败
            except FileNotFoundError:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
        # 用 count、settings.REQUEST_AUDIT_SPOOL_MAX_FILES、settings.REQUEST_AU… 守住此处前置约束，不满足合法路径时立即拒绝继续
        if (
            count >= settings.REQUEST_AUDIT_SPOOL_MAX_FILES
            or size + len(encoded) > settings.REQUEST_AUDIT_SPOOL_MAX_BYTES
        ):
            # 终止 spool 此条失败路径，将异常交给调用方决定后续处理
            raise OSError("audit_spool_capacity_exhausted")
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 经 os.open 取得 descriptor，供 spool 后续步骤使用
            descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            # 把资源使用限定在 os.fdopen(descriptor, 'wb') 内，退出时交还上下文管理器收尾
            with os.fdopen(descriptor, "wb") as output:
                # 通过 output.write 交付 spool 的输出，使调用方或后续步骤取得结果
                output.write(encoded)
                # 调用 output.flush 执行其约定操作
                output.flush()
                # 调用 os.fsync 完成 spool 此阶段的边界操作
                os.fsync(output.fileno())
            # 调用 os.replace 完成 spool 此阶段的边界操作
            os.replace(temporary, target)
            # 调用 _fsync_directory 完成 spool 此阶段的边界操作
            _fsync_directory(directory)
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 调用 temporary.unlink 完成 spool 此阶段的边界操作
            temporary.unlink(missing_ok=True)


def envelope(snapshot: dict, event_type: str = "request.stage") -> dict:
    """Stable source identity is independent of trace and survives uncertain commits/replay."""
    # 经 deepcopy 取得 result，供 envelope 后续步骤使用
    result = deepcopy(snapshot)
    # 通过 result.setdefault 维护 envelope 的阶段集合，使后续成员处理基于最新状态
    result.setdefault(
        "_delivery",
        event_envelope(
            event_id=f"{snapshot['id']}:{snapshot['sequence']}",
            event_type=event_type,
            trace_id=snapshot.get("trace_id") or "",
            request_id=snapshot.get("request_id"),
            enterprise_id=snapshot.get("enterprise_id"),
            payload={},
            occurred_at=snapshot.get("updated_at") or snapshot.get("created_at"),
        ),
    )
    # 将 result 交还调用方，作为 envelope 的处理结果
    return result


# Retain permits until the actual filesystem operation finishes, even when a
# request times out. Cancellation of asyncio.to_thread cannot stop kernel I/O.
_spool_tasks: dict[asyncio.AbstractEventLoop, set[asyncio.Task]] = {}


# 定义异步函数 _deliver_spool，接收 snapshot
async def _deliver_spool(snapshot: dict) -> None:
    # 经 asyncio.get_running_loop 取得 loop，供 _deliver_spool 后续步骤使用
    loop = asyncio.get_running_loop()
    # 经 _spool_tasks.setdefault 取得 active，供 _deliver_spool 后续步骤使用
    active = _spool_tasks.setdefault(loop, set())
    # 用 len、active 守住此处前置约束，不满足合法路径时立即拒绝继续
    if len(active) >= 64:
        # 终止 _deliver_spool 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("audit_spool_workers_saturated")
    # 经 asyncio.create_task 取得 task，供 _deliver_spool 后续步骤使用
    task = asyncio.create_task(asyncio.to_thread(spool, snapshot), name="audit-durable-spool")
    # 通过 active.add 维护 _deliver_spool 的阶段集合，使后续成员处理基于最新状态
    active.add(task)

    # 定义函数 completed，接收 done
    def completed(done: asyncio.Task) -> None:
        # 通过 active.discard 维护 completed 的阶段集合，使后续成员处理基于最新状态
        active.discard(done)
        # 依据 active 区分处理路径，保证 completed 只执行适用分支
        if not active:
            # 通过 _spool_tasks.pop 维护 completed 的阶段集合，使后续成员处理基于最新状态
            _spool_tasks.pop(loop, None)
        # 依据 done.cancelled 区分处理路径，保证 completed 只执行适用分支
        if not done.cancelled():
            # 记录 completed 此路径的可观察结果，供问题定位与运行追踪使用
            done.exception()

    # 调用 task.add_done_callback 完成 _deliver_spool 此阶段的边界操作
    task.add_done_callback(completed)
    # 把资源使用限定在 asyncio.timeout(settings.REQUEST_AUDIT_DB_TIMEOUT… 内，退出时交还上下文管理器收尾
    async with asyncio.timeout(settings.REQUEST_AUDIT_DB_TIMEOUT_SECONDS):
        # 等待 asyncio.shield 完成 _deliver_spool 此阶段的边界操作
        await asyncio.shield(task)


async def deliver(snapshot: dict) -> str:
    """Return database/spool/unavailable; audit failure cannot change business disposition."""
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 asyncio.timeout(settings.REQUEST_AUDIT_DB_TIMEOUT… 内，退出时交还上下文管理器收尾
        async with asyncio.timeout(settings.REQUEST_AUDIT_DB_TIMEOUT_SECONDS):
            # 等待 persist 完成 deliver 此阶段的边界操作
            await persist(snapshot)
        # 等待 monitor.observe_delivery 完成 deliver 此阶段的边界操作
        await monitor.observe_delivery("database", snapshot)
        # 将 此分支约定的值 交还调用方，作为 deliver 的处理结果
        return "database"
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception as database_error:
        # 调用 performance.count 完成 deliver 此阶段的边界操作
        performance.count("audit.fallback")
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 把资源使用限定在 performance.phase('audit.spool') 内，退出时交还上下文管理器收尾
            with performance.phase("audit.spool"):
                # 等待 _deliver_spool 完成 deliver 此阶段的边界操作
                await _deliver_spool(snapshot)
            # 等待 monitor.observe_delivery 完成 deliver 此阶段的边界操作
            await monitor.observe_delivery("spool", snapshot, database_error=type(database_error).__name__)
            # 将 此分支约定的值 交还调用方，作为 deliver 的处理结果
            return "spool"
        # 捕获此处列出的异常，按该分支的规则处理失败
        except Exception as spool_error:
            # 调用 performance.count 完成 deliver 此阶段的边界操作
            performance.count("audit.failed")
            # 等待 monitor.observe_delivery 完成 deliver 此阶段的边界操作
            await monitor.observe_delivery(
                "unavailable",
                snapshot,
                database_error=type(database_error).__name__,
                spool_error=type(spool_error).__name__,
            )
            # 将 此分支约定的值 交还调用方，作为 deliver 的处理结果
            return "unavailable"


# 业务意图：Record only allowlisted metadata; audit outages never change customer disposition.
async def emit(**changes: Any) -> None:
    """Record only allowlisted metadata; audit outages never change customer disposition."""
    # 调用 get 获取 context，供后续业务分支继续处理。
    context = current.get()
    # Bind only an internally supplied identifier, never payload or Key material.
    if isinstance(changes.get("request_id"), str):
        # 调用 performance.bind_request 完成 emit 此阶段的边界操作
        performance.bind_request(changes["request_id"])
    # 依据 isinstance、str、changes.get 区分处理路径，保证 emit 只执行适用分支
    if isinstance(changes.get("status"), str):
        # 调用 performance.request_outcome 完成 emit 此阶段的边界操作
        performance.request_outcome(changes["status"])
    # Verified identity/stage fields link audit events to file logs without copying response bodies.
    bind_request(**changes)
    # 根据 context is None 选择对应业务分支。
    if context is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return
    # 每次事件仍校验全部更新字段，只复用模型白名单以免重复遍历表列和分配集合。
    if changes.keys() - _ALLOWED_METADATA_FIELDS:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("unsupported request audit metadata")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with context.lock:
        # 调用 update 完成当前阶段的外部交互或状态处理。
        if changes.get("stage") == "upstream":
            # A new attempt must establish its own durable completion evidence.
            context.settlement_handoff = None
        # 通过 context.snapshot.update 维护 emit 的阶段集合，使后续成员处理基于最新状态
        context.snapshot.update(changes)
        # 准备 context.snapshot['sequence']，作为当前流程的中间状态或输出数据。
        context.snapshot["sequence"] += 1
        # 调用 isoformat 获取 context.snapshot['updated_at']，供后续业务分支继续处理。
        context.snapshot["updated_at"] = utc_naive_now().isoformat()
        # 经 envelope 取得 snapshot，供 emit 后续步骤使用
        snapshot = envelope(context.snapshot)
        # 依据 context.settlement_handoff 区分处理路径，保证 emit 只执行适用分支
        if context.settlement_handoff is not None:
            # 保存 (request_id, attempt_no) 的阶段状态，供 emit 后续判断与输出复用
            request_id, attempt_no = context.settlement_handoff
            # 为 emit 固定 snapshot['_delivery']['settlement_handoff'] 的成员与顺序，后续处理以此集合为边界
            snapshot["_delivery"]["settlement_handoff"] = {
                "request_id": request_id,
                "attempt_no": attempt_no,
                "state": "committed",
            }
        # 为 emit 固定 snapshot['_delivery']['recording'] 的成员与顺序，后续处理以此集合为边界
        snapshot["_delivery"]["recording"] = {
            "gap_count": context.gap_count,
            "first_gap_sequence": context.first_gap_sequence,
            "last_gap_sequence": context.last_gap_sequence,
            "complete": not context.recording_failed,
        }
        # 异步调用完成后保留 delivery，供 emit 后续步骤使用
        delivery = await deliver(snapshot)
        # 保存 context.using_spool 的阶段状态，供 emit 后续判断与输出复用
        context.using_spool = delivery == "spool"
        # 依据 delivery 区分处理路径，保证 emit 只执行适用分支
        if delivery == "unavailable":
            # 保存 context.recording_failed 的阶段状态，供 emit 后续判断与输出复用
            context.recording_failed = True
            # 推进 context.gap_count 的累计状态，让后续判定包含本轮处理结果
            context.gap_count += 1
            # 保存 context.first_gap_sequence 的阶段状态，供 emit 后续判断与输出复用
            context.first_gap_sequence = context.first_gap_sequence or snapshot["sequence"]
            # 保存 context.last_gap_sequence 的阶段状态，供 emit 后续判断与输出复用
            context.last_gap_sequence = snapshot["sequence"]


# 业务意图：Recover filesystem deliveries then project DB events atomically, without reordering state.
async def run_request_audit_pass() -> dict[str, int]:
    """Recover filesystem deliveries then project DB events atomically, without reordering state."""
    # 准备 recovered, projected，作为当前流程的中间状态或输出数据。
    recovered = projected = failed = 0
    # 调用 resolve 获取 directory，供后续业务分支继续处理。
    directory = Path(settings.REQUEST_AUDIT_SPOOL_DIRECTORY).resolve()
    # 遍历 sorted(directory.glob('*.json'))[:settings.AUDIT_OUTBOX_BATCH_SIZE]，逐项执行当前集合的处理逻辑。
    pending = heapq.nsmallest(settings.AUDIT_OUTBOX_BATCH_SIZE, directory.glob("*.json"))
    # 依据 pending 区分处理路径，保证 run_request_audit_pass 只执行适用分支
    if pending:
        # 调用 log_event 完成 run_request_audit_pass 此阶段的边界操作
        log_event("audit.spool.backlog", pending=len(pending))
    # 逐轮处理 pending、settings.AUDIT_OUTBOX_BATCH_SIZE，使 run_request_audit_pass 按声明的范围推进
    for path in pending[: settings.AUDIT_OUTBOX_BATCH_SIZE]:
        # 准备 item_ids，作为当前流程的中间状态或输出数据。
        item_ids = {"spool_file": path.name}
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with item_scope("request_audit_spool", item_ids):
            # 调用 loads 获取 snapshot，供后续业务分支继续处理。
            try:
                # 恢复 snapshot 的结构化输入，后续逻辑只处理解析后的数据形状
                snapshot = json.loads(await asyncio.to_thread(path.read_text, encoding="utf-8"))
            # 捕获此处列出的异常，按该分支的规则处理失败
            except FileNotFoundError:
                # Another consumer committed and acknowledged this file.
                continue
            # 调用 update 完成当前阶段的外部交互或状态处理。
            item_ids.update(
                entry_id=snapshot.get("id"),
                enterprise_id=snapshot.get("enterprise_id"),
                request_id=snapshot.get("request_id"),
            )
            # 调用 persist 完成当前阶段的外部交互或状态处理。
            with event_context(snapshot.get("_delivery") or snapshot):
                # 等待 persist 完成 run_request_audit_pass 此阶段的边界操作
                await persist(snapshot)
            # 调用 to_thread 完成当前阶段的外部交互或状态处理。
            await asyncio.to_thread(path.unlink, missing_ok=True)
            # 等待 asyncio.to_thread 完成 run_request_audit_pass 此阶段的边界操作
            await asyncio.to_thread(_fsync_directory, directory)
            # 准备 recovered，作为当前流程的中间状态或输出数据。
            recovered += 1
    # Candidate discovery must finish its read transaction before any row is claimed under REPEATABLE READ.
    async with async_session() as db:
        # 按查询约定提取 candidates，让后续逻辑区分空结果和实际记录
        candidates = (
            await db.execute(
                select(RequestAuditEvent.entry_id, RequestAuditEvent.sequence)
                .where(RequestAuditEvent.projected_at.is_(None))
                # Failed content sources retain their immutable occurrence time,
                # but move behind older unattempted work, including after restart.
                .order_by(
                    RequestAuditEvent.updated_at,
                    RequestAuditEvent.created_at,
                    RequestAuditEvent.entry_id,
                    RequestAuditEvent.sequence,
                )
                .limit(settings.AUDIT_OUTBOX_BATCH_SIZE)
            )
        ).all()
    # Acquire only complete primary keys, in a stable order, before taking any projection locks.
    async with async_session() as db:
        # 为 run_request_audit_pass 固定 events 的成员与顺序，后续处理以此集合为边界
        events = []
        # 逐轮处理 sorted、candidates，使 run_request_audit_pass 按声明的范围推进
        for entry_id, sequence in sorted(candidates):
            # 异步调用完成后保留 event，供 run_request_audit_pass 后续步骤使用
            event = await db.scalar(
                select(RequestAuditEvent)
                .where(RequestAuditEvent.entry_id == entry_id, RequestAuditEvent.sequence == sequence)
                .with_for_update(skip_locked=True)
            )
            # Another consumer may have completed or claimed a discovered row; eligibility comes from this current read.
            if event is not None and event.projected_at is None:
                # 通过 events.append 维护 run_request_audit_pass 的阶段集合，使后续成员处理基于最新状态
                events.append(event)
        # A batch failure reports its bounded identity range and rolls back every projection/acknowledgement.
        if events:
            # 把资源使用限定在 item_scope('request_audit_batch', {'first_entry_i… 内，退出时交还上下文管理器收尾
            with item_scope(
                "request_audit_batch",
                {
                    "first_entry_id": events[0].entry_id,
                    "last_entry_id": events[-1].entry_id,
                    "event_count": len(events),
                },
            ):
                # Retain exact-PK claim ordering; only consecutive same-shape projection writes are combined.
                request_events = []
                # 为 run_request_audit_pass 固定 successful 的成员与顺序，后续处理以此集合为边界
                successful = []
                # 为 run_request_audit_pass 固定 rejected 的成员与顺序，后续处理以此集合为边界
                rejected = []
                # 逐轮处理 events，使 run_request_audit_pass 按声明的范围推进
                for event in events:
                    # 保存 snapshot 的阶段状态，供 run_request_audit_pass 后续判断与输出复用
                    snapshot = event.snapshot
                    # 经 snapshot.get 取得 delivery，供 run_request_audit_pass 后续步骤使用
                    delivery = snapshot.get("_delivery", {})
                    # 把资源使用限定在 event_context(snapshot.get('_delivery') or snapsh… 内，退出时交还上下文管理器收尾
                    with event_context(snapshot.get("_delivery") or snapshot):
                        # 依据 delivery.get 区分处理路径，保证 run_request_audit_pass 只执行适用分支
                        if delivery.get("event_type") == "content.validation":

                            # 复用共享边界 app.domains.integrations.content_integrity，避免在本模块复制其规则
                            from app.domains.integrations.content_integrity import consume_event

                            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                            try:
                                # The source claim remains locked outside the
                                # savepoint; failed unsealed rows/head changes do
                                # not contaminate another tenant's transaction.
                                async with db.begin_nested():
                                    # 等待 consume_event 完成 run_request_audit_pass 此阶段的边界操作
                                    await consume_event(db, snapshot)
                            # 捕获此处列出的异常，按该分支的规则处理失败
                            except ValueError as exc:
                                # 用 _CONTENT_EVIDENCE_ERRORS、str、exc 守住此处前置约束，不满足合法路径时立即拒绝继续
                                if str(exc) not in _CONTENT_EVIDENCE_ERRORS:
                                    # 终止 run_request_audit_pass 此条失败路径，将异常交给调用方决定后续处理
                                    raise
                                # 通过 rejected.append 维护 run_request_audit_pass 的阶段集合，使后续成员处理基于最新状态
                                rejected.append(event)
                                # 调用 log_event 完成 run_request_audit_pass 此阶段的边界操作
                                log_event(
                                    "audit.content.projection_failed",
                                    level=logging.ERROR,
                                    audit_id=event.entry_id,
                                    sequence=event.sequence,
                                    enterprise_id=event.enterprise_id,
                                    reason=str(exc),
                                )
                                # 跳过本轮剩余步骤，继续处理下一个循环成员
                                continue
                        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                        else:
                            # 通过 request_events.append 维护 run_request_audit_pass 的阶段集合，使后续成员处理基于最新状态
                            request_events.append(snapshot)
                        # 通过 successful.append 维护 run_request_audit_pass 的阶段集合，使后续成员处理基于最新状态
                        successful.append(event)
                # Batch only adjacent events from the same original request/trace.
                # A mixed-trace transaction never borrows one customer's context.
                for _, group in groupby(
                    request_events, key=lambda item: (item.get("trace_id"), item.get("request_id"))
                ):
                    # 经 list 取得 snapshots，供 run_request_audit_pass 后续步骤使用
                    snapshots = list(group)
                    # 经 dict 取得 identity，供 run_request_audit_pass 后续步骤使用
                    identity = dict(snapshots[0].get("_delivery") or snapshots[0])
                    # 依据 len、snapshots 区分处理路径，保证 run_request_audit_pass 只执行适用分支
                    if len(snapshots) > 1:
                        # 通过 identity.pop 维护 run_request_audit_pass 的阶段集合，使后续成员处理基于最新状态
                        identity.pop("event_id", None)
                    # 把资源使用限定在 event_context(identity) 内，退出时交还上下文管理器收尾
                    with event_context(identity):
                        # 等待 project_snapshots 完成 run_request_audit_pass 此阶段的边界操作
                        await project_snapshots(db, snapshots)
                # 经 utc_naive_now 取得 projected_at，供 run_request_audit_pass 后续步骤使用
                projected_at = utc_naive_now()
                # Rotate failed sources without acknowledging or rewriting their
                # evidence. A full batch of bad chains cannot starve later work.
                for event in rejected:
                    # 保存 event.updated_at 的阶段状态，供 run_request_audit_pass 后续判断与输出复用
                    event.updated_at = projected_at
                # 经 len 取得 failed，供 run_request_audit_pass 后续步骤使用
                failed = len(rejected)
                # Only already-locked complete PKs are acknowledged; aiomysql loops executemany UPDATEs.
                table = cast(Table, RequestAuditEvent.__table__)
                # 逐轮处理 range、len、successful，使 run_request_audit_pass 按声明的范围推进
                for start in range(0, len(successful), 100):
                    # Bound SQL size and force the same PK access path as claims, avoiding pending-index gap locks.
                    batch = successful[start : start + 100]
                    # 在当前会话执行查询并保留 acknowledged，由后续步骤按返回形状提取结果
                    acknowledged = await db.execute(
                        update(table)
                        .with_hint("FORCE INDEX (PRIMARY)", dialect_name="mysql")
                        .where(
                            tuple_(table.c.entry_id, table.c.sequence).in_(
                                [(event.entry_id, event.sequence) for event in batch]
                            )
                        )
                        .values(projected_at=projected_at, updated_at=projected_at)
                    )
                    # Missing rows under our held locks are an invariant failure; roll back projections and all acks.
                    # SQLAlchemy exposes the backend update count on its concrete cursor result.
                    if cast(CursorResult, acknowledged).rowcount != len(batch):
                        # 终止 run_request_audit_pass 此条失败路径，将异常交给调用方决定后续处理
                        raise RuntimeError("request_audit_ack_count_mismatch")
                # 经 len 取得 projected，供 run_request_audit_pass 后续步骤使用
                projected = len(successful)
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
    # 准备 result，作为当前流程的中间状态或输出数据。
    monitor.count_consumed(projected=projected, recovered=recovered)
    # 为 run_request_audit_pass 固定 result 的成员与顺序，后续处理以此集合为边界
    result = {"recovered": recovered, "projected": projected}
    # 依据 failed 区分处理路径，保证 run_request_audit_pass 只执行适用分支
    if failed:
        # 保存 result['failed'] 的阶段状态，供 run_request_audit_pass 后续判断与输出复用
        result["failed"] = failed
    # New arrivals may occur during recovery, so this is explicitly the remainder of the original scan.
    if recovered:
        # 调用 log_event 完成 run_request_audit_pass 此阶段的边界操作
        log_event("audit.spool.recovered", recovered=recovered, remaining_at_scan=len(pending) - recovered)
    # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
    record_pass_counts(succeeded=recovered + projected, failed=failed, details=result)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result
