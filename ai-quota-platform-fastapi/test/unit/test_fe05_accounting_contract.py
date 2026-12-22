"""FE-05 typed accounting, cost separation, and redaction contract."""

# 模块说明：实现 test_fe05_accounting_contract 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 SimpleNamespace 依赖，使 test_fe05_accounting_contract 使用标准接口完成其职责
from types import SimpleNamespace

# 复用真实实现 app.domains.accounting.api，避免在本模块复制其规则
from app.domains.accounting.api import _attach_request_cost, _attach_usage_cost

# 复用真实实现 app.main，避免在本模块复制其规则
from app.main import app

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import user


# 业务意图：为测试场景构造 方法 _schema 所需的输入、状态或替身。
def _schema(openapi: dict, schema: dict) -> dict:
    """为测试场景构造 方法 _schema 所需的输入、状态或替身。"""
    # 持续处理当前状态，直到业务退出条件成立。
    while "$ref" in schema:
        # 准备 schema，作为当前流程的中间状态或输出数据。
        schema = openapi["components"]["schemas"][schema["$ref"].rsplit("/", 1)[-1]]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return schema


# 业务意图：为测试场景构造 方法 _data_schema 所需的输入、状态或替身。
def _data_schema(openapi: dict, path: str) -> dict:
    """为测试场景构造 方法 _data_schema 所需的输入、状态或替身。"""
    # 准备 response_schema，作为当前流程的中间状态或输出数据。
    response_schema = openapi["paths"][path]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    # 调用 _schema 获取 envelope，供后续业务分支继续处理。
    envelope = _schema(openapi, response_schema)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _schema(openapi, envelope["properties"]["data"])


# 业务意图：验证 方法 test_fe05_openapi_exposes_typed_read_models_and_csv_export 覆盖的业务场景、约束条件和异常边界。
def test_fe05_openapi_exposes_typed_read_models_and_csv_export() -> None:
    """验证 方法 test_fe05_openapi_exposes_typed_read_models_and_csv_export 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 openapi 获取 openapi，供后续业务分支继续处理。
    openapi = app.openapi()

    # 调用 _data_schema 获取 overview，供后续业务分支继续处理。
    overview = _data_schema(openapi, "/api/v1/analytics/overview")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"governance_usage", "quota_utilization", "actual_cost", "actual_cost_redacted"} <= set(
        overview["properties"]
    )

    # 调用 _data_schema 获取 trend，供后续业务分支继续处理。
    trend = _data_schema(openapi, "/api/v1/analytics/trend")
    # 调用 _schema 获取 trend_item，供后续业务分支继续处理。
    trend_item = _schema(openapi, trend["properties"]["items"]["items"])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"requests", "tokens", "quota_eq_amount", "actual_cost_by_base_currency"} <= set(trend_item["properties"])

    # 调用 _data_schema 获取 usage_page，供后续业务分支继续处理。
    usage_page = _data_schema(openapi, "/api/v1/usage")
    # 调用 _schema 获取 usage，供后续业务分支继续处理。
    usage = _schema(openapi, usage_page["properties"]["items"]["items"])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "raw_usage_snapshot",
        "normalized_quantity_snapshot",
        # 前端账务契约引用唯一治理快照字段，不再依赖旧目录费率快照。
        "governance_pricing_snapshot",
        "cost_allocation_status",
        "recognized_base_cost",
        "statement_confirmed_base_cost",
        "reconciliation_status",
    } <= set(usage["properties"])

    # 调用 _data_schema 获取 match_page，供后续业务分支继续处理。
    match_page = _data_schema(openapi, "/api/v1/reconciliation/batches/{batch_id}/matches")
    # 调用 _schema 获取 match，供后续业务分支继续处理。
    match = _schema(openapi, match_page["properties"]["items"]["items"])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "usage_cost_entry_id",
        "matched_tokens",
        "matched_amount",
        "base_currency_difference",
        "difference_type",
        "note",
        "evidence_snapshot",
    } <= set(match["properties"])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "reason_code" not in match["properties"]

    # 准备 export_response，作为当前流程的中间状态或输出数据。
    export_response = openapi["paths"]["/api/v1/usage/export"]["get"]["responses"]["200"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert export_response["content"]["text/csv"]["schema"]["type"] == "string"


# 业务意图：验证 方法 test_usage_cost_projection_redacts_money_for_department_and_employee 覆盖的业务场景、约束条件和异常边界。
def test_usage_cost_projection_redacts_money_for_department_and_employee() -> None:
    """验证 方法 test_usage_cost_projection_redacts_money_for_department_and_employee 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 projection，供后续业务分支继续处理。
    projection = SimpleNamespace(
        cost_mode="payg",
        pending_subscription_allocation=False,
        costing_status="valued",
        reconciliation_status="matched",
        base_currency="USD",
        recognized_base_cost="1.25",
        statement_confirmed_base_cost="1.20",
        failure_code=None,
    )
    # 遍历 ('department_admin', 'project_manager', 'employee')，逐项执行当前集合的处理逻辑。
    for role in ("department_admin", "project_manager", "employee"):
        # 调用 _attach_usage_cost 获取 payload，供后续业务分支继续处理。
        payload = _attach_usage_cost({}, projection, user(role))
        # 保证内部不变量成立，避免无效状态继续传播。
        assert payload["cost_allocation_status"] == "allocated"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert payload["costing_status"] == "valued"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "base_currency" not in payload
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "recognized_base_cost" not in payload
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "statement_confirmed_base_cost" not in payload

    # 调用 _attach_usage_cost 获取 finance_payload，供后续业务分支继续处理。
    finance_payload = _attach_usage_cost({}, projection, user("finance_admin"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert finance_payload["base_currency"] == "USD"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert finance_payload["recognized_base_cost"] == "1.25"


# 业务意图：验证 方法 test_request_projection_and_reconciliation_difference_contract 覆盖的业务场景、约束条件和异常边界。
def test_request_projection_and_reconciliation_difference_contract() -> None:
    """验证 方法 test_request_projection_and_reconciliation_difference_contract 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 projection，供后续业务分支继续处理。
    projection = SimpleNamespace(
        pending_subscription_allocation_count=2,
        costing_status="pending",
        reconciliation_status="pending",
        base_currency="CNY",
        recognized_base_cost="8.00",
        statement_confirmed_base_cost="0",
    )
    # 调用 _attach_request_cost 获取 employee_payload，供后续业务分支继续处理。
    employee_payload = _attach_request_cost({}, projection, user("employee"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert employee_payload["pending_subscription_allocation_count"] == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "base_currency" not in employee_payload
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "recognized_base_cost" not in employee_payload
