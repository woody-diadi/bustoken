"""Optional pool/SQL timing, without SQL text, parameters or transaction changes."""

# SQLAlchemy callbacks execute on the owning loop through its existing greenlet bridge.
from __future__ import annotations

# 装配 time 依赖，使 database_performance 使用标准接口完成其职责
import time

# 装配 Any 依赖，使 database_performance 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.pool import AsyncAdaptedQueuePool

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.util.queue import AsyncAdaptedQueue

# 复用共享边界 app.core，避免在本模块复制其规则
from app.core import performance


def observed_pool_class(role: str) -> type[AsyncAdaptedQueuePool]:
    """Time actual queue.get separately from total checkout, which includes connection creation."""

    class ObservedQueue(AsyncAdaptedQueue[Any]):
        """Retain SQLAlchemy's exact queue/timeout/cancellation behavior."""

        def get(self, block: bool = True, timeout: float | None = None) -> Any:
            """Measure blocking queue access; never relabel connection creation as queue wait."""
            # Nonblocking probes are pool bookkeeping, not waiting for an occupied connection.
            if not block:
                # 将 super(…).get、block、timeout、super 交还调用方，作为 get 的处理结果
                return super().get(block, timeout)
            # 把资源使用限定在 performance.phase('db.queue_wait', pool=role) 内，退出时交还上下文管理器收尾
            with performance.phase("db.queue_wait", pool=role):
                # 将 super(…).get、block、timeout、super 交还调用方，作为 get 的处理结果
                return super().get(block, timeout)

    class ObservedPool(AsyncAdaptedQueuePool):
        """Use the installed SQLAlchemy queue extension point, covered by pool regressions."""

        # Only the queue implementation changes; capacity, overflow and reuse remain inherited.
        _queue_class = ObservedQueue

        def connect(self) -> Any:
            """Measure complete acquisition including new connection and validation costs."""
            # 把资源使用限定在 performance.phase('db.acquire', pool=role) 内，退出时交还上下文管理器收尾
            with performance.phase("db.acquire", pool=role):
                # 将 super(…).connect、super 交还调用方，作为 connect 的处理结果
                return super().connect()

    # 将 ObservedPool 交还调用方，作为 observed_pool_class 的处理结果
    return ObservedPool


def install_database_observation(engine: AsyncEngine, role: str) -> None:
    """Register engine-local timers only when explicitly enabled before engine construction."""
    # Keeping listeners absent by default avoids callback overhead on every production statement.
    if not performance.enabled():
        # 在 install_database_observation 此路径结束处理，避免落入后续不适用的操作
        return

    @event.listens_for(engine.sync_engine, "checkout")
    def checkout(connection: Any, record: Any, proxy: Any) -> None:
        """Start connection ownership after successful acquisition."""
        # 为 record.info['performance_checkout'] 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
        record.info["performance_checkout"] = time.perf_counter()

    @event.listens_for(engine.sync_engine, "checkin")
    def checkin(connection: Any, record: Any) -> None:
        """End ownership even when invalidation returns an empty DBAPI connection."""
        # 经 record.info.pop 取得 started，供 checkin 后续步骤使用
        started = record.info.pop("performance_checkout", None)
        # 依据 started 区分处理路径，保证 checkin 只执行适用分支
        if started is not None:
            # 调用 performance.observe 完成 checkin 此阶段的边界操作
            performance.observe("db.hold", time.perf_counter() - started, pool=role)

    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def before_sql(conn: Any, cursor: Any, statement: Any, parameters: Any, context: Any, many: bool) -> None:
        """Keep the timer on this execution context, never on global SQL text."""
        # 为 context.performance_started 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
        context.performance_started = time.perf_counter()

    @event.listens_for(engine.sync_engine, "after_cursor_execute")
    def after_sql(conn: Any, cursor: Any, statement: Any, parameters: Any, context: Any, many: bool) -> None:
        """Successful SQL duration includes server-side waiting but is not a lock-wait measurement."""
        # 经 getattr 取得 started，供 after_sql 后续步骤使用
        started = getattr(context, "performance_started", None)
        # 依据 started 区分处理路径，保证 after_sql 只执行适用分支
        if started is not None:
            # 调用 performance.observe 完成 after_sql 此阶段的边界操作
            performance.observe("db.sql", time.perf_counter() - started, pool=role)

    @event.listens_for(engine.sync_engine, "handle_error")
    def sql_error(context: Any) -> None:
        """Include failed SQL without swallowing or serializing its exception."""
        # 经 getattr 取得 started，供 sql_error 后续步骤使用
        started = getattr(context.execution_context, "performance_started", None)
        # 依据 started 区分处理路径，保证 sql_error 只执行适用分支
        if started is not None:
            # 调用 performance.observe 完成 sql_error 此阶段的边界操作
            performance.observe("db.sql", time.perf_counter() - started, pool=role, outcome="error")

    @event.listens_for(engine.sync_engine, "begin")
    def begin(conn: Any) -> None:
        """Record transaction start independently of connection ownership."""
        # 为 conn.info['performance_transaction'] 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
        conn.info["performance_transaction"] = time.perf_counter()

    @event.listens_for(engine.sync_engine, "commit")
    @event.listens_for(engine.sync_engine, "rollback")
    def finalize(conn: Any) -> None:
        """Report time until finalize begins; this public event precedes the actual DBAPI call."""
        # Naming explicitly excludes commit I/O and cannot be mistaken for measured row-lock lifetime.
        started = conn.info.pop("performance_transaction", None)
        # 依据 started 区分处理路径，保证 finalize 只执行适用分支
        if started is not None:
            # 调用 performance.observe 完成 finalize 此阶段的边界操作
            performance.observe("db.transaction_before_finalize", time.perf_counter() - started, pool=role)
