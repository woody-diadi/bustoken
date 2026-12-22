"""Close/retry/rollback and late responsibility on an owned InnoDB release schema."""

# Independent sessions retain production locks and transactions; fixtures never use the deployment schema.
import asyncio

# 装配 AsyncIterator 依赖，使 test_quota_cycle_close_mysql 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 Decimal 依赖，使 test_quota_cycle_close_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 pytest 依赖，使 test_quota_cycle_close_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import GovernanceError, QuotaTransactionEventCode

# 复用真实实现 app.domains.governance.cycle_locks，避免在本模块复制其规则
from app.domains.governance.cycle_locks import discover_cycle, lock_cycle_accounts, lock_cycle_rows

# 复用真实实现 app.domains.governance.ledger，避免在本模块复制其规则
from app.domains.governance.ledger import QuotaLedgerService

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaBalanceProjection, QuotaCycle, QuotaReservation, QuotaTransaction

# 复用真实实现 app.domains.governance.repository，避免在本模块复制其规则
from app.domains.governance.repository import SqlAlchemyGovernanceRepository

# 复用真实实现 app.domains.governance.reset_runtime，避免在本模块复制其规则
from app.domains.governance.reset_runtime import close_cycle, create_cycle, process_cycle

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _engine

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema


@pytest.fixture
async def closing_sessions() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Prepare an old cycle with three units of unresolved responsibility."""
    # Each scenario owns its complete schema, including the original credit and usage ledger facts.
    with temporary_acceptance_schema() as schema:
        # 为 closing_sessions 准备 engine 场景数据
        engine = _engine(schema).execution_options(isolation_level="REPEATABLE READ")
        # 为 closing_sessions 准备 sessions 场景数据
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 为 closing_sessions 准备 reservation 场景数据
                reservation = await db.get(QuotaReservation, 7101)
                # 为 closing_sessions 准备 projection 场景数据
                projection = await db.get(QuotaBalanceProjection, 7801)
                # 核对 reservation、projection 满足 closing_sessions 的预期契约
                assert reservation is not None and projection is not None
                # Keep credited/debited history and move three available units into the test's outstanding hold.
                reservation.status = "active"
                # 推进 reservation.authorized_quota_eq 的累计状态，让后续判定包含本轮处理结果
                reservation.authorized_quota_eq += Decimal("3")
                # 为 reservation.remaining_reserved_quota_eq 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
                reservation.remaining_reserved_quota_eq = Decimal("3")
                # 为 projection.reserved_quota_eq 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
                projection.reserved_quota_eq = Decimal("3")
                # 推进 projection.available_quota_eq 的累计状态，让后续判定包含本轮处理结果
                projection.available_quota_eq -= Decimal("3")
            # 向调用方逐项交付 sessions
            yield sessions
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Reap pooled connections before the fixture drops its independently owned schema.
            await engine.dispose()


async def operate(db: AsyncSession, *, worker: bool = False) -> None:
    """Use the same discovery and lock sequence as HTTP close and the cycle worker."""
    # Discovery's read view ends before Account -> Projection -> Policy -> Cycle current reads.
    location = await discover_cycle(db, enterprise_id=1, cycle_id=4201)
    # 回滚事务，撤销尚未提交的数据库变更
    await db.rollback()
    # 为 operate 准备 locked 场景数据
    locked = await lock_cycle_accounts(db, location)
    # 等待 lock_cycle_rows 完成 operate 此阶段的边界操作
    await lock_cycle_rows(db, locked)
    # 等待 IfExp 完成 operate 此阶段的边界操作
    await (process_cycle if worker else close_cycle)(db, 4201, locked=locked)


async def facts(sessions: async_sessionmaker[AsyncSession]) -> tuple:
    """Read monetary state only through an independent committed snapshot."""
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as db:
        # Counts plus amounts expose duplicate credits and rolled-back expiries alike.
        cycle = await db.get(QuotaCycle, 4201)
        # 为 facts 准备 projection 场景数据
        projection = await db.get(QuotaBalanceProjection, 7801)
        # 核对 cycle、projection 满足 facts 的预期契约
        assert cycle is not None and projection is not None
        # 为 facts 准备 count 场景数据
        count = await db.scalar(select(func.count()).select_from(QuotaTransaction))
        # 将 count、cycle.status、cycle.credited_quota_eq、cycle.expi… 交还调用方，作为 facts 的处理结果
        return (
            count,
            cycle.status,
            cycle.credited_quota_eq,
            cycle.expired_quota_eq,
            cycle.reservation_liability_quota_eq,
            cycle.released_after_close_quota_eq,
            projection.available_quota_eq,
            projection.reserved_quota_eq,
        )


@pytest.mark.parametrize("worker", [False, True])
async def test_close_serializes_with_duplicate_close_and_worker(closing_sessions, worker: bool) -> None:
    """A concurrent retry waits for the closing transaction and never issues a second credit."""
    # Hold the first real close open while the second writer attempts its account guard.
    sessions = closing_sessions
    # 为 close_serializes_with_duplicate_close_and_worker 准备 before 场景数据
    before = await facts(sessions)
    # 为 close_serializes_with_duplicate_close_and_worker 准备 started 场景数据
    started = asyncio.Event()
    # 为 close_serializes_with_duplicate_close_and_worker 准备 task 场景数据
    task = None
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as first:
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 operate 完成 test_close_serializes_with_duplicate_close_and_worker 此阶段的边界操作
            await operate(first)

            async def second() -> None:
                """An independent worker/HTTP retry must observe the committed terminal state."""
                # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
                async with sessions() as db:
                    # 调用 started.set 完成 second 此阶段的边界操作
                    started.set()
                    # 等待 operate 完成 second 此阶段的边界操作
                    await operate(db, worker=worker)
                    # 提交事务，使本次数据库变更生效
                    await db.commit()

            # 为 close_serializes_with_duplicate_close_and_worker 准备 task 场景数据
            task = asyncio.create_task(second())
            # 等待 asyncio.wait_for 完成 test_close_serializes_with_duplicate_close_and_worker 此阶段的边界操作
            await asyncio.wait_for(started.wait(), 2)
            # Shield proves blocking without cancelling the database task or weakening lock isolation.
            with pytest.raises(TimeoutError):
                # 等待 asyncio.wait_for 完成 test_close_serializes_with_duplicate_close_and_worker 此阶段的边界操作
                await asyncio.wait_for(asyncio.shield(task), 0.1)
            # 调用 first.commit 执行其约定操作
            await first.commit()
            # 等待 asyncio.wait_for 完成 test_close_serializes_with_duplicate_close_and_worker 此阶段的边界操作
            await asyncio.wait_for(task, 5)
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # A failed assertion cannot leave a second session waiting on the fixture's account lock.
            await first.rollback()
            # 依据 task 区分处理路径，保证 test_close_serializes_with_duplicate_close_and_worker 只执行适用分支
            if task is not None:
                # 等待 asyncio.wait_for 完成 test_close_serializes_with_duplicate_close_and_worker 此阶段的边界操作
                await asyncio.wait_for(task, 5)
    # 为 close_serializes_with_duplicate_close_and_worker 准备 after 场景数据
    after = await facts(sessions)
    # 核对 after、Decimal、before 满足 close_serializes_with_duplicate_close_and_worker 的预期契约
    assert after == (
        before[0] + 1,
        "closed_with_pending_liability",
        Decimal("20"),
        Decimal("16"),
        Decimal("3"),
        Decimal("0"),
        Decimal("0"),
        Decimal("3"),
    )


async def test_close_rollback_preserves_every_financial_effect(closing_sessions) -> None:
    """An error after all close SQL rolls back state, counters, ledger and available balance together."""
    # The real ledger has already written before the injected caller failure.
    before = await facts(closing_sessions)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 close_rollback_preserves_every_financial_effect 通过
    with pytest.raises(RuntimeError, match="after close"):
        # 将数据库操作限定在 closing_sessions() 的生命周期内，由上下文完成退出处理
        async with closing_sessions() as db:
            # 等待 operate 完成 test_close_rollback_preserves_every_financial_effect 此阶段的边界操作
            await operate(db)
            # 终止 test_close_rollback_preserves_every_financial_effect 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("after close")
    # 核对 before、facts、closing_sessions 满足 close_rollback_preserves_every_financial_effect 的预期契约
    assert await facts(closing_sessions) == before
    # The unchanged cycle remains safely retryable after rollback.
    async with closing_sessions() as db:
        # 等待 operate 完成 test_close_rollback_preserves_every_financial_effect 此阶段的边界操作
        await operate(db)
        # 提交事务，使本次数据库变更生效
        await db.commit()
    # 核对 facts、closing_sessions 满足 close_rollback_preserves_every_financial_effect 的预期契约
    assert (await facts(closing_sessions))[1] == "closed_with_pending_liability"


async def test_unknown_hold_survives_close_and_late_release_expires_once(closing_sessions) -> None:
    """Closing cannot release unknown usage; its later confirmed release belongs only to the old cycle."""
    # 将数据库操作限定在 closing_sessions() 的生命周期内，由上下文完成退出处理
    async with closing_sessions() as db:
        # 等待 operate 完成 test_unknown_hold_survives_close_and_late_release_expires_once 此阶段的边界操作
        await operate(db)
        # 提交事务，使本次数据库变更生效
        await db.commit()
    # 为 unknown_hold_survives_close_and_late_release_expires_once 准备 before 场景数据
    before = await facts(closing_sessions)
    # Existing unresolved-usage refusal remains in force even after administrative closure.
    async with closing_sessions() as db:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 unknown_hold_survives_close_and_late_release_expires_once 通过
        with pytest.raises(GovernanceError, match="upstream usage"):
            # 等待 QuotaLedgerService(…).release_reservation 完成 test_unknown_hold_survives_close_and_late_release_expires…
            await QuotaLedgerService(SqlAlchemyGovernanceRepository(db)).release_reservation(
                enterprise_id=1,
                reservation_id=7101,
                reason="confirmed_no_usage",
                unknown_liability=True,
            )
        # 回滚事务，撤销尚未提交的数据库变更
        await db.rollback()
    # 核对 before、facts、closing_sessions 满足 unknown_hold_survives_close_and_late_release_expires_once 的预期契约
    assert await facts(closing_sessions) == before
    # 逐轮处理 range，使 test_unknown_hold_survives_close_and_late_release_expires_once 按声明的范围推进
    for _ in range(2):
        # 将数据库操作限定在 closing_sessions() 的生命周期内，由上下文完成退出处理
        async with closing_sessions() as db:
            # Account-first matches the production settlement caller and prevents a reservation/account inversion.
            repository = SqlAlchemyGovernanceRepository(db)
            # 等待 repository.accounts 完成 test_unknown_hold_survives_close_and_late_release_expires_once 此阶段的边界操作
            await repository.accounts(1, [4005], lock=True)
            # 等待 QuotaLedgerService(…).release_reservation 完成 test_unknown_hold_survives_close_and_late_release_expires…
            await QuotaLedgerService(repository).release_reservation(
                enterprise_id=1,
                reservation_id=7101,
                reason="confirmed_no_usage",
            )
            # 提交事务，使本次数据库变更生效
            await db.commit()
    # 为 unknown_hold_survives_close_and_late_release_expires_once 准备 after 场景数据
    after = await facts(closing_sessions)
    # 核对 after、Decimal、before 满足 unknown_hold_survives_close_and_late_release_expires_once 的预期契约
    assert after == (
        before[0] + 1,
        "closed",
        Decimal("20"),
        Decimal("19"),
        Decimal("0"),
        Decimal("3"),
        Decimal("0"),
        Decimal("0"),
    )


async def test_old_close_and_late_release_preserve_new_cycle_credit(closing_sessions) -> None:
    """Real opening/funding after closure must not be expired by an old close retry or its late release."""
    # The acceptance fixture's parent has zero available funds; fund its real hierarchy through the ledger first.
    async with closing_sessions.begin() as db:
        # 为 old_close_and_late_release_preserve_new_cycle_credit 准备 ledger 场景数据
        ledger = QuotaLedgerService(SqlAlchemyGovernanceRepository(db))
        # 逐轮处理 此处限定的输入，使 test_old_close_and_late_release_preserve_new_cycle_credit 按声明的范围推进
        for source, target in ((None, 4001), (4001, 4002), (4002, 4003), (4003, 4004)):
            # 等待 ledger.post_transaction 完成 test_old_close_and_late_release_preserve_new_cycle_credit 此阶段的边界操作
            await ledger.post_transaction(
                enterprise_id=1,
                transaction_type="period_credit" if source is None else "allocation",
                event_code=(
                    QuotaTransactionEventCode.QUOTA_CYCLE_CREDIT
                    if source is None
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else QuotaTransactionEventCode.QUOTA_CYCLE_ALLOCATION
                ),
                quota_eq_amount=Decimal("20"),
                idempotency_key=f"next-cycle-fixture:{target}",
                source_quota_account_id=source,
                target_quota_account_id=target,
            )
    # Run both state transitions using production locks and ledger writes, not fabricated projection balances.
    async with closing_sessions() as db:
        # 等待 operate 完成 test_old_close_and_late_release_preserve_new_cycle_credit 此阶段的边界操作
        await operate(db)
        # 提交事务，使本次数据库变更生效
        await db.commit()
    # 将数据库操作限定在 closing_sessions() 的生命周期内，由上下文完成退出处理
    async with closing_sessions() as db:
        # 为 old_close_and_late_release_preserve_new_cycle_credit 准备 location 场景数据
        location = await discover_cycle(db, enterprise_id=1, cycle_id=4201)
        # 回滚事务，撤销尚未提交的数据库变更
        await db.rollback()
        # 为 old_close_and_late_release_preserve_new_cycle_credit 准备 locked 场景数据
        locked = await lock_cycle_accounts(db, location)
        # 等待 lock_cycle_rows 完成 test_old_close_and_late_release_preserve_new_cycle_credit 此阶段的边界操作
        await lock_cycle_rows(db, locked)
        # 为 old_close_and_late_release_preserve_new_cycle_credit 准备 next_cycle 场景数据
        next_cycle = await create_cycle(
            db, enterprise_id=1, policy_id=locked.policy.id, locked=locked, at=locked.cycles[4201].period_end
        )
        # 核对 next_cycle.id 满足 old_close_and_late_release_preserve_new_cycle_credit 的预期契约
        assert next_cycle.id != 4201
        # 核对 process_cycle、db、next_cycle.id、locked 满足 old_close_and_late_release_preserve_new_cycle_credit 的预期契约
        assert await process_cycle(db, next_cycle.id, locked=locked), next_cycle.error_code
        # 为 old_close_and_late_release_preserve_new_cycle_credit 准备 next_id 场景数据
        next_id = next_cycle.id
        # 提交事务，使本次数据库变更生效
        await db.commit()
    # 为 old_close_and_late_release_preserve_new_cycle_credit 准备 before 场景数据
    before = await facts(closing_sessions)
    # 核对 before 满足 old_close_and_late_release_preserve_new_cycle_credit 的预期契约
    assert before[6] > 0
    # 逐轮处理 range，使 test_old_close_and_late_release_preserve_new_cycle_credit 按声明的范围推进
    for _ in range(2):
        # 将数据库操作限定在 closing_sessions() 的生命周期内，由上下文完成退出处理
        async with closing_sessions() as db:
            # Duplicate old close must return before touching the new period's available funds.
            await operate(db)
            # 为 old_close_and_late_release_preserve_new_cycle_credit 准备 repository 场景数据
            repository = SqlAlchemyGovernanceRepository(db)
            # 等待 QuotaLedgerService(…).release_reservation 完成 test_old_close_and_late_release_preserve_new_cycle_credit…
            await QuotaLedgerService(repository).release_reservation(
                enterprise_id=1, reservation_id=7101, reason="confirmed_no_usage"
            )
            # 提交事务，使本次数据库变更生效
            await db.commit()
    # 为 old_close_and_late_release_preserve_new_cycle_credit 准备 after 场景数据
    after = await facts(closing_sessions)
    # 核对 after 满足 old_close_and_late_release_preserve_new_cycle_credit 的预期契约
    assert after[1] == "closed" and after[4] == 0 and after[7] == 0
    # 核对 after、before、Decimal 满足 old_close_and_late_release_preserve_new_cycle_credit 的预期契约
    assert after[6] == before[6] and after[3] == before[3] + Decimal("3")
    # 将数据库操作限定在 closing_sessions() 的生命周期内，由上下文完成退出处理
    async with closing_sessions() as db:
        # Only the new cycle owns the new credit; the old cycle's lifetime credit stays exactly twenty.
        current = await db.get(QuotaCycle, next_id)
        # 核对 current.status、current.credited_quota_eq、before 满足 old_close_and_late_release_preserve_new_cycle_credit 的预…
        assert current.status == "active" and current.credited_quota_eq == before[6]
        # 核对 after、Decimal 满足 old_close_and_late_release_preserve_new_cycle_credit 的预期契约
        assert after[2] == Decimal("20")
