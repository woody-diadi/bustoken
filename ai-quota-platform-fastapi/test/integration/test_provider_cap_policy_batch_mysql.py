"""PY-11：在显式指定的本机 MySQL 上验证批量策略读取与调用方事务。"""

# 临时 schema 由每项测试创建和销毁；不读取项目业务数据库配置。
from __future__ import annotations

# 装配 asyncio 依赖，使 test_provider_cap_policy_batch_mysql 使用标准接口完成其职责
import asyncio

# 装配 AsyncIterator 依赖，使 test_provider_cap_policy_batch_mysql 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 Decimal 依赖，使 test_provider_cap_policy_batch_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 os 依赖，使 test_provider_cap_policy_batch_mysql 使用标准接口完成其职责
import os

# 装配 Any 依赖，使 test_provider_cap_policy_batch_mysql 使用标准接口完成其职责
from typing import Any

# 装配 uuid 依赖，使 test_provider_cap_policy_batch_mysql 使用标准接口完成其职责
import uuid

# 只执行有限功能场景；控制另一事务的发布时点，不进行并发负载或容量测量。
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Column, Integer, MetaData, Table, select, text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import make_url

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import EnterpriseAwareAsyncSession

# 复用真实实现 app.core.enterprise_context，避免在本模块复制其规则
from app.core.enterprise_context import get_current_enterprise_id, is_current_admin, set_enterprise_context

# 复用真实实现 app.domains.accounting.gateway_production，避免在本模块复制其规则
from app.domains.accounting.gateway_production import SqlAlchemyGatewayLifecycle

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderUsageCapPolicy as Policy

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderUsageCapPolicyLine as Line

# 复用真实实现 app.domains.supply.provider_cap_repository，避免在本模块复制其规则
from app.domains.supply.provider_cap_repository import SqlAlchemyProviderCapRepository

# 复用真实实现 app.domains.supply.provider_caps，避免在本模块复制其规则
from app.domains.supply.provider_caps import ProviderCapLine, policy_checksum

# 复用真实实现 test.unit.test_provider_cap_policy_batch，避免在本模块复制其规则
from test.unit.test_provider_cap_policy_batch import _entry, _seed, _statements


# 函数级独立 schema 避免跨测试残留，真实 cap 表仍带全部列、索引、CHECK 与外键。
@pytest.fixture
async def mysql_cap_db() -> AsyncIterator[tuple[async_sessionmaker[EnterpriseAwareAsyncSession], AsyncEngine]]:
    """在显式授权的回环 MySQL 连接上建立独立最小 cap 数据库。"""
    # 未提供专用地址时跳过，绝不退回 settings 的业务库地址。
    raw = os.environ.get("PY11_CAP_BATCH_MYSQL_URL")
    # 依据 raw 区分处理路径，保证 mysql_cap_db 只执行适用分支
    if not raw:
        # 调用 pytest.skip 完成 mysql_cap_db 此阶段的边界操作
        pytest.skip("PY11_CAP_BATCH_MYSQL_URL is required for isolated local MySQL checks")
    # 为 mysql_cap_db 准备 url 场景数据
    url = make_url(raw)
    # 用 url.host、url.get_backend_name 守住此处前置约束，不满足合法路径时立即拒绝继续
    if url.get_backend_name() != "mysql" or url.host != "127.0.0.1":
        # 终止 mysql_cap_db 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("PY-11 MySQL tests require an explicit IPv4 loopback MySQL URL")
    # 为 mysql_cap_db 准备 schema 场景数据
    schema = "py11_cap_batch_" + uuid.uuid4().hex[:16]
    # 为 mysql_cap_db 准备 admin 场景数据
    admin = create_async_engine(url.set(database=None))
    # 为 mysql_cap_db 准备 engine 场景数据
    engine: AsyncEngine | None = None
    # 为 mysql_cap_db 准备 owned 场景数据
    owned = False
    # 为 mysql_cap_db 准备 previous 场景数据
    previous = get_current_enterprise_id(), is_current_admin()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # CREATE 不使用 IF NOT EXISTS；已有同名库时拒绝，只有本次新建库可清理。
        async with admin.begin() as connection:
            # 等待 connection.execute 完成 mysql_cap_db 此阶段的边界操作
            await connection.execute(text(f"CREATE DATABASE `{schema}` CHARACTER SET utf8mb4"))
        # 为 mysql_cap_db 准备 owned 场景数据
        owned = True
        # 为 mysql_cap_db 准备 engine 场景数据
        engine = create_async_engine(url.set(database=schema))
        # 为 mysql_cap_db 准备 metadata 场景数据
        metadata = MetaData()
        # 父表只准备同型主键身份，cap 两表使用完整生产模型定义，不禁用外键。
        for name in ("enterprises", "users", "providers"):
            # 调用 Table 完成 mysql_cap_db 此阶段的边界操作
            Table(name, metadata, Column("id", Integer, primary_key=True, autoincrement=False))
        # 调用 Policy.__table__.to_metadata 完成 mysql_cap_db 此阶段的边界操作
        Policy.__table__.to_metadata(metadata)
        # 调用 Line.__table__.to_metadata 完成 mysql_cap_db 此阶段的边界操作
        Line.__table__.to_metadata(metadata)
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        async with engine.begin() as connection:
            # 等待 connection.run_sync 完成 mysql_cap_db 此阶段的边界操作
            await connection.run_sync(metadata.create_all)
            # 等待 connection.execute 完成 mysql_cap_db 此阶段的边界操作
            await connection.execute(metadata.tables["enterprises"].insert(), [{"id": 7}, {"id": 8}])
            # 等待 connection.execute 完成 mysql_cap_db 此阶段的边界操作
            await connection.execute(metadata.tables["users"].insert(), [{"id": 9}])
            # 等待 connection.execute 完成 mysql_cap_db 此阶段的边界操作
            await connection.execute(metadata.tables["providers"].insert(), [{"id": 1}, {"id": 2}])
            # 核对 connection.scalar、text 满足 mysql_cap_db 的预期契约
            assert await connection.scalar(text("SELECT @@foreign_key_checks")) == 1
        # 调用 set_enterprise_context 完成 mysql_cap_db 此阶段的边界操作
        set_enterprise_context(7)
        # 向调用方逐项交付 (async_sessionmaker(engine, class_=EnterpriseAwareAsyncSession, expire_on_commit=…
        yield async_sessionmaker(engine, class_=EnterpriseAwareAsyncSession, expire_on_commit=False), engine
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 先关闭测试池，再删除本项拥有的随机 schema，恢复请求上下文。
        set_enterprise_context(*previous)
        # 依据 engine 区分处理路径，保证 mysql_cap_db 只执行适用分支
        if engine is not None:
            # 完成 engine.dispose 的资源收尾，避免 mysql_cap_db 结束后继续占用该资源
            await engine.dispose()
        # 依据 owned 区分处理路径，保证 mysql_cap_db 只执行适用分支
        if owned:
            # 将数据库操作限定在 admin.begin() 的生命周期内，由上下文完成退出处理
            async with admin.begin() as connection:
                # 等待 connection.execute 完成 mysql_cap_db 此阶段的边界操作
                await connection.execute(text(f"DROP DATABASE `{schema}`"))
        # 完成 admin.dispose 的资源收尾，避免 mysql_cap_db 结束后继续占用该资源
        await admin.dispose()


# 单次功能调用包括零策略和参数分批边界，查询数使用真实 MySQL 驱动执行事件统计。
@pytest.mark.parametrize("size", [0, 1, 20, 500, 501])
async def test_mysql_actual_gateway_query_count(mysql_cap_db: tuple[Any, AsyncEngine], size: int) -> None:
    """实际 MySQL 网关加载使用一次父查询加有限明细批次。"""
    # 为 mysql_actual_gateway_query_count 准备 (factory, engine) 场景数据
    factory, engine = mysql_cap_db
    # 等待 _seed 完成 test_mysql_actual_gateway_query_count 此阶段的边界操作
    await _seed(factory, [_entry(i) for i in range(1, size + 1)])
    # 把资源使用限定在 _statements(engine) 内，退出时交还上下文管理器收尾
    with _statements(engine) as statements:
        # 将数据库操作限定在 factory.begin() 的生命周期内，由上下文完成退出处理
        async with factory.begin() as session:
            # 保留 result 的实际执行结果，供 mysql_actual_gateway_query_count 核对行为
            result = await SqlAlchemyGatewayLifecycle(factory, redis=object())._provider_cap_policy(
                session,
                SqlAlchemyProviderCapRepository(session),
                enterprise_id=7,
                access_key_id=11,
                department_id=5,
                cycle_key="2026-09-01T00:00:00+00:00",
            )
    # 核对 result.id、size 满足 mysql_actual_gateway_query_count 的预期契约
    assert (result.id if result is not None else None) == (size if size else None)
    # 核对 len、statements、size 满足 mysql_actual_gateway_query_count 的预期契约
    assert len(statements) == 1 + (size + 499) // 500
    # 核对 all、sql.startswith、statements 满足 mysql_actual_gateway_query_count 的预期契约
    assert all(sql.startswith("select ") for sql in statements)
    # 核对 all、sql、statements、sql.split 满足 mysql_actual_gateway_query_count 的预期契约
    assert all("enterprise_id" in sql.split(" where ")[1] for sql in statements)


# 单条恢复和批量快照逐字段对齐，MySQL Decimal 与 UTC 时间不能在转换中丢失。
async def test_mysql_batch_matches_existing_single_reads(mysql_cap_db: tuple[Any, AsyncEngine]) -> None:
    """完整字段、父行顺序和供应商顺序保留。"""
    # 为 mysql_batch_matches_existing_single_reads 准备 (factory, _engine) 场景数据
    factory, _engine = mysql_cap_db
    # 等待 _seed 完成 test_mysql_batch_matches_existing_single_reads 此阶段的边界操作
    await _seed(factory, [_entry(1), _entry(2), _entry(3, empty=True)])
    # 将数据库操作限定在 factory.begin() 的生命周期内，由上下文完成退出处理
    async with factory.begin() as session:
        # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
        rows = (await session.execute(select(Policy).order_by(Policy.id.desc()))).scalars().all()
        # 为 mysql_batch_matches_existing_single_reads 准备 repository 场景数据
        repository = SqlAlchemyProviderCapRepository(session)
        # 为 mysql_batch_matches_existing_single_reads 准备 expected 场景数据
        expected = tuple([await repository.policy_by_id(int(row.id)) for row in rows])
        # 核对 expected、repository.policies_from_rows、rows 满足 mysql_batch_matches_existing_single_reads 的预期契约
        assert await repository.policies_from_rows(rows) == expected
        # 核对 expected[索引].lines、expected 满足 mysql_batch_matches_existing_single_reads 的预期契约
        assert expected[0].lines == ()


# 事务里的脏 ORM 对象仍在明细查询前自动 flush，之后由调用方显式回滚。
async def test_mysql_autoflush_and_rollback(mysql_cap_db: tuple[Any, AsyncEngine]) -> None:
    """批量读取不提交 pending 变更。"""
    # 为 mysql_autoflush_and_rollback 准备 (factory, engine) 场景数据
    factory, engine = mysql_cap_db
    # 等待 _seed 完成 test_mysql_autoflush_and_rollback 此阶段的边界操作
    await _seed(factory, [_entry(1)])
    # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
    async with factory() as session:
        # 按查询约定提取 row，让后续逻辑区分空结果和实际记录
        row = (await session.execute(select(Policy))).scalar_one()
        # 按查询约定提取 lines，让后续逻辑区分空结果和实际记录
        lines = (await session.execute(select(Line).order_by(Line.provider_id))).scalars().all()
        # 为 mysql_autoflush_and_rollback 准备 original_checksum 场景数据
        original_checksum = row.checksum
        # 合成合法事务状态用于验证 flush，不改变管理 API 的不可编辑规则。
        lines[0].ratio, lines[1].ratio = Decimal("0.700000000000"), Decimal("0.300000000000")
        # 为 mysql_autoflush_and_rollback 准备 row.checksum 场景数据
        row.checksum = policy_checksum([ProviderCapLine(int(line.provider_id), line.ratio) for line in lines])
        # 把资源使用限定在 _statements(engine) 内，退出时交还上下文管理器收尾
        with _statements(engine) as statements:
            # 保留 result 的实际执行结果，供 mysql_autoflush_and_rollback 核对行为
            result = await SqlAlchemyProviderCapRepository(session).policies_from_rows([row])
        # 核对 result[索引].lines[索引].ratio、Decimal、result[索引].lines、result 满足 mysql_autoflush_and_rollback 的预期契约
        assert result[0].lines[0].ratio == Decimal("0.700000000000")
        # 核对 any、sql.startswith、statements 满足 mysql_autoflush_and_rollback 的预期契约
        assert any(sql.startswith("update ") for sql in statements)
        # 回滚事务，撤销尚未提交的数据库变更
        await session.rollback()
    # 独立连接读取原值，核对真实数据库事务回滚。
    async with factory.begin() as session:
        # 为 mysql_autoflush_and_rollback 准备 original 场景数据
        original = await SqlAlchemyProviderCapRepository(session).policy_by_id(1)
        # 核对 original.checksum、original_checksum 满足 mysql_autoflush_and_rollback 的预期契约
        assert original.checksum == original_checksum
        # 核对 original.lines[索引].ratio、Decimal、original.lines 满足 mysql_autoflush_and_rollback 的预期契约
        assert original.lines[0].ratio == Decimal("0.600000000000")


# 读取集合确定后发布新策略，批量阶段只加载原集合；下一调用重新发现新版本。
@pytest.mark.parametrize("isolation", ["REPEATABLE READ", "READ COMMITTED"])
async def test_mysql_publication_between_parent_and_line_reads(
    mysql_cap_db: tuple[Any, AsyncEngine], isolation: str
) -> None:
    """并发发布不混入已确定的本次父集合，下一事务看到新策略。"""
    # 为 mysql_publication_between_parent_and_line_reads 准备 (factory, _engine) 场景数据
    factory, _engine = mysql_cap_db
    # 等待 _seed 完成 test_mysql_publication_between_parent_and_line_reads 此阶段的边界操作
    await _seed(factory, [_entry(1)])
    # 为 mysql_publication_between_parent_and_line_reads 准备 lifecycle 场景数据
    lifecycle = SqlAlchemyGatewayLifecycle(factory, redis=object())
    # 为 mysql_publication_between_parent_and_line_reads 准备 publisher 场景数据
    publisher = None

    # 在父查询完成后用另一独立事务发布，以确定时点重现读写交错。
    class PublishAfterParents(SqlAlchemyProviderCapRepository):
        """只为功能测试插入一个已提交的新版本。"""

        async def policies_from_rows(self, rows: Any) -> Any:
            """并发启动发布，保留当前事务真实范围锁的阻塞语义。"""
            # 复用并允许修改外层函数的状态 publisher
            nonlocal publisher
            # 为 policies_from_rows 准备 publisher 场景数据
            publisher = asyncio.create_task(_seed(factory, [_entry(2, scope="access_key", scope_id=11)]))
            # 依据 isolation 区分处理路径，保证 policies_from_rows 只执行适用分支
            if isolation == "REPEATABLE READ":
                # The current locking read retains its next-key range until the caller ends the transaction.
                with pytest.raises(TimeoutError):
                    # 等待 asyncio.wait_for 完成 policies_from_rows 此阶段的边界操作
                    await asyncio.wait_for(asyncio.shield(publisher), timeout=0.15)
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # READ COMMITTED permits the insert, but its new parent is outside this frozen row set.
                await asyncio.wait_for(asyncio.shield(publisher), timeout=10)
            # 将 super(…).policies_from_rows、rows、super 交还调用方，作为 policies_from_rows 的处理结果
            return await super().policies_from_rows(rows)

    # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
    async with factory() as session:
        # 本项显式选择隔离级别，不修改服务或连接池的全局默认值。
        await session.connection(execution_options={"isolation_level": isolation})
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 保留 result 的实际执行结果，供 mysql_publication_between_parent_and_line_reads 核对行为
            result = await lifecycle._provider_cap_policy(
                session,
                PublishAfterParents(session),
                enterprise_id=7,
                access_key_id=11,
                department_id=5,
                cycle_key="2026-09-01T00:00:00+00:00",
            )
            # 核对 result.id 满足 mysql_publication_between_parent_and_line_reads 的预期契约
            assert result.id == 1
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 回滚事务，撤销尚未提交的数据库变更
            await session.rollback()
            # 依据 publisher 区分处理路径，保证 test_mysql_publication_between_parent_and_line_reads 只执行适用分支
            if publisher is not None:
                # 等待 asyncio.wait_for 完成 test_mysql_publication_between_parent_and_line_reads 此阶段的边界操作
                await asyncio.wait_for(publisher, timeout=10)
    # 将数据库操作限定在 factory.begin() 的生命周期内，由上下文完成退出处理
    async with factory.begin() as session:
        # 保留 result 的实际执行结果，供 mysql_publication_between_parent_and_line_reads 核对行为
        result = await lifecycle._provider_cap_policy(
            session,
            SqlAlchemyProviderCapRepository(session),
            enterprise_id=7,
            access_key_id=11,
            department_id=5,
            cycle_key="2026-09-01T00:00:00+00:00",
        )
        # 核对 result.id 满足 mysql_publication_between_parent_and_line_reads 的预期契约
        assert result.id == 2


# 真实 MySQL 下仍校验最终未选中的坏策略，并过滤其它企业的配置。
@pytest.mark.parametrize("foreign", [False, True])
async def test_mysql_invalid_candidate_and_tenant_boundary(
    mysql_cap_db: tuple[Any, AsyncEngine], foreign: bool
) -> None:
    """同企业坏策略拒绝，其它企业坏策略不混入本次读取。"""
    # 为 mysql_invalid_candidate_and_tenant_boundary 准备 (factory, _engine) 场景数据
    factory, _engine = mysql_cap_db
    # 为 mysql_invalid_candidate_and_tenant_boundary 准备 invalid 场景数据
    invalid = _entry(4, enterprise=8 if foreign else 7, scope="department", scope_id=999)
    # 为 mysql_invalid_candidate_and_tenant_boundary 准备 invalid[0].checksum 场景数据
    invalid[0].checksum = "0" * 64
    # 等待 _seed 完成 test_mysql_invalid_candidate_and_tenant_boundary 此阶段的边界操作
    await _seed(factory, [_entry(1), _entry(3, scope="access_key", scope_id=11), invalid])
    # 为 mysql_invalid_candidate_and_tenant_boundary 准备 lifecycle 场景数据
    lifecycle = SqlAlchemyGatewayLifecycle(factory, redis=object())
    # 依据 foreign 区分处理路径，保证 test_mysql_invalid_candidate_and_tenant_boundary 只执行适用分支
    if foreign:
        # 将数据库操作限定在 factory.begin() 的生命周期内，由上下文完成退出处理
        async with factory.begin() as session:
            # 保留 result 的实际执行结果，供 mysql_invalid_candidate_and_tenant_boundary 核对行为
            result = await lifecycle._provider_cap_policy(
                session,
                SqlAlchemyProviderCapRepository(session),
                enterprise_id=7,
                access_key_id=11,
                department_id=5,
                cycle_key="2026-09-01T00:00:00+00:00",
            )
            # 核对 result.id 满足 mysql_invalid_candidate_and_tenant_boundary 的预期契约
            assert result.id == 3
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 让调用方事务管理器正常收到错误并回滚，不捕获后强行提交。
        with pytest.raises(ValueError, match="published policy checksum is invalid"):
            # 将数据库操作限定在 factory.begin() 的生命周期内，由上下文完成退出处理
            async with factory.begin() as session:
                # 等待 lifecycle._provider_cap_policy 完成 test_mysql_invalid_candidate_and_tenant_boundary 此阶段的边界操作
                await lifecycle._provider_cap_policy(
                    session,
                    SqlAlchemyProviderCapRepository(session),
                    enterprise_id=7,
                    access_key_id=11,
                    department_id=5,
                    cycle_key="2026-09-01T00:00:00+00:00",
                )
