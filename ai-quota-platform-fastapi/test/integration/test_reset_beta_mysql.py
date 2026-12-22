"""Standalone beta reset acceptance confined to process-owned MySQL and Redis.

The real database installation phase, SQL client, journal and Redis subprocess
run unchanged. Host service/build/cleanup behavior belongs to separate tests.
No configured application endpoint or deployment credential is ever selected.
"""

# 装配 dataclass 依赖，使 test_reset_beta_mysql 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 json 依赖，使 test_reset_beta_mysql 使用标准接口完成其职责
import json

# 装配 os 依赖，使 test_reset_beta_mysql 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_reset_beta_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 pwd 依赖，使 test_reset_beta_mysql 使用标准接口完成其职责
import pwd

# 装配 secrets 依赖，使 test_reset_beta_mysql 使用标准接口完成其职责
import secrets

# 装配 subprocess 依赖，使 test_reset_beta_mysql 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 test_reset_beta_mysql 使用标准接口完成其职责
import sys

# 装配 Any 依赖，使 test_reset_beta_mysql 使用标准接口完成其职责
from typing import Any

# 装配 uuid4 依赖，使 test_reset_beta_mysql 使用标准接口完成其职责
from uuid import uuid4

# 装配 pymysql 依赖，使 test_reset_beta_mysql 使用标准接口完成其职责
import pymysql

# 装配 pytest 依赖，使 test_reset_beta_mysql 使用标准接口完成其职责
import pytest

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
import redis

# 复用真实实现 test.support.recovery_mysql，避免在本模块复制其规则
from test.support.recovery_mysql import owned_mysql

# 复用真实实现 test.support.redis_server，避免在本模块复制其规则
from test.support.redis_server import owned_redis

# 装配 deploy 依赖，使 test_reset_beta_mysql 使用标准接口完成其职责
from tools import linux_deploy as deploy

# 装配 reset 依赖，使 test_reset_beta_mysql 使用标准接口完成其职责
from tools import reset_beta as reset


# 为 reset_beta_mysql 准备 pytestmark 场景数据
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.environ.get("RUN_ISOLATED_MYSQL") != "1", reason="Requires owned MySQL and Redis"),
]
# 为 reset_beta_mysql 准备 APP 场景数据
APP = Path(__file__).resolve().parents[2]
# 为 reset_beta_mysql 准备 SELECTED_REDIS_DB 场景数据
SELECTED_REDIS_DB = 11
# 为 reset_beta_mysql 准备 OTHER_REDIS_DB 场景数据
OTHER_REDIS_DB = 12


# 定义函数 _git，接收 repo
def _git(repo: Path, *args: str) -> str:
    # 将 subprocess.check_output(…).strip、subprocess.check_out… 交还调用方，作为 _git 的处理结果
    return subprocess.check_output(
        ["git", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false", "-C", str(repo), *args],
        stderr=subprocess.DEVNULL,
        text=True,
    ).strip()


@pytest.fixture(scope="module")
def release_source(tmp_path_factory):
    """Pin current full/seed in Git without supplying any historical migration."""
    # 为 release_source 准备 repo 场景数据
    repo = tmp_path_factory.mktemp("rebuild-release")
    # 逐轮处理 此处限定的输入，使 release_source 按声明的范围推进
    for name in (
        "pyproject.toml",
        "frontend/package.json",
        "frontend/package-lock.json",
        "docs/documentation.json",
        "docs/sql/full/initial_schema.sql",
        "docs/sql/seed/seed_data_full.sql",
    ):
        # 为 release_source 准备 destination 场景数据
        destination = repo / deploy.APP / name
        # 调用 destination.parent.mkdir 完成 release_source 此阶段的边界操作
        destination.parent.mkdir(parents=True, exist_ok=True)
        # 通过 destination.write_bytes 交付 release_source 的输出，使调用方或后续步骤取得结果
        destination.write_bytes((APP / name).read_bytes())
    # 为 release_source 准备 manifest 场景数据
    manifest = repo / deploy.SQL / "upgrades/manifest.json"
    # 调用 manifest.parent.mkdir 完成 release_source 此阶段的边界操作
    manifest.parent.mkdir(parents=True, exist_ok=True)
    # 通过 manifest.write_text 交付 release_source 的输出，使调用方或后续步骤取得结果
    manifest.write_text(json.dumps({"format_version": 1, "automatic_series": "1.12", "migrations": []}))
    # 调用 _git 完成 release_source 此阶段的边界操作
    _git(repo, "init", "-b", "main")
    # 调用 _git 完成 release_source 此阶段的边界操作
    _git(repo, "-c", "user.name=Isolated rebuild test", "-c", "user.email=rebuild@example.invalid", "add", ".")
    # 调用 _git 完成 release_source 此阶段的边界操作
    _git(
        repo,
        "-c",
        "user.name=Isolated rebuild test",
        "-c",
        "user.email=rebuild@example.invalid",
        "commit",
        "-m",
        "current full and seed",
    )
    # 为 release_source 准备 revision 场景数据
    revision = _git(repo, "rev-parse", "HEAD")
    # 将 repo、revision、deploy.current_release 交还调用方，作为 release_source 的处理结果
    return repo, revision, deploy.current_release(repo, revision)


@pytest.fixture(scope="module")
def owned_services(tmp_path_factory, release_source):
    """Each server proves its private datadir before this fixture performs SQL."""
    # 把资源使用限定在 owned_mysql('BUSTOKEN_REBUILD_TEST_PASSWORD'), owned_redis() 内，退出时交还上下文管理器收尾
    with owned_mysql("BUSTOKEN_REBUILD_TEST_PASSWORD") as endpoint, owned_redis() as cache:
        # 为 owned_services 准备 password 场景数据
        password = secrets.token_hex(24)
        # 为 owned_services 准备 account 场景数据
        account = "rebuild_" + uuid4().hex[:16]
        # This principal exists only inside the process-owned test server.
        with (
            pymysql.connect(host=endpoint.host, port=endpoint.port, user=endpoint.user, autocommit=True) as db,
            db.cursor() as cursor,
        ):
            # 调用 cursor.execute 完成 owned_services 此阶段的边界操作
            cursor.execute("CREATE USER %s@'localhost' IDENTIFIED BY %s", (account, password))
            # 调用 cursor.execute 完成 owned_services 此阶段的边界操作
            cursor.execute("GRANT ALL PRIVILEGES ON *.* TO %s@'localhost'", (account,))
        # 为 owned_services 准备 credentials 场景数据
        credentials = tmp_path_factory.mktemp("rebuild-credentials") / "mysql.cnf"
        # 通过 credentials.write_text 交付 owned_services 的输出，使调用方或后续步骤取得结果
        credentials.write_text(
            f"[client]\nhost={endpoint.host}\nport={endpoint.port}\nuser={account}\npassword={password}\nprotocol=tcp\n"
        )
        # 调用 credentials.chmod 完成 owned_services 此阶段的边界操作
        credentials.chmod(0o600)
        # 为 owned_services 准备 database 场景数据
        database = deploy.Database({"database": "unused_rebuild_reference", "mysql_defaults_file": str(credentials)})
        # 为 owned_services 准备 (source, revision, _) 场景数据
        source, revision, _ = release_source
        # 为 owned_services 准备 expected 场景数据
        expected = database.reference(
            deploy.git_file(source, revision, deploy.SQL + "/full/initial_schema.sql").decode()
        )
        # 向调用方逐项交付 {'mysql': endpoint, 'cache': cache, 'credentials': credentials, 'account': accoun…
        yield {
            "mysql": endpoint,
            "cache": cache,
            "credentials": credentials,
            "account": account,
            "password": password,
            "expected": expected,
        }


# 定义 RebuildCase，集中描述该类型的数据与行为
@dataclass
class RebuildCase:
    # 固定 instance 的字段类型边界，供构造与后续校验保持一致
    instance: Any
    # 固定 selected 的字段类型边界，供构造与后续校验保持一致
    selected: Any
    # 固定 other 的字段类型边界，供构造与后续校验保持一致
    other: Any
    # 固定 sentinel_schema 的字段类型边界，供构造与后续校验保持一致
    sentinel_schema: str
    # 固定 secrets 的字段类型边界，供构造与后续校验保持一致
    secrets: tuple[str, ...]
    # 固定 source 的字段类型边界，供构造与后续校验保持一致
    source: Path
    # 固定 revision 的字段类型边界，供构造与后续校验保持一致
    revision: str
    # 固定 sql_reads 的字段类型边界，供构造与后续校验保持一致
    sql_reads: list[str]

    # 定义函数 install，接收 self
    def install(self):
        # 为 install 准备 state 场景数据
        state = self.instance.redis_probe(python=Path(sys.executable), directory=APP)
        # 调用 self.instance.install_database 完成 install 此阶段的边界操作
        self.instance.install_database(state, APP, Path(sys.executable))

    # 定义函数 old_row，接收 self
    def old_row(self):
        # 将 self.instance.db.sql、self.instance.db.name 交还调用方，作为 old_row 的处理结果
        return self.instance.db.sql("SELECT username FROM users", database=self.instance.db.name)


# 定义函数 rebuild_case，接收 tmp_path, monkeypatch, owned_services, release_source
@pytest.fixture
def rebuild_case(tmp_path, monkeypatch, owned_services, release_source):
    # 为 rebuild_case 准备 (source, revision, release) 场景数据
    source, revision, release = release_source
    # 为 rebuild_case 准备 schema 场景数据
    schema = "rebuild_" + uuid4().hex[:20]
    # 为 rebuild_case 准备 sentinel_schema 场景数据
    sentinel_schema = "sentinel_" + uuid4().hex[:20]
    # 为 rebuild_case 准备 cache 场景数据
    cache = owned_services["cache"]
    # 为 rebuild_case 准备 app_secret 场景数据
    app_secret = secrets.token_hex(24)
    # 为 rebuild_case 准备 environment 场景数据
    environment = tmp_path / "application.env"
    # 通过 environment.write_text 交付 rebuild_case 的输出，使调用方或后续步骤取得结果
    environment.write_text(
        "DEBUG=true\nREDIS_HOST=127.0.0.1\n"
        f"REDIS_PORT={cache.port}\nREDIS_PASSWORD={cache.password}\nREDIS_DB={SELECTED_REDIS_DB}\n"
        f"MYSQL_DB={schema}\nSECRET_KEY={app_secret}\nJWT_SECRET_KEY={app_secret}\n"
    )
    # 调用 environment.chmod 完成 rebuild_case 此阶段的边界操作
    environment.chmod(0o600)
    # 为 rebuild_case 准备 config 场景数据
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
    # 为 rebuild_case 准备 instance 场景数据
    instance = reset.ResetDeployment(config, source, revision, source / "deploy.sh")
    # 为 rebuild_case 准备 instance.run_dir 场景数据
    instance.run_dir = tmp_path / "state/runs/owned-rebuild"
    # 调用 instance.run_dir.mkdir 完成 rebuild_case 此阶段的边界操作
    instance.run_dir.mkdir(parents=True)
    # 为 rebuild_case 准备 instance.log 场景数据
    instance.log = instance.run_dir / "commands.log"
    # 为 rebuild_case 准备 instance.db.log 场景数据
    instance.db.log = instance.log
    # 调用 instance.db.sql 完成 rebuild_case 此阶段的边界操作
    instance.db.sql(
        f"CREATE DATABASE `{schema}`; USE `{schema}`;"
        "CREATE TABLE users (id INT PRIMARY KEY, username VARCHAR(64));"
        "INSERT INTO users VALUES (1, 'legacy-user-must-disappear');"
        f"CREATE DATABASE `{sentinel_schema}`; USE `{sentinel_schema}`;"
        "CREATE TABLE keep_data (value VARCHAR(64)); INSERT INTO keep_data VALUES ('other-application');"
    )
    # 按此处筛选与映射规则准备 clients，限定后续处理的数据范围
    clients = [
        redis.Redis(host="127.0.0.1", port=cache.port, password=cache.password, db=index, decode_responses=True)
        for index in (SELECTED_REDIS_DB, OTHER_REDIS_DB)
    ]
    # 为 rebuild_case 准备 (selected, other) 场景数据
    selected, other = clients
    # 逐轮处理 clients，使 rebuild_case 按声明的范围推进
    for client in clients:
        # 调用 client.flushdb 完成 rebuild_case 此阶段的边界操作
        client.flushdb()
    # 调用 selected.set 完成 rebuild_case 此阶段的边界操作
    selected.set("old-auth-session", "selected-old-value")
    # 调用 selected.set 完成 rebuild_case 此阶段的边界操作
    selected.set("old-queue", "selected-old-queue")
    # 调用 other.set 完成 rebuild_case 此阶段的边界操作
    other.set("unrelated-application", "keep-other-value")
    # 为 rebuild_case 准备 instance.run 场景数据
    instance.run = {
        "id": "owned-rebuild",
        "phase": "prepared",
        "services_touched": False,
        "database_changed": False,
        "target_structure": owned_services["expected"],
        "state": {"format_version": deploy.FORMAT, "project_dir": str(source)},
        "plan": {
            "mode": "rebuild",
            "reset_database": schema,
            "reset_redis_db": SELECTED_REDIS_DB,
            "database_identity": instance.db.identity(),
            "target_version": release["version"],
            "target_release": dict(release),
        },
    }
    monkeypatch.setattr(instance, "check_lock", lambda: None)  # No host/root advisory-lock lifecycle is exercised here.
    # 为 rebuild_case 准备 reads 场景数据
    reads = []
    # 为 rebuild_case 准备 original_read 场景数据
    original_read = deploy.git_file

    # 定义函数 read_pinned，接收 repo, sha, path
    def read_pinned(repo, sha, path):
        # 依据 path.startswith、deploy.SQL 区分处理路径，保证 read_pinned 只执行适用分支
        if path.startswith(deploy.SQL + "/"):
            # 通过 reads.append 维护 read_pinned 的阶段集合，使后续成员处理基于最新状态
            reads.append(path)
            # 核对 path、deploy.SQL 满足 read_pinned 的预期契约
            assert path in {deploy.SQL + "/full/initial_schema.sql", deploy.SQL + "/seed/seed_data_full.sql"}
        # 将 original_read、repo、sha、path 交还调用方，作为 read_pinned 的处理结果
        return original_read(repo, sha, path)

    # 为 rebuild_case 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "git_file", read_pinned)
    # 为 rebuild_case 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(reset, "git_file", read_pinned)
    # 为 rebuild_case 准备 case 场景数据
    case = RebuildCase(
        instance,
        selected,
        other,
        sentinel_schema,
        (owned_services["password"], cache.password, app_secret),
        source,
        revision,
        reads,
    )
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 case
        yield case
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Names are freshly generated here; this server was proven private before any SQL.
        instance.db.sql(f"DROP DATABASE IF EXISTS `{schema}`; DROP DATABASE IF EXISTS `{sentinel_schema}`")
        # 逐轮处理 clients，使 rebuild_case 按声明的范围推进
        for client in clients:
            # 调用 client.flushdb 完成 rebuild_case 此阶段的边界操作
            client.flushdb()
            # 完成 client.close 的资源收尾，避免 rebuild_case 结束后继续占用该资源
            client.close()


# 定义函数 _accounts_digest，接收 database
def _accounts_digest(database):
    # Compare identities, authentication and grants; SQL returns only row hashes,
    # so even this fixture's credential verifiers never enter commands.log.
    rows = []
    # 逐轮处理 此处限定的输入，使 _accounts_digest 按声明的范围推进
    for table in (
        "user",
        "db",
        "tables_priv",
        "columns_priv",
        "procs_priv",
        "role_edges",
        "default_roles",
        "global_grants",
    ):
        # 为 _accounts_digest 准备 columns 场景数据
        columns = database.sql(
            "SELECT COLUMN_NAME FROM information_schema.columns "
            f"WHERE TABLE_SCHEMA='mysql' AND TABLE_NAME='{table}' ORDER BY ORDINAL_POSITION"
        ).splitlines()
        # 核对 columns 满足 _accounts_digest 的预期契约
        assert columns
        # 为 _accounts_digest 准备 expression 场景数据
        expression = ",".join(f"`{column}`" for column in columns)
        # 为 _accounts_digest 准备 hashes 场景数据
        hashes = database.sql(f"SELECT SHA2(CAST(JSON_ARRAY({expression}) AS CHAR),256) FROM mysql.`{table}`")
        # 通过 rows.append 维护 _accounts_digest 的阶段集合，使后续成员处理基于最新状态
        rows.append((table, sorted(hashes.splitlines())))
    # 将 deploy.digest、deploy.encode、rows 交还调用方，作为 _accounts_digest 的处理结果
    return deploy.digest(deploy.encode(rows))


# 定义函数 _assert_secrets_absent，接收 case, public_output
def _assert_secrets_absent(case, public_output=""):
    # 为 _assert_secrets_absent 准备 material 场景数据
    material = public_output + "\n".join(
        path.read_text() for path in case.instance.run_dir.rglob("*") if path.is_file()
    )
    # 核对 all、secret、material、case.secrets 满足 _assert_secrets_absent 的预期契约
    assert all(secret not in material for secret in case.secrets)


# 验证 rebuild_replaces_only_selected_schema_and_redis_database 场景，使用独立测试输入和断言
def test_rebuild_replaces_only_selected_schema_and_redis_database(rebuild_case, capsys):
    # 为 rebuild_replaces_only_selected_schema_and_redis_database 准备 case 场景数据
    case = rebuild_case
    # 为 rebuild_replaces_only_selected_schema_and_redis_database 准备 before_accounts 场景数据
    before_accounts = _accounts_digest(case.instance.db)
    # 调用 case.install 完成 test_rebuild_replaces_only_selected_schema_and_redis_database 此阶段的边界操作
    case.install()
    # 为 rebuild_replaces_only_selected_schema_and_redis_database 准备 db 场景数据
    db = case.instance.db
    # 核对 deploy.schema_differences、db.structure、case.instance.run 满足 rebuild_replaces_only_selected_schema_and_redis_da…
    assert deploy.schema_differences(db.structure(), case.instance.run["target_structure"]) == []
    # 核对 db.sql、db.name 满足 rebuild_replaces_only_selected_schema_and_redis_database 的预期契约
    assert db.sql("SELECT COUNT(*) FROM users", database=db.name) == "0"
    # 核对 db.sql、db.name 满足 rebuild_replaces_only_selected_schema_and_redis_database 的预期契约
    assert db.sql("SELECT COUNT(*) FROM enterprises WHERE code='default'", database=db.name) == "1"
    # 核对 db.sql、case.sentinel_schema 满足 rebuild_replaces_only_selected_schema_and_redis_database 的预期契约
    assert db.sql("SELECT value FROM keep_data", database=case.sentinel_schema) == "other-application"
    # 核对 before_accounts、_accounts_digest、db 满足 rebuild_replaces_only_selected_schema_and_redis_database 的预期契约
    assert _accounts_digest(db) == before_accounts
    # 核对 case.selected.dbsize 满足 rebuild_replaces_only_selected_schema_and_redis_database 的预期契约
    assert case.selected.dbsize() == 0
    # 核对 case.other.get 满足 rebuild_replaces_only_selected_schema_and_redis_database 的预期契约
    assert case.other.get("unrelated-application") == "keep-other-value"
    # 核对 case.sql_reads、deploy.SQL 满足 rebuild_replaces_only_selected_schema_and_redis_database 的预期契约
    assert case.sql_reads == [deploy.SQL + "/full/initial_schema.sql", deploy.SQL + "/seed/seed_data_full.sql"]
    # 恢复 state 的结构化输入，后续逻辑只处理解析后的数据形状
    state = json.loads(case.instance.state_file.read_text())
    # 核对 state 满足 rebuild_replaces_only_selected_schema_and_redis_database 的预期契约
    assert state["migrations"] == [] and state["last_phase"] == "database_verified"
    # 核对 state、case.instance.run 满足 rebuild_replaces_only_selected_schema_and_redis_database 的预期契约
    assert state["full_schema_baseline"]["sha256"] == case.instance.run["plan"]["target_release"]["full_sha256"]
    # 核对 list、case.instance.state_dir.rglob 满足 rebuild_replaces_only_selected_schema_and_redis_database 的预期契约
    assert not list(case.instance.state_dir.rglob("*.sql"))
    # 为 rebuild_replaces_only_selected_schema_and_redis_database 准备 captured 场景数据
    captured = capsys.readouterr()
    # 调用 _assert_secrets_absent 完成 test_rebuild_replaces_only_selected_schema_and_redis_database 此阶段的边界操作
    _assert_secrets_absent(case, captured.out + captured.err)


# 验证 wrong_reset_selectors_refuse_before_any_sql_or_redis_reset 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "database_choice,redis_choice", [(None, 11), ("wrong_schema", 11), ("selected", None), ("selected", 12)]
)
def test_wrong_reset_selectors_refuse_before_any_sql_or_redis_reset(
    rebuild_case, monkeypatch, database_choice, redis_choice
):
    # 为 wrong_reset_selectors_refuse_before_any_sql_or_redis_reset 准备 case 场景数据
    case = rebuild_case
    # 为 wrong_reset_selectors_refuse_before_any_sql_or_redis_reset 准备 database_choice 场景数据
    database_choice = case.instance.db.name if database_choice == "selected" else database_choice
    # 为 wrong_reset_selectors_refuse_before_any_sql_or_redis_reset 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(case.instance, "locked", lambda: pytest.fail("invalid selection reached deployment lock"))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 wrong_reset_selectors_refuse_before_any_sql_or_redis_reset 通过
    with pytest.raises(deploy.DeploymentError, match="Rebuild requires"):
        # 调用 case.instance.apply 完成 test_wrong_reset_selectors_refuse_before_any_sql_or_redis_reset 此阶段的边界操作
        case.instance.apply("rebuild", reset_database=database_choice, reset_redis_db=redis_choice)
    # 核对 case.old_row 满足 wrong_reset_selectors_refuse_before_any_sql_or_redis_reset 的预期契约
    assert case.old_row() == "legacy-user-must-disappear"
    # 核对 case.selected.get 满足 wrong_reset_selectors_refuse_before_any_sql_or_redis_reset 的预期契约
    assert case.selected.get("old-auth-session") == "selected-old-value"
    # 核对 case.sql_reads 满足 wrong_reset_selectors_refuse_before_any_sql_or_redis_reset 的预期契约
    assert case.sql_reads == []


# 验证 changed_database_identity_refuses_before_reset 场景，使用独立测试输入和断言
@pytest.mark.parametrize("changed", ["database", "server_uuid"])
def test_changed_database_identity_refuses_before_reset(rebuild_case, changed):
    # 为 changed_database_identity_refuses_before_reset 准备 case 场景数据
    case = rebuild_case
    # 为 changed_database_identity_refuses_before_reset 准备 case.instance.run['plan']['database_identity'][changed] 场景数据
    case.instance.run["plan"]["database_identity"][changed] = "wrong-identity"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 changed_database_identity_refuses_before_reset 通过
    with pytest.raises(deploy.DeploymentError, match="Database identity changed"):
        # 调用 case.install 完成 test_changed_database_identity_refuses_before_reset 此阶段的边界操作
        case.install()
    # 核对 case.old_row 满足 changed_database_identity_refuses_before_reset 的预期契约
    assert case.old_row() == "legacy-user-must-disappear"
    # 核对 case.selected.get 满足 changed_database_identity_refuses_before_reset 的预期契约
    assert case.selected.get("old-auth-session") == "selected-old-value"
    # 核对 case.instance.run 满足 changed_database_identity_refuses_before_reset 的预期契约
    assert not case.instance.run["database_changed"]
    # 核对 case.sql_reads 满足 changed_database_identity_refuses_before_reset 的预期契约
    assert case.sql_reads == []


# 验证 system_schema_selection_is_rejected_before_sql 场景，使用独立测试输入和断言
@pytest.mark.parametrize("reserved", ["mysql", "sys", "information_schema", "performance_schema", "MySQL"])
def test_system_schema_selection_is_rejected_before_sql(rebuild_case, monkeypatch, reserved):
    # 为 system_schema_selection_is_rejected_before_sql 准备 case 场景数据
    case = rebuild_case
    # 为 system_schema_selection_is_rejected_before_sql 准备 redis_state 场景数据
    redis_state = case.instance.redis_probe(python=Path(sys.executable), directory=APP)
    # Even an implementation regression cannot execute a system-schema query:
    # the original SQL transport is restored before random-schema teardown.
    with monkeypatch.context() as patch:
        # 为 system_schema_selection_is_rejected_before_sql 替换此处依赖，使测试输入和外部副作用可控
        patch.setattr(case.instance.db, "name", reserved)
        # 为 system_schema_selection_is_rejected_before_sql 替换此处依赖，使测试输入和外部副作用可控
        patch.setitem(case.instance.run["plan"], "reset_database", reserved)
        # 为 system_schema_selection_is_rejected_before_sql 替换此处依赖，使测试输入和外部副作用可控
        patch.setattr(case.instance.db, "sql", lambda *a, **kw: pytest.fail("System schema reached SQL transport"))
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 system_schema_selection_is_rejected_before_sql 通过
        with pytest.raises(deploy.DeploymentError):
            # 调用 case.instance.install_database 完成 test_system_schema_selection_is_rejected_before_sql 此阶段的边界操作
            case.instance.install_database(redis_state, APP, Path(sys.executable))
    # 核对 case.old_row 满足 system_schema_selection_is_rejected_before_sql 的预期契约
    assert case.old_row() == "legacy-user-must-disappear"
    # 核对 case.selected.get 满足 system_schema_selection_is_rejected_before_sql 的预期契约
    assert case.selected.get("old-auth-session") == "selected-old-value"


# 验证 redis_identity_mismatch_preserves_both_databases 场景，使用独立测试输入和断言
@pytest.mark.parametrize("changed", ["database", "run_id"])
def test_redis_identity_mismatch_preserves_both_databases(rebuild_case, changed, capsys):
    # 为 redis_identity_mismatch_preserves_both_databases 准备 case 场景数据
    case = rebuild_case
    # 为 redis_identity_mismatch_preserves_both_databases 准备 expected 场景数据
    expected = case.instance.redis_probe(python=Path(sys.executable), directory=APP)
    # 为 redis_identity_mismatch_preserves_both_databases 准备 expected[changed] 场景数据
    expected[changed] = OTHER_REDIS_DB if changed == "database" else "not-the-owned-server-run"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 redis_identity_mismatch_preserves_both_databases 通过
    with pytest.raises(deploy.DeploymentError, match="selected Redis database failed"):
        # 调用 case.instance.redis_probe 完成 test_redis_identity_mismatch_preserves_both_databases 此阶段的边界操作
        case.instance.redis_probe(python=Path(sys.executable), directory=APP, reset=True, expected=expected)
    # 核对 case.selected.get 满足 redis_identity_mismatch_preserves_both_databases 的预期契约
    assert case.selected.get("old-auth-session") == "selected-old-value"
    # 核对 case.other.get 满足 redis_identity_mismatch_preserves_both_databases 的预期契约
    assert case.other.get("unrelated-application") == "keep-other-value"
    # 为 redis_identity_mismatch_preserves_both_databases 准备 captured 场景数据
    captured = capsys.readouterr()
    # 调用 _assert_secrets_absent 完成 test_redis_identity_mismatch_preserves_both_databases 此阶段的边界操作
    _assert_secrets_absent(case, captured.out + captured.err)


# 验证 redis_reset_failure_stops_before_mysql_drop 场景，使用独立测试输入和断言
def test_redis_reset_failure_stops_before_mysql_drop(rebuild_case, capsys):
    # 为 redis_reset_failure_stops_before_mysql_drop 准备 case 场景数据
    case = rebuild_case
    # 为 redis_reset_failure_stops_before_mysql_drop 准备 expected 场景数据
    expected = case.instance.redis_probe(python=Path(sys.executable), directory=APP)
    # 为 redis_reset_failure_stops_before_mysql_drop 准备 expected['run_id'] 场景数据
    expected["run_id"] = "a-different-server-started-after-inspection"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 redis_reset_failure_stops_before_mysql_drop 通过
    with pytest.raises(deploy.DeploymentError, match="selected Redis database failed"):
        # 调用 case.instance.install_database 完成 test_redis_reset_failure_stops_before_mysql_drop 此阶段的边界操作
        case.instance.install_database(expected, APP, Path(sys.executable))
    # 核对 case.old_row 满足 redis_reset_failure_stops_before_mysql_drop 的预期契约
    assert case.old_row() == "legacy-user-must-disappear"
    # 核对 case.selected.get 满足 redis_reset_failure_stops_before_mysql_drop 的预期契约
    assert case.selected.get("old-auth-session") == "selected-old-value"
    # 核对 case.other.get 满足 redis_reset_failure_stops_before_mysql_drop 的预期契约
    assert case.other.get("unrelated-application") == "keep-other-value"
    # 核对 case.sql_reads 满足 redis_reset_failure_stops_before_mysql_drop 的预期契约
    assert case.sql_reads == []
    # 为 redis_reset_failure_stops_before_mysql_drop 准备 captured 场景数据
    captured = capsys.readouterr()
    # 调用 _assert_secrets_absent 完成 test_redis_reset_failure_stops_before_mysql_drop 此阶段的边界操作
    _assert_secrets_absent(case, captured.out + captured.err)


# 验证 redis_authentication_failure_does_not_log_credentials 场景，使用独立测试输入和断言
def test_redis_authentication_failure_does_not_log_credentials(rebuild_case, capsys):
    # 为 redis_authentication_failure_does_not_log_credentials 准备 case 场景数据
    case = rebuild_case
    # 为 redis_authentication_failure_does_not_log_credentials 准备 environment 场景数据
    environment = Path(case.instance.config["environment_file"])
    # 为 redis_authentication_failure_does_not_log_credentials 准备 wrong_password 场景数据
    wrong_password = secrets.token_hex(24)
    # 通过 environment.write_text 交付 test_redis_authentication_failure_does_not_log_credentials 的输出，使调用方或后续步骤取得结果
    environment.write_text(environment.read_text().replace(case.secrets[1], wrong_password))
    # 推进 case.secrets 的累计状态，让后续判定包含本轮处理结果
    case.secrets += (wrong_password,)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 redis_authentication_failure_does_not_log_credentials 通过
    with pytest.raises(deploy.DeploymentError, match="selected Redis database failed"):
        # 调用 case.instance.redis_probe 完成 test_redis_authentication_failure_does_not_log_credentials 此阶段的边界操作
        case.instance.redis_probe(python=Path(sys.executable), directory=APP)
    # 核对 case.selected.get 满足 redis_authentication_failure_does_not_log_credentials 的预期契约
    assert case.selected.get("old-auth-session") == "selected-old-value"
    # 为 redis_authentication_failure_does_not_log_credentials 准备 captured 场景数据
    captured = capsys.readouterr()
    # 调用 _assert_secrets_absent 完成 test_redis_authentication_failure_does_not_log_credentials 此阶段的边界操作
    _assert_secrets_absent(case, captured.out + captured.err)


# 验证 install_mode_never_resets_nonempty_existing_schema 场景，使用独立测试输入和断言
def test_install_mode_never_resets_nonempty_existing_schema(rebuild_case):
    # 为 install_mode_never_resets_nonempty_existing_schema 准备 case 场景数据
    case = rebuild_case
    # 通过 case.instance.run[索引].update 维护 test_install_mode_never_resets_nonempty_existing_schema 的阶段集合，使后续成员处理基于最新状态
    case.instance.run["plan"].update(mode="install", reset_database=None, reset_redis_db=None)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 install_mode_never_resets_nonempty_existing_schema 通过
    with pytest.raises(deploy.DeploymentError, match="Install database is no longer empty"):
        # 调用 case.install 完成 test_install_mode_never_resets_nonempty_existing_schema 此阶段的边界操作
        case.install()
    # 核对 case.old_row 满足 install_mode_never_resets_nonempty_existing_schema 的预期契约
    assert case.old_row() == "legacy-user-must-disappear"
    # 核对 case.selected.get 满足 install_mode_never_resets_nonempty_existing_schema 的预期契约
    assert case.selected.get("old-auth-session") == "selected-old-value"
    # 核对 case.sql_reads 满足 install_mode_never_resets_nonempty_existing_schema 的预期契约
    assert case.sql_reads == []


# 验证 sql_failure_retains_partial_schema_and_cannot_resume 场景，使用独立测试输入和断言
def test_sql_failure_retains_partial_schema_and_cannot_resume(rebuild_case, tmp_path, monkeypatch, capsys):
    # 为 sql_failure_retains_partial_schema_and_cannot_resume 准备 case 场景数据
    case = rebuild_case
    # Pin a broken full release in a separate private Git repo; do not replace SQL transport.
    broken = tmp_path / "broken-release"
    # 为 sql_failure_retains_partial_schema_and_cannot_resume 准备 schema 场景数据
    schema = broken / deploy.SQL / "full/initial_schema.sql"
    # 调用 schema.parent.mkdir 完成 test_sql_failure_retains_partial_schema_and_cannot_resume 此阶段的边界操作
    schema.parent.mkdir(parents=True)
    # 通过 schema.write_text 交付 test_sql_failure_retains_partial_schema_and_cannot_resume 的输出，使调用方或后续步骤取得结果
    schema.write_text(
        "CREATE DATABASE `tokenplatform`; USE `tokenplatform`;"
        "CREATE TABLE partial_evidence (value INT); INSERT INTO partial_evidence VALUES (1);"
        "SELECT * FROM deliberately_missing_release_table;"
        "INSERT INTO partial_evidence VALUES (2);"
    )
    # 调用 _git 完成 test_sql_failure_retains_partial_schema_and_cannot_resume 此阶段的边界操作
    _git(broken, "init", "-b", "main")
    # 调用 _git 完成 test_sql_failure_retains_partial_schema_and_cannot_resume 此阶段的边界操作
    _git(broken, "add", ".")
    # 调用 _git 完成 test_sql_failure_retains_partial_schema_and_cannot_resume 此阶段的边界操作
    _git(
        broken,
        "-c",
        "user.name=Isolated rebuild test",
        "-c",
        "user.email=rebuild@example.invalid",
        "commit",
        "-m",
        "injected SQL failure",
    )
    # 为 sql_failure_retains_partial_schema_and_cannot_resume 准备 case.instance.repo 场景数据
    case.instance.repo = broken
    # 为 sql_failure_retains_partial_schema_and_cannot_resume 准备 case.instance.revision 场景数据
    case.instance.revision = _git(broken, "rev-parse", "HEAD")
    # 为 sql_failure_retains_partial_schema_and_cannot_resume 准备 case.instance.run['plan']['target_release']['full_sha2……
    case.instance.run["plan"]["target_release"]["full_sha256"] = deploy.file_digest(schema)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 sql_failure_retains_partial_schema_and_cannot_resume 通过
    with pytest.raises(deploy.DeploymentError, match="MySQL failed") as error:
        # 调用 case.install 完成 test_sql_failure_retains_partial_schema_and_cannot_resume 此阶段的边界操作
        case.install()
    # 调用 case.instance.failed 完成 test_sql_failure_retains_partial_schema_and_cannot_resume 此阶段的边界操作
    case.instance.failed(error.value)
    # 核对 case.instance.db.sql、case.instance.db.name 满足 sql_failure_retains_partial_schema_and_cannot_resume 的预期契约
    assert case.instance.db.sql("SELECT value FROM partial_evidence", database=case.instance.db.name) == "1"
    # 核对 case.sql_reads、deploy.SQL 满足 sql_failure_retains_partial_schema_and_cannot_resume 的预期契约
    assert case.sql_reads == [deploy.SQL + "/full/initial_schema.sql"]
    # 核对 case.instance.run、case.instance.run.get 满足 sql_failure_retains_partial_schema_and_cannot_resume 的预期契约
    assert case.instance.run["phase"] == "failed" and not case.instance.run.get("database_verified")
    # 核对 case.instance.run 满足 sql_failure_retains_partial_schema_and_cannot_resume 的预期契约
    assert "database_version" not in case.instance.run["state"]
    # 为 sql_failure_retains_partial_schema_and_cannot_resume 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "linux_deploy.py",
            "resume",
            "--repo",
            str(broken),
            "--runner-ref",
            case.instance.revision,
            "--bootstrap-copy",
            str(broken / "deploy.sh"),
        ],
    )
    # 核对 deploy.main 满足 sql_failure_retains_partial_schema_and_cannot_resume 的预期契约
    assert deploy.main() == 1
    # 核对 case.instance.db.sql、case.instance.db.name 满足 sql_failure_retains_partial_schema_and_cannot_resume 的预期契约
    assert case.instance.db.sql("SELECT value FROM partial_evidence", database=case.instance.db.name) == "1"
    # 核对 case.other.get 满足 sql_failure_retains_partial_schema_and_cannot_resume 的预期契约
    assert case.other.get("unrelated-application") == "keep-other-value"
    # 核对 case.sql_reads、deploy.SQL 满足 sql_failure_retains_partial_schema_and_cannot_resume 的预期契约
    assert case.sql_reads == [deploy.SQL + "/full/initial_schema.sql"]
    # 为 sql_failure_retains_partial_schema_and_cannot_resume 准备 captured 场景数据
    captured = capsys.readouterr()
    # 调用 _assert_secrets_absent 完成 test_sql_failure_retains_partial_schema_and_cannot_resume 此阶段的边界操作
    _assert_secrets_absent(case, captured.out + captured.err)
