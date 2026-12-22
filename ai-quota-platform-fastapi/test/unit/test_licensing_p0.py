"""验证商业分级 P0 的人数边界、只读语义和 HTTP 权限范围。"""

# 隔离数据与接口传输，测试不会启动 Poller 或连接部署数据库。
from collections.abc import AsyncIterator

# 装配 UTC, datetime 依赖，使 test_licensing_p0 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 AsyncMock 依赖，使 test_licensing_p0 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import ValidationError

# 装配 pytest 依赖，使 test_licensing_p0 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Boolean, Column, DateTime, Integer, MetaData, String, Table, insert

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

# 使用生产路由、认证依赖、目录和聚合实现验证可执行行为。
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import licensing

# 复用真实实现 app.domains.platform.licensing_catalog，避免在本模块复制其规则
from app.domains.platform.licensing_catalog import COMPONENT_CATALOG, get_catalog, get_component

# P1 增加持久化状态表；本组仍验证 P0 的人数和只读性质。
from app.domains.platform.models.licensing import LicensingInstallation

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.schemas.licensing，避免在本模块复制其规则
from app.domains.platform.schemas.licensing import LicensingComponentRead

# 复用真实实现 app.domains.platform.services.licensing_service，避免在本模块复制其规则
from app.domains.platform.services.licensing_service import count_enabled_users, get_licensing_status


@pytest.fixture
async def people_db() -> AsyncIterator[AsyncSession]:
    """提供仅含聚合所需真实字段的内存数据库，不模拟人数查询结果。"""
    # SQLite 子集保留 User 主键、角色、企业及启用/删除字段，隔离无关 MySQL 外键。
    metadata = MetaData()
    # 调用 Table 完成 people_db 此阶段的边界操作
    Table(
        "users",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("role", String(32), nullable=False),
        Column("enterprise_id", Integer, nullable=True),
        Column("is_active", Boolean, nullable=False),
        Column("deleted_at", DateTime, nullable=True),
    )
    # 多个 Key 的存在不能把一个 User 放大为多个人。
    Table("access_keys", metadata, Column("id", Integer, primary_key=True), Column("user_id", Integer))
    # 空授权表验证 GET 不会隐式初始化部署，生产查询仍使用真实 ORM。
    LicensingInstallation.__table__.to_metadata(metadata)
    # 为 people_db 准备 engine 场景数据
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 每个用例独立创建并释放数据库，不复用生产元数据或数据库连接。
        async with engine.begin() as connection:
            # 等待 connection.run_sync 完成 people_db 此阶段的边界操作
            await connection.run_sync(metadata.create_all)
        # 将数据库操作限定在 AsyncSession(engine, expire_on_commit=False) 的生命周期内，由上下文完成退出处理
        async with AsyncSession(engine, expire_on_commit=False) as session:
            # 为 people_db 准备 session.info['people_test_metadata'] 场景数据
            session.info["people_test_metadata"] = metadata
            # 向调用方逐项交付 session
            yield session
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 失败用例也必须释放 SQLite 线程，避免后续测试挂起。
        await engine.dispose()


async def seed_people(db: AsyncSession, count: int) -> None:
    """插入指定数量的计费账号及一个管理员，另含停用/删除账号。"""
    # count 表示扣除管理员后的名额数；空库场景仍保持没有启用账号。
    users = [
        {
            "id": index + 1,
            "role": "admin" if index == 0 else "enterprise_owner" if index == 1 else "employee",
            "enterprise_id": None if index == 0 else 10 + index % 2,
            "is_active": True,
            "deleted_at": None,
        }
        for index in range(count + 1 if count else 0)
    ]
    # 两类排除条件分别验证；软删除时间使用项目统一的 naive UTC。
    users.extend(
        (
            {"id": 100, "role": "employee", "enterprise_id": 10, "is_active": False, "deleted_at": None},
            {
                "id": 101,
                "role": "employee",
                "enterprise_id": 11,
                "is_active": True,
                "deleted_at": datetime.now(UTC).replace(tzinfo=None),
            },
        )
    )
    # 通过独立表对象写入测试数据，生产聚合仍引用真实 User ORM 字段。
    metadata = db.info["people_test_metadata"]
    # 等待 db.execute 完成 seed_people 此阶段的边界操作
    await db.execute(insert(metadata.tables["users"]), users)
    # 依据 count 区分处理路径，保证 seed_people 只执行适用分支
    if count:
        # 一个账号对应两个 Key，确认人数由 User 主键决定。
        await db.execute(insert(metadata.tables["access_keys"]), [{"id": 1, "user_id": 1}, {"id": 2, "user_id": 1}])
    # 数据准备提交与被测只读调用分开，避免未提交数据干扰观察语义。
    await db.commit()


def make_api(db: AsyncSession, role: str | None) -> FastAPI:
    """装配生产路由和管理员依赖，只替换会话来源及已验证的登录身份。"""
    # 不启动主应用生命周期或上游网络客户端，HTTP 路由行为仍使用生产代码。
    api = FastAPI()
    # 调用 api.include_router 完成 make_api 此阶段的边界操作
    api.include_router(licensing.router)

    async def database() -> AsyncIterator[AsyncSession]:
        """向一次请求提供隔离数据库会话。"""
        # 全部数据读取均指向本用例内存库。
        yield db

    # 为 make_api 准备 api.dependency_overrides[get_db] 场景数据
    api.dependency_overrides[get_db] = database
    # 依据 role 区分处理路径，保证 make_api 只执行适用分支
    if role is not None:
        # 不覆盖 require_admin，确保跨企业人数的角色检查真实执行。
        def current_user() -> User:
            """返回指定角色的已认证身份供生产管理员检查使用。"""
            # 角色权限与商业人数状态互相独立。
            return User(id=1, role=role, enterprise_id=None if role == "admin" else 10, is_active=True)

        # 为 make_api 准备 api.dependency_overrides[get_current_user] 场景数据
        api.dependency_overrides[get_current_user] = current_user
    # 将 api 交还调用方，作为 make_api 的处理结果
    return api


def test_confirmed_catalog_is_immutable_with_exact_keys() -> None:
    """目录不得把草案变成有效权益，也不支持版名或通配符放行。"""
    # 已有成本闭环与报表自动化是两个可区分的组件，归属均仍为建议。
    catalog = get_catalog()
    # 核对 catalog.catalog_status 满足 confirmed_catalog_is_immutable_with_exact_keys 的预期契约
    assert catalog.catalog_status == "confirmed"
    # 核对 catalog.editions 满足 confirmed_catalog_is_immutable_with_exact_keys 的预期契约
    assert catalog.editions == ("community", "commercial")
    # 核对 all、item.decision_status、catalog.components 满足 confirmed_catalog_is_immutable_with_exact_keys 的预期契约
    assert all(item.decision_status == "confirmed" for item in catalog.components)
    # 为 confirmed_catalog_is_immutable_with_exact_keys 准备 costing 场景数据
    costing = get_component("costing.core")
    # 为 confirmed_catalog_is_immutable_with_exact_keys 准备 reporting 场景数据
    reporting = get_component("reports.delivery_automation")
    # 核对 costing、costing.edition 满足 confirmed_catalog_is_immutable_with_exact_keys 的预期契约
    assert costing is not None and costing.edition == "community"
    # 核对 reporting、reporting.edition 满足 confirmed_catalog_is_immutable_with_exact_keys 的预期契约
    assert reporting is not None and reporting.edition == "commercial"
    # 分发组件不能隐式附送 SLA 内容，组合场景通过独立条件依赖登记。
    assert reporting.conditional_dependencies[0].key == "operations.sla"
    # 核对 reporting.conditional_dependencies[索引].when、reporting.conditiona… 满足 catalog_is_an_immutable_proposal_with_exa…
    assert reporting.conditional_dependencies[0].when == "sla_report"
    # 未登记功能不应得到替代组件或 commercial 的全功能默认值。
    assert get_component("unknown.feature") is None
    # 核对 get_component 满足 confirmed_catalog_is_immutable_with_exact_keys 的预期契约
    assert get_component("commercial") is None
    # 核对 get_component 满足 confirmed_catalog_is_immutable_with_exact_keys 的预期契约
    assert get_component("*") is None
    # 冻结公共对象，防止展示端改写注册表进程状态。
    with pytest.raises(ValidationError):
        # 为 confirmed_catalog_is_immutable_with_exact_keys 准备 catalog.components[0].edition 场景数据
        catalog.components[0].edition = "commercial"


def test_catalog_dependencies_are_explicit_and_acyclic() -> None:
    """现有组件的依赖必须都存在且无循环，商业项要登记安全保留边界。"""
    # 稳定键唯一是以后签发与导入完整权益集合的前提。
    by_key = {component.key: component for component in COMPONENT_CATALOG}
    # 核对 len、by_key、COMPONENT_CATALOG 满足 catalog_dependencies_are_explicit_and_acyclic 的预期契约
    assert len(by_key) == len(COMPONENT_CATALOG)

    def visit(component: LicensingComponentRead, parents: frozenset[str]) -> None:
        """递归核对当前依赖路径，拒绝未知键和自引用。"""
        # 验证图约束而不是重复生产注册表中的具体排列。
        assert component.key not in parents
        # 逐轮处理 component.dependencies，使 visit 按声明的范围推进
        for dependency in component.dependencies:
            # 核对 dependency、by_key 满足 visit 的预期契约
            assert dependency in by_key
            # 调用 visit 完成 visit 此阶段的边界操作
            visit(by_key[dependency], parents | {component.key})

    # 逐轮处理 COMPONENT_CATALOG，使 test_catalog_dependencies_are_explicit_and_acyclic 按声明的范围推进
    for component in COMPONENT_CATALOG:
        # 每个组件可独立作为签发入口，不能只验证第一项依赖。
        visit(component, frozenset())
        # 条件依赖不强迫普通场景购买额外组件，但所指组件也必须已登记。
        for dependency in component.conditional_dependencies:
            # 核对 dependency.key、by_key、component.key 满足 catalog_dependencies_are_explicit_and_acyclic 的预期契约
            assert dependency.key in by_key and dependency.key != component.key
        # 依据 component.edition 区分处理路径，保证 test_catalog_dependencies_are_explicit_and_acyclic 只执行适用分支
        if component.edition == "commercial":
            # 核对 component.protected_operations 满足 catalog_dependencies_are_explicit_and_acyclic 的预期契约
            assert component.protected_operations


@pytest.mark.parametrize(
    "count,required,edition",
    [(0, False, "community"), (1, False, "community"), (5, False, "community"), (6, True, "commercial")],
)
async def test_people_boundary_does_not_grant_a_license(
    people_db: AsyncSession, count: int, required: bool, edition: str
) -> None:
    """真实 SQL 聚合覆盖 5/6 人、所有角色/企业，以及多个 Key 和排除账号。"""
    # 状态必须由已提交的 User 数据计算，不能依赖客户端提供人数。
    await seed_people(people_db, count)
    # 为 people_boundary_does_not_grant_a_license 准备 status 场景数据
    status = await get_licensing_status(people_db)
    # 核对 status.user_count、count 满足 people_boundary_does_not_grant_a_license 的预期契约
    assert status.user_count == count
    # 核对 status.commercial_license_required_by_people、required 满足 people_boundary_does_not_grant_a_license 的预期契约
    assert status.commercial_license_required_by_people is required
    # 核对 status.minimum_edition_by_people、edition 满足 people_boundary_does_not_grant_a_license 的预期契约
    assert status.minimum_edition_by_people == edition
    # 人数门槛和已确认口径不能把待确认功能清单变成授权结果。
    assert status.user_count_policy_status == "confirmed"
    # 核对 status.count_scope 满足 people_boundary_does_not_grant_a_license 的预期契约
    assert status.count_scope == "deployment"
    # 核对 status.community_user_limit 满足 people_boundary_does_not_grant_a_license 的预期契约
    assert status.community_user_limit == 5
    # 核对 status.catalog_status 满足 people_boundary_does_not_grant_a_license 的预期契约
    assert status.catalog_status == "confirmed"
    # 核对 status.effective_edition 满足 people_boundary_does_not_grant_a_license 的预期契约
    assert status.effective_edition == "community"
    # 核对 status.license_verification 满足 people_boundary_does_not_grant_a_license 的预期契约
    assert status.license_verification == "verified"
    # 核对 status.deployment_id、status.installation_version 满足 people_boundary_does_not_grant_a_license 的预期契约
    assert status.deployment_id is None and status.installation_version == 0
    # 核对 status.enforcement_enabled 满足 people_boundary_does_not_grant_a_license 的预期契约
    assert status.enforcement_enabled is True


async def test_people_query_failure_does_not_report_zero() -> None:
    """数据库不可用必须传播失败，不能错误报告为满足社区人数条件。"""
    # 沿用真实 AsyncSession 类型及上下文行为，只让 SQL 执行报错。
    db = AsyncMock(spec=AsyncSession)
    # 为 people_query_failure_does_not_report_zero 准备 db.execute.side_effect 场景数据
    db.execute.side_effect = RuntimeError("database unavailable")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 people_query_failure_does_not_report_zero 通过
    with pytest.raises(RuntimeError, match="database unavailable"):
        # 等待 count_enabled_users 完成 test_people_query_failure_does_not_report_zero 此阶段的边界操作
        await count_enabled_users(db)


@pytest.mark.parametrize("path", ["/components", "/status"])
async def test_licensing_read_endpoints_require_login(people_db: AsyncSession, path: str) -> None:
    """匿名请求不得得到功能目录或部署人数。"""
    # 保留真实 get_current_user，让缺失 Authorization 的 HTTP 请求走原有认证失败路径。
    async with AsyncClient(transport=ASGITransport(app=make_api(people_db, None)), base_url="http://test") as client:
        # 保留 response 的实际执行结果，供 licensing_read_endpoints_require_login 核对行为
        response = await client.get("/api/v1/licensing" + path)
    # 核对 response.status_code 满足 licensing_read_endpoints_require_login 的预期契约
    assert response.status_code == 401


@pytest.mark.parametrize(
    "role", ["enterprise_owner", "department_admin", "finance_admin", "operations_admin", "project_manager", "employee"]
)
async def test_non_admin_cannot_read_deployment_people(people_db: AsyncSession, role: str) -> None:
    """企业主与其他角色不能通过人数接口获得跨企业部署统计。"""
    # 即使 URL 带企业选择参数，生产管理员依赖仍应拒绝聚合访问。
    async with AsyncClient(transport=ASGITransport(app=make_api(people_db, role)), base_url="http://test") as client:
        # 保留 response 的实际执行结果，供 non_admin_cannot_read_deployment_people 核对行为
        response = await client.get("/api/v1/licensing/status", params={"enterprise_id": 10})
    # 核对 response.status_code 满足 non_admin_cannot_read_deployment_people 的预期契约
    assert response.status_code == 403


@pytest.mark.parametrize("count,required", [(5, False), (6, True)])
async def test_admin_http_status_is_read_only_and_deployment_scoped(
    people_db: AsyncSession, count: int, required: bool
) -> None:
    """生产路由经过真实管理员检查后返回部署合计，且不提供写入操作。"""
    # 多企业数据仍以同一部署计数，enterprise_id 不能把 6 人缩减为一个企业的人数。
    await seed_people(people_db, count)
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=make_api(… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=make_api(people_db, "admin")), base_url="http://test") as client:
        # 保留 response 的实际执行结果，供 admin_http_status_is_read_only_and_deployment_scoped 核对行为
        response = await client.get("/api/v1/licensing/status", params={"enterprise_id": 10})
        # 核对 response.status_code 满足 admin_http_status_is_read_only_and_deployment_scoped 的预期契约
        assert response.status_code == 200
        # 为 admin_http_status_is_read_only_and_deployment_scoped 准备 status 场景数据
        status = response.json()["data"]
        # 核对 count、status 满足 admin_http_status_is_read_only_and_deployment_scoped 的预期契约
        assert status["user_count"] == count
        # 核对 required、status 满足 admin_http_status_is_read_only_and_deployment_scoped 的预期契约
        assert status["commercial_license_required_by_people"] is required
        # 核对 status 满足 admin_http_status_is_read_only_and_deployment_scoped 的预期契约
        assert status["effective_edition"] == "community"
        # 核对 status 满足 admin_http_status_is_read_only_and_deployment_scoped 的预期契约
        assert status["enforcement_enabled"] is True
        # P0 没有授权导入或激活行为，写入请求由 HTTP 路由层拒绝。
        assert (await client.post("/api/v1/licensing/status", json={"edition": "commercial"})).status_code == 405
    # 核对 count、count_enabled_users、people_db 满足 admin_http_status_is_read_only_and_deployment_scoped 的预期契约
    assert await count_enabled_users(people_db) == count


async def test_logged_in_catalog_is_typed_without_entitlements(people_db: AsyncSession) -> None:
    """普通登录用户可读公共草案；人数及授权状态不会混入目录响应。"""
    # 公共目录沿用既有成功响应，不开放部署人数或有效权益状态。
    async with AsyncClient(
        transport=ASGITransport(app=make_api(people_db, "employee")), base_url="http://test"
    ) as client:
        # 保留 response 的实际执行结果，供 logged_in_catalog_is_typed_without_entitlements 核对行为
        response = await client.get("/api/v1/licensing/components")
    # 核对 response.status_code 满足 logged_in_catalog_is_typed_without_entitlements 的预期契约
    assert response.status_code == 200
    # 为 logged_in_catalog_is_typed_without_entitlements 准备 payload 场景数据
    payload = response.json()
    # 核对 payload 满足 logged_in_catalog_is_typed_without_entitlements 的预期契约
    assert payload["data"]["catalog_status"] == "confirmed"
    # 核对 payload 满足 logged_in_catalog_is_typed_without_entitlements 的预期契约
    assert "user_count" not in payload["data"]
    # 核对 payload 满足 logged_in_catalog_is_typed_without_entitlements 的预期契约
    assert "effective_edition" not in payload["data"]
    # 核对 all、item、payload 满足 logged_in_catalog_is_typed_without_entitlements 的预期契约
    assert all(item["decision_status"] == "confirmed" for item in payload["data"]["components"])
    # OpenAPI 与实际 HTTP 同时具备明确响应模型，供下一步管理界面消费。
    schema = make_api(people_db, "employee").openapi()
    # 核对 schema 满足 logged_in_catalog_is_typed_without_entitlements 的预期契约
    assert "application/json" in schema["paths"]["/api/v1/licensing/components"]["get"]["responses"]["200"]["content"]
