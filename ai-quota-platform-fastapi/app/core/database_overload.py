"""Classify database connection pressure without retrying already dispatched model work."""

# Request-local state must be shared with heartbeat child tasks, then reset at the route boundary.
from collections.abc import Iterator

# 装配 contextmanager 依赖，使 database_overload 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 ContextVar 依赖，使 database_overload 使用标准接口完成其职责
from contextvars import ContextVar

# 装配 dataclass 依赖，使 database_overload 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 logging 依赖，使 database_overload 使用标准接口完成其职责
import logging

# 装配 os 依赖，使 database_overload 使用标准接口完成其职责
import os

# The MySQL driver identity and numeric code distinguish capacity rejection from other failures.
from pymysql.err import OperationalError as MySQLOperationalError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import OperationalError as SQLAlchemyOperationalError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import TimeoutError as SQLAlchemyTimeoutError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.pool import QueuePool

# 复用共享边界 app.core.log_context，避免在本模块复制其规则
from app.core.log_context import get_trace_id


# Keep diagnostics independent of sessions so reporting saturation never borrows a connection.
logger = logging.getLogger(__name__)


@dataclass
class GatewayDispatchState:
    """Remember whether any upstream attempt may have started during this HTTP request."""

    # This flag is sticky across retries and mutable so child-task updates reach the HTTP handler.
    upstream_started: bool = False


# An absent context cannot prove that a model request is safe to retry.
_dispatch_state: ContextVar[GatewayDispatchState | None] = ContextVar("gateway_dispatch_state", default=None)


@contextmanager
def gateway_dispatch_scope() -> Iterator[GatewayDispatchState]:
    """Isolate one request while allowing spawned upstream tasks to share its dispatch state."""
    # Retain the object on Request.state at the caller; exception handlers run after this scope exits.
    state = GatewayDispatchState()
    # 经 _dispatch_state.set 取得 token，供 gateway_dispatch_scope 后续步骤使用
    token = _dispatch_state.set(state)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 state
        yield state
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Restore an enclosing scope without leaking the previous request into later work.
        _dispatch_state.reset(token)


def mark_upstream_started() -> None:
    """Mark the network boundary conservatively before awaiting an upstream port."""
    # Direct state-machine callers may have no HTTP context; their existing behavior stays intact.
    state = _dispatch_state.get()
    # 依据 state 区分处理路径，保证 mark_upstream_started 只执行适用分支
    if state is not None:
        # 保存 state.upstream_started 的阶段状态，供 mark_upstream_started 后续判断与输出复用
        state.upstream_started = True


def _mysql_connection_limit_errno(exc: BaseException) -> int | None:
    """Recognize only SQLAlchemy-wrapped MySQL instance or account connection limits."""
    # aiomysql uses PyMySQL's error classes; other drivers and exception causes are not inferred.
    if not isinstance(exc, SQLAlchemyOperationalError) or not isinstance(exc.orig, MySQLOperationalError):
        # 将 此分支约定的值 交还调用方，作为 _mysql_connection_limit_errno 的处理结果
        return None
    # 1040 limits the server; 1203 limits the account. Text, authentication and query errors stay distinct.
    number = exc.orig.args[0] if exc.orig.args else None
    # 将 number、isinstance、int 交还调用方，作为 _mysql_connection_limit_errno 的处理结果
    return number if isinstance(number, int) and number in {1040, 1203} else None


def database_overload_code(exc: BaseException) -> str | None:
    """Return a stable overload code without treating all database failures as retryable."""
    # Preserve the existing QueuePool classification and client-facing code.
    if isinstance(exc, SQLAlchemyTimeoutError) and exc.code == "3o7r":
        # 将 此分支约定的值 交还调用方，作为 database_overload_code 的处理结果
        return "DATABASE_POOL_BUSY"
    # Only a recognized driver connection refusal extends the existing overload response path.
    if _mysql_connection_limit_errno(exc) is not None:
        # 将 此分支约定的值 交还调用方，作为 database_overload_code 的处理结果
        return "DATABASE_CONNECTION_BUSY"
    # 将 此分支约定的值 交还调用方，作为 database_overload_code 的处理结果
    return None


def log_database_overload(exc: BaseException, *, phase: str) -> None:
    """Distinguish pool waits from server refusal without querying an overloaded database."""
    # Callers normally classify first; unknown errors must never acquire an overload label here.
    code = database_overload_code(exc)
    # 根据 code 识别可提前完成的路径，避免继续执行后续步骤
    if code is None:
        # 在 log_database_overload 此路径结束处理，避免落入后续不适用的操作
        return

    # Import lazily because engine construction itself depends on the overload classifier.
    from app.core.database import engine

    # 复用共享边界 app.core.service_role，避免在本模块复制其规则
    from app.core.service_role import process_role

    # Read public in-memory counters only; never dispose or reset a saturated shared pool.
    pool = engine.pool
    # 保存 status 的阶段状态，供 log_database_overload 后续判断与输出复用
    status = pool.status() if isinstance(pool, QueuePool) else type(pool).__name__
    # 保存 timeout 的阶段状态，供 log_database_overload 后续判断与输出复用
    timeout = pool.timeout() if isinstance(pool, QueuePool) else None
    # Retain the existing pool event name while exposing only a numeric MySQL cause for refusals.
    event = "database_pool_timeout" if code == "DATABASE_POOL_BUSY" else "database_connection_limit"
    # 记录 log_database_overload 此路径的可观察结果，供问题定位与运行追踪使用
    logger.warning(
        "%s pid=%s role=%s trace_id=%s phase=%s wait_seconds=%s pool=%s mysql_errno=%s",
        event,
        os.getpid(),
        process_role(),
        get_trace_id(),
        phase,
        timeout,
        status,
        _mysql_connection_limit_errno(exc),
    )
