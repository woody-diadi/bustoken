"""本地供应商列表合批的真实 SQL 次数、作用域、对象状态与 HTTP 边界。"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 有限合成记录验证查询与返回值，不使用耗时阈值或业务数据库。
from collections.abc import AsyncIterator

# 装配 UTC, datetime 依赖，使 test_local_provider_listing_batch 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 json 依赖，使 test_local_provider_listing_batch 使用标准接口完成其职责
import json

# 装配 Any, cast 依赖，使 test_local_provider_listing_batch 使用标准接口完成其职责
from typing import Any, cast

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_local_provider_listing_batch 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import BigInteger, Column, Integer, MetaData, String, Table, UniqueConstraint, event, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

# 保留生产企业过滤、ORM 字段及数据库约束，父表只提供外键引用所需身份。
from app.core.database import EnterpriseAwareAsyncSession

# 复用真实实现 app.core.enterprise_context，避免在本模块复制其规则
from app.core.enterprise_context import get_current_enterprise_id, is_current_admin, set_enterprise_context

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import local_inference_api as api

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider, ProviderAccount

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderModel

# 复用真实实现 test.unit.test_local_inference_behavior，避免在本模块复制其规则
from test.unit.test_local_inference_behavior import request

# 复用真实实现 test.unit.test_provider_cap_policy_batch，避免在本模块复制其规则
from test.unit.test_provider_cap_policy_batch import _statements


# 时间固定用于完整输出比较；页面上限来自现有路由校验。
AT = datetime(2026, 1, 2, 3, 4, tzinfo=UTC)
# 为 local_provider_listing_batch 准备 ListingDB 场景数据
ListingDB = tuple[async_sessionmaker[EnterpriseAwareAsyncSession], AsyncEngine]


def listing_metadata() -> MetaData:
    """返回三张完整生产表及其最小外键父表，兼容 SQLite 和 MySQL。"""
    # 父表无需业务配置或凭据，只保留被引用列及复合唯一键。
    metadata = MetaData()
    # 逐轮处理 此处限定的输入，使 listing_metadata 按声明的范围推进
    for name in ("enterprises", "users"):
        # 调用 Table 完成 listing_metadata 此阶段的边界操作
        Table(name, metadata, Column("id", Integer, primary_key=True, autoincrement=False))
    # 调用 Table 完成 listing_metadata 此阶段的边界操作
    Table("canonical_models", metadata, Column("id", BigInteger, primary_key=True, autoincrement=False))
    # 逐轮处理 此处限定的输入，使 listing_metadata 按声明的范围推进
    for name in ("provider_credentials", "provider_quota_sources", "local_inference_network_policies"):
        # 调用 Table 完成 listing_metadata 此阶段的边界操作
        Table(
            name,
            metadata,
            Column("id", BigInteger, primary_key=True, autoincrement=False),
            Column("scope_key", String(128)),
            UniqueConstraint("id", "scope_key"),
        )
    # 调用 Table 完成 listing_metadata 此阶段的边界操作
    Table(
        "provider_subscription_products",
        metadata,
        Column("id", BigInteger, primary_key=True, autoincrement=False),
        Column("provider_id", Integer),
        Column("scope_key", String(128)),
        UniqueConstraint("id", "provider_id", "scope_key"),
    )
    # 被优化的三张表不删列、不移除 CHECK/外键，也不替换生产映射。
    for model in (Provider, ProviderAccount, ProviderModel):
        # 调用 cast(…).to_metadata 完成 listing_metadata 此阶段的边界操作
        cast(Table, model.__table__).to_metadata(metadata)
    # 将 metadata 交还调用方，作为 listing_metadata 的处理结果
    return metadata


async def initialize_listing_db(engine: AsyncEngine) -> None:
    """创建本项测试独占的表，填入有限的父企业身份。"""
    # 该函数只用于新建的内存库或独占 MySQL schema。
    metadata = listing_metadata()
    # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
    async with engine.begin() as connection:
        # 等待 connection.run_sync 完成 initialize_listing_db 此阶段的边界操作
        await connection.run_sync(metadata.create_all)
        # 等待 connection.execute 完成 initialize_listing_db 此阶段的边界操作
        await connection.execute(metadata.tables["enterprises"].insert(), [{"id": 7}, {"id": 8}])


@pytest.fixture
async def listing_db() -> AsyncIterator[ListingDB]:
    """使用真实 SQLite 与生产租户会话，启用外键和所有生产 CHECK。"""
    # CONCAT 仅兼容生产 ownership CHECK，不能替换或绕过其验证。
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    @event.listens_for(engine.sync_engine, "connect")
    def configure(connection: Any, _record: Any) -> None:
        """让 SQLite 执行同一归属约束并检查外键。"""
        # 本项私有连接不影响其他测试或应用引擎。
        connection.create_function("CONCAT", 2, lambda prefix, value: f"{prefix}{value}")
        # 调用 connection.execute 完成 configure 此阶段的边界操作
        connection.execute("PRAGMA foreign_keys=ON")

    # 为 listing_db 准备 previous 场景数据
    previous = get_current_enterprise_id(), is_current_admin()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 initialize_listing_db 完成 listing_db 此阶段的边界操作
        await initialize_listing_db(engine)
        # 调用 set_enterprise_context 完成 listing_db 此阶段的边界操作
        set_enterprise_context(7)
        # 向调用方逐项交付 (async_sessionmaker(engine, class_=EnterpriseAwareAsyncSession, expire_on_commit=…
        yield async_sessionmaker(engine, class_=EnterpriseAwareAsyncSession, expire_on_commit=False), engine
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 即使断言失败也恢复企业上下文并关闭全部本项连接。
        set_enterprise_context(*previous)
        # 完成 engine.dispose 的资源收尾，避免 listing_db 结束后继续占用该资源
        await engine.dispose()


def provider(identifier: int, *, enterprise: int = 7, kind: str = "ollama", status: str = "active") -> Provider:
    """构造带完整公开配置的本地或远程供应商。"""
    # 固定时间及自定义公开字段便于验证批量读取不改变序列化。
    return Provider(
        id=identifier,
        enterprise_id=enterprise,
        scope="enterprise",
        scope_key=f"enterprise:{enterprise}",
        code=f"local-{identifier}",
        name=f"Local {identifier}",
        api_base_url="http://synthetic.invalid",
        provider_type=kind,
        status=status,
        adapter_config={"synthetic": True},
        created_at=AT,
        updated_at=AT,
    )


def account(
    identifier: int,
    provider_id: int,
    *,
    enterprise: int = 7,
    provider_enterprise: int = 7,
    status: str = "healthy",
    at: datetime | None = AT,
) -> ProviderAccount:
    """构造合法节点，允许账户 scope 与供应商 scope 不同以验证原精确过滤。"""
    # 生产列表不按 manual_status 过滤；禁用节点也必须继续计入原统计。
    return ProviderAccount(
        id=identifier,
        enterprise_id=enterprise,
        scope="enterprise",
        scope_key=f"enterprise:{enterprise}",
        provider_id=provider_id,
        provider_scope_key=f"enterprise:{provider_enterprise}",
        account_label=f"node-{identifier}",
        availability_mode="unlimited",
        auth_scheme="none",
        unknown_usage_policy_version="synthetic-v1",
        last_probe_status=status,
        last_probe_at=at,
        manual_status="disabled",
        created_at=AT,
        updated_at=AT,
    )


def model(identifier: int, provider_id: int, *, active: bool = True, status: str = "available") -> ProviderModel:
    """构造保留原 SQL 可用状态判断的模型。"""
    # 不生成账户绑定，模型计数应仍只依赖供应商模型表的原条件。
    return ProviderModel(
        id=identifier,
        provider_id=provider_id,
        model_name=f"model-{identifier}",
        is_active=active,
        availability_status=status,
        created_at=AT.replace(tzinfo=None),
        updated_at=AT.replace(tzinfo=None),
    )


async def seed(db: ListingDB, rows: list[Any]) -> None:
    """在计数窗口外提交合成数据，不把建表和写入记为读取收益。"""
    # 按父表到子表的顺序 flush；ORM 模型没有声明关系依赖。
    factory, _engine = db
    # 将数据库操作限定在 factory.begin() 的生命周期内，由上下文完成退出处理
    async with factory.begin() as session:
        # 逐轮处理 Provider、ProviderAccount、ProviderModel，使 seed 按声明的范围推进
        for kind in (Provider, ProviderAccount, ProviderModel):
            # 调用 session.add_all 完成 seed 此阶段的边界操作
            session.add_all([row for row in rows if isinstance(row, kind)])
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await session.flush()


async def listing(
    session: EnterpriseAwareAsyncSession,
    *,
    role: str = "enterprise_owner",
    enterprise: int | None = 7,
    requested: int | None = None,
    page: int = 1,
    per_page: int = 50,
    status: str | None = None,
    keyword: str = "",
) -> Any:
    """调用真实路由函数，身份为有限测试用户，不替换查询或序列化。"""
    # 正常认证会同步更新企业上下文；测试同样设置，避免只覆盖显式 WHERE。
    set_enterprise_context(enterprise, role == "admin")
    # 为 listing 准备 user 场景数据
    user = User(id=9, role=role, enterprise_id=enterprise)
    # 将 api.list_local_providers、requested、status、keyword、page 交还调用方，作为 listing 的处理结果
    return await api.list_local_providers(request(), requested, status, keyword, page, per_page, session, user)


@pytest.mark.parametrize("size", [0, 1, 2, 50, 200])
async def test_actual_listing_query_count(listing_db: ListingDB, size: int) -> None:
    """非空页只执行总数、父行、节点、模型四次查询，空页不查明细。"""
    # 多个节点与模型防止错误 JOIN 相乘被少 SQL 的断言掩盖。
    await seed(
        listing_db,
        [row for index in range(1, size + 1) for row in (provider(index), account(index, index), model(index, index))],
    )
    # 为 actual_listing_query_count 准备 (factory, engine) 场景数据
    factory, engine = listing_db
    # 把资源使用限定在 _statements(engine) 内，退出时交还上下文管理器收尾
    with _statements(engine) as statements:
        # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
        async with factory() as session:
            # 保留 result 的实际执行结果，供 actual_listing_query_count 核对行为
            result = await listing(session, per_page=200)
    # 核对 result.status_code 满足 actual_listing_query_count 的预期契约
    assert result.status_code == 200
    # 为 actual_listing_query_count 准备 payload 场景数据
    payload = json.loads(result.body)["data"]
    # 核对 size、payload、len 满足 actual_listing_query_count 的预期契约
    assert payload["total"] == size and len(payload["items"]) == size
    # 核对 all、item、payload 满足 actual_listing_query_count 的预期契约
    assert all(
        item["node_count"] == item["healthy_node_count"] == item["enabled_model_count"] == 1
        for item in payload["items"]
    )
    # 核对 len、statements、size 满足 actual_listing_query_count 的预期契约
    assert len(statements) == (4 if size else 2)
    # 核对 all、sql.startswith、statements 满足 actual_listing_query_count 的预期契约
    assert all(sql.startswith("select ") for sql in statements)


@pytest.mark.parametrize(
    "statuses,healthy,overall",
    [
        ([], 0, "unavailable"),
        (["healthy", "healthy"], 2, "healthy"),
        (["healthy", "unknown"], 1, "degraded"),
        (["degraded", "unavailable"], 0, "degraded"),
        (["unknown", "unauthorized", "protocol_mismatch"], 0, "unavailable"),
    ],
)
async def test_original_node_summary_and_model_predicates(
    listing_db: ListingDB, statuses: list[str], healthy: int, overall: str
) -> None:
    """健康状态仍按原 Python 规则判定，模型保留 active 与 available 的合取。"""
    # NULL 探测时间和禁用节点均保持原统计范围。
    await seed(
        listing_db,
        [
            provider(1),
            *[account(index + 1, 1, status=value, at=AT if index else None) for index, value in enumerate(statuses)],
            model(1, 1),
            model(2, 1, active=False),
            model(3, 1, status="missing"),
        ],
    )
    # 把资源使用限定在 listing_db[0]() 内，退出时交还上下文管理器收尾
    async with listing_db[0]() as session:
        # 保留 result 的实际执行结果，供 original_node_summary_and_model_predicates 核对行为
        result = await listing(session)
    # 为 original_node_summary_and_model_predicates 准备 item 场景数据
    item = json.loads(result.body)["data"]["items"][0]
    # 核对 healthy、overall、item、len、statuses 满足 original_node_summary_and_model_predicates 的预期契约
    assert (item["node_count"], item["healthy_node_count"], item["overall_status"], item["enabled_model_count"]) == (
        len(statuses),
        healthy,
        overall,
        1,
    )
    # 核对 item、AT.isoformat、len、statuses 满足 original_node_summary_and_model_predicates 的预期契约
    assert item["last_probe_at"] == (AT.isoformat() if len(statuses) > 1 else None)
    # 核对 result.body.decode、item 满足 original_node_summary_and_model_predicates 的预期契约
    assert "credential_id" not in result.body.decode() and item["adapter_config"] == {"synthetic": True}


@pytest.mark.parametrize(
    "role,enterprise,requested,expected",
    [
        ("enterprise_owner", 7, None, [1, 3]),
        ("enterprise_owner", 7, 8, [1, 3]),
        ("enterprise_owner", 8, None, [2]),
        ("admin", None, None, [1, 2, 3]),
        ("admin", None, 7, [1, 3]),
        ("admin", None, 8, [2]),
    ],
)
@pytest.mark.parametrize("per_page", [1, 200])
async def test_scopes_are_paired_and_only_current_page_is_loaded(
    listing_db: ListingDB, role: str, enterprise: int | None, requested: int | None, expected: list[int], per_page: int
) -> None:
    """批次仅包含可见父行，节点必须同时匹配该供应商的 ID 与 scope。"""
    # ID 4 是远程供应商；ID 10 是同供应商但不同账户 scope，不能进入摘要。
    await seed(
        listing_db,
        [
            provider(1),
            provider(2, enterprise=8),
            provider(3),
            provider(4, kind="openai"),
            account(1, 1),
            account(2, 2, enterprise=8, provider_enterprise=8),
            account(3, 3),
            account(4, 4),
            account(10, 1, enterprise=8),
            model(1, 1),
            model(2, 2),
            model(3, 3),
        ],
    )
    # 为 scopes_are_paired_and_only_current_page_is_loaded 准备 (factory, engine) 场景数据
    factory, engine = listing_db
    # 为 scopes_are_paired_and_only_current_page_is_loaded 准备 loaded_accounts 场景数据
    loaded_accounts: list[int] = []

    def loaded(row: ProviderAccount, _context: Any) -> None:
        """记录真实物化的节点身份，不依赖弱引用 identity map 的保留时间。"""
        # 只保留合成数字 ID，不保留 ORM 对象或节点配置。
        loaded_accounts.append(row.id)

    # 调用 event.listen 完成 test_scopes_are_paired_and_only_current_page_is_loaded 此阶段的边界操作
    event.listen(ProviderAccount, "load", loaded)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 _statements(engine) 内，退出时交还上下文管理器收尾
        with _statements(engine) as statements:
            # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
            async with factory() as session:
                # 保留 result 的实际执行结果，供 scopes_are_paired_and_only_current_page_is_loaded 核对行为
                result = await listing(
                    session, role=role, enterprise=enterprise, requested=requested, per_page=per_page
                )
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 实体监听器限定在本次调用，不能观察其他测试的节点。
        event.remove(ProviderAccount, "load", loaded)
    # 依据 role、requested、enterprise 区分处理路径，保证 test_scopes_are_paired_and_only_current_page_is_loaded 只执行适用分支
    if role != "admin" and requested not in (None, enterprise):
        # 核对 result.status_code 满足 scopes_are_paired_and_only_current_page_is_loaded 的预期契约
        assert result.status_code == 403
        # 核对 loaded_accounts、statements 满足 scopes_are_paired_and_only_current_page_is_loaded 的预期契约
        assert not loaded_accounts and not statements
        # 在 test_scopes_are_paired_and_only_current_page_is_loaded 此路径结束处理，避免落入后续不适用的操作
        return
    # 为 scopes_are_paired_and_only_current_page_is_loaded 准备 payload 场景数据
    payload = json.loads(result.body)["data"]
    # 核对 payload、len、expected、item、per_page 满足 scopes_are_paired_and_only_current_page_is_loaded 的预期契约
    assert payload["total"] == len(expected) and [item["id"] for item in payload["items"]] == expected[:per_page]
    # 核对 all、len、statements、item、payload 满足 scopes_are_paired_and_only_current_page_is_loaded 的预期契约
    assert all(item["node_count"] == 1 for item in payload["items"]) and len(statements) == 4
    # 混合企业页也不加载 ID/scope 交叉组合或当前页以外的节点。
    assert sorted(loaded_accounts) == expected[:per_page]


async def test_filter_order_empty_page_and_rollback(listing_db: ListingDB) -> None:
    """分页与筛选保持，查询照常 autoflush，读取不会代替调用方提交。"""
    # 等待 seed 完成 test_filter_order_empty_page_and_rollback 此阶段的边界操作
    await seed(listing_db, [provider(1), provider(2, status="disabled"), account(1, 1)])
    # 为 filter_order_empty_page_and_rollback 准备 (factory, engine) 场景数据
    factory, engine = listing_db
    # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
    async with factory() as session:
        # 为 filter_order_empty_page_and_rollback 准备 node 场景数据
        node = await session.get(ProviderAccount, 1)
        # 核对 node 满足 filter_order_empty_page_and_rollback 的预期契约
        assert node is not None
        # 为 filter_order_empty_page_and_rollback 准备 node.last_probe_status 场景数据
        node.last_probe_status = "degraded"
        # 保留 response 的实际执行结果，供 filter_order_empty_page_and_rollback 核对行为
        response = await listing(session, status="active", keyword="  Local 1  ")
        # 核对 json.loads、response.body 满足 filter_order_empty_page_and_rollback 的预期契约
        assert json.loads(response.body)["data"]["items"][0]["overall_status"] == "degraded"
        # 回滚事务，撤销尚未提交的数据库变更
        await session.rollback()
    # 回滚后重新读取必须恢复原状态；超出末页不触发任何明细 SQL。
    async with factory() as session:
        # 为 filter_order_empty_page_and_rollback 准备 restored 场景数据
        restored = await session.get(ProviderAccount, 1)
        # 核对 restored、restored.last_probe_status 满足 filter_order_empty_page_and_rollback 的预期契约
        assert restored is not None and restored.last_probe_status == "healthy"
        # 把资源使用限定在 _statements(engine) 内，退出时交还上下文管理器收尾
        with _statements(engine) as statements:
            # 保留 response 的实际执行结果，供 filter_order_empty_page_and_rollback 核对行为
            response = await listing(session, page=3, per_page=1)
        # 核对 len、statements、json.loads、response.body 满足 filter_order_empty_page_and_rollback 的预期契约
        assert json.loads(response.body)["data"]["items"] == [] and len(statements) == 2


async def test_stale_identity_map_keeps_original_sql_membership(listing_db: ListingDB) -> None:
    """按 SQL 返回的供应商归组，不能用 identity map 中可能陈旧的 provider_id。"""
    # 等待 seed 完成 test_stale_identity_map_keeps_original_sql_membership 此阶段的边界操作
    await seed(listing_db, [provider(1), provider(2), account(1, 1)])
    # 把资源使用限定在 listing_db[0]() 内，退出时交还上下文管理器收尾
    async with listing_db[0]() as session:
        # 为 stale_identity_map_keeps_original_sql_membership 准备 retained 场景数据
        retained = await session.get(ProviderAccount, 1)
        # 模拟同事务外部 SQL 改动而未同步已加载实体，原逐家查询仍按数据库归属返回。
        await session.execute(
            update(ProviderAccount)
            .where(ProviderAccount.id == 1)
            .values(provider_id=2)
            .execution_options(synchronize_session=False)
        )
        # 核对 retained、retained.provider_id 满足 stale_identity_map_keeps_original_sql_membership 的预期契约
        assert retained is not None and retained.provider_id == 1
        # 保留 result 的实际执行结果，供 stale_identity_map_keeps_original_sql_membership 核对行为
        result = await listing(session)
        # 为 stale_identity_map_keeps_original_sql_membership 准备 items 场景数据
        items = json.loads(result.body)["data"]["items"]
        # 核对 item、items 满足 stale_identity_map_keeps_original_sql_membership 的预期契约
        assert [(item["id"], item["node_count"]) for item in items] == [(1, 0), (2, 1)]
        # 核对 retained.provider_id 满足 stale_identity_map_keeps_original_sql_membership 的预期契约
        assert retained.provider_id == 1


@pytest.mark.parametrize("table", ["provider_accounts", "provider_models"])
async def test_detail_database_failure_keeps_safe_error(listing_db: ListingDB, table: str) -> None:
    """任一明细查询失败都返回原安全错误，不输出半成品或数据库内部信息。"""
    # 等待 seed 完成 test_detail_database_failure_keeps_safe_error 此阶段的边界操作
    await seed(listing_db, [provider(1)])
    # 为 detail_database_failure_keeps_safe_error 准备 (factory, engine) 场景数据
    factory, engine = listing_db

    def fail(_connection: Any, _cursor: Any, sql: str, _params: Any, _context: Any, _many: Any) -> None:
        """只在当前明细读的驱动边界注入故障。"""
        # 不替换路由错误转换，以验证它实际接住查询错误。
        if f"from {table}" in " ".join(sql.lower().split()):
            # 终止 fail 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("private-database-message")

    # 调用 event.listen 完成 test_detail_database_failure_keeps_safe_error 此阶段的边界操作
    event.listen(engine.sync_engine, "before_cursor_execute", fail)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
        async with factory() as session:
            # 保留 result 的实际执行结果，供 detail_database_failure_keeps_safe_error 核对行为
            result = await listing(session)
        # 核对 result.status_code、result.body 满足 detail_database_failure_keeps_safe_error 的预期契约
        assert result.status_code == 400 and b"LOCAL_OPERATION_FAILED" in result.body
        # 核对 result.body 满足 detail_database_failure_keeps_safe_error 的预期契约
        assert b"private-database-message" not in result.body
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 监听器只属于本项用例，故障不能传递给其它调用。
        event.remove(engine.sync_engine, "before_cursor_execute", fail)


async def test_http_permission_and_page_limits(listing_db: ListingDB) -> None:
    """真实 HTTP 入口保留角色门禁与 200 家每页上限，合法请求走真实数据库。"""
    # 等待 seed 完成 test_http_permission_and_page_limits 此阶段的边界操作
    await seed(listing_db, [provider(1)])
    # 为 http_permission_and_page_limits 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 test_http_permission_and_page_limits 此阶段的边界操作
    app.include_router(api.router)
    # 为 http_permission_and_page_limits 准备 user 场景数据
    user = User(id=9, role="enterprise_owner", enterprise_id=7)
    # 把资源使用限定在 listing_db[0]() 内，退出时交还上下文管理器收尾
    async with listing_db[0]() as session:
        # 替换依赖的来源，保留 FastAPI 参数验证及路由执行本身。
        app.dependency_overrides[api.get_db] = lambda: session
        # 为 test_http_permission_and_page_limits 绑定 app.dependency_overrides[api.get_current_user] 回调，使后续调用复用同一处理规则
        app.dependency_overrides[api.get_current_user] = lambda: user
        # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=app), bas… 内，退出时交还上下文管理器收尾
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 为 http_permission_and_page_limits 准备 url 场景数据
            url = "/api/v1/management/local-inference/providers"
            # 核对 Await.status_code、client.get、url 满足 http_permission_and_page_limits 的预期契约
            assert (await client.get(url)).status_code == 200
            # 把资源使用限定在 _statements(listing_db[1]) 内，退出时交还上下文管理器收尾
            with _statements(listing_db[1]) as statements:
                # 核对 Await.status_code、client.get、url 满足 http_permission_and_page_limits 的预期契约
                assert (await client.get(url, params={"per_page": 201})).status_code == 422
                # 为 http_permission_and_page_limits 准备 user.role 场景数据
                user.role = "viewer"
                # 为 http_permission_and_page_limits 准备 denied 场景数据
                denied = await client.get(url)
            # 核对 denied.status_code、statements 满足 http_permission_and_page_limits 的预期契约
            assert denied.status_code == 403 and statements == []
