"""PR 27 regressions through HTTP boundaries and the real MySQL routing resolver."""

# 装配 UTC, datetime 依赖，使 test_pr27_collection_regressions_mysql 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 test_pr27_collection_regressions_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_pr27_collection_regressions_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_pr27_collection_regressions_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import GatewayError

# 复用真实实现 app.domains.accounting.gateway_admission，避免在本模块复制其规则
from app.domains.accounting.gateway_admission import SqlAlchemyRoutingResolver

# 复用真实实现 app.domains.accounting.model_prices，避免在本模块复制其规则
from app.domains.accounting.model_prices import ModelPriceService

# 复用真实实现 app.domains.accounting.rate_api，避免在本模块复制其规则
from app.domains.accounting.rate_api import router as collection_router

# 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import QuotaEqRateCatalog

# 复用真实实现 app.domains.platform.api.auth，避免在本模块复制其规则
from app.domains.platform.api.auth import router as auth_router

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.supply.model_center_api，避免在本模块复制其规则
from app.domains.supply.model_center_api import router as binding_router

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import RoutingPolicy

# 复用真实实现 app.domains.supply.routing_api，避免在本模块复制其规则
from app.domains.supply.routing_api import router as routing_router

# 复用真实实现 app.domains.supply.routing_service，避免在本模块复制其规则
from app.domains.supply.routing_service import evaluate_policies

# 复用真实实现 test.support.collection_mysql，避免在本模块复制其规则
from test.support.collection_mysql import async_database, collection_database, collection_fixture


# 定义异步函数 environment，封装此处处理步骤
@pytest.fixture
async def environment():
    # 把资源使用限定在 collection_database() 内，退出时交还上下文管理器收尾
    with collection_database() as database:
        # 为 environment 准备 fixture 场景数据
        fixture = collection_fixture(database)
        # 为 environment 准备 (engine, sessions) 场景数据
        engine, sessions = async_database(database)
        # 为 environment 准备 principal 场景数据
        principal = SimpleNamespace(
            id=7101, enterprise_id=7101, role="enterprise_owner", custom_role_id=None, custom_permissions=None
        )
        # 为 environment 绑定 principal.is_admin 回调，使后续调用复用同一处理规则
        principal.is_admin = lambda: principal.role == "admin"
        # 为 environment 准备 app 场景数据
        app = FastAPI()
        # 逐轮处理 collection_router、binding_router、routing_router，使 environment 按声明的范围推进
        for router in (collection_router, binding_router, routing_router):
            # 调用 app.include_router 完成 environment 此阶段的边界操作
            app.include_router(router)
        # 调用 app.include_router 完成 environment 此阶段的边界操作
        app.include_router(auth_router, prefix="/api/v1")

        # 定义异步函数 database_dependency，封装此处处理步骤
        async def database_dependency():
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 向调用方逐项交付 db
                yield db

        # 为 environment 准备 app.dependency_overrides[get_db] 场景数据
        app.dependency_overrides[get_db] = database_dependency
        # 为 environment 绑定 app.dependency_overrides[get_current_user] 回调，使后续调用复用同一处理规则
        app.dependency_overrides[get_current_user] = lambda: principal
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://isolated") as client:
                # 向调用方逐项交付 SimpleNamespace(client=client, sessions=sessions, fixture=fixture, principal=prin…
                yield SimpleNamespace(client=client, sessions=sessions, fixture=fixture, principal=principal, app=app)
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 environment 结束后继续占用该资源
            await engine.dispose()


# 定义函数 collection_payload，接收 env, name, enable, prices
def collection_payload(env, name, *, enable=True, prices=None):
    # 将 name、enable、env.fixture.bindings[索引].id、prices、env.fi… 交还调用方，作为 collection_payload 的处理结果
    return {
        "display_name": name,
        "aliases": [name],
        "source_binding_ids": [env.fixture.bindings[0].id],
        "prices": prices or {},
        "currency": "CNY",
        "enable": enable,
        "route_targets": [{"provider_id": env.fixture.provider.id, "pool_id": env.fixture.pools[0].id}],
    }


# 定义异步函数 create_collection，接收 env, name
async def create_collection(env, name, **kwargs):
    # 保留 response 的实际执行结果，供 create_collection 核对行为
    response = await env.client.post("/api/v1/model-collections", json=collection_payload(env, name, **kwargs))
    # 核对 response.status_code 满足 create_collection 的预期契约
    assert response.status_code == 200, response.text
    # 将 response.json 交还调用方，作为 create_collection 的处理结果
    return response.json()["data"]


# 验证 collection_edits_preserve_advanced_route_settings 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize("condition,enabled", [("access_key", True), ("model", True), ("model", False)])
async def test_collection_edits_preserve_advanced_route_settings(environment, condition, enabled):
    # 为 collection_edits_preserve_advanced_route_settings 准备 env 场景数据
    env = environment
    # 为 collection_edits_preserve_advanced_route_settings 准备 collection 场景数据
    collection = await create_collection(env, "restricted-model")
    # 将数据库操作限定在 env.sessions() 的生命周期内，由上下文完成退出处理
    async with env.sessions() as db:
        # 为 collection_edits_preserve_advanced_route_settings 准备 route 场景数据
        route = await db.scalar(select(RoutingPolicy).where(RoutingPolicy.collection_id == collection["id"]))
        # 为 collection_edits_preserve_advanced_route_settings 准备 route.name 场景数据
        route.name = "Restricted supply"
        # 为 collection_edits_preserve_advanced_route_settings 准备 route.priority 场景数据
        route.priority = 237
        # 为 collection_edits_preserve_advanced_route_settings 准备 route.enabled 场景数据
        route.enabled = enabled
        # 为 collection_edits_preserve_advanced_route_settings 准备 route.condition_type 场景数据
        route.condition_type = condition
        # 为 collection_edits_preserve_advanced_route_settings 准备 route.condition_config 场景数据
        route.condition_config = (
            {"access_key_ids": [42]} if condition == "access_key" else {"models": ["restricted-model"]}
        )
        # 为 collection_edits_preserve_advanced_route_settings 准备 route.traffic_percent 场景数据
        route.traffic_percent = 37
        # 提交事务，使本次数据库变更生效
        await db.commit()
        # 为 collection_edits_preserve_advanced_route_settings 准备 original_id 场景数据
        original_id = route.id
        # 按此处筛选与映射规则准备 expected，限定后续处理的数据范围
        expected = {
            field: getattr(route, field)
            for field in ("name", "priority", "enabled", "condition_type", "condition_config", "traffic_percent")
        }

    # The UI resends targets on ordinary name/price edits; changing a target must also retain restrictions.
    target_sets = [
        collection["route_targets"],
        [{"provider_id": env.fixture.provider.id, "pool_id": env.fixture.pools[1].id, "weight": 3, "priority": 80}],
    ]
    # 逐轮处理 target_sets，使 test_collection_edits_preserve_advanced_route_settings 按声明的范围推进
    for targets in target_sets:
        # 为 collection_edits_preserve_advanced_route_settings 准备 edited 场景数据
        edited = await env.client.put(
            f"/api/v1/model-collections/{collection['id']}",
            json={
                "expected_version": collection["version"],
                "display_name": "Renamed collection",
                "prices": {"input_tokens": {"price": "7", "unit_size": "1000000"}},
                "route_targets": targets,
            },
        )
        # 核对 edited.status_code 满足 collection_edits_preserve_advanced_route_settings 的预期契约
        assert edited.status_code == 200, edited.text
        # 为 collection_edits_preserve_advanced_route_settings 准备 collection 场景数据
        collection = edited.json()["data"]
        # 将数据库操作限定在 env.sessions() 的生命周期内，由上下文完成退出处理
        async with env.sessions() as db:
            # 为 collection_edits_preserve_advanced_route_settings 准备 active 场景数据
            active = list(
                (
                    await db.scalars(
                        select(RoutingPolicy).where(
                            RoutingPolicy.collection_id == collection["id"], RoutingPolicy.status == "active"
                        )
                    )
                ).all()
            )
            # 核对 len、active 满足 collection_edits_preserve_advanced_route_settings 的预期契约
            assert len(active) == 1
            # 为 collection_edits_preserve_advanced_route_settings 准备 current 场景数据
            current = active[0]
            # 核对 expected、field、getattr、current 满足 collection_edits_preserve_advanced_route_settings 的预期契约
            assert {field: getattr(current, field) for field in expected} == expected
            # 核对 current.targets、dict、targets 满足 collection_edits_preserve_advanced_route_settings 的预期契约
            assert current.targets == [dict(targets[0], id=1)]
            # 核对 Await.status、db.get、RoutingPolicy、original_id 满足 collection_edits_preserve_advanced_route_settings 的预期…
            assert (await db.get(RoutingPolicy, original_id)).status == "retired"
            # 为 collection_edits_preserve_advanced_route_settings 准备 blocked 场景数据
            blocked = evaluate_policies(active, model="not-allowed", access_key_id=999, entropy_key="blocked")
            # 核对 blocked.matched 满足 collection_edits_preserve_advanced_route_settings 的预期契约
            assert blocked.matched is None
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 collection_edits_preserve_advanced_route_settings 通过
            with pytest.raises(GatewayError, match="routing_policy_unavailable"):
                # 等待 SqlAlchemyRoutingResolver(…).resolve 完成 test_collection_edits_preserve_advanced_route_settings 此阶段…
                await SqlAlchemyRoutingResolver(db).resolve(
                    enterprise_id=7101,
                    access_key_id=999,
                    source_collection_id=collection["id"],
                    requested_model="restricted-model" if not enabled else "not-allowed",
                    protocol="openai_chat",
                    at=datetime.now(UTC),
                )
            # 为 collection_edits_preserve_advanced_route_settings 准备 (current_id, current_version) 场景数据
            current_id, current_version = current.id, current.version

    # Explicit advanced edits still override the preserved values on a new revision.
    explicit = await env.client.put(
        f"/api/v1/routing/policies/{current_id}",
        json={
            "expected_version": current_version,
            "condition_type": "default",
            "condition_config": {},
            "enabled": True,
            "traffic_percent": 100,
            "name": "Explicitly unrestricted",
        },
    )
    # 核对 explicit.status_code 满足 collection_edits_preserve_advanced_route_settings 的预期契约
    assert explicit.status_code == 200, explicit.text
    # 核对 explicit.json 满足 collection_edits_preserve_advanced_route_settings 的预期契约
    assert explicit.json()["data"]["condition_type"] == "default"
    # 核对 explicit.json 满足 collection_edits_preserve_advanced_route_settings 的预期契约
    assert explicit.json()["data"]["enabled"] is True


# 验证 authenticated_employee_cannot_read_either_binding_endpoint 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_authenticated_employee_cannot_read_either_binding_endpoint(environment):
    # 为 authenticated_employee_cannot_read_either_binding_endpoint 准备 env 场景数据
    env = environment
    # 为 authenticated_employee_cannot_read_either_binding_endpoint 准备 password 场景数据
    password = "Isolated-regression-login-2026!"
    # 将数据库操作限定在 env.sessions() 的生命周期内，由上下文完成退出处理
    async with env.sessions() as db:
        # 为 authenticated_employee_cannot_read_either_binding_endpoint 准备 employee 场景数据
        employee = User(username="review-employee", role="employee", enterprise_id=7101, is_active=True)
        # 调用 employee.set_password 完成 test_authenticated_employee_cannot_read_either_binding_endpoint 此阶段的边界操作
        employee.set_password(password)
        # 通过 db.add 维护 test_authenticated_employee_cannot_read_either_binding_endpoint 的阶段集合，使后续成员处理基于最新状态
        db.add(employee)
        # 提交事务，使本次数据库变更生效
        await db.commit()
    # 删除 env.app.dependency_overrides[get_current_user]
    del env.app.dependency_overrides[get_current_user]
    # 为 authenticated_employee_cannot_read_either_binding_endpoint 准备 login 场景数据
    login = await env.client.post("/api/v1/auth/login", json={"username": "review-employee", "password": password})
    # 核对 login.status_code 满足 authenticated_employee_cannot_read_either_binding_endpoint 的预期契约
    assert login.status_code == 200, login.text
    # 为 authenticated_employee_cannot_read_either_binding_endpoint 准备 env.client.headers['Authorization'] 场景数据
    env.client.headers["Authorization"] = "Bearer " + login.json()["data"]["token"]
    # 逐轮处理 env.fixture.provider.id，使 test_authenticated_employee_cannot_read_either_binding_endpoint 按声明的范围推进
    for path in ("/api/v1/account-model-bindings", f"/api/v1/providers/{env.fixture.provider.id}/account-models"):
        # 保留 response 的实际执行结果，供 authenticated_employee_cannot_read_either_binding_endpoint 核对行为
        response = await env.client.get(path)
        # 核对 response.status_code 满足 authenticated_employee_cannot_read_either_binding_endpoint 的预期契约
        assert response.status_code == 403, response.text
        # 核对 env.fixture.provider.api_base_url、response.text 满足 authenticated_employee_cannot_read_either_binding_endpo…
        assert env.fixture.provider.api_base_url not in response.text


# 验证 account_binding_read_requires_supply_capability_and_tenant_scope 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_account_binding_read_requires_supply_capability_and_tenant_scope(environment):
    # 为 account_binding_read_requires_supply_capability_and_tenant_scope 准备 env 场景数据
    env = environment
    # 为 account_binding_read_requires_supply_capability_and_tenant_scope 准备 paths 场景数据
    paths = ["/api/v1/account-model-bindings", f"/api/v1/providers/{env.fixture.provider.id}/account-models"]
    # 逐轮处理 此处限定的输入，使 test_account_binding_read_requires_supply_capability_and_tenant_scope 按声明的范围推进
    for role in ("employee", "project_manager"):
        # 为 account_binding_read_requires_supply_capability_and_tenant_scope 准备 env.principal.role 场景数据
        env.principal.role = role
        # 逐轮处理 paths，使 test_account_binding_read_requires_supply_capability_and_tenant_scope 按声明的范围推进
        for path in paths:
            # 保留 response 的实际执行结果，供 account_binding_read_requires_supply_capability_and_tenant_scope 核对行为
            response = await env.client.get(path)
            # 核对 response.status_code 满足 account_binding_read_requires_supply_capability_and_tenant_scope 的预期契约
            assert response.status_code == 403, (role, path, response.text)
            # 核对 env.fixture.accounts[索引].account_label、response.text、env.fixture… 满足 account_binding_read_requires_sup…
            assert env.fixture.accounts[0].account_label not in response.text
            # 核对 env.fixture.provider.api_base_url、response.text 满足 account_binding_read_requires_supply_capability_and…
            assert env.fixture.provider.api_base_url not in response.text

    # 逐轮处理 此处限定的输入，使 test_account_binding_read_requires_supply_capability_and_tenant_scope 按声明的范围推进
    for role in ("enterprise_owner", "finance_admin", "operations_admin", "department_admin"):
        # 为 account_binding_read_requires_supply_capability_and_tenant_scope 准备 env.principal.role 场景数据
        env.principal.role = role
        # 逐轮处理 paths，使 test_account_binding_read_requires_supply_capability_and_tenant_scope 按声明的范围推进
        for path in paths:
            # 保留 response 的实际执行结果，供 account_binding_read_requires_supply_capability_and_tenant_scope 核对行为
            response = await env.client.get(path)
            # 核对 response.status_code 满足 account_binding_read_requires_supply_capability_and_tenant_scope 的预期契约
            assert response.status_code == 200, (role, path, response.text)
            # 核对 len、env.fixture.bindings、response.json 满足 account_binding_read_requires_supply_capability_and_tenant_s…
            assert len(response.json()["data"]) == len(env.fixture.bindings)

    # 为 account_binding_read_requires_supply_capability_and_tenant_scope 准备 env.principal.role 场景数据
    env.principal.role = "enterprise_owner"
    # 为 account_binding_read_requires_supply_capability_and_tenant_scope 准备 env.principal.id, env.principal.enterprise_…
    env.principal.id = env.principal.enterprise_id = 7102
    # 逐轮处理 paths，使 test_account_binding_read_requires_supply_capability_and_tenant_scope 按声明的范围推进
    for path in paths:
        # 核对 Await.json、env.client.get、path 满足 account_binding_read_requires_supply_capability_and_tenant_scope 的预期契约
        assert (await env.client.get(path)).json()["data"] == []
    # 为 account_binding_read_requires_supply_capability_and_tenant_scope 准备 env.principal.role 场景数据
    env.principal.role = "admin"
    # 为 account_binding_read_requires_supply_capability_and_tenant_scope 准备 env.principal.enterprise_id 场景数据
    env.principal.enterprise_id = None
    # 逐轮处理 paths，使 test_account_binding_read_requires_supply_capability_and_tenant_scope 按声明的范围推进
    for path in paths:
        # 保留 response 的实际执行结果，供 account_binding_read_requires_supply_capability_and_tenant_scope 核对行为
        response = await env.client.get(path, params={"enterprise_id": 7101})
        # 核对 response.status_code 满足 account_binding_read_requires_supply_capability_and_tenant_scope 的预期契约
        assert response.status_code == 200, response.text
        # 核对 len、env.fixture.bindings、response.json 满足 account_binding_read_requires_supply_capability_and_tenant_scope…
        assert len(response.json()["data"]) == len(env.fixture.bindings)


# 验证 gateway_model_condition_matches_simulation_and_rejects_other_aliases 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_gateway_model_condition_matches_simulation_and_rejects_other_aliases(environment):
    # 为 gateway_model_condition_matches_simulation_and_rejects_other_aliases 准备 env 场景数据
    env = environment
    # 为 gateway_model_condition_matches_simulation_and_rejects_other_aliases 准备 collection 场景数据
    collection = await create_collection(env, "chat-model")
    # All three aliases resolve to the same collection; only the configured alias may match.
    updated = await env.client.put(
        f"/api/v1/model-collections/{collection['id']}",
        json={
            "expected_version": collection["version"],
            "aliases": ["chat-model", "other-alias", str(collection["id"])],
        },
    )
    # 核对 updated.status_code 满足 gateway_model_condition_matches_simulation_and_rejects_other_aliases 的预期契约
    assert updated.status_code == 200, updated.text
    # 为 gateway_model_condition_matches_simulation_and_rejects_other_aliases 准备 routes 场景数据
    routes = await env.client.get("/api/v1/routing/policies", params={"collection_id": collection["id"]})
    # 为 gateway_model_condition_matches_simulation_and_rejects_other_aliases 准备 route 场景数据
    route = routes.json()["data"][0]
    # 为 gateway_model_condition_matches_simulation_and_rejects_other_aliases 准备 configured 场景数据
    configured = await env.client.put(
        f"/api/v1/routing/policies/{route['id']}",
        json={
            "expected_version": route["version"],
            "condition_type": "model",
            "condition_config": {"models": ["chat-model"]},
        },
    )
    # 核对 configured.status_code 满足 gateway_model_condition_matches_simulation_and_rejects_other_aliases 的预期契约
    assert configured.status_code == 200, configured.text
    # 为 gateway_model_condition_matches_simulation_and_rejects_other_aliases 准备 policy_id 场景数据
    policy_id = configured.json()["data"]["id"]
    # 逐轮处理 str、collection，使 test_gateway_model_condition_matches_simulation_and_rejects_other_aliases 按声明的范围推进
    for alias in ("chat-model", "other-alias", str(collection["id"])):
        # 为 gateway_model_condition_matches_simulation_and_rejects_other_aliases 准备 simulation 场景数据
        simulation = await env.client.post(
            "/api/v1/routing/simulations",
            json={
                "collection_id": collection["id"],
                "model": alias,
                "access_key_id": 42,
                "request_id": "42",
                "protocol": "openai_chat",
            },
        )
        # 核对 simulation.status_code 满足 gateway_model_condition_matches_simulation_and_rejects_other_aliases 的预期契约
        assert simulation.status_code == 200, simulation.text
        # 为 gateway_model_condition_matches_simulation_and_rejects_other_aliases 准备 expected_match 场景数据
        expected_match = alias == "chat-model"
        # 核对 expected_match、simulation.json 满足 gateway_model_condition_matches_simulation_and_rejects_other_aliases 的预期…
        assert simulation.json()["data"]["ready"] is expected_match
        # 将数据库操作限定在 env.sessions() 的生命周期内，由上下文完成退出处理
        async with env.sessions() as db:
            # 为 gateway_model_condition_matches_simulation_and_rejects_other_aliases 准备 request 场景数据
            request = dict(
                enterprise_id=7101,
                access_key_id=42,
                source_collection_id=collection["id"],
                requested_model=alias,
                protocol="openai_chat",
                at=datetime.now(UTC),
                entropy_key="42",
            )
            # 依据 expected_match 区分处理路径，保证 test_gateway_model_condition_matches_simulation_and_rejects_other_aliases 只执行…
            if expected_match:
                # 为 gateway_model_condition_matches_simulation_and_rejects_other_aliases 准备 resolved 场景数据
                resolved = await SqlAlchemyRoutingResolver(db).resolve(**request)
                # 核对 resolved.policy_id、policy_id、simulation.json 满足 gateway_model_condition_matches_simulation_and_rej…
                assert resolved.policy_id == policy_id == simulation.json()["data"]["matched_policy_id"]
                # 核对 item、resolved.candidate_snapshot、simulation.json 满足 gateway_model_condition_matches_simulation_and…
                assert [item["provider_account_id"] for item in resolved.candidate_snapshot["candidates"]] == [
                    item["provider_account_id"] for item in simulation.json()["data"]["candidates"]
                ]
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 核对此路径按约定抛出异常，避免把无错误返回误判为 gateway_model_condition_matches_simulation_and_rejects_other_aliases 通过
                with pytest.raises(GatewayError, match="routing_policy_unavailable"):
                    # 等待 SqlAlchemyRoutingResolver(…).resolve 完成 test_gateway_model_condition_matches_simulation_and_re…
                    await SqlAlchemyRoutingResolver(db).resolve(**request)


# 验证 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize("existing_catalog", [False, True])
async def test_resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices(
    environment, existing_catalog
):
    # 为 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 准备 env 场景数据
    env = environment
    # 依据 existing_catalog 区分处理路径，保证 test_resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 只执…
    if existing_catalog:
        # 等待 create_collection 完成 test_resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 此阶段的…
        await create_collection(env, "already-published")
    # 为 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 准备 draft 场景数据
    draft = await create_collection(
        env,
        "draft-a",
        enable=False,
        prices={
            "input_tokens": {"price": "3", "unit_size": "1000000"},
            "output_tokens": {"price": "9", "unit_size": "1000000"},
        },
    )
    # 为 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 准备 stale_catalog_id 场景数据
    stale_catalog_id = draft["price_catalog_id"]
    # 为 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 准备 other 场景数据
    other = await create_collection(
        env, "published-b", prices={"input_tokens": {"price": "21", "unit_size": "1000000"}}
    )
    # The general publication precondition must continue to reject a stale catalog.
    async with env.sessions() as db:
        # 为 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 准备 old 场景数据
        old = await db.get(QuotaEqRateCatalog, stale_catalog_id)
        # 核对 old.base_catalog_id、other 满足 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 的…
        assert old.base_catalog_id != other["price_catalog_id"]
        # 按此处筛选与映射规则准备 original_rates，限定后续处理的数据范围
        original_rates = [
            (rate.collection_id, rate.usage_dimension, rate.price_amount)
            for rate in await ModelPriceService(db).rates(stale_catalog_id)
        ]

    # A later activation failure must roll back both the rebase and its publication.
    rejected = await env.client.put(
        f"/api/v1/model-collections/{draft['id']}",
        json={"expected_version": draft["version"], "prices": {}, "enable": True},
    )
    # 核对 rejected.status_code 满足 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 的预期契约
    assert rejected.status_code == 409, rejected.text
    # 核对 rejected.text 满足 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 的预期契约
    assert "collection_route_targets_required" in rejected.text
    # 为 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 准备 unchanged 场景数据
    unchanged = (await env.client.get(f"/api/v1/model-collections/{draft['id']}")).json()["data"]
    # 核对 stale_catalog_id、unchanged 满足 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 的预期契约
    assert unchanged["price_catalog_id"] == stale_catalog_id
    # 核对 unchanged、draft 满足 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 的预期契约
    assert unchanged["version"] == draft["version"]
    # 将数据库操作限定在 env.sessions() 的生命周期内，由上下文完成退出处理
    async with env.sessions() as db:
        # 核对 Await.id、other、ModelPriceService(…).current、ModelPriceService、db 满足 resaving_stale_collection_prices_prese…
        assert (await ModelPriceService(db).current(7101)).id == other["price_catalog_id"]

    # 为 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 准备 edited 场景数据
    edited = await env.client.put(
        f"/api/v1/model-collections/{draft['id']}",
        json={"expected_version": draft["version"], "prices": {"input_tokens": {"price": "5", "unit_size": "1000000"}}},
    )
    # 核对 edited.status_code 满足 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 的预期契约
    assert edited.status_code == 200, edited.text
    # 为 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 准备 draft 场景数据
    draft = edited.json()["data"]
    # 核对 stale_catalog_id、draft 满足 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 的预期契约
    assert draft["price_catalog_id"] != stale_catalog_id
    # 核对 Decimal、draft 满足 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 的预期契约
    assert Decimal(draft["price_plan"]["prices"]["input_tokens"]["price"]) == 5
    # 核对 Decimal、draft 满足 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 的预期契约
    assert Decimal(draft["price_plan"]["prices"]["output_tokens"]["price"]) == 9
    # 将数据库操作限定在 env.sessions() 的生命周期内，由上下文完成退出处理
    async with env.sessions() as db:
        # 为 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 准备 fresh 场景数据
        fresh = await db.get(QuotaEqRateCatalog, draft["price_catalog_id"])
        # 核对 fresh.base_catalog_id、other 满足 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices…
        assert fresh.base_catalog_id == other["price_catalog_id"]
        # 核对 original_rates、rate.collection_id、rate.usage_dimension、rate.pric… 满足 resaving_stale_collection_prices_pres…
        assert [
            (rate.collection_id, rate.usage_dimension, rate.price_amount)
            for rate in await ModelPriceService(db).rates(stale_catalog_id)
        ] == original_rates

    # A fresh draft is reused on another edit until the publication base changes again.
    same = await env.client.put(
        f"/api/v1/model-collections/{draft['id']}", json={"expected_version": draft["version"], "prices": {}}
    )
    # 核对 same.status_code 满足 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 的预期契约
    assert same.status_code == 200, same.text
    # 为 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 准备 saved 场景数据
    saved = same.json()["data"]
    # 核对 saved、draft 满足 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 的预期契约
    assert saved["price_catalog_id"] == draft["price_catalog_id"]
    # 为 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 准备 enabled 场景数据
    enabled = await env.client.put(
        f"/api/v1/model-collections/{draft['id']}",
        json={
            "expected_version": saved["version"],
            "enable": True,
            "route_targets": collection_payload(env, "draft-a")["route_targets"],
        },
    )
    # 核对 enabled.status_code 满足 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 的预期契约
    assert enabled.status_code == 200, enabled.text
    # 核对 enabled.json 满足 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 的预期契约
    assert enabled.json()["data"]["status"] == "active"
    # 将数据库操作限定在 env.sessions() 的生命周期内，由上下文完成退出处理
    async with env.sessions() as db:
        # 为 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 准备 prices 场景数据
        prices = ModelPriceService(db)
        # 为 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 准备 current 场景数据
        current = await prices.current(7101)
        # 按此处筛选与映射规则准备 rates，限定后续处理的数据范围
        rates = {
            (rate.collection_id, rate.usage_dimension): rate.price_amount for rate in await prices.rates(current.id)
        }
        # 核对 rates、draft 满足 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 的预期契约
        assert rates[draft["id"], "input_tokens"] == 5
        # 核对 rates、draft 满足 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 的预期契约
        assert rates[draft["id"], "output_tokens"] == 9
        # 核对 rates、other 满足 resaving_stale_collection_prices_preserves_own_plan_and_latest_other_prices 的预期契约
        assert rates[other["id"], "input_tokens"] == 21
