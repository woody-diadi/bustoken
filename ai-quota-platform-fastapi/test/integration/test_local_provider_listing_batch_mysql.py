"""在显式指定的隔离 MySQL 上验证本地供应商列表查询与事务边界。"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 只允许回环地址与每项独占 schema；不读取应用数据库配置。
from collections.abc import AsyncIterator

# 装配 json 依赖，使 test_local_provider_listing_batch_mysql 使用标准接口完成其职责
import json

# 装配 os 依赖，使 test_local_provider_listing_batch_mysql 使用标准接口完成其职责
import os

# 装配 Any 依赖，使 test_local_provider_listing_batch_mysql 使用标准接口完成其职责
from typing import Any

# 装配 uuid 依赖，使 test_local_provider_listing_batch_mysql 使用标准接口完成其职责
import uuid

# 装配 pytest 依赖，使 test_local_provider_listing_batch_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Select, text, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import make_url

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import EnterpriseAwareAsyncSession

# 复用真实实现 app.core.enterprise_context，避免在本模块复制其规则
from app.core.enterprise_context import get_current_enterprise_id, is_current_admin, set_enterprise_context

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider, ProviderAccount

# 复用真实实现 test.unit.test_local_provider_listing_batch，避免在本模块复制其规则
from test.unit.test_local_provider_listing_batch import (
    ListingDB,
    account,
    initialize_listing_db,
    listing,
    model,
    provider,
    seed,
)

# 复用真实实现 test.unit.test_provider_cap_policy_batch，避免在本模块复制其规则
from test.unit.test_provider_cap_policy_batch import _statements


@pytest.fixture
async def mysql_listing_db() -> AsyncIterator[ListingDB]:
    """创建随机独占 schema，保留三张完整生产表的列、索引、CHECK 与外键。"""
    # 未显式传入测试端点就跳过，绝不回退到业务数据库。
    raw = os.environ.get("PY11_LOCAL_LIST_MYSQL_URL")
    # 依据 raw 区分处理路径，保证 mysql_listing_db 只执行适用分支
    if not raw:
        # 调用 pytest.skip 完成 mysql_listing_db 此阶段的边界操作
        pytest.skip("PY11_LOCAL_LIST_MYSQL_URL is required for isolated MySQL checks")
    # 为 mysql_listing_db 准备 url 场景数据
    url = make_url(raw)
    # 用 url.host、url.get_backend_name 守住此处前置约束，不满足合法路径时立即拒绝继续
    if url.get_backend_name() != "mysql" or url.host != "127.0.0.1":
        # 终止 mysql_listing_db 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("Local listing MySQL checks require an explicit IPv4 loopback URL")
    # 为 mysql_listing_db 准备 schema 场景数据
    schema = "py11_local_list_" + uuid.uuid4().hex[:16]
    # 为 mysql_listing_db 准备 admin 场景数据
    admin = create_async_engine(url.set(database=None), hide_parameters=True)
    # 为 mysql_listing_db 准备 engine 场景数据
    engine: AsyncEngine | None = None
    # 为 mysql_listing_db 准备 owned 场景数据
    owned = False
    # 为 mysql_listing_db 准备 previous 场景数据
    previous = get_current_enterprise_id(), is_current_admin()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # CREATE 不覆盖已有 schema，只有本次成功创建的随机名字可以清理。
        async with admin.begin() as connection:
            # 等待 connection.execute 完成 mysql_listing_db 此阶段的边界操作
            await connection.execute(text(f"CREATE DATABASE `{schema}` CHARACTER SET utf8mb4"))
        # 为 mysql_listing_db 准备 owned 场景数据
        owned = True
        # 为 mysql_listing_db 准备 engine 场景数据
        engine = create_async_engine(url.set(database=schema), hide_parameters=True)
        # 等待 initialize_listing_db 完成 mysql_listing_db 此阶段的边界操作
        await initialize_listing_db(engine)
        # 把资源使用限定在 engine.connect() 内，退出时交还上下文管理器收尾
        async with engine.connect() as connection:
            # 核对 connection.scalar、text 满足 mysql_listing_db 的预期契约
            assert await connection.scalar(text("SELECT @@foreign_key_checks")) == 1
        # 调用 set_enterprise_context 完成 mysql_listing_db 此阶段的边界操作
        set_enterprise_context(7)
        # 向调用方逐项交付 (async_sessionmaker(engine, class_=EnterpriseAwareAsyncSession, expire_on_commit=…
        yield async_sessionmaker(engine, class_=EnterpriseAwareAsyncSession, expire_on_commit=False), engine
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用方会话已退出后关闭私有池、删除自有 schema 并恢复企业上下文。
        set_enterprise_context(*previous)
        # 依据 engine 区分处理路径，保证 mysql_listing_db 只执行适用分支
        if engine is not None:
            # 完成 engine.dispose 的资源收尾，避免 mysql_listing_db 结束后继续占用该资源
            await engine.dispose()
        # 依据 owned 区分处理路径，保证 mysql_listing_db 只执行适用分支
        if owned:
            # 将数据库操作限定在 admin.begin() 的生命周期内，由上下文完成退出处理
            async with admin.begin() as connection:
                # 等待 connection.execute 完成 mysql_listing_db 此阶段的边界操作
                await connection.execute(text(f"DROP DATABASE `{schema}`"))
        # 完成 admin.dispose 的资源收尾，避免 mysql_listing_db 结束后继续占用该资源
        await admin.dispose()


@pytest.mark.parametrize("size", [0, 1, 50, 200])
async def test_mysql_listing_query_count(mysql_listing_db: ListingDB, size: int) -> None:
    """实际 MySQL 驱动执行次数保持空页 2、非空页 4，结果仍完整。"""
    # 等待 seed 完成 test_mysql_listing_query_count 此阶段的边界操作
    await seed(
        mysql_listing_db,
        [row for index in range(1, size + 1) for row in (provider(index), account(index, index), model(index, index))],
    )
    # 为 mysql_listing_query_count 准备 (factory, engine) 场景数据
    factory, engine = mysql_listing_db
    # 把资源使用限定在 _statements(engine) 内，退出时交还上下文管理器收尾
    with _statements(engine) as statements:
        # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
        async with factory() as session:
            # 保留 response 的实际执行结果，供 mysql_listing_query_count 核对行为
            response = await listing(session, per_page=200)
    # 为 mysql_listing_query_count 准备 payload 场景数据
    payload = json.loads(response.body)["data"]
    # 核对 response.status_code、size、payload 满足 mysql_listing_query_count 的预期契约
    assert response.status_code == 200 and payload["total"] == size
    # 核对 size、len、statements、payload 满足 mysql_listing_query_count 的预期契约
    assert len(payload["items"]) == size and len(statements) == (4 if size else 2)
    # 核对 all、item、payload 满足 mysql_listing_query_count 的预期契约
    assert all(
        item["node_count"] == item["healthy_node_count"] == item["enabled_model_count"] == 1
        for item in payload["items"]
    )


async def test_mysql_mixed_scope_page_and_original_collation(mysql_listing_db: ListingDB) -> None:
    """作用域成对过滤；节点 Python 精确判断与模型 SQL 排序规则均保持。"""
    # MySQL 的非二进制 CHECK 可接受大写状态，节点汇总仍须按原 Python 字符串比较。
    await seed(
        mysql_listing_db,
        [
            provider(1),
            provider(2, enterprise=8),
            account(1, 1, status="HEALTHY"),
            account(2, 2, enterprise=8, provider_enterprise=8),
            account(3, 1, enterprise=8),
            model(1, 1, status="AVAILABLE"),
            model(2, 2),
        ],
    )
    # 把资源使用限定在 mysql_listing_db[0]() 内，退出时交还上下文管理器收尾
    async with mysql_listing_db[0]() as session:
        # 保留 response 的实际执行结果，供 mysql_mixed_scope_page_and_original_collation 核对行为
        response = await listing(session, role="admin", enterprise=None)
    # 为 mysql_mixed_scope_page_and_original_collation 准备 items 场景数据
    items = json.loads(response.body)["data"]["items"]
    # 错 scope 的 ID 3 不纳入第一家；大写模型状态沿用原 SQL 的不区分大小写行为。
    assert [
        (row["node_count"], row["healthy_node_count"], row["overall_status"], row["enabled_model_count"])
        for row in items
    ] == [(1, 0, "unavailable", 1), (1, 1, "healthy", 1)]


@pytest.mark.parametrize("isolation,expected", [("REPEATABLE READ", "healthy"), ("READ COMMITTED", "degraded")])
async def test_mysql_keeps_caller_isolation_and_fixed_parent_page(
    mysql_listing_db: ListingDB, monkeypatch: pytest.MonkeyPatch, isolation: str, expected: str
) -> None:
    """父页读取后外部修改节点和新增供应商，保留原隔离级别且不混入新父行。"""
    # 等待 seed 完成 test_mysql_keeps_caller_isolation_and_fixed_parent_page 此阶段的边界操作
    await seed(mysql_listing_db, [provider(1), account(1, 1), model(1, 1)])
    # 为 mysql_keeps_caller_isolation_and_fixed_parent_page 准备 (factory, _engine) 场景数据
    factory, _engine = mysql_listing_db
    # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
    async with factory() as session:
        # 等待 session.connection 完成 test_mysql_keeps_caller_isolation_and_fixed_parent_page 此阶段的边界操作
        await session.connection(execution_options={"isolation_level": isolation})
        # 为 mysql_keeps_caller_isolation_and_fixed_parent_page 准备 execute 场景数据
        execute = session.execute
        # 为 mysql_keeps_caller_isolation_and_fixed_parent_page 准备 published 场景数据
        published = False

        async def execute_and_publish(statement: Any, *args: Any, **kwargs: Any) -> Any:
            """只在实际父页结果已取得后提交第二事务，不模拟 SQL 读取结果。"""
            # 复用并允许修改外层函数的状态 published
            nonlocal published
            # 保留 result 的实际执行结果，供 execute_and_publish 核对行为
            result = await execute(statement, *args, **kwargs)
            # 依据 isinstance、statement、Select、Provider、published 区分处理路径，保证 execute_and_publish 只执行适用分支
            if (
                isinstance(statement, Select)
                and statement.column_descriptions[0].get("expr") is Provider
                and not published
            ):
                # 新供应商不属于固定父页，节点旧/新值则应服从调用方原有 RR/RC。
                published = True
                # 将数据库操作限定在 factory.begin() 的生命周期内，由上下文完成退出处理
                async with factory.begin() as writer:
                    # 等待 writer.execute 完成 execute_and_publish 此阶段的边界操作
                    await writer.execute(
                        update(ProviderAccount).where(ProviderAccount.id == 1).values(last_probe_status="degraded")
                    )
                    # 通过 writer.add 维护 execute_and_publish 的阶段集合，使后续成员处理基于最新状态
                    writer.add(provider(2))
                    # 调用 writer.flush 执行其约定操作
                    await writer.flush()
                    # 通过 writer.add 维护 execute_and_publish 的阶段集合，使后续成员处理基于最新状态
                    writer.add(account(2, 2))
            # 将 result 交还调用方，作为 execute_and_publish 的处理结果
            return result

        # 为 mysql_keeps_caller_isolation_and_fixed_parent_page 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(session, "execute", execute_and_publish)
        # 保留 response 的实际执行结果，供 mysql_keeps_caller_isolation_and_fixed_parent_page 核对行为
        response = await listing(session)
        # 为 mysql_keeps_caller_isolation_and_fixed_parent_page 准备 payload 场景数据
        payload = json.loads(response.body)["data"]
        # 核对 published、payload、row 满足 mysql_keeps_caller_isolation_and_fixed_parent_page 的预期契约
        assert published and payload["total"] == 1 and [row["id"] for row in payload["items"]] == [1]
        # 核对 expected、payload 满足 mysql_keeps_caller_isolation_and_fixed_parent_page 的预期契约
        assert payload["items"][0]["overall_status"] == expected
    # 下一独立事务可以看见新增父行及节点，合批不建立跨请求状态。
    async with factory() as session:
        # 为 mysql_keeps_caller_isolation_and_fixed_parent_page 准备 following 场景数据
        following = json.loads((await listing(session)).body)["data"]
        # 核对 following、len 满足 mysql_keeps_caller_isolation_and_fixed_parent_page 的预期契约
        assert following["total"] == 2 and len(following["items"]) == 2
