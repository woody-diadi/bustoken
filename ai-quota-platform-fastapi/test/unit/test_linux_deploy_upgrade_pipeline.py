"""Real Git/filesystem orchestration for five-role upgrades from 1.12.10 onward.

Host/build adapters are explicit. This verifies preservation and activation order,
not a claim of real MySQL/systemd acceptance; owned-service integration is separate.
"""

# 装配 nullcontext 依赖，使 test_linux_deploy_upgrade_pipeline 使用标准接口完成其职责
from contextlib import nullcontext

# 装配 deepcopy 依赖，使 test_linux_deploy_upgrade_pipeline 使用标准接口完成其职责
from copy import deepcopy

# 装配 json 依赖，使 test_linux_deploy_upgrade_pipeline 使用标准接口完成其职责
import json

# 装配 os 依赖，使 test_linux_deploy_upgrade_pipeline 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_linux_deploy_upgrade_pipeline 使用标准接口完成其职责
from pathlib import Path

# 装配 pwd 依赖，使 test_linux_deploy_upgrade_pipeline 使用标准接口完成其职责
import pwd

# 装配 subprocess 依赖，使 test_linux_deploy_upgrade_pipeline 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 test_linux_deploy_upgrade_pipeline 使用标准接口完成其职责
import sys

# 装配 SimpleNamespace 依赖，使 test_linux_deploy_upgrade_pipeline 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 uuid4 依赖，使 test_linux_deploy_upgrade_pipeline 使用标准接口完成其职责
from uuid import uuid4

# 装配 pytest 依赖，使 test_linux_deploy_upgrade_pipeline 使用标准接口完成其职责
import pytest

# 装配 deploy 依赖，使 test_linux_deploy_upgrade_pipeline 使用标准接口完成其职责
from tools import linux_deploy as deploy


# 定义函数 git，接收 repo
def git(repo, *args):
    # 将 subprocess.check_output(…).strip、subprocess.check_out… 交还调用方，作为 git 的处理结果
    return subprocess.check_output(
        ["git", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false", "-C", str(repo), *args],
        stderr=subprocess.DEVNULL,
        text=True,
    ).strip()


# 定义函数 write，接收 path, text
def write(path, text):
    # 调用 path.parent.mkdir 完成 write 此阶段的边界操作
    path.parent.mkdir(parents=True, exist_ok=True)
    # 通过 path.write_text 交付 write 的输出，使调用方或后续步骤取得结果
    path.write_text(text)
    # 将 path 交还调用方，作为 write 的处理结果
    return path


# 定义函数 pipeline，接收 tmp_path, monkeypatch
@pytest.fixture
def pipeline(tmp_path, monkeypatch):
    # 为 pipeline 准备 repo 场景数据
    repo = tmp_path / "checkout"
    # 为 pipeline 准备 app 场景数据
    app = repo / deploy.APP
    # 调用 app.mkdir 完成 pipeline 此阶段的边界操作
    app.mkdir(parents=True)
    # 调用 git 完成 pipeline 此阶段的边界操作
    git(repo, "init", "-b", "main")
    # 调用 git 完成 pipeline 此阶段的边界操作
    git(repo, "config", "user.name", "Owned pipeline test")
    # 调用 git 完成 pipeline 此阶段的边界操作
    git(repo, "config", "user.email", "pipeline@example.invalid")
    # 调用 write 完成 pipeline 此阶段的边界操作
    write(repo / ".gitignore", "venv/\n.env\nlogs/\nruntime/\nfrontend/dist/\n")
    # 调用 write 完成 pipeline 此阶段的边界操作
    write(app / "application.txt", "old source")
    # 调用 write 完成 pipeline 此阶段的边界操作
    write(app / "removed-source.txt", "obsolete tracked source")
    # 调用 write 完成 pipeline 此阶段的边界操作
    write(app / "requirements.txt", "# simulated locked build\n")
    # 调用 write 完成 pipeline 此阶段的边界操作
    write(app / "docs/sql/full/initial_schema.sql", "-- current full\n")
    # 调用 write 完成 pipeline 此阶段的边界操作
    write(app / "docs/sql/seed/seed_data_full.sql", "-- current seed\n")
    # 调用 git 完成 pipeline 此阶段的边界操作
    git(repo, "add", ".")
    # 调用 git 完成 pipeline 此阶段的边界操作
    git(repo, "commit", "-m", "current baseline 1.12.10")
    # 为 pipeline 准备 old 场景数据
    old = git(repo, "rev-parse", "HEAD")
    # 通过 BinOp.write_text 交付 pipeline 的输出，使调用方或后续步骤取得结果
    (app / "application.txt").write_text("current source")
    # 调用 BinOp.unlink 完成 pipeline 此阶段的边界操作
    (app / "removed-source.txt").unlink()
    # 调用 git 完成 pipeline 此阶段的边界操作
    git(repo, "add", "-A")
    # 调用 git 完成 pipeline 此阶段的边界操作
    git(repo, "commit", "-m", "forward code release 1.12.11")
    # 为 pipeline 准备 target 场景数据
    target = git(repo, "rev-parse", "HEAD")
    # 调用 git 完成 pipeline 此阶段的边界操作
    git(repo, "reset", "--hard", old)
    # 为 pipeline 准备 environment 场景数据
    environment = write(app / ".env", "MYSQL_DB=pipeline\nREDIS_DB=11\nSECRET_KEY=preserved-literal\n")
    # 调用 environment.chmod 完成 pipeline 此阶段的边界操作
    environment.chmod(0o600)
    # 为 pipeline 准备 key 场景数据
    key = write(app / "runtime/secrets/keyring.json", '{"opaque":"preserved-key"}')
    # 为 pipeline 准备 certificate 场景数据
    certificate = write(app / "runtime/certs/client.pem", "preserved-certificate")
    # 为 pipeline 准备 credentials 场景数据
    credentials = write(tmp_path / "mysql.cnf", "[client]\npassword=preserved-db-password\n")
    # 调用 credentials.chmod 完成 pipeline 此阶段的边界操作
    credentials.chmod(0o600)
    # 为 pipeline 准备 log 场景数据
    log = write(app / "logs/old.log", "old application log")
    # 为 pipeline 准备 scratch 场景数据
    scratch = write(app / "untracked-result.txt", "old untracked output")
    # 调用 write 完成 pipeline 此阶段的边界操作
    write(app / "venv/bin/python", "old interpreter placeholder")
    # 调用 write 完成 pipeline 此阶段的边界操作
    write(app / "venv/old-package.txt", "old dependency")
    # 调用 write 完成 pipeline 此阶段的边界操作
    write(app / "frontend/dist/index.html", "old frontend")
    # 为 pipeline 准备 state_dir 场景数据
    state_dir = tmp_path / "state"
    # 为 pipeline 准备 old_journal 场景数据
    old_journal = write(state_dir / "runs/previous/run.json", '{"phase":"failed"}')
    # 为 pipeline 准备 config 场景数据
    config = {
        "format_version": deploy.FORMAT,
        "project_dir": str(repo),
        "state_dir": str(state_dir),
        "runtime_user": pwd.getpwuid(os.geteuid()).pw_name,
        "python": str(Path(sys.executable).resolve()),
        "venv": str(app / "venv"),
        "environment_file": str(environment),
        "frontend_dist": str(app / "frontend/dist"),
        "mysql_defaults_file": str(credentials),
        "database": "pipeline",
        "api_services": ["old-api.service"],
        "poller_services": ["old-poller.service"],
        "health_url": "http://127.0.0.1:8100/health/ready",
        "frontend_health_url": "http://127.0.0.1:8080/",
    }
    # 调用 deploy.configure_split_layout 完成 pipeline 此阶段的边界操作
    deploy.configure_split_layout(config)
    # 为 pipeline 准备 config_path 场景数据
    config_path = tmp_path / "original-profile.json"
    # 调用 deploy.atomic_json 完成 pipeline 此阶段的边界操作
    deploy.atomic_json(config_path, config)
    # 为 pipeline 准备 controller 场景数据
    controller = deploy.Deployment(config, repo, target, repo / "deploy.sh", config_path=config_path)
    # 为 pipeline 准备 original_config 场景数据
    original_config = deepcopy(config)
    # 按此处筛选与映射规则准备 original_secret_bytes，限定后续处理的数据范围
    original_secret_bytes = {
        path: path.read_bytes() for path in (environment, key, certificate, credentials, config_path)
    }
    # 为 pipeline 准备 identity 场景数据
    identity = {"server_uuid": "simulated-owned-server", "database": "pipeline"}
    # 调用 deploy.atomic_json 完成 pipeline 此阶段的边界操作
    deploy.atomic_json(
        state_dir / "state.json",
        {
            "format_version": deploy.FORMAT,
            "project_dir": str(repo),
            "database_identity": identity,
            "application_version": "1.12.10",
            "application_commit": old,
            "database_version": "1.12.10",
            "schema_sha256": deploy.digest(deploy.encode({"tables": [["current-table"]]})),
            "migrations": [],
            "pending_run": None,
            "last_phase": "completed",
        },
    )
    # 为 pipeline 准备 target_structure 场景数据
    target_structure = {"tables": [["current-table"]]}
    # 为 pipeline 准备 events 场景数据
    events = []
    # 为 pipeline 准备 units 场景数据
    units = {}
    # 逐轮处理 config[索引].items、config，使 pipeline 按声明的范围推进
    for name, role in config["service_roles"].items():
        # 为 pipeline 准备 entry 场景数据
        entry = deploy.SERVICE_ENTRIES[role]
        # 为 pipeline 准备 units[name] 场景数据
        units[name] = {
            "FragmentPath": "/etc/systemd/system/" + name,
            "Id": name,
            "LoadState": "loaded",
            "ActiveState": "active",
            "MainPID": "123",
            "WorkingDirectory": str(app),
            "User": config["runtime_user"],
            "ExecStart": f"{config['venv']}/bin/python -m {entry}",
            "EnvironmentFiles": f"{environment} (ignore_errors=no)",
            "KillMode": "control-group",
        }
    # 为 pipeline 准备 enabled 场景数据
    enabled = set(units)
    # 为 pipeline 准备 failure 场景数据
    failure = {"point": None}
    # 为 pipeline 准备 database 场景数据
    database = {"structure": target_structure, "executions": [], "rows": [{"user": 71, "balance": 23}]}

    # 定义函数 unit_info，接收 name
    def unit_info(name):
        # 将 dict、units.get、name 交还调用方，作为 unit_info 的处理结果
        return dict(units.get(name, {"LoadState": "not-found"}))

    # 定义函数 systemctl，接收 action
    def systemctl(action, *names):
        # 根据 action 识别可提前完成的路径，避免继续执行后续步骤
        if action == "show":
            # 将 此分支约定的值 交还调用方，作为 systemctl 的处理结果
            return b""
        # 核对 action 满足 systemctl 的预期契约
        assert action in {"stop", "start", "disable", "enable"}, (action, names)
        # 通过 events.append 维护 systemctl 的阶段集合，使后续成员处理基于最新状态
        events.append((action, tuple(names)))
        # 逐轮处理 names，使 systemctl 按声明的范围推进
        for name in names:
            # 依据 action 区分处理路径，保证 systemctl 只执行适用分支
            if action in {"start", "stop"}:
                # 通过 units[索引].update 维护 systemctl 的阶段集合，使后续成员处理基于最新状态
                units[name].update(
                    ActiveState="active" if action == "start" else "inactive",
                    MainPID="123" if action == "start" else "0",
                )
            # 依据 action 区分处理路径，保证 systemctl 只执行适用分支
            elif action == "enable":
                # 通过 enabled.add 维护 systemctl 的阶段集合，使后续成员处理基于最新状态
                enabled.add(name)
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 通过 enabled.discard 维护 systemctl 的阶段集合，使后续成员处理基于最新状态
                enabled.discard(name)
        # 将 此分支约定的值 交还调用方，作为 systemctl 的处理结果
        return b""

    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "unit_info", unit_info)
    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "systemctl", systemctl)
    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "discover", lambda _repo: [{"name": name} for name in units])
    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(controller, "locked", nullcontext)
    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(controller, "check_lock", lambda: None)
    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(controller, "no_unmanaged_writers", lambda **kwargs: None)
    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(controller.db, "identity", lambda: identity)
    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(controller.db, "structure", lambda: database["structure"])
    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(controller.db, "fingerprint", lambda: deploy.digest(deploy.encode(database["structure"])))

    # 定义函数 sql，接收 source
    def sql(source):
        # 核对 sql 的调用或失败契约，防止仅返回成功而漏验副作用
        pytest.fail("Code-only upgrade attempted SQL execution: " + source)

    # 定义函数 execute_release，接收 source, schema
    def execute_release(source, schema):
        # 核对 execute_release 的调用或失败契约，防止仅返回成功而漏验副作用
        pytest.fail("Upgrade attempted full/seed initialization")

    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(controller.db, "sql", sql)
    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(controller.db, "execute_release", execute_release)

    # 定义函数 redis_probe，封装此处处理步骤
    def redis_probe(**kwargs):
        # 核对 kwargs.get 满足 redis_probe 的预期契约
        assert not kwargs.get("reset"), "Normal upgrade must never flush Redis"
        # 将 此分支约定的值 交还调用方，作为 redis_probe 的处理结果
        return {"run_id": "simulated-private-redis", "database": 11, "dbsize": 7}

    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(controller, "redis_probe", redis_probe)

    # 定义函数 preflight，接收 mode
    def preflight(mode, **selectors):
        # 为 preflight 准备 (baseline, retry) 场景数据
        baseline, retry = controller.retry_baseline(mode, selectors.get("retry_run"))
        # 为 preflight 准备 run_id 场景数据
        run_id = "20261024T010101Z-" + uuid4().hex[:12]
        # 为 preflight 准备 target_profile 场景数据
        target_profile = deepcopy(controller.config)
        # 将 mode、run_id、target、target_profile、baseline 交还调用方，作为 preflight 的处理结果
        return {
            "mode": mode,
            "run_id": run_id,
            "head_before": git(repo, "rev-parse", "HEAD"),
            "target_commit": target,
            "checkout_branch": "main",
            "target_configuration": target_profile,
            "target_version": "1.12.11",
            "forward_migrations": [],
            "baseline": baseline,
            "retry_run": retry["id"] if retry else None,
            "retry_skip_database": bool(retry and retry.get("database_verified")),
            "target_release": {"full_sha256": deploy.digest(b"-- current full\n")},
            "redis": redis_probe(),
            "database_identity": identity,
            "database_schema_sha256": controller.db.fingerprint(),
            "profile_file_sha256": deploy.file_digest(config_path),
            "environment_parameters": {"environment_sha256": deploy.file_digest(environment)},
            "frontend_files": controller.frontend_files(),
            "bootstrap_python": config["python"],
            "services": controller.service_snapshot(mode),
            "old_units": list(controller.units),
            "target_units": target_profile["api_services"] + target_profile["poller_services"],
            "artifact_layouts": {name: deploy.path_layout(Path(config[name])) for name in ("venv", "frontend_dist")},
        }

    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(controller, "preflight", preflight)

    # 定义函数 prepare，封装此处处理步骤
    def prepare():
        # 为 prepare 准备 runtime 场景数据
        runtime = state_dir / "runtime" / controller.run["id"]
        # 为 prepare 准备 controller.run['runtime'] 场景数据
        controller.run["runtime"] = str(runtime)
        # 调用 controller.checkpoint 完成 prepare 此阶段的边界操作
        controller.checkpoint("preparing")
        # 调用 write 完成 prepare 此阶段的边界操作
        write(controller.log, "simulated preparation diagnostic\n")
        # 用 failure 守住此处前置约束，不满足合法路径时立即拒绝继续
        if failure["point"] == "prepare":
            # 终止 prepare 此条失败路径，将异常交给调用方决定后续处理
            raise deploy.DeploymentError("simulated build failure")
        # 为 prepare 准备 source 场景数据
        source = runtime / "source"
        # 调用 deploy.extract_snapshot 完成 prepare 此阶段的边界操作
        deploy.extract_snapshot(repo, target, source, controller.user)
        # 为 prepare 准备 venv 场景数据
        venv = runtime / "venv"
        # 调用 write 完成 prepare 此阶段的边界操作
        write(venv / "bin/python", "prepared interpreter placeholder")
        # 为 prepare 准备 frontend 场景数据
        frontend = source / deploy.APP / "frontend/dist"
        # 调用 write 完成 prepare 此阶段的边界操作
        write(frontend / "index.html", "current frontend")
        # 为 prepare 准备 wheels 场景数据
        wheels = runtime / "wheels"
        # 调用 write 完成 prepare 此阶段的边界操作
        write(wheels / "requirements.txt", "simulated locked wheel")
        controller.run["wheel_lock_sha256"] = deploy.file_digest(wheels / "requirements.txt")
        # 通过 controller.run.update 维护 prepare 的阶段集合，使后续成员处理基于最新状态
        controller.run.update(
            new_venv=str(venv), new_frontend=str(frontend), wheelhouse=str(wheels), target_structure=target_structure
        )
        # 调用 controller.checkpoint 完成 prepare 此阶段的边界操作
        controller.checkpoint("prepared")

    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(controller, "prepare", prepare)
    # 为 pipeline 准备 real_command 场景数据
    real_command = deploy.command

    # 定义函数 command，接收 args
    def command(args, **kwargs):
        # 根据 args 识别可提前完成的路径，避免继续执行后续步骤
        if args[0] == "git":
            # 将 real_command、args、kwargs 交还调用方，作为 command 的处理结果
            return real_command(args, **kwargs)
        # 为 command 准备 label 场景数据
        label = kwargs["label"]
        # 通过 events.append 维护 command 的阶段集合，使后续成员处理基于最新状态
        events.append(("command", label))
        if label == "remove retired image dependency from managed venv":
            assert Path(args[0]) == app / "venv/bin/python"
            assert args[1:] == ["-I", "-m", "pip", "--require-virtualenv", "uninstall", "--yes", "Pillow"]
        if label == "create venv at configured path":
            # 核对 Path(…).is_file、Path、args 满足 command 的预期契约
            assert Path(args[0]).is_file()
            # 调用 write 完成 command 此阶段的边界操作
            write(Path(args[-1]) / "bin/python", "current interpreter placeholder")
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对 Path(…).is_file、Path、args 满足 command 的预期契约
            assert Path(args[0]).is_file(), "Application command lost its published interpreter"
            # 核对 kwargs 满足 command 的预期契约
            assert "BUSTOKEN_PROCESS_ROLE" not in kwargs["env"]
        # 将 此分支约定的值 交还调用方，作为 command 的处理结果
        return b""

    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "command", command)

    # 定义函数 install_services，封装此处处理步骤
    def install_services():
        # Explicit systemd publication adapter: real rendering, only temporary unit files.
        for name in controller.units:
            # 为 install_services 准备 text 场景数据
            text = controller.service_unit(name)
            # 调用 write 完成 install_services 此阶段的边界操作
            write(tmp_path / "systemd" / name, text)
            # 为 install_services 准备 units[name] 场景数据
            units[name] = {
                "LoadState": "loaded",
                "ActiveState": "inactive",
                "MainPID": "0",
                "WorkingDirectory": str(app),
                "ExecStart": next(line[10:] for line in text.splitlines() if line.startswith("ExecStart=")),
            }

    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(controller, "install_services", install_services)
    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        controller,
        "service_snapshot",
        lambda mode, **kwargs: {
            name: {
                "missing": False,
                "active": unit_info(name)["ActiveState"] == "active",
                "fingerprint": deploy.digest(deploy.encode(unit_info(name))),
            }
            for name in controller.units
        },
    )
    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(controller, "validate_worker_job_coverage", lambda *args: None)
    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        deploy,
        "ready",
        lambda url, expected, **kwargs: events.append(("http-ready", url, kwargs["expected_role"])) or True,
    )

    # 定义函数 verify_frontend，封装此处处理步骤
    def verify_frontend():
        # 核对 BinOp.read_text、app 满足 verify_frontend 的预期契约
        assert (app / "frontend/dist/index.html").read_text() == "current frontend"

    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(controller, "verify_frontend", verify_frontend)
    # 将 SimpleNamespace、controller、repo、app、target 交还调用方，作为 pipeline 的处理结果
    return SimpleNamespace(
        controller=controller,
        repo=repo,
        app=app,
        target=target,
        old=old,
        events=events,
        enabled=enabled,
        units=units,
        failure=failure,
        original_state=controller.state(),
        database=database,
        config=original_config,
        config_path=config_path,
        environment=environment,
        secrets=original_secret_bytes,
        log=log,
        scratch=scratch,
        old_journal=old_journal,
    )


# 定义函数 assert_preserved，接收 case
def assert_preserved(case):
    # 逐轮处理 case.secrets.items，使 assert_preserved 按声明的范围推进
    for path, original in case.secrets.items():
        # 核对 original、path.read_bytes 满足 assert_preserved 的预期契约
        assert path.read_bytes() == original
    # 核对 case.log.read_text 满足 assert_preserved 的预期契约
    assert case.log.read_text() == "old application log"
    # 核对 case.scratch.read_text 满足 assert_preserved 的预期契约
    assert case.scratch.read_text() == "old untracked output"
    # 核对 case.old_journal.read_text 满足 assert_preserved 的预期契约
    assert case.old_journal.read_text() == '{"phase":"failed"}'
    # 核对 case.database 满足 assert_preserved 的预期契约
    assert case.database["rows"] == [{"user": 71, "balance": 23}]
    # 核对 case.database 满足 assert_preserved 的预期契约
    assert case.database["executions"] == []


# 验证 forward_code_upgrade_preserves_data_logs_keys_and_checks_all_roles 场景，使用独立测试输入和断言
def test_forward_code_upgrade_preserves_data_logs_keys_and_checks_all_roles(pipeline):
    pipeline.controller.apply()
    commands = [event[1] for event in pipeline.events if event[0] == "command"]
    assert (
        commands.index("update original Python environment")
        < commands.index("remove retired image dependency from managed venv")
        < commands.index("verify installed image codecs")
    )
    # 为 forward_code_upgrade_preserves_data_logs_keys_and_checks_all_roles 准备 case 场景数据
    case = pipeline
    # 核对 forward_code_upgrade_preserves_data_logs_keys_and_checks_all_roles 的调用或失败契约，防止仅返回成功而漏验副作用
    assert_preserved(case)
    # 核对 case.target、git、case.repo 满足 forward_code_upgrade_preserves_data_logs_keys_and_checks_all_roles 的预期契约
    assert git(case.repo, "rev-parse", "HEAD") == case.target
    # 核对 BinOp.read_text、case.app 满足 forward_code_upgrade_preserves_data_logs_keys_and_checks_all_roles 的预期契约
    assert (case.app / "application.txt").read_text() == "current source"
    # 核对 BinOp.exists、case.app 满足 forward_code_upgrade_preserves_data_logs_keys_and_checks_all_roles 的预期契约
    assert not (case.app / "removed-source.txt").exists()
    # 核对 case.controller.run 满足 forward_code_upgrade_preserves_data_logs_keys_and_checks_all_roles 的预期契约
    assert case.controller.run["phase"] == "completed"
    # 为 forward_code_upgrade_preserves_data_logs_keys_and_checks_all_roles 准备 state 场景数据
    state = case.controller.state()
    # 核对 state 满足 forward_code_upgrade_preserves_data_logs_keys_and_checks_all_roles 的预期契约
    assert state["application_version"] == state["database_version"] == "1.12.11"
    # 核对 case.target、state 满足 forward_code_upgrade_preserves_data_logs_keys_and_checks_all_roles 的预期契约
    assert state["application_commit"] == case.target and state["pending_run"] is None
    # 核对 event、case.events 满足 forward_code_upgrade_preserves_data_logs_keys_and_checks_all_roles 的预期契约
    assert {event[2] for event in case.events if event[0] == "http-ready"} == {"management", "gateway", "audit"}
    # 核对 all、name、case.controller.units、case.units 满足 forward_code_upgrade_preserves_data_logs_keys_and_checks_all_role…
    assert all(case.units[name]["ActiveState"] == "active" for name in case.controller.units)
    # 核对 any、event、case.events 满足 forward_code_upgrade_preserves_data_logs_keys_and_checks_all_roles 的预期契约
    assert not any(event[0] in {"drop", "redis-reset"} for event in case.events)


# 验证 upgrade_build_failure_keeps_running_application_and_all_original_data 场景，使用独立测试输入和断言
def test_upgrade_build_failure_keeps_running_application_and_all_original_data(pipeline):
    # 为 upgrade_build_failure_keeps_running_application_and_all_original_data 准备 pipeline.failure['point'] 场景数据
    pipeline.failure["point"] = "prepare"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 upgrade_build_failure_keeps_running_application_and_all_original_data 通过
    with pytest.raises(deploy.DeploymentError, match="build failure"):
        # 调用 pipeline.controller.apply 完成 test_upgrade_build_failure_keeps_running_application_and_all_original_data 此阶…
        pipeline.controller.apply("upgrade")
    # 核对 upgrade_build_failure_keeps_running_application_and_all_original_data 的调用或失败契约，防止仅返回成功而漏验副作用
    assert_preserved(pipeline)
    # 核对 pipeline.old、git、pipeline.repo 满足 upgrade_build_failure_keeps_running_application_and_all_original_data 的预期契约
    assert git(pipeline.repo, "rev-parse", "HEAD") == pipeline.old
    # 核对 all、row、pipeline.units.values 满足 upgrade_build_failure_keeps_running_application_and_all_original_data 的预期契约
    assert all(row["ActiveState"] == "active" for row in pipeline.units.values())
    # 核对 pipeline.database 满足 upgrade_build_failure_keeps_running_application_and_all_original_data 的预期契约
    assert pipeline.database["executions"] == []
    # 核对 pipeline.controller.run 满足 upgrade_build_failure_keeps_running_application_and_all_original_data 的预期契约
    assert pipeline.controller.run["phase"] == "failed"
    # 核对 pipeline.controller.run 满足 upgrade_build_failure_keeps_running_application_and_all_original_data 的预期契约
    assert not pipeline.controller.run["database_changed"]


# 验证 upgrade_health_failure_never_resets_or_replays_database 场景，使用独立测试输入和断言
def test_upgrade_health_failure_never_resets_or_replays_database(pipeline, monkeypatch):
    # 为 upgrade_health_failure_never_resets_or_replays_database 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(pipeline.controller, "http_ready", lambda version: False)
    # 为 upgrade_health_failure_never_resets_or_replays_database 准备 pipeline.controller.config['health_timeout'] 场景数据
    pipeline.controller.config["health_timeout"] = 0
    # The reviewed target profile inherits the zero timeout from this fixture.
    with pytest.raises(deploy.DeploymentError, match="readiness"):
        # 调用 pipeline.controller.apply 完成 test_upgrade_health_failure_never_resets_or_replays_database 此阶段的边界操作
        pipeline.controller.apply("upgrade")
    # 核对 upgrade_health_failure_never_resets_or_replays_database 的调用或失败契约，防止仅返回成功而漏验副作用
    assert_preserved(pipeline)
    # 核对 pipeline.controller.run 满足 upgrade_health_failure_never_resets_or_replays_database 的预期契约
    assert pipeline.controller.run["phase"] == "failed"
    # 核对 pipeline.controller.run.get 满足 upgrade_health_failure_never_resets_or_replays_database 的预期契约
    assert not pipeline.controller.run.get("completed_at")
    # 核对 any、event、pipeline.events 满足 upgrade_health_failure_never_resets_or_replays_database 的预期契约
    assert not any(event[0] == "enable" for event in pipeline.events)


# 验证 preparation_failure_allows_new_safe_run_and_preserves_failed_journal 场景，使用独立测试输入和断言
def test_preparation_failure_allows_new_safe_run_and_preserves_failed_journal(pipeline):
    # 为 preparation_failure_allows_new_safe_run_and_preserves_failed_journal 准备 pipeline.failure['point'] 场景数据
    pipeline.failure["point"] = "prepare"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 preparation_failure_allows_new_safe_run_and_preserves_failed_journal 通过
    with pytest.raises(deploy.DeploymentError, match="build failure"):
        # 调用 pipeline.controller.apply 完成 test_preparation_failure_allows_new_safe_run_and_preserves_failed_journal 此阶段…
        pipeline.controller.apply()
    # 为 preparation_failure_allows_new_safe_run_and_preserves_failed_journal 准备 failed 场景数据
    failed = pipeline.controller.run_dir
    # 保存 original_journal 的本次读取快照，后续校验以同一份输入为准
    original_journal = (failed / "run.json").read_bytes()
    # 为 preparation_failure_allows_new_safe_run_and_preserves_failed_journal 准备 (baseline, retry) 场景数据
    baseline, retry = pipeline.controller.retry_baseline("upgrade", None)
    # 核对 baseline、pipeline.original_state、retry 满足 preparation_failure_allows_new_safe_run_and_preserves_failed_journal…
    assert baseline == pipeline.original_state and retry is None
    # 为 preparation_failure_allows_new_safe_run_and_preserves_failed_journal 准备 pipeline.failure['point'] 场景数据
    pipeline.failure["point"] = None
    # 调用 pipeline.controller.apply 完成 test_preparation_failure_allows_new_safe_run_and_preserves_failed_journal 此阶段的边界操作
    pipeline.controller.apply()
    # 核对 pipeline.controller.run_dir、failed 满足 preparation_failure_allows_new_safe_run_and_preserves_failed_journal 的预期…
    assert pipeline.controller.run_dir != failed
    # 核对 original_journal、BinOp.read_bytes、failed 满足 preparation_failure_allows_new_safe_run_and_preserves_failed_journ…
    assert (failed / "run.json").read_bytes() == original_journal
    # 核对 pipeline.controller.state 满足 preparation_failure_allows_new_safe_run_and_preserves_failed_journal 的预期契约
    assert pipeline.controller.state()["pending_run"] is None
    # 核对 preparation_failure_allows_new_safe_run_and_preserves_failed_journal 的调用或失败契约，防止仅返回成功而漏验副作用
    assert_preserved(pipeline)


# 定义函数 fail_health，接收 case, monkeypatch
def fail_health(case, monkeypatch):
    # 为 fail_health 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(case.controller, "http_ready", lambda version: False)
    # 为 fail_health 准备 case.controller.config['health_timeout'] 场景数据
    case.controller.config["health_timeout"] = 0
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 fail_health 通过
    with pytest.raises(deploy.DeploymentError, match="readiness"):
        # 调用 case.controller.apply 完成 fail_health 此阶段的边界操作
        case.controller.apply()
    # 核对 case.controller.run 满足 fail_health 的预期契约
    assert case.controller.run["database_verified"] is True
    # 将 case.controller.run_dir、case.controller.run 交还调用方，作为 fail_health 的处理结果
    return case.controller.run_dir, case.controller.run["id"]


# 验证 verified_health_failure_requires_exact_retry_and_never_replays_sql 场景，使用独立测试输入和断言
def test_verified_health_failure_requires_exact_retry_and_never_replays_sql(pipeline, monkeypatch):
    # 为 verified_health_failure_requires_exact_retry_and_never_replays_sql 准备 (failed, identifier) 场景数据
    failed, identifier = fail_health(pipeline, monkeypatch)
    # 保存 original_journal 的本次读取快照，后续校验以同一份输入为准
    original_journal = (failed / "run.json").read_bytes()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 verified_health_failure_requires_exact_retry_and_never_replays_sql 通过
    with pytest.raises(deploy.DeploymentError, match="explicit --retry-run"):
        # 调用 pipeline.controller.apply 完成 test_verified_health_failure_requires_exact_retry_and_never_replays_sql 此阶段的边…
        pipeline.controller.apply()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 verified_health_failure_requires_exact_retry_and_never_replays_sql 通过
    with pytest.raises(deploy.DeploymentError):
        # 调用 pipeline.controller.apply 完成 test_verified_health_failure_requires_exact_retry_and_never_replays_sql 此阶段的边…
        pipeline.controller.apply(retry_run="different-run")
    # 为 verified_health_failure_requires_exact_retry_and_never_replays_sql 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(pipeline.controller, "http_ready", lambda version: True)
    # 为 verified_health_failure_requires_exact_retry_and_never_replays_sql 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        pipeline.controller, "install_database", lambda: pytest.fail("Verified retry replayed SQL stage")
    )
    # 为 verified_health_failure_requires_exact_retry_and_never_replays_sql 准备 pipeline.controller.config['health_timeou…
    pipeline.controller.config["health_timeout"] = 1
    # 调用 pipeline.controller.apply 完成 test_verified_health_failure_requires_exact_retry_and_never_replays_sql 此阶段的边界操作
    pipeline.controller.apply(retry_run=identifier)
    # 核对 pipeline.controller.run 满足 verified_health_failure_requires_exact_retry_and_never_replays_sql 的预期契约
    assert pipeline.controller.run["phase"] == "completed"
    # 核对 identifier、pipeline.controller.run 满足 verified_health_failure_requires_exact_retry_and_never_replays_sql 的预期契约
    assert pipeline.controller.run["plan"]["retry_run"] == identifier
    # 核对 pipeline.controller.run_dir、failed 满足 verified_health_failure_requires_exact_retry_and_never_replays_sql 的预期契约
    assert pipeline.controller.run_dir != failed
    # 核对 original_journal、BinOp.read_bytes、failed 满足 verified_health_failure_requires_exact_retry_and_never_replays_sql…
    assert (failed / "run.json").read_bytes() == original_journal
    # 核对 verified_health_failure_requires_exact_retry_and_never_replays_sql 的调用或失败契约，防止仅返回成功而漏验副作用
    assert_preserved(pipeline)


# 验证 retry_rejects_uncertain_or_changed_publication_before_new_journal 场景，使用独立测试输入和断言
@pytest.mark.parametrize("damage", ["target", "partial_sql", "profile", "environment", "wrong_id"])
def test_retry_rejects_uncertain_or_changed_publication_before_new_journal(pipeline, monkeypatch, damage):
    # 为 retry_rejects_uncertain_or_changed_publication_before_new_journal 准备 (failed, identifier) 场景数据
    failed, identifier = fail_health(pipeline, monkeypatch)
    # 依据 damage 区分处理路径，保证 test_retry_rejects_uncertain_or_changed_publication_before_new_journal 只执行适用分支
    if damage == "target":
        # 为 retry_rejects_uncertain_or_changed_publication_before_new_journal 准备 pipeline.controller.revision 场景数据
        pipeline.controller.revision = "f" * 40
    # 依据 damage 区分处理路径，保证 test_retry_rejects_uncertain_or_changed_publication_before_new_journal 只执行适用分支
    elif damage == "partial_sql":
        # 恢复 journal 的结构化输入，后续逻辑只处理解析后的数据形状
        journal = json.loads((failed / "run.json").read_text())
        # 通过 journal.update 维护 test_retry_rejects_uncertain_or_changed_publication_before_new_journal 的阶段集合，使后续成员处理基于最新…
        journal.update(database_verified=False, database_changed=True)
        # 调用 deploy.atomic_json 完成 test_retry_rejects_uncertain_or_changed_publication_before_new_journal 此阶段的边界操作
        deploy.atomic_json(failed / "run.json", journal)
    # 依据 damage 区分处理路径，保证 test_retry_rejects_uncertain_or_changed_publication_before_new_journal 只执行适用分支
    elif damage == "profile":
        # 通过 pipeline.config_path.write_bytes 交付 test_retry_rejects_uncertain_or_changed_publication_before_new_journal…
        pipeline.config_path.write_bytes(pipeline.config_path.read_bytes() + b"\n")
    # 依据 damage 区分处理路径，保证 test_retry_rejects_uncertain_or_changed_publication_before_new_journal 只执行适用分支
    elif damage == "environment":
        # 通过 pipeline.environment.write_bytes 交付 test_retry_rejects_uncertain_or_changed_publication_before_new_journal…
        pipeline.environment.write_bytes(pipeline.environment.read_bytes() + b"# edited\n")
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 retry_rejects_uncertain_or_changed_publication_before_new_journal 准备 identifier 场景数据
        identifier = "not-pending"
    # 按此处筛选与映射规则准备 before，限定后续处理的数据范围
    before = {path.name for path in failed.parent.iterdir()}
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 retry_rejects_uncertain_or_changed_publication_before_new_journal 通过
    with pytest.raises(deploy.DeploymentError):
        # 调用 pipeline.controller.apply 完成 test_retry_rejects_uncertain_or_changed_publication_before_new_journal 此阶段的边界…
        pipeline.controller.apply(retry_run=identifier)
    # 核对 before、path.name、failed.parent.iterdir 满足 retry_rejects_uncertain_or_changed_publication_before_new_journal 的预…
    assert {path.name for path in failed.parent.iterdir()} == before
    # 核对 pipeline.database 满足 retry_rejects_uncertain_or_changed_publication_before_new_journal 的预期契约
    assert pipeline.database["executions"] == []


# 验证 git_publication_refuses_target_overwriting_private_environment 场景，使用独立测试输入和断言
def test_git_publication_refuses_target_overwriting_private_environment(pipeline):
    # 保存 original 的本次读取快照，后续校验以同一份输入为准
    original = pipeline.environment.read_bytes()
    # 通过 pipeline.environment.write_text 交付 test_git_publication_refuses_target_overwriting_private_environment 的输出，使调用…
    pipeline.environment.write_text("SECRET_KEY=unreviewed-target-value\n")
    # 调用 git 完成 test_git_publication_refuses_target_overwriting_private_environment 此阶段的边界操作
    git(pipeline.repo, "add", "-f", str(pipeline.environment.relative_to(pipeline.repo)))
    # 调用 git 完成 test_git_publication_refuses_target_overwriting_private_environment 此阶段的边界操作
    git(pipeline.repo, "commit", "-m", "unacceptable tracked private environment")
    # 为 git_publication_refuses_target_overwriting_private_environment 准备 target 场景数据
    target = git(pipeline.repo, "rev-parse", "HEAD")
    # 调用 git 完成 test_git_publication_refuses_target_overwriting_private_environment 此阶段的边界操作
    git(pipeline.repo, "reset", "--hard", pipeline.old)
    # 通过 pipeline.environment.write_bytes 交付 test_git_publication_refuses_target_overwriting_private_environment 的输出，使调…
    pipeline.environment.write_bytes(original)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 git_publication_refuses_target_overwriting_private_environment 通过
    with pytest.raises(deploy.DeploymentError, match="protected private path"):
        # 调用 deploy.publication_boundaries 完成 test_git_publication_refuses_target_overwriting_private_environment 此阶段的边…
        deploy.publication_boundaries(pipeline.controller.config, pipeline.repo, target, pipeline.config_path)
    # 核对 original、pipeline.environment.read_bytes 满足 git_publication_refuses_target_overwriting_private_environment 的预期…
    assert pipeline.environment.read_bytes() == original
    # 核对 pipeline.old、git、pipeline.repo 满足 git_publication_refuses_target_overwriting_private_environment 的预期契约
    assert git(pipeline.repo, "rev-parse", "HEAD") == pipeline.old


# 验证 failure_after_stopping_before_sql_requires_explicit_retry_then_runs_sql_stage_once 场景，使用独立测试输入和断言
def test_failure_after_stopping_before_sql_requires_explicit_retry_then_runs_sql_stage_once(pipeline, monkeypatch):
    # 为 failure_after_stopping_before_sql_requires_explicit_retry_then_runs_sql_stage_once 准备 real_stop 场景数据
    real_stop = pipeline.controller.stop

    # 定义函数 stop_then_fail，封装此处处理步骤
    def stop_then_fail():
        # 调用 real_stop 完成 stop_then_fail 此阶段的边界操作
        real_stop()
        # 终止 stop_then_fail 此条失败路径，将异常交给调用方决定后续处理
        raise deploy.DeploymentError("controlled stop-stage failure")

    # 为 failure_after_stopping_before_sql_requires_explicit_retry_then_runs_sql_stage_once 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(pipeline.controller, "stop", stop_then_fail)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 failure_after_stopping_before_sql_requires_explicit_retry_then_runs_sql_stage_once 通过
    with pytest.raises(deploy.DeploymentError, match="stop-stage"):
        # 调用 pipeline.controller.apply 完成 test_failure_after_stopping_before_sql_requires_explicit_retry_then_runs_sql_…
        pipeline.controller.apply()
    # 为 failure_after_stopping_before_sql_requires_explicit_retry_then_runs_sql_stage_once 准备 identifier 场景数据
    identifier = pipeline.controller.run["id"]
    # 核对 pipeline.controller.run 满足 failure_after_stopping_before_sql_requires_explicit_retry_then_runs_sql_stage_once …
    assert pipeline.controller.run["services_touched"] is True
    # 核对 pipeline.controller.run 满足 failure_after_stopping_before_sql_requires_explicit_retry_then_runs_sql_stage_once …
    assert pipeline.controller.run["database_changed"] is False
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 failure_after_stopping_before_sql_requires_explicit_retry_then_runs_sql_stage_once 通过
    with pytest.raises(deploy.DeploymentError, match="explicit --retry-run"):
        # 调用 pipeline.controller.apply 完成 test_failure_after_stopping_before_sql_requires_explicit_retry_then_runs_sql_…
        pipeline.controller.apply()
    # 为 failure_after_stopping_before_sql_requires_explicit_retry_then_runs_sql_stage_once 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(pipeline.controller, "stop", real_stop)
    # 为 failure_after_stopping_before_sql_requires_explicit_retry_then_runs_sql_stage_once 准备 real_database 场景数据
    real_database = pipeline.controller.install_database
    # 为 failure_after_stopping_before_sql_requires_explicit_retry_then_runs_sql_stage_once 准备 calls 场景数据
    calls = []

    # 定义函数 database_once，封装此处处理步骤
    def database_once():
        # 通过 calls.append 维护 database_once 的阶段集合，使后续成员处理基于最新状态
        calls.append(True)
        # 调用 real_database 完成 database_once 此阶段的边界操作
        real_database()

    # 为 failure_after_stopping_before_sql_requires_explicit_retry_then_runs_sql_stage_once 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(pipeline.controller, "install_database", database_once)
    # 调用 pipeline.controller.apply 完成 test_failure_after_stopping_before_sql_requires_explicit_retry_then_runs_sql_stag…
    pipeline.controller.apply(retry_run=identifier)
    # 核对 calls 满足 failure_after_stopping_before_sql_requires_explicit_retry_then_runs_sql_stage_once 的预期契约
    assert calls == [True]
    # 核对 pipeline.controller.run 满足 failure_after_stopping_before_sql_requires_explicit_retry_then_runs_sql_stage_once …
    assert pipeline.controller.run["phase"] == "completed"
    # 核对 pipeline.controller.run 满足 failure_after_stopping_before_sql_requires_explicit_retry_then_runs_sql_stage_once …
    assert not pipeline.controller.run["plan"]["retry_skip_database"]
    # 核对 failure_after_stopping_before_sql_requires_explicit_retry_then_runs_sql_stage_once 的调用或失败契约，防止仅返回成功而漏验副作用
    assert_preserved(pipeline)


# 验证 real_retry_preflight_rejects_server_schema_or_checkout_drift 场景，使用独立测试输入和断言
@pytest.mark.parametrize("drift", ["database_identity", "schema", "checkout"])
def test_real_retry_preflight_rejects_server_schema_or_checkout_drift(pipeline, monkeypatch, drift):
    # 为 real_retry_preflight_rejects_server_schema_or_checkout_drift 准备 (failed, identifier) 场景数据
    failed, identifier = fail_health(pipeline, monkeypatch)
    # 为 real_retry_preflight_rejects_server_schema_or_checkout_drift 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(pipeline.controller, "preflight", deploy.Deployment.preflight.__get__(pipeline.controller))
    monkeypatch.setattr(pipeline.controller, "clean_checkout", lambda: None)  # Retained fixture output is unrelated.
    # 为 real_retry_preflight_rejects_server_schema_or_checkout_drift 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy.shutil, "which", lambda name: "/usr/bin/" + name)
    # 为 real_retry_preflight_rejects_server_schema_or_checkout_drift 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "current_release", lambda *args: {"version": "1.12.11"})
    # 依据 drift 区分处理路径，保证 test_real_retry_preflight_rejects_server_schema_or_checkout_drift 只执行适用分支
    if drift == "database_identity":
        # 为 real_retry_preflight_rejects_server_schema_or_checkout_drift 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(
            pipeline.controller.db, "identity", lambda: {"server_uuid": "different", "database": "pipeline"}
        )
    # 依据 drift 区分处理路径，保证 test_real_retry_preflight_rejects_server_schema_or_checkout_drift 只执行适用分支
    elif drift == "schema":
        # 为 real_retry_preflight_rejects_server_schema_or_checkout_drift 准备 pipeline.database['structure'] 场景数据
        pipeline.database["structure"] = {"tables": [["unreviewed-table"]]}
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 调用 git 完成 test_real_retry_preflight_rejects_server_schema_or_checkout_drift 此阶段的边界操作
        git(pipeline.repo, "commit", "--allow-empty", "-m", "unreviewed checkout")
    # 按此处筛选与映射规则准备 journals，限定后续处理的数据范围
    journals = {path.name for path in failed.parent.iterdir()}
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 real_retry_preflight_rejects_server_schema_or_checkout_drift 通过
    with pytest.raises(deploy.DeploymentError):
        # 调用 pipeline.controller.preflight 完成 test_real_retry_preflight_rejects_server_schema_or_checkout_drift 此阶段的边界操作
        pipeline.controller.preflight("upgrade", retry_run=identifier)
    # 核对 journals、path.name、failed.parent.iterdir 满足 real_retry_preflight_rejects_server_schema_or_checkout_drift 的预期契约
    assert {path.name for path in failed.parent.iterdir()} == journals
    # 核对 pipeline.database 满足 real_retry_preflight_rejects_server_schema_or_checkout_drift 的预期契约
    assert pipeline.database["executions"] == []


# 验证 preflight_private_static_material_refuses_before_host_checks_or_mutation 场景，使用独立测试输入和断言
def test_preflight_private_static_material_refuses_before_host_checks_or_mutation(pipeline, monkeypatch):
    # 为 preflight_private_static_material_refuses_before_host_checks_or_mutation 准备 secret 场景数据
    secret = write(pipeline.app / "frontend/dist/private.key", "preserved-private-material")
    # 为 preflight_private_static_material_refuses_before_host_checks_or_mutation 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(pipeline.controller, "preflight", deploy.Deployment.preflight.__get__(pipeline.controller))
    # 为 preflight_private_static_material_refuses_before_host_checks_or_mutation 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        pipeline.controller, "check_version_metadata", lambda: pytest.fail("private static material passed early gate")
    )
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 preflight_private_static_material_refuses_before_host_checks_or_mutation 通过
    with pytest.raises(deploy.DeploymentError, match="Private/certificate"):
        # 调用 pipeline.controller.preflight 完成 test_preflight_private_static_material_refuses_before_host_checks_or_muta…
        pipeline.controller.preflight()
    # 核对 secret.read_text 满足 preflight_private_static_material_refuses_before_host_checks_or_mutation 的预期契约
    assert secret.read_text() == "preserved-private-material"
    # 核对 pipeline.events、pipeline.database 满足 preflight_private_static_material_refuses_before_host_checks_or_mutation …
    assert pipeline.events == [] and pipeline.database["executions"] == []
    # 核对 pipeline.old、git、pipeline.repo 满足 preflight_private_static_material_refuses_before_host_checks_or_mutation 的预期…
    assert git(pipeline.repo, "rev-parse", "HEAD") == pipeline.old


# 验证 git_publication_cannot_replace_intermediate_symlink_of_private_reference 场景，使用独立测试输入和断言
def test_git_publication_cannot_replace_intermediate_symlink_of_private_reference(pipeline):
    # 为 git_publication_cannot_replace_intermediate_symlink_of_private_reference 准备 material 场景数据
    material = write(pipeline.repo.parent / "private-material/token", "preserved-extensionless-secret")
    # 为 git_publication_cannot_replace_intermediate_symlink_of_private_reference 准备 directory 场景数据
    directory = pipeline.app / "dirlink"
    # 调用 directory.symlink_to 完成 test_git_publication_cannot_replace_intermediate_symlink_of_private_reference 此阶段的边界操作
    directory.symlink_to(material.parent, target_is_directory=True)
    # 为 git_publication_cannot_replace_intermediate_symlink_of_private_reference 准备 reference 场景数据
    reference = pipeline.app / "private.key"
    # 调用 reference.symlink_to 完成 test_git_publication_cannot_replace_intermediate_symlink_of_private_reference 此阶段的边界操作
    reference.symlink_to("dirlink/token")
    # 把资源使用限定在 pipeline.environment.open('a') 内，退出时交还上下文管理器收尾
    with pipeline.environment.open("a") as environment:
        # 通过 environment.write 交付 test_git_publication_cannot_replace_intermediate_symlink_of_private_reference 的输出，使调用…
        environment.write("PRIVATE_KEY_FILE=private.key\n")
    # 为 git_publication_cannot_replace_intermediate_symlink_of_private_reference 准备 relative 场景数据
    relative = str(directory.relative_to(pipeline.repo))
    # 调用 git 完成 test_git_publication_cannot_replace_intermediate_symlink_of_private_reference 此阶段的边界操作
    git(pipeline.repo, "add", relative)
    # 调用 git 完成 test_git_publication_cannot_replace_intermediate_symlink_of_private_reference 此阶段的边界操作
    git(pipeline.repo, "commit", "-m", "existing private directory link")
    # 为 git_publication_cannot_replace_intermediate_symlink_of_private_reference 准备 before 场景数据
    before = git(pipeline.repo, "rev-parse", "HEAD")
    # 调用 directory.unlink 完成 test_git_publication_cannot_replace_intermediate_symlink_of_private_reference 此阶段的边界操作
    directory.unlink()
    # 通过 directory.write_text 交付 test_git_publication_cannot_replace_intermediate_symlink_of_private_reference 的输出，使调用方…
    directory.write_text("replacement build content")
    # 调用 git 完成 test_git_publication_cannot_replace_intermediate_symlink_of_private_reference 此阶段的边界操作
    git(pipeline.repo, "add", relative)
    # 调用 git 完成 test_git_publication_cannot_replace_intermediate_symlink_of_private_reference 此阶段的边界操作
    git(pipeline.repo, "commit", "-m", "unsafe directory link replacement")
    # 为 git_publication_cannot_replace_intermediate_symlink_of_private_reference 准备 target 场景数据
    target = git(pipeline.repo, "rev-parse", "HEAD")
    # 调用 git 完成 test_git_publication_cannot_replace_intermediate_symlink_of_private_reference 此阶段的边界操作
    git(pipeline.repo, "reset", "--hard", before)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 git_publication_cannot_replace_intermediate_symlink_of_private_reference 通过
    with pytest.raises(deploy.DeploymentError, match="protected private path"):
        # 调用 deploy.publication_boundaries 完成 test_git_publication_cannot_replace_intermediate_symlink_of_private_refer…
        deploy.publication_boundaries(pipeline.controller.config, pipeline.repo, target, pipeline.config_path)
    # 核对 directory.is_symlink、material、reference.resolve 满足 git_publication_cannot_replace_intermediate_symlink_of_priv…
    assert directory.is_symlink() and reference.resolve() == material
    # 核对 material.read_text 满足 git_publication_cannot_replace_intermediate_symlink_of_private_reference 的预期契约
    assert material.read_text() == "preserved-extensionless-secret"
    # 核对 before、git、pipeline.repo 满足 git_publication_cannot_replace_intermediate_symlink_of_private_reference 的预期契约
    assert git(pipeline.repo, "rev-parse", "HEAD") == before
