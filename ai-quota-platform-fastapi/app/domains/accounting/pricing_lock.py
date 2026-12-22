"""Order pricing changes and admission without serializing independent tenants."""

# 装配 UTC, datetime 依赖，使 pricing_lock 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Literal 依赖，使 pricing_lock 使用标准接口完成其职责
from typing import Literal

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.accounting.valuation_models，避免在本模块复制其规则
from app.domains.accounting.valuation_models import QuotaEqValuationPolicy

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise


# 保存 PricingLockIntent 的阶段状态，供 pricing_lock 后续判断与输出复用
PricingLockIntent = Literal["admission", "draft", "publish"]


async def lock_pricing_configuration(
    session: AsyncSession,
    enterprise_id: int,
    *,
    publish: bool = False,
    intent: PricingLockIntent | None = None,
) -> datetime:
    """Central S then tenant S/X; bootstrap writers take central X from the start.

    ``publish`` remains compatible with existing callers. Draft and publication
    both serialize tenant changes, but neither excludes other tenants once the
    immutable base currency has been frozen. Central mutations take their own
    policy X lock before touching rates.
    """
    # 保存 intent 的阶段状态，供 lock_pricing_configuration 后续判断与输出复用
    intent = intent or ("publish" if publish else "admission")
    # 用 intent 守住此处前置约束，不满足合法路径时立即拒绝继续
    if intent not in {"admission", "draft", "publish"}:
        # 终止 lock_pricing_configuration 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("invalid pricing lock intent")
    # 保存 writing 的阶段状态，供 lock_pricing_configuration 后续判断与输出复用
    writing = intent != "admission"
    # 保存 exclusive_policy 的阶段状态，供 lock_pricing_configuration 后续判断与输出复用
    exclusive_policy = False
    # 依据 writing 区分处理路径，保证 lock_pricing_configuration 只执行适用分支
    if writing:
        # locked_at is monotonic. An old RR view can only cause a conservative
        # X lock; it cannot mistake an unfrozen policy for a frozen one. Do not
        # first acquire S: simultaneous first publications would deadlock on upgrade.
        locked_at = await session.scalar(select(QuotaEqValuationPolicy.locked_at).where(
            QuotaEqValuationPolicy.id == 1))
        # 保存 exclusive_policy 的阶段状态，供 lock_pricing_configuration 后续判断与输出复用
        exclusive_policy = locked_at is None
    # 等待 session.execute 完成 lock_pricing_configuration 此阶段的边界操作
    await session.execute(select(QuotaEqValuationPolicy).where(
        QuotaEqValuationPolicy.id == 1).with_for_update(read=not exclusive_policy)
        .execution_options(populate_existing=True))
    # 等待 session.execute 完成 lock_pricing_configuration 此阶段的边界操作
    await session.execute(select(Enterprise.id).where(
        Enterprise.id == enterprise_id).with_for_update(read=not writing))
    # 异步调用完成后保留 value，供 lock_pricing_configuration 后续步骤使用
    value = await session.scalar(select(func.utc_timestamp(6)))
    # 用 isinstance、value、datetime 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(value, datetime):
        # 终止 lock_pricing_configuration 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("pricing_server_time_unavailable")
    # 将 value.tzinfo、value.replace、value.astimezone、UTC 交还调用方，作为 lock_pricing_configuration 的处理结果
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
