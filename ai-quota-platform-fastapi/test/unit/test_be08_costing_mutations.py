"""Cost-version and FX publication workflows required by the BE-08 gate."""

# 模块说明：实现 test_be08_costing_mutations 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime, timedelta 依赖，使 test_be08_costing_mutations 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_be08_costing_mutations 使用标准接口完成其职责
from decimal import Decimal

# 装配 json 依赖，使 test_be08_costing_mutations 使用标准接口完成其职责
import json

# 装配 pytest 依赖，使 test_be08_costing_mutations 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.costing，避免在本模块复制其规则
from app.domains.costing import api

# 复用真实实现 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import (
    EnterpriseFxRateVersion,
    ProviderAccountCostRateLine,
    ProviderAccountCostVersion,
)

# 复用真实实现 app.domains.costing.schemas，避免在本模块复制其规则
from app.domains.costing.schemas import CostRateLineCreate, CostVersionCreate, FxVersionCreate

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderAccount

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, Session, request, user


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 8, tzinfo=UTC)


# 业务意图：为测试场景构造 方法 data 所需的输入、状态或替身。
def data(response):
    """为测试场景构造 方法 data 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return json.loads(response.body)["data"]


# 业务意图：验证 方法 test_create_payg_cost_version_and_dimension_rate_line 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_create_payg_cost_version_and_dimension_rate_line() -> None:
    """验证 方法 test_create_payg_cost_version_and_dimension_rate_line 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 ProviderAccount 获取 account，供后续业务分支继续处理。
    account = ProviderAccount(id=4, enterprise_id=7, scope="enterprise")
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session((Result((0,)),), gets={(ProviderAccount, 4): account})
    # 调用 create_cost_version 获取 response，供后续业务分支继续处理。
    response = await api.create_cost_version(
        request(),
        4,
        CostVersionCreate(
            enterprise_id=7,
            cost_mode="payg",
            pricing_strategy="dimension_rates",
            settlement_currency="USD",
            effective_from=NOW,
        ),
        db=session,
        current_user=user("finance_admin"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 201
    # 准备 version，作为当前流程的中间状态或输出数据。
    version = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert version.provider_account_id == 4
    # 保证内部不变量成立，避免无效状态继续传播。
    assert version.version_no == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert version.status == "draft"

    # 准备 version.pricing_strategy，作为当前流程的中间状态或输出数据。
    version.pricing_strategy = "dimension_rates"
    # 调用 Session 获取 rate_session，供后续业务分支继续处理。
    rate_session = Session((Result((version,)),))
    # 调用 add_cost_rate_line 获取 rate_response，供后续业务分支继续处理。
    rate_response = await api.add_cost_rate_line(
        request(),
        4,
        1,
        CostRateLineCreate(
            enterprise_id=7,
            usage_dimension="input_tokens",
            quantity_unit="token",
            unit_size="1000",
            settlement_unit_rate="1.25",
        ),
        db=rate_session,
        current_user=user("finance_admin"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rate_response.status_code == 201
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rate_session.added[0].settlement_unit_rate == Decimal("1.25")


# 业务意图：验证 方法 test_publish_cost_version_requires_rates_then_activates_without_overlap 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_publish_cost_version_requires_rates_then_activates_without_overlap() -> None:
    """验证 方法 test_publish_cost_version_requires_rates_then_activates_without_overlap 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 ProviderAccountCostVersion 获取 version，供后续业务分支继续处理。
    version = ProviderAccountCostVersion(
        id=3,
        enterprise_id=7,
        provider_account_id=4,
        version_no=1,
        cost_mode="payg",
        pricing_strategy="dimension_rates",
        settlement_currency="USD",
        effective_from=NOW,
        status="draft",
        formula_version="v1",
        created_by_user_id=9,
        version=1,
    )
    # 调用 publish_cost_version 获取 missing，供后续业务分支继续处理。
    account = ProviderAccount(id=4, enterprise_id=7, scope="enterprise", scope_key="enterprise:7")
    rate = ProviderAccountCostRateLine(
        enterprise_id=7,
        cost_version_id=3,
        service_tier="standard",
        unit_size=Decimal(1000),
        settlement_unit_rate=Decimal("1.25"),
        quantity_unit="token",
        usage_dimension="input_tokens",
    )
    missing = await api.publish_cost_version(
        request(),
        4,
        3,
        db=Session((Result((version,)), Result((account,)), Result((version,)), Result())),
        current_user=user("finance_admin"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert missing.status_code == 409
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data(missing)["error_code"] == "provider_cost_rate_lines_missing"

    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session((Result((version,)), Result((account,)), Result((version,)), Result((rate,)), Result()))
    # 调用 publish_cost_version 获取 published，供后续业务分支继续处理。
    published = await api.publish_cost_version(request(), 4, 3, db=session, current_user=user("finance_admin"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert published.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert version.status == "active" and version.version == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.commits == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.refreshed == [version]


# 业务意图：验证 方法 test_fx_draft_creation_and_publication_are_versioned_and_overlap_safe 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_fx_draft_creation_and_publication_are_versioned_and_overlap_safe() -> None:
    """验证 方法 test_fx_draft_creation_and_publication_are_versioned_and_overlap_safe 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 Session 获取 create_session，供后续业务分支继续处理。
    create_session = Session((Result((0,)),))
    # 调用 create_fx_version 获取 created，供后续业务分支继续处理。
    created = await api.create_fx_version(
        request(),
        FxVersionCreate(
            enterprise_id=7,
            from_currency="usd",
            to_currency="cny",
            rate="7.20",
            source_type="finance_system",
            source_reference="PBOC-20260808",
            effective_from=NOW,
        ),
        db=create_session,
        current_user=user("finance_admin"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert created.status_code == 201
    # 准备 fx，作为当前流程的中间状态或输出数据。
    fx = create_session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (fx.from_currency, fx.to_currency, fx.version_no) == ("USD", "CNY", 1)

    # 调用 EnterpriseFxRateVersion 获取 fx，供后续业务分支继续处理。
    fx = EnterpriseFxRateVersion(
        id=8,
        enterprise_id=7,
        version_no=1,
        from_currency="USD",
        to_currency="CNY",
        rate=Decimal("7.2"),
        source_type="official",
        effective_from=NOW,
        status="draft",
        created_by_user_id=9,
        version=1,
    )
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session((Result((fx,)), Result()))
    # 调用 publish_fx_version 获取 published，供后续业务分支继续处理。
    published = await api.publish_fx_version(request(), 8, db=session, current_user=user("finance_admin"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert published.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert fx.status == "published" and fx.version == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.refreshed == [fx]


# 业务意图：验证 方法 test_invalid_cost_and_fx_shapes_fail_without_writes 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_invalid_cost_and_fx_shapes_fail_without_writes() -> None:
    """验证 方法 test_invalid_cost_and_fx_shapes_fail_without_writes 覆盖的业务场景、约束条件和异常边界。"""
    with pytest.raises(ValueError, match="cost_mode"):
        CostVersionCreate.model_validate({"enterprise_id": 7, "cost_mode": "zero_cost"})
    same_fx = await api.create_fx_version(
        request(),
        FxVersionCreate(
            enterprise_id=7,
            from_currency="USD",
            to_currency="usd",
            rate="1",
            source_type="manual",
            effective_from=NOW,
        ),
        db=Session(),
        current_user=user("finance_admin"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data(same_fx)["error_code"] == "same_currency_fx_version_forbidden"


# 业务意图：Subscription amounts are derived only by the subscription-product service.
def test_public_cost_version_creation_rejects_subscription_costs() -> None:
    """Subscription costs cannot pass the public PAYG request model."""
    cost = {
        "enterprise_id": 7,
        "pricing_strategy": "dimension_rates",
        "settlement_currency": "USD",
        "effective_from": NOW,
    }
    with pytest.raises(ValueError, match="cost_mode"):
        CostVersionCreate.model_validate({**cost, "cost_mode": "subscription"})
    for name, value in (("subscription_product_version_id", 301), ("subscription_fee_amount", "10")):
        with pytest.raises(ValueError, match=name):
            CostVersionCreate.model_validate({**cost, "cost_mode": "payg", name: value})


# 业务意图：验证 方法 test_publish_cost_version_can_supersede_active_version 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_publish_cost_version_can_supersede_active_version() -> None:
    """验证 方法 test_publish_cost_version_can_supersede_active_version 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 earlier，作为当前流程的中间状态或输出数据。
    earlier = NOW - timedelta(days=1)
    # 调用 ProviderAccountCostVersion 获取 active，供后续业务分支继续处理。
    active = ProviderAccountCostVersion(
        id=2,
        enterprise_id=7,
        provider_account_id=4,
        version_no=1,
        cost_mode="payg",
        pricing_strategy="statement_only",
        settlement_currency="USD",
        effective_from=earlier,
        effective_to=None,
        status="active",
        formula_version="v1",
        created_by_user_id=9,
        version=1,
    )
    # 调用 ProviderAccountCostVersion 获取 draft，供后续业务分支继续处理。
    draft = ProviderAccountCostVersion(
        id=3,
        enterprise_id=7,
        provider_account_id=4,
        version_no=2,
        cost_mode="payg",
        pricing_strategy="statement_only",
        settlement_currency="USD",
        effective_from=NOW,
        status="draft",
        formula_version="v1",
        created_by_user_id=9,
        version=1,
    )
    # 调用 Session 获取 session，供后续业务分支继续处理。
    account = ProviderAccount(id=4, enterprise_id=7, scope="enterprise", scope_key="enterprise:7")
    session = Session((Result((draft,)), Result((account,)), Result((draft,)), Result((active,)), Result()))
    # 调用 publish_cost_version 获取 published，供后续业务分支继续处理。
    published = await api.publish_cost_version(
        request(),
        4,
        3,
        True,
        db=session,
        current_user=user("finance_admin"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert published.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert draft.status == "active" and draft.version == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert active.effective_to == NOW and active.version == 2
