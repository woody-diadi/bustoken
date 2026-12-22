"""BE-06 outbox idempotency, pending, and not-applicable tests."""

# 模块说明：实现 test_costing_background 的职责、边界和可观察行为。

# 装配 UTC, datetime, timedelta 依赖，使 test_costing_background 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_costing_background 使用标准接口完成其职责
from decimal import Decimal

# 复用真实实现 app.domains.costing.background，避免在本模块复制其规则
from app.domains.costing.background import UsageValuedCostingConsumer

# 复用真实实现 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import (
    CostMode,
    CostVersionSnapshot,
    DimensionRate,
    FxSnapshot,
    PricingStrategy,
)

# 复用真实实现 app.domains.costing.fakes，避免在本模块复制其规则
from app.domains.costing.fakes import InMemoryCostingUnitOfWorkFactory

# 复用真实实现 app.domains.costing.repository，避免在本模块复制其规则
from app.domains.costing.repository import UsageCostContext


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 8, 6, tzinfo=UTC)


# 业务意图：为测试场景构造 方法 _payload 所需的输入、状态或替身。
def _payload(kind: str = "usage", usage_id: int = 1) -> dict:
    """为测试场景构造 方法 _payload 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "usage_record_id": usage_id,
        "enterprise_id": 1,
        "request_id": "request-1",
        "provider_attempt_id": 20,
        "provider_account_id": 30,
        "accounting_kind": kind,
        "quota_eq_amount": "100",
        "normalized_quantity_snapshot": {
            "input_tokens": 1000,
            "output_tokens": 500,
            "cache_read_tokens": 0,
            "cache_creation_tokens": 0,
            "reasoning_tokens": 0,
            "total_tokens": 1500,
            "per_request": 1,
            "additional_quantities": {},
        },
        "accounted_at": NOW.isoformat(),
        "correction_group_key": None,
    }


# 业务意图：为测试场景构造 方法 _context 所需的输入、状态或替身。
def _context(*, scope: str = "enterprise", version=True) -> UsageCostContext:
    """为测试场景构造 方法 _context 所需的输入、状态或替身。"""
    # 准备 cost_version，作为当前流程的中间状态或输出数据。
    cost_version = (
        CostVersionSnapshot(
            id=40,
            enterprise_id=1,
            provider_account_id=30,
            version_no=1,
            cost_mode=CostMode.PAYG,
            pricing_strategy=PricingStrategy.DIMENSION_RATES,
            settlement_currency="CNY",
            formula_version="cost-v1",
            effective_from=NOW - timedelta(days=1),
        )
        if version
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else None
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return UsageCostContext(
        enterprise_id=1,
        base_currency="CNY",
        rounding_scale=6,
        provider_account_id=30,
        account_scope=scope,
        provider_model_id=5,
        service_tier="standard",
        dispatch_started_at=NOW,
        cost_version=cost_version,
        fx=(FxSnapshot("CNY", "CNY", Decimal("1"), None, "same_currency", NOW) if version else None),
        rate_lines=(
            DimensionRate("input_tokens", "token", Decimal("1000"), Decimal("2"), 5, "standard"),
            DimensionRate("output_tokens", "token", Decimal("1000"), Decimal("4"), 5, "standard"),
            DimensionRate("per_request", "request", Decimal("1"), Decimal("0"), 5, "standard"),
        ),
    )


# 业务意图：验证 方法 test_usage_valued_consumer_is_idempotent 覆盖的业务场景、约束条件和异常边界。
async def test_usage_valued_consumer_is_idempotent() -> None:
    """验证 方法 test_usage_valued_consumer_is_idempotent 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 InMemoryCostingUnitOfWorkFactory 获取 factory，供后续业务分支继续处理。
    factory = InMemoryCostingUnitOfWorkFactory()
    # 调用 _context 获取 factory.repository.contexts[1]，供后续业务分支继续处理。
    factory.repository.contexts[1] = _context()
    # 调用 UsageValuedCostingConsumer 获取 consumer，供后续业务分支继续处理。
    consumer = UsageValuedCostingConsumer(factory)

    # 调用 consume 获取 first，供后续业务分支继续处理。
    first = await consumer.consume(event_id="event-1", payload_hash="a" * 64, payload=_payload())
    # 调用 consume 获取 replay，供后续业务分支继续处理。
    replay = await consumer.consume(event_id="event-1", payload_hash="a" * 64, payload=_payload())

    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.status == "valued"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert replay.replayed is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.entry_id == replay.entry_id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(factory.repository.entries) == 1
    # 准备 projection，作为当前流程的中间状态或输出数据。
    projection = factory.repository.usage_projections[(1, 1)]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection["recognized_base_cost"] == Decimal("4.000000")


# 业务意图：验证 方法 test_missing_cost_version_is_pending_and_does_not_create_zero_entry 覆盖的业务场景、约束条件和异常边界。
async def test_missing_cost_version_is_pending_and_does_not_create_zero_entry() -> None:
    """验证 方法 test_missing_cost_version_is_pending_and_does_not_create_zero_entry 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 InMemoryCostingUnitOfWorkFactory 获取 factory，供后续业务分支继续处理。
    factory = InMemoryCostingUnitOfWorkFactory()
    # 调用 _context 获取 factory.repository.contexts[1]，供后续业务分支继续处理。
    factory.repository.contexts[1] = _context(version=False)
    # 调用 consume 获取 result，供后续业务分支继续处理。
    result = await UsageValuedCostingConsumer(factory).consume(
        event_id="event-1", payload_hash="a" * 64, payload=_payload()
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.status == "pending"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.failure_code == "cost_version_missing"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert factory.repository.entries == {}


# 业务意图：验证 方法 test_missing_fx_is_pending_and_does_not_create_zero_entry 覆盖的业务场景、约束条件和异常边界。
async def test_missing_fx_is_pending_and_does_not_create_zero_entry() -> None:
    """验证 方法 test_missing_fx_is_pending_and_does_not_create_zero_entry 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 InMemoryCostingUnitOfWorkFactory 获取 factory，供后续业务分支继续处理。
    factory = InMemoryCostingUnitOfWorkFactory()
    # 调用 _context 获取 context，供后续业务分支继续处理。
    context = _context()
    # 调用 UsageCostContext 获取 factory.repository.contexts[1]，供后续业务分支继续处理。
    factory.repository.contexts[1] = UsageCostContext(**{**context.__dict__, "fx": None})
    # 调用 consume 获取 result，供后续业务分支继续处理。
    result = await UsageValuedCostingConsumer(factory).consume(
        event_id="event-1", payload_hash="a" * 64, payload=_payload()
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.status == "pending"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.failure_code == "enterprise_fx_rate_missing"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert factory.repository.entries == {}


# 业务意图：验证 方法 test_approved_system_account_is_not_applicable_without_cost_entry 覆盖的业务场景、约束条件和异常边界。
async def test_approved_system_account_is_not_applicable_without_cost_entry() -> None:
    """验证 方法 test_approved_system_account_is_not_applicable_without_cost_entry 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 InMemoryCostingUnitOfWorkFactory 获取 factory，供后续业务分支继续处理。
    factory = InMemoryCostingUnitOfWorkFactory()
    # 调用 _context 获取 factory.repository.contexts[1]，供后续业务分支继续处理。
    factory.repository.contexts[1] = _context(scope="system", version=False)
    # 调用 consume 获取 result，供后续业务分支继续处理。
    result = await UsageValuedCostingConsumer(factory).consume(
        event_id="event-1", payload_hash="a" * 64, payload=_payload()
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.status == "not_applicable"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert factory.repository.entries == {}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert factory.repository.usage_projections[(1, 1)]["costing_status"] == "not_applicable"
