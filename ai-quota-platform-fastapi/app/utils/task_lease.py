"""在可续租的所有权丢失时取消异步工作，并等待其完成清理。"""

# 模块说明：实现 task_lease 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 task_lease 使用标准接口完成其职责
import asyncio

# 装配 Awaitable, Callable 依赖，使 task_lease 使用标准接口完成其职责
from collections.abc import Awaitable, Callable

# 装配 TypeVar 依赖，使 task_lease 使用标准接口完成其职责
from typing import TypeVar


# 调用 TypeVar 获取 ResultT，供后续业务分支继续处理。
ResultT = TypeVar("ResultT")


# 业务意图：表示执行者已失去租约，调用方不得提交旧 owner 的结果。
class LeaseLostError(RuntimeError):
    """表示执行者已失去租约，调用方不得提交旧 owner 的结果。"""


# 业务意图：在启动前和执行期间续租，续租失败时 fail-closed 取消业务工作。
async def run_with_lease[ResultT](
    runner: Callable[[], Awaitable[ResultT]],
    *,
    renew: Callable[[], Awaitable[bool]],
    interval: float,
) -> ResultT:
    """在启动前和执行期间续租，续租失败时 fail-closed 取消业务工作。

    runner 必须允许取消传播，并在最终数据库写入处自行做版本/所有权栅栏；单独的
    心跳不能保护已经暂停到租约过期之后的进程。
    """

    # 非正间隔无法建立有意义的续租周期，调用方配置错误应在创建 task 前暴露。
    if interval <= 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("lease renewal interval must be positive")
    # 先续租一次；如果初始所有权已丢失，绝不启动 runner。
    if not await asyncio.wait_for(renew(), timeout=interval):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise LeaseLostError("task lease is no longer owned")

    # 业务意图：按固定间隔续租，直到续租失败或外层清理取消它。
    async def heartbeat() -> None:
        """按固定间隔续租，直到续租失败或外层清理取消它。"""

        # 心跳没有固定次数上限，直到 runner 结束、续租失败或外部取消 finally 收尾。
        while True:
            # 每轮先等待一个配置周期，再以同一周期限制续租调用本身的阻塞时间。
            await asyncio.sleep(interval)
            # False 或 renew 抛出的异常都代表无法证明所有权，交给等待方传播。
            if not await asyncio.wait_for(renew(), timeout=interval):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise LeaseLostError("task lease was lost during execution")

    # 业务意图：执行可取消的业务 runner，并把其结果或异常交给等待方。
    async def execute() -> ResultT:
        """执行可取消的业务 runner，并把其结果或异常交给等待方。"""

        # 单独包装 runner，使其拥有可取消的 task，并与 heartbeat 竞争完成时刻。
        return await runner()

    # 工作和心跳并行；心跳失败时必须让工作 task 进入取消收尾。
    work = asyncio.create_task(execute())
    # 调用 create_task 获取 renewal，供后续业务分支继续处理。
    renewal = asyncio.create_task(heartbeat())
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 任一 task 先结束即唤醒：工作完成走结果路径，心跳完成则通常是异常路径。
        done, _ = await asyncio.wait((work, renewal), return_when=asyncio.FIRST_COMPLETED)
        # 根据 work in done 选择对应业务分支。
        if work in done:
            # runner 先完成时读取其结果或异常；finally 仍会停止多余的 heartbeat。
            return await work
        # 根据 renewal in done 选择对应业务分支。
        if renewal in done:
            # 读取 heartbeat 的结果以传播 LeaseLostError、超时或续租本身的异常。
            await renewal
        # heartbeat 正常返回在当前实现中不会发生；若未来改变，仍需等待 runner 结果。
        return await work
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 无论外部取消、runner 异常还是续租失败，都取消尚未完成的 task。
        for task in (work, renewal):
            # 已完成 task 不需要取消；未完成 task 的取消让 runner 执行自己的 finally。
            if not task.done():
                # 调用 cancel 完成当前阶段的外部交互或状态处理。
                task.cancel()
        # 等待两者真正结束，避免后台 runner 在调用方收到异常后继续访问资源。
        await asyncio.gather(work, renewal, return_exceptions=True)
