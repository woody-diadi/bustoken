"""Retained-schema real TCP error probes; shared checker for baseline and candidate.

Dedicated MySQL13307/13308, owned Redis and ephemeral listeners. Unknown usage retains
liability and is NEVER counted as zero-backlog success. No capacity/SLA claims.
"""

# 装配 argparse 依赖，使 benchmark_gateway_errors 使用标准接口完成其职责
import argparse

# 装配 asyncio 依赖，使 benchmark_gateway_errors 使用标准接口完成其职责
import asyncio

# 装配 asynccontextmanager, suppress 依赖，使 benchmark_gateway_errors 使用标准接口完成其职责
from contextlib import asynccontextmanager, suppress

# 装配 hashlib 依赖，使 benchmark_gateway_errors 使用标准接口完成其职责
import hashlib

# 装配 BaseHTTPRequestHandler, ThreadingHTTPServer 依赖，使 benchmark_gateway_errors 使用标准接口完成其职责
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# 装配 importlib.util 依赖，使 benchmark_gateway_errors 使用标准接口完成其职责
import importlib.util

# 装配 json 依赖，使 benchmark_gateway_errors 使用标准接口完成其职责
import json

# 装配 os 依赖，使 benchmark_gateway_errors 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 benchmark_gateway_errors 使用标准接口完成其职责
from pathlib import Path

# 装配 secrets 依赖，使 benchmark_gateway_errors 使用标准接口完成其职责
import secrets

# 装配 select 依赖，使 benchmark_gateway_errors 使用标准接口完成其职责
import select

# 装配 signal 依赖，使 benchmark_gateway_errors 使用标准接口完成其职责
import signal

# 装配 socket 依赖，使 benchmark_gateway_errors 使用标准接口完成其职责
import socket

# 装配 subprocess 依赖，使 benchmark_gateway_errors 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 benchmark_gateway_errors 使用标准接口完成其职责
import sys

# 装配 Thread 依赖，使 benchmark_gateway_errors 使用标准接口完成其职责
from threading import Thread

# 装配 time 依赖，使 benchmark_gateway_errors 使用标准接口完成其职责
import time

# 装配 Any 依赖，使 benchmark_gateway_errors 使用标准接口完成其职责
from typing import Any

# 装配 uuid4 依赖，使 benchmark_gateway_errors 使用标准接口完成其职责
from uuid import uuid4


# 为 benchmark_gateway_errors 固定 SCENARIOS 的成员与顺序，后续处理以此集合为边界
SCENARIOS = ("http503", "sse_error", "wire_disconnect", "client_cancel")
# 为 benchmark_gateway_errors 固定 USAGE 的成员与顺序，后续处理以此集合为边界
USAGE = {"prompt_tokens": 100, "completion_tokens": 10, "total_tokens": 110}


# 定义函数 frame，接收 payload
def frame(payload):
    # 将 json.dumps(…).encode、json.dumps、payload 交还调用方，作为 frame 的处理结果
    return b"data: " + json.dumps(payload, separators=(",", ":")).encode() + b"\n\n"


# 定义函数 parse_body，接收 raw
def parse_body(raw):
    # 为 parse_body 固定 values 的成员与顺序，后续处理以此集合为边界
    values = []
    # 逐轮处理 raw.split，使 parse_body 按声明的范围推进
    for record in raw.split(b"\n\n"):
        # 经 Constant.join 取得 content，供 parse_body 后续步骤使用
        content = b"\n".join(line[5:].strip() for line in record.splitlines() if line.startswith(b"data:"))
        # 依据 content 区分处理路径，保证 parse_body 只执行适用分支
        if content and content != b"[DONE]":
            # 通过 values.append 维护 parse_body 的阶段集合，使后续成员处理基于最新状态
            values.append(json.loads(content))
    # 依据 raw、values、raw.startswith 区分处理路径，保证 parse_body 只执行适用分支
    if not values and raw and not raw.startswith(b"data:"):
        # 为 parse_body 固定 values 的成员与顺序，后续处理以此集合为边界
        values = [json.loads(raw)]
    # 将 v[索引].get、v、values、c、isinstance 交还调用方，作为 parse_body 的处理结果
    return {"errors": [v["error"].get("code") for v in values if isinstance(v.get("error"), dict)],
            "usage": [v["usage"] for v in values if v.get("usage")],
            "content": [c["delta"]["content"] for v in values for c in v.get("choices", [])
                        if c.get("delta", {}).get("content")]}


# 定义 ErrorUpstream，集中描述该类型的数据与行为
class ErrorUpstream:
    # 定义函数 __init__，接收 self
    def __init__(self):
        # 为 __init__ 固定 self.records 的成员与顺序，后续处理以此集合为边界
        self.records: dict[str, Any] = {}
        # 保存 owner 的阶段状态，供 __init__ 后续判断与输出复用
        owner = self

        # 定义 Handler，集中描述该类型的数据与行为
        class Handler(BaseHTTPRequestHandler):
            # 保存 protocol_version 的阶段状态，供 __init__ 后续判断与输出复用
            protocol_version = "HTTP/1.1"

            # 定义函数 do_POST，接收 self
            def do_POST(self):
                # 经 int 取得 length，供 do_POST 后续步骤使用
                length = int(self.headers["Content-Length"])
                # 依据 length 区分处理路径，保证 do_POST 只执行适用分支
                if not 0 < length < 65536:
                    # 调用 self.send_error 完成 do_POST 此阶段的边界操作
                    self.send_error(400)
                    # 在 do_POST 此路径结束处理，避免落入后续不适用的操作
                    return
                # 恢复 body 的结构化输入，后续逻辑只处理解析后的数据形状
                body = json.loads(self.rfile.read(length))
                # 保存 mode 的阶段状态，供 do_POST 后续判断与输出复用
                mode = body["metadata"]["error_probe"]
                # 保存 identifier 的阶段状态，供 do_POST 后续判断与输出复用
                identifier = body["metadata"]["probe_id"]
                # 核对 mode、SCENARIOS、len、owner.records 满足 do_POST 的预期契约
                assert mode in SCENARIOS and len(owner.records) < 32
                # 依据 mode 区分处理路径，保证 do_POST 只执行适用分支
                if mode == "http503":
                    # 经 json.dumps(…).encode 取得 first，供 do_POST 后续步骤使用
                    first = json.dumps({"error": {"code": "controlled_unavailable", "type": "server_error",
                                                  "message": "controlled upstream unavailable"}}).encode()
                    # 保存 remaining 的阶段状态，供 do_POST 后续判断与输出复用
                    remaining = b""
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 为 do_POST 固定 payload 的成员与顺序，后续处理以此集合为边界
                    payload: dict[str, Any] = {"choices": [{"index": 0, "delta": {"content": "partial"}, "finish_reason": None}]}
                    # 依据 mode 区分处理路径，保证 do_POST 只执行适用分支
                    if mode == "sse_error":
                        # 保存 payload['usage'] 的阶段状态，供 do_POST 后续判断与输出复用
                        payload["usage"] = USAGE
                    # 经 frame 取得 first，供 do_POST 后续步骤使用
                    first = frame(payload)
                    # 保存 remaining 的阶段状态，供 do_POST 后续判断与输出复用
                    remaining = frame({"error": {"code": "controlled_stream_failure", "type": "server_error",
                                                  "message": "controlled stream failure"}}) + b"data: [DONE]\n\n" if mode == "sse_error" else b""
                # 为 do_POST 固定 record 的成员与顺序，后续处理以此集合为边界
                record = {"scenario": mode, "status": 503 if mode == "http503" else 200,
                          "sent_hex": "", "peer_closed": False}
                # 通过 owner.records.setdefault(…).append 维护 do_POST 的阶段集合，使后续成员处理基于最新状态
                owner.records.setdefault(identifier, []).append(record)
                # 调用 self.send_response 完成 do_POST 此阶段的边界操作
                self.send_response(record["status"])
                # 调用 self.send_header 完成 do_POST 此阶段的边界操作
                self.send_header("Content-Type", "application/json" if mode == "http503" else "text/event-stream")
                # 调用 self.send_header 完成 do_POST 此阶段的边界操作
                self.send_header("Content-Length", str(len(first + remaining) + (512 if mode in {"wire_disconnect", "client_cancel"} else 0)))
                # 调用 self.end_headers 完成 do_POST 此阶段的边界操作
                self.end_headers()
                # 通过 self.wfile.write 交付 do_POST 的输出，使调用方或后续步骤取得结果
                self.wfile.write(first)
                # 调用 self.wfile.flush 执行其约定操作
                self.wfile.flush()
                # 推进 record['sent_hex'] 的累计状态，让后续判定包含本轮处理结果
                record["sent_hex"] += first.hex()
                # 依据 remaining 区分处理路径，保证 do_POST 只执行适用分支
                if remaining:
                    # 调用 time.sleep 完成 do_POST 此阶段的边界操作
                    time.sleep(.02)
                    # 通过 self.wfile.write 交付 do_POST 的输出，使调用方或后续步骤取得结果
                    self.wfile.write(remaining)
                    # 调用 self.wfile.flush 执行其约定操作
                    self.wfile.flush()
                    # 推进 record['sent_hex'] 的累计状态，让后续判定包含本轮处理结果
                    record["sent_hex"] += remaining.hex()
                # 依据 mode 区分处理路径，保证 do_POST 只执行适用分支
                if mode == "client_cancel":
                    # 经 select.select 取得 (readable, _, _)，供 do_POST 后续步骤使用
                    readable, _, _ = select.select([self.connection], [], [], 10)
                    # 经 bool 取得 record['peer_closed']，供 do_POST 后续步骤使用
                    record["peer_closed"] = bool(readable and not self.connection.recv(1))
                # 依据 mode 区分处理路径，保证 do_POST 只执行适用分支
                if mode in {"wire_disconnect", "client_cancel"}:
                    # 保存 self.close_connection 的阶段状态，供 do_POST 后续判断与输出复用
                    self.close_connection = True
                    # 把资源使用限定在 suppress(OSError) 内，退出时交还上下文管理器收尾
                    with suppress(OSError):
                        # 完成 self.connection.shutdown 的资源收尾，避免 do_POST 结束后继续占用该资源
                        self.connection.shutdown(socket.SHUT_RDWR)

            # 定义函数 log_message，接收 self
            def log_message(self, *_):
                # 此分支无需额外操作，保留合法的空语句体
                pass

        # 经 ThreadingHTTPServer 取得 self.server，供 __init__ 后续步骤使用
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        # 保存 self.server.daemon_threads 的阶段状态，供 __init__ 后续判断与输出复用
        self.server.daemon_threads = True
        # 保存 self.thread 的本次读取快照，后续校验以同一份输入为准
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        # 保存 self.origin 的阶段状态，供 __init__ 后续判断与输出复用
        self.origin = f"http://127.0.0.1:{self.server.server_port}/v1"

    # 定义函数 start，接收 self
    def start(self):
        # 调用 self.thread.start 完成 start 此阶段的边界操作
        self.thread.start()

    # 定义函数 close，接收 self
    def close(self):
        # 完成 self.server.shutdown 的资源收尾，避免 close 结束后继续占用该资源
        self.server.shutdown()
        # 调用 self.server.server_close 完成 close 此阶段的边界操作
        self.server.server_close()
        # 调用 self.thread.join 完成 close 此阶段的边界操作
        self.thread.join(timeout=5)


# 定义 SentCapture，集中描述该类型的数据与行为
class SentCapture:
    # 定义函数 __init__，接收 self, app, rows
    def __init__(self, app, *, rows):
        # 为 __init__ 固定 (self.app, self.rows) 的成员与顺序，后续处理以此集合为边界
        self.app, self.rows = app, rows

    # 定义异步函数 __call__，接收 self, scope, receive, send
    async def __call__(self, scope, receive, send):
        # 经 dict(…).get(…).decode 取得 key，供 __call__ 后续步骤使用
        key = dict(scope.get("headers", [])).get(b"idempotency-key", b"").decode()
        # 根据 key.startswith 识别可提前完成的路径，避免继续执行后续步骤
        if not key.startswith("error-probe-"):
            # 将 self.app、scope、receive、send 交还调用方，作为 __call__ 的处理结果
            return await self.app(scope, receive, send)
        # 经 self.rows.setdefault 取得 row，供 __call__ 后续步骤使用
        row = self.rows.setdefault(key, {"sent_hex": "", "send_errors": 0, "completed": False})

        # 定义异步函数 observed，接收 message
        async def observed(message):
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 等待 send 完成 observed 此阶段的边界操作
                await send(message)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except BaseException:
                # 推进 row['send_errors'] 的累计状态，让后续判定包含本轮处理结果
                row["send_errors"] += 1
                # 终止 observed 此条失败路径，将异常交给调用方决定后续处理
                raise
            # 依据 message 区分处理路径，保证 observed 只执行适用分支
            if message["type"] == "http.response.start":
                # 保存 row['status'] 的阶段状态，供 observed 后续判断与输出复用
                row["status"] = message["status"]
            # 依据 message 区分处理路径，保证 observed 只执行适用分支
            if message["type"] == "http.response.body":
                # 推进 row['sent_hex'] 的累计状态，让后续判定包含本轮处理结果
                row["sent_hex"] += message.get("body", b"").hex()
                # 核对 len、row 满足 observed 的预期契约
                assert len(row["sent_hex"]) <= 65536
                # 保存 row['completed'] 的阶段状态，供 observed 后续判断与输出复用
                row["completed"] = not message.get("more_body", False)
        # 等待 self.app 完成 __call__ 此阶段的边界操作
        await self.app(scope, receive, observed)


# 定义函数 load_fixture，封装此处处理步骤
def load_fixture():
    # 经 importlib.util.spec_from_file_location 取得 spec，供 load_fixture 后续步骤使用
    spec = importlib.util.spec_from_file_location("shared_error_fixture", Path(__file__).with_name("benchmark_gateway_fixture.py"))
    # 用 spec、spec.loader 守住此处前置约束，不满足合法路径时立即拒绝继续
    if spec is None or spec.loader is None:
        # 终止 load_fixture 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("fixture unavailable")
    # 经 importlib.util.module_from_spec 取得 fixture，供 load_fixture 后续步骤使用
    fixture = importlib.util.module_from_spec(spec)
    # 调用 spec.loader.exec_module 完成 load_fixture 此阶段的边界操作
    spec.loader.exec_module(fixture)
    # 将 fixture 交还调用方，作为 load_fixture 的处理结果
    return fixture


def create_retained_schema(schema):
    """Same release + inert records, but explicitly retain this owned schema for review."""

    # 装配 pymysql 依赖，使 create_retained_schema 使用标准接口完成其职责
    import pymysql

    # 复用共享边界 app.core.config，避免在本模块复制其规则
    from app.core.config import settings

    # 复用共享边界 tools.validate_mysql_release，避免在本模块复制其规则
    from tools.validate_mysql_release import FULL_DDL, PRODUCTION_SEED, mysql_client, rewrite_release_database, run_sql

    # 核对 settings.MYSQL_HOST、settings.MYSQL_PORT 满足 create_retained_schema 的预期契约
    assert settings.MYSQL_HOST == "127.0.0.1" and settings.MYSQL_PORT in {13307, 13308}
    # 核对 schema.startswith、len、schema.rsplit 满足 create_retained_schema 的预期契约
    assert schema.startswith("tokenplatform_sql_review_") and len(schema.rsplit("_", 1)[-1]) == 12
    # 把资源使用限定在 pymysql.connect(host=settings.MYSQL_HOST, port=se…, db.cursor() 内，退出时交还上下文管理器收尾
    with pymysql.connect(host=settings.MYSQL_HOST, port=settings.MYSQL_PORT, user=settings.MYSQL_USER,
                         password=settings.MYSQL_PASSWORD, autocommit=True) as db, db.cursor() as cursor:
        # 调用 cursor.execute 完成 create_retained_schema 此阶段的边界操作
        cursor.execute("SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name=%s", (schema,))
        # 用 cursor.fetchone 守住此处前置约束，不满足合法路径时立即拒绝继续
        if cursor.fetchone()[0]:
            # 终止 create_retained_schema 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("refuse existing schema")
        # 保存 saved 的阶段状态，供 create_retained_schema 后续判断与输出复用
        saved = settings.MYSQL_DB
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 保存 settings.MYSQL_DB 的阶段状态，供 create_retained_schema 后续判断与输出复用
            settings.MYSQL_DB = "error_probe_ddl_guard"
            # 逐轮处理 FULL_DDL、PRODUCTION_SEED，使 create_retained_schema 按声明的范围推进
            for path in (FULL_DDL, PRODUCTION_SEED):
                # 调用 run_sql 完成 create_retained_schema 此阶段的边界操作
                run_sql(mysql_client(), rewrite_release_database(Path(path).read_text(), schema))
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 保存 settings.MYSQL_DB 的阶段状态，供 create_retained_schema 后续判断与输出复用
            settings.MYSQL_DB = saved
        # 恢复 records 的结构化输入，后续逻辑只处理解析后的数据形状
        records = json.loads((Path(__file__).resolve().parents[1] / "test/fixtures/mysql_acceptance_records.json").read_text())
        # 调用 cursor.execute 完成 create_retained_schema 此阶段的边界操作
        cursor.execute(f"USE `{schema}`")
        # 逐轮处理 records.items，使 create_retained_schema 按声明的范围推进
        for table, rows in records.items():
            # 核对 table.replace(…).isalnum、table.replace 满足 create_retained_schema 的预期契约
            assert table.replace("_", "").isalnum()
            # 逐轮处理 rows，使 create_retained_schema 按声明的范围推进
            for row in rows:
                # 经 Constant.join 取得 columns，供 create_retained_schema 后续步骤使用
                columns = ",".join(f"`{key}`" for key in row)
                # 经 tuple 取得 values，供 create_retained_schema 后续步骤使用
                values = tuple(bytes.fromhex(v["hex"]) if isinstance(v, dict) else v for v in row.values())
                # 调用 cursor.execute 完成 create_retained_schema 此阶段的边界操作
                cursor.execute(f"INSERT INTO `{table}` ({columns}) VALUES ({','.join(['%s'] * len(row))})", values)


# 定义异步函数 serve，接收 args
async def serve(args):
    # 调用 sys.path.insert 完成 serve 此阶段的边界操作
    sys.path.insert(0, str(Path(args.source_root).resolve()))

    # Never reuse a management process or its database budget for gateway probes.
    from app.core.service_role import select_process_role

    # 调用 select_process_role 完成 serve 此阶段的边界操作
    select_process_role("gateway")
    # 保存 os.environ['MYSQL_DB'] 的阶段状态，供 serve 后续判断与输出复用
    os.environ["MYSQL_DB"] = args.schema

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import text

    # 装配 uvicorn 依赖，使 serve 使用标准接口完成其职责
    import uvicorn

    # 复用共享边界 app.core.database，避免在本模块复制其规则
    from app.core.database import async_session

    # 复用共享边界 app.domains，避免在本模块复制其规则
    from app.domains import runtime

    # 复用共享边界 app.domains.accounting，避免在本模块复制其规则
    from app.domains.accounting import gateway_workers, proxy_api

    # 复用共享边界 app.domains.integrations，避免在本模块复制其规则
    from app.domains.integrations import request_audit

    # 复用共享边界 app.main，避免在本模块复制其规则
    from app.main import create_app

    # 复用共享边界 app.utils.content_safety_client，避免在本模块复制其规则
    from app.utils.content_safety_client import content_safety_http_lifespan

    # 复用共享边界 app.utils.upstream_client，避免在本模块复制其规则
    from app.utils.upstream_client import upstream_http_lifespan

    # 复用共享边界 app.utils.vault_client，避免在本模块复制其规则
    from app.utils.vault_client import vault_http_lifespan

    # 调用 create_retained_schema 完成 serve 此阶段的边界操作
    create_retained_schema(args.schema)
    # 经 ErrorUpstream 取得 upstream，供 serve 后续步骤使用
    upstream = ErrorUpstream()
    # 调用 upstream.start 完成 serve 此阶段的边界操作
    upstream.start()
    # 经 load_fixture 取得 fixture，供 serve 后续步骤使用
    fixture = load_fixture()
    # 异步调用完成后保留 keys，供 serve 后续步骤使用
    keys = await fixture.setup(async_session, 1, "http://127.0.0.1:18191/v1", keys=1)
    # Base setup's inert historical endpoint is replaced before any request, in
    # this new owned schema only; no connection is ever made to18191.
    async with async_session.begin() as db:

        # 复用共享边界 app.domains.accounting.rate_models，避免在本模块复制其规则
        from app.domains.accounting.rate_models import ModelCollectionSource

        # 复用共享边界 app.domains.supply.model_identity，避免在本模块复制其规则
        from app.domains.supply.model_identity import binding_endpoint_identity

        # 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
        from app.domains.supply.models import Provider, ProviderAccount

        # 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
        from app.domains.supply.provider_catalog import ProviderAccountModel

        # 异步调用完成后保留 provider，供 serve 后续步骤使用
        provider = await db.get(Provider, 1001)
        # 异步调用完成后保留 account，供 serve 后续步骤使用
        account = await db.get(ProviderAccount, 3101)
        # 保存 provider.api_base_url, account.base_url 的阶段状态，供 serve 后续判断与输出复用
        provider.api_base_url = account.base_url = upstream.origin
        # 异步调用完成后保留 binding，供 serve 后续步骤使用
        binding = await db.get(ProviderAccountModel, 3111)
        # 经 binding_endpoint_identity 取得 binding.endpoint_identity，供 serve 后续步骤使用
        binding.endpoint_identity = binding_endpoint_identity(account, provider)
        # 异步调用完成后保留 source，供 serve 后续步骤使用
        source = await db.get(ModelCollectionSource, 3121)
        # 保存 source.endpoint_identity 的阶段状态，供 serve 后续判断与输出复用
        source.endpoint_identity = binding.endpoint_identity

    # 定义异步函数 runtime_factory，接收 session_factory
    async def runtime_factory(*, session_factory=async_session):
        # 将 runtime.build_runtime、session_factory 交还调用方，作为 runtime_factory 的处理结果
        return await runtime.build_runtime(session_factory=session_factory)
    # 保存 proxy_api.build_runtime 的阶段状态，供 serve 后续判断与输出复用
    proxy_api.build_runtime = runtime_factory
    # 为 serve 固定 consumer_errors 的成员与顺序，后续处理以此集合为边界
    consumer_errors = []
    # 经 asyncio.Event 取得 stop，供 serve 后续步骤使用
    stop = asyncio.Event()

    # 定义异步函数 consume，封装此处处理步骤
    async def consume():
        # 为 consume 固定 runners 的成员与顺序，后续处理以此集合为边界
        runners = [request_audit.run_request_audit_pass]
        # 依据 hasattr、gateway_workers 区分处理路径，保证 consume 只执行适用分支
        if hasattr(gateway_workers, "run_gateway_settlement_pass"):
            # 通过 runners.append 维护 consume 的阶段集合，使后续成员处理基于最新状态
            runners.append(gateway_workers.run_gateway_settlement_pass)
        # 逐轮处理 stop.is_set，使 consume 按声明的范围推进
        while not stop.is_set():
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 逐轮处理 runners，使 consume 按声明的范围推进
                for runner in runners:
                    # 等待 asyncio.wait_for 完成 consume 此阶段的边界操作
                    await asyncio.wait_for(runner(), 15)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except Exception as error:
                # 通过 consumer_errors.append 维护 consume 的阶段集合，使后续成员处理基于最新状态
                consumer_errors.append(type(error).__name__)
                # 在 consume 此路径结束处理，避免落入后续不适用的操作
                return
            # 把资源使用限定在 suppress(TimeoutError) 内，退出时交还上下文管理器收尾
            with suppress(TimeoutError):
                # 等待 asyncio.wait_for 完成 consume 此阶段的边界操作
                await asyncio.wait_for(stop.wait(), .05)

    # 定义异步函数 lifespan，接收 app
    @asynccontextmanager
    async def lifespan(app):
        # 把资源使用限定在 upstream_http_lifespan(), content_safety_http_lifespan(), vault_http_lifespan(), request_audit.audit…
        async with upstream_http_lifespan(), content_safety_http_lifespan(), vault_http_lifespan(), request_audit.audit_delivery():
            # 经 asyncio.create_task 取得 task，供 lifespan 后续步骤使用
            task = asyncio.create_task(consume())
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 向调用方逐项交付 空值
                yield
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 调用 stop.set 完成 lifespan 此阶段的边界操作
                stop.set()
                # 等待 asyncio.wait_for 完成 lifespan 此阶段的边界操作
                await asyncio.wait_for(task, 20)

    # 为 serve 固定 sent 的成员与顺序，后续处理以此集合为边界
    sent: dict[str, Any] = {}
    # 经 create_app 取得 app，供 serve 后续步骤使用
    app = create_app(lifespan_func=lifespan)
    # 调用 app.add_middleware 完成 serve 此阶段的边界操作
    app.add_middleware(SentCapture, rows=sent)

    # 定义异步函数 snapshot，封装此处处理步骤
    @app.get("/__error_probe__/snapshot")
    async def snapshot():
        # 为 snapshot 固定 result 的成员与顺序，后续处理以此集合为边界
        result = {"schema": args.schema, "sent": sent, "upstream": upstream.records, "consumer_errors": consumer_errors}
        # 将数据库操作限定在 async_session() 的生命周期内，由上下文完成退出处理
        async with async_session() as db:
            # 逐轮处理 Dict.items，使 snapshot 按声明的范围推进
            for name, sql in {
                "requests": "SELECT request_id,status,client_idempotency_key FROM gateway_requests WHERE client_idempotency_key LIKE 'error-probe-%'",
                "attempts": "SELECT a.request_id,a.attempt_no,a.status,a.status_code,a.first_byte_received,a.raw_usage_snapshot,a.raw_input_tokens,a.raw_output_tokens,a.usage_quality,a.may_have_consumed,a.reconciliation_required,a.unknown_usage_deadline_at,a.error_code FROM provider_attempts a JOIN gateway_requests g ON g.request_id=a.request_id WHERE g.client_idempotency_key LIKE 'error-probe-%'",
                "usage": "SELECT u.request_id,u.input_tokens,u.output_tokens,u.quota_eq_amount FROM usage_records u JOIN gateway_requests g ON g.request_id=u.request_id WHERE g.client_idempotency_key LIKE 'error-probe-%' AND u.accounting_kind='usage'",
                "outbox": "SELECT u.request_id,o.event_id,o.payload FROM outbox_events o JOIN usage_records u ON o.aggregate_type='usage_record' AND o.aggregate_id=u.id JOIN gateway_requests g ON g.request_id=u.request_id WHERE g.client_idempotency_key LIKE 'error-probe-%'",
                "ledger": "SELECT q.request_id,q.transaction_type,q.quota_eq_amount FROM quota_transactions q JOIN gateway_requests g ON g.request_id=q.request_id WHERE g.client_idempotency_key LIKE 'error-probe-%' AND q.transaction_type='usage_settlement'",
                "quota": "SELECT q.request_id,q.remaining_reserved_quota_eq,q.settled_quota_eq FROM quota_reservations q JOIN gateway_requests g ON g.request_id=q.request_id WHERE g.client_idempotency_key LIKE 'error-probe-%'",
                "supply": "SELECT q.* FROM provider_usage_cap_reservations q JOIN gateway_requests g ON g.request_id=q.request_id WHERE g.client_idempotency_key LIKE 'error-probe-%'",
                "leases": "SELECT q.request_id,q.released_at FROM account_leases q JOIN gateway_requests g ON g.request_id=q.request_id WHERE g.client_idempotency_key LIKE 'error-probe-%'",
                "audits": "SELECT a.request_id,a.status,a.gateway_status,a.http_status,a.reason,a.upstream_response,a.client_response,a.finished_at FROM request_audit_entries a JOIN gateway_requests g ON g.request_id=a.request_id WHERE g.client_idempotency_key LIKE 'error-probe-%'",
            }.items():
                # 按此处筛选与映射规则准备 result[name]，限定后续处理的数据范围
                result[name] = [dict(row._mapping) for row in await db.execute(text(sql))]
            # 经 int 取得 result['audit_pending']，供 snapshot 后续步骤使用
            result["audit_pending"] = int(await db.scalar(text("SELECT COUNT(*) FROM request_audit_events WHERE projected_at IS NULL")))
        # 将 json.loads、json.dumps、result、str 交还调用方，作为 snapshot 的处理结果
        return json.loads(json.dumps(result, default=str))

    # 经 socket.socket 取得 listener，供 serve 后续步骤使用
    listener = socket.socket()
    # 调用 listener.bind 完成 serve 此阶段的边界操作
    listener.bind(("127.0.0.1", 0))
    # 调用 listener.listen 完成 serve 此阶段的边界操作
    listener.listen()
    # 为 serve 固定 ready 的成员与顺序，后续处理以此集合为边界
    ready = {"port": listener.getsockname()[1], "schema": args.schema, "keys": keys, "pid": os.getpid()}
    # 通过 Path(…).write_text 交付 serve 的输出，使调用方或后续步骤取得结果
    Path(args.ready).write_text(json.dumps(ready))
    # 调用 Path(…).chmod 完成 serve 此阶段的边界操作
    Path(args.ready).chmod(0o600)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 uvicorn.Server(…).serve 完成 serve 此阶段的边界操作
        await uvicorn.Server(uvicorn.Config(app, log_level="warning", timeout_graceful_shutdown=20)).serve(sockets=[listener])
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 upstream.close 的资源收尾，避免 serve 结束后继续占用该资源
        upstream.close()
        # 完成 listener.close 的资源收尾，避免 serve 结束后继续占用该资源
        listener.close()


def verify(row, snapshot):
    """Scenario contracts are fixed independently of source version and observed result."""

    # 装配 Decimal 依赖，使 verify 使用标准接口完成其职责
    from decimal import Decimal

    # 为 verify 固定 problems 的成员与顺序，后续处理以此集合为边界
    problems = []
    # 定义函数 require，接收 condition, reason
    def require(condition, reason):
        # 依据 condition 区分处理路径，保证 require 只执行适用分支
        if not condition:
            # 通过 problems.append 维护 require 的阶段集合，使后续成员处理基于最新状态
            problems.append(reason)
    # 按此处筛选与映射规则准备 matches，限定后续处理的数据范围
    matches = [r for r in snapshot.get("requests", []) if r["client_idempotency_key"] == row["key"]]
    # 根据 len、matches 识别可提前完成的路径，避免继续执行后续步骤
    if len(matches) != 1:
        # 将 此分支约定的值 交还调用方，作为 verify 的处理结果
        return ["exactly one gateway request required"]
    # 保存 request 的阶段状态，供 verify 后续判断与输出复用
    request = matches[0]
    # 保存 request_id 的阶段状态，供 verify 后续判断与输出复用
    request_id = request["request_id"]
    # 定义函数 select_rows，接收 name
    def select_rows(name):
        # 将 r、snapshot、name、request_id 交还调用方，作为 select_rows 的处理结果
        return [r for r in snapshot[name] if r["request_id"] == request_id]
    # 为 verify 固定 (attempts, audits) 的成员与顺序，后续处理以此集合为边界
    attempts, audits = select_rows("attempts"), select_rows("audits")
    # 在 verify 继续前校验此处约束，失败即停止当前操作
    require(len(attempts) == 1, "exactly one upstream attempt")
    # 在 verify 继续前校验此处约束，失败即停止当前操作
    require(len(audits) == 1 and audits[0]["finished_at"] is not None, "one terminal audit")
    # 在 verify 继续前校验此处约束，失败即停止当前操作
    require(all(r["released_at"] is not None for r in select_rows("leases")), "execution leases released")
    # 在 verify 继续前校验此处约束，失败即停止当前操作
    require(len(snapshot.get("upstream", {}).get(row["key"], [])) == 1, "exactly one real upstream request")
    # 经 snapshot.get(…).get 取得 sent，供 verify 后续步骤使用
    sent = snapshot.get("sent", {}).get(row["key"], {})
    # 经 bytes.fromhex 取得 received，供 verify 后续步骤使用
    received = bytes.fromhex(row["received_hex"])
    # 经 bytes.fromhex 取得 actual，供 verify 后续步骤使用
    actual = bytes.fromhex(sent.get("sent_hex", ""))
    # 在 verify 继续前校验此处约束，失败即停止当前操作
    require(actual.startswith(received), "received bytes must be an actual successfully sent prefix")
    # 依据 row 区分处理路径，保证 verify 只执行适用分支
    if row["scenario"] != "client_cancel":
        # 在 verify 继续前校验此处约束，失败即停止当前操作
        require(actual == received, "noncancel response must be completely received")
    # 经 parse_body 取得 parsed，供 verify 后续步骤使用
    parsed = parse_body(received)
    # 经 snapshot.get(…).get 取得 upstream_rows，供 verify 后续步骤使用
    upstream_rows = snapshot.get("upstream", {}).get(row["key"], [])
    # 保存 original 的阶段状态，供 verify 后续判断与输出复用
    original = parse_body(bytes.fromhex(upstream_rows[0].get("sent_hex", ""))) if upstream_rows else {}
    # 经 Dict.get 取得 expected_code，供 verify 后续步骤使用
    expected_code = {"http503": "controlled_unavailable", "sse_error": "controlled_stream_failure",
                     "wire_disconnect": "gateway_stream_failed"}.get(row["scenario"])
    # 依据 audits 区分处理路径，保证 verify 只执行适用分支
    if audits:
        # 逐轮处理 此处限定的输入，使 verify 按声明的范围推进
        for field in ("upstream_response", "client_response"):
            # 经 audits[索引].get 取得 excerpt，供 verify 后续步骤使用
            excerpt = audits[0].get(field)
            # 依据 isinstance、excerpt、str 区分处理路径，保证 verify 只执行适用分支
            if isinstance(excerpt, str):
                # 恢复 excerpt 的结构化输入，后续逻辑只处理解析后的数据形状
                excerpt = json.loads(excerpt)
            # 依据 expected_code 区分处理路径，保证 verify 只执行适用分支
            if expected_code:
                # 在 verify 继续前校验此处约束，失败即停止当前操作
                require(bool(excerpt) and expected_code in excerpt.get("body", ""), field + " records expected error")
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 在 verify 继续前校验此处约束，失败即停止当前操作
                require(excerpt is None, field + " has no invented cancel error")
    # 依据 row 区分处理路径，保证 verify 只执行适用分支
    if row["scenario"] == "sse_error":
        # 在 verify 继续前校验此处约束，失败即停止当前操作
        require(original.get("usage") == [USAGE] and original.get("errors") == [expected_code], "original upstream error and usage evidence")
        # 依据 attempts 区分处理路径，保证 verify 只执行适用分支
        if attempts:
            # 保存 raw_usage 的阶段状态，供 verify 后续判断与输出复用
            raw_usage = attempts[0]["raw_usage_snapshot"]
            # 依据 isinstance、raw_usage、str 区分处理路径，保证 verify 只执行适用分支
            if isinstance(raw_usage, str):
                # 恢复 raw_usage 的结构化输入，后续逻辑只处理解析后的数据形状
                raw_usage = json.loads(raw_usage)
            # 在 verify 继续前校验此处约束，失败即停止当前操作
            require(bool(raw_usage) and raw_usage.get("provider_usage") == USAGE, "durable usage matches original upstream")
        # 在 verify 继续前校验此处约束，失败即停止当前操作
        require(row.get("status") == 200 and parsed["content"] == ["partial"], "content before SSE error")
        # 在 verify 继续前校验此处约束，失败即停止当前操作
        require(parsed["errors"] == ["controlled_stream_failure"], "actual SSE error classification")
        # 在 verify 继续前校验此处约束，失败即停止当前操作
        require(request["status"] == "accounted", "known error-stream usage must be accounted")
        # 经 select_rows 取得 usage，供 verify 后续步骤使用
        usage = select_rows("usage")
        # 在 verify 继续前校验此处约束，失败即停止当前操作
        require(len(usage) == 1 and (usage[0]["input_tokens"], usage[0]["output_tokens"]) == (100, 10), "exact original usage once")
        # 在 verify 继续前校验此处约束，失败即停止当前操作
        require(len(select_rows("ledger")) == 1, "one financial debit")
        # 在 verify 继续前校验此处约束，失败即停止当前操作
        require(len(select_rows("outbox")) == 1, "one usage outbox event")
        # 在 verify 继续前校验此处约束，失败即停止当前操作
        require(parsed["usage"] == [USAGE], "original usage reached client unchanged")
        # 在 verify 继续前校验此处约束，失败即停止当前操作
        require(sum(Decimal(r["quota_eq_amount"]) for r in select_rows("ledger")) == Decimal("0.0000112"),
                "exact synthetic quota amount")
        # 在 verify 继续前校验此处约束，失败即停止当前操作
        require(all(Decimal(r["remaining_reserved_quota_eq"]) == 0 for r in select_rows("quota")), "known liability settled")
        # 在 verify 继续前校验此处约束，失败即停止当前操作
        require(all(r["status"] == "settled" for r in select_rows("supply")), "known supply settled")
        # 在 verify 继续前校验此处约束，失败即停止当前操作
        require(bool(audits) and audits[0]["status"] == "failed", "SSE error audit failed despite accounting")
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 在 verify 继续前校验此处约束，失败即停止当前操作
        require(request["status"] == "unknown_usage", "unknown usage retained")
        # 在 verify 继续前校验此处约束，失败即停止当前操作
        require(not select_rows("usage") and not select_rows("ledger"), "no invented usage or financial debit")
        # 在 verify 继续前校验此处约束，失败即停止当前操作
        require(not select_rows("outbox"), "unknown usage has no invented accounting outbox")
        # 在 verify 继续前校验此处约束，失败即停止当前操作
        require(any(Decimal(r["remaining_reserved_quota_eq"]) > 0 for r in select_rows("quota")), "positive quota responsibility retained")
        # 在 verify 继续前校验此处约束，失败即停止当前操作
        require(any(r["status"] == "reserved" for r in select_rows("supply")), "supply responsibility retained")
        # 在 verify 继续前校验此处约束，失败即停止当前操作
        require(bool(attempts) and attempts[0]["may_have_consumed"] and attempts[0]["raw_usage_snapshot"] is None,
                "unknown attempt has no fabricated usage")
        # 依据 row 区分处理路径，保证 verify 只执行适用分支
        if row["scenario"] == "http503":
            # 在 verify 继续前校验此处约束，失败即停止当前操作
            require(original.get("errors") == [expected_code], "original upstream HTTP error evidence")
            # 在 verify 继续前校验此处约束，失败即停止当前操作
            require(row.get("status") == 503 and parsed["errors"] == ["controlled_unavailable"], "original HTTP503 preserved")
            # 在 verify 继续前校验此处约束，失败即停止当前操作
            require(bool(audits) and audits[0]["status"] == "failed", "HTTP503 audit failed")
        # 依据 row 区分处理路径，保证 verify 只执行适用分支
        elif row["scenario"] == "wire_disconnect":
            # 在 verify 继续前校验此处约束，失败即停止当前操作
            require(parsed["content"] == ["partial"] and parsed["errors"] == ["gateway_stream_failed"], "truncated upstream mapped to stream failure")
            # 在 verify 继续前校验此处约束，失败即停止当前操作
            require(bool(audits) and audits[0]["status"] == "failed", "truncated stream audit failed")
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 在 verify 继续前校验此处约束，失败即停止当前操作
            require(parsed["content"] == ["partial"] and not parsed["errors"], "cancel has content but no invented sent error")
            # 在 verify 继续前校验此处约束，失败即停止当前操作
            require(bool(audits) and audits[0]["status"] == "disconnected", "actual client disconnect audit")
    # 将 problems 交还调用方，作为 verify 的处理结果
    return problems


# 定义异步函数 run，接收 args
async def run(args):

    # 依赖 httpx 的正式接口处理上游 HTTP 交互
    import httpx

    # 依赖 redis 的正式接口处理共享缓存与跨进程状态
    from redis.asyncio import Redis

    # 经 Path(…).resolve 取得 output，供 run 后续步骤使用
    output = Path(args.output).resolve()
    # 调用 output.parent.mkdir 完成 run 此阶段的边界操作
    output.parent.mkdir(parents=True, exist_ok=True)
    # 用 output.exists 守住此处前置约束，不满足合法路径时立即拒绝继续
    if output.exists():
        # 终止 run 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("refuse existing evidence")
    # 保存 schema 的阶段状态，供 run 后续判断与输出复用
    schema = "tokenplatform_sql_review_" + uuid4().hex[:12]
    # 经 output.with_suffix 取得 ready，供 run 后续步骤使用
    ready = output.with_suffix(".private.json")
    # 用 ready.exists 守住此处前置约束，不满足合法路径时立即拒绝继续
    if ready.exists():
        # 终止 run 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("refuse existing readiness")
    # 经 socket.socket 取得 redis_socket，供 run 后续步骤使用
    redis_socket = socket.socket()
    # 调用 redis_socket.bind 完成 run 此阶段的边界操作
    redis_socket.bind(("127.0.0.1", 0))
    # 保存 redis_port 的阶段状态，供 run 后续判断与输出复用
    redis_port = redis_socket.getsockname()[1]
    # 完成 redis_socket.close 的资源收尾，避免 run 结束后继续占用该资源
    redis_socket.close()
    # 经 secrets.token_hex 取得 password，供 run 后续步骤使用
    password = secrets.token_hex(24)
    # 经 output.with_suffix(…).open 取得 redis_log，供 run 后续步骤使用
    redis_log = output.with_suffix(".redis.log").open("w")
    # 经 subprocess.Popen 取得 redis_process，供 run 后续步骤使用
    redis_process = subprocess.Popen([args.redis_server, "--bind", "127.0.0.1", "--port", str(redis_port),
        "--save", "", "--appendonly", "no", "--requirepass", password], stdout=redis_log, stderr=subprocess.STDOUT)
    # 经 Redis 取得 redis，供 run 后续步骤使用
    redis = Redis(host="127.0.0.1", port=redis_port, password=password)
    # 保存 child 的阶段状态，供 run 后续判断与输出复用
    child = None
    # 经 output.with_suffix(…).open 取得 gateway_log，供 run 后续步骤使用
    gateway_log = output.with_suffix(".server.log").open("w")
    # 为 run 固定 evidence 的成员与顺序，后续处理以此集合为边界
    evidence: dict[str, Any] = {"schema": schema, "source_root": str(Path(args.source_root).resolve()),
                "driver_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "fixture_sha256": hashlib.sha256(Path(__file__).with_name("benchmark_gateway_fixture.py").read_bytes()).hexdigest(),
                "source_sha256": hashlib.sha256(b"".join(p.relative_to(Path(args.source_root)).as_posix().encode() + b"\0" + p.read_bytes()
                    for p in sorted((Path(args.source_root) / "app").rglob("*.py")))).hexdigest(),
                "async_settlement": args.async_settlement, "repetitions": args.repetitions, "mysql_port": args.mysql_port,
                "synthetic_usage": USAGE, "rows": [],
                "boundary": "two sequential probes/scenario; real TCP + SQL; unknown liabilities retained, not zero backlog; schema retained"}
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 逐轮处理 range，使 run 按声明的范围推进
        for _ in range(100):
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 依据 redis.ping 区分处理路径，保证 run 只执行适用分支
                if await redis.ping():
                    # 结束当前循环，继续执行循环后的步骤
                    break
            # 捕获此处列出的异常，按该分支的规则处理失败
            except Exception:
                # 等待 asyncio.sleep 完成 run 此阶段的边界操作
                await asyncio.sleep(.05)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 终止 run 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("owned Redis did not start")
        # 经 dict 取得 env，供 run 后续步骤使用
        env = dict(os.environ, MYSQL_HOST="127.0.0.1", MYSQL_PORT=str(args.mysql_port), MYSQL_USER="root", MYSQL_PASSWORD="",
                   MYSQL_DB=schema, REDIS_HOST="127.0.0.1", REDIS_PORT=str(redis_port), REDIS_PASSWORD=password, REDIS_DB="0",
                   SECRET_KEY=secrets.token_urlsafe(48), JWT_SECRET_KEY=secrets.token_urlsafe(48),
                   JWT_REFRESH_SECRET_KEY=secrets.token_urlsafe(48),
                   DEBUG="true", GATEWAY_ASYNC_SETTLEMENT_ENABLED=str(args.async_settlement).lower(),
                   GLOBAL_RATE_LIMIT_PER_MINUTE="100000",
                   ACCESS_KEY_PEPPERS_JSON='{"test":"dGVzdC1vbmx5LWNvbGxlY3Rpb24tcGVwcGVyLWtleS0zMg=="}', ACCESS_KEY_ACTIVE_PEPPER_ID="test",
                   REQUEST_AUDIT_SPOOL_DIRECTORY=str(output.with_suffix(".spool")))
        # 经 subprocess.Popen 取得 child，供 run 后续步骤使用
        child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "serve", "--source-root", args.source_root,
                                  "--schema", schema, "--ready", str(ready)], env=env, stdout=gateway_log, stderr=subprocess.STDOUT)
        # 保存 evidence['gateway_pid'] 的阶段状态，供 run 后续判断与输出复用
        evidence["gateway_pid"] = child.pid
        # 逐轮处理 range，使 run 按声明的范围推进
        for _ in range(1800):
            # 用 child.poll 守住此处前置约束，不满足合法路径时立即拒绝继续
            if child.poll() is not None:
                # 终止 run 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError("gateway exited before readiness")
            # 依据 ready.exists 区分处理路径，保证 run 只执行适用分支
            if ready.exists():
                # 结束当前循环，继续执行循环后的步骤
                break
            # 等待 asyncio.sleep 完成 run 此阶段的边界操作
            await asyncio.sleep(.1)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 终止 run 此条失败路径，将异常交给调用方决定后续处理
            raise TimeoutError("gateway setup")
        # 恢复 meta 的结构化输入，后续逻辑只处理解析后的数据形状
        meta = json.loads(ready.read_text())
        # 把资源使用限定在 httpx.AsyncClient(base_url=f"http://127.0.0.1:{me… 内，退出时交还上下文管理器收尾
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{meta['port']}", timeout=30, trust_env=False) as client:
            # 逐轮处理 range，使 run 按声明的范围推进
            for _ in range(100):
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 异步调用完成后保留 response，供 run 后续步骤使用
                    response = await client.get("/__error_probe__/snapshot")
                    # 依据 response.status_code 区分处理路径，保证 run 只执行适用分支
                    if response.status_code == 200:
                        # 结束当前循环，继续执行循环后的步骤
                        break
                # 捕获此处列出的异常，按该分支的规则处理失败
                except httpx.TransportError:
                    # 此分支无需额外操作，保留合法的空语句体
                    pass
                # 等待 asyncio.sleep 完成 run 此阶段的边界操作
                await asyncio.sleep(.1)
            # 逐轮处理 SCENARIOS，使 run 按声明的范围推进
            for scenario in SCENARIOS:
                # 逐轮处理 range、args.repetitions，使 run 按声明的范围推进
                for repetition in range(args.repetitions):
                    # 保存 key 的阶段状态，供 run 后续判断与输出复用
                    key = "error-probe-" + scenario + "-" + uuid4().hex[:12]
                    # 为 run 固定 row 的成员与顺序，后续处理以此集合为边界
                    row: dict[str, Any] = {"scenario": scenario, "repetition": repetition, "key": key, "received_hex": ""}
                    # 为 started 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
                    started = time.perf_counter()
                    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                    try:
                        # 把资源使用限定在 client.stream('POST', '/v1/chat/completions', hea… 内，退出时交还上下文管理器收尾
                        async with client.stream("POST", "/v1/chat/completions", headers={"Authorization": "Bearer " + meta["keys"][0],
                            "Idempotency-Key": key}, json={"model": "deepseek-chat", "messages": [{"role": "user", "content": "controlled"}],
                            "max_tokens": 20, "stream": True, "stream_options": {"include_usage": True},
                            "metadata": {"error_probe": scenario, "probe_id": key}}) as response:
                            # 保存 row['status'] 的阶段状态，供 run 后续判断与输出复用
                            row["status"] = response.status_code
                            # 保存 row['headers_ms'] 的阶段状态，供 run 后续判断与输出复用
                            row["headers_ms"] = (time.perf_counter() - started) * 1000
                            # 逐轮处理 response.aiter_bytes，使 run 按声明的范围推进
                            async for chunk in response.aiter_bytes():
                                # 推进 row['received_hex'] 的累计状态，让后续判定包含本轮处理结果
                                row["received_hex"] += chunk.hex()
                                # 核对 len、row 满足 run 的预期契约
                                assert len(row["received_hex"]) < 65536
                                # 依据 scenario、bytes.fromhex、row 区分处理路径，保证 run 只执行适用分支
                                if scenario == "client_cancel" and b"\n\n" in bytes.fromhex(row["received_hex"]):
                                    # 结束当前循环，继续执行循环后的步骤
                                    break
                    # 捕获此处列出的异常，按该分支的规则处理失败
                    except Exception as error:
                        # 保存 row['transport_error'] 的阶段状态，供 run 后续判断与输出复用
                        row["transport_error"] = type(error).__name__
                    # 保存 row['elapsed_ms'] 的阶段状态，供 run 后续判断与输出复用
                    row["elapsed_ms"] = (time.perf_counter() - started) * 1000
                    # 通过 evidence[索引].append 维护 run 的阶段集合，使后续成员处理基于最新状态
                    evidence["rows"].append(row)
                    # Observe cleanup and durable terminal projection; unknown
                    # liability is deliberately excluded from audit-drain polling.
                    deadline = time.perf_counter() + 30
                    # 逐轮处理 deadline、time.perf_counter，使 run 按声明的范围推进
                    while time.perf_counter() < deadline:
                        # 经 Await.json 取得 snapshot，供 run 后续步骤使用
                        snapshot = (await client.get("/__error_probe__/snapshot")).json()
                        # 按此处筛选与映射规则准备 matching，限定后续处理的数据范围
                        matching = [r for r in snapshot["requests"] if r["client_idempotency_key"] == key]
                        # 依据 matching 区分处理路径，保证 run 只执行适用分支
                        if matching:
                            # 按此处筛选与映射规则准备 audits，限定后续处理的数据范围
                            audits = [r for r in snapshot["audits"] if r["request_id"] == matching[0]["request_id"]]
                            # 依据 audits、snapshot、matching 区分处理路径，保证 run 只执行适用分支
                            if audits and audits[0]["finished_at"] and snapshot["audit_pending"] == 0 and matching[0]["status"] in {"accounted", "unknown_usage"}:
                                # 结束当前循环，继续执行循环后的步骤
                                break
                        # 等待 asyncio.sleep 完成 run 此阶段的边界操作
                        await asyncio.sleep(.1)
                    # 经 verify 取得 row['problems']，供 run 后续步骤使用
                    row["problems"] = verify(row, snapshot)
            # 经 Await.json 取得 evidence['snapshot']，供 run 后续步骤使用
            evidence["snapshot"] = (await client.get("/__error_probe__/snapshot")).json()
            # 保存 evidence['valid'] 的阶段状态，供 run 后续判断与输出复用
            evidence["valid"] = not evidence["snapshot"]["consumer_errors"] and evidence["snapshot"]["audit_pending"] == 0 and all(not r["problems"] for r in evidence["rows"])
            # 经 sum 取得 evidence['unknown_responsibilities_retained']，供 run 后续步骤使用
            evidence["unknown_responsibilities_retained"] = sum(r["status"] == "unknown_usage" for r in evidence["snapshot"]["requests"])
    # 捕获此处列出的异常，按该分支的规则处理失败
    except BaseException as error:
        # 保存 evidence['runner_error'] 的阶段状态，供 run 后续判断与输出复用
        evidence["runner_error"] = type(error).__name__
        # 保存 evidence['valid'] 的阶段状态，供 run 后续判断与输出复用
        evidence["valid"] = False
        # 终止 run 此条失败路径，将异常交给调用方决定后续处理
        raise
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 通过 output.write_text 交付 run 的输出，使调用方或后续步骤取得结果
        output.write_text(json.dumps(evidence, indent=2, default=str))
        # 依据 child、child.poll 区分处理路径，保证 run 只执行适用分支
        if child and child.poll() is None:
            # 调用 child.send_signal 完成 run 此阶段的边界操作
            child.send_signal(signal.SIGTERM)
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 等待 asyncio.to_thread 完成 run 此阶段的边界操作
                await asyncio.to_thread(child.wait, timeout=30)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except subprocess.TimeoutExpired:
                # 完成 child.kill 的资源收尾，避免 run 结束后继续占用该资源
                child.kill()
                # 等待 asyncio.to_thread 完成 run 此阶段的边界操作
                await asyncio.to_thread(child.wait)
        # 完成 redis.aclose 的资源收尾，避免 run 结束后继续占用该资源
        await redis.aclose()
        # 完成 redis_process.terminate 的资源收尾，避免 run 结束后继续占用该资源
        redis_process.terminate()
        # 等待 asyncio.to_thread 完成 run 此阶段的边界操作
        await asyncio.to_thread(redis_process.wait, timeout=10)
        # 完成 gateway_log.close 的资源收尾，避免 run 结束后继续占用该资源
        gateway_log.close()
        # 完成 redis_log.close 的资源收尾，避免 run 结束后继续占用该资源
        redis_log.close()
    # 用 evidence 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not evidence["valid"]:
        # 终止 run 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("error probe contract failed; schema and evidence retained")


# 定义函数 main，封装此处处理步骤
def main():
    # 经 argparse.ArgumentParser 取得 parser，供 main 后续步骤使用
    parser = argparse.ArgumentParser(description=__doc__)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("mode", choices=("serve", "run"))
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--source-root", required=True)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--output")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--schema")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--ready")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--redis-server", default="redis-server")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--repetitions", type=int, default=2)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--async-settlement", action="store_true")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--mysql-port", type=int, choices=(13307, 13308), default=13307)
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args()
    # 依据 args.repetitions 区分处理路径，保证 main 只执行适用分支
    if not 2 <= args.repetitions <= 3:
        # 记录 main 此路径的可观察结果，供问题定位与运行追踪使用
        parser.error("only two or three correctness probes per scenario")
    # 调用 asyncio.run 完成 main 此阶段的边界操作
    asyncio.run(serve(args) if args.mode == "serve" else run(args))


# 依据 __name__ 区分处理路径，保证 benchmark_gateway_errors 只执行适用分支
if __name__ == "__main__":
    # 调用 main 完成 benchmark_gateway_errors 此阶段的边界操作
    main()
