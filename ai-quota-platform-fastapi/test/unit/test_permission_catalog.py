"""覆盖测试模块 test permission catalog 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_permission_catalog 的职责、边界和可观察行为。
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_permission_catalog 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Depends, FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_permission_catalog 使用标准接口完成其职责
import pytest

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.domains.platform.models.role，避免在本模块复制其规则
from app.domains.platform.models.role import Role

# 复用真实实现 app.domains.platform.permission_catalog，避免在本模块复制其规则
from app.domains.platform.permission_catalog import (
    build_function_permission_catalog,
    can_access_function,
    get_creator_max_permissions,
    validate_permission_keys,
)

# 复用真实实现 app.main，避免在本模块复制其规则
from app.main import app


# 业务意图：为测试场景构造 方法 _role 所需的输入、状态或替身。
def _role(permissions, *, active=True, deleted_at=None):
    """为测试场景构造 方法 _role 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(
        permissions=permissions,
        is_active=active,
        deleted_at=deleted_at,
    )


# 业务意图：为测试场景构造 方法 _user 所需的输入、状态或替身。
def _user(*, permissions=None, active=True, admin=False):
    """为测试场景构造 方法 _user 所需的输入、状态或替身。"""
    # 准备 custom_role，作为当前流程的中间状态或输出数据。
    custom_role = None if permissions is None else _role(permissions, active=active)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(
        custom_role_id=7 if custom_role else None,
        custom_role=custom_role,
        is_admin=lambda: admin,
    )


# 业务意图：验证 方法 test_catalog_discovers_authenticated_application_routes 覆盖的业务场景、约束条件和异常边界。
def test_catalog_discovers_authenticated_application_routes() -> None:
    """验证 方法 test_catalog_discovers_authenticated_application_routes 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 build_function_permission_catalog 获取 catalog，供后续业务分支继续处理。
    catalog = build_function_permission_catalog(app.routes)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert "function.list_users" in catalog["all_permissions"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "function.get_permissions" in catalog["all_permissions"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "function.login" not in catalog["all_permissions"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert any(group["label"] == "用户管理" for group in catalog["permission_groups"])


# 业务意图：验证 方法 test_new_authenticated_route_is_discovered_without_registry_changes 覆盖的业务场景、约束条件和异常边界。
def test_new_authenticated_route_is_discovered_without_registry_changes() -> None:
    """验证 方法 test_new_authenticated_route_is_discovered_without_registry_changes 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FastAPI 获取 test_app，供后续业务分支继续处理。
    test_app = FastAPI()

    # 业务意图：为测试场景构造 方法 automatic_feature 所需的输入、状态或替身。
    @test_app.get("/automatic-feature")
    async def automatic_feature(current_user=Depends(get_current_user)):
        """为测试场景构造 方法 automatic_feature 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return current_user

    # 调用 build_function_permission_catalog 获取 catalog，供后续业务分支继续处理。
    catalog = build_function_permission_catalog(test_app.routes)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert catalog["all_permissions"] == ["function.automatic_feature"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert catalog["permission_groups"][0]["children"][0]["path"] == "/automatic-feature"


def test_permission_validation_accepts_only_current_menu_and_function_keys() -> None:
    """角色写入只接受现行菜单和真实接口权限，拒绝旧命名空间。"""
    # 准备 available，作为当前流程的中间状态或输出数据。
    available = {"function.list_users"}

    # 保证内部不变量成立，避免无效状态继续传播。
    assert validate_permission_keys(
        ["menu.user_management", "function.list_users"],
        available_function_permissions=available,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not validate_permission_keys(
        ["function.missing"],
        available_function_permissions=available,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not validate_permission_keys(["menu.user_management", "menu.user_management"])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not validate_permission_keys(["invalid key"])
    # 核对 validate_permission_keys 满足 permission_validation_accepts_only_current_menu_and_function_keys 的预期契约
    assert not validate_permission_keys(["user.read"])
    # 核对 validate_permission_keys 满足 permission_validation_accepts_only_current_menu_and_function_keys 的预期契约
    assert not validate_permission_keys(["audit.compliance.run"])
    # 核对 validate_permission_keys 满足 permission_validation_accepts_only_current_menu_and_function_keys 的预期契约
    assert not validate_permission_keys(["function.list_users", "user.read"])


# 业务意图：验证 方法 test_creator_max_permissions_follows_discovered_catalog 覆盖的业务场景、约束条件和异常边界。
def test_creator_max_permissions_follows_discovered_catalog() -> None:
    """验证 方法 test_creator_max_permissions_follows_discovered_catalog 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 discovered，作为当前流程的中间状态或输出数据。
    discovered = ["function.first", "function.new_feature"]

    # 保证内部不变量成立，避免无效状态继续传播。
    assert get_creator_max_permissions("enterprise_owner", discovered) == discovered
    # 保证内部不变量成立，避免无效状态继续传播。
    assert get_creator_max_permissions("department_admin", discovered) == discovered
    # 保证内部不变量成立，避免无效状态继续传播。
    assert get_creator_max_permissions("employee", discovered) == []


def test_custom_role_requires_explicit_function_grants() -> None:
    """空权限、旧权限和仅菜单权限都不能放行未授权的接口。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert can_access_function(_user(), "list_users")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not can_access_function(_user(permissions=["user.read"]), "list_users")
    # 核对 can_access_function、_user 满足 custom_role_requires_explicit_function_grants 的预期契约
    assert not can_access_function(_user(permissions=[]), "list_users")
    # 核对 can_access_function、_user 满足 custom_role_requires_explicit_function_grants 的预期契约
    assert not can_access_function(_user(permissions=["menu.user_management"]), "list_users")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert can_access_function(
        _user(permissions=["menu.user_management", "function.list_users"]),
        "list_users",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not can_access_function(
        _user(permissions=["menu.user_management", "function.list_users"]),
        "delete_user",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not can_access_function(
        _user(permissions=["function.list_users"], active=False),
        "list_users",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert can_access_function(
        _user(permissions=["function.list_users"], admin=True),
        "delete_user",
    )


# 业务意图：验证 方法 test_functional_roles_do_not_duplicate_department_scope 覆盖的业务场景、约束条件和异常边界。
def test_functional_roles_do_not_duplicate_department_scope() -> None:
    """验证 方法 test_functional_roles_do_not_duplicate_department_scope 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "enterprise_id" in Role.__table__.c
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "department_id" not in Role.__table__.c


def test_public_licensing_status_is_not_an_assignable_business_permission() -> None:
    """Restrictive roles may read UI availability but gain no administrative or business powers."""
    # 为 public_licensing_status_is_not_an_assignable_business_permission 准备 user 场景数据
    user = _user(permissions=["menu.user_management", "function.list_users"])
    # 核对 can_access_function、user 满足 public_licensing_status_is_not_an_assignable_business_permission 的预期契约
    assert can_access_function(user, "read_licensing_capabilities")
    # 核对 can_access_function、user 满足 public_licensing_status_is_not_an_assignable_business_permission 的预期契约
    assert can_access_function(user, "list_licensing_components")
    # 核对 can_access_function、user 满足 public_licensing_status_is_not_an_assignable_business_permission 的预期契约
    assert not can_access_function(user, "read_licensing_status")
    # 核对 can_access_function、user 满足 public_licensing_status_is_not_an_assignable_business_permission 的预期契约
    assert not can_access_function(user, "import_licensing_document")
    # 核对 can_access_function、user 满足 public_licensing_status_is_not_an_assignable_business_permission 的预期契约
    assert not can_access_function(user, "create_user")
    # 为 public_licensing_status_is_not_an_assignable_business_permission 准备 catalog 场景数据
    catalog = build_function_permission_catalog(app.routes)
    # 核对 catalog 满足 public_licensing_status_is_not_an_assignable_business_permission 的预期契约
    assert "function.read_licensing_capabilities" not in catalog["all_permissions"]
    # 核对 catalog 满足 public_licensing_status_is_not_an_assignable_business_permission 的预期契约
    assert "function.list_licensing_components" not in catalog["all_permissions"]


# 验证 management_permission_ui_lists_audit_actions_without_serving_audit_routes 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_management_permission_ui_lists_audit_actions_without_serving_audit_routes(monkeypatch):

    # 装配 main 依赖，使 test_management_permission_ui_lists_audit_actions_without_serving_audit_routes 使用标准接口完成其职责
    from app import main

    # 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
    from app.domains.platform.api import roles

    # 复用真实实现 app.utils，避免在本模块复制其规则
    from app.utils import redis_client

    # 为 management_permission_ui_lists_audit_actions_without_serving_audit_routes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main, "PROCESS_ROLE", "management")
    # 为 management_permission_ui_lists_audit_actions_without_serving_audit_routes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "rate_limit_check", AsyncMock(return_value=True))
    # 为 management_permission_ui_lists_audit_actions_without_serving_audit_routes 准备 application 场景数据
    application = main.create_app()
    # 为 management_permission_ui_lists_audit_actions_without_serving_audit_routes 准备 admin 场景数据
    admin = SimpleNamespace(is_employee=lambda: False, is_admin=lambda: True)
    # 为 test_management_permission_ui_lists_audit_actions_without_serving_audit_routes 绑定 application.dependency_overri…
    application.dependency_overrides[get_current_user] = lambda: admin
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="https://test") as client:
        # 保留 result 的实际执行结果，供 management_permission_ui_lists_audit_actions_without_serving_audit_routes 核对行为
        result = await client.get("/api/v1/roles/permissions")
        # 核对 result.status_code 满足 management_permission_ui_lists_audit_actions_without_serving_audit_routes 的预期契约
        assert result.status_code == 200
        # 为 management_permission_ui_lists_audit_actions_without_serving_audit_routes 准备 permissions 场景数据
        permissions = result.json()["data"]
        # 为 management_permission_ui_lists_audit_actions_without_serving_audit_routes 准备 expected 场景数据
        expected = {"function.list_audit_logs", "function.create_integrity_verification", "function.recording_status"}
        # 核对 expected、set、permissions 满足 management_permission_ui_lists_audit_actions_without_serving_audit_routes 的预期契约
        assert expected <= set(permissions["all_permissions"])
        # 核对 expected、set、permissions 满足 management_permission_ui_lists_audit_actions_without_serving_audit_routes 的预期契约
        assert expected <= set(permissions["my_max_permissions"])
        # 核对 all、roles._can_assign_permission、item、expected、set 满足 management_permission_ui_lists_audit_actions_without…
        assert all(roles._can_assign_permission(item, "admin", set(permissions["my_max_permissions"])) for item in expected)
        # 核对 Await.status_code、client.get 满足 management_permission_ui_lists_audit_actions_without_serving_audit_routes …
        assert (await client.get("/api/v1/audit/logs")).status_code == 404
        # 核对 Await.status_code、client.post 满足 management_permission_ui_lists_audit_actions_without_serving_audit_routes…
        assert (await client.post("/v1/chat/completions")).status_code == 404
        # 为 management_permission_ui_lists_audit_actions_without_serving_audit_routes 准备 paths 场景数据
        paths = application.openapi()["paths"]
        # 核对 paths 满足 management_permission_ui_lists_audit_actions_without_serving_audit_routes 的预期契约
        assert "/api/v1/audit/logs" not in paths and "/v1/chat/completions" not in paths

        # 为 test_management_permission_ui_lists_audit_actions_without_serving_audit_routes 绑定 application.dependency_ov…
        application.dependency_overrides[get_current_user] = lambda: SimpleNamespace(is_employee=lambda: True)
        # 核对 Await.status_code、client.get 满足 management_permission_ui_lists_audit_actions_without_serving_audit_routes …
        assert (await client.get("/api/v1/roles/permissions")).status_code == 403
