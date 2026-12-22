"""Current manual registration requires real verification, not relabeling old deployment state."""

# 装配 nullcontext 依赖，使 test_linux_deploy_verify_current 使用标准接口完成其职责
from contextlib import nullcontext

# 装配 deepcopy 依赖，使 test_linux_deploy_verify_current 使用标准接口完成其职责
from copy import deepcopy

# 装配 json 依赖，使 test_linux_deploy_verify_current 使用标准接口完成其职责
import json

# 装配 os 依赖，使 test_linux_deploy_verify_current 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_linux_deploy_verify_current 使用标准接口完成其职责
from pathlib import Path

# 装配 pwd 依赖，使 test_linux_deploy_verify_current 使用标准接口完成其职责
import pwd

# 装配 subprocess 依赖，使 test_linux_deploy_verify_current 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 test_linux_deploy_verify_current 使用标准接口完成其职责
import sys

# 装配 SimpleNamespace 依赖，使 test_linux_deploy_verify_current 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_linux_deploy_verify_current 使用标准接口完成其职责
import pytest

# 装配 deploy 依赖，使 test_linux_deploy_verify_current 使用标准接口完成其职责
from tools import linux_deploy as deploy


# 定义函数 installed，接收 tmp_path, monkeypatch
@pytest.fixture
def installed(tmp_path, monkeypatch):
    # 为 installed 准备 repo 场景数据
    repo = tmp_path / "repo"
    # 调用 repo.mkdir 完成 installed 此阶段的边界操作
    repo.mkdir()
    # 为 installed 准备 app 场景数据
    app = repo / deploy.APP

    # 定义函数 write，接收 name, text
    def write(name, text):
        # 为 write 准备 path 场景数据
        path = app / name
        # 调用 path.parent.mkdir 完成 write 此阶段的边界操作
        path.parent.mkdir(parents=True, exist_ok=True)
        # 通过 path.write_text 交付 write 的输出，使调用方或后续步骤取得结果
        path.write_text(text)
        # 将 path 交还调用方，作为 write 的处理结果
        return path

    # 定义函数 git，封装此处处理步骤
    def git(*args):
        # 将 subprocess.check_output(…).strip、subprocess.check_out… 交还调用方，作为 git 的处理结果
        return subprocess.check_output(
            ["git", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false", "-C", str(repo), *args],
            text=True, stderr=subprocess.DEVNULL,
        ).strip()

    # 调用 git 完成 installed 此阶段的边界操作
    git("init", "-b", "main")
    # 调用 git 完成 installed 此阶段的边界操作
    git("config", "user.name", "Current installation fixture")
    # 调用 git 完成 installed 此阶段的边界操作
    git("config", "user.email", "current@example.invalid")
    # 通过 BinOp.write_text 交付 installed 的输出，使调用方或后续步骤取得结果
    (repo / ".gitignore").write_text("**/venv/\n**/frontend/dist/\n**/.env\n")
    # 调用 write 完成 installed 此阶段的边界操作
    write("pyproject.toml", '[project]\nversion="1.12.10"\n')
    # 逐轮处理 此处限定的输入，使 installed 按声明的范围推进
    for name in ("frontend/package.json", "frontend/package-lock.json", "docs/documentation.json"):
        # 调用 write 完成 installed 此阶段的边界操作
        write(name, json.dumps({"version": "1.12.10"}))
    # 调用 write 完成 installed 此阶段的边界操作
    write("docs/sql/full/initial_schema.sql", "CREATE TABLE users(id INT);\n")
    # 调用 write 完成 installed 此阶段的边界操作
    write("docs/sql/seed/seed_data_full.sql", "-- no users\n")
    # 调用 write 完成 installed 此阶段的边界操作
    write("release-migrations.json", json.dumps({"format_version": 1, "automatic_series": "1.12", "migrations": []}))
    # 调用 write 完成 installed 此阶段的边界操作
    write("app/main.py", "# current role application\n")
    # 调用 git 完成 installed 此阶段的边界操作
    git("add", ".")
    # 调用 git 完成 installed 此阶段的边界操作
    git("commit", "-m", "current source fixture")
    # 为 installed 准备 revision 场景数据
    revision = git("rev-parse", "HEAD")
    # 为 installed 准备 environment 场景数据
    environment = tmp_path / "private.env"
    # 通过 environment.write_text 交付 installed 的输出，使调用方或后续步骤取得结果
    environment.write_text("SECRET_KEY=not-for-output\nAUTH_TOKEN_NOT_BEFORE=100\n")
    # 调用 environment.chmod 完成 installed 此阶段的边界操作
    environment.chmod(0o640)
    # 为 installed 准备 credentials 场景数据
    credentials = tmp_path / "mysql.cnf"
    # 通过 credentials.write_text 交付 installed 的输出，使调用方或后续步骤取得结果
    credentials.write_text("password=not-for-output\n")
    # 调用 credentials.chmod 完成 installed 此阶段的边界操作
    credentials.chmod(0o600)
    # 为 installed 准备 config 场景数据
    config = {
        "format_version": 1, "project_dir": str(repo), "state_dir": str(tmp_path / "state"),
        "runtime_user": pwd.getpwuid(os.getuid()).pw_name,
        "python": sys.executable, "venv": str(app / "venv"), "environment_file": str(environment),
        "mysql_defaults_file": str(credentials), "database": "application_fixture",
        "frontend_dist": str(app / "frontend/dist"), "frontend_user": pwd.getpwuid(os.getuid()).pw_name,
        "frontend_health_url": "https://fixture.example.invalid/",
    }
    # 调用 deploy.configure_split_layout 完成 installed 此阶段的边界操作
    deploy.configure_split_layout(config)
    # 为 installed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy.os, "sysconf", lambda key: {"SC_PHYS_PAGES": 8192 * 256, "SC_PAGE_SIZE": 4096}[key])
    # 为 installed 准备 profile 场景数据
    profile = tmp_path / "deploy.json"
    # 调用 deploy.atomic_json 完成 installed 此阶段的边界操作
    deploy.atomic_json(profile, config)
    # 调用 BinOp.mkdir 完成 installed 此阶段的边界操作
    (app / "venv").mkdir()
    # 为 installed 准备 index 场景数据
    index = write("frontend/dist/index.html", "<html>current-index</html>\n")
    # 为 installed 准备 instance 场景数据
    instance = deploy.Deployment(config, repo, revision, repo / "deploy.sh", config_path=profile)
    # 为 installed 准备 identity 场景数据
    identity = {"server_uuid": "owned-test-server", "database": config["database"]}
    # 为 installed 准备 structure 场景数据
    structure = {"tables": [["users", "InnoDB"]], "columns": [["users", "id", "1", "int"]]}
    # 为 installed 准备 calls 场景数据
    calls = []

    # 定义函数 sql，接收 source, database
    def sql(source, *, database=None):
        # 通过 calls.append 维护 sql 的阶段集合，使后续成员处理基于最新状态
        calls.append(("sql", source, database))
        # 核对 source.startswith 满足 sql 的预期契约
        assert source.startswith("SELECT ")
        # 将 此分支约定的值 交还调用方，作为 sql 的处理结果
        return "1"

    # 为 installed 准备 instance.db 场景数据
    instance.db = SimpleNamespace(
        name=config["database"], identity=lambda: deepcopy(identity), structure=lambda: deepcopy(structure),
        fingerprint=lambda: deploy.digest(deploy.encode(structure)),
        reference=lambda _: deepcopy(structure), sql=sql,
    )
    # 为 installed 准备 old 场景数据
    old = {
        "format_version": 1, "project_dir": str(repo), "application_version": "1.12.8",
        "application_commit": "b" * 40, "database_version": "1.12.8", "database_identity": identity,
        "pending_run": None, "last_phase": "completed", "old_unverified_receipt": "must-not-be-copied",
    }
    # 调用 deploy.atomic_json 完成 installed 此阶段的边界操作
    deploy.atomic_json(instance.state_file, old)
    # 按此处筛选与映射规则准备 snapshots，限定后续处理的数据范围
    snapshots = {name: {"active": True, "missing": False, "fingerprint": name} for name in instance.units}
    # 按此处筛选与映射规则准备 processes，限定后续处理的数据范围
    processes = {name: {"pid": number + 10, "started_at_lower_bound": "2026-10-26T00:00:00+00:00"}
                 for number, name in enumerate(instance.units)}
    # 为 installed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "locked", lambda: nullcontext())
    # 为 installed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "check_lock", lambda: None)
    # 为 installed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "service_snapshot", lambda _: deepcopy(snapshots))
    # 为 installed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "no_unmanaged_writers", lambda: None)
    # 为 installed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "validate_worker_job_coverage", lambda *_: {})
    # 为 installed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "current_runtime_processes", lambda *_: deepcopy(processes))

    # 定义函数 app_command，接收 args
    def app_command(args, **kwargs):
        # 通过 calls.append 维护 app_command 的阶段集合，使后续成员处理基于最新状态
        calls.append(("app", args))
        # 将 json.dumps(…).encode、kwargs、json.dumps、identity 交还调用方，作为 app_command 的处理结果
        return json.dumps(identity).encode() if kwargs["label"] == "application database identity" else b"checked\n"

    # 为 installed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "app_command", app_command)
    # 为 installed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "redis_probe", lambda **_: {"run_id": "owned-test-redis", "database": 0, "dbsize": 2})
    # 为 installed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "http_ready", lambda _: True)
    # 为 installed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "worker_check", lambda option, **_: calls.append(("worker", option)))
    # 为 installed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "verify_spool", lambda: calls.append(("spool",)))
    # 为 installed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "verify_frontend", lambda: calls.append(("frontend",)))
    # 为 installed 准备 original_command 场景数据
    original_command = deploy.command

    # 定义函数 command，接收 args
    def command(args, **kwargs):
        # 依据 args 区分处理路径，保证 command 只执行适用分支
        if args[0] == "curl":
            # 通过 calls.append 维护 command 的阶段集合，使后续成员处理基于最新状态
            calls.append(("curl", args))
            # 将 index.read_bytes 交还调用方，作为 command 的处理结果
            return index.read_bytes() + b"\n200"
        # 将 original_command、args、kwargs 交还调用方，作为 command 的处理结果
        return original_command(args, **kwargs)

    # 为 installed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "command", command)
    # 将 SimpleNamespace、instance、config、profile、environment 交还调用方，作为 installed 的处理结果
    return SimpleNamespace(instance=instance, config=config, profile=profile, environment=environment, index=index,
                           old=old, calls=calls, git=git, snapshots=snapshots, processes=processes, structure=structure)


# 验证 verification_without_record_preserves_old_state 场景，使用独立测试输入和断言
def test_verification_without_record_preserves_old_state(installed):
    # 为 verification_without_record_preserves_old_state 准备 case 场景数据
    case = installed
    # 保存 before 的本次读取快照，后续校验以同一份输入为准
    before = case.instance.state_file.read_bytes()
    # 为 verification_without_record_preserves_old_state 准备 report 场景数据
    report = case.instance.verify_current()
    # 核对 report 满足 verification_without_record_preserves_old_state 的预期契约
    assert report["status"] == "verified" and report["registered"] is False
    # 核对 before、case.instance.state_file.read_bytes 满足 verification_without_record_preserves_old_state 的预期契约
    assert case.instance.state_file.read_bytes() == before
    # 核对 BinOp.exists、case.instance.state_dir 满足 verification_without_record_preserves_old_state 的预期契约
    assert not (case.instance.state_dir / "runs").exists()
    # 核对 case.calls 满足 verification_without_record_preserves_old_state 的预期契约
    assert ("worker", "--check") in case.calls and ("worker", "--health") in case.calls
    # 核对 json.dumps、report 满足 verification_without_record_preserves_old_state 的预期契约
    assert "not-for-output" not in json.dumps(report)


# 验证 registration_records_only_fully_verified_current_facts 场景，使用独立测试输入和断言
def test_registration_records_only_fully_verified_current_facts(installed):
    # 为 registration_records_only_fully_verified_current_facts 准备 case 场景数据
    case = installed
    # 为 registration_records_only_fully_verified_current_facts 准备 report 场景数据
    report = case.instance.verify_current(record=True)
    # 恢复 state 的结构化输入，后续逻辑只处理解析后的数据形状
    state = json.loads(case.instance.state_file.read_text())
    # 核对 report 满足 registration_records_only_fully_verified_current_facts 的预期契约
    assert report["registered"] is True
    # 核对 state 满足 registration_records_only_fully_verified_current_facts 的预期契约
    assert state["application_version"] == state["database_version"] == "1.12.10"
    # 核对 case.instance.revision、state 满足 registration_records_only_fully_verified_current_facts 的预期契约
    assert state["application_commit"] == case.instance.revision
    # 核对 state、case.instance.db.fingerprint 满足 registration_records_only_fully_verified_current_facts 的预期契约
    assert state["schema_sha256"] == case.instance.db.fingerprint()
    # 核对 state 满足 registration_records_only_fully_verified_current_facts 的预期契约
    assert state["migrations"] == [] and state["pending_run"] is None
    # 核对 state 满足 registration_records_only_fully_verified_current_facts 的预期契约
    assert "old_unverified_receipt" not in state
    # 为 registration_records_only_fully_verified_current_facts 准备 receipt 场景数据
    receipt = case.instance.state_dir / "runs" / state["last_run"] / "run.json"
    # 恢复 value 的结构化输入，后续逻辑只处理解析后的数据形状
    value = json.loads(receipt.read_text())
    # 核对 value、deploy.digest、case.instance.state_file.read_bytes 满足 registration_records_only_fully_verified_current_fa…
    assert value["verified_state_sha256"] == deploy.digest(case.instance.state_file.read_bytes())
    # 核对 value 满足 registration_records_only_fully_verified_current_facts 的预期契约
    assert value["operation"] == "verify-current" and value["phase"] == "verified"
    # 核对 receipt.stat(…).st_mode、case.instance.state_file.stat(…).st_mode… 满足 registration_records_only_fully_verified_…
    assert receipt.stat().st_mode & 0o777 == case.instance.state_file.stat().st_mode & 0o777 == 0o600


# 验证 failed_verification_never_publishes_current_state 场景，使用独立测试输入和断言
@pytest.mark.parametrize("failure", ["pending", "dirty", "schema", "http", "worker", "frontend", "admin", "process", "identity", "app_identity"])
def test_failed_verification_never_publishes_current_state(installed, monkeypatch, failure):
    # 为 failed_verification_never_publishes_current_state 准备 case 场景数据
    case = installed
    # 为 failed_verification_never_publishes_current_state 准备 instance 场景数据
    instance = case.instance
    # 依据 failure 区分处理路径，保证 test_failed_verification_never_publishes_current_state 只执行适用分支
    if failure == "pending":
        # 调用 deploy.atomic_json 完成 test_failed_verification_never_publishes_current_state 此阶段的边界操作
        deploy.atomic_json(instance.state_file, {**case.old, "pending_run": "unfinished"})
    # 依据 failure 区分处理路径，保证 test_failed_verification_never_publishes_current_state 只执行适用分支
    elif failure == "dirty":
        # 通过 BinOp.write_text 交付 test_failed_verification_never_publishes_current_state 的输出，使调用方或后续步骤取得结果
        (instance.app / "app/main.py").write_text("uncommitted source\n")
    # 依据 failure 区分处理路径，保证 test_failed_verification_never_publishes_current_state 只执行适用分支
    elif failure == "schema":
        # 为 failed_verification_never_publishes_current_state 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(instance.db, "reference", lambda _: {"tables": [["wrong-schema"]]})
    # 依据 failure 区分处理路径，保证 test_failed_verification_never_publishes_current_state 只执行适用分支
    elif failure == "http":
        # 为 failed_verification_never_publishes_current_state 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(instance, "http_ready", lambda _: False)
    # 依据 failure 区分处理路径，保证 test_failed_verification_never_publishes_current_state 只执行适用分支
    elif failure == "worker":
        # 为 failed_verification_never_publishes_current_state 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(instance, "worker_check", lambda *_: (_ for _ in ()).throw(deploy.DeploymentError("unhealthy worker")))
    # 依据 failure 区分处理路径，保证 test_failed_verification_never_publishes_current_state 只执行适用分支
    elif failure == "frontend":
        # 为 failed_verification_never_publishes_current_state 准备 original 场景数据
        original = deploy.command
        # 为 failed_verification_never_publishes_current_state 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(deploy, "command", lambda args, **kwargs: b"different-index\n200" if args[0] == "curl" else original(args, **kwargs))
    # 依据 failure 区分处理路径，保证 test_failed_verification_never_publishes_current_state 只执行适用分支
    elif failure == "admin":
        # 为 failed_verification_never_publishes_current_state 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(instance.db, "sql", lambda *_, **__: "0")
    # 依据 failure 区分处理路径，保证 test_failed_verification_never_publishes_current_state 只执行适用分支
    elif failure == "process":
        # 为 failed_verification_never_publishes_current_state 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(deploy, "current_runtime_processes", lambda *_: (_ for _ in ()).throw(deploy.DeploymentError("stale current process")))
    # 依据 failure 区分处理路径，保证 test_failed_verification_never_publishes_current_state 只执行适用分支
    elif failure == "identity":
        # 为 failed_verification_never_publishes_current_state 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(instance.db, "identity", lambda: {"server_uuid": "different-server", "database": instance.db.name})
    # 依据 failure 区分处理路径，保证 test_failed_verification_never_publishes_current_state 只执行适用分支
    elif failure == "app_identity":
        # 为 failed_verification_never_publishes_current_state 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(instance, "app_command", lambda *_, **kwargs: b'{"server_uuid":"different-server","database":"other"}'
                            if kwargs["label"] == "application database identity" else b"ok")
    # 保存 before 的本次读取快照，后续校验以同一份输入为准
    before = instance.state_file.read_bytes()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 failed_verification_never_publishes_current_state 通过
    with pytest.raises(deploy.DeploymentError):
        # 调用 instance.verify_current 完成 test_failed_verification_never_publishes_current_state 此阶段的边界操作
        instance.verify_current(record=True)
    # 核对 before、instance.state_file.read_bytes 满足 failed_verification_never_publishes_current_state 的预期契约
    assert instance.state_file.read_bytes() == before
    # 核对 BinOp.exists、instance.state_dir 满足 failed_verification_never_publishes_current_state 的预期契约
    assert not (instance.state_dir / "runs").exists()


# 验证 final_revalidation_refuses_drift_without_metadata_changes 场景，使用独立测试输入和断言
@pytest.mark.parametrize("drift", ["environment", "profile", "schema", "process", "service"])
def test_final_revalidation_refuses_drift_without_metadata_changes(installed, monkeypatch, drift):
    # 为 final_revalidation_refuses_drift_without_metadata_changes 准备 case 场景数据
    case = installed

    # 定义函数 drift_after_check，封装此处处理步骤
    def drift_after_check():
        # 依据 drift 区分处理路径，保证 drift_after_check 只执行适用分支
        if drift == "environment":
            # 通过 case.environment.write_text 交付 drift_after_check 的输出，使调用方或后续步骤取得结果
            case.environment.write_text("SECRET_KEY=changed-without-output\n")
        # 依据 drift 区分处理路径，保证 drift_after_check 只执行适用分支
        elif drift == "profile":
            # 通过 case.profile.write_text 交付 drift_after_check 的输出，使调用方或后续步骤取得结果
            case.profile.write_text(case.profile.read_text() + " ")
        # 依据 drift 区分处理路径，保证 drift_after_check 只执行适用分支
        elif drift == "schema":
            # 通过 case.structure[索引].append 维护 drift_after_check 的阶段集合，使后续成员处理基于最新状态
            case.structure["tables"].append(["appeared-during-check"])
        # 依据 drift 区分处理路径，保证 drift_after_check 只执行适用分支
        elif drift == "process":
            # 为 drift_after_check 准备 next(iter(case.processes.values()))['pid'] 场景数据
            next(iter(case.processes.values()))["pid"] = 999
        # 依据 drift 区分处理路径，保证 drift_after_check 只执行适用分支
        elif drift == "service":
            # 为 drift_after_check 准备 next(iter(case.snapshots.values()))['fingerprint'] 场景数据
            next(iter(case.snapshots.values()))["fingerprint"] = "changed"

    # 为 final_revalidation_refuses_drift_without_metadata_changes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(case.instance, "verify_frontend", drift_after_check)
    # 保存 before 的本次读取快照，后续校验以同一份输入为准
    before = case.instance.state_file.read_bytes()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 final_revalidation_refuses_drift_without_metadata_changes 通过
    with pytest.raises(deploy.DeploymentError):
        # 调用 case.instance.verify_current 完成 test_final_revalidation_refuses_drift_without_metadata_changes 此阶段的边界操作
        case.instance.verify_current(record=True)
    # 核对 before、case.instance.state_file.read_bytes 满足 final_revalidation_refuses_drift_without_metadata_changes 的预期契约
    assert case.instance.state_file.read_bytes() == before


# 验证 unsupported_running_release_cannot_be_registered 场景，使用独立测试输入和断言
def test_unsupported_running_release_cannot_be_registered(installed):
    # 为 unsupported_running_release_cannot_be_registered 准备 case 场景数据
    case = installed
    # 逐轮处理 此处限定的输入，使 test_unsupported_running_release_cannot_be_registered 按声明的范围推进
    for name in ("pyproject.toml", "frontend/package.json", "frontend/package-lock.json", "docs/documentation.json"):
        # 为 unsupported_running_release_cannot_be_registered 准备 path 场景数据
        path = case.instance.app / name
        # 通过 path.write_text 交付 test_unsupported_running_release_cannot_be_registered 的输出，使调用方或后续步骤取得结果
        path.write_text(path.read_text().replace("1.12.10", "1.12.8"))
    # 调用 case.git 完成 test_unsupported_running_release_cannot_be_registered 此阶段的边界操作
    case.git("add", ".")
    # 调用 case.git 完成 test_unsupported_running_release_cannot_be_registered 此阶段的边界操作
    case.git("commit", "-m", "unsupported old fixture")
    # 为 unsupported_running_release_cannot_be_registered 准备 case.instance.revision 场景数据
    case.instance.revision = case.git("rev-parse", "HEAD")
    # 保存 before 的本次读取快照，后续校验以同一份输入为准
    before = case.instance.state_file.read_bytes()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 unsupported_running_release_cannot_be_registered 通过
    with pytest.raises(deploy.DeploymentError, match="Only current"):
        # 调用 case.instance.verify_current 完成 test_unsupported_running_release_cannot_be_registered 此阶段的边界操作
        case.instance.verify_current(record=True)
    # 核对 before、case.instance.state_file.read_bytes 满足 unsupported_running_release_cannot_be_registered 的预期契约
    assert case.instance.state_file.read_bytes() == before


# 验证 current_only_registration_is_accepted_by_normal_upgrade_preflight 场景，使用独立测试输入和断言
def test_current_only_registration_is_accepted_by_normal_upgrade_preflight(installed, monkeypatch):
    # 为 current_only_registration_is_accepted_by_normal_upgrade_preflight 准备 case 场景数据
    case = installed
    # 调用 case.instance.verify_current 完成 test_current_only_registration_is_accepted_by_normal_upgrade_preflight 此阶段的边界操作
    case.instance.verify_current(record=True)
    # Exercise the real baseline/checkout/schema/readiness gate, then stop at its next unrelated prerequisite.
    monkeypatch.setattr(deploy.shutil, "which", lambda executable: "/usr/bin/" + executable)
    # 为 current_only_registration_is_accepted_by_normal_upgrade_preflight 准备 original 场景数据
    original = Path.is_file
    # 为 current_only_registration_is_accepted_by_normal_upgrade_preflight 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(Path, "is_file", lambda path: False if str(path) == case.config["python"] else original(path))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 current_only_registration_is_accepted_by_normal_upgrade_preflight 通过
    with pytest.raises(deploy.DeploymentError, match="Configured Python is missing"):
        # 调用 case.instance.preflight 完成 test_current_only_registration_is_accepted_by_normal_upgrade_preflight 此阶段的边界操作
        case.instance.preflight("upgrade")
