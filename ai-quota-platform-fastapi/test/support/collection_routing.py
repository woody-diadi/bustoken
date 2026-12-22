"""Shared full-schema MySQL routing fixture, using explicit collection source bindings."""

# 装配 UTC, datetime 依赖，使 collection_routing 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Any 依赖，使 collection_routing 使用标准接口完成其职责
from typing import Any

# 装配 pytest 依赖，使 collection_routing 使用标准接口完成其职责
import pytest

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import EnterpriseAwareAsyncSession

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.core.enterprise_context，避免在本模块复制其规则
from app.core.enterprise_context import get_current_enterprise_id, is_current_admin, set_enterprise_context

# 复用真实实现 app.domains.accounting.gateway_admission，避免在本模块复制其规则
from app.domains.accounting.gateway_admission import SqlAlchemyRoutingResolver

# 复用真实实现 app.domains.supply.collection_candidates，避免在本模块复制其规则
from app.domains.supply.collection_candidates import save_collection_route

# 复用真实实现 test.support.collection_mysql，避免在本模块复制其规则
from test.support.collection_mysql import collection_database, collection_fixture, async_database

# 为 collection_routing 准备 RoutingDB 场景数据
RoutingDB = tuple[Any, Any, Any]


# 定义异步函数 routing_db，封装此处处理步骤
@pytest.fixture
async def routing_db():
    # 为 routing_db 准备 previous 场景数据
    previous = get_current_enterprise_id(), is_current_admin()
    # 把资源使用限定在 collection_database() 内，退出时交还上下文管理器收尾
    with collection_database() as database:
        # 为 routing_db 准备 (engine, _) 场景数据
        engine, _ = async_database(database)
        # 为 routing_db 准备 sessions 场景数据
        sessions = async_sessionmaker(engine, class_=EnterpriseAwareAsyncSession, expire_on_commit=False)
        # 调用 set_enterprise_context 完成 routing_db 此阶段的边界操作
        set_enterprise_context(7101)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 向调用方逐项交付 (sessions, engine, database)
            yield sessions, engine, database
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 调用 set_enterprise_context 完成 routing_db 此阶段的边界操作
            set_enterprise_context(*previous)
            # 完成 engine.dispose 的资源收尾，避免 routing_db 结束后继续占用该资源
            await engine.dispose()


# 定义异步函数 seed_routes，接收 db, accounts, models
async def seed_routes(db, accounts, models=1, **kwargs):
    # 为 seed_routes 准备 fixture 场景数据
    fixture = collection_fixture(db[2], count=accounts, pools=1)
    # 调用 db[索引].configure 完成 seed_routes 此阶段的边界操作
    db[0].configure(info={"collection_fixture": fixture})
    # 将数据库操作限定在 db[0].begin() 的生命周期内，由上下文完成退出处理
    async with db[0].begin() as session:
        # 等待 save_collection_route 完成 seed_routes 此阶段的边界操作
        await save_collection_route(
            session,
            7101,
            fixture.collections[1].id,
            [{"provider_id": fixture.provider.id, "pool_id": fixture.pools[0].id}],
            7101,
        )


# 定义异步函数 resolve，接收 session
async def resolve(session):
    # 为 resolve 准备 fixture 场景数据
    fixture = session.info["collection_fixture"]
    # 将 SqlAlchemyRoutingResolver(…).resolve、fixture.collecti… 交还调用方，作为 resolve 的处理结果
    return await SqlAlchemyRoutingResolver(session).resolve(
        enterprise_id=7101,
        access_key_id=7101,
        source_collection_id=fixture.collections[1].id,
        requested_model="sol",
        protocol="openai_chat",
        at=datetime.now(UTC),
    )
