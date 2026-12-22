"""覆盖测试模块 test sql logging 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_sql_logging 的职责、边界和可观察行为。
from types import SimpleNamespace

# 复用真实实现 app.core.sql_logging，避免在本模块复制其规则
from app.core.sql_logging import _render_sql, _SqlExecutionLogger


# 业务意图：封装测试场景使用的类型 _DriverCursor 状态、数据或协议替身。
class _DriverCursor:
    """封装测试场景使用的类型 _DriverCursor 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.parameters，作为当前流程的中间状态或输出数据。
        self.parameters = None

    # 业务意图：为测试场景构造 方法 mogrify 所需的输入、状态或替身。
    def mogrify(self, statement, parameters):
        """为测试场景构造 方法 mogrify 所需的输入、状态或替身。"""
        # 准备 self.parameters，作为当前流程的中间状态或输出数据。
        self.parameters = parameters
        # 调用 tuple 获取 escaped，供后续业务分支继续处理。
        escaped = tuple(f"'{value}'" for value in parameters)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return statement % escaped


# 业务意图：封装测试场景使用的类型 _AdaptedCursor 状态、数据或协议替身。
class _AdaptedCursor:
    """封装测试场景使用的类型 _AdaptedCursor 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 _DriverCursor 获取 self._cursor，供后续业务分支继续处理。
        self._cursor = _DriverCursor()


# 业务意图：验证 方法 test_render_sql_reveals_driver_escaped_parameters_in_debug_mode 覆盖的业务场景、约束条件和异常边界。
def test_render_sql_reveals_driver_escaped_parameters_in_debug_mode():
    """验证 方法 test_render_sql_reveals_driver_escaped_parameters_in_debug_mode 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _AdaptedCursor 获取 cursor，供后续业务分支继续处理。
    cursor = _AdaptedCursor()

    # 调用 _render_sql 获取 rendered，供后续业务分支继续处理。
    rendered = _render_sql(
        cursor,
        "INSERT INTO enterprises (name, email) VALUES (%s, %s)",
        ("测试企业", "sql-log@example.invalid"),
        executemany=False,
        reveal_parameters=True,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert rendered.endswith("VALUES ('测试企业', 'sql-log@example.invalid')")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cursor._cursor.parameters == ("测试企业", "sql-log@example.invalid")


# 业务意图：验证 方法 test_render_sql_redacts_every_bound_value_outside_debug_mode 覆盖的业务场景、约束条件和异常边界。
def test_render_sql_redacts_every_bound_value_outside_debug_mode():
    """验证 方法 test_render_sql_redacts_every_bound_value_outside_debug_mode 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _AdaptedCursor 获取 cursor，供后续业务分支继续处理。
    cursor = _AdaptedCursor()

    # 调用 _render_sql 获取 rendered，供后续业务分支继续处理。
    rendered = _render_sql(
        cursor,
        "INSERT INTO enterprises (name, email) VALUES (%s, %s)",
        ("测试企业", "sql-log@example.invalid"),
        executemany=False,
        reveal_parameters=False,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert rendered.endswith("VALUES ('***', '***')")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "测试企业" not in rendered
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "sql-log@example.invalid" not in rendered


# 业务意图：验证 方法 test_render_sql_logs_only_first_executemany_row 覆盖的业务场景、约束条件和异常边界。
def test_render_sql_logs_only_first_executemany_row():
    """验证 方法 test_render_sql_logs_only_first_executemany_row 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _AdaptedCursor 获取 cursor，供后续业务分支继续处理。
    cursor = _AdaptedCursor()

    # 调用 _render_sql 获取 rendered，供后续业务分支继续处理。
    rendered = _render_sql(
        cursor,
        "INSERT INTO example (value) VALUES (%s)",
        [("first",), ("second",)],
        executemany=True,
        reveal_parameters=True,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert rendered == "executemany rows=2 first=INSERT INTO example (value) VALUES ('first')"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "second" not in rendered


# 业务意图：验证 方法 test_execution_logger_emits_one_single_line_record 覆盖的业务场景、约束条件和异常边界。
def test_execution_logger_emits_one_single_line_record(caplog):
    """验证 方法 test_execution_logger_emits_one_single_line_record 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 set_level 完成当前阶段的外部交互或状态处理。
    caplog.set_level("INFO", logger="app.sql")
    # 调用 _AdaptedCursor 获取 cursor，供后续业务分支继续处理。
    cursor = _AdaptedCursor()
    # 调用 SimpleNamespace 获取 context，供后续业务分支继续处理。
    context = SimpleNamespace()
    # 调用 _SqlExecutionLogger 获取 execution_logger，供后续业务分支继续处理。
    execution_logger = _SqlExecutionLogger(reveal_parameters=True)

    # 调用 before_cursor_execute 完成当前阶段的外部交互或状态处理。
    execution_logger.before_cursor_execute(
        None,
        cursor,
        "SELECT %s\nFROM dual",
        ("value",),
        context,
        False,
    )
    # 调用 after_cursor_execute 完成当前阶段的外部交互或状态处理。
    execution_logger.after_cursor_execute(None, cursor, "", (), context, False)

    # 准备 records，作为当前流程的中间状态或输出数据。
    records = [record for record in caplog.records if record.name == "app.sql"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(records) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "SELECT 'value'\\nFROM dual" in records[0].getMessage()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "\n" not in records[0].getMessage()


# 业务意图：验证 方法 test_execution_logger_marks_failed_redacted_sql 覆盖的业务场景、约束条件和异常边界。
def test_execution_logger_marks_failed_redacted_sql(caplog):
    """验证 方法 test_execution_logger_marks_failed_redacted_sql 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _AdaptedCursor 获取 cursor，供后续业务分支继续处理。
    cursor = _AdaptedCursor()
    # 调用 SimpleNamespace 获取 context，供后续业务分支继续处理。
    context = SimpleNamespace()
    # 调用 _SqlExecutionLogger 获取 execution_logger，供后续业务分支继续处理。
    execution_logger = _SqlExecutionLogger(reveal_parameters=False)
    # 调用 before_cursor_execute 完成当前阶段的外部交互或状态处理。
    execution_logger.before_cursor_execute(None, cursor, "SELECT %s", ("secret",), context, False)

    # 调用 SimpleNamespace 获取 exception_context，供后续业务分支继续处理。
    exception_context = SimpleNamespace(
        execution_context=context,
        original_exception=RuntimeError("database unavailable"),
    )
    # 调用 handle_error 完成当前阶段的外部交互或状态处理。
    execution_logger.handle_error(exception_context)

    # 准备 records，作为当前流程的中间状态或输出数据。
    records = [record for record in caplog.records if record.name == "app.sql"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(records) == 1
    # 调用 getMessage 获取 message，供后续业务分支继续处理。
    message = records[0].getMessage()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "SQL REDACTED FAILED" in message
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "secret" not in message
