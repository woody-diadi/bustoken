"""Money invariants for bill totals and multi-currency subscription allocations."""

# 模块说明：实现 test_statement_settlement 的职责、边界和可观察行为。

# 引入当前逻辑所需依赖，保持模块边界清晰。
from decimal import Decimal

# 装配 pytest 依赖，使 test_statement_settlement 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.costing.application，避免在本模块复制其规则
from app.domains.costing.application import SubscriptionAllocator, SubscriptionClosingService

# 复用真实实现 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import CloseUnitRef, SubscriptionCloseUnit, SubscriptionUsage

# 复用真实实现 app.domains.costing.fakes，避免在本模块复制其规则
from app.domains.costing.fakes import InMemorySubscriptionCloseRepository

# 复用真实实现 app.domains.costing.settlement_calculation，避免在本模块复制其规则
from app.domains.costing.settlement_calculation import allocate_control_total

# 复用真实实现 test.unit.test_costing_application，避免在本模块复制其规则
from test.unit.test_costing_application import NOW, _fx


# 验证 test control total allocation is exact deterministic and preserves precision 场景，覆盖预期结果与失败语义。
@pytest.mark.parametrize("scale", [0, 2, 6, 12])
@pytest.mark.parametrize("weights", [["1", "1", "1"], ["0", "0"], ["2", "-1", "1"], ["1000000", "0.000001"]])
def test_control_total_allocation_is_exact_deterministic_and_preserves_precision(scale, weights):
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = [Decimal(value) for value in weights]
    # 调用 allocate_control_total 获取 first，供后续业务分支继续处理。
    first = allocate_control_total(Decimal("0.01"), values, scale=scale)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first == allocate_control_total(Decimal("0.01"), values, scale=scale)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sum(first) == Decimal("0.01").quantize(Decimal(1).scaleb(-scale))
    # 根据 all((value >= 0 for value in values)) 选择对应业务分支。
    if all(value >= 0 for value in values):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert all(value >= 0 for value in first)


# 验证 test subscription allocation keeps usd and cny totals separate 场景，覆盖预期结果与失败语义。
@pytest.mark.parametrize("count", [0, 3, 101])
def test_subscription_allocation_keeps_usd_and_cny_totals_separate(count):
    # 调用 close 获取 result，供后续业务分支继续处理。
    result = SubscriptionAllocator.close(
        enterprise_id=1,
        provider_account_id=30,
        cost_version_id=40,
        recognition_base_amount=Decimal("70"),
        settlement_currency="USD",
        fx=_fx("7"),
        usages=[SubscriptionUsage(index + 1, Decimal(1), NOW) for index in range(count)],
        rounding_scale=6,
        occurred_at=NOW,
        subscription_cycle_id=50,
        idempotency_prefix="invoice",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sum(row.base_amount for row in result.entries) == Decimal("70")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sum(row.settlement_amount for row in result.entries) == Decimal("10")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(row.settlement_currency == "USD" and row.base_currency == "CNY" for row in result.entries)


# 验证 test many subcent allocations do not create a negative last row 场景，覆盖预期结果与失败语义。
def test_many_subcent_allocations_do_not_create_a_negative_last_row():
    # 调用 close 获取 result，供后续业务分支继续处理。
    result = SubscriptionAllocator.close(
        enterprise_id=1,
        provider_account_id=30,
        cost_version_id=40,
        recognition_base_amount=Decimal("0.02"),
        settlement_currency="CNY",
        fx=_fx(),
        usages=[SubscriptionUsage(index + 1, Decimal(1), NOW) for index in range(3)],
        rounding_scale=2,
        occurred_at=NOW,
        subscription_cycle_id=50,
        idempotency_prefix="tiny",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sum(row.base_amount for row in result.entries) == Decimal("0.02")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(row.base_amount >= 0 for row in result.entries)


# 验证 test chunked close preserves both frozen control totals 场景，覆盖预期结果与失败语义。
@pytest.mark.asyncio
@pytest.mark.parametrize("batch_size", [1, 2, 100])
async def test_chunked_close_preserves_both_frozen_control_totals(batch_size):
    # 调用 SubscriptionCloseUnit 获取 unit，供后续业务分支继续处理。
    unit = SubscriptionCloseUnit(
        unit_id=50,
        unit_ref=CloseUnitRef.billing_cycle(50),
        enterprise_id=1,
        provider_account_id=30,
        cost_version_id=40,
        subscription_cycle_id=50,
        subscription_cost_period_id=None,
        recognition_base_amount=Decimal("70.123457"),
        recognition_settlement_amount=Decimal("10"),
        settlement_currency="USD",
        fx=_fx("7.0123456789"),
        rounding_scale=6,
        status="ready",
    )
    # 调用 tuple 获取 usages，供后续业务分支继续处理。
    usages = tuple(SubscriptionUsage(index + 1, Decimal(1), NOW) for index in range(3))
    # 调用 InMemorySubscriptionCloseRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemorySubscriptionCloseRepository(unit, usages)
    # 调用 SubscriptionClosingService 获取 service，供后续业务分支继续处理。
    service = SubscriptionClosingService(repository)
    # 持续处理当前状态，直到业务退出条件成立。
    while repository.unit.status != "closed":
        # 调用 run_batch 完成当前阶段的外部交互或状态处理。
        await service.run_batch(CloseUnitRef.billing_cycle(50), at=NOW, batch_size=batch_size)
    # 调用 tuple 获取 entries，供后续业务分支继续处理。
    entries = tuple(repository.entries.values())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sum(row.base_amount for row in entries) == Decimal("70.123457")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sum(row.settlement_amount for row in entries) == Decimal("10")
    # 调用 run_batch 获取 replay，供后续业务分支继续处理。
    replay = await service.run_batch(CloseUnitRef.billing_cycle(50), at=NOW, batch_size=batch_size)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert replay.replayed and len(repository.entries) == 3
