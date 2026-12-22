"""Application domain model registry."""

# 模块说明：实现 __init__ 的职责、边界和可观察行为。

# 装配 importlib 依赖，使 __init__ 使用标准接口完成其职责
import importlib


# 准备 DOMAIN_MODEL_MODULES，作为当前流程的中间状态或输出数据。
DOMAIN_MODEL_MODULES = (
    "app.domains.platform.models",
    "app.domains.credentials.models",
    "app.domains.configuration.models",
    "app.domains.accounting.rate_models",
    "app.domains.accounting.models_dev_models",
    "app.domains.accounting.valuation_models",
    "app.domains.accounting.pricing_models",
    "app.domains.supply.models",
    "app.domains.supply.subscription_models",
    # Capacity observations must participate in schema generation and tenant-scoped persistence.
    "app.domains.supply.capacity_models",
    "app.domains.supply.provider_catalog",
    "app.domains.supply.workspace_models",
    # 供应商错误映射加入统一 ORM 元数据和 SQL 生成入口。
    "app.domains.supply.error_mapping_models",
    "app.domains.governance.models",
    "app.domains.accounting.models",
    "app.domains.costing.models",
    "app.domains.analytics.models",
    "app.domains.alerting.models",
    "app.domains.integrations.models",
    "app.domains.integrations.review_usage_models",
    "app.domains.integrations.request_audit_models",
    "app.domains.integrations.content_integrity_models",
    "app.domains.archival.models",
)


# 业务意图：Import every model module into the canonical metadata registry.
def load_domain_models() -> None:
    """Import every model module into the canonical metadata registry."""
    # 遍历 DOMAIN_MODEL_MODULES，逐项执行当前集合的处理逻辑。
    for module_name in DOMAIN_MODEL_MODULES:
        # 调用 import_module 完成当前阶段的外部交互或状态处理。
        importlib.import_module(module_name)
