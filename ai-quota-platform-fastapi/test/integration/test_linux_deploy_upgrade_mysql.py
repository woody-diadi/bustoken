"""Normal upgrades preserve real owned MySQL business data and Redis keys.

Only process-owned private servers and random schemas are selected. The tests
exercise deployment SQL/journals and Redis probes, not host systemd acceptance.
"""

# 装配 nullcontext 依赖，使 test_linux_deploy_upgrade_mysql 使用标准接口完成其职责
from contextlib import nullcontext

# 装配 deepcopy 依赖，使 test_linux_deploy_upgrade_mysql 使用标准接口完成其职责
from copy import deepcopy

# 装配 dataclass 依赖，使 test_linux_deploy_upgrade_mysql 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 json 依赖，使 test_linux_deploy_upgrade_mysql 使用标准接口完成其职责
import json

# 装配 os 依赖，使 test_linux_deploy_upgrade_mysql 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_linux_deploy_upgrade_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 pwd 依赖，使 test_linux_deploy_upgrade_mysql 使用标准接口完成其职责
import pwd

# 装配 secrets 依赖，使 test_linux_deploy_upgrade_mysql 使用标准接口完成其职责
import secrets

# 装配 sys 依赖，使 test_linux_deploy_upgrade_mysql 使用标准接口完成其职责
import sys

# 装配 Any 依赖，使 test_linux_deploy_upgrade_mysql 使用标准接口完成其职责
from typing import Any

# 装配 uuid4 依赖，使 test_linux_deploy_upgrade_mysql 使用标准接口完成其职责
from uuid import uuid4

# 装配 pytest 依赖，使 test_linux_deploy_upgrade_mysql 使用标准接口完成其职责
import pytest

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
import redis

# 复用真实实现 test.integration.test_reset_beta_mysql，避免在本模块复制其规则
from test.integration.test_reset_beta_mysql import (
    APP,
    OTHER_REDIS_DB,
    SELECTED_REDIS_DB,
    _accounts_digest,
    _git,
)

# 复用真实实现 test.integration.test_reset_beta_mysql，避免在本模块复制其规则
from test.integration.test_reset_beta_mysql import (
    owned_services as owned_services,
)

# 复用真实实现 test.integration.test_reset_beta_mysql，避免在本模块复制其规则
from test.integration.test_reset_beta_mysql import (
    release_source as release_source,
)

# 装配 deploy 依赖，使 test_linux_deploy_upgrade_mysql 使用标准接口完成其职责
from tools import linux_deploy as deploy

# 装配 reset 依赖，使 test_linux_deploy_upgrade_mysql 使用标准接口完成其职责
from tools import reset_beta as reset


# 为 linux_deploy_upgrade_mysql 准备 pytestmark 场景数据
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.environ.get("RUN_ISOLATED_MYSQL") != "1", reason="Requires owned MySQL and Redis"),
]


# 定义 UpgradeCase，集中描述该类型的数据与行为
@dataclass
class UpgradeCase:
    # 固定 instance 的字段类型边界，供构造与后续校验保持一致
    instance: Any
    # 固定 selected 的字段类型边界，供构造与后续校验保持一致
    selected: Any
    # 固定 other 的字段类型边界，供构造与后续校验保持一致
    other: Any
    # 固定 source 的字段类型边界，供构造与后续校验保持一致
    source: Path
    # 固定 revision 的字段类型边界，供构造与后续校验保持一致
    revision: str
    # 固定 release 的字段类型边界，供构造与后续校验保持一致
    release: dict[str, Any]
    # 固定 baseline 的字段类型边界，供构造与后续校验保持一致
    baseline: dict[str, Any]
    # 固定 sql_calls 的字段类型边界，供构造与后续校验保持一致
    sql_calls: list[str]
    # 固定 environment_bytes 的字段类型边界，供构造与后续校验保持一致
    environment_bytes: bytes

    # 定义函数 data，接收 self
    def data(self):
        # 为 data 准备 db 场景数据
        db = self.instance.db
        # 将 db.sql、self.selected.get、self.selected.lrange、self.ot… 交还调用方，作为 data 的处理结果
        return {
            "user": db.sql(
                "SELECT id,username,password_hash,enterprise_id,auth_version,is_active FROM users ORDER BY id",
                database=db.name,
            ),
            "balance": db.sql(
                "SELECT enterprise_id,quota_account_id,credited_quota_eq,debited_quota_eq,"
                "reserved_quota_eq,available_quota_eq,version FROM quota_balance_projections ORDER BY id",
                database=db.name,
            ),
            "session": self.selected.get("retained-auth-session"),
            "queue": self.selected.lrange("retained-settlement-queue", 0, -1),
            "other": self.other.get("unrelated-application"),
        }


# 定义函数 upgrade_case，接收 tmp_path, monkeypatch, owned_services, release_source
@pytest.fixture
def upgrade_case(tmp_path, monkeypatch, owned_services, release_source):
    # 为 upgrade_case 准备 (source, revision, release) 场景数据
    source, revision, release = release_source
    # 为 upgrade_case 准备 schema 场景数据
    schema = "upgrade_" + uuid4().hex[:20]
    # 为 upgrade_case 准备 cache 场景数据
    cache = owned_services["cache"]
    # 为 upgrade_case 准备 endpoint 场景数据
    endpoint = owned_services["mysql"]
    # Runtime probes receive only this private server's endpoint and credentials.
    environment = tmp_path / "application.env"
    # 通过 environment.write_text 交付 upgrade_case 的输出，使调用方或后续步骤取得结果
    environment.write_text(
        "DEBUG=true\nREDIS_HOST=127.0.0.1\n"
        f"REDIS_PORT={cache.port}\nREDIS_PASSWORD={cache.password}\nREDIS_DB={SELECTED_REDIS_DB}\n"
        f"MYSQL_HOST={endpoint.host}\nMYSQL_PORT={endpoint.port}\nMYSQL_DB={schema}\n"
        f"SECRET_KEY={secrets.token_hex(24)}\nAUTH_TOKEN_NOT_BEFORE=100\n"
    )
    # 调用 environment.chmod 完成 upgrade_case 此阶段的边界操作
    environment.chmod(0o600)
    # 为 upgrade_case 准备 config 场景数据
    config = {
        "project_dir": str(source),
        "state_dir": str(tmp_path / "state"),
        "runtime_user": pwd.getpwuid(os.geteuid()).pw_name,
        "api_services": [],
        "poller_services": [],
        "database": schema,
        "mysql_defaults_file": str(owned_services["credentials"]),
        "environment_file": str(environment),
        "venv": str(Path(sys.executable).parent.parent),
    }
    # 为 upgrade_case 准备 instance 场景数据
    instance = deploy.Deployment(config, source, revision, source / "deploy.sh")
    # 为 upgrade_case 准备 instance.run_dir 场景数据
    instance.run_dir = tmp_path / "state/runs/owned-upgrade"
    # 调用 instance.run_dir.mkdir 完成 upgrade_case 此阶段的边界操作
    instance.run_dir.mkdir(parents=True)
    # 为 upgrade_case 准备 instance.log 场景数据
    instance.log = instance.run_dir / "commands.log"
    # 为 upgrade_case 准备 instance.db.log 场景数据
    instance.db.log = instance.log
    # Build the baseline through the actual standalone reset database phase.
    # Its database receipts then flow into normal deployment without translation.
    reset_instance = reset.ResetDeployment(config, source, revision, source / "reset-beta.sh")
    # 为 upgrade_case 准备 reset_instance.run_dir 场景数据
    reset_instance.run_dir = tmp_path / "state/runs/owned-reset-baseline"
    # 调用 reset_instance.run_dir.mkdir 完成 upgrade_case 此阶段的边界操作
    reset_instance.run_dir.mkdir(parents=True)
    # 为 upgrade_case 准备 reset_instance.log 场景数据
    reset_instance.log = reset_instance.run_dir / "commands.log"
    # 为 upgrade_case 准备 reset_instance.db.log 场景数据
    reset_instance.db.log = reset_instance.log
    # 为 upgrade_case 准备 reset_instance.run 场景数据
    reset_instance.run = {
        "id": "owned-reset-baseline",
        "phase": "prepared",
        "services_touched": False,
        "state": {"format_version": deploy.FORMAT, "project_dir": str(source)},
        "target_structure": owned_services["expected"],
        "plan": {
            "mode": "rebuild",
            "reset_database": schema,
            "reset_redis_db": SELECTED_REDIS_DB,
            "database_identity": reset_instance.db.identity(),
            "target_version": release["version"],
            "target_release": dict(release),
        },
    }
    # 为 upgrade_case 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(reset_instance, "check_lock", lambda: None)
    # 为 upgrade_case 准备 redis_state 场景数据
    redis_state = reset_instance.redis_probe(python=Path(sys.executable), directory=APP)
    # 调用 reset_instance.install_database 完成 upgrade_case 此阶段的边界操作
    reset_instance.install_database(redis_state, APP, Path(sys.executable))
    # 为 upgrade_case 准备 reset_baseline 场景数据
    reset_baseline = deepcopy(reset_instance.run["state"])
    # 核对 reset_baseline、release 满足 upgrade_case 的预期契约
    assert reset_baseline["database_version"] == release["version"]
    # 核对 reset_baseline 满足 upgrade_case 的预期契约
    assert reset_baseline["migrations"] == []
    # 调用 instance.db.sql 完成 upgrade_case 此阶段的边界操作
    instance.db.sql(
        "INSERT INTO users(id,username,password_hash,role,enterprise_id,is_active,auth_version) "
        "VALUES(73,'retained-user','test-only-password-verifier','employee',1,1,7);"
        "UPDATE quota_balance_projections SET credited_quota_eq=100,debited_quota_eq=20,"
        "reserved_quota_eq=3,available_quota_eq=77,version=9;",
        database=schema,
    )
    # 按此处筛选与映射规则准备 (selected, other)，限定后续处理的数据范围
    selected, other = [
        redis.Redis(host="127.0.0.1", port=cache.port, password=cache.password, db=index, decode_responses=True)
        for index in (SELECTED_REDIS_DB, OTHER_REDIS_DB)
    ]
    # 调用 selected.flushdb 完成 upgrade_case 此阶段的边界操作
    selected.flushdb()
    # 调用 other.flushdb 完成 upgrade_case 此阶段的边界操作
    other.flushdb()
    # 调用 selected.set 完成 upgrade_case 此阶段的边界操作
    selected.set("retained-auth-session", "existing-session")
    # 调用 selected.rpush 完成 upgrade_case 此阶段的边界操作
    selected.rpush("retained-settlement-queue", "unsettled-attempt-a", "unsettled-attempt-b")
    # 调用 other.set 完成 upgrade_case 此阶段的边界操作
    other.set("unrelated-application", "unchanged")
    # 为 upgrade_case 准备 baseline 场景数据
    baseline = {
        **reset_baseline,
        "format_version": deploy.FORMAT,
        "project_dir": str(source),
        "database_identity": instance.db.identity(),
        "database_version": release["version"],
        "application_version": release["version"],
        "application_commit": revision,
        "pending_run": None,
    }
    # 为 upgrade_case 准备 instance.run 场景数据
    instance.run = {
        "id": "owned-upgrade",
        "operation": "normal-deployment",
        "phase": "prepared",
        "services_touched": False,
        "database_changed": False,
        "state": deepcopy(baseline),
        "target_structure": owned_services["expected"],
        "plan": {
            "mode": "upgrade",
            "target_version": release["version"],
            "target_release": dict(release),
            "database_identity": instance.db.identity(),
            "baseline": deepcopy(baseline),
            "database_version": release["version"],
            "forward_migrations": [],
        },
    }
    # 调用 deploy.atomic_json 完成 upgrade_case 此阶段的边界操作
    deploy.atomic_json(instance.state_file, baseline)
    # 为 upgrade_case 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "check_lock", lambda: None)
    # 为 upgrade_case 准备 calls 场景数据
    calls = []
    # 为 upgrade_case 准备 original_sql 场景数据
    original_sql = instance.db.sql

    # 定义函数 record_sql，接收 sql
    def record_sql(sql, **kwargs):
        # 通过 calls.append 维护 record_sql 的阶段集合，使后续成员处理基于最新状态
        calls.append(sql)
        # 将 original_sql、sql、kwargs 交还调用方，作为 record_sql 的处理结果
        return original_sql(sql, **kwargs)

    # 为 upgrade_case 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance.db, "sql", record_sql)
    # 为 upgrade_case 准备 case 场景数据
    case = UpgradeCase(instance, selected, other, source, revision, release, baseline, calls, environment.read_bytes())
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 case
        yield case
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Only this fixture-generated schema and private Redis databases are cleaned up.
        original_sql(f"DROP DATABASE IF EXISTS `{schema}`")
        # 逐轮处理 selected、other，使 upgrade_case 按声明的范围推进
        for client in (selected, other):
            # 调用 client.flushdb 完成 upgrade_case 此阶段的边界操作
            client.flushdb()
            # 完成 client.close 的资源收尾，避免 upgrade_case 结束后继续占用该资源
            client.close()


# 验证 current_upgrade_preserves_users_balances_sessions_and_queues 场景，使用独立测试输入和断言
def test_current_upgrade_preserves_users_balances_sessions_and_queues(upgrade_case):
    # 为 current_upgrade_preserves_users_balances_sessions_and_queues 准备 case 场景数据
    case = upgrade_case
    # 为 current_upgrade_preserves_users_balances_sessions_and_queues 准备 before 场景数据
    before = case.data()
    # 为 current_upgrade_preserves_users_balances_sessions_and_queues 准备 accounts 场景数据
    accounts = _accounts_digest(case.instance.db)
    # 为 current_upgrade_preserves_users_balances_sessions_and_queues 准备 redis_before 场景数据
    redis_before = case.instance.redis_probe(python=Path(sys.executable), directory=APP)
    # 调用 case.instance.install_database 完成 test_current_upgrade_preserves_users_balances_sessions_and_queues 此阶段的边界操作
    case.instance.install_database()
    # 核对 redis_before、case.instance.redis_probe、APP、Path、sys.executable 满足 current_upgrade_preserves_users_balances_ses…
    assert case.instance.redis_probe(python=Path(sys.executable), directory=APP) == redis_before
    # 核对 before、case.data 满足 current_upgrade_preserves_users_balances_sessions_and_queues 的预期契约
    assert case.data() == before
    # 核对 accounts、_accounts_digest、case.instance.db 满足 current_upgrade_preserves_users_balances_sessions_and_queues 的预期…
    assert _accounts_digest(case.instance.db) == accounts
    # 核对 case.environment_bytes、Path(…).read_bytes、Path、case.instance.con… 满足 current_upgrade_preserves_users_balances_…
    assert Path(case.instance.config["environment_file"]).read_bytes() == case.environment_bytes
    # 核对 all、sql.lstrip(…).upper(…).startswith、case.sql_calls、sql.lstrip(… 满足 current_upgrade_preserves_users_balances_…
    assert all(sql.lstrip().upper().startswith("SELECT") for sql in case.sql_calls)
    # 核对 any、sql、case.sql_calls、sql.upper 满足 current_upgrade_preserves_users_balances_sessions_and_queues 的预期契约
    assert not any("DROP DATABASE" in sql.upper() or "TRUNCATE" in sql.upper() for sql in case.sql_calls)
    # 核对 case.instance.run 满足 current_upgrade_preserves_users_balances_sessions_and_queues 的预期契约
    assert case.instance.run["state"]["migrations"] == []


@pytest.mark.parametrize("record", [False, True])
def test_manual_current_verification_preserves_real_database_and_redis(
    upgrade_case, owned_services, tmp_path, monkeypatch, record,
):
    """Use real schema/app credentials/Redis; host systemd/HTTP checks remain unit-tested boundaries."""
    # 为 manual_current_verification_preserves_real_database_and_redis 准备 (case, instance) 场景数据
    case, instance = upgrade_case, upgrade_case.instance
    # 为 manual_current_verification_preserves_real_database_and_redis 准备 environment 场景数据
    environment = Path(instance.config["environment_file"])
    # 把资源使用限定在 environment.open('a') 内，退出时交还上下文管理器收尾
    with environment.open("a") as target:
        # 通过 target.write 交付 test_manual_current_verification_preserves_real_database_and_redis 的输出，使调用方或后续步骤取得结果
        target.write(f"MYSQL_USER={owned_services['account']}\nMYSQL_PASSWORD={owned_services['password']}\n")
    # Current full/seed intentionally has no administrator; add a private fixture administrator.
    instance.db.sql("UPDATE users SET role='admin' WHERE id=73", database=instance.db.name)
    # 调用 deploy.configure_split_layout 完成 test_manual_current_verification_preserves_real_database_and_redis 此阶段的边界操作
    deploy.configure_split_layout(instance.config)
    # 通过 instance.config.update 维护 test_manual_current_verification_preserves_real_database_and_redis 的阶段集合，使后续成员处理基于最新…
    instance.config.update({
        "python": sys.executable, "host_memory_mb": 3719, "reserved_memory_mb": 512,
        "frontend_dist": str(tmp_path / "dist"), "frontend_health_url": "https://fixture.example.invalid/",
    })
    # 为 manual_current_verification_preserves_real_database_and_redis 准备 instance.units 场景数据
    instance.units = instance.config["api_services"] + instance.config["poller_services"]
    # 为 manual_current_verification_preserves_real_database_and_redis 准备 instance.config_path 场景数据
    instance.config_path = tmp_path / "profile.json"
    # 调用 deploy.atomic_json 完成 test_manual_current_verification_preserves_real_database_and_redis 此阶段的边界操作
    deploy.atomic_json(instance.config_path, instance.config)
    # 为 manual_current_verification_preserves_real_database_and_redis 准备 index 场景数据
    index = tmp_path / "dist/index.html"
    # 调用 index.parent.mkdir 完成 test_manual_current_verification_preserves_real_database_and_redis 此阶段的边界操作
    index.parent.mkdir()
    # 通过 index.write_bytes 交付 test_manual_current_verification_preserves_real_database_and_redis 的输出，使调用方或后续步骤取得结果
    index.write_bytes(b"<html>current-fixture</html>\n")
    # 为 manual_current_verification_preserves_real_database_and_redis 准备 old 场景数据
    old = {**case.baseline, "database_version": "1.12.8", "application_version": "1.12.8",
           "application_commit": "a" * 40, "last_phase": "completed"}
    # 调用 deploy.atomic_json 完成 test_manual_current_verification_preserves_real_database_and_redis 此阶段的边界操作
    deploy.atomic_json(instance.state_file, old)
    # 保存 before_state 的本次读取快照，后续校验以同一份输入为准
    before_state = instance.state_file.read_bytes()
    # 为 manual_current_verification_preserves_real_database_and_redis 准备 (before_data, before_accounts, before_env) 场景数据
    before_data, before_accounts, before_env = case.data(), _accounts_digest(instance.db), environment.read_bytes()
    # 保存 before_profile 的本次读取快照，后续校验以同一份输入为准
    before_profile = instance.config_path.read_bytes()
    # 为 manual_current_verification_preserves_real_database_and_redis 准备 (real_app_command, real_redis_probe) 场景数据
    real_app_command, real_redis_probe = instance.app_command, instance.redis_probe

    # 定义函数 app_command，接收 args
    def app_command(args, **kwargs):
        # 依据 kwargs 区分处理路径，保证 app_command 只执行适用分支
        if kwargs["label"] in {"application database identity", "Redis read-only identity"}:
            # 为 app_command 准备 kwargs['directory'] 场景数据
            kwargs["directory"] = APP
            # 将 real_app_command、args、kwargs 交还调用方，作为 app_command 的处理结果
            return real_app_command(args, **kwargs)
        # 将 此分支约定的值 交还调用方，作为 app_command 的处理结果
        return b"host prerequisite is covered separately\n"

    # 为 manual_current_verification_preserves_real_database_and_redis 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "app_command", app_command)
    # 为 manual_current_verification_preserves_real_database_and_redis 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "redis_probe", lambda **kwargs: real_redis_probe(python=Path(sys.executable), directory=APP, **kwargs))
    # 为 manual_current_verification_preserves_real_database_and_redis 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "locked", lambda: nullcontext())
    # 为 manual_current_verification_preserves_real_database_and_redis 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "publication_boundaries", lambda *_: None)
    # 按此处筛选与映射规则准备 snapshots，限定后续处理的数据范围
    snapshots = {name: {"active": True, "missing": False} for name in instance.units}
    # 为 manual_current_verification_preserves_real_database_and_redis 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "service_snapshot", lambda _: deepcopy(snapshots))
    # 为 manual_current_verification_preserves_real_database_and_redis 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "current_runtime_processes", lambda *_: {name: {"pid": index + 1} for index, name in enumerate(instance.units)})
    # 为 manual_current_verification_preserves_real_database_and_redis 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "no_unmanaged_writers", lambda: None)
    # 为 manual_current_verification_preserves_real_database_and_redis 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "validate_worker_job_coverage", lambda *_: None)
    # 为 manual_current_verification_preserves_real_database_and_redis 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "http_ready", lambda _: True)
    # 为 manual_current_verification_preserves_real_database_and_redis 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "worker_check", lambda *_: None)
    # 为 manual_current_verification_preserves_real_database_and_redis 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "verify_spool", lambda: None)
    # 为 manual_current_verification_preserves_real_database_and_redis 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(instance, "verify_frontend", lambda: None)
    # 为 manual_current_verification_preserves_real_database_and_redis 准备 real_command 场景数据
    real_command = deploy.command
    # 为 manual_current_verification_preserves_real_database_and_redis 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "command", lambda args, **kwargs: index.read_bytes() + b"\n200" if args[0] == "curl" else real_command(args, **kwargs))
    # 通过 case.sql_calls.clear 维护 test_manual_current_verification_preserves_real_database_and_redis 的阶段集合，使后续成员处理基于最新状态
    case.sql_calls.clear()

    # 为 manual_current_verification_preserves_real_database_and_redis 准备 report 场景数据
    report = instance.verify_current(record=record)

    # 核对 record、report 满足 manual_current_verification_preserves_real_database_and_redis 的预期契约
    assert report["registered"] is record
    # 核对 before_data、case.data 满足 manual_current_verification_preserves_real_database_and_redis 的预期契约
    assert case.data() == before_data
    # 核对 before_accounts、_accounts_digest、instance.db 满足 manual_current_verification_preserves_real_database_and_redis …
    assert _accounts_digest(instance.db) == before_accounts
    # 核对 before_env、before_profile、environment.read_bytes、instance.config… 满足 manual_current_verification_preserves_rea…
    assert environment.read_bytes() == before_env and instance.config_path.read_bytes() == before_profile
    # 核对 any、sql、case.sql_calls、sql.upper、instance.db.name 满足 manual_current_verification_preserves_real_database_and_r…
    assert not any("UPDATE " in sql.upper() or "INSERT " in sql.upper() or "TRUNCATE " in sql.upper()
                   or f"DROP DATABASE `{instance.db.name}`" in sql for sql in case.sql_calls)
    # 依据 record 区分处理路径，保证 test_manual_current_verification_preserves_real_database_and_redis 只执行适用分支
    if record:
        # 恢复 state 的结构化输入，后续逻辑只处理解析后的数据形状
        state = json.loads(instance.state_file.read_text())
        # 核对 state、instance.db.identity 满足 manual_current_verification_preserves_real_database_and_redis 的预期契约
        assert state["database_identity"] == instance.db.identity()
        # 核对 state、instance.db.fingerprint 满足 manual_current_verification_preserves_real_database_and_redis 的预期契约
        assert state["schema_sha256"] == instance.db.fingerprint()
        # 核对 state 满足 manual_current_verification_preserves_real_database_and_redis 的预期契约
        assert state["application_version"] == state["database_version"] == "1.12.10"
        # 核对 case.revision、state 满足 manual_current_verification_preserves_real_database_and_redis 的预期契约
        assert state["application_commit"] == case.revision
        # 核对 state 满足 manual_current_verification_preserves_real_database_and_redis 的预期契约
        assert state["migrations"] == [] and state["pending_run"] is None
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 before_state、instance.state_file.read_bytes 满足 manual_current_verification_preserves_real_database_and_red…
        assert instance.state_file.read_bytes() == before_state


def _future_release(case, tmp_path, *, broken=False):
    """Create reviewed future SQL only in a private Git fixture, never the source checkout."""
    # 为 _future_release 准备 repo 场景数据
    repo = tmp_path / ("broken-future-release" if broken else "future-release")
    # 调用 _git 完成 _future_release 此阶段的边界操作
    _git(case.source, "clone", "--no-local", str(case.source), str(repo))
    # 为 _future_release 准备 application 场景数据
    application = repo / deploy.APP
    # 为 _future_release 准备 pyproject 场景数据
    pyproject = application / "pyproject.toml"
    # 通过 pyproject.write_text 交付 _future_release 的输出，使调用方或后续步骤取得结果
    pyproject.write_text(pyproject.read_text().replace('version = "1.12.10"', 'version = "1.12.11"', 1))
    # 逐轮处理 此处限定的输入，使 _future_release 按声明的范围推进
    for name in ("frontend/package.json", "frontend/package-lock.json", "docs/documentation.json"):
        # 为 _future_release 准备 path 场景数据
        path = application / name
        # 恢复 value 的结构化输入，后续逻辑只处理解析后的数据形状
        value = json.loads(path.read_text())
        # 为 _future_release 准备 value['version'] 场景数据
        value["version"] = "1.12.11"
        # 依据 name.endswith 区分处理路径，保证 _future_release 只执行适用分支
        if name.endswith("package-lock.json"):
            # 为 _future_release 准备 value['packages']['']['version'] 场景数据
            value["packages"][""]["version"] = "1.12.11"
        # 通过 path.write_text 交付 _future_release 的输出，使调用方或后续步骤取得结果
        path.write_text(json.dumps(value))
    # 固定 ddl 的完整文本契约，避免处理时改变原有语法或占位符
    ddl = "ALTER TABLE users ADD COLUMN upgrade_counter INT NOT NULL DEFAULT 0;\n"
    # 为 _future_release 准备 full 场景数据
    full = application / "docs/sql/full/initial_schema.sql"
    # 通过 full.write_text 交付 _future_release 的输出，使调用方或后续步骤取得结果
    full.write_text(full.read_text() + "\nUSE `tokenplatform`;\n" + ddl)
    # Forward scripts run in the controller-selected schema, just like production increments.
    sql = ddl + "UPDATE users SET upgrade_counter=upgrade_counter+1;\n"
    # 依据 broken 区分处理路径，保证 _future_release 只执行适用分支
    if broken:
        # 推进 sql 的累计状态，让后续判定包含本轮处理结果
        sql += "SELECT * FROM deliberately_missing_upgrade_table;\nUPDATE users SET upgrade_counter=999;\n"
    # 为 _future_release 准备 migration 场景数据
    migration = application / "migrations/v1.12.11__owned_fixture.sql"
    # 通过 migration.write_text 交付 _future_release 的输出，使调用方或后续步骤取得结果
    migration.parent.mkdir(parents=True, exist_ok=True)
    migration.write_text(sql)
    # 为 _future_release 准备 entry 场景数据
    entry = {
        "version": "1.12.11",
        "file": migration.name,
        "sha256": deploy.digest(sql.encode()),
        "baseline": "Verified 1.12.10 owned fixture",
        "code_only_rollback": False,
        "verify_sql": "SELECT COUNT(*)=1 FROM information_schema.columns WHERE table_schema=DATABASE() "
        "AND table_name='users' AND column_name='upgrade_counter'",
    }
    # 通过 BinOp.write_text 交付 _future_release 的输出，使调用方或后续步骤取得结果
    (application / "release-migrations.json").write_text(
        json.dumps(
            {
                "format_version": 1,
                "automatic_series": "1.12",
                "migrations": [entry],
            }
        )
    )
    # 调用 _git 完成 _future_release 此阶段的边界操作
    _git(repo, "add", ".")
    # 调用 _git 完成 _future_release 此阶段的边界操作
    _git(
        repo,
        "-c",
        "user.name=Owned forward SQL test",
        "-c",
        "user.email=upgrade@example.invalid",
        "commit",
        "-m",
        "future fixture",
    )
    # 为 _future_release 准备 revision 场景数据
    revision = _git(repo, "rev-parse", "HEAD")
    # 为 _future_release 准备 case.instance.repo 场景数据
    case.instance.repo = repo
    # 为 _future_release 准备 case.instance.app 场景数据
    case.instance.app = application
    # 为 _future_release 准备 case.instance.config['project_dir'] 场景数据
    case.instance.config["project_dir"] = str(repo)
    # 为 _future_release 准备 case.instance.run['state']['project_dir'] 场景数据
    case.instance.run["state"]["project_dir"] = str(repo)
    # 为 _future_release 准备 case.instance.run['plan']['baseline']['project_dir'] 场景数据
    case.instance.run["plan"]["baseline"]["project_dir"] = str(repo)
    # 为 _future_release 准备 case.instance.revision 场景数据
    case.instance.revision = revision
    # 为 _future_release 准备 target 场景数据
    target = deploy.current_release(repo, revision)
    # 为 _future_release 准备 case.instance.run['target_structure'] 场景数据
    case.instance.run["target_structure"] = case.instance.db.reference(full.read_text())
    case.sql_calls.clear()  # Reference schemas are owned fixtures, outside the upgrade itself.
    # 通过 case.instance.run[索引].update 维护 _future_release 的阶段集合，使后续成员处理基于最新状态
    case.instance.run["plan"].update(
        target_version=target["version"],
        target_release=target,
        forward_migrations=deploy.forward_migrations(repo, revision, case.release["version"]),
    )
    # 将 entry 交还调用方，作为 _future_release 的处理结果
    return entry


# 验证 forward_upgrade_executes_reviewed_sql_once_and_preserves_business_data 场景，使用独立测试输入和断言
def test_forward_upgrade_executes_reviewed_sql_once_and_preserves_business_data(upgrade_case, tmp_path):
    # 为 forward_upgrade_executes_reviewed_sql_once_and_preserves_business_data 准备 case 场景数据
    case = upgrade_case
    # 为 forward_upgrade_executes_reviewed_sql_once_and_preserves_business_data 准备 before 场景数据
    before = case.data()
    # 为 forward_upgrade_executes_reviewed_sql_once_and_preserves_business_data 准备 entry 场景数据
    entry = _future_release(case, tmp_path)
    # 调用 case.instance.install_database 完成 test_forward_upgrade_executes_reviewed_sql_once_and_preserves_business_data …
    case.instance.install_database()
    # 核对 before、case.data 满足 forward_upgrade_executes_reviewed_sql_once_and_preserves_business_data 的预期契约
    assert case.data() == before
    # 核对 case.instance.db.sql、case.instance.db.name 满足 forward_upgrade_executes_reviewed_sql_once_and_preserves_busines…
    assert case.instance.db.sql("SELECT upgrade_counter FROM users WHERE id=73", database=case.instance.db.name) == "1"
    # 为 forward_upgrade_executes_reviewed_sql_once_and_preserves_business_data 准备 state 场景数据
    state = case.instance.run["state"]
    # 核对 state 满足 forward_upgrade_executes_reviewed_sql_once_and_preserves_business_data 的预期契约
    assert state["database_version"] == "1.12.11"
    # 核对 len、state 满足 forward_upgrade_executes_reviewed_sql_once_and_preserves_business_data 的预期契约
    assert len(state["migrations"]) == 1
    # 核对 all、key、entry、state 满足 forward_upgrade_executes_reviewed_sql_once_and_preserves_business_data 的预期契约
    assert all(state["migrations"][0][key] == entry[key] for key in ("version", "file", "sha256"))
    # 核对 any、sql、case.sql_calls、sql.upper 满足 forward_upgrade_executes_reviewed_sql_once_and_preserves_business_data 的预期…
    assert not any("DROP DATABASE" in sql.upper() or "TRUNCATE" in sql.upper() for sql in case.sql_calls)
    # A later deployment selecting this verified version contains no forward SQL.
    case.instance.run["plan"].update(
        baseline=deepcopy(state),
        forward_migrations=deploy.forward_migrations(case.instance.repo, case.instance.revision, "1.12.11"),
    )
    # 调用 case.instance.install_database 完成 test_forward_upgrade_executes_reviewed_sql_once_and_preserves_business_data …
    case.instance.install_database()
    # 核对 case.instance.db.sql、case.instance.db.name 满足 forward_upgrade_executes_reviewed_sql_once_and_preserves_busines…
    assert case.instance.db.sql("SELECT upgrade_counter FROM users WHERE id=73", database=case.instance.db.name) == "1"
    # 核对 len、case.instance.run 满足 forward_upgrade_executes_reviewed_sql_once_and_preserves_business_data 的预期契约
    assert len(case.instance.run["state"]["migrations"]) == 1
    # 核对 before、case.data 满足 forward_upgrade_executes_reviewed_sql_once_and_preserves_business_data 的预期契约
    assert case.data() == before


# 验证 failed_forward_sql_stops_without_replay_or_success_receipt 场景，使用独立测试输入和断言
def test_failed_forward_sql_stops_without_replay_or_success_receipt(upgrade_case, tmp_path):
    # 为 failed_forward_sql_stops_without_replay_or_success_receipt 准备 case 场景数据
    case = upgrade_case
    # 为 failed_forward_sql_stops_without_replay_or_success_receipt 准备 before 场景数据
    before = case.data()
    # 为 failed_forward_sql_stops_without_replay_or_success_receipt 准备 entry 场景数据
    entry = _future_release(case, tmp_path, broken=True)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 failed_forward_sql_stops_without_replay_or_success_receipt 通过
    with pytest.raises(deploy.DeploymentError, match="MySQL failed") as error:
        # 调用 case.instance.install_database 完成 test_failed_forward_sql_stops_without_replay_or_success_receipt 此阶段的边界操作
        case.instance.install_database()
    # 核对 before、case.data 满足 failed_forward_sql_stops_without_replay_or_success_receipt 的预期契约
    assert case.data() == before
    # 核对 case.instance.db.sql、case.instance.db.name 满足 failed_forward_sql_stops_without_replay_or_success_receipt 的预期契约
    assert case.instance.db.sql("SELECT upgrade_counter FROM users WHERE id=73", database=case.instance.db.name) == "1"
    # 为 failed_forward_sql_stops_without_replay_or_success_receipt 准备 state 场景数据
    state = case.instance.state()
    # 核对 state 满足 failed_forward_sql_stops_without_replay_or_success_receipt 的预期契约
    assert state["pending_run"] == "owned-upgrade"
    # 核对 state、case.release 满足 failed_forward_sql_stops_without_replay_or_success_receipt 的预期契约
    assert state["database_version"] == case.release["version"] and state["migrations"] == []
    # 核对 case.instance.run 满足 failed_forward_sql_stops_without_replay_or_success_receipt 的预期契约
    assert case.instance.run["phase"] == "migration_running"
    # 核对 entry、json.dumps、case.instance.run 满足 failed_forward_sql_stops_without_replay_or_success_receipt 的预期契约
    assert entry["file"] in json.dumps(case.instance.run["current_migration"])
    # 核对 sum、sql、case.sql_calls 满足 failed_forward_sql_stops_without_replay_or_success_receipt 的预期契约
    assert sum("UPDATE users SET upgrade_counter=upgrade_counter+1" in sql for sql in case.sql_calls) == 1
    # 核对 any、sql、case.sql_calls、sql.upper 满足 failed_forward_sql_stops_without_replay_or_success_receipt 的预期契约
    assert not any("DROP DATABASE" in sql.upper() for sql in case.sql_calls)
    # 调用 case.instance.failed 完成 test_failed_forward_sql_stops_without_replay_or_success_receipt 此阶段的边界操作
    case.instance.failed(error.value)
    # 核对 case.instance.run 满足 failed_forward_sql_stops_without_replay_or_success_receipt 的预期契约
    assert case.instance.run["phase"] == "failed"
    # 核对 case.instance.run 满足 failed_forward_sql_stops_without_replay_or_success_receipt 的预期契约
    assert case.instance.run["failed_at"] == "migration_running"
    # 为 failed_forward_sql_stops_without_replay_or_success_receipt 准备 calls_before_retry 场景数据
    calls_before_retry = list(case.sql_calls)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 failed_forward_sql_stops_without_replay_or_success_receipt 通过
    with pytest.raises(deploy.DeploymentError, match="Pending deployment"):
        # 调用 case.instance.preflight 完成 test_failed_forward_sql_stops_without_replay_or_success_receipt 此阶段的边界操作
        case.instance.preflight("upgrade")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 failed_forward_sql_stops_without_replay_or_success_receipt 通过
    with pytest.raises(deploy.DeploymentError, match="SQL is not verified"):
        # 调用 case.instance.preflight 完成 test_failed_forward_sql_stops_without_replay_or_success_receipt 此阶段的边界操作
        case.instance.preflight("upgrade", retry_run="owned-upgrade")
    # 核对 case.sql_calls、calls_before_retry 满足 failed_forward_sql_stops_without_replay_or_success_receipt 的预期契约
    assert case.sql_calls == calls_before_retry
