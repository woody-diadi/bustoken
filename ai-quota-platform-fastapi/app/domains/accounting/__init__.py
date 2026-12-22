"""Accounting catalog, request, usage, and outbox models."""

# 模块说明：实现 __init__ 的职责、边界和可观察行为。

# 聚合导出只提供会计域的稳定模型入口，具体字段约束仍由各 owning module 维护。
from app.domains.accounting.models import (
    GatewayRequest,
    OutboxEvent,
    ProviderAttempt,
    UsageRecord,
)

# 复用共享边界 app.domains.accounting.pricing_models，避免在本模块复制其规则
from app.domains.accounting.pricing_models import (
    QuotaEqPricingRuleVersion,
)

# 复用共享边界 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import (
    CollectionAlias,
    CollectionOperation,
    ModelCollection,
    ModelCollectionSource,
    QuotaEqModelRate,
    QuotaEqRateCatalog,
)

# 复用共享边界 app.domains.accounting.valuation_models，避免在本模块复制其规则
from app.domains.accounting.valuation_models import (
    QuotaEqConversionRateVersion,
    QuotaEqValuationPolicy,
)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "CollectionAlias",
    "CollectionOperation",
    "GatewayRequest",
    "ModelCollection",
    "ModelCollectionSource",
    "OutboxEvent",
    "ProviderAttempt",
    "QuotaEqConversionRateVersion",
    "QuotaEqModelRate",
    "QuotaEqPricingRuleVersion",
    "QuotaEqRateCatalog",
    "QuotaEqValuationPolicy",
    "UsageRecord",
]
