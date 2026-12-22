"""Keep cancelled MySQL operations and process shutdown within their resource owners."""

# Cancellation is a BaseException; only this control-flow signal needs synchronous invalidation.
import asyncio

# 装配 Callable 依赖，使 database_cleanup 使用标准接口完成其职责
from collections.abc import Callable

# 装配 Any, cast 依赖，使 database_cleanup 使用标准接口完成其职责
from typing import Any, cast

# Public proxy invalidation returns its own pool record without adjusting pool counters manually.
from sqlalchemy.ext.asyncio import AsyncEngine

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.pool import PoolProxiedConnection


def _force_close(connection: Any) -> None:
    """Close an aiomysql driver without an interruptible graceful-termination task."""
    # Both the dialect adapter and a pooled/initialization proxy expose the underlying driver.
    # MySQL can still finish an already running statement before releasing its server-side locks.
    connection.driver_connection.close()


def _cancel_safe_boundary(operation: Callable[[Any], None]) -> Callable[[Any], None]:
    """Preserve an existing transaction operation while completing cancellation cleanup."""

    def guarded(connection: Any) -> None:
        """Propagate cancellation after the owning proxy has returned its record."""
        # Successful commit/rollback/reset keeps exactly its existing SQL and task behavior.
        try:
            # 调用 operation 完成 guarded 此阶段的边界操作
            operation(connection)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except asyncio.CancelledError:
            # An initialization proxy's invalidate only marks it invalid; close its driver explicitly too.
            _force_close(connection)
            # 依据 connection.is_valid、isinstance、PoolProxiedConnection 区分处理路径，保证 guarded 只执行适用分支
            if isinstance(connection, PoolProxiedConnection) and connection.is_valid:
                # In reset this can run after SQLAlchemy removed its strong record reference;
                # the current proxy still owns it and standard invalidate/checkin must finish now.
                connection.invalidate()
            # COMMIT may already have succeeded on the server; never turn cancellation into success.
            raise

    # Keep the original bound operation private to this engine instance.
    return guarded


def install_database_cancellation_cleanup(engine: AsyncEngine) -> None:
    """Install aiomysql cancellation boundaries before this engine opens connections."""
    # Other drivers retain their own cleanup semantics, including SQLite test engines.
    dialect = engine.sync_engine.dialect
    # 根据 dialect.name、dialect.driver 识别可提前完成的路径，避免继续执行后续步骤
    if (dialect.name, dialect.driver) != ("mysql", "aiomysql"):
        # 在 install_database_cancellation_cleanup 此路径结束处理，避免落入后续不适用的操作
        return
    # Engine-local hooks cover explicit sessions, transaction contexts and pool reset alike.
    # Synchronous termination cannot be interrupted between physical close and record checkin.
    cast(Any, dialect).do_terminate = _force_close
    # 经 _cancel_safe_boundary 取得 cast(Any, dialect).do_commit，供 install_database_cancellation_cleanup 后续步骤使用
    cast(Any, dialect).do_commit = _cancel_safe_boundary(dialect.do_commit)
    # 经 _cancel_safe_boundary 取得 cast(Any, dialect).do_rollback，供 install_database_cancellation_cleanup 后续步骤使用
    cast(Any, dialect).do_rollback = _cancel_safe_boundary(dialect.do_rollback)


async def dispose_database_engines(
    main: AsyncEngine, audit: AsyncEngine | None = None, licensing: AsyncEngine | None = None
) -> None:
    """Release distinct auxiliary pools and always attempt the main pool last."""
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 依据 licensing、main、audit 区分处理路径，保证 dispose_database_engines 只执行适用分支
        if licensing is not None and licensing is not main and licensing is not audit:
            # 完成 licensing.dispose 的资源收尾，避免 dispose_database_engines 结束后继续占用该资源
            await licensing.dispose()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 依据 audit、main 区分处理路径，保证 dispose_database_engines 只执行适用分支
            if audit is not None and audit is not main:
                # 完成 audit.dispose 的资源收尾，避免 dispose_database_engines 结束后继续占用该资源
                await audit.dispose()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Keep the existing final failure and exception context rather than swallowing errors.
            await main.dispose()
