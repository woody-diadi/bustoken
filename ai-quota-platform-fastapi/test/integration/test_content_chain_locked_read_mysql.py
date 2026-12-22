"""Prove merged content-chain reads preserve current values, narrow locks and rollback."""

# Real InnoDB locks and RR snapshots cannot be validated with SQLite or mocked query results.
import asyncio

# 装配 AsyncIterator, Sequence 依赖，使 test_content_chain_locked_read_mysql 使用标准接口完成其职责
from collections.abc import AsyncIterator, Sequence

# 装配 Any 依赖，使 test_content_chain_locked_read_mysql 使用标准接口完成其职责
from typing import Any

# 装配 uuid4 依赖，使 test_content_chain_locked_read_mysql 使用标准接口完成其职责
from uuid import uuid4

# 装配 pytest 依赖，使 test_content_chain_locked_read_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import delete, select, text, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event as sql_event

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import Result

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.sql import Executable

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


# These cases run only through the independently owned release-schema integration fixture.
pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


def new_event(enterprise: int) -> Event:
    """Build synthetic complete evidence with a database-allocated physical ID."""
    # Unique request identities prevent unrelated cases from sharing idempotency state.
    row = private_event(1, enterprise, "input", "block")
    # 为 new_event 准备 row.id 场景数据
    row.id = None
    # 为 new_event 准备 row.request_id 场景数据
    row.request_id = "locked-read-" + uuid4().hex
    # 将 row 交还调用方，作为 new_event 的处理结果
    return row


@pytest.fixture
async def chain_engine(settlement_schema: str) -> AsyncIterator[AsyncEngine]:
    """Release every connection before the fixture removes its owned schema."""
    # This endpoint is selected by the guarded schema fixture, never by a hard-coded business database.
    engine = _engine(settlement_schema)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 engine
        yield engine
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 chain_engine 结束后继续占用该资源
        await engine.dispose()


async def record_locks(engine: AsyncEngine, connection_id: int) -> set[tuple[str, str, str, str]]:
    """Inspect only the active writer's synthetic record locks from an independent connection."""
    # An observer avoids issuing additional statements through the writer's ORM identity map.
    async with engine.connect() as observer:
        # 为 record_locks 准备 rows 场景数据
        rows = await observer.execute(
            text(
                "SELECT OBJECT_NAME, INDEX_NAME, LOCK_MODE, LOCK_DATA FROM performance_schema.data_locks "
                "WHERE LOCK_TYPE = 'RECORD' AND THREAD_ID = "
                "(SELECT THREAD_ID FROM performance_schema.threads WHERE PROCESSLIST_ID = :connection_id)"
            ),
            {"connection_id": connection_id},
        )
        # 将 tuple、row、rows、str、value 交还调用方，作为 record_locks 的处理结果
        return {tuple(str(value) for value in row) for row in rows}


@pytest.mark.parametrize("empty", [False, True])
async def test_locked_lookup_uses_unique_keys_without_extra_event_locks(chain_engine: AsyncEngine, empty: bool) -> None:
    """Empty chains skip event gaps; nonempty chains lock only the exact unique tail."""
    # Preserve several older events so accidentally scanning the enterprise history acquires detectable locks.
    enterprise = 920000 + int(empty)
    # 为 locked_lookup_uses_unique_keys_without_extra_event_locks 准备 sessions 场景数据
    sessions = async_sessionmaker(chain_engine, expire_on_commit=False)
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as db:
        # 依据 empty 区分处理路径，保证 test_locked_lookup_uses_unique_keys_without_extra_event_locks 只执行适用分支
        if empty:
            # 为 locked_lookup_uses_unique_keys_without_extra_event_locks 准备 chain_id 场景数据
            chain_id = uuid4().hex
            # 为 locked_lookup_uses_unique_keys_without_extra_event_locks 准备 initial_hash 场景数据
            initial_hash = integrity.genesis(enterprise, chain_id, 0)
            # 通过 db.add 维护 test_locked_lookup_uses_unique_keys_without_extra_event_locks 的阶段集合，使后续成员处理基于最新状态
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
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 逐轮处理 range，使 test_locked_lookup_uses_unique_keys_without_extra_event_locks 按声明的范围推进
            for _ in range(3):
                # 等待 integrity.append_event 完成 test_locked_lookup_uses_unique_keys_without_extra_event_locks 此阶段的边界操作
                await integrity.append_event(db, new_event(enterprise))
    # Retain plans and lock differences only; test instrumentation never stores evidence parameters.
    observations: list[tuple[set[tuple[str, str, str, str]], Sequence[Any]]] = []

    class InspectSession(AsyncSession):
        """Inspect the locking statement before any subsequent hash or update can add locks."""

        # 定义异步函数 execute，接收 self, statement
        async def execute(self, statement: Executable, *args: Any, **kwargs: Any) -> Result[Any]:
            # Ordinary identity probes and INSERTs keep their production behavior.
            if getattr(statement, "_for_update_arg", None) is None:
                # 将 super(…).execute、statement、args、kwargs、super 交还调用方，作为 execute 的处理结果
                return await super().execute(statement, *args, **kwargs)
            # Compare before/after so locks from the required pre-insert are not attributed to the JOIN.
            connection_id = int((await super().execute(text("SELECT CONNECTION_ID()"))).scalar_one())
            # 为 execute 准备 before 场景数据
            before = await record_locks(chain_engine, connection_id)
            # 保留 result 的实际执行结果，供 execute 核对行为
            result = await super().execute(statement, *args, **kwargs)
            # 为 execute 准备 added 场景数据
            added = await record_locks(chain_engine, connection_id) - before
            # Bind the actual synthetic enterprise before EXPLAIN; the production query structure is reusable.
            parameters = args[0] if args else kwargs.get("params", {})
            # 为 execute 准备 compiled 场景数据
            compiled = str(
                statement.params(**parameters).compile(
                    dialect=chain_engine.dialect, compile_kwargs={"literal_binds": True}
                )
            )
            # 把资源使用限定在 chain_engine.connect() 内，退出时交还上下文管理器收尾
            async with chain_engine.connect() as observer:
                # 按查询约定提取 plan，让后续逻辑区分空结果和实际记录
                plan = (await observer.execute(text("EXPLAIN " + compiled))).mappings().all()
            # 通过 observations.append 维护 execute 的阶段集合，使后续成员处理基于最新状态
            observations.append((added, plan))
            # 将 result 交还调用方，作为 execute 的处理结果
            return result

    # Roll back the candidate append after inspecting locks; no partial event or head change may survive.
    inspected = async_sessionmaker(chain_engine, class_=InspectSession, expire_on_commit=False)
    # 把资源使用限定在 inspected() 内，退出时交还上下文管理器收尾
    async with inspected() as db:
        # 为 locked_lookup_uses_unique_keys_without_extra_event_locks 准备 row 场景数据
        row = new_event(enterprise)
        # 等待 integrity.append_event 完成 test_locked_lookup_uses_unique_keys_without_extra_event_locks 此阶段的边界操作
        await integrity.append_event(db, row)
        # 核对 integrity.record_status、row 满足 locked_lookup_uses_unique_keys_without_extra_event_locks 的预期契约
        assert integrity.record_status(row)["status"] == "record_valid"
        # 回滚事务，撤销尚未提交的数据库变更
        await db.rollback()
    # One actual locking statement is the intended round-trip reduction, not merely an ORM call-count change.
    assert len(observations) == 1
    # 为 locked_lookup_uses_unique_keys_without_extra_event_locks 准备 (added, plan) 场景数据
    added, plan = observations[0]
    # 为 locked_lookup_uses_unique_keys_without_extra_event_locks 准备 head_plan 场景数据
    head_plan = next(item for item in plan if item["table"] == Head.__tablename__)
    # 核对 head_plan 满足 locked_lookup_uses_unique_keys_without_extra_event_locks 的预期契约
    assert head_plan["key"] == "PRIMARY" and head_plan["type"] in {"const", "eq_ref"}
    # 按此处筛选与映射规则准备 event_locks，限定后续处理的数据范围
    event_locks = [lock for lock in added if lock[0] == Event.__tablename__]
    # 依据 empty 区分处理路径，保证 test_locked_lookup_uses_unique_keys_without_extra_event_locks 只执行适用分支
    if empty:
        # Skipping sequence zero must not lock either historical events or the nullable insert interval.
        assert not event_locks, added
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # A full unique-key lookup must not acquire next-key/gap locks or scan unrelated chain records.
        event_plan = next(item for item in plan if item["table"] == Event.__tablename__)
        # 核对 event_plan 满足 locked_lookup_uses_unique_keys_without_extra_event_locks 的预期契约
        assert event_plan["key"] == "uq_content_event_chain_sequence"
        # 核对 event_plan 满足 locked_lookup_uses_unique_keys_without_extra_event_locks 的预期契约
        assert event_plan["type"] in {"const", "eq_ref"}
        # 核对 len、event_locks 满足 locked_lookup_uses_unique_keys_without_extra_event_locks 的预期契约
        assert len(event_locks) == 2, added
        # 核对 all、lock、event_locks 满足 locked_lookup_uses_unique_keys_without_extra_event_locks 的预期契约
        assert all(lock[2] == "X,REC_NOT_GAP" for lock in event_locks), added
    # Caller rollback must preserve the exact original chain length even after a successful append/flush.
    async with sessions() as db:
        # 核对 Await.last_sequence、empty、db.get、Head、enterprise 满足 locked_lookup_uses_unique_keys_without_extra_event_loc…
        assert (await db.get(Head, enterprise)).last_sequence == (0 if empty else 3)
        # 核对 len、empty、Await.all、db.scalars、select(…).where 满足 locked_lookup_uses_unique_keys_without_extra_event_locks…
        assert len((await db.scalars(select(Event).where(Event.enterprise_id == enterprise))).all()) == (
            0 if empty else 3
        )


async def test_mysql_seal_preserves_identity_map_and_later_checkpoint_flush(chain_engine: AsyncEngine) -> None:
    """Two appends in one transaction retain hashes, timestamps and subsequent unrelated dirty fields."""
    # Check both first-chain and existing-chain sealing, while retaining ORM objects across the two appends.
    enterprise = 920005
    # 为 mysql_seal_preserves_identity_map_and_later_checkpoint_flush 准备 sessions 场景数据
    sessions = async_sessionmaker(chain_engine, expire_on_commit=False)
    # 为 mysql_seal_preserves_identity_map_and_later_checkpoint_flush 准备 statements 场景数据
    statements: list[str] = []

    def capture(_connection: Any, _cursor: Any, statement: str, _parameters: Any, _context: Any, _many: bool) -> None:
        """Keep only UPDATE shapes to verify redundant ORM writes do not extend the head lock."""
        # Payloads are synthetic, but the test intentionally avoids retaining parameters anyway.
        if statement.upper().startswith("UPDATE"):
            # 通过 statements.append 维护 capture 的阶段集合，使后续成员处理基于最新状态
            statements.append(statement.lower())

    # 调用 sql_event.listen 完成 test_mysql_seal_preserves_identity_map_and_later_checkpoint_flush 此阶段的边界操作
    sql_event.listen(chain_engine.sync_engine, "before_cursor_execute", capture)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 mysql_seal_preserves_identity_map_and_later_checkpoint_flush 准备 (first, second) 场景数据
            first, second = new_event(enterprise), new_event(enterprise)
            # 等待 integrity.append_event 完成 test_mysql_seal_preserves_identity_map_and_later_checkpoint_flush 此阶段的边界操作
            await integrity.append_event(db, first)
            # 为 mysql_seal_preserves_identity_map_and_later_checkpoint_flush 准备 head 场景数据
            head = await db.get(Head, enterprise)
            # 为 mysql_seal_preserves_identity_map_and_later_checkpoint_flush 准备 first_updated_at 场景数据
            first_updated_at = head.updated_at
            # 等待 integrity.append_event 完成 test_mysql_seal_preserves_identity_map_and_later_checkpoint_flush 此阶段的边界操作
            await integrity.append_event(db, second)
            # Successful Core writes must leave the retained objects usable without lazy loads or duplicate updates.
            assert first.chain_sequence == 1 and second.chain_sequence == head.last_sequence == 2
            # 核对 head.last_hash、second.event_hash、second.previous_event_hash、firs… 满足 mysql_seal_preserves_identity_map…
            assert head.last_hash == second.event_hash and second.previous_event_hash == first.event_hash
            # 核对 head.updated_at、first_updated_at 满足 mysql_seal_preserves_identity_map_and_later_checkpoint_flush 的预期契约
            assert head.updated_at >= first_updated_at
            # 核对 integrity.record_status、first、second 满足 mysql_seal_preserves_identity_map_and_later_checkpoint_flush 的…
            assert (
                integrity.record_status(first)["status"] == integrity.record_status(second)["status"] == "record_valid"
            )
            # A later legitimate checkpoint mutation remains dirty and must still be flushed by the caller's commit.
            head.checkpoint_sequence = 2
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as observer:
            # 为 mysql_seal_preserves_identity_map_and_later_checkpoint_flush 准备 persisted 场景数据
            persisted = await observer.get(Head, enterprise)
            # 核对 persisted.last_sequence、persisted.checkpoint_sequence 满足 mysql_seal_preserves_identity_map_and_later_c…
            assert persisted.last_sequence == persisted.checkpoint_sequence == 2
            # 核对 persisted.last_hash、second.event_hash、persisted.updated_at、first… 满足 mysql_seal_preserves_identity_map…
            assert persisted.last_hash == second.event_hash and persisted.updated_at >= first_updated_at
            # 核对 Await.event_hash、second.event_hash、observer.get、Event、second.id 满足 mysql_seal_preserves_identity_map_a…
            assert (await observer.get(Event, second.id)).event_hash == second.event_hash
        # Exactly two paired writes plus the independent checkpoint update, without duplicate event UPDATEs.
        paired = [sql for sql in statements if "update content_event_chain_heads, content_validation_events" in sql]
        # 核对 len、paired、statements 满足 mysql_seal_preserves_identity_map_and_later_checkpoint_flush 的预期契约
        assert len(paired) == 2 and len(statements) == 3
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # The fixture engine is shared by the case, so always detach the observer even after an assertion fails.
        sql_event.remove(chain_engine.sync_engine, "before_cursor_execute", capture)


async def test_mysql_seal_rejects_missing_target_and_rolls_back(
    chain_engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed paired update cannot commit an unsealed event or advance the head."""
    # Start with valid evidence, then force a no-match write after the real head and tail checks have passed.
    enterprise = 920006
    # 为 mysql_seal_rejects_missing_target_and_rolls_back 准备 sessions 场景数据
    sessions = async_sessionmaker(chain_engine, expire_on_commit=False)
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as db:
        # 等待 integrity.append_event 完成 test_mysql_seal_rejects_missing_target_and_rolls_back 此阶段的边界操作
        await integrity.append_event(db, new_event(enterprise))
    # 为 mysql_seal_rejects_missing_target_and_rolls_back 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(integrity, "_SEAL_CHAIN_MYSQL", integrity._SEAL_CHAIN_MYSQL.where(Event.id == -1))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 mysql_seal_rejects_missing_target_and_rolls_back 通过
    with pytest.raises(RuntimeError, match="content_chain_write_incomplete"):
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 等待 integrity.append_event 完成 test_mysql_seal_rejects_missing_target_and_rolls_back 此阶段的边界操作
            await integrity.append_event(db, new_event(enterprise))
    # The caller's original transaction context rolls back both the pre-insert and every head mutation.
    async with sessions() as observer:
        # 为 mysql_seal_rejects_missing_target_and_rolls_back 准备 head 场景数据
        head = await observer.get(Head, enterprise)
        # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
        rows = (await observer.scalars(select(Event).where(Event.enterprise_id == enterprise))).all()
        # 核对 head.last_sequence、head.last_hash、rows[索引].event_hash、len、rows 满足 mysql_seal_rejects_missing_target_and_ro…
        assert head.last_sequence == len(rows) == 1 and head.last_hash == rows[0].event_hash
        # 核对 integrity.record_status、rows 满足 mysql_seal_rejects_missing_target_and_rolls_back 的预期契约
        assert integrity.record_status(rows[0])["status"] == "record_valid"


async def test_waiting_reader_uses_matching_head_and_tail_after_commit(chain_engine: AsyncEngine) -> None:
    """A waiter with an old RR snapshot sees both parts of the newly committed chain."""
    # Seed a nonempty chain before creating the contender's deliberately stale snapshot.
    enterprise = 920010
    # 为 waiting_reader_uses_matching_head_and_tail_after_commit 准备 sessions 场景数据
    sessions = async_sessionmaker(chain_engine, expire_on_commit=False)
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as db:
        # 等待 integrity.append_event 完成 test_waiting_reader_uses_matching_head_and_tail_after_commit 此阶段的边界操作
        await integrity.append_event(db, new_event(enterprise))
    # 将数据库操作限定在 sessions(), sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as holder, sessions() as waiter:
        # 为 waiting_reader_uses_matching_head_and_tail_after_commit 准备 cached_head 场景数据
        cached_head = await waiter.get(Head, enterprise)
        # 为 waiting_reader_uses_matching_head_and_tail_after_commit 准备 waiter_id 场景数据
        waiter_id = await waiter.scalar(text("SELECT CONNECTION_ID()"))
        # The holder seals sequence two but keeps its head lock until the observer proves the waiter is blocked.
        held = new_event(enterprise)
        # 等待 integrity.append_event 完成 test_waiting_reader_uses_matching_head_and_tail_after_commit 此阶段的边界操作
        await integrity.append_event(holder, held)
        # 为 waiting_reader_uses_matching_head_and_tail_after_commit 准备 following 场景数据
        following = new_event(enterprise)
        # 为 waiting_reader_uses_matching_head_and_tail_after_commit 准备 pending 场景数据
        pending = asyncio.create_task(integrity.append_event(waiter, following))
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 把资源使用限定在 asyncio.timeout(5) 内，退出时交还上下文管理器收尾
            async with asyncio.timeout(5):
                # 逐轮处理 此处限定的输入，使 test_waiting_reader_uses_matching_head_and_tail_after_commit 按声明的范围推进
                while True:
                    # 把资源使用限定在 chain_engine.connect() 内，退出时交还上下文管理器收尾
                    async with chain_engine.connect() as observer:
                        # 为 waiting_reader_uses_matching_head_and_tail_after_commit 准备 blocked 场景数据
                        blocked = await observer.scalar(
                            text(
                                "SELECT COUNT(*) FROM performance_schema.data_lock_waits WHERE REQUESTING_THREAD_ID = "
                                "(SELECT THREAD_ID FROM performance_schema.threads WHERE PROCESSLIST_ID = :connection_id)"
                            ),
                            {"connection_id": waiter_id},
                        )
                    # 依据 blocked 区分处理路径，保证 test_waiting_reader_uses_matching_head_and_tail_after_commit 只执行适用分支
                    if blocked:
                        # 结束当前循环，继续执行循环后的步骤
                        break
                    # Yield to the contender without mistaking a scheduled task for a proven database wait.
                    assert not pending.done(), "contender did not wait for the enterprise mutex"
                    # 等待 asyncio.sleep 完成 test_waiting_reader_uses_matching_head_and_tail_after_commit 此阶段的边界操作
                    await asyncio.sleep(0.01)
            # 调用 holder.commit 执行其约定操作
            await holder.commit()
            # 等待 asyncio.wait_for 完成 test_waiting_reader_uses_matching_head_and_tail_after_commit 此阶段的边界操作
            await asyncio.wait_for(pending, 5)
            # The retained ORM head must refresh; sequence/hash must come from the same current chain state.
            assert cached_head.last_sequence == following.chain_sequence == 3
            # 核对 following.previous_event_hash、held.event_hash 满足 waiting_reader_uses_matching_head_and_tail_after_comm…
            assert following.previous_event_hash == held.event_hash
            # 核对 integrity.record_status、following 满足 waiting_reader_uses_matching_head_and_tail_after_commit 的预期契约
            assert integrity.record_status(following)["status"] == "record_valid"
            # 调用 waiter.commit 执行其约定操作
            await waiter.commit()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # A failed assertion must release both the waiter and holder before engine disposal.
            pending.cancel()
            # 等待 asyncio.gather 完成 test_waiting_reader_uses_matching_head_and_tail_after_commit 此阶段的边界操作
            await asyncio.gather(pending, return_exceptions=True)
            # 调用 holder.rollback 执行其约定操作
            await holder.rollback()
            # 调用 waiter.rollback 执行其约定操作
            await waiter.rollback()


@pytest.mark.parametrize("damage", ["missing", "evidence", "head_hash"])
async def test_damaged_current_tail_rejects_append_and_rolls_back(chain_engine: AsyncEngine, damage: str) -> None:
    """Cached valid evidence must not hide a missing or externally modified current tail."""
    # Each corruption branch owns a separate enterprise within the disposable schema.
    enterprise = 920020 + ["missing", "evidence", "head_hash"].index(damage)
    # 为 damaged_current_tail_rejects_append_and_rolls_back 准备 sessions 场景数据
    sessions = async_sessionmaker(chain_engine, expire_on_commit=False)
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as db:
        # 为 damaged_current_tail_rejects_append_and_rolls_back 准备 seed 场景数据
        seed = new_event(enterprise)
        # 等待 integrity.append_event 完成 test_damaged_current_tail_rejects_append_and_rolls_back 此阶段的边界操作
        await integrity.append_event(db, seed)
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as waiter:
        # 为 damaged_current_tail_rejects_append_and_rolls_back 准备 cached_tail 场景数据
        cached_tail = await waiter.get(Event, seed.id)
        # 为 damaged_current_tail_rejects_append_and_rolls_back 准备 cached_head 场景数据
        cached_head = await waiter.get(Head, enterprise)
        # Commit damage from another connection after the writer has retained a valid old ORM object.
        async with sessions.begin() as actor:
            # 依据 damage 区分处理路径，保证 test_damaged_current_tail_rejects_append_and_rolls_back 只执行适用分支
            if damage == "missing":
                # 等待 actor.execute 完成 test_damaged_current_tail_rejects_append_and_rolls_back 此阶段的边界操作
                await actor.execute(delete(Event).where(Event.id == seed.id))
            # 依据 damage 区分处理路径，保证 test_damaged_current_tail_rejects_append_and_rolls_back 只执行适用分支
            elif damage == "evidence":
                # 等待 actor.execute 完成 test_damaged_current_tail_rejects_append_and_rolls_back 此阶段的边界操作
                await actor.execute(update(Event).where(Event.id == seed.id).values(action="allow"))
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 等待 actor.execute 完成 test_damaged_current_tail_rejects_append_and_rolls_back 此阶段的边界操作
                await actor.execute(update(Head).where(Head.enterprise_id == enterprise).values(last_hash="0" * 64))
        # 核对 cached_tail.action、cached_head.last_hash、seed.event_hash 满足 damaged_current_tail_rejects_append_and_rolls_…
        assert cached_tail.action == "block" and cached_head.last_hash == seed.event_hash
        # Failed validation propagates to the transaction owner; rollback removes the unsealed pre-insert.
        with pytest.raises(ValueError, match="content_chain_tail_invalid"):
            # 等待 integrity.append_event 完成 test_damaged_current_tail_rejects_append_and_rolls_back 此阶段的边界操作
            await integrity.append_event(waiter, new_event(enterprise))
        # 调用 waiter.rollback 执行其约定操作
        await waiter.rollback()
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as db:
        # 核对 Await.last_sequence、db.get、Head、enterprise 满足 damaged_current_tail_rejects_append_and_rolls_back 的预期契约
        assert (await db.get(Head, enterprise)).last_sequence == 1
        # 核对 len、Await.all、damage、db.scalars、select(…).where 满足 damaged_current_tail_rejects_append_and_rolls_back 的预期契约
        assert len((await db.scalars(select(Event).where(Event.enterprise_id == enterprise))).all()) == (
            0 if damage == "missing" else 1
        )
