"""Independent arithmetic and provenance probes for tier quote composition."""

# 装配 replace 依赖，使 test_tier_pricing_properties 使用标准接口完成其职责
from dataclasses import replace

# 装配 timedelta 依赖，使 test_tier_pricing_properties 使用标准接口完成其职责
from datetime import timedelta

# 装配 Decimal, localcontext 依赖，使 test_tier_pricing_properties 使用标准接口完成其职责
from decimal import Decimal, localcontext

# 装配 Fraction 依赖，使 test_tier_pricing_properties 使用标准接口完成其职责
from fractions import Fraction

# 装配 random 依赖，使 test_tier_pricing_properties 使用标准接口完成其职责
import random

# 装配 SimpleNamespace 依赖，使 test_tier_pricing_properties 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_tier_pricing_properties 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_tier_pricing_properties 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import NormalizedQuantitySnapshot

# 复用真实实现 app.domains.accounting.gateway_pricing，避免在本模块复制其规则
from app.domains.accounting.gateway_pricing import FrozenAttemptPricing

# 复用真实实现 app.domains.accounting.model_prices，避免在本模块复制其规则
from app.domains.accounting.model_prices import ModelPriceService

# 复用真实实现 app.domains.accounting.pricing_contracts，避免在本模块复制其规则
from app.domains.accounting.pricing_contracts import BillableUsageSnapshot, GovernancePricingError

# 复用真实实现 test.unit.test_payg_original_prices，避免在本模块复制其规则
from test.unit.test_payg_original_prices import rule

# 复用真实实现 test.unit.test_service_tier_pricing，避免在本模块复制其规则
from test.unit.test_service_tier_pricing import AT, price, quote


# 验证 exact_multiplier_product_avoids_double_rounding 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize("ambient_precision", [6, 28, 64])
async def test_exact_multiplier_product_avoids_double_rounding(monkeypatch, ambient_precision):
    # Both inputs fit DECIMAL(24,12); rounding the product first crosses the final half-unit boundary.
    original, multiplier = Decimal("99999999999.999999999999"), Decimal("1.000000000001")
    # 为 exact_multiplier_product_avoids_double_rounding 准备 row 场景数据
    row = price("input_tokens", str(original))
    # 为 row.unit_size 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
    row.unit_size = Decimal(2)
    # 为 exact_multiplier_product_avoids_double_rounding 准备 session 场景数据
    session = SimpleNamespace(execute=AsyncMock(return_value=SimpleNamespace(scalars=lambda: [row])))
    # 为 exact_multiplier_product_avoids_double_rounding 准备 service 场景数据
    service = ModelPriceService(session)
    # 为 exact_multiplier_product_avoids_double_rounding 准备 service.current 场景数据
    service.current = AsyncMock(return_value=SimpleNamespace(id=3, version_no=1, checksum="b" * 64))
    # 为 exact_multiplier_product_avoids_double_rounding 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr("app.domains.accounting.model_prices.QuotaEqValuationService.resolve", AsyncMock(return_value=SimpleNamespace(
        rate=Decimal(1), quota_eq_currency="USD", version_id=4, checksum="c" * 64)))
    # 为 exact_multiplier_product_avoids_double_rounding 准备 source 场景数据
    source = rule(tier_pricing={"fast_multiplier": str(multiplier)}, payg_schedule={}, upstream_billing_multiplier=Decimal(1))
    # 把资源使用限定在 localcontext() 内，退出时交还上下文管理器收尾
    with localcontext() as context:
        # 为 exact_multiplier_product_avoids_double_rounding 准备 context.prec 场景数据
        context.prec = ambient_precision
        # 为 exact_multiplier_product_avoids_double_rounding 准备 bound 场景数据
        bound = await service.bind(source, 1, "priority", AT)
    # A rational oracle detects any hidden rounding in the frozen effective price itself.
    assert Fraction(next(line.native_unit_rate for line in bound.rate_lines if line.usage_dimension == "input_tokens")) == Fraction(original) * Fraction(multiplier)
    # 保留 actual 的实际执行结果，供 exact_multiplier_product_avoids_double_rounding 核对行为
    actual = bound.calculate_payg(BillableUsageSnapshot({"input_tokens": Decimal(1)}), collection_id=1, service_tier="priority", occurred_at=AT)
    # 核对 actual.quota_eq_amount、Decimal 满足 exact_multiplier_product_avoids_double_rounding 的预期契约
    assert actual.quota_eq_amount == Decimal("50000000000.049999999999")


# 验证 downgrade_quotes_cannot_cross_pricing_admissions 场景，使用独立测试输入和断言
@pytest.mark.parametrize("changed", ["enterprise", "rule_id", "rule_version", "catalog", "admission_time"])
def test_downgrade_quotes_cannot_cross_pricing_admissions(changed):
    # 为 downgrade_quotes_cannot_cross_pricing_admissions 准备 lower 场景数据
    lower = quote("default", "2")
    # 为 downgrade_quotes_cannot_cross_pricing_admissions 准备 changes 场景数据
    changes = {"enterprise": {"enterprise_id": 999}, "rule_id": {"id": 99}, "rule_version": {"version_no": 99},
               "catalog": {"catalog_snapshot": {**lower.rule.catalog_snapshot, "id": 99}}, "admission_time": {}}[changed]
    # 为 downgrade_quotes_cannot_cross_pricing_admissions 准备 altered_rule 场景数据
    altered_rule = replace(lower.rule, **changes)
    # 为 downgrade_quotes_cannot_cross_pricing_admissions 准备 at 场景数据
    at = AT + timedelta(seconds=1) if changed == "admission_time" else AT
    # Recompute a valid estimate for the wrong provenance; merely checking its local arithmetic is insufficient.
    lower = replace(lower, rule=altered_rule, estimate=altered_rule.calculate_payg(
        lower.estimate.billable_usage, collection_id=1, service_tier="default", occurred_at=at))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 downgrade_quotes_cannot_cross_pricing_admissions 通过
    with pytest.raises(GovernancePricingError, match="frozen_pricing_downgrade_quote_invalid"):
        # 调用 replace 完成 test_downgrade_quotes_cannot_cross_pricing_admissions 此阶段的边界操作
        replace(quote("priority", "4"), downgrade_quotes={"default": lower})


# 验证 randomized_downgrade_caps_are_route_local_and_survive_recovery 场景，使用独立测试输入和断言
def test_randomized_downgrade_caps_are_route_local_and_survive_recovery():
    # 为 randomized_downgrade_caps_are_route_local_and_survive_recovery 准备 rng 场景数据
    rng = random.Random(20261019)
    # Distinct price denominators and tier calendars deliberately invert cost order in many cases.
    for _ in range(120):
        # 为 randomized_downgrade_caps_are_route_local_and_survive_recovery 准备 outbound 场景数据
        outbound = quote("priority", str(rng.randrange(50)), unit_size=str(rng.choice([1, 1000, 1000000])))
        # 为 randomized_downgrade_caps_are_route_local_and_survive_recovery 准备 lower 场景数据
        lower = quote("default", str(rng.randrange(50)), unit_size=str(rng.choice([1, 1000, 1000000])), schedule={"models": [{
            "collection_id": 1, "service_tier": "default", "default_multipliers": {"input_tokens": rng.choice(["0.5", "1", "2"])}}]})
        # 为 randomized_downgrade_caps_are_route_local_and_survive_recovery 准备 outbound 场景数据
        outbound = replace(outbound, downgrade_quotes={"default": lower})
        # 为 randomized_downgrade_caps_are_route_local_and_survive_recovery 准备 quantities 场景数据
        quantities = NormalizedQuantitySnapshot(input_tokens=rng.randrange(1000000), output_tokens=0)
        # 为 randomized_downgrade_caps_are_route_local_and_survive_recovery 准备 expected 场景数据
        expected = min(outbound.value_actual(quantities, evidence={}, occurred_at=AT).quota_eq_amount,
                       lower.value_actual(quantities, evidence={}, occurred_at=AT).quota_eq_amount)
        # A later settlement and restored snapshot must keep each route's own admission quote and cap.
        restored = FrozenAttemptPricing.from_json(outbound.to_json())
        # 保留 actual 的实际执行结果，供 randomized_downgrade_caps_are_route_local_and_survive_recovery 核对行为
        actual = restored.value_actual(quantities, evidence={}, occurred_at=AT + timedelta(days=1), billing_service_tier="default")
        # 核对 actual.quota_eq_amount、expected 满足 randomized_downgrade_caps_are_route_local_and_survive_recovery 的预期契约
        assert actual.quota_eq_amount == expected
