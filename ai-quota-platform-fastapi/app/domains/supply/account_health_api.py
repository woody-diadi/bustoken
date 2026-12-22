"""Read and edit one health policy for the authenticated enterprise."""

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, HTTPException, Query

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import success

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.domains.platform.permission_catalog，避免在本模块复制其规则
from app.domains.platform.permission_catalog import role_has_capability

# 复用共享边界 app.domains.platform.services.audit_service，避免在本模块复制其规则
from app.domains.platform.services.audit_service import AuditService

# 复用共享边界 app.domains.supply.account_health_policy，避免在本模块复制其规则
from app.domains.supply.account_health_policy import (
    CONFIG_KEY,
    HealthPolicy,
    HealthPolicyWrite,
    initial_settings,
    policy_from_config,
)

# 复用共享边界 app.domains.supply.api_support，避免在本模块复制其规则
from app.domains.supply.api_support import _enterprise_id


# 经 APIRouter 取得 router，供 account_health_api 后续步骤使用
router = APIRouter(prefix="/api/v1/account-health-policy", tags=["Account health policy"])


# 定义异步函数 _enterprise，接收 db, actor, requested, write
async def _enterprise(db, actor, requested, *, write=False):
    # 用 write、actor.role、role_has_capability 守住此处前置约束，不满足合法路径时立即拒绝继续
    if (write and not role_has_capability(actor.role, "supply:manage")) or (
        not write
        and actor.role not in {"admin", "enterprise_owner", "finance_admin", "operations_admin", "department_admin"}
    ):
        # 终止 _enterprise 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(403, "permission_denied")
    # 经 _enterprise_id 取得 owner，供 _enterprise 后续步骤使用
    owner = _enterprise_id(actor, requested)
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
    except ValueError:
        # 终止 _read 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(409, "account_health_policy_invalid") from None


# 定义函数 _view，接收 enterprise_id, policy
def _view(enterprise_id, policy):
    # 将 enterprise_id、policy、policy.version、policy.model_dump… 交还调用方，作为 _view 的处理结果
    return {
        "enterprise_id": enterprise_id,
        "configured": policy is not None,
        "version": policy.version if policy else 0,
        "settings": policy.model_dump(exclude={"version"}) if policy else initial_settings().model_dump(),
    }


# 定义异步函数 get_account_health_policy，接收 enterprise_id, db, current_user
@router.get("")
async def get_account_health_policy(
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # 异步调用完成后保留 enterprise，供 get_account_health_policy 后续步骤使用
    enterprise = await _enterprise(db, current_user, enterprise_id)
    # 将 success、_view、enterprise.id、_read、enterprise.config 交还调用方，作为 get_account_health_policy 的处理结果
    return success(data=_view(enterprise.id, _read(enterprise.config)))


# 定义异步函数 save_account_health_policy，接收 body, enterprise_id, db, current_user
@router.put("")
async def save_account_health_policy(
    body: HealthPolicyWrite,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # 异步调用完成后保留 enterprise，供 save_account_health_policy 后续步骤使用
    enterprise = await _enterprise(db, current_user, enterprise_id, write=True)
    # 保存 before 的本次读取快照，后续校验以同一份输入为准
    before = _read(enterprise.config)
    # 保存 version 的阶段状态，供 save_account_health_policy 后续判断与输出复用
    version = before.version if before else 0
    # 用 body.expected_version、version 守住此处前置约束，不满足合法路径时立即拒绝继续
    if body.expected_version != version:
        # 终止 save_account_health_policy 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(409, "account_health_policy_version_conflict")
    # Do not reset cooldowns for an unchanged save.
    if before and body.settings.model_dump() == before.model_dump(exclude={"version"}):
        # 将 success、_view、enterprise.id、before 交还调用方，作为 save_account_health_policy 的处理结果
        return success(data=_view(enterprise.id, before))
    # 经 HealthPolicy 取得 after，供 save_account_health_policy 后续步骤使用
    after = HealthPolicy(version=version + 1, **body.settings.model_dump())
    # 为 save_account_health_policy 固定 enterprise.config 的成员与顺序，后续处理以此集合为边界
    enterprise.config = {**(enterprise.config or {}), CONFIG_KEY: after.model_dump()}
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 AuditService.log 完成 save_account_health_policy 此阶段的边界操作
        await AuditService.log(
            db,
            user_id=current_user.id,
            enterprise_id=enterprise.id,
            action="account_health_policy.update",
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
        # 终止 save_account_health_policy 此条失败路径，将异常交给调用方决定后续处理
        raise
    # 将 success、_view、enterprise.id、after 交还调用方，作为 save_account_health_policy 的处理结果
    return success(data=_view(enterprise.id, after))
