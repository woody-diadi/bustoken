"""IP whitelist and custom-role policy workflows with cache and audit effects."""

# 模块说明：实现 test_be08_platform_policy_apis 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 json 依赖，使 test_be08_platform_policy_apis 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_be08_platform_policy_apis 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_be08_platform_policy_apis 使用标准接口完成其职责
import pytest

# 复用真实实现 app.core.cache，避免在本模块复制其规则
from app.core.cache import ip_whitelist_cache

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import ip_whitelist, roles

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, Session, request, user


# 业务意图：为测试场景构造 方法 payload 所需的输入、状态或替身。
def payload(response):
    """为测试场景构造 方法 payload 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return json.loads(response.body)


# 业务意图：为测试场景构造 方法 whitelist 所需的输入、状态或替身。
def whitelist(rule_id=1, enterprise_id=7):
    """为测试场景构造 方法 whitelist 所需的输入、状态或替身。"""
    # 调用 SimpleNamespace 获取 row，供后续业务分支继续处理。
    row = SimpleNamespace(
        id=rule_id,
        enterprise_id=enterprise_id,
        name="Proxy API",
        whitelist_type="proxy_api",
        allowed_ips=["192.0.2.0/24"],
        description=None,
        is_active=True,
        deleted_at=None,
    )
    # 准备 row.to_dict，作为当前流程的中间状态或输出数据。
    row.to_dict = lambda: {
        "id": row.id,
        "enterprise_id": row.enterprise_id,
        "name": row.name,
        "whitelist_type": row.whitelist_type,
        "allowed_ips": row.allowed_ips,
    }
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return row


# 业务意图：为测试场景构造 方法 role 所需的输入、状态或替身。
def role(role_id=1, enterprise_id=7, *, created_by=9):
    """为测试场景构造 方法 role 所需的输入、状态或替身。"""
    # 调用 SimpleNamespace 获取 row，供后续业务分支继续处理。
    row = SimpleNamespace(
        id=role_id,
        enterprise_id=enterprise_id,
        name="Operator",
        code="operator",
        permissions=["function.list_users"],
        is_system=False,
        is_active=True,
        created_by=created_by,
        deleted_at=None,
    )
    # 准备 row.to_dict，作为当前流程的中间状态或输出数据。
    row.to_dict = lambda: {
        "id": row.id,
        "name": row.name,
        "code": row.code,
        "permissions": row.permissions,
    }
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return row


# 业务意图：验证 方法 test_ip_whitelist_list_create_get_update_delete 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_ip_whitelist_list_create_get_update_delete(monkeypatch) -> None:
    """验证 方法 test_ip_whitelist_list_create_get_update_delete 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 whitelist 获取 row，供后续业务分支继续处理。
    row = whitelist()
    # 准备 service_calls，作为当前流程的中间状态或输出数据。
    service_calls = []
    # 准备 audits，作为当前流程的中间状态或输出数据。
    audits = []
    # 准备 invalidations，作为当前流程的中间状态或输出数据。
    invalidations = []

    # 业务意图：为测试场景构造 方法 create 所需的输入、状态或替身。
    async def create(_db, **values):
        """为测试场景构造 方法 create 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        service_calls.append(("create", values))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"id": 1}

    # 业务意图：为测试场景构造 方法 update 所需的输入、状态或替身。
    async def update(_db, rule_id, **values):
        """为测试场景构造 方法 update 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        service_calls.append(("update", rule_id, values))
        # 调用 get 获取 row.name，供后续业务分支继续处理。
        row.name = values.get("name", row.name)

    # 业务意图：为测试场景构造 方法 delete 所需的输入、状态或替身。
    async def delete(_db, rule_id):
        """为测试场景构造 方法 delete 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        service_calls.append(("delete", rule_id))

    # 业务意图：为测试场景构造 方法 audit 所需的输入、状态或替身。
    async def audit(_db, **values):
        """为测试场景构造 方法 audit 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        audits.append(values["action"])

    # 业务意图：为测试场景构造 方法 invalidate 所需的输入、状态或替身。
    async def invalidate(rule_type):
        """为测试场景构造 方法 invalidate 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        invalidations.append(rule_type)

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(ip_whitelist.IpWhitelistService, "create_whitelist", create)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(ip_whitelist.IpWhitelistService, "update_whitelist", update)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(ip_whitelist.IpWhitelistService, "delete_whitelist", delete)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(ip_whitelist.AuditService, "log", audit)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(ip_whitelist_cache, "invalidate_whitelist_cache", invalidate)

    # 调用 list_whitelists 获取 listed，供后续业务分支继续处理。
    listed = await ip_whitelist.list_whitelists(
        whitelist_type="proxy_api",
        enterprise_id="7",
        keyword="Proxy",
        is_active="true",
        page=1,
        per_page=20,
        current_user=user("admin"),
        db=Session((Result((1,)), Result((row,)))),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(listed)["data"]["total"] == 1

    # 调用 add_whitelist 获取 created，供后续业务分支继续处理。
    created = await ip_whitelist.add_whitelist(
        {
            "name": "Proxy API",
            "whitelist_type": "proxy_api",
            "allowed_ips": ["192.0.2.0/24"],
            "enterprise_id": 7,
        },
        current_user=user("enterprise_owner"),
        db=Session((Result(), Result((row,)))),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(created)["data"]["id"] == 1
    # 调用 get_whitelist 获取 detail，供后续业务分支继续处理。
    detail = await ip_whitelist.get_whitelist(1, current_user=user("enterprise_owner"), db=Session((Result((row,)),)))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(detail)["data"]["whitelist_type"] == "proxy_api"
    # 调用 update_whitelist 获取 updated，供后续业务分支继续处理。
    updated = await ip_whitelist.update_whitelist(
        1,
        {"name": "Proxy Updated", "allowed_ips": ["198.51.100.1"]},
        current_user=user("enterprise_owner"),
        db=Session((Result((row,)),)),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(updated)["data"]["name"] == "Proxy Updated"
    # 调用 delete_whitelist 获取 deleted，供后续业务分支继续处理。
    deleted = await ip_whitelist.delete_whitelist(
        1, current_user=user("enterprise_owner"), db=Session((Result((row,)),))
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(deleted)["code"] == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert audits == ["ip_whitelist.create", "ip_whitelist.update"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert invalidations == ["proxy_api", "proxy_api", "proxy_api"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [call[0] for call in service_calls] == ["create", "update", "delete"]


# 业务意图：验证 方法 test_ip_whitelist_rejects_invalid_scope_duplicate_and_foreign_access 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_ip_whitelist_rejects_invalid_scope_duplicate_and_foreign_access() -> None:
    """验证 方法 test_ip_whitelist_rejects_invalid_scope_duplicate_and_foreign_access 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 user 获取 current，供后续业务分支继续处理。
    current = user("enterprise_owner")
    # 调用 add_whitelist 获取 invalid，供后续业务分支继续处理。
    invalid = await ip_whitelist.add_whitelist(
        {"name": "x", "whitelist_type": "bad", "allowed_ips": ["192.0.2.1"], "enterprise_id": 7},
        current_user=current,
        db=Session(),
    )
    # 调用 add_whitelist 获取 bad_ip，供后续业务分支继续处理。
    bad_ip = await ip_whitelist.add_whitelist(
        {"name": "x", "whitelist_type": "proxy_api", "allowed_ips": ["bad"], "enterprise_id": 7},
        current_user=current,
        db=Session(),
    )
    # 调用 add_whitelist 获取 duplicate，供后续业务分支继续处理。
    duplicate = await ip_whitelist.add_whitelist(
        {"name": "x", "whitelist_type": "proxy_api", "allowed_ips": ["192.0.2.1"], "enterprise_id": 7},
        current_user=current,
        db=Session((Result((whitelist(),)),)),
    )
    # 调用 get_whitelist 获取 foreign，供后续业务分支继续处理。
    foreign = await ip_whitelist.get_whitelist(
        1, current_user=current, db=Session((Result((whitelist(enterprise_id=8),)),))
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [payload(item)["code"] for item in (invalid, bad_ip, duplicate, foreign)] == [400, 400, 409, 403]


# 业务意图：验证 方法 test_role_list_create_get_update_delete 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_role_list_create_get_update_delete(monkeypatch) -> None:
    """验证 方法 test_role_list_create_get_update_delete 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 role 获取 row，供后续业务分支继续处理。
    row = role()
    # 准备 service_calls，作为当前流程的中间状态或输出数据。
    service_calls = []
    # 准备 audits，作为当前流程的中间状态或输出数据。
    audits = []

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        roles,
        "_permission_context",
        lambda _request, _creator: (
            {"all_permissions": ["function.list_users"], "permission_groups": {}},
            ["function.list_users"],
        ),
    )

    # 业务意图：为测试场景构造 方法 create 所需的输入、状态或替身。
    async def create(_db, **values):
        """为测试场景构造 方法 create 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        service_calls.append(("create", values))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"id": 1}

    # 业务意图：为测试场景构造 方法 update 所需的输入、状态或替身。
    async def update(_db, role_id, **values):
        """为测试场景构造 方法 update 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        service_calls.append(("update", role_id, values))
        # 调用 get 获取 row.name，供后续业务分支继续处理。
        row.name = values.get("name", row.name)

    # 业务意图：为测试场景构造 方法 delete 所需的输入、状态或替身。
    async def delete(_db, role_id):
        """为测试场景构造 方法 delete 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        service_calls.append(("delete", role_id))

    # 业务意图：为测试场景构造 方法 audit 所需的输入、状态或替身。
    async def audit(_db, **values):
        """为测试场景构造 方法 audit 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        audits.append(values["action"])

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(roles.RoleService, "create_role", create)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(roles.RoleService, "update_role", update)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(roles.RoleService, "delete_role", delete)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(roles.AuditService, "log", audit)

    # 调用 list_roles 获取 listed，供后续业务分支继续处理。
    listed = await roles.list_roles(
        page=1,
        per_page=20,
        keyword="Operator",
        current_user=user("enterprise_owner"),
        db=Session((Result((row,)),)),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(listed)["data"]["total"] == 1
    # 调用 add_role 获取 created，供后续业务分支继续处理。
    created = await roles.add_role(
        request(),
        {"name": "Operator", "code": "operator", "permissions": ["function.list_users"]},
        current_user=user("enterprise_owner"),
        db=Session((Result(), Result((row,)))),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(created)["data"]["id"] == 1
    # 调用 get_role 获取 detail，供后续业务分支继续处理。
    detail = await roles.get_role(1, current_user=user("enterprise_owner"), db=Session((Result((row,)),)))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(detail)["data"]["code"] == "operator"
    # 调用 update_role 获取 updated，供后续业务分支继续处理。
    updated = await roles.update_role(
        request(),
        1,
        {"name": "Senior Operator", "permissions": ["function.list_users"]},
        current_user=user("enterprise_owner"),
        db=Session((Result((row,)), Result((row,)))),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(updated)["data"]["name"] == "Senior Operator"
    # 调用 delete_role 获取 deleted，供后续业务分支继续处理。
    deleted = await roles.delete_role(
        1,
        current_user=user("enterprise_owner"),
        db=Session((Result((row,)), Result((0,)))),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(deleted)["code"] == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert audits == ["role.create", "role.update", "role.delete"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [item[0] for item in service_calls] == ["create", "update", "delete"]


# 业务意图：验证 方法 test_role_permission_scope_and_assignment_guards 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_role_permission_scope_and_assignment_guards(monkeypatch) -> None:
    """验证 方法 test_role_permission_scope_and_assignment_guards 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        roles,
        "_permission_context",
        lambda _request, _creator: (
            {"all_permissions": ["function.list_users"], "permission_groups": {}},
            ["function.list_users"],
        ),
    )
    # 调用 get_permissions 获取 permissions，供后续业务分支继续处理。
    permissions = await roles.get_permissions(request(), current_user=user("admin"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "function.list_users" in payload(permissions)["data"]["my_max_permissions"]
    # 调用 add_role 获取 denied，供后续业务分支继续处理。
    denied = await roles.add_role(
        request(),
        {"name": "Bad", "permissions": ["function.billing.delete"]},
        current_user=user("enterprise_owner"),
        db=Session(),
    )
    # 调用 delete_role 获取 assigned，供后续业务分支继续处理。
    assigned = await roles.delete_role(
        1,
        current_user=user("enterprise_owner"),
        db=Session((Result((role(),)), Result((2,)))),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(denied)["code"] == 403
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(assigned)["code"] == 400
