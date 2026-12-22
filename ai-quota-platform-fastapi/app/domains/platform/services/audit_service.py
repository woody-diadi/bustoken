"""Transactional audit intents, direct Outbox processing, and hash-chain serialization."""

# 模块说明：实现 audit_service 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime, timedelta 依赖，使 audit_service 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 Any, cast 依赖，使 audit_service 使用标准接口完成其职责
from typing import Any, cast

# 装配 uuid4 依赖，使 audit_service 使用标准接口完成其职责
from uuid import uuid4

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, union_all

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects.mysql import insert as mysql_insert

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.background.item_logging，避免在本模块复制其规则
from app.background.item_logging import log_item_result

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.log_context，避免在本模块复制其规则
from app.core.log_context import get_trace_id

# 复用共享边界 app.core.transaction，避免在本模块复制其规则
from app.core.transaction import transactional_session

# 复用共享边界 app.domains.platform.models.audit_log，避免在本模块复制其规则
from app.domains.platform.models.audit_log import AuditLog

# 复用共享边界 app.domains.platform.models.audit_log_archive，避免在本模块复制其规则
from app.domains.platform.models.audit_log_archive import AuditLogArchive

# 复用共享边界 app.domains.platform.models.audit_task，避免在本模块复制其规则
from app.domains.platform.models.audit_task import AuditChainHead, AuditOutboxEvent

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.utils.hash_utils，避免在本模块复制其规则
from app.utils.hash_utils import AUDIT_HASH_CANONICALIZATION_VERSION, compute_log_hash

# 复用共享边界 app.utils.masking，避免在本模块复制其规则
from app.utils.masking import mask_sensitive_fields

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_naive_now as _now


# 准备 AUDIT_PAYLOAD_VERSION，作为当前流程的中间状态或输出数据。
AUDIT_PAYLOAD_VERSION = 1


# 业务意图：把企业 ID 映射为审计哈希链使用的 system/enterprise 作用域键。
def _scope_key(enterprise_id: int | None) -> str:
    """把企业 ID 映射为审计哈希链使用的 system/enterprise 作用域键。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return f"enterprise:{enterprise_id}" if enterprise_id is not None else "system"


# 业务意图：Return the latest hash across active and archived audit storage.
async def _latest_audit_hash(
    session: AsyncSession,
    *,
    enterprise_id: int | None,
    exclude_id: int,
) -> str | None:
    """Return the latest hash across active and archived audit storage."""

    # 调用 where 获取 active，供后续业务分支继续处理。
    active = select(
        AuditLog.id.label("id"),
        AuditLog.log_hash.label("log_hash"),
    ).where(AuditLog.id != exclude_id)
    # 调用 where 获取 archived，供后续业务分支继续处理。
    archived = select(
        AuditLogArchive.id.label("id"),
        AuditLogArchive.log_hash.label("log_hash"),
    ).where(AuditLogArchive.id != exclude_id)
    # 根据 enterprise_id is not None 选择对应业务分支。
    if enterprise_id is not None:
        # 调用 where 获取 active，供后续业务分支继续处理。
        active = active.where(AuditLog.enterprise_id == enterprise_id)
        # 调用 where 获取 archived，供后续业务分支继续处理。
        archived = archived.where(AuditLogArchive.enterprise_id == enterprise_id)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 where 获取 active，供后续业务分支继续处理。
        active = active.where(AuditLog.enterprise_id.is_(None))
        # 调用 where 获取 archived，供后续业务分支继续处理。
        archived = archived.where(AuditLogArchive.enterprise_id.is_(None))
    # 调用 subquery 获取 entries，供后续业务分支继续处理。
    entries = union_all(active, archived).subquery("audit_hash_entries")
    # 调用 scalar 获取 value，供后续业务分支继续处理。
    value = await session.scalar(
        select(entries.c.log_hash).where(entries.c.log_hash.is_not(None)).order_by(entries.c.id.desc()).limit(1)
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return cast(str | None, value)


# 业务意图：Create-if-absent and lock the chain head for one audit scope.
async def _lock_chain_head(session: AsyncSession, enterprise_id: int | None) -> AuditChainHead:
    """Create-if-absent and lock the chain head for one audit scope."""

    # 调用 _scope_key 获取 scope_key，供后续业务分支继续处理。
    scope_key = _scope_key(enterprise_id)
    # 调用 values 获取 statement，供后续业务分支继续处理。
    statement = mysql_insert(AuditChainHead).values(
        scope_key=scope_key,
        enterprise_id=enterprise_id,
        last_audit_id=None,
        last_hash=None,
        version=1,
    )
    # 调用 execute 完成当前阶段的外部交互或状态处理。
    await session.execute(statement.on_duplicate_key_update(scope_key=scope_key))
    # 调用 scalar 获取 head，供后续业务分支继续处理。
    head = await session.scalar(select(AuditChainHead).where(AuditChainHead.scope_key == scope_key).with_for_update())
    # 根据 head is None 选择对应业务分支。
    if head is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError("audit chain head could not be locked")
    # 根据 head.last_audit_id is None and head.last_hash is None 选择对应业务分支。
    if head.last_audit_id is None and head.last_hash is None:
        # 调用 _latest_audit_hash 获取 head.last_hash，供后续业务分支继续处理。
        head.last_hash = await _latest_audit_hash(
            session,
            enterprise_id=enterprise_id,
            exclude_id=0,
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return head


# 业务意图：Write one audit row while holding its per-scope chain-head lock.
async def _write_single_audit(session: AsyncSession, audit_data: dict[str, Any]) -> int:
    """Write one audit row while holding its per-scope chain-head lock."""

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with transactional_session(session):
        # 调用 get 获取 enterprise_id，供后续业务分支继续处理。
        enterprise_id = audit_data.get("enterprise_id")
        # 调用 _lock_chain_head 获取 head，供后续业务分支继续处理。
        head = await _lock_chain_head(session, enterprise_id)
        # 调用 _now 获取 now，供后续业务分支继续处理。
        now = _now()
        # 调用 AuditLog 获取 audit，供后续业务分支继续处理。
        audit = AuditLog(
            user_id=audit_data.get("user_id"),
            action=audit_data["action"],
            target_type=audit_data.get("target_type"),
            target_id=audit_data.get("target_id"),
            detail=audit_data.get("detail"),
            ip_address=audit_data.get("ip_address"),
            user_agent=audit_data.get("user_agent"),
            enterprise_id=enterprise_id,
            response_status=audit_data.get("response_status"),
            response_time_ms=audit_data.get("response_time_ms"),
            trace_id=audit_data.get("trace_id"),
            is_privileged=audit_data.get("is_privileged", False),
            resource_type=audit_data.get("resource_type"),
            resource_id=audit_data.get("resource_id"),
            action_detail=audit_data.get("action_detail"),
            comment=audit_data.get("comment"),
            created_at=now,
            canonicalization_version=AUDIT_HASH_CANONICALIZATION_VERSION,
            prev_hash=head.last_hash,
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        session.add(audit)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await session.flush()
        # 调用 compute_log_hash 获取 audit.log_hash，供后续业务分支继续处理。
        audit.log_hash = compute_log_hash(audit)
        # 准备 head.last_audit_id，作为当前流程的中间状态或输出数据。
        head.last_audit_id = audit.id
        # 准备 head.last_hash，作为当前流程的中间状态或输出数据。
        head.last_hash = audit.log_hash
        # 准备 head.version，作为当前流程的中间状态或输出数据。
        head.version += 1
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return int(audit.id)


# 业务意图：Validate a persistent intent and write its audit row in the caller's transaction.
async def _apply_audit_event(session: AsyncSession, event: AuditOutboxEvent) -> int:
    """Validate a persistent intent and write its audit row in the caller's transaction."""
    # 根据 event.payload_version != AUDIT_PAYLOAD_VERSION 选择对应业务分支。
    if event.payload_version != AUDIT_PAYLOAD_VERSION:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("unsupported audit outbox payload version")
    # 根据 (event.payload or {}).get('enterprise_id') != event.enterprise_id 选择对应业务分支。
    if (event.payload or {}).get("enterprise_id") != event.enterprise_id:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("audit outbox enterprise scope mismatch")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await _write_single_audit(session, dict(event.payload or {}))


# 业务意图：Commit publication and processing timestamps with the audit record.
def _complete_audit_event(event: AuditOutboxEvent, audit_id: int) -> None:
    """Commit publication and processing timestamps with the audit record."""
    # 准备 event.audit_log_id，作为当前流程的中间状态或输出数据。
    event.audit_log_id = audit_id
    # 准备 event.published_at，作为当前流程的中间状态或输出数据。
    event.published_at = event.published_at or max(_now(), event.created_at)
    # 调用 _now 获取 event.processed_at，供后续业务分支继续处理。
    event.processed_at = _now()
    # 准备 event.last_error_code，作为当前流程的中间状态或输出数据。
    event.last_error_code = None
    # 准备 event.version，作为当前流程的中间状态或输出数据。
    event.version += 1


# 业务意图：Drain a bounded batch directly; persist backoff and continue past poison events.
async def run_audit_outbox_pass() -> int:
    """Drain a bounded batch directly; persist backoff and continue past poison events."""

    # 复用共享边界 app.background.results，避免在本模块复制其规则
    from app.background.results import record_pass_counts

    # 复用共享边界 app.core.database，避免在本模块复制其规则
    from app.core.database import async_session

    # 准备 processed，作为当前流程的中间状态或输出数据。
    processed = 0
    # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
    record_pass_counts(claimed=0)
    # 遍历 range(settings.AUDIT_OUTBOX_BATCH_SIZE)，逐项执行当前集合的处理逻辑。
    for _ in range(settings.AUDIT_OUTBOX_BATCH_SIZE):
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with async_session() as session, transactional_session(session):
            # 调用 scalar 获取 event，供后续业务分支继续处理。
            event = await session.scalar(
                select(AuditOutboxEvent)
                .where(
                    AuditOutboxEvent.processed_at.is_(None),
                    AuditOutboxEvent.available_at <= _now(),
                )
                .order_by(AuditOutboxEvent.available_at, AuditOutboxEvent.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            # 根据 event is None 选择对应业务分支。
            if event is None:
                # 根据当前条件调整循环控制流。
                break
            # 准备 event.publish_attempts，作为当前流程的中间状态或输出数据。
            event.publish_attempts += 1
            # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
            record_pass_counts(claimed=1)
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # Roll back any partial audit/chain write while retaining the locked intent.
                async with session.begin_nested():
                    # 调用 _apply_audit_event 获取 audit_id，供后续业务分支继续处理。
                    audit_id = await _apply_audit_event(session, event)
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except Exception as exc:
                # 准备 event.last_error_code，作为当前流程的中间状态或输出数据。
                event.last_error_code = type(exc).__name__[:64]
                # 准备 event.available_at，作为当前流程的中间状态或输出数据。
                event.available_at = _now() + timedelta(seconds=min(300, 2 ** min(event.publish_attempts, 8)))
                # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
                log_item_result(
                    "failed",
                    entity="audit_event",
                    identifiers={"event_id": event.event_id, "enterprise_id": event.enterprise_id},
                    reason_code=event.last_error_code,
                    retry_at=event.available_at,
                    error=exc,
                )
                # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
                record_pass_counts(failed=1)
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 调用 _complete_audit_event 完成当前阶段的外部交互或状态处理。
                _complete_audit_event(event, audit_id)
                # 准备 processed，作为当前流程的中间状态或输出数据。
                processed += 1
                # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
                record_pass_counts(succeeded=1)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return processed


# 业务意图：Idempotently write one event without requiring an external publication step.
async def write_audit_outbox_event(event_id: str) -> int | None:
    """Idempotently write one event without requiring an external publication step."""

    # 复用共享边界 app.core.database，避免在本模块复制其规则
    from app.core.database import async_session

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session, transactional_session(session):
        # 调用 scalar 获取 event，供后续业务分支继续处理。
        event = await session.scalar(
            select(AuditOutboxEvent).where(AuditOutboxEvent.event_id == event_id).with_for_update()
        )
        # 根据 event is None 选择对应业务分支。
        if event is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LookupError("audit outbox event was not found")
        # 根据 event.processed_at is not None 选择对应业务分支。
        if event.processed_at is not None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return event.audit_log_id
        # 调用 _apply_audit_event 获取 audit_id，供后续业务分支继续处理。
        audit_id = await _apply_audit_event(session, event)
        # 调用 _complete_audit_event 完成当前阶段的外部交互或状态处理。
        _complete_audit_event(event, audit_id)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return audit_id


# 业务意图：Persist masked audit intents in the caller's database transaction.
class AuditService:
    """Persist masked audit intents in the caller's database transaction."""

    # 业务意图：Add one durable outbox row, joining an outer transaction when present.
    @staticmethod
    async def log(
        db: AsyncSession,
        *,
        user_id: int | None = None,
        action: str,
        target_type: str | None = None,
        target_id: int | None = None,
        detail: dict | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        enterprise_id: int | None = None,
        response_status: int | None = None,
        response_time_ms: int | None = None,
        trace_id: str | None = None,
        is_privileged: bool | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        action_detail: str | None = None,
        comment: str | None = None,
    ) -> str:
        """Add one durable outbox row, joining an outer transaction when present."""

        # 根据 not trace_id 选择对应业务分支。
        if not trace_id:
            # 准备 trace_id，作为当前流程的中间状态或输出数据。
            trace_id = get_trace_id() or None
        # 根据 is_privileged is None and user_id 选择对应业务分支。
        if is_privileged is None and user_id:
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            with db.no_autoflush:
                # 调用 get 获取 user，供后续业务分支继续处理。
                user = await db.get(User, user_id)
                # 根据 user and (not user.is_employee()) 选择对应业务分支。
                if user and not user.is_employee():
                    # 准备 is_privileged，作为当前流程的中间状态或输出数据。
                    is_privileged = True
        # 准备 masked_detail，作为当前流程的中间状态或输出数据。
        masked_detail = mask_sensitive_fields(detail) if detail else None
        # 准备 event_id，作为当前流程的中间状态或输出数据。
        event_id = uuid4().hex
        # 调用 _now 获取 created_at，供后续业务分支继续处理。
        created_at = _now()
        # 准备 payload，作为当前流程的中间状态或输出数据。
        payload = {
            "user_id": user_id,
            "action": action,
            "target_type": target_type,
            "target_id": target_id,
            "detail": masked_detail,
            "masked_detail": masked_detail,
            "ip_address": ip_address,
            "user_agent": user_agent,
            "enterprise_id": enterprise_id,
            "response_status": response_status,
            "response_time_ms": response_time_ms,
            "trace_id": trace_id,
            "is_privileged": bool(is_privileged),
            "resource_type": resource_type,
            "resource_id": resource_id,
            "action_detail": action_detail,
            "comment": comment,
        }
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(
            AuditOutboxEvent(
                event_id=event_id,
                enterprise_id=enterprise_id,
                payload_version=AUDIT_PAYLOAD_VERSION,
                payload=payload,
                available_at=created_at,
                created_at=created_at,
                updated_at=created_at,
                publish_attempts=0,
                version=1,
            )
        )
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        # Completion logging occurs after transaction cleanup, so a flushed intent is never logged as committed early.
        from app.core.request_logging import bind_request

        # 调用 bind_request 完成 log 此阶段的边界操作
        bind_request(
            action=action,
            user_id=user_id,
            enterprise_id=enterprise_id,
            resource_type=target_type,
            resource_id=target_id,
            stage="mutation",
        )
        # 将 event_id 交还调用方，作为 log 的处理结果
        return event_id

    # 业务意图：Recompute and validate the selected active audit hash chain.
    @staticmethod
    async def verify_chain_integrity(
        db: AsyncSession,
        enterprise_id: int | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> dict:
        """Recompute and validate the selected active audit hash chain."""

        # 复用共享边界 app.utils.hash_utils，避免在本模块复制其规则
        from app.utils.hash_utils import verify_chain_integrity as verify

        # 调用 order_by 获取 statement，供后续业务分支继续处理。
        statement = select(AuditLog).order_by(AuditLog.id.asc())
        # 根据 enterprise_id is None 选择对应业务分支。
        if enterprise_id is None:
            # 调用 where 获取 statement，供后续业务分支继续处理。
            statement = statement.where(AuditLog.enterprise_id.is_(None))
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 where 获取 statement，供后续业务分支继续处理。
            statement = statement.where(AuditLog.enterprise_id == enterprise_id)
        # 根据 start_date 选择对应业务分支。
        if start_date:
            # 调用 where 获取 statement，供后续业务分支继续处理。
            statement = statement.where(AuditLog.created_at >= start_date)
        # 根据 end_date 选择对应业务分支。
        if end_date:
            # 调用 where 获取 statement，供后续业务分支继续处理。
            statement = statement.where(AuditLog.created_at <= end_date)
        # 调用 all 获取 logs，供后续业务分支继续处理。
        logs = (await db.execute(statement)).scalars().all()
        # 调用 verify 获取 (is_valid, _first_broken_index, errors)，供后续业务分支继续处理。
        is_valid, _first_broken_index, errors = verify(logs)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "valid": is_valid,
            "total": len(logs),
            "broken_at": [
                error["log_id"]
                for error in errors
                if error["error"] in {"hash_mismatch", "unsupported_hash_version", "invalid_hash_payload"}
            ],
            "details": errors,
        }


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "AuditService",
    "run_audit_outbox_pass",
    "write_audit_outbox_event",
]
