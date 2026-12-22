"""S4 REQUEST subscriptions, local governance, and quota-grant contracts."""

# 模块说明：实现 test_quota_eq_s4_request_local_grants 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime 依赖，使 test_quota_eq_s4_request_local_grants 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 test_quota_eq_s4_request_local_grants 使用标准接口完成其职责
from decimal import Decimal

# 装配 Path 依赖，使 test_quota_eq_s4_request_local_grants 使用标准接口完成其职责
# 装配 pytest 依赖，使 test_quota_eq_s4_request_local_grants 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import NormalizedQuantitySnapshot

# 复用真实实现 app.domains.accounting.gateway_pricing，避免在本模块复制其规则
from app.domains.accounting.gateway_pricing import FrozenAttemptPricing

# 复用真实实现 app.domains.accounting.pricing_contracts，避免在本模块复制其规则
from app.domains.accounting.pricing_contracts import (
    GovernancePricingError,
    GovernancePricingMode,
    GovernancePricingRuleSnapshot,
    NativeUnitKind,
    PricingRuleScope,
)

# 复用真实实现 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import CostingError

# 复用真实实现 app.domains.costing.version_mutations，避免在本模块复制其规则
from app.domains.costing.version_mutations import _periodic_cost_breakdown

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderAccount


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 30, 4, tzinfo=UTC)






















# 业务意图：验证 方法 test_local_period_costs_do_not_infer_governance_exemption 覆盖的业务场景、约束条件和异常边界。
def test_local_period_costs_do_not_infer_governance_exemption() -> None:
    """验证 方法 test_local_period_costs_do_not_infer_governance_exemption 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _periodic_cost_breakdown 获取 breakdown，供后续业务分支继续处理。
    breakdown = _periodic_cost_breakdown(
        {
            "subscription_fee_amount": "100",
            "periodic_cost_breakdown": {
                "server": "15",
                "gpu": "60",
                "network": "10",
                "operations": "15",
            },
        },
        mode="subscription",
    )
    # 调用 join 获取 governance_check，供后续业务分支继续处理。
    governance_check = " ".join(
        str(constraint.sqltext)
        for constraint in ProviderAccount.__table__.constraints
        if hasattr(constraint, "sqltext")
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert breakdown == {
        "server": "15",
        "gpu": "60",
        "network": "10",
        "operations": "15",
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "governance_mode IN ('payg','exempt')" in governance_check
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "system_zero_cost" not in ProviderAccount.__table__.c.governance_mode.name
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CostingError, match="periodic_cost_breakdown_total_mismatch"):
        # 调用 _periodic_cost_breakdown 完成当前阶段的外部交互或状态处理。
        _periodic_cost_breakdown(
            {
                "subscription_fee_amount": "100",
                "periodic_cost_breakdown": {"gpu": "99"},
            },
            mode="subscription",
        )


# 业务意图：验证 方法 test_explicit_exemption_requires_approval_and_freezes_zero_q 覆盖的业务场景、约束条件和异常边界。
def test_explicit_exemption_requires_approval_and_freezes_zero_q() -> None:
    """验证 方法 test_explicit_exemption_requires_approval_and_freezes_zero_q 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 GovernancePricingRuleSnapshot 获取 rule，供后续业务分支继续处理。
    rule = GovernancePricingRuleSnapshot(
        id=402,
        enterprise_id=7,
        provider_id=20,
        provider_account_id=200,
        scope_type=PricingRuleScope.ACCOUNT_CONTRACT,
        version_no=1,
        pricing_mode=GovernancePricingMode.EXEMPT,
        native_unit_kind=NativeUnitKind.NONE,
        native_unit_code="NONE",
        native_to_quota_eq_rate=Decimal("0"),
        effective_from=NOW,
        checksum="5" * 64,
    )
    # 准备 policy，作为当前流程的中间状态或输出数据。
    policy = {
        "mode": "exempt",
        "reason": "approved internal service",
        "approved_by_user_id": 9,
        "approved_at": NOW.isoformat(),
    }

    # 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
    from app.domains.accounting.contracts import canonical_digest

    # 调用 canonical_digest 获取 policy['policy_checksum']，供后续业务分支继续处理。
    policy["policy_checksum"] = canonical_digest(policy)
    # 调用 FrozenAttemptPricing 获取 frozen，供后续业务分支继续处理。
    frozen = FrozenAttemptPricing(
        provider_id=20,
        provider_account_id=200,
        provider_model_id=300,
        collection_id=10,
        service_tier="default",
        rule=rule,
        estimate=rule.calculate_exempt(),
        governance_policy=policy,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    # Exempt storage preserves null billable usage and approval evidence without requiring tier prices.
    restored = FrozenAttemptPricing.from_snapshot(frozen.to_snapshot())
    # 核对 restored.to_json、frozen.to_json 满足 explicit_exemption_requires_approval_and_freezes_zero_q 的预期契约
    assert restored.to_json() == frozen.to_json()
    # 核对 restored、restored.for_service_tier 满足 explicit_exemption_requires_approval_and_freezes_zero_q 的预期契约
    assert restored.for_service_tier("flex") is restored
    # 核对 frozen.quota_eq_amount、Decimal 满足 explicit_exemption_requires_approval_and_freezes_zero_q 的预期契约
    assert frozen.quota_eq_amount == Decimal("0E-12")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert frozen.value_actual(
        NormalizedQuantitySnapshot(10, 20),
        evidence={"source": "local"},
        occurred_at=NOW,
    ).quota_eq_amount == Decimal("0E-12")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernancePricingError, match="gateway_exemption_approval_required"):
        # 调用 FrozenAttemptPricing 完成当前阶段的外部交互或状态处理。
        FrozenAttemptPricing(
            provider_id=20,
            provider_account_id=200,
            provider_model_id=300,
            collection_id=10,
            service_tier="default",
            rule=rule,
            estimate=rule.calculate_exempt(),
        )
