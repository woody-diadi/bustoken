"""Current full rebuild requires exact targets and preserves private selectors."""

# 装配 deepcopy 依赖，使 test_reset_beta 使用标准接口完成其职责
from copy import deepcopy

# 装配 json 依赖，使 test_reset_beta 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_reset_beta 使用标准接口完成其职责
from pathlib import Path

# 装配 pytest 依赖，使 test_reset_beta 使用标准接口完成其职责
import pytest

# 装配 common 依赖，使 test_reset_beta 使用标准接口完成其职责
from tools import linux_deploy as common

# 装配 deploy 依赖，使 test_reset_beta 使用标准接口完成其职责
from tools import reset_beta as deploy


# 定义函数 profile，接收 tmp_path
def profile(tmp_path):
    # 为 profile 准备 app 场景数据
    app = tmp_path / "repo" / deploy.APP
    # 调用 app.mkdir 完成 profile 此阶段的边界操作
    app.mkdir(parents=True)
    # 为 profile 准备 environment 场景数据
    environment = app / ".env"
    # 通过 environment.write_text 交付 profile 的输出，使调用方或后续步骤取得结果
    environment.write_text("MYSQL_DB=fixture\nREDIS_DB=11\nSECRET_KEY=never-change\n")
    # 调用 environment.chmod 完成 profile 此阶段的边界操作
    environment.chmod(0o600)
    # 为 profile 准备 credentials 场景数据
    credentials = tmp_path / "private-client.cnf"
    # 通过 credentials.write_text 交付 profile 的输出，使调用方或后续步骤取得结果
    credentials.write_text("[client]\npassword=never-change\n")
    # 调用 credentials.chmod 完成 profile 此阶段的边界操作
    credentials.chmod(0o600)
    # 将 str、app.parent、environment、credentials、tmp_path 交还调用方，作为 profile 的处理结果
    return {
        "format_version": 1,
        "project_dir": str(app.parent),
        "state_dir": str(tmp_path / "state"),
        "runtime_user": "fixture",
        "python": "/usr/bin/python3",
        "venv": str(app / "venv"),
        "environment_file": str(environment),
        "frontend_dist": str(app / "frontend/dist"),
        "mysql_defaults_file": str(credentials),
        "database": "fixture",
        "api_services": ["company-api.service"],
        "poller_services": ["company-jobs.service"],
        "health_url": "http://127.0.0.1:8100/health/ready",
        "frontend_health_url": "https://fixture.example/",
        "legacy": {"application_version": "1.12.8"},
    }


# 定义函数 controller，接收 tmp_path
def controller(tmp_path):
    # 为 controller 准备 config 场景数据
    config = profile(tmp_path)
    # 为 controller 准备 path 场景数据
    path = tmp_path / "original-profile.json"
    # 调用 deploy.atomic_json 完成 controller 此阶段的边界操作
    deploy.atomic_json(path, config)
    # 将 deploy.ResetDeployment、config、Path、tmp_path、path 交还调用方，作为 controller 的处理结果
    return deploy.ResetDeployment(
        config, Path(config["project_dir"]), "a" * 40, tmp_path / "entry.sh", config_path=path
    )


# 验证 original_paths_management_port_and_private_values_survive_profile_conversion 场景，使用独立测试输入和断言
def test_original_paths_management_port_and_private_values_survive_profile_conversion(tmp_path):
    # 为 original_paths_management_port_and_private_values_survive_profile_conversion 准备 original 场景数据
    original = profile(tmp_path)
    # 为 original_paths_management_port_and_private_values_survive_profile_conversion 准备 frozen 场景数据
    frozen = deepcopy(original)
    # 为 original_paths_management_port_and_private_values_survive_profile_conversion 准备 current 场景数据
    current = deploy.current_split_profile(original)
    # 核对 original、frozen 满足 original_paths_management_port_and_private_values_survive_profile_conversion 的预期契约
    assert original == frozen
    # 逐轮处理 此处限定的输入，使 test_original_paths_management_port_and_private_values_survive_profile_conversion 按声明的范围推进
    for key in ("project_dir", "state_dir", "environment_file", "mysql_defaults_file", "venv", "frontend_dist"):
        # 核对 current、key、original 满足 original_paths_management_port_and_private_values_survive_profile_conversion 的预期契约
        assert current[key] == original[key]
    # 核对 current、original 满足 original_paths_management_port_and_private_values_survive_profile_conversion 的预期契约
    assert current["health_url"] == original["health_url"]
    # 核对 url、url.split(…)[索引].split、current[索引].values、current、url.split 满足 original_paths_management_port_and_private_…
    assert [url.split(":")[2].split("/")[0] for url in current["service_health_urls"].values()] == [
        "8100",
        "8101",
        "8102",
    ]
    # 核对 set、current[索引].values、current 满足 original_paths_management_port_and_private_values_survive_profile_conversion…
    assert set(current["service_roles"].values()) == {"management", "gateway", "audit", "audit-consumer", "poller"}
    # 核对 current 满足 original_paths_management_port_and_private_values_survive_profile_conversion 的预期契约
    assert "legacy" not in current
    # 核对 current、deploy.current_split_profile 满足 original_paths_management_port_and_private_values_survive_profile_conv…
    assert deploy.current_split_profile(current) == current


# 验证 invalid_selectors_stop_before_lock_or_journal 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "mode,database,redis_db",
    [
        ("upgrade", "fixture", 11),
        ("rebuild", None, 11),
        ("rebuild", "other", 11),
        ("rebuild", "fixture", None),
        ("rebuild", "fixture", 12),
        ("install", "fixture", 11),
    ],
)
def test_invalid_selectors_stop_before_lock_or_journal(tmp_path, monkeypatch, mode, database, redis_db):
    # 为 invalid_selectors_stop_before_lock_or_journal 准备 instance 场景数据
    instance = controller(tmp_path)
    # 为 invalid_selectors_stop_before_lock_or_journal 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "locked", lambda: pytest.fail("invalid selectors reached lock"))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 invalid_selectors_stop_before_lock_or_journal 通过
    with pytest.raises(deploy.DeploymentError):
        # 调用 instance.apply 完成 test_invalid_selectors_stop_before_lock_or_journal 此阶段的边界操作
        instance.apply(mode, reset_database=database, reset_redis_db=redis_db)
    # 核对 instance.state_dir.exists 满足 invalid_selectors_stop_before_lock_or_journal 的预期契约
    assert not instance.state_dir.exists()


# 验证 read_only_plan_can_discover_selectors_but_rejects_explicit_mismatch 场景，使用独立测试输入和断言
def test_read_only_plan_can_discover_selectors_but_rejects_explicit_mismatch():
    # 调用 deploy.require_reset_scope 完成 test_read_only_plan_can_discover_selectors_but_rejects_explicit_mismatch 此阶段的边界操作
    deploy.require_reset_scope("rebuild", "fixture", 11, None, None, allow_unspecified=True)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 read_only_plan_can_discover_selectors_but_rejects_explicit_mismatch 通过
    with pytest.raises(deploy.DeploymentError):
        # 调用 deploy.require_reset_scope 完成 test_read_only_plan_can_discover_selectors_but_rejects_explicit_mismatch 此阶段…
        deploy.require_reset_scope("rebuild", "fixture", 11, "other", None, allow_unspecified=True)
    # 调用 deploy.require_reset_scope 完成 test_read_only_plan_can_discover_selectors_but_rejects_explicit_mismatch 此阶段的边界操作
    deploy.require_reset_scope("rebuild", "fixture", 11, "fixture", 11)


# 验证 cutoff_preserves_secret_bytes_inode_permissions_and_symlink 场景，使用独立测试输入和断言
@pytest.mark.parametrize("existing,expected", [("", 101), ("AUTH_TOKEN_NOT_BEFORE=222\n", 222)])
def test_cutoff_preserves_secret_bytes_inode_permissions_and_symlink(tmp_path, monkeypatch, existing, expected):
    # 为 cutoff_preserves_secret_bytes_inode_permissions_and_symlink 准备 target 场景数据
    target = tmp_path / "private.env"
    # 为 cutoff_preserves_secret_bytes_inode_permissions_and_symlink 准备 original 场景数据
    original = b"SECRET_KEY='literal # password'\nMYSQL_PASSWORD=unchanged\n" + existing.encode()
    # 通过 target.write_bytes 交付 test_cutoff_preserves_secret_bytes_inode_permissions_and_symlink 的输出，使调用方或后续步骤取得结果
    target.write_bytes(original)
    # 调用 target.chmod 完成 test_cutoff_preserves_secret_bytes_inode_permissions_and_symlink 此阶段的边界操作
    target.chmod(0o640)
    # 为 cutoff_preserves_secret_bytes_inode_permissions_and_symlink 准备 link 场景数据
    link = tmp_path / "configured.env"
    # 调用 link.symlink_to 完成 test_cutoff_preserves_secret_bytes_inode_permissions_and_symlink 此阶段的边界操作
    link.symlink_to(target)
    # 为 cutoff_preserves_secret_bytes_inode_permissions_and_symlink 准备 before 场景数据
    before = target.stat()
    # 为 cutoff_preserves_secret_bytes_inode_permissions_and_symlink 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy.time, "time", lambda: 100.8)
    # 核对 expected、deploy.persist_token_cutoff、link 满足 cutoff_preserves_secret_bytes_inode_permissions_and_symlink 的预期契约
    assert deploy.persist_token_cutoff(link) == expected
    # 为 cutoff_preserves_secret_bytes_inode_permissions_and_symlink 准备 after 场景数据
    after = target.stat()
    # 核对 link.is_symlink、target、link.resolve 满足 cutoff_preserves_secret_bytes_inode_permissions_and_symlink 的预期契约
    assert link.is_symlink() and link.resolve() == target
    # 核对 before.st_ino、before.st_mode、before.st_uid、before.st_gid、after.s… 满足 cutoff_preserves_secret_bytes_inode_permi…
    assert (before.st_ino, before.st_mode, before.st_uid, before.st_gid) == (
        after.st_ino,
        after.st_mode,
        after.st_uid,
        after.st_gid,
    )
    # 核对 target.read_bytes(…).startswith、original、target.read_bytes 满足 cutoff_preserves_secret_bytes_inode_permissions_…
    assert target.read_bytes().startswith(original)
    # 核对 str、expected、deploy.read_environment、link 满足 cutoff_preserves_secret_bytes_inode_permissions_and_symlink 的预期契约
    assert deploy.read_environment(link)["AUTH_TOKEN_NOT_BEFORE"] == str(expected)
    # 核对 deploy.read_environment、link 满足 cutoff_preserves_secret_bytes_inode_permissions_and_symlink 的预期契约
    assert deploy.read_environment(link)["MYSQL_PASSWORD"] == "unchanged"


# 验证 ambiguous_environment_refuses_without_writing 场景，使用独立测试输入和断言
@pytest.mark.parametrize("original", [b"SECRET_KEY='unfinished", b"auth_token_not_before=1\nSECRET_KEY=same\n"])
def test_ambiguous_environment_refuses_without_writing(tmp_path, original):
    # 为 ambiguous_environment_refuses_without_writing 准备 target 场景数据
    target = tmp_path / "private.env"
    # 通过 target.write_bytes 交付 test_ambiguous_environment_refuses_without_writing 的输出，使调用方或后续步骤取得结果
    target.write_bytes(original)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 ambiguous_environment_refuses_without_writing 通过
    with pytest.raises(deploy.DeploymentError):
        # 调用 deploy.persist_token_cutoff 完成 test_ambiguous_environment_refuses_without_writing 此阶段的边界操作
        deploy.persist_token_cutoff(target)
    # 核对 original、target.read_bytes 满足 ambiguous_environment_refuses_without_writing 的预期契约
    assert target.read_bytes() == original


# 验证 cleanup_removes_old_state_but_preserves_current_journal_and_secrets 场景，使用独立测试输入和断言
def test_cleanup_removes_old_state_but_preserves_current_journal_and_secrets(tmp_path, monkeypatch):
    # 为 cleanup_removes_old_state_but_preserves_current_journal_and_secrets 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "tracked_source_files", lambda repo: {})
    # 为 cleanup_removes_old_state_but_preserves_current_journal_and_secrets 准备 config 场景数据
    config = profile(tmp_path)
    # 为 cleanup_removes_old_state_but_preserves_current_journal_and_secrets 准备 app 场景数据
    app = Path(config["project_dir"]) / deploy.APP
    # 为 cleanup_removes_old_state_but_preserves_current_journal_and_secrets 准备 state 场景数据
    state = Path(config["state_dir"])
    # 为 cleanup_removes_old_state_but_preserves_current_journal_and_secrets 准备 previous 场景数据
    previous = state / "runs/old/commands.log"
    # 调用 previous.parent.mkdir 完成 test_cleanup_removes_old_state_but_preserves_current_journal_and_secrets 此阶段的边界操作
    previous.parent.mkdir(parents=True)
    # 通过 previous.write_text 交付 test_cleanup_removes_old_state_but_preserves_current_journal_and_secrets 的输出，使调用方或后续步骤取…
    previous.write_text("old")
    # 逐轮处理 app、Path、config，使 test_cleanup_removes_old_state_but_preserves_current_journal_and_secrets 按声明的范围推进
    for directory in (app / "logs", app / "runtime", Path(config["venv"]), Path(config["frontend_dist"])):
        # 调用 directory.mkdir 完成 test_cleanup_removes_old_state_but_preserves_current_journal_and_secrets 此阶段的边界操作
        directory.mkdir(parents=True, exist_ok=True)
        # 通过 BinOp.write_text 交付 test_cleanup_removes_old_state_but_preserves_current_journal_and_secrets 的输出，使调用方或后续步骤…
        (directory / "discard.txt").write_text("old")
    # 为 cleanup_removes_old_state_but_preserves_current_journal_and_secrets 准备 secret 场景数据
    secret = app / "runtime/secrets/opaque"
    # 调用 secret.parent.mkdir 完成 test_cleanup_removes_old_state_but_preserves_current_journal_and_secrets 此阶段的边界操作
    secret.parent.mkdir()
    # 通过 secret.write_text 交付 test_cleanup_removes_old_state_but_preserves_current_journal_and_secrets 的输出，使调用方或后续步骤取得结果
    secret.write_text("preserve")
    # 为 cleanup_removes_old_state_but_preserves_current_journal_and_secrets 准备 current_id 场景数据
    current_id = "20261024T010101Z-123456789abc"
    # 为 cleanup_removes_old_state_but_preserves_current_journal_and_secrets 准备 config_path 场景数据
    config_path = tmp_path / "original.json"
    # 调用 deploy.atomic_json 完成 test_cleanup_removes_old_state_but_preserves_current_journal_and_secrets 此阶段的边界操作
    deploy.atomic_json(config_path, config)
    # 为 cleanup_removes_old_state_but_preserves_current_journal_and_secrets 准备 plan 场景数据
    plan = deploy.deployment_cleanup(config, Path(config["project_dir"]), config_path, current_id)
    # 为 cleanup_removes_old_state_but_preserves_current_journal_and_secrets 准备 journal 场景数据
    journal = state / "runs" / current_id / "run.json"
    # 调用 journal.parent.mkdir 完成 test_cleanup_removes_old_state_but_preserves_current_journal_and_secrets 此阶段的边界操作
    journal.parent.mkdir()
    # 通过 journal.write_text 交付 test_cleanup_removes_old_state_but_preserves_current_journal_and_secrets 的输出，使调用方或后续步骤取得…
    journal.write_text("current")
    # 调用 deploy.cleanup_module(…).execute_cleanup 完成 test_cleanup_removes_old_state_but_preserves_current_journal_and_s…
    deploy.cleanup_module().execute_cleanup(json.loads(json.dumps(plan)))
    # 核对 previous.exists、BinOp.exists、app 满足 cleanup_removes_old_state_but_preserves_current_journal_and_secrets 的预期契约
    assert not previous.exists() and not (app / "logs/discard.txt").exists()
    # 核对 journal.read_text、secret.read_text 满足 cleanup_removes_old_state_but_preserves_current_journal_and_secrets 的预期契约
    assert journal.read_text() == "current" and secret.read_text() == "preserve"
    # 核对 config_path.exists、Path(…).exists、Path、config 满足 cleanup_removes_old_state_but_preserves_current_journal_and_s…
    assert (
        config_path.exists()
        and Path(config["environment_file"]).exists()
        and Path(config["mysql_defaults_file"]).exists()
    )


# 验证 public_plan_excludes_unknown_private_fields 场景，使用独立测试输入和断言
def test_public_plan_excludes_unknown_private_fields(tmp_path):
    # 为 public_plan_excludes_unknown_private_fields 准备 config 场景数据
    config = profile(tmp_path)
    # 为 public_plan_excludes_unknown_private_fields 准备 config['administrator_password'] 场景数据
    config["administrator_password"] = "never-print"
    # 为 public_plan_excludes_unknown_private_fields 准备 value 场景数据
    value = deploy.review_plan({"target_configuration": config, "operation": "current-full-install"})
    # 核对 json.dumps、value 满足 public_plan_excludes_unknown_private_fields 的预期契约
    assert "never-print" not in json.dumps(value)
    # 核对 config、value 满足 public_plan_excludes_unknown_private_fields 的预期契约
    assert value["target_configuration"]["environment_file"] == config["environment_file"]


# 定义函数 database_phase，接收 tmp_path, monkeypatch
def database_phase(tmp_path, monkeypatch):
    # 为 database_phase 准备 instance 场景数据
    instance = controller(tmp_path)
    # 为 database_phase 准备 instance.run_dir 场景数据
    instance.run_dir = tmp_path / "journal"
    # 调用 instance.run_dir.mkdir 完成 database_phase 此阶段的边界操作
    instance.run_dir.mkdir()
    # 为 database_phase 准备 identity 场景数据
    identity = {"server_uuid": "owned-fixture-server", "database": "fixture"}
    # 为 database_phase 准备 instance.run 场景数据
    instance.run = {
        "id": "20261024T010101Z-123456789abc",
        "state": {},
        "target_structure": {"tables": ["target"]},
        "plan": {
            "mode": "rebuild",
            "reset_database": "fixture",
            "reset_redis_db": 11,
            "database_identity": identity,
            "target_version": "1.12.10",
            "target_release": {"full_sha256": "full-digest"},
        },
    }
    # 为 database_phase 准备 actions 场景数据
    actions = []
    # 为 database_phase 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "check_lock", lambda: None)
    # 为 database_phase 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance.db, "identity", lambda: identity)
    # 为 database_phase 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance.db, "sql", lambda source: actions.append(("sql", source)))
    # 为 database_phase 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance.db, "fingerprint", lambda: "verified-schema")
    # 为 database_phase 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        instance,
        "redis_probe",
        lambda **kwargs: actions.append(("redis", kwargs)) or {"run_id": "redis-fixture", "database": 11, "dbsize": 0},
    )
    # 为 database_phase 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance.db, "execute_release", lambda source, name: actions.append(("full", source, name)))
    # 为 database_phase 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "verify_structure", lambda *args, **kwargs: actions.append(("verify",)))
    # 为 database_phase 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "git_file", lambda repo, revision, name: name.encode())
    # 将 instance、actions 交还调用方，作为 database_phase 的处理结果
    return instance, actions


# 验证 rebuild_runs_only_full_seed_without_old_migration_receipts 场景，使用独立测试输入和断言
def test_rebuild_runs_only_full_seed_without_old_migration_receipts(tmp_path, monkeypatch):
    # 为 rebuild_runs_only_full_seed_without_old_migration_receipts 准备 (instance, actions) 场景数据
    instance, actions = database_phase(tmp_path, monkeypatch)
    # 调用 instance.install_database 完成 test_rebuild_runs_only_full_seed_without_old_migration_receipts 此阶段的边界操作
    instance.install_database({"run_id": "redis-fixture", "database": 11}, tmp_path, tmp_path / "python")
    # 核对 actions 满足 rebuild_runs_only_full_seed_without_old_migration_receipts 的预期契约
    assert actions[0][0] == "redis" and actions[0][1]["reset"] is True
    # 核对 actions 满足 rebuild_runs_only_full_seed_without_old_migration_receipts 的预期契约
    assert actions[1] == ("sql", "DROP DATABASE IF EXISTS `fixture`")
    # 按此处筛选与映射规则准备 full，限定后续处理的数据范围
    full = [action for action in actions if action[0] == "full"]
    # 核对 item、full、item[索引].split 满足 rebuild_runs_only_full_seed_without_old_migration_receipts 的预期契约
    assert [item[1].split("/")[-1] for item in full] == ["initial_schema.sql", "seed_data_full.sql"]
    # 核对 all、item、full 满足 rebuild_runs_only_full_seed_without_old_migration_receipts 的预期契约
    assert all(item[2] == "fixture" for item in full)
    # 核对 instance.run 满足 rebuild_runs_only_full_seed_without_old_migration_receipts 的预期契约
    assert instance.run["state"]["migrations"] == [] and instance.run["phase"] == "database_verified"


# 验证 server_identity_drift_prevents_all_resets 场景，使用独立测试输入和断言
def test_server_identity_drift_prevents_all_resets(tmp_path, monkeypatch):
    # 为 server_identity_drift_prevents_all_resets 准备 (instance, actions) 场景数据
    instance, actions = database_phase(tmp_path, monkeypatch)
    # 为 server_identity_drift_prevents_all_resets 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance.db, "identity", lambda: {"server_uuid": "other", "database": "fixture"})
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 server_identity_drift_prevents_all_resets 通过
    with pytest.raises(deploy.DeploymentError, match="identity"):
        # 调用 instance.install_database 完成 test_server_identity_drift_prevents_all_resets 此阶段的边界操作
        instance.install_database({"run_id": "redis-fixture", "database": 11}, tmp_path, tmp_path / "python")
    # 核对 actions 满足 server_identity_drift_prevents_all_resets 的预期契约
    assert actions == []


# 验证 failed_full_has_no_seed_replay_or_verified_receipt 场景，使用独立测试输入和断言
def test_failed_full_has_no_seed_replay_or_verified_receipt(tmp_path, monkeypatch):
    # 为 failed_full_has_no_seed_replay_or_verified_receipt 准备 (instance, _) 场景数据
    instance, _ = database_phase(tmp_path, monkeypatch)
    # 为 failed_full_has_no_seed_replay_or_verified_receipt 准备 executions 场景数据
    executions = []

    # 定义函数 fail，接收 source, name
    def fail(source, name):
        # 通过 executions.append 维护 fail 的阶段集合，使后续成员处理基于最新状态
        executions.append((source, name))
        # 终止 fail 此条失败路径，将异常交给调用方决定后续处理
        raise deploy.DeploymentError("controlled DDL failure")

    # 为 failed_full_has_no_seed_replay_or_verified_receipt 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance.db, "execute_release", fail)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 failed_full_has_no_seed_replay_or_verified_receipt 通过
    with pytest.raises(deploy.DeploymentError, match="DDL failure"):
        # 调用 instance.install_database 完成 test_failed_full_has_no_seed_replay_or_verified_receipt 此阶段的边界操作
        instance.install_database({"run_id": "redis-fixture", "database": 11}, tmp_path, tmp_path / "python")
    # 核对 executions[索引][索引].endswith、len、executions 满足 failed_full_has_no_seed_replay_or_verified_receipt 的预期契约
    assert len(executions) == 1 and executions[0][0].endswith("initial_schema.sql")
    # 核对 instance.run、instance.run.get 满足 failed_full_has_no_seed_replay_or_verified_receipt 的预期契约
    assert instance.run["phase"] == "database_running" and not instance.run.get("database_verified")
    # 核对 instance.run 满足 failed_full_has_no_seed_replay_or_verified_receipt 的预期契约
    assert "database_version" not in instance.run["state"]


# 验证 cleanup_keeps_effective_extensionless_tls_symlink_and_target 场景，使用独立测试输入和断言
@pytest.mark.parametrize("key", sorted(deploy.TLS_REFERENCE_FILES))
@pytest.mark.parametrize("source", ["file", "ambient"])
def test_cleanup_keeps_effective_extensionless_tls_symlink_and_target(tmp_path, monkeypatch, key, source):
    # 为 cleanup_keeps_effective_extensionless_tls_symlink_and_target 准备 config 场景数据
    config = profile(tmp_path)
    # 为 cleanup_keeps_effective_extensionless_tls_symlink_and_target 准备 app 场景数据
    app = Path(config["project_dir"]) / deploy.APP
    # 为 cleanup_keeps_effective_extensionless_tls_symlink_and_target 准备 materials 场景数据
    materials = app / "runtime"
    # 调用 materials.mkdir 完成 test_cleanup_keeps_effective_extensionless_tls_symlink_and_target 此阶段的边界操作
    materials.mkdir()
    # 为 cleanup_keeps_effective_extensionless_tls_symlink_and_target 准备 target 场景数据
    target = materials / "opaque-data"
    # 通过 target.write_text 交付 test_cleanup_keeps_effective_extensionless_tls_symlink_and_target 的输出，使调用方或后续步骤取得结果
    target.write_text("synthetic certificate material")
    # 为 cleanup_keeps_effective_extensionless_tls_symlink_and_target 准备 reference 场景数据
    reference = materials / "opaque-link"
    # 调用 reference.symlink_to 完成 test_cleanup_keeps_effective_extensionless_tls_symlink_and_target 此阶段的边界操作
    reference.symlink_to(target)
    # 通过 BinOp.write_text 交付 test_cleanup_keeps_effective_extensionless_tls_symlink_and_target 的输出，使调用方或后续步骤取得结果
    (materials / "discard.log").write_text("obsolete log")
    # 为 cleanup_keeps_effective_extensionless_tls_symlink_and_target 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "tracked_source_files", lambda repo: {})
    # 逐轮处理 deploy.TLS_REFERENCE_FILES，使 test_cleanup_keeps_effective_extensionless_tls_symlink_and_target 按声明的范围推进
    for name in deploy.TLS_REFERENCE_FILES | {"SSL_CERT_DIR"}:
        # 为 cleanup_keeps_effective_extensionless_tls_symlink_and_target 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.delenv(name, raising=False)
    # 依据 source 区分处理路径，保证 test_cleanup_keeps_effective_extensionless_tls_symlink_and_target 只执行适用分支
    if source == "file":
        # 把资源使用限定在 Path(config['environment_file']).open('a') 内，退出时交还上下文管理器收尾
        with Path(config["environment_file"]).open("a") as output:
            # 通过 output.write 交付 test_cleanup_keeps_effective_extensionless_tls_symlink_and_target 的输出，使调用方或后续步骤取得结果
            output.write(f"{key}=runtime/opaque-link\n")
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 cleanup_keeps_effective_extensionless_tls_symlink_and_target 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setenv(key, str(reference))
    # 为 cleanup_keeps_effective_extensionless_tls_symlink_and_target 准备 instance 场景数据
    instance = deploy.ResetDeployment(config, Path(config["project_dir"]), "a" * 40, tmp_path / "entry.sh")
    # 为 cleanup_keeps_effective_extensionless_tls_symlink_and_target 准备 expected 场景数据
    expected = "runtime/opaque-link" if source == "file" else str(reference)
    # 核对 expected、key、instance.application_env 满足 cleanup_keeps_effective_extensionless_tls_symlink_and_target 的预期契约
    assert instance.application_env()[key] == expected
    # 为 cleanup_keeps_effective_extensionless_tls_symlink_and_target 准备 plan 场景数据
    plan = deploy.deployment_cleanup(config, Path(config["project_dir"]), None, "20261024T010101Z-123456789abc")
    # 调用 deploy.cleanup_module(…).execute_cleanup 完成 test_cleanup_keeps_effective_extensionless_tls_symlink_and_target …
    deploy.cleanup_module().execute_cleanup(plan)
    # 核对 reference.is_symlink、target、reference.resolve 满足 cleanup_keeps_effective_extensionless_tls_symlink_and_target …
    assert reference.is_symlink() and reference.resolve() == target
    # 核对 target.read_text 满足 cleanup_keeps_effective_extensionless_tls_symlink_and_target 的预期契约
    assert target.read_text() == "synthetic certificate material"
    # 核对 BinOp.exists、materials 满足 cleanup_keeps_effective_extensionless_tls_symlink_and_target 的预期契约
    assert not (materials / "discard.log").exists()


# 验证 ssl_cert_directory_list_preserves_each_relative_absolute_and_linked_path 场景，使用独立测试输入和断言
@pytest.mark.parametrize("source", ["file", "ambient"])
def test_ssl_cert_directory_list_preserves_each_relative_absolute_and_linked_path(tmp_path, monkeypatch, source):
    # 为 ssl_cert_directory_list_preserves_each_relative_absolute_and_linked_path 准备 config 场景数据
    config = profile(tmp_path)
    # 为 ssl_cert_directory_list_preserves_each_relative_absolute_and_linked_path 准备 app 场景数据
    app = Path(config["project_dir"]) / deploy.APP
    # 为 ssl_cert_directory_list_preserves_each_relative_absolute_and_linked_path 准备 (first, second) 场景数据
    first, second = app / "runtime" / "one", app / "runtime" / "two"
    # 调用 first.mkdir 完成 test_ssl_cert_directory_list_preserves_each_relative_absolute_and_linked_path 此阶段的边界操作
    first.mkdir(parents=True)
    # 调用 second.mkdir 完成 test_ssl_cert_directory_list_preserves_each_relative_absolute_and_linked_path 此阶段的边界操作
    second.mkdir()
    # 通过 BinOp.write_text 交付 test_ssl_cert_directory_list_preserves_each_relative_absolute_and_linked_path 的输出，使调用方或后续步…
    (first / "opaque").write_text("first synthetic certificate")
    # 通过 BinOp.write_text 交付 test_ssl_cert_directory_list_preserves_each_relative_absolute_and_linked_path 的输出，使调用方或后续步…
    (second / "opaque").write_text("second synthetic certificate")
    # 为 ssl_cert_directory_list_preserves_each_relative_absolute_and_linked_path 准备 alias 场景数据
    alias = app / "runtime" / "alias"
    # 调用 alias.symlink_to 完成 test_ssl_cert_directory_list_preserves_each_relative_absolute_and_linked_path 此阶段的边界操作
    alias.symlink_to(second, target_is_directory=True)
    # 为 ssl_cert_directory_list_preserves_each_relative_absolute_and_linked_path 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "tracked_source_files", lambda repo: {})
    # 为 ssl_cert_directory_list_preserves_each_relative_absolute_and_linked_path 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.delenv("SSL_CERT_DIR", raising=False)
    # 为 ssl_cert_directory_list_preserves_each_relative_absolute_and_linked_path 准备 value 场景数据
    value = "runtime/one" + deploy.os.pathsep + str(alias)
    # 依据 source 区分处理路径，保证 test_ssl_cert_directory_list_preserves_each_relative_absolute_and_linked_path 只执行适用分支
    if source == "file":
        # 把资源使用限定在 Path(config['environment_file']).open('a') 内，退出时交还上下文管理器收尾
        with Path(config["environment_file"]).open("a") as output:
            # 通过 output.write 交付 test_ssl_cert_directory_list_preserves_each_relative_absolute_and_linked_path 的输出，使调用方…
            output.write("SSL_CERT_DIR=" + value + "\n")
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 ssl_cert_directory_list_preserves_each_relative_absolute_and_linked_path 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setenv("SSL_CERT_DIR", value)
    # 为 ssl_cert_directory_list_preserves_each_relative_absolute_and_linked_path 准备 plan 场景数据
    plan = deploy.deployment_cleanup(config, Path(config["project_dir"]), None, "20261024T010101Z-123456789abc")
    # 调用 deploy.cleanup_module(…).execute_cleanup 完成 test_ssl_cert_directory_list_preserves_each_relative_absolute_and_…
    deploy.cleanup_module().execute_cleanup(plan)
    # 核对 BinOp.exists、first、second 满足 ssl_cert_directory_list_preserves_each_relative_absolute_and_linked_path 的预期契约
    assert (first / "opaque").exists() and (second / "opaque").exists()
    # 核对 alias.is_symlink、second、alias.resolve 满足 ssl_cert_directory_list_preserves_each_relative_absolute_and_linked_p…
    assert alias.is_symlink() and alias.resolve() == second


# 验证 tls_environment_file_overrides_ambient_for_cleanup_and_application 场景，使用独立测试输入和断言
def test_tls_environment_file_overrides_ambient_for_cleanup_and_application(tmp_path, monkeypatch):
    # 为 tls_environment_file_overrides_ambient_for_cleanup_and_application 准备 config 场景数据
    config = profile(tmp_path)
    # 为 tls_environment_file_overrides_ambient_for_cleanup_and_application 准备 app 场景数据
    app = Path(config["project_dir"]) / deploy.APP
    # 为 tls_environment_file_overrides_ambient_for_cleanup_and_application 准备 runtime 场景数据
    runtime = app / "runtime"
    # 调用 runtime.mkdir 完成 test_tls_environment_file_overrides_ambient_for_cleanup_and_application 此阶段的边界操作
    runtime.mkdir()
    # 为 tls_environment_file_overrides_ambient_for_cleanup_and_application 准备 (ambient, selected) 场景数据
    ambient, selected = runtime / "ambient", runtime / "selected"
    # 通过 ambient.write_text 交付 test_tls_environment_file_overrides_ambient_for_cleanup_and_application 的输出，使调用方或后续步骤取得结果
    ambient.write_text("unused synthetic fixture")
    # 通过 selected.write_text 交付 test_tls_environment_file_overrides_ambient_for_cleanup_and_application 的输出，使调用方或后续步骤取得…
    selected.write_text("effective synthetic fixture")
    # 为 tls_environment_file_overrides_ambient_for_cleanup_and_application 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setenv("REQUESTS_CA_BUNDLE", str(ambient))
    # 为 tls_environment_file_overrides_ambient_for_cleanup_and_application 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "tracked_source_files", lambda repo: {})
    # 把资源使用限定在 Path(config['environment_file']).open('a') 内，退出时交还上下文管理器收尾
    with Path(config["environment_file"]).open("a") as output:
        # 通过 output.write 交付 test_tls_environment_file_overrides_ambient_for_cleanup_and_application 的输出，使调用方或后续步骤取得结果
        output.write("REQUESTS_CA_BUNDLE=runtime/selected\n")
    # 为 tls_environment_file_overrides_ambient_for_cleanup_and_application 准备 instance 场景数据
    instance = deploy.ResetDeployment(config, Path(config["project_dir"]), "a" * 40, tmp_path / "entry.sh")
    # 核对 instance.application_env 满足 tls_environment_file_overrides_ambient_for_cleanup_and_application 的预期契约
    assert instance.application_env()["REQUESTS_CA_BUNDLE"] == "runtime/selected"
    # 为 tls_environment_file_overrides_ambient_for_cleanup_and_application 准备 plan 场景数据
    plan = deploy.deployment_cleanup(config, Path(config["project_dir"]), None, "20261024T010101Z-123456789abc")
    # 核对 str、selected、item、plan 满足 tls_environment_file_overrides_ambient_for_cleanup_and_application 的预期契约
    assert str(selected) in {item["resolved"] for item in plan["protected"]}
    # 核对 str、ambient、item、plan 满足 tls_environment_file_overrides_ambient_for_cleanup_and_application 的预期契约
    assert str(ambient) not in {item["resolved"] for item in plan["protected"]}
    # 调用 deploy.cleanup_module(…).execute_cleanup 完成 test_tls_environment_file_overrides_ambient_for_cleanup_and_applic…
    deploy.cleanup_module().execute_cleanup(plan)
    # 核对 selected.exists 满足 tls_environment_file_overrides_ambient_for_cleanup_and_application 的预期契约
    assert selected.exists()


# 验证 ambiguous_empty_tls_directory_component_refuses_cleanup 场景，使用独立测试输入和断言
def test_ambiguous_empty_tls_directory_component_refuses_cleanup(tmp_path, monkeypatch):
    # 为 ambiguous_empty_tls_directory_component_refuses_cleanup 准备 config 场景数据
    config = profile(tmp_path)
    # 为 ambiguous_empty_tls_directory_component_refuses_cleanup 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setenv("SSL_CERT_DIR", ":relative-directory")
    # 为 ambiguous_empty_tls_directory_component_refuses_cleanup 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "tracked_source_files", lambda repo: {})
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 ambiguous_empty_tls_directory_component_refuses_cleanup 通过
    with pytest.raises(deploy.DeploymentError, match="empty path component"):
        # 调用 deploy.deployment_cleanup 完成 test_ambiguous_empty_tls_directory_component_refuses_cleanup 此阶段的边界操作
        deploy.deployment_cleanup(config, Path(config["project_dir"]), None, "20261024T010101Z-123456789abc")
    # 核对 Path(…).exists、Path、config 满足 ambiguous_empty_tls_directory_component_refuses_cleanup 的预期契约
    assert Path(config["environment_file"]).exists()


# 验证 preparation_uses_reviewed_external_python_even_when_an_old_venv_exists 场景，使用独立测试输入和断言
def test_preparation_uses_reviewed_external_python_even_when_an_old_venv_exists(tmp_path, monkeypatch):

    # 装配 os 依赖，使 test_preparation_uses_reviewed_external_python_even_when_an_old_venv_exists 使用标准接口完成其职责
    import os

    # 装配 sys 依赖，使 test_preparation_uses_reviewed_external_python_even_when_an_old_venv_exists 使用标准接口完成其职责
    import sys

    # 装配 SimpleNamespace 依赖，使 test_preparation_uses_reviewed_external_python_even_when_an_old_venv_exists 使用标准接口完成其职责
    from types import SimpleNamespace

    # 为 preparation_uses_reviewed_external_python_even_when_an_old_venv_exists 准备 instance 场景数据
    instance = controller(tmp_path)
    # 调用 instance.state_dir.mkdir 完成 test_preparation_uses_reviewed_external_python_even_when_an_old_venv_exists 此阶段的边界…
    instance.state_dir.mkdir()
    # 为 preparation_uses_reviewed_external_python_even_when_an_old_venv_exists 准备 old_python 场景数据
    old_python = Path(instance.config["venv"]) / "bin/python"
    # 调用 old_python.parent.mkdir 完成 test_preparation_uses_reviewed_external_python_even_when_an_old_venv_exists 此阶段的边界操作
    old_python.parent.mkdir(parents=True)
    # 通过 old_python.write_text 交付 test_preparation_uses_reviewed_external_python_even_when_an_old_venv_exists 的输出，使调用方或…
    old_python.write_text("unusable old interpreter inside cleanup scope")
    # 为 preparation_uses_reviewed_external_python_even_when_an_old_venv_exists 准备 instance.run 场景数据
    instance.run = {
        "id": "20261024T010101Z-123456789abc",
        "plan": {"rebuild_venv": True, "bootstrap_python": sys.executable},
    }
    # 为 preparation_uses_reviewed_external_python_even_when_an_old_venv_exists 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy.pwd, "getpwnam", lambda user: SimpleNamespace(pw_uid=os.getuid(), pw_gid=os.getgid()))
    # 为 preparation_uses_reviewed_external_python_even_when_an_old_venv_exists 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "checkpoint", lambda *args, **kwargs: None)

    # 定义函数 extract，接收 repo, revision, destination, user
    def extract(repo, revision, destination, user):
        # 调用 BinOp.mkdir 完成 extract 此阶段的边界操作
        (destination / deploy.APP).mkdir(parents=True)

    # 为 preparation_uses_reviewed_external_python_even_when_an_old_venv_exists 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(common, "extract_snapshot", extract)
    # 为 preparation_uses_reviewed_external_python_even_when_an_old_venv_exists 准备 calls 场景数据
    calls = []

    # 定义 PreparedInterpreterObserved，集中描述该类型的数据与行为
    class PreparedInterpreterObserved(Exception):
        # 此分支无需额外操作，保留合法的空语句体
        pass

    # 定义函数 command，接收 argv
    def command(argv, **kwargs):
        # 通过 calls.append 维护 command 的阶段集合，使后续成员处理基于最新状态
        calls.append(argv)
        # 依据 argv 区分处理路径，保证 command 只执行适用分支
        if "-m" in argv and "venv" in argv:
            # 核对 sys.executable、argv 满足 command 的预期契约
            assert argv[0] == sys.executable
            # 终止 command 此条失败路径，将异常交给调用方决定后续处理
            raise PreparedInterpreterObserved
        # 将 此分支约定的值 交还调用方，作为 command 的处理结果
        return b""

    # 为 preparation_uses_reviewed_external_python_even_when_an_old_venv_exists 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(common, "command", command)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 preparation_uses_reviewed_external_python_even_when_an_old_venv_exists 通过
    with pytest.raises(PreparedInterpreterObserved):
        # 调用 instance.prepare 完成 test_preparation_uses_reviewed_external_python_even_when_an_old_venv_exists 此阶段的边界操作
        instance.prepare()
    # 核对 sys.executable、calls 满足 preparation_uses_reviewed_external_python_even_when_an_old_venv_exists 的预期契约
    assert calls[0][0] == sys.executable
    # 核对 all、argv、calls、str、old_python 满足 preparation_uses_reviewed_external_python_even_when_an_old_venv_exists 的预期契约
    assert all(str(old_python) not in argv for argv in calls)
