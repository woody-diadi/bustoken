"""Audited, version-fenced requeue of permanent settlement responsibilities.

This service never changes usage evidence, amounts, balances or completed work.
It is exposed only to an authorized local maintenance operator, not an HTTP route.
"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime 依赖，使 settlement_maintenance 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Any 依赖，使 settlement_maintenance 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import GatewayStateError

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt

# 复用共享边界 app.domains.accounting.request_locks，避免在本模块复制其规则
from app.domains.accounting.request_locks import attempt_row, request_row

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.domains.platform.services.audit_service，避免在本模块复制其规则
from app.domains.platform.services.audit_service import AuditService

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import db_datetime


# 保存 RETRY_AUTHORIZATIONS 的阶段状态，供 settlement_maintenance 后续判断与输出复用
RETRY_AUTHORIZATIONS = "settlement_retry_authorizations"


def attempt_limit(request: GatewayRequest, attempt: ProviderAttempt) -> int:
    """Retain monotonic attempt generations while an audited operator grants one finite retry budget."""
    # 保存 authorizations 的阶段状态，供 attempt_limit 后续判断与输出复用
    authorizations = (request.estimate_snapshot or {}).get(RETRY_AUTHORIZATIONS) or {}
    # 保存 entry 的阶段状态，供 attempt_limit 后续判断与输出复用
    entry = authorizations.get(str(attempt.id)) if isinstance(authorizations, dict) else None
    # 根据 entry 识别可提前完成的路径，避免继续执行后续步骤
    if entry is None:
        # 将 settings.GATEWAY_SETTLEMENT_MAX_ATTEMPTS 交还调用方，作为 attempt_limit 的处理结果
        return settings.GATEWAY_SETTLEMENT_MAX_ATTEMPTS
    # 保存 limit 的阶段状态，供 attempt_limit 后续判断与输出复用
    limit = entry.get("attempt_limit") if isinstance(entry, dict) else None
    # 用 int、limit、type、entry.get 守住此处前置约束，不满足合法路径时立即拒绝继续
    if type(limit) is not int or limit <= 0 or not entry.get("audit_event_id"):
        # 终止 attempt_limit 此条失败路径，将异常交给调用方决定后续处理
        raise GatewayStateError("settlement_retry_authorization_invalid")
    # 将 limit 交还调用方，作为 attempt_limit 的处理结果
    return limit


# 定义函数 _positive，接收 value, field
def _positive(value: int, field: str) -> None:
    # 用 int、value、type 守住此处前置约束，不满足合法路径时立即拒绝继续
    if type(value) is not int or value <= 0:
        # 终止 _positive 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError(f"{field} must be a positive integer")


# 定义函数 _view，接收 request, attempt
def _view(request: GatewayRequest, attempt: ProviderAttempt) -> dict[str, Any]:
    # 将 attempt.enterprise_id、attempt.id、attempt.request_id、a… 交还调用方，作为 _view 的处理结果
    return {
        "enterprise_id": attempt.enterprise_id,
        "attempt_id": attempt.id,
        "request_id": attempt.request_id,
        "attempt_no": attempt.attempt_no,
        "version": attempt.version,
        "request_status": request.status,
        "settlement_status": attempt.settlement_status,
        "settlement_attempts": attempt.settlement_attempts,
        "attempt_limit": attempt_limit(request, attempt),
        "last_error": attempt.settlement_last_error,
        "next_attempt_at": attempt.settlement_next_attempt_at.isoformat()
        if attempt.settlement_next_attempt_at
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else None,
        "trace_id": (request.estimate_snapshot or {}).get("trace_id") or None,
    }


# 定义异步函数 inspect_settlement，接收 sessions, enterprise_id, attempt_id
async def inspect_settlement(sessions: Any, *, enterprise_id: int, attempt_id: int) -> dict[str, Any]:
    # 调用 _positive 完成 inspect_settlement 此阶段的边界操作
    _positive(enterprise_id, "enterprise_id")
    # 调用 _positive 完成 inspect_settlement 此阶段的边界操作
    _positive(attempt_id, "attempt_id")
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as session:
        # 经 Await.one_or_none 取得 row，供 inspect_settlement 后续步骤使用
        row = (
            await session.execute(
                select(GatewayRequest, ProviderAttempt)
                .join(
                    ProviderAttempt,
                    (ProviderAttempt.enterprise_id == GatewayRequest.enterprise_id)
                    & (ProviderAttempt.request_id == GatewayRequest.request_id),
                )
                .where(ProviderAttempt.enterprise_id == enterprise_id, ProviderAttempt.id == attempt_id)
            )
        ).one_or_none()
        # 用 row 守住此处前置约束，不满足合法路径时立即拒绝继续
        if row is None:
            # 终止 inspect_settlement 此条失败路径，将异常交给调用方决定后续处理
            raise GatewayStateError("settlement_attempt_not_found", status_code=404)
        # 将 _view、row 交还调用方，作为 inspect_settlement 的处理结果
        return _view(*row)


# 定义异步函数 list_permanent_settlements，接收 sessions, enterprise_id, limit, after_attempt_id
async def list_permanent_settlements(
    sessions: Any, *, enterprise_id: int, limit: int = 50, after_attempt_id: int = 0
) -> list[dict[str, Any]]:
    # 调用 _positive 完成 list_permanent_settlements 此阶段的边界操作
    _positive(enterprise_id, "enterprise_id")
    # 用 int、after_attempt_id、type、limit 守住此处前置约束，不满足合法路径时立即拒绝继续
    if type(limit) is not int or not 1 <= limit <= 100 or type(after_attempt_id) is not int or after_attempt_id < 0:
        # 终止 list_permanent_settlements 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("limit must be 1..100 and after_attempt_id nonnegative")
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as session:
        # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
        rows = (
            await session.execute(
                select(GatewayRequest, ProviderAttempt)
                .join(
                    ProviderAttempt,
                    (ProviderAttempt.enterprise_id == GatewayRequest.enterprise_id)
                    & (ProviderAttempt.request_id == GatewayRequest.request_id),
                )
                .where(
                    ProviderAttempt.enterprise_id == enterprise_id,
                    ProviderAttempt.id > after_attempt_id,
                    ProviderAttempt.settlement_status == "permanent",
                    GatewayRequest.status == "accounting_pending",
                )
                .order_by(ProviderAttempt.id)
                .limit(limit)
            )
        ).all()
        # 将 _view、row、rows 交还调用方，作为 list_permanent_settlements 的处理结果
        return [_view(*row) for row in rows]


# 定义异步函数 retry_permanent_settlement，接收 sessions, enterprise_id, attempt_id, expected_version,…
async def retry_permanent_settlement(
    sessions: Any,
    *,
    enterprise_id: int,
    attempt_id: int,
    expected_version: int,
    actor_user_id: int,
    operator: str,
    reason: str,
    at: datetime | None = None,
) -> dict[str, Any]:
    # 逐轮处理 enterprise_id、attempt_id、expected_version、actor_user_id，使 retry_permanent_settlement 按声明的范围推进
    for field, value in (
        ("enterprise_id", enterprise_id),
        ("attempt_id", attempt_id),
        ("expected_version", expected_version),
        ("actor_user_id", actor_user_id),
    ):
        # 调用 _positive 完成 retry_permanent_settlement 此阶段的边界操作
        _positive(value, field)
    # 用 isinstance、reason、str、len、reason.strip 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 512:
        # 终止 retry_permanent_settlement 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("reason must contain 1..512 characters")
    # 用 isinstance、operator、str、len、operator.strip 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(operator, str) or not 1 <= len(operator.strip()) <= 128:
        # 终止 retry_permanent_settlement 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("operator must contain 1..128 characters")
    # Discovery ends before locks: do not acquire the attempt before the request mutex.
    async with sessions() as session:
        # 经 Await.one_or_none 取得 identity，供 retry_permanent_settlement 后续步骤使用
        identity = (
            await session.execute(
                select(ProviderAttempt.request_id, ProviderAttempt.attempt_no).where(
                    ProviderAttempt.enterprise_id == enterprise_id,
                    ProviderAttempt.id == attempt_id,
                )
            )
        ).one_or_none()
    # 用 identity 守住此处前置约束，不满足合法路径时立即拒绝继续
    if identity is None:
        # 终止 retry_permanent_settlement 此条失败路径，将异常交给调用方决定后续处理
        raise GatewayStateError("settlement_attempt_not_found", status_code=404)
    # 经 db_datetime 取得 now，供 retry_permanent_settlement 后续步骤使用
    now = db_datetime(at or datetime.now(UTC))
    # 将数据库操作限定在 sessions(), session.begin() 的生命周期内，由上下文完成退出处理
    async with sessions() as session, session.begin():
        # 经 Await.one_or_none 取得 actor，供 retry_permanent_settlement 后续步骤使用
        actor = (
            await session.execute(
                select(User.role, User.is_active).where(User.id == actor_user_id).with_for_update(read=True)
            )
        ).one_or_none()
        # 用 actor、actor.role、actor.is_active 守住此处前置约束，不满足合法路径时立即拒绝继续
        if actor is None or actor.role != "admin" or not actor.is_active:
            # 终止 retry_permanent_settlement 此条失败路径，将异常交给调用方决定后续处理
            raise GatewayStateError("settlement_maintenance_admin_required", status_code=403)
        # 异步调用完成后保留 request，供 retry_permanent_settlement 后续步骤使用
        request = await request_row(session, enterprise_id=enterprise_id, request_id=identity.request_id)
        # 用 request 守住此处前置约束，不满足合法路径时立即拒绝继续
        if request is None:
            # 终止 retry_permanent_settlement 此条失败路径，将异常交给调用方决定后续处理
            raise GatewayStateError("settlement_attempt_not_found", status_code=404)
        # 异步调用完成后保留 attempt，供 retry_permanent_settlement 后续步骤使用
        attempt = await attempt_row(
            session, enterprise_id=enterprise_id, request_id=identity.request_id, attempt_no=identity.attempt_no
        )
        # 用 attempt、attempt.id、attempt_id 守住此处前置约束，不满足合法路径时立即拒绝继续
        if attempt is None or attempt.id != attempt_id:
            # 终止 retry_permanent_settlement 此条失败路径，将异常交给调用方决定后续处理
            raise GatewayStateError("settlement_attempt_not_found", status_code=404)
        # 用 attempt.version、expected_version 守住此处前置约束，不满足合法路径时立即拒绝继续
        if attempt.version != expected_version:
            # 终止 retry_permanent_settlement 此条失败路径，将异常交给调用方决定后续处理
            raise GatewayStateError("settlement_maintenance_version_conflict", status_code=409)
        # 用 request.status、attempt.settlement_status、attempt.status、attempt.… 守住此处前置约束，不满足合法路径时立即拒绝继续
        if (
            request.status != "accounting_pending"
            or attempt.settlement_status != "permanent"
            or attempt.status not in {"succeeded", "partial"}
            or attempt.settlement_lease_until is not None
        ):
            # 终止 retry_permanent_settlement 此条失败路径，将异常交给调用方决定后续处理
            raise GatewayStateError("settlement_maintenance_not_permanent", status_code=409)
        # 经 _view 取得 before，供 retry_permanent_settlement 后续步骤使用
        before = _view(request, attempt)
        # 保存 new_limit 的阶段状态，供 retry_permanent_settlement 后续判断与输出复用
        new_limit = attempt.settlement_attempts + settings.GATEWAY_SETTLEMENT_MAX_ATTEMPTS
        # Audit intent joins this transaction. An audit insertion failure rolls the requeue back.
        event_id = await AuditService.log(
            session,
            user_id=actor_user_id,
            enterprise_id=enterprise_id,
            action="gateway.settlement.retry",
            target_type="provider_attempt",
            target_id=attempt_id,
            resource_type="gateway_settlement",
            resource_id=str(attempt_id),
            is_privileged=True,
            trace_id=(request.estimate_snapshot or {}).get("trace_id") or None,
            comment=reason.strip(),
            detail={
                "operator": operator.strip(),
                "reason": reason.strip(),
                "before": before,
                "after_version": expected_version + 1,
                "authorized_attempt_limit": new_limit,
            },
        )
        # 经 dict 取得 snapshot，供 retry_permanent_settlement 后续步骤使用
        snapshot = dict(request.estimate_snapshot or {})
        # 经 dict 取得 authorizations，供 retry_permanent_settlement 后续步骤使用
        authorizations = dict(snapshot.get(RETRY_AUTHORIZATIONS) or {})
        # 为 retry_permanent_settlement 固定 authorizations[str(attempt.id)] 的成员与顺序，后续处理以此集合为边界
        authorizations[str(attempt.id)] = {
            "attempt_limit": new_limit,
            "audit_event_id": event_id,
            "actor_user_id": actor_user_id,
            "authorized_at": now.isoformat(),
        }
        # 为 retry_permanent_settlement 固定 request.estimate_snapshot 的成员与顺序，后续处理以此集合为边界
        request.estimate_snapshot = {**snapshot, RETRY_AUTHORIZATIONS: authorizations}
        # 推进 request.version 的累计状态，让后续判定包含本轮处理结果
        request.version += 1
        # 保存 request.updated_at 的阶段状态，供 retry_permanent_settlement 后续判断与输出复用
        request.updated_at = now
        # 保存 attempt.settlement_status 的阶段状态，供 retry_permanent_settlement 后续判断与输出复用
        attempt.settlement_status = "retry"
        # 保存 attempt.settlement_next_attempt_at 的阶段状态，供 retry_permanent_settlement 后续判断与输出复用
        attempt.settlement_next_attempt_at = now
        # Keep cumulative attempt count and previous error for diagnosis; do not reset the fencing generation.
        attempt.version += 1
        # 保存 attempt.updated_at 的阶段状态，供 retry_permanent_settlement 后续判断与输出复用
        attempt.updated_at = now
        # 将 event_id、_view、request、attempt 交还调用方，作为 retry_permanent_settlement 的处理结果
        return {**_view(request, attempt), "audit_event_id": event_id}
