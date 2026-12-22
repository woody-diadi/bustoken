"""Concurrent content-chain fast paths on a separately owned real MySQL schema."""

# Exercise actual RR snapshots, row locks and immutable hashes without load against the deployment database.
import asyncio

# 装配 uuid4 依赖，使 test_content_head_hotpath_mysql 使用标准接口完成其职责
from uuid import uuid4

# 装配 pytest 依赖，使 test_content_head_hotpath_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event as sql_event

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_integrity as integrity

# 复用真实实现 app.domains.integrations.content_integrity_models，避免在本模块复制其规则
from app.domains.integrations.content_integrity_models import ContentEventChainHead as Head

# 复用真实实现 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent as Event

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _engine

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import settlement_schema as settlement_schema

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import private_event


# 为 content_head_hotpath_mysql 准备 pytestmark 场景数据
pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


def new_event(enterprise):
    """Use valid complete evidence, letting MySQL allocate the v1 hash's physical ID."""
    # Unique request IDs distinguish participants without injecting any production secret.
    row = private_event(1, enterprise, "input", "block")
    # 为 new_event 准备 row.id 场景数据
    row.id = None
    # 为 new_event 准备 row.request_id 场景数据
    row.request_id = "chain-hot-" + uuid4().hex
    # 将 row 交还调用方，作为 new_event 的处理结果
    return row


# An existing empty head must remain safe when all writers pre-insert before the first chain append.
@pytest.mark.parametrize("initial_events", [None, 0, 1], ids=["missing", "empty", "populated"])
@pytest.mark.parametrize("concurrency", [8, 32])
async def test_same_enterprise_concurrent_append_and_replay(
    settlement_schema: str, initial_events: int | None, concurrency: int
) -> None:
    """Initial-head races and existing-head appends produce one contiguous verified chain."""
    # All workers start with an RR snapshot before any concurrent append commits.
    # Each barrier participant must have its own connection, rather than deadlocking on the test pool itself.
    engine = create_async_engine(_engine(settlement_schema).url, pool_size=concurrency, max_overflow=0)
    # 为 same_enterprise_concurrent_append_and_replay 准备 inserts_complete 场景数据
    inserts_complete = asyncio.Barrier(concurrency)

    class InsertBarrierSession(AsyncSession):
        """Hold every nullable-index INSERT before any worker tries to acquire the existing head."""

        # 定义异步函数 flush，接收 self, objects
        async def flush(self, objects=None):
            # Only the early unsealed event INSERT participates, never initialization or the final chain UPDATE.
            early_insert = initial_events is not None and any(
                isinstance(row, Event) and row.chain_version is None for row in self.new
            )
            # 调用 super(…).flush 处理 objects
            await super().flush(objects)
            # 依据 early_insert 区分处理路径，保证 flush 只执行适用分支
            if early_insert:
                # 等待 asyncio.wait_for 完成 flush 此阶段的边界操作
                await asyncio.wait_for(inserts_complete.wait(), 10)

    # 为 same_enterprise_concurrent_append_and_replay 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, class_=InsertBarrierSession, expire_on_commit=False)
    # Keep each initialization state separate inside the module's owned schema.
    enterprise = 900000 + concurrency * 10 + [None, 0, 1].index(initial_events)
    # 为 same_enterprise_concurrent_append_and_replay 准备 barrier 场景数据
    barrier = asyncio.Barrier(concurrency)
    # 为 same_enterprise_concurrent_append_and_replay 准备 statements 场景数据
    statements = []

    # 定义函数 observe，接收 _connection, _cursor, statement, _parameters, _context…
    def observe(_connection, _cursor, statement, _parameters, _context, _many):
        # Capture only SQL shape; never retain evidence parameters.
        statements.append(statement.lower())

    # 定义异步函数 append，封装此处处理步骤
    async def append():
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 核对 db.scalar、text 满足 append 的预期契约
            assert await db.scalar(text("SELECT @@transaction_isolation")) == "REPEATABLE-READ"
            # Keep a potentially stale ORM head alive to verify populate_existing after its current lock.
            cached_head = await db.get(Head, enterprise)
            # 等待 asyncio.wait_for 完成 append 此阶段的边界操作
            await asyncio.wait_for(barrier.wait(), 10)
            # 为 append 准备 row 场景数据
            row = new_event(enterprise)
            # 等待 integrity.append_event 完成 append 此阶段的边界操作
            await integrity.append_event(db, row)
            # 核对 cached_head、cached_head.last_sequence、row.chain_sequence 满足 append 的预期契约
            assert cached_head is None or cached_head.last_sequence == row.chain_sequence
            # 将 row.id 交还调用方，作为 append 的处理结果
            return row.id

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Seed either a populated chain or a valid empty head without allocating any event sequence.
        if initial_events is not None:
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 依据 initial_events 区分处理路径，保证 test_same_enterprise_concurrent_append_and_replay 只执行适用分支
                if initial_events:
                    # 等待 integrity.append_event 完成 test_same_enterprise_concurrent_append_and_replay 此阶段的边界操作
                    await integrity.append_event(db, new_event(enterprise))
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 为 same_enterprise_concurrent_append_and_replay 准备 chain_id 场景数据
                    chain_id = uuid4().hex
                    # 为 same_enterprise_concurrent_append_and_replay 准备 initial_hash 场景数据
                    initial_hash = integrity.genesis(enterprise, chain_id, 0)
                    # 通过 db.add 维护 test_same_enterprise_concurrent_append_and_replay 的阶段集合，使后续成员处理基于最新状态
                    db.add(
                        Head(
                            enterprise_id=enterprise,
                            chain_id=chain_id,
                            baseline_event_id=0,
                            genesis_hash=initial_hash,
                            last_hash=initial_hash,
                            last_sequence=0,
                        )
                    )
        # 调用 sql_event.listen 完成 test_same_enterprise_concurrent_append_and_replay 此阶段的边界操作
        sql_event.listen(engine.sync_engine, "before_cursor_execute", observe)
        # 为 same_enterprise_concurrent_append_and_replay 准备 identities 场景数据
        identities = await asyncio.wait_for(asyncio.gather(*(append() for _ in range(concurrency))), 30)
        # 通过 sql_event.remove 维护 test_same_enterprise_concurrent_append_and_replay 的阶段集合，使后续成员处理基于最新状态
        sql_event.remove(engine.sync_engine, "before_cursor_execute", observe)
        # 核对 concurrency、len、set、identities 满足 same_enterprise_concurrent_append_and_replay 的预期契约
        assert len(set(identities)) == concurrency
        # Existing heads must avoid baseline scans and initialization upserts on every append.
        if initial_events is not None:
            # 核对 any、sql、statements 满足 same_enterprise_concurrent_append_and_replay 的预期契约
            assert not any("max(content_validation_events.id)" in sql for sql in statements)
            # 核对 any、sql、statements 满足 same_enterprise_concurrent_append_and_replay 的预期契约
            assert not any("insert into content_event_chain_heads" in sql for sql in statements)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 same_enterprise_concurrent_append_and_replay 准备 head 场景数据
            head = await db.get(Head, enterprise)
            # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
            rows = (
                await db.scalars(select(Event).where(Event.enterprise_id == enterprise).order_by(Event.chain_sequence))
            ).all()
            # Initializing an empty head must not consume a chain sequence or create a placeholder event.
            assert [row.chain_sequence for row in rows] == list(range(1, concurrency + (initial_events or 0) + 1))
            # 为 same_enterprise_concurrent_append_and_replay 准备 previous 场景数据
            previous = head.genesis_hash
            # 逐轮处理 rows，使 test_same_enterprise_concurrent_append_and_replay 按声明的范围推进
            for row in rows:
                # 核对 row.chain_id、head.chain_id、row.previous_event_hash、previous 满足 same_enterprise_concurrent_append_a…
                assert row.chain_id == head.chain_id and row.previous_event_hash == previous
                # 核对 integrity.record_status、row 满足 same_enterprise_concurrent_append_and_replay 的预期契约
                assert integrity.record_status(row)["status"] == "record_valid"
                # 为 same_enterprise_concurrent_append_and_replay 准备 previous 场景数据
                previous = row.event_hash
            # 核对 head.last_hash、previous、head.last_sequence、len、rows 满足 same_enterprise_concurrent_append_and_replay 的预…
            assert head.last_hash == previous and head.last_sequence == len(rows)
            # Replaying immutable evidence does not increment the enterprise head or insert another row.
            await integrity.append_event(db, rows[-1])
            # 核对 head.last_sequence、len、rows 满足 same_enterprise_concurrent_append_and_replay 的预期契约
            assert head.last_sequence == len(rows)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # The fixture alone creates/drops this database; no business schema is selected.
        await engine.dispose()
