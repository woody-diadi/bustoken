"""覆盖测试模块 test window reservation runtime 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_window_reservation_runtime 的职责、边界和可观察行为。
import asyncio

# 装配 UTC, datetime, timedelta 依赖，使 test_window_reservation_runtime 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_window_reservation_runtime 使用标准接口完成其职责
from decimal import Decimal

# 装配 pytest 依赖，使 test_window_reservation_runtime 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.supply.scheduler_runtime，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime import (
    ConfirmWindowsCommand,
    InMemorySupplySchedulerRepository,
    ReleaseWindowsCommand,
    ReserveWindowsCommand,
    WindowPolicy,
    WindowReservationService,
    WindowType,
)


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 1, tzinfo=UTC)


# 业务意图：为测试场景构造 方法 _policy 所需的输入、状态或替身。
def _policy():
    """为测试场景构造 方法 _policy 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return WindowPolicy(
        id=1,
        enterprise_id=7,
        scope_key="enterprise:7",
        account_id=101,
        window_type=WindowType.MONTHLY,
        enabled=True,
        reserve_mode="observed_only",
        safety_ratio=Decimal("1"),
        native_balance_floor=None,
        native_balance_unit=None,
        fallback_only=False,
        configured_at=NOW,
        version=1,
    )


# 业务意图：为测试场景构造 方法 _reserve 所需的输入、状态或替身。
def _reserve(request_id, amount="60"):
    """为测试场景构造 方法 _reserve 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return ReserveWindowsCommand(
        enterprise_id=7,
        scope_key="enterprise:7",
        account_id=101,
        request_id=request_id,
        attempt_no=1,
        estimated_quota_eq={WindowType.MONTHLY: Decimal(amount)},
        now=NOW,
        expires_at=NOW + timedelta(minutes=5),
        expected_policy_versions={WindowType.MONTHLY: 1},
    )


# 业务意图：验证 方法 test_concurrent_window_reservations_are_idempotently_recorded 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_concurrent_window_reservations_are_idempotently_recorded() -> None:
    """验证 方法 test_concurrent_window_reservations_are_idempotently_recorded 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 InMemorySupplySchedulerRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemorySupplySchedulerRepository(policies=(_policy(),))
    # 调用 WindowReservationService 获取 service，供后续业务分支继续处理。
    service = WindowReservationService(repository)
    # 调用 gather 获取 results，供后续业务分支继续处理。
    results = await asyncio.gather(
        service.reserve(_reserve("request-a")),
        service.reserve(_reserve("request-b")),
        return_exceptions=True,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(not isinstance(item, BaseException) for item in results)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(repository.reservations) == 2


# 业务意图：验证 方法 test_overrun_and_late_settlement_are_explicit 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_overrun_and_late_settlement_are_explicit() -> None:
    """验证 方法 test_overrun_and_late_settlement_are_explicit 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 InMemorySupplySchedulerRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemorySupplySchedulerRepository(policies=(_policy(),))
    # 调用 WindowReservationService 获取 service，供后续业务分支继续处理。
    service = WindowReservationService(repository)
    # 调用 reserve 获取 bundle，供后续业务分支继续处理。
    bundle = await service.reserve(_reserve("late", amount="20"))
    # 调用 release 获取 released，供后续业务分支继续处理。
    released = await service.release(
        ReleaseWindowsCommand(
            scope_key="enterprise:7",
            request_id="late",
            attempt_no=1,
            reservation_fences=bundle.fences,
            now=NOW + timedelta(seconds=1),
        )
    )
    # 调用 confirm 获取 late，供后续业务分支继续处理。
    late = await service.confirm(
        ConfirmWindowsCommand(
            scope_key="enterprise:7",
            request_id="late",
            attempt_no=1,
            confirmed_quota_eq={WindowType.MONTHLY: Decimal("25")},
            reservation_fences=released.fences,
            now=NOW + timedelta(seconds=2),
            settlement_quality="exact",
        )
    )
    # 准备 row，作为当前流程的中间状态或输出数据。
    row = late.reservations[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.status == "late_settled"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.overrun_quota_eq == Decimal("5")


# 业务意图：验证 方法 test_native_balance_only_creates_no_fake_quota_eq_reservation 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_native_balance_only_creates_no_fake_quota_eq_reservation() -> None:
    """验证 方法 test_native_balance_only_creates_no_fake_quota_eq_reservation 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _policy 获取 policy，供后续业务分支继续处理。
    policy = _policy()
    # 调用 WindowPolicy 获取 policy，供后续业务分支继续处理。
    policy = WindowPolicy(
        **{
            **policy.__dict__,
            "window_type": WindowType.BALANCE,
            "reserve_mode": "native_balance_only",
            "native_balance_floor": Decimal("10"),
            "native_balance_unit": "credit",
        }
    )
    # 调用 InMemorySupplySchedulerRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemorySupplySchedulerRepository(policies=(policy,))
    # 调用 reserve 获取 bundle，供后续业务分支继续处理。
    bundle = await WindowReservationService(repository).reserve(
        ReserveWindowsCommand(
            enterprise_id=7,
            scope_key="enterprise:7",
            account_id=101,
            request_id="native-only",
            attempt_no=1,
            estimated_quota_eq={WindowType.BALANCE: Decimal("10")},
            now=NOW,
            expires_at=NOW + timedelta(minutes=5),
        )
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert bundle.reservations == ()
