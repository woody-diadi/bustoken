"""Renewable ownership and cancellation regressions without external services."""

# 模块说明：实现 test_task_leases 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 test_task_leases 使用标准接口完成其职责
import asyncio

# 装配 AsyncMock 依赖，使 test_task_leases 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_task_leases 使用标准接口完成其职责
import pytest

# 复用真实实现 app.utils.task_lease，避免在本模块复制其规则
from app.utils.task_lease import LeaseLostError, run_with_lease


# 业务意图：验证 方法 test_expired_lease_never_starts_work 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_expired_lease_never_starts_work() -> None:
    """验证 方法 test_expired_lease_never_starts_work 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 AsyncMock 获取 runner，供后续业务分支继续处理。
    runner = AsyncMock()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LeaseLostError):
        # 调用 run_with_lease 完成当前阶段的外部交互或状态处理。
        await run_with_lease(runner, renew=AsyncMock(return_value=False), interval=0.1)
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    runner.assert_not_awaited()


# 业务意图：验证 方法 test_failed_heartbeat_cancels_and_joins_work 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize("renewal_result", [False, ConnectionError("database unavailable")])
async def test_failed_heartbeat_cancels_and_joins_work(renewal_result) -> None:
    """验证 方法 test_failed_heartbeat_cancels_and_joins_work 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 Event 获取 cancelled，供后续业务分支继续处理。
    cancelled = asyncio.Event()

    # 业务意图：为测试场景构造 方法 runner 所需的输入、状态或替身。
    async def runner():
        """为测试场景构造 方法 runner 所需的输入、状态或替身。"""
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 wait 完成当前阶段的外部交互或状态处理。
            await asyncio.Event().wait()
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 调用 set 完成当前阶段的外部交互或状态处理。
            cancelled.set()

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises((LeaseLostError, ConnectionError)):
        # 调用 run_with_lease 完成当前阶段的外部交互或状态处理。
        await run_with_lease(runner, renew=AsyncMock(side_effect=[True, renewal_result]), interval=0.01)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cancelled.is_set()


# 业务意图：验证 方法 test_parent_cancellation_does_not_leave_poll_running 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_parent_cancellation_does_not_leave_poll_running() -> None:
    """验证 方法 test_parent_cancellation_does_not_leave_poll_running 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 (started, cancelled)，作为当前流程的中间状态或输出数据。
    started, cancelled = asyncio.Event(), asyncio.Event()
    # 调用 AsyncMock 获取 renew，供后续业务分支继续处理。
    renew = AsyncMock(return_value=True)

    # 业务意图：为测试场景构造 方法 runner 所需的输入、状态或替身。
    async def runner():
        """为测试场景构造 方法 runner 所需的输入、状态或替身。"""
        # 调用 set 完成当前阶段的外部交互或状态处理。
        started.set()
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 wait 完成当前阶段的外部交互或状态处理。
            await asyncio.Event().wait()
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 调用 set 完成当前阶段的外部交互或状态处理。
            cancelled.set()

    # 调用 create_task 获取 task，供后续业务分支继续处理。
    task = asyncio.create_task(run_with_lease(runner, renew=renew, interval=1))
    # 调用 wait_for 完成当前阶段的外部交互或状态处理。
    await asyncio.wait_for(started.wait(), 1)
    # 调用 cancel 完成当前阶段的外部交互或状态处理。
    task.cancel()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(asyncio.CancelledError):
        # 调用 task 完成当前阶段的外部交互或状态处理。
        await task
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cancelled.is_set()
