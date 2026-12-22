"""Ordinary route revisions preserve admitted source snapshots; explicit revocation does not."""

# 装配 pytest 依赖，使 test_routing_snapshot_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import update

# 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import ModelCollectionSource

# 复用真实实现 app.domains.supply.collection_candidates，避免在本模块复制其规则
from app.domains.supply.collection_candidates import (
    resolve_collection_candidates,
    save_collection_route,
    validate_frozen_collection_candidate,
)

# 复用真实实现 test.support.collection_mysql，避免在本模块复制其规则
from test.support.collection_mysql import async_database, collection_database, collection_fixture


# 验证 atomic_route_revision_does_not_revoke_admitted_source 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_atomic_route_revision_does_not_revoke_admitted_source():
    # 把资源使用限定在 collection_database() 内，退出时交还上下文管理器收尾
    with collection_database() as engine:
        # 为 atomic_route_revision_does_not_revoke_admitted_source 准备 fixture 场景数据
        fixture = collection_fixture(engine)
        # 为 atomic_route_revision_does_not_revoke_admitted_source 准备 (async_engine, sessions) 场景数据
        async_engine, sessions = async_database(engine)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 atomic_route_revision_does_not_revoke_admitted_source 准备 target 场景数据
                target = {
                    "pool_id": fixture.pools[0].id,
                    "provider_id": fixture.provider.id,
                    "priority": 100,
                    "weight": 1,
                }
                # 为 atomic_route_revision_does_not_revoke_admitted_source 准备 route 场景数据
                route = await save_collection_route(db, 7101, fixture.collections[0].id, [target], 7101)
                # 为 atomic_route_revision_does_not_revoke_admitted_source 准备 frozen 场景数据
                frozen = (
                    await resolve_collection_candidates(db, 7101, fixture.collections[0].id, route, "openai_chat")
                )[0]
                # 提交事务，使本次数据库变更生效
                await db.commit()
                # 为 atomic_route_revision_does_not_revoke_admitted_source 准备 new 场景数据
                new = await save_collection_route(db, 7101, fixture.collections[0].id, [target | {"weight": 7}], 7101)
                # 提交事务，使本次数据库变更生效
                await db.commit()
                # 核对 new.revision、route.revision 满足 atomic_route_revision_does_not_revoke_admitted_source 的预期契约
                assert new.revision == route.revision + 1
                # 核对 validate_frozen_collection_candidate、db、fixture.collections[索引].… 满足 atomic_route_revision_does_no…
                assert await validate_frozen_collection_candidate(db, 7101, fixture.collections[0].id, frozen)
                # 等待 db.execute 完成 test_atomic_route_revision_does_not_revoke_admitted_source 此阶段的边界操作
                await db.execute(
                    update(ModelCollectionSource)
                    .where(ModelCollectionSource.id == frozen["collection_source_id"])
                    .values(status="disabled")
                )
                # 提交事务，使本次数据库变更生效
                await db.commit()
                # 核对 validate_frozen_collection_candidate、db、fixture.collections[索引].… 满足 atomic_route_revision_does_no…
                assert not await validate_frozen_collection_candidate(db, 7101, fixture.collections[0].id, frozen)
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 async_engine.dispose 的资源收尾，避免 test_atomic_route_revision_does_not_revoke_admitted_source 结束后继续占用该资源
            await async_engine.dispose()
