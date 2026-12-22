"""Maintenance CLI requires an exact identity, optimistic version and explicit write intent."""

# 装配 pytest 依赖，使 test_gateway_settlement_maintenance_cli 使用标准接口完成其职责
import pytest

# 复用真实实现 tools.gateway_settlement，避免在本模块复制其规则
from tools.gateway_settlement import parser


# 验证 retry_cannot_be_invoked_without_explicit_apply 场景，使用独立测试输入和断言
def test_retry_cannot_be_invoked_without_explicit_apply():
    # 为 retry_cannot_be_invoked_without_explicit_apply 准备 args 场景数据
    args = [
        "retry",
        "--enterprise-id",
        "1",
        "--attempt-id",
        "23",
        "--expected-version",
        "6",
        "--actor-user-id",
        "9",
        "--reason",
        "INC-31 repaired",
    ]
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 retry_cannot_be_invoked_without_explicit_apply 通过
    with pytest.raises(SystemExit):
        # 调用 parser(…).parse_args 完成 test_retry_cannot_be_invoked_without_explicit_apply 此阶段的边界操作
        parser().parse_args(args)
    # 为 retry_cannot_be_invoked_without_explicit_apply 准备 parsed 场景数据
    parsed = parser().parse_args([*args, "--apply"])
    # 核对 parsed.apply、parsed.expected_version、parsed.attempt_id 满足 retry_cannot_be_invoked_without_explicit_apply 的预期契约
    assert parsed.apply and parsed.expected_version == 6 and parsed.attempt_id == 23


# 验证 inspect_and_list_are_read_only_commands 场景，使用独立测试输入和断言
def test_inspect_and_list_are_read_only_commands():
    # 为 inspect_and_list_are_read_only_commands 准备 read 场景数据
    read = parser().parse_args(["inspect", "--enterprise-id", "1", "--attempt-id", "23"])
    # 核对 read.command、hasattr 满足 inspect_and_list_are_read_only_commands 的预期契约
    assert read.command == "inspect" and not hasattr(read, "apply")
    # 为 inspect_and_list_are_read_only_commands 准备 listing 场景数据
    listing = parser().parse_args(["list", "--enterprise-id", "1", "--after-attempt-id", "23", "--limit", "10"])
    # 核对 listing.command、listing.after_attempt_id 满足 inspect_and_list_are_read_only_commands 的预期契约
    assert listing.command == "list" and listing.after_attempt_id == 23


# 验证 fresh_cli_run_registers_models_before_database_query 场景，使用独立测试输入和断言
def test_fresh_cli_run_registers_models_before_database_query():

    # 装配 os 依赖，使 test_fresh_cli_run_registers_models_before_database_query 使用标准接口完成其职责
    import os

    # 装配 Path 依赖，使 test_fresh_cli_run_registers_models_before_database_query 使用标准接口完成其职责
    from pathlib import Path

    # 装配 subprocess 依赖，使 test_fresh_cli_run_registers_models_before_database_query 使用标准接口完成其职责
    import subprocess

    # 装配 sys 依赖，使 test_fresh_cli_run_registers_models_before_database_query 使用标准接口完成其职责
    import sys

    # 装配 cli 依赖，使 test_fresh_cli_run_registers_models_before_database_query 使用标准接口完成其职责
    from tools import gateway_settlement as cli

    # 为 fresh_cli_run_registers_models_before_database_query 准备 root 场景数据
    root = Path(cli.__file__).resolve().parents[1]
    # 固定 script 的完整文本契约，避免处理时改变原有语法或占位符
    script = """
import asyncio
from sqlalchemy.orm import configure_mappers
from tools.gateway_settlement import parser, run
from app.domains.accounting import settlement_maintenance

async def check_registered_models(sessions, **kwargs):
    # Exercise CLI.run in a fresh interpreter, with no DB connection or app.main import.
    configure_mappers()
    return {"enterprise_id": kwargs["enterprise_id"], "configured": True}

settlement_maintenance.list_permanent_settlements = check_registered_models
result = asyncio.run(run(parser().parse_args(["list", "--enterprise-id", "1"])))
assert result == {"enterprise_id": 1, "configured": True}
"""
    # 为 fresh_cli_run_registers_models_before_database_query 准备 environment 场景数据
    environment = dict(
        os.environ,
        DEBUG="true",
        BUSTOKEN_PROCESS_ROLE="poller",
        PYTHONPATH=str(root),
        PYTHONDONTWRITEBYTECODE="1",
    )
    # 为 fresh_cli_run_registers_models_before_database_query 准备 process 场景数据
    process = subprocess.run(
        [sys.executable, "-B", "-c", script],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
    )
    # 核对 process.returncode 满足 fresh_cli_run_registers_models_before_database_query 的预期契约
    assert process.returncode == 0, process.stdout + process.stderr


# 验证 cli_error_keeps_domain_code_or_falls_back_to_exception_type 场景，使用独立测试输入和断言
@pytest.mark.parametrize("domain_error", [False, True])
def test_cli_error_keeps_domain_code_or_falls_back_to_exception_type(monkeypatch, capsys, domain_error):

    # 装配 json 依赖，使 test_cli_error_keeps_domain_code_or_falls_back_to_exception_type 使用标准接口完成其职责
    import json

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy.exc import SQLAlchemyError

    # 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
    from app.domains.accounting.gateway_runtime import GatewayStateError

    # 装配 cli 依赖，使 test_cli_error_keeps_domain_code_or_falls_back_to_exception_type 使用标准接口完成其职责
    from tools import gateway_settlement as cli

    # 为 cli_error_keeps_domain_code_or_falls_back_to_exception_type 准备 error 场景数据
    error = (
        GatewayStateError("settlement_maintenance_version_conflict") if domain_error else SQLAlchemyError("synthetic")
    )

    # 定义异步函数 fail，接收 args
    async def fail(args):
        # 终止 fail 此条失败路径，将异常交给调用方决定后续处理
        raise error

    # 为 cli_error_keeps_domain_code_or_falls_back_to_exception_type 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(cli, "run", fail)
    # 核对 cli.main 满足 cli_error_keeps_domain_code_or_falls_back_to_exception_type 的预期契约
    assert cli.main(["list", "--enterprise-id", "1"]) == 1
    # 核对 json.loads、capsys.readouterr(…).err、domain_error、capsys.readoute… 满足 cli_error_keeps_domain_code_or_falls_back…
    assert json.loads(capsys.readouterr().err) == {
        "error": "settlement_maintenance_version_conflict" if domain_error else "SQLAlchemyError"
    }
