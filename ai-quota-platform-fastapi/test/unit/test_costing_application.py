"""BE-06 actual-cost formula, subscription, and reconciliation tests."""

# 模块说明：实现 test_costing_application 的职责、边界和可观察行为。

# 装配 UTC, datetime, timedelta 依赖，使 test_costing_application 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_costing_application 使用标准接口完成其职责
from decimal import Decimal

# 相邻边界构成连续账期，不需要额外构造切片副本。
from itertools import pairwise

# 装配 pytest 依赖，使 test_costing_application 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.costing.application，避免在本模块复制其规则
from app.domains.costing.application import (
    CostProjectionBuilder,
    PaygCostCalculator,
    ReconciliationService,
    SubscriptionAllocator,
    SubscriptionBillingSchedule,
    SubscriptionClosingService,
    SubscriptionRecognitionSchedule,
)

# 复用真实实现 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import (
    CloseUnitRef,
    CostingError,
    CostMode,
    CostVersionSnapshot,
    DimensionRate,
    Direction,
    EntryType,
    FxSnapshot,
    PricingStrategy,
    SubscriptionCloseUnit,
    SubscriptionUsage,
    UsageValuedEvent,
)

# 复用真实实现 app.domains.costing.fakes，避免在本模块复制其规则
from app.domains.costing.fakes import InMemorySubscriptionCloseRepository


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 8, 6, tzinfo=UTC)


# 业务意图：为测试场景构造 方法 _event 所需的输入、状态或替身。
def _event(**overrides) -> UsageValuedEvent:
    """为测试场景构造 方法 _event 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "event_id": "event-1",
        "payload_hash": "a" * 64,
        "usage_record_id": 10,
        "enterprise_id": 1,
        "request_id": "request-1",
        "provider_attempt_id": 20,
        "provider_account_id": 30,
        "accounting_kind": "usage",
        "quota_eq_amount": Decimal("100"),
        "normalized_quantities": {
            "input_tokens": Decimal("1000"),
            "output_tokens": Decimal("500"),
            "per_request": Decimal("1"),
        },
        "accounted_at": NOW,
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(overrides)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return UsageValuedEvent(**values)


# 业务意图：为测试场景构造 方法 _version 所需的输入、状态或替身。
def _version(strategy: PricingStrategy, **overrides) -> CostVersionSnapshot:
    """为测试场景构造 方法 _version 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "id": 40,
        "enterprise_id": 1,
        "provider_account_id": 30,
        "version_no": 1,
        "cost_mode": CostMode.PAYG,
        "pricing_strategy": strategy,
        "settlement_currency": "CNY",
        "formula_version": "cost-v1",
        "effective_from": NOW - timedelta(days=1),
        "minimum_charge": Decimal("0"),
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(overrides)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return CostVersionSnapshot(**values)


# 业务意图：为测试场景构造 方法 _fx 所需的输入、状态或替身。
def _fx(rate: str = "1") -> FxSnapshot:
    """为测试场景构造 方法 _fx 所需的输入、状态或替身。"""
    # 根据 rate == '1' 选择对应业务分支。
    if rate == "1":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return FxSnapshot("CNY", "CNY", Decimal("1"), None, "same_currency", NOW)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return FxSnapshot("USD", "CNY", Decimal(rate), 9, "manual", NOW)


# 业务意图：为测试场景构造 方法 _dimension_rates 所需的输入、状态或替身。
def _dimension_rates() -> tuple[DimensionRate, ...]:
    """为测试场景构造 方法 _dimension_rates 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (
        DimensionRate("input_tokens", "token", Decimal("1000"), Decimal("2")),
        DimensionRate("output_tokens", "token", Decimal("1000"), Decimal("4")),
    )


# 业务意图：验证 方法 test_dimension_payg_freezes_native_formula_fx_and_rounding 覆盖的业务场景、约束条件和异常边界。
def test_dimension_payg_freezes_native_formula_fx_and_rounding() -> None:
    """验证 方法 test_dimension_payg_freezes_native_formula_fx_and_rounding 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 calculate 获取 entry，供后续业务分支继续处理。
    entry = PaygCostCalculator.calculate(
        _event(),
        version=_version(PricingStrategy.DIMENSION_RATES),
        fx=_fx(),
        rounding_scale=6,
        rate_lines=_dimension_rates(),
        required_dimensions=("input_tokens", "output_tokens"),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert entry is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert entry.entry_type is EntryType.PAYG_USAGE
    # 保证内部不变量成立，避免无效状态继续传播。
    assert entry.settlement_amount == Decimal("4.0")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert entry.base_amount == Decimal("4.000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert entry.calculation_snapshot["raw_settlement_amount"] == "4.0"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "quota_eq_to_settlement_rate" not in entry.calculation_snapshot
    # 保证内部不变量成立，避免无效状态继续传播。
    assert entry.calculation_snapshot["rounding_mode"] == "ROUND_HALF_UP"


# 业务意图：The real outbox path includes per_request=1 even for token-only contracts.
@pytest.mark.parametrize("request_price,expected", [(None, "4"), ("2", "6")])
def test_default_dimension_selection_uses_contract_not_request_counter(request_price, expected) -> None:
    """The real outbox path includes per_request=1 even for token-only contracts."""
    # 调用 _dimension_rates 获取 lines，供后续业务分支继续处理。
    lines = _dimension_rates()
    # 根据 request_price is not None 选择对应业务分支。
    if request_price is not None:
        # 准备 lines，作为当前流程的中间状态或输出数据。
        lines += (DimensionRate("per_request", "request", Decimal("1"), Decimal(request_price)),)
    # 调用 calculate 获取 entry，供后续业务分支继续处理。
    entry = PaygCostCalculator.calculate(
        _event(),
        version=_version(PricingStrategy.DIMENSION_RATES),
        fx=_fx(),
        rounding_scale=6,
        rate_lines=lines,
        service_tier="default",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert entry.settlement_amount == Decimal(expected)


# 业务意图：验证 方法 test_dimension_payg_supports_zero_rate_but_rejects_missing_dimension 覆盖的业务场景、约束条件和异常边界。
def test_dimension_payg_supports_zero_rate_but_rejects_missing_dimension() -> None:
    """验证 方法 test_dimension_payg_supports_zero_rate_but_rejects_missing_dimension 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _version 获取 version，供后续业务分支继续处理。
    version = _version(
        PricingStrategy.DIMENSION_RATES,
        minimum_charge=Decimal("5"),
    )
    # 调用 _dimension_rates 获取 lines，供后续业务分支继续处理。
    lines = _dimension_rates()
    # 调用 calculate 获取 entry，供后续业务分支继续处理。
    entry = PaygCostCalculator.calculate(
        _event(),
        version=version,
        fx=_fx(),
        rounding_scale=6,
        rate_lines=lines,
        required_dimensions=("input_tokens", "output_tokens"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert entry is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert entry.settlement_amount == Decimal("5")

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CostingError, match="cost_dimension_rates_incomplete"):
        # 调用 calculate 完成当前阶段的外部交互或状态处理。
        PaygCostCalculator.calculate(
            _event(),
            version=version,
            fx=_fx(),
            rounding_scale=6,
            rate_lines=lines[:1],
            required_dimensions=("input_tokens", "output_tokens"),
        )


# 业务意图：验证 方法 test_statement_only_stays_pending_instead_of_writing_zero 覆盖的业务场景、约束条件和异常边界。
def test_statement_only_stays_pending_instead_of_writing_zero() -> None:
    """验证 方法 test_statement_only_stays_pending_instead_of_writing_zero 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _version 获取 version，供后续业务分支继续处理。
    version = _version(PricingStrategy.STATEMENT_ONLY)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert PaygCostCalculator.calculate(_event(), version=version, fx=_fx(), rounding_scale=6) is None


# 业务意图：验证 方法 test_subscription_allocation_closes_1400_and_last_fact_absorbs_rounding 覆盖的业务场景、约束条件和异常边界。
def test_subscription_allocation_closes_1400_and_last_fact_absorbs_rounding() -> None:
    """验证 方法 test_subscription_allocation_closes_1400_and_last_fact_absorbs_rounding 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 close 获取 result，供后续业务分支继续处理。
    result = SubscriptionAllocator.close(
        enterprise_id=1,
        provider_account_id=30,
        cost_version_id=40,
        recognition_base_amount=Decimal("1400"),
        settlement_currency="CNY",
        fx=_fx(),
        usages=(
            SubscriptionUsage(1, Decimal("1"), NOW),
            SubscriptionUsage(2, Decimal("2"), NOW),
            SubscriptionUsage(3, Decimal("3"), NOW),
        ),
        rounding_scale=2,
        occurred_at=NOW,
        subscription_cycle_id=50,
        idempotency_prefix="cycle:50",
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert [entry.base_amount for entry in result.entries] == [
        Decimal("233.33"),
        Decimal("466.67"),
        Decimal("700.00"),
    ]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.net_base_cost == Decimal("1400.00")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.idle_base_cost == 0


# 业务意图：验证 方法 test_subscription_no_usage_is_idle_but_zero_quota_eq_usage_is_not_idle 覆盖的业务场景、约束条件和异常边界。
def test_subscription_no_usage_is_idle_but_zero_quota_eq_usage_is_not_idle() -> None:
    """验证 方法 test_subscription_no_usage_is_idle_but_zero_quota_eq_usage_is_not_idle 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 dict 获取 common，供后续业务分支继续处理。
    common = dict(
        enterprise_id=1,
        provider_account_id=30,
        cost_version_id=40,
        recognition_base_amount=Decimal("1400"),
        settlement_currency="CNY",
        fx=_fx(),
        rounding_scale=2,
        occurred_at=NOW,
        subscription_cycle_id=50,
        subscription_cost_period_id=None,
    )
    # 调用 close 获取 idle，供后续业务分支继续处理。
    idle = SubscriptionAllocator.close(usages=(), idempotency_prefix="idle", **common)
    # 调用 close 获取 zero，供后续业务分支继续处理。
    zero = SubscriptionAllocator.close(
        usages=(SubscriptionUsage(1, Decimal("0"), NOW),),
        idempotency_prefix="zero",
        **common,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert idle.entries[0].entry_type is EntryType.SUBSCRIPTION_IDLE
    # 保证内部不变量成立，避免无效状态继续传播。
    assert idle.idle_base_cost == Decimal("1400")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert zero.entries[0].entry_type is EntryType.ZERO_QUOTA_EQ_UNALLOCATED
    # 保证内部不变量成立，避免无效状态继续传播。
    assert zero.idle_base_cost == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert zero.net_base_cost == Decimal("1400")


# 业务意图：验证 方法 test_subscription_close_is_reentrant_and_deterministically_batched 覆盖的业务场景、约束条件和异常边界。
async def test_subscription_close_is_reentrant_and_deterministically_batched() -> None:
    """验证 方法 test_subscription_close_is_reentrant_and_deterministically_batched 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SubscriptionCloseUnit 获取 unit，供后续业务分支继续处理。
    unit = SubscriptionCloseUnit(
        unit_id=50,
        unit_ref=CloseUnitRef.billing_cycle(50),
        enterprise_id=1,
        provider_account_id=30,
        cost_version_id=40,
        subscription_cycle_id=50,
        subscription_cost_period_id=None,
        recognition_base_amount=Decimal("1400"),
        settlement_currency="CNY",
        fx=_fx(),
        rounding_scale=2,
        status="ready",
    )
    # 调用 InMemorySubscriptionCloseRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemorySubscriptionCloseRepository(
        unit,
        (
            SubscriptionUsage(1, Decimal("1"), NOW),
            SubscriptionUsage(2, Decimal("2"), NOW),
            SubscriptionUsage(3, Decimal("3"), NOW),
        ),
    )
    # 调用 SubscriptionClosingService 获取 service，供后续业务分支继续处理。
    service = SubscriptionClosingService(repository)

    # 调用 run_batch 获取 first，供后续业务分支继续处理。
    first = await service.run_batch(unit.unit_ref, at=NOW, batch_size=2)
    # 调用 run_batch 获取 second，供后续业务分支继续处理。
    second = await service.run_batch(unit.unit_ref, at=NOW, batch_size=2)
    # 调用 run_batch 获取 replay，供后续业务分支继续处理。
    replay = await service.run_batch(unit.unit_ref, at=NOW, batch_size=2)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.status == "closing"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert second.status == "closed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert replay.replayed is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(repository.entries) == 3
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sum((entry.signed_base_amount for entry in repository.entries.values()), Decimal("0")) == Decimal("1400.00")


# 业务意图：验证 方法 test_billing_cycles_preserve_month_end_and_real_quarter_year_custom_boundaries 覆盖的业务场景、约束条件和异常边界。
def test_billing_cycles_preserve_month_end_and_real_quarter_year_custom_boundaries() -> None:
    """验证 方法 test_billing_cycles_preserve_month_end_and_real_quarter_year_custom_boundaries 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 datetime 获取 anchor，供后续业务分支继续处理。
    anchor = datetime(2024, 2, 29, 16, tzinfo=UTC)
    # 调用 generate 获取 monthly，供后续业务分支继续处理。
    monthly = SubscriptionBillingSchedule.generate(
        anchor_at=anchor,
        through=datetime(2024, 6, 1, tzinfo=UTC),
        timezone_name="UTC",
        billing_interval="monthly",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [cycle.period_start.day for cycle in monthly] == [29, 31, 30, 31]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(left.period_end == right.period_start for left, right in pairwise(monthly))

    # 调用 generate 获取 quarterly，供后续业务分支继续处理。
    quarterly = SubscriptionBillingSchedule.generate(
        anchor_at=anchor,
        through=datetime(2025, 3, 1, tzinfo=UTC),
        timezone_name="UTC",
        billing_interval="quarterly",
    )
    # 调用 generate 获取 yearly，供后续业务分支继续处理。
    yearly = SubscriptionBillingSchedule.generate(
        anchor_at=anchor,
        through=datetime(2026, 3, 1, tzinfo=UTC),
        timezone_name="UTC",
        billing_interval="yearly",
    )
    # 调用 generate 获取 custom，供后续业务分支继续处理。
    custom = SubscriptionBillingSchedule.generate(
        anchor_at=anchor,
        through=datetime(2024, 3, 20, tzinfo=UTC),
        timezone_name="UTC",
        billing_interval="custom",
        custom_billing_rrule="FREQ=WEEKLY;INTERVAL=2",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert quarterly[0].period_end.month == 5
    # 保证内部不变量成立，避免无效状态继续传播。
    assert yearly[0].period_end.date().isoformat() == "2025-02-28"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (custom[0].period_end - custom[0].period_start).days == 14


# 业务意图：验证 方法 test_late_subscription_reversal_replacement_and_variance_net_to_zero 覆盖的业务场景、约束条件和异常边界。
def test_late_subscription_reversal_replacement_and_variance_net_to_zero() -> None:
    """验证 方法 test_late_subscription_reversal_replacement_and_variance_net_to_zero 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 late_change 获取 entries，供后续业务分支继续处理。
    entries = SubscriptionAllocator.late_change(
        enterprise_id=1,
        provider_account_id=30,
        cost_version_id=40,
        settlement_currency="CNY",
        fx=_fx(),
        occurred_at=NOW,
        subscription_cycle_id=50,
        subscription_cost_period_id=None,
        original_entry_id=90,
        original_base_amount=Decimal("200"),
        new_usage_record_id=11,
        new_allocated_base_amount=Decimal("150"),
        idempotency_prefix="late:1",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [entry.entry_type for entry in entries] == [
        EntryType.REVERSAL,
        EntryType.SUBSCRIPTION_ALLOCATION,
        EntryType.LATE_ALLOCATION_VARIANCE,
    ]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert CostProjectionBuilder.recognized_total(entries) == 0


# 业务意图：验证 方法 test_multi_month_recognition_periods_are_contiguous_and_close_fee 覆盖的业务场景、约束条件和异常边界。
def test_multi_month_recognition_periods_are_contiguous_and_close_fee() -> None:
    """验证 方法 test_multi_month_recognition_periods_are_contiguous_and_close_fee 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 calendar_months 获取 periods，供后续业务分支继续处理。
    periods = SubscriptionRecognitionSchedule.calendar_months(
        period_start=datetime(2026, 1, 15, tzinfo=UTC),
        period_end=datetime(2026, 4, 15, tzinfo=UTC),
        timezone_name="UTC",
        base_fee_amount=Decimal("1000"),
        rounding_scale=2,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(periods) == 4
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(left.period_end == right.period_start for left, right in pairwise(periods))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert periods[0].calculation_snapshot["proration_basis"] == "actual_service_days"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert periods[1].calculation_snapshot["proration_basis"] == "equal_calendar_months"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert periods[2].calculation_snapshot["proration_basis"] == "equal_calendar_months"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert periods[3].calculation_snapshot["proration_basis"] == "actual_service_days"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sum((period.recognition_base_amount for period in periods), Decimal("0")) == Decimal("1000.00")


# 业务意图：验证 方法 test_reconciliation_only_appends_net_difference_for_dimension_cost 覆盖的业务场景、约束条件和异常边界。
def test_reconciliation_only_appends_net_difference_for_dimension_cost() -> None:
    """验证 方法 test_reconciliation_only_appends_net_difference_for_dimension_cost 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 calculate 获取 accrual，供后续业务分支继续处理。
    accrual = PaygCostCalculator.calculate(
        _event(),
        version=_version(PricingStrategy.DIMENSION_RATES),
        fx=_fx(),
        rounding_scale=2,
        rate_lines=_dimension_rates(),
        required_dimensions=("input_tokens", "output_tokens"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert accrual is not None
    # 调用 match 获取 match，供后续业务分支继续处理。
    match = ReconciliationService.match(
        enterprise_id=1,
        provider_account_id=30,
        statement_item_id=70,
        statement_settlement_amount=Decimal("30"),
        fx=_fx(),
        rounding_scale=2,
        matched_entry=accrual,
        cost_version=_version(PricingStrategy.DIMENSION_RATES),
        usage_record_id=10,
        occurred_at=NOW,
        approved_by_user_id=3,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert match.adjustment is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert match.adjustment.entry_type is EntryType.RECONCILIATION_ADJUSTMENT
    # 保证内部不变量成立，避免无效状态继续传播。
    assert match.adjustment.direction is Direction.DEBIT
    # 保证内部不变量成立，避免无效状态继续传播。
    assert match.adjustment.base_amount == Decimal("26.00")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert accrual.signed_base_amount + match.adjustment.signed_base_amount == Decimal("30.00")
