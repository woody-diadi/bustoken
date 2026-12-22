"""Black-box policy routes with real scoped SQL reads and the production role guard.

SQLite is only a disposable relational fixture; MySQL row-lock races are tested separately.
"""

# 装配 UTC, datetime 依赖，使 test_service_tier_policy_asgi 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 test_service_tier_policy_asgi 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_service_tier_policy_asgi 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_service_tier_policy_asgi 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_service_tier_policy_asgi 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Boolean, DateTime, Integer, Numeric, event, insert

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import ModelCollection, ModelCollectionSource

# 复用真实实现 app.domains.accounting.service_tier_policy_api，避免在本模块复制其规则
from app.domains.accounting.service_tier_policy_api import router

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider, ProviderAccount

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel


# 定义函数 seed_values，接收 model
def seed_values(model, **overrides):
    # 为 seed_values 准备 values 场景数据
    values = {}
    # 逐轮处理 model.__table__.columns，使 seed_values 按声明的范围推进
    for column in model.__table__.columns:
        # 依据 column.nullable、column.default、column.server_default、column.key、… 区分处理路径，保证 seed_values 只执行适用分支
        if (
            column.nullable
            or column.default is not None
            or column.server_default is not None
            or column.key in overrides
        ):
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 为 seed_values 准备 kind 场景数据
        kind = column.type
        # 为 seed_values 准备 values[column.key] 场景数据
        values[column.key] = (
            False
            if isinstance(kind, Boolean)
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else 1
            if isinstance(kind, Integer)
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else Decimal("1")
            if isinstance(kind, Numeric)
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else datetime.now(UTC).replace(tzinfo=None)
            if isinstance(kind, DateTime)
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else "fixture"
        )
    # 将 values、overrides 交还调用方，作为 seed_values 的处理结果
    return {**values, **overrides}


# 定义异步函数 policy_http，接收 monkeypatch
@pytest.fixture
async def policy_http(monkeypatch):
    # 为 policy_http 准备 engine 场景数据
    engine = create_async_engine("sqlite+aiosqlite://")

    # 定义函数 functions，接收 connection, _
    @event.listens_for(engine.sync_engine, "connect")
    def functions(connection, _):
        # 调用 connection.create_function 完成 functions 此阶段的边界操作
        connection.create_function("CHAR_LENGTH", 1, lambda value: len(value))
        # 调用 connection.create_function 完成 functions 此阶段的边界操作
        connection.create_function("CONCAT", -1, lambda *values: "".join(str(value) for value in values))
        # 调用 connection.execute 完成 functions 此阶段的边界操作
        connection.execute("PRAGMA ignore_check_constraints=ON")

    # 为 policy_http 准备 models 场景数据
    models = [Enterprise, User, Provider, ProviderAccount, ModelCollection, ProviderModel, ProviderAccountModel, ModelCollectionSource]
    # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
    async with engine.begin() as db:
        # 逐轮处理 models，使 policy_http 按声明的范围推进
        for model in models:
            # 等待 db.run_sync 完成 policy_http 此阶段的边界操作
            await db.run_sync(model.__table__.create)
        # 逐轮处理 此处限定的输入，使 policy_http 按声明的范围推进
        for owner in [7, 8]:
            # 等待 db.execute 完成 policy_http 此阶段的边界操作
            await db.execute(
                insert(Enterprise).values(
                    **seed_values(Enterprise, id=owner, name=f"Tenant {owner}", code=f"t{owner}", config={})
                )
            )
            # 等待 db.execute 完成 policy_http 此阶段的边界操作
            await db.execute(
                insert(User).values(
                    **seed_values(
                        User, id=owner, enterprise_id=owner, username=f"u{owner}", email=f"u{owner}@test.invalid"
                    )
                )
            )
        # 等待 db.execute 完成 policy_http 此阶段的边界操作
        await db.execute(
            insert(Provider).values(
                **seed_values(
                    Provider,
                    id=22,
                    enterprise_id=7,
                    scope="enterprise",
                    scope_key="enterprise:7",
                    provider_type="openai_api",
                    code="p",
                    status="active",
                    api_base_url="https://api.openai.com/v1",
                )
            )
        )
        # 等待 db.execute 完成 policy_http 此阶段的边界操作
        await db.execute(
            insert(ProviderAccount).values(
                **seed_values(
                    ProviderAccount,
                    id=99,
                    enterprise_id=7,
                    provider_id=22,
                    scope="enterprise",
                    scope_key="enterprise:7",
                    provider_scope_key="enterprise:7",
                    auth_scheme="api_key",
                    manual_status="enabled",
                    governance_mode="payg",
                )
            )
        )
        # 等待 db.execute 完成 policy_http 此阶段的边界操作
        await db.execute(
            insert(ModelCollection).values(**seed_values(ModelCollection, id=101, enterprise_id=7, code="canonical", status="active",price_catalog_id=None))
        )
        # 等待 db.execute 完成 policy_http 此阶段的边界操作
        await db.execute(
            insert(ProviderModel).values(
                **seed_values(
                    ProviderModel,
                    id=102,
                    provider_id=22,
                    model_name="canonical",
                    is_active=True,
                    availability_status="available",
                )
            )
        )
        # 等待 db.execute 完成 policy_http 此阶段的边界操作
        await db.execute(
            insert(ProviderAccountModel).values(
                **seed_values(
                    ProviderAccountModel,
                    id=103,
                    enterprise_id=7,
                    endpoint_identity="test-identity",
                    provider_account_id=99,
                    provider_model_id=102,
                    remote_model_id="remote/pro",
                    is_active=True,
                    is_manually_disabled=False,
                    discovery_status="available",
                )
            )
        )
        # 等待 db.execute 完成 policy_http 此阶段的边界操作
        await db.execute(insert(ModelCollectionSource).values(**seed_values(ModelCollectionSource,id=104,enterprise_id=7,
            collection_id=101,account_model_binding_id=103,endpoint_identity="test-identity",status="active")))
    # 为 policy_http 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 policy_http 准备 actor 场景数据
    actor = {"role": "enterprise_owner", "enterprise_id": 7}
    # 为 policy_http 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 policy_http 此阶段的边界操作
    app.include_router(router, prefix="/api/v1/management")

    # 定义异步函数 current，封装此处处理步骤
    async def current():
        # 依据 actor 区分处理路径，保证 current 只执行适用分支
        if actor["role"] == "unauthenticated":

            # 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
            from fastapi import HTTPException

            # 终止 current 此条失败路径，将异常交给调用方决定后续处理
            raise HTTPException(401, "unauthenticated")
        # 将 SimpleNamespace、actor 交还调用方，作为 current 的处理结果
        return SimpleNamespace(
            id=7,
            enterprise_id=actor["enterprise_id"],
            is_admin=lambda: actor["role"] == "admin",
            is_enterprise_owner=lambda: actor["role"] == "enterprise_owner",
        )

    # 定义异步函数 database，封装此处处理步骤
    async def database():
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 向调用方逐项交付 db
            yield db

    # 为 policy_http 准备 app.dependency_overrides[get_current_user] 场景数据
    app.dependency_overrides[get_current_user] = current
    # 为 policy_http 准备 app.dependency_overrides[get_db] 场景数据
    app.dependency_overrides[get_db] = database
    # 为 policy_http 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr("app.domains.accounting.service_tier_policy_api.AuditService.log", AsyncMock())
    # 为 policy_http 准备 pricing 场景数据
    pricing = AsyncMock(return_value={"status": "resolved", "source": "base", "rates": []})
    # 为 policy_http 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr("app.domains.accounting.service_tier_policy_api._pricing_preview", pricing)
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 向调用方逐项交付 (client, actor, sessions, pricing)
        yield client, actor, sessions, pricing
    # 完成 engine.dispose 的资源收尾，避免 policy_http 结束后继续占用该资源
    await engine.dispose()


# 为 service_tier_policy_asgi 准备 BASE 场景数据
BASE = "/api/v1/management/service-tier-policy"
# 为 service_tier_policy_asgi 准备 RULE 场景数据
RULE = {"id": "r", "tier": "priority", "action": "filter"}
# 为 service_tier_policy_asgi 准备 TRIAL 场景数据
TRIAL = {"user_id": 7, "account_id": 99, "model": "canonical", "service_tier_present": True, "service_tier": "fast"}


# 验证 asgi_read_role_and_tenant_matrix 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "role,owner,query,expected",
    [
        ("unauthenticated", 7, "", 401),
        ("employee", 7, "", 403),
        ("finance_admin", 7, "", 403),
        ("operations_admin", 7, "", 403),
        ("enterprise_owner", 7, "", 200),
        ("enterprise_owner", 7, "?enterprise_id=8", 403),
        ("admin", None, "", 400),
        ("admin", None, "?enterprise_id=8", 200),
        ("admin", None, "?enterprise_id=999", 404),
    ],
)
async def test_asgi_read_role_and_tenant_matrix(policy_http, role, owner, query, expected):
    # 为 asgi_read_role_and_tenant_matrix 准备 (client, actor, _, _) 场景数据
    client, actor, _, _ = policy_http
    # 通过 actor.update 维护 test_asgi_read_role_and_tenant_matrix 的阶段集合，使后续成员处理基于最新状态
    actor.update(role=role, enterprise_id=owner)
    # 核对 Await.status_code、expected、client.get、BASE、query 满足 asgi_read_role_and_tenant_matrix 的预期契约
    assert (await client.get(BASE + query)).status_code == expected


# 验证 asgi_write_schema_boundaries 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "change",
    [
        {"expected_version": True},
        {"expected_version": -1},
        {"rules": [RULE, RULE]},
        {"rules": [{**RULE, "user_ids": [True]}]},
        {"rules": [{**RULE, "user_ids": [7, 7]}]},
        {"rules": [{**RULE, "model_patterns": ["gpt-*-pro"]}]},
        {"rules": [{**RULE, "model_patterns": ["x"] * 101}]},
        {"rules": [{**RULE, "id": str(i)} for i in range(201)]},
        {"response_contracts": {"01": "openai"}},
        {"unexpected": "injected"},
    ],
)
async def test_asgi_write_schema_boundaries(policy_http, change):
    # 为 asgi_write_schema_boundaries 准备 (client, _, _, _) 场景数据
    client, _, _, _ = policy_http
    # 保留 response 的实际执行结果，供 asgi_write_schema_boundaries 核对行为
    response = await client.put(BASE, json={"expected_version": 0, "rules": [], **change})
    # 核对 response.status_code 满足 asgi_write_schema_boundaries 的预期契约
    assert response.status_code == 422
    # 核对 Await.json、client.get、BASE 满足 asgi_write_schema_boundaries 的预期契约
    assert (await client.get(BASE)).json()["data"]["version"] == 0


# 验证 asgi_cross_tenant_users_and_account_contracts 场景，使用独立测试输入和断言
async def test_asgi_cross_tenant_users_and_account_contracts(policy_http):
    # 为 asgi_cross_tenant_users_and_account_contracts 准备 (client, _, _, _) 场景数据
    client, _, _, _ = policy_http
    # 保留 response 的实际执行结果，供 asgi_cross_tenant_users_and_account_contracts 核对行为
    response = await client.put(BASE, json={"expected_version": 0, "rules": [{**RULE, "user_ids": [8]}]})
    # 核对 response.status_code 满足 asgi_cross_tenant_users_and_account_contracts 的预期契约
    assert response.status_code == 400
    # 保留 response 的实际执行结果，供 asgi_cross_tenant_users_and_account_contracts 核对行为
    response = await client.put(BASE + "?enterprise_id=8", json={"expected_version": 0, "rules": []})
    # 核对 response.status_code 满足 asgi_cross_tenant_users_and_account_contracts 的预期契约
    assert response.status_code == 403
    # 保留 response 的实际执行结果，供 asgi_cross_tenant_users_and_account_contracts 核对行为
    response = await client.put(
        BASE, json={"expected_version": 0, "rules": [], "response_contracts": {"999": "openai"}}
    )
    # 核对 response.status_code 满足 asgi_cross_tenant_users_and_account_contracts 的预期契约
    assert response.status_code == 400


# 验证 asgi_save_version_conflict_and_remote_dryrun 场景，使用独立测试输入和断言
async def test_asgi_save_version_conflict_and_remote_dryrun(policy_http):
    # 为 asgi_save_version_conflict_and_remote_dryrun 准备 (client, _, _, pricing) 场景数据
    client, _, _, pricing = policy_http
    # 保留 response 的实际执行结果，供 asgi_save_version_conflict_and_remote_dryrun 核对行为
    response = await client.put(BASE, json={"expected_version": 0, "rules": [RULE]})
    # 核对 response.status_code 满足 asgi_save_version_conflict_and_remote_dryrun 的预期契约
    assert response.status_code == 200
    # 核对 response.json 满足 asgi_save_version_conflict_and_remote_dryrun 的预期契约
    assert response.json()["data"]["version"] == 1
    # 核对 Await.status_code、client.put、BASE 满足 asgi_save_version_conflict_and_remote_dryrun 的预期契约
    assert (await client.put(BASE, json={"expected_version": 0, "rules": []})).status_code == 409
    # 为 asgi_save_version_conflict_and_remote_dryrun 准备 trial 场景数据
    trial = await client.post(BASE + "/dry-run", json=TRIAL)
    # 核对 trial.status_code 满足 asgi_save_version_conflict_and_remote_dryrun 的预期契约
    assert trial.status_code == 200
    # 核对 trial.json 满足 asgi_save_version_conflict_and_remote_dryrun 的预期契约
    assert trial.json()["data"]["outbound_model"] == "remote/pro"
    # 核对 trial.json 满足 asgi_save_version_conflict_and_remote_dryrun 的预期契约
    assert trial.json()["data"]["action"] == "filter"
    # 核对 pricing.await_args.kwargs 满足 asgi_save_version_conflict_and_remote_dryrun 的预期契约
    assert pricing.await_args.kwargs["tier"] == "default"
    # 核对 Await.json、client.get、BASE 满足 asgi_save_version_conflict_and_remote_dryrun 的预期契约
    assert (await client.get(BASE)).json()["data"]["version"] == 1


# 验证 asgi_dryrun_rejects_non_openai_contract 场景，使用独立测试输入和断言
async def test_asgi_dryrun_rejects_non_openai_contract(policy_http):

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import update

    # 为 asgi_dryrun_rejects_non_openai_contract 准备 (client, _, sessions, _) 场景数据
    client, _, sessions, _ = policy_http
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as db:
        # 等待 db.execute 完成 test_asgi_dryrun_rejects_non_openai_contract 此阶段的边界操作
        await db.execute(
            update(Provider)
            .where(Provider.id == 22)
            .values(
                provider_type="opencode_go",
                adapter_config={"supported_protocols": ["anthropic_messages", "openai_chat"]},
            )
        )
    # 保留 response 的实际执行结果，供 asgi_dryrun_rejects_non_openai_contract 核对行为
    response = await client.post(BASE + "/dry-run", json={**TRIAL, "protocol": "anthropic_messages"})
    # 核对 response.status_code 满足 asgi_dryrun_rejects_non_openai_contract 的预期契约
    assert response.status_code == 422


# 验证 asgi_dryrun_excludes_disabled_binding 场景，使用独立测试输入和断言
async def test_asgi_dryrun_excludes_disabled_binding(policy_http):

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import update

    # 为 asgi_dryrun_excludes_disabled_binding 准备 (client, _, sessions, pricing) 场景数据
    client, _, sessions, pricing = policy_http
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as db:
        # 等待 db.execute 完成 test_asgi_dryrun_excludes_disabled_binding 此阶段的边界操作
        await db.execute(
            update(ProviderAccountModel).where(ProviderAccountModel.id == 103).values(is_manually_disabled=True)
        )
    # 保留 response 的实际执行结果，供 asgi_dryrun_excludes_disabled_binding 核对行为
    response = await client.post(BASE + "/dry-run", json=TRIAL)
    # 核对 response.status_code 满足 asgi_dryrun_excludes_disabled_binding 的预期契约
    assert response.status_code == 400
    # 核对 asgi_dryrun_excludes_disabled_binding 的调用或失败契约，防止仅返回成功而漏验副作用
    pricing.assert_not_called()


# 验证 asgi_corrupt_rules_preserve_version_during_repair 场景，使用独立测试输入和断言
async def test_asgi_corrupt_rules_preserve_version_during_repair(policy_http):

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import update

    # 为 asgi_corrupt_rules_preserve_version_during_repair 准备 (client, _, sessions, _) 场景数据
    client, _, sessions, _ = policy_http
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as db:
        # 等待 db.execute 完成 test_asgi_corrupt_rules_preserve_version_during_repair 此阶段的边界操作
        await db.execute(
            update(Enterprise)
            .where(Enterprise.id == 7)
            .values(config={"service_tier_policy": {"version": 9, "rules": [{"bad": True}]}, "unrelated": "keep"})
        )
    # 为 asgi_corrupt_rules_preserve_version_during_repair 准备 current 场景数据
    current = (await client.get(BASE)).json()["data"]
    # 核对 current 满足 asgi_corrupt_rules_preserve_version_during_repair 的预期契约
    assert current["read_error"] is True
    # 核对 current 满足 asgi_corrupt_rules_preserve_version_during_repair 的预期契约
    assert current["version"] == 9
    # 保留 response 的实际执行结果，供 asgi_corrupt_rules_preserve_version_during_repair 核对行为
    response = await client.put(BASE, json={"expected_version": 9, "rules": [RULE]})
    # 核对 response.status_code 满足 asgi_corrupt_rules_preserve_version_during_repair 的预期契约
    assert response.status_code == 200
    # 核对 response.json 满足 asgi_corrupt_rules_preserve_version_during_repair 的预期契约
    assert response.json()["data"]["version"] == 10
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as db:
        # 为 asgi_corrupt_rules_preserve_version_during_repair 准备 company 场景数据
        company = await db.get(Enterprise, 7)
        # 核对 company.config 满足 asgi_corrupt_rules_preserve_version_during_repair 的预期契约
        assert company.config["unrelated"] == "keep"


# 验证 asgi_user_moved_out_of_tenant_cannot_dryrun_or_save 场景，使用独立测试输入和断言
async def test_asgi_user_moved_out_of_tenant_cannot_dryrun_or_save(policy_http):

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import update

    # 为 asgi_user_moved_out_of_tenant_cannot_dryrun_or_save 准备 (client, _, sessions, _) 场景数据
    client, _, sessions, _ = policy_http
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as db:
        # 等待 db.execute 完成 test_asgi_user_moved_out_of_tenant_cannot_dryrun_or_save 此阶段的边界操作
        await db.execute(update(User).where(User.id == 7).values(enterprise_id=8))
    # 核对 Await.status_code、client.post、BASE、TRIAL 满足 asgi_user_moved_out_of_tenant_cannot_dryrun_or_save 的预期契约
    assert (await client.post(BASE + "/dry-run", json=TRIAL)).status_code == 400
    # 核对 Await.status_code、client.put、BASE、RULE 满足 asgi_user_moved_out_of_tenant_cannot_dryrun_or_save 的预期契约
    assert (
        await client.put(BASE, json={"expected_version": 0, "rules": [{**RULE, "user_ids": [7]}]})
    ).status_code == 400


# 验证 asgi_mutation_and_dryrun_roles 场景，使用独立测试输入和断言
@pytest.mark.parametrize("role", ["unauthenticated", "employee", "finance_admin", "operations_admin"])
@pytest.mark.parametrize("method", ["put", "post"])
async def test_asgi_mutation_and_dryrun_roles(policy_http, role, method):
    # 为 asgi_mutation_and_dryrun_roles 准备 (client, actor, _, pricing) 场景数据
    client, actor, _, pricing = policy_http
    # 为 asgi_mutation_and_dryrun_roles 准备 actor['role'] 场景数据
    actor["role"] = role
    # 为 asgi_mutation_and_dryrun_roles 准备 path 场景数据
    path = BASE if method == "put" else BASE + "/dry-run"
    # 为 asgi_mutation_and_dryrun_roles 准备 body 场景数据
    body = {"expected_version": 0, "rules": []} if method == "put" else TRIAL
    # 保留 response 的实际执行结果，供 asgi_mutation_and_dryrun_roles 核对行为
    response = await client.request(method, path, json=body)
    # 核对 response.status_code、role 满足 asgi_mutation_and_dryrun_roles 的预期契约
    assert response.status_code == (401 if role == "unauthenticated" else 403)
    # 核对 asgi_mutation_and_dryrun_roles 的调用或失败契约，防止仅返回成功而漏验副作用
    pricing.assert_not_called()


# 验证 asgi_dryrun_invalid_client_tiers 场景，使用独立测试输入和断言
@pytest.mark.parametrize("tier", ["", " ", "unknown", "batch", True, 1, [], {}])
async def test_asgi_dryrun_invalid_client_tiers(policy_http, tier):
    # 为 asgi_dryrun_invalid_client_tiers 准备 (client, _, _, pricing) 场景数据
    client, _, _, pricing = policy_http
    # 保留 response 的实际执行结果，供 asgi_dryrun_invalid_client_tiers 核对行为
    response = await client.post(BASE + "/dry-run", json={**TRIAL, "service_tier": tier})
    # 核对 response.status_code 满足 asgi_dryrun_invalid_client_tiers 的预期契约
    assert response.status_code == 400
    # 核对 asgi_dryrun_invalid_client_tiers 的调用或失败契约，防止仅返回成功而漏验副作用
    pricing.assert_not_called()


# 验证 asgi_corrupt_revision_cannot_reset_to_zero 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "config",
    [
        [],
        {"service_tier_policy": []},
        {"service_tier_policy": {"version": True}},
        {"service_tier_policy": {"version": -1}},
        {"service_tier_policy": {"version": "9"}},
    ],
)
async def test_asgi_corrupt_revision_cannot_reset_to_zero(policy_http, config):

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import update

    # 为 asgi_corrupt_revision_cannot_reset_to_zero 准备 (client, _, sessions, _) 场景数据
    client, _, sessions, _ = policy_http
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as db:
        # 等待 db.execute 完成 test_asgi_corrupt_revision_cannot_reset_to_zero 此阶段的边界操作
        await db.execute(update(Enterprise).where(Enterprise.id == 7).values(config=config))
    # 保留 response 的实际执行结果，供 asgi_corrupt_revision_cannot_reset_to_zero 核对行为
    response = await client.put(BASE, json={"expected_version": 0, "rules": []})
    # 核对 response.status_code 满足 asgi_corrupt_revision_cannot_reset_to_zero 的预期契约
    assert response.status_code == 409
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as db:
        # 为 asgi_corrupt_revision_cannot_reset_to_zero 准备 company 场景数据
        company = await db.get(Enterprise, 7)
        # 核对 company.config、config 满足 asgi_corrupt_revision_cannot_reset_to_zero 的预期契约
        assert company.config == config


# 验证 asgi_dryrun_matches_candidate_availability 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "table,changes",
    [
        (Provider, {"status": "disabled"}),
        (ProviderAccount, {"manual_status": "disabled"}),
        (ProviderModel, {"is_active": False}),
        (ProviderModel, {"availability_status": "unavailable"}),
        (ProviderAccountModel, {"is_active": False}),
        (ProviderAccountModel, {"discovery_status": "pending_review"}),
        (ProviderAccountModel, {"remote_model_id": "  "}),
    ],
)
async def test_asgi_dryrun_matches_candidate_availability(policy_http, table, changes):

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import update

    # 为 asgi_dryrun_matches_candidate_availability 准备 (client, _, sessions, pricing) 场景数据
    client, _, sessions, pricing = policy_http
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as db:
        # 等待 db.execute 完成 test_asgi_dryrun_matches_candidate_availability 此阶段的边界操作
        await db.execute(update(table).values(**changes))
    # 保留 response 的实际执行结果，供 asgi_dryrun_matches_candidate_availability 核对行为
    response = await client.post(BASE + "/dry-run", json=TRIAL)
    # 核对 response.status_code 满足 asgi_dryrun_matches_candidate_availability 的预期契约
    assert response.status_code == 400
    # 核对 asgi_dryrun_matches_candidate_availability 的调用或失败契约，防止仅返回成功而漏验副作用
    pricing.assert_not_called()
