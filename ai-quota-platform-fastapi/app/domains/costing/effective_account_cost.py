"""Shared selection of the cost version effective for a provider account."""

# 模块说明：实现 effective_account_cost 的职责、边界和可观察行为。

# 装配 datetime 依赖，使 effective_account_cost 使用标准接口完成其职责
from datetime import datetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import or_, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import db_datetime

# 复用共享边界 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import ProviderAccountCostVersion


# 业务意图：Select the same current cost version for dispatch and configuration checks.
async def effective_account_cost(
    session: AsyncSession,
    *,
    enterprise_id: int,
    account_scope_key: str,
    account_id: int,
    at: datetime,
) -> tuple[ProviderAccountCostVersion | None, str]:
    """Select the same current cost version for dispatch and configuration checks."""
    # 根据 account_scope_key == 'system' 选择对应业务分支。
    if account_scope_key == "system":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None, "not_applicable"
    # 调用 scalar 获取 row，供后续业务分支继续处理。
    rows = (
        (
            await session.execute(
                select(ProviderAccountCostVersion)
                .where(
                    ProviderAccountCostVersion.enterprise_id == enterprise_id,
                    ProviderAccountCostVersion.provider_account_id == account_id,
                    ProviderAccountCostVersion.status == "active",
                    ProviderAccountCostVersion.effective_from <= db_datetime(at),
                    or_(
                        ProviderAccountCostVersion.effective_to.is_(None),
                        ProviderAccountCostVersion.effective_to > db_datetime(at),
                    ),
                )
                .order_by(ProviderAccountCostVersion.version_no.desc(), ProviderAccountCostVersion.id.desc())
                .limit(2)
            )
        )
        .scalars()
        .all()
    )
    if len(rows) != 1:
        return None, "missing"
    row = rows[0]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (row, "resolved") if row is not None else (None, "missing")
