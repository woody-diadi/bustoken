"""Transactional, resumable OA offboarding over the existing key lifecycle."""

# Event locks and decimal progress belong to the domain, while HTTP owns commit/rollback.
from decimal import Decimal

# 装配 Any 依赖，使 oa_offboarding 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import and_, or_, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects.mysql import insert

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import GovernanceError, payload_hash

# 复用共享边界 app.domains.governance.key_lifecycle，避免在本模块复制其规则
from app.domains.governance.key_lifecycle import AccessKeyRevocationDraining

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import AccessKey, AccessKeyIssuance

# 复用共享边界 app.domains.governance.project_quota，避免在本模块复制其规则
from app.domains.governance.project_quota import reclaim_access_key

# 复用共享边界 app.domains.platform.models.oa_offboard_log，避免在本模块复制其规则
from app.domains.platform.models.oa_offboard_log import OAOffboardLog

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.utils.serialization，避免在本模块复制其规则
from app.utils.serialization import json_value


async def _event(db: AsyncSession, *, enterprise_id: int, payload: dict[str, Any], source_ip: str) -> OAOffboardLog:
    """Serialize same-tenant event claims, including concurrent first notifications."""
    # A no-op MySQL upsert takes the unique event's write lock without resetting prior progress.
    # Unlike select-then-insert, two first deliveries cannot both start refunds or collide at commit.
    digest = payload_hash(payload)
    # 经 insert(…).values 取得 candidate，供 _event 后续步骤使用
    candidate = insert(OAOffboardLog).values(
        enterprise_id=enterprise_id,
        event_id=payload["event_id"],
        email=payload.get("email"),
        employee_no=payload.get("employee_no"),
        dept_code=payload.get("dept_code"),
        reason=payload.get("reason"),
        status="draining",
        released_quota=0,
        keys_disabled=0,
        detail={"request_fields": sorted(payload), "payload_hash": digest},
        source_ip=source_ip,
    )
    # 等待 db.execute 完成 _event 此阶段的边界操作
    await db.execute(candidate.on_duplicate_key_update(id=OAOffboardLog.id))
    # Locking reads see the latest committed event even after a prior repeatable-read config lookup.
    log = await db.scalar(
        select(OAOffboardLog)
        .where(OAOffboardLog.enterprise_id == enterprise_id, OAOffboardLog.event_id == payload["event_id"])
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    # 核对 log 满足 _event 的预期契约
    assert log is not None
    # Every current event binds all parsed content, including terminal replays.
    prior_hash = (log.detail or {}).get("payload_hash")
    # 用 log.email、prior_hash、digest、payload.get 守住此处前置约束，不满足合法路径时立即拒绝继续
    if log.email != payload.get("email") or prior_hash != digest:
        # 终止 _event 此条失败路径，将异常交给调用方决定后续处理
        raise GovernanceError("OA_EVENT_CONFLICT", "OA event content changed", status_code=409)
    # 将 log 交还调用方，作为 _event 的处理结果
    return log


async def process_offboard(
    db: AsyncSession, *, enterprise_id: int, payload: dict[str, Any], source_ip: str
) -> OAOffboardLog:
    """Advance one authenticated event; the caller commits only valid domain outcomes."""
    # Terminal events stay idempotent; only durable draining events are resumed.
    log = await _event(db, enterprise_id=enterprise_id, payload=payload, source_ip=source_ip)
    # 根据 log.status 识别可提前完成的路径，避免继续执行后续步骤
    if log.status != "draining":
        # 将 log 交还调用方，作为 process_offboard 的处理结果
        return log
    # 经 dict 取得 detail，供 process_offboard 后续步骤使用
    detail = dict(log.detail or {})
    # First delivery resolves the employee once. Retries use the recorded identity, never a reused email.
    if "completion_status" not in detail:
        # 保存 user 的阶段状态，供 process_offboard 后续判断与输出复用
        # Resolve within this enterprise only. Never fall back to email on a supplied, conflicting number.
        email = (log.email or "").strip()
        employee_no = (log.employee_no or "").strip()
        user = (
            await db.scalar(
                select(User)
                .where(User.enterprise_id == enterprise_id, User.email == email, User.deleted_at.is_(None))
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if email
            else None
        )
        if user is None:
            log.status = "user_not_found"
            return log
        if employee_no and employee_no != (user.employee_no or "").strip():
            log.status = "identity_conflict"
            return log
        log.user_id = user.id
        # 保存 detail['completion_status'] 的阶段状态，供 process_offboard 后续判断与输出复用
        detail["completion_status"] = "already_disabled" if not user.is_active else "success"
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 异步调用完成后保留 user，供 process_offboard 后续步骤使用
        user = await db.scalar(
            select(User).where(User.enterprise_id == enterprise_id, User.id == log.user_id).with_for_update()
        )
        # 用 user 守住此处前置约束，不满足合法路径时立即拒绝继续
        if user is None:
            # A missing pinned employee is a genuine inconsistency, not a completed offboarding.
            raise GovernanceError("OA_OFFBOARD_USER_MISSING", "OA event employee is missing", status_code=409)
    # Persist disabling together with all keys' valid drain/refund outcomes in the caller's transaction.
    if user.is_active:
        user.auth_version = (user.auth_version or 0) + 1
        user.is_active = False
    # 为 released 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
    released = Decimal(detail.get("released_quota_eq", "0"))
    # 保存 completed 的阶段状态，供 process_offboard 后续判断与输出复用
    completed = log.keys_disabled or 0
    # 保存 waiting 的阶段状态，供 process_offboard 后续判断与输出复用
    waiting = 0
    # 保存 cursor 的阶段状态，供 process_offboard 后续判断与输出复用
    cursor = 0
    # Join issuance in the locking read: a snapshot subquery could see stale pending state on concurrent retries.
    while True:
        # Keyset pages bound materialization and preserve deterministic lock order across all employee keys.
        keys = list(
            (
                await db.scalars(
                    select(AccessKey)
                    .outerjoin(
                        AccessKeyIssuance,
                        and_(
                            AccessKeyIssuance.enterprise_id == enterprise_id,
                            AccessKeyIssuance.access_key_id == AccessKey.id,
                        ),
                    )
                    .where(
                        AccessKey.enterprise_id == enterprise_id,
                        AccessKey.owner_user_id == user.id,
                        AccessKey.id > cursor,
                        or_(
                            AccessKey.status.in_({"active", "disabled", "revoking"}),
                            and_(
                                AccessKey.status == "pending_claim",
                                or_(
                                    AccessKeyIssuance.id.is_(None),
                                    AccessKeyIssuance.status.not_in({"cancelled", "expired"}),
                                ),
                            ),
                        ),
                    )
                    .order_by(AccessKey.id)
                    .limit(min(settings.BULK_READ_BATCH_SIZE, 100))
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
            ).all()
        )
        # 依据 keys 区分处理路径，保证 process_offboard 只执行适用分支
        if not keys:
            # 结束当前循环，继续执行循环后的步骤
            break
        # 逐轮处理 keys，使 process_offboard 按声明的范围推进
        for key in keys:
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # The persisted event ID keeps refund keys stable and below the ledger limit for 128-character OA IDs.
                released += await reclaim_access_key(
                    db, key=key, idempotency_key=f"oa-offboard:{enterprise_id}:{log.id}:key:{key.id}"
                )
            # 捕获此处列出的异常，按该分支的规则处理失败
            except AccessKeyRevocationDraining:
                # Only the typed successful drain may survive; ordinary failures abort the whole attempt.
                waiting += 1
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # Finished keys no longer match the next retry, so even zero refunds count exactly once.
                completed += 1
        # 保存 cursor 的阶段状态，供 process_offboard 后续判断与输出复用
        cursor = keys[-1].id
    # Both log columns retain exact amounts; keep durable retry progress in the shared JSON wire format.
    detail.update(released_quota_eq=json_value(released), pending_keys=waiting)
    # 保存 log.detail 的阶段状态，供 process_offboard 后续判断与输出复用
    log.detail = detail
    # 保存 log.keys_disabled 的阶段状态，供 process_offboard 后续判断与输出复用
    log.keys_disabled = completed
    # 保存 log.released_quota 的阶段状态，供 process_offboard 后续判断与输出复用
    log.released_quota = released
    # 保存 log.status 的阶段状态，供 process_offboard 后续判断与输出复用
    log.status = "draining" if waiting else detail["completion_status"]
    # 将 log 交还调用方，作为 process_offboard 的处理结果
    return log
