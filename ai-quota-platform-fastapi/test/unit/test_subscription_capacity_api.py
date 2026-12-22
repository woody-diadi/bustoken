"""Exercise capacity configuration permissions, concurrency and persistent history through HTTP."""

# The real supply router operates on isolated SQL tables; only login and the database dependency are replaced.
from collections.abc import AsyncIterator

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_subscription_capacity_api 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import api

# 复用真实实现 app.domains.supply.capacity_models，避免在本模块复制其规则
from app.domains.supply.capacity_models import SubscriptionCapacityCycle

# 复用真实实现 app.domains.supply.subscription_schemas，避免在本模块复制其规则
from app.domains.supply.subscription_schemas import SubscriptionProductCreate, SubscriptionProductVersionCreate

# 复用真实实现 test.unit.test_subscription_capacity，避免在本模块复制其规则
from test.unit.test_subscription_capacity import CapacityEnv, observe, usage

# 复用真实实现 test.unit.test_subscription_capacity，避免在本模块复制其规则
from test.unit.test_subscription_capacity import capacity_db as capacity_db


# The HTTP fixture reuses the same persisted tenant sample as the core service tests.
CapacityClient = tuple[httpx.AsyncClient, User, CapacityEnv]


@pytest.fixture
async def capacity_client(capacity_db: CapacityEnv) -> AsyncIterator[CapacityClient]:
    """Expose the actual endpoint while preserving tenant-aware production predicates."""
    # Fixture accounts use tenant 7; switching the authenticated principal must never reveal its configuration.
    db = capacity_db[0]
    # 为 capacity_client 准备 user 场景数据
    user = User(id=10, enterprise_id=7, role="enterprise_owner")
    # 为 capacity_client 准备 application 场景数据
    application = FastAPI()
    # 调用 application.include_router 完成 capacity_client 此阶段的边界操作
    application.include_router(api.router)
    # 为 capacity_client 绑定 application.dependency_overrides[api.get_current_user] 回调，使后续调用复用同一处理规则
    application.dependency_overrides[api.get_current_user] = lambda: user
    # 为 capacity_client 绑定 application.dependency_overrides[api.get_db] 回调，使后续调用复用同一处理规则
    application.dependency_overrides[api.get_db] = lambda: db
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        # 向调用方逐项交付 (client, user, capacity_db)
        yield client, user, capacity_db


async def test_configuration_permissions_version_and_history(capacity_client: CapacityClient) -> None:
    """Disabling preserves history; stale edits and wrong tenants cannot overwrite the account."""
    # A real account sample must survive rejected edits and deliberate disabling.
    client, user, env = capacity_client
    # 等待 observe 完成 test_configuration_permissions_version_and_history 此阶段的边界操作
    await observe(env, 100, 0)
    # 等待 usage 完成 test_configuration_permissions_version_and_history 此阶段的边界操作
    await usage(env, 1, 1, "30")
    # 等待 observe 完成 test_configuration_permissions_version_and_history 此阶段的边界操作
    await observe(env, 70, 2)
    # Read-only supply access cannot change capacity configuration.
    user.role = "department_admin"
    # 为 configuration_permissions_version_and_history 准备 path 场景数据
    path = "/api/v1/provider-accounts/1/capacity-estimation"
    # 为 configuration_permissions_version_and_history 准备 denied 场景数据
    denied = await client.put(path, json={"enabled": False, "version": 1})
    # 核对 denied.status_code 满足 configuration_permissions_version_and_history 的预期契约
    assert denied.status_code == 403
    # 为 configuration_permissions_version_and_history 准备 user.role 场景数据
    user.role = "enterprise_owner"
    # 为 configuration_permissions_version_and_history 准备 user.enterprise_id 场景数据
    user.enterprise_id = 8
    # 核对 Await.status_code、client.put、path 满足 configuration_permissions_version_and_history 的预期契约
    assert (await client.put(path, json={"enabled": False, "version": 1})).status_code == 404
    # 为 configuration_permissions_version_and_history 准备 user.enterprise_id 场景数据
    user.enterprise_id = 7
    # Scope overrides are explicit 403 responses, not unhandled exceptions or implicit ownership changes.
    assert (await client.put(path + "?enterprise_id=8", json={"enabled": False, "version": 1})).status_code == 403
    # 为 configuration_permissions_version_and_history 准备 disabled 场景数据
    disabled = await client.put(path, json={"enabled": False, "version": 1})
    # 核对 disabled.status_code 满足 configuration_permissions_version_and_history 的预期契约
    assert disabled.status_code == 200, disabled.text
    # 为 configuration_permissions_version_and_history 准备 data 场景数据
    data = disabled.json()["data"]
    # 核对 data 满足 configuration_permissions_version_and_history 的预期契约
    assert data["account"]["version"] == 2 and data["capacity"]["config"] == {"enabled": False}
    # 核对 data 满足 configuration_permissions_version_and_history 的预期契约
    assert data["capacity"]["cycles"][0]["status"] == "disabled"
    # 核对 data 满足 configuration_permissions_version_and_history 的预期契约
    assert data["capacity"]["cycles"][0]["estimates"][0]["estimated_total_quota_eq"] == "100.000000000000"
    # An unchanged retry is idempotent, while an old account version is rejected.
    assert (await client.put(path, json={"enabled": False, "version": 1})).status_code == 409
    # 为 configuration_permissions_version_and_history 准备 again 场景数据
    again = await client.put(path, json={"enabled": False, "version": 2})
    # 核对 again.json 满足 configuration_permissions_version_and_history 的预期契约
    assert again.json()["data"]["account"]["version"] == 2
    # 为 configuration_permissions_version_and_history 准备 enabled 场景数据
    enabled = await client.put(
        path, json={"enabled": True, "version": 2, "window_type": "balance", "native_resource_code": "credits"}
    )
    # 核对 enabled.status_code 满足 configuration_permissions_version_and_history 的预期契约
    assert enabled.status_code == 200, enabled.text
    # Re-enabling starts a new observed baseline; the previous 25% estimate remains intact.
    await observe(env, 60, 3)
    # 按查询约定提取 cycles，让后续逻辑区分空结果和实际记录
    cycles = (await env[0].scalars(select(SubscriptionCapacityCycle).order_by(SubscriptionCapacityCycle.id))).all()
    # 核对 cycles[索引].baseline_remaining、len、cycles 满足 configuration_permissions_version_and_history 的预期契约
    assert len(cycles) == 2 and cycles[1].baseline_remaining == 60


async def test_configuration_requires_observed_package_and_commercial_binding(capacity_client: CapacityClient) -> None:
    """Unknown resources and missing commercial bindings never create inert enabled settings."""
    # Enabling requires both commercial ownership and an actual observed resource.
    client, _user, env = capacity_client
    # 为 configuration_requires_observed_package_and_commercial_binding 准备 path 场景数据
    path = "/api/v1/provider-accounts/1/capacity-estimation"
    # 为 configuration_requires_observed_package_and_commercial_binding 准备 body 场景数据
    body = {"enabled": True, "version": 1, "window_type": "balance", "native_resource_code": "credits"}
    # No observation means there is no verifiable package total to select.
    assert (await client.put(path, json=body)).status_code == 400
    # 等待 observe 完成 test_configuration_requires_observed_package_and_commercial_binding 此阶段的边界操作
    await observe(env, 100, 0)
    # 核对 Await.status_code、client.put、path、body 满足 configuration_requires_observed_package_and_commercial_binding 的预期契约
    assert (await client.put(path, json={**body, "window_type": "five_hour"})).status_code == 422
    # 为 configuration_requires_observed_package_and_commercial_binding 准备 env[3].subscription_product_id 场景数据
    env[3].subscription_product_id = None
    # 调用 env[索引].commit 执行其约定操作
    await env[0].commit()
    # 核对 Await.status_code、client.put、path、body 满足 configuration_requires_observed_package_and_commercial_binding 的预期契约
    assert (await client.put(path, json=body)).status_code == 400


@pytest.mark.parametrize(
    "field,value",
    [
        ("included_request_count", 100),
        ("included_credits", "100"),
        ("reserve_credits_per_request", "1"),
        ("credits_usage_json_pointer", "/usage/credits"),
        ("request_counting_semantics", "accepted_attempt"),
    ],
)
def test_old_native_billing_parameters_are_not_accepted(field: str, value: object) -> None:
    """Removed fields are rejected rather than silently kept as unused configuration."""
    # Procurement versions carry money and period terms only; all native billing knobs are unknown fields.
    with pytest.raises(ValueError):
        # 调用 SubscriptionProductVersionCreate 完成 test_old_native_billing_parameters_are_not_accepted 此阶段的边界操作
        SubscriptionProductVersionCreate(
            subscription_amount="10", payment_currency="USD", billing_interval="monthly", **{field: value}
        )
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 old_native_billing_parameters_are_not_accepted 通过
    with pytest.raises(ValueError):
        # 调用 SubscriptionProductCreate 完成 test_old_native_billing_parameters_are_not_accepted 此阶段的边界操作
        SubscriptionProductCreate(provider_id=1, code="package", name="Package", product_type="credits")
