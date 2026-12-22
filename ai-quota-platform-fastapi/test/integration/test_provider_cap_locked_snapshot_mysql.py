"""Exercise transaction-local cap snapshots with real MySQL locks and version fences."""

# Own each fixture schema; query counters inspect SQL shape only, never bound values.
import asyncio

# 装配 replace 依赖，使 test_provider_cap_locked_snapshot_mysql 使用标准接口完成其职责
from dataclasses import replace

# 装配 Decimal 依赖，使 test_provider_cap_locked_snapshot_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 pytest 依赖，使 test_provider_cap_locked_snapshot_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event, text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderUsageCapReservation

# 复用真实实现 app.domains.supply.provider_cap_repository，避免在本模块复制其规则
from app.domains.supply.provider_cap_repository import SqlAlchemyProviderCapRepository

# 复用真实实现 app.domains.supply.provider_caps，避免在本模块复制其规则
from app.domains.supply.provider_caps import ProviderCapConflictError, ProviderCapReservationService

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _engine

# 复用真实实现 test.integration.test_provider_cap_gap_mysql，避免在本模块复制其规则
from test.integration.test_provider_cap_gap_mysql import cap_case

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import settlement_schema as settlement_schema


# 为 provider_cap_locked_snapshot_mysql 准备 pytestmark 场景数据
pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


@pytest.mark.parametrize("operation", ["settle", "release"])
async def test_lifecycle_uses_one_current_reservation_and_projection_read(settlement_schema, operation):
    """Remove repeated reconstruction without reducing locks, validation or version fences."""
    # 为 lifecycle_uses_one_current_reservation_and_projection_read 准备 engine 场景数据
    engine = _engine(settlement_schema)
    # 为 lifecycle_uses_one_current_reservation_and_projection_read 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 lifecycle_uses_one_current_reservation_and_projection_read 准备 statements 场景数据
    statements = []

    # 定义函数 observe，接收 _connection, _cursor, sql, _parameters, _context, _many
    def observe(_connection, _cursor, sql, _parameters, _context, _many):
        # Count executed statements, not mocked repository invocations.
        statements.append(sql.lower())

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 lifecycle_uses_one_current_reservation_and_projection_read 准备 command 场景数据
        command = await cap_case(sessions)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 lifecycle_uses_one_current_reservation_and_projection_read 准备 reservation 场景数据
            reservation = await ProviderCapReservationService(SqlAlchemyProviderCapRepository(db)).reserve(command)
        # 调用 event.listen 完成 test_lifecycle_uses_one_current_reservation_and_projection_read 此阶段的边界操作
        event.listen(engine.sync_engine, "before_cursor_execute", observe)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 lifecycle_uses_one_current_reservation_and_projection_read 准备 service 场景数据
            service = ProviderCapReservationService(SqlAlchemyProviderCapRepository(db))
            # 为 lifecycle_uses_one_current_reservation_and_projection_read 准备 updated 场景数据
            updated = (
                await service.settle(reservation.id, Decimal(1))
                if operation == "settle"
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else await service.release(reservation.id)
            )
        # 通过 event.remove 维护 test_lifecycle_uses_one_current_reservation_and_projection_read 的阶段集合，使后续成员处理基于最新状态
        event.remove(engine.sync_engine, "before_cursor_execute", observe)
        # Exactly one full current read for each mutable row; the projection ID probe remains nonlocking.
        for table in ("provider_usage_cap_reservations", "provider_usage_cap_projections"):
            # 按此处筛选与映射规则准备 reads，限定后续处理的数据范围
            reads = [
                sql for sql in statements if sql.startswith("select") and f"from {table}" in sql and "for update" in sql
            ]
            # 核对 len、reads 满足 lifecycle_uses_one_current_reservation_and_projection_read 的预期契约
            assert len(reads) == 1, reads
        # 核对 sum、sql、statements 满足 lifecycle_uses_one_current_reservation_and_projection_read 的预期契约
        assert sum("from provider_usage_cap_policy_lines" in sql for sql in statements) == 1
        # 核对 updated.version、reservation.version 满足 lifecycle_uses_one_current_reservation_and_projection_read 的预期契约
        assert updated.version == reservation.version + 1
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 lifecycle_uses_one_current_reservation_and_projection_read 准备 repository 场景数据
            repository = SqlAlchemyProviderCapRepository(db)
            # 为 lifecycle_uses_one_current_reservation_and_projection_read 准备 projection 场景数据
            projection = await repository.projection(command)
            # 核对 projection.inflight_quota_eq 满足 lifecycle_uses_one_current_reservation_and_projection_read 的预期契约
            assert projection.inflight_quota_eq == 0
            # 核对 projection.settled_quota_eq、operation 满足 lifecycle_uses_one_current_reservation_and_projection_read 的预…
            assert projection.settled_quota_eq == (1 if operation == "settle" else 0)
            # An old version must still fail even after its state was delivered directly by the guard.
            with pytest.raises(ProviderCapConflictError, match="version fence"):
                # 等待 repository.save_reservation 完成 test_lifecycle_uses_one_current_reservation_and_projection_read 此阶段…
                await repository.save_reservation(replace(reservation, version=updated.version))
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_lifecycle_uses_one_current_reservation_and_projection_read 结束后继续占用该资源
        await engine.dispose()


async def test_old_identity_map_refreshes_and_repeated_operations_do_not_cache(settlement_schema):
    """A retained ORM row and successive calls must observe the current committed lifecycle."""
    # 为 old_identity_map_refreshes_and_repeated_operations_do_not_cache 准备 engine 场景数据
    engine = _engine(settlement_schema)
    # 为 old_identity_map_refreshes_and_repeated_operations_do_not_cache 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 old_identity_map_refreshes_and_repeated_operations_do_not_cache 准备 command 场景数据
        command = await cap_case(sessions)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 old_identity_map_refreshes_and_repeated_operations_do_not_cache 准备 reservation 场景数据
            reservation = await ProviderCapReservationService(SqlAlchemyProviderCapRepository(db)).reserve(command)
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as stale:
            # 为 old_identity_map_refreshes_and_repeated_operations_do_not_cache 准备 old 场景数据
            old = await stale.get(ProviderUsageCapReservation, reservation.id)
            # 调用 stale.commit 执行其约定操作
            await stale.commit()
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as winner:
                # 等待 ProviderCapReservationService(…).release 完成 test_old_identity_map_refreshes_and_repeated_operation…
                await ProviderCapReservationService(SqlAlchemyProviderCapRepository(winner)).release(reservation.id)
            # 核对 old.status 满足 old_identity_map_refreshes_and_repeated_operations_do_not_cache 的预期契约
            assert old.status == "reserved"
            # Current read must refresh the old row; late settlement must not subtract inflight twice.
            service = ProviderCapReservationService(SqlAlchemyProviderCapRepository(stale))
            # 为 old_identity_map_refreshes_and_repeated_operations_do_not_cache 准备 late 场景数据
            late = await service.settle(reservation.id, Decimal(2))
            # 为 old_identity_map_refreshes_and_repeated_operations_do_not_cache 准备 replay 场景数据
            replay = await service.settle(reservation.id, Decimal(2))
            # 核对 late.status.value、replay.version、late.version 满足 old_identity_map_refreshes_and_repeated_operations_do…
            assert late.status.value == "late_settled" and replay.version == late.version
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 old_identity_map_refreshes_and_repeated_operations_do_not_cache 通过
            with pytest.raises(ProviderCapConflictError, match="changed confirmed"):
                # 等待 service.settle 完成 test_old_identity_map_refreshes_and_repeated_operations_do_not_cache 此阶段的边界操作
                await service.settle(reservation.id, Decimal(3))
            # 调用 stale.commit 执行其约定操作
            await stale.commit()
            # The same repository must perform fresh locking reads after a transaction boundary.
            assert (await service.settle(reservation.id, Decimal(2))).version == late.version
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 old_identity_map_refreshes_and_repeated_operations_do_not_cache 准备 projection 场景数据
            projection = await SqlAlchemyProviderCapRepository(db).projection(command)
            # 核对 projection.inflight_quota_eq、projection.settled_quota_eq 满足 old_identity_map_refreshes_and_repeated_op…
            assert projection.inflight_quota_eq == 0 and projection.settled_quota_eq == 2
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_old_identity_map_refreshes_and_repeated_operations_do_not_cache 结束后继续占用该资源
        await engine.dispose()


@pytest.mark.parametrize("owner_exit", ["commit", "rollback", "cancel"])
@pytest.mark.parametrize("contender_operation", ["settle", "release"])
async def test_contender_waits_for_real_reservation_lock(settlement_schema, owner_exit, contender_operation):
    """A competing lifecycle action waits through commit, rollback and cancellation."""
    # 为 contender_waits_for_real_reservation_lock 准备 engine 场景数据
    engine = _engine(settlement_schema)
    # 为 contender_waits_for_real_reservation_lock 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 contender_waits_for_real_reservation_lock 准备 (locked, release_owner, contender_started) 场景数据
    locked, release_owner, contender_started = asyncio.Event(), asyncio.Event(), asyncio.Event()
    # 为 contender_waits_for_real_reservation_lock 准备 connection_id 场景数据
    connection_id = []

    class RollbackOwner(Exception):
        """Exit the test-owned transaction without committing its speculative settlement."""

    # 定义异步函数 owner，接收 reservation_id
    async def owner(reservation_id):
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 等待 ProviderCapReservationService(…).settle 完成 owner 此阶段的边界操作
                await ProviderCapReservationService(SqlAlchemyProviderCapRepository(db)).settle(
                    reservation_id, Decimal(1)
                )
                # 调用 locked.set 完成 owner 此阶段的边界操作
                locked.set()
                # 等待 release_owner.wait 完成 owner 此阶段的边界操作
                await release_owner.wait()
                # 用 owner_exit 守住此处前置约束，不满足合法路径时立即拒绝继续
                if owner_exit == "rollback":
                    # 终止 owner 此条失败路径，将异常交给调用方决定后续处理
                    raise RollbackOwner()
        # 捕获此处列出的异常，按该分支的规则处理失败
        except RollbackOwner:
            # 此分支无需额外操作，保留合法的空语句体
            pass

    # 定义异步函数 contender，接收 reservation_id
    async def contender(reservation_id):
        # 等待 locked.wait 完成 contender 此阶段的边界操作
        await locked.wait()
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 通过 connection_id.append 维护 contender 的阶段集合，使后续成员处理基于最新状态
            connection_id.append(await db.scalar(text("SELECT CONNECTION_ID()")))
            # 调用 contender_started.set 完成 contender 此阶段的边界操作
            contender_started.set()
            # 为 contender 准备 service 场景数据
            service = ProviderCapReservationService(SqlAlchemyProviderCapRepository(db))
            # 将 contender_operation、service.settle、reservation_id、ser… 交还调用方，作为 contender 的处理结果
            return (
                await service.settle(reservation_id, Decimal(1))
                if contender_operation == "settle"
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else await service.release(reservation_id)
            )

    # 为 contender_waits_for_real_reservation_lock 准备 tasks 场景数据
    tasks = []
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 contender_waits_for_real_reservation_lock 准备 command 场景数据
        command = await cap_case(sessions)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 contender_waits_for_real_reservation_lock 准备 reservation 场景数据
            reservation = await ProviderCapReservationService(SqlAlchemyProviderCapRepository(db)).reserve(command)
        # 为 contender_waits_for_real_reservation_lock 准备 tasks 场景数据
        tasks = [asyncio.create_task(owner(reservation.id)), asyncio.create_task(contender(reservation.id))]
        # 等待 asyncio.wait_for 完成 test_contender_waits_for_real_reservation_lock 此阶段的边界操作
        await asyncio.wait_for(contender_started.wait(), 10)
        # Confirm an actual InnoDB wait, rather than guessing race ordering from a sleep.
        async with engine.connect() as observer, asyncio.timeout(10):
            # 逐轮处理 observer.scalar、text、connection_id，使 test_contender_waits_for_real_reservation_lock 按声明的范围推进
            while not await observer.scalar(
                text(
                    "SELECT COUNT(*) FROM performance_schema.data_lock_waits w "
                    "JOIN performance_schema.threads t ON t.THREAD_ID=w.REQUESTING_THREAD_ID "
                    "WHERE t.PROCESSLIST_ID=:connection"
                ),
                {"connection": connection_id[0]},
            ):
                # 等待 asyncio.sleep 完成 test_contender_waits_for_real_reservation_lock 此阶段的边界操作
                await asyncio.sleep(0.01)
        # 依据 owner_exit 区分处理路径，保证 test_contender_waits_for_real_reservation_lock 只执行适用分支
        if owner_exit == "cancel":
            # 调用 tasks[索引].cancel 完成 test_contender_waits_for_real_reservation_lock 此阶段的边界操作
            tasks[0].cancel()
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 调用 release_owner.set 完成 test_contender_waits_for_real_reservation_lock 此阶段的边界操作
            release_owner.set()
        # 为 contender_waits_for_real_reservation_lock 准备 outcomes 场景数据
        outcomes = await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), 15)
        # 核对 owner_exit、isinstance、asyncio.CancelledError、outcomes 满足 contender_waits_for_real_reservation_lock 的预期契约
        assert isinstance(outcomes[0], asyncio.CancelledError) if owner_exit == "cancel" else outcomes[0] is None
        # 依据 owner_exit、contender_operation 区分处理路径，保证 test_contender_waits_for_real_reservation_lock 只执行适用分支
        if owner_exit == "commit" and contender_operation == "release":
            # 核对 isinstance、ProviderCapConflictError、outcomes 满足 contender_waits_for_real_reservation_lock 的预期契约
            assert isinstance(outcomes[1], ProviderCapConflictError)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对 isinstance、BaseException、outcomes 满足 contender_waits_for_real_reservation_lock 的预期契约
            assert not isinstance(outcomes[1], BaseException), outcomes
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 contender_waits_for_real_reservation_lock 准备 projection 场景数据
            projection = await SqlAlchemyProviderCapRepository(db).projection(command)
            # 为 contender_waits_for_real_reservation_lock 准备 settled 场景数据
            settled = owner_exit == "commit" or contender_operation == "settle"
            # 核对 projection.inflight_quota_eq、projection.settled_quota_eq、int、set… 满足 contender_waits_for_real_reservat…
            assert projection.inflight_quota_eq == 0 and projection.settled_quota_eq == int(settled)
            # 为 contender_waits_for_real_reservation_lock 准备 current 场景数据
            current = await db.get(ProviderUsageCapReservation, reservation.id)
            # 核对 current.version 满足 contender_waits_for_real_reservation_lock 的预期契约
            assert current.version == 2
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Failed assertions cannot leave an owner holding a lock while the fixture drops its schema.
        for task in tasks:
            # 依据 task.done 区分处理路径，保证 test_contender_waits_for_real_reservation_lock 只执行适用分支
            if not task.done():
                # 调用 task.cancel 完成 test_contender_waits_for_real_reservation_lock 此阶段的边界操作
                task.cancel()
        # 等待 asyncio.gather 完成 test_contender_waits_for_real_reservation_lock 此阶段的边界操作
        await asyncio.gather(*tasks, return_exceptions=True)
        # 完成 engine.dispose 的资源收尾，避免 test_contender_waits_for_real_reservation_lock 结束后继续占用该资源
        await engine.dispose()


async def test_default_key_cap_persists_without_policy_and_recovers_late_usage(settlement_schema):
    """Default mode is an explicit persisted budget, never a fabricated policy foreign key."""
    # 为 default_key_cap_persists_without_policy_and_recovers_late_usage 准备 engine 场景数据
    engine = _engine(settlement_schema)
    # 为 default_key_cap_persists_without_policy_and_recovers_late_usage 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 default_key_cap_persists_without_policy_and_recovers_late_usage 准备 original 场景数据
        original = await cap_case(sessions)
        # 为 default_key_cap_persists_without_policy_and_recovers_late_usage 准备 command 场景数据
        command = replace(original, policy=None)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 default_key_cap_persists_without_policy_and_recovers_late_usage 准备 service 场景数据
            service = ProviderCapReservationService(SqlAlchemyProviderCapRepository(db))
            # 为 default_key_cap_persists_without_policy_and_recovers_late_usage 准备 reservation 场景数据
            reservation = await service.reserve(command)
            # 为 default_key_cap_persists_without_policy_and_recovers_late_usage 准备 row 场景数据
            row = await db.get(ProviderUsageCapReservation, reservation.id)
            # 核对 row.policy_mode 满足 default_key_cap_persists_without_policy_and_recovers_late_usage 的预期契约
            assert row.policy_mode == "default_key_quota"
            # 核对 row.policy_id、row.policy_checksum、row.ratio_snapshot 满足 default_key_cap_persists_without_policy_and_re…
            assert row.policy_id is None and row.policy_checksum is None and row.ratio_snapshot == 1
            # 核对 reservation.effective_cap_quota_eq_snapshot、command.cycle_issued… 满足 default_key_cap_persists_without_…
            assert reservation.effective_cap_quota_eq_snapshot == command.cycle_issued_quota_eq
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 default_key_cap_persists_without_policy_and_recovers_late_usage 准备 repository 场景数据
            repository = SqlAlchemyProviderCapRepository(db)
            # 为 default_key_cap_persists_without_policy_and_recovers_late_usage 准备 restored 场景数据
            restored = await repository.reservation(command)
            # 核对 restored.command.policy、restored.command.policy_mode 满足 default_key_cap_persists_without_policy_and_re…
            assert restored.command.policy is None and restored.command.policy_mode == "default_key_quota"
            # 为 default_key_cap_persists_without_policy_and_recovers_late_usage 准备 service 场景数据
            service = ProviderCapReservationService(repository)
            # 核对 Await.id、reservation.id、service.reserve、command 满足 default_key_cap_persists_without_policy_and_recover…
            assert (await service.reserve(command)).id == reservation.id
            # 等待 service.release 完成 test_default_key_cap_persists_without_policy_and_recovers_late_usage 此阶段的边界操作
            await service.release(reservation.id)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 default_key_cap_persists_without_policy_and_recovers_late_usage 准备 repository 场景数据
            repository = SqlAlchemyProviderCapRepository(db)
            # 为 default_key_cap_persists_without_policy_and_recovers_late_usage 准备 late 场景数据
            late = await ProviderCapReservationService(repository).settle(reservation.id, Decimal(3))
            # 核对 late.status.value 满足 default_key_cap_persists_without_policy_and_recovers_late_usage 的预期契约
            assert late.status.value == "late_settled"
            # 为 default_key_cap_persists_without_policy_and_recovers_late_usage 准备 projection 场景数据
            projection = await repository.projection(command)
            # 核对 projection.policy_mode 满足 default_key_cap_persists_without_policy_and_recovers_late_usage 的预期契约
            assert projection.policy_mode == "default_key_quota"
            # 核对 projection.inflight_quota_eq、projection.settled_quota_eq 满足 default_key_cap_persists_without_policy_an…
            assert projection.inflight_quota_eq == 0 and projection.settled_quota_eq == 3
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 default_key_cap_persists_without_policy_and_recovers_late_usage 通过
            with pytest.raises(ProviderCapConflictError, match="snapshot changed"):
                # 等待 ProviderCapReservationService(…).reserve 完成 test_default_key_cap_persists_without_policy_and_recov…
                await ProviderCapReservationService(SqlAlchemyProviderCapRepository(db)).reserve(
                    replace(original, attempt_no=2)
                )
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_default_key_cap_persists_without_policy_and_recovers_late_usage 结束后继续占用该资源
        await engine.dispose()
