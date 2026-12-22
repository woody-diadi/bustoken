"""Current-baseline install/upgrade SQL boundaries; no historical data bridge."""

# 装配 Path 依赖，使 test_linux_deploy_upgrade 使用标准接口完成其职责
from pathlib import Path

# 装配 pytest 依赖，使 test_linux_deploy_upgrade 使用标准接口完成其职责
import pytest

# 装配 deploy 依赖，使 test_linux_deploy_upgrade 使用标准接口完成其职责
from tools import linux_deploy as deploy


# 定义函数 database_phase，接收 tmp_path, monkeypatch
@pytest.fixture
def database_phase(tmp_path, monkeypatch):
    # 为 database_phase 准备 repo 场景数据
    repo = tmp_path / "repo"
    # 调用 repo.mkdir 完成 database_phase 此阶段的边界操作
    repo.mkdir()
    # 为 database_phase 准备 config 场景数据
    config = {
        "project_dir": str(repo),
        "state_dir": str(tmp_path / "state"),
        "runtime_user": "fixture",
        "database": "fixture",
        "mysql_defaults_file": str(tmp_path / "mysql.cnf"),
        "venv": str(repo / "venv"),
        "frontend_dist": str(repo / "frontend/dist"),
        "environment_file": str(repo / ".env"),
    }
    # 调用 deploy.configure_split_layout 完成 database_phase 此阶段的边界操作
    deploy.configure_split_layout(config)
    # 为 database_phase 准备 instance 场景数据
    instance = deploy.Deployment(config, repo, "a" * 40, tmp_path / "entry")
    # 为 database_phase 准备 instance.run_dir 场景数据
    instance.run_dir = tmp_path / "journal"
    # 调用 instance.run_dir.mkdir 完成 database_phase 此阶段的边界操作
    instance.run_dir.mkdir()
    # 为 database_phase 准备 identity 场景数据
    identity = {"server_uuid": "owned-current", "database": "fixture"}
    # 为 database_phase 准备 instance.run 场景数据
    instance.run = {
        "id": "20261024T010101Z-123456789abc",
        "state": {"migrations": []},
        "target_structure": {"tables": [["target"]]},
        "plan": {
            "mode": "upgrade",
            "target_version": "1.12.11",
            "database_identity": identity,
            "target_release": {"full_sha256": "current-full"},
            "forward_migrations": [],
        },
    }
    # 为 database_phase 准备 actions 场景数据
    actions = []
    # 为 database_phase 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "check_lock", lambda: None)
    # 为 database_phase 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance.db, "identity", lambda: identity)
    # 为 database_phase 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance.db, "fingerprint", lambda: "verified-schema")
    # 为 database_phase 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance.db, "sql", lambda source, **kwargs: actions.append(("sql", source)) or "1")
    # 为 database_phase 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance.db, "execute_release", lambda source, schema: actions.append(("full", source, schema)))
    # 为 database_phase 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "verify_structure", lambda *a, **kw: actions.append(("verify",)))
    # 为 database_phase 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance.db, "structure", lambda: {"tables": []})
    # 为 database_phase 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "git_file", lambda repo, revision, name: name.encode())
    # 将 instance、actions 交还调用方，作为 database_phase 的处理结果
    return instance, actions


# 验证 code_only_upgrade_executes_no_sql_or_seed 场景，使用独立测试输入和断言
def test_code_only_upgrade_executes_no_sql_or_seed(database_phase):
    # 为 code_only_upgrade_executes_no_sql_or_seed 准备 (instance, actions) 场景数据
    instance, actions = database_phase
    # 调用 instance.install_database 完成 test_code_only_upgrade_executes_no_sql_or_seed 此阶段的边界操作
    instance.install_database()
    # 核对 action、actions 满足 code_only_upgrade_executes_no_sql_or_seed 的预期契约
    assert not [action for action in actions if action[0] in {"sql", "full"}]
    # 核对 instance.run 满足 code_only_upgrade_executes_no_sql_or_seed 的预期契约
    assert instance.run["state"]["database_version"] == "1.12.11"
    # 核对 instance.run 满足 code_only_upgrade_executes_no_sql_or_seed 的预期契约
    assert instance.run["database_verified"] is True


# 验证 install_rechecks_empty_database_before_initialization 场景，使用独立测试输入和断言
def test_install_rechecks_empty_database_before_initialization(database_phase, monkeypatch):
    # 为 install_rechecks_empty_database_before_initialization 准备 (instance, actions) 场景数据
    instance, actions = database_phase
    # 为 install_rechecks_empty_database_before_initialization 准备 instance.run['plan']['mode'] 场景数据
    instance.run["plan"]["mode"] = "install"
    # 为 install_rechecks_empty_database_before_initialization 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance.db, "structure", lambda: {"tables": [["existing-users"]]})
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 install_rechecks_empty_database_before_initialization 通过
    with pytest.raises(deploy.DeploymentError, match="empty"):
        # 调用 instance.install_database 完成 test_install_rechecks_empty_database_before_initialization 此阶段的边界操作
        instance.install_database()
    # 核对 actions 满足 install_rechecks_empty_database_before_initialization 的预期契约
    assert actions == []


# 验证 empty_install_runs_only_current_full_then_seed 场景，使用独立测试输入和断言
def test_empty_install_runs_only_current_full_then_seed(database_phase):
    # 为 empty_install_runs_only_current_full_then_seed 准备 (instance, actions) 场景数据
    instance, actions = database_phase
    # 为 empty_install_runs_only_current_full_then_seed 准备 instance.run['plan']['mode'] 场景数据
    instance.run["plan"]["mode"] = "install"
    # 调用 instance.install_database 完成 test_empty_install_runs_only_current_full_then_seed 此阶段的边界操作
    instance.install_database()
    # 按此处筛选与映射规则准备 scripts，限定后续处理的数据范围
    scripts = [item for item in actions if item[0] == "full"]
    # 核对 Path(…).name、item、scripts、Path 满足 empty_install_runs_only_current_full_then_seed 的预期契约
    assert [Path(item[1]).name for item in scripts] == ["initial_schema.sql", "seed_data_full.sql"]
    # 核对 all、item、scripts 满足 empty_install_runs_only_current_full_then_seed 的预期契约
    assert all(item[2] == "fixture" for item in scripts)
    # 核对 any、action、actions 满足 empty_install_runs_only_current_full_then_seed 的预期契约
    assert not any(action[0] == "sql" for action in actions)


# 验证 install_failure_has_no_seed_or_success_receipt 场景，使用独立测试输入和断言
def test_install_failure_has_no_seed_or_success_receipt(database_phase, monkeypatch):
    # 为 install_failure_has_no_seed_or_success_receipt 准备 (instance, actions) 场景数据
    instance, actions = database_phase
    # 为 install_failure_has_no_seed_or_success_receipt 准备 instance.run['plan']['mode'] 场景数据
    instance.run["plan"]["mode"] = "install"

    # 定义函数 fail，接收 source, schema
    def fail(source, schema):
        # 通过 actions.append 维护 fail 的阶段集合，使后续成员处理基于最新状态
        actions.append(("failed-full", source))
        # 终止 fail 此条失败路径，将异常交给调用方决定后续处理
        raise deploy.DeploymentError("controlled full failure")

    # 为 install_failure_has_no_seed_or_success_receipt 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance.db, "execute_release", fail)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 install_failure_has_no_seed_or_success_receipt 通过
    with pytest.raises(deploy.DeploymentError, match="full failure"):
        # 调用 instance.install_database 完成 test_install_failure_has_no_seed_or_success_receipt 此阶段的边界操作
        instance.install_database()
    # 核对 actions[索引][索引].endswith、len、actions 满足 install_failure_has_no_seed_or_success_receipt 的预期契约
    assert len(actions) == 1 and actions[0][1].endswith("initial_schema.sql")
    # 核对 instance.run.get 满足 install_failure_has_no_seed_or_success_receipt 的预期契约
    assert not instance.run.get("database_verified")
    # 核对 instance.run 满足 install_failure_has_no_seed_or_success_receipt 的预期契约
    assert "database_version" not in instance.run["state"]


# 定义函数 release_repo，接收 tmp_path
@pytest.fixture
def release_repo(tmp_path):

    # 装配 json 依赖，使 release_repo 使用标准接口完成其职责
    import json

    # 装配 subprocess 依赖，使 release_repo 使用标准接口完成其职责
    import subprocess

    # 为 release_repo 准备 repo 场景数据
    repo = tmp_path / "releases"
    # 调用 repo.mkdir 完成 release_repo 此阶段的边界操作
    repo.mkdir()

    # 定义函数 git，封装此处处理步骤
    def git(*args):
        # 将 subprocess.check_output(…).strip、subprocess.check_out… 交还调用方，作为 git 的处理结果
        return subprocess.check_output(
            ["git", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false", "-C", str(repo), *args],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()

    # 调用 git 完成 release_repo 此阶段的边界操作
    git("init", "-b", "main")
    # 调用 git 完成 release_repo 此阶段的边界操作
    git("config", "user.name", "Forward release fixture")
    # 调用 git 完成 release_repo 此阶段的边界操作
    git("config", "user.email", "forward@example.invalid")
    # 为 release_repo 准备 app 场景数据
    app = repo / deploy.APP

    # 定义函数 write，接收 name, value
    def write(name, value):
        # 为 write 准备 path 场景数据
        path = app / name
        # 调用 path.parent.mkdir 完成 write 此阶段的边界操作
        path.parent.mkdir(parents=True, exist_ok=True)
        # 通过 path.write_text 交付 write 的输出，使调用方或后续步骤取得结果
        path.write_text(value)

    # 定义函数 commit，接收 rows, version
    def commit(rows, version="1.12.11"):
        # 调用 write 完成 commit 此阶段的边界操作
        write("pyproject.toml", '[project]\nversion="' + version + '"\n')
        # 逐轮处理 此处限定的输入，使 commit 按声明的范围推进
        for name in ("frontend/package.json", "frontend/package-lock.json", "docs/documentation.json"):
            # 调用 write 完成 commit 此阶段的边界操作
            write(name, json.dumps({"version": version}))
        # 调用 write 完成 commit 此阶段的边界操作
        write("docs/sql/full/initial_schema.sql", "CREATE TABLE fixture (id INT);\n")
        # 调用 write 完成 commit 此阶段的边界操作
        write("docs/sql/seed/seed_data_full.sql", "-- no production users\n")
        # 调用 write 完成 commit 此阶段的边界操作
        write(
            "release-migrations.json",
            json.dumps(
                {
                    "format_version": 1,
                    "automatic_series": "1.12",
                    "migrations": rows,
                }
            ),
        )
        # 调用 git 完成 commit 此阶段的边界操作
        git("add", ".")
        # 调用 git 完成 commit 此阶段的边界操作
        git("commit", "--allow-empty", "-m", "reviewed future release")
        # 将 git 交还调用方，作为 commit 的处理结果
        return git("rev-parse", "HEAD")

    # 固定 sql 的完整文本契约，避免处理时改变原有语法或占位符
    sql = "ALTER TABLE fixture ADD COLUMN note VARCHAR(20);\n"
    # 为 release_repo 准备 filename 场景数据
    filename = "v1.12.11__fixture_note.sql"
    # 调用 write 完成 release_repo 此阶段的边界操作
    write("migrations/" + filename, sql)
    # 为 release_repo 准备 row 场景数据
    row = {"version": "1.12.11", "file": filename, "sha256": deploy.digest(sql.encode()), "verify_sql": "SELECT 1"}
    # 将 repo、row、commit 交还调用方，作为 release_repo 的处理结果
    return repo, row, commit


# 验证 forward_contract_ignores_retired_rows_and_reads_reviewed_git_object 场景，使用独立测试输入和断言
def test_forward_contract_ignores_retired_rows_and_reads_reviewed_git_object(release_repo):
    # 为 forward_contract_ignores_retired_rows_and_reads_reviewed_git_object 准备 (repo, row, commit) 场景数据
    repo, row, commit = release_repo
    # 为 forward_contract_ignores_retired_rows_and_reads_reviewed_git_object 准备 historical 场景数据
    historical = {"version": "1.12.8", "file": "absent-retired.sql", "conditional_bridge": {"obsolete": True}}
    # 为 forward_contract_ignores_retired_rows_and_reads_reviewed_git_object 准备 revision 场景数据
    revision = commit([historical, row])
    # 为 forward_contract_ignores_retired_rows_and_reads_reviewed_git_object 准备 local 场景数据
    local = repo / deploy.APP / "migrations" / row["file"]
    # 通过 local.write_text 交付 test_forward_contract_ignores_retired_rows_and_reads_reviewed_git_object 的输出，使调用方或后续步骤取得结果
    local.write_text("DROP DATABASE unexpected;\n")
    # 通过 BinOp.write_text 交付 test_forward_contract_ignores_retired_rows_and_reads_reviewed_git_object 的输出，使调用方或后续步骤取得结果
    (local.parent / "untracked.sql").write_text("unreviewed")
    # 为 forward_contract_ignores_retired_rows_and_reads_reviewed_git_object 准备 selected 场景数据
    selected = deploy.forward_migrations(repo, revision, "1.12.10")
    # 核对 len、selected、row 满足 forward_contract_ignores_retired_rows_and_reads_reviewed_git_object 的预期契约
    assert len(selected) == 1 and selected[0]["sha256"] == row["sha256"]
    # 核对 row、selected 满足 forward_contract_ignores_retired_rows_and_reads_reviewed_git_object 的预期契约
    assert selected[0]["file"] == row["file"]
    # 核对 deploy.forward_migrations、repo、revision 满足 forward_contract_ignores_retired_rows_and_reads_reviewed_git_object…
    assert deploy.forward_migrations(repo, revision, "1.12.11") == []


# 验证 forward_contract_rejects_ambiguous_or_unverified_increments 场景，使用独立测试输入和断言
@pytest.mark.parametrize("damage", ["hash", "no_verify", "empty_verify", "escape", "absolute", "duplicate"])
def test_forward_contract_rejects_ambiguous_or_unverified_increments(release_repo, damage):
    # 为 forward_contract_rejects_ambiguous_or_unverified_increments 准备 (repo, row, commit) 场景数据
    repo, row, commit = release_repo
    # 依据 damage 区分处理路径，保证 test_forward_contract_rejects_ambiguous_or_unverified_increments 只执行适用分支
    if damage == "hash":
        # 为 forward_contract_rejects_ambiguous_or_unverified_increments 准备 row['sha256'] 场景数据
        row["sha256"] = "0" * 64
    # 依据 damage 区分处理路径，保证 test_forward_contract_rejects_ambiguous_or_unverified_increments 只执行适用分支
    elif damage == "no_verify":
        # 通过 row.pop 维护 test_forward_contract_rejects_ambiguous_or_unverified_increments 的阶段集合，使后续成员处理基于最新状态
        row.pop("verify_sql")
    # 依据 damage 区分处理路径，保证 test_forward_contract_rejects_ambiguous_or_unverified_increments 只执行适用分支
    elif damage == "empty_verify":
        # 为 forward_contract_rejects_ambiguous_or_unverified_increments 准备 row['verify_sql'] 场景数据
        row["verify_sql"] = "  "
    # 依据 damage 区分处理路径，保证 test_forward_contract_rejects_ambiguous_or_unverified_increments 只执行适用分支
    elif damage == "escape":
        # 为 forward_contract_rejects_ambiguous_or_unverified_increments 准备 row['file'] 场景数据
        row["file"] = "../full/initial_schema.sql"
    # 依据 damage 区分处理路径，保证 test_forward_contract_rejects_ambiguous_or_unverified_increments 只执行适用分支
    elif damage == "absolute":
        # 为 forward_contract_rejects_ambiguous_or_unverified_increments 准备 row['file'] 场景数据
        row["file"] = "/tmp/unreviewed.sql"
    # 为 forward_contract_rejects_ambiguous_or_unverified_increments 准备 rows 场景数据
    rows = [row, dict(row)] if damage == "duplicate" else [row]
    # 为 forward_contract_rejects_ambiguous_or_unverified_increments 准备 revision 场景数据
    revision = commit(rows)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 forward_contract_rejects_ambiguous_or_unverified_increments 通过
    with pytest.raises(deploy.DeploymentError):
        # 调用 deploy.forward_migrations 完成 test_forward_contract_rejects_ambiguous_or_unverified_increments 此阶段的边界操作
        deploy.forward_migrations(repo, revision, "1.12.10")


# 验证 normal_upgrade_rejects_old_baselines_downgrades_and_unapproved_series 场景，使用独立测试输入和断言
@pytest.mark.parametrize("before,target", [("1.12.9", "1.12.11"), ("1.12.12", "1.12.11"), ("1.12.10", "1.13.0")])
def test_normal_upgrade_rejects_old_baselines_downgrades_and_unapproved_series(release_repo, before, target):
    # 为 normal_upgrade_rejects_old_baselines_downgrades_and_unapproved_series 准备 (repo, row, commit) 场景数据
    repo, row, commit = release_repo
    # 为 normal_upgrade_rejects_old_baselines_downgrades_and_unapproved_series 准备 revision 场景数据
    revision = commit([row], version=target)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 normal_upgrade_rejects_old_baselines_downgrades_and_unapproved_series 通过
    with pytest.raises(deploy.DeploymentError):
        # 调用 deploy.forward_migrations 完成 test_normal_upgrade_rejects_old_baselines_downgrades_and_unapproved_series 此阶…
        deploy.forward_migrations(repo, revision, before)


# 验证 forward_increment_executes_once_and_requires_postcondition_before_receipt 场景，使用独立测试输入和断言
@pytest.mark.parametrize("verification", ["1", "0"])
def test_forward_increment_executes_once_and_requires_postcondition_before_receipt(
    database_phase, monkeypatch, verification
):
    # 为 forward_increment_executes_once_and_requires_postcondition_before_receipt 准备 (instance, actions) 场景数据
    instance, actions = database_phase
    # 固定 source 的完整文本契约，避免处理时改变原有语法或占位符
    source = "ALTER TABLE fixture ADD COLUMN note VARCHAR(20);\n"
    # 为 forward_increment_executes_once_and_requires_postcondition_before_receipt 准备 row 场景数据
    row = {
        "file": "v1.12.11__note.sql",
        "version": "1.12.11",
        "sha256": deploy.digest(source.encode()),
        "verify_sql": "SELECT note_schema_is_valid",
    }
    # 为 forward_increment_executes_once_and_requires_postcondition_before_receipt 准备 instance.run['plan']['forward_migr…
    instance.run["plan"]["forward_migrations"] = [row]
    # 为 forward_increment_executes_once_and_requires_postcondition_before_receipt 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "git_file", lambda *args: source.encode())

    # 定义函数 sql，接收 statement
    def sql(statement, **kwargs):
        # 通过 actions.append 维护 sql 的阶段集合，使后续成员处理基于最新状态
        actions.append(("sql", statement))
        # 将 verification、statement、row 交还调用方，作为 sql 的处理结果
        return verification if statement == row["verify_sql"] else ""

    # 为 forward_increment_executes_once_and_requires_postcondition_before_receipt 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance.db, "sql", sql)
    # 依据 verification 区分处理路径，保证 test_forward_increment_executes_once_and_requires_postcondition_before_receipt 只执行适用分支
    if verification == "1":
        # 调用 instance.install_database 完成 test_forward_increment_executes_once_and_requires_postcondition_before_receip…
        instance.install_database()
        # 核对 instance.run 满足 forward_increment_executes_once_and_requires_postcondition_before_receipt 的预期契约
        assert instance.run["database_verified"] is True
        # 核对 instance.run 满足 forward_increment_executes_once_and_requires_postcondition_before_receipt 的预期契约
        assert instance.run["state"]["migrations"]
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 forward_increment_executes_once_and_requires_postcondition_before_receipt 通过
        with pytest.raises(deploy.DeploymentError):
            # 调用 instance.install_database 完成 test_forward_increment_executes_once_and_requires_postcondition_before_re…
            instance.install_database()
        # 核对 instance.run.get 满足 forward_increment_executes_once_and_requires_postcondition_before_receipt 的预期契约
        assert not instance.run.get("database_verified")
        # 核对 instance.run 满足 forward_increment_executes_once_and_requires_postcondition_before_receipt 的预期契约
        assert not instance.run["state"]["migrations"]
    # 核对 source、event、actions、row 满足 forward_increment_executes_once_and_requires_postcondition_before_receipt 的预期契约
    assert [event[1] for event in actions if event[0] == "sql"] == [source, row["verify_sql"]]
    # 核对 any、event、actions 满足 forward_increment_executes_once_and_requires_postcondition_before_receipt 的预期契约
    assert not any(event[0] == "full" for event in actions)


# 验证 preflight_refuses_unmanaged_old_or_pending_state_before_host_access 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "mode,state,message",
    [
        ("upgrade", None, "verified current deployment state"),
        ("upgrade", {"pending_run": "uncertain-run"}, "regular private file"),
        ("upgrade", {"database_version": "1.12.9", "application_commit": "a" * 40}, "Unsupported database baseline"),
        ("install", {"database_version": "1.12.10", "application_commit": "a" * 40}, "empty deployment state"),
    ],
)
def test_preflight_refuses_unmanaged_old_or_pending_state_before_host_access(
    database_phase, monkeypatch, mode, state, message
):
    # 为 preflight_refuses_unmanaged_old_or_pending_state_before_host_access 准备 (instance, actions) 场景数据
    instance, actions = database_phase
    # 为 preflight_refuses_unmanaged_old_or_pending_state_before_host_access 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "state", lambda: state)
    # 为 preflight_refuses_unmanaged_old_or_pending_state_before_host_access 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "check_version_metadata", lambda: pytest.fail("invalid baseline reached host checks"))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 preflight_refuses_unmanaged_old_or_pending_state_before_host_access 通过
    with pytest.raises(deploy.DeploymentError, match=message):
        # 调用 instance.preflight 完成 test_preflight_refuses_unmanaged_old_or_pending_state_before_host_access 此阶段的边界操作
        instance.preflight(mode)
    # 核对 actions 满足 preflight_refuses_unmanaged_old_or_pending_state_before_host_access 的预期契约
    assert actions == []


# 验证 normal_database_phase_never_targets_system_schema 场景，使用独立测试输入和断言
@pytest.mark.parametrize("name", ["mysql", "sys", "information_schema", "performance_schema"])
def test_normal_database_phase_never_targets_system_schema(database_phase, name):
    # 为 normal_database_phase_never_targets_system_schema 准备 (instance, actions) 场景数据
    instance, actions = database_phase
    # 为 normal_database_phase_never_targets_system_schema 准备 instance.db.name 场景数据
    instance.db.name = name
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 normal_database_phase_never_targets_system_schema 通过
    with pytest.raises(deploy.DeploymentError, match="System/non-application"):
        # 调用 instance.install_database 完成 test_normal_database_phase_never_targets_system_schema 此阶段的边界操作
        instance.install_database()
    # 核对 actions 满足 normal_database_phase_never_targets_system_schema 的预期契约
    assert actions == []
