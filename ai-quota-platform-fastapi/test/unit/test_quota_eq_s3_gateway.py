"""S3 gateway route-bound pricing, reservation, and settlement contracts."""

# 模块说明：实现 test_quota_eq_s3_gateway 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime 依赖，使 test_quota_eq_s3_gateway 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 test_quota_eq_s3_gateway 使用标准接口完成其职责
from decimal import Decimal

# 装配 pytest 依赖，使 test_quota_eq_s3_gateway 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting.application，避免在本模块复制其规则
from app.domains.accounting.application import (
    RecordGovernanceUsageCommand,
    ReplaceUsageCommand,
    UsageAccountingService,
    build_governance_usage_fact,
)

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import (
    AccountingScope,
    ModelCollectionIdentity,
    EvidenceMode,
    CollectionAliasIdentity,
    ModelIdentitySnapshot,
    NormalizedQuantitySnapshot,
    ScopeSnapshot,
    UsageFactContext,
    UsageQuality,
)

# 复用真实实现 app.domains.accounting.fakes，避免在本模块复制其规则
from app.domains.accounting.fakes import (
    FakeAccountingStore,
    FakeAccountingUnitOfWorkFactory,
)

# 复用真实实现 app.domains.accounting.gateway_pricing，避免在本模块复制其规则
from app.domains.accounting.gateway_pricing import (
    FrozenAttemptPricing,
    billable_usage_from_normalized,
)

# 复用真实实现 app.domains.accounting.normalization，避免在本模块复制其规则
from app.domains.accounting.normalization import normalize_provider_usage

# 复用真实实现 app.domains.accounting.pricing_contracts，避免在本模块复制其规则
from app.domains.accounting.pricing_contracts import (
    GovernancePricingError,
    GovernancePricingMode,
    GovernancePricingRuleSnapshot,
    NativeDimensionRateSnapshot,
    NativeUnitKind,
    PricingRuleScope,
)


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 30, 2, tzinfo=UTC)


# 业务意图：为测试场景构造 方法 _frozen_pricing 所需的输入、状态或替身。
def _frozen_pricing(
    *,
    provider_id: int,
    provider_account_id: int,
    rule_id: int,
    output_rate: str,
) -> FrozenAttemptPricing:
    """为测试场景构造 方法 _frozen_pricing 所需的输入、状态或替身。"""
    # 调用 GovernancePricingRuleSnapshot 获取 rule，供后续业务分支继续处理。
    rule = GovernancePricingRuleSnapshot(
        id=rule_id,
        enterprise_id=7,
        provider_id=provider_id,
        scope_type=PricingRuleScope.PROVIDER_DEFAULT,
        version_no=1,
        pricing_mode=GovernancePricingMode.PAYG,
        native_unit_kind=NativeUnitKind.CURRENCY,
        native_unit_code="CNY",
        native_to_quota_eq_rate=Decimal("1"),
        # 场景差异改用供应商倍率表达，原价仍来自已绑定的统一目录。
        upstream_billing_multiplier=Decimal(output_rate),
        catalog_snapshot={"id": 301},
        effective_from=NOW,
        checksum=f"{rule_id:064x}",
        rate_lines=(
            NativeDimensionRateSnapshot(
                usage_dimension="output_tokens",
                quantity_unit="token",
                unit_size=Decimal("1"),
                # 固定原价为 1，让不同路线的差异仅来自各自倍率。
                native_unit_rate=Decimal("1"),
                collection_id=10,
            ),
        ),
    )
    # 调用 calculate_payg 获取 estimate，供后续业务分支继续处理。
    estimate = rule.calculate_payg(
        billable_usage_from_normalized(
            NormalizedQuantitySnapshot(input_tokens=0, output_tokens=10),
            evidence={"quality": "upper_bound_estimate"},
        ),
        collection_id=10,
        occurred_at=NOW,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return FrozenAttemptPricing(
        provider_id=provider_id,
        provider_account_id=provider_account_id,
        provider_model_id=100 + provider_id,
        collection_id=10,
        service_tier="default",
        rule=rule,
        estimate=estimate,
    )


# 业务意图：验证 方法 test_selected_providers_freeze_different_reservations_and_actual_settlement 覆盖的业务场景、约束条件和异常边界。
def test_selected_providers_freeze_different_reservations_and_actual_settlement() -> None:
    """验证 方法 test_selected_providers_freeze_different_reservations_and_actual_settlement 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _frozen_pricing 获取 first，供后续业务分支继续处理。
    first = _frozen_pricing(
        provider_id=20,
        provider_account_id=200,
        rule_id=21,
        output_rate="1",
    )
    # 调用 _frozen_pricing 获取 second，供后续业务分支继续处理。
    second = _frozen_pricing(
        provider_id=30,
        provider_account_id=300,
        rule_id=31,
        output_rate="3",
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.route_key != second.route_key
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.quota_eq_amount == Decimal("10.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert second.quota_eq_amount == Decimal("30.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.value_actual(
        NormalizedQuantitySnapshot(input_tokens=0, output_tokens=4),
        evidence={"upstream_request_id": "usage-1"},
        occurred_at=NOW,
    ).quota_eq_amount == Decimal("4.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert second.value_actual(
        NormalizedQuantitySnapshot(input_tokens=0, output_tokens=4),
        evidence={"upstream_request_id": "usage-2"},
        occurred_at=NOW,
    ).quota_eq_amount == Decimal("12.000000000000")


# 业务意图：验证 方法 test_sticky_attempt_restores_the_exact_route_rule_and_estimate 覆盖的业务场景、约束条件和异常边界。
def test_sticky_attempt_restores_the_exact_route_rule_and_estimate() -> None:
    """验证 方法 test_sticky_attempt_restores_the_exact_route_rule_and_estimate 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _frozen_pricing 获取 original，供后续业务分支继续处理。
    original = _frozen_pricing(
        provider_id=20,
        provider_account_id=200,
        rule_id=21,
        output_rate="1.25",
    )

    # 调用 from_json 获取 restored，供后续业务分支继续处理。
    restored = FrozenAttemptPricing.from_json(original.to_json())

    # 保证内部不变量成立，避免无效状态继续传播。
    assert restored.route_key == original.route_key
    # 保证内部不变量成立，避免无效状态继续传播。
    assert restored.rule.id == original.rule.id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert restored.rule.checksum == original.rule.checksum
    # 保证内部不变量成立，避免无效状态继续传播。
    assert restored.estimate.to_json() == original.estimate.to_json()


# 业务意图：验证 方法 test_tampered_attempt_estimate_fails_closed_before_settlement 覆盖的业务场景、约束条件和异常边界。
def test_tampered_attempt_estimate_fails_closed_before_settlement() -> None:
    """验证 方法 test_tampered_attempt_estimate_fails_closed_before_settlement 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 to_json 获取 frozen，供后续业务分支继续处理。
    frozen = _frozen_pricing(
        provider_id=20,
        provider_account_id=200,
        rule_id=21,
        output_rate="1",
    ).to_json()
    # 准备 frozen['estimate']['quota_eq_amount']，作为当前流程的中间状态或输出数据。
    frozen["estimate"]["quota_eq_amount"] = "9"

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(
        GovernancePricingError,
        match="frozen_pricing_estimate_integrity_failed",
    ):
        # 调用 from_json 完成当前阶段的外部交互或状态处理。
        FrozenAttemptPricing.from_json(frozen)


# 业务意图：验证 方法 test_usage_correction_reuses_the_attempt_frozen_rule 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_usage_correction_reuses_the_attempt_frozen_rule() -> None:
    """验证 方法 test_usage_correction_reuses_the_attempt_frozen_rule 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _frozen_pricing 获取 pricing，供后续业务分支继续处理。
    pricing = _frozen_pricing(
        provider_id=20,
        provider_account_id=200,
        rule_id=21,
        output_rate="2",
    )
    # 调用 ModelCollectionIdentity 获取 model，供后续业务分支继续处理。
    model = ModelCollectionIdentity(10, "provider-model", "provider-family")
    # 调用 CollectionAliasIdentity 获取 alias，供后续业务分支继续处理。
    alias = CollectionAliasIdentity(
        12,
        "client-model",
        "client-model",
        "openai_chat",
        "alias-v1",
        model,
    )
    # 调用 UsageFactContext 获取 context，供后续业务分支继续处理。
    context = UsageFactContext(
        enterprise_id=7,
        request_id="request-s3-correction",
        provider_attempt_id=81,
        quota_reservation_id=91,
        scope=ScopeSnapshot(
            accounting_scope=AccountingScope.DEPARTMENT,
            user_id=2,
            user_primary_department_id=3,
            access_key_id=4,
            department_id=3,
        ),
        provider_id=20,
        provider_scope_key="enterprise:7",
        provider_account_id=200,
        account_scope_key="enterprise:7",
        client_type="openai_chat",
        routing_snapshot={"attempt_no": 1},
        model_identity=ModelIdentitySnapshot(
            requested_model_raw="client-model",
            collection_alias=alias,
            served_collection=model,
            valuation_model=model,
        ),
        normalized_service_tier="default",
        quota_eq_rate_catalog_id=None,
        stream=False,
    )

    # 业务意图：为测试场景构造 方法 normalization 所需的输入、状态或替身。
    def normalization(output_tokens: int, evidence_version: str):
        """为测试场景构造 方法 normalization 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return normalize_provider_usage(
            {
                "id": f"upstream-{evidence_version}",
                "model": "provider-model",
                "usage": {
                    "prompt_tokens": 0,
                    "completion_tokens": output_tokens,
                    "total_tokens": output_tokens,
                },
            },
            "openai_chat",
            evidence_version=evidence_version,
        )

    # 调用 build_governance_usage_fact 获取 original，供后续业务分支继续处理。
    original = build_governance_usage_fact(
        RecordGovernanceUsageCommand(
            context=context,
            normalization=normalization(4, "1"),
            pricing=pricing,
            usage_quality=UsageQuality.EXACT,
            evidence_mode=EvidenceMode.RESPONSE_USAGE,
            evidence_snapshot={"source": "response_usage"},
            accounted_at=NOW,
        )
    )
    # 调用 FakeAccountingStore 获取 store，供后续业务分支继续处理。
    store = FakeAccountingStore()
    # 调用 FakeAccountingUnitOfWorkFactory 获取 factory，供后续业务分支继续处理。
    factory = FakeAccountingUnitOfWorkFactory(store)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with factory() as uow:
        # 调用 append_fact 获取 original，供后续业务分支继续处理。
        original = await uow.repository.append_fact(original)
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await uow.commit()
    # 调用 UsageAccountingService 获取 service，供后续业务分支继续处理。
    service = UsageAccountingService(factory)

    # 调用 replace_usage 获取 result，供后续业务分支继续处理。
    result = await service.replace_usage(
        ReplaceUsageCommand(
            enterprise_id=7,
            target_fact_id=original.id,
            normalization=normalization(5, "2"),
            usage_quality=UsageQuality.EXACT,
            evidence_mode=EvidenceMode.RESPONSE_USAGE,
            evidence_snapshot={"source": "provider_correction"},
            reason_code="provider_correction",
            corrected_at=NOW,
        )
    )

    # 准备 replacement，作为当前流程的中间状态或输出数据。
    replacement = result.correction.replacement
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.correction.reversal.quota_eq_amount == Decimal("8.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert replacement.quota_eq_amount == Decimal("10.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert replacement.governance_pricing_snapshot is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        replacement.governance_pricing_snapshot["attempt_pricing"]["pricing_rule"]["checksum"] == pricing.rule.checksum
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert service.recalculate_fact(replacement) == replacement.quota_eq_amount
