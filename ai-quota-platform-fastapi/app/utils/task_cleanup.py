"""Join request-owned cleanup without forwarding repeated owner cancellation."""

# Shielding only the join keeps the operation's own timeout and failure semantics intact.
import asyncio

# 装配 Awaitable 依赖，使 task_cleanup 使用标准接口完成其职责
from collections.abc import Awaitable

# 装配 sys 依赖，使 task_cleanup 使用标准接口完成其职责
import sys

# 装配 anyio 依赖，使 task_cleanup 使用标准接口完成其职责
import anyio


# Preserve the operation result type without retaining a task after its owner exits.
async def finish_owned[Result](operation: Awaitable[Result]) -> Result:
    """Finish an owned operation, then propagate cancellation without orphaning work."""
    # Preserve an exception already unwinding the caller; a second cancel must not replace it.
    primary = sys.exception()
    # 经 asyncio.ensure_future 取得 task，供 finish_owned 后续步骤使用
    task = asyncio.ensure_future(operation)
    # 保存 cancelled 的阶段状态，供 finish_owned 后续判断与输出复用
    cancelled: asyncio.CancelledError | None = None
    # AnyIO repeats cancellation at every checkpoint; shield that scope as well as Task.cancel().
    with anyio.CancelScope(shield=True):
        # 逐轮处理 task.done，使 finish_owned 按声明的范围推进
        while not task.done():
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 等待 asyncio.shield 完成 finish_owned 此阶段的边界操作
                await asyncio.shield(task)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except asyncio.CancelledError as error:
                # 依据 task.cancelled 区分处理路径，保证 finish_owned 只执行适用分支
                if task.cancelled():
                    # 结束当前循环，继续执行循环后的步骤
                    break
                # 保存 cancelled 的阶段状态，供 finish_owned 后续判断与输出复用
                cancelled = cancelled or error
            # 捕获此处列出的异常，按该分支的规则处理失败
            except BaseException:
                # Retrieve the operation's original failure below, once the task has completed.
                break
    # 依据 cancelled、primary 区分处理路径，保证 finish_owned 只执行适用分支
    if cancelled is not None and primary is None:
        # A concurrent operation failure must be observed even when owner cancellation takes precedence.
        if not task.cancelled():
            # 记录 finish_owned 此路径的可观察结果，供问题定位与运行追踪使用
            task.exception()
        # 终止 finish_owned 此条失败路径，将异常交给调用方决定后续处理
        raise cancelled
    # 将 task.result 交还调用方，作为 finish_owned 的处理结果
    return task.result()
