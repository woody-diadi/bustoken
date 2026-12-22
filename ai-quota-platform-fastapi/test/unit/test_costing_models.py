"""Schema contracts for procurement cost, FX, subscription, and reconciliation."""

# 模块说明：实现 test_costing_models 的职责、边界和可观察行为。

# 装配 Iterable 依赖，使 test_costing_models 使用标准接口完成其职责
from collections.abc import Iterable

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import CheckConstraint, Numeric, UniqueConstraint

# 复用真实实现 app.domains.costing，避免在本模块复制其规则
from app.domains.costing import __all__ as costing_exports

# 复用真实实现 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import (
    EnterpriseFxRateVersion,
    FinancialBudgetPeriod,
    ProviderAccountCostRateLine,
    ProviderAccountCostVersion,
    ProviderStatementItem,
    ReconciliationBatch,
    ReconciliationMatch,
    RequestCostProjection,
    SubscriptionBillingCycle,
    SubscriptionCostPeriod,
    UsageCostEntry,
    UsageCostProjection,
)


# 准备 COSTING_MODELS，作为当前流程的中间状态或输出数据。
COSTING_MODELS = (
    ProviderAccountCostVersion,
    ProviderAccountCostRateLine,
    EnterpriseFxRateVersion,
    SubscriptionBillingCycle,
    SubscriptionCostPeriod,
    UsageCostEntry,
    UsageCostProjection,
    RequestCostProjection,
    FinancialBudgetPeriod,
    ReconciliationBatch,
    ProviderStatementItem,
    ReconciliationMatch,
)


# 业务意图：为测试场景构造 方法 _checks 所需的输入、状态或替身。
def _checks(model) -> str:
    """为测试场景构造 方法 _checks 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return " ".join(
        " ".join(str(constraint.sqltext).split())
        for constraint in model.__table__.constraints
        if isinstance(constraint, CheckConstraint)
    )


# 业务意图：为测试场景构造 方法 _unique_sets 所需的输入、状态或替身。
def _unique_sets(model) -> set[tuple[str, ...]]:
    """为测试场景构造 方法 _unique_sets 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        tuple(constraint.columns.keys())
        for constraint in model.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    }


# 业务意图：为测试场景构造 方法 _assert_amount_columns 所需的输入、状态或替身。
def _assert_amount_columns(model, names: Iterable[str]) -> None:
    """为测试场景构造 方法 _assert_amount_columns 所需的输入、状态或替身。"""
    # 遍历 names，逐项执行当前集合的处理逻辑。
    for name in names:
        # 准备 column_type，作为当前流程的中间状态或输出数据。
        column_type = model.__table__.c[name].type
        # 保证内部不变量成立，避免无效状态继续传播。
        assert isinstance(column_type, Numeric), f"{model.__tablename__}.{name}"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (column_type.precision, column_type.scale) == (24, 12)


# 业务意图：验证 方法 test_costing_exports_all_target_models_without_cost_segments 覆盖的业务场景、约束条件和异常边界。
def test_costing_exports_all_target_models_without_cost_segments() -> None:
    """验证 方法 test_costing_exports_all_target_models_without_cost_segments 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(costing_exports) == {model.__name__ for model in COSTING_MODELS}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {model.__tablename__ for model in COSTING_MODELS} == {
        "provider_account_cost_versions",
        "provider_account_cost_rate_lines",
        "enterprise_fx_rate_versions",
        "subscription_billing_cycles",
        "subscription_cost_periods",
        "usage_cost_entries",
        "usage_cost_projections",
        "request_cost_projections",
        "financial_budget_periods",
        "reconciliation_batches",
        "provider_statement_items",
        "reconciliation_matches",
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "subscription_cost_segments" not in {model.__tablename__ for model in COSTING_MODELS}


# 业务意图：验证 方法 test_cost_versions_separate_payg_subscription_and_zero_cost 覆盖的业务场景、约束条件和异常边界。
def test_cost_versions_separate_payg_subscription_and_zero_cost() -> None:
    """验证 方法 test_cost_versions_separate_payg_subscription_and_zero_cost 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _checks 获取 version_checks，供后续业务分支继续处理。
    version_checks = _checks(ProviderAccountCostVersion)
    # 调用 _checks 获取 line_checks，供后续业务分支继续处理。
    line_checks = _checks(ProviderAccountCostRateLine)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert "cost_mode IN ('payg','subscription','zero_cost')" in version_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "pricing_strategy IN ('dimension_rates','statement_only')" in version_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "cost_mode = 'zero_cost'" in version_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "subscription_fee_amount" in version_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "unit_size > 0" in line_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "settlement_unit_rate >= 0" in line_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("provider_account_id", "version_no") in _unique_sets(ProviderAccountCostVersion)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ProviderAccountCostVersion.__table__.info["immutable_after_activation"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ProviderAccountCostRateLine.__table__.info["immutable"] is True
    # 调用 _assert_amount_columns 完成当前阶段的外部交互或状态处理。
    _assert_amount_columns(
        ProviderAccountCostVersion,
        (
            "minimum_charge",
            "subscription_fee_amount",
        ),
    )
    # 调用 _assert_amount_columns 完成当前阶段的外部交互或状态处理。
    _assert_amount_columns(
        ProviderAccountCostRateLine,
        ("unit_size", "settlement_unit_rate", "band_start_quantity", "band_end_quantity"),
    )


# 业务意图：验证 方法 test_enterprise_fx_is_versioned_and_immutable_after_publish 覆盖的业务场景、约束条件和异常边界。
def test_enterprise_fx_is_versioned_and_immutable_after_publish() -> None:
    """验证 方法 test_enterprise_fx_is_versioned_and_immutable_after_publish 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _checks 获取 checks，供后续业务分支继续处理。
    checks = _checks(EnterpriseFxRateVersion)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert "rate > 0" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "source_type IN ('manual','provider_statement','finance_system')" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("enterprise_id", "from_currency", "to_currency", "version_no") in _unique_sets(EnterpriseFxRateVersion)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert EnterpriseFxRateVersion.__table__.info["immutable_after_publish"] is True
    # 调用 _assert_amount_columns 完成当前阶段的外部交互或状态处理。
    _assert_amount_columns(EnterpriseFxRateVersion, ("rate",))


# 业务意图：验证 方法 test_subscription_cost_period_is_formal_recognition_unit 覆盖的业务场景、约束条件和异常边界。
def test_subscription_cost_period_is_formal_recognition_unit() -> None:
    """验证 方法 test_subscription_cost_period_is_formal_recognition_unit 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _checks 获取 cycle_checks，供后续业务分支继续处理。
    cycle_checks = _checks(SubscriptionBillingCycle)
    # 调用 _checks 获取 period_checks，供后续业务分支继续处理。
    period_checks = _checks(SubscriptionCostPeriod)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert SubscriptionBillingCycle.__table__.info["allocation_interval"] == "[start,end)"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert SubscriptionCostPeriod.__table__.info["formal_recognition_period"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "allocated_base_cost + idle_base_cost = base_fee_amount" in cycle_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "allocated_base_cost + idle_base_cost = recognition_base_amount" in period_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "unresolved_attempt_count_at_close >= 0" in cycle_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "unresolved_attempt_count_at_close >= 0" in period_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("subscription_cycle_id", "period_no") in _unique_sets(SubscriptionCostPeriod)
    # 调用 _assert_amount_columns 完成当前阶段的外部交互或状态处理。
    _assert_amount_columns(
        SubscriptionBillingCycle,
        ("base_fee_amount", "total_usage_quota_eq", "allocated_base_cost", "idle_base_cost"),
    )
    # 调用 _assert_amount_columns 完成当前阶段的外部交互或状态处理。
    _assert_amount_columns(
        SubscriptionCostPeriod,
        ("recognition_base_amount", "total_usage_quota_eq", "allocated_base_cost", "idle_base_cost"),
    )


# 业务意图：验证 方法 test_usage_cost_ledger_is_signed_by_direction_and_reversal 覆盖的业务场景、约束条件和异常边界。
def test_usage_cost_ledger_is_signed_by_direction_and_reversal() -> None:
    """验证 方法 test_usage_cost_ledger_is_signed_by_direction_and_reversal 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _checks 获取 entry_checks，供后续业务分支继续处理。
    entry_checks = _checks(UsageCostEntry)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert UsageCostEntry.__table__.info["immutable"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert UsageCostEntry.__table__.info["sign_from_direction"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "direction IN ('debit','credit')" in entry_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "entry_type = 'reversal'" in entry_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "zero_quota_eq_unallocated" in entry_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("enterprise_id", "idempotency_key") in _unique_sets(UsageCostEntry)
    # 调用 _assert_amount_columns 完成当前阶段的外部交互或状态处理。
    _assert_amount_columns(
        UsageCostEntry,
        ("quota_eq_amount", "settlement_amount", "fx_rate_to_base", "base_amount"),
    )

    # 遍历 (UsageCostProjection, RequestCostProjection)，逐项执行当前集合的处理逻辑。
    for projection in (UsageCostProjection, RequestCostProjection):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert projection.__table__.info["projection"] is True
        # 保证内部不变量成立，避免无效状态继续传播。
        assert projection.__table__.info["signed_net_amounts"] is True
        # 调用 _assert_amount_columns 完成当前阶段的外部交互或状态处理。
        _assert_amount_columns(
            projection,
            ("recognized_base_cost", "statement_confirmed_base_cost"),
        )


# 业务意图：验证 方法 test_reconciliation_owns_cost_adjustments_not_usage_fact_aliases 覆盖的业务场景、约束条件和异常边界。
def test_reconciliation_owns_cost_adjustments_not_usage_fact_aliases() -> None:
    """验证 方法 test_reconciliation_owns_cost_adjustments_not_usage_fact_aliases 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 match，作为当前流程的中间状态或输出数据。
    match = ReconciliationMatch.__table__
    # 调用 _checks 获取 checks，供后续业务分支继续处理。
    checks = _checks(ReconciliationMatch)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"usage_cost_entry_id", "supersedes_match_id", "allocation_scope"} <= set(match.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "adjustment_usage_record_id" not in match.c
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "usage_cost_entry_id IS NULL OR status = 'confirmed'" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ReconciliationBatch.__table__.info["recoverable_batch"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ProviderStatementItem.__table__.info["immutable"] is True


# 业务意图：验证 方法 test_financial_budget_is_non_gating_cost_projection 覆盖的业务场景、约束条件和异常边界。
def test_financial_budget_is_non_gating_cost_projection() -> None:
    """验证 方法 test_financial_budget_is_non_gating_cost_projection 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 table，作为当前流程的中间状态或输出数据。
    table = FinancialBudgetPeriod.__table__
    # 调用 _checks 获取 checks，供后续业务分支继续处理。
    checks = _checks(FinancialBudgetPeriod)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert table.info["gates_gateway"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "scope_type IN ('enterprise','department','project')" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "warning_ratio > 0 AND warning_ratio <= 1" in checks
    # 调用 _assert_amount_columns 完成当前阶段的外部交互或状态处理。
    _assert_amount_columns(FinancialBudgetPeriod, ("planned_amount",))
