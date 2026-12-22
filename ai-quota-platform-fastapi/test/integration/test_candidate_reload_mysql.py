"""Owned MySQL checks for batched selection visibility and cancellation of bounded cache reloads."""

# Reuse the existing private-server fixture; application database credentials are never loaded.
import os

# 装配 AsyncMock 依赖，使 test_candidate_reload_mysql 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_candidate_reload_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, text, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# 复用真实实现 app.core.snapshot_cache，避免在本模块复制其规则
from app.core.snapshot_cache import SnapshotCache, SnapshotLoadUnavailable

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import GatewayStateError

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderAccount

# 复用真实实现 test.integration.test_request_audit_claim_mysql，避免在本模块复制其规则
from test.integration.test_request_audit_claim_mysql import audit_mysql_url as audit_mysql_url

# 复用真实实现 test.support.collection_routing，避免在本模块复制其规则
from test.support.collection_routing import routing_db as published_db, seed_routes

# 复用真实实现 test.unit.test_be08_gateway_production_lifecycle，避免在本模块复制其规则
from test.unit.test_be08_gateway_production_lifecycle import _lifecycle

# 复用真实实现 test.unit.test_gateway_candidate_batch，避免在本模块复制其规则
from test.unit.test_gateway_candidate_batch import prepare_candidates

# 复用真实实现 test.unit.test_provider_cap_policy_batch，避免在本模块复制其规则
from test.unit.test_provider_cap_policy_batch import _statements


# All data, processes and schemas belong to the fixture; this is not a capacity test.
pytestmark = pytest.mark.skipif(os.environ.get("RUN_ISOLATED_MYSQL") != "1", reason="Requires owned MySQL")


async def test_mysql_candidate_join_preserves_read_view_and_live_next_request(published_db) -> None:
    """Current locking rejects committed revocation even within an older repeatable-read transaction."""
    # 为 mysql_candidate_join_preserves_read_view_and_live_next_request 准备 (request, _) 场景数据
    request, _ = await prepare_candidates(published_db, size=2)
    # 为 mysql_candidate_join_preserves_read_view_and_live_next_request 准备 candidates 场景数据
    candidates = request.routing_candidate_snapshot["candidates"]
    # 为 mysql_candidate_join_preserves_read_view_and_live_next_request 准备 original 场景数据
    original = candidates[0]
    # Production session/tenant filters and real JOIN execute on MySQL, with statement count captured.
    async with published_db[0]() as reader:
        # 把资源使用限定在 _statements(published_db[1]) 内，退出时交还上下文管理器收尾
        with _statements(published_db[1]) as statements:
            # 核对 original、_lifecycle(…)._select_candidate、reader、request、_lifecyc… 满足 mysql_candidate_join_preserves_re…
            assert await _lifecycle()._select_candidate(reader, request, 1) == original
        # 核对 len、statements 满足 mysql_candidate_join_preserves_read_view_and_live_next_request 的预期契约
        assert len(statements) <= 12
        await reader.rollback()  # Release the dispatch gate shared locks before the independent revocation.
        # 为 mysql_candidate_join_preserves_read_view_and_live_next_request 准备 cached 场景数据
        cached = await reader.scalar(select(ProviderAccount).where(ProviderAccount.id == original["provider_account_id"]))
        # 核对 cached.manual_status 满足 mysql_candidate_join_preserves_read_view_and_live_next_request 的预期契约
        assert cached.manual_status == "enabled"
        # 将数据库操作限定在 published_db[0].begin() 的生命周期内，由上下文完成退出处理
        async with published_db[0].begin() as writer:
            # 等待 writer.execute 完成 test_mysql_candidate_join_preserves_read_view_and_live_next_request 此阶段的边界操作
            await writer.execute(
                update(ProviderAccount)
                .where(ProviderAccount.id == original["provider_account_id"])
                .values(manual_status="disabled")
            )
        # Current locking reads preserve RR while enforcing explicit revocation.
        assert await _lifecycle()._select_candidate(reader, request, 1) == candidates[1]
    # 把资源使用限定在 published_db[0]() 内，退出时交还上下文管理器收尾
    async with published_db[0]() as reader:
        # 核对 candidates、_lifecycle(…)._select_candidate、reader、request、_lifec… 满足 mysql_candidate_join_preserves_read_v…
        assert await _lifecycle()._select_candidate(reader, request, 1) == candidates[1]
    # 将数据库操作限定在 published_db[0].begin() 的生命周期内，由上下文完成退出处理
    async with published_db[0].begin() as writer:
        # 等待 writer.execute 完成 test_mysql_candidate_join_preserves_read_view_and_live_next_request 此阶段的边界操作
        await writer.execute(update(ProviderAccount).values(manual_status="disabled"))
    # 把资源使用限定在 published_db[0]() 内，退出时交还上下文管理器收尾
    async with published_db[0]() as reader:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 mysql_candidate_join_preserves_read_view_and_live_next_request 通过
        with pytest.raises(GatewayStateError, match="no_schedulable_account"):
            # 等待 _lifecycle(…)._select_candidate 完成 test_mysql_candidate_join_preserves_read_view_and_live_next_request…
            await _lifecycle()._select_candidate(reader, request, 1)


async def test_mysql_reload_timeout_returns_connection_and_transaction_ownership(published_db) -> None:
    """A cancelled real query leaves no accepted cache result or committed caller mutation."""
    # One private connection deliberately runs a slow query; no shared service pool is involved.
    engine = create_async_engine(published_db[1].url, pool_size=1, max_overflow=0)
    # 为 mysql_reload_timeout_returns_connection_and_transaction_ownership 准备 sessions 场景数据
    sessions = async_sessionmaker(engine)
    # 为 mysql_reload_timeout_returns_connection_and_transaction_ownership 准备 cache 场景数据
    cache = SnapshotCache[int](max_loads=1, max_pending=1, load_timeout=0.03)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        async with engine.begin() as connection:
            # 等待 connection.execute 完成 test_mysql_reload_timeout_returns_connection_and_transaction_ownership 此阶段的边界操作
            await connection.execute(text("CREATE TABLE reload_rollback (id INT PRIMARY KEY) ENGINE=InnoDB"))
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 mysql_reload_timeout_returns_connection_and_transaction_ownership 通过
        with pytest.raises(SnapshotLoadUnavailable) as caught:
            # 将数据库操作限定在 sessions(), session.begin() 的生命周期内，由上下文完成退出处理
            async with sessions() as session, session.begin():
                # A surrounding mutation must remain caller-owned and rollback with the reload failure.
                await session.execute(text("INSERT INTO reload_rollback VALUES (1)"))

                # 定义异步函数 load，封装此处处理步骤
                async def load():
                    # Driver cancellation must finish before another fill can consume this permit.
                    await session.execute(text("SELECT SLEEP(0.2)"))
                    # 将 此分支约定的值 交还调用方，作为 load 的处理结果
                    return 1, 1

                # 等待 cache.get_or_load 完成 test_mysql_reload_timeout_returns_connection_and_transaction_ownership 此阶段的边界…
                await cache.get_or_load("slow", load)
        # 核对 caught.value.reason、cache._pending、cache._flights 满足 mysql_reload_timeout_returns_connection_and_transacti…
        assert caught.value.reason == "timeout" and cache._pending == 0 and not cache._flights
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as session:
            # 核对 session.scalar、text 满足 mysql_reload_timeout_returns_connection_and_transaction_ownership 的预期契约
            assert await session.scalar(text("SELECT COUNT(*) FROM reload_rollback")) == 0
        # 核对 cache.get_or_load、AsyncMock 满足 mysql_reload_timeout_returns_connection_and_transaction_ownership 的预期契约
        assert await cache.get_or_load("healthy", AsyncMock(return_value=(2, 1))) == 2
        # 核对 engine.sync_engine.pool.checkedout 满足 mysql_reload_timeout_returns_connection_and_transaction_ownership 的预…
        assert engine.sync_engine.pool.checkedout() == 0
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # The outer owned-server fixture removes the private schema/datadir after connections close.
        await engine.dispose()
