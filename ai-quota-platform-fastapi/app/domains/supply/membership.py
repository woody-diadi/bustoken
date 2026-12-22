"""将供应商账户加入路由池前执行事务内 scope、成本和审批前置校验。"""

# 模块说明：实现 membership 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime 依赖，使 membership 使用标准接口完成其职责
from datetime import UTC, datetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import ProviderAccountCostVersion

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountPool, AccountPoolMembership, ProviderAccount


# 业务意图：路由池成员关系或其前置条件不满足。
class PoolMembershipError(RuntimeError):
    """路由池成员关系或其前置条件不满足。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "pool_membership_invalid"
    # 准备 status_code，作为当前流程的中间状态或输出数据。
    status_code = 409


# 业务意图：系统级零成本账户缺少完整审批事实。
class SystemZeroCostApprovalRequired(PoolMembershipError):
    """系统级零成本账户缺少完整审批事实。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "system_zero_cost_approval_required"


# 业务意图：企业账户缺少有效的非零成本版本。
class EnterpriseCostPrecheckFailed(PoolMembershipError):
    """企业账户缺少有效的非零成本版本。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "enterprise_provider_cost_version_required"


# 业务意图：将带时区时间转换为数据库使用的 UTC naive 时间。
def _db_time(value: datetime) -> datetime:
    """将带时区时间转换为数据库使用的 UTC naive 时间。"""

    # 无时区时间无法证明其业务时区，不能在成本生效窗口判断中静默解释。
    if value.tzinfo is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("membership time must be timezone-aware")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.astimezone(UTC).replace(tzinfo=None)


# 业务意图：校验供应商归属、系统审批或企业成本版本，并在调用方事务中插入成员关系。
async def add_account_to_pool(
    session: AsyncSession,
    *,
    pool: AccountPool,
    account: ProviderAccount,
    at: datetime,
    priority_override: int | None = None,
    weight_override=None,
) -> AccountPoolMembership:
    """校验供应商归属、系统审批或企业成本版本，并在调用方事务中插入成员关系。

    系统账户必须具备完整零成本审批四元组；企业账户必须命中 at 时刻有效且非
    zero_cost 的成本版本。函数只 flush，不提交事务。
    """

    # 池和账户必须属于同一 scope 且指向同一 provider，否则成员关系会跨资源串联。
    if pool.scope_key != account.scope_key or pool.provider_id != account.provider_id:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise PoolMembershipError("pool and account scope/provider do not match")
    # system 账户没有企业成本版本，改用四项零成本审批事实作为放行条件。
    if account.scope == "system":
        # 准备 approval，作为当前流程的中间状态或输出数据。
        approval = (
            account.system_zero_cost_approved_by_user_id,
            account.system_zero_cost_approved_at,
            account.system_zero_cost_reason,
            account.system_zero_cost_purpose,
        )
        # 任一审批字段缺失或空字符串都表示审批事实不完整，不能加入可路由池。
        if any(value is None or value == "" for value in approval):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SystemZeroCostApprovalRequired()
    # 根据 account.scope == 'enterprise' 选择对应业务分支。
    elif account.scope == "enterprise":
        # enterprise 账户按 at 查询锁定当前有效成本版本，避免并发变更成本口径。
        at_db = _db_time(at)
        # 调用 execute 获取 cost_result，供后续业务分支继续处理。
        cost_result = await session.execute(
            select(ProviderAccountCostVersion)
            .where(
                ProviderAccountCostVersion.enterprise_id == account.enterprise_id,
                ProviderAccountCostVersion.provider_account_id == account.id,
                ProviderAccountCostVersion.status == "active",
                ProviderAccountCostVersion.effective_from <= at_db,
                (ProviderAccountCostVersion.effective_to.is_(None) | (ProviderAccountCostVersion.effective_to > at_db)),
            )
            .with_for_update()
        )
        # 调用 scalar_one_or_none 获取 cost_version，供后续业务分支继续处理。
        cost_version = cost_result.scalar_one_or_none()
        # 没有有效版本或命中 zero_cost 都不能满足企业账户的成本前置条件。
        if cost_version is None or cost_version.cost_mode == "zero_cost":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise EnterpriseCostPrecheckFailed()
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 除 system/enterprise 外的 scope 没有定义成本和归属语义，拒绝继续写入。
        raise PoolMembershipError("provider account scope is invalid")
    # 调用 AccountPoolMembership 获取 membership，供后续业务分支继续处理。
    membership = AccountPoolMembership(
        enterprise_id=account.enterprise_id,
        scope=account.scope,
        scope_key=account.scope_key,
        pool_id=pool.id,
        provider_id=pool.provider_id,
        account_id=account.id,
        priority_override=priority_override,
        weight_override=weight_override,
        enabled=True,
    )
    # 调用 add 完成当前阶段的外部交互或状态处理。
    session.add(membership)
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await session.flush()
    # flush 只把成员关系写入当前事务并回填字段；提交/回滚由调用方负责。
    return membership


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "EnterpriseCostPrecheckFailed",
    "PoolMembershipError",
    "SystemZeroCostApprovalRequired",
    "add_account_to_pool",
]
