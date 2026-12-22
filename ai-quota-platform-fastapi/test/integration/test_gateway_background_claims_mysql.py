"""Real MySQL recovery claims and atomic unknown-usage estimates on owned schemas."""

# Reuse legal published-pricing/FK fixtures; every worker pool has exactly one connection.
import asyncio

# 装配 AsyncIterator, Iterator 依赖，使 test_gateway_background_claims_mysql 使用标准接口完成其职责
from collections.abc import AsyncIterator, Iterator

# 装配 timedelta 依赖，使 test_gateway_background_claims_mysql 使用标准接口完成其职责
from datetime import timedelta

# 装配 Decimal 依赖，使 test_gateway_background_claims_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any, cast 依赖，使 test_gateway_background_claims_mysql 使用标准接口完成其职责
from typing import Any, cast

# 装配 pytest 依赖，使 test_gateway_background_claims_mysql 使用标准接口完成其职责
import pytest

# 装配 pytest_asyncio 依赖，使 test_gateway_background_claims_mysql 使用标准接口完成其职责
import pytest_asyncio

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# 复用真实实现 app.domains.accounting.gateway_production，避免在本模块复制其规则
from app.domains.accounting.gateway_production import SqlAlchemyGatewayLifecycle

# 复用真实实现 app.domains.accounting.gateway_workers，避免在本模块复制其规则
from app.domains.accounting.gateway_workers import _estimated_fact

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, OutboxEvent, ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.accounting.request_locks，避免在本模块复制其规则
from app.domains.accounting.request_locks import attempt_row, request_row

# 复用真实实现 app.domains.governance.ledger，避免在本模块复制其规则
from app.domains.governance.ledger import QuotaLedgerService

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaCycle, QuotaReservation, QuotaReservationEvent, QuotaTransaction

# 复用真实实现 app.domains.governance.repository，避免在本模块复制其规则
from app.domains.governance.repository import SqlAlchemyGovernanceRepository

# 复用真实实现 app.domains.governance.reset_runtime，避免在本模块复制其规则
from app.domains.governance.reset_runtime import process_unknown_usage_deadlines

# 复用真实实现 test.integration.test_gateway_recovery_mysql，避免在本模块复制其规则
from test.integration.test_gateway_recovery_mysql import NOW, gateway_case

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema


# Fixture time stays inside the published tariff and quota period.
pytestmark = pytest.mark.integration
# 为 gateway_background_claims_mysql 准备 AT 场景数据
AT = NOW + timedelta(minutes=20)


@pytest.fixture(scope="module")
def claims_schema() -> Iterator[str]:
    """Install one disposable full schema; each test creates new request identities."""
    # The schema helper validates ownership before cleanup.
    with temporary_acceptance_schema() as schema:
        # 向调用方逐项交付 schema
        yield schema


@pytest_asyncio.fixture
async def pools(claims_schema: str) -> AsyncIterator[tuple[Any, Any]]:
    """Keep worker and simulated online writer in separate single-connection pools."""
    # A second worker borrow fails quickly instead of concealing a nested-session regression.
    template = _account_engine(claims_schema)
    # 为 pools 准备 engine 场景数据
    engine = create_async_engine(template.url, pool_size=1, max_overflow=0, pool_timeout=1)
    # 为 pools 准备 other 场景数据
    other = create_async_engine(template.url, pool_size=1, max_overflow=0, pool_timeout=1)
    # 完成 template.dispose 的资源收尾，避免 pools 结束后继续占用该资源
    await template.dispose()
    # 为 pools 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 pools 准备 writers 场景数据
    writers = async_sessionmaker(other, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Older fixture/test rows must not join this test's candidate set.
        async with sessions() as db, db.begin():
            # 等待 db.execute 完成 pools 此阶段的边界操作
            await db.execute(
                update(ProviderAttempt).values(
                    heartbeat_at=(AT + timedelta(days=1)).replace(tzinfo=None),
                )
            )
            # Preserve the constraint that only possibly consumed attempts may have an unknown deadline.
            await db.execute(
                update(ProviderAttempt)
                .where(ProviderAttempt.unknown_usage_deadline_at.is_not(None))
                .values(
                    unknown_usage_deadline_at=(AT + timedelta(days=1)).replace(tzinfo=None),
                )
            )
            # 等待 db.execute 完成 pools 此阶段的边界操作
            await db.execute(update(QuotaCycle).where(QuotaCycle.id == 4201).values(status="active"))
        # 向调用方逐项交付 (sessions, writers)
        yield sessions, writers
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Close pools before the module's schema and runner's owned server are removed.
        await engine.dispose()
        # 完成 other.dispose 的资源收尾，避免 pools 结束后继续占用该资源
        await other.dispose()


async def unknown_case(sessions: Any, *, offset: int = 0) -> tuple[Any, Any, Any]:
    """Create a real reservation then mark its attempt eligible for deadline estimation."""
    # Only liability state changes; all identity and frozen pricing comes from gateway_case.
    case = await gateway_case(sessions)
    # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
    async with sessions() as db, db.begin():
        # 等待 db.execute 完成 unknown_case 此阶段的边界操作
        await db.execute(
            update(ProviderAttempt)
            .where(ProviderAttempt.request_id == case[1].request_id)
            .values(
                status="unknown_usage",
                may_have_consumed=True,
                unknown_usage_deadline_at=(AT - timedelta(seconds=10 - offset)).replace(tzinfo=None),
            )
        )
    # 将 cast、case、tuple、Any 交还调用方，作为 unknown_case 的处理结果
    return cast(tuple[Any, Any, Any], case)


async def financial_state(sessions: Any, identity: str) -> dict[str, Any]:
    """Read committed financial identities and amounts without relying on ORM cache."""
    # Snapshot all writes relevant to atomic fact/outbox/ledger/state completion.
    async with sessions() as db:
        # 为 financial_state 准备 attempt 场景数据
        attempt = await db.scalar(select(ProviderAttempt).where(ProviderAttempt.request_id == identity))
        # 为 financial_state 准备 request 场景数据
        request = await db.scalar(select(GatewayRequest).where(GatewayRequest.request_id == identity))
        # 为 financial_state 准备 quota 场景数据
        quota = await db.scalar(select(QuotaReservation).where(QuotaReservation.request_id == identity))
        # 为 financial_state 准备 facts 场景数据
        facts = list((await db.scalars(select(UsageRecord.id).where(UsageRecord.request_id == identity))).all())
        # 为 financial_state 准备 outboxes 场景数据
        outboxes = list(
            (
                await db.scalars(
                    select(OutboxEvent.id).where(
                        OutboxEvent.aggregate_type == "usage_record",
                        OutboxEvent.aggregate_id.in_([str(key) for key in facts]),
                    )
                )
            ).all()
        )
        # 为 financial_state 准备 transactions 场景数据
        transactions = list(
            (
                await db.scalars(
                    select(QuotaTransaction.id).where(
                        QuotaTransaction.reservation_id == quota.id,
                    )
                )
            ).all()
        )
        # 为 financial_state 准备 events 场景数据
        events = list(
            (
                await db.scalars(
                    select(QuotaReservationEvent.id).where(
                        QuotaReservationEvent.reservation_id == quota.id,
                    )
                )
            ).all()
        )
        # 将 facts、outboxes、transactions、events、attempt.status 交还调用方，作为 financial_state 的处理结果
        return {
            "facts": facts,
            "outboxes": outboxes,
            "transactions": transactions,
            "events": events,
            "attempt": (attempt.status, attempt.version, attempt.usage_quality, attempt.reconciliation_required),
            "request": (request.status, request.version, request.accumulated_quota_eq),
            "quota": (quota.status, quota.remaining_reserved_quota_eq, quota.settled_quota_eq),
        }


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["recovery", "unknown"])
async def test_request_owner_skips_background_claim(pools: tuple[Any, Any], kind: str) -> None:
    """An online R owner can finish A/Q while either background claimant skips it."""
    # The contender uses its own connection; the worker remains pool_size=1 throughout.
    sessions, writers = pools
    # 为 request_owner_skips_background_claim 准备 (lifecycle, request, attempt) 场景数据
    lifecycle, request, attempt = await unknown_case(sessions)
    # 将数据库操作限定在 writers(), writer.begin() 的生命周期内，由上下文完成退出处理
    async with writers() as writer, writer.begin():
        # 等待 request_row 完成 test_request_owner_skips_background_claim 此阶段的边界操作
        await request_row(writer, enterprise_id=1, request_id=request.request_id)
        # 为 request_owner_skips_background_claim 准备 operation 场景数据
        operation = (
            lifecycle.recovery_candidates(stale_before=AT, limit=100)
            if kind == "recovery"
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else process_unknown_usage_deadlines(sessions, estimated_fact_factory=_estimated_fact, now=AT)
        )
        # 保留 result 的实际执行结果，供 request_owner_skips_background_claim 核对行为
        result = await asyncio.wait_for(operation, 5)
        # 核对 result、kind 满足 request_owner_skips_background_claim 的预期契约
        assert result == (() if kind == "recovery" else 0)
        # These exact online writes would deadlock if the worker held A/Q while waiting for R.
        locked = await attempt_row(
            writer, enterprise_id=1, request_id=request.request_id, attempt_no=attempt.attempt_no
        )
        # The legitimate online identity still exists and was not consumed by the skipped worker.
        assert locked is not None
        # 为 request_owner_skips_background_claim 准备 locked.heartbeat_at 场景数据
        locked.heartbeat_at = AT.replace(tzinfo=None)
        # 为 request_owner_skips_background_claim 准备 quota 场景数据
        quota = await writer.scalar(
            select(QuotaReservation)
            .where(
                QuotaReservation.request_id == request.request_id,
            )
            .with_for_update()
        )
        # 为 request_owner_skips_background_claim 准备 quota.heartbeat_at 场景数据
        quota.heartbeat_at = AT.replace(tzinfo=None)
    # 核对 financial_state、sessions、request.request_id 满足 request_owner_skips_background_claim 的预期契约
    assert (await financial_state(sessions, request.request_id))["facts"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["heartbeat", "null_heartbeat", "status"])
async def test_recovery_rechecks_after_discovery(pools: tuple[Any, Any], change: str) -> None:
    """A committed change between discovery and claim wins, including SQL NULL heartbeat."""
    # 为 recovery_rechecks_after_discovery 准备 (sessions, writers) 场景数据
    sessions, writers = pools
    # 为 recovery_rechecks_after_discovery 准备 (_, request, _) 场景数据
    _, request, _ = await gateway_case(sessions)
    # A session-exit barrier changes the real row only after the discovery connection is returned.
    fired = False

    # 定义 DiscoverySession，集中描述该类型的数据与行为
    class DiscoverySession(AsyncSession):
        # 定义异步函数 __aexit__，接收 self
        async def __aexit__(self, *args: Any) -> None:
            # 复用并允许修改外层函数的状态 fired
            nonlocal fired
            # 等待 super(…).__aexit__ 完成 __aexit__ 此阶段的边界操作
            await super().__aexit__(*args)
            # 依据 fired 区分处理路径，保证 __aexit__ 只执行适用分支
            if not fired:
                # 为 __aexit__ 准备 fired 场景数据
                fired = True
                # 为 __aexit__ 准备 values 场景数据
                values = (
                    {"heartbeat_at": (AT + timedelta(seconds=1)).replace(tzinfo=None)}
                    if change == "heartbeat"
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else {"heartbeat_at": None}
                    if change == "null_heartbeat"
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else {"status": "cancelled"}
                )
                # 将数据库操作限定在 writers(), writer.begin() 的生命周期内，由上下文完成退出处理
                async with writers() as writer, writer.begin():
                    # 等待 writer.execute 完成 __aexit__ 此阶段的边界操作
                    await writer.execute(
                        update(ProviderAttempt)
                        .where(
                            ProviderAttempt.request_id == request.request_id,
                        )
                        .values(**values)
                    )

    # The production factory receives the same single-connection engine, not a surrogate implementation.
    factory = async_sessionmaker(sessions.kw["bind"], class_=DiscoverySession, expire_on_commit=False)
    # 为 recovery_rechecks_after_discovery 准备 lifecycle 场景数据
    lifecycle = SqlAlchemyGatewayLifecycle(cast(async_sessionmaker[AsyncSession], factory), redis=None)
    # 核对 asyncio.wait_for、lifecycle.recovery_candidates、AT 满足 recovery_rechecks_after_discovery 的预期契约
    assert await asyncio.wait_for(lifecycle.recovery_candidates(stale_before=AT, limit=100), 5) == ()
    # 核对 fired 满足 recovery_rechecks_after_discovery 的预期契约
    assert fired


@pytest.mark.asyncio
async def test_unknown_real_estimate_is_atomic_and_idempotent(pools: tuple[Any, Any]) -> None:
    """The real fact factory creates one fact/outbox/ledger result, and a rerun does nothing."""
    # 为 unknown_real_estimate_is_atomic_and_idempotent 准备 (sessions, _) 场景数据
    sessions, _ = pools
    # 为 unknown_real_estimate_is_atomic_and_idempotent 准备 (_, request, _) 场景数据
    _, request, _ = await unknown_case(sessions)
    # Use the production factory and ledger so this tests actual durable business writes.
    assert await process_unknown_usage_deadlines(sessions, estimated_fact_factory=_estimated_fact, now=AT) == 1
    # 为 unknown_real_estimate_is_atomic_and_idempotent 准备 state 场景数据
    state = await financial_state(sessions, request.request_id)
    # 核对 len、state 满足 unknown_real_estimate_is_atomic_and_idempotent 的预期契约
    assert len(state["facts"]) == len(state["outboxes"]) == len(state["transactions"]) == 1
    # 核对 state 满足 unknown_real_estimate_is_atomic_and_idempotent 的预期契约
    assert state["attempt"][0] == "partial"
    # 核对 state 满足 unknown_real_estimate_is_atomic_and_idempotent 的预期契约
    assert state["attempt"][3] is True
    # 核对 state 满足 unknown_real_estimate_is_atomic_and_idempotent 的预期契约
    assert state["request"][0] == "accounted"
    # 核对 process_unknown_usage_deadlines、sessions、_estimated_fact、AT 满足 unknown_real_estimate_is_atomic_and_idempotent …
    from app.domains.supply.models import AccountWindowReservation, ProviderUsageCapReservation

    async with sessions() as db:
        cap = await db.scalar(
            select(ProviderUsageCapReservation).where(ProviderUsageCapReservation.request_id == request.request_id)
        )
        window = await db.scalar(
            select(AccountWindowReservation).where(AccountWindowReservation.request_id == request.request_id)
        )
        settled = state["quota"][2]
        assert cap.status == "settled" and cap.settled_quota_eq == settled
        assert window.status == "settled" and window.confirmed_quota_eq == settled
        assert window.settlement_quality == "estimated"
    assert await process_unknown_usage_deadlines(sessions, estimated_fact_factory=_estimated_fact, now=AT) == 0
    # 核对 state、financial_state、sessions、request.request_id 满足 unknown_real_estimate_is_atomic_and_idempotent 的预期契约
    assert await financial_state(sessions, request.request_id) == state


@pytest.mark.asyncio
async def test_later_factory_failure_rolls_back_only_its_item(pools: tuple[Any, Any]) -> None:
    """A second real fact/outbox write rolls back while the first complete estimate stays committed."""
    # 为 later_factory_failure_rolls_back_only_its_item 准备 (sessions, _) 场景数据
    sessions, _ = pools
    # 为 later_factory_failure_rolls_back_only_its_item 准备 (_, first, _) 场景数据
    _, first, _ = await unknown_case(sessions)
    # 为 later_factory_failure_rolls_back_only_its_item 准备 (_, second, _) 场景数据
    _, second, _ = await unknown_case(sessions, offset=1)
    # 为 later_factory_failure_rolls_back_only_its_item 准备 before 场景数据
    before = await financial_state(sessions, second.request_id)
    # 为 later_factory_failure_rolls_back_only_its_item 准备 created 场景数据
    created: list[int] = []

    # 定义异步函数 fail_second，接收 db, attempt, request, quota
    async def fail_second(db: AsyncSession, attempt: Any, request: Any, quota: Any) -> tuple[int, Decimal]:
        # Inject only after the actual factory has persisted both fact and outbox in the item session.
        result = await _estimated_fact(db, attempt, request, quota)
        # 依据 request.request_id、second.request_id 区分处理路径，保证 fail_second 只执行适用分支
        if request.request_id == second.request_id:
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 核对 db.scalar、select(…).select_from(…).where、OutboxEvent.aggregate_t… 满足 fail_second 的预期契约
            assert (
                await db.scalar(
                    select(func.count())
                    .select_from(OutboxEvent)
                    .where(
                        OutboxEvent.aggregate_type == "usage_record",
                        OutboxEvent.aggregate_id == str(result[0]),
                    )
                )
                == 1
            )
            # 通过 created.append 维护 fail_second 的阶段集合，使后续成员处理基于最新状态
            created.append(result[0])
            # 终止 fail_second 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("after actual fact and outbox")
        # 将 result 交还调用方，作为 fail_second 的处理结果
        return result

    # 核对此路径按约定抛出异常，避免把无错误返回误判为 later_factory_failure_rolls_back_only_its_item 通过
    with pytest.raises(RuntimeError, match="after actual fact and outbox"):
        # 等待 process_unknown_usage_deadlines 完成 test_later_factory_failure_rolls_back_only_its_item 此阶段的边界操作
        await process_unknown_usage_deadlines(sessions, estimated_fact_factory=fail_second, now=AT)
    # 核对 len、financial_state、sessions、first.request_id 满足 later_factory_failure_rolls_back_only_its_item 的预期契约
    assert len((await financial_state(sessions, first.request_id))["transactions"]) == 1
    # 核对 before、financial_state、sessions、second.request_id 满足 later_factory_failure_rolls_back_only_its_item 的预期契约
    assert await financial_state(sessions, second.request_id) == before
    # Check the rolled-back generated id explicitly; a missing fact must not hide an orphaned outbox.
    async with sessions() as db:
        # 核对 created、db.scalar、select(…).select_from(…).where、OutboxEvent.agg… 满足 later_factory_failure_rolls_back_only…
        assert (
            created
            and await db.scalar(
                select(func.count())
                .select_from(OutboxEvent)
                .where(
                    OutboxEvent.aggregate_type == "usage_record",
                    OutboxEvent.aggregate_id == str(created[0]),
                )
            )
            == 0
        )


@pytest.mark.asyncio
async def test_unknown_account_wait_precedes_liability_snapshot(pools: tuple[Any, Any], monkeypatch: Any) -> None:
    """A prior account owner's real release is visible to the estimate's closed-cycle liability SUM."""
    # 为 unknown_account_wait_precedes_liability_snapshot 准备 (sessions, writers) 场景数据
    sessions, writers = pools
    # 等待 unknown_case 完成 test_unknown_account_wait_precedes_liability_snapshot 此阶段的边界操作
    await unknown_case(sessions)
    # 为 unknown_account_wait_precedes_liability_snapshot 准备 (_, other_request, _) 场景数据
    _, other_request, _ = await gateway_case(sessions)
    # Close the existing account cycle after both legitimate reservations have been authorized.
    async with sessions() as db, db.begin():
        # 等待 db.execute 完成 test_unknown_account_wait_precedes_liability_snapshot 此阶段的边界操作
        await db.execute(update(QuotaCycle).where(QuotaCycle.id == 4201).values(status="closed_with_pending_liability"))
        # 为 unknown_account_wait_precedes_liability_snapshot 准备 other_id 场景数据
        other_id = await db.scalar(
            select(QuotaReservation.id).where(QuotaReservation.request_id == other_request.request_id)
        )
    # 为 unknown_account_wait_precedes_liability_snapshot 准备 reached 场景数据
    reached = asyncio.Event()
    # 为 unknown_account_wait_precedes_liability_snapshot 准备 original 场景数据
    original = SqlAlchemyGovernanceRepository.account

    # 定义异步函数 observe_guard，接收 self, enterprise_id, account_id, lock
    async def observe_guard(self: Any, enterprise_id: int, account_id: int, *, lock: bool = False) -> Any:
        # Observe the production boundary without inserting an ordinary read into the worker transaction.
        if lock and self.session.info.get("worker"):
            # 调用 reached.set 完成 observe_guard 此阶段的边界操作
            reached.set()
        # 将 original、self、enterprise_id、account_id、lock 交还调用方，作为 observe_guard 的处理结果
        return await original(self, enterprise_id, account_id, lock=lock)

    # 为 unknown_account_wait_precedes_liability_snapshot 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(SqlAlchemyGovernanceRepository, "account", observe_guard)
    # 为 unknown_account_wait_precedes_liability_snapshot 准备 factory 场景数据
    factory = async_sessionmaker(sessions.kw["bind"], expire_on_commit=False, info={"worker": True})
    # 为 unknown_account_wait_precedes_liability_snapshot 准备 task 场景数据
    task: asyncio.Task[int] | None = None
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 writers(), writer.begin() 的生命周期内，由上下文完成退出处理
        async with writers() as writer, writer.begin():
            # 为 unknown_account_wait_precedes_liability_snapshot 准备 repository 场景数据
            repository = SqlAlchemyGovernanceRepository(writer)
            # 等待 repository.account 完成 test_unknown_account_wait_precedes_liability_snapshot 此阶段的边界操作
            await repository.account(1, 4005, lock=True)
            # 为 unknown_account_wait_precedes_liability_snapshot 准备 task 场景数据
            task = asyncio.create_task(
                process_unknown_usage_deadlines(factory, estimated_fact_factory=_estimated_fact, now=AT)
            )
            # 等待 asyncio.wait_for 完成 test_unknown_account_wait_precedes_liability_snapshot 此阶段的边界操作
            await asyncio.wait_for(reached.wait(), 5)
            # 核对 task.done 满足 unknown_account_wait_precedes_liability_snapshot 的预期契约
            assert not task.done()
            # Commit a real same-account liability change while the estimator is waiting for that account.
            await QuotaLedgerService(repository).release_reservation(
                enterprise_id=1,
                reservation_id=other_id,
                reason="gateway_no_usage",
                occurred_at=AT,
            )
        # 核对 asyncio.wait_for、task 满足 unknown_account_wait_precedes_liability_snapshot 的预期契约
        assert await asyncio.wait_for(task, 8) == 1
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 unknown_account_wait_precedes_liability_snapshot 准备 cycle 场景数据
            cycle = await db.get(QuotaCycle, 4201)
            # 保留 actual 的实际执行结果，供 unknown_account_wait_precedes_liability_snapshot 核对行为
            actual = await SqlAlchemyGovernanceRepository(db).cycle_liability(1, 4201)
            # 核对 cycle.reservation_liability_quota_eq、actual 满足 unknown_account_wait_precedes_liability_snapshot 的预期契约
            assert cycle.reservation_liability_quota_eq == actual
            # 核对 Await.remaining_reserved_quota_eq、db.get、QuotaReservation、other_… 满足 unknown_account_wait_precedes_lia…
            assert (await db.get(QuotaReservation, other_id)).remaining_reserved_quota_eq == 0
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Reap an interrupted diagnostic worker before returning its connection to the pool.
        if task is not None and not task.done():
            # 调用 task.cancel 完成 test_unknown_account_wait_precedes_liability_snapshot 此阶段的边界操作
            task.cancel()
            # 等待 asyncio.gather 完成 test_unknown_account_wait_precedes_liability_snapshot 此阶段的边界操作
            await asyncio.gather(task, return_exceptions=True)


@pytest.mark.asyncio
@pytest.mark.parametrize("tokens", [25, 150])
async def test_confirm_measured_usage_corrects_all_limits_once(pools, monkeypatch, tokens):
    """A later statement settles only its net difference under the original frozen price."""
    from fastapi import FastAPI
    import httpx

    from app.domains import reservation_worker as worker
    from app.domains.accounting import api
    from app.domains.supply.models import AccountWindowReservation, ProviderUsageCapReservation

    sessions, _ = pools
    _, request, _ = await unknown_case(sessions)
    assert await process_unknown_usage_deadlines(sessions, estimated_fact_factory=_estimated_fact, now=AT) == 1
    before = await financial_state(sessions, request.request_id)
    (fact_id,) = before["facts"]
    estimate = before["quota"][2]
    assert estimate > 0
    monkeypatch.setattr(worker, "async_session", sessions)
    await worker._expire_provider_cap_reservations(now=AT + timedelta(days=2), limit=100)
    await worker._expire_window_reservations(now=AT + timedelta(days=2), limit=100)

    async def read_limits():
        async with sessions() as db:
            cap = await db.scalar(
                select(ProviderUsageCapReservation).where(ProviderUsageCapReservation.request_id == request.request_id)
            )
            window = await db.scalar(
                select(AccountWindowReservation).where(AccountWindowReservation.request_id == request.request_id)
            )
            assert cap.status == window.status == "settled"
            return cap.settled_quota_eq, window.confirmed_quota_eq, window.settlement_quality

    assert await read_limits() == (estimate, estimate, "estimated")
    actor = api.User(id=103, enterprise_id=1, role="employee")
    app = FastAPI()
    app.include_router(api.router)

    async def provide_db():
        async with sessions() as db:
            yield db

    app.dependency_overrides[api.get_db] = provide_db
    app.dependency_overrides[api.get_current_user] = lambda: actor
    url = f"/api/v1/usage/{fact_id}/reconcile"
    evidence = {
        "enterprise_id": 1,
        "reference": "statement/0001",
        "usage": {"prompt_tokens": tokens, "completion_tokens": tokens, "total_tokens": 2 * tokens},
    }
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.post(url, json=evidence)).status_code == 403
        actor.role = "finance_admin"
        assert (await client.post(url, json={**evidence, "enterprise_id": 2})).status_code == 403
        preview = await client.post(url, json=evidence)
        assert preview.status_code == 200, preview.text
        data = preview.json()["data"]
        amount = Decimal(data["actual"])
        assert (amount > estimate) == (tokens > 100)
        assert amount != estimate and Decimal(data["delta"]) == amount - estimate
        confirmed = {**evidence, "confirmation": data["confirmation"]}
        stale = await client.post(url, json={**confirmed, "reference": "statement/new"})
        assert stale.status_code == 409
        assert await financial_state(sessions, request.request_id) == before
        applied = await client.post(url, json=confirmed)
        assert applied.status_code == 200, applied.text
        assert (await client.post(url, json=confirmed)).status_code == 409
    after = await financial_state(sessions, request.request_id)
    assert after["attempt"][2:] == ("exact", False)
    assert after["quota"][2] == after["request"][2] == amount
    assert len(after["facts"]) == len(after["outboxes"]) == len(after["transactions"]) == 3
    assert await read_limits() == (amount, amount, "exact")
