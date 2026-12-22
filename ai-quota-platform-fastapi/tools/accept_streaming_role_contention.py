"""T22: real five-role contention in an owned, retained synthetic MySQL schema.

Only loopback test MySQL 13307/13308 is accepted. No business schema or shared Redis is used.
The child wrapper adds passive sampling and a synthetic license trust root; actual
HTTP apps, task runners, financial transactions and file writers remain unchanged.
"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 argparse 依赖，使 accept_streaming_role_contention 使用标准接口完成其职责
import argparse

# 装配 asyncio 依赖，使 accept_streaming_role_contention 使用标准接口完成其职责
import asyncio

# 装配 UTC, datetime 依赖，使 accept_streaming_role_contention 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 hashlib 依赖，使 accept_streaming_role_contention 使用标准接口完成其职责
import hashlib

# 装配 importlib 依赖，使 accept_streaming_role_contention 使用标准接口完成其职责
import importlib

# 装配 json 依赖，使 accept_streaming_role_contention 使用标准接口完成其职责
import json

# 装配 os 依赖，使 accept_streaming_role_contention 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 accept_streaming_role_contention 使用标准接口完成其职责
from pathlib import Path
import secrets
import shutil

# 装配 signal 依赖，使 accept_streaming_role_contention 使用标准接口完成其职责
import signal

# 装配 socket 依赖，使 accept_streaming_role_contention 使用标准接口完成其职责
import socket

# 装配 subprocess 依赖，使 accept_streaming_role_contention 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 accept_streaming_role_contention 使用标准接口完成其职责
import sys

# 装配 time 依赖，使 accept_streaming_role_contention 使用标准接口完成其职责
import time

# 装配 Any, cast 依赖，使 accept_streaming_role_contention 使用标准接口完成其职责
from typing import Any, cast

# 装配 uuid4 依赖，使 accept_streaming_role_contention 使用标准接口完成其职责
from uuid import uuid4

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Request


# 保存 ROOT 的阶段状态，供 accept_streaming_role_contention 后续判断与输出复用
ROOT = Path(__file__).resolve().parents[1]
# 调用 sys.path.insert 完成 accept_streaming_role_contention 此阶段的边界操作
sys.path.insert(0, str(ROOT))


# 定义函数 free_port，封装此处处理步骤
def free_port() -> int:
    # 把资源使用限定在 socket.socket() 内，退出时交还上下文管理器收尾
    with socket.socket() as sock:
        # 调用 sock.bind 完成 free_port 此阶段的边界操作
        sock.bind(("127.0.0.1", 0))
        # 将 int、sock.getsockname 交还调用方，作为 free_port 的处理结果
        return int(sock.getsockname()[1])


# 定义函数 write，接收 path, value
def write(path: Path, value) -> None:
    # 通过 path.write_text 交付 write 的输出，使调用方或后续步骤取得结果
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str))


# 定义函数 install_test_trust，接收 directory
def install_test_trust(directory: Path) -> None:

    # 依赖 cryptography 的正式接口处理加密材料与真实性校验
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    # 依赖 cryptography 的正式接口处理加密材料与真实性校验
    from cryptography.hazmat.primitives.serialization import load_pem_public_key

    # 复用共享边界 app.domains.platform，避免在本模块复制其规则
    from app.domains.platform import licensing_crypto as crypto

    # 复用共享边界 app.domains.platform.services，避免在本模块复制其规则
    from app.domains.platform.services import licensing_enforcement, licensing_service

    # 经 load_pem_public_key 取得 key，供 install_test_trust 后续步骤使用
    key = load_pem_public_key((directory / "public.pem").read_bytes())
    # 核对 isinstance、key、Ed25519PublicKey 满足 install_test_trust 的预期契约
    assert isinstance(key, Ed25519PublicKey), "synthetic fixture requires an Ed25519 test issuer"
    # 经 crypto.LicenseVerifier 取得 verifier，供 install_test_trust 后续步骤使用
    verifier = crypto.LicenseVerifier(
        {"test-issuer": crypto.TrustedLicenseKey(key, frozenset({"community_policy", "commercial_license"}))}
    )
    # 保存 crypto.RESOURCE_DIRECTORY 的阶段状态，供 install_test_trust 后续判断与输出复用
    crypto.RESOURCE_DIRECTORY = directory
    # The test override intentionally replaces cached getters, with no production cache mutations.
    licensing_enforcement.get_license_verifier = cast(Any, lambda: verifier)
    # 经 cast 取得 licensing_service.get_license_verifier，供 install_test_trust 后续步骤使用
    licensing_service.get_license_verifier = cast(Any, lambda: verifier)


# 定义异步函数 role，接收 args
async def role(args) -> None:

    # 复用共享边界 app.core.service_role，避免在本模块复制其规则
    from app.core.service_role import select_process_role

    # 调用 select_process_role 完成 role 此阶段的边界操作
    select_process_role(args.role)
    # 调用 install_test_trust 完成 role 此阶段的边界操作
    install_test_trust(Path(args.output) / "trust")

    # 复用共享边界 app.core.config，避免在本模块复制其规则
    from app.core.config import settings

    # 复用共享边界 app.core.database，避免在本模块复制其规则
    from app.core.database import engine, licensing_engine, request_audit_engine

    # 复用共享边界 app.core.resources，避免在本模块复制其规则
    from app.core.resources import resource_snapshot

    # 经 Path 取得 directory，供 role 后续步骤使用
    directory = Path(args.output)
    # 经 BinOp.open 取得 samples，供 role 后续步骤使用
    samples = (directory / f"{args.role}-samples.jsonl").open("w")

    # 定义异步函数 sample，封装此处处理步骤
    async def sample() -> None:
        # 为 previous 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
        previous = time.monotonic()
        # 逐轮处理 此处限定的输入，使 sample 按声明的范围推进
        while True:
            # 等待 asyncio.sleep 完成 sample 此阶段的边界操作
            await asyncio.sleep(0.1)
            # 为 current 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
            current = time.monotonic()
            # 经 resource_snapshot 取得 value，供 sample 后续步骤使用
            value = resource_snapshot(
                args.role,
                settings,
                engine,
                request_audit_engine=request_audit_engine,
                licensing_engine=licensing_engine,
            )
            # 通过 value.update 维护 sample 的阶段集合，使后续成员处理基于最新状态
            value.update(
                monotonic=current,
                loop_lag_seconds=max(0, current - previous - 0.1),
                process_cpu_seconds=time.process_time(),
            )
            # 通过 samples.write 交付 sample 的输出，使调用方或后续步骤取得结果
            samples.write(json.dumps(value, default=str) + "\n")
            # 调用 samples.flush 执行其约定操作
            samples.flush()
            # 保存 previous 的阶段状态，供 sample 后续判断与输出复用
            previous = current

    # 经 asyncio.create_task 取得 sampler，供 role 后续步骤使用
    sampler = asyncio.create_task(sample())
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 依据 args.role 区分处理路径，保证 role 只执行适用分支
        if args.role in {"poller", "audit-consumer"}:

            # 复用共享边界 app.poller，避免在本模块复制其规则
            from app.poller import async_main, prepare_process

            # 调用 prepare_process 完成 role 此阶段的边界操作
            prepare_process(args.role)
            # 依据 args.role 区分处理路径，保证 role 只执行适用分支
            if args.role == "poller":
                # Time actual runners, including failed calls; never replace their work with a delay.
                targets = (
                    ("app.domains.background_runtime", "run_export_schedule_pass", "exports"),
                    ("app.domains.archival.runtime", "run_archive_pass", "archive-lifecycle"),
                    ("app.domains.accounting.gateway_workers", "run_gateway_settlement_pass", "gateway-settlement"),
                    ("app.domains.background_runtime", "run_outbox_dispatch_pass", "business-outbox"),
                )
                # 逐轮处理 targets，使 role 按声明的范围推进
                for module_name, function, name in targets:
                    # 经 importlib.import_module 取得 module，供 role 后续步骤使用
                    module = importlib.import_module(module_name)
                    # 经 getattr 取得 original，供 role 后续步骤使用
                    original = getattr(module, function)

                    # 定义异步函数 measured，接收 _original, _name
                    async def measured(*positional, _original=original, _name=name, **keywords):
                        # 为 start 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
                        start = time.monotonic()
                        # 保存 outcome 的阶段状态，供 measured 后续判断与输出复用
                        outcome = "failed"
                        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                        try:
                            # 异步调用完成后保留 result，供 measured 后续步骤使用
                            result = await _original(*positional, **keywords)
                            # 保存 outcome 的阶段状态，供 measured 后续判断与输出复用
                            outcome = "returned"
                            # 将 result 交还调用方，作为 measured 的处理结果
                            return result
                        # 无论前面成功或失败，均执行此处的最终收尾
                        finally:
                            # 把资源使用限定在 (directory / 'task-spans.jsonl').open('a') 内，退出时交还上下文管理器收尾
                            with (directory / "task-spans.jsonl").open("a") as log:
                                # 通过 log.write 交付 measured 的输出，使调用方或后续步骤取得结果
                                log.write(
                                    json.dumps(dict(task=_name, start=start, end=time.monotonic(), outcome=outcome))
                                    + "\n"
                                )

                    # 调用 setattr 完成 role 此阶段的边界操作
                    setattr(module, function, measured)
            # 等待 async_main 完成 role 此阶段的边界操作
            await async_main(role=args.role)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:

            # 装配 uvicorn 依赖，使 role 使用标准接口完成其职责
            import uvicorn

            # 保存 app 的阶段状态，供 role 后续判断与输出复用
            app = importlib.import_module("app." + args.role).app
            # 等待 uvicorn.Server(…).serve 完成 role 此阶段的边界操作
            await uvicorn.Server(
                uvicorn.Config(app, host="127.0.0.1", port=args.port, log_level="warning", timeout_graceful_shutdown=30)
            ).serve()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 sampler.cancel 完成 role 此阶段的边界操作
        sampler.cancel()
        # 等待 asyncio.gather 完成 role 此阶段的边界操作
        await asyncio.gather(sampler, return_exceptions=True)
        # 完成 samples.close 的资源收尾，避免 role 结束后继续占用该资源
        samples.close()


# 定义异步函数 upstream，接收 args
async def upstream(args) -> None:

    # 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
    from fastapi import FastAPI

    # 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
    from fastapi.responses import StreamingResponse

    # 装配 uvicorn 依赖，使 upstream 使用标准接口完成其职责
    import uvicorn

    # 复用共享边界 tools.benchmark_gateway_pipeline，避免在本模块复制其规则
    from tools.benchmark_gateway_pipeline import upstream_frames

    # 经 FastAPI 取得 app，供 upstream 后续步骤使用
    app = FastAPI()

    # 定义异步函数 chat，接收 request
    @app.post("/v1/chat/completions")
    async def chat(request: Request):
        # 异步调用完成后保留 body，供 chat 后续步骤使用
        body = await request.json()
        # 核对 body 满足 chat 的预期契约
        assert body["model"] == "deepseek-chat" and body["stream"]

        # 定义异步函数 frames，封装此处处理步骤
        async def frames():
            # 逐轮处理 upstream_frames，使 frames 按声明的范围推进
            for frame in upstream_frames(chunks=12, chunk_bytes=256):
                await asyncio.sleep(0.04)  # Actual synthetic upstream pace, never an export substitute.
                # 向调用方逐项交付 frame
                yield frame

        # 将 StreamingResponse、frames 交还调用方，作为 chat 的处理结果
        return StreamingResponse(frames(), media_type="text/event-stream")

    # 等待 uvicorn.Server(…).serve 完成 upstream 此阶段的边界操作
    await uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=args.port, log_level="warning")).serve()


# 定义函数 initialize_schema，接收 schema
def initialize_schema(schema: str) -> None:

    # 装配 pymysql 依赖，使 initialize_schema 使用标准接口完成其职责
    import pymysql

    # 复用共享边界 app.core.config，避免在本模块复制其规则
    from app.core.config import settings

    # 复用共享边界 tools.validate_mysql_release，避免在本模块复制其规则
    from tools.validate_mysql_release import (
        FULL_DDL,
        PRODUCTION_SEED,
        _require_safe_schema,
        mysql_client,
        rewrite_release_database,
        run_sql,
    )

    # 核对 settings.MYSQL_HOST、settings.MYSQL_PORT 满足 initialize_schema 的预期契约
    assert settings.MYSQL_HOST == "127.0.0.1" and settings.MYSQL_PORT in {13307, 13308}
    # 调用 _require_safe_schema 完成 initialize_schema 此阶段的边界操作
    _require_safe_schema(schema)
    # 把资源使用限定在 pymysql.connect(host='127.0.0.1', port=settings.M… 内，退出时交还上下文管理器收尾
    with pymysql.connect(host="127.0.0.1", port=settings.MYSQL_PORT, user="root", password="", autocommit=True) as db:
        # 把资源使用限定在 db.cursor() 内，退出时交还上下文管理器收尾
        with db.cursor() as cursor:
            # 调用 cursor.execute 完成 initialize_schema 此阶段的边界操作
            cursor.execute("SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name=%s", (schema,))
            # 核对 cursor.fetchone 满足 initialize_schema 的预期契约
            assert cursor.fetchone()[0] == 0, "refuse existing schema"
        # 逐轮处理 FULL_DDL、PRODUCTION_SEED，使 initialize_schema 按声明的范围推进
        for source in (FULL_DDL, PRODUCTION_SEED):
            # 调用 run_sql 完成 initialize_schema 此阶段的边界操作
            run_sql(mysql_client(), rewrite_release_database(Path(source).read_text(), schema))
        # 恢复 records 的结构化输入，后续逻辑只处理解析后的数据形状
        records = json.loads((ROOT / "test/fixtures/mysql_acceptance_records.json").read_text())
        # 把资源使用限定在 db.cursor() 内，退出时交还上下文管理器收尾
        with db.cursor() as cursor:
            # 调用 cursor.execute 完成 initialize_schema 此阶段的边界操作
            cursor.execute(f"USE `{schema}`")
            # 逐轮处理 records.items，使 initialize_schema 按声明的范围推进
            for table, rows in records.items():
                # 核对 table.replace(…).isalnum、table.replace 满足 initialize_schema 的预期契约
                assert table.replace("_", "").isalnum()
                # 逐轮处理 rows，使 initialize_schema 按声明的范围推进
                for row in rows:
                    # 核对 all、key.replace(…).isalnum、row、key.replace 满足 initialize_schema 的预期契约
                    assert all(key.replace("_", "").isalnum() for key in row)
                    # 经 Constant.join 取得 fields，供 initialize_schema 后续步骤使用
                    fields = ",".join(f"`{key}`" for key in row)
                    # 按此处筛选与映射规则准备 values，限定后续处理的数据范围
                    values = [
                        bytes.fromhex(value["hex"]) if isinstance(value, dict) else value for value in row.values()
                    ]
                    # 调用 cursor.execute 完成 initialize_schema 此阶段的边界操作
                    cursor.execute(f"INSERT INTO `{table}` ({fields}) VALUES ({','.join(['%s'] * len(row))})", values)


# 定义异步函数 seed，接收 schema, directory, upstream_port, rows
async def seed(schema, directory, upstream_port, rows):

    # 依赖 cryptography 的正式接口处理加密材料与真实性校验
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy.ext.asyncio import async_sessionmaker

    # 复用共享边界 app.domains.accounting.rate_models，避免在本模块复制其规则
    from app.domains.accounting.rate_models import ModelCollectionSource

    # 复用共享边界 app.domains.configuration.models，避免在本模块复制其规则
    from app.domains.configuration.models import ExportSchedule

    # 复用共享边界 app.domains.supply.model_identity，避免在本模块复制其规则
    from app.domains.supply.model_identity import binding_endpoint_identity

    # 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
    from app.domains.supply.models import Provider, ProviderAccount

    # 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
    from app.domains.supply.provider_catalog import ProviderAccountModel

    # 复用共享边界 test.integration，避免在本模块复制其规则
    from test.integration import test_usage_export_mysql as export_fixture

    # 复用共享边界 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
    from test.integration.test_provider_account_creation_mysql import _account_engine

    # 复用共享边界 test.support.component_licensing，避免在本模块复制其规则
    from test.support.component_licensing import install_component_license

    # 装配 fixture 依赖，使 seed 使用标准接口完成其职责
    from tools import benchmark_gateway_fixture as fixture

    # 保存 export_fixture.ROW_COUNT 的阶段状态，供 seed 后续判断与输出复用
    export_fixture.ROW_COUNT = rows
    # 等待 export_fixture.seed_export_rows 完成 seed 此阶段的边界操作
    await export_fixture.seed_export_rows(schema)
    # 经 _account_engine 取得 engine，供 seed 后续步骤使用
    engine = _account_engine(schema)
    # 经 async_sessionmaker 取得 sessions，供 seed 后续步骤使用
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 异步调用完成后保留 keys，供 seed 后续步骤使用
        keys = await fixture.setup(sessions, 1, "http://127.0.0.1:18191/v1", keys=10)
        # 保存 (patch, temporary, issuer) 的阶段状态，供 seed 后续判断与输出复用
        patch, temporary, issuer = fixture._KEEPALIVE[-1]
        # 等待 install_component_license 完成 seed 此阶段的边界操作
        await install_component_license(sessions, issuer, patch, components=("reports.delivery_automation",))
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
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 异步调用完成后保留 provider，供 seed 后续步骤使用
            provider = await db.get(Provider, 1001)
            # 异步调用完成后保留 account，供 seed 后续步骤使用
            account = await db.get(ProviderAccount, 3101)
            # 核对 provider、account 满足 seed 的预期契约
            assert provider is not None and account is not None
            # 保存 provider.api_base_url, account.base_url 的阶段状态，供 seed 后续判断与输出复用
            provider.api_base_url = account.base_url = f"http://127.0.0.1:{upstream_port}/v1"
            # 异步调用完成后保留 binding，供 seed 后续步骤使用
            binding = await db.get(ProviderAccountModel, 3111)
            # 核对 binding 满足 seed 的预期契约
            assert binding is not None
            # 经 binding_endpoint_identity 取得 binding.endpoint_identity，供 seed 后续步骤使用
            binding.endpoint_identity = binding_endpoint_identity(account, provider)
            # 异步调用完成后保留 source，供 seed 后续步骤使用
            source = await db.get(ModelCollectionSource, 3121)
            # 核对 source 满足 seed 的预期契约
            assert source is not None
            # 保存 source.endpoint_identity 的阶段状态，供 seed 后续判断与输出复用
            source.endpoint_identity = binding.endpoint_identity
            # 逐轮处理 enumerate，使 seed 按声明的范围推进
            for index, (scope, scope_id, fmt) in enumerate(
                (("enterprise", 1, "csv"), ("access_key", 40, "json"), ("project", 20, "xlsx"))
            ):
                # 通过 db.add 维护 seed 的阶段集合，使后续成员处理基于最新状态
                db.add(
                    ExportSchedule(
                        enterprise_id=1,
                        schedule_code=f"t22-{index}",
                        name="T22 synthetic export",
                        scope_type=scope,
                        scope_key=f"{scope}:{scope_id}",
                        filter_spec={},
                        filter_hash=hashlib.sha256(f"t22-{index}".encode()).digest(),
                        frequency="daily",
                        schedule_spec={},
                        timezone="UTC",
                        format=fmt,
                        last_run_at=export_fixture.START,
                        next_run_at=export_fixture.END,
                        status="active",
                    )
                )
        # NullPool used only during seeding; child services use their unchanged role budgets.
        return keys
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 seed 结束后继续占用该资源
        await engine.dispose()


# 定义函数 child_limit，封装此处处理步骤
def child_limit() -> None:

    # 装配 resource 依赖，使 child_limit 使用标准接口完成其职责
    import resource

    # 经 sorted 取得 available，供 child_limit 后续步骤使用
    available = sorted(os.sched_getaffinity(0))
    # 调用 os.sched_setaffinity 完成 child_limit 此阶段的边界操作
    os.sched_setaffinity(0, available[:2])
    # 调用 resource.setrlimit 完成 child_limit 此阶段的边界操作
    resource.setrlimit(resource.RLIMIT_AS, (1536 * 1024**2, 1536 * 1024**2))


def summarize(directory: Path, record: dict, rows: int) -> None:
    """Validate observed concurrency and actual generated output, not only task return codes."""

    # 装配 csv 依赖，使 summarize 使用标准接口完成其职责
    import csv

    # 定义函数 percentile，接收 values, fraction
    def percentile(values, fraction):
        # 经 sorted 取得 ordered，供 percentile 后续步骤使用
        ordered = sorted(values)
        # 将 ordered、min、int、len、fraction 交还调用方，作为 percentile 的处理结果
        return ordered[min(len(ordered) - 1, int((len(ordered) - 1) * fraction))]

    # 为 summarize 固定 metrics 的成员与顺序，后续处理以此集合为边界
    metrics = {}
    # 逐轮处理 record[索引].items、record，使 summarize 按声明的范围推进
    for role_name, budget in record["service_connection_budget"].items():
        # 按此处筛选与映射规则准备 samples，限定后续处理的数据范围
        samples = [json.loads(line) for line in (directory / f"{role_name}-samples.jsonl").read_text().splitlines()]
        # 核对 samples 满足 summarize 的预期契约
        assert samples, role_name
        # 核对 all、budget、item、samples 满足 summarize 的预期契约
        assert all(item["database_pool"]["configured_max"] == budget for item in samples), role_name
        # 核对 all、budget、item、samples 满足 summarize 的预期契约
        assert all(
            item["database_pool"]["checked_out"] + item["database_pool"]["idle"] <= budget for item in samples
        ), role_name
        # 为 summarize 固定 metrics[role_name] 的成员与顺序，后续处理以此集合为边界
        metrics[role_name] = {
            "samples": len(samples),
            "rss_peak_bytes": max(item["rss_bytes"] for item in samples),
            "checked_out_peak": max(item["database_pool"]["checked_out"] for item in samples),
            "connections_peak": max(
                item["database_pool"]["checked_out"] + item["database_pool"]["idle"] for item in samples
            ),
            "cpu_seconds": samples[-1]["process_cpu_seconds"] - samples[0]["process_cpu_seconds"],
            "performance_final": samples[-1]["performance"],
            "loop_lag_seconds": {
                f"p{n}": percentile([item["loop_lag_seconds"] for item in samples], n / 100) for n in (50, 95, 99)
            },
        }
    # 核对 sum、record[索引].values、record 满足 summarize 的预期契约
    assert sum(record["service_connection_budget"].values()) == 42
    # 保存 record['resource_metrics'] 的阶段状态，供 summarize 后续判断与输出复用
    record["resource_metrics"] = metrics
    # 经 sum 取得 record['sum_role_peak_rss_bytes_upper_bound']，供 summarize 后续步骤使用
    record["sum_role_peak_rss_bytes_upper_bound"] = sum(item["rss_peak_bytes"] for item in metrics.values())
    # 按此处筛选与映射规则准备 spans，限定后续处理的数据范围
    spans = [json.loads(line) for line in (directory / "task-spans.jsonl").read_text().splitlines()]
    # 保存 record['task_spans'] 的阶段状态，供 summarize 后续判断与输出复用
    record["task_spans"] = spans
    # 按此处筛选与映射规则准备 exported，限定后续处理的数据范围
    exported = [item for item in spans if item["task"] == "exports" and item["outcome"] == "returned"]
    # 按此处筛选与映射规则准备 settlements，限定后续处理的数据范围
    settlements = [item for item in spans if item["task"] == "gateway-settlement" and item["outcome"] == "returned"]
    # 按此处筛选与映射规则准备 archives，限定后续处理的数据范围
    archives = [item for item in spans if item["task"] == "archive-lifecycle" and item["outcome"] == "returned"]

    # 定义函数 overlap，接收 a, b
    def overlap(a, b):
        # 将 max、min、a、b 交还调用方，作为 overlap 的处理结果
        return max(a["start"], b["start"]) < min(a["end"], b["end"])

    # 为 summarize 固定 record['overlap'] 的成员与顺序，后续处理以此集合为边界
    record["overlap"] = {
        "export_and_settlement": any(overlap(a, b) for a in exported for b in settlements),
        "export_and_archive": any(overlap(a, b) for a in exported for b in archives),
        "export_and_model_request": any(overlap(a, b) for a in exported for b in record["requests"]),
    }
    # 核对 all、record[索引].values、record 满足 summarize 的预期契约
    assert all(record["overlap"].values()), record["overlap"]
    # A real backlog reduction while exports are running proves some settlement capacity remains.
    advancing = False
    # 逐轮处理 zip、record，使 summarize 按声明的范围推进
    for before, after in zip(record["observations"], record["observations"][1:], strict=False):
        # 依据 any、after、before、item、exported 区分处理路径，保证 summarize 只执行适用分支
        if after["usage_new"] > before["usage_new"] and any(
            item["start"] <= before["at"] <= after["at"] <= item["end"] for item in exported
        ):
            # 保存 advancing 的阶段状态，供 summarize 后续判断与输出复用
            advancing = True
    # 保存 record['accounting_progress_during_export'] 的阶段状态，供 summarize 后续判断与输出复用
    record["accounting_progress_during_export"] = advancing
    # 核对 advancing 满足 summarize 的预期契约
    assert advancing, "no observed accounting progress during real exports"
    # 逐轮处理 record，使 summarize 按声明的范围推进
    for item in record["export_files"]:
        # 保存 path 的阶段状态，供 summarize 后续判断与输出复用
        path = directory / "exports" / item["name"]
        # 依据 path.suffix 区分处理路径，保证 summarize 只执行适用分支
        if path.suffix == ".csv":
            # 把资源使用限定在 path.open(newline='', encoding='utf-8-sig') 内，退出时交还上下文管理器收尾
            with path.open(newline="", encoding="utf-8-sig") as stream:
                # 保存 count 的阶段状态，供 summarize 后续判断与输出复用
                count = sum(1 for _ in csv.reader(stream)) - 1
        # 依据 path.suffix 区分处理路径，保证 summarize 只执行适用分支
        elif path.suffix == ".json":
            # 经 len 取得 count，供 summarize 后续步骤使用
            count = len(json.loads(path.read_text()))
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:

            # 装配 load_workbook 依赖，使 summarize 使用标准接口完成其职责
            from openpyxl import load_workbook

            # 经 load_workbook 取得 workbook，供 summarize 后续步骤使用
            workbook = load_workbook(path, read_only=True)
            # 保存 count 的阶段状态，供 summarize 后续判断与输出复用
            count = sum(1 for _ in workbook.active.rows) - 1
            # 完成 workbook.close 的资源收尾，避免 summarize 结束后继续占用该资源
            workbook.close()
        # 保存 item['rows'] 的阶段状态，供 summarize 后续判断与输出复用
        item["rows"] = count
        # 核对 count、rows 满足 summarize 的预期契约
        assert count == rows, item
    # 按此处筛选与映射规则准备 record['request_latency_seconds']，限定后续处理的数据范围
    record["request_latency_seconds"] = {
        f"p{n}": percentile([item["end"] - item["start"] for item in record["requests"]], n / 100) for n in (50, 95, 99)
    }


# 定义异步函数 run，接收 args
async def run(args) -> None:

    # 依赖 httpx 的正式接口处理上游 HTTP 交互
    import httpx

    # 装配 pymysql 依赖，使 run 使用标准接口完成其职责
    import pymysql

    # 保存 run_id 的阶段状态，供 run 后续判断与输出复用
    run_id = uuid4().hex[:12]
    # 经 Path(…).resolve 取得 directory，供 run 后续步骤使用
    directory = Path(args.output).resolve()
    # 调用 directory.mkdir 完成 run 此阶段的边界操作
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    # 保存 schema 的阶段状态，供 run 后续判断与输出复用
    schema = "tokenplatform_sql_review_" + run_id
    # 按此处筛选与映射规则准备 ports，限定后续处理的数据范围
    ports = {name: free_port() for name in ("management", "gateway", "audit", "redis", "upstream")}
    # 通过 os.environ.update 维护 run 的阶段集合，使后续成员处理基于最新状态
    os.environ.update(
        MYSQL_HOST="127.0.0.1",
        MYSQL_PORT=str(args.mysql_port),
        MYSQL_USER="root",
        MYSQL_PASSWORD="",
        MYSQL_DB="t22_absent_guard",
        REDIS_HOST="127.0.0.1",
        REDIS_PORT=str(ports["redis"]),
        REDIS_PASSWORD="",
        REDIS_DB="0",
        DEBUG="true",
        SECRET_KEY=secrets.token_urlsafe(48),
        JWT_SECRET_KEY=secrets.token_urlsafe(48),
        JWT_REFRESH_SECRET_KEY=secrets.token_urlsafe(48),
        GATEWAY_ASYNC_SETTLEMENT_ENABLED="true",
        RESOURCE_LOG_INTERVAL_SECONDS="5",
        PERFORMANCE_OBSERVATION_ENABLED="true",
        PERFORMANCE_TRACE_SAMPLE_RATE="1",
        SCHEDULED_TASK_LOG_OUTPUT="stdout",
        SQL_ECHO="false",
        REQUEST_AUDIT_SPOOL_DIRECTORY=str(directory / "spool"),
        EXPORT_OUTPUT_DIRECTORY=str(directory / "exports"),
        EXPORT_SCHEDULE_INTERVAL_SECONDS="1",
        ARCHIVE_INTERVAL_SECONDS="1",
        ARCHIVE_BATCH_SIZE="50",
        ARCHIVE_MAX_BATCHES_PER_PASS="2",
        GATEWAY_SETTLEMENT_INTERVAL_SECONDS="1",
        OUTBOX_DISPATCH_INTERVAL_SECONDS="1",
        GLOBAL_RATE_LIMIT_PER_MINUTE="100000",
        POLLER_ENABLED_JOBS="gateway-settlement,exports,archive-lifecycle,business-outbox",
        POLLER_DISABLED_JOBS="",
        AUDIT_CONSUMER_ENABLED_JOBS="audit-outbox,request-audit,content-integrity,audit-compliance",
        AUDIT_CONSUMER_DISABLED_JOBS="",
        ACCESS_KEY_PEPPERS_JSON=json.dumps({"test": "dGVzdC1vbmx5LWNvbGxlY3Rpb24tcGVwcGVyLWtleS0zMg=="}),
        ACCESS_KEY_ACTIVE_PEPPER_ID="test",
        PYTHONPATH=str(ROOT),
        PYTHONUNBUFFERED="1",
    )
    # 通过 os.environ.pop 维护 run 的阶段集合，使后续成员处理基于最新状态
    os.environ.pop("BUSTOKEN_PROCESS_ROLE", None)
    # Explicit native client path, never the 13306 benchmark rewriting wrapper.
    os.environ["PATH"] = args.native_bin + os.pathsep + os.environ["PATH"]
    # 经 dict 取得 record，供 run 后续步骤使用
    record = dict(
        run_id=run_id,
        schema=schema,
        started_at=datetime.now(UTC).isoformat(),
        ports=ports,
        scope="synthetic local contention; not deployment or baseline speed comparison",
        rows=args.rows,
        service_connection_budget=dict(management=8, gateway=16, audit=4, **{"audit-consumer": 4, "poller": 10}),
        resources=dict(
            shared_cpu_affinity=sorted(os.sched_getaffinity(0))[:2],
            per_service_address_space_mib=1536,
            control_connections="seed disposed before load; one observation connection outside service budget",
        ),
        pids={},
        phases={},
        requests=[],
        observations=[],
        readiness_samples=[],
    )
    # 为 run 固定 record['source'] 的成员与顺序，后续处理以此集合为边界
    record["source"] = {
        "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "tracked_diff_sha256": hashlib.sha256(
            subprocess.check_output(["git", "diff", "--binary"], cwd=ROOT)
        ).hexdigest(),
        "tool_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "acceptance_records_sha256": hashlib.sha256(
            (ROOT / "test/fixtures/mysql_acceptance_records.json").read_bytes()
        ).hexdigest(),
        "app_files_sha256": hashlib.sha256(
            b"".join(
                str(path.relative_to(ROOT)).encode() + b"\0" + path.read_bytes() + b"\0"
                for path in sorted((ROOT / "app").rglob("*.py"))
            )
        ).hexdigest(),
    }
    # 调用 write 完成 run 此阶段的边界操作
    write(directory / "evidence.json", record)
    # 为 run 固定 (processes, handles) 的成员与顺序，后续处理以此集合为边界
    processes, handles = {}, []

    # 定义函数 start，接收 name, command, service
    def start(name, command, service=False):
        # 经 BinOp.open 取得 handle，供 start 后续步骤使用
        handle = (directory / f"{name}.log").open("w")
        # 通过 handles.append 维护 start 的阶段集合，使后续成员处理基于最新状态
        handles.append(handle)
        # 经 subprocess.Popen 取得 process，供 start 后续步骤使用
        process = subprocess.Popen(
            command,
            cwd=ROOT,
            env=dict(os.environ, MYSQL_DB=schema, BUSTOKEN_INSTANCE_ID=f"t22-{run_id}-{name}"),
            stdout=handle,
            stderr=subprocess.STDOUT,
            preexec_fn=child_limit if service else None,
        )
        # 保存 processes[name] 的阶段状态，供 start 后续判断与输出复用
        processes[name] = process
        # 保存 record['pids'][name] 的阶段状态，供 start 后续判断与输出复用
        record["pids"][name] = process.pid
        # 将 process 交还调用方，作为 start 的处理结果
        return process

    # 定义函数 start_role，接收 name
    def start_role(name):
        # 将 start、name、sys.executable、__file__、str 交还调用方，作为 start_role 的处理结果
        return start(
            name,
            [
                sys.executable,
                __file__,
                "role",
                "--role",
                name,
                "--port",
                str(ports.get(name, 0)),
                "--output",
                str(directory),
            ],
            True,
        )

    # 保存 connection 的阶段状态，供 run 后续判断与输出复用
    connection = None
    # 保存 stopped_audit 的阶段状态，供 run 后续判断与输出复用
    stopped_audit = False
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 调用 initialize_schema 完成 run 此阶段的边界操作
        initialize_schema(schema)
        # 保存 record['schema_owned'] 的阶段状态，供 run 后续判断与输出复用
        record["schema_owned"] = True
        # 异步调用完成后保留 keys，供 run 后续步骤使用
        keys = await seed(schema, directory, ports["upstream"], args.rows)
        # 调用 start 完成 run 此阶段的边界操作
        start(
            "redis",
            [
                str(Path(args.native_bin) / "redis-server"),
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
        # 逐轮处理 此处限定的输入，使 run 按声明的范围推进
        for name in ("management", "gateway", "audit"):
            # 调用 start_role 完成 run 此阶段的边界操作
            start_role(name)
        # 经 pymysql.connect 取得 connection，供 run 后续步骤使用
        connection = pymysql.connect(
            host="127.0.0.1",
            port=args.mysql_port,
            user="root",
            password="",
            database=schema,
            autocommit=True,
            charset="utf8mb4",
        )

        # 定义函数 query，接收 statement, parameters
        def query(statement, parameters=()):
            # 把资源使用限定在 connection.cursor() 内，退出时交还上下文管理器收尾
            with connection.cursor() as cursor:
                # 调用 cursor.execute 完成 query 此阶段的边界操作
                cursor.execute(statement, parameters)
                # 将 cursor.fetchall 交还调用方，作为 query 的处理结果
                return cursor.fetchall()

        # 保存 record['mysql'] 的阶段状态，供 run 后续判断与输出复用
        record["mysql"] = query("SELECT VERSION(), @@innodb_flush_log_at_trx_commit, @@sync_binlog, @@log_bin")[0]

        # 定义函数 observe，封装此处处理步骤
        def observe():
            # 为 observe 固定 value 的成员与顺序，后续处理以此集合为边界
            value = {"at": time.monotonic()}
            # 为 observe 固定 statements 的成员与顺序，后续处理以此集合为边界
            statements = {
                "pending_settlement": "SELECT COUNT(*) FROM provider_attempts WHERE settlement_status IN ('pending','processing','retry','permanent')",
                "permanent": "SELECT COUNT(*) FROM provider_attempts WHERE settlement_status='permanent'",
                "audit_pending": "SELECT COUNT(*) FROM request_audit_events WHERE projected_at IS NULL",
                "audit_sources": "SELECT COUNT(*) FROM request_audit_events",
                "usage_valued_pending": "SELECT COUNT(*) FROM outbox_events WHERE event_type='usage_valued' AND occurred_at > '2026-10-01' AND published_at IS NULL",
                "usage_valued_published": "SELECT COUNT(*) FROM outbox_events WHERE event_type='usage_valued' AND occurred_at > '2026-10-01' AND published_at IS NOT NULL",
                "export_completed": "SELECT COUNT(*) FROM export_schedules WHERE schedule_code LIKE 't22-%%' AND last_run_at > '2026-09-01 00:00:00'",
                "export_errors": "SELECT COUNT(*) FROM export_schedules WHERE schedule_code LIKE 't22-%%' AND status='error'",
                "archived": "SELECT COUNT(*) FROM usage_record_archives",
                "usage_new": "SELECT COUNT(*) FROM usage_records WHERE accounted_at > '2026-10-01'",
            }
            # 逐轮处理 statements.items，使 observe 按声明的范围推进
            for name, statement in statements.items():
                # 保存 value[name] 的阶段状态，供 observe 后续判断与输出复用
                value[name] = query(statement)[0][0]
            # 保存 value['database_connections_including_observer'] 的阶段状态，供 observe 后续判断与输出复用
            value["database_connections_including_observer"] = query(
                "SELECT COUNT(*) FROM information_schema.processlist WHERE DB=%s", (schema,)
            )[0][0]
            # 保存 value['database_lock_waits'] 的阶段状态，供 observe 后续判断与输出复用
            value["database_lock_waits"] = query(
                "SELECT COUNT(*) FROM performance_schema.data_lock_waits w JOIN performance_schema.data_locks l "
                "ON l.ENGINE_LOCK_ID=w.REQUESTING_ENGINE_LOCK_ID AND l.ENGINE=w.ENGINE WHERE l.OBJECT_SCHEMA=%s",
                (schema,),
            )[0][0]
            # 通过 record[索引].append 维护 observe 的阶段集合，使后续成员处理基于最新状态
            record["observations"].append(value)
            # 调用 write 完成 observe 此阶段的边界操作
            write(directory / "evidence.json", record)
            # 将 value 交还调用方，作为 observe 的处理结果
            return value

        # 把资源使用限定在 httpx.AsyncClient(timeout=60, trust_env=False) 内，退出时交还上下文管理器收尾
        async with httpx.AsyncClient(timeout=60, trust_env=False) as client:

            # 定义异步函数 ready，接收 name, require_ready
            async def ready(name, *, require_ready=True):
                # 为 started 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
                started = time.monotonic()
                # 异步调用完成后保留 response，供 ready 后续步骤使用
                response = await client.get(f"http://127.0.0.1:{ports[name]}/health/ready")
                # 经 response.json 取得 payload，供 ready 后续步骤使用
                payload = response.json()
                # 通过 record[索引].append 维护 ready 的阶段集合，使后续成员处理基于最新状态
                record["readiness_samples"].append(
                    dict(
                        role=name,
                        start=started,
                        end=time.monotonic(),
                        status=response.status_code,
                        payload=payload,
                        observation=record["observations"][-1] if record["observations"] else None,
                    )
                )
                # 依据 require_ready 区分处理路径，保证 ready 只执行适用分支
                if require_ready:
                    # 核对 response.status_code 满足 ready 的预期契约
                    assert response.status_code == 200, (name, response.status_code, payload)
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 核对 response.status_code 满足 ready 的预期契约
                    assert response.status_code in {200, 503}, (name, response.status_code, payload)
                # 将 payload 交还调用方，作为 ready 的处理结果
                return payload

            # 保存 deadline 的阶段状态，供 run 后续判断与输出复用
            deadline = time.monotonic() + 90
            # 为 run 固定 waiting 的成员与顺序，后续处理以此集合为边界
            waiting = {"management", "gateway", "audit"}
            # 逐轮处理 waiting、deadline、time.monotonic，使 run 按声明的范围推进
            while waiting and time.monotonic() < deadline:
                # 逐轮处理 list、waiting，使 run 按声明的范围推进
                for name in list(waiting):
                    # 核对 processes[索引].poll、processes、name 满足 run 的预期契约
                    assert processes[name].poll() is None, f"{name} exited; inspect role log"
                    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                    try:
                        # 等待 ready 完成 run 此阶段的边界操作
                        await ready(name)
                    # 捕获此处列出的异常，按该分支的规则处理失败
                    except (httpx.TransportError, AssertionError):
                        # 跳过本轮剩余步骤，继续处理下一个循环成员
                        continue
                    # 通过 waiting.remove 维护 run 的阶段集合，使后续成员处理基于最新状态
                    waiting.remove(name)
                # 依据 waiting 区分处理路径，保证 run 只执行适用分支
                if waiting:
                    # 等待 asyncio.sleep 完成 run 此阶段的边界操作
                    await asyncio.sleep(0.1)
            # 核对 waiting 满足 run 的预期契约
            assert not waiting, f"readiness timeout: {waiting}"

            # 定义异步函数 request，接收 index
            async def request(index):
                # 为 begin 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
                begin = time.monotonic()
                # 异步调用完成后保留 response，供 request 后续步骤使用
                response = await client.post(
                    f"http://127.0.0.1:{ports['gateway']}/v1/chat/completions",
                    headers={
                        "Authorization": "Bearer " + keys[index % len(keys)],
                        "X-Trace-ID": f"t22-{run_id}-{index}",
                    },
                    json={
                        "model": "deepseek-chat",
                        "stream": True,
                        "messages": [{"role": "user", "content": "synthetic T22 input"}],
                    },
                )
                # 保存 body 的阶段状态，供 request 后续判断与输出复用
                body = response.text
                # 经 dict 取得 result，供 request 后续步骤使用
                result = dict(
                    index=index,
                    start=begin,
                    end=time.monotonic(),
                    status=response.status_code,
                    done="[DONE]" in body,
                    usage='"prompt_tokens": 100' in body or '"prompt_tokens":100' in body,
                )
                # 通过 record[索引].append 维护 request 的阶段集合，使后续成员处理基于最新状态
                record["requests"].append(result)
                # 核对 response.status_code、result 满足 request 的预期契约
                assert response.status_code == 200 and result["done"] and result["usage"], (result, body[:300])

            # 为 record['phases']['initial_requests_start'] 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
            record["phases"]["initial_requests_start"] = time.monotonic()
            # 等待 asyncio.gather 完成 run 此阶段的边界操作
            await asyncio.gather(*(request(index) for index in range(10)))
            # 经 observe 取得 initial，供 run 后续步骤使用
            initial = observe()
            # 核对 initial 满足 run 的预期契约
            assert initial["pending_settlement"] == 10 and initial["audit_pending"] > 0, initial
            # Suspend only the exact owned audit API process; gateway readiness has no audit API dependency.
            os.kill(processes["audit"].pid, signal.SIGSTOP)
            # 保存 stopped_audit 的阶段状态，供 run 后续判断与输出复用
            stopped_audit = True
            await asyncio.sleep(2.1)  # Exceed the unchanged two-second health cache, then really probe DB/Redis.
            # 异步调用完成后保留 record['gateway_ready_with_audit_paused_and_consumers_…，供 run 后续步骤使用
            record["gateway_ready_with_audit_paused_and_consumers_absent"] = await ready("gateway")
            # 完成 os.kill 的资源收尾，避免 run 结束后继续占用该资源
            os.kill(processes["audit"].pid, signal.SIGCONT)
            # 保存 stopped_audit 的阶段状态，供 run 后续判断与输出复用
            stopped_audit = False
            # 为 record['phases']['contention_start'] 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
            record["phases"]["contention_start"] = time.monotonic()
            # 调用 start_role 完成 run 此阶段的边界操作
            start_role("poller")
            # 调用 start_role 完成 run 此阶段的边界操作
            start_role("audit-consumer")

            # 定义异步函数 load，封装此处处理步骤
            async def load():
                # 逐轮处理 range、args.requests，使 load 按声明的范围推进
                for offset in range(10, 10 + args.requests, 8):
                    # 等待 asyncio.gather 完成 load 此阶段的边界操作
                    await asyncio.gather(
                        *(request(index) for index in range(offset, min(offset + 8, 10 + args.requests)))
                    )

            # 经 asyncio.create_task 取得 load_task，供 run 后续步骤使用
            load_task = asyncio.create_task(load())
            # 逐轮处理 load_task.done，使 run 按声明的范围推进
            while not load_task.done():
                # 调用 observe 完成 run 此阶段的边界操作
                observe()
                # 等待 ready 完成 run 此阶段的边界操作
                await ready("gateway", require_ready=False)
                # 等待 asyncio.sleep 完成 run 此阶段的边界操作
                await asyncio.sleep(0.25)
            # 求值 await load_task
            await load_task
            # 为 record['phases']['load_stopped'] 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
            record["phases"]["load_stopped"] = time.monotonic()
            # 保存 deadline 的阶段状态，供 run 后续判断与输出复用
            deadline = time.monotonic() + args.drain_timeout
            # 逐轮处理 deadline、time.monotonic，使 run 按声明的范围推进
            while time.monotonic() < deadline:
                # 逐轮处理 processes.items，使 run 按声明的范围推进
                for name, process in processes.items():
                    # 核对 process.poll 满足 run 的预期契约
                    assert process.poll() is None, f"{name} exited during contention"
                # 经 observe 取得 current，供 run 后续步骤使用
                current = observe()
                # 核对 current 满足 run 的预期契约
                assert current["permanent"] == current["export_errors"] == 0, current
                # 等待 ready 完成 run 此阶段的边界操作
                await ready("gateway", require_ready=False)
                # 依据 current 区分处理路径，保证 run 只执行适用分支
                if (
                    current["pending_settlement"] == current["audit_pending"] == current["usage_valued_pending"] == 0
                    and current["export_completed"] == 3
                    and current["archived"] > 0
                ):
                    # 结束当前循环，继续执行循环后的步骤
                    break
                # 等待 asyncio.sleep 完成 run 此阶段的边界操作
                await asyncio.sleep(0.5)
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 终止 run 此条失败路径，将异常交给调用方决定后续处理
                raise TimeoutError(f"target queues did not drain: {current}")
            # 为 record['phases']['drained'] 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
            record["phases"]["drained"] = time.monotonic()
            # 保存 record['final'] 的阶段状态，供 run 后续判断与输出复用
            record["final"] = current
            # 核对 current、len、record 满足 run 的预期契约
            assert current["usage_new"] == len(record["requests"]), current
            # 核对 current、len、record 满足 run 的预期契约
            assert current["usage_valued_published"] == len(record["requests"]), current
            # 保存 record['accounting'] 的阶段状态，供 run 后续判断与输出复用
            record["accounting"] = query(
                "SELECT COUNT(*), COUNT(DISTINCT provider_attempt_id), SUM(quota_eq_amount) FROM usage_records WHERE accounted_at > '2026-10-01'"
            )[0]
            # 核对 len、record 满足 run 的预期契约
            assert record["accounting"][0] == record["accounting"][1] == len(record["requests"])

            # 装配 Decimal 依赖，使 run 使用标准接口完成其职责
            from decimal import Decimal

            # 核对 record、Decimal、len 满足 run 的预期契约
            assert record["accounting"][2] == Decimal("0.000011200000") * len(record["requests"])
            # 保存 record['supply_pending'] 的阶段状态，供 run 后续判断与输出复用
            record["supply_pending"] = query(
                "SELECT COUNT(*) FROM provider_usage_cap_reservations c JOIN gateway_requests r ON r.enterprise_id=c.enterprise_id AND r.request_id=c.request_id WHERE r.received_at > '2026-10-01' AND c.status='reserved'"
            )[0][0]
            # 核对 record 满足 run 的预期契约
            assert record["supply_pending"] == 0
            # 按此处筛选与映射规则准备 record['export_files']，限定后续处理的数据范围
            record["export_files"] = [
                dict(name=path.name, bytes=path.stat().st_size) for path in (directory / "exports").iterdir()
            ]
            # 核对 all、len、record、item、args.rows 满足 run 的预期契约
            assert len(record["export_files"]) == 3 and all(
                item["bytes"] > args.rows * 30 for item in record["export_files"]
            )
            # 异步调用完成后保留 record['gateway_ready_final']，供 run 后续步骤使用
            record["gateway_ready_final"] = await ready("gateway")
            # 核对 record[索引][索引][索引][索引].get、record 满足 run 的预期契约
            assert record["gateway_ready_final"]["data"]["audit_recording"]["counts"].get("gaps", 0) == 0
            # 保存 record['audit_completed_entries'] 的阶段状态，供 run 后续判断与输出复用
            record["audit_completed_entries"] = query(
                "SELECT COUNT(*) FROM request_audit_entries WHERE status='completed'"
            )[0][0]
            # 核对 record、len 满足 run 的预期契约
            assert record["audit_completed_entries"] == len(record["requests"])
            # 核对 list、BinOp.glob、directory 满足 run 的预期契约
            assert not list((directory / "spool").glob("*.json"))
            # 调用 summarize 完成 run 此阶段的边界操作
            summarize(directory, record, args.rows)
        # 保存 record['result'] 的阶段状态，供 run 后续判断与输出复用
        record["result"] = "passed"
    # 捕获此处列出的异常，按该分支的规则处理失败
    except BaseException as error:
        # 通过 record.update 维护 run 的阶段集合，使后续成员处理基于最新状态
        record.update(result="failed", error_type=type(error).__name__, error=str(error))
        # 调用 write 完成 run 此阶段的边界操作
        write(directory / "evidence.json", record)
        # 终止 run 此条失败路径，将异常交给调用方决定后续处理
        raise
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 依据 stopped_audit 区分处理路径，保证 run 只执行适用分支
        if stopped_audit:
            # 完成 os.kill 的资源收尾，避免 run 结束后继续占用该资源
            os.kill(processes["audit"].pid, signal.SIGCONT)
        # 依据 connection 区分处理路径，保证 run 只执行适用分支
        if connection:
            # 完成 connection.close 的资源收尾，避免 run 结束后继续占用该资源
            connection.close()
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
                process.wait(timeout=40)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except subprocess.TimeoutExpired:
                # 保存 forced 的阶段状态，供 run 后续判断与输出复用
                forced = True
                # 完成 process.kill 的资源收尾，避免 run 结束后继续占用该资源
                process.kill()
                # 调用 process.wait 完成 run 此阶段的边界操作
                process.wait(timeout=10)
            # 经 dict 取得 record['shutdown'][name]，供 run 后续步骤使用
            record["shutdown"][name] = dict(returncode=process.returncode, forced=forced)
        # 逐轮处理 handles，使 run 按声明的范围推进
        for handle in handles:
            # 完成 handle.close 的资源收尾，避免 run 结束后继续占用该资源
            handle.close()
        # 经 record.get 取得 record['schema_retained']，供 run 后续步骤使用
        record["schema_retained"] = record.get("schema_owned", False)
        # 经 datetime.now(…).isoformat 取得 record['finished_at']，供 run 后续步骤使用
        record["finished_at"] = datetime.now(UTC).isoformat()
        # 调用 write 完成 run 此阶段的边界操作
        write(directory / "evidence.json", record)
        # 通过 print 交付 run 的输出，使调用方或后续步骤取得结果
        print(json.dumps({key: record.get(key) for key in ("result", "schema", "error", "final")}, default=str))


# 定义函数 main，封装此处处理步骤
def main() -> None:
    # 经 argparse.ArgumentParser 取得 parser，供 main 后续步骤使用
    parser = argparse.ArgumentParser(description=__doc__)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("mode", choices=("run", "role", "upstream"))
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--output", default="/tmp/t22-" + uuid4().hex[:12])
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--role", choices=("management", "gateway", "audit", "poller", "audit-consumer"))
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--port", type=int, default=0)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--rows", type=int, default=3000)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--requests", type=int, default=64)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--drain-timeout", type=int, default=180)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    redis_server = shutil.which("redis-server") or "/usr/bin/redis-server"
    parser.add_argument("--native-bin", default=str(Path(redis_server).parent))
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--mysql-port", type=int, choices=(13307, 13308), default=13308)
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args()
    # 依据 args.rows、args.requests 区分处理路径，保证 main 只执行适用分支
    if not 100 <= args.rows <= 10000 or not 8 <= args.requests <= 256:
        # 记录 main 此路径的可观察结果，供问题定位与运行追踪使用
        parser.error("bounded synthetic scale required")
    # 调用 asyncio.run 完成 main 此阶段的边界操作
    asyncio.run({"run": run, "role": role, "upstream": upstream}[args.mode](args))


# 依据 __name__ 区分处理路径，保证 accept_streaming_role_contention 只执行适用分支
if __name__ == "__main__":
    # 调用 main 完成 accept_streaming_role_contention 此阶段的边界操作
    main()
