"""Versioned immutable content-event hashes and atomic enterprise chain appends."""

# 模块说明：实现 content_integrity 的职责、边界和可观察行为。

# Shared field synchronization stays local to this chain, not a generic audit/hash protocol.
from collections.abc import Mapping

# 装配 UTC, datetime 依赖，使 content_integrity 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 hashlib 依赖，使 content_integrity 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 content_integrity 使用标准接口完成其职责
import json

# 装配 Any, cast 依赖，使 content_integrity 使用标准接口完成其职责
from typing import Any, cast

# 装配 uuid4 依赖，使 content_integrity 使用标准接口完成其职责
from uuid import uuid4

# CASE supplies a null-rejecting join key so empty chains never probe an event-index gap.
from sqlalchemy import Table, bindparam, case, func, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects.mysql import insert as mysql_insert

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import CursorResult

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm.attributes import set_committed_value

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.sql.dml import Insert

# 复用共享边界 app.domains.integrations.content_integrity_models，避免在本模块复制其规则
from app.domains.integrations.content_integrity_models import ContentEventChainHead as Head

# 复用共享边界 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent as Event

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import loaded_column_value, serialize_loaded_columns, utc_naive_now


# 准备 VERSION，作为当前流程的中间状态或输出数据。
VERSION = 1
# Frozen v1 field set. A schema change must explicitly choose whether to introduce a new hash format.
EVENT_FIELDS = (
    "id",
    "event_uid",
    "enterprise_id",
    "user_id",
    "access_key_id",
    "request_id",
    "protocol_type",
    "request_model",
    "stage",
    "tier",
    "event_type",
    "rule_id",
    "provider",
    "decision",
    "action",
    "severity",
    "content_hash",
    "masked_excerpt",
    "matched_paths",
    "llm_sensitive",
    "llm_response_json",
    "provider_response_json",
    "latency_ms",
    "error_code",
    "error_message",
    "metadata_json",
    "created_at",
)

# Reuse the query structure while binding each enterprise separately; execute still applies the session's tenant guard.
_LOCKED_CHAIN_READ = (
    select(Head, Event)
    .outerjoin(
        Event,
        (Event.enterprise_id == Head.enterprise_id)
        & (Event.chain_sequence == case((Head.last_sequence > 0, Head.last_sequence))),
    )
    .where(Head.enterprise_id == bindparam("chain_enterprise_id"))
    .with_for_update()
    .execution_options(populate_existing=True)
)
# MySQL can seal the already inserted event and advance its locked head in a single statement.
_SEALED_EVENT_FIELDS = ("chain_version", "chain_id", "chain_sequence", "previous_event_hash", "event_hash")
# 经 update(…).where(…).where(…).values 取得 _SEAL_CHAIN_MYSQL，供 content_integrity 后续步骤使用
_SEAL_CHAIN_MYSQL = (
    update(cast(Table, Head.__table__))
    .where(Head.enterprise_id == bindparam("chain_enterprise_id"))
    .where(Event.id == bindparam("chain_event_id"), Event.enterprise_id == Head.enterprise_id)
    .values(
        {
            **{Event.__table__.c[name]: bindparam("seal_" + name) for name in _SEALED_EVENT_FIELDS},
            Head.__table__.c.last_sequence: bindparam("seal_chain_sequence"),
            Head.__table__.c.last_hash: bindparam("seal_event_hash"),
            Head.__table__.c.updated_at: bindparam("head_updated_at"),
        }
    )
)


def _ensure_event_identity(event: Event) -> None:
    """Assign missing immutable identity values without replacing caller-provided evidence."""
    # Existing chains need these before pre-insert; initial chains need them before their later insert.
    event.event_uid = event.event_uid or uuid4().hex
    # 保存 event.created_at 的阶段状态，供 _ensure_event_identity 后续判断与输出复用
    event.created_at = event.created_at or utc_naive_now()


def _head_progress_values(event: Event) -> dict[str, Any]:
    """Use the same sealed event progress for ORM assignment and persisted-state synchronization."""
    # The versioned hash and sequence are already computed by append_event; no protocol work happens here.
    return {"last_sequence": event.chain_sequence, "last_hash": event.event_hash}


def _mark_persisted_values(record: Event | Head, values: Mapping[str, Any]) -> None:
    """Mark only the fields proven written by the successful paired Core UPDATE as clean."""
    # Other dirty fields, including later checkpoint changes, must remain under normal unit-of-work control.
    for name, value in values.items():
        # 调用 set_committed_value 完成 _mark_persisted_values 此阶段的边界操作
        set_committed_value(record, name, value)


async def _flush_chain_updates(db: AsyncSession, head: Head, event: Event) -> None:
    """Flush both sealed records without changing the caller's transaction or other pending writes."""
    # SQLite has no multi-table UPDATE; its existing unit-of-work path retains equivalent atomicity.
    if db.get_bind().dialect.name != "mysql":
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 在 _flush_chain_updates 此路径结束处理，避免落入后续不适用的操作
        return
    # All evidence checks and the digest are complete, and this transaction owns both target records.
    event_values = {name: getattr(event, name) for name in _SEALED_EVENT_FIELDS}
    # 经 utc_naive_now 取得 updated_at，供 _flush_chain_updates 后续步骤使用
    updated_at = utc_naive_now()
    # Only MySQL's paired write supplies this timestamp; keep the fallback flush's existing behavior.
    head_values = {**_head_progress_values(event), "updated_at": updated_at}
    # 为 _flush_chain_updates 固定 parameters 的成员与顺序，后续处理以此集合为边界
    parameters = {
        "chain_enterprise_id": event.enterprise_id,
        "chain_event_id": event.id,
        "head_updated_at": updated_at,
        **{"seal_" + name: value for name, value in event_values.items()},
    }
    # 经 cast 取得 result，供 _flush_chain_updates 后续步骤使用
    result = cast(CursorResult[Any], await db.execute(_SEAL_CHAIN_MYSQL, parameters))
    # Do not mark ORM changes clean if either locked record disappeared; the caller must roll back the transaction.
    if result.rowcount != 2:
        # 终止 _flush_chain_updates 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("content_chain_write_incomplete")
    # A successful Core UPDATE already persisted these exact values; prevent duplicate ORM UPDATEs at flush/commit.
    _mark_persisted_values(event, event_values)
    # 调用 _mark_persisted_values 完成 _flush_chain_updates 此阶段的边界操作
    _mark_persisted_values(head, head_values)
    # Preserve the original flush boundary for any other objects in the caller's session; never commit here.
    await db.flush()


# 业务意图：UTF-8 sorted JSON with UTC microsecond dates and finite JSON numbers.
def canonical(value: Any) -> bytes:
    """UTF-8 sorted JSON with UTC microsecond dates and finite JSON numbers."""

    # 实现 date value 的业务逻辑，并保持调用方可观察的行为稳定。
    def date_value(item: Any) -> str:
        # 根据 not isinstance(item, datetime) 选择对应业务分支。
        if not isinstance(item, datetime):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise TypeError("unsupported integrity value")
        # 准备 normalized，作为当前流程的中间状态或输出数据。
        normalized = item.astimezone(UTC).replace(tzinfo=None) if item.tzinfo else item
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return normalized.isoformat(timespec="microseconds")

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False, default=date_value
    ).encode("utf-8")


# 业务意图：Bind the chain to its enterprise and explicit legacy boundary.
def genesis(enterprise_id: int, chain_id: str, baseline: int) -> str:
    """Bind the chain to its enterprise and explicit legacy boundary."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return hashlib.sha256(
        canonical({"format": VERSION, "enterprise": enterprise_id, "chain_id": chain_id, "legacy_through_id": baseline})
    ).hexdigest()


# 业务意图：Hash the persisted evidence snapshot, not merely the examined text fingerprint.
def event_digest(event: Event | Mapping[str, Any]) -> str:
    """Hash the persisted evidence snapshot, not merely the examined text fingerprint."""
    # 准备 payload，作为当前流程的中间状态或输出数据。
    # Verification uses typed scalar rows; appends retain safe, single-inspection ORM reads.
    names = (*EVENT_FIELDS, "chain_version", "chain_id", "chain_sequence", "previous_event_hash")
    # 保存 values 的阶段状态，供 event_digest 后续判断与输出复用
    values = event if isinstance(event, Mapping) else serialize_loaded_columns(event, names, serializer=lambda x: x)
    # 按此处筛选与映射规则准备 payload，限定后续处理的数据范围
    payload = {name: values[name] for name in EVENT_FIELDS}
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return hashlib.sha256(
        canonical(
            {
                "format": values["chain_version"],
                "chain_id": values["chain_id"],
                "sequence": values["chain_sequence"],
                "previous": values["previous_event_hash"],
                "event": payload,
            }
        )
    ).hexdigest()


# 业务意图：Report local record verification without claiming chain/checkpoint coverage.
def record_status(event: Event | Mapping[str, Any]) -> dict[str, Any]:
    """Report local record verification without claiming chain/checkpoint coverage."""
    # 公共校验入口始终重新计算摘要，不接受调用方传入的可信哈希。
    return _record_status(event)


def _record_status(event: Event | Mapping[str, Any], *, computed_hash: str | None = None) -> dict[str, Any]:
    """Verify metadata and optionally reuse a digest computed synchronously for this same record."""
    # 调用 loaded_column_value 获取 version，供后续业务分支继续处理。
    # Scalar rows contain every protected field; mapped values retain no-implicit-I/O semantics.
    read = event.__getitem__ if isinstance(event, Mapping) else lambda name: loaded_column_value(event, name)
    # 保存 version 的本次读取快照，后续校验以同一份输入为准
    version = read("chain_version")
    # 调用 loaded_column_value 获取 sequence，供后续业务分支继续处理。
    sequence = read("chain_sequence")
    # 调用 loaded_column_value 获取 stored_hash，供后续业务分支继续处理。
    stored_hash = read("event_hash")
    # 根据 all((loaded_column_value(event, name) is None for name in ('chain_version', 'chai… 选择对应业务分支。
    if all(
        read(name) is None
        for name in ("chain_version", "chain_sequence", "event_hash", "event_uid", "chain_id", "previous_event_hash")
    ):
        # 准备 status，作为当前流程的中间状态或输出数据。
        status = "legacy_unverified"
    # 根据 version != VERSION 选择对应业务分支。
    elif version != VERSION:
        # 准备 status，作为当前流程的中间状态或输出数据。
        status = "unsupported_version"
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 私有复用仅用于同一同步判断链；没有摘要时仍按原条件计算并捕获错误。
            valid = bool(
                sequence
                and sequence > 0
                and read("event_uid")
                and read("chain_id")
                and stored_hash == (event_digest(event) if computed_hash is None else computed_hash)
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (TypeError, ValueError):
            # 准备 valid，作为当前流程的中间状态或输出数据。
            valid = False
        # 准备 status，作为当前流程的中间状态或输出数据。
        status = "record_valid" if valid else "record_mismatch"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {"status": status, "version": version, "sequence": sequence, "checkpoint_checked": False}


# 业务意图：Save event, hash and locked head in the caller's single transaction; never commit here.
async def append_event(db: AsyncSession, event: Event) -> None:
    """Save event, hash and locked head in the caller's single transaction; never commit here."""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with db.no_autoflush:
        # 根据 event.event_uid 选择对应业务分支。
        if event.event_uid:
            # 调用 scalar 获取 existing，供后续业务分支继续处理。
            existing = await db.scalar(select(Event).where(Event.event_uid == event.event_uid))
            # 根据 existing is not None 选择对应业务分支。
            if existing is not None:
                # 同一记录的比较与验证之间没有 await 或修改，复用一次计算的摘要而不缓存证据。
                existing_hash = event_digest(existing)
                # 用 existing_hash、event_digest、event、_record_status、existing 守住此处前置约束，不满足合法路径时立即拒绝继续
                if (
                    existing_hash != event_digest(event)
                    or _record_status(existing, computed_hash=existing_hash)["status"] != "record_valid"
                ):
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise ValueError("content_event_identity_conflict")
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return
        # Probe only identity without a gap lock; a stale RR miss safely falls back to unique-key creation.
        head_id = await db.scalar(select(Head.enterprise_id).where(Head.enterprise_id == event.enterprise_id))
        # 依据 head_id 区分处理路径，保证 append_event 只执行适用分支
        if head_id is not None:
            # Allocate the physical ID before the enterprise mutex: v1 hashes include ID, but chain fields do not
            # need to be assigned yet. This unsealed row remains invisible until the caller's atomic commit.
            _ensure_event_identity(event)
            # The same fixed field set is later sealed; no partial caller-provided chain state may pre-insert.
            for name in _SEALED_EVENT_FIELDS:
                # 调用 setattr 完成 append_event 此阶段的边界操作
                setattr(event, name, None)
            # 通过 db.add 维护 append_event 的阶段集合，使后续成员处理基于最新状态
            db.add(event)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
        # 依据 head_id 区分处理路径，保证 append_event 只执行适用分支
        if head_id is None:
            # 调用 int 获取 baseline，供后续业务分支继续处理。
            baseline = int(
                await db.scalar(select(func.max(Event.id)).where(Event.enterprise_id == event.enterprise_id)) or 0
            )
            # 准备 chain_id，作为当前流程的中间状态或输出数据。
            chain_id = uuid4().hex
            # 调用 genesis 获取 initial_hash，供后续业务分支继续处理。
            initial_hash = genesis(event.enterprise_id, chain_id, baseline)
            # 调用 dict 获取 values，供后续业务分支继续处理。
            values = dict(
                enterprise_id=event.enterprise_id,
                chain_id=chain_id,
                baseline_event_id=baseline,
                genesis_hash=initial_hash,
                last_hash=initial_hash,
                last_sequence=0,
            )
            # 准备 statement，作为当前流程的中间状态或输出数据。
            statement: Insert
            # 根据 db.get_bind().dialect.name == 'sqlite' 选择对应业务分支。
            if db.get_bind().dialect.name == "sqlite":
                # 调用 on_conflict_do_nothing 获取 statement，供后续业务分支继续处理。
                statement = (
                    sqlite_insert(Head).values(**values).on_conflict_do_nothing(index_elements=["enterprise_id"])
                )
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 调用 on_duplicate_key_update 获取 statement，供后续业务分支继续处理。
                statement = (
                    mysql_insert(Head).values(**values).on_duplicate_key_update(enterprise_id=event.enterprise_id)
                )
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            await db.execute(statement)
        # Lock the head before its unique tail in one current read; an empty chain must not probe an event gap.
        locked = (await db.execute(_LOCKED_CHAIN_READ, {"chain_enterprise_id": event.enterprise_id})).one_or_none()
        # A missing head remains an error, while LEFT JOIN preserves corrupt/missing-tail validation below.
        if locked is None:
            # 终止 append_event 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("content_chain_head_unavailable")
        # Keep both locked records in the caller's transaction through the final atomic commit.
        head, previous = locked
        # 根据 head.last_sequence < 0 or head.genesis_hash != genesis(event.enterprise_id, head.… 选择对应业务分支。
        if head.last_sequence < 0 or head.genesis_hash != genesis(
            event.enterprise_id, head.chain_id, head.baseline_event_id
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("content_chain_head_invalid")
        # Nonempty chains still verify the complete tail evidence, not just its stored hash.
        if head.last_sequence and (
            previous is None
            or previous.event_hash != head.last_hash
            or record_status(previous)["status"] != "record_valid"
        ):
            # Reject broken evidence before advancing the enterprise head; the caller owns rollback.
            raise ValueError("content_chain_tail_invalid")
        # Missing identities are assigned at either insertion boundary; existing evidence values stay unchanged.
        _ensure_event_identity(event)
        # 准备 event.chain_version，作为当前流程的中间状态或输出数据。
        event.chain_version = VERSION
        # 准备 event.chain_id，作为当前流程的中间状态或输出数据。
        event.chain_id = head.chain_id
        # 准备 event.chain_sequence，作为当前流程的中间状态或输出数据。
        event.chain_sequence = head.last_sequence + 1
        # 准备 event.previous_event_hash，作为当前流程的中间状态或输出数据。
        event.previous_event_hash = head.last_hash
        # 依据 head_id 区分处理路径，保证 append_event 只执行适用分支
        if head_id is None:
            # Initial-chain creation keeps baseline selection before insertion; existing chains already own an ID.
            db.add(event)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
        # 调用 event_digest 获取 event.event_hash，供后续业务分支继续处理。
        event.event_hash = event_digest(event)
        # ORM dirty tracking and the later Core-write synchronization consume identical head progress.
        for name, value in _head_progress_values(event).items():
            # 调用 setattr 完成 append_event 此阶段的边界操作
            setattr(head, name, value)
        # Shorten the locked section by sealing both records together; retain the caller's atomic commit and rollback.
        await _flush_chain_updates(db, head, event)


async def enqueue_event(event: Event) -> bool:
    """Persist immutable content evidence before returning, without a chain-head wait.

    Consumers alone assign the physical row ID and chain sequence. Occurrence time
    comes from the producer; the source acknowledgement and sealed chain commit in
    one transaction. Failure of every audit path is visible and does not reject a
    model request or alter an already determined content-policy decision.
    """

    # 复用共享边界 app.core.log_context，避免在本模块复制其规则
    from app.core.log_context import get_trace_id

    # 复用共享边界 app.domains.integrations.request_audit，避免在本模块复制其规则
    from app.domains.integrations.request_audit import deliver, envelope

    # 经 getattr 取得 frozen，供 enqueue_event 后续步骤使用
    frozen = getattr(event, "_audit_envelope", None)
    # 根据 frozen 识别可提前完成的路径，避免继续执行后续步骤
    if frozen is not None:
        # 将 deliver、frozen 交还调用方，作为 enqueue_event 的处理结果
        return await deliver(frozen) != "unavailable"
    # 调用 _ensure_event_identity 完成 enqueue_event 此阶段的边界操作
    _ensure_event_identity(event)
    # 经 serialize_loaded_columns 取得 values，供 enqueue_event 后续步骤使用
    values = serialize_loaded_columns(event, (key for key in EVENT_FIELDS if key != "id"), serializer=lambda x: x)
    # 保存 values['action'] 的阶段状态，供 enqueue_event 后续判断与输出复用
    values["action"] = values.get("action") or "log"
    # Freeze JSON evidence now: neither a later caller mutation nor replay changes it.
    payload = json.loads(canonical(values))
    # 经 envelope 取得 snapshot，供 enqueue_event 后续步骤使用
    snapshot = envelope(
        {
            "id": event.event_uid,
            "sequence": 1,
            "enterprise_id": event.enterprise_id,
            "request_id": event.request_id,
            "trace_id": get_trace_id() or None,
            "created_at": event.created_at.isoformat(),
            "content_event": payload,
        },
        "content.validation",
    )
    # Transient producer receipt cache, deliberately outside the mapped schema.
    event.__dict__["_audit_envelope"] = snapshot
    # 将 deliver、snapshot 交还调用方，作为 enqueue_event 的处理结果
    return await deliver(snapshot) != "unavailable"


async def consume_event(db: AsyncSession, snapshot: dict) -> None:
    """Append one claimed source event inside the source-ack transaction."""
    # 经 dict 取得 payload，供 consume_event 后续步骤使用
    payload = dict(snapshot["content_event"])
    # 保存 uid 的阶段状态，供 consume_event 后续判断与输出复用
    uid = payload["event_uid"]
    # 用 uid、snapshot、payload、snapshot.get 守住此处前置约束，不满足合法路径时立即拒绝继续
    if uid != snapshot["id"] or payload["enterprise_id"] != snapshot.get("enterprise_id"):
        # 终止 consume_event 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("content_event_source_identity_conflict")
    # 异步调用完成后保留 existing，供 consume_event 后续步骤使用
    existing = await db.scalar(select(Event).where(Event.event_uid == uid))
    # 依据 existing 区分处理路径，保证 consume_event 只执行适用分支
    if existing is not None:
        # Replay after a committed source acknowledgement is normally filtered by
        # the source row lock. This also protects imported/restored source rows.
        metadata = existing.metadata_json or {}
        # 经 metadata.get 取得 delivery，供 consume_event 后续步骤使用
        delivery = metadata.get("audit_delivery", {})
        # 用 delivery.get、hashlib.sha256(…).hexdigest、hashlib.sha256、canonica… 守住此处前置约束，不满足合法路径时立即拒绝继续
        if delivery.get("source_digest") != hashlib.sha256(canonical(payload)).hexdigest():
            # 终止 consume_event 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("content_event_identity_conflict")
        # 用 record_status、existing 守住此处前置约束，不满足合法路径时立即拒绝继续
        if record_status(existing)["status"] != "record_valid":
            # 终止 consume_event 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("content_chain_tail_invalid")
        # 在 consume_event 此路径结束处理，避免落入后续不适用的操作
        return
    # 经 hashlib.sha256(…).hexdigest 取得 source_digest，供 consume_event 后续步骤使用
    source_digest = hashlib.sha256(canonical(payload)).hexdigest()
    # 经 datetime.fromisoformat 取得 payload['created_at']，供 consume_event 后续步骤使用
    payload["created_at"] = datetime.fromisoformat(payload["created_at"])
    # 为 consume_event 固定 payload['metadata_json'] 的成员与顺序，后续处理以此集合为边界
    payload["metadata_json"] = {
        **(payload.get("metadata_json") or {}),
        "audit_delivery": {
            "event_id": snapshot["_delivery"]["event_id"],
            "trace_id": snapshot.get("trace_id"),
            "source_digest": source_digest,
            "chained_at": utc_naive_now().isoformat(),
            "ordering": "consumer_append_order",
        },
    }
    # 等待 append_event 完成 consume_event 此阶段的边界操作
    await append_event(db, Event(**payload))
