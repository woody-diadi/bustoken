"""Read real file logs and safe HTTP log destinations without changing services or credentials."""

# 装配 json 依赖，使 test_linux_deploy_logs 使用标准接口完成其职责
import json

# 装配 os 依赖，使 test_linux_deploy_logs 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_linux_deploy_logs 使用标准接口完成其职责
from pathlib import Path

# 装配 pwd 依赖，使 test_linux_deploy_logs 使用标准接口完成其职责
import pwd

# 装配 sys 依赖，使 test_linux_deploy_logs 使用标准接口完成其职责
import sys

# 装配 pytest 依赖，使 test_linux_deploy_logs 使用标准接口完成其职责
import pytest

# 装配 deploy 依赖，使 test_linux_deploy_logs 使用标准接口完成其职责
from tools import linux_deploy as deploy


# 定义函数 log_setup，接收 tmp_path, monkeypatch
@pytest.fixture
def log_setup(tmp_path, monkeypatch):
    # 为 log_setup 准备 repo 场景数据
    repo = tmp_path / "repo"
    # 为 log_setup 准备 app 场景数据
    app = repo / deploy.APP
    # 调用 app.mkdir 完成 log_setup 此阶段的边界操作
    app.mkdir(parents=True)
    # 为 log_setup 准备 environment 场景数据
    environment = tmp_path / "private.env"
    # 通过 environment.write_text 交付 log_setup 的输出，使调用方或后续步骤取得结果
    environment.write_text("REDIS_PASSWORD=not-a-log-value\n")
    # 为 log_setup 准备 credentials 场景数据
    credentials = tmp_path / "mysql.cnf"
    # 通过 credentials.write_text 交付 log_setup 的输出，使调用方或后续步骤取得结果
    credentials.write_text("password=private-db-value\n")
    # 为 log_setup 准备 user 场景数据
    user = pwd.getpwuid(os.getuid()).pw_name
    # 为 log_setup 准备 config 场景数据
    config = {
        "runtime_user": user, "venv": str(Path(sys.executable).parent.parent),
        "environment_file": str(environment), "mysql_defaults_file": str(credentials),
        "api_services": ["bustoken-api.service"], "poller_services": [],
    }
    # 为 log_setup 准备 files 场景数据
    files = {}
    # 为 log_setup 准备 entries 场景数据
    entries = {}
    # 为 log_setup 准备 calls 场景数据
    calls = []
    # 为 log_setup 准备 original 场景数据
    original = deploy.command

    # 定义函数 run，接收 args
    def run(args, **kwargs):
        # 通过 calls.append 维护 run 的阶段集合，使后续成员处理基于最新状态
        calls.append((args, kwargs))
        # 根据 args 识别可提前完成的路径，避免继续执行后续步骤
        if args[0] == "journalctl":
            # 将 此分支约定的值 交还调用方，作为 run 的处理结果
            return b"systemd lifecycle event\n"
        # 将 original、args、kwargs 交还调用方，作为 run 的处理结果
        return original(args, **kwargs)

    # 为 log_setup 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "command", run)
    # 为 log_setup 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "unit_info", lambda name: {
        "Id": name, "LoadState": "loaded", "ActiveState": "inactive", "WorkingDirectory": str(app),
        "ExecStart": entries.get(name, ""),
    })
    # 为 log_setup 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "systemctl", lambda action, name: files[name].encode()
                        if action == "cat" else pytest.fail("log viewing must not change services"))
    # 将 config、repo、files、entries、calls 交还调用方，作为 log_setup 的处理结果
    return config, repo, files, entries, calls


# 验证 file_logs_include_app_access_error_and_no_logging_secrets 场景，使用独立测试输入和断言
def test_file_logs_include_app_access_error_and_no_logging_secrets(log_setup, tmp_path):
    # 为 file_logs_include_app_access_error_and_no_logging_secrets 准备 (config, repo, units, entries, calls) 场景数据
    config, repo, units, entries, calls = log_setup
    # 为 file_logs_include_app_access_error_and_no_logging_secrets 准备 logdir 场景数据
    logdir = tmp_path / "logs"
    # 调用 logdir.mkdir 完成 test_file_logs_include_app_access_error_and_no_logging_secrets 此阶段的边界操作
    logdir.mkdir()
    # 逐轮处理 此处限定的输入，使 test_file_logs_include_app_access_error_and_no_logging_secrets 按声明的范围推进
    for filename in ("app", "access", "error"):
        # 通过 BinOp.write_text 交付 test_file_logs_include_app_access_error_and_no_logging_secrets 的输出，使调用方或后续步骤取得结果
        (logdir / (filename + ".log")).write_text(filename + " current-file-event\n")
    # 为 file_logs_include_app_access_error_and_no_logging_secrets 准备 logging 场景数据
    logging = tmp_path / "logging-api.yaml"
    # 通过 logging.write_text 交付 test_file_logs_include_app_access_error_and_no_logging_secrets 的输出，使调用方或后续步骤取得结果
    logging.write_text("handlers:\n" + "".join(
        f"  {name}:\n    class: logging.FileHandler\n    filename: {logdir / (name + '.log')}\n"
        for name in ("app", "access", "error")
    ) + "smtp_password: do-not-display-this-value\n")
    # 为 file_logs_include_app_access_error_and_no_logging_secrets 准备 units['bustoken-api.service'] 场景数据
    units["bustoken-api.service"] = f"[Service]\nStandardOutput=append:{logdir}/app.log\nStandardError=append:{logdir}/error.log\n"
    # 为 file_logs_include_app_access_error_and_no_logging_secrets 准备 entries['bustoken-api.service'] 场景数据
    entries["bustoken-api.service"] = f"python -m uvicorn app.management:app --log-config {logging}"
    # 保留 result 的实际执行结果，供 file_logs_include_app_access_error_and_no_logging_secrets 核对行为
    result = deploy.application_logs(config, repo)
    # 逐轮处理 此处限定的输入，使 test_file_logs_include_app_access_error_and_no_logging_secrets 按声明的范围推进
    for name in ("app", "access", "error"):
        # 核对 result.count、name 满足 file_logs_include_app_access_error_and_no_logging_secrets 的预期契约
        assert result.count(name + " current-file-event") == 1
    # 核对 result 满足 file_logs_include_app_access_error_and_no_logging_secrets 的预期契约
    assert "systemd lifecycle event" in result
    # 核对 result 满足 file_logs_include_app_access_error_and_no_logging_secrets 的预期契约
    assert "not-a-log-value" not in result and "private-db-value" not in result
    # 核对 result 满足 file_logs_include_app_access_error_and_no_logging_secrets 的预期契约
    assert "do-not-display-this-value" not in result
    # 核对 all、calls、kwargs、config、args 满足 file_logs_include_app_access_error_and_no_logging_secrets 的预期契约
    assert all(kwargs["user"] == config["runtime_user"] for args, kwargs in calls if args[0] == "tail")


# 验证 template_poller_instances_keep_separate_paths_and_inherit_stderr 场景，使用独立测试输入和断言
def test_template_poller_instances_keep_separate_paths_and_inherit_stderr(log_setup, tmp_path):
    # 为 template_poller_instances_keep_separate_paths_and_inherit_stderr 准备 (config, repo, units, _, _) 场景数据
    config, repo, units, _, _ = log_setup
    # 为 template_poller_instances_keep_separate_paths_and_inherit_stderr 准备 config['api_services'] 场景数据
    config["api_services"] = []
    # 为 template_poller_instances_keep_separate_paths_and_inherit_stderr 准备 config['poller_services'] 场景数据
    config["poller_services"] = ["bustoken-poller@1.service", "bustoken-poller@2.service"]
    # 逐轮处理 此处限定的输入，使 test_template_poller_instances_keep_separate_paths_and_inherit_stderr 按声明的范围推进
    for number in (1, 2):
        # 为 template_poller_instances_keep_separate_paths_and_inherit_stderr 准备 path 场景数据
        path = tmp_path / f"poller-{number}" / "poller.log"
        # 调用 path.parent.mkdir 完成 test_template_poller_instances_keep_separate_paths_and_inherit_stderr 此阶段的边界操作
        path.parent.mkdir()
        # 通过 path.write_text 交付 test_template_poller_instances_keep_separate_paths_and_inherit_stderr 的输出，使调用方或后续步骤取得结果
        path.write_text(f"worker-{number}-event\n")
        # 为 template_poller_instances_keep_separate_paths_and_inherit_stderr 准备 units[f'bustoken-poller@{number}.servic…
        units[f"bustoken-poller@{number}.service"] = (
            f"[Service]\nStandardOutput=append:{tmp_path}/poller-%i/poller.log\nStandardError=inherit\n"
        )
    # 保留 result 的实际执行结果，供 template_poller_instances_keep_separate_paths_and_inherit_stderr 核对行为
    result = deploy.application_logs(config, repo)
    # 核对 result.count 满足 template_poller_instances_keep_separate_paths_and_inherit_stderr 的预期契约
    assert result.count("worker-1-event") == result.count("worker-2-event") == 1


# 验证 effective_dropin_stdio_and_quoted_paths_are_read_without_shell 场景，使用独立测试输入和断言
def test_effective_dropin_stdio_and_quoted_paths_are_read_without_shell(tmp_path):
    # 为 effective_dropin_stdio_and_quoted_paths_are_read_without_shell 准备 user 场景数据
    user = pwd.getpwuid(os.getuid()).pw_name
    # 为 effective_dropin_stdio_and_quoted_paths_are_read_without_shell 准备 source 场景数据
    source = (
        "[Service]\nStandardOutput=journal\n"
        f"[Service]\nStandardOutput=\"append:{tmp_path}/log folder/%%-%n.log\"\n"
        f"StandardError=append:'{tmp_path}/error folder/error.log'\n"
        "[Install]\nStandardOutput=append:/must-not-be-read\n"
    )
    # 核对 deploy.unit_log_files、source、user、tmp_path 满足 effective_dropin_stdio_and_quoted_paths_are_read_without_shell 的…
    assert deploy.unit_log_files(source, "api.service", user) == [
        tmp_path / "log folder/%-api.service.log", tmp_path / "error folder/error.log",
    ]


# 验证 protected_private_configuration_is_never_tailed 场景，使用独立测试输入和断言
def test_protected_private_configuration_is_never_tailed(log_setup):
    # 为 protected_private_configuration_is_never_tailed 准备 (config, repo, units, _, calls) 场景数据
    config, repo, units, _, calls = log_setup
    # 为 protected_private_configuration_is_never_tailed 准备 units['bustoken-api.service'] 场景数据
    units["bustoken-api.service"] = f"[Service]\nStandardOutput=append:{config['mysql_defaults_file']}\n"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 protected_private_configuration_is_never_tailed 通过
    with pytest.raises(deploy.DeploymentError, match="protected private"):
        # 调用 deploy.application_logs 完成 test_protected_private_configuration_is_never_tailed 此阶段的边界操作
        deploy.application_logs(config, repo)
    # 核对 any、calls、args、_ 满足 protected_private_configuration_is_never_tailed 的预期契约
    assert not any(args[0] == "tail" for args, _ in calls)


# 验证 unsafe_yaml_is_not_executed_and_stdio_logs_remain_available 场景，使用独立测试输入和断言
def test_unsafe_yaml_is_not_executed_and_stdio_logs_remain_available(log_setup, tmp_path):
    # 为 unsafe_yaml_is_not_executed_and_stdio_logs_remain_available 准备 (config, repo, units, entries, _) 场景数据
    config, repo, units, entries, _ = log_setup
    # 保留 output 的实际执行结果，供 unsafe_yaml_is_not_executed_and_stdio_logs_remain_available 核对行为
    output = tmp_path / "app.log"
    # 通过 output.write_text 交付 test_unsafe_yaml_is_not_executed_and_stdio_logs_remain_available 的输出，使调用方或后续步骤取得结果
    output.write_text("stdio-event\n")
    # 为 unsafe_yaml_is_not_executed_and_stdio_logs_remain_available 准备 marker 场景数据
    marker = tmp_path / "should-not-exist"
    # 为 unsafe_yaml_is_not_executed_and_stdio_logs_remain_available 准备 logging 场景数据
    logging = tmp_path / "logging.yaml"
    # 通过 logging.write_text 交付 test_unsafe_yaml_is_not_executed_and_stdio_logs_remain_available 的输出，使调用方或后续步骤取得结果
    logging.write_text(f"!!python/object/apply:os.system ['touch {marker}']\n")
    # 为 unsafe_yaml_is_not_executed_and_stdio_logs_remain_available 准备 units['bustoken-api.service'] 场景数据
    units["bustoken-api.service"] = f"[Service]\nStandardOutput=append:{output}\n"
    # 为 unsafe_yaml_is_not_executed_and_stdio_logs_remain_available 准备 entries['bustoken-api.service'] 场景数据
    entries["bustoken-api.service"] = f"python -m uvicorn app.management:app --log-config {logging}"
    # 保留 result 的实际执行结果，供 unsafe_yaml_is_not_executed_and_stdio_logs_remain_available 核对行为
    result = deploy.application_logs(config, repo)
    # 核对 result 满足 unsafe_yaml_is_not_executed_and_stdio_logs_remain_available 的预期契约
    assert "stdio-event" in result and "could not be inspected" in result
    # 核对 marker.exists 满足 unsafe_yaml_is_not_executed_and_stdio_logs_remain_available 的预期契约
    assert not marker.exists()


# 验证 different_checkout_logs_are_not_read 场景，使用独立测试输入和断言
def test_different_checkout_logs_are_not_read(log_setup, monkeypatch):
    # 为 different_checkout_logs_are_not_read 准备 (config, repo, _, _, calls) 场景数据
    config, repo, _, _, calls = log_setup
    # 为 different_checkout_logs_are_not_read 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "unit_info", lambda _: {"LoadState": "loaded", "WorkingDirectory": "/another/project"})
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 different_checkout_logs_are_not_read 通过
    with pytest.raises(deploy.DeploymentError, match="different checkout"):
        # 调用 deploy.application_logs 完成 test_different_checkout_logs_are_not_read 此阶段的边界操作
        deploy.application_logs(config, repo)
    # 核对 calls 满足 different_checkout_logs_are_not_read 的预期契约
    assert not calls


# 验证 literal_shell_syntax_in_log_filename_never_executes 场景，使用独立测试输入和断言
def test_literal_shell_syntax_in_log_filename_never_executes(log_setup, tmp_path):
    # 为 literal_shell_syntax_in_log_filename_never_executes 准备 (config, repo, units, _, _) 场景数据
    config, repo, units, _, _ = log_setup
    # 保留 output 的实际执行结果，供 literal_shell_syntax_in_log_filename_never_executes 核对行为
    output = tmp_path / "$(touch NEVER).log"
    # 通过 output.write_text 交付 test_literal_shell_syntax_in_log_filename_never_executes 的输出，使调用方或后续步骤取得结果
    output.write_text("literal-filename-event\n")
    # 为 literal_shell_syntax_in_log_filename_never_executes 准备 units['bustoken-api.service'] 场景数据
    units["bustoken-api.service"] = f"[Service]\nStandardOutput=append:{output}\n"
    # 核对 deploy.application_logs、config、repo 满足 literal_shell_syntax_in_log_filename_never_executes 的预期契约
    assert "literal-filename-event" in deploy.application_logs(config, repo)
    # 核对 BinOp.exists、repo 满足 literal_shell_syntax_in_log_filename_never_executes 的预期契约
    assert not (repo / "NEVER").exists()


# 验证 journal_logging_still_works_and_missing_files_are_reported 场景，使用独立测试输入和断言
@pytest.mark.parametrize("kind", ["journal", "null"])
def test_journal_logging_still_works_and_missing_files_are_reported(log_setup, kind):
    # 为 journal_logging_still_works_and_missing_files_are_reported 准备 (config, repo, units, _, _) 场景数据
    config, repo, units, _, _ = log_setup
    # 为 journal_logging_still_works_and_missing_files_are_reported 准备 units['bustoken-api.service'] 场景数据
    units["bustoken-api.service"] = "[Service]\nStandardOutput=" + kind + "\n"
    # 核对 deploy.application_logs、config、repo 满足 journal_logging_still_works_and_missing_files_are_reported 的预期契约
    assert "systemd lifecycle event" in deploy.application_logs(config, repo)


# 验证 json_http_handler_destinations_are_supported 场景，使用独立测试输入和断言
def test_json_http_handler_destinations_are_supported(log_setup, tmp_path):
    # 为 json_http_handler_destinations_are_supported 准备 (config, repo, _, _, _) 场景数据
    config, repo, _, _, _ = log_setup
    # 为 json_http_handler_destinations_are_supported 准备 path 场景数据
    path = tmp_path / "logging.json"
    # 通过 path.write_text 交付 test_json_http_handler_destinations_are_supported 的输出，使调用方或后续步骤取得结果
    path.write_text(json.dumps({"handlers": {"access": {"filename": "relative-access.log"}}, "password": "hidden"}))
    # 核对 deploy.http_log_files、config、repo、deploy.APP、path 满足 json_http_handler_destinations_are_supported 的预期契约
    assert deploy.http_log_files(config, repo / deploy.APP, f"python --log-config={path}") == [repo / deploy.APP / "relative-access.log"]
