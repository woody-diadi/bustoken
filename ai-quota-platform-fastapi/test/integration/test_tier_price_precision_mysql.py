"""Real DECIMAL import and admission must not double-round a tier multiplier product."""

# 装配 UTC, datetime 依赖，使 test_tier_price_precision_mysql 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 test_tier_price_precision_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 pytest 依赖，使 test_tier_price_precision_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import NormalizedQuantitySnapshot

# 复用真实实现 app.domains.accounting.gateway_pricing，避免在本模块复制其规则
from app.domains.accounting.gateway_pricing import FrozenAttemptPricing, GatewayAttemptPricingService

# 复用真实实现 app.domains.accounting.model_prices，避免在本模块复制其规则
from app.domains.accounting.model_prices import ModelPriceService, PriceImport, PriceImportTarget

# 复用真实实现 app.domains.accounting.pricing_service，避免在本模块复制其规则
from app.domains.accounting.pricing_service import calculated_rule_checksum

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import account_schema as account_schema

# 复用真实实现 test.support.payg，避免在本模块复制其规则
from test.support.payg import publish_fixture_payg


# 为 tier_price_precision_mysql 准备 pytestmark 场景数据
pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


# 验证 mysql_decimal_midpoint_survives_tier_binding_and_recovery 场景，使用独立测试输入和断言
async def test_mysql_decimal_midpoint_survives_tier_binding_and_recovery(account_schema):
    # 为 mysql_decimal_midpoint_survives_tier_binding_and_recovery 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 mysql_decimal_midpoint_survives_tier_binding_and_recovery 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # Fixture-only supplier terms isolate the tier product from unrelated contract/FX factors.
            supplier = await publish_fixture_payg(db)
            # 为 supplier.upstream_billing_multiplier 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
            supplier.upstream_billing_multiplier = Decimal(1)
            # 为 mysql_decimal_midpoint_survives_tier_binding_and_recovery 准备 supplier.tier_pricing 场景数据
            supplier.tier_pricing = {"fast_multiplier": "1.000000000001"}
            # 为 mysql_decimal_midpoint_survives_tier_binding_and_recovery 准备 supplier.checksum 场景数据
            supplier.checksum = calculated_rule_checksum(supplier)
            # 为 mysql_decimal_midpoint_survives_tier_binding_and_recovery 准备 service 场景数据
            service = ModelPriceService(db)
            # 为 mysql_decimal_midpoint_survives_tier_binding_and_recovery 准备 imported 场景数据
            imported = await service.import_prices(1, PriceImport.model_validate({"preview": False,
                "expected_target": PriceImportTarget.from_catalog(await service.current(1)),
                "document": {
                "format_version": 1, "models": [{"model": "deepseek-chat", "currency": "CNY", "prices": {
                    "input_tokens": {"price": "99999999999.999999999999", "unit_size": "2"},
                    "output_tokens": {"price": "0", "unit_size": "1000000"}}}]}}))
            # 等待 service.publish 完成 test_mysql_decimal_midpoint_survives_tier_binding_and_recovery 此阶段的边界操作
            await service.publish(1, imported["catalog_id"], 100)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 at 捕获时间基准，后续时间比较复用这一时点
            at = datetime.now(UTC)
            # 为 mysql_decimal_midpoint_survives_tier_binding_and_recovery 准备 frozen 场景数据
            frozen = await GatewayAttemptPricingService(db).prepare(
                enterprise_id=1, provider_id=1001, provider_account_id=3101, provider_model_id=11001,
                collection_id=10001, service_tier="priority", estimated_quantities=NormalizedQuantitySnapshot(1, 0),
                governance_mode="payg", governance_exemption_reason=None,
                governance_exemption_approved_by_user_id=None, governance_exemption_approved_at=None, at=at)
        # Both original and factor fit database precision; final twelve-place rounding happens only once.
        assert frozen.quota_eq_amount == Decimal("50000000000.049999999999")
        # 为 mysql_decimal_midpoint_survives_tier_binding_and_recovery 准备 restored 场景数据
        restored = FrozenAttemptPricing.from_snapshot(frozen.to_snapshot())
        # 核对 restored.value_actual(…).quota_eq_amount、frozen.quota_eq_amount、… 满足 mysql_decimal_midpoint_survives_tier_…
        assert restored.value_actual(NormalizedQuantitySnapshot(1, 0), evidence={}, occurred_at=at).quota_eq_amount == frozen.quota_eq_amount
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_mysql_decimal_midpoint_survives_tier_binding_and_recovery 结束后继续占用该资源
        await engine.dispose()
