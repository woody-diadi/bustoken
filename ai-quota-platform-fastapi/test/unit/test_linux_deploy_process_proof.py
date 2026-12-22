"""Registration rejects stale or mismatched current processes instead of trusting version labels alone."""

# 装配 os 依赖，使 test_linux_deploy_process_proof 使用标准接口完成其职责
import os

# 装配 pwd 依赖，使 test_linux_deploy_process_proof 使用标准接口完成其职责
import pwd

# 装配 SimpleNamespace 依赖，使 test_linux_deploy_process_proof 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_linux_deploy_process_proof 使用标准接口完成其职责
import pytest

# 装配 deploy 依赖，使 test_linux_deploy_process_proof 使用标准接口完成其职责
from tools import linux_deploy as deploy


# 定义函数 current_process，接收 tmp_path, monkeypatch
@pytest.fixture
def current_process(tmp_path, monkeypatch):
    # 为 current_process 准备 repo 场景数据
    repo = tmp_path / "repo"
    # 为 current_process 准备 source 场景数据
    source = repo / deploy.APP / "app/main.py"
    # 调用 source.parent.mkdir 完成 current_process 此阶段的边界操作
    source.parent.mkdir(parents=True)
    # 通过 source.write_text 交付 current_process 的输出，使调用方或后续步骤取得结果
    source.write_text("# current source\n")
    # 为 current_process 准备 venv 场景数据
    venv = repo / deploy.APP / "venv"
    # 为 current_process 准备 distribution 场景数据
    distribution = venv / "lib/python3.12/site-packages/fixture.dist-info/RECORD"
    # 调用 distribution.parent.mkdir 完成 current_process 此阶段的边界操作
    distribution.parent.mkdir(parents=True)
    # 通过 distribution.write_text 交付 current_process 的输出，使调用方或后续步骤取得结果
    distribution.write_text("fixture\n")
    # 为 current_process 准备 python_config 场景数据
    python_config = venv / "pyvenv.cfg"
    # 通过 python_config.write_text 交付 current_process 的输出，使调用方或后续步骤取得结果
    python_config.write_text("home=/usr/bin\n")
    # 为 current_process 准备 python 场景数据
    python = tmp_path / "python3.12"
    # 通过 python.write_text 交付 current_process 的输出，使调用方或后续步骤取得结果
    python.write_text("test interpreter marker\n")
    # 为 current_process 准备 environment 场景数据
    environment = tmp_path / "private.env"
    # 通过 environment.write_text 交付 current_process 的输出，使调用方或后续步骤取得结果
    environment.write_text("SECRET_KEY=not-for-output\n")
    # 为 current_process 准备 logging 场景数据
    logging = tmp_path / "logging-api.yaml"
    # 通过 logging.write_text 交付 current_process 的输出，使调用方或后续步骤取得结果
    logging.write_text("handlers: {}\n")
    # 逐轮处理 source、distribution、python_config、python、environment，使 current_process 按声明的范围推进
    for path in (source, distribution, python_config, python, environment, logging):
        # 调用 os.utime 完成 current_process 此阶段的边界操作
        os.utime(path, (1000, 1000))
    # 为 current_process 准备 proc 场景数据
    proc = tmp_path / "proc"
    # 为 current_process 准备 process 场景数据
    process = proc / "123"
    # 调用 process.mkdir 完成 current_process 此阶段的边界操作
    process.mkdir(parents=True)
    # 通过 BinOp.write_text 交付 current_process 的输出，使调用方或后续步骤取得结果
    (proc / "stat").write_text("btime 1000\n")
    # 为 current_process 准备 argv 场景数据
    argv = [str(venv / "bin/python"), "-m", "uvicorn", "app.management:app", "--port", "8000", "--workers", "2", "--log-config", str(logging)]
    # 通过 BinOp.write_bytes 交付 current_process 的输出，使调用方或后续步骤取得结果
    (process / "cmdline").write_bytes("\0".join(argv).encode() + b"\0")
    # /proc/PID/stat fields after comm start at field3; field22 (index19) holds startup ticks.
    (process / "stat").write_text("123 (python with a space) " + " ".join(["S", *(["0"] * 18), "10000"]))
    # 为 current_process 准备 config 场景数据
    config = {
        "runtime_user": pwd.getpwuid(os.getuid()).pw_name, "venv": str(venv), "python": str(python),
        "environment_file": str(environment), "api_services": ["bustoken-api.service"], "poller_services": [],
        "service_roles": {"bustoken-api.service": "management"},
    }
    # 为 current_process 准备 info 场景数据
    info = {
        "ActiveState": "active", "MainPID": "123",
        "ExecStart": "{ path=" + argv[0] + " ; argv[]=" + " ".join(argv) + " ; ignore_errors=no }",
    }
    # 为 current_process 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "git", lambda *_: (deploy.APP + "/app/main.py\0").encode())
    # 为 current_process 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "unit_info", lambda _: dict(info))
    # 为 current_process 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy.os, "sysconf", lambda _: 100)
    # 将 SimpleNamespace、repo、config、proc、process 交还调用方，作为 current_process 的处理结果
    return SimpleNamespace(repo=repo, config=config, proc=proc, process=process, info=info, argv=argv,
                           source=source, distribution=distribution, environment=environment, logging=logging)


# 验证 current_process_identity_arguments_and_publication_epoch_are_verified 场景，使用独立测试输入和断言
def test_current_process_identity_arguments_and_publication_epoch_are_verified(current_process):
    # 为 current_process_identity_arguments_and_publication_epoch_are_verified 准备 case 场景数据
    case = current_process
    # 保留 result 的实际执行结果，供 current_process_identity_arguments_and_publication_epoch_are_verified 核对行为
    result = deploy.current_runtime_processes(case.config, case.repo, proc=case.proc)
    # 核对 result 满足 current_process_identity_arguments_and_publication_epoch_are_verified 的预期契约
    assert result["bustoken-api.service"]["pid"] == 123
    # 核对 result 满足 current_process_identity_arguments_and_publication_epoch_are_verified 的预期契约
    assert "1970-01-01T00:18:20" in result["bustoken-api.service"]["started_at_lower_bound"]


# 验证 source_dependencies_environment_and_log_configuration_require_fresh_processes 场景，使用独立测试输入和断言
@pytest.mark.parametrize("marker", ["source", "distribution", "environment", "logging"])
def test_source_dependencies_environment_and_log_configuration_require_fresh_processes(current_process, marker):
    # 为 source_dependencies_environment_and_log_configuration_require_fresh_processes 准备 case 场景数据
    case = current_process
    # 调用 os.utime 完成 test_source_dependencies_environment_and_log_configuration_require_fresh_processes 此阶段的边界操作
    os.utime(getattr(case, marker), (1200, 1200))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 source_dependencies_environment_and_log_configuration_require_fresh_processes 通过
    with pytest.raises(deploy.DeploymentError, match="Restart current service"):
        # 调用 deploy.current_runtime_processes 完成 test_source_dependencies_environment_and_log_configuration_require_fre…
        deploy.current_runtime_processes(case.config, case.repo, proc=case.proc)


# 验证 changed_running_arguments_cannot_be_hidden_by_unit_file 场景，使用独立测试输入和断言
def test_changed_running_arguments_cannot_be_hidden_by_unit_file(current_process):
    # 为 changed_running_arguments_cannot_be_hidden_by_unit_file 准备 case 场景数据
    case = current_process
    # 按此处筛选与映射规则准备 argv，限定后续处理的数据范围
    argv = [part.replace("app.management:app", "app.main:app") for part in case.argv]
    # 通过 BinOp.write_bytes 交付 test_changed_running_arguments_cannot_be_hidden_by_unit_file 的输出，使调用方或后续步骤取得结果
    (case.process / "cmdline").write_bytes("\0".join(argv).encode() + b"\0")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 changed_running_arguments_cannot_be_hidden_by_unit_file 通过
    with pytest.raises(deploy.DeploymentError, match="Running arguments differ"):
        # 调用 deploy.current_runtime_processes 完成 test_changed_running_arguments_cannot_be_hidden_by_unit_file 此阶段的边界操作
        deploy.current_runtime_processes(case.config, case.repo, proc=case.proc)


# 验证 role_text_in_unrelated_python_code_is_not_a_current_role_entry 场景，使用独立测试输入和断言
def test_role_text_in_unrelated_python_code_is_not_a_current_role_entry(current_process):
    # 为 role_text_in_unrelated_python_code_is_not_a_current_role_entry 准备 case 场景数据
    case = current_process
    # 为 role_text_in_unrelated_python_code_is_not_a_current_role_entry 准备 argv 场景数据
    argv = [case.argv[0], "-c", "print(123)", "app.management:app"]
    # 为 role_text_in_unrelated_python_code_is_not_a_current_role_entry 准备 case.info['ExecStart'] 场景数据
    case.info["ExecStart"] = "{ path=" + argv[0] + " ; argv[]=" + " ".join(argv) + " ; ignore_errors=no }"
    # 通过 BinOp.write_bytes 交付 test_role_text_in_unrelated_python_code_is_not_a_current_role_entry 的输出，使调用方或后续步骤取得结果
    (case.process / "cmdline").write_bytes("\0".join(argv).encode() + b"\0")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 role_text_in_unrelated_python_code_is_not_a_current_role_entry 通过
    with pytest.raises(deploy.DeploymentError, match="current role/virtual environment"):
        # 调用 deploy.current_runtime_processes 完成 test_role_text_in_unrelated_python_code_is_not_a_current_role_entry 此阶…
        deploy.current_runtime_processes(case.config, case.repo, proc=case.proc)


# 验证 dead_process_cannot_be_registered 场景，使用独立测试输入和断言
def test_dead_process_cannot_be_registered(current_process):
    # 为 dead_process_cannot_be_registered 准备 case 场景数据
    case = current_process
    # 为 dead_process_cannot_be_registered 准备 case.info['MainPID'] 场景数据
    case.info["MainPID"] = "0"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 dead_process_cannot_be_registered 通过
    with pytest.raises(deploy.DeploymentError, match="no main PID"):
        # 调用 deploy.current_runtime_processes 完成 test_dead_process_cannot_be_registered 此阶段的边界操作
        deploy.current_runtime_processes(case.config, case.repo, proc=case.proc)
