"""S1 provider-native PAYG/REQUEST pricing contracts and rule resolution."""

# 模块说明：实现 test_quota_eq_s1_pricing 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime, timedelta 依赖，使 test_quota_eq_s1_pricing 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_quota_eq_s1_pricing 使用标准接口完成其职责
from decimal import Decimal

# 装配 pytest 依赖，使 test_quota_eq_s1_pricing 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import CheckConstraint

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# 复用真实实现 app.domains.accounting.pricing_contracts，避免在本模块复制其规则
from app.domains.accounting.pricing_contracts import (
    ActualBillingEvidence,
    BillableUsageSnapshot,
    GovernancePricingError,
    GovernancePricingMode,
    GovernancePricingRuleSnapshot,
    NativeDimensionRateSnapshot,
    NativeUnitKind,
    PricingRuleScope,
)

# 复用真实实现 app.domains.accounting.pricing_models，避免在本模块复制其规则
from app.domains.accounting.pricing_models import (
    QuotaEqPricingRuleVersion,
)

# 复用真实实现 app.domains.accounting.pricing_resolver，避免在本模块复制其规则
from app.domains.accounting.pricing_resolver import (
    GovernancePricingRuleResolver,
    PricingRuleResolutionContext,
    ensure_non_overlapping_rule_versions,
)

# 复用真实实现 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountQuotaWindow


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 29, tzinfo=UTC)


# 业务意图：为测试场景构造 方法 _line 所需的输入、状态或替身。
def _line(
    dimension: str,
    rate: str,
    *,
    profile_id: int = 11,
) -> NativeDimensionRateSnapshot:
    """为测试场景构造 方法 _line 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return NativeDimensionRateSnapshot(
        usage_dimension=dimension,
        quantity_unit="token",
        unit_size=Decimal("1000000"),
        native_unit_rate=Decimal(rate),
        collection_id=10,
    )


# 业务意图：为测试场景构造 方法 _payg_rule 所需的输入、状态或替身。
def _payg_rule(
    *,
    rule_id: int = 1,
    scope: PricingRuleScope = PricingRuleScope.PROVIDER_DEFAULT,
    provider_account_id: int | None = None,
    effective_from: datetime = NOW - timedelta(days=1),
    effective_to: datetime | None = None,
    multiplier: Decimal | None = Decimal("0.2"),
    native_rate: Decimal = Decimal("1"),
) -> GovernancePricingRuleSnapshot:
    """为测试场景构造 方法 _payg_rule 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return GovernancePricingRuleSnapshot(
        id=rule_id,
        enterprise_id=7,
        provider_id=20,
        provider_account_id=provider_account_id,
        scope_type=scope,
        version_no=rule_id,
        pricing_mode=GovernancePricingMode.PAYG,
        native_unit_kind=NativeUnitKind.CURRENCY,
        native_unit_code="CNY",
        native_to_quota_eq_rate=native_rate,
        upstream_billing_multiplier=multiplier,
        minimum_native_charge=Decimal("0"),
        effective_from=effective_from,
        effective_to=effective_to,
        checksum="a" * 64,
        # 按量规则必须绑定企业原价目录，否则禁止参与计算。
        catalog_snapshot={"id": 301},
        rate_lines=(_line("input_tokens", "5"), _line("output_tokens", "10")),
    )




# 业务意图：为测试场景构造 方法 _checks 所需的输入、状态或替身。
def _checks(model: type) -> str:
    """为测试场景构造 方法 _checks 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return " ".join(
        " ".join(str(item.sqltext).split()) for item in model.__table__.constraints if isinstance(item, CheckConstraint)
    )


# 业务意图：验证 方法 test_payg_uses_b_then_m_then_r_exactly_once 覆盖的业务场景、约束条件和异常边界。
def test_payg_uses_b_then_m_then_r_exactly_once() -> None:
    """验证 方法 test_payg_uses_b_then_m_then_r_exactly_once 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 BillableUsageSnapshot 获取 usage，供后续业务分支继续处理。
    usage = BillableUsageSnapshot(
        {"input_tokens": Decimal("0"), "output_tokens": Decimal("1000000")},
        evidence={"source": "provider_response", "raw_total_tokens": 1000000},
    )

    # 调用 calculate_payg 获取 result，供后续业务分支继续处理。
    # 显式传入准入时点，使峰谷选择具有可复算的时间依据。
    result = _payg_rule().calculate_payg(usage, collection_id=10, occurred_at=NOW)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.baseline_native_amount == Decimal("10")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.native_amount == Decimal("2.0")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.quota_eq_amount == Decimal("2.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.billable_usage is usage


# 业务意图：验证 方法 test_payg_billable_dimensions_reject_analytical_totals_and_missing_rates 覆盖的业务场景、约束条件和异常边界。
def test_payg_billable_dimensions_reject_analytical_totals_and_missing_rates() -> None:
    """验证 方法 test_payg_billable_dimensions_reject_analytical_totals_and_missing_rates 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="total_tokens"):
        # 调用 BillableUsageSnapshot 完成当前阶段的外部交互或状态处理。
        BillableUsageSnapshot({"total_tokens": Decimal("100")})

    # 调用 BillableUsageSnapshot 获取 usage，供后续业务分支继续处理。
    usage = BillableUsageSnapshot({"reasoning_tokens": Decimal("2")})
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernancePricingError) as exc_info:
        # 调用 calculate_payg 完成当前阶段的外部交互或状态处理。
        # 缺维度测试也提供合法准入时点，确保拒绝确实来自价格缺失。
        _payg_rule().calculate_payg(usage, collection_id=10, occurred_at=NOW)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert exc_info.value.code == "pricing_rule_dimensions_missing"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert exc_info.value.details == {"dimensions": ["reasoning_tokens"]}

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernancePricingError) as model_exc_info:
        # 调用 calculate_payg 完成当前阶段的外部交互或状态处理。
        _payg_rule().calculate_payg(
            BillableUsageSnapshot({"output_tokens": Decimal("1")}),
            collection_id=99,
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert model_exc_info.value.code == "pricing_rule_model_rates_missing"






# 业务意图：验证 方法 test_payg_missing_or_invalid_m_and_r_fail_explicitly 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize(
    ("multiplier", "native_rate", "message"),
    [
        (None, Decimal("1"), "upstream_billing_multiplier"),
        (Decimal("0.2"), Decimal("NaN"), "finite Decimal"),
        (Decimal("0"), Decimal("1"), "must be positive"),
    ],
)
def test_payg_missing_or_invalid_m_and_r_fail_explicitly(
    multiplier: Decimal | None,
    native_rate: Decimal,
    message: str,
) -> None:
    """验证 方法 test_payg_missing_or_invalid_m_and_r_fail_explicitly 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match=message):
        # 调用 _payg_rule 完成当前阶段的外部交互或状态处理。
        _payg_rule(multiplier=multiplier, native_rate=native_rate)


# 业务意图：验证 方法 test_actual_bill_change_cannot_change_frozen_governance_result 覆盖的业务场景、约束条件和异常边界。
def test_actual_bill_change_cannot_change_frozen_governance_result() -> None:
    """验证 方法 test_actual_bill_change_cannot_change_frozen_governance_result 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 calculate_payg 获取 result，供后续业务分支继续处理。
    result = _payg_rule().calculate_payg(
        BillableUsageSnapshot({"output_tokens": Decimal("1000000")}),
        # 计费时点固定在测试准入，结果不受运行日期影响。
        collection_id=10, occurred_at=NOW,
    )
    # 调用 ActualBillingEvidence 获取 full_bill，供后续业务分支继续处理。
    full_bill = ActualBillingEvidence(Decimal("2"), "CNY", "provider_statement", NOW)
    # 调用 ActualBillingEvidence 获取 discounted_bill，供后续业务分支继续处理。
    discounted_bill = ActualBillingEvidence(Decimal("1.6"), "CNY", "provider_statement", NOW)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert full_bill.amount != discounted_bill.amount
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.native_amount == Decimal("2.0")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.quota_eq_amount == Decimal("2.000000000000")


# 业务意图：验证 方法 test_overlapping_versions_fail_before_publication 覆盖的业务场景、约束条件和异常边界。
def test_overlapping_versions_fail_before_publication() -> None:
    """验证 方法 test_overlapping_versions_fail_before_publication 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _payg_rule 获取 first，供后续业务分支继续处理。
    first = _payg_rule(rule_id=1, effective_to=NOW + timedelta(days=1))
    # 调用 _payg_rule 获取 second，供后续业务分支继续处理。
    second = _payg_rule(rule_id=2, effective_from=NOW)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernancePricingError) as exc_info:
        # 调用 ensure_non_overlapping_rule_versions 完成当前阶段的外部交互或状态处理。
        ensure_non_overlapping_rule_versions((first, second))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert exc_info.value.code == "pricing_rule_effective_interval_overlap"


# 业务意图：封装测试场景使用的类型 _RuleSource 状态、数据或协议替身。
class _RuleSource:
    """封装测试场景使用的类型 _RuleSource 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, rules: tuple[GovernancePricingRuleSnapshot, ...]) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.rules，作为当前流程的中间状态或输出数据。
        self.rules = rules

    # 业务意图：为测试场景构造 方法 find_candidates 所需的输入、状态或替身。
    async def find_candidates(
        self,
        _context: PricingRuleResolutionContext,
    ) -> tuple[GovernancePricingRuleSnapshot, ...]:
        """为测试场景构造 方法 find_candidates 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.rules


# 业务意图：验证 方法 test_resolver_uses_account_override_and_supplier_default 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_resolver_uses_account_override_and_supplier_default() -> None:
    """验证 方法 test_resolver_uses_account_override_and_supplier_default 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _payg_rule 获取 default，供后续业务分支继续处理。
    default = _payg_rule(rule_id=1)
    # 调用 _payg_rule 获取 contract，供后续业务分支继续处理。
    contract = _payg_rule(
        rule_id=2,
        scope=PricingRuleScope.ACCOUNT_CONTRACT,
        provider_account_id=40,
        native_rate=Decimal("2"),
    )
    # 调用 GovernancePricingRuleResolver 获取 resolver，供后续业务分支继续处理。
    resolver = GovernancePricingRuleResolver(_RuleSource((default, contract)))

    # 调用 resolve 获取 resolved，供后续业务分支继续处理。
    resolved = await resolver.resolve(PricingRuleResolutionContext(7, 20, 40, NOW))

    # 保证内部不变量成立，避免无效状态继续传播。
    assert resolved.id == contract.id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert resolved.native_to_quota_eq_rate == Decimal("2")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert resolved.rate_lines == contract.rate_lines


# 业务意图：验证 方法 test_resolver_rejects_multiple_rules_at_same_priority 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_resolver_rejects_multiple_rules_at_same_priority() -> None:
    """验证 方法 test_resolver_rejects_multiple_rules_at_same_priority 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _payg_rule 获取 first，供后续业务分支继续处理。
    first = _payg_rule(
        rule_id=4,
        scope=PricingRuleScope.ACCOUNT_CONTRACT,
        provider_account_id=40,
    )
    # 调用 _payg_rule 获取 second，供后续业务分支继续处理。
    second = _payg_rule(
        rule_id=5,
        scope=PricingRuleScope.ACCOUNT_CONTRACT,
        provider_account_id=40,
    )
    # 调用 GovernancePricingRuleResolver 获取 resolver，供后续业务分支继续处理。
    resolver = GovernancePricingRuleResolver(_RuleSource((first, second)))

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernancePricingError) as exc_info:
        # 调用 resolve 完成当前阶段的外部交互或状态处理。
        await resolver.resolve(PricingRuleResolutionContext(7, 20, 40, NOW))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert exc_info.value.code == "pricing_rule_ambiguous"


# 业务意图：验证 方法 test_s1_models_encode_mode_scope_publication_and_precision_boundaries 覆盖的业务场景、约束条件和异常边界。
def test_s1_models_encode_mode_scope_publication_and_precision_boundaries() -> None:
    """验证 方法 test_s1_models_encode_mode_scope_publication_and_precision_boundaries 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
    load_domain_models()
    # 准备 tables，作为当前流程的中间状态或输出数据。
    tables = Base.metadata.tables
    # 保证内部不变量成立，避免无效状态继续传播。
    assert QuotaEqPricingRuleVersion.metadata is Base.metadata
    # 保证内部不变量成立，避免无效状态继续传播。
    # ORM 注册表必须彻底移除旧供应商价格子表，防止新库重新创建。
    assert "quota_eq_pricing_rule_rate_lines" not in tables
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "quota_eq_pricing_rule_versions",
    } <= set(tables)
    # 调用 _checks 获取 checks，供后续业务分支继续处理。
    checks = _checks(QuotaEqPricingRuleVersion)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "pricing_mode IN ('payg','exempt')" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "scope_type IN ('provider_default','account_contract')" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "native_to_quota_eq_rate >= 0" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "upstream_billing_multiplier IS NOT NULL" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "included_request_count" not in QuotaEqPricingRuleVersion.__table__.c
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "pricing_mode = 'exempt'" in checks



# 业务意图：验证 方法 test_cost_contract_no_longer_contains_reverse_rate_or_generic_request_fee 覆盖的业务场景、约束条件和异常边界。
def test_cost_contract_no_longer_contains_reverse_rate_or_generic_request_fee() -> None:
    """验证 方法 test_cost_contract_no_longer_contains_reverse_rate_or_generic_request_fee 覆盖的业务场景、约束条件和异常边界。"""

    # 复用真实实现 app.domains.costing.models，避免在本模块复制其规则
    from app.domains.costing.models import ProviderAccountCostVersion

    # 调用 set 获取 columns，供后续业务分支继续处理。
    columns = set(ProviderAccountCostVersion.__table__.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "quota_eq_to_settlement_rate" not in columns
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "billing_multiplier" not in columns
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "per_request_fee" not in columns
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "quota_eq_multiplier" not in _checks(ProviderAccountCostVersion)


# 业务意图：验证 方法 test_account_quota_window_remains_latest_projection_with_s7_reset_count 覆盖的业务场景、约束条件和异常边界。
def test_account_quota_window_remains_latest_projection_with_s7_reset_count() -> None:
    """验证 方法 test_account_quota_window_remains_latest_projection_with_s7_reset_count 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 set 获取 columns，供后续业务分支继续处理。
    columns = set(AccountQuotaWindow.__table__.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "limit_value",
        "used_value",
        "remaining_value",
        "utilization",
        "reset_at",
        "observed_at",
        "stale_at",
    } <= columns
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"current_cycle_reset_count", "reset_count_cycle_id", "last_reset_marker"} <= columns
