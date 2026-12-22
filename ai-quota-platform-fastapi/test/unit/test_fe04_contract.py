"""FE-04 backend contract and role-boundary regression tests."""

# 模块说明：实现 test_fe04_contract 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 json 依赖，使 test_fe04_contract 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_fe04_contract 使用标准接口完成其职责
from pathlib import Path

# 装配 pytest 依赖，使 test_fe04_contract 使用标准接口完成其职责
import pytest


# 准备 PROJECT_ROOT，作为当前流程的中间状态或输出数据。
PROJECT_ROOT = Path(__file__).parents[2]
# 准备 OPENAPI_PATH，作为当前流程的中间状态或输出数据。
OPENAPI_PATH = PROJECT_ROOT / "docs" / "openapi" / "quota_eq_backend_openapi.json"


# 业务意图：验证 方法 test_fe04_openapi_exposes_typed_forms_and_readback_routes 覆盖的业务场景、约束条件和异常边界。
def test_fe04_openapi_exposes_typed_forms_and_readback_routes() -> None:
    """验证 方法 test_fe04_openapi_exposes_typed_forms_and_readback_routes 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 loads 获取 spec，供后续业务分支继续处理。
    spec = json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))
    # 准备 required_operations，作为当前流程的中间状态或输出数据。
    required_operations = {
        ("get", "/api/v1/cost-versions"),
        ("get", "/api/v1/model-collections/{collection_id}"),
        ("post", "/api/v1/model-collections/source-preview"),
        ("get", "/api/v1/quota-eq-rate-catalogs/{catalog_id}/rates"),
        ("get", "/api/v1/provider-accounts/{account_id}/cost-versions/{version_id}/rate-lines"),
        ("post", "/api/v1/financial-budget-periods/{budget_id}/approve"),
        ("post", "/api/v1/financial-budget-periods/{budget_id}/close"),
    }
    # 遍历 required_operations，逐项执行当前集合的处理逻辑。
    for method, path in required_operations:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert method in spec["paths"].get(path, {}), (method, path)

    # Retired profile/global identity APIs must not survive as hidden compatibility writes.
    assert not any("canonical-model" in path for path in spec["paths"])

    # 准备 expected_request_fields，作为当前流程的中间状态或输出数据。
    expected_request_fields = {
        # Enterprise forms bind explicit sources, aliases, direct prices and route targets.
        "/api/v1/model-collections": {
            "enterprise_id", "display_name", "model_family", "aliases", "prices", "currency",
            "source_binding_ids", "route_targets", "enable", "expected_version", "idempotency_key",
        },
        # 导入请求契约显式包括租户、可选草稿、预览标志及自定义价格文档。
        "/api/v1/quota-eq-rate-catalogs/import": {"enterprise_id", "catalog_id", "preview", "document"},
        "/api/v1/provider-accounts/{account_id}/cost-versions": {
            "enterprise_id",
            "cost_mode",
            "pricing_strategy",
            "settlement_currency",
            "effective_from",
            "effective_to",
        },
        "/api/v1/financial-budget-periods": {
            "enterprise_id",
            "scope_type",
            "department_id",
            "project_id",
            "period_start",
            "period_end",
            "planned_amount",
            "warning_ratio",
        },
    }
    # 准备 schemas，作为当前流程的中间状态或输出数据。
    schemas = spec["components"]["schemas"]
    # 遍历 expected_request_fields.items()，逐项执行当前集合的处理逻辑。
    for path, expected in expected_request_fields.items():
        # 准备 body_schema，作为当前流程的中间状态或输出数据。
        body_schema = spec["paths"][path]["post"]["requestBody"]["content"]["application/json"]["schema"]
        # 准备 schema_name，作为当前流程的中间状态或输出数据。
        schema_name = body_schema["$ref"].rsplit("/", 1)[-1]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert expected <= set(schemas[schema_name]["properties"])
        # 保证内部不变量成立，避免无效状态继续传播。
        assert schemas[schema_name].get("additionalProperties") is False


# 业务意图：验证 方法 test_fe04_openapi_exposes_enterprise_catalog_identity 覆盖的业务场景、约束条件和异常边界。
def test_fe04_openapi_exposes_enterprise_catalog_identity() -> None:
    """验证 方法 test_fe04_openapi_exposes_enterprise_catalog_identity 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 loads 获取 spec，供后续业务分支继续处理。
    spec = json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))
    # 准备 schemas，作为当前流程的中间状态或输出数据。
    schemas = spec["components"]["schemas"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "enterprise_id" in schemas["RateCatalogRead"]["required"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "enterprise_id" in schemas["CatalogRateRead"]["required"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "enterprise_id" in schemas["RateCatalogCreate"]["properties"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "enterprise_id" not in schemas["RateCatalogCreate"].get("required", [])

    # 准备 catalog_descriptions，作为当前流程的中间状态或输出数据。
    catalog_descriptions = {
        "/api/v1/quota-eq-rate-catalogs": ("get", "post"),
        # 旧逐行写价入口移除，目录价格只读；写入统一通过原子导入。
        "/api/v1/quota-eq-rate-catalogs/{catalog_id}/rates": ("get",),
        "/api/v1/quota-eq-rate-catalogs/import": ("post",),
        "/api/v1/quota-eq-rate-catalogs/{catalog_id}/publish": ("post",),
        "/api/v1/quota-eq-rate-catalogs/{catalog_id}/retire": ("post",),
    }
    # 遍历 catalog_descriptions.items()，逐项执行当前集合的处理逻辑。
    for path, methods in catalog_descriptions.items():
        # 遍历 methods，逐项执行当前集合的处理逻辑。
        for method in methods:
            # 准备 description，作为当前流程的中间状态或输出数据。
            description = spec["paths"][path][method].get("description") or ""
            # 保证内部不变量成立，避免无效状态继续传播。
            assert "企业价目" in description, (method, path)


# 业务意图：为测试场景构造 方法 active_catalog_sources 所需的输入、状态或替身。
def active_catalog_sources() -> str:
    """为测试场景构造 方法 active_catalog_sources 所需的输入、状态或替身。"""
    # 准备 files，作为当前流程的中间状态或输出数据。
    files = [
        *PROJECT_ROOT.joinpath("app").rglob("*.py"),
        *PROJECT_ROOT.joinpath("frontend", "src").rglob("*.js"),
        *PROJECT_ROOT.joinpath("frontend", "src").rglob("*.vue"),
        *PROJECT_ROOT.joinpath("frontend", "src").rglob("*.json"),
        *PROJECT_ROOT.joinpath("frontend", "scripts").rglob("*.mjs"),
        *PROJECT_ROOT.joinpath("docs", "architecture").rglob("*.md"),
        *PROJECT_ROOT.joinpath("docs", "sql").rglob("*.sql"),
        PROJECT_ROOT / "docs" / "API接口文档.md",
        PROJECT_ROOT.parent / "需求规划.html",
    ]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return "\n".join(path.read_text(encoding="utf-8") for path in files if path.is_file())


# 业务意图：验证 方法 test_active_catalog_code_has_no_global_pricing_semantics 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize(
    "legacy",
    ["GlobalRateCatalogService", "global-quota-eq", "central_pricing"],
)
def test_active_catalog_code_has_no_global_pricing_semantics(legacy: str) -> None:
    """验证 方法 test_active_catalog_code_has_no_global_pricing_semantics 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert legacy not in active_catalog_sources()
