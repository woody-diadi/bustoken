"""Real RR provider-cap insert races in an independently owned MySQL schema."""

# Use real constraints and legal fixture relations; no injected deadlock exceptions.
import asyncio

# 装配 replace 依赖，使 test_provider_cap_gap_mysql 使用标准接口完成其职责
from dataclasses import replace
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_provider_cap_gap_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 uuid4 依赖，使 test_provider_cap_gap_mysql 使用标准接口完成其职责
from uuid import uuid4

# 装配 pytest 依赖，使 test_provider_cap_gap_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event as sql_event

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import AccessKey, QuotaAccount, QuotaCycle, QuotaCyclePolicy

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderUsageCapProjection

# 复用真实实现 app.domains.supply.provider_cap_repository，避免在本模块复制其规则
from app.domains.supply.provider_cap_repository import SqlAlchemyProviderCapRepository

# 复用真实实现 app.domains.supply.provider_caps，避免在本模块复制其规则
from app.domains.supply.provider_caps import ProviderCapConflictError, ProviderCapReservationService

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _cap_command, _engine

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import clone

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import settlement_schema as settlement_schema


# 为 provider_cap_gap_mysql 准备 pytestmark 场景数据
pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


def current_cycle(cycle):
    """Anchor a live admission fixture to the current interval, not the historical ledger example."""
    at = datetime.now(UTC).replace(tzinfo=None)
    cycle.period_start = at - timedelta(hours=1)
    cycle.period_end = at + timedelta(days=1)
    cycle.cycle_key = cycle.period_start.replace(tzinfo=UTC).isoformat()
    cycle.status = "active"


async def cap_case(sessions, *, live=False):
    """Give each contender its own employee key, account, cycle and gateway request."""
    # Existing policy supplies a valid immutable ratio snapshot; resolution is outside this reservation test.
    identity = "cap-gap-" + uuid4().hex
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as db:
        # 为 cap_case 准备 key 场景数据
        key = clone(await db.get(AccessKey, 40), name=identity)
        # 通过 db.add 维护 cap_case 的阶段集合，使后续成员处理基于最新状态
        db.add(key)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 为 cap_case 准备 account 场景数据
        account = clone(
            await db.get(QuotaAccount, 4005), code=identity, subject_key=f"access_key:{key.id}", access_key_id=key.id
        )
        # 通过 db.add 维护 cap_case 的阶段集合，使后续成员处理基于最新状态
        db.add(account)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 为 cap_case 准备 cycle_policy 场景数据
        cycle_policy = clone(await db.get(QuotaCyclePolicy, 4101), quota_account_id=account.id)
        # 通过 db.add 维护 cap_case 的阶段集合，使后续成员处理基于最新状态
        db.add(cycle_policy)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 为 cap_case 准备 cycle 场景数据
        cycle = clone(await db.get(QuotaCycle, 4201), quota_account_id=account.id, policy_id=cycle_policy.id)
        if live:
            current_cycle(cycle)
        # 为 cap_case 准备 request 场景数据
        request = clone(
            await db.get(GatewayRequest, 7001),
            request_id=identity,
            client_idempotency_key=identity,
            access_key_id=key.id,
            quota_account_id=account.id,
        )
        # 调用 db.add_all 完成 cap_case 此阶段的边界操作
        db.add_all([cycle, request])
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 为 cap_case 准备 policy 场景数据
        policy = await SqlAlchemyProviderCapRepository(db).policy_by_id(4301)
        # 将 replace、_cap_command、policy、key.id、cycle.id 交还调用方，作为 cap_case 的处理结果
        return replace(
            _cap_command(policy, attempt_no=1),
            cycle_key=cycle.period_start.replace(tzinfo=UTC).isoformat(),
            access_key_id=key.id,
            quota_cycle_id=cycle.id,
            request_id=identity,
            authorized_quota_eq=Decimal(20),
        )


async def test_independent_keys_do_not_lock_absent_reservation_gaps(settlement_schema):
    """Force simultaneous real missing-key reads before independent INSERTs."""
    # Barriers expose RR gap locks deterministically without retries or isolation changes.
    engine = _engine(settlement_schema)
    # 为 independent_keys_do_not_lock_absent_reservation_gaps 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 independent_keys_do_not_lock_absent_reservation_gaps 准备 barrier 场景数据
    barrier = asyncio.Barrier(4)

    class SynchronizedRepository(SqlAlchemyProviderCapRepository):
        """Retain actual SQL and pause only the first absent read."""

        async def reservation(self, command):
            """Synchronize all independent misses at the INSERT boundary."""
            # 保留 result 的实际执行结果，供 reservation 核对行为
            result = await super().reservation(command)
            # 依据 result 区分处理路径，保证 reservation 只执行适用分支
            if result is None:
                # 等待 asyncio.wait_for 完成 reservation 此阶段的边界操作
                await asyncio.wait_for(barrier.wait(), 10)
            # 将 result 交还调用方，作为 reservation 的处理结果
            return result

    async def reserve(command):
        """Commit one employee authorization in the real default RR transaction."""
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 核对 db.scalar、text 满足 reserve 的预期契约
            assert (await db.scalar(text("SELECT @@transaction_isolation"))) == "REPEATABLE-READ"
            # 将 ProviderCapReservationService(…).reserve、command、Prov… 交还调用方，作为 reserve 的处理结果
            return await ProviderCapReservationService(SynchronizedRepository(db)).reserve(command)

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 按此处筛选与映射规则准备 commands，限定后续处理的数据范围
        commands = [await cap_case(sessions) for _ in range(4)]
        # 保留 results 的实际执行结果，供 independent_keys_do_not_lock_absent_reservation_gaps 核对行为
        results = await asyncio.wait_for(asyncio.gather(*(reserve(c) for c in commands)), 30)
        # 核对 len、r.id、results 满足 independent_keys_do_not_lock_absent_reservation_gaps 的预期契约
        assert len({r.id for r in results}) == 4
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 逐轮处理 commands，使 test_independent_keys_do_not_lock_absent_reservation_gaps 按声明的范围推进
            for command in commands:
                # 为 independent_keys_do_not_lock_absent_reservation_gaps 准备 projection 场景数据
                projection = await SqlAlchemyProviderCapRepository(db).projection(command)
                # 核对 projection.inflight_quota_eq 满足 independent_keys_do_not_lock_absent_reservation_gaps 的预期契约
                assert projection.inflight_quota_eq == 20
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Only the fixture-owned schema and connections are released.
        await engine.dispose()


@pytest.mark.parametrize("amount", [Decimal(10), Decimal(20)])
async def test_old_rr_snapshot_replays_once_and_rejects_changed_payload(settlement_schema, amount):
    """A read view older than the winning reservation must still replay at a full cap."""
    # Start the replay snapshot before a separate transaction consumes all twenty units.
    engine = _engine(settlement_schema)
    # 为 old_rr_snapshot_replays_once_and_rejects_changed_payload 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 old_rr_snapshot_replays_once_and_rejects_changed_payload 准备 command 场景数据
        command = replace(await cap_case(sessions), authorized_quota_eq=amount)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as stale:
            # 等待 stale.execute 完成 test_old_rr_snapshot_replays_once_and_rejects_changed_payload 此阶段的边界操作
            await stale.execute(select(ProviderUsageCapProjection.id))
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as winner:
                # 为 old_rr_snapshot_replays_once_and_rejects_changed_payload 准备 first 场景数据
                first = await ProviderCapReservationService(SqlAlchemyProviderCapRepository(winner)).reserve(command)
            # 为 old_rr_snapshot_replays_once_and_rejects_changed_payload 准备 service 场景数据
            service = ProviderCapReservationService(SqlAlchemyProviderCapRepository(stale))
            # 为 old_rr_snapshot_replays_once_and_rejects_changed_payload 准备 replay 场景数据
            replay = await service.reserve(command)
            # 核对 replay.id、first.id 满足 old_rr_snapshot_replays_once_and_rejects_changed_payload 的预期契约
            assert replay.id == first.id
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as changed:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 old_rr_snapshot_replays_once_and_rejects_changed_payload 通过
            with pytest.raises(ProviderCapConflictError, match="payload changed"):
                # 等待 ProviderCapReservationService(…).reserve 完成 test_old_rr_snapshot_replays_once_and_rejects_changed_…
                await ProviderCapReservationService(SqlAlchemyProviderCapRepository(changed)).reserve(
                    replace(command, authorized_quota_eq=Decimal(19))
                )
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 old_rr_snapshot_replays_once_and_rejects_changed_payload 准备 projection 场景数据
            projection = await SqlAlchemyProviderCapRepository(db).projection(command)
            # 核对 projection.inflight_quota_eq、amount 满足 old_rr_snapshot_replays_once_and_rejects_changed_payload 的预期契约
            assert projection.inflight_quota_eq == amount
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Keep the owned database lifetime independent from connection cleanup.
        await engine.dispose()


async def test_simultaneous_same_key_replays_count_once(settlement_schema):
    """Concurrent copies of one employee request must share a single reservation."""
    # Start both transactions and their RR snapshots before either can claim the unique identity.
    engine = _engine(settlement_schema)
    # 为 simultaneous_same_key_replays_count_once 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 simultaneous_same_key_replays_count_once 准备 barrier 场景数据
    barrier = asyncio.Barrier(2)

    async def reserve(command):
        """Use a separate transaction with a read view older than the concurrent winner."""
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 等待 db.execute 完成 reserve 此阶段的边界操作
            await db.execute(select(ProviderUsageCapProjection.id))
            # 等待 asyncio.wait_for 完成 reserve 此阶段的边界操作
            await asyncio.wait_for(barrier.wait(), 10)
            # 将 ProviderCapReservationService(…).reserve、command、Prov… 交还调用方，作为 reserve 的处理结果
            return await ProviderCapReservationService(SqlAlchemyProviderCapRepository(db)).reserve(command)

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 simultaneous_same_key_replays_count_once 准备 command 场景数据
        command = await cap_case(sessions)
        # 保留 results 的实际执行结果，供 simultaneous_same_key_replays_count_once 核对行为
        results = await asyncio.wait_for(asyncio.gather(reserve(command), reserve(command)), 30)
        # 核对 results[索引].id、results 满足 simultaneous_same_key_replays_count_once 的预期契约
        assert results[0].id == results[1].id
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 simultaneous_same_key_replays_count_once 准备 projection 场景数据
            projection = await SqlAlchemyProviderCapRepository(db).projection(command)
            # 核对 projection.inflight_quota_eq 满足 simultaneous_same_key_replays_count_once 的预期契约
            assert projection.inflight_quota_eq == 20
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Close private connections before the owned fixture removes its schema.
        await engine.dispose()


async def test_existing_projections_reserve_settle_without_duplicate_upserts(settlement_schema):
    """Independent employee projection rows avoid redundant secondary-index insertion locks."""
    # Warm each projection before repeatedly reserving and settling separate attempts under RR.
    engine = _engine(settlement_schema)
    # 为 existing_projections_reserve_settle_without_duplicate_upserts 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 existing_projections_reserve_settle_without_duplicate_upserts 准备 barrier 场景数据
    barrier = asyncio.Barrier(4)
    # 为 existing_projections_reserve_settle_without_duplicate_upserts 准备 statements 场景数据
    statements = []

    # 定义函数 observe，接收 _connection, _cursor, statement, _parameters, _context…
    def observe(_connection, _cursor, statement, _parameters, _context, _many):
        # Inspect SQL shape only, never request or credential parameters.
        statements.append(statement.lower())

    # 定义异步函数 worker，接收 command
    async def worker(command):
        # 逐轮处理 range，使 worker 按声明的范围推进
        for attempt_no in range(2, 5):
            # 等待 asyncio.wait_for 完成 worker 此阶段的边界操作
            await asyncio.wait_for(barrier.wait(), 10)
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 为 worker 准备 service 场景数据
                service = ProviderCapReservationService(SqlAlchemyProviderCapRepository(db))
                # 为 worker 准备 reservation 场景数据
                reservation = await service.reserve(replace(command, attempt_no=attempt_no))
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 等待 ProviderCapReservationService(…).settle 完成 worker 此阶段的边界操作
                await ProviderCapReservationService(SqlAlchemyProviderCapRepository(db)).settle(
                    reservation.id, Decimal("0.5")
                )

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 按此处筛选与映射规则准备 commands，限定后续处理的数据范围
        commands = [replace(await cap_case(sessions), authorized_quota_eq=Decimal(1)) for _ in range(4)]
        # 逐轮处理 commands，使 test_existing_projections_reserve_settle_without_duplicate_upserts 按声明的范围推进
        for command in commands:
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 为 existing_projections_reserve_settle_without_duplicate_upserts 准备 service 场景数据
                service = ProviderCapReservationService(SqlAlchemyProviderCapRepository(db))
                # 为 existing_projections_reserve_settle_without_duplicate_upserts 准备 reservation 场景数据
                reservation = await service.reserve(command)
                # 等待 service.release 完成 test_existing_projections_reserve_settle_without_duplicate_upserts 此阶段的边界操作
                await service.release(reservation.id)
        # 调用 sql_event.listen 完成 test_existing_projections_reserve_settle_without_duplicate_upserts 此阶段的边界操作
        sql_event.listen(engine.sync_engine, "before_cursor_execute", observe)
        # 等待 asyncio.wait_for 完成 test_existing_projections_reserve_settle_without_duplicate_upserts 此阶段的边界操作
        await asyncio.wait_for(asyncio.gather(*(worker(command) for command in commands)), 30)
        # 通过 sql_event.remove 维护 test_existing_projections_reserve_settle_without_duplicate_upserts 的阶段集合，使后续成员处理基于最新状态
        sql_event.remove(engine.sync_engine, "before_cursor_execute", observe)
        # 核对 any、statement、statements 满足 existing_projections_reserve_settle_without_duplicate_upserts 的预期契约
        assert not any("insert into provider_usage_cap_projections" in statement for statement in statements)
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 逐轮处理 commands，使 test_existing_projections_reserve_settle_without_duplicate_upserts 按声明的范围推进
            for command in commands:
                # 为 existing_projections_reserve_settle_without_duplicate_upserts 准备 projection 场景数据
                projection = await SqlAlchemyProviderCapRepository(db).projection(command)
                # 核对 projection.inflight_quota_eq 满足 existing_projections_reserve_settle_without_duplicate_upserts 的预期契约
                assert projection.inflight_quota_eq == 0
                # 核对 projection.settled_quota_eq、Decimal 满足 existing_projections_reserve_settle_without_duplicate_upser…
                assert projection.settled_quota_eq == Decimal("1.5")
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Retain all unique constraints and release only fixture-owned connections.
        await engine.dispose()


async def test_existing_projection_does_not_form_attempt_supremum_cycle(settlement_schema):
    """Reproduce the two-table lock order from the captured deployment deadlock."""
    # One transaction intentionally owns an attempt gap; another holds a different employee's projection.
    engine = _engine(settlement_schema)
    # 为 existing_projection_does_not_form_attempt_supremum_cycle 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 existing_projection_does_not_form_attempt_supremum_cycle 准备 (attempt_gap, projection_locked) 场景数据
    attempt_gap, projection_locked = asyncio.Event(), asyncio.Event()

    # 定义异步函数 guard，接收 db, command
    async def guard(db, command):
        # 将 SqlAlchemyProviderCapRepository(…).guard、command.acce… 交还调用方，作为 guard 的处理结果
        return SqlAlchemyProviderCapRepository(db).guard(
            (1, command.access_key_id, command.quota_cycle_id, command.provider_id),
            regular_cap_quota_eq=Decimal(20),
            effective_cap_quota_eq=Decimal(20),
        )

    # 定义异步函数 first，接收 command
    async def first(command):
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 等待 db.execute 完成 first 此阶段的边界操作
            await db.execute(
                select(ProviderAttempt)
                .where(
                    ProviderAttempt.enterprise_id == 1,
                    ProviderAttempt.request_id == "zzzzzz-cap-probe",
                    ProviderAttempt.attempt_no == 1,
                )
                .with_for_update()
            )
            # 调用 attempt_gap.set 完成 first 此阶段的边界操作
            attempt_gap.set()
            # 等待 asyncio.wait_for 完成 first 此阶段的边界操作
            await asyncio.wait_for(projection_locked.wait(), 10)
            # 把资源使用限定在 await guard(db, command) 内，退出时交还上下文管理器收尾
            async with await guard(db, command):
                # 此分支无需额外操作，保留合法的空语句体
                pass

    # 定义异步函数 second，接收 command
    async def second(command):
        # 等待 asyncio.wait_for 完成 second 此阶段的边界操作
        await asyncio.wait_for(attempt_gap.wait(), 10)
        # 将数据库操作限定在 sessions.begin(), await guard(db, command) 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db, await guard(db, command):
            # 调用 projection_locked.set 完成 second 此阶段的边界操作
            projection_locked.set()
            # 为 second 准备 row 场景数据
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
            # 通过 db.add 维护 second 的阶段集合，使后续成员处理基于最新状态
            db.add(row)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 按此处筛选与映射规则准备 commands，限定后续处理的数据范围
        commands = [await cap_case(sessions) for _ in range(2)]
        # Put the new request after all ordinary request IDs, inside the intentionally held supremum gap.
        identity = "zzzz-cap-insert-" + uuid4().hex
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 existing_projection_does_not_form_attempt_supremum_cycle 准备 row 场景数据
            row = await db.scalar(select(GatewayRequest).where(GatewayRequest.request_id == commands[1].request_id))
            # 为 existing_projection_does_not_form_attempt_supremum_cycle 准备 row.request_id 场景数据
            row.request_id = identity
        # 为 existing_projection_does_not_form_attempt_supremum_cycle 准备 commands[1] 场景数据
        commands[1] = replace(commands[1], request_id=identity)
        # 逐轮处理 commands，使 test_existing_projection_does_not_form_attempt_supremum_cycle 按声明的范围推进
        for command in commands:
            # 将数据库操作限定在 sessions.begin(), await guard(db, command) 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db, await guard(db, command):
                # 此分支无需额外操作，保留合法的空语句体
                pass
        # 等待 asyncio.wait_for 完成 test_existing_projection_does_not_form_attempt_supremum_cycle 此阶段的边界操作
        await asyncio.wait_for(asyncio.gather(first(commands[0]), second(commands[1])), 30)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # All lock contention is confined to fixture-owned tables, with no deadlock retries.
        await engine.dispose()


async def test_guard_and_projection_share_subject_then_primary_lock_order(settlement_schema):
    """Force a competing subject read to wait before the guard repeats its own projection read."""
    # The prior PK-first guard lets the contender own the subject record while waiting for that PK, forming 1213.
    engine = _engine(settlement_schema)
    # 为 guard_and_projection_share_subject_then_primary_lock_order 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 guard_and_projection_share_subject_then_primary_lock_order 准备 (guarded, competing) 场景数据
    guarded, competing = asyncio.Event(), asyncio.Event()
    # 为 guard_and_projection_share_subject_then_primary_lock_order 准备 contender_connection 场景数据
    contender_connection = []

    # 定义异步函数 owner，接收 command
    async def owner(command):
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 owner 准备 repository 场景数据
            repository = SqlAlchemyProviderCapRepository(db)
            # 把资源使用限定在 repository.guard((1, command.access_key_id, comma… 内，退出时交还上下文管理器收尾
            async with repository.guard(
                (1, command.access_key_id, command.quota_cycle_id, command.provider_id),
                regular_cap_quota_eq=Decimal(20),
                effective_cap_quota_eq=Decimal(20),
            ):
                # 调用 guarded.set 完成 owner 此阶段的边界操作
                guarded.set()
                # 等待 asyncio.wait_for 完成 owner 此阶段的边界操作
                await asyncio.wait_for(competing.wait(), 10)
                # Wait for a real InnoDB lock wait, rather than assuming scheduling from a sleep or injecting errors.
                async with engine.connect() as observer:
                    # 把资源使用限定在 asyncio.timeout(10) 内，退出时交还上下文管理器收尾
                    async with asyncio.timeout(10):
                        # 逐轮处理 observer.scalar、text、contender_connection，使 owner 按声明的范围推进
                        while not await observer.scalar(
                            text(
                                "SELECT COUNT(*) FROM performance_schema.data_lock_waits w "
                                "JOIN performance_schema.threads t ON t.THREAD_ID=w.REQUESTING_THREAD_ID "
                                "WHERE t.PROCESSLIST_ID=:connection"
                            ),
                            {"connection": contender_connection[0]},
                        ):
                            # 等待 asyncio.sleep 完成 owner 此阶段的边界操作
                            await asyncio.sleep(0.01)
                # 核对 repository.projection、command 满足 owner 的预期契约
                assert await repository.projection(command) is not None

    # 定义异步函数 contender，接收 command
    async def contender(command):
        # 等待 asyncio.wait_for 完成 contender 此阶段的边界操作
        await asyncio.wait_for(guarded.wait(), 10)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 通过 contender_connection.append 维护 contender 的阶段集合，使后续成员处理基于最新状态
            contender_connection.append(await db.scalar(text("SELECT CONNECTION_ID()")))
            # 调用 competing.set 完成 contender 此阶段的边界操作
            competing.set()
            # 核对 SqlAlchemyProviderCapRepository(…).projection、command、SqlAlchemy… 满足 contender 的预期契约
            assert await SqlAlchemyProviderCapRepository(db).projection(command) is not None

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 guard_and_projection_share_subject_then_primary_lock_order 准备 command 场景数据
        command = await cap_case(sessions)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 guard_and_projection_share_subject_then_primary_lock_order 准备 repository 场景数据
            repository = SqlAlchemyProviderCapRepository(db)
            # 把资源使用限定在 repository.guard((1, command.access_key_id, comma… 内，退出时交还上下文管理器收尾
            async with repository.guard(
                (1, command.access_key_id, command.quota_cycle_id, command.provider_id),
                regular_cap_quota_eq=Decimal(20),
                effective_cap_quota_eq=Decimal(20),
            ):
                # 此分支无需额外操作，保留合法的空语句体
                pass
        # 保留 results 的实际执行结果，供 guard_and_projection_share_subject_then_primary_lock_order 核对行为
        results = await asyncio.wait_for(asyncio.gather(owner(command), contender(command), return_exceptions=True), 30)
        # 核对 results 满足 guard_and_projection_share_subject_then_primary_lock_order 的预期契约
        assert results == [None, None], results
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # The owned MySQL schema retains both unique indexes and uses its default RR isolation.
        await engine.dispose()
