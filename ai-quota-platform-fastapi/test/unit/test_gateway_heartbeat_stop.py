"""Cooperative heartbeat shutdown must join transaction cleanup before accounting."""

# Events make cancellation boundaries deterministic without external services.
import asyncio

# 装配 pytest 依赖，使 test_gateway_heartbeat_stop 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting.gateway_heartbeat，避免在本模块复制其规则
from app.domains.accounting.gateway_heartbeat import PeriodicHeartbeat


# 为 gateway_heartbeat_stop 准备 pytestmark 场景数据
pytestmark = pytest.mark.asyncio


async def test_stop_finishes_active_renewal_without_cancelling_cleanup():
    """Success stop waits for the active renewal and never schedules another one."""
    # 为 stop_finishes_active_renewal_without_cancelling_cleanup 准备 (entered, release, cleaned) 场景数据
    entered, release, cleaned = asyncio.Event(), asyncio.Event(), asyncio.Event()
    # 为 stop_finishes_active_renewal_without_cancelling_cleanup 准备 calls 场景数据
    calls = 0

    # 定义异步函数 renew，封装此处处理步骤
    async def renew():
        # 复用并允许修改外层函数的状态 calls
        nonlocal calls
        # 推进 calls 的累计状态，让后续判定包含本轮处理结果
        calls += 1
        # 调用 entered.set 完成 renew 此阶段的边界操作
        entered.set()
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 release.wait 完成 renew 此阶段的边界操作
            await release.wait()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 等待 asyncio.sleep 完成 renew 此阶段的边界操作
            await asyncio.sleep(0)
            # 调用 cleaned.set 完成 renew 此阶段的边界操作
            cleaned.set()

    # 为 stop_finishes_active_renewal_without_cancelling_cleanup 准备 heartbeat 场景数据
    heartbeat = PeriodicHeartbeat(renew, interval=0.1)
    # 调用 heartbeat.start 完成 test_stop_finishes_active_renewal_without_cancelling_cleanup 此阶段的边界操作
    heartbeat.start()
    # 等待 entered.wait 完成 test_stop_finishes_active_renewal_without_cancelling_cleanup 此阶段的边界操作
    await entered.wait()
    # 为 stop_finishes_active_renewal_without_cancelling_cleanup 准备 stopping 场景数据
    stopping = asyncio.create_task(heartbeat.stop())
    # 等待 asyncio.sleep 完成 test_stop_finishes_active_renewal_without_cancelling_cleanup 此阶段的边界操作
    await asyncio.sleep(0)
    # 核对 stopping.done、cleaned.is_set 满足 stop_finishes_active_renewal_without_cancelling_cleanup 的预期契约
    assert not stopping.done() and not cleaned.is_set()
    # 调用 release.set 完成 test_stop_finishes_active_renewal_without_cancelling_cleanup 此阶段的边界操作
    release.set()
    # 求值 await stopping
    await stopping
    # 完成 heartbeat.stop 的资源收尾，避免 test_stop_finishes_active_renewal_without_cancelling_cleanup 结束后继续占用该资源
    await heartbeat.stop()
    # 调用 heartbeat.start 完成 test_stop_finishes_active_renewal_without_cancelling_cleanup 此阶段的边界操作
    heartbeat.start()
    # 核对 cleaned.is_set、calls 满足 stop_finishes_active_renewal_without_cancelling_cleanup 的预期契约
    assert cleaned.is_set() and calls == 1


async def test_success_exit_propagates_failure_during_stop():
    """A renewal that fails after response completion still prevents successful accounting."""
    # 为 success_exit_propagates_failure_during_stop 准备 (entered, fail) 场景数据
    entered, fail = asyncio.Event(), asyncio.Event()

    # 定义异步函数 renew，封装此处处理步骤
    async def renew():
        # 调用 entered.set 完成 renew 此阶段的边界操作
        entered.set()
        # 等待 fail.wait 完成 renew 此阶段的边界操作
        await fail.wait()
        # 终止 renew 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("renew-failed")

    # 定义异步函数 request，封装此处处理步骤
    async def request():
        # 把资源使用限定在 PeriodicHeartbeat(renew, interval=0.1) 内，退出时交还上下文管理器收尾
        async with PeriodicHeartbeat(renew, interval=0.1):
            # 等待 entered.wait 完成 request 此阶段的边界操作
            await entered.wait()

    # 为 success_exit_propagates_failure_during_stop 准备 running 场景数据
    running = asyncio.create_task(request())
    # 等待 entered.wait 完成 test_success_exit_propagates_failure_during_stop 此阶段的边界操作
    await entered.wait()
    # 等待 asyncio.sleep 完成 test_success_exit_propagates_failure_during_stop 此阶段的边界操作
    await asyncio.sleep(0)
    # 核对 running.done 满足 success_exit_propagates_failure_during_stop 的预期契约
    assert not running.done()
    # 调用 fail.set 完成 test_success_exit_propagates_failure_during_stop 此阶段的边界操作
    fail.set()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 success_exit_propagates_failure_during_stop 通过
    with pytest.raises(RuntimeError, match="renew-failed"):
        # 求值 await running
        await running


async def test_repeated_cancel_of_stop_joins_renewal_then_preserves_cancellation():
    """Cancelling the owner twice cannot interrupt the child transaction's cleanup."""
    # 为 repeated_cancel_of_stop_joins_renewal_then_preserves_cancellation 准备 (entered, release, cleaned) 场景数据
    entered, release, cleaned = asyncio.Event(), asyncio.Event(), asyncio.Event()

    # 定义异步函数 renew，封装此处处理步骤
    async def renew():
        # 调用 entered.set 完成 renew 此阶段的边界操作
        entered.set()
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 release.wait 完成 renew 此阶段的边界操作
            await release.wait()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 等待 asyncio.sleep 完成 renew 此阶段的边界操作
            await asyncio.sleep(0)
            # 调用 cleaned.set 完成 renew 此阶段的边界操作
            cleaned.set()

    # 为 repeated_cancel_of_stop_joins_renewal_then_preserves_cancellation 准备 heartbeat 场景数据
    heartbeat = PeriodicHeartbeat(renew, interval=0.1)
    # 调用 heartbeat.start 完成 test_repeated_cancel_of_stop_joins_renewal_then_preserves_cancellation 此阶段的边界操作
    heartbeat.start()
    # 等待 entered.wait 完成 test_repeated_cancel_of_stop_joins_renewal_then_preserves_cancellation 此阶段的边界操作
    await entered.wait()
    # 为 repeated_cancel_of_stop_joins_renewal_then_preserves_cancellation 准备 stopping 场景数据
    stopping = asyncio.create_task(heartbeat.stop())
    # 等待 asyncio.sleep 完成 test_repeated_cancel_of_stop_joins_renewal_then_preserves_cancellation 此阶段的边界操作
    await asyncio.sleep(0)
    # 调用 stopping.cancel 完成 test_repeated_cancel_of_stop_joins_renewal_then_preserves_cancellation 此阶段的边界操作
    stopping.cancel("original-cancel")
    # 等待 asyncio.sleep 完成 test_repeated_cancel_of_stop_joins_renewal_then_preserves_cancellation 此阶段的边界操作
    await asyncio.sleep(0)
    # 调用 stopping.cancel 完成 test_repeated_cancel_of_stop_joins_renewal_then_preserves_cancellation 此阶段的边界操作
    stopping.cancel("second-cancel")
    # 等待 asyncio.sleep 完成 test_repeated_cancel_of_stop_joins_renewal_then_preserves_cancellation 此阶段的边界操作
    await asyncio.sleep(0)
    # 核对 stopping.done、cleaned.is_set 满足 repeated_cancel_of_stop_joins_renewal_then_preserves_cancellation 的预期契约
    assert not stopping.done() and not cleaned.is_set()
    # 调用 release.set 完成 test_repeated_cancel_of_stop_joins_renewal_then_preserves_cancellation 此阶段的边界操作
    release.set()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 repeated_cancel_of_stop_joins_renewal_then_preserves_cancellation 通过
    with pytest.raises(asyncio.CancelledError, match="original-cancel"):
        # 求值 await stopping
        await stopping
    # 完成 heartbeat.stop 的资源收尾，避免 test_repeated_cancel_of_stop_joins_renewal_then_preserves_cancellation 结束后继续占用该资源
    await heartbeat.stop()
    # 核对 cleaned.is_set、heartbeat._task.done 满足 repeated_cancel_of_stop_joins_renewal_then_preserves_cancellation 的预期契约
    assert cleaned.is_set() and heartbeat._task.done()


async def test_blocked_renewal_has_one_deadline_and_cleanup_finishes():
    """A cooperative blocked renewal is cancelled once at its original interval deadline."""
    # 为 blocked_renewal_has_one_deadline_and_cleanup_finishes 准备 (entered, cleaned) 场景数据
    entered, cleaned = asyncio.Event(), asyncio.Event()
    # 为 blocked_renewal_has_one_deadline_and_cleanup_finishes 准备 cancellation_count 场景数据
    cancellation_count = []

    # 定义异步函数 renew，封装此处处理步骤
    async def renew():
        # 调用 entered.set 完成 renew 此阶段的边界操作
        entered.set()
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 asyncio.Event(…).wait 完成 renew 此阶段的边界操作
            await asyncio.Event().wait()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 通过 cancellation_count.append 维护 renew 的阶段集合，使后续成员处理基于最新状态
            cancellation_count.append(asyncio.current_task().cancelling())
            # 等待 asyncio.sleep 完成 renew 此阶段的边界操作
            await asyncio.sleep(0.01)
            # 调用 cleaned.set 完成 renew 此阶段的边界操作
            cleaned.set()

    # 为 blocked_renewal_has_one_deadline_and_cleanup_finishes 准备 heartbeat 场景数据
    heartbeat = PeriodicHeartbeat(renew, interval=0.05)
    # 调用 heartbeat.start 完成 test_blocked_renewal_has_one_deadline_and_cleanup_finishes 此阶段的边界操作
    heartbeat.start()
    # 等待 entered.wait 完成 test_blocked_renewal_has_one_deadline_and_cleanup_finishes 此阶段的边界操作
    await entered.wait()
    # The bound includes the declared deadline plus cooperative driver cleanup.
    await asyncio.wait_for(heartbeat.stop(), 0.5)
    # 核对 cleaned.is_set、cancellation_count 满足 blocked_renewal_has_one_deadline_and_cleanup_finishes 的预期契约
    assert cleaned.is_set() and cancellation_count == [1]
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 blocked_renewal_has_one_deadline_and_cleanup_finishes 通过
    with pytest.raises(TimeoutError):
        # 调用 heartbeat.check 完成 test_blocked_renewal_has_one_deadline_and_cleanup_finishes 此阶段的边界操作
        heartbeat.check()


async def test_original_failure_survives_renewal_failure_during_exit():
    """Cleanup cannot replace the caller's original failure with a renewal failure."""
    # 为 original_failure_survives_renewal_failure_during_exit 准备 entered 场景数据
    entered = asyncio.Event()

    # 定义异步函数 renew，封装此处处理步骤
    async def renew():
        # 调用 entered.set 完成 renew 此阶段的边界操作
        entered.set()
        # 等待 asyncio.sleep 完成 renew 此阶段的边界操作
        await asyncio.sleep(0.01)
        # 终止 renew 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("secondary")

    # 核对此路径按约定抛出异常，避免把无错误返回误判为 original_failure_survives_renewal_failure_during_exit 通过
    with pytest.raises(ValueError, match="original"):
        # 把资源使用限定在 PeriodicHeartbeat(renew, interval=0.1) 内，退出时交还上下文管理器收尾
        async with PeriodicHeartbeat(renew, interval=0.1):
            # 等待 entered.wait 完成 test_original_failure_survives_renewal_failure_during_exit 此阶段的边界操作
            await entered.wait()
            # 终止 test_original_failure_survives_renewal_failure_during_exit 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("original")


async def test_stop_before_start_is_idempotent_and_immediate():
    """Stopping an unused heartbeat cannot start a task later."""

    # 定义异步函数 renew，封装此处处理步骤
    async def renew():
        # 终止 renew 此条失败路径，将异常交给调用方决定后续处理
        raise AssertionError("must not renew")

    # 为 stop_before_start_is_idempotent_and_immediate 准备 heartbeat 场景数据
    heartbeat = PeriodicHeartbeat(renew, interval=60)
    # 等待 asyncio.wait_for 完成 test_stop_before_start_is_idempotent_and_immediate 此阶段的边界操作
    await asyncio.wait_for(heartbeat.stop(), 0.1)
    # 调用 heartbeat.start 完成 test_stop_before_start_is_idempotent_and_immediate 此阶段的边界操作
    heartbeat.start()
    # 完成 heartbeat.stop 的资源收尾，避免 test_stop_before_start_is_idempotent_and_immediate 结束后继续占用该资源
    await heartbeat.stop()
    # 核对 heartbeat._task 满足 stop_before_start_is_idempotent_and_immediate 的预期契约
    assert heartbeat._task is None
