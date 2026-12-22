"""Account-first locking for one atomic quota-cycle operation."""

# Explicit cycle bindings survive the discovery transaction without carrying ORM state.
from dataclasses import dataclass, field

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import or_, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.sql.elements import ColumnElement

# 复用共享边界 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import GovernanceError

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaAccount, QuotaBalanceProjection, QuotaCycle, QuotaCyclePolicy

# 复用共享边界 app.domains.governance.repository，避免在本模块复制其规则
from app.domains.governance.repository import SqlAlchemyGovernanceRepository


@dataclass(frozen=True)
class CycleLocation:
    """Immutable identity hints; financial rules are always read again under locks."""

    # These bindings must still match after the complete account set has been locked.
    enterprise_id: int
    # 固定 policy_id 的字段类型边界，供构造与后续校验保持一致
    policy_id: int
    # 固定 account_id 的字段类型边界，供构造与后续校验保持一致
    account_id: int
    # 固定 funding_account_id 的字段类型边界，供构造与后续校验保持一致
    funding_account_id: int | None
    # 保存 cycle_id 的阶段状态，供 cycle_locks 后续判断与输出复用
    cycle_id: int | None = None


@dataclass
class CycleLocks:
    """Current rows held by a single caller-owned write transaction."""

    # Reuse the acquired rows through create/process without another transaction boundary.
    location: CycleLocation
    # 固定 policy 的字段类型边界，供构造与后续校验保持一致
    policy: QuotaCyclePolicy
    # 固定 accounts 的字段类型边界，供构造与后续校验保持一致
    accounts: dict[int, QuotaAccount]
    # 固定 projections 的字段类型边界，供构造与后续校验保持一致
    projections: dict[int, QuotaBalanceProjection]
    # 经 field 取得 cycles，供 cycle_locks 后续步骤使用
    cycles: dict[int, QuotaCycle] = field(default_factory=dict)


async def discover_cycle(
    db: AsyncSession, *, enterprise_id: int, policy_id: int | None = None, cycle_id: int | None = None
) -> CycleLocation:
    """Locate a policy/cycle; the caller must end this read transaction before locking."""
    # Freeze cycle ownership first so a missing policy preserves the dependency error distinction.
    if cycle_id is not None:
        # 异步调用完成后保留 cycle_policy_id，供 discover_cycle 后续步骤使用
        cycle_policy_id = await db.scalar(
            select(QuotaCycle.policy_id).where(QuotaCycle.enterprise_id == enterprise_id, QuotaCycle.id == cycle_id)
        )
        # 用 cycle_policy_id 守住此处前置约束，不满足合法路径时立即拒绝继续
        if cycle_policy_id is None:
            # 终止 discover_cycle 此条失败路径，将异常交给调用方决定后续处理
            raise GovernanceError("quota_cycle_not_found", "quota cycle was not found", status_code=404)
        # 保存 policy_id 的阶段状态，供 discover_cycle 后续判断与输出复用
        policy_id = cycle_policy_id
    # All discovery columns are tenant-scoped scalar values, never ORM objects reused for financial decisions.
    row = (
        await db.execute(
            select(
                QuotaCyclePolicy.id, QuotaCyclePolicy.quota_account_id, QuotaCyclePolicy.funding_quota_account_id
            ).where(QuotaCyclePolicy.enterprise_id == enterprise_id, QuotaCyclePolicy.id == policy_id)
        )
    ).first()
    # 依据 row 区分处理路径，保证 discover_cycle 只执行适用分支
    if row is None:
        # 用 cycle_id 守住此处前置约束，不满足合法路径时立即拒绝继续
        if cycle_id is not None:
            # 终止 discover_cycle 此条失败路径，将异常交给调用方决定后续处理
            raise GovernanceError("quota_cycle_dependency_missing", "quota cycle dependency is missing")
        # 终止 discover_cycle 此条失败路径，将异常交给调用方决定后续处理
        raise GovernanceError("quota_cycle_policy_not_found", "quota cycle policy was not found", status_code=404)
    # 将 CycleLocation、enterprise_id、cycle_id、row 交还调用方，作为 discover_cycle 的处理结果
    return CycleLocation(enterprise_id, row[0], row[1], row[2], cycle_id)


async def lock_cycle_accounts(db: AsyncSession, location: CycleLocation) -> CycleLocks:
    """Acquire accounts/projections/policy in ledger order, then reject binding drift."""
    # The caller has ended discovery; no consistent read precedes this account guard.
    repository = SqlAlchemyGovernanceRepository(db)
    # 为 lock_cycle_accounts 固定 account_ids 的成员与顺序，后续处理以此集合为边界
    account_ids = [location.account_id]
    # 依据 location.funding_account_id 区分处理路径，保证 lock_cycle_accounts 只执行适用分支
    if location.funding_account_id is not None:
        # 通过 account_ids.append 维护 lock_cycle_accounts 的阶段集合，使后续成员处理基于最新状态
        account_ids.append(location.funding_account_id)
    # 按此处筛选与映射规则准备 accounts，限定后续处理的数据范围
    accounts = {row.id: row for row in await repository.accounts(location.enterprise_id, account_ids, lock=True)}
    # A fresh write transaction loads projections in the same account ordering.
    projections = {}
    # 逐轮处理 sorted、accounts，使 lock_cycle_accounts 按声明的范围推进
    for account_id in sorted(accounts):
        # 异步调用完成后保留 projection，供 lock_cycle_accounts 后续步骤使用
        projection = await repository.projection(location.enterprise_id, account_id, lock=True, create=True)
        # 核对 projection 满足 lock_cycle_accounts 的预期契约
        assert projection is not None
        # 保存 projections[account_id] 的阶段状态，供 lock_cycle_accounts 后续判断与输出复用
        projections[account_id] = projection
    # Read policy rules only after the entire financial guard; never chase a changed account.
    policy = await db.scalar(
        select(QuotaCyclePolicy)
        .where(QuotaCyclePolicy.enterprise_id == location.enterprise_id, QuotaCyclePolicy.id == location.policy_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    # 用 policy、location.account_id、accounts 守住此处前置约束，不满足合法路径时立即拒绝继续
    if policy is None or location.account_id not in accounts:
        # 终止 lock_cycle_accounts 此条失败路径，将异常交给调用方决定后续处理
        raise GovernanceError("quota_cycle_dependency_missing", "quota cycle dependency is missing")
    # 用 policy.quota_account_id、policy.funding_quota_account_id、location… 守住此处前置约束，不满足合法路径时立即拒绝继续
    if (policy.quota_account_id, policy.funding_quota_account_id) != (location.account_id, location.funding_account_id):
        # 终止 lock_cycle_accounts 此条失败路径，将异常交给调用方决定后续处理
        raise GovernanceError(
            "quota_cycle_closing", "quota cycle bindings changed; retry discovery", status_code=409, retryable=True
        )
    # 将 CycleLocks、location、policy、accounts、projections 交还调用方，作为 lock_cycle_accounts 的处理结果
    return CycleLocks(location, policy, accounts, projections)


async def lock_cycle_rows(db: AsyncSession, locked: CycleLocks, *, cycle_key: str | None = None) -> None:
    """Lock the current and predecessor candidates by exact PK in ascending order."""
    # Accounts serialize cycle writers; this first consistent read occurs after that guard.
    location = locked.location
    # 为 lock_cycle_rows 固定 candidates 的成员与顺序，后续处理以此集合为边界
    candidates: list[ColumnElement[bool]] = [
        QuotaCycle.status.in_({"active", "closing", "closed_with_pending_liability"})
    ]
    # 依据 location.cycle_id 区分处理路径，保证 lock_cycle_rows 只执行适用分支
    if location.cycle_id is not None:
        # 通过 candidates.append 维护 lock_cycle_rows 的阶段集合，使后续成员处理基于最新状态
        candidates.append(QuotaCycle.id == location.cycle_id)
    # 依据 cycle_key 区分处理路径，保证 lock_cycle_rows 只执行适用分支
    if cycle_key is not None:
        # 通过 candidates.append 维护 lock_cycle_rows 的阶段集合，使后续成员处理基于最新状态
        candidates.append((QuotaCycle.policy_id == location.policy_id) & (QuotaCycle.cycle_key == cycle_key))
    # 按查询约定提取 ids，让后续逻辑区分空结果和实际记录
    ids = (
        await db.scalars(
            select(QuotaCycle.id)
            .where(
                QuotaCycle.enterprise_id == location.enterprise_id,
                QuotaCycle.quota_account_id == location.account_id,
                or_(*candidates),
            )
            .order_by(QuotaCycle.id)
        )
    ).all()
    # Exact current reads avoid retaining a status/range scan lock through financial writes.
    for cycle_id in ids:
        # 异步调用完成后保留 row，供 lock_cycle_rows 后续步骤使用
        row = await db.scalar(
            select(QuotaCycle)
            .where(QuotaCycle.id == cycle_id, QuotaCycle.enterprise_id == location.enterprise_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        # 用 row、row.quota_account_id、location.account_id 守住此处前置约束，不满足合法路径时立即拒绝继续
        if row is None or row.quota_account_id != location.account_id:
            # 终止 lock_cycle_rows 此条失败路径，将异常交给调用方决定后续处理
            raise GovernanceError(
                "quota_cycle_closing", "quota cycle bindings changed", status_code=409, retryable=True
            )
        # 保存 locked.cycles[row.id] 的阶段状态，供 lock_cycle_rows 后续判断与输出复用
        locked.cycles[row.id] = row
    # A moved/deleted requested cycle must not be processed using discovery's stale identity.
    if location.cycle_id is not None:
        # 经 locked.cycles.get 取得 current，供 lock_cycle_rows 后续步骤使用
        current = locked.cycles.get(location.cycle_id)
        # 用 current、current.policy_id、location.policy_id 守住此处前置约束，不满足合法路径时立即拒绝继续
        if current is None or current.policy_id != location.policy_id:
            # 终止 lock_cycle_rows 此条失败路径，将异常交给调用方决定后续处理
            raise GovernanceError(
                "quota_cycle_closing", "quota cycle bindings changed", status_code=409, retryable=True
            )
