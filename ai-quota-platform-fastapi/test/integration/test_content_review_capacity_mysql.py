"""Local review and normal inference share real MySQL/Redis account concurrency."""

# 装配 UTC, datetime, timedelta 依赖，使 test_content_review_capacity_mysql 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 AsyncMock 依赖，使 test_content_review_capacity_mysql 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 uuid4 依赖，使 test_content_review_capacity_mysql 使用标准接口完成其职责
from uuid import uuid4

# 装配 pytest 依赖，使 test_content_review_capacity_mysql 使用标准接口完成其职责
import pytest

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
from redis.asyncio import Redis

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Session

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_review_admission as review

# 复用真实实现 app.domains.supply.collection_candidates，避免在本模块复制其规则
from app.domains.supply.collection_candidates import resolve_collection_candidates

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountLease, Provider, ProviderAccount

# 复用真实实现 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.contracts import AccountLeaseCapacityError, AcquireAccountLeaseCommand

# 复用真实实现 app.domains.supply.scheduler_runtime.leases，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.leases import AccountLeaseManager, SqlAlchemyAccountLeaseRepository

# 复用真实实现 app.domains.supply.scheduler_runtime.redis_account_slots，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.redis_account_slots import RedisAccountLeaseSlotBackend

# 复用真实实现 test.support.collection_mysql，避免在本模块复制其规则
from test.support.collection_mysql import async_database, collection_database, collection_fixture, policy_for


# 验证 review_competes_with_normal_account_and_releases_on_failure 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_review_competes_with_normal_account_and_releases_on_failure(monkeypatch):
    # 把资源使用限定在 collection_database() 内，退出时交还上下文管理器收尾
    with collection_database() as engine:
        # 为 review_competes_with_normal_account_and_releases_on_failure 准备 fixture 场景数据
        fixture = collection_fixture(engine)
        # 将数据库操作限定在 Session(engine) 的生命周期内，由上下文完成退出处理
        with Session(engine) as db:
            # 调用 db.execute 完成 test_review_competes_with_normal_account_and_releases_on_failure 此阶段的边界操作
            db.execute(update(Provider).where(Provider.id == fixture.provider.id).values(provider_type="ollama"))
            # 提交事务，使本次数据库变更生效
            db.commit()
        # 为 review_competes_with_normal_account_and_releases_on_failure 准备 (async_engine, sessions) 场景数据
        async_engine, sessions = async_database(engine)
        # 为 review_competes_with_normal_account_and_releases_on_failure 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(review, "async_session", sessions)
        # 为 review_competes_with_normal_account_and_releases_on_failure 准备 redis 场景数据
        redis = Redis(
            host=settings.REDIS_HOST,
            port=settings.REDIS_PORT,
            db=settings.REDIS_DB,
            password=settings.REDIS_PASSWORD or None,
        )
        # 为 review_competes_with_normal_account_and_releases_on_failure 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(review, "get_redis", AsyncMock(return_value=redis))
        # 为 review_competes_with_normal_account_and_releases_on_failure 准备 backend 场景数据
        backend = RedisAccountLeaseSlotBackend(redis)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 review_competes_with_normal_account_and_releases_on_failure 准备 candidate 场景数据
                candidate = (
                    await resolve_collection_candidates(
                        db, 7101, fixture.collections[0].id, policy_for(fixture), "openai_chat"
                    )
                )[0]
                # 为 review_competes_with_normal_account_and_releases_on_failure 准备 manager 场景数据
                manager = AccountLeaseManager(SqlAlchemyAccountLeaseRepository(db), slot_backend=backend)
                # 为 now 捕获时间基准，后续时间比较复用这一时点
                now = datetime.now(UTC)
                # 为 review_competes_with_normal_account_and_releases_on_failure 准备 normal 场景数据
                normal = await manager.acquire(
                    AcquireAccountLeaseCommand(
                        enterprise_id=7101,
                        scope_key="enterprise:7101",
                        account_id=fixture.accounts[0].id,
                        request_id="normal-" + uuid4().hex,
                        attempt_no=1,
                        lease_id=uuid4().hex,
                        max_concurrency=1,
                        now=now,
                        expires_at=now + timedelta(seconds=60),
                    )
                )
                # 提交事务，使本次数据库变更生效
                await db.commit()
                # 核对此路径按约定抛出异常，避免把无错误返回误判为 review_competes_with_normal_account_and_releases_on_failure 通过
                with pytest.raises(AccountLeaseCapacityError):
                    # 把资源使用限定在 review.review_dispatch_capacity(candidate=candida… 内，退出时交还上下文管理器收尾
                    async with review.review_dispatch_capacity(
                        candidate=candidate,
                        enterprise_id=7101,
                        collection_id=fixture.collections[0].id,
                        call_id=uuid4().hex,
                        timeout_ms=1000,
                    ):
                        # 核对 review_competes_with_normal_account_and_releases_on_failure 的调用或失败契约，防止仅返回成功而漏验副作用
                        pytest.fail("must not dispatch while normal request owns account")
                # 为 review_competes_with_normal_account_and_releases_on_failure 准备 sol_candidates 场景数据
                sol_candidates = await resolve_collection_candidates(
                    db, 7101, fixture.collections[1].id, policy_for(fixture, 1), "openai_chat"
                )
                # 为 review_competes_with_normal_account_and_releases_on_failure 准备 primary 场景数据
                primary = next(item for item in sol_candidates if item["provider_account_id"] == fixture.accounts[0].id)
                # 把资源使用限定在 review.review_dispatch_capacity(candidate=primary… 内，退出时交还上下文管理器收尾
                async with review.review_dispatch_capacity(
                    candidate=primary,
                    alternatives=sol_candidates,
                    enterprise_id=7101,
                    collection_id=fixture.collections[1].id,
                    call_id=uuid4().hex,
                    timeout_ms=1000,
                ) as selected:
                    # 核对 fixture.accounts[索引].id、selected、fixture.accounts 满足 review_competes_with_normal_account_and_r…
                    assert selected["provider_account_id"] == fixture.accounts[1].id
                # 等待 manager.release 完成 test_review_competes_with_normal_account_and_releases_on_failure 此阶段的边界操作
                await manager.release(normal, now=datetime.now(UTC))
                # 提交事务，使本次数据库变更生效
                await db.commit()
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 review_competes_with_normal_account_and_releases_on_failure 通过
            with pytest.raises(RuntimeError, match="simulated transport failure"):
                # 把资源使用限定在 review.review_dispatch_capacity(candidate=candida… 内，退出时交还上下文管理器收尾
                async with review.review_dispatch_capacity(
                    candidate=candidate,
                    enterprise_id=7101,
                    collection_id=fixture.collections[0].id,
                    call_id=uuid4().hex,
                    timeout_ms=1000,
                ):
                    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
                    async with sessions() as db:
                        # 核对 len、Await.all、db.scalars、select(…).where、AccountLease.released_a… 满足 review_competes_with_…
                        assert (
                            len(
                                (await db.scalars(select(AccountLease).where(AccountLease.released_at.is_(None)))).all()
                            )
                            == 1
                        )
                    # 终止 test_review_competes_with_normal_account_and_releases_on_failure 此条失败路径，将异常交给调用方决定后续处理
                    raise RuntimeError("simulated transport failure")
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 核对 Await.all、db.scalars、select(…).where、AccountLease.released_at.is… 满足 review_competes_with_normal_a…
                assert not (await db.scalars(select(AccountLease).where(AccountLease.released_at.is_(None)))).all()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 redis.aclose 的资源收尾，避免 test_review_competes_with_normal_account_and_releases_on_failure 结束后继续占用该资源
            await redis.aclose()
            # 完成 async_engine.dispose 的资源收尾，避免 test_review_competes_with_normal_account_and_releases_on_failure 结束后继续占用…
            await async_engine.dispose()


# 验证 review_rejects_finite_liability_before_send 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_review_rejects_finite_liability_before_send(monkeypatch):
    # 把资源使用限定在 collection_database() 内，退出时交还上下文管理器收尾
    with collection_database() as engine:
        # 为 review_rejects_finite_liability_before_send 准备 fixture 场景数据
        fixture = collection_fixture(engine)
        # 将数据库操作限定在 Session(engine) 的生命周期内，由上下文完成退出处理
        with Session(engine) as db:
            # 调用 db.execute 完成 test_review_rejects_finite_liability_before_send 此阶段的边界操作
            db.execute(update(Provider).where(Provider.id == fixture.provider.id).values(provider_type="ollama"))
            # 调用 db.execute 完成 test_review_rejects_finite_liability_before_send 此阶段的边界操作
            db.execute(
                update(ProviderAccount)
                .where(ProviderAccount.id == fixture.accounts[0].id)
                .values(availability_mode="prepaid_balance")
            )
            # 提交事务，使本次数据库变更生效
            db.commit()
        # 为 review_rejects_finite_liability_before_send 准备 (async_engine, sessions) 场景数据
        async_engine, sessions = async_database(engine)
        # 为 review_rejects_finite_liability_before_send 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(review, "async_session", sessions)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 review_rejects_finite_liability_before_send 准备 candidate 场景数据
                candidate = (
                    await resolve_collection_candidates(
                        db, 7101, fixture.collections[0].id, policy_for(fixture), "openai_chat"
                    )
                )[0]
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 review_rejects_finite_liability_before_send 通过
            with pytest.raises(ValueError, match="window_liability_not_configured"):
                # 把资源使用限定在 review.review_dispatch_capacity(candidate=candida… 内，退出时交还上下文管理器收尾
                async with review.review_dispatch_capacity(
                    candidate=candidate,
                    enterprise_id=7101,
                    collection_id=fixture.collections[0].id,
                    call_id=uuid4().hex,
                    timeout_ms=1000,
                ):
                    # 核对 review_rejects_finite_liability_before_send 的调用或失败契约，防止仅返回成功而漏验副作用
                    pytest.fail("finite review liabilities must not be silently bypassed")
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 async_engine.dispose 的资源收尾，避免 test_review_rejects_finite_liability_before_send 结束后继续占用该资源
            await async_engine.dispose()
