"""Compact, single-record SQL execution logging."""

# 模块说明：实现 sql_logging 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 logging 依赖，使 sql_logging 使用标准接口完成其职责
import logging

# 装配 perf_counter 依赖，使 sql_logging 使用标准接口完成其职责
from time import perf_counter

# 装配 Any 依赖，使 sql_logging 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import Engine


# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger("app.sql")
# 准备 _REDACTED_VALUE，作为当前流程的中间状态或输出数据。
_REDACTED_VALUE = "***"
# 准备 _STATE_ATTRIBUTE，作为当前流程的中间状态或输出数据。
_STATE_ATTRIBUTE = "_bustoken_sql_log_state"


# 业务意图：Keep each SQL execution in one physical log record.
def _one_line(value: Any) -> str:
    """Keep each SQL execution in one physical log record."""

    # 根据 isinstance(value, bytes) 选择对应业务分支。
    if isinstance(value, bytes):
        # 调用 decode 获取 value，供后续业务分支继续处理。
        value = value.decode("utf-8", errors="replace")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return str(value).replace("\r", "\\r").replace("\n", "\\n")


# 业务意图：Preserve the DBAPI parameter shape while hiding every bound value.
def _redact_parameters(parameters: Any) -> Any:
    """Preserve the DBAPI parameter shape while hiding every bound value."""

    # 根据 isinstance(parameters, dict) 选择对应业务分支。
    if isinstance(parameters, dict):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {key: _REDACTED_VALUE for key in parameters}
    # 根据 isinstance(parameters, tuple) 选择对应业务分支。
    if isinstance(parameters, tuple):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(_REDACTED_VALUE for _ in parameters)
    # 根据 isinstance(parameters, list) 选择对应业务分支。
    if isinstance(parameters, list):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [_REDACTED_VALUE for _ in parameters]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _REDACTED_VALUE


# 业务意图：Render SQL with the same escaping routine used by aiomysql.
def _mogrify(cursor: Any, statement: str, parameters: Any) -> str:
    """Render SQL with the same escaping routine used by aiomysql."""

    # 调用 getattr 获取 driver_cursor，供后续业务分支继续处理。
    driver_cursor = getattr(cursor, "_cursor", cursor)
    # 调用 getattr 获取 mogrify，供后续业务分支继续处理。
    mogrify = getattr(driver_cursor, "mogrify", None)
    # 根据 not callable(mogrify) 选择对应业务分支。
    if not callable(mogrify):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AttributeError("DBAPI cursor does not expose mogrify")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _one_line(mogrify(statement, parameters))


# 业务意图：Render one execution, limiting executemany output to its first row.
def _render_sql(
    cursor: Any,
    statement: str,
    parameters: Any,
    *,
    executemany: bool,
    reveal_parameters: bool,
) -> str:
    """Render one execution, limiting executemany output to its first row."""

    # 准备 row_count，作为当前流程的中间状态或输出数据。
    row_count = len(parameters) if executemany and hasattr(parameters, "__len__") else 0
    # 准备 rendered_parameters，作为当前流程的中间状态或输出数据。
    rendered_parameters = parameters[0] if row_count else parameters
    # 根据 not reveal_parameters and rendered_parameters 选择对应业务分支。
    if not reveal_parameters and rendered_parameters:
        # 调用 _redact_parameters 获取 rendered_parameters，供后续业务分支继续处理。
        rendered_parameters = _redact_parameters(rendered_parameters)

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _mogrify 获取 rendered，供后续业务分支继续处理。
        rendered = _mogrify(cursor, statement, rendered_parameters)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception:
        # SQL diagnostics must never be able to interrupt a database operation.
        rendered = _one_line(statement)
        # 根据 rendered_parameters 选择对应业务分支。
        if rendered_parameters:
            # 准备 suffix，作为当前流程的中间状态或输出数据。
            suffix = repr(rendered_parameters) if reveal_parameters else "[REDACTED]"
            # 准备 rendered，作为当前流程的中间状态或输出数据。
            rendered = f"{rendered} | params={_one_line(suffix)}"

    # 根据 executemany 选择对应业务分支。
    if executemany:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return f"executemany rows={row_count} first={rendered}"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return rendered


# 业务意图：SQLAlchemy event target that emits one record after each execution.
class _SqlExecutionLogger:
    """SQLAlchemy event target that emits one record after each execution."""

    # 业务意图：初始化 SQL 参数是否可见的日志策略。
    def __init__(self, *, reveal_parameters: bool) -> None:
        """初始化 SQL 参数是否可见的日志策略。"""
        # 准备 self.reveal_parameters，作为当前流程的中间状态或输出数据。
        self.reveal_parameters = reveal_parameters

    # 业务意图：记录执行前的脱敏 SQL 文本和开始时间。
    def before_cursor_execute(
        self,
        _connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        """记录执行前的脱敏 SQL 文本和开始时间。"""
        # 调用 _render_sql 获取 rendered，供后续业务分支继续处理。
        rendered = _render_sql(
            cursor,
            statement,
            parameters,
            executemany=executemany,
            reveal_parameters=self.reveal_parameters,
        )
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        setattr(context, _STATE_ATTRIBUTE, (perf_counter(), rendered))

    # 业务意图：记录成功 SQL 执行的耗时及脱敏语句。
    def after_cursor_execute(
        self,
        _connection: Any,
        _cursor: Any,
        _statement: str,
        _parameters: Any,
        context: Any,
        _executemany: bool,
    ) -> None:
        """记录成功 SQL 执行的耗时及脱敏语句。"""
        # 调用 getattr 获取 state，供后续业务分支继续处理。
        state = getattr(context, _STATE_ATTRIBUTE, None)
        # 根据 state is None 选择对应业务分支。
        if state is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 准备 (started_at, rendered)，作为当前流程的中间状态或输出数据。
        started_at, rendered = state
        # 准备 mode，作为当前流程的中间状态或输出数据。
        mode = "" if self.reveal_parameters else " REDACTED"
        # 调用 info 完成当前阶段的外部交互或状态处理。
        logger.info("[SQL%s %.2fms] %s", mode, (perf_counter() - started_at) * 1000, rendered)

    # 业务意图：在 SQL 异常路径记录失败语句、异常类型和耗时。
    def handle_error(self, exception_context: Any) -> None:
        """在 SQL 异常路径记录失败语句、异常类型和耗时。"""
        # 准备 context，作为当前流程的中间状态或输出数据。
        context = exception_context.execution_context
        # 准备 state，作为当前流程的中间状态或输出数据。
        state = getattr(context, _STATE_ATTRIBUTE, None) if context is not None else None
        # 根据 state is None 选择对应业务分支。
        if state is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 准备 (started_at, rendered)，作为当前流程的中间状态或输出数据。
        started_at, rendered = state
        # 准备 mode，作为当前流程的中间状态或输出数据。
        mode = "" if self.reveal_parameters else " REDACTED"
        # 准备 error_name，作为当前流程的中间状态或输出数据。
        error_name = type(exception_context.original_exception).__name__
        # 调用 error 完成当前阶段的外部交互或状态处理。
        logger.error(
            "[SQL%s FAILED %.2fms %s] %s",
            mode,
            (perf_counter() - started_at) * 1000,
            error_name,
            rendered,
        )


# 业务意图：Install compact SQL logging when the diagnostic switch is enabled.
def configure_sql_logging(engine: Engine, *, enabled: bool, debug: bool) -> None:
    """Install compact SQL logging when the diagnostic switch is enabled."""

    # 根据 not enabled 选择对应业务分支。
    if not enabled:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return
    # 调用 _SqlExecutionLogger 获取 execution_logger，供后续业务分支继续处理。
    execution_logger = _SqlExecutionLogger(reveal_parameters=debug)
    # 调用 listen 完成当前阶段的外部交互或状态处理。
    event.listen(engine, "before_cursor_execute", execution_logger.before_cursor_execute)
    # 调用 listen 完成当前阶段的外部交互或状态处理。
    event.listen(engine, "after_cursor_execute", execution_logger.after_cursor_execute)
    # 调用 listen 完成当前阶段的外部交互或状态处理。
    event.listen(engine, "handle_error", execution_logger.handle_error)
