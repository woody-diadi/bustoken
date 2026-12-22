"""Subprocess contracts and disposable MySQL schema cleanup without business DB access."""

# 模块说明：实现 test_shared_tool_support 的职责、边界和可观察行为。

# 装配 nullcontext 依赖，使 test_shared_tool_support 使用标准接口完成其职责
from contextlib import nullcontext

# 装配 os 依赖，使 test_shared_tool_support 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_shared_tool_support 使用标准接口完成其职责
from pathlib import Path

# 装配 subprocess 依赖，使 test_shared_tool_support 使用标准接口完成其职责
import subprocess

# 装配 SimpleNamespace 依赖，使 test_shared_tool_support 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_shared_tool_support 使用标准接口完成其职责
from typing import Any

# 装配 Mock 依赖，使 test_shared_tool_support 使用标准接口完成其职责
from unittest.mock import Mock

# 装配 pytest 依赖，使 test_shared_tool_support 使用标准接口完成其职责
import pytest

# 复用真实实现 test.support，避免在本模块复制其规则
from test.support import mysql_schema

# 装配 database_backup, mysql_client_support, validate_mysql_release 依赖，使 test_shared_tool_support 使用标准接口完成其职责
from tools import database_backup, mysql_client_support, validate_mysql_release


# 业务意图：Shell metacharacters in SQL/passwords stay literal and never enter command arguments.
def test_mysql_transport_uses_stdin_utf8_and_child_only_password(monkeypatch: pytest.MonkeyPatch) -> None:
    """Shell metacharacters in SQL/passwords stay literal and never enter command arguments."""
    # 准备 password，作为当前流程的中间状态或输出数据。
    password = "test-only-$(`literal`)"
    # 调用 get 获取 previous，供后续业务分支继续处理。
    previous = os.environ.get("MYSQL_PWD")
    # 调用 client_environment 获取 environment，供后续业务分支继续处理。
    environment = mysql_client_support.client_environment(password)
    # 调用 client_arguments 获取 command，供后续业务分支继续处理。
    command = mysql_client_support.client_arguments("mysql", host="127.0.0.1", port=3306, user="tester")
    # 调用 CompletedProcess 获取 result，供后续业务分支继续处理。
    result = subprocess.CompletedProcess(command, 0, "ok", "")
    # 调用 Mock 获取 run，供后续业务分支继续处理。
    run = Mock(return_value=result)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(mysql_client_support.subprocess, "run", run)
    # 准备 sql，作为当前流程的中间状态或输出数据。
    sql = "SELECT '中文', '$(`literal`)';"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert mysql_client_support.execute_sql(command, sql, environment) is result
    # 保证内部不变量成立，避免无效状态继续传播。
    assert password not in command
    # 保证内部不变量成立，避免无效状态继续传播。
    assert environment["MYSQL_PWD"] == password and os.environ.get("MYSQL_PWD") == previous
    # 准备 kwargs，作为当前流程的中间状态或输出数据。
    kwargs = run.call_args.kwargs
    # 保证内部不变量成立，避免无效状态继续传播。
    assert kwargs["input"] == sql and kwargs["encoding"] == "utf-8"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert kwargs["capture_output"] and kwargs["shell"] is False and kwargs["check"] is False


# 业务意图：Release validation retains binary/warnings and expected SQL failure assertions.
def test_tools_preserve_distinct_output_and_expected_failure_policies(monkeypatch: pytest.MonkeyPatch) -> None:
    """Release validation retains binary/warnings and expected SQL failure assertions."""
    # 调用 CompletedProcess 获取 result，供后续业务分支继续处理。
    result = subprocess.CompletedProcess([], 1, "failure in stdout", "")
    # 调用 Mock 获取 execute，供后续业务分支继续处理。
    execute = Mock(return_value=result)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(database_backup, "execute_sql", execute)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(validate_mysql_release, "execute_sql", execute)
    with pytest.raises(database_backup.BackupSecurityError, match="recovery plan"):
        database_backup._run_sql("mysql", "SELECT 1")
    execute.assert_not_called()
    connection = database_backup.MySQLConnection("127.0.0.1", 3316, "tester", "test-only")
    with database_backup.use_connection(connection), pytest.raises(RuntimeError, match="mysql client failed"):
        database_backup._run_sql("mysql", "SELECT 1")
    with pytest.raises(database_backup.BackupSecurityError, match="recovery plan"):
        database_backup.current_connection()
    assert "--binary-mode" not in execute.call_args.args[0]
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError, match="failure in stdout"):
        # 调用 run_sql 完成当前阶段的外部交互或状态处理。
        validate_mysql_release.run_sql("mysql", "SELECT 1")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "--binary-mode" in execute.call_args.args[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "--show-warnings" in execute.call_args.args[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert validate_mysql_release.run_sql("mysql", "SELECT 1", expect_success=False) is result
    # 调用 CompletedProcess 获取 execute.return_value，供后续业务分支继续处理。
    execute.return_value = subprocess.CompletedProcess([], 0, "", "")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError, match="unexpectedly succeeded"):
        # 调用 run_sql 完成当前阶段的外部交互或状态处理。
        validate_mysql_release.run_sql("mysql", "SELECT 1", expect_success=False)


# 业务意图：Capture SQL at the connection and process boundaries without opening a database.
@pytest.fixture
def disposable_database(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> SimpleNamespace:
    """Capture SQL at the connection and process boundaries without opening a database."""
    # 调用 SimpleNamespace 获取 cursor，供后续业务分支继续处理。
    cursor = SimpleNamespace(execute=Mock(), fetchone=Mock(return_value=(0,)))
    # 调用 SimpleNamespace 获取 connection，供后续业务分支继续处理。
    connection = SimpleNamespace(cursor=lambda: nullcontext(cursor), close=Mock())
    # 调用 Mock 获取 connect，供后续业务分支继续处理。
    connect = Mock(return_value=connection)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(mysql_schema.pymysql, "connect", connect)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(mysql_schema, "target_metadata", lambda: None)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(mysql_schema, "mysql_client", lambda: "mysql")
    # 调用 Mock 获取 run，供后续业务分支继续处理。
    run = Mock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(mysql_schema, "run_sql", run)
    # 准备 source，作为当前流程的中间状态或输出数据。
    source = tmp_path / "schema.sql"
    # 调用 write_text 完成当前阶段的外部交互或状态处理。
    source.write_text("CREATE DATABASE `tokenplatform`; USE `tokenplatform`;", encoding="utf-8")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(cursor=cursor, connection=connection, connect=connect, run=run, source=source)


# 业务意图：Only the generated guarded schema is installed and dropped.
def test_disposable_schema_never_selects_business_database_and_cleans(disposable_database: SimpleNamespace) -> None:
    """Only the generated guarded schema is installed and dropped."""
    # 准备 fake，作为当前流程的中间状态或输出数据。
    fake = disposable_database
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with mysql_schema.temporary_release_schema((fake.source,)) as schema:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert schema.startswith(mysql_schema.TEMP_SCHEMA_PREFIX)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "database" not in fake.connect.call_args.kwargs
        # 保证内部不变量成立，避免无效状态继续传播。
        assert schema in fake.run.call_args.args[1]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert fake.cursor.execute.call_args.args == (f"DROP DATABASE IF EXISTS `{schema}`",)
    # 调用 assert_called_once 完成当前阶段的外部交互或状态处理。
    fake.connection.close.assert_called_once()


# 业务意图：An improbable random-name collision must not adopt or clean someone else's schema.
def test_existing_schema_is_neither_installed_nor_dropped(disposable_database: SimpleNamespace) -> None:
    """An improbable random-name collision must not adopt or clean someone else's schema."""
    # 准备 fake，作为当前流程的中间状态或输出数据。
    fake = disposable_database
    # 准备 fake.cursor.fetchone.return_value，作为当前流程的中间状态或输出数据。
    fake.cursor.fetchone.return_value = (1,)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError, match="already exists"), mysql_schema.temporary_release_schema((fake.source,)):
        # 调用 fail 完成当前阶段的外部交互或状态处理。
        pytest.fail("existing schema must not be yielded")
    # 调用 assert_not_called 完成当前阶段的外部交互或状态处理。
    fake.run.assert_not_called()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all("DROP" not in call.args[0] for call in fake.cursor.execute.call_args_list)
    # 调用 assert_called_once 完成当前阶段的外部交互或状态处理。
    fake.connection.close.assert_called_once()


# 业务意图：Setup/body failures still drop the owned schema, and cleanup failure still closes.
@pytest.mark.parametrize("fail_at", ["install", "body", "cleanup"])
def test_partial_install_and_test_failures_close_connection(disposable_database: SimpleNamespace, fail_at: str) -> None:
    """Setup/body failures still drop the owned schema, and cleanup failure still closes."""
    # 准备 fake，作为当前流程的中间状态或输出数据。
    fake = disposable_database
    # 根据 fail_at == 'install' 选择对应业务分支。
    if fail_at == "install":
        # 调用 RuntimeError 获取 fake.run.side_effect，供后续业务分支继续处理。
        fake.run.side_effect = RuntimeError("install")
    # 根据 fail_at == 'cleanup' 选择对应业务分支。
    if fail_at == "cleanup":
        # 业务意图：Fail only when cleaning up the generated schema.
        def execute(sql: str, *args: Any) -> None:
            """Fail only when cleaning up the generated schema."""
            # 根据 sql.startswith('DROP') 选择对应业务分支。
            if sql.startswith("DROP"):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise RuntimeError("cleanup")

        # 准备 fake.cursor.execute.side_effect，作为当前流程的中间状态或输出数据。
        fake.cursor.execute.side_effect = execute
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError, match=fail_at), mysql_schema.temporary_release_schema((fake.source,)):
        # 根据 fail_at == 'body' 选择对应业务分支。
        if fail_at == "body":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("body")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert fake.cursor.execute.call_args.args[0].startswith("DROP DATABASE IF EXISTS `tokenplatform_sql_review_")
    # 调用 assert_called_once 完成当前阶段的外部交互或状态处理。
    fake.connection.close.assert_called_once()


# 业务意图：Separate module fixtures cannot share schema state.
def test_fixture_invocations_have_independent_names(disposable_database: SimpleNamespace) -> None:
    """Separate module fixtures cannot share schema state."""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with mysql_schema.temporary_release_schema(()) as first, mysql_schema.temporary_release_schema(()) as second:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert first != second
