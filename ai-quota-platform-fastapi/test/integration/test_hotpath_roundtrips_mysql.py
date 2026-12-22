"""Owned MySQL/Redis checks for renewal fences, locked settlement and cumulative audit projection."""

# No deployment settings are used: both endpoints belong to child processes of this fixture.
import asyncio

# 装配 AsyncIterator 依赖，使 test_hotpath_roundtrips_mysql 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 timedelta 依赖，使 test_hotpath_roundtrips_mysql 使用标准接口完成其职责
from datetime import timedelta

# 装配 os 依赖，使 test_hotpath_roundtrips_mysql 使用标准接口完成其职责
import os

# 装配 AsyncMock 依赖，使 test_hotpath_roundtrips_mysql 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_hotpath_roundtrips_mysql 使用标准接口完成其职责
import pytest

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
from redis.asyncio import Redis

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.domains.accounting.gateway_sql，避免在本模块复制其规则
from app.domains.accounting.gateway_sql import SqlAlchemyProviderAttemptPort

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import ProviderAttempt

# 复用真实实现 app.domains.governance.ledger，避免在本模块复制其规则
from app.domains.governance.ledger import QuotaLedgerService

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaReservation

# 复用真实实现 app.domains.governance.repository，避免在本模块复制其规则
from app.domains.governance.repository import SqlAlchemyGovernanceRepository

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit as audit

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEntry as Entry

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEvent as Event

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountLease, ProviderUsageCapReservation

# 复用真实实现 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.contracts import (
    AccountLeaseBackendUnavailableError,
    AccountLeaseFenceError,
    AcquireAccountLeaseCommand,
)

# 复用真实实现 app.domains.supply.scheduler_runtime.redis_account_slots，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.redis_account_slots import RedisAccountLeaseSlotBackend

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import NOW, _engine

# 复用真实实现 test.integration.test_gateway_dispatch_cap_mysql，避免在本模块复制其规则
from test.integration.test_gateway_dispatch_cap_mysql import dispatch_case

# 复用真实实现 test.integration.test_gateway_settlement_gap_mysql，避免在本模块复制其规则
from test.integration.test_gateway_settlement_gap_mysql import fixture_case

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema

# 复用真实实现 test.support.recovery_mysql，避免在本模块复制其规则
from test.support.recovery_mysql import owned_mysql

# 复用真实实现 test.support.redis_server，避免在本模块复制其规则
from test.support.redis_server import owned_redis

# 复用真实实现 test.unit.test_hotpath_roundtrips，避免在本模块复制其规则
from test.unit.test_hotpath_roundtrips import snapshot

# 复用真实实现 test.unit.test_provider_cap_policy_batch，避免在本模块复制其规则
from test.unit.test_provider_cap_policy_batch import _statements


# Explicit opt-in protects developer machines while still requiring genuine database and Redis behavior.
pytestmark = pytest.mark.skipif(os.environ.get("RUN_ISOLATED_MYSQL") != "1", reason="Requires owned MySQL and Redis")


@pytest.fixture(scope="module")
def private_endpoints():
    """Override connection settings only for the lifetime of verified private services."""
    # 把资源使用限定在 owned_mysql('BUSTOKEN_HOTPATH_TEST_PASSWORD'), owned_redis(), pytest.MonkeyPatch.context() 内，退出时交还上下文管理器…
    with (
        owned_mysql("BUSTOKEN_HOTPATH_TEST_PASSWORD") as mysql,
        owned_redis() as cache,
        pytest.MonkeyPatch.context() as patch,
    ):
        # Restore every setting after destroying the owned schemas; no persistent configuration file changes.
        for key, value in {
            "MYSQL_HOST": mysql.host,
            "MYSQL_PORT": mysql.port,
            "MYSQL_USER": mysql.user,
            "MYSQL_PASSWORD": "",
        }.items():
            # 为 private_endpoints 替换此处依赖，使测试输入和外部副作用可控
            patch.setattr(settings, key, value)
        # Expose a factory so pytest failure representations cannot print the ephemeral authentication secret.
        yield lambda: Redis(host="127.0.0.1", port=cache.port, password=cache.password)


@pytest.fixture
async def private_schema(private_endpoints) -> AsyncIterator[str]:
    """Give each correctness test a clean release schema with inert acceptance identities."""
    # Parametrized cases reuse numeric fixture identities; isolate the owned Redis server as well as SQL.
    async with private_endpoints() as cache:
        # 等待 cache.flushdb 完成 private_schema 此阶段的边界操作
        await cache.flushdb()
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 把资源使用限定在 temporary_acceptance_schema() 内，退出时交还上下文管理器收尾
            with temporary_acceptance_schema() as schema:
                # 向调用方逐项交付 schema
                yield schema
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Only the fixture-created loopback process is reachable through this factory.
            await cache.flushdb()


async def versions(sessions, identity: str) -> tuple[int, ...]:
    """Read committed SQL versions from a fresh transaction, outside the exercised renewal."""
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as db:
        # 将 tuple、model、db.scalar、QuotaReservation、ProviderUsageC… 交还调用方，作为 versions 的处理结果
        return tuple(
            [
                await db.scalar(select(model.version).where(model.request_id == identity))
                for model in (QuotaReservation, ProviderUsageCapReservation, AccountLease, ProviderAttempt)
            ]
        )


async def existing_claim(sessions, backend, identity: str):
    """Acquire once during setup; production heartbeat must never invoke acquisition again."""
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as db:
        # 为 existing_claim 准备 lease 场景数据
        lease = await db.scalar(select(AccountLease).where(AccountLease.request_id == identity))
        # 为 existing_claim 准备 acquired 场景数据
        acquired = await backend.acquire(
            AcquireAccountLeaseCommand(
                enterprise_id=lease.enterprise_id,
                scope_key=lease.scope_key,
                account_id=lease.account_id,
                request_id=identity,
                attempt_no=lease.attempt_no,
                lease_id=lease.lease_id,
                max_concurrency=4,
                now=NOW,
                expires_at=NOW + timedelta(minutes=5),
            )
        )
        # 将 acquired.claim 交还调用方，作为 existing_claim 的处理结果
        return acquired.claim


@pytest.mark.parametrize("fault", ["none", "missing", "expired", "stale", "unavailable", "cancel", "commit"])
async def test_atomic_renewal_never_reacquires(private_schema, private_endpoints, fault: str) -> None:
    """Renew once or roll back every SQL responsibility; no failure is allowed to mint a slot."""
    # 为 atomic_renewal_never_reacquires 准备 engine 场景数据
    engine = _engine(private_schema)
    # 为 atomic_renewal_never_reacquires 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 atomic_renewal_never_reacquires 准备 cache 场景数据
    cache = private_endpoints()
    # 为 atomic_renewal_never_reacquires 准备 backend 场景数据
    backend = RedisAccountLeaseSlotBackend(cache)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 atomic_renewal_never_reacquires 准备 command 场景数据
        command = await dispatch_case(sessions, dispatching=True)
        # 为 atomic_renewal_never_reacquires 准备 claim 场景数据
        claim = await existing_claim(sessions, backend, command.request_id)
        # 为 atomic_renewal_never_reacquires 准备 before 场景数据
        before = await versions(sessions, command.request_id)
        # 为 atomic_renewal_never_reacquires 准备 backend.acquire 场景数据
        backend.acquire = AsyncMock(side_effect=AssertionError("renewal must not acquire"))
        # 为 atomic_renewal_never_reacquires 准备 original_read 场景数据
        original_read = backend.read_claim
        # Corrupt/expired/missing state is injected only under this fixture's private Redis keys.
        keys = backend._keys(claim.scope_key, claim.account_id)
        # 依据 fault 区分处理路径，保证 test_atomic_renewal_never_reacquires 只执行适用分支
        if fault == "missing":
            # 等待 cache.hdel 完成 test_atomic_renewal_never_reacquires 此阶段的边界操作
            await cache.hdel(keys[1], claim.lease_id)
            # 等待 cache.zrem 完成 test_atomic_renewal_never_reacquires 此阶段的边界操作
            await cache.zrem(keys[0], claim.lease_id)
        # 依据 fault 区分处理路径，保证 test_atomic_renewal_never_reacquires 只执行适用分支
        elif fault == "expired":
            # 等待 cache.hset 完成 test_atomic_renewal_never_reacquires 此阶段的边界操作
            await cache.hset(keys[1], claim.lease_id, f"{claim.claim_id}|{claim.version}|1")
            # 等待 cache.zadd 完成 test_atomic_renewal_never_reacquires 此阶段的边界操作
            await cache.zadd(keys[0], {claim.lease_id: 1})
        # 依据 fault 区分处理路径，保证 test_atomic_renewal_never_reacquires 只执行适用分支
        elif fault == "stale":

            # 定义异步函数 race，封装此处处理步骤
            async def race(**values):
                # Another Redis writer advances the version between lookup and CAS; the old fence must fail.
                current = await original_read(**values)
                # 等待 backend.heartbeat 完成 race 此阶段的边界操作
                await backend.heartbeat(
                    claim=current, expected_version=current.version, now=NOW, expires_at=NOW + timedelta(minutes=5)
                )
                # 将 current 交还调用方，作为 race 的处理结果
                return current

            # 为 atomic_renewal_never_reacquires 准备 backend.read_claim 场景数据
            backend.read_claim = race
        # 依据 fault 区分处理路径，保证 test_atomic_renewal_never_reacquires 只执行适用分支
        elif fault == "unavailable":
            # 为 atomic_renewal_never_reacquires 准备 backend.read_claim 场景数据
            backend.read_claim = AsyncMock(side_effect=OSError("synthetic backend outage"))
        # 依据 fault 区分处理路径，保证 test_atomic_renewal_never_reacquires 只执行适用分支
        elif fault == "cancel":

            # 定义异步函数 block，封装此处处理步骤
            async def block(**_values):
                # Cancellation must unwind the SQL transaction while its ordered locks are held.
                await asyncio.Event().wait()

            # 为 atomic_renewal_never_reacquires 准备 backend.read_claim 场景数据
            backend.read_claim = block

        class CommitFailure(AsyncSession):
            """Select an isolated session class for a one-time failure after the Redis renewal."""

        # 定义函数 fail_commit，接收 _session
        def fail_commit(_session):
            # 终止 fail_commit 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("synthetic commit failure")

        # 为 atomic_renewal_never_reacquires 准备 factory 场景数据
        factory = sessions
        # 依据 fault 区分处理路径，保证 test_atomic_renewal_never_reacquires 只执行适用分支
        if fault == "commit":

            # The event is attached only to this factory's synchronous session type and removed in finally.
            from sqlalchemy.orm import Session

            class CommitSyncSession(Session):
                """Separate event target prevents injection into setup or verification reads."""

            # 调用 event.listen 完成 test_atomic_renewal_never_reacquires 此阶段的边界操作
            event.listen(CommitSyncSession, "before_commit", fail_commit)
            # 为 atomic_renewal_never_reacquires 准备 factory 场景数据
            factory = async_sessionmaker(
                engine, class_=CommitFailure, sync_session_class=CommitSyncSession, expire_on_commit=False
            )
        # 为 atomic_renewal_never_reacquires 准备 port 场景数据
        port = SqlAlchemyProviderAttemptPort(factory)

        # 定义异步函数 renew，封装此处处理步骤
        async def renew():
            # 将 port.heartbeat、command.enterprise_id、command.request_… 交还调用方，作为 renew 的处理结果
            return await port.heartbeat(
                enterprise_id=command.enterprise_id,
                request_id=command.request_id,
                attempt_no=1,
                at=NOW + timedelta(seconds=1),
                slot_backend=backend,
            )

        # 依据 fault 区分处理路径，保证 test_atomic_renewal_never_reacquires 只执行适用分支
        if fault == "none":
            # Two concurrent callers serialize on SQL ownership, advancing all versions exactly twice.
            with _statements(engine) as queries:
                # 等待 asyncio.wait_for 完成 test_atomic_renewal_never_reacquires 此阶段的边界操作
                await asyncio.wait_for(asyncio.gather(renew(), renew()), 10)
            # 核对 tuple、versions、sessions、command.request_id、value 满足 atomic_renewal_never_reacquires 的预期契约
            assert await versions(sessions, command.request_id) == tuple(value + 2 for value in before)
            # 按此处筛选与映射规则准备 lease_reads，限定后续处理的数据范围
            lease_reads = [sql for sql in queries if "from account_leases" in sql and sql.startswith("select")]
            # 核对 len、lease_reads 满足 atomic_renewal_never_reacquires 的预期契约
            assert len(lease_reads) == 2
            # 保存 restored 的本次读取快照，后续校验以同一份输入为准
            restored = await original_read(
                scope_key=claim.scope_key, account_id=claim.account_id, lease_id=claim.lease_id, now=NOW
            )
            # 核对 restored.claim_id、claim.claim_id、restored.version、claim.version 满足 atomic_renewal_never_reacquires 的预期…
            assert restored.claim_id == claim.claim_id and restored.version == claim.version + 2
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 为 atomic_renewal_never_reacquires 准备 expected 场景数据
            expected = (
                AccountLeaseFenceError
                if fault in {"missing", "expired", "stale"}
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else AccountLeaseBackendUnavailableError
                if fault == "unavailable"
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else TimeoutError
                if fault == "cancel"
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else RuntimeError
            )
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 atomic_renewal_never_reacquires 通过
            with pytest.raises(expected):
                # 等待 asyncio.wait_for 完成 test_atomic_renewal_never_reacquires 此阶段的边界操作
                await asyncio.wait_for(renew(), 0.2 if fault == "cancel" else 10)
            # 核对 before、versions、sessions、command.request_id 满足 atomic_renewal_never_reacquires 的预期契约
            assert await versions(sessions, command.request_id) == before
            # 依据 fault 区分处理路径，保证 test_atomic_renewal_never_reacquires 只执行适用分支
            if fault == "commit":
                # 通过 event.remove 维护 test_atomic_renewal_never_reacquires 的阶段集合，使后续成员处理基于最新状态
                event.remove(CommitSyncSession, "before_commit", fail_commit)
                # Redis may have advanced before the DB rollback; the next locked renewal remains recoverable.
                port = SqlAlchemyProviderAttemptPort(sessions)
                # 等待 renew 完成 test_atomic_renewal_never_reacquires 此阶段的边界操作
                await renew()
                # 核对 tuple、versions、sessions、command.request_id、value 满足 atomic_renewal_never_reacquires 的预期契约
                assert await versions(sessions, command.request_id) == tuple(value + 1 for value in before)
        # 核对 atomic_renewal_never_reacquires 的调用或失败契约，防止仅返回成功而漏验副作用
        backend.acquire.assert_not_awaited()
        # 核对 engine.pool.checkedout 满足 atomic_renewal_never_reacquires 的预期契约
        assert engine.pool.checkedout() == 0
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 cache.aclose 的资源收尾，避免 test_atomic_renewal_never_reacquires 结束后继续占用该资源
        await cache.aclose()
        # 完成 engine.dispose 的资源收尾，避免 test_atomic_renewal_never_reacquires 结束后继续占用该资源
        await engine.dispose()


async def test_settlement_locks_each_balance_once(private_schema) -> None:
    """Real InnoDB settlement removes two repeated SELECTs while replay preserves the exact balance."""
    # 为 settlement_locks_each_balance_once 准备 engine 场景数据
    engine = _engine(private_schema)
    # 为 settlement_locks_each_balance_once 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 settlement_locks_each_balance_once 准备 (instruction, _account) 场景数据
        instruction, _account = await fixture_case(sessions)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 把资源使用限定在 _statements(engine) 内，退出时交还上下文管理器收尾
            with _statements(engine) as statements:
                # 等待 QuotaLedgerService(…).settle 完成 test_settlement_locks_each_balance_once 此阶段的边界操作
                await QuotaLedgerService(SqlAlchemyGovernanceRepository(db)).settle(1, instruction)
            # 核对 len、sql、statements 满足 settlement_locks_each_balance_once 的预期契约
            assert len([sql for sql in statements if "from quota_accounts" in sql and "for update" in sql]) == 1
            # 核对 len、sql、statements 满足 settlement_locks_each_balance_once 的预期契约
            assert (
                len([sql for sql in statements if "from quota_balance_projections" in sql and "for update" in sql]) == 1
            )
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 等待 QuotaLedgerService(…).settle 完成 test_settlement_locks_each_balance_once 此阶段的边界操作
            await QuotaLedgerService(SqlAlchemyGovernanceRepository(db)).settle(1, instruction)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_settlement_locks_each_balance_once 结束后继续占用该资源
        await engine.dispose()


async def test_audit_coalescing_retains_events_and_atomic_ack(private_schema, monkeypatch, tmp_path) -> None:
    """Twenty raw events survive; only the last cumulative projection is written and all ack together."""
    # 为 audit_coalescing_retains_events_and_atomic_ack 准备 engine 场景数据
    engine = _engine(private_schema)
    # 为 audit_coalescing_retains_events_and_atomic_ack 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 audit_coalescing_retains_events_and_atomic_ack 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "async_session", sessions)
    # 为 audit_coalescing_retains_events_and_atomic_ack 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "request_audit_session", sessions)
    # 为 audit_coalescing_retains_events_and_atomic_ack 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "REQUEST_AUDIT_SPOOL_DIRECTORY", str(tmp_path))
    # 为 audit_coalescing_retains_events_and_atomic_ack 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "AUDIT_OUTBOX_BATCH_SIZE", 100)
    # 为 audit_coalescing_retains_events_and_atomic_ack 准备 original 场景数据
    original = audit.project_snapshots
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 调用 db.add_all 完成 test_audit_coalescing_retains_events_and_atomic_ack 此阶段的边界操作
            db.add_all(
                [
                    Event(entry_id="coalesced", sequence=i, enterprise_id=7, snapshot=snapshot(i, reason=str(i)))
                    for i in range(1, 21)
                ]
            )

        # 定义异步函数 fail_after_write，接收 db, values
        async def fail_after_write(db, values):
            # 等待 original 完成 fail_after_write 此阶段的边界操作
            await original(db, values)
            # 终止 fail_after_write 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("synthetic acknowledgement failure")

        # 为 audit_coalescing_retains_events_and_atomic_ack 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(audit, "project_snapshots", fail_after_write)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 audit_coalescing_retains_events_and_atomic_ack 通过
        with pytest.raises(RuntimeError, match="acknowledgement"):
            # 等待 audit.run_request_audit_pass 完成 test_audit_coalescing_retains_events_and_atomic_ack 此阶段的边界操作
            await audit.run_request_audit_pass()
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 核对 db.get、Entry 满足 audit_coalescing_retains_events_and_atomic_ack 的预期契约
            assert await db.get(Entry, "coalesced") is None
            # 核对 all、row.projected_at、Await.all、db.scalars、select 满足 audit_coalescing_retains_events_and_atomic_ack 的预期…
            assert all(row.projected_at is None for row in (await db.scalars(select(Event))).all())
        # 为 audit_coalescing_retains_events_and_atomic_ack 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(audit, "project_snapshots", original)
        # 把资源使用限定在 _statements(engine) 内，退出时交还上下文管理器收尾
        with _statements(engine) as statements:
            # 核对 audit.run_request_audit_pass 满足 audit_coalescing_retains_events_and_atomic_ack 的预期契约
            assert await audit.run_request_audit_pass() == {"recovered": 0, "projected": 20}
        # 核对 len、sql、statements、sql.startswith 满足 audit_coalescing_retains_events_and_atomic_ack 的预期契约
        assert len([sql for sql in statements if sql.startswith("insert into request_audit_entries")]) == 1
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 保留 result 的实际执行结果，供 audit_coalescing_retains_events_and_atomic_ack 核对行为
            result = await db.get(Entry, "coalesced")
            # 核对 result.sequence、result.reason 满足 audit_coalescing_retains_events_and_atomic_ack 的预期契约
            assert result.sequence == 20 and result.reason == "20"
            # 按查询约定提取 events，让后续逻辑区分空结果和实际记录
            events = (await db.scalars(select(Event))).all()
            # 核对 all、len、events、value.projected_at 满足 audit_coalescing_retains_events_and_atomic_ack 的预期契约
            assert len(events) == 20 and all(value.projected_at is not None for value in events)
            # 核对 list、value.snapshot、events、range 满足 audit_coalescing_retains_events_and_atomic_ack 的预期契约
            assert [value.snapshot["sequence"] for value in events] == list(range(1, 21))
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_audit_coalescing_retains_events_and_atomic_ack 结束后继续占用该资源
        await engine.dispose()


async def test_existing_rr_settlement_races_remain_safe(private_schema) -> None:
    """Exercise the captured gap-lock and stale ORM read-view regressions on the new private posting path."""

    # Reuse the real concurrent transaction schedules, including a conflicting replay amount.
    from test.integration.test_gateway_settlement_gap_mysql import (
        test_independent_accounts_settle_without_absent_key_gap_deadlocks,
        test_old_rr_snapshot_replays_or_conflicts_without_double_debit,
    )

    # 等待 test_independent_accounts_settle_without_absent_key_gap_deadlocks 完成 test_existing_rr_settlement_races_remain_…
    await test_independent_accounts_settle_without_absent_key_gap_deadlocks(private_schema)
    # 逐轮处理 此处限定的输入，使 test_existing_rr_settlement_races_remain_safe 按声明的范围推进
    for amount in ("1", "2"):
        # 等待 test_old_rr_snapshot_replays_or_conflicts_without_double_debit 完成 test_existing_rr_settlement_races_remain…
        await test_old_rr_snapshot_replays_or_conflicts_without_double_debit(private_schema, amount)


async def test_existing_cap_lock_order_remains_safe(private_schema) -> None:
    """Retain dispatch and heartbeat's exact-provider lock ordering and failed-binding rollback."""

    # 复用真实实现 test.integration.test_gateway_dispatch_cap_mysql，避免在本模块复制其规则
    from test.integration.test_gateway_dispatch_cap_mysql import (
        test_cap_insert_does_not_deadlock_network_fence,
        test_missing_bound_provider_fails_closed,
    )

    # Both transitions contend with real INSERT-intention locks; no retries can hide a deadlock.
    for operation in ("mark_dispatching", "heartbeat"):
        # 等待 test_cap_insert_does_not_deadlock_network_fence 完成 test_existing_cap_lock_order_remains_safe 此阶段的边界操作
        await test_cap_insert_does_not_deadlock_network_fence(private_schema, operation)
        # 等待 test_missing_bound_provider_fails_closed 完成 test_existing_cap_lock_order_remains_safe 此阶段的边界操作
        await test_missing_bound_provider_fails_closed(private_schema, operation)


async def test_mysql_sparse_and_reordered_audit_snapshots(private_schema) -> None:
    """Compare every stored column against sequential writes across sparse, NULL and old deliveries."""

    # 复用真实实现 test.integration.test_request_audit_batch_mysql，避免在本模块复制其规则
    from test.integration.test_request_audit_batch_mysql import (
        test_ordered_batches_equal_single_writes_for_shapes_nulls_and_replays,
    )

    # The reference rolls back each branch, so comparison never overwrites its own expected state.
    await test_ordered_batches_equal_single_writes_for_shapes_nulls_and_replays(private_schema)
