"""Enterprise-owner overdraft settings, with version CAS and tenant isolation."""

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, HTTPException, Query

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Numeric, case, cast, func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.core.enterprise_scope，避免在本模块复制其规则
from app.core.enterprise_scope import EnterpriseScopeError, resolve_enterprise_scope

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import success

# 复用共享边界 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import ZERO, db_time, utc_now

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaAccount, QuotaBalanceProjection, QuotaCycle, QuotaReservation

# 复用共享边界 app.domains.governance.overdraft，避免在本模块复制其规则
from app.domains.governance.overdraft import (
    CONFIG_KEY,
    OverdraftPolicy,
    OverdraftPolicyWrite,
    account_view,
    freeze_policy,
    policy_from_config,
)

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.domains.platform.services.audit_service，避免在本模块复制其规则
from app.domains.platform.services.audit_service import AuditService


# 经 APIRouter 取得 router，供 overdraft_api 后续步骤使用
router = APIRouter(prefix="/api/v1/enterprise-overdraft-policy", tags=["Enterprise settings"])


# 定义异步函数 _enterprise，接收 db, actor, requested, write
async def _enterprise(db, actor, requested, *, write=False):
    # 用 actor.role 守住此处前置约束，不满足合法路径时立即拒绝继续
    if actor.role not in {"admin", "enterprise_owner"}:
        # 终止 _enterprise 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(403, "permission_denied")
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 resolve_enterprise_scope 取得 owner，供 _enterprise 后续步骤使用
        owner = resolve_enterprise_scope(actor, requested)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except EnterpriseScopeError as exc:
        # 终止 _enterprise 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(400 if exc.reason == "selection" else 403, f"enterprise_{exc.reason}") from exc
    # 经 select(…).where 取得 statement，供 _enterprise 后续步骤使用
    statement = select(Enterprise).where(Enterprise.id == owner)
    # 依据 write 区分处理路径，保证 _enterprise 只执行适用分支
    if write:
        # 经 statement.with_for_update(…).execution_options 取得 statement，供 _enterprise 后续步骤使用
        statement = statement.with_for_update().execution_options(populate_existing=True)
    # 异步调用完成后保留 row，供 _enterprise 后续步骤使用
    row = await db.scalar(statement)
    # 用 row 守住此处前置约束，不满足合法路径时立即拒绝继续
    if row is None:
        # 终止 _enterprise 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(404, "enterprise_not_found")
    # 将 row 交还调用方，作为 _enterprise 的处理结果
    return row


# 定义函数 _read，接收 config
def _read(config):
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将 policy_from_config、config 交还调用方，作为 _read 的处理结果
        return policy_from_config(config)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except ValueError as exc:
        # 终止 _read 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(409, "overdraft_policy_invalid") from exc


# 定义函数 _view，接收 enterprise_id, policy
def _view(enterprise_id, policy):
    # 生成 settings 的传输或持久化表示，保持边界上的数据形状明确
    settings = policy.model_dump(mode="json", exclude={"version"})
    # Decimal JSON may use exponents (e.g. 1E-8), which the settings form cannot
    # edit/save. Keep exact fixed-point strings at the public API boundary.
    for field in ("ratio", "max_quota_eq", "warning_ratio"):
        # 经 format 取得 settings[field]，供 _view 后续步骤使用
        settings[field] = format(getattr(policy, field), "f")
    # 将 enterprise_id、policy.version、settings 交还调用方，作为 _view 的处理结果
    return {
        "enterprise_id": enterprise_id,
        "version": policy.version,
        "settings": settings,
    }


# 定义异步函数 get_overdraft_policy，接收 enterprise_id, db, current_user
@router.get("")
async def get_overdraft_policy(
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # 异步调用完成后保留 enterprise，供 get_overdraft_policy 后续步骤使用
    enterprise = await _enterprise(db, current_user, enterprise_id)
    # 将 success、_view、enterprise.id、_read、enterprise.config 交还调用方，作为 get_overdraft_policy 的处理结果
    return success(data=_view(enterprise.id, _read(enterprise.config)))


# 定义异步函数 save_overdraft_policy，接收 body, enterprise_id, db, current_user
@router.put("")
async def save_overdraft_policy(
    body: OverdraftPolicyWrite,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # 异步调用完成后保留 enterprise，供 save_overdraft_policy 后续步骤使用
    enterprise = await _enterprise(db, current_user, enterprise_id, write=True)
    # 保存 before 的本次读取快照，后续校验以同一份输入为准
    before = _read(enterprise.config)
    # 用 body.expected_version、before.version 守住此处前置约束，不满足合法路径时立即拒绝继续
    if body.expected_version != before.version:
        # 终止 save_overdraft_policy 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(409, "overdraft_policy_version_conflict")
    # 经 OverdraftPolicy 取得 after，供 save_overdraft_policy 后续步骤使用
    after = OverdraftPolicy(version=before.version + 1, **body.settings.model_dump())
    # The fresh locked row preserves account health, branding and all other keys.
    enterprise.config = {**(enterprise.config or {}), CONFIG_KEY: after.model_dump(mode="json")}
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 AuditService.log 完成 save_overdraft_policy 此阶段的边界操作
        await AuditService.log(
            db,
            user_id=current_user.id,
            enterprise_id=enterprise.id,
            action="enterprise.overdraft.update",
            target_type="enterprise",
            target_id=enterprise.id,
            detail={"before": _view(enterprise.id, before), "after": _view(enterprise.id, after)},
            is_privileged=True,
        )
        # 提交事务，使本次数据库变更生效
        await db.commit()
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception:
        # 回滚事务，撤销尚未提交的数据库变更
        await db.rollback()
        # 终止 save_overdraft_policy 此条失败路径，将异常交给调用方决定后续处理
        raise
    # 将 success、_view、enterprise.id、after 交还调用方，作为 save_overdraft_policy 的处理结果
    return success(data=_view(enterprise.id, after))


# 定义异步函数 get_overdraft_accounts，接收 enterprise_id, after_id, limit, db, current_user
@router.get("/accounts")
async def get_overdraft_accounts(
    enterprise_id: int | None = Query(None, gt=0),
    after_id: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # 异步调用完成后保留 enterprise，供 get_overdraft_accounts 后续步骤使用
    enterprise = await _enterprise(db, current_user, enterprise_id)
    # 保存 policy 的本次读取快照，后续校验以同一份输入为准
    policy = _read(enterprise.config)
    # 经 list 取得 accounts，供 get_overdraft_accounts 后续步骤使用
    accounts = list(
        (
            await db.scalars(
                select(QuotaAccount)
                .where(
                    QuotaAccount.enterprise_id == enterprise.id,
                    QuotaAccount.scope_type == "access_key",
                    QuotaAccount.id > after_id,
                )
                .order_by(QuotaAccount.id)
                .limit(limit + 1)
            )
        ).all()
    )
    # 保存 has_more 的阶段状态，供 get_overdraft_accounts 后续判断与输出复用
    has_more = len(accounts) > limit
    # 保存 accounts 的阶段状态，供 get_overdraft_accounts 后续判断与输出复用
    accounts = accounts[:limit]
    # 按此处筛选与映射规则准备 ids，限定后续处理的数据范围
    ids = [account.id for account in accounts]
    # 按此处筛选与映射规则准备 projections，限定后续处理的数据范围
    projections = {
        row.quota_account_id: row
        for row in (
            await db.scalars(
                select(QuotaBalanceProjection).where(
                    QuotaBalanceProjection.enterprise_id == enterprise.id,
                    QuotaBalanceProjection.quota_account_id.in_(ids),
                )
            )
        ).all()
    }
    # 经 db_time 取得 now，供 get_overdraft_accounts 后续步骤使用
    now = db_time(utc_now())
    # 按此处筛选与映射规则准备 cycles，限定后续处理的数据范围
    cycles = {
        row.quota_account_id: row
        for row in (
            await db.scalars(
                select(QuotaCycle)
                .where(
                    QuotaCycle.enterprise_id == enterprise.id,
                    QuotaCycle.quota_account_id.in_(ids),
                    QuotaCycle.status == "active",
                    QuotaCycle.period_start <= now,
                    QuotaCycle.period_end > now,
                )
                .order_by(QuotaCycle.id)
            )
        ).all()
    }
    # 经 cast 取得 actual，供 get_overdraft_accounts 后续步骤使用
    actual = cast(QuotaReservation.estimate_snapshot["pending_actual_quota_eq"].as_string(), Numeric(28, 12))
    # 保存 outstanding 的阶段状态，供 get_overdraft_accounts 后续判断与输出复用
    outstanding = actual - QuotaReservation.settled_quota_eq
    # Aggregate inside SQL so a paused settlement worker cannot produce an
    # unbounded management response / Python list of individual reservations.
    pending = dict(
        (
            await db.execute(
                select(QuotaReservation.quota_account_id, func.sum(case((outstanding > ZERO, outstanding), else_=ZERO)))
                .where(
                    QuotaReservation.enterprise_id == enterprise.id,
                    QuotaReservation.quota_account_id.in_(ids),
                    QuotaReservation.status.in_({"active", "partially_settled"}),
                    QuotaReservation.estimate_snapshot["pending_settlement"].as_boolean().is_(True),
                )
                .group_by(QuotaReservation.quota_account_id)
            )
        ).all()
    )
    # 按此处筛选与映射规则准备 items，限定后续处理的数据范围
    items = [
        {
            "id": account.id,
            "name": account.name,
            "status": account.status,
            **account_view(projections.get(account.id), freeze_policy(policy, cycles.get(account.id), now=now)),
            "pending_settlement_quota_eq": format(pending.get(account.id, ZERO), "f"),
        }
        for account in accounts
    ]
    # 将 success、items、policy.version、has_more、accounts[索引].id 交还调用方，作为 get_overdraft_accounts 的处理结果
    return success(
        data={"items": items, "next_after_id": accounts[-1].id if has_more else None, "policy_version": policy.version}
    )
