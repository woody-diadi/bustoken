"""Keep gateway leases alive independently of upstream and downstream I/O."""

# 心跳使用事件循环调度，协程清理与异常传播不依赖具体网关协议。
from __future__ import annotations

# 装配 asyncio 依赖，使 gateway_heartbeat 使用标准接口完成其职责
import asyncio

# 装配 Awaitable, Callable 依赖，使 gateway_heartbeat 使用标准接口完成其职责
from collections.abc import Awaitable, Callable

# 装配 math 依赖，使 gateway_heartbeat 使用标准接口完成其职责
import math

# 装配 TracebackType 依赖，使 gateway_heartbeat 使用标准接口完成其职责
from types import TracebackType

# 装配 Any, TypeVar 依赖，使 gateway_heartbeat 使用标准接口完成其职责
from typing import Any, TypeVar

# 装配 anyio 依赖，使 gateway_heartbeat 使用标准接口完成其职责
import anyio

# Read cleanup is still owned by the caller after a second cancellation or AnyIO disconnect.
from app.utils.task_cleanup import finish_owned


# 保留被守护操作的返回类型，供开流句柄和非流式证据共用。
_Result = TypeVar("_Result")


class PeriodicHeartbeat:
    """拥有一个周期续租任务，并将失败传给正在等待的上游操作。"""

    def __init__(self, renew: Callable[[], Awaitable[None]], *, interval: float) -> None:
        """绑定续租操作；interval 必须是有限正秒数。"""
        # 错误配置不能产生忙循环或永不续租的请求。
        if not math.isfinite(interval) or interval <= 0:
            # 终止 __init__ 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("heartbeat interval must be finite and positive")
        # 保存 self._renew 的阶段状态，供 __init__ 后续判断与输出复用
        self._renew = renew
        # 保存 self._interval 的阶段状态，供 __init__ 后续判断与输出复用
        self._interval = interval
        # 保存 self._task 的阶段状态，供 __init__ 后续判断与输出复用
        self._task: asyncio.Task[None] | None = None
        # Stop wakes idle scheduling without cancelling an in-flight database transaction.
        self._stopping = asyncio.Event()

    def start(self) -> None:
        """幂等启动心跳，开流和字节中继共享同一个任务。"""
        # 已停止的实例不重启，避免旧 attempt 在重试后恢复续租。
        if self._task is None and not self._stopping.is_set():
            # 经 asyncio.create_task 取得 self._task，供 start 后续步骤使用
            self._task = asyncio.create_task(self._run(), name="gateway-heartbeat")

    async def _run(self) -> None:
        """按单调时间推进续租，不让 chunk 到达重置计时。"""
        # 单个循环串行续租，避免相邻心跳并发更新同一组版本围栏。
        loop = asyncio.get_running_loop()
        # 保存 deadline 的阶段状态，供 _run 后续判断与输出复用
        deadline = loop.time() + self._interval
        # 逐轮处理 self._stopping.is_set，使 _run 按声明的范围推进
        while not self._stopping.is_set():
            # An idle stop exits immediately; an active renewal receives only its own single timeout cancellation.
            try:
                # 把资源使用限定在 asyncio.timeout(max(0.0, deadline - loop.time())) 内，退出时交还上下文管理器收尾
                async with asyncio.timeout(max(0.0, deadline - loop.time())):
                    # 等待 self._stopping.wait 完成 _run 此阶段的边界操作
                    await self._stopping.wait()
                # 在 _run 此路径结束处理，避免落入后续不适用的操作
                return
            # 捕获此处列出的异常，按该分支的规则处理失败
            except TimeoutError:
                # 此分支无需额外操作，保留合法的空语句体
                pass
            # 根据 self._stopping.is_set 识别可提前完成的路径，避免继续执行后续步骤
            if self._stopping.is_set():
                # 在 _run 此路径结束处理，避免落入后续不适用的操作
                return
            # 把资源使用限定在 asyncio.timeout(self._interval) 内，退出时交还上下文管理器收尾
            async with asyncio.timeout(self._interval):
                # 等待 self._renew 完成 _run 此阶段的边界操作
                await self._renew()
            # 经 max 取得 deadline，供 _run 后续步骤使用
            deadline = max(deadline + self._interval, loop.time())

    def check(self) -> None:
        """传播已结束心跳的异常，禁止失去租约后继续发送数据。"""
        # 正常运行中的心跳没有结果；意外取消也应传播给请求收尾路径。
        if self._task is not None and self._task.done():
            # 调用 self._task.result 完成 check 此阶段的边界操作
            self._task.result()

    async def wait(self, operation: Awaitable[_Result]) -> _Result:
        """等待 I/O 或心跳失败，退出时确保 I/O 子任务已回收。"""
        # 每次最多等待一个上游操作，心跳贯穿多个操作和下游背压。
        self.start()
        # 核对 self._task 满足 wait 的预期契约
        assert self._task is not None
        # 经 asyncio.ensure_future 取得 pending，供 wait 后续步骤使用
        pending = asyncio.ensure_future(operation)
        # This fixed two-source race needs neither asyncio.wait's task set nor its counting coroutine.
        ready: asyncio.Future[None] = asyncio.get_running_loop().create_future()

        def wake(_completed: asyncio.Future[Any]) -> None:
            """Wake the owner once; retrieving results and owning cleanup stay in wait()."""
            # 依据 ready.done 区分处理路径，保证 wake 只执行适用分支
            if not ready.done():
                # 调用 ready.set_result 完成 wake 此阶段的边界操作
                ready.set_result(None)

        # 调用 pending.add_done_callback 完成 wait 此阶段的边界操作
        pending.add_done_callback(wake)
        # 调用 self._task.add_done_callback 完成 wait 此阶段的边界操作
        self._task.add_done_callback(wake)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # Even already-ready operations yield through callbacks, preserving relay fairness/backpressure.
            await ready
            # 同时完成时先交还结果，让开流调用方取得句柄再检查心跳和关闭资源。
            if pending.done():
                # 将 pending.result 交还调用方，作为 wait 的处理结果
                return pending.result()
            # 调用 self.check 完成 wait 此阶段的边界操作
            self.check()
            # 终止 wait 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("heartbeat stopped unexpectedly")
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Remove callbacks on every exit so a long-lived heartbeat never retains past chunk Futures.
            pending.remove_done_callback(wake)
            # 调用 self._task.remove_done_callback 完成 wait 此阶段的边界操作
            self._task.remove_done_callback(wake)
            # 续租失败或客户端取消时先取消并等待网络操作退出，不能遗留孤儿派发。
            if not pending.done():
                # 调用 pending.cancel 完成 wait 此阶段的边界操作
                pending.cancel()
                # 等待 finish_owned 完成 wait 此阶段的边界操作
                await finish_owned(asyncio.gather(pending, return_exceptions=True))
            # 已结束且未取消的操作只同步取出异常状态，避免逐块构造聚合 Future。
            elif not pending.cancelled():
                # 记录 wait 此路径的可观察结果，供问题定位与运行追踪使用
                pending.exception()

    async def stop(self) -> None:
        """停止并等待后台任务退出，不覆盖请求原始异常。"""
        # No further renewal may start. Existing renewal's interval deadline bounds work, then awaits its cleanup.
        self._stopping.set()
        # 保存 task 的阶段状态，供 stop 后续判断与输出复用
        task = self._task
        # 根据 task 识别可提前完成的路径，避免继续执行后续步骤
        if task is None:
            # 在 stop 此路径结束处理，避免落入后续不适用的操作
            return
        # 保存 cancelled 的阶段状态，供 stop 后续判断与输出复用
        cancelled: asyncio.CancelledError | None = None
        # ASGI disconnect scopes otherwise re-cancel every join checkpoint and can starve renewal cleanup.
        with anyio.CancelScope(shield=True):
            # 逐轮处理 task.done，使 stop 按声明的范围推进
            while not task.done():
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # Shield only while joining: the owner always waits, including repeated client cancellation.
                    await asyncio.shield(task)
                # 捕获此处列出的异常，按该分支的规则处理失败
                except asyncio.CancelledError as error:
                    # 依据 task.cancelled 区分处理路径，保证 stop 只执行适用分支
                    if task.cancelled():
                        # 结束当前循环，继续执行循环后的步骤
                        break
                    # 保存 cancelled 的阶段状态，供 stop 后续判断与输出复用
                    cancelled = cancelled or error
                # 捕获此处列出的异常，按该分支的规则处理失败
                except Exception:
                    # check() propagates renewal failures; failure exits retain their original error.
                    break
        # 依据 task.cancelled 区分处理路径，保证 stop 只执行适用分支
        if not task.cancelled():
            # 记录 stop 此路径的可观察结果，供问题定位与运行追踪使用
            task.exception()
        # 用 cancelled 守住此处前置约束，不满足合法路径时立即拒绝继续
        if cancelled is not None:
            # 终止 stop 此条失败路径，将异常交给调用方决定后续处理
            raise cancelled

    async def __aenter__(self) -> PeriodicHeartbeat:
        """进入非流式网络责任区间时启动心跳。"""
        # 心跳先启动，再交给调用方等待上游结果。
        self.start()
        # 将 self 交还调用方，作为 __aenter__ 的处理结果
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        _exc: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        """在成功结算或错误分流之前收回心跳任务。"""
        # 成功 I/O 与心跳失败同时发生时仍按失败处理；其他异常保留原始语义。
        try:
            # 完成 self.stop 的资源收尾，避免 __aexit__ 结束后继续占用该资源
            await self.stop()
        # 捕获此处列出的异常，按该分支的规则处理失败
        except asyncio.CancelledError:
            # A repeated cancellation during joining must not replace an exception already leaving the body.
            if exc_type is None:
                # 终止 __aexit__ 此条失败路径，将异常交给调用方决定后续处理
                raise
        # Renewal may fail while stop waits, so successful exits must validate after joining it.
        if exc_type is None:
            # 调用 self.check 完成 __aexit__ 此阶段的边界操作
            self.check()
