"""Real MySQL RR settlement races, isolated in the release-schema test fixture."""

# Reuse legal fixture identities and real ledger methods; never connect to the deployment schema.
import asyncio

# 装配 timedelta 依赖，使 test_gateway_settlement_gap_mysql 使用标准接口完成其职责
from datetime import timedelta

# 装配 Decimal 依赖，使 test_gateway_settlement_gap_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any 依赖，使 test_gateway_settlement_gap_mysql 使用标准接口完成其职责
from typing import Any

# 装配 uuid4 依赖，使 test_gateway_settlement_gap_mysql 使用标准接口完成其职责
from uuid import uuid4

# 装配 pytest 依赖，使 test_gateway_settlement_gap_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import GovernanceError, ReservationAuthorization, SettlementInstruction

# 复用真实实现 app.domains.governance.ledger，避免在本模块复制其规则
from app.domains.governance.ledger import QuotaLedgerService

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import (
    AccessKey,
    QuotaAccount,
    QuotaBalanceProjection,
    QuotaReservation,
    QuotaTransaction,
)

# 复用真实实现 app.domains.governance.repository，避免在本模块复制其规则
from app.domains.governance.repository import SqlAlchemyGovernanceRepository

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import NOW, _engine

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import clone

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import settlement_schema as settlement_schema


# These tests require a disposable real MySQL schema, including its unique constraints and RR locks.
pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


async def authorization_case(sessions: Any) -> ReservationAuthorization:
    """Provide a new request with exactly one available unit on its independent employee account."""
    # Reuse valid account/key bindings, retaining only one free unit to cover stale-snapshot insufficient balance.
    _instruction, account_id = await fixture_case(sessions)
    # 为 authorization_case 准备 identity 场景数据
    identity = "admit-gap-" + uuid4().hex
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as db:
        # 为 authorization_case 准备 account 场景数据
        account = await db.get(QuotaAccount, account_id)
        # 为 authorization_case 准备 projection 场景数据
        projection = await SqlAlchemyGovernanceRepository(db).projection(1, account_id)
        # 为 authorization_case 准备 (projection.credited_quota_eq, projection.available_qu… 场景数据
        projection.credited_quota_eq, projection.available_quota_eq = Decimal(2), Decimal(1)
        # 为 authorization_case 准备 request 场景数据
        request = clone(
            await db.get(GatewayRequest, 7001),
            request_id=identity,
            client_idempotency_key=identity,
            access_key_id=account.access_key_id,
            quota_account_id=account_id,
        )
        # 通过 db.add 维护 authorization_case 的阶段集合，使后续成员处理基于最新状态
        db.add(request)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 将 ReservationAuthorization、identity、account_id、account.… 交还调用方，作为 authorization_case 的处理结果
        return ReservationAuthorization(
            enterprise_id=1,
            request_id=identity,
            attempt_no=1,
            quota_account_id=account_id,
            access_key_id=account.access_key_id,
            estimated_quota_eq=Decimal(1),
            pricing_rule_id=20601,
            pricing_rule_checksum="0" * 64,
            provider_id=1001,
            provider_account_id=3101,
            provider_model_id=11001,
            requested_collection_id=10001,
            service_tier="default",
            estimate_snapshot={},
            max_billable_attempts=1,
            expires_at=NOW + timedelta(minutes=10),
            quota_cycle_id=4201,
        )


async def test_independent_accounts_authorize_without_absent_attempt_gap_deadlocks(settlement_schema: str) -> None:
    """First-time reservation INSERTs must not inherit mutually blocking absent-identity gaps."""
    # All four employees miss their new attempt identity before any contender inserts.
    engine = _engine(settlement_schema)
    # 为 independent_accounts_authorize_without_absent_attempt_gap_deadlocks 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 independent_accounts_authorize_without_absent_attempt_gap_deadlocks 准备 barrier 场景数据
    barrier = asyncio.Barrier(4)

    class SynchronizedRepository(SqlAlchemyGovernanceRepository):
        """Synchronize the actual SQL reservation lookup without injecting any database exception."""

        async def reservation_by_request(
            self, enterprise_id: int, request_id: str, attempt_no: int, *, lock: bool = False
        ) -> Any:
            """Retain the real lookup and stop each independent miss at the same boundary."""
            # This reproduces the deployment deadlock's shared gap followed by concurrent insertion.
            result = await super().reservation_by_request(enterprise_id, request_id, attempt_no, lock=lock)
            # 依据 result 区分处理路径，保证 reservation_by_request 只执行适用分支
            if result is None:
                # 等待 asyncio.wait_for 完成 reservation_by_request 此阶段的边界操作
                await asyncio.wait_for(barrier.wait(), 10)
            # 将 result 交还调用方，作为 reservation_by_request 的处理结果
            return result

    async def authorize(command: ReservationAuthorization) -> None:
        """Commit one newly authorized employee attempt without a deadlock retry."""
        # Each worker retains the production balance and reservation constraints.
        async with sessions.begin() as db:
            # 等待 QuotaLedgerService(…).create_reservation 完成 authorize 此阶段的边界操作
            await QuotaLedgerService(SynchronizedRepository(db)).create_reservation(command)

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 按此处筛选与映射规则准备 commands，限定后续处理的数据范围
        commands = [await authorization_case(sessions) for _ in range(4)]
        # 等待 asyncio.wait_for 完成 test_independent_accounts_authorize_without_absent_attempt_gap_deadlocks 此阶段的边界操作
        await asyncio.wait_for(asyncio.gather(*(authorize(command) for command in commands)), 30)
        # A single authorization consumes exactly the one previously available unit.
        async with sessions() as db:
            # 逐轮处理 commands，使 test_independent_accounts_authorize_without_absent_attempt_gap_deadlocks 按声明的范围推进
            for command in commands:
                # 为 independent_accounts_authorize_without_absent_attempt_gap_deadlocks 准备 projection 场景数据
                projection = await SqlAlchemyGovernanceRepository(db).projection(1, command.quota_account_id)
                # 核对 projection.available_quota_eq、projection.reserved_quota_eq 满足 independent_accounts_authorize_witho…
                assert projection.available_quota_eq == 0 and projection.reserved_quota_eq == 2
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Fixture ownership cleans only its private schema.
        await engine.dispose()


async def test_authorization_replay_with_old_rr_snapshot_and_no_remaining_balance(settlement_schema: str) -> None:
    """A stale read view must not turn an already successful authorization into quota_insufficient."""
    # The replay starts before the winner commits and preloads the mutable projection.
    engine = _engine(settlement_schema)
    # 为 authorization_replay_with_old_rr_snapshot_and_no_remaining_balance 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 authorization_replay_with_old_rr_snapshot_and_no_remaining_balance 准备 command 场景数据
        command = await authorization_case(sessions)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as stale:
            # 为 authorization_replay_with_old_rr_snapshot_and_no_remaining_balance 准备 repository 场景数据
            repository = SqlAlchemyGovernanceRepository(stale)
            # 等待 repository.projection 完成 test_authorization_replay_with_old_rr_snapshot_and_no_remaining_balance 此阶段的边…
            await repository.projection(1, command.quota_account_id)
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as winner:
                # 为 authorization_replay_with_old_rr_snapshot_and_no_remaining_balance 准备 first 场景数据
                first = await QuotaLedgerService(SqlAlchemyGovernanceRepository(winner)).create_reservation(command)
                # 为 authorization_replay_with_old_rr_snapshot_and_no_remaining_balance 准备 identity 场景数据
                identity = first.id
            # Unique-identity recovery must succeed even though the winner has used all remaining capacity.
            replay = await QuotaLedgerService(repository).create_reservation(command)
            # 核对 replay.id、identity 满足 authorization_replay_with_old_rr_snapshot_and_no_remaining_balance 的预期契约
            assert replay.id == identity
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 authorization_replay_with_old_rr_snapshot_and_no_remaining_balance 准备 projection 场景数据
            projection = await SqlAlchemyGovernanceRepository(db).projection(1, command.quota_account_id)
            # 核对 projection.available_quota_eq、projection.reserved_quota_eq 满足 authorization_replay_with_old_rr_snapsho…
            assert projection.available_quota_eq == 0 and projection.reserved_quota_eq == 2
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Release all private test connections on success and failure.
        await engine.dispose()


async def fixture_case(sessions: Any) -> tuple[SettlementInstruction, int]:
    """Clone a legally related request/usage chain with its own key and funded projection."""
    # Each participant owns separate account rows, matching independent employee traffic.
    identity = "gap-" + uuid4().hex
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as db:
        # 为 fixture_case 准备 key 场景数据
        key = clone(await db.get(AccessKey, 40), name=identity)
        # 通过 db.add 维护 fixture_case 的阶段集合，使后续成员处理基于最新状态
        db.add(key)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 为 fixture_case 准备 account 场景数据
        account = clone(
            await db.get(QuotaAccount, 4005), code=identity, subject_key=f"access_key:{key.id}", access_key_id=key.id
        )
        # 通过 db.add 维护 fixture_case 的阶段集合，使后续成员处理基于最新状态
        db.add(account)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # Initial projection amounts deliberately represent one already-authorized unit of this private fixture.
        projection = QuotaBalanceProjection(
            enterprise_id=1,
            quota_account_id=account.id,
            credited_quota_eq=Decimal(100),
            debited_quota_eq=Decimal(0),
            reserved_quota_eq=Decimal(1),
            available_quota_eq=Decimal(99),
            overdrawn=False,
        )
        # 为 fixture_case 准备 request 场景数据
        request = clone(
            await db.get(GatewayRequest, 7001),
            request_id=identity,
            client_idempotency_key=identity,
            access_key_id=key.id,
            quota_account_id=account.id,
        )
        # 调用 db.add_all 完成 fixture_case 此阶段的边界操作
        db.add_all([projection, request])
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 为 fixture_case 准备 reservation 场景数据
        reservation = clone(
            await db.get(QuotaReservation, 7101),
            request_id=identity,
            access_key_id=key.id,
            quota_account_id=account.id,
            status="active",
            estimated_quota_eq=Decimal(1),
            authorized_quota_eq=Decimal(1),
            settled_quota_eq=Decimal(0),
            remaining_reserved_quota_eq=Decimal(1),
            released_unused_quota_eq=Decimal(0),
            overrun_quota_eq=Decimal(0),
            released_at=None,
            settled_at=None,
            release_reason=None,
        )
        # 通过 db.add 维护 fixture_case 的阶段集合，使后续成员处理基于最新状态
        db.add(reservation)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 为 fixture_case 准备 attempt 场景数据
        attempt = clone(
            await db.get(ProviderAttempt, 7002),
            request_id=identity,
            quota_reservation_id=reservation.id,
            upstream_idempotency_key=identity,
            # The cloned attempt now owns a reservation, requiring the complete pricing reference bundle.
            pricing_snapshot={},
            quota_eq_pricing_rule_id=20601,
            pricing_rule_checksum="0" * 64,
            estimated_quota_eq=Decimal(1),
        )
        # 通过 db.add 维护 fixture_case 的阶段集合，使后续成员处理基于最新状态
        db.add(attempt)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 为 fixture_case 准备 usage 场景数据
        usage = clone(
            await db.get(UsageRecord, 7401),
            request_id=identity,
            access_key_id=key.id,
            provider_attempt_id=attempt.id,
            quota_reservation_id=reservation.id,
            fact_key=identity,
            quota_eq_amount=Decimal(1),
        )
        # 通过 db.add 维护 fixture_case 的阶段集合，使后续成员处理基于最新状态
        db.add(usage)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 将 account.id、SettlementInstruction、reservation.id、usage… 交还调用方，作为 fixture_case 的处理结果
        return SettlementInstruction(
            reservation_id=reservation.id,
            usage_record_id=usage.id,
            quota_eq_amount=Decimal(1),
            final_attempt=True,
            occurred_at=NOW,
        ), account.id


async def test_independent_accounts_settle_without_absent_key_gap_deadlocks(settlement_schema: str) -> None:
    """Synchronize missing-key reads so the original locking implementation deadlocks deterministically."""
    # An actual MySQL queue with at least four connections runs simultaneous independent transactions.
    engine = _engine(settlement_schema)
    # 为 independent_accounts_settle_without_absent_key_gap_deadlocks 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 independent_accounts_settle_without_absent_key_gap_deadlocks 准备 barrier 场景数据
    barrier = asyncio.Barrier(4)

    class SynchronizedRepository(SqlAlchemyGovernanceRepository):
        """Hold all participants immediately after their transaction-identity miss."""

        async def transaction_by_key(self, enterprise_id: int, idempotency_key: str, *, lock: bool = False) -> Any:
            """Retain real SQL lookup and synchronize only the first absent settlement identity."""
            # The barrier amplifies the exact cross-index gap-lock race without faking database errors.
            result = await super().transaction_by_key(enterprise_id, idempotency_key, lock=lock)
            # 依据 result、idempotency_key.startswith 区分处理路径，保证 transaction_by_key 只执行适用分支
            if result is None and idempotency_key.startswith("usage-settlement:"):
                # 等待 asyncio.wait_for 完成 transaction_by_key 此阶段的边界操作
                await asyncio.wait_for(barrier.wait(), 10)
            # 将 result 交还调用方，作为 transaction_by_key 的处理结果
            return result

    async def settle_one(instruction: SettlementInstruction) -> None:
        """Commit one independent employee settlement with real constraints enabled."""
        # No deadlock retry is allowed; any 1213 fails the regression.
        async with sessions.begin() as db:
            # 等待 QuotaLedgerService(…).settle 完成 settle_one 此阶段的边界操作
            await QuotaLedgerService(SynchronizedRepository(db)).settle(1, instruction)

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 按此处筛选与映射规则准备 cases，限定后续处理的数据范围
        cases = [await fixture_case(sessions) for _ in range(4)]
        # 等待 asyncio.wait_for 完成 test_independent_accounts_settle_without_absent_key_gap_deadlocks 此阶段的边界操作
        await asyncio.wait_for(asyncio.gather(*(settle_one(case[0]) for case in cases)), 30)
        # Every independent account is debited once and its reservation fully released.
        async with sessions() as db:
            # 逐轮处理 cases，使 test_independent_accounts_settle_without_absent_key_gap_deadlocks 按声明的范围推进
            for instruction, account_id in cases:
                # 为 independent_accounts_settle_without_absent_key_gap_deadlocks 准备 projection 场景数据
                projection = await SqlAlchemyGovernanceRepository(db).projection(1, account_id)
                # 核对 projection.debited_quota_eq、projection.reserved_quota_eq 满足 independent_accounts_settle_without_ab…
                assert projection.debited_quota_eq == 1 and projection.reserved_quota_eq == 0
                # 为 independent_accounts_settle_without_absent_key_gap_deadlocks 准备 count 场景数据
                count = await db.scalar(
                    select(func.count(QuotaTransaction.id)).where(
                        QuotaTransaction.enterprise_id == 1,
                        QuotaTransaction.usage_record_id == instruction.usage_record_id,
                    )
                )
                # 核对 count 满足 independent_accounts_settle_without_absent_key_gap_deadlocks 的预期契约
                assert count == 1
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Only the temporary-schema engine is disposed; fixture ownership handles schema cleanup.
        await engine.dispose()


@pytest.mark.parametrize("replayed_amount", ["1", "2"])
async def test_old_rr_snapshot_replays_or_conflicts_without_double_debit(
    settlement_schema: str, replayed_amount: str
) -> None:
    """An old read view and loaded ORM objects cannot hide a committed immutable settlement."""
    # Both sessions use the same real engine with REPEATABLE READ, never a global isolation override.
    engine = _engine(settlement_schema)
    # 为 old_rr_snapshot_replays_or_conflicts_without_double_debit 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 old_rr_snapshot_replays_or_conflicts_without_double_debit 准备 (instruction, account_id) 场景数据
        instruction, account_id = await fixture_case(sessions)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as stale:
            # Preload mutable rows and establish a snapshot before the competing settlement commits.
            repository = SqlAlchemyGovernanceRepository(stale)
            # 为 old_rr_snapshot_replays_or_conflicts_without_double_debit 准备 reservation 场景数据
            reservation = await repository.reservation(1, instruction.reservation_id)
            # 为 old_rr_snapshot_replays_or_conflicts_without_double_debit 准备 projection 场景数据
            projection = await repository.projection(1, account_id)
            # 核对 reservation.status、projection.debited_quota_eq 满足 old_rr_snapshot_replays_or_conflicts_without_double_…
            assert reservation.status == "active" and projection.debited_quota_eq == 0
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as winner:
                # 等待 QuotaLedgerService(…).settle 完成 test_old_rr_snapshot_replays_or_conflicts_without_double_debit 此阶段…
                await QuotaLedgerService(SqlAlchemyGovernanceRepository(winner)).settle(1, instruction)
            # 为 old_rr_snapshot_replays_or_conflicts_without_double_debit 准备 replay 场景数据
            replay = SettlementInstruction(
                reservation_id=instruction.reservation_id,
                usage_record_id=instruction.usage_record_id,
                quota_eq_amount=Decimal(replayed_amount),
                final_attempt=True,
                occurred_at=NOW,
            )
            # 依据 replayed_amount 区分处理路径，保证 test_old_rr_snapshot_replays_or_conflicts_without_double_debit 只执行适用分支
            if replayed_amount == "1":
                # Matching payload must return the prior result despite the invisible event in the old read view.
                result = await QuotaLedgerService(repository).settle(1, replay)
                # 核对 result.settled_quota_eq 满足 old_rr_snapshot_replays_or_conflicts_without_double_debit 的预期契约
                assert result.settled_quota_eq == 1
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # Different payload must remain a domain conflict, never a second debit or raw duplicate error.
                with pytest.raises(GovernanceError) as caught:
                    # 等待 QuotaLedgerService(…).settle 完成 test_old_rr_snapshot_replays_or_conflicts_without_double_debit…
                    await QuotaLedgerService(repository).settle(1, replay)
                # 核对 caught.value.code 满足 old_rr_snapshot_replays_or_conflicts_without_double_debit 的预期契约
                assert caught.value.code == "idempotency_conflict"
        # New snapshot confirms that neither duplicate path changed the winner's monetary result.
        async with sessions() as db:
            # 为 old_rr_snapshot_replays_or_conflicts_without_double_debit 准备 projection 场景数据
            projection = await SqlAlchemyGovernanceRepository(db).projection(1, account_id)
            # 核对 projection.debited_quota_eq、projection.reserved_quota_eq 满足 old_rr_snapshot_replays_or_conflicts_witho…
            assert projection.debited_quota_eq == 1 and projection.reserved_quota_eq == 0
            # 核对 db.scalar、select(…).where、QuotaTransaction.usage_record_id、instr… 满足 old_rr_snapshot_replays_or_confli…
            assert (
                await db.scalar(
                    select(func.count(QuotaTransaction.id)).where(
                        QuotaTransaction.usage_record_id == instruction.usage_record_id
                    )
                )
                == 1
            )
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Release the isolated engine even when concurrency or conflict assertions fail.
        await engine.dispose()
