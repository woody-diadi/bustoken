"""Upstream supply domain models."""

# 模块说明：实现 __init__ 的职责、边界和可观察行为。

# 供应商级错误映射与其他供给模型一起导出，确保统一模型入口可发现。
from app.domains.supply.error_mapping_models import ProviderErrorMapping

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    AccountLease,
    AccountPool,
    AccountPoolMembership,
    AccountQuotaObservation,
    AccountQuotaPollState,
    AccountQuotaWindow,
    AccountWindowGuardrailPolicy,
    AccountWindowReservation,
    LocalInferenceModelSync,
    LocalInferenceNetworkPolicy,
    Provider,
    ProviderAccount,
    ProviderQuotaSource,
    ProviderUsageCapPolicy,
    ProviderUsageCapPolicyLine,
    ProviderUsageCapProjection,
    ProviderUsageCapReservation,
    RoutingPolicy,
    StickyBinding,
)

# 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel

# 复用共享边界 app.domains.supply.subscription_models，避免在本模块复制其规则
from app.domains.supply.subscription_models import (
    ProviderSubscriptionProduct,
    ProviderSubscriptionProductVersion,
)

# 复用共享边界 app.domains.supply.workspace_models，避免在本模块复制其规则
from app.domains.supply.workspace_models import ProviderConfigurationDraft, ProviderConfigurationOperation


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "AccountLease",
    "AccountPool",
    "AccountPoolMembership",
    "AccountQuotaObservation",
    "AccountQuotaPollState",
    "AccountQuotaWindow",
    "AccountWindowGuardrailPolicy",
    "AccountWindowReservation",
    "LocalInferenceModelSync",
    "LocalInferenceNetworkPolicy",
    "Provider",
    "ProviderAccount",
    "ProviderAccountModel",
    "ProviderConfigurationDraft",
    "ProviderConfigurationOperation",
    "ProviderErrorMapping",
    "ProviderModel",
    "ProviderQuotaSource",
    "ProviderSubscriptionProduct",
    "ProviderSubscriptionProductVersion",
    "ProviderUsageCapPolicy",
    "ProviderUsageCapPolicyLine",
    "ProviderUsageCapProjection",
    "ProviderUsageCapReservation",
    "RoutingPolicy",
    "StickyBinding",
]
