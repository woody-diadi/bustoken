"""Move ID allocation outside the chain mutex without exposing unsealed evidence."""

# SQLite validates transaction visibility and rollback; the real MySQL concurrency fixture remains separate.
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event as sql_event

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# Exercise the production tenant-aware session as well as the plain SQLite fixture session.
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import EnterpriseAwareAsyncSession

# 复用真实实现 app.core.enterprise_context，避免在本模块复制其规则
from app.core.enterprise_context import get_current_enterprise_id, is_current_admin, set_enterprise_context

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_integrity as integrity

# 复用真实实现 app.domains.integrations.content_integrity_models，避免在本模块复制其规则
from app.domains.integrations.content_integrity_models import ContentEventChainHead as Head

# 复用真实实现 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent as Event

# 复用真实实现 test.unit.test_content_integrity，避免在本模块复制其规则
from test.unit.test_content_integrity import append

# 复用真实实现 test.unit.test_content_integrity，避免在本模块复制其规则
from test.unit.test_content_integrity import chain_db as chain_db

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import private_event


# 为 content_chain_lock_duration 准备 pytestmark 场景数据
pytestmark = pytest.mark.asyncio


async def test_existing_chain_allocates_id_before_head_and_rolls_back_atomically(chain_db):
    """The shorter mutex scope retains full caller rollback, with no visible unsealed event."""
    # 等待 append 完成 test_existing_chain_allocates_id_before_head_and_rolls_back_atomically 此阶段的边界操作
    await append(chain_db)
    # 为 existing_chain_allocates_id_before_head_and_rolls_back_atomically 准备 statements 场景数据
    statements = []
    # 为 existing_chain_allocates_id_before_head_and_rolls_back_atomically 准备 engine 场景数据
    engine = chain_db.kw["bind"]

    # 定义函数 capture，接收 _connection, _cursor, statement, _parameters, _context…
    def capture(_connection, _cursor, statement, _parameters, _context, _many):
        # Capture only shape, avoiding private evidence parameters.
        statements.append(statement.lower())

    # 调用 sql_event.listen 完成 test_existing_chain_allocates_id_before_head_and_rolls_back_atomically 此阶段的边界操作
    sql_event.listen(engine.sync_engine, "before_cursor_execute", capture)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 chain_db() 内，退出时交还上下文管理器收尾
        async with chain_db() as db:
            # 为 existing_chain_allocates_id_before_head_and_rolls_back_atomically 准备 row 场景数据
            row = private_event(2, 7, "input", "block")
            # 等待 integrity.append_event 完成 test_existing_chain_allocates_id_before_head_and_rolls_back_atomically 此阶段的边…
            await integrity.append_event(db, row)
            # 核对 integrity.record_status、row 满足 existing_chain_allocates_id_before_head_and_rolls_back_atomically 的预期契约
            assert integrity.record_status(row)["status"] == "record_valid"
            # A concurrent reader cannot see the newly inserted and sealed event before caller commit.
            async with chain_db() as observer:
                # 核对 observer.scalar、select(…).select_from、Event、select、func.count 满足 existing_chain_allocates_id_befor…
                assert await observer.scalar(select(func.count()).select_from(Event)) == 1
            # 回滚事务，撤销尚未提交的数据库变更
            await db.rollback()
        # 为 existing_chain_allocates_id_before_head_and_rolls_back_atomically 准备 insert 场景数据
        insert = next(i for i, sql in enumerate(statements) if sql.startswith("insert into content_validation_events"))
        # 为 existing_chain_allocates_id_before_head_and_rolls_back_atomically 准备 head 场景数据
        head = next(
            i
            for i, sql in enumerate(statements)
            if sql.startswith("select content_event_chain_heads.enterprise_id,")
            and "content_event_chain_heads.last_sequence" in sql
        )
        # 核对 insert、head 满足 existing_chain_allocates_id_before_head_and_rolls_back_atomically 的预期契约
        assert insert < head
        # 把资源使用限定在 chain_db() 内，退出时交还上下文管理器收尾
        async with chain_db() as db:
            # 核对 db.scalar、select(…).select_from、Event、select、func.count 满足 existing_chain_allocates_id_before_head_and…
            assert await db.scalar(select(func.count()).select_from(Event)) == 1
            # 核对 Await.last_sequence、db.get、Head 满足 existing_chain_allocates_id_before_head_and_rolls_back_atomically 的…
            assert (await db.get(Head, 7)).last_sequence == 1
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Always detach instrumentation from the fixture engine.
        sql_event.remove(engine.sync_engine, "before_cursor_execute", capture)


@pytest.mark.parametrize("preexisting", [False, True])
async def test_joined_append_preserves_production_enterprise_guard(
    chain_db: async_sessionmaker[AsyncSession], preexisting: bool
) -> None:
    """The real session guard keeps the outer join usable and the selected tail in its enterprise."""
    # A different enterprise with the same chain sequence must never become the selected tail.
    await append(chain_db, identifier=10, enterprise=8)
    # 依据 preexisting 区分处理路径，保证 test_joined_append_preserves_production_enterprise_guard 只执行适用分支
    if preexisting:
        # 等待 append 完成 test_joined_append_preserves_production_enterprise_guard 此阶段的边界操作
        await append(chain_db)
    # 为 joined_append_preserves_production_enterprise_guard 准备 sessions 场景数据
    sessions = async_sessionmaker(chain_db.kw["bind"], class_=EnterpriseAwareAsyncSession, expire_on_commit=False)
    # 为 joined_append_preserves_production_enterprise_guard 准备 previous_context 场景数据
    previous_context = get_current_enterprise_id(), is_current_admin()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # The merged query now returns two entities; the production guard must still apply to its head.
        set_enterprise_context(7, is_admin=False)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 joined_append_preserves_production_enterprise_guard 准备 row 场景数据
            row = private_event(2, 7, "input", "block")
            # 等待 integrity.append_event 完成 test_joined_append_preserves_production_enterprise_guard 此阶段的边界操作
            await integrity.append_event(db, row)
            # 核对 row.chain_sequence、int、preexisting 满足 joined_append_preserves_production_enterprise_guard 的预期契约
            assert row.chain_sequence == 1 + int(preexisting)
            # 核对 integrity.record_status、row 满足 joined_append_preserves_production_enterprise_guard 的预期契约
            assert integrity.record_status(row)["status"] == "record_valid"
        # Re-read independently to prove a complete commit without advancing the neighboring enterprise.
        async with chain_db() as db:
            # 核对 Await.last_sequence、int、preexisting、db.get、Head 满足 joined_append_preserves_production_enterprise_guard…
            assert (await db.get(Head, 7)).last_sequence == 1 + int(preexisting)
            # 核对 Await.last_sequence、db.get、Head 满足 joined_append_preserves_production_enterprise_guard 的预期契约
            assert (await db.get(Head, 8)).last_sequence == 1
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Restore the caller's context even when a query or assertion fails.
        set_enterprise_context(previous_context[0], previous_context[1])
