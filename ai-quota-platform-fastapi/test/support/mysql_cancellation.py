"""Deterministic real-driver cancellation barriers shared by owned MySQL regressions."""

# Fault injection stays in test-owned drivers and never adjusts pool accounting or production state.
import asyncio

# 装配 Iterator 依赖，使 mysql_cancellation 使用标准接口完成其职责
from collections.abc import Iterator

# 装配 contextmanager 依赖，使 mysql_cancellation 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 Any, cast 依赖，使 mysql_cancellation 使用标准接口完成其职责
from typing import Any, cast

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects.mysql.aiomysql import AsyncAdapt_aiomysql_connection

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.pool import QueuePool

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.util import await_only


@contextmanager
def driver_barriers(operation: str) -> Iterator[dict[str, Any]]:
    """Pause a real transaction response and, for controls, graceful termination."""
    # Adapter hooks are restored even when a failed assertion interrupts a case.
    adapter = AsyncAdapt_aiomysql_connection
    # 为 driver_barriers 准备 method 场景数据
    method = "commit" if operation in {"commit", "context_commit"} else "rollback"
    # 为 driver_barriers 准备 original 场景数据
    original = getattr(adapter, method)
    # 为 driver_barriers 准备 original_graceful 场景数据
    original_graceful = adapter._terminate_graceful_close
    # 为 driver_barriers 准备 state 场景数据
    state: dict[str, Any] = {
        "armed": False,
        "calls": 0,
        "gate": asyncio.Event(),
        "terminate_gate": asyncio.Event(),
        "release": asyncio.Event(),
        "graceful_tasks": set(),
    }

    def delayed(connection: Any) -> None:
        """Perform actual MySQL work before pausing its SQLAlchemy return boundary."""
        # The second rollback is the pool reset following an already completed transaction rollback.
        original(connection)
        # 依据 state 区分处理路径，保证 delayed 只执行适用分支
        if state["armed"]:
            # 推进 state['calls'] 的累计状态，让后续判定包含本轮处理结果
            state["calls"] += 1
            # 依据 state、operation.startswith 区分处理路径，保证 delayed 只执行适用分支
            if state["calls"] == (2 if operation.startswith("rollback_reset") else 1):
                # 调用 state[索引].set 完成 delayed 此阶段的边界操作
                state["gate"].set()
                # 调用 await_only 完成 delayed 此阶段的边界操作
                await_only(state["release"].wait())

    async def graceful(connection: Any) -> None:
        """Expose the original library's second cancellation boundary for negative controls."""
        # Track shield-created tasks so the test itself does not strand cleanup work.
        state["graceful_tasks"].add(asyncio.current_task())
        # 调用 state[索引].set 完成 graceful 此阶段的边界操作
        state["terminate_gate"].set()
        # 等待 state[索引].wait 完成 graceful 此阶段的边界操作
        await state["release"].wait()
        # 等待 original_graceful 完成 graceful 此阶段的边界操作
        await original_graceful(connection)

    # 调用 setattr 完成 driver_barriers 此阶段的边界操作
    setattr(adapter, method, delayed)
    # 为 driver_barriers 准备 cast(Any, adapter)._terminate_graceful_close 场景数据
    cast(Any, adapter)._terminate_graceful_close = graceful
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 state
        yield state
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Restoring class hooks isolates successive private-engine cases in the same test process.
        setattr(adapter, method, original)
        # 为 driver_barriers 准备 cast(Any, adapter)._terminate_graceful_close 场景数据
        cast(Any, adapter)._terminate_graceful_close = original_graceful


async def cancel_session_operation(
    engine: AsyncEngine, session_class: type[AsyncSession], operation: str, *, protected: bool, repeated: bool
) -> dict[str, Any]:
    """Cancel explicit session APIs or transaction context exit with genuine driver work."""
    # No exception objects or frames survive the owner, avoiding diagnostic traceback retention.
    with driver_barriers(operation) as state:

        async def perform(session: AsyncSession) -> None:
            """Arm only the requested boundary, preserving ordinary final cleanup afterward."""
            # Existing request cleanup explicitly closes before AsyncSession.__aexit__ closes again.
            state["armed"] = True
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 等待 getattr(…) 完成 perform 此阶段的边界操作
                await getattr(session, operation.replace("_error", "").replace("_reset", ""))()
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 为 perform 准备 state['armed'] 场景数据
                state["armed"] = False
                # 完成 session.close 的资源收尾，避免 perform 结束后继续占用该资源
                await session.close()

        async def owner() -> str:
            """Execute the real session path and return only its outcome class."""
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 将数据库操作限定在 async_sessionmaker(engine, class_=session_class)() 的生命周期内，由上下文完成退出处理
                async with async_sessionmaker(engine, class_=session_class)() as session:
                    # 依据 operation 区分处理路径，保证 owner 只执行适用分支
                    if operation == "context_commit":
                        # Context commit calls SessionTransaction directly, bypassing AsyncSession.commit overrides.
                        async with session.begin():
                            # 等待 session.execute 完成 owner 此阶段的边界操作
                            await session.execute(text("SELECT 1"))
                            # 为 owner 准备 state['armed'] 场景数据
                            state["armed"] = True
                    # 依据 operation.endswith 区分处理路径，保证 owner 只执行适用分支
                    elif operation.endswith("_error"):
                        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                        try:
                            # The real SQL failure supplies the traceback cycle behind orphaned pool slots.
                            await session.execute(text("SELECT cleanup_missing_column"))
                        # 捕获此处列出的异常，按该分支的规则处理失败
                        except Exception:
                            # 等待 perform 完成 owner 此阶段的边界操作
                            await perform(session)
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else:
                        # 等待 session.execute 完成 owner 此阶段的边界操作
                        await session.execute(text("SELECT 1"))
                        # 等待 perform 完成 owner 此阶段的边界操作
                        await perform(session)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except BaseException as error:
                # 将 type(…).__name__、type、error 交还调用方，作为 owner 的处理结果
                return type(error).__name__
            # 将 此分支约定的值 交还调用方，作为 owner 的处理结果
            return "success"

        # 为 cancel_session_operation 准备 task 场景数据
        task = asyncio.create_task(owner())
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # Protected termination is synchronous; the original library exposes a second await.
            await asyncio.wait_for(state["gate"].wait(), 5)
            # 调用 task.cancel 完成 cancel_session_operation 此阶段的边界操作
            task.cancel()
            # 依据 protected 区分处理路径，保证 cancel_session_operation 只执行适用分支
            if not protected:
                # 等待 asyncio.wait_for 完成 cancel_session_operation 此阶段的边界操作
                await asyncio.wait_for(state["terminate_gate"].wait(), 5)
            # 依据 repeated 区分处理路径，保证 cancel_session_operation 只执行适用分支
            if repeated:
                # 调用 task.cancel 完成 cancel_session_operation 此阶段的边界操作
                task.cancel()
            # 等待 asyncio.sleep 完成 cancel_session_operation 此阶段的边界操作
            await asyncio.sleep(0)
            # 调用 state[索引].set 完成 cancel_session_operation 此阶段的边界操作
            state["release"].set()
            # 为 cancel_session_operation 准备 outcome 场景数据
            outcome = await asyncio.wait_for(task, 5)
            # 等待 asyncio.gather 完成 cancel_session_operation 此阶段的边界操作
            await asyncio.gather(*state["graceful_tasks"], return_exceptions=True)
            # 将 outcome、cast(…).checkedout、len、state、cast 交还调用方，作为 cancel_session_operation 的处理结果
            return {
                "outcome": outcome,
                "checkedout": cast(QueuePool, engine.pool).checkedout(),
                "graceful_tasks": len(state["graceful_tasks"]),
            }
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Complete every test-created task before releasing the adapter hooks.
            state["armed"] = False
            # 调用 state[索引].set 完成 cancel_session_operation 此阶段的边界操作
            state["release"].set()
            # 依据 task.done 区分处理路径，保证 cancel_session_operation 只执行适用分支
            if not task.done():
                # 调用 task.cancel 完成 cancel_session_operation 此阶段的边界操作
                task.cancel()
            # 等待 asyncio.gather 完成 cancel_session_operation 此阶段的边界操作
            await asyncio.gather(task, *state["graceful_tasks"], return_exceptions=True)
