"""T08: real SIGKILL at audit commit/ack barriers; recovery uses fresh processes."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 test_request_audit_process_kill_mysql 使用标准接口完成其职责
import asyncio

# 装配 Iterator 依赖，使 test_request_audit_process_kill_mysql 使用标准接口完成其职责
from collections.abc import Iterator

# 装配 ExitStack 依赖，使 test_request_audit_process_kill_mysql 使用标准接口完成其职责
from contextlib import ExitStack

# 装配 multiprocessing 依赖，使 test_request_audit_process_kill_mysql 使用标准接口完成其职责
import multiprocessing

# 装配 Connection 依赖，使 test_request_audit_process_kill_mysql 使用标准接口完成其职责
from multiprocessing.connection import Connection

# 装配 os 依赖，使 test_request_audit_process_kill_mysql 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_request_audit_process_kill_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 signal 依赖，使 test_request_audit_process_kill_mysql 使用标准接口完成其职责
import signal

# 装配 traceback 依赖，使 test_request_audit_process_kill_mysql 使用标准接口完成其职责
import traceback

# 装配 uuid4 依赖，使 test_request_audit_process_kill_mysql 使用标准接口完成其职责
from uuid import uuid4

# 装配 pytest 依赖，使 test_request_audit_process_kill_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import create_engine, func, select, text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import URL

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# 复用真实实现 app.core.log_context，避免在本模块复制其规则
from app.core.log_context import get_trace_id, trace_id_context

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_integrity as integrity

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit as audit

# 复用真实实现 app.domains.integrations.content_integrity_models，避免在本模块复制其规则
from app.domains.integrations.content_integrity_models import ContentEventChainHead as Head

# 复用真实实现 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent as Content

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEntry as Entry

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEvent as Source

# 复用真实实现 test.integration.test_request_audit_claim_mysql，避免在本模块复制其规则
from test.integration.test_request_audit_claim_mysql import snapshot

# 复用真实实现 test.support.recovery_mysql，避免在本模块复制其规则
from test.support.recovery_mysql import owned_mysql


# 为 request_audit_process_kill_mysql 准备 pytestmark 场景数据
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.name != "posix" or os.environ.get("RUN_ISOLATED_MYSQL") != "1", reason="requires isolated MySQL and SIGKILL"
    ),
]


@pytest.fixture(scope="module")
def process_database() -> Iterator[str]:
    """One random schema, never an application DB; explicit shared endpoints require UUID proof."""
    # 把资源使用限定在 ExitStack() 内，退出时交还上下文管理器收尾
    with ExitStack() as stack:
        # 依据 port、os.environ.get 区分处理路径，保证 process_database 只执行适用分支
        if port := os.environ.get("BUSTOKEN_AUDIT_PROCESS_MYSQL_PORT"):
            # 为 process_database 准备 expected_uuid 场景数据
            expected_uuid = os.environ["BUSTOKEN_AUDIT_PROCESS_MYSQL_UUID"]
            # 为 process_database 准备 url 场景数据
            url = URL.create("mysql+pymysql", username="root", host="127.0.0.1", port=int(port))
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 为 process_database 准备 endpoint 场景数据
            endpoint = stack.enter_context(owned_mysql("BUSTOKEN_AUDIT_PROCESS_PASSWORD"))
            # 为 process_database 准备 url 场景数据
            url = URL.create("mysql+pymysql", username=endpoint.user, host=endpoint.host, port=endpoint.port)
            # 为 process_database 准备 expected_uuid 场景数据
            expected_uuid = None
        # 为 process_database 准备 name 场景数据
        name = "audit_sigkill_" + uuid4().hex
        # 为 process_database 准备 engine 场景数据
        engine = create_engine(url)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
            with engine.begin() as db:
                # 依据 expected_uuid 区分处理路径，保证 process_database 只执行适用分支
                if expected_uuid:
                    # 核对 expected_uuid、db.scalar、text 满足 process_database 的预期契约
                    assert db.scalar(text("SELECT @@server_uuid")) == expected_uuid
                # 核对 db.scalar、text 满足 process_database 的预期契约
                assert db.scalar(text("SELECT @@innodb_flush_log_at_trx_commit")) == 1
                # 调用 db.execute 完成 process_database 此阶段的边界操作
                db.execute(text(f"CREATE DATABASE {name}"))
                # 调用 db.execute 完成 process_database 此阶段的边界操作
                db.execute(text(f"USE {name}"))
                # 逐轮处理 Source、Entry、Content、Head，使 process_database 按声明的范围推进
                for model in (Source, Entry, Content, Head):
                    # 调用 model.__table__.create 完成 process_database 此阶段的边界操作
                    model.__table__.create(db)
            # 通过 print 交付 process_database 的输出，使调用方或后续步骤取得结果
            print(f"audit SIGKILL evidence schema={name} port={url.port}")
            # 向调用方逐项交付 url.set(drivername='mysql+aiomysql', database=name).render_as_string(hide_passwor…
            yield url.set(drivername="mysql+aiomysql", database=name).render_as_string(hide_password=False)
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 process_database 结束后继续占用该资源
            engine.dispose()
            # Shared-server evidence is retained. No parent deletes rows or pending files to pass recovery.


# 定义异步函数 _barrier，接收 pipe, action
async def _barrier(pipe: Connection, action: str, **evidence) -> None:
    # 调用 pipe.send 完成 _barrier 此阶段的边界操作
    pipe.send({"barrier": action, "pid": os.getpid(), **evidence})
    await asyncio.Future()  # Only SIGKILL completes this barrier; no rollback/finally simulation.


# 定义异步函数 _child_work，接收 url, spool, action, content_id, request_id, pipe
async def _child_work(url: str, spool: str, action: str, content_id: str, request_id: str, pipe: Connection) -> None:

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy.engine import make_url

    # 核对 make_url(…).database.startswith、make_url、url 满足 _child_work 的预期契约
    assert make_url(url).database.startswith("audit_sigkill_")
    # 为 _child_work 准备 engine 场景数据
    engine = create_async_engine(url, isolation_level="REPEATABLE READ", pool_size=2, max_overflow=0)

    # 定义 BarrierSession，集中描述该类型的数据与行为
    class BarrierSession(AsyncSession):
        # 为 _child_work 准备 ack_written 场景数据
        ack_written = False

        # 定义异步函数 execute，接收 self, statement
        async def execute(self, statement, *args, **kwargs):
            # 保留 result 的实际执行结果，供 execute 核对行为
            result = await super().execute(statement, *args, **kwargs)
            # 依据 getattr、statement、statement.table.name、Source.__tablename__ 区分处理路径，保证 execute 只执行适用分支
            if getattr(statement, "is_update", False) and statement.table.name == Source.__tablename__:
                # 为 execute 准备 self.ack_written 场景数据
                self.ack_written = True
            # 将 result 交还调用方，作为 execute 的处理结果
            return result

        # 定义异步函数 commit，接收 self
        async def commit(self):
            # 依据 self.ack_written、action 区分处理路径，保证 commit 只执行适用分支
            if action == "chain_and_ack_before_commit" and self.ack_written:
                # 调用 self.flush 执行其约定操作
                await self.flush()
                # 为 commit 准备 content 场景数据
                content = await self.scalar(select(Content).where(Content.event_uid == content_id))
                # 为 commit 准备 entry 场景数据
                entry = await self.get(Entry, request_id)
                # 为 commit 准备 acknowledged 场景数据
                acknowledged = await self.scalar(
                    select(func.count())
                    .select_from(Source)
                    .where(Source.entry_id.in_([content_id, request_id]), Source.projected_at.is_not(None))
                )
                # 核对 content.chain_sequence、entry.sequence、acknowledged 满足 commit 的预期契约
                assert content.chain_sequence == 1 and entry.sequence == 3 and acknowledged == 2
                # 等待 _barrier 完成 commit 此阶段的边界操作
                await _barrier(
                    pipe,
                    action,
                    chain_sequence=content.chain_sequence,
                    entry_sequence=entry.sequence,
                    acknowledged=acknowledged,
                )
            # 调用 super(…).commit 执行其约定操作
            await super().commit()

    # 为 _child_work 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, class_=BarrierSession, expire_on_commit=False)
    # 为 _child_work 准备 audit.async_session 场景数据
    audit.async_session = sessions
    # 为 _child_work 准备 audit.request_audit_session 场景数据
    audit.request_audit_session = sessions
    # 为 _child_work 准备 audit.settings.REQUEST_AUDIT_SPOOL_DIRECTORY 场景数据
    audit.settings.REQUEST_AUDIT_SPOOL_DIRECTORY = spool
    # 为 _child_work 准备 audit.settings.AUDIT_OUTBOX_BATCH_SIZE 场景数据
    audit.settings.AUDIT_OUTBOX_BATCH_SIZE = 100
    # 依据 action 区分处理路径，保证 _child_work 只执行适用分支
    if action == "source_commit_before_unlink":
        # 为 _child_work 准备 persist 场景数据
        persist = audit.persist

        # 定义异步函数 committed，接收 snapshot
        async def committed(snapshot):
            await persist(snapshot)  # Real independent DB commit completes before the file-delete boundary.
            # 依据 request_id、snapshot 区分处理路径，保证 committed 只执行适用分支
            if snapshot["id"] == request_id and snapshot["sequence"] == 1:
                # 等待 _barrier 完成 committed 此阶段的边界操作
                await _barrier(pipe, action, event_id=snapshot["_delivery"]["event_id"], trace_id=get_trace_id())

        # 为 _child_work 准备 audit.persist 场景数据
        audit.persist = committed
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 _child_work 准备 totals 场景数据
        totals = {"projected": 0, "recovered": 0}
        # 逐轮处理 range，使 _child_work 按声明的范围推进
        for _ in range(50):
            # 保留 result 的实际执行结果，供 _child_work 核对行为
            result = await audit.run_request_audit_pass()
            # 逐轮处理 totals，使 _child_work 按声明的范围推进
            for key in totals:
                # 推进 totals[key] 的累计状态，让后续判定包含本轮处理结果
                totals[key] += result[key]
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 _child_work 准备 remaining 场景数据
                remaining = await db.scalar(
                    select(func.count())
                    .select_from(Source)
                    .where(Source.entry_id.in_([content_id, request_id]), Source.projected_at.is_(None))
                )
            # 依据 remaining、list、Path(…).glob、Path、spool 区分处理路径，保证 _child_work 只执行适用分支
            if remaining == 0 and not list(Path(spool).glob("*.json")):
                # 结束当前循环，继续执行循环后的步骤
                break
            await asyncio.sleep(0.05)  # Allow MySQL to discard the dead process's open transaction.
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 终止 _child_work 此条失败路径，将异常交给调用方决定后续处理
            raise AssertionError("fresh consumer did not converge")
        # 核对 action 满足 _child_work 的预期契约
        assert action == "restart_consumer", "kill barrier must be reached"
        # 调用 pipe.send 完成 _child_work 此阶段的边界操作
        pipe.send({"done": totals, "pid": os.getpid()})
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 _child_work 结束后继续占用该资源
        await engine.dispose()


# 定义函数 _child_entry，接收 url, spool, action, content_id, request_id, pipe
def _child_entry(url: str, spool: str, action: str, content_id: str, request_id: str, pipe: Connection) -> None:
    # 为 _child_entry 准备 coverage 场景数据
    coverage = None
    # 依据 path、os.environ.get 区分处理路径，保证 _child_entry 只执行适用分支
    if path := os.environ.get("P3_PROCESS_COVERAGE_FILE"):

        # 装配 Coverage 依赖，使 _child_entry 使用标准接口完成其职责
        from coverage import Coverage

        # 为 _child_entry 准备 coverage 场景数据
        coverage = Coverage(data_file=path, data_suffix=True)
        # 调用 coverage.start 完成 _child_entry 此阶段的边界操作
        coverage.start()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 调用 asyncio.run 完成 _child_entry 此阶段的边界操作
        asyncio.run(_child_work(url, spool, action, content_id, request_id, pipe))
    # 捕获此处列出的异常，按该分支的规则处理失败
    except BaseException as error:
        # 调用 pipe.send 完成 _child_entry 此阶段的边界操作
        pipe.send(
            {
                "error": type(error).__name__,
                "frames": [
                    (frame.filename, frame.lineno, frame.name) for frame in traceback.extract_tb(error.__traceback__)
                ],
            }
        )
        # 终止 _child_entry 此条失败路径，将异常交给调用方决定后续处理
        raise
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 依据 coverage 区分处理路径，保证 _child_entry 只执行适用分支
        if coverage:
            # 完成 coverage.stop 的资源收尾，避免 _child_entry 结束后继续占用该资源
            coverage.stop()
            coverage.save()  # SIGKILL deliberately bypasses this; successful restart coverage is retained.
        # 完成 pipe.close 的资源收尾，避免 _child_entry 结束后继续占用该资源
        pipe.close()


# 定义异步函数 _process，接收 url, spool, action, content_id, request_id, kill
async def _process(url: str, spool: Path, action: str, content_id: str, request_id: str, *, kill: bool) -> dict:
    # 为 _process 准备 context 场景数据
    context = multiprocessing.get_context("spawn")
    # 为 _process 准备 (parent, child) 场景数据
    parent, child = context.Pipe(duplex=False)
    # 为 _process 准备 process 场景数据
    process = context.Process(target=_child_entry, args=(url, str(spool), action, content_id, request_id, child))
    # 调用 process.start 完成 _process 此阶段的边界操作
    process.start()
    # 完成 child.close 的资源收尾，避免 _process 结束后继续占用该资源
    child.close()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 核对 asyncio.to_thread、parent.poll 满足 _process 的预期契约
        assert await asyncio.to_thread(parent.poll, 45), f"child barrier timeout: {action}"
        # 为 _process 准备 message 场景数据
        message = parent.recv()
        # 核对 message 满足 _process 的预期契约
        assert "error" not in message, message
        # 核对 process.pid、message、os.getpid 满足 _process 的预期契约
        assert message["pid"] == process.pid and process.pid != os.getpid()
        # 依据 kill 区分处理路径，保证 _process 只执行适用分支
        if kill:
            # 核对 action、message 满足 _process 的预期契约
            assert message["barrier"] == action
            process.kill()  # Only the exact child spawned above, never mysqld or unrelated workers.
            # 等待 asyncio.to_thread 完成 _process 此阶段的边界操作
            await asyncio.to_thread(process.join, 10)
            # 核对 process.exitcode、signal.SIGKILL 满足 _process 的预期契约
            assert process.exitcode == -signal.SIGKILL
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对 message 满足 _process 的预期契约
            assert "done" in message
            # 等待 asyncio.to_thread 完成 _process 此阶段的边界操作
            await asyncio.to_thread(process.join, 15)
            # 核对 process.exitcode 满足 _process 的预期契约
            assert process.exitcode == 0
        # 将 message 交还调用方，作为 _process 的处理结果
        return message
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 依据 process.is_alive 区分处理路径，保证 _process 只执行适用分支
        if process.is_alive():
            # 完成 process.kill 的资源收尾，避免 _process 结束后继续占用该资源
            process.kill()
            # 等待 asyncio.to_thread 完成 _process 此阶段的边界操作
            await asyncio.to_thread(process.join, 10)
        # 完成 parent.close 的资源收尾，避免 _process 结束后继续占用该资源
        parent.close()
        # 完成 process.close 的资源收尾，避免 _process 结束后继续占用该资源
        process.close()


# 定义异步函数 _read，接收 sessions, content_id, request_id, enterprise
async def _read(sessions, content_id, request_id, enterprise):
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as db:
        # 将 Await.all、db.get、Head、enterprise、Entry 交还调用方，作为 _read 的处理结果
        return {
            "sources": (await db.scalars(select(Source).where(Source.entry_id.in_([content_id, request_id])))).all(),
            "content": (await db.scalars(select(Content).where(Content.event_uid == content_id))).all(),
            "head": await db.get(Head, enterprise),
            "entry": await db.get(Entry, request_id),
        }


# 验证 sigkill_real_audit_consumer_then_new_process_replays_once 场景，使用独立测试输入和断言
@pytest.mark.parametrize("action", ["chain_and_ack_before_commit", "source_commit_before_unlink"])
async def test_sigkill_real_audit_consumer_then_new_process_replays_once(
    process_database, tmp_path, monkeypatch, action
):
    # 为 sigkill_real_audit_consumer_then_new_process_replays_once 准备 engine 场景数据
    engine = create_async_engine(process_database, isolation_level="REPEATABLE READ")
    # 为 sigkill_real_audit_consumer_then_new_process_replays_once 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 sigkill_real_audit_consumer_then_new_process_replays_once 准备 spool 场景数据
    spool = tmp_path / "owned-spool"
    # 为 sigkill_real_audit_consumer_then_new_process_replays_once 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "async_session", sessions)
    # 为 sigkill_real_audit_consumer_then_new_process_replays_once 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "request_audit_session", sessions)
    # 为 sigkill_real_audit_consumer_then_new_process_replays_once 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit.settings, "REQUEST_AUDIT_SPOOL_DIRECTORY", str(spool))
    # 为 sigkill_real_audit_consumer_then_new_process_replays_once 准备 enterprise 场景数据
    enterprise = 70001 if action == "chain_and_ack_before_commit" else 70002
    # 为 sigkill_real_audit_consumer_then_new_process_replays_once 准备 case_number 场景数据
    case_number = "1" if action == "chain_and_ack_before_commit" else "2"
    # 为 sigkill_real_audit_consumer_then_new_process_replays_once 准备 request_id 场景数据
    request_id = "a" * 31 + case_number
    # 为 sigkill_real_audit_consumer_then_new_process_replays_once 准备 trace 场景数据
    trace = "original-trace-" + request_id
    # 为 sigkill_real_audit_consumer_then_new_process_replays_once 准备 event 场景数据
    event = Content(
        event_uid="c" * 31 + case_number,
        enterprise_id=enterprise,
        request_id=request_id,
        stage="input",
        tier="policy",
        event_type="validation_skipped",
        action="log",
    )
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 trace_id_context(trace) 内，退出时交还上下文管理器收尾
        with trace_id_context(trace):
            # 核对 integrity.enqueue_event、event 满足 sigkill_real_audit_consumer_then_new_process_replays_once 的预期契约
            assert await integrity.enqueue_event(event)
        # 为 sigkill_real_audit_consumer_then_new_process_replays_once 准备 content_id 场景数据
        content_id = event.event_uid
        # 为 sigkill_real_audit_consumer_then_new_process_replays_once 准备 newest 场景数据
        newest = audit.envelope(
            {**snapshot(request_id, 3), "enterprise_id": enterprise, "trace_id": trace, "request_id": request_id}
        )
        # 为 sigkill_real_audit_consumer_then_new_process_replays_once 准备 oldest 场景数据
        oldest = audit.envelope(
            {**snapshot(request_id, 1), "enterprise_id": enterprise, "trace_id": trace, "request_id": request_id}
        )
        # 等待 audit.persist 完成 test_sigkill_real_audit_consumer_then_new_process_replays_once 此阶段的边界操作
        await audit.persist(newest)
        # 保存 original 的本次读取快照，后续校验以同一份输入为准
        original = await _read(sessions, content_id, request_id, enterprise)
        # 为 sigkill_real_audit_consumer_then_new_process_replays_once 准备 content_snapshot 场景数据
        content_snapshot = next(row.snapshot for row in original["sources"] if row.entry_id == content_id)
        # 依据 action 区分处理路径，保证 test_sigkill_real_audit_consumer_then_new_process_replays_once 只执行适用分支
        if action == "source_commit_before_unlink":
            # 核对 _process、process_database、spool、content_id、request_id 满足 sigkill_real_audit_consumer_then_new_process_…
            assert (await _process(process_database, spool, "restart_consumer", content_id, request_id, kill=False))[
                "done"
            ]["projected"] == 2
            # 调用 audit.spool 完成 test_sigkill_real_audit_consumer_then_new_process_replays_once 此阶段的边界操作
            audit.spool(content_snapshot)
            # 调用 audit.spool 完成 test_sigkill_real_audit_consumer_then_new_process_replays_once 此阶段的边界操作
            audit.spool(oldest)
        # 为 sigkill_real_audit_consumer_then_new_process_replays_once 准备 stopped 场景数据
        stopped = await _process(process_database, spool, action, content_id, request_id, kill=True)
        # 保存 interrupted 的本次读取快照，后续校验以同一份输入为准
        interrupted = await _read(sessions, content_id, request_id, enterprise)
        # 核对 content_snapshot、next、row.snapshot、interrupted、row.entry_id 满足 sigkill_real_audit_consumer_then_new_proces…
        assert next(row.snapshot for row in interrupted["sources"] if row.entry_id == content_id) == content_snapshot
        # 依据 action 区分处理路径，保证 test_sigkill_real_audit_consumer_then_new_process_replays_once 只执行适用分支
        if action == "chain_and_ack_before_commit":
            # 核对 stopped 满足 sigkill_real_audit_consumer_then_new_process_replays_once 的预期契约
            assert stopped["acknowledged"] == 2 and stopped["chain_sequence"] == 1
            # 核对 interrupted 满足 sigkill_real_audit_consumer_then_new_process_replays_once 的预期契约
            assert interrupted["content"] == [] and interrupted["head"] is None and interrupted["entry"] is None
            # 核对 all、len、interrupted、row.projected_at 满足 sigkill_real_audit_consumer_then_new_process_replays_once 的预期契约
            assert len(interrupted["sources"]) == 2 and all(row.projected_at is None for row in interrupted["sources"])
            audit.spool(oldest)  # Genuine late producer event; parent never acknowledges or deletes source data.
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对 trace、stopped 满足 sigkill_real_audit_consumer_then_new_process_replays_once 的预期契约
            assert stopped["trace_id"] == trace
            # 核对 interrupted[索引].last_sequence、len、interrupted 满足 sigkill_real_audit_consumer_then_new_process_replays_…
            assert len(interrupted["content"]) == 1 and interrupted["head"].last_sequence == 1
            # 核对 interrupted[索引].sequence、interrupted 满足 sigkill_real_audit_consumer_then_new_process_replays_once 的预期契约
            assert interrupted["entry"].sequence == 3
            # 为 sigkill_real_audit_consumer_then_new_process_replays_once 准备 retained 场景数据
            retained = spool / f"{request_id}-00000001.json"
            assert retained.exists()  # A new raw source COMMITted; SIGKILL prevented its unlink.
            assert (spool / f"{content_id}-00000001.json").exists()  # Duplicate sealed content awaits replay too.
            # 为 sigkill_real_audit_consumer_then_new_process_replays_once 准备 late_source 场景数据
            late_source = next(
                row for row in interrupted["sources"] if row.entry_id == request_id and row.sequence == 1
            )
            # 核对 late_source.snapshot、oldest、late_source.projected_at 满足 sigkill_real_audit_consumer_then_new_process_r…
            assert late_source.snapshot == oldest and late_source.projected_at is None
        # 等待 _process 完成 test_sigkill_real_audit_consumer_then_new_process_replays_once 此阶段的边界操作
        await _process(process_database, spool, "restart_consumer", content_id, request_id, kill=False)
        # 保存 completed 的本次读取快照，后续校验以同一份输入为准
        completed = await _read(sessions, content_id, request_id, enterprise)
        # 核对 all、len、completed、row.projected_at 满足 sigkill_real_audit_consumer_then_new_process_replays_once 的预期契约
        assert len(completed["sources"]) == 3 and all(row.projected_at is not None for row in completed["sources"])
        # 核对 row.sequence、completed、row.entry_id、request_id 满足 sigkill_real_audit_consumer_then_new_process_replays_onc…
        assert {row.sequence for row in completed["sources"] if row.entry_id == request_id} == {1, 3}
        # 核对 all、trace、row、row.snapshot、completed 满足 sigkill_real_audit_consumer_then_new_process_replays_once 的预期契约
        assert all(row.snapshot["trace_id"] == trace for row in completed["sources"])
        # 核对 completed[索引].last_sequence、len、completed 满足 sigkill_real_audit_consumer_then_new_process_replays_once 的预期…
        assert len(completed["content"]) == 1 and completed["head"].last_sequence == 1
        # 为 sigkill_real_audit_consumer_then_new_process_replays_once 准备 content 场景数据
        content = completed["content"][0]
        # 核对 integrity.record_status、content 满足 sigkill_real_audit_consumer_then_new_process_replays_once 的预期契约
        assert integrity.record_status(content)["status"] == "record_valid"
        # 核对 trace、content.metadata_json 满足 sigkill_real_audit_consumer_then_new_process_replays_once 的预期契约
        assert content.metadata_json["audit_delivery"]["trace_id"] == trace
        # 核对 completed[索引].sequence、completed[索引].status、completed 满足 sigkill_real_audit_consumer_then_new_process_repl…
        assert completed["entry"].sequence == 3 and completed["entry"].status == "completed"
        # 核对 list、spool.glob 满足 sigkill_real_audit_consumer_then_new_process_replays_once 的预期契约
        assert not list(spool.glob("*.json"))
        # 核对 _process、process_database、spool、content_id、request_id 满足 sigkill_real_audit_consumer_then_new_process_repl…
        assert (await _process(process_database, spool, "restart_consumer", content_id, request_id, kill=False))[
            "done"
        ] == {"projected": 0, "recovered": 0}
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_sigkill_real_audit_consumer_then_new_process_replays_once 结束后继续占用该资源
        await engine.dispose()
