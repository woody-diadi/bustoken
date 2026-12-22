"""Normalization, immutable accounting, tenant isolation and corrections on frozen original prices."""

# Shared facts use the same admission snapshot contract as the production gateway.
from dataclasses import replace

# 装配 UTC, datetime 依赖，使 test_accounting_runtime 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 test_accounting_runtime 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_accounting_runtime 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_accounting_runtime 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import contracts, rate_api

# 只使用治理事实写入入口，旧目录事实命令已从生产路径移除。
from app.domains.accounting.application import RecordGovernanceUsageCommand, ReplaceUsageCommand, UsageAccountingService

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import (
    AccountingKind,
    AccountingScope,
    ModelCollectionIdentity,
    EvidenceMode,
    CollectionAliasIdentity,
    ModelIdentitySnapshot,
    ScopeSnapshot,
    UsageFactContext,
    UsageQuality,
)

# 复用真实实现 app.domains.accounting.fakes，避免在本模块复制其规则
from app.domains.accounting.fakes import FakeAccountingStore, FakeAccountingUnitOfWorkFactory

# 归一化后的实际用量必须结合生产冻结契约计算，不能另造测试估值器。
from app.domains.accounting.gateway_pricing import FrozenAttemptPricing, billable_usage_from_normalized

# 复用真实实现 app.domains.accounting.normalization，避免在本模块复制其规则
from app.domains.accounting.normalization import normalize_provider_usage, recalculate_normalization

# 复用真实实现 app.domains.accounting.pricing_contracts，避免在本模块复制其规则
from app.domains.accounting.pricing_contracts import GovernancePricingRuleSnapshot, NativeDimensionRateSnapshot


# 为 accounting_runtime 准备 NOW 场景数据
NOW = datetime(2026, 8, 7, 8, 0, tzinfo=UTC)

async def _recorded_fact(*, zero_rates=False):
    """Write a real governance fact into an atomic in-memory accounting unit of work."""
    # Include all normalized dimensions explicitly; zero is a price, not a missing entry.
    normalization = _openai_usage()
    # 为 _recorded_fact 准备 model 场景数据
    model = ModelCollectionIdentity(101, "gpt-5", "gpt-5")
    # 为 _recorded_fact 准备 alias 场景数据
    alias = CollectionAliasIdentity(401, "GPT-5", "gpt-5", None, "alias-v1", model)
    # 构造完整原价规则，免费场景明确写零，正常场景统一按千 Token 计价。
    rule = GovernancePricingRuleSnapshot(id=1, enterprise_id=1, provider_id=5, scope_type="provider_default",
        version_no=1, pricing_mode="payg", native_unit_kind="currency", native_unit_code="CNY",
        native_to_quota_eq_rate=Decimal(1), upstream_billing_multiplier=Decimal(1),
        effective_from=NOW, checksum="a"*64, catalog_snapshot={"id":301},
        rate_lines=tuple(NativeDimensionRateSnapshot(d, "token", Decimal(1000), Decimal(0 if zero_rates else 1), 101)
                         for d in ("input_tokens","output_tokens","cache_read_tokens","cache_creation_tokens","reasoning_tokens")))
    # 同一准入时点生成预估与冻结契约，事实写入沿用相同模型和画像。
    estimate = rule.calculate_payg(billable_usage_from_normalized(normalization.normalized_quantities, evidence={}),
                                  collection_id=101, occurred_at=NOW)
    # 为 _recorded_fact 准备 pricing 场景数据
    pricing = FrozenAttemptPricing(5, 6, 7, 101, "default", rule, estimate)
    # 账务上下文携带与冻结路线一致的企业、账号、模型和目录身份。
    context = UsageFactContext(enterprise_id=1, request_id="req-1", provider_attempt_id=11, quota_reservation_id=21,
        scope=ScopeSnapshot(accounting_scope=AccountingScope.DEPARTMENT,user_id=2,user_primary_department_id=3,access_key_id=4,department_id=3),
        provider_id=5,provider_scope_key="enterprise:1",provider_account_id=6,account_scope_key="enterprise:1",
        client_type="openai_chat",routing_snapshot={"policy_version":1},
        model_identity=ModelIdentitySnapshot("GPT-5",alias,model,model),normalized_service_tier="default",
        quota_eq_rate_catalog_id=301,stream=False)
    # 原子内存工作单元同时写事实与 outbox，后续测试可检查幂等和修正。
    store = FakeAccountingStore()
    # 为 _recorded_fact 准备 service 场景数据
    service = UsageAccountingService(FakeAccountingUnitOfWorkFactory(store))
    # 保留 result 的实际执行结果，供 _recorded_fact 核对行为
    result = await service.record_usage(RecordGovernanceUsageCommand(context, normalization, pricing,
        UsageQuality.EXACT, EvidenceMode.RESPONSE_USAGE, {"source":"response_usage"}, NOW))
    # 将 store、service、result、pricing 交还调用方，作为 _recorded_fact 的处理结果
    return store, service, result, pricing

def _openai_usage(*, input_tokens: int = 180, output_tokens: int = 50):
    """为测试场景构造 方法 _openai_usage 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return normalize_provider_usage(
        {
            "id": "resp-openai",
            "model": "gpt-5-provider",
            "usage": {
                "prompt_tokens": input_tokens,
                "completion_tokens": output_tokens,
                "total_tokens": input_tokens + output_tokens,
                "prompt_tokens_details": {
                    "cached_tokens": 40,
                    "cache_creation_tokens": 20,
                },
                "completion_tokens_details": {"reasoning_tokens": 10},
            },
        },
        "openai_chat",
    )


def _anthropic_usage(*, input_tokens: int = 120, output_tokens: int = 50):
    """为测试场景构造 方法 _anthropic_usage 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return normalize_provider_usage(
        {
            "id": "msg-anthropic",
            "model": "claude-provider",
            "usage": {
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cache_read_input_tokens": 40,
                "cache_creation_input_tokens": 20,
                "reasoning_tokens": 10,
            },
        },
        "anthropic_messages",
    )


@pytest.mark.asyncio
async def test_openai_and_anthropic_normalize_to_same_mutually_exclusive_quantities() -> None:
    """验证 方法 test_openai_and_anthropic_normalize_to_same_mutually_exclusive_quantities 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _openai_usage 获取 openai，供后续业务分支继续处理。
    openai = _openai_usage()
    # 调用 _anthropic_usage 获取 anthropic，供后续业务分支继续处理。
    anthropic = _anthropic_usage()

    # 保证内部不变量成立，避免无效状态继续传播。
    assert openai.normalized_quantities == anthropic.normalized_quantities
    # 保证内部不变量成立，避免无效状态继续传播。
    assert openai.normalized_quantities.to_json() == {
        "input_tokens": 120,
        "output_tokens": 40,
        "cache_read_tokens": 40,
        "cache_creation_tokens": 20,
        "reasoning_tokens": 10,
        "total_tokens": 230,
        "per_request": 1,
        "additional_quantities": {},
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert recalculate_normalization(openai) == openai.normalized_quantities
    # 保证内部不变量成立，避免无效状态继续传播。
    assert recalculate_normalization(anthropic) == anthropic.normalized_quantities


def test_normalization_rejects_cache_or_reasoning_double_count_shapes() -> None:
    """验证 方法 test_normalization_rejects_cache_or_reasoning_double_count_shapes 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="cache quantities exceed"):
        # 调用 normalize_provider_usage 完成当前阶段的外部交互或状态处理。
        normalize_provider_usage(
            {
                "usage": {
                    "prompt_tokens": 10,
                    "completion_tokens": 20,
                    "prompt_tokens_details": {"cached_tokens": 11},
                }
            },
            "openai_chat",
        )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="reasoning quantity exceeds"):
        # 调用 normalize_provider_usage 完成当前阶段的外部交互或状态处理。
        normalize_provider_usage(
            {
                "usage": {
                    "prompt_tokens": 10,
                    "completion_tokens": 5,
                    "completion_tokens_details": {"reasoning_tokens": 6},
                }
            },
            "openai_chat",
        )


def test_enterprise_catalog_principal_uses_builtin_role_and_fixed_enterprise() -> None:
    """验证 方法 test_enterprise_catalog_principal_uses_builtin_role_and_fixed_enterprise 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 employee，供后续业务分支继续处理。
    employee = SimpleNamespace(
        id=1,
        role="employee",
        custom_role=SimpleNamespace(code="central_pricing"),
    )
    # 调用 SimpleNamespace 获取 owner，供后续业务分支继续处理。
    owner = SimpleNamespace(id=2, role="enterprise_owner", custom_role=None)

    # 调用 enterprise_catalog_principal 获取 employee_principal，供后续业务分支继续处理。
    employee_principal = rate_api.enterprise_catalog_principal(employee, enterprise_id=7)
    # 调用 enterprise_catalog_principal 获取 owner_principal，供后续业务分支继续处理。
    owner_principal = rate_api.enterprise_catalog_principal(owner, enterprise_id=8)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert employee_principal.enterprise_id == 7
    # 保证内部不变量成立，避免无效状态继续传播。
    assert employee_principal.can_draft is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert employee_principal.can_publish is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert owner_principal.enterprise_id == 8
    # 保证内部不变量成立，避免无效状态继续传播。
    assert owner_principal.can_draft is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert owner_principal.can_publish is True


def test_valuation_overrides_are_not_loaded_from_settings():
    """验证 方法 test_valuation_overrides_are_not_loaded_from_settings 覆盖的业务场景、约束条件和异常边界。"""

    # 复用真实实现 app.core.config，避免在本模块复制其规则
    from app.core.config import Settings

    # 调用 Settings 获取 configured，供后续业务分支继续处理。
    configured = Settings(_env_file=None, DEBUG=True)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not hasattr(configured, "quota_eq_currency")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not hasattr(configured, "quota_eq_static_rates")


@pytest.mark.asyncio
async def test_zero_quota_eq_fact_still_writes_fact_and_outbox() -> None:
    """验证 方法 test_zero_quota_eq_fact_still_writes_fact_and_outbox 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _recorded_fact 获取 (store, _, result, _)，供后续业务分支继续处理。
    store, _, result, _ = await _recorded_fact(zero_rates=True)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.fact.quota_eq_amount == Decimal("0.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(store.facts) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(store.outbox_events) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert store.outbox_events[0].event_type == "usage_valued"


@pytest.mark.asyncio
async def test_usage_fact_rejects_rate_snapshot_from_another_enterprise() -> None:
    """验证 方法 test_usage_fact_rejects_rate_snapshot_from_another_enterprise 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _recorded_fact 获取 (_, _, result, _)，供后续业务分支继续处理。
    _, _, result, _ = await _recorded_fact()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    # 事实快照与上下文不一致时必须拒绝，不能带着可伪造价格来源入账。
    with pytest.raises(ValueError, match="governance pricing snapshot"):
        # 调用 replace 完成当前阶段的外部交互或状态处理。
        replace(
            result.fact,
            context=replace(result.fact.context, enterprise_id=8),
        )


@pytest.mark.asyncio
async def test_replacement_appends_reversal_and_replacement_without_overwriting_original() -> None:
    """验证 方法 test_replacement_appends_reversal_and_replacement_without_overwriting_original 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _recorded_fact 获取 (store, service, result, admission)，供后续业务分支继续处理。
    store, service, result, admission = await _recorded_fact()
    # 准备 original，作为当前流程的中间状态或输出数据。
    original = result.fact
    # 调用 _openai_usage 获取 replacement_normalization，供后续业务分支继续处理。
    replacement_normalization = _openai_usage(input_tokens=280, output_tokens=70)

    # 调用 replace_usage 获取 correction，供后续业务分支继续处理。
    correction = await service.replace_usage(
        ReplaceUsageCommand(
            enterprise_id=1,
            target_fact_id=original.id,
            normalization=replacement_normalization,
            usage_quality=UsageQuality.EXACT,
            evidence_mode=EvidenceMode.RESPONSE_USAGE,
            evidence_snapshot={"source": "late_exact_usage"},
            reason_code="late_exact_usage",
            corrected_at=NOW,
        )
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(store.facts) == 3
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(store.outbox_events) == 3
    # 保证内部不变量成立，避免无效状态继续传播。
    assert store.facts[0] == original
    # 准备 reversal，作为当前流程的中间状态或输出数据。
    reversal = correction.correction.reversal
    # 准备 replacement，作为当前流程的中间状态或输出数据。
    replacement = correction.correction.replacement
    # 保证内部不变量成立，避免无效状态继续传播。
    assert reversal.accounting_kind is AccountingKind.REVERSAL
    # 保证内部不变量成立，避免无效状态继续传播。
    assert replacement.accounting_kind is AccountingKind.REPLACEMENT
    # 保证内部不变量成立，避免无效状态继续传播。
    assert reversal.reversal_of_id == original.id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert replacement.replacement_of_id == original.id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert reversal.correction_group_key == replacement.correction_group_key
    # 保证内部不变量成立，避免无效状态继续传播。
    assert reversal.quota_eq_amount == original.quota_eq_amount
    # 保证内部不变量成立，避免无效状态继续传播。
    # 替代事实必须继续携带原准入契约，而不是当前配置重新构造的价格。
    assert replacement.governance_pricing_snapshot["attempt_pricing"] == admission.to_snapshot()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert service.recalculate_fact(replacement) == replacement.quota_eq_amount
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sum((fact.signed_quota_eq_amount for fact in store.facts), Decimal("0")) == replacement.quota_eq_amount


@pytest.mark.asyncio
async def test_same_usage_fact_replays_without_duplicate_side_effects() -> None:
    """验证 方法 test_same_usage_fact_replays_without_duplicate_side_effects 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _recorded_fact 获取 (store, service, result, _)，供后续业务分支继续处理。
    store, service, result, _ = await _recorded_fact()
    # 调用 record_usage 获取 replay，供后续业务分支继续处理。
    replay = await service.record_usage(
        RecordGovernanceUsageCommand(
            context=result.fact.context,
            normalization=_openai_usage(),
            # 幂等重放从原事实恢复冻结价格，避免重放受到后续调价影响。
            pricing=FrozenAttemptPricing.from_snapshot(result.fact.governance_pricing_snapshot["attempt_pricing"]),
            usage_quality=UsageQuality.EXACT,
            evidence_mode=EvidenceMode.RESPONSE_USAGE,
            evidence_snapshot={"source": "response_usage"},
            accounted_at=NOW,
        )
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert replay.replayed is True
    assert replay.outbox == result.outbox == store.outbox_events[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(store.facts) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(store.outbox_events) == 1


def test_removed_multi_budget_and_provider_pricing_contracts_do_not_exist() -> None:
    """验证 方法 test_removed_multi_budget_and_provider_pricing_contracts_do_not_exist 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 removed_names，作为当前流程的中间状态或输出数据。
    removed_names = (
        "Supply" + "Type",
        "Budget" + "Policy",
        "Rate" + "Policy",
        "Pricing" + "Snapshot",
        "InternalBudget" + "Target",
        "UpstreamAmount" + "Evidence",
        "ReconciliationAdjustment" + "Command",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(not hasattr(contracts, name) for name in removed_names)
