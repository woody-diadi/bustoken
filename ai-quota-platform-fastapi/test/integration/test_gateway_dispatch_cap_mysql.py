"""Real RR dispatch/heartbeat races against an adjacent provider-cap INSERT."""

# These tests own a disposable schema and retain production SQL, constraints and transaction boundaries.
import asyncio

# 装配 AsyncIterator 依赖，使 test_gateway_dispatch_cap_mysql 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 asynccontextmanager 依赖，使 test_gateway_dispatch_cap_mysql 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 装配 replace 依赖，使 test_gateway_dispatch_cap_mysql 使用标准接口完成其职责
from dataclasses import replace

# 装配 Decimal 依赖，使 test_gateway_dispatch_cap_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any 依赖，使 test_gateway_dispatch_cap_mysql 使用标准接口完成其职责
from typing import Any

# 装配 uuid4 依赖，使 test_gateway_dispatch_cap_mysql 使用标准接口完成其职责
from uuid import uuid4

# 装配 pytest 依赖，使 test_gateway_dispatch_cap_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import GatewayStateError

# 复用真实实现 app.domains.accounting.gateway_sql，避免在本模块复制其规则
from app.domains.accounting.gateway_sql import SqlAlchemyProviderAttemptPort

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt

# 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import ModelCollectionSource

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaReservation

# 复用真实实现 app.domains.supply.model_identity，避免在本模块复制其规则
from app.domains.supply.model_identity import binding_endpoint_identity

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    AccountLease,
    AccountPool,
    AccountPoolMembership,
    Provider,
    ProviderAccount,
    ProviderUsageCapProjection,
    ProviderUsageCapReservation,
)

# 复用真实实现 app.domains.supply.provider_cap_repository，避免在本模块复制其规则
from app.domains.supply.provider_cap_repository import SqlAlchemyProviderCapRepository

# 复用真实实现 app.domains.supply.provider_caps，避免在本模块复制其规则
from app.domains.supply.provider_caps import ProviderCapReservationService, ReserveProviderCapCommand

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import NOW, _engine

# 复用真实实现 test.integration.test_provider_cap_gap_mysql，避免在本模块复制其规则
from test.integration.test_provider_cap_gap_mysql import cap_case

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import clone

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import settlement_schema as settlement_schema


# SQLite cannot expose the reservation next-key / projection / insert-intention cycle.
pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


async def dispatch_case(
    sessions: async_sessionmaker[AsyncSession], *, dispatching: bool = False
) -> ReserveProviderCapCommand:
    """Create a legal prepared attempt with quota, cap and lease ownership."""
    # Sort the later insertion immediately before the existing reservation's unique-key prefix.
    command = await cap_case(sessions, live=True)
    # 为 dispatch_case 准备 identity 场景数据
    identity = "dispatch-gap-" + uuid4().hex + "-b"
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as db:
        # 为 dispatch_case 准备 request 场景数据
        request = await db.scalar(select(GatewayRequest).where(GatewayRequest.request_id == command.request_id))
        # 为 dispatch_case 准备 request.request_id 场景数据
        request.request_id = identity
        # 为 dispatch_case 准备 request.client_idempotency_key 场景数据
        request.client_idempotency_key = identity
        # 为 dispatch_case 准备 request.status 场景数据
        request.status = "reserved"
        # 为 dispatch_case 准备 request.billable_attempt_count 场景数据
        request.billable_attempt_count = 1
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 为 dispatch_case 准备 command 场景数据
        command = replace(command, request_id=identity, authorized_quota_eq=Decimal(1))
        # Reserve through the real repository so its projection and monetary snapshot agree.
        await ProviderCapReservationService(SqlAlchemyProviderCapRepository(db)).reserve(command)
        # 为 dispatch_case 准备 quota 场景数据
        quota = clone(
            await db.get(QuotaReservation, 7101),
            request_id=identity,
            access_key_id=command.access_key_id,
            quota_account_id=request.quota_account_id,
            quota_cycle_id=command.quota_cycle_id,
            status="active",
            expires_at=command.expires_at.replace(tzinfo=None),
        )
        # 通过 db.add 维护 dispatch_case 的阶段集合，使后续成员处理基于最新状态
        db.add(quota)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # The provider binding is immutable after preparation; no external upstream is involved.
        attempt = clone(
            await db.get(ProviderAttempt, 7002),
            request_id=identity,
            provider_id=command.provider_id,
            status="dispatching" if dispatching else "prepared",
            may_have_consumed=dispatching,
            # Keep the frozen pricing bundle bound to this request's own reservation.
            quota_reservation_id=quota.id,
            upstream_idempotency_key=identity,
            dispatch_started_at=None,
            terminal_at=None,
        )
        # Preparation freezes the actual source endpoint before the production network fence.
        account = await db.get(ProviderAccount, attempt.account_id)
        # 为 dispatch_case 准备 provider 场景数据
        provider = await db.get(Provider, attempt.provider_id)
        # 为 dispatch_case 准备 binding 场景数据
        binding = await db.get(ProviderAccountModel, attempt.account_model_binding_id)
        # 为 dispatch_case 准备 source 场景数据
        source = await db.get(ModelCollectionSource, attempt.collection_source_id)
        # 为 dispatch_case 准备 endpoint 场景数据
        endpoint = binding_endpoint_identity(account, provider)
        # 为 dispatch_case 准备 account.manual_status 场景数据
        account.manual_status = "enabled"
        # 为 dispatch_case 准备 pool 场景数据
        pool = await db.get(AccountPool, attempt.target_pool_id)
        # 为 dispatch_case 准备 pool.status 场景数据
        pool.status = "active"
        # 为 dispatch_case 准备 membership 场景数据
        membership = await db.scalar(
            select(AccountPoolMembership).where(
                AccountPoolMembership.pool_id == pool.id, AccountPoolMembership.account_id == account.id
            )
        )
        # 为 dispatch_case 准备 membership.enabled 场景数据
        membership.enabled = True
        # 为 dispatch_case 准备 binding.is_active 场景数据
        binding.is_active = True
        # 为 dispatch_case 准备 binding.is_manually_disabled 场景数据
        binding.is_manually_disabled = False
        # 为 dispatch_case 准备 binding.discovery_status 场景数据
        binding.discovery_status = "available"
        # 为 dispatch_case 准备 binding.endpoint_identity, source.endpoint_identity 场景数据
        binding.endpoint_identity = source.endpoint_identity = endpoint
        # 为 dispatch_case 准备 attempt.pricing_snapshot 场景数据
        attempt.pricing_snapshot = {
            **attempt.pricing_snapshot,
            "binding_endpoint_identity": endpoint,
            "protocol": "openai_chat",
        }
        # 为 dispatch_case 准备 lease 场景数据
        lease = AccountLease(
            enterprise_id=command.enterprise_id if attempt.account_scope_key.startswith("enterprise:") else None,
            scope="enterprise" if attempt.account_scope_key.startswith("enterprise:") else "system",
            scope_key=attempt.account_scope_key,
            account_id=attempt.account_id,
            request_id=identity,
            attempt_no=1,
            lease_id=uuid4().hex,
            acquired_at=NOW.replace(tzinfo=None),
            released_at=None,
            expires_at=command.expires_at.replace(tzinfo=None),
        )
        # 调用 db.add_all 完成 dispatch_case 此阶段的边界操作
        db.add_all([attempt, lease])
    # 将 command 交还调用方，作为 dispatch_case 的处理结果
    return command


@pytest.mark.parametrize("operation", ["mark_dispatching", "heartbeat"])
async def test_cap_insert_does_not_deadlock_network_fence(settlement_schema: str, operation: str) -> None:
    """Force the captured two-transaction cycle through each complete production method."""
    # 为 cap_insert_does_not_deadlock_network_fence 准备 engine 场景数据
    engine = _engine(settlement_schema)
    # 为 cap_insert_does_not_deadlock_network_fence 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 cap_insert_does_not_deadlock_network_fence 准备 (projection_locked, cap_locked) 场景数据
    projection_locked, cap_locked = asyncio.Event(), asyncio.Event()

    class PausingSession(AsyncSession):
        """Pause at the projection query after the actual cap locking read has completed."""

        # 定义异步函数 execute，接收 self, statement
        async def execute(self, statement: Any, *args: Any, **kwargs: Any) -> Any:
            # Match only this port's projection read, without changing any SQL or returned data.
            entities = [entry.get("entity") for entry in getattr(statement, "column_descriptions", ())]
            # 依据 ProviderUsageCapProjection、entities 区分处理路径，保证 execute 只执行适用分支
            if ProviderUsageCapProjection in entities:
                # 调用 cap_locked.set 完成 execute 此阶段的边界操作
                cap_locked.set()
                # 等待 asyncio.wait_for 完成 execute 此阶段的边界操作
                await asyncio.wait_for(projection_locked.wait(), 10)
            # 将 super(…).execute、statement、args、kwargs、super 交还调用方，作为 execute 的处理结果
            return await super().execute(statement, *args, **kwargs)

    class PausingRepository(SqlAlchemyProviderCapRepository):
        """Hold the real projection guard until dispatch has locked its own cap."""

        # 定义异步函数 guard，接收 self
        @asynccontextmanager
        async def guard(self, *args: Any, **kwargs: Any) -> AsyncIterator[None]:
            # The pending new reservation is a different request sharing the same cap dimension.
            async with super().guard(*args, **kwargs):
                # 调用 projection_locked.set 完成 guard 此阶段的边界操作
                projection_locked.set()
                # 等待 asyncio.wait_for 完成 guard 此阶段的边界操作
                await asyncio.wait_for(cap_locked.wait(), 10)
                # 向调用方逐项交付 空值
                yield

    # 定义异步函数 reserve，接收 command
    async def reserve(command: ReserveProviderCapCommand) -> Any:
        # No retry wrapper or isolation change can hide a deadlock victim.
        async with sessions.begin() as db:
            # 核对 db.scalar、text 满足 reserve 的预期契约
            assert await db.scalar(text("SELECT @@transaction_isolation")) == "REPEATABLE-READ"
            # 将 ProviderCapReservationService(…).reserve、command、Prov… 交还调用方，作为 reserve 的处理结果
            return await ProviderCapReservationService(PausingRepository(db)).reserve(command)

    # 定义异步函数 dispatch，接收 command
    async def dispatch(command: ReserveProviderCapCommand) -> Any:
        # Ensure the competing projection lock is already held before the port takes the cap lock.
        await asyncio.wait_for(projection_locked.wait(), 10)
        # 为 dispatch 准备 factory 场景数据
        factory = async_sessionmaker(engine, class_=PausingSession, expire_on_commit=False)
        # 为 dispatch 准备 port 场景数据
        port = SqlAlchemyProviderAttemptPort(factory)
        # 将 getattr、port、operation、command.enterprise_id、command.… 交还调用方，作为 dispatch 的处理结果
        return await getattr(port, operation)(
            enterprise_id=command.enterprise_id, request_id=command.request_id, attempt_no=1, at=NOW
        )

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 cap_insert_does_not_deadlock_network_fence 准备 command 场景数据
        command = await dispatch_case(sessions, dispatching=operation == "heartbeat")
        # 为 cap_insert_does_not_deadlock_network_fence 准备 incoming 场景数据
        incoming = replace(command, request_id=command.request_id[:-1] + "a")
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # Distinct gateway rows retain the real foreign keys without serializing the contenders.
            request = await db.scalar(select(GatewayRequest).where(GatewayRequest.request_id == command.request_id))
            # 通过 db.add 维护 test_cap_insert_does_not_deadlock_network_fence 的阶段集合，使后续成员处理基于最新状态
            db.add(clone(request, request_id=incoming.request_id, client_idempotency_key=incoming.request_id))
        # 保留 results 的实际执行结果，供 cap_insert_does_not_deadlock_network_fence 核对行为
        results = await asyncio.wait_for(
            asyncio.gather(reserve(incoming), dispatch(command), return_exceptions=True), 30
        )
        # 核对 result、results、isinstance、BaseException 满足 cap_insert_does_not_deadlock_network_fence 的预期契约
        assert not [result for result in results if isinstance(result, BaseException)], results
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # Both authorizations count once; the network fence and heartbeat retain their original effects.
            projection = await SqlAlchemyProviderCapRepository(db).projection(command)
            # 核对 projection.inflight_quota_eq、Decimal 满足 cap_insert_does_not_deadlock_network_fence 的预期契约
            assert projection.inflight_quota_eq == Decimal(2)
            # 为 cap_insert_does_not_deadlock_network_fence 准备 attempt 场景数据
            attempt = await db.scalar(select(ProviderAttempt).where(ProviderAttempt.request_id == command.request_id))
            # 核对 attempt.status、attempt.may_have_consumed 满足 cap_insert_does_not_deadlock_network_fence 的预期契约
            assert attempt.status == "dispatching" and attempt.may_have_consumed is True
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # A replay after the race cannot create a third monetary reservation.
            replay = await ProviderCapReservationService(SqlAlchemyProviderCapRepository(db)).reserve(incoming)
            # 核对 replay.id、results[索引].id、results 满足 cap_insert_does_not_deadlock_network_fence 的预期契约
            assert replay.id == results[0].id
            # 核对 Await.inflight_quota_eq、Decimal、SqlAlchemyProviderCapRepository(… 满足 cap_insert_does_not_deadlock_netw…
            assert (await SqlAlchemyProviderCapRepository(db).projection(command)).inflight_quota_eq == Decimal(2)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Only this fixture's connections and random schema are released.
        await engine.dispose()


@pytest.mark.parametrize("operation", ["mark_dispatching", "heartbeat"])
async def test_missing_bound_provider_fails_closed(settlement_schema: str, operation: str) -> None:
    """An unrelated provider's reservation cannot authorize the immutable attempt binding."""
    # 为 missing_bound_provider_fails_closed 准备 engine 场景数据
    engine = _engine(settlement_schema)
    # 为 missing_bound_provider_fails_closed 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 missing_bound_provider_fails_closed 准备 command 场景数据
        command = await dispatch_case(sessions, dispatching=operation == "heartbeat")
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # Keep a cap under the same request prefix but make the attempt point to another legal provider.
            attempt = await db.scalar(select(ProviderAttempt).where(ProviderAttempt.request_id == command.request_id))
            # 为 missing_bound_provider_fails_closed 准备 attempt.provider_id 场景数据
            attempt.provider_id = 1002
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 missing_bound_provider_fails_closed 通过
        with pytest.raises(GatewayStateError, match="provider_cap_reservation_inactive"):
            # 等待 getattr(…) 完成 test_missing_bound_provider_fails_closed 此阶段的边界操作
            await getattr(SqlAlchemyProviderAttemptPort(sessions), operation)(
                enterprise_id=command.enterprise_id, request_id=command.request_id, attempt_no=1, at=NOW
            )
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # Rejection must leave the original cap money and attempt fence untouched.
            cap = await db.scalar(
                select(ProviderUsageCapReservation).where(ProviderUsageCapReservation.request_id == command.request_id)
            )
            # 为 missing_bound_provider_fails_closed 准备 attempt 场景数据
            attempt = await db.scalar(select(ProviderAttempt).where(ProviderAttempt.request_id == command.request_id))
            # 为 missing_bound_provider_fails_closed 准备 quota 场景数据
            quota = await db.scalar(select(QuotaReservation).where(QuotaReservation.request_id == command.request_id))
            # 核对 cap.authorized_quota_eq、cap.version、Decimal 满足 missing_bound_provider_fails_closed 的预期契约
            assert cap.authorized_quota_eq == Decimal(1) and cap.version == 1
            # Heartbeat writes quota before probing cap; a rejected binding must roll those writes back too.
            assert quota.version == 1 and quota.expires_at == command.expires_at.replace(tzinfo=None)
            # 核对 attempt.status、operation 满足 missing_bound_provider_fails_closed 的预期契约
            assert attempt.status == ("dispatching" if operation == "heartbeat" else "prepared")
            # 核对 attempt.may_have_consumed、operation 满足 missing_bound_provider_fails_closed 的预期契约
            assert attempt.may_have_consumed is (operation == "heartbeat")
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_missing_bound_provider_fails_closed 结束后继续占用该资源
        await engine.dispose()
