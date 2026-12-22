"""Owned-schema real browser acceptance for the five-role candidate; never deploy or clean queues."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 argparse 依赖，使 accept_streaming_browser_live 使用标准接口完成其职责
import argparse

# 装配 asyncio 依赖，使 accept_streaming_browser_live 使用标准接口完成其职责
import asyncio

# 装配 base64 依赖，使 accept_streaming_browser_live 使用标准接口完成其职责
import base64

# 装配 UTC, datetime 依赖，使 accept_streaming_browser_live 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 accept_streaming_browser_live 使用标准接口完成其职责
from decimal import Decimal

# 装配 hashlib 依赖，使 accept_streaming_browser_live 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 accept_streaming_browser_live 使用标准接口完成其职责
import json

# 装配 os 依赖，使 accept_streaming_browser_live 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 accept_streaming_browser_live 使用标准接口完成其职责
from pathlib import Path

# 装配 re 依赖，使 accept_streaming_browser_live 使用标准接口完成其职责
import re

# 装配 secrets 依赖，使 accept_streaming_browser_live 使用标准接口完成其职责
import secrets

# 装配 shutil 依赖，使 accept_streaming_browser_live 使用标准接口完成其职责
import shutil

# 装配 signal 依赖，使 accept_streaming_browser_live 使用标准接口完成其职责
import signal

# 装配 subprocess 依赖，使 accept_streaming_browser_live 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 accept_streaming_browser_live 使用标准接口完成其职责
import sys

# 装配 time 依赖，使 accept_streaming_browser_live 使用标准接口完成其职责
import time

# 装配 Any 依赖，使 accept_streaming_browser_live 使用标准接口完成其职责
from typing import Any

# 装配 uuid4 依赖，使 accept_streaming_browser_live 使用标准接口完成其职责
from uuid import uuid4


# 保存 ROOT 的阶段状态，供 accept_streaming_browser_live 后续判断与输出复用
ROOT = Path(__file__).resolve().parents[1]
# 调用 sys.path.insert 完成 accept_streaming_browser_live 此阶段的边界操作
sys.path.insert(0, str(ROOT))


# 定义函数 write，接收 path, data
def write(path: Path, data: object) -> None:
    # 通过 path.write_text 交付 write 的输出，使调用方或后续步骤取得结果
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str) + "\n")


# 定义函数 initialize，接收 schema
def initialize(schema: str) -> None:

    # 装配 pymysql 依赖，使 initialize 使用标准接口完成其职责
    import pymysql

    # 复用共享边界 tools.render_schema，避免在本模块复制其规则
    from tools.render_schema import target_metadata

    # 复用共享边界 tools.validate_mysql_release，避免在本模块复制其规则
    from tools.validate_mysql_release import (
        FULL_DDL,
        PRODUCTION_SEED,
        _require_safe_schema,
        mysql_client,
        rewrite_release_database,
        run_sql,
    )

    # 调用 target_metadata 完成 initialize 此阶段的边界操作
    target_metadata()
    # 调用 _require_safe_schema 完成 initialize 此阶段的边界操作
    _require_safe_schema(schema)
    # 核对 os.environ 满足 initialize 的预期契约
    assert os.environ["MYSQL_PORT"] == "13309"
    # 把资源使用限定在 pymysql.connect(host='127.0.0.1', port=13309, use… 内，退出时交还上下文管理器收尾
    with pymysql.connect(
        host="127.0.0.1", port=13309, user="root", password=os.environ.get("MYSQL_PASSWORD", ""), autocommit=True
    ) as db:
        # 把资源使用限定在 db.cursor() 内，退出时交还上下文管理器收尾
        with db.cursor() as cursor:
            # 调用 cursor.execute 完成 initialize 此阶段的边界操作
            cursor.execute("SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name=%s", (schema,))
            # 核对 cursor.fetchone 满足 initialize 的预期契约
            assert cursor.fetchone()[0] == 0, "refuse existing schema"
        # 逐轮处理 FULL_DDL、PRODUCTION_SEED，使 initialize 按声明的范围推进
        for source in (FULL_DDL, PRODUCTION_SEED):
            # 调用 run_sql 完成 initialize 此阶段的边界操作
            run_sql(mysql_client(), rewrite_release_database(Path(source).read_text(), schema))
        # 恢复 records 的结构化输入，后续逻辑只处理解析后的数据形状
        records = json.loads((ROOT / "test/fixtures/mysql_acceptance_records.json").read_text())
        # 把资源使用限定在 db.cursor() 内，退出时交还上下文管理器收尾
        with db.cursor() as cursor:
            # 调用 cursor.execute 完成 initialize 此阶段的边界操作
            cursor.execute(f"USE `{schema}`")
            # 逐轮处理 records.items，使 initialize 按声明的范围推进
            for table, rows in records.items():
                # 核对 table.replace(…).isalnum、table.replace 满足 initialize 的预期契约
                assert table.replace("_", "").isalnum()
                # 逐轮处理 rows，使 initialize 按声明的范围推进
                for row in rows:
                    # 核对 all、key.replace(…).isalnum、row、key.replace 满足 initialize 的预期契约
                    assert all(key.replace("_", "").isalnum() for key in row)
                    # 经 Constant.join 取得 names，供 initialize 后续步骤使用
                    names = ",".join(f"`{key}`" for key in row)
                    # 按此处筛选与映射规则准备 values，限定后续处理的数据范围
                    values = [
                        bytes.fromhex(value["hex"]) if isinstance(value, dict) else value for value in row.values()
                    ]
                    # 调用 cursor.execute 完成 initialize 此阶段的边界操作
                    cursor.execute(f"INSERT INTO `{table}` ({names}) VALUES ({','.join(['%s'] * len(row))})", values)


# 定义异步函数 seed，接收 schema, directory, upstream_port
async def seed(
    schema: str, directory: Path, upstream_port: int
) -> tuple[list[str], str, dict[str, str], dict[str, str]]:

    # 依赖 cryptography 的正式接口处理加密材料与真实性校验
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy.ext.asyncio import async_sessionmaker

    # 复用共享边界 app.domains.accounting.rate_models，避免在本模块复制其规则
    from app.domains.accounting.rate_models import ModelCollectionSource

    # 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
    from app.domains.platform.models.user import User

    # 复用共享边界 app.domains.supply.model_identity，避免在本模块复制其规则
    from app.domains.supply.model_identity import binding_endpoint_identity

    # 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
    from app.domains.supply.models import AccountPool, Provider, ProviderAccount

    # 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
    from app.domains.supply.provider_catalog import ProviderAccountModel

    # 复用共享边界 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
    from test.integration.test_provider_account_creation_mysql import _account_engine

    # 装配 fixture 依赖，使 seed 使用标准接口完成其职责
    from tools import benchmark_gateway_fixture as fixture

    # 经 _account_engine 取得 engine，供 seed 后续步骤使用
    engine = _account_engine(schema)
    # 经 async_sessionmaker 取得 sessions，供 seed 后续步骤使用
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 经 secrets.token_urlsafe 取得 password，供 seed 后续步骤使用
    password = secrets.token_urlsafe(24)
    # 为 seed 固定 names 的成员与顺序，后续处理以此集合为边界
    names = {"owner": "live-browser-owner", "employee": "live-browser-employee", "admin": "live-browser-admin"}
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 异步调用完成后保留 keys，供 seed 后续步骤使用
        keys = await fixture.setup(sessions, 1, "http://127.0.0.1:18191/v1", keys=1)
        # 保存 (_patch, temporary, issuer) 的阶段状态，供 seed 后续判断与输出复用
        _patch, temporary, issuer = fixture._KEEPALIVE[-1]
        # 保存 trust 的阶段状态，供 seed 后续判断与输出复用
        trust = directory / "trust"
        # 调用 trust.mkdir 完成 seed 此阶段的边界操作
        trust.mkdir(mode=0o700)
        # 通过 BinOp.write_bytes 交付 seed 的输出，使调用方或后续步骤取得结果
        (trust / "public.pem").write_bytes(
            issuer.private_key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
        )
        # 通过 BinOp.write_bytes 交付 seed 的输出，使调用方或后续步骤取得结果
        (trust / "community-policy.json").write_bytes((Path(temporary.name) / "community-policy.json").read_bytes())
        # API dependencies read the normal resource format; do not bypass their signature checks.
        write(
            trust / "public-keys.json",
            {
                "test-issuer": {
                    "public_key": base64.urlsafe_b64encode(
                        issuer.private_key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
                    )
                    .decode()
                    .rstrip("="),
                    "kinds": ["community_policy", "commercial_license"],
                }
            },
        )

        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 异步调用完成后保留 owner，供 seed 后续步骤使用
            owner = await db.get(User, 101)
            # 异步调用完成后保留 employee，供 seed 后续步骤使用
            employee = await db.get(User, 100)
            # 核对 owner、employee 满足 seed 的预期契约
            assert owner is not None and employee is not None
            # 经 User 取得 administrator，供 seed 后续步骤使用
            administrator = User(username=names["admin"], role="admin", enterprise_id=None)
            # 通过 db.add 维护 seed 的阶段集合，使后续成员处理基于最新状态
            db.add(administrator)
            # 逐轮处理 owner、employee、administrator，使 seed 按声明的范围推进
            for user, role in ((owner, "owner"), (employee, "employee"), (administrator, "admin")):
                # 保存 user.username 的阶段状态，供 seed 后续判断与输出复用
                user.username = names[role]
                # 保存 user.is_active 的阶段状态，供 seed 后续判断与输出复用
                user.is_active = True
                # 调用 user.set_password 完成 seed 此阶段的边界操作
                user.set_password(password)
                # 保存 user.failed_login_attempts 的阶段状态，供 seed 后续判断与输出复用
                user.failed_login_attempts = 0
                # 保存 user.locked_until 的阶段状态，供 seed 后续判断与输出复用
                user.locked_until = None
            # 保存 owner.role 的阶段状态，供 seed 后续判断与输出复用
            owner.role = "enterprise_owner"
            # 保存 administrator.role 的阶段状态，供 seed 后续判断与输出复用
            administrator.role = "admin"
            # 异步调用完成后保留 provider，供 seed 后续步骤使用
            provider = await db.get(Provider, 1001)
            # 异步调用完成后保留 account，供 seed 后续步骤使用
            account = await db.get(ProviderAccount, 3101)
            # 异步调用完成后保留 binding，供 seed 后续步骤使用
            binding = await db.get(ProviderAccountModel, 3111)
            # 异步调用完成后保留 source，供 seed 后续步骤使用
            source = await db.get(ModelCollectionSource, 3121)
            # 核对 provider、account、binding、source 满足 seed 的预期契约
            assert provider is not None and account is not None and binding is not None and source is not None
            # 保存 provider.api_base_url, account.base_url 的阶段状态，供 seed 后续判断与输出复用
            provider.api_base_url = account.base_url = f"http://127.0.0.1:{upstream_port}/v1"
            # 经 binding_endpoint_identity 取得 binding.endpoint_identity，供 seed 后续步骤使用
            binding.endpoint_identity = binding_endpoint_identity(account, provider)
            # 保存 source.endpoint_identity 的阶段状态，供 seed 后续判断与输出复用
            source.endpoint_identity = binding.endpoint_identity
            # 异步调用完成后保留 pool，供 seed 后续步骤使用
            pool = await db.get(AccountPool, 3001)
            # 核对 pool 满足 seed 的预期契约
            assert pool is not None
            # 为 seed 固定 supply 的成员与顺序，后续处理以此集合为边界
            supply = {"sourcePattern": re.escape(account.account_label) + ".*deepseek-chat", "poolLabel": pool.name}
        # 将 keys、password、names、supply 交还调用方，作为 seed 的处理结果
        return keys, password, names, supply
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 seed 结束后继续占用该资源
        await engine.dispose()


# 定义异步函数 run，接收 args
async def run(args: argparse.Namespace) -> None:

    # 依赖 httpx 的正式接口处理上游 HTTP 交互
    import httpx

    # 装配 pymysql 依赖，使 run 使用标准接口完成其职责
    import pymysql

    # 复用共享边界 tools.accept_streaming_role_contention，避免在本模块复制其规则
    from tools.accept_streaming_role_contention import child_limit, free_port

    # 经 Path(…).resolve 取得 directory，供 run 后续步骤使用
    directory = Path(args.output).resolve()
    # 调用 directory.mkdir 完成 run 此阶段的边界操作
    directory.mkdir(parents=True, mode=0o700, exist_ok=False)
    # 保存 run_id 的阶段状态，供 run 后续判断与输出复用
    run_id = uuid4().hex[:12]
    # 保存 schema 的阶段状态，供 run 后续判断与输出复用
    schema = "tokenplatform_sql_review_" + run_id
    # 按此处筛选与映射规则准备 ports，限定后续处理的数据范围
    ports = {role: free_port() for role in ("management", "gateway", "audit", "redis", "upstream")}
    # All application database access is forced away from any configured business schema.
    os.environ.update(
        MYSQL_HOST="127.0.0.1",
        MYSQL_PORT="13309",
        MYSQL_USER="root",
        MYSQL_PASSWORD=args.mysql_password,
        MYSQL_DB="browser_absent_guard",
        REDIS_HOST="127.0.0.1",
        REDIS_PORT=str(ports["redis"]),
        REDIS_PASSWORD="",
        REDIS_DB="0",
        DEBUG="true",
        GATEWAY_ASYNC_SETTLEMENT_ENABLED="true",
        REQUEST_AUDIT_SPOOL_DIRECTORY=str(directory / "spool"),
        RESOURCE_LOG_INTERVAL_SECONDS="5",
        POLLER_ENABLED_JOBS="gateway-settlement,business-outbox",
        POLLER_DISABLED_JOBS="",
        AUDIT_CONSUMER_ENABLED_JOBS="audit-outbox,request-audit,content-integrity,audit-compliance",
        AUDIT_CONSUMER_DISABLED_JOBS="",
        GATEWAY_SETTLEMENT_INTERVAL_SECONDS="1",
        OUTBOX_DISPATCH_INTERVAL_SECONDS="1",
        AUDIT_OUTBOX_INTERVAL_SECONDS="1",
        GLOBAL_RATE_LIMIT_PER_MINUTE="100000",
        ACCESS_KEY_PEPPERS_JSON=json.dumps({"test": "dGVzdC1vbmx5LWNvbGxlY3Rpb24tcGVwcGVyLWtleS0zMg=="}),
        ACCESS_KEY_ACTIVE_PEPPER_ID="test",
        SECRET_KEY=secrets.token_hex(32),
        JWT_SECRET_KEY=secrets.token_hex(32),
        JWT_REFRESH_SECRET_KEY=secrets.token_hex(32),
        MANAGEMENT_DB_POOL_SIZE="6",
        MANAGEMENT_DB_MAX_OVERFLOW="2",
        GATEWAY_DB_POOL_SIZE="12",
        GATEWAY_DB_MAX_OVERFLOW="4",
        AUDIT_DB_POOL_SIZE="3",
        AUDIT_DB_MAX_OVERFLOW="1",
        AUDIT_CONSUMER_DB_POOL_SIZE="3",
        AUDIT_CONSUMER_DB_MAX_OVERFLOW="1",
        POLLER_DB_POOL_SIZE="5",
        POLLER_DB_MAX_OVERFLOW="5",
        REQUEST_AUDIT_DB_POOL_SIZE="8",
        LICENSING_DB_POOL_SIZE="1",
        SQL_ECHO="false",
        SCHEDULED_TASK_LOG_OUTPUT="stdout",
        PYTHONPATH=str(ROOT),
        PYTHONUNBUFFERED="1",
    )
    # 通过 os.environ.pop 维护 run 的阶段集合，使后续成员处理基于最新状态
    os.environ.pop("BUSTOKEN_PROCESS_ROLE", None)
    # 保存 os.environ['PATH'] 的阶段状态，供 run 后续判断与输出复用
    os.environ["PATH"] = args.native_bin + os.pathsep + os.environ["PATH"]
    # 为 run 固定 record 的成员与顺序，后续处理以此集合为边界
    record: dict[str, Any] = {
        "run_id": run_id,
        "schema": schema,
        "mysql_port": 13309,
        "started_at": datetime.now(UTC).isoformat(),
        "scope": "synthetic real browser/backend integration; not deployed",
        "ports": ports,
        "connection_budget": {"management": 8, "gateway": 16, "audit": 4, "audit-consumer": 4, "poller": 10},
        "pids": {},
        "verification_observer_connections_max": 1,
        "source": {
            "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
            "driver_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "browser_driver_sha256": hashlib.sha256(
                (ROOT / "frontend/scripts/browser-streaming-live.mjs").read_bytes()
            ).hexdigest(),
            "frontend_src_sha256": hashlib.sha256(
                b"".join(
                    str(p.relative_to(ROOT)).encode() + b"\0" + p.read_bytes() + b"\0"
                    for p in sorted((ROOT / "frontend/src").rglob("*"))
                    if p.is_file()
                )
            ).hexdigest(),
            "app_sha256": hashlib.sha256(
                b"".join(
                    str(p.relative_to(ROOT)).encode() + b"\0" + p.read_bytes() + b"\0"
                    for p in sorted((ROOT / "app").rglob("*.py"))
                )
            ).hexdigest(),
        },
    }
    # 为 run 固定 processes 的成员与顺序，后续处理以此集合为边界
    processes: dict[str, subprocess.Popen] = {}
    # 为 run 固定 handles 的成员与顺序，后续处理以此集合为边界
    handles = []
    # 保存 browser 的阶段状态，供 run 后续判断与输出复用
    browser: asyncio.subprocess.Process | None = None

    # 定义函数 start，接收 name, command, limited
    def start(name, command, limited=False):
        # 经 BinOp.open 取得 handle，供 start 后续步骤使用
        handle = (directory / f"{name}.log").open("w")
        # 通过 handles.append 维护 start 的阶段集合，使后续成员处理基于最新状态
        handles.append(handle)
        # 经 subprocess.Popen 取得 process，供 start 后续步骤使用
        process = subprocess.Popen(
            command,
            cwd=ROOT,
            env=dict(os.environ, MYSQL_DB=schema, BUSTOKEN_INSTANCE_ID=f"live-{run_id}-{name}"),
            stdout=handle,
            stderr=subprocess.STDOUT,
            preexec_fn=child_limit if limited else None,
        )
        # 保存 processes[name] 的阶段状态，供 start 后续判断与输出复用
        processes[name] = process
        # 保存 record['pids'][name] 的阶段状态，供 start 后续判断与输出复用
        record["pids"][name] = process.pid
        # 将 process 交还调用方，作为 start 的处理结果
        return process

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 调用 initialize 完成 run 此阶段的边界操作
        initialize(schema)
        # 保存 record['schema_initialized'] 的阶段状态，供 run 后续判断与输出复用
        record["schema_initialized"] = True
        # 异步调用完成后保留 (keys, password, names, supply)，供 run 后续步骤使用
        keys, password, names, supply = await seed(schema, directory, ports["upstream"])
        # 经 shutil.which 取得 redis，供 run 后续步骤使用
        redis = shutil.which("redis-server")
        # 核对 redis 满足 run 的预期契约
        assert redis, "redis-server required"
        # 调用 start 完成 run 此阶段的边界操作
        start(
            "redis",
            [
                redis,
                "--bind",
                "127.0.0.1",
                "--port",
                str(ports["redis"]),
                "--dir",
                str(directory),
                "--save",
                "",
                "--appendonly",
                "no",
                "--maxmemory",
                "32mb",
                "--maxmemory-policy",
                "noeviction",
            ],
        )
        # 调用 start 完成 run 此阶段的边界操作
        start("upstream", [sys.executable, __file__, "upstream", "--port", str(ports["upstream"])])
        # 逐轮处理 record，使 run 按声明的范围推进
        for role in record["connection_budget"]:
            # 调用 start 完成 run 此阶段的边界操作
            start(
                role,
                [
                    sys.executable,
                    __file__,
                    "role",
                    "--role",
                    role,
                    "--port",
                    str(ports.get(role, 0)),
                    "--output",
                    str(directory),
                ],
                True,
            )
        # 把资源使用限定在 httpx.AsyncClient(timeout=3, trust_env=False) 内，退出时交还上下文管理器收尾
        async with httpx.AsyncClient(timeout=3, trust_env=False) as client:
            # 为 run 固定 waiting 的成员与顺序，后续处理以此集合为边界
            waiting = {"management", "gateway", "audit"}
            # 保存 deadline 的阶段状态，供 run 后续判断与输出复用
            deadline = time.monotonic() + 90
            # 逐轮处理 waiting、deadline、time.monotonic，使 run 按声明的范围推进
            while waiting and time.monotonic() < deadline:
                # 逐轮处理 tuple、waiting，使 run 按声明的范围推进
                for role in tuple(waiting):
                    # 核对 processes[索引].poll、processes、role 满足 run 的预期契约
                    assert processes[role].poll() is None, f"{role} exited"
                    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                    try:
                        # 异步调用完成后保留 response，供 run 后续步骤使用
                        response = await client.get(f"http://127.0.0.1:{ports[role]}/health/ready")
                        # 依据 response.status_code 区分处理路径，保证 run 只执行适用分支
                        if response.status_code == 200:
                            # 通过 waiting.remove 维护 run 的阶段集合，使后续成员处理基于最新状态
                            waiting.remove(role)
                    # 捕获此处列出的异常，按该分支的规则处理失败
                    except httpx.TransportError:
                        # 此分支无需额外操作，保留合法的空语句体
                        pass
                # 依据 waiting 区分处理路径，保证 run 只执行适用分支
                if waiting:
                    # 等待 asyncio.sleep 完成 run 此阶段的边界操作
                    await asyncio.sleep(0.2)
            # 核对 waiting 满足 run 的预期契约
            assert not waiting, f"roles not ready: {waiting}"
            # 为 run 固定 private 的成员与顺序，后续处理以此集合为边界
            private = {
                "output": str(directory / "browser"),
                "ports": ports,
                "users": names,
                "supply": supply,
                "password": password,
                "accessKey": keys[0],
                "tracePrefix": "browser-live-" + run_id,
            }
            # 经 dict 取得 env，供 run 后续步骤使用
            env = dict(
                os.environ,
                BROWSER_LIVE_PRIVATE_CONFIG=json.dumps(private),
                BROWSER_EXECUTABLE=args.chromium,
                PLAYWRIGHT_MODULE=str(ROOT / "docs/flowcharts/node_modules/playwright/index.mjs"),
            )
            # 把资源使用限定在 (directory / 'browser.log').open('w') 内，退出时交还上下文管理器收尾
            with (directory / "browser.log").open("w") as output:
                # 异步调用完成后保留 browser，供 run 后续步骤使用
                browser = await asyncio.create_subprocess_exec(
                    "node",
                    str(ROOT / "frontend/scripts/browser-streaming-live.mjs"),
                    cwd=ROOT / "frontend",
                    env=env,
                    stdout=output,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
                # 保存 record['browser_pid'] 的阶段状态，供 run 后续判断与输出复用
                record["browser_pid"] = browser.pid
                # 异步调用完成后保留 record['browser_returncode']，供 run 后续步骤使用
                record["browser_returncode"] = await asyncio.wait_for(browser.wait(), timeout=360)
            # 核对 record 满足 run 的预期契约
            assert record["browser_returncode"] == 0, "browser assertions failed; inspect private browser.log"
            # 恢复 record['browser'] 的结构化输入，后续逻辑只处理解析后的数据形状
            record["browser"] = json.loads((directory / "browser/browser-result.json").read_text())
            # Real queue and immutable accounting equality, after browser-observed completion.
            with pymysql.connect(
                host="127.0.0.1",
                port=13309,
                user="root",
                password=args.mysql_password,
                database=schema,
                autocommit=True,
            ) as db:

                # 定义函数 query，接收 sql, parameters
                def query(sql, parameters=None):
                    # 把资源使用限定在 db.cursor() 内，退出时交还上下文管理器收尾
                    with db.cursor() as cursor:
                        # 调用 cursor.execute 完成 query 此阶段的边界操作
                        cursor.execute(sql, parameters)
                        # 将 cursor.fetchone 交还调用方，作为 query 的处理结果
                        return cursor.fetchone()

                # 保存 deadline 的阶段状态，供 run 后续判断与输出复用
                deadline = time.monotonic() + 60
                # 逐轮处理 deadline、time.monotonic，使 run 按声明的范围推进
                while time.monotonic() < deadline:
                    # 保存 pending 的阶段状态，供 run 后续判断与输出复用
                    pending = query(
                        "SELECT COUNT(*) FROM provider_attempts WHERE settlement_status IN ('pending','processing','retry','permanent')"
                    )[0]
                    # 保存 audit 的阶段状态，供 run 后续判断与输出复用
                    audit = query("SELECT COUNT(*) FROM request_audit_events WHERE projected_at IS NULL")[0]
                    # 保存 business 的阶段状态，供 run 后续判断与输出复用
                    business = query(
                        "SELECT COUNT(*) FROM outbox_events WHERE event_type='usage_valued' AND occurred_at>'2026-10-01' AND published_at IS NULL"
                    )[0]
                    # 保存 audit_outbox 的阶段状态，供 run 后续判断与输出复用
                    audit_outbox = query("SELECT COUNT(*) FROM audit_outbox_events WHERE processed_at IS NULL")[0]
                    # 依据 pending、audit、business、audit_outbox 区分处理路径，保证 run 只执行适用分支
                    if pending == audit == business == audit_outbox == 0:
                        # 结束当前循环，继续执行循环后的步骤
                        break
                    # 等待 asyncio.sleep 完成 run 此阶段的边界操作
                    await asyncio.sleep(0.25)
                # 核对 pending、audit、business、audit_outbox 满足 run 的预期契约
                assert pending == audit == business == audit_outbox == 0
                # 为 run 固定 record['queues'] 的成员与顺序，后续处理以此集合为边界
                record["queues"] = {
                    "settlement": pending,
                    "audit": audit,
                    "business_outbox": business,
                    "audit_outbox": audit_outbox,
                }
                # 经 query 取得 record['audit_events']，供 run 后续步骤使用
                record["audit_events"] = query("SELECT COUNT(*),COUNT(projected_at) FROM request_audit_events")
                # 经 query 取得 record['audit_outbox']，供 run 后续步骤使用
                record["audit_outbox"] = query(
                    "SELECT COUNT(*),COUNT(processed_at),COUNT(audit_log_id) FROM audit_outbox_events"
                )
                # 核对 record 满足 run 的预期契约
                assert record["audit_events"][0] == record["audit_events"][1] > 0
                # 核对 record 满足 run 的预期契约
                assert record["audit_outbox"][0] == record["audit_outbox"][1] == record["audit_outbox"][2] > 0
                # 经 query 取得 record['usage']，供 run 后续步骤使用
                record["usage"] = query(
                    "SELECT COUNT(*),COUNT(DISTINCT provider_attempt_id),SUM(quota_eq_amount) FROM usage_records WHERE accounted_at>'2026-10-01'"
                )
                # 经 query 取得 record['ledger']，供 run 后续步骤使用
                record["ledger"] = query(
                    "SELECT COUNT(*),SUM(l.quota_eq_amount) FROM quota_ledger_entries l JOIN quota_transactions t ON t.enterprise_id=l.enterprise_id AND t.id=l.transaction_id JOIN usage_records u ON u.enterprise_id=t.enterprise_id AND u.id=t.usage_record_id WHERE u.accounted_at>'2026-10-01' AND l.direction='debit'"
                )
                # 保存 record['audit_completed'] 的阶段状态，供 run 后续判断与输出复用
                record["audit_completed"] = query(
                    "SELECT COUNT(*) FROM request_audit_entries WHERE status='completed'"
                )[0]
                # 保存 record['costs'] 的阶段状态，供 run 后续判断与输出复用
                record["costs"] = query(
                    "SELECT COUNT(*) FROM usage_cost_projections c JOIN usage_records u ON u.enterprise_id=c.enterprise_id AND u.id=c.usage_record_id WHERE u.accounted_at>'2026-10-01'"
                )[0]
                # 保存 record['supply_pending'] 的阶段状态，供 run 后续判断与输出复用
                record["supply_pending"] = query(
                    "SELECT COUNT(*) FROM provider_usage_cap_reservations c JOIN gateway_requests r ON r.enterprise_id=c.enterprise_id AND r.request_id=c.request_id WHERE r.received_at>'2026-10-01' AND c.status='reserved'"
                )[0]
                # 保存 record['governance_pending'] 的阶段状态，供 run 后续判断与输出复用
                record["governance_pending"] = query(
                    "SELECT COUNT(*) FROM quota_reservations q JOIN gateway_requests r ON r.enterprise_id=q.enterprise_id AND r.request_id=q.request_id WHERE r.received_at>'2026-10-01' AND q.status IN ('active','partially_settled')"
                )[0]
                # 保存 record['usage_valued_published'] 的阶段状态，供 run 后续判断与输出复用
                record["usage_valued_published"] = query(
                    "SELECT COUNT(*) FROM outbox_events WHERE event_type='usage_valued' AND occurred_at>'2026-10-01' AND published_at IS NOT NULL"
                )[0]
                # 核对 record 满足 run 的预期契约
                assert record["governance_pending"] == 0 and record["usage_valued_published"] == 2
                # 核对 list、BinOp.glob、directory 满足 run 的预期契约
                assert not list((directory / "spool").glob("*.json"))
                # 核对 record、Decimal 满足 run 的预期契约
                assert record["usage"] == (2, 2, Decimal("0.000022400000"))
                # 核对 record、Decimal 满足 run 的预期契约
                assert record["ledger"] == (2, Decimal("0.000022400000"))
                # 核对 record 满足 run 的预期契约
                assert record["audit_completed"] == record["costs"] == 2 and record["supply_pending"] == 0
                # 为 run 固定 reconciled 的成员与顺序，后续处理以此集合为边界
                reconciled = []
                # 逐轮处理 record，使 run 按声明的范围推进
                for check in record["browser"]["checks"]:
                    # 依据 check 区分处理路径，保证 run 只执行适用分支
                    if "tierEvidence" not in check:
                        # 跳过本轮剩余步骤，继续处理下一个循环成员
                        continue
                    # 经 query 取得 row，供 run 后续步骤使用
                    row = query(
                        "SELECT p.pricing_snapshot,p.raw_usage_snapshot,u.evidence_snapshot,u.normalized_service_tier,r.estimate_snapshot "
                        "FROM usage_records u JOIN provider_attempts p ON p.enterprise_id=u.enterprise_id AND p.id=u.provider_attempt_id "
                        "JOIN gateway_requests r ON r.enterprise_id=u.enterprise_id AND r.request_id=u.request_id "
                        "WHERE u.id=%s AND p.id=%s AND r.request_id=%s",
                        (check["usageId"], check["attemptId"], check["requestId"]),
                    )
                    # 核对 row 满足 run 的预期契约
                    assert row is not None
                    # 保存 (pricing, raw_usage, evidence, normalized, estimate) 的阶段状态，供 run 后续判断与输出复用
                    pricing, raw_usage, evidence, normalized, estimate = row
                    # 按此处筛选与映射规则准备 (pricing, raw_usage, evidence, estimate)，限定后续处理的数据范围
                    pricing, raw_usage, evidence, estimate = (
                        json.loads(item) if isinstance(item, str) else item or {}
                        for item in (pricing, raw_usage, evidence, estimate)
                    )
                    # 保存 stored 的阶段状态，供 run 后续判断与输出复用
                    stored = evidence["service_tier"]
                    # 保存 browser_tiers 的阶段状态，供 run 后续判断与输出复用
                    browser_tiers = check["tierEvidence"]
                    # 为 run 固定 policy_fields 的成员与顺序，后续处理以此集合为边界
                    policy_fields = {"action", "policy_version", "outgoing_present", "outgoing_tier", "matched_branch"}
                    # 为 run 固定 client_fields 的成员与顺序，后续处理以此集合为边界
                    client_fields = {"present", "raw", "normalized"}
                    # 为 run 固定 observation_fields 的成员与顺序，后续处理以此集合为边界
                    observation_fields = {"tier", "raw", "conflict", "terminal", "unknown", "observed"}
                    # 核对 key、value、browser_tiers、pricing[索引].items、policy_fields 满足 run 的预期契约
                    assert browser_tiers["attempt"]["policy"] == {
                        key: value for key, value in pricing["service_tier_policy"].items() if key in policy_fields
                    }
                    # 核对 key、value、browser_tiers、raw_usage[索引].items、observation_fields 满足 run 的预期契约
                    assert browser_tiers["attempt"]["response_observation"] == {
                        key: value
                        for key, value in raw_usage["service_tier_observation"].items()
                        if key in observation_fields
                    }
                    # 核对 pricing.get、browser_tiers 满足 run 的预期契约
                    assert browser_tiers["attempt"]["response_contract"] == pricing.get("response_tier_contract")
                    # 核对 normalized、stored、browser_tiers 满足 run 的预期契约
                    assert browser_tiers["usage"]["billing_tier"] == stored["billing_tier"] == normalized == "default"
                    # 逐轮处理 此处限定的输入，使 run 按声明的范围推进
                    for key in ("reason", "response_contract", "price_source", "tier_multiplier"):
                        # 依据 key、stored 区分处理路径，保证 run 只执行适用分支
                        if key in stored:
                            # 核对 key、stored、browser_tiers 满足 run 的预期契约
                            assert browser_tiers["usage"][key] == stored[key]
                        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                        else:
                            # 核对 key、browser_tiers 满足 run 的预期契约
                            assert key not in browser_tiers["usage"]
                    # 为 run 固定 expected_gateway 的成员与顺序，后续处理以此集合为边界
                    expected_gateway = {}
                    # 逐轮处理 client_fields、policy_fields，使 run 按声明的范围推进
                    for source, target, fields in (
                        ("client_service_tier", "client", client_fields),
                        ("rejected_service_tier_policy", "policy", policy_fields),
                    ):
                        # 依据 isinstance、dict、estimate.get、source 区分处理路径，保证 run 只执行适用分支
                        if isinstance(estimate.get(source), dict):
                            # 按此处筛选与映射规则准备 expected_gateway[target]，限定后续处理的数据范围
                            expected_gateway[target] = {
                                key: value for key, value in estimate[source].items() if key in fields
                            }
                    # 核对 expected_gateway、browser_tiers 满足 run 的预期契约
                    assert browser_tiers["gateway"] == expected_gateway
                    # 通过 reconciled.append 维护 run 的阶段集合，使后续成员处理基于最新状态
                    reconciled.append(
                        {
                            "request_id": check["requestId"],
                            "attempt_id": check["attemptId"],
                            "usage_id": check["usageId"],
                            "billing_tier": normalized,
                            "policy_action": pricing["service_tier_policy"]["action"],
                            "matched_database_evidence": True,
                        }
                    )
                # 核对 len、reconciled 满足 run 的预期契约
                assert len(reconciled) == 2
                # 保存 record['tier_reconciliation'] 的阶段状态，供 run 后续判断与输出复用
                record["tier_reconciliation"] = reconciled

            # 按此处筛选与映射规则准备 record['ready_final']，限定后续处理的数据范围
            record["ready_final"] = {
                role: (await client.get(f"http://127.0.0.1:{ports[role]}/health/ready")).status_code
                for role in ("management", "gateway", "audit")
            }
            # 核对 set、record[索引].values、record 满足 run 的预期契约
            assert set(record["ready_final"].values()) == {200}
        # 为 run 固定 resources 的成员与顺序，后续处理以此集合为边界
        resources = {}
        # 逐轮处理 record[索引].items、record，使 run 按声明的范围推进
        for role, budget in record["connection_budget"].items():
            # 按此处筛选与映射规则准备 samples，限定后续处理的数据范围
            samples = [json.loads(line) for line in (directory / f"{role}-samples.jsonl").read_text().splitlines()]
            # 核对 samples、all、budget、item 满足 run 的预期契约
            assert samples and all(item["database_pool"]["configured_max"] == budget for item in samples)
            # 为 run 固定 resources[role] 的成员与顺序，后续处理以此集合为边界
            resources[role] = {
                "samples": len(samples),
                "configured_connections": budget,
                "peak_open_connections": max(
                    item["database_pool"]["idle"] + item["database_pool"]["checked_out"] for item in samples
                ),
                "peak_rss_bytes": max(item["rss_bytes"] for item in samples),
                "peak_loop_lag_seconds": max(item["loop_lag_seconds"] for item in samples),
            }
            # 核对 budget、resources、role 满足 run 的预期契约
            assert resources[role]["peak_open_connections"] <= budget
        # 保存 record['resources'] 的阶段状态，供 run 后续判断与输出复用
        record["resources"] = resources
        # 核对 sum、item、resources.values 满足 run 的预期契约
        assert sum(item["configured_connections"] for item in resources.values()) == 42
        # 保存 record['result'] 的阶段状态，供 run 后续判断与输出复用
        record["result"] = "passed"
    # 捕获此处列出的异常，按该分支的规则处理失败
    except BaseException as error:
        # 通过 record.update 维护 run 的阶段集合，使后续成员处理基于最新状态
        record.update(result="failed", error_type=type(error).__name__, error=str(error))
        # 终止 run 此条失败路径，将异常交给调用方决定后续处理
        raise
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 依据 browser、browser.returncode 区分处理路径，保证 run 只执行适用分支
        if browser is not None and browser.returncode is None:
            # The dedicated browser process group belongs only to this run.
            os.killpg(browser.pid, signal.SIGTERM)
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 等待 asyncio.wait_for 完成 run 此阶段的边界操作
                await asyncio.wait_for(browser.wait(), timeout=10)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except TimeoutError:
                # 调用 os.killpg 完成 run 此阶段的边界操作
                os.killpg(browser.pid, signal.SIGKILL)
                # 等待 browser.wait 完成 run 此阶段的边界操作
                await browser.wait()
        # 逐轮处理 processes.values，使 run 按声明的范围推进
        for process in processes.values():
            # 依据 process.poll 区分处理路径，保证 run 只执行适用分支
            if process.poll() is None:
                # 完成 process.terminate 的资源收尾，避免 run 结束后继续占用该资源
                process.terminate()
        # 为 run 固定 record['shutdown'] 的成员与顺序，后续处理以此集合为边界
        record["shutdown"] = {}
        # 逐轮处理 processes.items，使 run 按声明的范围推进
        for name, process in processes.items():
            # 保存 forced 的阶段状态，供 run 后续判断与输出复用
            forced = False
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 调用 process.wait 完成 run 此阶段的边界操作
                process.wait(timeout=30)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except subprocess.TimeoutExpired:
                # 保存 forced 的阶段状态，供 run 后续判断与输出复用
                forced = True
                # 完成 process.kill 的资源收尾，避免 run 结束后继续占用该资源
                process.kill()
                # 调用 process.wait 完成 run 此阶段的边界操作
                process.wait(timeout=5)
            # 为 run 固定 record['shutdown'][name] 的成员与顺序，后续处理以此集合为边界
            record["shutdown"][name] = {"returncode": process.returncode, "forced": forced}
        # 逐轮处理 handles，使 run 按声明的范围推进
        for handle in handles:
            # 完成 handle.close 的资源收尾，避免 run 结束后继续占用该资源
            handle.close()
        # 保存 record['schema_cleanup_performed'] 的阶段状态，供 run 后续判断与输出复用
        record["schema_cleanup_performed"] = False
        # 经 datetime.now(…).isoformat 取得 record['finished_at']，供 run 后续步骤使用
        record["finished_at"] = datetime.now(UTC).isoformat()
        # 调用 write 完成 run 此阶段的边界操作
        write(directory / "evidence.json", record)
    # 通过 print 交付 run 的输出，使调用方或后续步骤取得结果
    print(json.dumps({"result": record["result"], "schema": schema, "queues": record.get("queues")}))


# 依据 __name__ 区分处理路径，保证 accept_streaming_browser_live 只执行适用分支
if __name__ == "__main__":
    # 经 argparse.ArgumentParser 取得 parser，供 accept_streaming_browser_live 后续步骤使用
    parser = argparse.ArgumentParser(description=__doc__)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("mode", choices=("run", "role", "upstream"))
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    workspace = ROOT / "var" / "local-hardening" / "streaming"
    parser.add_argument("--output", default=str(workspace / f"live-{uuid4().hex[:8]}"))
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--role", choices=("management", "gateway", "audit", "audit-consumer", "poller"))
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--port", type=int, default=0)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--native-bin", default="/usr/bin")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument(
        "--dependency-config",
        default=str(workspace / "dependency-env.json"),
        help="Local test dependency settings, read only in run mode.",
    )
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    # 经 parser.parse_args 取得 args，供 accept_streaming_browser_live 后续步骤使用
    args = parser.parse_args()
    # 依据 args.mode 区分处理路径，保证 accept_streaming_browser_live 只执行适用分支
    if args.mode == "run":
        # 恢复 dependency 的结构化输入，后续逻辑只处理解析后的数据形状
        dependency = json.loads(Path(args.dependency_config).read_text())
        # 核对 dependency、int 满足 accept_streaming_browser_live 的预期契约
        assert dependency["MYSQL_HOST"] == "127.0.0.1" and int(dependency["MYSQL_PORT"]) == 13309
        # 经 Path(…).read_text(…).strip 取得 args.mysql_password，供 accept_streaming_browser_live 后续步骤使用
        args.mysql_password = Path(dependency["MYSQL_PASSWORD_FILE"]).read_text().strip()
        # 保存 args.native_bin 的阶段状态，供 accept_streaming_browser_live 后续判断与输出复用
        args.native_bin = dependency["PATH_PREFIX"]
        # 保存 os.environ['LD_LIBRARY_PATH'] 的阶段状态，供 accept_streaming_browser_live 后续判断与输出复用
        os.environ["LD_LIBRARY_PATH"] = dependency["LD_LIBRARY_PATH"]
        # 调用 asyncio.run 完成 accept_streaming_browser_live 此阶段的边界操作
        asyncio.run(run(args))
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:

        # 复用共享边界 tools.accept_streaming_role_contention，避免在本模块复制其规则
        from tools.accept_streaming_role_contention import role, upstream

        # 调用 asyncio.run 完成 accept_streaming_browser_live 此阶段的边界操作
        asyncio.run(role(args) if args.mode == "role" else upstream(args))
