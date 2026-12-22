"""Operation reason API routing, authorization dependencies, and clean-cut schemas."""

# 模块说明：实现 test_operation_reason_api 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 json 依赖，使 test_operation_reason_api 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_operation_reason_api 使用标准接口完成其职责
from types import SimpleNamespace

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import ValidationError

# 装配 pytest 依赖，使 test_operation_reason_api 使用标准接口完成其职责
import pytest

# 装配 Request 依赖，使 test_operation_reason_api 使用标准接口完成其职责
from starlette.requests import Request

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user, require_admin_or_enterprise_owner

# 复用真实实现 app.domains.governance，避免在本模块复制其规则
from app.domains.governance import operation_reason_api as api

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import OperationReasonScene

# 复用真实实现 app.domains.governance.schemas，避免在本模块复制其规则
from app.domains.governance.schemas import (
    ProjectCloseRequest,
    ProjectQuotaAdjustmentRequest,
    QuotaAdjustmentRequest,
    QuotaAllocationRequest,
)

# 复用真实实现 app.main，避免在本模块复制其规则
from app.main import app


# 业务意图：为测试场景构造 方法 request 所需的输入、状态或替身。
def request(*, language: str = "zh-CN") -> Request:
    """为测试场景构造 方法 request 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return Request({"type": "http", "method": "GET", "path": "/", "headers": [(b"accept-language", language.encode())]})


# 业务意图：为测试场景构造 方法 route 所需的输入、状态或替身。
def route(path: str, method: str):
    """为测试场景构造 方法 route 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return next(
        item
        for item in api.router.routes
        if getattr(item, "path", None) == path and method in getattr(item, "methods", set())
    )


# 业务意图：为测试场景构造 方法 dependency_calls 所需的输入、状态或替身。
def dependency_calls(path: str, method: str) -> set[object]:
    """为测试场景构造 方法 dependency_calls 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {dependency.call for dependency in route(path, method).dependant.dependencies}


# 业务意图：为测试场景构造 方法 payload 所需的输入、状态或替身。
def payload(response) -> dict:
    """为测试场景构造 方法 payload 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return json.loads(response.body)


# 业务意图：验证 方法 test_routes_have_expected_methods_and_no_delete_endpoint 覆盖的业务场景、约束条件和异常边界。
def test_routes_have_expected_methods_and_no_delete_endpoint() -> None:
    """验证 方法 test_routes_have_expected_methods_and_no_delete_endpoint 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 expected，作为当前流程的中间状态或输出数据。
    expected = {
        ("/api/v1/operation-reasons/scenes", "GET"),
        ("/api/v1/operation-reasons", "GET"),
        ("/api/v1/operation-reasons/options", "GET"),
        ("/api/v1/operation-reasons", "POST"),
        ("/api/v1/operation-reasons/{reason_id}", "PATCH"),
    }
    # 准备 actual，作为当前流程的中间状态或输出数据。
    actual = {
        (path, method.upper())
        for path, operations in app.openapi()["paths"].items()
        if path.startswith("/api/v1/operation-reasons")
        for method in operations
        if method in {"get", "post", "put", "patch", "delete"}
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert actual == expected
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(method != "DELETE" for _path, method in actual)


# 业务意图：验证 方法 test_management_and_business_option_dependencies_match_role_matrix 覆盖的业务场景、约束条件和异常边界。
def test_management_and_business_option_dependencies_match_role_matrix() -> None:
    """验证 方法 test_management_and_business_option_dependencies_match_role_matrix 覆盖的业务场景、约束条件和异常边界。"""
    # 遍历 (('/api/v1/operation-reasons', 'GET'), ('/api/v1/operation-reasons', 'P…，逐项执行当前集合的处理逻辑。
    for path, method in (
        ("/api/v1/operation-reasons", "GET"),
        ("/api/v1/operation-reasons", "POST"),
        ("/api/v1/operation-reasons/{reason_id}", "PATCH"),
    ):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert require_admin_or_enterprise_owner in dependency_calls(path, method)
    # 遍历 ('/api/v1/operation-reasons/scenes', '/api/v1/operation-reasons/options…，逐项执行当前集合的处理逻辑。
    for path in ("/api/v1/operation-reasons/scenes", "/api/v1/operation-reasons/options"):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert get_current_user in dependency_calls(path, "GET")
        # 保证内部不变量成立，避免无效状态继续传播。
        assert require_admin_or_enterprise_owner not in dependency_calls(path, "GET")


# 业务意图：验证 方法 test_openapi_and_validation_reject_all_legacy_financial_fields 覆盖的业务场景、约束条件和异常边界。
def test_openapi_and_validation_reject_all_legacy_financial_fields() -> None:
    """验证 方法 test_openapi_and_validation_reject_all_legacy_financial_fields 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 openapi 获取 openapi，供后续业务分支继续处理。
    openapi = app.openapi()
    # 准备 allocation，作为当前流程的中间状态或输出数据。
    allocation = openapi["components"]["schemas"]["QuotaAllocationRequest"]
    # 准备 adjustment，作为当前流程的中间状态或输出数据。
    adjustment = openapi["components"]["schemas"]["QuotaAdjustmentRequest"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"operation_reason_code", "note", "source_quota_account_id", "target_quota_account_id"} <= set(
        allocation["properties"]
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"direction", "quota_account_id", "amount_quota_eq", "operation_reason_code", "note"} <= set(
        adjustment["properties"]
    )
    # 遍历 (allocation, adjustment)，逐项执行当前集合的处理逻辑。
    for schema in (allocation, adjustment):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert not {"reason_code", "reason", "reason_text", "comment"} & set(schema["properties"])
        # 保证内部不变量成立，避免无效状态继续传播。
        assert schema["additionalProperties"] is False
    # 遍历 ((QuotaAllocationRequest, {'source_quota_account_id': 1, 'target_quota_…，逐项执行当前集合的处理逻辑。
    for model, values in (
        (
            QuotaAllocationRequest,
            {
                "source_quota_account_id": 1,
                "target_quota_account_id": 2,
                "amount_quota_eq": "1",
                "reason_code": "legacy",
            },
        ),
        (
            QuotaAdjustmentRequest,
            {
                "direction": "credit",
                "quota_account_id": 1,
                "amount_quota_eq": "1",
                "operation_reason_code": "manual",
                "comment": "legacy",
            },
        ),
        (ProjectCloseRequest, {"operation_reason_code": "close", "reason": "legacy"}),
    ):
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(ValidationError):
            # 调用 model_validate 完成当前阶段的外部交互或状态处理。
            model.model_validate(values)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValidationError):
        # 调用 model_validate 完成当前阶段的外部交互或状态处理。
        ProjectQuotaAdjustmentRequest.model_validate(
            {"direction": "credit", "amount_quota_eq": "-1", "operation_reason_code": "manual"}
        )


# 业务意图：验证 方法 test_scenes_returns_all_nine_code_defined_values 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_scenes_returns_all_nine_code_defined_values() -> None:
    """验证 方法 test_scenes_returns_all_nine_code_defined_values 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 list_operation_reason_scenes 获取 response，供后续业务分支继续处理。
    response = await api.list_operation_reason_scenes(request(), SimpleNamespace(role="employee"))
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = payload(response)["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [item["code"] for item in data] == [scene.value for scene in OperationReasonScene]


# 业务意图：验证 方法 test_admin_options_requires_explicit_enterprise 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_admin_options_requires_explicit_enterprise() -> None:
    """验证 方法 test_admin_options_requires_explicit_enterprise 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 list_operation_reason_options 获取 response，供后续业务分支继续处理。
    response = await api.list_operation_reason_options(
        request(),
        scene=OperationReasonScene.QUOTA_ALLOCATION,
        enterprise_id=None,
        db=SimpleNamespace(),
        current_user=SimpleNamespace(role="admin", enterprise_id=None),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 400
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(response)["data"]["error_code"] == "operation_reason_enterprise_required"
