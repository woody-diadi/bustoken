"""Execute four-band capacity sampling against real SQL queries and persisted cycles."""

# Isolated SQLite tables exercise query semantics without touching the application's database.
from collections.abc import AsyncIterator, Sequence

# 装配 datetime, timedelta 依赖，使 test_subscription_capacity 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 Decimal 依赖，使 test_subscription_capacity 使用标准接口完成其职责
from decimal import Decimal

# 装配 pytest 依赖，使 test_subscription_capacity 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Column, Integer, MetaData, Table, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import SubscriptionBillingCycle

# 复用真实实现 app.domains.supply.capacity_estimation，避免在本模块复制其规则
from app.domains.supply.capacity_estimation import (
    CapacityEstimationConfig,
    consumed_band,
    finalize_pending_capacities,
    observe_subscription_capacity,
)

# 复用真实实现 app.domains.supply.capacity_models，避免在本模块复制其规则
from app.domains.supply.capacity_models import SubscriptionCapacityCycle, SubscriptionCapacityEstimate

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountQuotaWindow, ProviderAccount, ProviderQuotaSource


# Fixed observation boundaries make mid-cycle adoption and request cutoff behavior reproducible.
START = datetime(2026, 10, 16, 1)

# A single typed fixture carries its real session, factory, projection tables and tenant-owned identities.
CapacityEnv = tuple[
    AsyncSession, async_sessionmaker[AsyncSession], dict[type, Table], ProviderAccount, ProviderQuotaSource
]


@pytest.mark.parametrize(
    "remaining,band", [(100, 0), (75, 0), (74, 25), (50, 25), (49, 50), (25, 50), (24, 75), (0, 100)]
)
def test_strict_boundaries_and_exhaustion(remaining: int, band: int) -> None:
    """Intermediate triggers are strictly over the threshold; exhaustion is exactly 100%."""
    # The supplier need not report the exact boundary value for a stage to trigger.
    assert consumed_band(Decimal(100), Decimal(remaining)) == band


def test_short_window_and_undeclared_parameters_are_rejected() -> None:
    """The estimator cannot silently substitute a five-hour limit or old credit conversion."""
    # Unknown legacy settings fail validation instead of becoming unused configuration.
    with pytest.raises(ValueError):
        # 调用 CapacityEstimationConfig 完成 test_short_window_and_undeclared_parameters_are_rejected 此阶段的边界操作
        CapacityEstimationConfig(enabled=True, window_type="five_hour", native_resource_code="credits")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 short_window_and_undeclared_parameters_are_rejected 通过
    with pytest.raises(ValueError):
        # 调用 CapacityEstimationConfig 完成 test_short_window_and_undeclared_parameters_are_rejected 此阶段的边界操作
        CapacityEstimationConfig(enabled=True)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 short_window_and_undeclared_parameters_are_rejected 通过
    with pytest.raises(ValueError):
        # 调用 CapacityEstimationConfig 完成 test_short_window_and_undeclared_parameters_are_rejected 此阶段的边界操作
        CapacityEstimationConfig(native_to_quota_eq_rate="1")


@pytest.fixture
async def capacity_db() -> AsyncIterator[CapacityEnv]:
    """Create accounting-shaped tables and one ordinary subscription account."""
    # Copy columns only: unrelated MySQL-specific constraints do not affect these aggregate queries.
    metadata = MetaData()
    # 为 capacity_db 准备 models 场景数据
    models = (
        ProviderAccount,
        AccountQuotaWindow,
        SubscriptionBillingCycle,
        ProviderAttempt,
        UsageRecord,
        SubscriptionCapacityCycle,
        SubscriptionCapacityEstimate,
    )
    # 按此处筛选与映射规则准备 tables，限定后续处理的数据范围
    tables = {
        model: Table(
            model.__tablename__,
            metadata,
            *[
                Column(
                    column.name,
                    Integer if column.name == "id" else column.type,
                    primary_key=column.name == "id",
                    nullable=column.name != "id",
                )
                for column in model.__table__.columns
            ],
        )
        for model in models
    }
    # 为 capacity_db 准备 engine 场景数据
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    # 为 capacity_db 准备 factory 场景数据
    factory = async_sessionmaker(engine, expire_on_commit=False)
    # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
    async with engine.begin() as connection:
        # 等待 connection.run_sync 完成 capacity_db 此阶段的边界操作
        await connection.run_sync(metadata.create_all)
        # 等待 connection.execute 完成 capacity_db 此阶段的边界操作
        await connection.execute(
            tables[ProviderAccount].insert(),
            {
                "id": 1,
                "enterprise_id": 7,
                "scope_key": "enterprise:7",
                "quota_source_id": 20,
                "subscription_product_id": 30,
                "version": 1,
                "capacity_estimation_config": {
                    "enabled": True,
                    "window_type": "balance",
                    "native_resource_code": "credits",
                },
            },
        )
        # 等待 connection.execute 完成 capacity_db 此阶段的边界操作
        await connection.execute(
            tables[SubscriptionBillingCycle].insert(),
            {
                "id": 40,
                "enterprise_id": 7,
                "provider_account_id": 1,
                "period_start": START - timedelta(days=1),
                "period_end": START + timedelta(days=29),
            },
        )
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
        async with factory() as db:
            # 为 capacity_db 准备 account 场景数据
            account = await db.get(ProviderAccount, 1)
            # The fixture must fail immediately if its own required tenant account was not inserted.
            assert account is not None
            # 为 capacity_db 准备 source 场景数据
            source = ProviderQuotaSource(id=20, version=1)
            # 向调用方逐项交付 (db, factory, tables, account, source)
            yield db, factory, tables, account, source
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Dispose every test database even when a regression assertion fails.
        await engine.dispose()


async def observe(
    env: CapacityEnv,
    remaining: int,
    minute: int,
    *,
    total: int = 100,
    observation_id: int | None = None,
    applied: bool = True,
    reset_at: datetime | None = None,
) -> None:
    """Persist a supplier projection before invoking the same poller integration service."""
    # 为 observe 准备 (db, _factory, _tables, account, source) 场景数据
    db, _factory, _tables, account, source = env
    # 为 observe 准备 window 场景数据
    window = await db.get(AccountQuotaWindow, 1)
    # 依据 window 区分处理路径，保证 observe 只执行适用分支
    if window is None:
        # 为 observe 准备 window 场景数据
        window = AccountQuotaWindow(
            id=1,
            account_id=1,
            enterprise_id=7,
            scope="enterprise",
            scope_key="enterprise:7",
            window_type="balance",
            native_resource_code="credits",
            version=1,
        )
        # 通过 db.add 维护 observe 的阶段集合，使后续成员处理基于最新状态
        db.add(window)
    # Observations carry explicit total and remaining; no utilization-based inference is involved.
    window.limit_value, window.remaining_value = Decimal(total), Decimal(remaining)
    # 为 observe 准备 (window.quality, window.status, window.unit) 场景数据
    window.quality, window.status, window.unit = "exact", "exhausted" if remaining == 0 else "available", "credits"
    # 保留 (window.observed_at, window.reset_at) 的实际执行结果，供 observe 核对行为
    window.observed_at, window.reset_at = START + timedelta(minutes=minute), reset_at
    # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
    await db.flush()
    # 等待 observe_subscription_capacity 完成 observe 此阶段的边界操作
    await observe_subscription_capacity(
        db,
        account,
        source,
        observation_id=observation_id or minute + 1,
        observed_at=window.observed_at,
        applied_keys={("balance", "credits")} if applied else set(),
    )
    # 提交事务，使本次数据库变更生效
    await db.commit()


async def usage(
    env: CapacityEnv,
    identity: int,
    minute: int,
    quota: str | None,
    *,
    enterprise: int = 7,
    status: str = "succeeded",
    kind: str = "usage",
    reversal_of: int | None = None,
    attempt_id: int | None = None,
) -> None:
    """Insert upstream attempt facts, including delayed settlement and correction variants."""
    # 为 usage 准备 (db, _factory, tables, _account, _source) 场景数据
    db, _factory, tables, _account, _source = env
    # Corrections attach to an existing attempt; separate tenants retain separate ownership predicates.
    if attempt_id is None:
        # 为 usage 准备 attempt_id 场景数据
        attempt_id = identity
        # 等待 db.execute 完成 usage 此阶段的边界操作
        await db.execute(
            tables[ProviderAttempt].insert(),
            {
                "id": identity,
                "enterprise_id": enterprise,
                "account_id": 1,
                "account_scope_key": f"enterprise:{enterprise}",
                "dispatch_started_at": START + timedelta(minutes=minute),
                "status": status,
                "may_have_consumed": True,
            },
        )
    # 依据 quota 区分处理路径，保证 usage 只执行适用分支
    if quota is not None:
        # 等待 db.execute 完成 usage 此阶段的边界操作
        await db.execute(
            tables[UsageRecord].insert(),
            {
                "id": identity,
                "enterprise_id": enterprise,
                "provider_attempt_id": attempt_id,
                "provider_account_id": 1,
                "account_scope_key": f"enterprise:{enterprise}",
                "accounting_kind": kind,
                "reversal_of_id": reversal_of,
                "quota_eq_amount": Decimal(quota),
                "usage_quality": "exact",
            },
        )
    # 提交事务，使本次数据库变更生效
    await db.commit()


async def estimates(env: CapacityEnv) -> Sequence[SubscriptionCapacityEstimate]:
    """Reload persisted estimates so assertions do not depend on in-memory event lists."""
    # Each assertion reads the durable cycle/band results after commits and worker passes.
    return (await env[0].scalars(select(SubscriptionCapacityEstimate).order_by(SubscriptionCapacityEstimate.id))).all()


async def test_four_observed_bands_are_once_only_across_replays(capacity_db: CapacityEnv) -> None:
    """Repeated polls and stale/replayed deliveries cannot duplicate any of the four stages."""
    # One hundred QUOTA-EQ for a complete one-hundred-credit package should project consistently.
    # Start from an observed full package; later calls exercise persisted transitions.
    await observe(capacity_db, 100, 0)
    # 逐轮处理 此处限定的输入，使 test_four_observed_bands_are_once_only_across_replays 按声明的范围推进
    for identity, remaining, consumed in [(1, 74, 26), (2, 49, 25), (3, 24, 25), (4, 0, 24)]:
        # 等待 usage 完成 test_four_observed_bands_are_once_only_across_replays 此阶段的边界操作
        await usage(capacity_db, identity, identity * 2 - 1, str(consumed))
        # 等待 observe 完成 test_four_observed_bands_are_once_only_across_replays 此阶段的边界操作
        await observe(capacity_db, remaining, identity * 2)
        # 等待 observe 完成 test_four_observed_bands_are_once_only_across_replays 此阶段的边界操作
        await observe(capacity_db, remaining, identity * 2, applied=False)
    # 为 four_observed_bands_are_once_only_across_replays 准备 rows 场景数据
    rows = await estimates(capacity_db)
    # 核对 row.threshold_percent、rows 满足 four_observed_bands_are_once_only_across_replays 的预期契约
    assert [row.threshold_percent for row in rows] == [25, 50, 75, 100]
    # 核对 all、row、rows、row.status、row.estimated_total_quota_eq 满足 four_observed_bands_are_once_only_across_replays 的预期契约
    assert all(row.status == "ready" and row.estimated_total_quota_eq == Decimal(100) for row in rows)
    # Later unchanged exhaustion observations preserve the already finalized final estimate.
    await observe(capacity_db, 0, 10)
    # 核对 len、estimates、capacity_db 满足 four_observed_bands_are_once_only_across_replays 的预期契约
    assert len(await estimates(capacity_db)) == 4


async def test_jump_and_mid_cycle_adoption_use_observed_sample_only(capacity_db: CapacityEnv) -> None:
    """A 20% baseline followed by 60% consumption uses only the 40% observed increment."""
    # Pre-adoption charges and other tenants must not contaminate this account's sample.
    await usage(capacity_db, 1, -1, "900")
    # 等待 observe 完成 test_jump_and_mid_cycle_adoption_use_observed_sample_only 此阶段的边界操作
    await observe(capacity_db, 80, 0)
    # 等待 usage 完成 test_jump_and_mid_cycle_adoption_use_observed_sample_only 此阶段的边界操作
    await usage(capacity_db, 2, 1, "80")
    # 等待 usage 完成 test_jump_and_mid_cycle_adoption_use_observed_sample_only 此阶段的边界操作
    await usage(capacity_db, 3, 1, "999", enterprise=8)
    # 等待 observe 完成 test_jump_and_mid_cycle_adoption_use_observed_sample_only 此阶段的边界操作
    await observe(capacity_db, 40, 2)
    # 为 jump_and_mid_cycle_adoption_use_observed_sample_only 准备 rows 场景数据
    rows = await estimates(capacity_db)
    # 核对 rows[索引].threshold_percent、len、rows 满足 jump_and_mid_cycle_adoption_use_observed_sample_only 的预期契约
    assert len(rows) == 1 and rows[0].threshold_percent == 50
    # 核对 rows[索引].consumed_fraction、Decimal、rows 满足 jump_and_mid_cycle_adoption_use_observed_sample_only 的预期契约
    assert rows[0].consumed_fraction == Decimal("0.6")
    # 核对 rows[索引].sample_native、rows[索引].sample_quota_eq、Decimal、rows 满足 jump_and_mid_cycle_adoption_use_observed_sampl…
    assert rows[0].sample_native == Decimal(40) and rows[0].sample_quota_eq == Decimal(80)
    # 核对 rows[索引].estimated_total_quota_eq、Decimal、rows 满足 jump_and_mid_cycle_adoption_use_observed_sample_only 的预期契约
    assert rows[0].estimated_total_quota_eq == Decimal(200)


@pytest.mark.parametrize("change", ["top_up", "total", "reset", "source"])
async def test_quota_changes_start_a_new_baseline(capacity_db: CapacityEnv, change: str) -> None:
    """Top-ups and identity changes cannot be combined with the prior quota sample."""
    # Start from an observed full package; later calls exercise persisted transitions.
    await observe(capacity_db, 100, 0)
    # 等待 usage 完成 test_quota_changes_start_a_new_baseline 此阶段的边界操作
    await usage(capacity_db, 1, 1, "40")
    # 等待 observe 完成 test_quota_changes_start_a_new_baseline 此阶段的边界操作
    await observe(capacity_db, 60, 2)
    # Each change invalidates comparison with the old native balance while keeping its historical result.
    if change == "source":
        # 推进 capacity_db[4].version 的累计状态，让后续判定包含本轮处理结果
        capacity_db[4].version += 1
    # 等待 observe 完成 test_quota_changes_start_a_new_baseline 此阶段的边界操作
    await observe(
        capacity_db,
        90 if change == "top_up" else 60,
        3,
        total=200 if change == "total" else 100,
        reset_at=START + timedelta(days=5) if change == "reset" else None,
    )
    # 按查询约定提取 cycles，让后续逻辑区分空结果和实际记录
    cycles = (
        await capacity_db[0].scalars(select(SubscriptionCapacityCycle).order_by(SubscriptionCapacityCycle.id))
    ).all()
    # 核对 cycles[索引].status、len、cycles 满足 quota_changes_start_a_new_baseline 的预期契约
    assert len(cycles) == 2 and cycles[0].status == "replaced"
    # 核对 cycles[索引].baseline_observed_at、START、cycles、timedelta 满足 quota_changes_start_a_new_baseline 的预期契约
    assert cycles[1].baseline_observed_at == START + timedelta(minutes=3)
    # 核对 len、estimates、capacity_db 满足 quota_changes_start_a_new_baseline 的预期契约
    assert len(await estimates(capacity_db)) == 1


async def test_exhaustion_waits_for_inflight_and_finalizes_without_another_observation(
    capacity_db: CapacityEnv,
) -> None:
    """The regular poller finalizes 100% after complete accounting without another observation."""
    # Start from an observed full package; later calls exercise persisted transitions.
    await observe(capacity_db, 100, 0)
    # 等待 usage 完成 test_exhaustion_waits_for_inflight_and_finalizes_without_another_observation 此阶段的边界操作
    await usage(capacity_db, 1, 1, None, status="dispatching")
    # 等待 observe 完成 test_exhaustion_waits_for_inflight_and_finalizes_without_another_observation 此阶段的边界操作
    await observe(capacity_db, 0, 2)
    # 为 exhaustion_waits_for_inflight_and_finalizes_without_another_observation 准备 row 场景数据
    row = (await estimates(capacity_db))[0]
    # 核对 row.status、row.estimated_total_quota_eq 满足 exhaustion_waits_for_inflight_and_finalizes_without_another_observa…
    assert row.status == "pending" and row.estimated_total_quota_eq is None
    # Late exact usage uses the originally observed cutoff; no new native quota observation is needed.
    await usage(capacity_db, 1, 1, "125", attempt_id=1)
    # 为 exhaustion_waits_for_inflight_and_finalizes_without_another_observation 准备 (db, factory, tables, *_) 场景数据
    db, factory, tables, *_ = capacity_db
    # 等待 db.execute 完成 test_exhaustion_waits_for_inflight_and_finalizes_without_another_observation 此阶段的边界操作
    await db.execute(
        tables[ProviderAttempt].update().where(tables[ProviderAttempt].c.id == 1).values(status="succeeded")
    )
    # 提交事务，使本次数据库变更生效
    await db.commit()
    # 等待 finalize_pending_capacities 完成 test_exhaustion_waits_for_inflight_and_finalizes_without_another_observation 此阶…
    await finalize_pending_capacities(factory)
    # 从数据库重新读取实体状态
    await db.refresh(row)
    # 核对 row.status、row.estimated_total_quota_eq、Decimal 满足 exhaustion_waits_for_inflight_and_finalizes_without_another…
    assert row.status == "ready" and row.estimated_total_quota_eq == Decimal(125)
    # 等待 finalize_pending_capacities 完成 test_exhaustion_waits_for_inflight_and_finalizes_without_another_observation 此阶…
    await finalize_pending_capacities(factory)
    # 核对 len、estimates、capacity_db 满足 exhaustion_waits_for_inflight_and_finalizes_without_another_observation 的预期契约
    assert len(await estimates(capacity_db)) == 1


async def test_corrections_and_observation_cutoff_preserve_actual_charges(capacity_db: CapacityEnv) -> None:
    """Replacement facts count once, with future dispatches excluded from the observation."""
    # Start from an observed full package; later calls exercise persisted transitions.
    await observe(capacity_db, 100, 0)
    # 等待 usage 完成 test_corrections_and_observation_cutoff_preserve_actual_charges 此阶段的边界操作
    await usage(capacity_db, 1, 1, "999")
    # 等待 usage 完成 test_corrections_and_observation_cutoff_preserve_actual_charges 此阶段的边界操作
    await usage(capacity_db, 2, 1, "999", kind="reversal", reversal_of=1, attempt_id=1)
    # 等待 usage 完成 test_corrections_and_observation_cutoff_preserve_actual_charges 此阶段的边界操作
    await usage(capacity_db, 3, 1, "30", kind="replacement", attempt_id=1)
    # 等待 usage 完成 test_corrections_and_observation_cutoff_preserve_actual_charges 此阶段的边界操作
    await usage(capacity_db, 4, 2, "800")
    # 等待 observe 完成 test_corrections_and_observation_cutoff_preserve_actual_charges 此阶段的边界操作
    await observe(capacity_db, 70, 2)
    # 为 corrections_and_observation_cutoff_preserve_actual_charges 准备 row 场景数据
    row = (await estimates(capacity_db))[0]
    # 核对 row.sample_quota_eq、row.estimated_total_quota_eq、Decimal 满足 corrections_and_observation_cutoff_preserve_actual…
    assert row.sample_quota_eq == Decimal(30) and row.estimated_total_quota_eq == Decimal(100)


async def test_no_platform_sample_is_not_reported_as_zero_capacity(capacity_db: CapacityEnv) -> None:
    """External supplier consumption alone cannot produce a numeric capacity estimate."""
    # Start from an observed full package; later calls exercise persisted transitions.
    await observe(capacity_db, 100, 0)
    # 等待 observe 完成 test_no_platform_sample_is_not_reported_as_zero_capacity 此阶段的边界操作
    await observe(capacity_db, 60, 2)
    # 为 no_platform_sample_is_not_reported_as_zero_capacity 准备 row 场景数据
    row = (await estimates(capacity_db))[0]
    # 核对 row.status、row.estimated_total_quota_eq 满足 no_platform_sample_is_not_reported_as_zero_capacity 的预期契约
    assert row.status == "insufficient" and row.estimated_total_quota_eq is None


async def test_estimated_usage_waits_for_exact_replacement(capacity_db: CapacityEnv) -> None:
    """A settled estimate must not masquerade as complete usage for subscription capacity."""
    # Financial settlement alone is insufficient while the supplier's actual usage is still unknown.
    await observe(capacity_db, 100, 0)
    # 等待 usage 完成 test_estimated_usage_waits_for_exact_replacement 此阶段的边界操作
    await usage(capacity_db, 1, 1, "10")
    # 为 estimated_usage_waits_for_exact_replacement 准备 (db, factory, tables, *_) 场景数据
    db, factory, tables, *_ = capacity_db
    # 等待 db.execute 完成 test_estimated_usage_waits_for_exact_replacement 此阶段的边界操作
    await db.execute(tables[UsageRecord].update().where(tables[UsageRecord].c.id == 1).values(usage_quality="estimated"))
    # 提交事务，使本次数据库变更生效
    await db.commit()
    # 等待 observe 完成 test_estimated_usage_waits_for_exact_replacement 此阶段的边界操作
    await observe(capacity_db, 70, 2)
    # 为 estimated_usage_waits_for_exact_replacement 准备 row 场景数据
    row = (await estimates(capacity_db))[0]
    # 核对 row.status、row.pending_attempts 满足 estimated_usage_waits_for_exact_replacement 的预期契约
    assert row.status == "pending" and row.pending_attempts == 1
    # Exact correction replaces, rather than adds to, the original provisional charge.
    await usage(capacity_db, 2, 1, "10", kind="reversal", reversal_of=1, attempt_id=1)
    # 等待 usage 完成 test_estimated_usage_waits_for_exact_replacement 此阶段的边界操作
    await usage(capacity_db, 3, 1, "30", kind="replacement", attempt_id=1)
    # 等待 finalize_pending_capacities 完成 test_estimated_usage_waits_for_exact_replacement 此阶段的边界操作
    await finalize_pending_capacities(factory)
    # 从数据库重新读取实体状态
    await db.refresh(row)
    # 核对 row.status、row.estimated_total_quota_eq、Decimal 满足 estimated_usage_waits_for_exact_replacement 的预期契约
    assert row.status == "ready" and row.estimated_total_quota_eq == Decimal(100)


async def test_unrepresentable_projection_keeps_quota_observation(capacity_db: CapacityEnv) -> None:
    """A tiny mid-cycle native sample cannot roll back quota polling through decimal overflow."""
    # High spend from one observed native unit can extrapolate beyond the result column's capacity.
    await observe(capacity_db, 75, 0)
    # 等待 usage 完成 test_unrepresentable_projection_keeps_quota_observation 此阶段的边界操作
    await usage(capacity_db, 1, 1, "500000000000")
    # 等待 observe 完成 test_unrepresentable_projection_keeps_quota_observation 此阶段的边界操作
    await observe(capacity_db, 74, 2)
    # 为 unrepresentable_projection_keeps_quota_observation 准备 row 场景数据
    row = (await estimates(capacity_db))[0]
    # 为 unrepresentable_projection_keeps_quota_observation 准备 window 场景数据
    window = await capacity_db[0].get(AccountQuotaWindow, 1)
    # 核对 row.status、row.estimated_total_quota_eq 满足 unrepresentable_projection_keeps_quota_observation 的预期契约
    assert row.status == "insufficient" and row.estimated_total_quota_eq is None
    # 核对 window、window.remaining_value、Decimal 满足 unrepresentable_projection_keeps_quota_observation 的预期契约
    assert window is not None and window.remaining_value == Decimal(74)
