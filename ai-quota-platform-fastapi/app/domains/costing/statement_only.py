"""Resolve statement-only ownership from frozen usage or an explicitly scoped contract."""

# Official bill confirmation must not borrow another tenant's, account's or period's cost version.
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import ProviderAttempt, UsageRecord

# 复用共享边界 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import CostingError, CostVersionSnapshot, as_utc

# 复用共享边界 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import ProviderAccountCostVersion, ReconciliationBatch

# 复用共享边界 app.domains.costing.repository，避免在本模块复制其规则
from app.domains.costing.repository import _version

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderAccount


async def statement_only_version(
    db: AsyncSession,
    batch: ReconciliationBatch,
    *,
    usage_id: int | None,
    version_id: int | None = None,
) -> CostVersionSnapshot:
    """Resolve a frozen request version, or a contract covering an unallocated account bill."""
    # 逐笔和整账入口都核对供应商归属，账号级未分配账单不能跳过租户边界。
    account = await db.scalar(
        select(ProviderAccount.id)
        .where(
            ProviderAccount.id == batch.account_id,
            ProviderAccount.enterprise_id == batch.enterprise_id,
            ProviderAccount.provider_id == batch.provider_id,
        )
        .with_for_update()
    )
    # 用 account 守住此处前置约束，不满足合法路径时立即拒绝继续
    if account is None:
        # 终止 statement_only_version 此条失败路径，将异常交给调用方决定后续处理
        raise CostingError("statement_batch_account_mismatch")
    # Request allocation always trusts the attempt's dispatch binding, never a client-supplied version override.
    dispatch_at = None
    # 依据 usage_id 区分处理路径，保证 statement_only_version 只执行适用分支
    if usage_id is not None:
        # 经 Await.one_or_none 取得 row，供 statement_only_version 后续步骤使用
        row = (
            await db.execute(
                select(UsageRecord, ProviderAttempt)
                .join(
                    ProviderAttempt,
                    (ProviderAttempt.id == UsageRecord.provider_attempt_id)
                    & (ProviderAttempt.enterprise_id == UsageRecord.enterprise_id),
                )
                .where(
                    UsageRecord.id == usage_id,
                    UsageRecord.enterprise_id == batch.enterprise_id,
                    UsageRecord.provider_account_id == batch.account_id,
                    ProviderAttempt.account_id == batch.account_id,
                    ProviderAttempt.provider_id == batch.provider_id,
                    ProviderAttempt.dispatch_started_at >= batch.period_start,
                    ProviderAttempt.dispatch_started_at < batch.period_end,
                    UsageRecord.accounting_kind.in_(("usage", "replacement")),
                )
            )
        ).one_or_none()
        # 用 row 守住此处前置约束，不满足合法路径时立即拒绝继续
        if row is None:
            # 终止 statement_only_version 此条失败路径，将异常交给调用方决定后续处理
            raise CostingError("reconciliation_accrual_scope_mismatch")
        # 保存 (_, attempt) 的阶段状态，供 statement_only_version 后续判断与输出复用
        _, attempt = row
        # 为 statement_only_version 固定 (version_id, dispatch_at) 的成员与顺序，后续处理以此集合为边界
        version_id, dispatch_at = attempt.cost_version_id_at_dispatch, attempt.dispatch_started_at
    # Version rows are immutable after activation; lock them while reviewing and applying the bill.
    version = await db.scalar(
        select(ProviderAccountCostVersion)
        .where(
            ProviderAccountCostVersion.id == version_id,
            ProviderAccountCostVersion.enterprise_id == batch.enterprise_id,
            ProviderAccountCostVersion.provider_account_id == batch.account_id,
            ProviderAccountCostVersion.status.in_(("active", "retired")),
            ProviderAccountCostVersion.cost_mode == "payg",
            ProviderAccountCostVersion.pricing_strategy == "statement_only",
        )
        .with_for_update()
    )
    # 用 version 守住此处前置约束，不满足合法路径时立即拒绝继续
    if version is None:
        # 终止 statement_only_version 此条失败路径，将异常交给调用方决定后续处理
        raise CostingError("reconciliation_cost_version_mismatch")
    # An account-level bill needs a version covering the whole period; a request needs its dispatch instant.
    start = as_utc(dispatch_at or batch.period_start)
    # 保存 end 的阶段状态，供 statement_only_version 后续判断与输出复用
    end = as_utc(batch.period_end) if dispatch_at is None else start
    # 用 start、as_utc、version.effective_from、version.effective_to、dispatc… 守住此处前置约束，不满足合法路径时立即拒绝继续
    if as_utc(version.effective_from) > start or (
        version.effective_to is not None
        and (as_utc(version.effective_to) < end if dispatch_at is None else as_utc(version.effective_to) <= end)
    ):
        # 终止 statement_only_version 此条失败路径，将异常交给调用方决定后续处理
        raise CostingError("reconciliation_cost_version_mismatch")
    # 将 _version、version 交还调用方，作为 statement_only_version 的处理结果
    return _version(version)
