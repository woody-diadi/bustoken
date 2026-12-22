"""Same-source consumer competition uses two independent real InnoDB pools."""

# 装配 asyncio 依赖，使 test_content_audit_handoff_mysql 使用标准接口完成其职责
import asyncio

# 装配 os 依赖，使 test_content_audit_handoff_mysql 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_content_audit_handoff_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 pytest 依赖，使 test_content_audit_handoff_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import URL

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import OperationalError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# 复用真实实现 app.core.log_context，避免在本模块复制其规则
from app.core.log_context import trace_id_context

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_integrity as integrity

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit as audit

# 复用真实实现 app.domains.integrations.content_integrity_models，避免在本模块复制其规则
from app.domains.integrations.content_integrity_models import ContentEventChainHead as Head

# 复用真实实现 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent as Content

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEvent as Source

# 复用真实实现 test.integration.test_request_audit_claim_mysql，避免在本模块复制其规则
from test.integration.test_request_audit_claim_mysql import audit_mysql_url as audit_mysql_url

# 复用真实实现 test.integration.test_request_audit_claim_mysql，避免在本模块复制其规则
from test.integration.test_request_audit_claim_mysql import create_schema


# 为 content_audit_handoff_mysql 准备 pytestmark 场景数据
pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_ISOLATED_MYSQL") != "1",
    reason="Requires explicitly enabled isolated MySQL",
)


# 验证 two_pools_compete_on_content_source_and_recover 场景，使用独立测试输入和断言
@pytest.mark.parametrize("crash", [False, True])
async def test_two_pools_compete_on_content_source_and_recover(
    audit_mysql_url: URL, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, crash: bool
):
    # 为 two_pools_compete_on_content_source_and_recover 准备 url 场景数据
    url = await create_schema(audit_mysql_url)
    # 按此处筛选与映射规则准备 engines，限定后续处理的数据范围
    engines = [
        create_async_engine(url, isolation_level="REPEATABLE READ", pool_size=3, max_overflow=0) for _ in range(2)
    ]
    # 按此处筛选与映射规则准备 sessions，限定后续处理的数据范围
    sessions = [async_sessionmaker(engine, expire_on_commit=False) for engine in engines]
    # 将数据库操作限定在 engines[0].begin() 的生命周期内，由上下文完成退出处理
    async with engines[0].begin() as connection:
        # 等待 connection.run_sync 完成 test_two_pools_compete_on_content_source_and_recover 此阶段的边界操作
        await connection.run_sync(Content.__table__.create)
        # 等待 connection.run_sync 完成 test_two_pools_compete_on_content_source_and_recover 此阶段的边界操作
        await connection.run_sync(Head.__table__.create)

    # 定义函数 selected_session，封装此处处理步骤
    def selected_session():
        # 为 selected_session 准备 task 场景数据
        task = asyncio.current_task()
        # 将 sessions、task、task.get_name 交还调用方，作为 selected_session 的处理结果
        return sessions[1 if task and task.get_name() == "audit-consumer-b" else 0]()

    # 为 two_pools_compete_on_content_source_and_recover 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "async_session", selected_session)
    # 为 two_pools_compete_on_content_source_and_recover 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "request_audit_session", selected_session)
    # 为 two_pools_compete_on_content_source_and_recover 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit.settings, "REQUEST_AUDIT_SPOOL_DIRECTORY", str(tmp_path / "spool"))
    # 为 two_pools_compete_on_content_source_and_recover 准备 (entered, release) 场景数据
    entered, release = asyncio.Event(), asyncio.Event()
    # 为 two_pools_compete_on_content_source_and_recover 准备 consume 场景数据
    consume = integrity.consume_event

    # 定义异步函数 hold_after_append，接收 db, snapshot
    async def hold_after_append(db, snapshot):
        # 等待 consume 完成 hold_after_append 此阶段的边界操作
        await consume(db, snapshot)
        # 依据 asyncio.current_task(…).get_name、asyncio.current_task 区分处理路径，保证 hold_after_append 只执行适用分支
        if asyncio.current_task().get_name() == "audit-consumer-a":
            # 调用 entered.set 完成 hold_after_append 此阶段的边界操作
            entered.set()
            # 等待 release.wait 完成 hold_after_append 此阶段的边界操作
            await release.wait()
            # 用 crash 守住此处前置约束，不满足合法路径时立即拒绝继续
            if crash:
                # 终止 hold_after_append 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError("consumer_stopped_before_ack")

    # 为 two_pools_compete_on_content_source_and_recover 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(integrity, "consume_event", hold_after_append)
    # 为 two_pools_compete_on_content_source_and_recover 准备 task 场景数据
    task = None
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 trace_id_context('original-customer-trace') 内，退出时交还上下文管理器收尾
        with trace_id_context("original-customer-trace"):
            # 核对 integrity.enqueue_event、Content 满足 two_pools_compete_on_content_source_and_recover 的预期契约
            assert await integrity.enqueue_event(
                Content(
                    enterprise_id=7,
                    request_id="request-one",
                    stage="input",
                    tier="policy",
                    event_type="content_validation_skipped",
                    action="log",
                )
            )
        # 为 two_pools_compete_on_content_source_and_recover 准备 task 场景数据
        task = asyncio.create_task(audit.run_request_audit_pass(), name="audit-consumer-a")
        # 等待 asyncio.wait_for 完成 test_two_pools_compete_on_content_source_and_recover 此阶段的边界操作
        await asyncio.wait_for(entered.wait(), 5)
        # A second independent pool sees the source but must skip its held row lock.
        skipped = await asyncio.wait_for(
            asyncio.create_task(audit.run_request_audit_pass(), name="audit-consumer-b"), 5
        )
        # 核对 skipped 满足 two_pools_compete_on_content_source_and_recover 的预期契约
        assert skipped["projected"] == 0
        # 将数据库操作限定在 sessions[1]() 的生命周期内，由上下文完成退出处理
        async with sessions[1]() as db:
            # 核对 Await.all、db.scalars、select、Content 满足 two_pools_compete_on_content_source_and_recover 的预期契约
            assert (await db.scalars(select(Content))).all() == []
            # 为 two_pools_compete_on_content_source_and_recover 准备 source 场景数据
            source = (await db.scalars(select(Source))).one()
            # 核对 source.projected_at 满足 two_pools_compete_on_content_source_and_recover 的预期契约
            assert source.projected_at is None
        # 调用 release.set 完成 test_two_pools_compete_on_content_source_and_recover 此阶段的边界操作
        release.set()
        # 依据 crash 区分处理路径，保证 test_two_pools_compete_on_content_source_and_recover 只执行适用分支
        if crash:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 two_pools_compete_on_content_source_and_recover 通过
            with pytest.raises(RuntimeError, match="consumer_stopped_before_ack"):
                # 求值 await task
                await task
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对 task 满足 two_pools_compete_on_content_source_and_recover 的预期契约
            assert (await task)["projected"] == 1
        # 为 two_pools_compete_on_content_source_and_recover 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(integrity, "consume_event", consume)
        # 等待 asyncio.create_task 完成 test_two_pools_compete_on_content_source_and_recover 此阶段的边界操作
        await asyncio.create_task(audit.run_request_audit_pass(), name="audit-consumer-b")
        # An uncertain producer resend through pool B cannot produce another fact.
        await asyncio.create_task(audit.persist(source.snapshot), name="audit-consumer-b")
        # 等待 asyncio.gather 完成 test_two_pools_compete_on_content_source_and_recover 此阶段的边界操作
        await asyncio.gather(audit.run_request_audit_pass(), audit.run_request_audit_pass())
        # 将数据库操作限定在 sessions[1]() 的生命周期内，由上下文完成退出处理
        async with sessions[1]() as db:
            # 为 two_pools_compete_on_content_source_and_recover 准备 content 场景数据
            content = (await db.scalars(select(Content))).one()
            # 为 two_pools_compete_on_content_source_and_recover 准备 head 场景数据
            head = await db.get(Head, 7)
            # 为 two_pools_compete_on_content_source_and_recover 准备 source 场景数据
            source = (await db.scalars(select(Source))).one()
            # 核对 source.projected_at 满足 two_pools_compete_on_content_source_and_recover 的预期契约
            assert source.projected_at is not None
            # 核对 content.chain_sequence、head.last_sequence 满足 two_pools_compete_on_content_source_and_recover 的预期契约
            assert content.chain_sequence == head.last_sequence == 1
            # 核对 integrity.record_status、content 满足 two_pools_compete_on_content_source_and_recover 的预期契约
            assert integrity.record_status(content)["status"] == "record_valid"
            # 核对 content.metadata_json 满足 two_pools_compete_on_content_source_and_recover 的预期契约
            assert content.metadata_json["audit_delivery"]["trace_id"] == "original-customer-trace"
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 release.set 完成 test_two_pools_compete_on_content_source_and_recover 此阶段的边界操作
        release.set()
        # 依据 task、task.done 区分处理路径，保证 test_two_pools_compete_on_content_source_and_recover 只执行适用分支
        if task is not None and not task.done():
            # 求值 await task
            await task
        # 逐轮处理 engines，使 test_two_pools_compete_on_content_source_and_recover 按声明的范围推进
        for engine in engines:
            # 完成 engine.dispose 的资源收尾，避免 test_two_pools_compete_on_content_source_and_recover 结束后继续占用该资源
            await engine.dispose()


@pytest.mark.parametrize("failure", ["content", "database", "unexpected"])
async def test_content_savepoint_and_source_ack_share_outer_transaction(
    audit_mysql_url: URL, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, failure: str
):
    """Only a known content failure may commit peers; database failures undo all."""
    # 为 content_savepoint_and_source_ack_share_outer_transaction 准备 engine 场景数据
    engine = create_async_engine(await create_schema(audit_mysql_url), isolation_level="REPEATABLE READ")
    # 为 content_savepoint_and_source_ack_share_outer_transaction 准备 factory 场景数据
    factory = async_sessionmaker(engine, expire_on_commit=False)
    # 为 content_savepoint_and_source_ack_share_outer_transaction 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "async_session", factory)
    # 为 content_savepoint_and_source_ack_share_outer_transaction 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "request_audit_session", factory)
    # 为 content_savepoint_and_source_ack_share_outer_transaction 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit.settings, "REQUEST_AUDIT_SPOOL_DIRECTORY", str(tmp_path / "spool"))
    # 为 content_savepoint_and_source_ack_share_outer_transaction 准备 consume 场景数据
    consume = integrity.consume_event

    # 定义异步函数 fail_after_append，接收 db, snapshot
    async def fail_after_append(db, snapshot):
        # 等待 consume 完成 fail_after_append 此阶段的边界操作
        await consume(db, snapshot)
        # 依据 snapshot 区分处理路径，保证 fail_after_append 只执行适用分支
        if snapshot["enterprise_id"] == 9:
            # 用 failure 守住此处前置约束，不满足合法路径时立即拒绝继续
            if failure == "database":
                # 终止 fail_after_append 此条失败路径，将异常交给调用方决定后续处理
                raise OperationalError("synthetic connection failure", {}, Exception())
            # 终止 fail_after_append 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("content_chain_tail_invalid" if failure == "content" else "unexpected_failure")

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        async with engine.begin() as db:
            # 等待 db.run_sync 完成 test_content_savepoint_and_source_ack_share_outer_transaction 此阶段的边界操作
            await db.run_sync(Content.__table__.create)
            # 等待 db.run_sync 完成 test_content_savepoint_and_source_ack_share_outer_transaction 此阶段的边界操作
            await db.run_sync(Head.__table__.create)
        # 逐轮处理 enumerate，使 test_content_savepoint_and_source_ack_share_outer_transaction 按声明的范围推进
        for index, enterprise_id in enumerate((8, 9)):
            # 核对 integrity.enqueue_event、Content、enterprise_id、str、index 满足 content_savepoint_and_source_ack_share_oute…
            assert await integrity.enqueue_event(
                Content(
                    event_uid=str(index) * 32,
                    enterprise_id=enterprise_id,
                    request_id=f"request-{enterprise_id}",
                    stage="input",
                    tier="policy",
                    event_type="content_validation_skipped",
                    action="log",
                )
            )
        # 为 content_savepoint_and_source_ack_share_outer_transaction 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(integrity, "consume_event", fail_after_append)
        # 依据 failure 区分处理路径，保证 test_content_savepoint_and_source_ack_share_outer_transaction 只执行适用分支
        if failure == "content":
            # 核对 audit.run_request_audit_pass 满足 content_savepoint_and_source_ack_share_outer_transaction 的预期契约
            assert await audit.run_request_audit_pass() == {"recovered": 0, "projected": 1, "failed": 1}
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 content_savepoint_and_source_ack_share_outer_transaction 通过
            with pytest.raises(OperationalError if failure == "database" else ValueError):
                # 等待 audit.run_request_audit_pass 完成 test_content_savepoint_and_source_ack_share_outer_transaction 此阶段的…
                await audit.run_request_audit_pass()
        # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
        async with factory() as db:
            # 为 content_savepoint_and_source_ack_share_outer_transaction 准备 expected 场景数据
            expected = [8] if failure == "content" else []
            # 核对 expected、list、Await.all、db.scalars、select 满足 content_savepoint_and_source_ack_share_outer_transaction …
            assert list((await db.scalars(select(Content.enterprise_id))).all()) == expected
            # 核对 expected、list、Await.all、db.scalars、select 满足 content_savepoint_and_source_ack_share_outer_transaction …
            assert list((await db.scalars(select(Head.enterprise_id))).all()) == expected
            # 为 content_savepoint_and_source_ack_share_outer_transaction 准备 sources 场景数据
            sources = list((await db.scalars(select(Source).order_by(Source.entry_id))).all())
            # 核对 expected、row.enterprise_id、sources、row.projected_at 满足 content_savepoint_and_source_ack_share_outer_tr…
            assert [row.enterprise_id for row in sources if row.projected_at is not None] == expected
            # 核对 len、sources 满足 content_savepoint_and_source_ack_share_outer_transaction 的预期契约
            assert len(sources) == 2
        # 为 content_savepoint_and_source_ack_share_outer_transaction 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(integrity, "consume_event", consume)
        # 等待 audit.run_request_audit_pass 完成 test_content_savepoint_and_source_ack_share_outer_transaction 此阶段的边界操作
        await audit.run_request_audit_pass()
        # 等待 audit.run_request_audit_pass 完成 test_content_savepoint_and_source_ack_share_outer_transaction 此阶段的边界操作
        await audit.run_request_audit_pass()
        # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
        async with factory() as db:
            # 为 content_savepoint_and_source_ack_share_outer_transaction 准备 sealed 场景数据
            sealed = list((await db.scalars(select(Content))).all())
            # 核对 len、sealed 满足 content_savepoint_and_source_ack_share_outer_transaction 的预期契约
            assert len(sealed) == 2
            # 核对 all、row、sealed、integrity.record_status 满足 content_savepoint_and_source_ack_share_outer_transaction 的预期…
            assert all(integrity.record_status(row)["status"] == "record_valid" for row in sealed)
            # 核对 all、row.projected_at、Await.all、db.scalars、select 满足 content_savepoint_and_source_ack_share_outer_trans…
            assert all(row.projected_at is not None for row in (await db.scalars(select(Source))).all())
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_content_savepoint_and_source_ack_share_outer_transaction 结束后继续占用该资源
        await engine.dispose()
