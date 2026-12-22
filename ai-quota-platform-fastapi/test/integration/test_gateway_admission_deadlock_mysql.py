"""Real RR admission races pass without retrying the original idempotency-gap lock cycle."""

# Fixtures own a disposable release schema; no deployment schema or upstream participates.
import asyncio

# 装配 replace 依赖，使 test_gateway_admission_deadlock_mysql 使用标准接口完成其职责
from dataclasses import replace

# 装配 UTC, datetime, timedelta 依赖，使 test_gateway_admission_deadlock_mysql 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 hashlib 依赖，使 test_gateway_admission_deadlock_mysql 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 test_gateway_admission_deadlock_mysql 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_gateway_admission_deadlock_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_gateway_admission_deadlock_mysql 使用标准接口完成其职责
from typing import Any

# 装配 uuid4 依赖，使 test_gateway_admission_deadlock_mysql 使用标准接口完成其职责
from uuid import uuid4

# 装配 pytest 依赖，使 test_gateway_admission_deadlock_mysql 使用标准接口完成其职责
import pytest
import pytest_asyncio

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select, text, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import (
    AccountingScope,
    CollectionAliasIdentity,
    ModelCollectionIdentity,
    NormalizedQuantitySnapshot,
    ScopeSnapshot,
)

# 复用真实实现 app.domains.accounting.gateway_production，避免在本模块复制其规则
from app.domains.accounting.gateway_production import SqlAlchemyGatewayLifecycle

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import (
    AdmissionCommand,
    AdmissionContext,
    GatewayAdmissionPricing,
    GatewayRequestState,
    GatewayStateError,
    RequestIdentity,
)

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import (
    QuotaAccount,
    QuotaBalanceProjection,
    QuotaCycle,
    QuotaReservation,
    QuotaTransaction,
)

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _engine

# 复用真实实现 test.integration.test_provider_cap_gap_mysql，避免在本模块复制其规则
from test.integration.test_provider_cap_gap_mysql import cap_case, current_cycle

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import clone

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import settlement_schema as settlement_schema

# 并发准入前使用真实原价发布夹具，不依赖已删除的旧供应商价格数据。
from test.support.payg import publish_fixture_payg


# MySQL is required: SQLite does not reproduce next-key or insert-intention locks.
pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


@pytest_asyncio.fixture(autouse=True, scope="module", loop_scope="module")
async def live_admission_cycle(settlement_schema):
    engine = _engine(settlement_schema)
    try:
        async with async_sessionmaker(engine).begin() as db:
            current_cycle(await db.get(QuotaCycle, 4201))
            await publish_fixture_payg(db)
    finally:
        await engine.dispose()


def admission_command(key: str | None) -> AdmissionCommand:
    """Bind the current production command to legal acceptance-fixture identities."""
    # Both requests target the same quota row; unique missing keys fall into the same index gap.
    now = datetime.now(UTC)
    # 候选显式包含完整供给身份，使准入能冻结每条路线的价格。
    candidates = [
        {
            "provider_id": 1001,
            "provider_account_id": 3101,
            "provider_model_id": 11001,
            "served_collection_id": 10001,
            "account_scope_key": "enterprise:1",
            "provider_scope_key": "enterprise:1",
            "provider_model_name": "deepseek-chat",
            "max_concurrency": 10,
            "target_pool_id": 3001,
            "target_id": 1,
            "account_model_binding_id": 3111,
            "collection_source_id": 3121,
        }
    ]
    # 为 admission_command 准备 routing 场景数据
    routing = {
        "candidates": candidates,
        "candidate_checksum": hashlib.sha256(
            json.dumps(candidates, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
    }
    # 为 admission_command 准备 context 场景数据
    context = AdmissionContext(
        user_id=100,
        user_primary_department_id=10,
        accounting_scope=AccountingScope.PROJECT,
        department_id=None,
        project_id=20,
        project_department_allocation_id=30,
        scope_snapshot=ScopeSnapshot(
            AccountingScope.PROJECT, 100, 10, 40, project_id=20, project_department_allocation_id=30
        ),
        quota_account_id=4005,
        routing_policy_id=3311,
        routing_policy_version=1,
        routing_candidate_snapshot=routing,
    )
    # Admission freezes quantities only; provider preparation owns reservation and charging.
    alias = CollectionAliasIdentity(
        10301, "gpt-5", "gpt-5", None, "alias-v1", ModelCollectionIdentity(10001, "gpt-5", "gpt")
    )
    # 将 AdmissionCommand、now、context、RequestIdentity、key 交还调用方，作为 admission_command 的处理结果
    return AdmissionCommand(
        RequestIdentity(1, 40, "openai_chat", key, "a" * 64),
        "gpt-5",
        "openai_chat",
        True,
        GatewayAdmissionPricing("gpt-5", alias, "default", NormalizedQuantitySnapshot(16, 8), now),
        now,
        {"request_id": "deadlock-" + uuid4().hex},
        context,
    )


async def financial_snapshot(sessions: async_sessionmaker[AsyncSession]) -> tuple[Any, ...]:
    """Observe committed financial facts independently from admission sessions."""
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as db:
        # Admission must not change ledger, reservation, upstream attempt or usage counts.
        counts = tuple(
            [
                await db.scalar(select(func.count()).select_from(model))
                for model in (QuotaTransaction, QuotaReservation, ProviderAttempt, UsageRecord)
            ]
        )
        # 按查询约定提取 balances，让后续逻辑区分空结果和实际记录
        balances = (
            await db.execute(select(QuotaBalanceProjection.__table__).order_by(QuotaBalanceProjection.id))
        ).all()
        # 将 counts、tuple、row、balances 交还调用方，作为 financial_snapshot 的处理结果
        return counts, tuple(tuple(row) for row in balances)


async def independent_command(sessions: async_sessionmaker[AsyncSession], key: str | None) -> AdmissionCommand:
    """Give an admission its own legal access key, quota account and active cycle."""
    # Clone through the shared relational fixture; no production table or external upstream is touched.
    async with sessions.begin() as db:
        # 在竞争事务启动前完成公共原价和倍率发布，隔离测试准入锁行为。
        await publish_fixture_payg(db)
    # 为 independent_command 准备 fixture 场景数据
    fixture = await cap_case(sessions, live=True)
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as db:
        # 为 independent_command 准备 account 场景数据
        account = await db.scalar(select(QuotaAccount).where(QuotaAccount.access_key_id == fixture.access_key_id))
    # 为 independent_command 准备 command 场景数据
    command = admission_command(key)
    # 核对 command.context、account 满足 independent_command 的预期契约
    assert command.context is not None and account is not None
    # 将 replace、command、command.identity、command.context、fixt… 交还调用方，作为 independent_command 的处理结果
    return replace(
        command,
        identity=replace(command.identity, access_key_id=fixture.access_key_id),
        context=replace(
            command.context,
            quota_account_id=account.id,
            scope_snapshot=replace(command.context.scope_snapshot, access_key_id=fixture.access_key_id),
        ),
    )


@pytest.mark.parametrize("pattern", ["same_account", "different_accounts", "same_key", "absent"])
async def test_parallel_admission_has_no_gap_deadlock_without_retry(settlement_schema: str, pattern: str) -> None:
    """Synchronize first admissions at INSERT and prohibit the production retry wrapper."""
    # Four first arrivals cover shared quota rows, adjacent unique ranges, exact duplicates and absent client keys.
    engine = _engine(settlement_schema)
    # 为 parallel_admission_has_no_gap_deadlock_without_retry 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 parallel_admission_has_no_gap_deadlock_without_retry 准备 barrier 场景数据
    barrier = asyncio.Barrier(4)

    class SynchronizedLifecycle(SqlAlchemyGatewayLifecycle):
        """The old implementation reaches this barrier holding missing-key gaps; the new one does not."""

        async def _insert_admission(
            self, session: AsyncSession, command: AdmissionCommand
        ) -> tuple[GatewayRequestState, bool]:
            """Overlap actual production INSERT/locking SQL without injecting failures or retrying."""
            # 核对 session.scalar、text 满足 _insert_admission 的预期契约
            assert await session.scalar(text("SELECT @@transaction_isolation")) == "REPEATABLE-READ"
            # 等待 asyncio.wait_for 完成 _insert_admission 此阶段的边界操作
            await asyncio.wait_for(barrier.wait(), 10)
            # 将 super(…)._insert_admission、session、command、super 交还调用方，作为 _insert_admission 的处理结果
            return await super()._insert_admission(session, command)

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Independent accounts use the existing legal key/account/cycle fixture and its real foreign keys.
        async with sessions.begin() as db:
            # 每个隔离场景先满足新计费前置条件，再执行账号/额度锁竞争。
            await publish_fixture_payg(db)
        # 为 parallel_admission_has_no_gap_deadlock_without_retry 准备 prefix 场景数据
        prefix = "zz-deadlock-" + uuid4().hex
        # 按此处筛选与映射规则准备 commands，限定后续处理的数据范围
        commands = [
            admission_command(None if pattern == "absent" else prefix + ("-same" if pattern == "same_key" else str(i)))
            for i in range(4)
        ]
        # 依据 pattern 区分处理路径，保证 test_parallel_admission_has_no_gap_deadlock_without_retry 只执行适用分支
        if pattern == "different_accounts":
            # 逐轮处理 enumerate、commands，使 test_parallel_admission_has_no_gap_deadlock_without_retry 按声明的范围推进
            for index, command in enumerate(commands):
                # 为 parallel_admission_has_no_gap_deadlock_without_retry 准备 commands[index] 场景数据
                commands[index] = await independent_command(sessions, command.identity.client_idempotency_key)
        # 为 parallel_admission_has_no_gap_deadlock_without_retry 准备 before 场景数据
        before = await financial_snapshot(sessions)
        # 为 parallel_admission_has_no_gap_deadlock_without_retry 准备 lifecycle 场景数据
        lifecycle = SynchronizedLifecycle(sessions, redis=SimpleNamespace())
        # Calling the single-attempt helper bypasses all 1213 retries; any victim is a regression failure.
        results = await asyncio.wait_for(
            asyncio.gather(*(lifecycle._admit_once(command) for command in commands), return_exceptions=True), 30
        )
        # 核对 result、results、isinstance、BaseException 满足 parallel_admission_has_no_gap_deadlock_without_retry 的预期契约
        assert not [result for result in results if isinstance(result, BaseException)], results
        # 核对 sum、replayed、pattern、results、_state 满足 parallel_admission_has_no_gap_deadlock_without_retry 的预期契约
        assert sum(replayed for _state, replayed in results) == (3 if pattern == "same_key" else 0)
        # 按此处筛选与映射规则准备 request_ids，限定后续处理的数据范围
        request_ids = {state.request_id for state, _replayed in results}
        # 核对 len、request_ids、pattern 满足 parallel_admission_has_no_gap_deadlock_without_retry 的预期契约
        assert len(request_ids) == (1 if pattern == "same_key" else 4)
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
            rows = (await db.scalars(select(GatewayRequest).where(GatewayRequest.request_id.in_(request_ids)))).all()
            # 核对 len、rows、request_ids 满足 parallel_admission_has_no_gap_deadlock_without_retry 的预期契约
            assert len(rows) == len(request_ids)
            # 核对 all、row、rows、row.status、row.billable_attempt_count 满足 parallel_admission_has_no_gap_deadlock_without_r…
            assert all(row.status == "admitted" and row.billable_attempt_count == 0 for row in rows)
        # Replay and changed payload preserve production behavior after concurrent first admissions finish.
        if pattern != "absent":
            # 为 parallel_admission_has_no_gap_deadlock_without_retry 准备 plain 场景数据
            plain = SqlAlchemyGatewayLifecycle(sessions, redis=SimpleNamespace())
            # 核对 plain._admit_once、commands 满足 parallel_admission_has_no_gap_deadlock_without_retry 的预期契约
            assert (await plain._admit_once(commands[0]))[1] is True
            # 为 parallel_admission_has_no_gap_deadlock_without_retry 准备 conflict 场景数据
            conflict = replace(commands[0], identity=replace(commands[0].identity, payload_hash="b" * 64))
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 parallel_admission_has_no_gap_deadlock_without_retry 通过
            with pytest.raises(GatewayStateError, match="idempotency_payload_conflict"):
                # 等待 plain._admit_once 完成 test_parallel_admission_has_no_gap_deadlock_without_retry 此阶段的边界操作
                await plain._admit_once(conflict)
        # 核对 before、financial_snapshot、sessions 满足 parallel_admission_has_no_gap_deadlock_without_retry 的预期契约
        assert await financial_snapshot(sessions) == before
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Only release connections owned by this disposable fixture.
        await engine.dispose()


async def test_concurrent_same_key_different_payload_is_conflict_without_retry(settlement_schema: str) -> None:
    """Unique-key arbitration must preserve the losing payload's conflict response."""
    # Synchronize two misses before INSERT; either payload may win but both must never be admitted.
    engine = _engine(settlement_schema)
    # 为 concurrent_same_key_different_payload_is_conflict_without_retry 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 concurrent_same_key_different_payload_is_conflict_without_retry 准备 barrier 场景数据
    barrier = asyncio.Barrier(2)

    class RacingLifecycle(SqlAlchemyGatewayLifecycle):
        """Expose the actual insert race without replacing queries or database errors."""

        async def _insert_admission(
            self, session: AsyncSession, command: AdmissionCommand
        ) -> tuple[GatewayRequestState, bool]:
            """Race the real INSERTs after both independent discovery reads finish."""
            # Both commands hold no gap or quota locks at this synchronization point.
            await asyncio.wait_for(barrier.wait(), 10)
            # 将 super(…)._insert_admission、session、command、super 交还调用方，作为 _insert_admission 的处理结果
            return await super()._insert_admission(session, command)

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 concurrent_same_key_different_payload_is_conflict_without_retry 准备 command 场景数据
        command = admission_command("conflict-" + uuid4().hex)
        # 为 concurrent_same_key_different_payload_is_conflict_without_retry 准备 other 场景数据
        other = replace(
            command,
            identity=replace(command.identity, payload_hash="b" * 64),
            request_snapshot={"request_id": "conflict-" + uuid4().hex},
        )
        # 为 concurrent_same_key_different_payload_is_conflict_without_retry 准备 lifecycle 场景数据
        lifecycle = RacingLifecycle(sessions, redis=SimpleNamespace())
        # 保留 results 的实际执行结果，供 concurrent_same_key_different_payload_is_conflict_without_retry 核对行为
        results = await asyncio.wait_for(
            asyncio.gather(lifecycle._admit_once(command), lifecycle._admit_once(other), return_exceptions=True), 30
        )
        # 按此处筛选与映射规则准备 errors，限定后续处理的数据范围
        errors = [result for result in results if isinstance(result, BaseException)]
        # 核对 isinstance、GatewayStateError、len、errors 满足 concurrent_same_key_different_payload_is_conflict_without_retry…
        assert len(errors) == 1 and isinstance(errors[0], GatewayStateError)
        # 核对 str、errors 满足 concurrent_same_key_different_payload_is_conflict_without_retry 的预期契约
        assert str(errors[0]) == "idempotency_payload_conflict"
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 核对 db.scalar、select(…).select_from(…).where、GatewayRequest.client_i… 满足 concurrent_same_key_different_pay…
            assert (
                await db.scalar(
                    select(func.count())
                    .select_from(GatewayRequest)
                    .where(GatewayRequest.client_idempotency_key == command.identity.client_idempotency_key)
                )
                == 1
            )
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Dispose connections only after both competing transactions have completed.
        await engine.dispose()


async def test_quota_failure_rolls_back_inserted_identity(settlement_schema: str) -> None:
    """An INSERT-first admission does not leave a request when its account is unavailable."""
    # 为 quota_failure_rolls_back_inserted_identity 准备 engine 场景数据
    engine = _engine(settlement_schema)
    # 为 quota_failure_rolls_back_inserted_identity 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Disable only a newly cloned account, leaving the shared fixture untouched.
        command = await independent_command(sessions, "disabled-" + uuid4().hex)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 等待 db.execute 完成 test_quota_failure_rolls_back_inserted_identity 此阶段的边界操作
            await db.execute(
                update(QuotaAccount)
                .where(QuotaAccount.id == command.context.quota_account_id)
                .values(status="disabled")
            )
        # 为 quota_failure_rolls_back_inserted_identity 准备 before 场景数据
        before = await financial_snapshot(sessions)
        # 为 quota_failure_rolls_back_inserted_identity 准备 lifecycle 场景数据
        lifecycle = SqlAlchemyGatewayLifecycle(sessions, redis=SimpleNamespace())
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 quota_failure_rolls_back_inserted_identity 通过
        with pytest.raises(GatewayStateError, match="quota_account_unavailable"):
            # 等待 lifecycle._admit_once 完成 test_quota_failure_rolls_back_inserted_identity 此阶段的边界操作
            await lifecycle._admit_once(command)
        # The failed transaction must roll back the identity as well as all financial side effects.
        async with sessions() as db:
            # 核对 db.scalar、select(…).where、GatewayRequest.request_id、select、Gatew… 满足 quota_failure_rolls_back_inserted…
            assert (
                await db.scalar(
                    select(GatewayRequest.id).where(GatewayRequest.request_id == command.request_snapshot["request_id"])
                )
                is None
            )
        # 核对 before、financial_snapshot、sessions 满足 quota_failure_rolls_back_inserted_identity 的预期契约
        assert await financial_snapshot(sessions) == before
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_quota_failure_rolls_back_inserted_identity 结束后继续占用该资源
        await engine.dispose()


async def test_cycle_change_after_discovery_uses_new_snapshot(settlement_schema: str) -> None:
    """A committed cycle switch between discovery and quota acquisition must be visible."""
    # 为 cycle_change_after_discovery_uses_new_snapshot 准备 engine 场景数据
    engine = _engine(settlement_schema)
    # 为 cycle_change_after_discovery_uses_new_snapshot 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 cycle_change_after_discovery_uses_new_snapshot 准备 (discovered, proceed) 场景数据
    discovered, proceed = asyncio.Event(), asyncio.Event()
    # 为 cycle_change_after_discovery_uses_new_snapshot 准备 task 场景数据
    task = None

    class PausedDiscovery(SqlAlchemyGatewayLifecycle):
        """Keep the production probe and pause exactly before the write transaction."""

        async def _insert_admission(
            self, session: AsyncSession, command: AdmissionCommand
        ) -> tuple[GatewayRequestState, bool]:
            """Wait for a committed cycle switch before executing admission writes."""
            # The previous discovery must not contaminate this session's RR view.
            discovered.set()
            # 等待 proceed.wait 完成 _insert_admission 此阶段的边界操作
            await proceed.wait()
            # 将 super(…)._insert_admission、session、command、super 交还调用方，作为 _insert_admission 的处理结果
            return await super()._insert_admission(session, command)

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 cycle_change_after_discovery_uses_new_snapshot 准备 command 场景数据
        command = await independent_command(sessions, "cycle-" + uuid4().hex)
        # 为 cycle_change_after_discovery_uses_new_snapshot 准备 task 场景数据
        task = asyncio.create_task(PausedDiscovery(sessions, redis=SimpleNamespace())._admit_once(command))
        # 等待 asyncio.wait_for 完成 test_cycle_change_after_discovery_uses_new_snapshot 此阶段的边界操作
        await asyncio.wait_for(discovered.wait(), 10)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as writer:
            # The cycle writer owns the account guard while atomically closing the old and opening the new cycle.
            await writer.scalar(
                select(QuotaAccount).where(QuotaAccount.id == command.context.quota_account_id).with_for_update()
            )
            # 为 cycle_change_after_discovery_uses_new_snapshot 准备 old 场景数据
            old = await writer.scalar(
                select(QuotaCycle).where(QuotaCycle.quota_account_id == command.context.quota_account_id)
            )
            # 为 cycle_change_after_discovery_uses_new_snapshot 准备 replacement 场景数据
            old.period_end = datetime.now(UTC).replace(tzinfo=None) - timedelta(seconds=1)
            replacement = clone(
                old,
                cycle_key=old.cycle_key + "-next",
                period_start=old.period_end,
                period_end=old.period_end + timedelta(days=31),
                status="active",
            )
            # 为 cycle_change_after_discovery_uses_new_snapshot 准备 old.status 场景数据
            old.status = "closed"
            # 通过 writer.add 维护 test_cycle_change_after_discovery_uses_new_snapshot 的阶段集合，使后续成员处理基于最新状态
            writer.add(replacement)
            # 调用 writer.flush 执行其约定操作
            await writer.flush()
            # 为 cycle_change_after_discovery_uses_new_snapshot 准备 expected_cycle 场景数据
            expected_cycle = replacement.id
        # 调用 proceed.set 完成 test_cycle_change_after_discovery_uses_new_snapshot 此阶段的边界操作
        proceed.set()
        # 为 cycle_change_after_discovery_uses_new_snapshot 准备 (state, replayed) 场景数据
        state, replayed = await asyncio.wait_for(task, 10)
        # The stored admission snapshot, not a later reread of the cycle table, proves which cycle was selected.
        async with sessions() as db:
            # 为 cycle_change_after_discovery_uses_new_snapshot 准备 row 场景数据
            row = await db.scalar(select(GatewayRequest).where(GatewayRequest.request_id == state.request_id))
            # 核对 expected_cycle、replayed、row.estimate_snapshot 满足 cycle_change_after_discovery_uses_new_snapshot 的预期契约
            assert row.estimate_snapshot["quota_cycle_id"] == expected_cycle and not replayed
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 proceed.set 完成 test_cycle_change_after_discovery_uses_new_snapshot 此阶段的边界操作
        proceed.set()
        # 依据 task 区分处理路径，保证 test_cycle_change_after_discovery_uses_new_snapshot 只执行适用分支
        if task is not None:
            # 调用 task.cancel 完成 test_cycle_change_after_discovery_uses_new_snapshot 此阶段的边界操作
            task.cancel()
            # 等待 asyncio.gather 完成 test_cycle_change_after_discovery_uses_new_snapshot 此阶段的边界操作
            await asyncio.gather(task, return_exceptions=True)
        # 完成 engine.dispose 的资源收尾，避免 test_cycle_change_after_discovery_uses_new_snapshot 结束后继续占用该资源
        await engine.dispose()


async def test_waiting_duplicate_can_win_after_first_transaction_rolls_back(settlement_schema: str) -> None:
    """A losing in-flight INSERT becomes the sole winner when the first owner rolls back."""
    # 为 waiting_duplicate_can_win_after_first_transaction_rolls_back 准备 engine 场景数据
    engine = _engine(settlement_schema)
    # 为 waiting_duplicate_can_win_after_first_transaction_rolls_back 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 waiting_duplicate_can_win_after_first_transaction_rolls_back 准备 (inserted, contender_started, release) 场景数据
    inserted, contender_started, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
    # 为 waiting_duplicate_can_win_after_first_transaction_rolls_back 准备 tasks 场景数据
    tasks = []

    class OwnerRollback(SqlAlchemyGatewayLifecycle):
        """Retain the real request INSERT and roll back before commit."""

        async def _insert_admission(
            self, session: AsyncSession, command: AdmissionCommand
        ) -> tuple[GatewayRequestState, bool]:
            """Hold the uncommitted winner until a duplicate arrives, then roll back."""
            # Hold the uncommitted unique record until the contender starts its real INSERT.
            await super()._insert_admission(session, command)
            # 调用 inserted.set 完成 _insert_admission 此阶段的边界操作
            inserted.set()
            # 等待 release.wait 完成 _insert_admission 此阶段的边界操作
            await release.wait()
            # 终止 _insert_admission 此条失败路径，将异常交给调用方决定后续处理
            raise GatewayStateError("quota_account_unavailable")

    class Contender(SqlAlchemyGatewayLifecycle):
        """Start a conflicting INSERT without holding a quota lock first."""

        async def _insert_admission(
            self, session: AsyncSession, command: AdmissionCommand
        ) -> tuple[GatewayRequestState, bool]:
            """Signal the duplicate's arrival before entering the database arbitration."""
            # Release the first owner only after this transaction reaches the actual INSERT boundary.
            contender_started.set()
            # 将 super(…)._insert_admission、session、command、super 交还调用方，作为 _insert_admission 的处理结果
            return await super()._insert_admission(session, command)

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 waiting_duplicate_can_win_after_first_transaction_rolls_back 准备 command 场景数据
        command = admission_command("rollback-" + uuid4().hex)
        # 为 waiting_duplicate_can_win_after_first_transaction_rolls_back 准备 other 场景数据
        other = replace(command, request_snapshot={"request_id": "winner-" + uuid4().hex})
        # 通过 tasks.append 维护 test_waiting_duplicate_can_win_after_first_transaction_rolls_back 的阶段集合，使后续成员处理基于最新状态
        tasks.append(asyncio.create_task(OwnerRollback(sessions, redis=SimpleNamespace())._admit_once(command)))
        # 等待 asyncio.wait_for 完成 test_waiting_duplicate_can_win_after_first_transaction_rolls_back 此阶段的边界操作
        await asyncio.wait_for(inserted.wait(), 10)
        # 通过 tasks.append 维护 test_waiting_duplicate_can_win_after_first_transaction_rolls_back 的阶段集合，使后续成员处理基于最新状态
        tasks.append(asyncio.create_task(Contender(sessions, redis=SimpleNamespace())._admit_once(other)))
        # 等待 asyncio.wait_for 完成 test_waiting_duplicate_can_win_after_first_transaction_rolls_back 此阶段的边界操作
        await asyncio.wait_for(contender_started.wait(), 10)
        # 调用 release.set 完成 test_waiting_duplicate_can_win_after_first_transaction_rolls_back 此阶段的边界操作
        release.set()
        # 保留 results 的实际执行结果，供 waiting_duplicate_can_win_after_first_transaction_rolls_back 核对行为
        results = await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), 30)
        # 核对 isinstance、GatewayStateError、results 满足 waiting_duplicate_can_win_after_first_transaction_rolls_back 的预期契约
        assert isinstance(results[0], GatewayStateError)
        # 核对 isinstance、BaseException、results 满足 waiting_duplicate_can_win_after_first_transaction_rolls_back 的预期契约
        assert not isinstance(results[1], BaseException)
        # 核对 results[索引][索引].request_id、other.request_snapshot、results 满足 waiting_duplicate_can_win_after_first_transac…
        assert results[1][0].request_id == other.request_snapshot["request_id"] and results[1][1] is False
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 核对 db.scalar、select(…).select_from(…).where、GatewayRequest.client_i… 满足 waiting_duplicate_can_win_after_f…
            assert (
                await db.scalar(
                    select(func.count())
                    .select_from(GatewayRequest)
                    .where(GatewayRequest.client_idempotency_key == command.identity.client_idempotency_key)
                )
                == 1
            )
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 release.set 完成 test_waiting_duplicate_can_win_after_first_transaction_rolls_back 此阶段的边界操作
        release.set()
        # 等待 asyncio.gather 完成 test_waiting_duplicate_can_win_after_first_transaction_rolls_back 此阶段的边界操作
        await asyncio.gather(*tasks, return_exceptions=True)
        # 完成 engine.dispose 的资源收尾，避免 test_waiting_duplicate_can_win_after_first_transaction_rolls_back 结束后继续占用该资源
        await engine.dispose()


async def test_cancelled_admission_rolls_back_flushed_request(settlement_schema: str) -> None:
    """Cancellation after a real INSERT cannot commit or reopen admission."""
    # 为 cancelled_admission_rolls_back_flushed_request 准备 engine 场景数据
    engine = _engine(settlement_schema)
    # 为 cancelled_admission_rolls_back_flushed_request 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 cancelled_admission_rolls_back_flushed_request 准备 flushed 场景数据
    flushed = asyncio.Event()
    # 为 cancelled_admission_rolls_back_flushed_request 准备 calls 场景数据
    calls = 0

    class PausedLifecycle(SqlAlchemyGatewayLifecycle):
        """Expose the flush-to-commit cancellation window without changing database writes."""

        async def _insert_admission(
            self, session: AsyncSession, command: AdmissionCommand
        ) -> tuple[GatewayRequestState, bool]:
            """Wait after production INSERT while the caller still owns the transaction."""
            # 复用并允许修改外层函数的状态 calls
            nonlocal calls
            # 推进 calls 的累计状态，让后续判定包含本轮处理结果
            calls += 1
            # 保留 result 的实际执行结果，供 _insert_admission 核对行为
            result = await super()._insert_admission(session, command)
            # 调用 flushed.set 完成 _insert_admission 此阶段的边界操作
            flushed.set()
            # 等待 asyncio.Event(…).wait 完成 _insert_admission 此阶段的边界操作
            await asyncio.Event().wait()
            # 将 result 交还调用方，作为 _insert_admission 的处理结果
            return result

    # 为 cancelled_admission_rolls_back_flushed_request 准备 task 场景数据
    task = None
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 cancelled_admission_rolls_back_flushed_request 准备 before 场景数据
        before = await financial_snapshot(sessions)
        # 为 cancelled_admission_rolls_back_flushed_request 准备 command 场景数据
        command = admission_command(None)
        # 为 cancelled_admission_rolls_back_flushed_request 准备 task 场景数据
        task = asyncio.create_task(PausedLifecycle(sessions, redis=SimpleNamespace()).admit(command))
        # 等待 asyncio.wait_for 完成 test_cancelled_admission_rolls_back_flushed_request 此阶段的边界操作
        await asyncio.wait_for(flushed.wait(), 10)
        # 调用 task.cancel 完成 test_cancelled_admission_rolls_back_flushed_request 此阶段的边界操作
        task.cancel()
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 cancelled_admission_rolls_back_flushed_request 通过
        with pytest.raises(asyncio.CancelledError):
            # 求值 await task
            await task
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 核对 db.scalar、select(…).where、GatewayRequest.request_id、select、Gatew… 满足 cancelled_admission_rolls_back_fl…
            assert (
                await db.scalar(
                    select(GatewayRequest.id).where(GatewayRequest.request_id == command.request_snapshot["request_id"])
                )
                is None
            )
        # 核对 calls、before、financial_snapshot、sessions 满足 cancelled_admission_rolls_back_flushed_request 的预期契约
        assert calls == 1 and await financial_snapshot(sessions) == before
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Unwind the paused transaction even if an assertion fails before cancellation.
        if task is not None:
            # 调用 task.cancel 完成 test_cancelled_admission_rolls_back_flushed_request 此阶段的边界操作
            task.cancel()
            # 等待 asyncio.gather 完成 test_cancelled_admission_rolls_back_flushed_request 此阶段的边界操作
            await asyncio.gather(task, return_exceptions=True)
        # 完成 engine.dispose 的资源收尾，避免 test_cancelled_admission_rolls_back_flushed_request 结束后继续占用该资源
        await engine.dispose()


async def test_replay_waits_for_request_owner_without_locking_quota(settlement_schema: str) -> None:
    """Replay must coexist with terminal/recovery Request→Quota locking and return current state."""
    # Admit a complete production-shaped row, then race replay with the exact terminal ownership sequence.
    engine = _engine(settlement_schema)
    # 为 replay_waits_for_request_owner_without_locking_quota 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 replay_waits_for_request_owner_without_locking_quota 准备 locking 场景数据
    locking = asyncio.Event()
    # 为 replay_waits_for_request_owner_without_locking_quota 准备 task 场景数据
    task = None

    class WaitingReplay(SqlAlchemyGatewayLifecycle):
        """Signal the point-lock boundary while preserving the real current read."""

        async def _idempotent_request(
            self, session: AsyncSession, command: AdmissionCommand, *, request_pk: int | None = None
        ) -> GatewayRequest | None:
            """Preserve the current read while exposing its request-lock wait to the test."""
            # The terminal owner must still be able to acquire quota after replay starts waiting for Request.
            if request_pk is not None:
                # 调用 locking.set 完成 _idempotent_request 此阶段的边界操作
                locking.set()
            # 将 super(…)._idempotent_request、session、command、request_… 交还调用方，作为 _idempotent_request 的处理结果
            return await super()._idempotent_request(session, command, request_pk=request_pk)

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 replay_waits_for_request_owner_without_locking_quota 准备 command 场景数据
        command = admission_command("terminal-" + uuid4().hex)
        # 为 replay_waits_for_request_owner_without_locking_quota 准备 lifecycle 场景数据
        lifecycle = SqlAlchemyGatewayLifecycle(sessions, redis=SimpleNamespace())
        # 为 replay_waits_for_request_owner_without_locking_quota 准备 (state, _) 场景数据
        state, _ = await lifecycle._admit_once(command)
        # 为 replay_waits_for_request_owner_without_locking_quota 准备 before 场景数据
        before = await financial_snapshot(sessions)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as terminal:
            # 为 replay_waits_for_request_owner_without_locking_quota 准备 row 场景数据
            row = await lifecycle._locked_request(terminal, 1, state.request_id)
            # 为 replay_waits_for_request_owner_without_locking_quota 准备 task 场景数据
            task = asyncio.create_task(WaitingReplay(sessions, redis=SimpleNamespace())._admit_once(command))
            # 等待 asyncio.wait_for 完成 test_replay_waits_for_request_owner_without_locking_quota 此阶段的边界操作
            await asyncio.wait_for(locking.wait(), 10)
            # 等待 asyncio.wait_for 完成 test_replay_waits_for_request_owner_without_locking_quota 此阶段的边界操作
            await asyncio.wait_for(
                terminal.scalar(
                    select(QuotaAccount).where(QuotaAccount.id == command.context.quota_account_id).with_for_update()
                ),
                10,
            )
            # This no-dispatch terminal write must be visible after the waiting replay acquires Request.
            row.status = "failed"
            # 为 replay_waits_for_request_owner_without_locking_quota 准备 row.failure_code 场景数据
            row.failure_code = "no_schedulable_account"
            # 为 replay_waits_for_request_owner_without_locking_quota 准备 row.completed_at 场景数据
            row.completed_at = datetime.now(UTC).replace(tzinfo=None)
        # 为 replay_waits_for_request_owner_without_locking_quota 准备 (replayed_state, replayed) 场景数据
        replayed_state, replayed = await asyncio.wait_for(task, 10)
        # 核对 replayed、replayed_state.status.value 满足 replay_waits_for_request_owner_without_locking_quota 的预期契约
        assert replayed and replayed_state.status.value == "failed"
        # 核对 before、financial_snapshot、sessions 满足 replay_waits_for_request_owner_without_locking_quota 的预期契约
        assert await financial_snapshot(sessions) == before
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 依据 task 区分处理路径，保证 test_replay_waits_for_request_owner_without_locking_quota 只执行适用分支
        if task is not None:
            # 调用 task.cancel 完成 test_replay_waits_for_request_owner_without_locking_quota 此阶段的边界操作
            task.cancel()
            # 等待 asyncio.gather 完成 test_replay_waits_for_request_owner_without_locking_quota 此阶段的边界操作
            await asyncio.gather(task, return_exceptions=True)
        # 完成 engine.dispose 的资源收尾，避免 test_replay_waits_for_request_owner_without_locking_quota 结束后继续占用该资源
        await engine.dispose()
