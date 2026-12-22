"""Collection price invariants across import, normalization and frozen settlement."""

# 装配 UTC, datetime 依赖，使 test_collection_prices 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 test_collection_prices 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_collection_prices 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 replace 依赖，使 test_collection_prices 使用标准接口完成其职责
from dataclasses import replace

# 装配 pytest 依赖，使 test_collection_prices 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting.model_prices，避免在本模块复制其规则
from app.domains.accounting.model_prices import ModelPriceInput, PriceDocument

# 复用真实实现 app.domains.accounting.price_imports，避免在本模块复制其规则
from app.domains.accounting.price_imports import ImportMetadata, plan_import_item

# 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import QuotaEqModelRate

# 复用真实实现 app.domains.accounting.rate_resolver，避免在本模块复制其规则
from app.domains.accounting.rate_resolver import normalize_model_alias

# 复用真实实现 app.domains.accounting.normalization，避免在本模块复制其规则
from app.domains.accounting.normalization import normalize_provider_usage

# 复用真实实现 app.domains.accounting.gateway_pricing，避免在本模块复制其规则
from app.domains.accounting.gateway_pricing import billable_usage_from_normalized, FrozenAttemptPricing

# 复用真实实现 app.domains.accounting.pricing_contracts，避免在本模块复制其规则
from app.domains.accounting.pricing_contracts import GovernancePricingRuleSnapshot, NativeDimensionRateSnapshot


# 定义函数 planned，接收 prices
def planned(prices):
    # 为 planned 准备 item 场景数据
    item = ModelPriceInput(model="mc_one", currency="USD", prices=prices)
    # 将 plan_import_item、item、ImportMetadata、SimpleNamespace 交还调用方，作为 planned 的处理结果
    return plan_import_item(item, ImportMetadata({"mc_one": SimpleNamespace(id=17)}), {})[1]


# 定义函数 quote，接收 prices
def quote(prices):
    # 为 quote 准备 rates 场景数据
    rates = tuple(
        NativeDimensionRateSnapshot(
            usage_dimension=data["usage_dimension"],
            quantity_unit=data["quantity_unit"],
            unit_size=Decimal(data["unit_size"]),
            native_unit_rate=Decimal(data["price_amount"]),
            collection_id=17,
        )
        for _, data in planned(prices)
    )
    # 将 GovernancePricingRuleSnapshot、rates、Decimal、datetime、… 交还调用方，作为 quote 的处理结果
    return GovernancePricingRuleSnapshot(
        id=1,
        enterprise_id=2,
        provider_id=3,
        scope_type="provider_default",
        version_no=1,
        pricing_mode="payg",
        native_unit_kind="currency",
        native_unit_code="USD",
        native_to_quota_eq_rate=Decimal(1),
        upstream_billing_multiplier=Decimal(1),
        effective_from=datetime(2026, 1, 1, tzinfo=UTC),
        checksum="a" * 64,
        catalog_snapshot={"id": 1, "checksum": "b" * 64},
        rate_lines=rates,
    )


# 验证 empty_plan_is_explicit_zero_but_unknown_collection_is_error 场景，使用独立测试输入和断言
def test_empty_plan_is_explicit_zero_but_unknown_collection_is_error():
    # 为 empty_plan_is_explicit_zero_but_unknown_collection_is_error 准备 document 场景数据
    document = PriceDocument(format_version=1, models=[ModelPriceInput(model="mc_one", currency="USD", prices={})])
    # 为 empty_plan_is_explicit_zero_but_unknown_collection_is_error 准备 changes 场景数据
    changes = planned(document.models[0].prices)
    # 核对 len、changes 满足 empty_plan_is_explicit_zero_but_unknown_collection_is_error 的预期契约
    assert len(changes) == 7
    # 核对 all、changes、data、_ 满足 empty_plan_is_explicit_zero_but_unknown_collection_is_error 的预期契约
    assert all(data["price_amount"] == "0" for _, data in changes)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 empty_plan_is_explicit_zero_but_unknown_collection_is_error 通过
    with pytest.raises(Exception, match="collection"):
        # 调用 plan_import_item 完成 test_empty_plan_is_explicit_zero_but_unknown_collection_is_error 此阶段的边界操作
        plan_import_item(document.models[0], ImportMetadata({}), {})


# 验证 partial_import_preserves_unspecified_and_null_explicitly_clears 场景，使用独立测试输入和断言
def test_partial_import_preserves_unspecified_and_null_explicitly_clears():
    # 按此处筛选与映射规则准备 existing，限定后续处理的数据范围
    existing = {
        key: QuotaEqModelRate(**data) for key, data in planned({"input_tokens": {"price": "2", "unit_size": "1000000"}})
    }
    # 为 partial_import_preserves_unspecified_and_null_explicitly_clears 准备 metadata 场景数据
    metadata = ImportMetadata({"mc_one": SimpleNamespace(id=17)})
    # 保留 (result, changes) 的实际执行结果，供 partial_import_preserves_unspecified_and_null_explicitly_clears 核对行为
    result, changes = plan_import_item(ModelPriceInput(model="mc_one", currency="USD", prices={}), metadata, existing)
    # 核对 changes 满足 partial_import_preserves_unspecified_and_null_explicitly_clears 的预期契约
    assert changes == []
    # 为 partial_import_preserves_unspecified_and_null_explicitly_clears 准备 (_, changes) 场景数据
    _, changes = plan_import_item(
        ModelPriceInput(model="mc_one", currency="USD", prices={"input_tokens": None}), metadata, existing
    )
    # 核对 len、changes 满足 partial_import_preserves_unspecified_and_null_explicitly_clears 的预期契约
    assert len(changes) == 1 and changes[0][1]["price_amount"] == "0"


# 验证 openai_free_cache_not_recharged_and_snapshot_recovery_preserves_price 场景，使用独立测试输入和断言
def test_openai_free_cache_not_recharged_and_snapshot_recovery_preserves_price():
    # 为 openai_free_cache_not_recharged_and_snapshot_recovery_preserves_price 准备 normalized 场景数据
    normalized = normalize_provider_usage(
        {"usage": {"prompt_tokens": 1000, "completion_tokens": 0, "prompt_tokens_details": {"cached_tokens": 800}}},
        "openai_chat",
    )
    # 核对 normalized.normalized_quantities.input_tokens 满足 openai_free_cache_not_recharged_and_snapshot_recovery_preserv…
    assert normalized.normalized_quantities.input_tokens == 200
    # 为 openai_free_cache_not_recharged_and_snapshot_recovery_preserves_price 准备 prices 场景数据
    prices = quote({"input_tokens": {"price": "2", "unit_size": "1000000"}})
    # 为 openai_free_cache_not_recharged_and_snapshot_recovery_preserves_price 准备 at 场景数据
    at = datetime(2026, 10, 21, tzinfo=UTC)
    # 为 openai_free_cache_not_recharged_and_snapshot_recovery_preserves_price 准备 estimate 场景数据
    estimate = prices.calculate_payg(
        billable_usage_from_normalized(normalized.normalized_quantities, evidence={}), collection_id=17, occurred_at=at
    )
    # 核对 estimate.quota_eq_amount、Decimal 满足 openai_free_cache_not_recharged_and_snapshot_recovery_preserves_price 的预期契约
    assert estimate.quota_eq_amount == Decimal("0.0004")
    # 为 openai_free_cache_not_recharged_and_snapshot_recovery_preserves_price 准备 frozen 场景数据
    frozen = FrozenAttemptPricing(3, 4, 5, 17, "default", prices, estimate)
    # 为 openai_free_cache_not_recharged_and_snapshot_recovery_preserves_price 准备 restored 场景数据
    restored = FrozenAttemptPricing.from_snapshot(frozen.to_snapshot())
    # 核对 restored.value_actual(…).quota_eq_amount、Decimal、restored.value_… 满足 openai_free_cache_not_recharged_and_snaps…
    assert restored.value_actual(
        normalized.normalized_quantities, evidence={}, occurred_at=at
    ).quota_eq_amount == Decimal("0.0004")


# 验证 anthropic_input_excludes_cache_and_alias_normalization_is_shared 场景，使用独立测试输入和断言
def test_anthropic_input_excludes_cache_and_alias_normalization_is_shared():
    # 保留 result 的实际执行结果，供 anthropic_input_excludes_cache_and_alias_normalization_is_shared 核对行为
    result = normalize_provider_usage(
        {"usage": {"input_tokens": 200, "output_tokens": 0, "cache_read_input_tokens": 800}}, "anthropic_messages"
    )
    # 核对 result.normalized_quantities.input_tokens 满足 anthropic_input_excludes_cache_and_alias_normalization_is_shared …
    assert result.normalized_quantities.input_tokens == 200
    # 核对 normalize_model_alias 满足 anthropic_input_excludes_cache_and_alias_normalization_is_shared 的预期契约
    assert normalize_model_alias("  ＡSTRA ") == normalize_model_alias("astra")


# 验证 models_dev_null_and_empty_selected_model_prices_share_zero_semantics 场景，使用独立测试输入和断言
def test_models_dev_null_and_empty_selected_model_prices_share_zero_semantics():

    # 复用真实实现 app.domains.accounting.models_dev，避免在本模块复制其规则
    from app.domains.accounting.models_dev import converted_row

    # 为 models_dev_null_and_empty_selected_model_prices_share_zero_semantics 准备 empty 场景数据
    empty = converted_row("p", "m", {}, "default", {})
    # 为 models_dev_null_and_empty_selected_model_prices_share_zero_semantics 准备 cleared 场景数据
    cleared = converted_row("p", "m", {}, "default", {"input": None})
    # 核对 empty、cleared 满足 models_dev_null_and_empty_selected_model_prices_share_zero_semantics 的预期契约
    assert not empty["blockers"] and not cleared["blockers"]
    # 核对 cleared 满足 models_dev_null_and_empty_selected_model_prices_share_zero_semantics 的预期契约
    assert cleared["prices"]["input_tokens"]["price"] == "0"
    # 核对 all、data、_、planned、empty 满足 models_dev_null_and_empty_selected_model_prices_share_zero_semantics 的预期契约
    assert all(data["price_amount"] == "0" for _, data in planned(empty["prices"]))


# 验证 deepseek_cache_and_reasoning_are_exclusive_and_free_cache_stays_zero 场景，使用独立测试输入和断言
def test_deepseek_cache_and_reasoning_are_exclusive_and_free_cache_stays_zero():
    # 为 deepseek_cache_and_reasoning_are_exclusive_and_free_cache_stays_zero 准备 usage 场景数据
    usage = {"prompt_tokens": 1000, "completion_tokens": 150, "total_tokens": 1150,
             "prompt_cache_hit_tokens": 800, "prompt_cache_miss_tokens": 200,
             "completion_tokens_details": {"reasoning_tokens": 50}}
    # 保留 result 的实际执行结果，供 deepseek_cache_and_reasoning_are_exclusive_and_free_cache_stays_zero 核对行为
    result = normalize_provider_usage({"usage": usage}, "openai_chat")
    # 为 deepseek_cache_and_reasoning_are_exclusive_and_free_cache_stays_zero 准备 quantities 场景数据
    quantities = result.normalized_quantities
    # 核对 quantities.input_tokens、quantities.cache_read_tokens、quantities.… 满足 deepseek_cache_and_reasoning_are_exclusiv…
    assert (quantities.input_tokens, quantities.cache_read_tokens, quantities.output_tokens,
            quantities.reasoning_tokens) == (200, 800, 100, 50)
    # 为 deepseek_cache_and_reasoning_are_exclusive_and_free_cache_stays_zero 准备 rule 场景数据
    rule = quote({"input_tokens": {"price": "2", "unit_size": "1000000"}})
    # 核对 rule.calculate_payg(…).quota_eq_amount、Decimal、rule.calculate_pa… 满足 deepseek_cache_and_reasoning_are_exclusiv…
    assert rule.calculate_payg(billable_usage_from_normalized(quantities, evidence={}),
        collection_id=17, service_tier="default", occurred_at=datetime(2026, 1, 1, tzinfo=UTC)
    ).quota_eq_amount == Decimal("0.0004")
    # 按此处筛选与映射规则准备 miss_only，限定后续处理的数据范围
    miss_only = {key: value for key, value in usage.items() if key != "prompt_cache_hit_tokens"}
    # 核对 normalize_provider_usage(…).normalized_quantities、quantities、nor… 满足 deepseek_cache_and_reasoning_are_exclusiv…
    assert normalize_provider_usage({"usage": miss_only}, "openai_chat").normalized_quantities == quantities
    # 为 deepseek_cache_and_reasoning_are_exclusive_and_free_cache_stays_zero 准备 consistent 场景数据
    consistent = {**usage, "prompt_tokens_details": {"cached_tokens": 800}}
    # 核对 normalize_provider_usage(…).normalized_quantities、quantities、nor… 满足 deepseek_cache_and_reasoning_are_exclusiv…
    assert normalize_provider_usage({"usage": consistent}, "openai_chat").normalized_quantities == quantities
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 deepseek_cache_and_reasoning_are_exclusive_and_free_cache_stays_zero 通过
    with pytest.raises(ValueError):
        # 调用 normalize_provider_usage 完成 test_deepseek_cache_and_reasoning_are_exclusive_and_free_cache_stays_zero 此阶段的…
        normalize_provider_usage({"usage": {**miss_only, "prompt_cache_miss_tokens": 1001}}, "openai_chat")
    # 逐轮处理 此处限定的输入，使 test_deepseek_cache_and_reasoning_are_exclusive_and_free_cache_stays_zero 按声明的范围推进
    for changed in (
        {"prompt_cache_hit_tokens": -1},
        {"prompt_cache_miss_tokens": 201},
        {"prompt_tokens_details": {"cached_tokens": 799}},
        {"prompt_cache_hit_tokens": 1001, "prompt_cache_miss_tokens": 0},
    ):
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 deepseek_cache_and_reasoning_are_exclusive_and_free_cache_stays_zero 通过
        with pytest.raises(ValueError):
            # 调用 normalize_provider_usage 完成 test_deepseek_cache_and_reasoning_are_exclusive_and_free_cache_stays_zero …
            normalize_provider_usage({"usage": {**usage, **changed}}, "openai_chat")
