"""Independent collection acceptance using real MySQL joins and live revocation checks."""

# 装配 pytest 依赖，使 test_collection_candidates_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import IntegrityError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Session

# 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import CollectionAlias, ModelCollectionSource

# 复用真实实现 app.domains.supply.collection_candidates，避免在本模块复制其规则
from app.domains.supply.collection_candidates import resolve_collection_candidates, validate_frozen_collection_candidate

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountPoolMembership, ProviderAccount

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel

# 复用真实实现 test.support.collection_mysql，避免在本模块复制其规则
from test.support.collection_mysql import async_database, collection_database, collection_fixture, policy_for


# 定义函数 database，封装此处处理步骤
@pytest.fixture
def database():
    # 把资源使用限定在 collection_database() 内，退出时交还上下文管理器收尾
    with collection_database() as engine:
        # 向调用方逐项交付 engine
        yield engine


# 验证 mixed_capability_multiple_pools_and_explicit_target_boundary 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_mixed_capability_multiple_pools_and_explicit_target_boundary(database):
    # 为 mixed_capability_multiple_pools_and_explicit_target_boundary 准备 fixture 场景数据
    fixture = collection_fixture(database)
    # 为 mixed_capability_multiple_pools_and_explicit_target_boundary 准备 (engine, sessions) 场景数据
    engine, sessions = async_database(database)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 mixed_capability_multiple_pools_and_explicit_target_boundary 准备 astra 场景数据
            astra = await resolve_collection_candidates(
                db, 7101, fixture.collections[0].id, policy_for(fixture), "openai_chat"
            )
            # 为 mixed_capability_multiple_pools_and_explicit_target_boundary 准备 sol 场景数据
            sol = await resolve_collection_candidates(
                db, 7101, fixture.collections[1].id, policy_for(fixture, 1), "openai_chat"
            )
            # 核对 fixture.accounts[索引].id、row、astra、fixture.accounts 满足 mixed_capability_multiple_pools_and_explicit_tar…
            assert [row["provider_account_id"] for row in astra] == [fixture.accounts[0].id]
            # 核对 a.id、row、sol、fixture.accounts 满足 mixed_capability_multiple_pools_and_explicit_target_boundary 的预期契约
            assert {row["provider_account_id"] for row in sol} == {a.id for a in fixture.accounts}
            # 核对 len、sol 满足 mixed_capability_multiple_pools_and_explicit_target_boundary 的预期契约
            assert len(sol) == 2, "multiple memberships must never create multiple account capacity"
            # 核对 row、sol 满足 mixed_capability_multiple_pools_and_explicit_target_boundary 的预期契约
            assert {row["provider_model_name"] for row in sol} == {"sol"}
            # 核对 resolve_collection_candidates、db、fixture.collections[索引].id、poli… 满足 mixed_capability_multiple_pools_a…
            assert (
                await resolve_collection_candidates(
                    db, 7101, fixture.collections[0].id, policy_for(fixture, pools=[]), "openai_chat"
                )
                == []
            ), "no implicit default pool fallback"
            # 核对 resolve_collection_candidates、db、fixture.collections[索引].id、poli… 满足 mixed_capability_multiple_pools_a…
            assert (
                await resolve_collection_candidates(
                    db, 7102, fixture.collections[0].id, policy_for(fixture), "openai_chat"
                )
                == []
            )
        # Split the same actual accounts across pools; selecting B's pool cannot invent astra capability.
        with Session(database) as db:
            # 逐轮处理 fixture.accounts、fixture.pools，使 test_mixed_capability_multiple_pools_and_explicit_target_boundary 按…
            for account, excluded_pool in (
                (fixture.accounts[0], fixture.pools[1]),
                (fixture.accounts[1], fixture.pools[0]),
            ):
                # 调用 db.execute 完成 test_mixed_capability_multiple_pools_and_explicit_target_boundary 此阶段的边界操作
                db.execute(
                    update(AccountPoolMembership)
                    .where(
                        AccountPoolMembership.account_id == account.id,
                        AccountPoolMembership.pool_id == excluded_pool.id,
                    )
                    .values(enabled=False)
                )
            # 提交事务，使本次数据库变更生效
            db.commit()
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 mixed_capability_multiple_pools_and_explicit_target_boundary 准备 only_b 场景数据
            only_b = await resolve_collection_candidates(
                db, 7101, fixture.collections[0].id, policy_for(fixture, pools=[fixture.pools[1]]), "openai_chat"
            )
            # 为 mixed_capability_multiple_pools_and_explicit_target_boundary 准备 split_astra 场景数据
            split_astra = await resolve_collection_candidates(
                db, 7101, fixture.collections[0].id, policy_for(fixture), "openai_chat"
            )
            # 为 mixed_capability_multiple_pools_and_explicit_target_boundary 准备 split_sol 场景数据
            split_sol = await resolve_collection_candidates(
                db, 7101, fixture.collections[1].id, policy_for(fixture, 1), "openai_chat"
            )
            # 核对 only_b 满足 mixed_capability_multiple_pools_and_explicit_target_boundary 的预期契约
            assert only_b == []
            # 核对 fixture.accounts[索引].id、row、split_astra、fixture.accounts 满足 mixed_capability_multiple_pools_and_explic…
            assert [row["provider_account_id"] for row in split_astra] == [fixture.accounts[0].id]
            # 核对 account.id、row、split_sol、fixture.accounts 满足 mixed_capability_multiple_pools_and_explicit_target_bound…
            assert {row["provider_account_id"] for row in split_sol} == {account.id for account in fixture.accounts}
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_mixed_capability_multiple_pools_and_explicit_target_boundary 结束后继续占用该资源
        await engine.dispose()


# 验证 frozen_source_rechecks_revocation_and_identity 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "mutation", ["source_disabled", "binding_disabled", "endpoint_changed", "remote_changed", "membership_disabled"]
)
async def test_frozen_source_rechecks_revocation_and_identity(database, mutation):
    # 为 frozen_source_rechecks_revocation_and_identity 准备 fixture 场景数据
    fixture = collection_fixture(database)
    # 为 frozen_source_rechecks_revocation_and_identity 准备 (engine, sessions) 场景数据
    engine, sessions = async_database(database)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 frozen_source_rechecks_revocation_and_identity 准备 candidate 场景数据
            candidate = (
                await resolve_collection_candidates(
                    db, 7101, fixture.collections[0].id, policy_for(fixture), "openai_chat"
                )
            )[0]
            # 核对 validate_frozen_collection_candidate、db、fixture.collections[索引].… 满足 frozen_source_rechecks_revocation…
            assert await validate_frozen_collection_candidate(db, 7101, fixture.collections[0].id, candidate)
        # Separate connection represents another worker committing a revocation after admission.
        with Session(database) as db:
            # 依据 mutation 区分处理路径，保证 test_frozen_source_rechecks_revocation_and_identity 只执行适用分支
            if mutation == "source_disabled":
                # 调用 db.execute 完成 test_frozen_source_rechecks_revocation_and_identity 此阶段的边界操作
                db.execute(
                    update(ModelCollectionSource)
                    .where(ModelCollectionSource.id == candidate["collection_source_id"])
                    .values(status="disabled")
                )
            # 依据 mutation 区分处理路径，保证 test_frozen_source_rechecks_revocation_and_identity 只执行适用分支
            elif mutation == "binding_disabled":
                # 调用 db.execute 完成 test_frozen_source_rechecks_revocation_and_identity 此阶段的边界操作
                db.execute(
                    update(ProviderAccountModel)
                    .where(ProviderAccountModel.id == candidate["account_model_binding_id"])
                    .values(is_manually_disabled=True)
                )
            # 依据 mutation 区分处理路径，保证 test_frozen_source_rechecks_revocation_and_identity 只执行适用分支
            elif mutation == "endpoint_changed":
                # 调用 db.execute 完成 test_frozen_source_rechecks_revocation_and_identity 此阶段的边界操作
                db.execute(
                    update(ProviderAccount)
                    .where(ProviderAccount.id == candidate["provider_account_id"])
                    .values(base_url="http://127.0.0.1:18082/v1")
                )
            # 依据 mutation 区分处理路径，保证 test_frozen_source_rechecks_revocation_and_identity 只执行适用分支
            elif mutation == "remote_changed":
                # 调用 db.execute 完成 test_frozen_source_rechecks_revocation_and_identity 此阶段的边界操作
                db.execute(
                    update(ProviderAccountModel)
                    .where(ProviderAccountModel.id == candidate["account_model_binding_id"])
                    .values(remote_model_id="different")
                )
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 调用 db.execute 完成 test_frozen_source_rechecks_revocation_and_identity 此阶段的边界操作
                db.execute(
                    update(AccountPoolMembership)
                    .where(AccountPoolMembership.pool_id == candidate["target_pool_id"])
                    .values(enabled=False)
                )
            # 提交事务，使本次数据库变更生效
            db.commit()
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 核对 validate_frozen_collection_candidate、db、fixture.collections[索引].… 满足 frozen_source_rechecks_revocation…
            assert not await validate_frozen_collection_candidate(db, 7101, fixture.collections[0].id, candidate)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_frozen_source_rechecks_revocation_and_identity 结束后继续占用该资源
        await engine.dispose()


# 验证 candidate_query_count_does_not_scale_with_memberships 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_candidate_query_count_does_not_scale_with_memberships(database):
    # 为 candidate_query_count_does_not_scale_with_memberships 准备 fixture 场景数据
    fixture = collection_fixture(database, count=40, pools=4)
    # 为 candidate_query_count_does_not_scale_with_memberships 准备 (engine, sessions) 场景数据
    engine, sessions = async_database(database)
    # 为 candidate_query_count_does_not_scale_with_memberships 准备 queries 场景数据
    queries = []
    # 调用 event.listen 完成 test_candidate_query_count_does_not_scale_with_memberships 此阶段的边界操作
    event.listen(engine.sync_engine, "before_cursor_execute", lambda *args: queries.append(args[2]))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 candidate_query_count_does_not_scale_with_memberships 准备 candidates 场景数据
            candidates = await resolve_collection_candidates(
                db, 7101, fixture.collections[1].id, policy_for(fixture, 1), "openai_chat"
            )
            # 核对 len、candidates 满足 candidate_query_count_does_not_scale_with_memberships 的预期契约
            assert len(candidates) == 40
            # 核对 len、queries 满足 candidate_query_count_does_not_scale_with_memberships 的预期契约
            assert len(queries) <= 3, "candidate construction must stay batched, not per-account SQL"
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_candidate_query_count_does_not_scale_with_memberships 结束后继续占用该资源
        await engine.dispose()


# 验证 database_rejects_cross_enterprise_collection_alias 场景，使用独立测试输入和断言
def test_database_rejects_cross_enterprise_collection_alias(database):
    # 为 database_rejects_cross_enterprise_collection_alias 准备 fixture 场景数据
    fixture = collection_fixture(database)
    # 将数据库操作限定在 Session(database) 的生命周期内，由上下文完成退出处理
    with Session(database) as db:
        # 通过 db.add 维护 test_database_rejects_cross_enterprise_collection_alias 的阶段集合，使后续成员处理基于最新状态
        db.add(
            CollectionAlias(
                enterprise_id=7102,
                collection_id=fixture.collections[0].id,
                alias="shared",
                normalized_alias="shared",
                normalization_version="v1",
            )
        )
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 database_rejects_cross_enterprise_collection_alias 通过
        with pytest.raises(IntegrityError):
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            db.flush()


# 验证 two_selected_pools_share_one_real_redis_and_mysql_account_slot 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_two_selected_pools_share_one_real_redis_and_mysql_account_slot(database):

    # 装配 asyncio 依赖，使 test_two_selected_pools_share_one_real_redis_and_mysql_account_slot 使用标准接口完成其职责
    import asyncio

    # 装配 UTC, datetime, timedelta 依赖，使 test_two_selected_pools_share_one_real_redis_and_mysql_account_slot 使用标准接口完成其职责
    from datetime import UTC, datetime, timedelta

    # 装配 uuid 依赖，使 test_two_selected_pools_share_one_real_redis_and_mysql_account_slot 使用标准接口完成其职责
    import uuid

    # 依赖 redis 的正式接口处理共享缓存与跨进程状态
    from redis.asyncio import Redis

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import func, select

    # 复用真实实现 app.core.config，避免在本模块复制其规则
    from app.core.config import settings

    # 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
    from app.domains.supply.models import AccountLease

    # 复用真实实现 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
    from app.domains.supply.scheduler_runtime.contracts import AccountLeaseCapacityError, AcquireAccountLeaseCommand

    # 复用真实实现 app.domains.supply.scheduler_runtime.leases，避免在本模块复制其规则
    from app.domains.supply.scheduler_runtime.leases import AccountLeaseManager, SqlAlchemyAccountLeaseRepository

    # 复用真实实现 app.domains.supply.scheduler_runtime.redis_account_slots，避免在本模块复制其规则
    from app.domains.supply.scheduler_runtime.redis_account_slots import RedisAccountLeaseSlotBackend

    # 为 two_selected_pools_share_one_real_redis_and_mysql_account_slot 准备 fixture 场景数据
    fixture = collection_fixture(database)
    # 为 two_selected_pools_share_one_real_redis_and_mysql_account_slot 准备 (engine, sessions) 场景数据
    engine, sessions = async_database(database)
    # 为 two_selected_pools_share_one_real_redis_and_mysql_account_slot 准备 redis 场景数据
    redis = Redis(
        host=settings.REDIS_HOST,
        port=settings.REDIS_PORT,
        password=settings.REDIS_PASSWORD or None,
        db=settings.REDIS_DB,
    )
    # 为 two_selected_pools_share_one_real_redis_and_mysql_account_slot 准备 backend 场景数据
    backend = RedisAccountLeaseSlotBackend(redis, key_prefix="collection-slot:" + uuid.uuid4().hex)
    # 为 two_selected_pools_share_one_real_redis_and_mysql_account_slot 准备 account_id 场景数据
    account_id = fixture.accounts[0].id
    # 为 two_selected_pools_share_one_real_redis_and_mysql_account_slot 准备 keys 场景数据
    keys = backend._keys("enterprise:7101", account_id)
    # 为 now 捕获时间基准，后续时间比较复用这一时点
    now = datetime.now(UTC)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 核对 redis.ping 满足 two_selected_pools_share_one_real_redis_and_mysql_account_slot 的预期契约
        assert await redis.ping()

        # 定义异步函数 contender，接收 index
        async def contender(index):
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 为 contender 准备 candidate 场景数据
                candidate = (
                    await resolve_collection_candidates(
                        db,
                        7101,
                        fixture.collections[0].id,
                        policy_for(fixture, pools=[fixture.pools[index]]),
                        "openai_chat",
                    )
                )[0]
                # 核对 fixture.pools[索引].id、candidate、fixture.pools、index 满足 contender 的预期契约
                assert candidate["target_pool_id"] == fixture.pools[index].id
                # 将 AccountLeaseManager(…).acquire、AcquireAccountLeaseCom… 交还调用方，作为 contender 的处理结果
                return await AccountLeaseManager(SqlAlchemyAccountLeaseRepository(db), slot_backend=backend).acquire(
                    AcquireAccountLeaseCommand(
                        enterprise_id=7101,
                        scope_key="enterprise:7101",
                        account_id=account_id,
                        request_id="collection-contender-" + str(index),
                        attempt_no=1,
                        lease_id=uuid.uuid4().hex,
                        max_concurrency=1,
                        now=now,
                        expires_at=now + timedelta(minutes=1),
                    )
                )

        # 为 two_selected_pools_share_one_real_redis_and_mysql_account_slot 准备 outcomes 场景数据
        outcomes = await asyncio.gather(contender(0), contender(1), return_exceptions=True)
        # 按此处筛选与映射规则准备 winners，限定后续处理的数据范围
        winners = [value for value in outcomes if not isinstance(value, Exception)]
        # 核对 len、winners 满足 two_selected_pools_share_one_real_redis_and_mysql_account_slot 的预期契约
        assert len(winners) == 1, outcomes
        # 核对 sum、isinstance、value、AccountLeaseCapacityError、outcomes 满足 two_selected_pools_share_one_real_redis_and_mys…
        assert sum(isinstance(value, AccountLeaseCapacityError) for value in outcomes) == 1, outcomes
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 核对 db.scalar、select(…).select_from(…).where、AccountLease.account_id… 满足 two_selected_pools_share_one_real…
            assert (
                await db.scalar(
                    select(func.count()).select_from(AccountLease).where(AccountLease.account_id == account_id)
                )
                == 1
            )
        # 核对 redis.zcard、keys 满足 two_selected_pools_share_one_real_redis_and_mysql_account_slot 的预期契约
        assert await redis.zcard(keys[0]) == 1
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 等待 AccountLeaseManager(…).release 完成 test_two_selected_pools_share_one_real_redis_and_mysql_account_slot …
            await AccountLeaseManager(SqlAlchemyAccountLeaseRepository(db), slot_backend=backend).release(
                winners[0], now=now + timedelta(seconds=1)
            )
        # 核对 redis.zcard、keys 满足 two_selected_pools_share_one_real_redis_and_mysql_account_slot 的预期契约
        assert await redis.zcard(keys[0]) == 0

        # A real refused TCP connection must never fall through to a SQL-only capacity grant.
        import socket

        # 复用真实实现 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
        from app.domains.supply.scheduler_runtime.contracts import AccountLeaseBackendUnavailableError

        # 把资源使用限定在 socket.socket() 内，退出时交还上下文管理器收尾
        with socket.socket() as unavailable:
            # 调用 unavailable.bind 完成 test_two_selected_pools_share_one_real_redis_and_mysql_account_slot 此阶段的边界操作
            unavailable.bind(("127.0.0.1", 0))
            # 为 two_selected_pools_share_one_real_redis_and_mysql_account_slot 准备 broken_redis 场景数据
            broken_redis = Redis(host="127.0.0.1", port=unavailable.getsockname()[1], socket_connect_timeout=0.1)
            # 为 two_selected_pools_share_one_real_redis_and_mysql_account_slot 准备 broken_backend 场景数据
            broken_backend = RedisAccountLeaseSlotBackend(broken_redis, key_prefix="collection-unavailable")
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
                async with sessions.begin() as db:
                    # 核对此路径按约定抛出异常，避免把无错误返回误判为 two_selected_pools_share_one_real_redis_and_mysql_account_slot 通过
                    with pytest.raises(AccountLeaseBackendUnavailableError):
                        # 等待 AccountLeaseManager(…).acquire 完成 test_two_selected_pools_share_one_real_redis_and_mysql_a…
                        await AccountLeaseManager(
                            SqlAlchemyAccountLeaseRepository(db), slot_backend=broken_backend
                        ).acquire(
                            AcquireAccountLeaseCommand(
                                enterprise_id=7101,
                                scope_key="enterprise:7101",
                                account_id=account_id,
                                request_id="redis-unavailable",
                                attempt_no=1,
                                lease_id=uuid.uuid4().hex,
                                max_concurrency=1,
                                now=now,
                                expires_at=now + timedelta(minutes=1),
                            )
                        )
                # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
                async with sessions() as db:
                    # 核对 db.scalar、select(…).select_from(…).where、AccountLease.request_id… 满足 two_selected_pools_share_…
                    assert (
                        await db.scalar(
                            select(func.count())
                            .select_from(AccountLease)
                            .where(AccountLease.request_id == "redis-unavailable")
                        )
                        == 0
                    )
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 完成 broken_redis.aclose 的资源收尾，避免 test_two_selected_pools_share_one_real_redis_and_mysql_account_slot 结…
                await broken_redis.aclose()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 等待 redis.delete 完成 test_two_selected_pools_share_one_real_redis_and_mysql_account_slot 此阶段的边界操作
        await redis.delete(*keys)
        # 完成 redis.aclose 的资源收尾，避免 test_two_selected_pools_share_one_real_redis_and_mysql_account_slot 结束后继续占用该资源
        await redis.aclose()
        # 完成 engine.dispose 的资源收尾，避免 test_two_selected_pools_share_one_real_redis_and_mysql_account_slot 结束后继续占用该资源
        await engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize("algorithm", ["priority", "weighted", "least_connections", "smart"])
async def test_pool_algorithms_use_same_confirmed_sources_and_live_account_load(database, algorithm):
    """Actual SQL candidates obey membership overrides, load and explicit source exclusion."""

    # 装配 UTC, datetime, timedelta 依赖，使 test_pool_algorithms_use_same_confirmed_sources_and_live_account_load 使用标准接口完成其职责
    from datetime import UTC, datetime, timedelta

    # 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
    from app.domains.supply.models import AccountLease, AccountPool

    # 为 pool_algorithms_use_same_confirmed_sources_and_live_account_load 准备 fixture 场景数据
    fixture = collection_fixture(database, count=3, pools=1)
    # 为 pool_algorithms_use_same_confirmed_sources_and_live_account_load 准备 (first, second, excluded) 场景数据
    first, second, excluded = fixture.accounts
    # 为 now 捕获时间基准，后续时间比较复用这一时点
    now = datetime.now(UTC)
    # 将数据库操作限定在 Session(database) 的生命周期内，由上下文完成退出处理
    with Session(database) as db:
        # 调用 db.execute 完成 test_pool_algorithms_use_same_confirmed_sources_and_live_account_load 此阶段的边界操作
        db.execute(update(AccountPool).values(routing_policy=algorithm))
        # 调用 db.execute 完成 test_pool_algorithms_use_same_confirmed_sources_and_live_account_load 此阶段的边界操作
        db.execute(update(ProviderAccount).values(max_concurrency=2))
        # 调用 db.execute 完成 test_pool_algorithms_use_same_confirmed_sources_and_live_account_load 此阶段的边界操作
        db.execute(
            update(AccountPoolMembership)
            .where(AccountPoolMembership.account_id == first.id)
            .values(priority_override=90, weight_override=1)
        )
        # 调用 db.execute 完成 test_pool_algorithms_use_same_confirmed_sources_and_live_account_load 此阶段的边界操作
        db.execute(
            update(AccountPoolMembership)
            .where(AccountPoolMembership.account_id == second.id)
            .values(priority_override=1, weight_override=100)
        )
        # 调用 db.execute 完成 test_pool_algorithms_use_same_confirmed_sources_and_live_account_load 此阶段的边界操作
        db.execute(
            update(ProviderAccountModel)
            .where(ProviderAccountModel.provider_account_id == excluded.id)
            .values(is_manually_disabled=True)
        )
        # 通过 db.add 维护 test_pool_algorithms_use_same_confirmed_sources_and_live_account_load 的阶段集合，使后续成员处理基于最新状态
        db.add(
            AccountLease(
                lease_id="algorithm-load",
                enterprise_id=7101,
                scope="enterprise",
                scope_key="enterprise:7101",
                account_id=first.id,
                request_id="algorithm-load",
                attempt_no=1,
                acquired_at=now,
                expires_at=now + timedelta(minutes=5),
            )
        )
        # 提交事务，使本次数据库变更生效
        db.commit()
    # 为 pool_algorithms_use_same_confirmed_sources_and_live_account_load 准备 (engine, sessions) 场景数据
    engine, sessions = async_database(database)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 pool_algorithms_use_same_confirmed_sources_and_live_account_load 准备 winners 场景数据
            winners = []
            # 逐轮处理 range、algorithm，使 test_pool_algorithms_use_same_confirmed_sources_and_live_account_load 按声明的范围推进
            for index in range(12 if algorithm == "weighted" else 1):
                # 为 pool_algorithms_use_same_confirmed_sources_and_live_account_load 准备 candidates 场景数据
                candidates = await resolve_collection_candidates(
                    db, 7101, fixture.collections[1].id, policy_for(fixture, 1), "openai_chat", entropy_key=str(index)
                )
                # 核对 first.id、second.id、row、candidates 满足 pool_algorithms_use_same_confirmed_sources_and_live_account_l…
                assert {row["provider_account_id"] for row in candidates} == {first.id, second.id}
                # 核对 all、row、candidates 满足 pool_algorithms_use_same_confirmed_sources_and_live_account_load 的预期契约
                assert all(row["account_model_binding_id"] and row["collection_source_id"] for row in candidates)
                # 通过 winners.append 维护 test_pool_algorithms_use_same_confirmed_sources_and_live_account_load 的阶段集合，使后续成…
                winners.append(candidates[0]["provider_account_id"])
            # 核对 winners.count、second.id、len、algorithm 满足 pool_algorithms_use_same_confirmed_sources_and_live_account_l…
            assert winners.count(second.id) >= len(winners) - (1 if algorithm == "weighted" else 0)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_pool_algorithms_use_same_confirmed_sources_and_live_account_load 结束后继续占用该资源
        await engine.dispose()


@pytest.mark.asyncio
async def test_target_priority_precedes_weight_and_equal_priority_weight_is_stable(database):
    """Targets rank high priority first; equal-priority weights select one deduplicated pool."""
    # 为 target_priority_precedes_weight_and_equal_priority_weight_is_stable 准备 fixture 场景数据
    fixture = collection_fixture(database, pools=2)
    # 为 target_priority_precedes_weight_and_equal_priority_weight_is_stable 准备 policy 场景数据
    policy = policy_for(fixture, 1)
    # 通过 policy.targets[索引].update 维护 test_target_priority_precedes_weight_and_equal_priority_weight_is_stable 的阶段集合，使后…
    policy.targets[0].update(priority=200, weight=1)
    # 通过 policy.targets[索引].update 维护 test_target_priority_precedes_weight_and_equal_priority_weight_is_stable 的阶段集合，使后…
    policy.targets[1].update(priority=100, weight=100)
    # 为 target_priority_precedes_weight_and_equal_priority_weight_is_stable 准备 (engine, sessions) 场景数据
    engine, sessions = async_database(database)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 target_priority_precedes_weight_and_equal_priority_weight_is_stable 准备 candidates 场景数据
            candidates = await resolve_collection_candidates(
                db, 7101, fixture.collections[1].id, policy, "openai_chat", entropy_key="same-request"
            )
            # 核对 fixture.pools[索引].id、row、candidates、fixture.pools 满足 target_priority_precedes_weight_and_equal_priorit…
            assert {row["target_pool_id"] for row in candidates} == {fixture.pools[0].id}
            # 为 target_priority_precedes_weight_and_equal_priority_weight_is_stable 准备 policy.targets[0]['priority'] 场景…
            policy.targets[0]["priority"] = 100
            # 为 target_priority_precedes_weight_and_equal_priority_weight_is_stable 准备 winners 场景数据
            winners = []
            # 逐轮处理 range，使 test_target_priority_precedes_weight_and_equal_priority_weight_is_stable 按声明的范围推进
            for index in range(12):
                # 为 target_priority_precedes_weight_and_equal_priority_weight_is_stable 准备 args 场景数据
                args = (db, 7101, fixture.collections[1].id, policy, "openai_chat")
                # 为 target_priority_precedes_weight_and_equal_priority_weight_is_stable 准备 candidates 场景数据
                candidates = await resolve_collection_candidates(*args, entropy_key=str(index))
                # 为 target_priority_precedes_weight_and_equal_priority_weight_is_stable 准备 replay 场景数据
                replay = await resolve_collection_candidates(*args, entropy_key=str(index))
                # 核对 candidates、replay 满足 target_priority_precedes_weight_and_equal_priority_weight_is_stable 的预期契约
                assert candidates == replay
                # 核对 len、candidates、fixture.accounts 满足 target_priority_precedes_weight_and_equal_priority_weight_is_st…
                assert len(candidates) == len(fixture.accounts)
                # 通过 winners.append 维护 test_target_priority_precedes_weight_and_equal_priority_weight_is_stable 的阶段集合，使…
                winners.append(candidates[0]["target_pool_id"])
            # 核对 winners.count、fixture.pools[索引].id、fixture.pools 满足 target_priority_precedes_weight_and_equal_priority…
            assert winners.count(fixture.pools[1].id) >= 11
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_target_priority_precedes_weight_and_equal_priority_weight_is_stable 结束后继续占用该资源
        await engine.dispose()


@pytest.mark.asyncio
async def test_smart_scoring_preserves_exact_remote_name_and_pool_identity(database):
    """An upstream model name is not constrained by the internal scheduling token syntax."""

    # 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
    from app.domains.supply.models import AccountPool

    # 为 smart_scoring_preserves_exact_remote_name_and_pool_identity 准备 fixture 场景数据
    fixture = collection_fixture(database, count=2, pools=2)
    # 为 smart_scoring_preserves_exact_remote_name_and_pool_identity 准备 exact_remote 场景数据
    exact_remote = " Raw/Model "
    # 将数据库操作限定在 Session(database) 的生命周期内，由上下文完成退出处理
    with Session(database) as db:
        # 调用 db.execute 完成 test_smart_scoring_preserves_exact_remote_name_and_pool_identity 此阶段的边界操作
        db.execute(update(AccountPool).values(routing_policy="smart"))
        # 调用 db.execute 完成 test_smart_scoring_preserves_exact_remote_name_and_pool_identity 此阶段的边界操作
        db.execute(
            update(ProviderAccountModel)
            .where(ProviderAccountModel.remote_model_id == "sol")
            .values(remote_model_id=exact_remote)
        )
        # 提交事务，使本次数据库变更生效
        db.commit()
    # 为 smart_scoring_preserves_exact_remote_name_and_pool_identity 准备 policy 场景数据
    policy = policy_for(fixture, 1)
    # 为 smart_scoring_preserves_exact_remote_name_and_pool_identity 准备 policy.targets[0]['priority'] 场景数据
    policy.targets[0]["priority"] = 200
    # 为 smart_scoring_preserves_exact_remote_name_and_pool_identity 准备 (engine, sessions) 场景数据
    engine, sessions = async_database(database)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 smart_scoring_preserves_exact_remote_name_and_pool_identity 准备 candidates 场景数据
            candidates = await resolve_collection_candidates(
                db, 7101, fixture.collections[1].id, policy, "openai_chat"
            )
            # 核对 len、candidates 满足 smart_scoring_preserves_exact_remote_name_and_pool_identity 的预期契约
            assert len(candidates) == 2
            # 核对 exact_remote、row、candidates 满足 smart_scoring_preserves_exact_remote_name_and_pool_identity 的预期契约
            assert {row["provider_model_name"] for row in candidates} == {exact_remote}
            # 核对 fixture.pools[索引].id、row、candidates、fixture.pools 满足 smart_scoring_preserves_exact_remote_name_and_poo…
            assert {row["target_pool_id"] for row in candidates} == {fixture.pools[0].id}
            # 逐轮处理 candidates，使 test_smart_scoring_preserves_exact_remote_name_and_pool_identity 按声明的范围推进
            for candidate in candidates:
                # 核对 validate_frozen_collection_candidate、db、fixture.collections[索引].… 满足 smart_scoring_preserves_exact…
                assert await validate_frozen_collection_candidate(db, 7101, fixture.collections[1].id, candidate)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_smart_scoring_preserves_exact_remote_name_and_pool_identity 结束后继续占用该资源
        await engine.dispose()


@pytest.mark.asyncio
async def test_frozen_model_revocation_overrides_existing_rr_snapshot_and_orm_identity(database):
    """A committed model-only revocation must reject a candidate despite the reader's old snapshot."""

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import select, text

    # 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
    from app.domains.supply.provider_catalog import ProviderModel

    # 为 frozen_model_revocation_overrides_existing_rr_snapshot_and_orm_identity 准备 fixture 场景数据
    fixture = collection_fixture(database, count=1, pools=1)
    # 为 frozen_model_revocation_overrides_existing_rr_snapshot_and_orm_identity 准备 (engine, sessions) 场景数据
    engine, sessions = async_database(database)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as reader:
            # Establish a real RR read view and retain the exact ORM identity that the validator must refresh.
            await reader.connection(execution_options={"isolation_level": "REPEATABLE READ"})
            # 核对 reader.scalar、text 满足 frozen_model_revocation_overrides_existing_rr_snapshot_and_orm_identity 的预期契约
            assert await reader.scalar(text("SELECT @@transaction_isolation")) == "REPEATABLE-READ"
            # 为 frozen_model_revocation_overrides_existing_rr_snapshot_and_orm_identity 准备 candidate 场景数据
            candidate = (
                await resolve_collection_candidates(
                    reader, 7101, fixture.collections[1].id, policy_for(fixture, 1), "openai_chat"
                )
            )[0]
            # 为 frozen_model_revocation_overrides_existing_rr_snapshot_and_orm_identity 准备 loaded_model 场景数据
            loaded_model = await reader.get(ProviderModel, candidate["provider_model_id"])
            # 核对 loaded_model.is_active、loaded_model.availability_status 满足 frozen_model_revocation_overrides_existing_…
            assert loaded_model.is_active and loaded_model.availability_status == "available"

            # Another transaction changes only model availability; its account binding remains confirmed.
            async with sessions.begin() as writer:
                # 等待 writer.execute 完成 test_frozen_model_revocation_overrides_existing_rr_snapshot_and_orm_identity 此阶段…
                await writer.execute(
                    update(ProviderModel)
                    .where(ProviderModel.id == candidate["provider_model_id"])
                    .values(availability_status="unavailable")
                )
                # 为 frozen_model_revocation_overrides_existing_rr_snapshot_and_orm_identity 准备 binding 场景数据
                binding = await writer.get(ProviderAccountModel, candidate["account_model_binding_id"])
                # 核对 binding.is_active、binding.discovery_status 满足 frozen_model_revocation_overrides_existing_rr_snapsh…
                assert binding.is_active and binding.discovery_status == "available"
                # 核对 binding.is_manually_disabled 满足 frozen_model_revocation_overrides_existing_rr_snapshot_and_orm_ide…
                assert not binding.is_manually_disabled

            # Both ordinary SQL and the retained ORM object still expose the old state in this transaction.
            assert loaded_model.availability_status == "available"
            # 核对 reader.scalar、select(…).where、ProviderModel.id、loaded_model.id、s… 满足 frozen_model_revocation_overrides…
            assert (
                await reader.scalar(
                    select(ProviderModel.availability_status).where(ProviderModel.id == loaded_model.id)
                )
                == "available"
            )
            # 为 frozen_model_revocation_overrides_existing_rr_snapshot_and_orm_identity 准备 allowed 场景数据
            allowed = await validate_frozen_collection_candidate(reader, 7101, fixture.collections[1].id, candidate)
            # The locking current read must refresh the existing identity and enforce the newly committed status.
            assert loaded_model.is_active and loaded_model.availability_status == "unavailable"
            # 核对 allowed 满足 frozen_model_revocation_overrides_existing_rr_snapshot_and_orm_identity 的预期契约
            assert not allowed
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_frozen_model_revocation_overrides_existing_rr_snapshot_and_orm_identity 结束后继续…
        await engine.dispose()
