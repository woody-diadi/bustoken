"""Real rebuild orchestration/filesystem with explicit host-service/build adapters.

Git, cleanup planning/execution, journals, token cutoff and artifact publication
are real. Host preflight, build products, systemd, HTTP and SQL/Redis transports
are simulated; this is not a claim of systemd/container acceptance. The separate
owned-service integration suite exercises the actual MySQL/Redis transports.
"""

# 装配 nullcontext 依赖，使 test_reset_beta_pipeline 使用标准接口完成其职责
from contextlib import nullcontext

# 装配 deepcopy 依赖，使 test_reset_beta_pipeline 使用标准接口完成其职责
from copy import deepcopy

# 装配 json 依赖，使 test_reset_beta_pipeline 使用标准接口完成其职责
import json

# 装配 os 依赖，使 test_reset_beta_pipeline 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_reset_beta_pipeline 使用标准接口完成其职责
from pathlib import Path

# 装配 pwd 依赖，使 test_reset_beta_pipeline 使用标准接口完成其职责
import pwd

# 装配 subprocess 依赖，使 test_reset_beta_pipeline 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 test_reset_beta_pipeline 使用标准接口完成其职责
import sys

# 装配 SimpleNamespace 依赖，使 test_reset_beta_pipeline 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 uuid4 依赖，使 test_reset_beta_pipeline 使用标准接口完成其职责
from uuid import uuid4

# 装配 pytest 依赖，使 test_reset_beta_pipeline 使用标准接口完成其职责
import pytest

# 装配 common 依赖，使 test_reset_beta_pipeline 使用标准接口完成其职责
from tools import linux_deploy as common

# 装配 deploy 依赖，使 test_reset_beta_pipeline 使用标准接口完成其职责
from tools import reset_beta as deploy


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
    # 定义函数 patch，接收 name, value
    def patch(name, value):
        # 依据 hasattr、deploy、name 区分处理路径，保证 patch 只执行适用分支
        if hasattr(deploy, name):
            # 为 patch 替换此处依赖，使测试输入和外部副作用可控
            monkeypatch.setattr(deploy, name, value)
        # 依据 hasattr、common、name 区分处理路径，保证 patch 只执行适用分支
        if hasattr(common, name):
            # 为 patch 替换此处依赖，使测试输入和外部副作用可控
            monkeypatch.setattr(common, name, value)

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
    git(repo, "commit", "-m", "old application")
    # 为 pipeline 准备 old 场景数据
    old = git(repo, "rev-parse", "HEAD")
    # 通过 BinOp.write_text 交付 pipeline 的输出，使调用方或后续步骤取得结果
    (app / "application.txt").write_text("current source")
    # 调用 BinOp.unlink 完成 pipeline 此阶段的边界操作
    (app / "removed-source.txt").unlink()
    # 调用 git 完成 pipeline 此阶段的边界操作
    git(repo, "add", "-A")
    # 调用 git 完成 pipeline 此阶段的边界操作
    git(repo, "commit", "-m", "current application")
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
    # 为 pipeline 准备 config_path 场景数据
    config_path = tmp_path / "original-profile.json"
    # 调用 deploy.atomic_json 完成 pipeline 此阶段的边界操作
    deploy.atomic_json(config_path, config)
    # 为 pipeline 准备 controller 场景数据
    controller = deploy.ResetDeployment(config, repo, target, repo / "deploy.sh", config_path=config_path)
    # 为 pipeline 准备 original_config 场景数据
    original_config = deepcopy(config)
    # 按此处筛选与映射规则准备 original_secret_bytes，限定后续处理的数据范围
    original_secret_bytes = {path: path.read_bytes() for path in (environment, key, certificate, credentials)}
    # 为 pipeline 准备 identity 场景数据
    identity = {"server_uuid": "simulated-owned-server", "database": "pipeline"}
    # 调用 deploy.atomic_json 完成 pipeline 此阶段的边界操作
    deploy.atomic_json(
        state_dir / "state.json",
        {
            "format_version": deploy.FORMAT,
            "project_dir": str(repo),
            "database_identity": identity,
            "application_version": "1.12.8",
            "pending_run": "previous",
            "last_phase": "failed",
        },
    )
    # 为 pipeline 准备 target_structure 场景数据
    target_structure = {"tables": [["current-table"]]}
    # 为 pipeline 准备 events 场景数据
    events = []
    # 为 pipeline 准备 units 场景数据
    units = {}
    # 逐轮处理 此处限定的输入，使 pipeline 按声明的范围推进
    for name, entry in (("old-api.service", "app.main:app"), ("old-poller.service", "app.poller")):
        # 为 pipeline 准备 units[name] 场景数据
        units[name] = {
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
    database = {"structure": {"tables": [["old-table"]]}, "executions": []}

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

    # 调用 patch 完成 pipeline 此阶段的边界操作
    patch("unit_info", unit_info)
    # 调用 patch 完成 pipeline 此阶段的边界操作
    patch("systemctl", systemctl)
    # 调用 patch 完成 pipeline 此阶段的边界操作
    patch("discover", lambda _repo: [{"name": name} for name in units])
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
        # 核对 source 满足 sql 的预期契约
        assert source == "DROP DATABASE IF EXISTS `pipeline`"
        # 核对 enabled、all、row、units.values 满足 sql 的预期契约
        assert not enabled and all(row["ActiveState"] == "inactive" for row in units.values())
        # 核对 log.exists、scratch.exists 满足 sql 的预期契约
        assert not log.exists() and not scratch.exists()
        # 核对 controller.run_dir.joinpath(…).exists、controller.run_dir.joinpath 满足 sql 的预期契约
        assert controller.run_dir.joinpath("run.json").exists()
        # 核对 controller.log.read_text 满足 sql 的预期契约
        assert controller.log.read_text() == "simulated preparation diagnostic\n"
        # 通过 events.append 维护 sql 的阶段集合，使后续成员处理基于最新状态
        events.append(("drop",))
        # 为 sql 准备 database['structure'] 场景数据
        database["structure"] = {"tables": []}

    # 定义函数 execute_release，接收 source, schema
    def execute_release(source, schema):
        # 核对 schema 满足 execute_release 的预期契约
        assert schema == "pipeline"
        # 通过 database[索引].append 维护 execute_release 的阶段集合，使后续成员处理基于最新状态
        database["executions"].append(source)
        # 用 failure 守住此处前置约束，不满足合法路径时立即拒绝继续
        if failure["point"] == "sql":
            # 终止 execute_release 此条失败路径，将异常交给调用方决定后续处理
            raise deploy.DeploymentError("simulated SQL failure")
        # 为 execute_release 准备 database['structure'] 场景数据
        database["structure"] = target_structure

    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(controller.db, "sql", sql)
    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(controller.db, "execute_release", execute_release)

    # 定义函数 redis_probe，封装此处处理步骤
    def redis_probe(**kwargs):
        # 依据 kwargs.get 区分处理路径，保证 redis_probe 只执行适用分支
        if kwargs.get("reset"):
            # 通过 events.append 维护 redis_probe 的阶段集合，使后续成员处理基于最新状态
            events.append(("redis-reset",))
        # 将 此分支约定的值 交还调用方，作为 redis_probe 的处理结果
        return {"run_id": "simulated-private-redis", "database": 11, "dbsize": 0}

    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(controller, "redis_probe", redis_probe)

    # 定义函数 preflight，接收 mode
    def preflight(mode, **selectors):
        # 为 preflight 准备 run_id 场景数据
        run_id = "20261024T010101Z-" + uuid4().hex[:12]
        # 为 preflight 准备 target_profile 场景数据
        target_profile = deploy.current_split_profile(controller.config)
        # 将 mode、run_id、old、target_profile、identity 交还调用方，作为 preflight 的处理结果
        return {
            "mode": mode,
            "run_id": run_id,
            "head_before": old,
            "checkout_branch": "main",
            "target_configuration": target_profile,
            "target_version": "1.12.10",
            "target_release": {"full_sha256": deploy.digest(b"-- current full\n")},
            "redis": redis_probe(),
            "database_identity": identity,
            "database_schema_sha256": controller.db.fingerprint(),
            "profile_file_sha256": deploy.file_digest(config_path),
            "environment_parameters": {"environment_sha256": deploy.file_digest(environment)},
            "frontend_files": controller.frontend_files(),
            "bootstrap_python": config["python"],
            "services": controller.current_service_snapshot(target_profile),
            "old_units": list(controller.units),
            "target_units": target_profile["api_services"] + target_profile["poller_services"],
            "artifact_layouts": {name: deploy.path_layout(Path(config[name])) for name in ("venv", "frontend_dist")},
            "cleanup": deploy.deployment_cleanup(config, repo, config_path, run_id),
            **selectors,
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
        # 调用 common.extract_snapshot 完成 prepare 此阶段的边界操作
        common.extract_snapshot(repo, target, source, controller.user)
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
        controller.run["wheel_lock_sha256"] = common.file_digest(wheels / "requirements.txt")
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
        # 依据 label 区分处理路径，保证 command 只执行适用分支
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

    # 调用 patch 完成 pipeline 此阶段的边界操作
    patch("command", command)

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
        controller, "service_snapshot", lambda mode: {name: unit_info(name) for name in controller.units}
    )
    # 为 pipeline 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(controller, "validate_worker_job_coverage", lambda *args: None)
    # 调用 patch 完成 pipeline 此阶段的边界操作
    patch(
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
        database=database,
        config=original_config,
        config_path=config_path,
        environment=environment,
        secrets=original_secret_bytes,
        log=log,
        scratch=scratch,
        old_journal=old_journal,
    )


# 定义函数 apply，接收 case
def apply(case):
    # 调用 case.controller.apply 完成 apply 此阶段的边界操作
    case.controller.apply("rebuild", reset_database="pipeline", reset_redis_db=11)


# 定义函数 assert_secrets，接收 case, cutoff
def assert_secrets(case, *, cutoff):
    # 逐轮处理 case.secrets.items，使 assert_secrets 按声明的范围推进
    for path, original in case.secrets.items():
        # 核对 path.exists 满足 assert_secrets 的预期契约
        assert path.exists()
        # 依据 cutoff、path、case.environment 区分处理路径，保证 assert_secrets 只执行适用分支
        if path == case.environment and cutoff:
            # 核对 path.read_bytes(…).startswith、original、path.read_bytes 满足 assert_secrets 的预期契约
            assert path.read_bytes().startswith(original)
            # 核对 int、deploy.read_environment、path 满足 assert_secrets 的预期契约
            assert int(deploy.read_environment(path)["AUTH_TOKEN_NOT_BEFORE"]) > 0
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对 original、path.read_bytes 满足 assert_secrets 的预期契约
            assert path.read_bytes() == original


# 验证 success_cleans_and_republishes_current_checkout_with_five_roles 场景，使用独立测试输入和断言
def test_success_cleans_and_republishes_current_checkout_with_five_roles(pipeline, capsys):
    # 调用 apply 完成 test_success_cleans_and_republishes_current_checkout_with_five_roles 此阶段的边界操作
    apply(pipeline)
    # 为 success_cleans_and_republishes_current_checkout_with_five_roles 准备 case 场景数据
    case = pipeline
    # 核对 case.target、git、case.repo 满足 success_cleans_and_republishes_current_checkout_with_five_roles 的预期契约
    assert git(case.repo, "rev-parse", "HEAD") == case.target
    # 核对 BinOp.read_text、case.app 满足 success_cleans_and_republishes_current_checkout_with_five_roles 的预期契约
    assert (case.app / "application.txt").read_text() == "current source"
    # 核对 BinOp.exists、case.app 满足 success_cleans_and_republishes_current_checkout_with_five_roles 的预期契约
    assert not (case.app / "removed-source.txt").exists()
    # 核对 BinOp.exists、case.app 满足 success_cleans_and_republishes_current_checkout_with_five_roles 的预期契约
    assert not (case.app / "venv/old-package.txt").exists()
    # 核对 BinOp.is_file、case.app 满足 success_cleans_and_republishes_current_checkout_with_five_roles 的预期契约
    assert (case.app / "venv/bin/python").is_file()
    # 核对 case.log.exists、case.scratch.exists、case.old_journal.exists 满足 success_cleans_and_republishes_current_checkout…
    assert not case.log.exists() and not case.scratch.exists() and not case.old_journal.exists()
    # 核对 success_cleans_and_republishes_current_checkout_with_five_roles 的调用或失败契约，防止仅返回成功而漏验副作用
    assert_secrets(case, cutoff=True)
    # 恢复 saved 的结构化输入，后续逻辑只处理解析后的数据形状
    saved = json.loads(case.config_path.read_text())
    # 核对 set、saved[索引].values、saved 满足 success_cleans_and_republishes_current_checkout_with_five_roles 的预期契约
    assert set(saved["service_roles"].values()) == {"management", "gateway", "audit", "audit-consumer", "poller"}
    # 逐轮处理 此处限定的输入，使 test_success_cleans_and_republishes_current_checkout_with_five_roles 按声明的范围推进
    for key in ("environment_file", "mysql_defaults_file", "venv", "frontend_dist"):
        # 核对 saved、key、case.config 满足 success_cleans_and_republishes_current_checkout_with_five_roles 的预期契约
        assert saved[key] == case.config[key]
    # 核对 case.enabled、set、case.controller.units 满足 success_cleans_and_republishes_current_checkout_with_five_roles 的预期契约
    assert case.enabled == set(case.controller.units)
    # 核对 all、name、case.units 满足 success_cleans_and_republishes_current_checkout_with_five_roles 的预期契约
    assert all(case.units[name]["ActiveState"] == "inactive" for name in ("old-api.service", "old-poller.service"))
    # 为 success_cleans_and_republishes_current_checkout_with_five_roles 准备 state 场景数据
    state = case.controller.state()
    # 核对 case.target、state 满足 success_cleans_and_republishes_current_checkout_with_five_roles 的预期契约
    assert state["pending_run"] is None and state["application_commit"] == case.target and state["migrations"] == []
    # 核对 case.controller.run_dir.joinpath(…).exists、case.controller.run_d… 满足 success_cleans_and_republishes_current_ch…
    assert case.controller.run_dir.joinpath("run.json").exists()
    # 核对 case.controller.log.read_text 满足 success_cleans_and_republishes_current_checkout_with_five_roles 的预期契约
    assert case.controller.log.read_text() == "simulated preparation diagnostic\n"
    # 核对 sql.strip、case.database 满足 success_cleans_and_republishes_current_checkout_with_five_roles 的预期契约
    assert [sql.strip() for sql in case.database["executions"]] == ["-- current full", "-- current seed"]
    # 核对 event、case.events 满足 success_cleans_and_republishes_current_checkout_with_five_roles 的预期契约
    assert {event[2] for event in case.events if event[0] == "http-ready"} == {"management", "gateway", "audit"}
    # 核对 next、max、i、event、enumerate 满足 success_cleans_and_republishes_current_checkout_with_five_roles 的预期契约
    assert next(i for i, event in enumerate(case.events) if event[0] == "enable") > max(
        i for i, event in enumerate(case.events) if event[0] == "http-ready"
    )
    # 为 success_cleans_and_republishes_current_checkout_with_five_roles 准备 public 场景数据
    public = capsys.readouterr()
    # 逐轮处理 此处限定的输入，使 test_success_cleans_and_republishes_current_checkout_with_five_roles 按声明的范围推进
    for secret in ("preserved-literal", "preserved-db-password", "preserved-key", "preserved-certificate"):
        # 核对 secret、public.out、public.err、case.controller.log.read_text 满足 success_cleans_and_republishes_current_check…
        assert secret not in public.out + public.err + case.controller.log.read_text()


# 验证 build_failure_preserves_running_application_and_original_files 场景，使用独立测试输入和断言
def test_build_failure_preserves_running_application_and_original_files(pipeline):
    # 为 build_failure_preserves_running_application_and_original_files 准备 pipeline.failure['point'] 场景数据
    pipeline.failure["point"] = "prepare"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 build_failure_preserves_running_application_and_original_files 通过
    with pytest.raises(deploy.DeploymentError, match="build failure"):
        # 调用 apply 完成 test_build_failure_preserves_running_application_and_original_files 此阶段的边界操作
        apply(pipeline)
    # 核对 pipeline.events 满足 build_failure_preserves_running_application_and_original_files 的预期契约
    assert pipeline.events == []
    # 核对 pipeline.enabled 满足 build_failure_preserves_running_application_and_original_files 的预期契约
    assert pipeline.enabled == {"old-api.service", "old-poller.service"}
    # 核对 all、row、pipeline.units.values 满足 build_failure_preserves_running_application_and_original_files 的预期契约
    assert all(row["ActiveState"] == "active" for row in pipeline.units.values())
    # 核对 pipeline.log.exists、pipeline.scratch.exists、pipeline.old_journal… 满足 build_failure_preserves_running_applicati…
    assert pipeline.log.exists() and pipeline.scratch.exists() and pipeline.old_journal.exists()
    # 核对 pipeline.old、git、pipeline.repo 满足 build_failure_preserves_running_application_and_original_files 的预期契约
    assert git(pipeline.repo, "rev-parse", "HEAD") == pipeline.old
    # 核对 build_failure_preserves_running_application_and_original_files 的调用或失败契约，防止仅返回成功而漏验副作用
    assert_secrets(pipeline, cutoff=False)
    # 核对 pipeline.controller.run 满足 build_failure_preserves_running_application_and_original_files 的预期契约
    assert pipeline.controller.run["phase"] == "failed" and not pipeline.controller.run["database_changed"]
    # 核对 pipeline.database 满足 build_failure_preserves_running_application_and_original_files 的预期契约
    assert pipeline.database["executions"] == []


# 验证 sql_failure_after_cleanup_keeps_journal_stops_units_and_does_not_replay 场景，使用独立测试输入和断言
def test_sql_failure_after_cleanup_keeps_journal_stops_units_and_does_not_replay(pipeline):
    # 为 sql_failure_after_cleanup_keeps_journal_stops_units_and_does_not_replay 准备 pipeline.failure['point'] 场景数据
    pipeline.failure["point"] = "sql"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 sql_failure_after_cleanup_keeps_journal_stops_units_and_does_not_replay 通过
    with pytest.raises(deploy.DeploymentError, match="SQL failure"):
        # 调用 apply 完成 test_sql_failure_after_cleanup_keeps_journal_stops_units_and_does_not_replay 此阶段的边界操作
        apply(pipeline)
    # 核对 pipeline.enabled、set 满足 sql_failure_after_cleanup_keeps_journal_stops_units_and_does_not_replay 的预期契约
    assert pipeline.enabled == set()
    # 核对 all、row、pipeline.units.values 满足 sql_failure_after_cleanup_keeps_journal_stops_units_and_does_not_replay 的预期契约
    assert all(row["ActiveState"] == "inactive" for row in pipeline.units.values())
    # 核对 pipeline.log.exists、pipeline.scratch.exists 满足 sql_failure_after_cleanup_keeps_journal_stops_units_and_does_no…
    assert not pipeline.log.exists() and not pipeline.scratch.exists()
    # 核对 sql_failure_after_cleanup_keeps_journal_stops_units_and_does_not_replay 的调用或失败契约，防止仅返回成功而漏验副作用
    assert_secrets(pipeline, cutoff=True)
    # 恢复 journal 的结构化输入，后续逻辑只处理解析后的数据形状
    journal = json.loads(pipeline.controller.run_dir.joinpath("run.json").read_text())
    # 核对 journal 满足 sql_failure_after_cleanup_keeps_journal_stops_units_and_does_not_replay 的预期契约
    assert journal["phase"] == "failed" and journal["failed_at"] == "database_running"
    # 核对 journal 满足 sql_failure_after_cleanup_keeps_journal_stops_units_and_does_not_replay 的预期契约
    assert "database_version" not in journal["state"]
    # 核对 pipeline.database 满足 sql_failure_after_cleanup_keeps_journal_stops_units_and_does_not_replay 的预期契约
    assert pipeline.database["executions"] == ["-- current full\n"]
    # 核对 any、event、pipeline.events 满足 sql_failure_after_cleanup_keeps_journal_stops_units_and_does_not_replay 的预期契约
    assert not any(event[0] in {"start", "enable"} for event in pipeline.events)
    # 核对 pipeline.old、git、pipeline.repo 满足 sql_failure_after_cleanup_keeps_journal_stops_units_and_does_not_replay 的预期契约
    assert git(pipeline.repo, "rev-parse", "HEAD") == pipeline.old
    # A new explicitly authorized rebuild is a fresh attempt, never resume/replay.
    failed_run = pipeline.controller.run_dir
    # 为 sql_failure_after_cleanup_keeps_journal_stops_units_and_does_not_replay 准备 pipeline.failure['point'] 场景数据
    pipeline.failure["point"] = None
    # 调用 apply 完成 test_sql_failure_after_cleanup_keeps_journal_stops_units_and_does_not_replay 此阶段的边界操作
    apply(pipeline)
    # 核对 pipeline.controller.run_dir、failed_run 满足 sql_failure_after_cleanup_keeps_journal_stops_units_and_does_not_rep…
    assert pipeline.controller.run_dir != failed_run
    # 核对 failed_run.exists 满足 sql_failure_after_cleanup_keeps_journal_stops_units_and_does_not_replay 的预期契约
    assert not failed_run.exists()
    # 核对 pipeline.controller.run 满足 sql_failure_after_cleanup_keeps_journal_stops_units_and_does_not_replay 的预期契约
    assert pipeline.controller.run["phase"] == "completed"
    # 核对 pipeline.database 满足 sql_failure_after_cleanup_keeps_journal_stops_units_and_does_not_replay 的预期契约
    assert pipeline.database["executions"] == ["-- current full\n", "-- current full\n", "-- current seed\n"]


# 验证 completed_reset_state_is_readable_by_normal_upgrade_baseline_guard 场景，使用独立测试输入和断言
def test_completed_reset_state_is_readable_by_normal_upgrade_baseline_guard(pipeline, monkeypatch):
    # 调用 apply 完成 test_completed_reset_state_is_readable_by_normal_upgrade_baseline_guard 此阶段的边界操作
    apply(pipeline)
    # 为 completed_reset_state_is_readable_by_normal_upgrade_baseline_guard 准备 saved 场景数据
    saved = pipeline.controller.state()
    # 为 completed_reset_state_is_readable_by_normal_upgrade_baseline_guard 准备 normal 场景数据
    normal = common.Deployment(
        pipeline.controller.config,
        pipeline.repo,
        pipeline.target,
        pipeline.repo / "deploy.sh",
        config_path=pipeline.config_path,
    )
    # 核对 saved、normal.state 满足 completed_reset_state_is_readable_by_normal_upgrade_baseline_guard 的预期契约
    assert normal.state() == saved
    # 核对 saved 满足 completed_reset_state_is_readable_by_normal_upgrade_baseline_guard 的预期契约
    assert saved["database_version"] == saved["application_version"] == "1.12.10"
    # 核对 pipeline.target、saved 满足 completed_reset_state_is_readable_by_normal_upgrade_baseline_guard 的预期契约
    assert saved["application_commit"] == pipeline.target
    # 核对 saved、pipeline.controller.db.fingerprint 满足 completed_reset_state_is_readable_by_normal_upgrade_baseline_guard…
    assert saved["schema_sha256"] == pipeline.controller.db.fingerprint()
    # 核对 saved 满足 completed_reset_state_is_readable_by_normal_upgrade_baseline_guard 的预期契约
    assert saved["database_identity"]["database"] == "pipeline"
    # 核对 saved 满足 completed_reset_state_is_readable_by_normal_upgrade_baseline_guard 的预期契约
    assert saved["pending_run"] is None

    # 定义 BaselineAccepted，集中描述该类型的数据与行为
    class BaselineAccepted(Exception):
        # 此分支无需额外操作，保留合法的空语句体
        pass

    # 定义函数 next_phase，封装此处处理步骤
    def next_phase():
        # 终止 next_phase 此条失败路径，将异常交给调用方决定后续处理
        raise BaselineAccepted

    # Stop after the actual baseline and current-role guards, before any host prerequisites.
    monkeypatch.setattr(normal, "check_version_metadata", next_phase)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 completed_reset_state_is_readable_by_normal_upgrade_baseline_guard 通过
    with pytest.raises(BaselineAccepted):
        # 调用 normal.preflight 完成 test_completed_reset_state_is_readable_by_normal_upgrade_baseline_guard 此阶段的边界操作
        normal.preflight("upgrade")
