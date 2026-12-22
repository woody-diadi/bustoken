"""订阅产品读取允许供应管理角色，并保留写权限和企业范围限制。"""

# 模块说明：实现 test_subscription_api_permissions 的职责、边界和可观察行为。

# 引入当前逻辑所需依赖，保持模块边界清晰。
from collections.abc import Iterator

# 装配 AsyncMock, Mock 依赖，使 test_subscription_api_permissions 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.testclient import TestClient

# 装配 pytest 依赖，使 test_subscription_api_permissions 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import subscription_api as api

# 复用真实实现 app.domains.supply.subscription_models，避免在本模块复制其规则
from app.domains.supply.subscription_models import ProviderSubscriptionProduct


# 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
load_domain_models()


# 业务意图：挂载真实订阅路由，仅替换登录身份和数据库 I/O。
@pytest.fixture
def subscription_client() -> Iterator[tuple[TestClient, User, AsyncMock]]:
    """挂载真实订阅路由，仅替换登录身份和数据库 I/O。"""
    # 调用 User 获取 current_user，供后续业务分支继续处理。
    current_user = User(id=9, username="test-enterprise", role="enterprise_owner", enterprise_id=7)
    # 调用 AsyncMock 获取 db，供后续业务分支继续处理。
    db = AsyncMock(spec=AsyncSession)
    # 准备 db.scalar.return_value，作为当前流程的中间状态或输出数据。
    db.scalar.return_value = 0
    # 调用 Mock 获取 result，供后续业务分支继续处理。
    result = Mock()
    # 准备 result.scalars.return_value.all.return_value，作为当前流程的中间状态或输出数据。
    result.scalars.return_value.all.return_value = []
    # 准备 result.scalar_one_or_none.return_value，作为当前流程的中间状态或输出数据。
    result.scalar_one_or_none.return_value = None
    # 准备 db.execute.return_value，作为当前流程的中间状态或输出数据。
    db.execute.return_value = result
    # 调用 FastAPI 获取 application，供后续业务分支继续处理。
    application = FastAPI()
    # 调用 include_router 完成当前阶段的外部交互或状态处理。
    application.include_router(api.router)
    # 准备 application.dependency_overrides[api.get_current_user]，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[api.get_current_user] = lambda: current_user
    # 准备 application.dependency_overrides[api.get_db]，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[api.get_db] = lambda: db
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with TestClient(application) as client:
        # 执行当前表达式，保持其副作用和初始化时序。
        yield client, current_user, db


# 业务意图：选择 DeepSeek 时，没有订阅产品也应返回空列表，不得误报权限不足。
@pytest.mark.parametrize("role", ["admin", "enterprise_owner", "operations_admin", "finance_admin", "department_admin"])
def test_account_form_can_list_deepseek_products(
    subscription_client: tuple[TestClient, User, AsyncMock], role: str
) -> None:
    """选择 DeepSeek 时，没有订阅产品也应返回空列表，不得误报权限不足。"""
    # 准备 (client, current_user, db)，作为当前流程的中间状态或输出数据。
    client, current_user, db = subscription_client
    # 准备 current_user.role，作为当前流程的中间状态或输出数据。
    current_user.role = role
    # 准备 params，作为当前流程的中间状态或输出数据。
    params = {"provider_id": 1001, "page": 1, "per_page": 200}
    # 根据 role == 'admin' 选择对应业务分支。
    if role == "admin":
        # 准备 params['enterprise_id']，作为当前流程的中间状态或输出数据。
        params["enterprise_id"] = 7

    # 调用 get 获取 response，供后续业务分支继续处理。
    response = client.get("/api/v1/subscription-products", params=params)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200, response.json()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json()["data"] == {"items": [], "page": 1, "per_page": 200, "total": 0}
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    db.execute.assert_awaited_once()
    # 准备 filters，作为当前流程的中间状态或输出数据。
    filters = db.execute.call_args.args[0].compile().params
    # 保证内部不变量成立，避免无效状态继续传播。
    assert filters["enterprise_id_1"] == 7
    # 保证内部不变量成立，避免无效状态继续传播。
    assert filters["provider_id_1"] == 1001


# 业务意图：管理和只读角色均可查看本企业的产品详情。
@pytest.mark.parametrize("role", ["enterprise_owner", "operations_admin", "finance_admin", "department_admin"])
def test_supply_roles_can_read_subscription_product(
    subscription_client: tuple[TestClient, User, AsyncMock], role: str
) -> None:
    """管理和只读角色均可查看本企业的产品详情。"""
    # 准备 (client, current_user, db)，作为当前流程的中间状态或输出数据。
    client, current_user, db = subscription_client
    # 准备 current_user.role，作为当前流程的中间状态或输出数据。
    current_user.role = role
    # 调用 ProviderSubscriptionProduct 获取 db.execute.return_value.scalar_one_or_none.return_value，供后续业务分支继续处理。
    db.execute.return_value.scalar_one_or_none.return_value = ProviderSubscriptionProduct(
        id=21,
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        provider_id=1001,
        provider_scope_key="system",
        code="deepseek-standard",
        name="DeepSeek Standard",
        status="active",
    )

    # 调用 get 获取 response，供后续业务分支继续处理。
    response = client.get("/api/v1/subscription-products/21")

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200, response.json()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json()["data"]["product"]["id"] == 21
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json()["data"]["versions"] == []
    # 准备 filters，作为当前流程的中间状态或输出数据。
    filters = db.execute.call_args_list[0].args[0].compile().params
    # 保证内部不变量成立，避免无效状态继续传播。
    assert filters["enterprise_id_1"] == 7


# 业务意图：无供应权限的角色在访问数据库前被拒绝。
@pytest.mark.parametrize("role", ["employee", "project_manager"])
@pytest.mark.parametrize("path", ["/subscription-products", "/subscription-products/21"])
def test_roles_without_supply_access_cannot_read_products(
    subscription_client: tuple[TestClient, User, AsyncMock], role: str, path: str
) -> None:
    """无供应权限的角色在访问数据库前被拒绝。"""
    # 准备 (client, current_user, db)，作为当前流程的中间状态或输出数据。
    client, current_user, db = subscription_client
    # 准备 current_user.role，作为当前流程的中间状态或输出数据。
    current_user.role = role

    # 调用 get 获取 response，供后续业务分支继续处理。
    response = client.get(f"/api/v1{path}")

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 403
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json()["data"]["error_code"] == "auth_permission_denied"
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    db.scalar.assert_not_awaited()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    db.execute.assert_not_awaited()


# 业务意图：补齐读取权限仍不允许企业用户选择其他企业。
@pytest.mark.parametrize("role", ["enterprise_owner", "operations_admin"])
@pytest.mark.parametrize("path", ["/subscription-products", "/subscription-products/21"])
def test_supply_managers_cannot_override_enterprise_scope(
    subscription_client: tuple[TestClient, User, AsyncMock], role: str, path: str
) -> None:
    """补齐读取权限仍不允许企业用户选择其他企业。"""
    # 准备 (client, current_user, db)，作为当前流程的中间状态或输出数据。
    client, current_user, db = subscription_client
    # 准备 current_user.role，作为当前流程的中间状态或输出数据。
    current_user.role = role

    # 调用 get 获取 response，供后续业务分支继续处理。
    response = client.get(f"/api/v1{path}", params={"enterprise_id": 8})

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 403
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json()["data"]["error_code"] == "permission_denied"
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    db.scalar.assert_not_awaited()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    db.execute.assert_not_awaited()


# 业务意图：供应只读角色不能因读取权限修复而获得产品写权限。
@pytest.mark.parametrize("role", ["finance_admin", "department_admin"])
def test_supply_read_permission_does_not_allow_product_creation(
    subscription_client: tuple[TestClient, User, AsyncMock], role: str
) -> None:
    """供应只读角色不能因读取权限修复而获得产品写权限。"""
    # 准备 (client, current_user, db)，作为当前流程的中间状态或输出数据。
    client, current_user, db = subscription_client
    # 准备 current_user.role，作为当前流程的中间状态或输出数据。
    current_user.role = role

    # 调用 post 获取 response，供后续业务分支继续处理。
    response = client.post(
        "/api/v1/subscription-products",
        json={"provider_id": 1001, "code": "standard", "name": "Standard"},
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 403
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json()["data"]["error_code"] == "auth_permission_denied"
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    db.execute.assert_not_awaited()
    # 调用 assert_not_called 完成当前阶段的外部交互或状态处理。
    db.add.assert_not_called()
