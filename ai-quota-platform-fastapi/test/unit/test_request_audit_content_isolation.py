"""Bad content chains retain evidence without starving unrelated audit work."""

# 装配 deepcopy 依赖，使 test_request_audit_content_isolation 使用标准接口完成其职责
from copy import deepcopy

# 装配 pytest 依赖，使 test_request_audit_content_isolation 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import OperationalError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# 复用真实实现 app.background.results，避免在本模块复制其规则
from app.background.results import collect_pass_counts

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_integrity as integrity

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit as audit

# 复用真实实现 app.domains.integrations.content_integrity_models，避免在本模块复制其规则
from app.domains.integrations.content_integrity_models import ContentEventChainHead as Head

# 复用真实实现 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent as Content

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEntry, RequestAuditEvent

# 复用真实实现 test.unit.test_request_audit，避免在本模块复制其规则
from test.unit.test_request_audit import rows


# 定义异步函数 audit_db，接收 monkeypatch, tmp_path
@pytest.fixture
async def audit_db(monkeypatch, tmp_path):
    # Python sqlite's legacy mode does not BEGIN on SELECT/SAVEPOINT: enable
    # transactional mode so a released savepoint cannot commit the outer unit.
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'audit.sqlite'}", connect_args={"autocommit": False})
    # 调用 event.listen 完成 audit_db 此阶段的边界操作
    event.listen(engine.sync_engine, "connect", lambda conn, _: conn.create_function("CHAR_LENGTH", 1, len))
    # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
    async with engine.begin() as db:
        # 逐轮处理 RequestAuditEntry、RequestAuditEvent、Content，使 audit_db 按声明的范围推进
        for model in (RequestAuditEntry, RequestAuditEvent, Content):
            # 等待 db.run_sync 完成 audit_db 此阶段的边界操作
            await db.run_sync(model.__table__.create)
    # 为 audit_db 准备 factory 场景数据
    factory = async_sessionmaker(engine, expire_on_commit=False)
    # 为 audit_db 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "async_session", factory)
    # 为 audit_db 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "request_audit_session", factory)
    # 为 audit_db 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit.settings, "REQUEST_AUDIT_SPOOL_DIRECTORY", str(tmp_path / "spool"))
    # 向调用方逐项交付 factory
    yield factory
    # 完成 engine.dispose 的资源收尾，避免 audit_db 结束后继续占用该资源
    await engine.dispose()


# 定义函数 content，接收 enterprise_id
def content(enterprise_id):
    # 将 Content、enterprise_id 交还调用方，作为 content 的处理结果
    return Content(
        enterprise_id=enterprise_id,
        request_id=f"request-{enterprise_id}",
        stage="input",
        tier="policy",
        event_type="content_validation_skipped",
        action="log",
    )


# 定义异步函数 prepare_chain，接收 factory
async def prepare_chain(factory):
    # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
    async with factory() as db:
        # 等待 db.run_sync 完成 prepare_chain 此阶段的边界操作
        await db.run_sync(lambda session: Head.__table__.create(session.connection()))
        # 提交事务，使本次数据库变更生效
        await db.commit()
    # 核对 integrity.enqueue_event、content 满足 prepare_chain 的预期契约
    assert await integrity.enqueue_event(content(7))
    # 等待 audit.run_request_audit_pass 完成 prepare_chain 此阶段的边界操作
    await audit.run_request_audit_pass()


# 验证 bad_chain_full_batches_rotate_without_ack_and_recover 场景，使用独立测试输入和断言
async def test_bad_chain_full_batches_rotate_without_ack_and_recover(audit_db, monkeypatch, caplog):
    # 等待 prepare_chain 完成 test_bad_chain_full_batches_rotate_without_ack_and_recover 此阶段的边界操作
    await prepare_chain(audit_db)
    # 为 bad_chain_full_batches_rotate_without_ack_and_recover 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit.settings, "AUDIT_OUTBOX_BATCH_SIZE", 2)
    # 把资源使用限定在 audit_db() 内，退出时交还上下文管理器收尾
    async with audit_db() as db:
        # 为 bad_chain_full_batches_rotate_without_ack_and_recover 准备 head 场景数据
        head = await db.get(Head, 7)
        # 为 bad_chain_full_batches_rotate_without_ack_and_recover 准备 original_hash 场景数据
        original_hash = head.last_hash
        # 为 bad_chain_full_batches_rotate_without_ack_and_recover 准备 head.last_hash 场景数据
        head.last_hash = "corrupted"
        # 提交事务，使本次数据库变更生效
        await db.commit()

    # 逐轮处理 range，使 test_bad_chain_full_batches_rotate_without_ack_and_recover 按声明的范围推进
    for _ in range(3):
        # 核对 integrity.enqueue_event、content 满足 bad_chain_full_batches_rotate_without_ack_and_recover 的预期契约
        assert await integrity.enqueue_event(content(7))
    # 核对 integrity.enqueue_event、content 满足 bad_chain_full_batches_rotate_without_ack_and_recover 的预期契约
    assert await integrity.enqueue_event(content(8))
    # 等待 audit.persist 完成 test_bad_chain_full_batches_rotate_without_ack_and_recover 此阶段的边界操作
    await audit.persist(
        audit.envelope(
            {
                "id": "a" * 32,
                "sequence": 1,
                "enterprise_id": 8,
                "protocol": "openai_chat",
                "stage": "response",
                "status": "completed",
                "created_at": "2026-10-24T00:00:00",
                "updated_at": "2026-10-24T00:00:00",
            }
        )
    )
    # 按此处筛选与映射规则准备 original，限定后续处理的数据范围
    original = {row.entry_id: deepcopy(row.snapshot) for row in await rows(audit_db, RequestAuditEvent)}
    # 为 bad_chain_full_batches_rotate_without_ack_and_recover 准备 failed 场景数据
    failed = 0
    # 为 bad_chain_full_batches_rotate_without_ack_and_recover 准备 outcomes 场景数据
    outcomes = set()
    # 逐轮处理 range，使 test_bad_chain_full_batches_rotate_without_ack_and_recover 按声明的范围推进
    for _ in range(3):
        # 把资源使用限定在 collect_pass_counts() 内，退出时交还上下文管理器收尾
        with collect_pass_counts() as counts:
            # 保留 result 的实际执行结果，供 bad_chain_full_batches_rotate_without_ack_and_recover 核对行为
            result = await audit.run_request_audit_pass()
        # 核对 counts.failed、result.get 满足 bad_chain_full_batches_rotate_without_ack_and_recover 的预期契约
        assert counts.failed == result.get("failed", 0)
        # 推进 failed 的累计状态，让后续判定包含本轮处理结果
        failed += counts.failed
        # 通过 outcomes.add 维护 test_bad_chain_full_batches_rotate_without_ack_and_recover 的阶段集合，使后续成员处理基于最新状态
        outcomes.add(counts.outcome)
    # 核对 failed 满足 bad_chain_full_batches_rotate_without_ack_and_recover 的预期契约
    assert failed >= 3
    # 核对 outcomes 满足 bad_chain_full_batches_rotate_without_ack_and_recover 的预期契约
    assert "partial" in outcomes and "failed" in outcomes
    # 核对 any、record、caplog.records、getattr 满足 bad_chain_full_batches_rotate_without_ack_and_recover 的预期契约
    assert any(getattr(record, "event", None) == "audit.content.projection_failed" for record in caplog.records)
    # 核对 row.enterprise_id、rows、audit_db、RequestAuditEntry 满足 bad_chain_full_batches_rotate_without_ack_and_recover 的预期…
    assert [row.enterprise_id for row in await rows(audit_db, RequestAuditEntry)] == [8]
    # 核对 sum、row.enterprise_id、rows、audit_db、Content 满足 bad_chain_full_batches_rotate_without_ack_and_recover 的预期契约
    assert sum(row.enterprise_id == 8 for row in await rows(audit_db, Content)) == 1
    # 按此处筛选与映射规则准备 pending，限定后续处理的数据范围
    pending = [row for row in await rows(audit_db, RequestAuditEvent) if row.projected_at is None]
    # 核对 len、pending 满足 bad_chain_full_batches_rotate_without_ack_and_recover 的预期契约
    assert len(pending) == 3
    # 核对 all、row、pending、row.enterprise_id、row.snapshot 满足 bad_chain_full_batches_rotate_without_ack_and_recover 的预期契约
    assert all(row.enterprise_id == 7 and row.snapshot == original[row.entry_id] for row in pending)

    # Repairing the underlying chain needs no source deletion/reset or new event.
    async with audit_db() as db:
        # 等待 db.execute 完成 test_bad_chain_full_batches_rotate_without_ack_and_recover 此阶段的边界操作
        await db.execute(update(Head).where(Head.enterprise_id == 7).values(last_hash=original_hash))
        # 提交事务，使本次数据库变更生效
        await db.commit()
    # 逐轮处理 range，使 test_bad_chain_full_batches_rotate_without_ack_and_recover 按声明的范围推进
    for _ in range(2):
        # 等待 audit.run_request_audit_pass 完成 test_bad_chain_full_batches_rotate_without_ack_and_recover 此阶段的边界操作
        await audit.run_request_audit_pass()
    # 为 bad_chain_full_batches_rotate_without_ack_and_recover 准备 sealed 场景数据
    sealed = await rows(audit_db, Content)
    # 核对 len、sealed 满足 bad_chain_full_batches_rotate_without_ack_and_recover 的预期契约
    assert len(sealed) == 5
    # 核对 all、row、sealed、integrity.record_status 满足 bad_chain_full_batches_rotate_without_ack_and_recover 的预期契约
    assert all(integrity.record_status(row)["status"] == "record_valid" for row in sealed)
    # 核对 all、row.projected_at、rows、audit_db、RequestAuditEvent 满足 bad_chain_full_batches_rotate_without_ack_and_recover …
    assert all(row.projected_at is not None for row in await rows(audit_db, RequestAuditEvent))
    # 等待 audit.run_request_audit_pass 完成 test_bad_chain_full_batches_rotate_without_ack_and_recover 此阶段的边界操作
    await audit.run_request_audit_pass()
    # 核对 len、rows、audit_db、Content 满足 bad_chain_full_batches_rotate_without_ack_and_recover 的预期契约
    assert len(await rows(audit_db, Content)) == 5


# 验证 database_and_unexpected_failures_abort_entire_batch 场景，使用独立测试输入和断言
@pytest.mark.parametrize("failure", [ValueError("unexpected_failure"), OperationalError("redacted", {}, Exception())])
async def test_database_and_unexpected_failures_abort_entire_batch(audit_db, monkeypatch, failure):
    # 等待 prepare_chain 完成 test_database_and_unexpected_failures_abort_entire_batch 此阶段的边界操作
    await prepare_chain(audit_db)
    # 为 database_and_unexpected_failures_abort_entire_batch 准备 event 场景数据
    event = content(8)
    # 为 database_and_unexpected_failures_abort_entire_batch 准备 event.event_uid 场景数据
    event.event_uid = "0" * 32
    # 核对 integrity.enqueue_event、event 满足 database_and_unexpected_failures_abort_entire_batch 的预期契约
    assert await integrity.enqueue_event(event)
    # 为 database_and_unexpected_failures_abort_entire_batch 准备 other 场景数据
    other = content(9)
    # 为 database_and_unexpected_failures_abort_entire_batch 准备 other.event_uid 场景数据
    other.event_uid = "1" * 32
    # 核对 integrity.enqueue_event、other 满足 database_and_unexpected_failures_abort_entire_batch 的预期契约
    assert await integrity.enqueue_event(other)
    # 为 database_and_unexpected_failures_abort_entire_batch 准备 consume 场景数据
    consume = integrity.consume_event

    # 定义异步函数 fail_second，接收 db, snapshot
    async def fail_second(db, snapshot):
        # 等待 consume 完成 fail_second 此阶段的边界操作
        await consume(db, snapshot)
        # 用 snapshot 守住此处前置约束，不满足合法路径时立即拒绝继续
        if snapshot["enterprise_id"] == 9:
            # 终止 fail_second 此条失败路径，将异常交给调用方决定后续处理
            raise failure

    # 为 database_and_unexpected_failures_abort_entire_batch 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(integrity, "consume_event", fail_second)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 database_and_unexpected_failures_abort_entire_batch 通过
    with pytest.raises(type(failure)):
        # 等待 audit.run_request_audit_pass 完成 test_database_and_unexpected_failures_abort_entire_batch 此阶段的边界操作
        await audit.run_request_audit_pass()
    # 把资源使用限定在 audit_db() 内，退出时交还上下文管理器收尾
    async with audit_db() as db:
        # 核对 list、Await.all、db.scalars、select、Content.enterprise_id 满足 database_and_unexpected_failures_abort_entire_ba…
        assert list((await db.scalars(select(Content.enterprise_id))).all()) == [7]
        # 核对 list、Await.all、db.scalars、select、Head.enterprise_id 满足 database_and_unexpected_failures_abort_entire_batch…
        assert list((await db.scalars(select(Head.enterprise_id))).all()) == [7]
    # 按此处筛选与映射规则准备 pending，限定后续处理的数据范围
    pending = [row for row in await rows(audit_db, RequestAuditEvent) if row.projected_at is None]
    # 核对 row.enterprise_id、pending 满足 database_and_unexpected_failures_abort_entire_batch 的预期契约
    assert {row.enterprise_id for row in pending} == {8, 9}


# 验证 known_content_failure_rolls_back_partial_append 场景，使用独立测试输入和断言
async def test_known_content_failure_rolls_back_partial_append(audit_db, monkeypatch):
    # 等待 prepare_chain 完成 test_known_content_failure_rolls_back_partial_append 此阶段的边界操作
    await prepare_chain(audit_db)
    # 核对 integrity.enqueue_event、content 满足 known_content_failure_rolls_back_partial_append 的预期契约
    assert await integrity.enqueue_event(content(8))
    # 核对 integrity.enqueue_event、content 满足 known_content_failure_rolls_back_partial_append 的预期契约
    assert await integrity.enqueue_event(content(9))
    # 为 known_content_failure_rolls_back_partial_append 准备 consume 场景数据
    consume = integrity.consume_event

    # 定义异步函数 fail_after_append，接收 db, snapshot
    async def fail_after_append(db, snapshot):
        # 等待 consume 完成 fail_after_append 此阶段的边界操作
        await consume(db, snapshot)
        # 用 snapshot 守住此处前置约束，不满足合法路径时立即拒绝继续
        if snapshot["enterprise_id"] == 8:
            # 终止 fail_after_append 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("content_chain_tail_invalid")

    # 为 known_content_failure_rolls_back_partial_append 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(integrity, "consume_event", fail_after_append)
    # 核对 audit.run_request_audit_pass 满足 known_content_failure_rolls_back_partial_append 的预期契约
    assert await audit.run_request_audit_pass() == {"recovered": 0, "projected": 1, "failed": 1}
    # 核对 row.enterprise_id、rows、audit_db、Content 满足 known_content_failure_rolls_back_partial_append 的预期契约
    assert {row.enterprise_id for row in await rows(audit_db, Content)} == {7, 9}
    # 核对 row.enterprise_id、rows、audit_db、Head 满足 known_content_failure_rolls_back_partial_append 的预期契约
    assert {row.enterprise_id for row in await rows(audit_db, Head)} == {7, 9}
    # 按此处筛选与映射规则准备 pending，限定后续处理的数据范围
    pending = [row for row in await rows(audit_db, RequestAuditEvent) if row.projected_at is None]
    # 核对 row.enterprise_id、pending 满足 known_content_failure_rolls_back_partial_append 的预期契约
    assert [row.enterprise_id for row in pending] == [8]
