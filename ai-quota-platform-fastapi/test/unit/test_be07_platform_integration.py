"""BE-07 route parity, role matrix, tenant isolation, and redaction proof."""

# 模块说明：实现 test_be07_platform_integration 的职责、边界和可观察行为。

# 装配 SimpleNamespace 依赖，使 test_be07_platform_integration 使用标准接口完成其职责
from types import SimpleNamespace

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import HTTPException, Request

# 装配 pytest 依赖，使 test_be07_platform_integration 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import rate_api

# 复用真实实现 app.domains.accounting.api，避免在本模块复制其规则
from app.domains.accounting.api import (
    _attempt_payload,
    _request_payload,
    _usage_payload,
)

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError, enterprise_scope

# 复用真实实现 app.domains.costing.api，避免在本模块复制其规则
from app.domains.costing.api import _authorize, _authorize_read

# 复用真实实现 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import CostingError

# 复用真实实现 app.domains.platform.permission_catalog，避免在本模块复制其规则
from app.domains.platform.permission_catalog import (
    _iter_api_routes,
    can_access_function,
    role_has_capability,
)

# 复用真实实现 app.domains.supply.api，避免在本模块复制其规则
from app.domains.supply.api import _require_supply_access

# 复用真实实现 app.domains.supply.api_support，避免在本模块复制其规则
from app.domains.supply.api_support import _is_configuration_manager

# 复用真实实现 app.main，避免在本模块复制其规则
from app.main import app


# 业务意图：为测试场景构造 方法 _user 所需的输入、状态或替身。
def _user(role: str, *, enterprise_id: int | None = 17):
    """为测试场景构造 方法 _user 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(
        id=7,
        role=role,
        enterprise_id=enterprise_id,
        department_id=23,
        custom_role_id=None,
        custom_role=None,
        is_admin=lambda: role == "admin",
    )


# 业务意图：验证 方法 test_section_14_routes_are_registered_and_superseded_aliases_are_absent 覆盖的业务场景、约束条件和异常边界。
def test_section_14_routes_are_registered_and_superseded_aliases_are_absent() -> None:
    """验证 方法 test_section_14_routes_are_registered_and_superseded_aliases_are_absent 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 routes，作为当前流程的中间状态或输出数据。
    routes = {
        (method, route.path) for route in _iter_api_routes(app.routes) for method in getattr(route, "methods", set())
    }
    # 准备 required，作为当前流程的中间状态或输出数据。
    required = {
        ("GET", "/api/v1/account-pools/{pool_id}/availability-summary"),
        ("GET", "/api/v1/provider-accounts/{account_id}/quota-windows"),
        ("GET", "/api/v1/provider-accounts/{account_id}/window-guardrail-policies"),
        ("POST", "/api/v1/quota-transactions/allocate"),
        ("POST", "/api/v1/quota-transactions/adjust"),
        ("POST", "/api/v1/quota-transactions/grant"),
        ("POST", "/api/v1/quota-transactions/reclaim"),
        ("POST", "/api/v1/projects/{project_id}/close"),
        ("POST", "/api/v1/projects/{project_id}/end"),
        ("POST", "/api/v1/model-collections"),
        ("POST", "/api/v1/quota-eq-rate-catalogs/{catalog_id}/publish"),
        ("POST", "/api/v1/provider-usage-cap-policies/{policy_id}/publish"),
        ("GET", "/api/v1/provider-usage-cap-policies/{policy_id}"),
        ("GET", "/api/v1/provider-usage-cap-policy-resolution"),
        ("GET", "/api/v1/cost-versions"),
        ("GET", "/api/v1/provider-accounts/{account_id}/cost-versions"),
        ("GET", "/api/v1/costs/overview"),
        ("POST", "/api/v1/reconciliation/batches/{batch_id}/apply-cost-adjustments"),
    }
    # 准备 removed，作为当前流程的中间状态或输出数据。
    removed = {
        ("GET", "/api/v1/provider-accounts/{account_id}/quota"),
        ("PUT", "/api/v1/provider-accounts/{account_id}/window-policies"),
        ("GET", "/api/v1/account-pools/{pool_id}/capacity"),
        ("GET", "/api/v1/rates"),
        ("POST", "/api/v1/rates"),
        ("POST", "/api/v1/projects/{project_id}/close-to-manager"),
        ("POST", "/api/v1/projects/{project_id}/close-to-enterprise"),
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert required <= routes
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not removed & routes


# 业务意图：验证 方法 test_supply_role_matrix_has_expected_200_or_403_boundary 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_supply_role_matrix_has_expected_200_or_403_boundary() -> None:
    """验证 方法 test_supply_role_matrix_has_expected_200_or_403_boundary 覆盖的业务场景、约束条件和异常边界。"""
    # 遍历 ('admin', 'enterprise_owner', 'finance_admin', 'operations_admin', 'dep…，逐项执行当前集合的处理逻辑。
    for role in ("admin", "enterprise_owner", "finance_admin", "operations_admin", "department_admin"):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert await _require_supply_access(Request({"type": "http", "method": "GET", "headers": []}), _user(role)) is None
    # 遍历 ('project_manager', 'employee')，逐项执行当前集合的处理逻辑。
    for role in ("project_manager", "employee"):
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(HTTPException) as exc:
            # 调用 _require_supply_access 完成当前阶段的外部交互或状态处理。
            await _require_supply_access(Request({"type": "http", "method": "GET", "headers": []}), _user(role))
        # 保证内部不变量成立，避免无效状态继续传播。
        assert exc.value.status_code == 403
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not _is_configuration_manager(_user("department_admin"))
    # 核对 _is_configuration_manager、_user 满足 supply_role_matrix_has_expected_200_or_403_boundary 的预期契约
    assert not _is_configuration_manager(_user("admin"))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 supply_role_matrix_has_expected_200_or_403_boundary 通过
    with pytest.raises(HTTPException):
        # 等待 _require_supply_access 完成 test_supply_role_matrix_has_expected_200_or_403_boundary 此阶段的边界操作
        await _require_supply_access(Request({"type": "http", "method": "POST", "headers": []}), _user("admin"))


# 业务意图：验证 方法 test_cost_and_catalog_role_matrix_separates_draft_publish_and_read 覆盖的业务场景、约束条件和异常边界。
def test_cost_and_catalog_role_matrix_separates_draft_publish_and_read() -> None:
    """验证 方法 test_cost_and_catalog_role_matrix_separates_draft_publish_and_read 覆盖的业务场景、约束条件和异常边界。"""
    # 遍历 ('admin', 'enterprise_owner', 'finance_admin', 'operations_admin')，逐项执行当前集合的处理逻辑。
    for role in ("admin", "enterprise_owner", "finance_admin", "operations_admin"):
        # 调用 _authorize_read 完成当前阶段的外部交互或状态处理。
        _authorize_read(_user(role))
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        if role == "admin":
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 cost_and_catalog_role_matrix_separates_draft_publish_and_read 通过
            with pytest.raises(CostingError):
                # 调用 _authorize 完成 test_cost_and_catalog_role_matrix_separates_draft_publish_and_read 此阶段的边界操作
                _authorize(_user(role))
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 调用 _authorize 完成 test_cost_and_catalog_role_matrix_separates_draft_publish_and_read 此阶段的边界操作
            _authorize(_user(role))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CostingError):
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        _authorize(_user("operations_admin"), publish=True)
    # 遍历 ('admin', 'enterprise_owner', 'finance_admin')，逐项执行当前集合的处理逻辑。
    for role in ("enterprise_owner", "finance_admin"):
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        _authorize(_user(role), publish=True)
    # 遍历 ('department_admin', 'project_manager', 'employee')，逐项执行当前集合的处理逻辑。
    for role in ("department_admin", "project_manager", "employee"):
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(CostingError) as exc:
            # 调用 _authorize_read 完成当前阶段的外部交互或状态处理。
            _authorize_read(_user(role))
        # 保证内部不变量成立，避免无效状态继续传播。
        assert exc.value.status_code == 403
        # 调用 enterprise_catalog_principal 获取 principal，供后续业务分支继续处理。
        principal = rate_api.enterprise_catalog_principal(_user(role), enterprise_id=17)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert principal.can_draft is False
        # 保证内部不变量成立，避免无效状态继续传播。
        assert principal.can_publish is False
        # 保证内部不变量成立，避免无效状态继续传播。
        assert principal.can_view is (role == "department_admin")


# 业务意图：验证 方法 test_enterprise_catalog_capabilities_follow_builtin_roles 覆盖的业务场景、约束条件和异常边界。
def test_enterprise_catalog_capabilities_follow_builtin_roles() -> None:
    # draft/publish 在角色映射中隐含 view；查看接口统一只校验 view。
    """验证 方法 test_enterprise_catalog_capabilities_follow_builtin_roles 覆盖的业务场景、约束条件和异常边界。"""
    # 遍历 ('admin', 'enterprise_owner')，逐项执行当前集合的处理逻辑。
    for role in ("enterprise_owner",):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert role_has_capability(role, "rate_catalog:view")
        # 保证内部不变量成立，避免无效状态继续传播。
        assert role_has_capability(role, "rate_catalog:draft")
        # 保证内部不变量成立，避免无效状态继续传播。
        assert role_has_capability(role, "rate_catalog:publish")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert role_has_capability("finance_admin", "rate_catalog:view")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not role_has_capability("finance_admin", "rate_catalog:draft")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not role_has_capability("finance_admin", "rate_catalog:publish")
    # 遍历 ('operations_admin', 'department_admin')，逐项执行当前集合的处理逻辑。
    for role in ("operations_admin", "department_admin"):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert role_has_capability(role, "rate_catalog:view")
    # 遍历 ('operations_admin', 'department_admin', 'project_manager', 'employee')，逐项执行当前集合的处理逻辑。
    for role in ("operations_admin", "department_admin", "project_manager", "employee"):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert not role_has_capability(role, "rate_catalog:draft")
        # 保证内部不变量成立，避免无效状态继续传播。
        assert not role_has_capability(role, "rate_catalog:publish")
    # 遍历 ('project_manager', 'employee')，逐项执行当前集合的处理逻辑。
    for role in ("project_manager", "employee"):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert not role_has_capability(role, "rate_catalog:view")


# 业务意图：验证 方法 test_custom_role_code_central_pricing_does_not_grant_catalog_publish 覆盖的业务场景、约束条件和异常边界。
def test_custom_role_code_central_pricing_does_not_grant_catalog_publish() -> None:
    """验证 方法 test_custom_role_code_central_pricing_does_not_grant_catalog_publish 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _user 获取 current，供后续业务分支继续处理。
    current = _user("employee")
    # 调用 SimpleNamespace 获取 current.custom_role，供后续业务分支继续处理。
    current.custom_role = SimpleNamespace(code="central_pricing")

    # 调用 enterprise_catalog_principal 获取 principal，供后续业务分支继续处理。
    principal = rate_api.enterprise_catalog_principal(current, enterprise_id=17)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert principal.can_draft is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert principal.can_publish is False


# 业务意图：验证 方法 test_custom_route_permissions_only_restrict_builtin_catalog_access 覆盖的业务场景、约束条件和异常边界。
def test_custom_route_permissions_only_restrict_builtin_catalog_access() -> None:
    """验证 方法 test_custom_route_permissions_only_restrict_builtin_catalog_access 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _user 获取 current，供后续业务分支继续处理。
    current = _user("enterprise_owner")
    # 准备 current.custom_role_id，作为当前流程的中间状态或输出数据。
    current.custom_role_id = 3
    # 调用 SimpleNamespace 获取 current.custom_role，供后续业务分支继续处理。
    current.custom_role = SimpleNamespace(
        is_active=True,
        deleted_at=None,
        permissions=["function.list_rate_catalogs"],
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert can_access_function(current, "list_rate_catalogs")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not can_access_function(current, "publish_rate_catalog")


# 业务意图：验证 方法 test_builtin_capabilities_cover_each_business_role_without_privilege_leakage 覆盖的业务场景、约束条件和异常边界。
def test_builtin_capabilities_cover_each_business_role_without_privilege_leakage() -> None:
    """验证 方法 test_builtin_capabilities_cover_each_business_role_without_privilege_leakage 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert role_has_capability("operations_admin", "cost:draft")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert role_has_capability("operations_admin", "rate_catalog:view")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not role_has_capability("operations_admin", "rate_catalog:publish")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert role_has_capability("finance_admin", "cost:manage")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not role_has_capability("finance_admin", "supply:approve-capacity")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert role_has_capability("department_admin", "key:authorize")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert role_has_capability("department_admin", "supply:read")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert role_has_capability("department_admin", "rate_catalog:view")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not role_has_capability("department_admin", "supply:manage")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert role_has_capability("project_manager", "project:allocate-own")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert role_has_capability("employee", "usage:read-own")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not role_has_capability("employee", "usage:read-all")


# 业务意图：验证 方法 test_enterprise_scope_cannot_be_overridden_by_enterprise_roles 覆盖的业务场景、约束条件和异常边界。
def test_enterprise_scope_cannot_be_overridden_by_enterprise_roles() -> None:
    """验证 方法 test_enterprise_scope_cannot_be_overridden_by_enterprise_roles 覆盖的业务场景、约束条件和异常边界。"""
    # 遍历 ('enterprise_owner', 'finance_admin', 'operations_admin', 'department_a…，逐项执行当前集合的处理逻辑。
    for role in (
        "enterprise_owner",
        "finance_admin",
        "operations_admin",
        "department_admin",
        "project_manager",
        "employee",
    ):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert enterprise_scope(_user(role), 17) == 17
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(ApiBoundaryError) as exc:
            # 调用 enterprise_scope 完成当前阶段的外部交互或状态处理。
            enterprise_scope(_user(role), 18)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert exc.value.status_code == 403


# 业务意图：验证 方法 test_usage_request_and_attempt_fields_are_redacted_for_subject_roles 覆盖的业务场景、约束条件和异常边界。
def test_usage_request_and_attempt_fields_are_redacted_for_subject_roles() -> None:
    """验证 方法 test_usage_request_and_attempt_fields_are_redacted_for_subject_roles 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 UsageRecord 获取 usage，供后续业务分支继续处理。
    # 在嵌套快照放入供给身份，检查脱敏不能只隐藏顶层供应商字段。
    usage = UsageRecord(provider_id=3, provider_account_id=4, governance_pricing_snapshot={"provider_account_id": 4})
    # 调用 GatewayRequest 获取 request，供后续业务分支继续处理。
    request = GatewayRequest(
        routing_candidate_snapshot={"account_id": 4},
        # 候选快照包含未使用路线也属于敏感信息，普通成员不能从详情探测账号。
        estimate_snapshot={"admission_routes": {"3:4:5": {"pricing": {"provider_account_id": 4}}}},
    )

    # 调用 ProviderAttempt 获取 attempt，供后续业务分支继续处理。
    # A persisted attempt uses the real compact format even when the test only checks redaction.
    from test.unit.test_quota_eq_s3_gateway import _frozen_pricing
    # 为 usage_request_and_attempt_fields_are_redacted_for_subject_roles 准备 pricing 场景数据
    pricing = _frozen_pricing(provider_id=3, provider_account_id=4, rule_id=9, output_rate="1")
    # 为 usage_request_and_attempt_fields_are_redacted_for_subject_roles 准备 attempt 场景数据
    attempt = ProviderAttempt(
        provider_id=3,
        account_id=4,
        cost_version_id_at_dispatch=5,
        raw_usage_snapshot={"input_tokens": 10},
        raw_usage_hash=b"hash",
        # 尝试中的冻结计费来源与采购字段适用同一敏感信息权限。
        pricing_snapshot=pricing.to_snapshot(),
    )

    # 遍历 ('department_admin', 'project_manager', 'employee')，逐项执行当前集合的处理逻辑。
    for role in ("department_admin", "project_manager", "employee"):
        # 调用 _user 获取 principal，供后续业务分支继续处理。
        principal = _user(role)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "provider_id" not in _usage_payload(usage, principal)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "provider_account_id" not in _usage_payload(usage, principal)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "routing_candidate_snapshot" not in _request_payload(request, principal)
        # 保证内部不变量成立，避免无效状态继续传播。
        # 普通角色的三个详情投影都必须删除完整快照入口，防止嵌套泄漏。
        assert "estimate_snapshot" not in _request_payload(request, principal)
        # 核对 _usage_payload、usage、principal 满足 usage_request_and_attempt_fields_are_redacted_for_subject_roles 的预期契约
        assert "governance_pricing_snapshot" not in _usage_payload(usage, principal)
        # 核对 _attempt_payload、attempt、principal 满足 usage_request_and_attempt_fields_are_redacted_for_subject_roles 的预期契约
        assert "pricing_snapshot" not in _attempt_payload(attempt, principal)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "account_id" not in _attempt_payload(attempt, principal)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "cost_version_id_at_dispatch" not in _attempt_payload(attempt, principal)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "raw_usage_snapshot" not in _attempt_payload(attempt, principal)

    # 调用 _attempt_payload 获取 finance_payload，供后续业务分支继续处理。
    finance_payload = _attempt_payload(attempt, _user("finance_admin"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert finance_payload["account_id"] == 4
    # 保证内部不变量成立，避免无效状态继续传播。
    assert finance_payload["cost_version_id_at_dispatch"] == 5


def test_diagnostic_only_failed_attempt_remains_readable() -> None:
    """A failed attempt without monetary quote evidence still exposes safe diagnostic metadata."""
    # Reporting absent price evidence must not attempt to restore or synthesize a monetary quote.
    attempt = ProviderAttempt(status="failed", pricing_snapshot={"routing_diagnostic": {"reason": "no_active_binding"}})
    # 为 diagnostic_only_failed_attempt_remains_readable 准备 payload 场景数据
    payload = _attempt_payload(attempt, _user("employee"))
    # 核对 payload 满足 diagnostic_only_failed_attempt_remains_readable 的预期契约
    assert payload["service_tier_audit"]["price_source"] is None
