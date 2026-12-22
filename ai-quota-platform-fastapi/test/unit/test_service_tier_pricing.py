"""Tier quotes preserve decimal zero, partial overrides and frozen downgrade costs."""

# 装配 replace 依赖，使 test_service_tier_pricing 使用标准接口完成其职责
from dataclasses import replace

# 装配 UTC, datetime 依赖，使 test_service_tier_pricing 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 test_service_tier_pricing 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_service_tier_pricing 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_service_tier_pricing 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_service_tier_pricing 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import NormalizedQuantitySnapshot

# 复用真实实现 app.domains.accounting.gateway_pricing，避免在本模块复制其规则
from app.domains.accounting.gateway_pricing import FrozenAttemptPricing

# 复用真实实现 app.domains.accounting.model_prices，避免在本模块复制其规则
from app.domains.accounting.model_prices import ModelPriceService

# 复用真实实现 app.domains.accounting.pricing_contracts，避免在本模块复制其规则
from app.domains.accounting.pricing_contracts import (
    BillableUsageSnapshot,
    GovernancePricingError,
    NativeDimensionRateSnapshot,
)

# 复用真实实现 app.domains.accounting.tier_pricing，避免在本模块复制其规则
from app.domains.accounting.tier_pricing import TierPricing

# 复用真实实现 test.unit.test_payg_original_prices，避免在本模块复制其规则
from test.unit.test_payg_original_prices import rule


# 为 service_tier_pricing 准备 AT 场景数据
AT = datetime(2026, 10, 19, tzinfo=UTC)


# 定义函数 price，接收 dimension, amount, tier, unit
def price(dimension, amount, tier="default", unit="token"):
    # 将 SimpleNamespace、tier、dimension、unit、Decimal 交还调用方，作为 price 的处理结果
    return SimpleNamespace(id=1, collection_id=1, service_tier=tier, usage_dimension=dimension,
                           quantity_unit=unit, unit_size=Decimal("1000000") if unit == "token" else Decimal(1),
                           price_amount=Decimal(amount), currency="USD")


# 验证 effective_prices 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize("tier,config,overrides,expected,source", [
    ("priority", {}, [], ("2", "8", "3"), "neutral_default"),
    ("priority", {"fast_multiplier": "1"}, [price("input_tokens", "9", "priority")], ("2", "8", "3"), "explicit_multiplier"),
    ("priority", {}, [price("input_tokens", "0", "priority")], ("0", "0", "0"), "independent_tier_prices"),
    ("flex", {}, [], ("2", "8", "3"), "neutral_default"),
    ("ultrafast", {}, [], ("2", "8", "3"), "neutral_default"),
    ("priority", {"fast_multiplier": "3", "models": {"1": {"fast_multiplier": "1.5"}}}, [], ("3", "12", "3"), "explicit_multiplier"),
])
@pytest.mark.parametrize("catalog_id", [None, 3])
async def test_effective_prices(monkeypatch, tier, config, overrides, expected, source, catalog_id):
    # 为 effective_prices 准备 rows 场景数据
    rows = [price("input_tokens", "2"), price("output_tokens", "8"), price("image", "3", unit="image"), *overrides]
    # 为 effective_prices 准备 session 场景数据
    session = SimpleNamespace(execute=AsyncMock(return_value=SimpleNamespace(scalars=lambda: rows)))
    # 为 effective_prices 准备 service 场景数据
    service = ModelPriceService(session)
    # 为 effective_prices 准备 service.current 场景数据
    service.current = AsyncMock(return_value=SimpleNamespace(id=3, version_no=1, checksum="b" * 64))
    # 为 effective_prices 准备 service.catalog 场景数据
    service.catalog = AsyncMock(return_value=service.current.return_value)
    # 为 effective_prices 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr("app.domains.accounting.model_prices.QuotaEqValuationService.resolve", AsyncMock(return_value=SimpleNamespace(
        rate=Decimal(1), quota_eq_currency="USD", version_id=4, checksum="c" * 64)))
    # 保留 result 的实际执行结果，供 effective_prices 核对行为
    result = await service.bind(rule(tier_pricing=config), 1, tier, AT, catalog_id=catalog_id)
    # 依据 catalog_id 区分处理路径，保证 test_effective_prices 只执行适用分支
    if catalog_id is not None:
        # 核对 effective_prices 的调用或失败契约，防止仅返回成功而漏验副作用
        service.catalog.assert_awaited_once_with(1, catalog_id, read_only=True)
    # 按此处筛选与映射规则准备 rates，限定后续处理的数据范围
    rates = {line.usage_dimension: line.native_unit_rate for line in result.rate_lines}
    # 核对 list、rates、name、map、Decimal 满足 effective_prices 的预期契约
    assert [rates[name] for name in ("input_tokens", "output_tokens", "image")] == list(map(Decimal, expected))
    # 核对 source、result.catalog_snapshot 满足 effective_prices 的预期契约
    assert result.catalog_snapshot["tier_price_source"] == source
    # 核对 line.collection_id、result.rate_lines 满足 effective_prices 的预期契约
    assert {line.collection_id for line in result.rate_lines} == {1}


# 定义函数 quote，接收 tier, price_amount, profile_id, unit_size, schedule
def quote(tier, price_amount, profile_id=8, unit_size="1000000", schedule=None):
    # 为 quote 准备 snapshot 场景数据
    snapshot = rule(native_to_quota_eq_rate=Decimal(1), payg_schedule=schedule or {}, rate_lines=(
        NativeDimensionRateSnapshot("input_tokens", "token", Decimal(unit_size), Decimal(price_amount), 1, service_tier=tier),))
    # 为 quote 准备 estimate 场景数据
    estimate = snapshot.calculate_payg(BillableUsageSnapshot({"input_tokens": Decimal(1000000)}), collection_id=1, service_tier=tier, occurred_at=AT)
    # 将 FrozenAttemptPricing、tier、snapshot、estimate 交还调用方，作为 quote 的处理结果
    return FrozenAttemptPricing(2, 5, 6, 1, tier, snapshot, estimate)


# 验证 downgrade_freezes_profile_unit_schedule_and_caps_actual 场景，使用独立测试输入和断言
def test_downgrade_freezes_profile_unit_schedule_and_caps_actual():
    # Base's different denominator and calendar make a nominal downgrade more expensive.
    base = quote("default", "2", profile_id=9, unit_size="1000", schedule={"models": [{
        "collection_id": 1, "service_tier": "default", "default_multipliers": {"input_tokens": "2"}}]})
    # 为 downgrade_freezes_profile_unit_schedule_and_caps_actual 准备 outbound 场景数据
    outbound = replace(quote("priority", "4"), downgrade_quotes={"default": base})
    # 为 downgrade_freezes_profile_unit_schedule_and_caps_actual 准备 restored 场景数据
    restored = FrozenAttemptPricing.from_json(outbound.to_json())
    # 核对 restored.for_service_tier(…).rule.rate_lines[索引].…、Decimal、resto… 满足 downgrade_freezes_profile_unit_schedule_a…
    assert restored.for_service_tier("default").rule.rate_lines[0].unit_size == Decimal("1000")
    # 保留 actual 的实际执行结果，供 downgrade_freezes_profile_unit_schedule_and_caps_actual 核对行为
    actual = restored.value_actual(NormalizedQuantitySnapshot(input_tokens=500000, output_tokens=0), evidence={}, occurred_at=AT, billing_service_tier="default")
    # 核对 actual.quota_eq_amount、Decimal 满足 downgrade_freezes_profile_unit_schedule_and_caps_actual 的预期契约
    assert actual.quota_eq_amount == Decimal("1.6")
    # 核对 actual.service_tier 满足 downgrade_freezes_profile_unit_schedule_and_caps_actual 的预期契约
    assert actual.service_tier == "default"
    # 核对 actual.time_factors 满足 downgrade_freezes_profile_unit_schedule_and_caps_actual 的预期契约
    assert actual.time_factors["multipliers"]["input_tokens"] == "2"
    # 核对 actual.billable_usage.evidence 满足 downgrade_freezes_profile_unit_schedule_and_caps_actual 的预期契约
    assert actual.billable_usage.evidence["tier_downgrade_cost_capped"] is True
    # Missing PAYG evidence is an invalid new quote, not a legacy fallback to the outbound charge.
    with pytest.raises(GovernancePricingError, match="frozen_pricing_downgrade_quote_invalid"):
        # 调用 restored.for_service_tier 完成 test_downgrade_freezes_profile_unit_schedule_and_caps_actual 此阶段的边界操作
        restored.for_service_tier("flex")


# 验证 invalid_multiplier_rejected 场景，使用独立测试输入和断言
@pytest.mark.parametrize("value", ["0", "-1", "NaN", "Infinity", "1e2"])
def test_invalid_multiplier_rejected(value):
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 invalid_multiplier_rejected 通过
    with pytest.raises(ValueError):
        # 调用 TierPricing 完成 test_invalid_multiplier_rejected 此阶段的边界操作
        TierPricing(fast_multiplier=value)


# 验证 simulation_normalizes_fast_and_keeps_default_config_checksum 场景，使用独立测试输入和断言
def test_simulation_normalizes_fast_and_keeps_default_config_checksum():

    # 复用真实实现 app.domains.accounting.pricing_schemas，避免在本模块复制其规则
    from app.domains.accounting.pricing_schemas import PricingSimulationCreate
    # 核对 PricingSimulationCreate(…).service_tier、PricingSimulationCreate 满足 simulation_normalizes_fast_and_keeps_defaul…
    assert PricingSimulationCreate(collection_id=1, service_tier=" FAST ").service_tier == "priority"
    # 核对 PricingSimulationCreate(…).service_tier、PricingSimulationCreate 满足 simulation_normalizes_fast_and_keeps_defaul…
    assert PricingSimulationCreate(collection_id=1, service_tier="scale").service_tier == "default"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 simulation_normalizes_fast_and_keeps_default_config_checksum 通过
    with pytest.raises(ValueError):
        # 调用 PricingSimulationCreate 完成 test_simulation_normalizes_fast_and_keeps_default_config_checksum 此阶段的边界操作
        PricingSimulationCreate(collection_id=1, service_tier="unknown")
    # 核对 rule(…).to_json、rule 满足 simulation_normalizes_fast_and_keeps_default_config_checksum 的预期契约
    assert "tier_pricing" not in rule().to_json()


# 验证 downgrade_snapshot_rejects_route_mismatch_and_upgrade 场景，使用独立测试输入和断言
def test_downgrade_snapshot_rejects_route_mismatch_and_upgrade():

    # 复用真实实现 app.domains.accounting.pricing_contracts，避免在本模块复制其规则
    from app.domains.accounting.pricing_contracts import GovernancePricingError
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 downgrade_snapshot_rejects_route_mismatch_and_upgrade 通过
    with pytest.raises(GovernancePricingError):
        # 调用 replace 完成 test_downgrade_snapshot_rejects_route_mismatch_and_upgrade 此阶段的边界操作
        replace(quote("default", "2"), downgrade_quotes={"priority": quote("priority", "4")})
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 downgrade_snapshot_rejects_route_mismatch_and_upgrade 通过
    with pytest.raises(GovernancePricingError):
        # 调用 replace 完成 test_downgrade_snapshot_rejects_route_mismatch_and_upgrade 此阶段的边界操作
        replace(quote("priority", "4"), downgrade_quotes={"default": replace(quote("default", "2"), provider_account_id=55)})


# 验证 catalog_read_lock_preserves_exclusive_mutation_default 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize("read_only", [False, True])
async def test_catalog_read_lock_preserves_exclusive_mutation_default(read_only):

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy.dialects import mysql
    # 为 catalog_read_lock_preserves_exclusive_mutation_default 准备 session 场景数据
    session = SimpleNamespace(scalar=AsyncMock(return_value=SimpleNamespace(id=3)))
    # 为 catalog_read_lock_preserves_exclusive_mutation_default 准备 service 场景数据
    service = ModelPriceService(session)
    # 依据 read_only 区分处理路径，保证 test_catalog_read_lock_preserves_exclusive_mutation_default 只执行适用分支
    if read_only:
        # 等待 service.catalog 完成 test_catalog_read_lock_preserves_exclusive_mutation_default 此阶段的边界操作
        await service.catalog(1, 3, read_only=True)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 等待 service.catalog 完成 test_catalog_read_lock_preserves_exclusive_mutation_default 此阶段的边界操作
        await service.catalog(1, 3)
    # 为 catalog_read_lock_preserves_exclusive_mutation_default 准备 statement 场景数据
    statement = session.scalar.call_args.args[0]
    # 为 catalog_read_lock_preserves_exclusive_mutation_default 准备 sql 场景数据
    sql = str(statement.compile(dialect=mysql.dialect(), compile_kwargs={"literal_binds": True}))
    # 核对 sql 满足 catalog_read_lock_preserves_exclusive_mutation_default 的预期契约
    assert "quota_eq_rate_catalogs.enterprise_id = 1" in sql
    # 核对 sql 满足 catalog_read_lock_preserves_exclusive_mutation_default 的预期契约
    assert "quota_eq_rate_catalogs.id = 3" in sql
    # 核对 sql.endswith、read_only 满足 catalog_read_lock_preserves_exclusive_mutation_default 的预期契约
    assert sql.endswith("LOCK IN SHARE MODE" if read_only else "FOR UPDATE")
