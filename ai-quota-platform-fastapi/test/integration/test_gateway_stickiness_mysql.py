"""Real MySQL affinity upserts, expiration, rollback, tenant isolation and concurrent completion."""

# Own a disposable mysqld instance; this suite never reads application database credentials.
import asyncio

# 装配 UTC, datetime, timedelta 依赖，使 test_gateway_stickiness_mysql 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 os 依赖，使 test_gateway_stickiness_mysql 使用标准接口完成其职责
import os

# 装配 pytest 依赖，使 test_gateway_stickiness_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import delete, func, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountPoolMembership, StickyBinding

# 复用真实实现 app.domains.supply.stickiness，避免在本模块复制其规则
from app.domains.supply.stickiness import STICKY_TTL, StickyRoute, load_sticky_account_id, save_sticky_binding

# 复用真实实现 test.integration.test_content_safety_rule_mysql，避免在本模块复制其规则
from test.integration.test_content_safety_rule_mysql import isolated_mysql as isolated_mysql


# Local MySQL integration is explicitly enabled by the test runner.
pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_ISOLATED_MYSQL") != "1", reason="Requires owned isolated MySQL"
)


@pytest.mark.asyncio
async def test_affinity_mysql_lifecycle_and_concurrent_completion(isolated_mysql) -> None:
    """Use the real binding model and repository with minimal referenced parent tables."""
    # Parent stubs contain exactly the identity/state columns used by the real binding foreign keys.
    db = isolated_mysql
    # 调用 db.exec_driver_sql 完成 test_affinity_mysql_lifecycle_and_concurrent_completion 此阶段的边界操作
    db.exec_driver_sql("CREATE TABLE enterprises (id INT PRIMARY KEY)")
    # 调用 db.exec_driver_sql 完成 test_affinity_mysql_lifecycle_and_concurrent_completion 此阶段的边界操作
    db.exec_driver_sql("CREATE TABLE account_pools (id BIGINT PRIMARY KEY, status VARCHAR(32) NOT NULL)")
    # 调用 db.exec_driver_sql 完成 test_affinity_mysql_lifecycle_and_concurrent_completion 此阶段的边界操作
    db.exec_driver_sql(
        "CREATE TABLE account_pool_memberships (id BIGINT PRIMARY KEY, pool_id BIGINT NOT NULL,"
        " account_id INT NOT NULL, scope_key VARCHAR(128) NOT NULL, enabled BOOL NOT NULL, updated_at DATETIME(6),"
        " UNIQUE KEY membership_scope (pool_id,account_id,scope_key))"
    )
    # 调用 StickyBinding.__table__.create 完成 test_affinity_mysql_lifecycle_and_concurrent_completion 此阶段的边界操作
    StickyBinding.__table__.create(db)
    # 调用 db.exec_driver_sql 完成 test_affinity_mysql_lifecycle_and_concurrent_completion 此阶段的边界操作
    db.exec_driver_sql("INSERT INTO enterprises VALUES (7)")
    # 调用 db.exec_driver_sql 完成 test_affinity_mysql_lifecycle_and_concurrent_completion 此阶段的边界操作
    db.exec_driver_sql("INSERT INTO account_pools VALUES (11,'active'),(21,'active')")
    # 调用 db.exec_driver_sql 完成 test_affinity_mysql_lifecycle_and_concurrent_completion 此阶段的边界操作
    db.exec_driver_sql(
        "INSERT INTO account_pool_memberships (id,pool_id,account_id,scope_key,enabled) VALUES "
        "(1,11,3,'system',1),(2,11,6,'system',1),(3,21,9,'enterprise:7',1)"
    )
    # 提交事务，使本次数据库变更生效
    db.commit()
    # Every operation uses a new transaction to reproduce separate workers and requests.
    engine = create_async_engine(db.engine.url.set(drivername="mysql+aiomysql", database="bug05"))
    # 为 affinity_mysql_lifecycle_and_concurrent_completion 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 affinity_mysql_lifecycle_and_concurrent_completion 准备 at 场景数据
    at = datetime(2026, 9, 15, tzinfo=UTC)
    # 为 affinity_mysql_lifecycle_and_concurrent_completion 准备 route 场景数据
    route = StickyRoute("system", 11, b"a" * 32)

    # 定义异步函数 remember，接收 account_id, instant, target
    async def remember(account_id, instant, target=route):
        # Each write is independently committed, as separate completed requests would be.
        async with sessions() as session, session.begin():
            # 等待 save_sticky_binding 完成 remember 此阶段的边界操作
            await save_sticky_binding(session, target, account_id=account_id, at=instant)

    # 定义异步函数 lookup，接收 instant, target
    async def lookup(instant, target=route):
        # Expiry is evaluated using caller-supplied UTC time, without sleeps or clock dependence.
        async with sessions() as session:
            # 将 load_sticky_account_id、session、target、instant 交还调用方，作为 lookup 的处理结果
            return await load_sticky_account_id(session, target, at=instant)

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # First success establishes the binding; exact expiry no longer counts as live.
        assert await lookup(at) is None
        # 等待 remember 完成 test_affinity_mysql_lifecycle_and_concurrent_completion 此阶段的边界操作
        await remember(6, at)
        # 核对 lookup、at、timedelta 满足 affinity_mysql_lifecycle_and_concurrent_completion 的预期契约
        assert await lookup(at + timedelta(seconds=1)) == 6
        # 核对 lookup、at、STICKY_TTL 满足 affinity_mysql_lifecycle_and_concurrent_completion 的预期契约
        assert await lookup(at + STICKY_TTL) is None
        # Distinct scopes, pools and session hashes cannot see or overwrite this binding.
        assert await lookup(at, StickyRoute("enterprise:7", 21, b"a" * 32)) is None
        # 核对 lookup、at、StickyRoute 满足 affinity_mysql_lifecycle_and_concurrent_completion 的预期契约
        assert await lookup(at, StickyRoute("system", 11, b"b" * 32)) is None
        # 等待 remember 完成 test_affinity_mysql_lifecycle_and_concurrent_completion 此阶段的边界操作
        await remember(9, at, StickyRoute("enterprise:7", 21, b"a" * 32))
        # 核对 lookup、at、StickyRoute 满足 affinity_mysql_lifecycle_and_concurrent_completion 的预期契约
        assert await lookup(at, StickyRoute("enterprise:7", 21, b"a" * 32)) == 9
        # A failed surrounding transaction must roll back the binding alongside accounting.
        with pytest.raises(RuntimeError, match="rollback"):
            # 将数据库操作限定在 sessions(), session.begin() 的生命周期内，由上下文完成退出处理
            async with sessions() as session, session.begin():
                # 等待 save_sticky_binding 完成 test_affinity_mysql_lifecycle_and_concurrent_completion 此阶段的边界操作
                await save_sticky_binding(session, route, account_id=3, at=at + timedelta(seconds=10))
                # 终止 test_affinity_mysql_lifecycle_and_concurrent_completion 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError("rollback")
        # 核对 lookup、at 满足 affinity_mysql_lifecycle_and_concurrent_completion 的预期契约
        assert await lookup(at) == 6
        # Out-of-order parallel completions converge on the newest success, without duplicate rows.
        await asyncio.gather(
            *(
                remember(3 if second % 2 else 6, at + timedelta(seconds=second))
                for second in (8, 3, 1, 7, 2, 9, 4, 6, 5)
            )
        )
        # 核对 lookup、at、timedelta 满足 affinity_mysql_lifecycle_and_concurrent_completion 的预期契约
        assert await lookup(at + timedelta(seconds=10)) == 3
        # Late replay neither changes the account nor extends its TTL or version.
        async with sessions() as session:
            # 按查询约定提取 before，让后续逻辑区分空结果和实际记录
            before = (
                await session.execute(select(StickyBinding).where(StickyBinding.scope_key == "system"))
            ).scalar_one()
            # 为 affinity_mysql_lifecycle_and_concurrent_completion 准备 (version, expiry) 场景数据
            version, expiry = before.version, before.expires_at
        # 等待 remember 完成 test_affinity_mysql_lifecycle_and_concurrent_completion 此阶段的边界操作
        await remember(6, at)
        # 等待 remember 完成 test_affinity_mysql_lifecycle_and_concurrent_completion 此阶段的边界操作
        await remember(3, at + timedelta(seconds=9))
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as session:
            # 按查询约定提取 after，让后续逻辑区分空结果和实际记录
            after = (
                await session.execute(select(StickyBinding).where(StickyBinding.scope_key == "system"))
            ).scalar_one()
            # 核对 after.account_id、after.version、version、after.expires_at、expiry 满足 affinity_mysql_lifecycle_and_concurr…
            assert after.account_id == 3 and after.version == version and after.expires_at == expiry
            # 核对 session.scalar、select(…).select_from、StickyBinding、select、func.c… 满足 affinity_mysql_lifecycle_and_conc…
            assert await session.scalar(select(func.count()).select_from(StickyBinding)) == 2
        # Disabled memberships stop affinity immediately and cannot renew it.
        async with sessions() as session, session.begin():
            # 等待 session.execute 完成 test_affinity_mysql_lifecycle_and_concurrent_completion 此阶段的边界操作
            await session.execute(
                update(AccountPoolMembership).where(AccountPoolMembership.id == 1).values(enabled=False)
            )
        # 核对 lookup、at、timedelta 满足 affinity_mysql_lifecycle_and_concurrent_completion 的预期契约
        assert await lookup(at + timedelta(seconds=10)) is None
        # 等待 remember 完成 test_affinity_mysql_lifecycle_and_concurrent_completion 此阶段的边界操作
        await remember(3, at + timedelta(minutes=10))
        # Deleting membership uses the real binding model's cascade foreign key.
        async with sessions() as session, session.begin():
            # 等待 session.execute 完成 test_affinity_mysql_lifecycle_and_concurrent_completion 此阶段的边界操作
            await session.execute(delete(AccountPoolMembership).where(AccountPoolMembership.id == 1))
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as session:
            # 核对 session.scalar、select(…).select_from、StickyBinding、select、func.c… 满足 affinity_mysql_lifecycle_and_conc…
            assert await session.scalar(select(func.count()).select_from(StickyBinding)) == 1
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Fixture cleanup stops only the mysqld instance whose datadir it owns.
        await engine.dispose()
