"""Owned MySQL regressions for cancellation, cleanup ownership and uncertain commits."""

# Real rollback/reset/termination semantics require an independently owned server, never configured databases.
import asyncio

# 装配 Coroutine, Iterator 依赖，使 test_database_cancellation_mysql 使用标准接口完成其职责
from collections.abc import Coroutine, Iterator

# 装配 gc 依赖，使 test_database_cancellation_mysql 使用标准接口完成其职责
import gc

# 装配 os 依赖，使 test_database_cancellation_mysql 使用标准接口完成其职责
import os

# 装配 Any, cast 依赖，使 test_database_cancellation_mysql 使用标准接口完成其职责
from typing import Any, cast

# 装配 uuid4 依赖，使 test_database_cancellation_mysql 使用标准接口完成其职责
from uuid import uuid4

# 装配 pymysql 依赖，使 test_database_cancellation_mysql 使用标准接口完成其职责
import pymysql

# 装配 pytest 依赖，使 test_database_cancellation_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import URL, event, text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.pool import QueuePool

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import EnterpriseAwareAsyncSession

# 复用真实实现 app.core.database_cleanup，避免在本模块复制其规则
from app.core.database_cleanup import install_database_cancellation_cleanup

# 复用真实实现 test.support.mysql_cancellation，避免在本模块复制其规则
from test.support.mysql_cancellation import cancel_session_operation, driver_barriers

# 复用真实实现 test.support.recovery_mysql，避免在本模块复制其规则
from test.support.recovery_mysql import owned_mysql

# 复用真实实现 tools.recovery_plan，避免在本模块复制其规则
from tools.recovery_plan import Endpoint


# Explicit opt-in avoids starting a database while collecting ordinary integration suites.
pytestmark = [
    pytest.mark.integration,
    pytest.mark.asyncio,
    pytest.mark.skipif(os.environ.get("RUN_MYSQL_CLEANUP_TESTS") != "1", reason="requires owned MySQL opt-in"),
]


@pytest.fixture(scope="module")
def cleanup_endpoint() -> Iterator[Endpoint]:
    """Initialize a private schema and close its verified server after the module."""
    # owned_mysql validates datadir identity before yielding; all writes remain in that server.
    with owned_mysql("MYSQL_CLEANUP_TEST_PASSWORD") as endpoint:
        # 为 cleanup_endpoint 准备 observer 场景数据
        observer = pymysql.connect(host=endpoint.host, port=endpoint.port, user=endpoint.user, autocommit=True)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 把资源使用限定在 observer.cursor() 内，退出时交还上下文管理器收尾
            with observer.cursor() as cursor:
                # 调用 cursor.execute 完成 cleanup_endpoint 此阶段的边界操作
                cursor.execute("CREATE DATABASE cleanup_owned")
                # 调用 cursor.execute 完成 cleanup_endpoint 此阶段的边界操作
                cursor.execute("CREATE TABLE cleanup_owned.records (token VARCHAR(64) PRIMARY KEY) ENGINE=InnoDB")
            # 向调用方逐项交付 endpoint
            yield endpoint
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 observer.close 的资源收尾，避免 cleanup_endpoint 结束后继续占用该资源
            observer.close()


def private_engine(endpoint: Endpoint, *, protected: bool = True) -> AsyncEngine:
    """Create a one-slot pool using production cleanup installation."""
    # Pool exhaustion becomes a short, observable failure instead of an unbounded test hang.
    engine = create_async_engine(
        URL.create(
            "mysql+aiomysql", username=endpoint.user, host=endpoint.host, port=endpoint.port, database="cleanup_owned"
        ),
        pool_size=1,
        max_overflow=0,
        pool_timeout=0.2,
    )
    # 依据 protected 区分处理路径，保证 private_engine 只执行适用分支
    if protected:
        # 调用 install_database_cancellation_cleanup 完成 private_engine 此阶段的边界操作
        install_database_cancellation_cleanup(engine)
    # 将 engine 交还调用方，作为 private_engine 的处理结果
    return engine


@pytest.mark.parametrize(
    "operation",
    ["commit", "rollback", "close", "commit_reset", "rollback_reset", "rollback_reset_error", "context_commit"],
)
@pytest.mark.parametrize("repeated", [False, True])
async def test_cancelled_session_returns_pool_before_gc(
    cleanup_endpoint: Endpoint, operation: str, repeated: bool
) -> None:
    """Every real session path propagates cancellation and serves the next SQL immediately."""
    # Test the actual tenant-aware session class, including internally initiated pool reset.
    engine = private_engine(cleanup_endpoint)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 保留 result 的实际执行结果，供 cancelled_session_returns_pool_before_gc 核对行为
        result = await cancel_session_operation(
            engine, EnterpriseAwareAsyncSession, operation, protected=True, repeated=repeated
        )
        # 核对 result 满足 cancelled_session_returns_pool_before_gc 的预期契约
        assert result == {"outcome": "CancelledError", "checkedout": 0, "graceful_tasks": 0}
        # 把资源使用限定在 engine.connect() 内，退出时交还上下文管理器收尾
        async with engine.connect() as connection:
            # 核对 connection.scalar、text 满足 cancelled_session_returns_pool_before_gc 的预期契约
            assert await connection.scalar(text("SELECT 1")) == 1
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_cancelled_session_returns_pool_before_gc 结束后继续占用该资源
        await engine.dispose()


async def test_unprotected_reset_error_is_a_real_negative_control(cleanup_endpoint: Endpoint) -> None:
    """Without the production hooks the original reset failure still strands a slot."""
    # This separate engine intentionally retains the library behavior; no shared pool is altered.
    engine = private_engine(cleanup_endpoint, protected=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 保留 result 的实际执行结果，供 unprotected_reset_error_is_a_real_negative_control 核对行为
        result = await cancel_session_operation(
            engine, EnterpriseAwareAsyncSession, "rollback_reset_error", protected=False, repeated=True
        )
        # 核对 result 满足 unprotected_reset_error_is_a_real_negative_control 的预期契约
        assert result["outcome"] == "CancelledError" and result["checkedout"] == 1
        # Collection is only a labeled negative-control measurement, never application recovery.
        gc.collect()
        # 核对 cast(…).checkedout、cast、QueuePool、engine.pool 满足 unprotected_reset_error_is_a_real_negative_control 的预期契约
        assert cast(QueuePool, engine.pool).checkedout() == 1
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_unprotected_reset_error_is_a_real_negative_control 结束后继续占用该资源
        await engine.dispose()


@pytest.mark.parametrize("context_commit", [False, True])
async def test_acknowledged_commit_remains_cancelled_to_caller(
    cleanup_endpoint: Endpoint, context_commit: bool
) -> None:
    """A real committed write can coexist with cancellation; never claim it was rolled back."""
    # Unique synthetic rows let an independent borrower verify server durability after cancellation.
    engine = private_engine(cleanup_endpoint)
    # 为 acknowledged_commit_remains_cancelled_to_caller 准备 token 场景数据
    token = uuid4().hex
    # 把资源使用限定在 driver_barriers('commit') 内，退出时交还上下文管理器收尾
    with driver_barriers("commit") as state:

        async def owner() -> str:
            """Cancel either explicit or context commit after its genuine server response."""
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 将数据库操作限定在 async_sessionmaker(engine, class_=EnterpriseAware… 的生命周期内，由上下文完成退出处理
                async with async_sessionmaker(engine, class_=EnterpriseAwareAsyncSession)() as session:
                    # 依据 context_commit 区分处理路径，保证 owner 只执行适用分支
                    if context_commit:
                        # 将数据库操作限定在 session.begin() 的生命周期内，由上下文完成退出处理
                        async with session.begin():
                            # 等待 session.execute 完成 owner 此阶段的边界操作
                            await session.execute(text("INSERT INTO records(token) VALUES (:token)"), {"token": token})
                            # 为 owner 准备 state['armed'] 场景数据
                            state["armed"] = True
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else:
                        # 等待 session.execute 完成 owner 此阶段的边界操作
                        await session.execute(text("INSERT INTO records(token) VALUES (:token)"), {"token": token})
                        # 为 owner 准备 state['armed'] 场景数据
                        state["armed"] = True
                        # 提交事务，使本次数据库变更生效
                        await session.commit()
            # 捕获此处列出的异常，按该分支的规则处理失败
            except BaseException as error:
                # 将 type(…).__name__、type、error 交还调用方，作为 owner 的处理结果
                return type(error).__name__
            # 将 此分支约定的值 交还调用方，作为 owner 的处理结果
            return "success"

        # 为 acknowledged_commit_remains_cancelled_to_caller 准备 task 场景数据
        task = asyncio.create_task(owner())
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 asyncio.wait_for 完成 test_acknowledged_commit_remains_cancelled_to_caller 此阶段的边界操作
            await asyncio.wait_for(state["gate"].wait(), 5)
            # 调用 task.cancel 完成 test_acknowledged_commit_remains_cancelled_to_caller 此阶段的边界操作
            task.cancel()
            # 调用 task.cancel 完成 test_acknowledged_commit_remains_cancelled_to_caller 此阶段的边界操作
            task.cancel()
            # 核对 asyncio.wait_for、task 满足 acknowledged_commit_remains_cancelled_to_caller 的预期契约
            assert await asyncio.wait_for(task, 5) == "CancelledError"
            # 为 acknowledged_commit_remains_cancelled_to_caller 准备 state['armed'] 场景数据
            state["armed"] = False
            # 核对 cast(…).checkedout、cast、QueuePool、engine.pool 满足 acknowledged_commit_remains_cancelled_to_caller 的预期契约
            assert cast(QueuePool, engine.pool).checkedout() == 0
            # 把资源使用限定在 engine.connect() 内，退出时交还上下文管理器收尾
            async with engine.connect() as observer:
                # 核对 observer.scalar、text、token 满足 acknowledged_commit_remains_cancelled_to_caller 的预期契约
                assert (
                    await observer.scalar(text("SELECT COUNT(*) FROM records WHERE token=:token"), {"token": token})
                    == 1
                )
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # A failed assertion must not leave a driver response barrier or owned task behind.
            state["armed"] = False
            # 调用 state[索引].set 完成 test_acknowledged_commit_remains_cancelled_to_caller 此阶段的边界操作
            state["release"].set()
            # 依据 task.done 区分处理路径，保证 test_acknowledged_commit_remains_cancelled_to_caller 只执行适用分支
            if not task.done():
                # 调用 task.cancel 完成 test_acknowledged_commit_remains_cancelled_to_caller 此阶段的边界操作
                task.cancel()
            # 等待 asyncio.gather 完成 test_acknowledged_commit_remains_cancelled_to_caller 此阶段的边界操作
            await asyncio.gather(task, return_exceptions=True)
            # 完成 engine.dispose 的资源收尾，避免 test_acknowledged_commit_remains_cancelled_to_caller 结束后继续占用该资源
            await engine.dispose()


async def test_first_initialization_cancel_closes_adhoc_driver(cleanup_endpoint: Endpoint) -> None:
    """Initialization proxies do not implement physical closure in their own invalidate method."""
    # Record the actual driver during the test boundary; avoid relying on GC or server sample timing.
    engine = private_engine(cleanup_endpoint)
    # 把资源使用限定在 driver_barriers('rollback') 内，退出时交还上下文管理器收尾
    with driver_barriers("rollback") as state:
        # 为 first_initialization_cancel_closes_adhoc_driver 准备 state['armed'] 场景数据
        state["armed"] = True
        # 为 first_initialization_cancel_closes_adhoc_driver 准备 drivers 场景数据
        drivers: list[Any] = []
        # 为 first_initialization_cancel_closes_adhoc_driver 准备 original 场景数据
        original = engine.sync_engine.dialect.do_rollback

        def observe(connection: Any) -> None:
            """Hold the driver only so the assertion can prove explicit physical closure."""
            # A test-held reference makes a finalizer-based apparent pass impossible.
            drivers.append(connection.driver_connection)
            # 调用 original 完成 observe 此阶段的边界操作
            original(connection)

        # 为 first_initialization_cancel_closes_adhoc_driver 准备 cast(Any, engine.sync_engine.dialect).do_rollback 场景数据
        cast(Any, engine.sync_engine.dialect).do_rollback = observe
        # 为 first_initialization_cancel_closes_adhoc_driver 准备 task 场景数据
        task = asyncio.create_task(engine.connect().__aenter__())
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 asyncio.wait_for 完成 test_first_initialization_cancel_closes_adhoc_driver 此阶段的边界操作
            await asyncio.wait_for(state["gate"].wait(), 5)
            # 调用 task.cancel 完成 test_first_initialization_cancel_closes_adhoc_driver 此阶段的边界操作
            task.cancel()
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 first_initialization_cancel_closes_adhoc_driver 通过
            with pytest.raises(asyncio.CancelledError):
                # 等待 asyncio.wait_for 完成 test_first_initialization_cancel_closes_adhoc_driver 此阶段的边界操作
                await asyncio.wait_for(task, 5)
            # 为 first_initialization_cancel_closes_adhoc_driver 准备 state['armed'] 场景数据
            state["armed"] = False
            # 核对 drivers、drivers[索引].closed、cast(…).checkedout、cast、QueuePool 满足 first_initialization_cancel_closes_adh…
            assert drivers and drivers[0].closed and cast(QueuePool, engine.pool).checkedout() == 0
            # 把资源使用限定在 engine.connect() 内，退出时交还上下文管理器收尾
            async with engine.connect() as connection:
                # 核对 connection.scalar、text 满足 first_initialization_cancel_closes_adhoc_driver 的预期契约
                assert await connection.scalar(text("SELECT 1")) == 1
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # This failed acquisition never transfers a usable connection to a caller.
            state["armed"] = False
            # 调用 state[索引].set 完成 test_first_initialization_cancel_closes_adhoc_driver 此阶段的边界操作
            state["release"].set()
            # 依据 task.done 区分处理路径，保证 test_first_initialization_cancel_closes_adhoc_driver 只执行适用分支
            if not task.done():
                # 调用 task.cancel 完成 test_first_initialization_cancel_closes_adhoc_driver 此阶段的边界操作
                task.cancel()
            # 等待 asyncio.gather 完成 test_first_initialization_cancel_closes_adhoc_driver 此阶段的边界操作
            await asyncio.gather(task, return_exceptions=True)
            # 完成 engine.dispose 的资源收尾，避免 test_first_initialization_cancel_closes_adhoc_driver 结束后继续占用该资源
            await engine.dispose()


async def test_running_sql_cancel_does_not_commit_pending_write(cleanup_endpoint: Endpoint) -> None:
    """Cancel actual MySQL I/O, then prove pool availability and eventual transaction rollback."""
    # Server-side SLEEP may continue after client close; durability is checked after its bounded completion.
    engine = private_engine(cleanup_endpoint)
    # 为 running_sql_cancel_does_not_commit_pending_write 准备 (token, entered) 场景数据
    token, entered = uuid4().hex, asyncio.Event()

    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def executing(_connection: Any, _cursor: Any, statement: str, *_rest: Any) -> None:
        """Signal when the genuine driver is about to await its SLEEP response."""
        # No driver method is replaced for this actual socket-read cancellation case.
        if statement == "SELECT SLEEP(0.2)":
            # 调用 entered.set 完成 executing 此阶段的边界操作
            entered.set()

    async def owner() -> None:
        """Hold an uncommitted synthetic row while waiting on the real server."""
        # Session context cleanup uses the same application class as ordinary request work.
        async with async_sessionmaker(engine, class_=EnterpriseAwareAsyncSession)() as session:
            # 等待 session.execute 完成 owner 此阶段的边界操作
            await session.execute(text("INSERT INTO records(token) VALUES (:token)"), {"token": token})
            # 等待 session.execute 完成 owner 此阶段的边界操作
            await session.execute(text("SELECT SLEEP(0.2)"))

    # 为 running_sql_cancel_does_not_commit_pending_write 准备 task 场景数据
    task = asyncio.create_task(owner())
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 asyncio.wait_for 完成 test_running_sql_cancel_does_not_commit_pending_write 此阶段的边界操作
        await asyncio.wait_for(entered.wait(), 5)
        # 调用 task.cancel 完成 test_running_sql_cancel_does_not_commit_pending_write 此阶段的边界操作
        task.cancel()
        # 调用 task.cancel 完成 test_running_sql_cancel_does_not_commit_pending_write 此阶段的边界操作
        task.cancel()
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 running_sql_cancel_does_not_commit_pending_write 通过
        with pytest.raises(asyncio.CancelledError):
            # 等待 asyncio.wait_for 完成 test_running_sql_cancel_does_not_commit_pending_write 此阶段的边界操作
            await asyncio.wait_for(task, 5)
        # 核对 cast(…).checkedout、cast、QueuePool、engine.pool 满足 running_sql_cancel_does_not_commit_pending_write 的预期契约
        assert cast(QueuePool, engine.pool).checkedout() == 0
        # 把资源使用限定在 engine.connect() 内，退出时交还上下文管理器收尾
        async with engine.connect() as observer:
            # 核对 observer.scalar、text 满足 running_sql_cancel_does_not_commit_pending_write 的预期契约
            assert await observer.scalar(text("SELECT 1")) == 1
            # 核对 observer.scalar、text、token 满足 running_sql_cancel_does_not_commit_pending_write 的预期契约
            assert await observer.scalar(text("SELECT COUNT(*) FROM records WHERE token=:token"), {"token": token}) == 0
            # Reusing the unique key proves the original transaction also releases its lock;
            # a consistent SELECT alone could only prove that its write is not committed.
            await asyncio.wait_for(
                observer.execute(text("INSERT INTO records(token) VALUES (:token)"), {"token": token}), 2
            )
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Do not leak an execution task or its engine even if the socket behavior regresses.
        if not task.done():
            # 调用 task.cancel 完成 test_running_sql_cancel_does_not_commit_pending_write 此阶段的边界操作
            task.cancel()
        # 等待 asyncio.gather 完成 test_running_sql_cancel_does_not_commit_pending_write 此阶段的边界操作
        await asyncio.gather(task, return_exceptions=True)
        # 完成 engine.dispose 的资源收尾，避免 test_running_sql_cancel_does_not_commit_pending_write 结束后继续占用该资源
        await engine.dispose()


@pytest.mark.parametrize("protected", [False, True])
async def test_normal_transactions_add_no_tasks_or_sql(cleanup_endpoint: Endpoint, protected: bool) -> None:
    """Normal explicit commits and rollbacks perform the same work as the original dialect."""
    # Warm connection initialization separately so only transaction-boundary overhead is counted.
    engine = private_engine(cleanup_endpoint, protected=protected)
    # 为 normal_transactions_add_no_tasks_or_sql 准备 session 场景数据
    session = async_sessionmaker(engine, class_=EnterpriseAwareAsyncSession)()
    # 为 normal_transactions_add_no_tasks_or_sql 准备 loop 场景数据
    loop = asyncio.get_running_loop()
    # 为 normal_transactions_add_no_tasks_or_sql 准备 previous_factory 场景数据
    previous_factory = loop.get_task_factory()
    # 为 normal_transactions_add_no_tasks_or_sql 准备 (tasks, statements) 场景数据
    tasks, statements = 0, []

    def factory(
        task_loop: asyncio.AbstractEventLoop, coroutine: Coroutine[Any, Any, Any], **kwargs: Any
    ) -> asyncio.Future[Any]:
        """Count new tasks without changing an already configured test event loop factory."""
        # The protected normal path must not introduce a shield or detached cleanup task.
        nonlocal tasks
        # 推进 tasks 的累计状态，让后续判定包含本轮处理结果
        tasks += 1
        # 根据 previous_factory 识别可提前完成的路径，避免继续执行后续步骤
        if previous_factory is not None:
            # 将 previous_factory、task_loop、coroutine、kwargs 交还调用方，作为 factory 的处理结果
            return previous_factory(task_loop, coroutine, **kwargs)
        # 将 asyncio.Task、coroutine、task_loop、kwargs 交还调用方，作为 factory 的处理结果
        return asyncio.Task(coroutine, loop=task_loop, **kwargs)

    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def executing(_connection: Any, _cursor: Any, statement: str, *_rest: Any) -> None:
        """Observe only SQL shape, never parameters or runtime credentials."""
        # The two explicit SELECT statements must remain the complete normal-path SQL workload.
        statements.append(statement)

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 session.execute 完成 test_normal_transactions_add_no_tasks_or_sql 此阶段的边界操作
        await session.execute(text("SELECT 1"))
        # 回滚事务，撤销尚未提交的数据库变更
        await session.rollback()
        # 通过 statements.clear 维护 test_normal_transactions_add_no_tasks_or_sql 的阶段集合，使后续成员处理基于最新状态
        statements.clear()
        # 调用 loop.set_task_factory 完成 test_normal_transactions_add_no_tasks_or_sql 此阶段的边界操作
        loop.set_task_factory(factory)
        # 等待 session.execute 完成 test_normal_transactions_add_no_tasks_or_sql 此阶段的边界操作
        await session.execute(text("SELECT 1"))
        # 提交事务，使本次数据库变更生效
        await session.commit()
        # 等待 session.execute 完成 test_normal_transactions_add_no_tasks_or_sql 此阶段的边界操作
        await session.execute(text("SELECT 1"))
        # 回滚事务，撤销尚未提交的数据库变更
        await session.rollback()
        # 核对 tasks、statements 满足 normal_transactions_add_no_tasks_or_sql 的预期契约
        assert tasks == 0 and statements == ["SELECT 1", "SELECT 1"]
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Restore the caller's task factory before session and test fixture teardown.
        loop.set_task_factory(previous_factory)
        # 完成 session.close 的资源收尾，避免 test_normal_transactions_add_no_tasks_or_sql 结束后继续占用该资源
        await session.close()
        # 完成 engine.dispose 的资源收尾，避免 test_normal_transactions_add_no_tasks_or_sql 结束后继续占用该资源
        await engine.dispose()


async def test_pool_wait_cancel_preserves_current_holder(cleanup_endpoint: Endpoint) -> None:
    """A cancelled borrower cannot invalidate the separate session already owning the only slot."""
    # This is a real one-slot pool wait, not a fake checkout or manual queue-count mutation.
    engine = private_engine(cleanup_endpoint)
    # 为 pool_wait_cancel_preserves_current_holder 准备 task 场景数据
    task: asyncio.Task[None] | None = None

    async def waiting() -> None:
        """Wait through the normal application session acquisition entry point."""
        # No connection has transferred to this session while the holder occupies the sole slot.
        async with async_sessionmaker(engine, class_=EnterpriseAwareAsyncSession)() as session:
            # 等待 session.execute 完成 waiting 此阶段的边界操作
            await session.execute(text("SELECT 1"))

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 engine.connect() 内，退出时交还上下文管理器收尾
        async with engine.connect() as holder:
            # 为 pool_wait_cancel_preserves_current_holder 准备 task 场景数据
            task = asyncio.create_task(waiting())
            # 等待 asyncio.sleep 完成 test_pool_wait_cancel_preserves_current_holder 此阶段的边界操作
            await asyncio.sleep(0.02)
            # 核对 task.done 满足 pool_wait_cancel_preserves_current_holder 的预期契约
            assert not task.done()
            # 调用 task.cancel 完成 test_pool_wait_cancel_preserves_current_holder 此阶段的边界操作
            task.cancel()
            # 调用 task.cancel 完成 test_pool_wait_cancel_preserves_current_holder 此阶段的边界操作
            task.cancel()
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 pool_wait_cancel_preserves_current_holder 通过
            with pytest.raises(asyncio.CancelledError):
                # 等待 asyncio.wait_for 完成 test_pool_wait_cancel_preserves_current_holder 此阶段的边界操作
                await asyncio.wait_for(task, 5)
            # 核对 cast(…).checkedout、cast、QueuePool、engine.pool 满足 pool_wait_cancel_preserves_current_holder 的预期契约
            assert cast(QueuePool, engine.pool).checkedout() == 1
            # 核对 holder.scalar、text 满足 pool_wait_cancel_preserves_current_holder 的预期契约
            assert await holder.scalar(text("SELECT 1")) == 1
        # 核对 cast(…).checkedout、cast、QueuePool、engine.pool 满足 pool_wait_cancel_preserves_current_holder 的预期契约
        assert cast(QueuePool, engine.pool).checkedout() == 0
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Reap the borrower before releasing the engine on every assertion/error path.
        if task is not None:
            # 依据 task.done 区分处理路径，保证 test_pool_wait_cancel_preserves_current_holder 只执行适用分支
            if not task.done():
                # 调用 task.cancel 完成 test_pool_wait_cancel_preserves_current_holder 此阶段的边界操作
                task.cancel()
            # 等待 asyncio.gather 完成 test_pool_wait_cancel_preserves_current_holder 此阶段的边界操作
            await asyncio.gather(task, return_exceptions=True)
        # 完成 engine.dispose 的资源收尾，避免 test_pool_wait_cancel_preserves_current_holder 结束后继续占用该资源
        await engine.dispose()
