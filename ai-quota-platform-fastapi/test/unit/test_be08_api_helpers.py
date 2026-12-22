"""BE-08 API validation matrix for role, scope, serialization, and checksums."""

# 模块说明：实现 test_be08_api_helpers 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime 依赖，使 test_be08_api_helpers 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 test_be08_api_helpers 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_be08_api_helpers 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_be08_api_helpers 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Integer, String

# 异常处理器现在记录请求上下文，测试使用真实 ASGI Request。
from starlette.requests import Request

# 复用真实实现 app.core.exceptions，避免在本模块复制其规则
from app.core.exceptions import BusinessError

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import management_api

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import api as accounting_api

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import rate_api

# 复用真实实现 app.domains.costing，避免在本模块复制其规则
from app.domains.costing import api as costing_api

# 复用真实实现 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import CostingError

# 复用真实实现 app.domains.governance，避免在本模块复制其规则
from app.domains.governance import api as governance_api

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import GovernanceError

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import ip_whitelist, roles, users

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import api as supply_api

# 复用真实实现 app.domains.supply.api_support，避免在本模块复制其规则
from app.domains.supply.api_support import (
    SupplyApiError,
    _positive,
    _text,
    db_datetime,
)

# 复用真实实现 app.domains.supply.api_support，避免在本模块复制其规则
from app.domains.supply.api_support import (
    _enterprise_id as supply_enterprise,
)

# 复用真实实现 app.domains.supply.api_support，避免在本模块复制其规则
from app.domains.supply.api_support import (
    _json_value as supply_json,
)

# 复用真实实现 app.domains.supply.quota_runtime.source，避免在本模块复制其规则
from app.domains.supply.quota_runtime.source import QuotaSourceConfigurationError


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 8, 8, 0, tzinfo=UTC)


# 业务意图：为测试场景构造 方法 _user 所需的输入、状态或替身。
def _user(role="admin", enterprise_id=7, department_id=3, user_id=9):
    """为测试场景构造 方法 _user 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(
        id=user_id,
        role=role,
        enterprise_id=enterprise_id,
        department_id=department_id,
        is_admin=lambda: role == "admin",
        is_employee=lambda: role == "employee",
        is_project_manager=lambda: role == "project_manager",
        is_finance_admin=lambda: role == "finance_admin",
        is_operations_admin=lambda: role == "operations_admin",
        is_enterprise_owner=lambda: role == "enterprise_owner",
        is_department_admin=lambda: role == "department_admin",
    )


# 业务意图：验证 方法 test_supply_api_support_and_source_definition_matrix 覆盖的业务场景、约束条件和异常边界。
def test_supply_api_support_and_source_definition_matrix() -> None:
    """验证 方法 test_supply_api_support_and_source_definition_matrix 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert db_datetime(NOW).tzinfo is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert supply_json({"amount": Decimal("1.2"), "at": NOW, "raw": b"a"}) == {
        "amount": "1.2",
        "at": NOW.isoformat(),
        "raw": "61",
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _positive(1, "id") == 1
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(SupplyApiError):
        # 调用 _positive 完成当前阶段的外部交互或状态处理。
        _positive(True, "id")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _text(" value ", "name") == "value"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _text(None, "optional", required=False) is None
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(SupplyApiError):
        # 调用 _text 完成当前阶段的外部交互或状态处理。
        _text("", "name")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert supply_enterprise(_user("admin"), 12) == 12
    # 保证内部不变量成立，避免无效状态继续传播。
    assert supply_enterprise(_user("employee"), None) == 7
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(SupplyApiError):
        # 调用 supply_enterprise 完成当前阶段的外部交互或状态处理。
        supply_enterprise(_user("admin"), None)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(SupplyApiError):
        # 调用 supply_enterprise 完成当前阶段的外部交互或状态处理。
        supply_enterprise(_user("employee"), 8)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(SupplyApiError):
        # 调用 supply_enterprise 完成当前阶段的外部交互或状态处理。
        supply_enterprise(_user("employee", None), None)

    # 调用 _source_definition 获取 definition，供后续业务分支继续处理。
    definition = supply_api._source_definition(
        {
            "name": "quota",
            "request": {
                "method": "GET",
                "url": "https://quota.example.test/v1",
                "auth_scheme": "none",
                "headers": {"accept": "application/json"},
            },
            "mapping": {"balance:USD.remaining_value": {"path": "$.balance"}},
            "poll_policy": {
                "interval_seconds": 60,
                "freshness_grace_seconds": 120,
            },
        },
        1,
        2,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert definition.provider_id == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert definition.host_allowlist == frozenset({"quota.example.test"})
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(QuotaSourceConfigurationError):
        # 调用 _source_definition 完成当前阶段的外部交互或状态处理。
        supply_api._source_definition({"name": "x", "mapping": []}, 1, 1)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(QuotaSourceConfigurationError):
        # 调用 _source_definition 完成当前阶段的外部交互或状态处理。
        supply_api._source_definition({"name": "x", "poll_policy": []}, 1, 1)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(QuotaSourceConfigurationError):
        # 调用 _source_definition 完成当前阶段的外部交互或状态处理。
        supply_api._source_definition(
            {"name": "x", "request": {}, "mapping": {}, "host_allowlist": "bad"},
            1,
            1,
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert supply_api._catalog_scope(SimpleNamespace(), None) == ()


# 业务意图：验证 方法 test_governance_boundary_helpers_and_conditions 覆盖的业务场景、约束条件和异常边界。
def test_governance_boundary_helpers_and_conditions() -> None:
    """验证 方法 test_governance_boundary_helpers_and_conditions 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        governance_api._json_value({"amount": Decimal("1.2"), "at": NOW, "raw": b"a", "items": {1, 2}})["amount"]
        == "1.200000000000"
    )
    # 调用 _principal 获取 principal，供后续业务分支继续处理。
    principal = governance_api._principal(_user("finance_admin"), 7)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert principal.enterprise_id == 7 and principal.user_id == 9
    # 保证内部不变量成立，避免无效状态继续传播。
    assert governance_api._enterprise_id(_user("admin"), 8) == 8
    # 保证内部不变量成立，避免无效状态继续传播。
    assert governance_api._enterprise_id(_user("employee"), None) == 7
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError):
        # 调用 _enterprise_id 完成当前阶段的外部交互或状态处理。
        governance_api._enterprise_id(_user("employee"), 8)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError):
        # 调用 _enterprise_id 完成当前阶段的外部交互或状态处理。
        governance_api._enterprise_id(_user("employee", None), None)
    # 调用 _require_role 完成当前阶段的外部交互或状态处理。
    governance_api._require_role(_user("finance_admin"), {"finance_admin"})
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError):
        # 调用 _require_role 完成当前阶段的外部交互或状态处理。
        governance_api._require_role(_user("employee"), {"finance_admin"})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert governance_api._idempotency("key", {}) == "key"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert governance_api._idempotency(None, {"idempotency_key": "body"}) == "body"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError):
        # 调用 _idempotency 完成当前阶段的外部交互或状态处理。
        governance_api._idempotency(None, {})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert governance_api._page([1], page=2, per_page=10, total=21)["pages"] == 3
    # 保证内部不变量成立，避免无效状态继续传播。
    assert governance_api._page([], page=1, per_page=10, total=0)["pages"] == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "access_keys" in str(governance_api._department_access_key_condition(7, 3))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "quota_accounts" in str(governance_api._department_quota_account_condition(7, 3))
    # 调用 _user 获取 owner，供后续业务分支继续处理。
    owner = _user("enterprise_owner")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert governance_api._key_scope_source_conditions({"scope_type": "department", "department_id": 3}, owner)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert governance_api._key_scope_source_conditions(
        {"scope_type": "project_department", "project_department_allocation_id": 4},
        owner,
    )


# 业务意图：验证 方法 test_costing_api_validation_serialization_and_authorization 覆盖的业务场景、约束条件和异常边界。
def test_costing_api_validation_serialization_and_authorization() -> None:
    """验证 方法 test_costing_api_validation_serialization_and_authorization 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert costing_api._db_time(NOW).tzinfo is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert costing_api._datetime(NOW.isoformat(), "at") == NOW.replace(tzinfo=None)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert costing_api._datetime(NOW, "at") == NOW.replace(tzinfo=None)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CostingError):
        # 调用 _datetime 完成当前阶段的外部交互或状态处理。
        costing_api._datetime("bad", "at")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert costing_api._json({"a": Decimal("1.2"), "b": NOW, "c": b"a"})["c"] == b"a"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert costing_api._enterprise(_user("admin"), 8) == 8
    # 保证内部不变量成立，避免无效状态继续传播。
    assert costing_api._enterprise(_user("finance_admin"), None) == 7
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CostingError):
        # 调用 _enterprise 完成当前阶段的外部交互或状态处理。
        costing_api._enterprise(_user("finance_admin"), 8)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CostingError):
        # 调用 _enterprise 完成当前阶段的外部交互或状态处理。
        costing_api._enterprise(_user("finance_admin", None), None)
    # 调用 _authorize 完成当前阶段的外部交互或状态处理。
    costing_api._authorize(_user("finance_admin"))
    # 调用 _authorize_read 完成当前阶段的外部交互或状态处理。
    costing_api._authorize_read(_user("finance_admin"))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CostingError):
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        costing_api._authorize(_user("auditor"))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CostingError):
        # 调用 _authorize_read 完成当前阶段的外部交互或状态处理。
        costing_api._authorize_read(_user("employee"))


# 业务意图：验证 方法 test_management_normalization_coercion_scope_and_secret_helpers 覆盖的业务场景、约束条件和异常边界。
def test_management_normalization_coercion_scope_and_secret_helpers() -> None:
    """验证 方法 test_management_normalization_coercion_scope_and_secret_helpers 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert management_api._value(Decimal("1.2")) == "1.2"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert management_api._value(NOW).endswith("+00:00")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert management_api._query_datetime(NOW) == NOW.replace(tzinfo=None)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert management_api._query_datetime(NOW.replace(tzinfo=None)).tzinfo is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert management_api._reference_id({"id": 1}, "id") == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert management_api._reference_id({"id": True}, "id") == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert management_api._credential_scope("system").scope_key == "system"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert management_api._credential_scope("enterprise:7").scope_key == "enterprise:7"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError):
        # 调用 _credential_scope 完成当前阶段的外部交互或状态处理。
        management_api._credential_scope("bad")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        management_api._provider_models_url(
            SimpleNamespace(api_base_url="https://api.example.test/v1", adapter_config={}),
            SimpleNamespace(base_url=None),
        )
        == "https://api.example.test/v1/models"
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        management_api._provider_models_url(
            SimpleNamespace(
                api_base_url="https://api.example.test",
                adapter_config={"models_endpoint": "/catalog"},
            ),
            SimpleNamespace(base_url="https://account.example.test/root"),
        )
        == "https://account.example.test/catalog"
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError):
        # 调用 _provider_models_url 完成当前阶段的外部交互或状态处理。
        management_api._provider_models_url(
            SimpleNamespace(api_base_url="http://api.example.test", adapter_config={}),
            SimpleNamespace(base_url=None),
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert management_api._remote_model_items([{"id": "a"}]) == [{"id": "a"}]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert management_api._remote_model_items({"data": [{"id": "b"}]}) == [{"id": "b"}]
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError):
        # 调用 _remote_model_items 完成当前阶段的外部交互或状态处理。
        management_api._remote_model_items({"data": "bad"})
    # 调用 _normalize_remote_models 获取 normalized，供后续业务分支继续处理。
    normalized = management_api._normalize_remote_models(
        {"data": [{"id": "gpt", "name": "GPT"}, {"model": "claude"}, {"id": "gpt"}, None]}
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [item["model_name"] for item in normalized] == ["gpt", "claude"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert management_api._coerce(SimpleNamespace(type=Integer()), "4") == "4"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert management_api._coerce(SimpleNamespace(type=String()), 4) == 4
    # 保证内部不变量成立，避免无效状态继续传播。
    assert management_api._coerce(SimpleNamespace(type=Integer()), None) is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert management_api._secret_spec(
        management_api.RESOURCES["sso-configs"].model,
        {"credential_type": "api_key", "secret": "value"},
    ) == ("client_secret", "employee_sso", "client_secret")


# 业务意图：验证 方法 test_accounting_visibility_and_platform_role_helpers 覆盖的业务场景、约束条件和异常边界。
def test_accounting_visibility_and_platform_role_helpers() -> None:
    """验证 方法 test_accounting_visibility_and_platform_role_helpers 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _owner 获取 owner，供后续业务分支继续处理。
    owner = accounting_api._owner(_user("admin"), 8)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert owner == 8
    # 保证内部不变量成立，避免无效状态继续传播。
    assert accounting_api._visible_usage_conditions(_user("admin"), 8)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert accounting_api._visible_request_conditions(_user("finance_admin"), 7)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert accounting_api._can_view_sensitive_supply(_user("operations_admin"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not accounting_api._can_view_sensitive_supply(_user("employee"))

    # 保证内部不变量成立，避免无效状态继续传播。
    assert users._cannot_manage_users(_user("employee"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not users._cannot_manage_users(_user("admin"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert users._can_manage_user(_user("admin"), _user("employee"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not users._can_manage_user(_user("enterprise_owner"), _user("admin"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert users._can_create_role(_user("admin"), "enterprise_owner")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert users._can_create_role(_user("enterprise_owner"), "finance_admin")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not users._can_create_role(_user("department_admin"), "enterprise_owner")

    # 保证内部不变量成立，避免无效状态继续传播。
    assert ip_whitelist.normalize_allowed_ips(["192.0.2.1", "10.0.0.0/8"]) == ["192.0.2.1", "10.0.0.0/8"]
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(BusinessError):
        # 调用 normalize_allowed_ips 完成当前阶段的外部交互或状态处理。
        ip_whitelist.normalize_allowed_ips(["bad"])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ip_whitelist._check_permission(_user("admin"))[0] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ip_whitelist._check_permission(_user("employee"))[0] is False

    # 保证内部不变量成立，避免无效状态继续传播。
    assert roles._get_creator_role(_user("admin")) == "admin"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert roles._get_creator_role(_user("enterprise_owner")) == "enterprise_owner"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert roles._get_creator_role(_user("employee")) == "employee"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert roles._can_assign_permission("function.list_users", "admin", {"function.list_users"})
    # 核对 roles._can_assign_permission 满足 accounting_visibility_and_platform_role_helpers 的预期契约
    assert not roles._can_assign_permission("user.view", "admin", {"user.view"})
    # 调用 SimpleNamespace 获取 role，供后续业务分支继续处理。
    role = SimpleNamespace(role_type="custom", enterprise_id=7, is_system=False)
    # 调用 _check_role_access 完成当前阶段的外部交互或状态处理。
    roles._check_role_access(_user("enterprise_owner"), role, for_edit=True)


# 业务意图：验证 方法 test_rate_api_checksum_intervals_and_provenance_validation 覆盖的业务场景、约束条件和异常边界。
def test_rate_api_checksum_intervals_and_provenance_validation() -> None:
    """验证 方法 test_rate_api_checksum_intervals_and_provenance_validation 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 datetime 获取 left，供后续业务分支继续处理。
    left = datetime(2026, 1, 1, tzinfo=UTC)
    # 调用 datetime 获取 right，供后续业务分支继续处理。
    right = datetime(2026, 2, 1, tzinfo=UTC)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rate_api._intervals_overlap(left, right, datetime(2026, 1, 15, tzinfo=UTC), None)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not rate_api._intervals_overlap(left, right, right, None)

    # 复用真实实现 app.domains.accounting.model_prices，避免在本模块复制其规则
    from app.domains.accounting.model_prices import price_payload
    # 保留多余小数零的输入，验证规范化只改变表示方式而不改变原币种或数值。
    row = SimpleNamespace(collection_id=2, service_tier="default",
                          usage_dimension="input_tokens", quantity_unit="token",
                          unit_size=Decimal("1000.00"), price_amount=Decimal("0.1000"), currency="USD")
    # 规范化结果用于幂等比较和摘要；不能顺带把 USD 价格换成内部币。
    assert price_payload(row)["price_amount"] == "0.1"
    # 核对 price_payload、row 满足 rate_api_checksum_intervals_and_provenance_validation 的预期契约
    assert price_payload(row)["currency"] == "USD"


# 业务意图：验证 方法 test_supply_api_error_handler_returns_status_code 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_supply_api_error_handler_returns_status_code() -> None:
    """验证 方法 test_supply_api_error_handler_returns_status_code 覆盖的业务场景、约束条件和异常边界。"""

    # 装配 json 依赖，使 test_supply_api_error_handler_returns_status_code 使用标准接口完成其职责
    import json

    # 复用真实实现 app.core.exceptions，避免在本模块复制其规则
    from app.core.exceptions import supply_api_error_handler

    # 使用真实方法、路径与状态容器，兼容公共拒绝日志且不执行网络请求。
    request = Request({"type": "http", "method": "GET", "path": "/api/v1/supply", "headers": []})
    # 准备 cases，作为当前流程的中间状态或输出数据。
    cases = (
        ("enterprise_selection_required", "system administrator must select a enterprise", 400),
        ("permission_denied", "enterprise scope cannot be overridden", 403),
        ("quota_source_in_use", "quota source is still referenced", 409),
    )

    # 复用真实实现 app.i18n，避免在本模块复制其规则
    from app.i18n import get_message

    # 遍历 cases，逐项执行当前集合的处理逻辑。
    for code, message, status_code in cases:
        # 调用 supply_api_error_handler 获取 response，供后续业务分支继续处理。
        response = await supply_api_error_handler(
            request,
            SupplyApiError(code, message, status_code=status_code),
        )
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.status_code == status_code
        # 调用 loads 获取 body，供后续业务分支继续处理。
        body = json.loads(response.body)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert body["code"] == status_code
        # 保证内部不变量成立，避免无效状态继续传播。
        assert body["message"] == get_message(code.upper())
        # 保证内部不变量成立，避免无效状态继续传播。
        assert body["data"]["error_code"] == code


# 业务意图：验证 方法 test_quota_source_error_message_includes_resolved_ip 覆盖的业务场景、约束条件和异常边界。
def test_quota_source_error_message_includes_resolved_ip() -> None:
    """验证 方法 test_quota_source_error_message_includes_resolved_ip 覆盖的业务场景、约束条件和异常边界。"""

    # 复用真实实现 app.domains.supply，避免在本模块复制其规则
    from app.domains.supply import api as supply_api

    # 复用真实实现 app.domains.supply.quota_runtime.source，避免在本模块复制其规则
    from app.domains.supply.quota_runtime.source import QuotaSourceConfigurationError

    # 复用真实实现 app.i18n，避免在本模块复制其规则
    from app.i18n import get_message

    # 保证内部不变量成立，避免无效状态继续传播。
    assert supply_api._quota_source_error_message(
        QuotaSourceConfigurationError("quota_source_dns_resolution_failed")
    ) == get_message("QUOTA_SOURCE_DNS_RESOLUTION_FAILED")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        supply_api._quota_source_error_message(
            QuotaSourceConfigurationError("quota_source_private_address_forbidden", detail="198.18.0.182")
        )
        == f"{get_message('QUOTA_SOURCE_PRIVATE_ADDRESS_FORBIDDEN')}: 198.18.0.182"
    )
