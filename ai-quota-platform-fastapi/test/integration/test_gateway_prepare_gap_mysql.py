"""Real RR request/attempt/cap lock ordering, using only fixture-owned MySQL data."""

# Preserve the real request mutex, cap repository and attempt INSERT unique constraints.
import asyncio

# 装配 pytest 依赖，使 test_gateway_prepare_gap_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, text, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.accounting.gateway_production，避免在本模块复制其规则
from app.domains.accounting.gateway_production import SqlAlchemyGatewayLifecycle

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt

# 复用真实实现 app.domains.supply.provider_cap_repository，避免在本模块复制其规则
from app.domains.supply.provider_cap_repository import SqlAlchemyProviderCapRepository

# 复用真实实现 app.domains.supply.provider_caps，避免在本模块复制其规则
from app.domains.supply.provider_caps import ProviderCapReservationService

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _engine

# 复用真实实现 test.integration.test_provider_cap_gap_mysql，避免在本模块复制其规则
from test.integration.test_provider_cap_gap_mysql import cap_case

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import clone

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import settlement_schema as settlement_schema


# 为 gateway_prepare_gap_mysql 准备 pytestmark 场景数据
pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


async def prepare_case(sessions):
    """Create an admitted request without attempts and its independent employee cap."""
    # Reuse legal foreign keys while making the production count/status prerequisites explicit.
    command = await cap_case(sessions)
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as db:
        # 等待 db.execute 完成 prepare_case 此阶段的边界操作
        await db.execute(
            update(GatewayRequest)
            .where(GatewayRequest.request_id == command.request_id)
            .values(status="admitted", billable_attempt_count=0)
        )
    # 将 command 交还调用方，作为 prepare_case 的处理结果
    return command


async def insert_attempt(db, command, request):
    """Write the same request→cap→attempt ordering as production preparation."""
    # No quota reservation is needed for this focused legacy-compatible attempt fixture.
    await ProviderCapReservationService(SqlAlchemyProviderCapRepository(db)).reserve(command)
    # 为 insert_attempt 准备 row 场景数据
    row = clone(
        await db.get(ProviderAttempt, 7002),
        request_id=command.request_id,
        upstream_idempotency_key=command.request_id,
        quota_reservation_id=None,
        quota_eq_pricing_rule_id=None,
        pricing_rule_checksum=None,
        pricing_snapshot=None,
        estimated_quota_eq=None,
    )
    # 通过 db.add 维护 insert_attempt 的阶段集合，使后续成员处理基于最新状态
    db.add(row)
    # 为 insert_attempt 准备 request.billable_attempt_count 场景数据
    request.billable_attempt_count = 1
    # 为 insert_attempt 准备 request.status 场景数据
    request.status = "reserved"
    # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
    await db.flush()
    # 将 row.id 交还调用方，作为 insert_attempt 的处理结果
    return row.id


async def test_independent_prepare_probes_do_not_cross_deadlock_cap_inserts(settlement_schema):
    """Simultaneous missing attempts cannot retain gaps while inserting cap/attempt facts."""
    # Both participants reach the real miss before cap writes, without retrying any database failure.
    engine = _engine(settlement_schema)
    # 为 independent_prepare_probes_do_not_cross_deadlock_cap_inserts 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 independent_prepare_probes_do_not_cross_deadlock_cap_inserts 准备 barrier 场景数据
    barrier = asyncio.Barrier(2)

    # 定义异步函数 prepare，接收 command
    async def prepare(command):
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 核对 db.scalar、text 满足 prepare 的预期契约
            assert await db.scalar(text("SELECT @@transaction_isolation")) == "REPEATABLE-READ"
            # 为 prepare 准备 request 场景数据
            request = await SqlAlchemyGatewayLifecycle._locked_request(db, 1, command.request_id)
            # 核对 SqlAlchemyGatewayLifecycle._prepared_attempt、db、command.request_… 满足 prepare 的预期契约
            assert await SqlAlchemyGatewayLifecycle._prepared_attempt(db, 1, command.request_id, 1) is None
            # 等待 asyncio.wait_for 完成 prepare 此阶段的边界操作
            await asyncio.wait_for(barrier.wait(), 10)
            # 将 insert_attempt、db、command、request 交还调用方，作为 prepare 的处理结果
            return await insert_attempt(db, command, request)

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 按此处筛选与映射规则准备 commands，限定后续处理的数据范围
        commands = [await prepare_case(sessions) for _ in range(2)]
        # 保留 results 的实际执行结果，供 independent_prepare_probes_do_not_cross_deadlock_cap_inserts 核对行为
        results = await asyncio.wait_for(asyncio.gather(*(prepare(c) for c in commands), return_exceptions=True), 30)
        # 核对 all、isinstance、result、int、results 满足 independent_prepare_probes_do_not_cross_deadlock_cap_inserts 的预期契约
        assert all(isinstance(result, int) for result in results), results
        # 核对 results 满足 independent_prepare_probes_do_not_cross_deadlock_cap_inserts 的预期契约
        assert results[0] != results[1]
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Release only connections to the separately owned acceptance schema.
        await engine.dispose()


async def test_request_mutex_replay_observes_attempt_committed_while_waiting(settlement_schema):
    """A fresh preparation transaction waits for its request before creating a read view."""
    # Winner and replay overlap while preserving the exact production request-first lock sequence.
    engine = _engine(settlement_schema)
    # 为 request_mutex_replay_observes_attempt_committed_while_waiting 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 request_mutex_replay_observes_attempt_committed_while_waiting 准备 winner_locked 场景数据
    winner_locked = asyncio.Event()
    # 为 request_mutex_replay_observes_attempt_committed_while_waiting 准备 replay_started 场景数据
    replay_started = asyncio.Event()

    # 定义异步函数 winner，接收 command
    async def winner(command):
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 winner 准备 request 场景数据
            request = await SqlAlchemyGatewayLifecycle._locked_request(db, 1, command.request_id)
            # 调用 winner_locked.set 完成 winner 此阶段的边界操作
            winner_locked.set()
            # 等待 asyncio.wait_for 完成 winner 此阶段的边界操作
            await asyncio.wait_for(replay_started.wait(), 10)
            # 核对 SqlAlchemyGatewayLifecycle._prepared_attempt、db、command.request_… 满足 winner 的预期契约
            assert await SqlAlchemyGatewayLifecycle._prepared_attempt(db, 1, command.request_id, 1) is None
            # 将 insert_attempt、db、command、request 交还调用方，作为 winner 的处理结果
            return await insert_attempt(db, command, request)

    # 定义异步函数 replay，接收 command
    async def replay(command):
        # 等待 asyncio.wait_for 完成 replay 此阶段的边界操作
        await asyncio.wait_for(winner_locked.wait(), 10)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 调用 replay_started.set 完成 replay 此阶段的边界操作
            replay_started.set()
            # 为 replay 准备 request 场景数据
            request = await SqlAlchemyGatewayLifecycle._locked_request(db, 1, command.request_id)
            # 为 replay 准备 row 场景数据
            row = await SqlAlchemyGatewayLifecycle._prepared_attempt(db, 1, command.request_id, 1)
            # 核对 request.billable_attempt_count 满足 replay 的预期契约
            assert request.billable_attempt_count == 1
            # 将 row.id 交还调用方，作为 replay 的处理结果
            return row.id

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 request_mutex_replay_observes_attempt_committed_while_waiting 准备 command 场景数据
        command = await prepare_case(sessions)
        # 保留 results 的实际执行结果，供 request_mutex_replay_observes_attempt_committed_while_waiting 核对行为
        results = await asyncio.wait_for(asyncio.gather(winner(command), replay(command)), 30)
        # 核对 results 满足 request_mutex_replay_observes_attempt_committed_while_waiting 的预期契约
        assert results[0] == results[1]
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
            rows = (
                await db.scalars(select(ProviderAttempt).where(ProviderAttempt.request_id == command.request_id))
            ).all()
            # 核对 len、rows 满足 request_mutex_replay_observes_attempt_committed_while_waiting 的预期契约
            assert len(rows) == 1
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # No deployment schema or Redis state participates in this test.
        await engine.dispose()
