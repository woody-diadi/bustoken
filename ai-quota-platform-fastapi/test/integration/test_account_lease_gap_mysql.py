"""Real RR lease-acquisition races against an owned release-schema fixture."""

# Exercise real SQL locking; the atomic slot double isolates the independent Redis contract.
import asyncio

# 装配 replace 依赖，使 test_account_lease_gap_mysql 使用标准接口完成其职责
from dataclasses import replace

# 装配 timedelta 依赖，使 test_account_lease_gap_mysql 使用标准接口完成其职责
from datetime import timedelta

# 装配 Any 依赖，使 test_account_lease_gap_mysql 使用标准接口完成其职责
from typing import Any

# 装配 uuid4 依赖，使 test_account_lease_gap_mysql 使用标准接口完成其职责
from uuid import uuid4

# 装配 pytest 依赖，使 test_account_lease_gap_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import delete, func, select, text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountLease

# 复用真实实现 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.contracts import AccountLeaseConflictError, AcquireAccountLeaseCommand

# 复用真实实现 app.domains.supply.scheduler_runtime.fakes，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.fakes import FakeAtomicAccountSlotBackend

# 复用真实实现 app.domains.supply.scheduler_runtime.leases，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.leases import AccountLeaseManager, SqlAlchemyAccountLeaseRepository

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import NOW, _engine

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import settlement_schema as settlement_schema


# The fixture creates and destroys only a random test schema on the selected owned instance.
pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


def command() -> AcquireAccountLeaseCommand:
    """Give each contender a unique attempt on the same legal provider account."""
    # Existing acceptance seed owns enterprise 1 and provider account 3101.
    return AcquireAccountLeaseCommand(
        1, "enterprise:1", 3101, uuid4().hex, 1, uuid4().hex, 100, NOW, NOW + timedelta(minutes=2)
    )


@pytest.mark.parametrize("boundary", ["recovery", "attempt"])
async def test_parallel_first_acquisitions_without_gap_deadlock(settlement_schema: str, boundary: str) -> None:
    """Concurrent empty recovery/attempt reads must not block each other's first INSERT."""
    # Empty only the owned fixture's audit rows, ensuring deterministic absent-key intervals.
    engine = _engine(settlement_schema)
    # 为 parallel_first_acquisitions_without_gap_deadlock 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 parallel_first_acquisitions_without_gap_deadlock 准备 barrier 场景数据
    barrier = asyncio.Barrier(4)
    # 为 parallel_first_acquisitions_without_gap_deadlock 准备 backend 场景数据
    backend = FakeAtomicAccountSlotBackend()

    class SynchronizedRepository(SqlAlchemyAccountLeaseRepository):
        """Synchronize genuine SQL reads without injecting artificial database errors."""

        async def recover_expired_leases(self, **kwargs: Any) -> Any:
            """Let every contender complete the real recovery scan before insertion."""
            # Existing rows remain governed by the production current-read and CAS implementation.
            result = await super().recover_expired_leases(**kwargs)
            # 依据 boundary 区分处理路径，保证 recover_expired_leases 只执行适用分支
            if boundary == "recovery":
                # 等待 asyncio.wait_for 完成 recover_expired_leases 此阶段的边界操作
                await asyncio.wait_for(barrier.wait(), 10)
            # 将 result 交还调用方，作为 recover_expired_leases 的处理结果
            return result

        async def get_attempt_lease(self, **kwargs: Any) -> Any:
            """Align the missing-attempt probe across independent requests."""
            # Recovery synchronization is disabled in this variant to isolate the unique-key probe.
            result = await super().get_attempt_lease(**kwargs)
            # 依据 result、boundary 区分处理路径，保证 get_attempt_lease 只执行适用分支
            if result is None and boundary == "attempt":
                # 等待 asyncio.wait_for 完成 get_attempt_lease 此阶段的边界操作
                await asyncio.wait_for(barrier.wait(), 10)
            # 将 result 交还调用方，作为 get_attempt_lease 的处理结果
            return result

    async def acquire_one() -> Any:
        """Commit one acquisition with no retry or isolation-level override."""
        # The actual server default must be RR; silently relaxing it would conceal the defect.
        async with sessions.begin() as db:
            # 核对 db.scalar、text 满足 acquire_one 的预期契约
            assert await db.scalar(text("SELECT @@transaction_isolation")) == "REPEATABLE-READ"
            # 将 AccountLeaseManager(…).acquire、command、AccountLeaseMa… 交还调用方，作为 acquire_one 的处理结果
            return await AccountLeaseManager(SynchronizedRepository(db), slot_backend=backend).acquire(command())

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Deletion remains strictly inside the random schema supplied by the shared fixture.
        async with sessions.begin() as db:
            # 等待 db.execute 完成 test_parallel_first_acquisitions_without_gap_deadlock 此阶段的边界操作
            await db.execute(delete(AccountLease))
        # 保留 results 的实际执行结果，供 parallel_first_acquisitions_without_gap_deadlock 核对行为
        results = await asyncio.wait_for(asyncio.gather(*(acquire_one() for _ in range(4)), return_exceptions=True), 20)
        # 核对 all、result、results、isinstance、BaseException 满足 parallel_first_acquisitions_without_gap_deadlock 的预期契约
        assert all(not isinstance(result, BaseException) for result in results), results
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 核对 db.scalar、select(…).select_from、AccountLease、select、func.count 满足 parallel_first_acquisitions_without_…
            assert await db.scalar(select(func.count()).select_from(AccountLease)) == 4
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Always dispose the owned test pool, including an expected baseline deadlock failure.
        await engine.dispose()


async def test_old_rr_snapshot_replays_once_and_rejects_changed_facts(settlement_schema: str) -> None:
    """A duplicate invisible to an old snapshot still resolves through the current committed row."""
    # Keep the stale reader open before another transaction inserts the audit fact.
    engine = _engine(settlement_schema)
    # 为 old_rr_snapshot_replays_once_and_rejects_changed_facts 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 old_rr_snapshot_replays_once_and_rejects_changed_facts 准备 backend 场景数据
    backend = FakeAtomicAccountSlotBackend()
    # 为 old_rr_snapshot_replays_once_and_rejects_changed_facts 准备 item 场景数据
    item = command()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as stale:
            # 等待 stale.execute 完成 test_old_rr_snapshot_replays_once_and_rejects_changed_facts 此阶段的边界操作
            await stale.execute(select(AccountLease.id))
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as writer:
                # 为 old_rr_snapshot_replays_once_and_rejects_changed_facts 准备 first 场景数据
                first = await AccountLeaseManager(
                    SqlAlchemyAccountLeaseRepository(writer), slot_backend=backend
                ).acquire(item)
            # 为 old_rr_snapshot_replays_once_and_rejects_changed_facts 准备 manager 场景数据
            manager = AccountLeaseManager(SqlAlchemyAccountLeaseRepository(stale), slot_backend=backend)
            # 为 old_rr_snapshot_replays_once_and_rejects_changed_facts 准备 replay 场景数据
            replay = await manager.acquire(item)
            # 核对 replay.replayed、replay.record.id、first.record.id 满足 old_rr_snapshot_replays_once_and_rejects_changed_f…
            assert replay.replayed and replay.record.id == first.record.id
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 old_rr_snapshot_replays_once_and_rejects_changed_facts 通过
            with pytest.raises(AccountLeaseConflictError):
                # 等待 manager.acquire 完成 test_old_rr_snapshot_replays_once_and_rejects_changed_facts 此阶段的边界操作
                await manager.acquire(replace(item, expires_at=item.expires_at + timedelta(seconds=1)))
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 核对 db.scalar、select(…).select_from(…).where、AccountLease.lease_id、i… 满足 old_rr_snapshot_replays_once_and_…
            assert (
                await db.scalar(
                    select(func.count()).select_from(AccountLease).where(AccountLease.lease_id == item.lease_id)
                )
                == 1
            )
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # No test connection survives into another workload or the deployment database.
        await engine.dispose()


async def test_competing_expired_recovery_rechecks_current_release(settlement_schema: str) -> None:
    """Two stale candidate scans must release an expired audit row only once."""
    # Align nonlocking scans, then let genuine primary-key locking serialize the actual transition.
    engine = _engine(settlement_schema)
    # 为 competing_expired_recovery_rechecks_current_release 准备 barrier 场景数据
    barrier = asyncio.Barrier(2)

    class CandidateSession(AsyncSession):
        """Hold each completed candidate result until the other session has the same old view."""

        async def execute(self, statement: Any, *args: Any, **kwargs: Any) -> Any:
            """Synchronize one genuine candidate SELECT without altering its result."""
            # Current locking reads and later CAS statements continue normally.
            result = await super().execute(statement, *args, **kwargs)
            # 依据 getattr、statement、statement._for_update_arg、str、self.info.get 区分处理路径，保证 execute 只执行适用分支
            if (
                getattr(statement, "is_select", False)
                and statement._for_update_arg is None
                and "account_leases" in str(statement)
                and not self.info.get("candidate_synchronized")
            ):
                # 为 execute 准备 self.info['candidate_synchronized'] 场景数据
                self.info["candidate_synchronized"] = True
                # 等待 asyncio.wait_for 完成 execute 此阶段的边界操作
                await asyncio.wait_for(barrier.wait(), 10)
            # 将 result 交还调用方，作为 execute 的处理结果
            return result

    # 为 competing_expired_recovery_rechecks_current_release 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 competing_expired_recovery_rechecks_current_release 准备 competing 场景数据
    competing = async_sessionmaker(engine, class_=CandidateSession, expire_on_commit=False)
    # 为 competing_expired_recovery_rechecks_current_release 准备 expired 场景数据
    expired = replace(command(), now=NOW - timedelta(minutes=3), expires_at=NOW - timedelta(minutes=1))

    async def recover() -> Any:
        """Commit only the rows this worker actually advanced through the release fence."""
        # Duplicate candidates are expected; duplicate release transitions are not.
        async with competing.begin() as db:
            # 将 SqlAlchemyAccountLeaseRepository(…).recover_expir…、ex… 交还调用方，作为 recover 的处理结果
            return await SqlAlchemyAccountLeaseRepository(db).recover_expired_leases(
                scope_key=expired.scope_key, account_id=expired.account_id, now=NOW
            )

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Isolate this recovery set from all previous acquisition cases in the owned schema.
        async with sessions.begin() as db:
            # 等待 db.execute 完成 test_competing_expired_recovery_rechecks_current_release 此阶段的边界操作
            await db.execute(delete(AccountLease))
            # 为 competing_expired_recovery_rechecks_current_release 准备 row 场景数据
            row = await SqlAlchemyAccountLeaseRepository(db).insert_lease(expired)
        # 保留 results 的实际执行结果，供 competing_expired_recovery_rechecks_current_release 核对行为
        results = await asyncio.wait_for(asyncio.gather(recover(), recover()), 20)
        # 核对 sum、len、result、results 满足 competing_expired_recovery_rechecks_current_release 的预期契约
        assert sum(len(result) for result in results) == 1
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 保留 actual 的实际执行结果，供 competing_expired_recovery_rechecks_current_release 核对行为
            actual = await db.get(AccountLease, row.id)
            # 核对 actual.version、actual.released_at、NOW.replace 满足 competing_expired_recovery_rechecks_current_release 的…
            assert actual.version == 2 and actual.released_at == NOW.replace(tzinfo=None)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Test completion always closes its owned pool, including failed lock assertions.
        await engine.dispose()
