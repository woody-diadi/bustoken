"""Tier money and immutable recovery quotes using real published MySQL pricing."""

# 装配 UTC, datetime, timedelta 依赖，使 test_service_tier_billing_mysql 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_service_tier_billing_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 pytest 依赖，使 test_service_tier_billing_mysql 使用标准接口完成其职责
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


# 为 service_tier_billing_mysql 准备 pytestmark 场景数据
pytestmark = pytest.mark.integration


# 定义异步函数 publish_prices，接收 db, base, priority
async def publish_prices(db, base, priority):
    # 按此处筛选与映射规则准备 models，限定后续处理的数据范围
    models = [
        {
            "model": "deepseek-chat",
            "service_tier": tier,
            "currency": "CNY",
            "prices": {
                "input_tokens": {"price": price, "unit_size": "1000000"},
                "output_tokens": {"price": "0", "unit_size": "1000000"},
            },
        }
        for tier, price in [("default", base), ("priority", priority)]
    ]
    # 为 publish_prices 准备 service 场景数据
    service = ModelPriceService(db)
    # 保留 result 的实际执行结果，供 publish_prices 核对行为
    result = await service.import_prices(
        1,
        PriceImport.model_validate(
            {
                "preview": False,
                "expected_target": PriceImportTarget.from_catalog(await service.current(1)),
                "document": {"format_version": 1, "models": models},
            }
        ),
    )
    # 等待 service.publish 完成 publish_prices 此阶段的边界操作
    await service.publish(1, result["catalog_id"], 100)


# 验证 frozen_million_token_downgrade_and_money_cap 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize(("base", "priority", "expected"), [("2", "4", "1.6"), ("8", "4", "3.2")])
async def test_frozen_million_token_downgrade_and_money_cap(account_schema, base, priority, expected):
    # 为 frozen_million_token_downgrade_and_money_cap 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 frozen_million_token_downgrade_and_money_cap 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 frozen_million_token_downgrade_and_money_cap 准备 quantities 场景数据
    quantities = NormalizedQuantitySnapshot(1000000, 0)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 frozen_million_token_downgrade_and_money_cap 准备 rule 场景数据
            rule = await publish_fixture_payg(db)
            # 为 rule.upstream_billing_multiplier 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
            rule.upstream_billing_multiplier = Decimal("0.8")
            # 为 frozen_million_token_downgrade_and_money_cap 准备 rule.checksum 场景数据
            rule.checksum = calculated_rule_checksum(rule)
            # 等待 publish_prices 完成 test_frozen_million_token_downgrade_and_money_cap 此阶段的边界操作
            await publish_prices(db, base, priority)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 at 捕获时间基准，后续时间比较复用这一时点
            at = datetime.now(UTC)
            # 为 frozen_million_token_downgrade_and_money_cap 准备 frozen 场景数据
            frozen = await GatewayAttemptPricingService(db).prepare(
                enterprise_id=1,
                provider_id=1001,
                provider_account_id=3101,
                provider_model_id=11001,
                collection_id=10001,
                service_tier="priority",
                estimated_quantities=quantities,
                governance_mode="payg",
                governance_exemption_reason=None,
                governance_exemption_approved_by_user_id=None,
                governance_exemption_approved_at=None,
                at=at,
            )
        # 核对 frozen.quota_eq_amount、Decimal 满足 frozen_million_token_downgrade_and_money_cap 的预期契约
        assert frozen.quota_eq_amount == Decimal("3.2")
        # 为 frozen_million_token_downgrade_and_money_cap 准备 payload 场景数据
        payload = frozen.to_snapshot()
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 等待 publish_prices 完成 test_frozen_million_token_downgrade_and_money_cap 此阶段的边界操作
            await publish_prices(db, "50", "100")
        # 为 frozen_million_token_downgrade_and_money_cap 准备 restored 场景数据
        restored = FrozenAttemptPricing.from_snapshot(payload)
        # 核对 restored.value_actual(…).quota_eq_amount、Decimal、restored.value_… 满足 frozen_million_token_downgrade_and_mo…
        assert restored.value_actual(
            quantities, evidence={}, occurred_at=at + timedelta(days=1)
        ).quota_eq_amount == Decimal("3.2")
        # 为 frozen_million_token_downgrade_and_money_cap 准备 downgraded 场景数据
        downgraded = restored.value_actual(
            quantities, evidence={}, occurred_at=at + timedelta(days=1), billing_service_tier="default"
        )
        # 核对 downgraded.quota_eq_amount、Decimal、expected 满足 frozen_million_token_downgrade_and_money_cap 的预期契约
        assert downgraded.quota_eq_amount == Decimal(expected)
        # 依据 base 区分处理路径，保证 test_frozen_million_token_downgrade_and_money_cap 只执行适用分支
        if base == "8":
            # 核对 downgraded.billable_usage.evidence 满足 frozen_million_token_downgrade_and_money_cap 的预期契约
            assert downgraded.billable_usage.evidence["tier_downgrade_cost_capped"] is True
        # Repeated/restarted valuation cannot read the newly published prices.
        assert FrozenAttemptPricing.from_snapshot(payload).value_actual(
            quantities, evidence={}, occurred_at=at + timedelta(days=2), billing_service_tier="default"
        ).quota_eq_amount == Decimal(expected)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_frozen_million_token_downgrade_and_money_cap 结束后继续占用该资源
        await engine.dispose()
