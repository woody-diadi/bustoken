"""Explicit HTTP schemas for provider-native governance pricing rules."""

# 模块说明：实现 pricing_schemas 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime 依赖，使 pricing_schemas 使用标准接口完成其职责
from datetime import datetime

# 装配 Annotated, Literal 依赖，使 pricing_schemas 使用标准接口完成其职责
from typing import Annotated, Literal

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, ConfigDict, Field, field_validator

# 管理入口与运行时共享十进制和日历校验，避免保存时与计费时接受不同格式。
from app.domains.accounting.payg_schedule import Factor, PaygSchedule

# 复用共享边界 app.domains.accounting.rate_schemas，避免在本模块复制其规则
from app.domains.accounting.rate_schemas import ApiEnvelope, AuditFields, PageData

# 复用共享边界 app.domains.accounting.tier_pricing，避免在本模块复制其规则
from app.domains.accounting.tier_pricing import TierPricing


# 准备 DecimalText，作为当前流程的中间状态或输出数据。
DecimalText = Annotated[str, Field(pattern=r"^\d+(?:\.\d+)?$")]
# 金额/数量以字符串接收，避免 HTTP JSON 浮点在进入 Decimal 前丢失精度。


class StrictRequest(BaseModel):
    """Reject unknown administration fields instead of silently ignoring them."""

    # 调用 ConfigDict 获取 model_config，供后续业务分支继续处理。
    model_config = ConfigDict(extra="forbid")


# 业务意图：Public PAYG rule input.
class PricingRuleCreate(StrictRequest):
    """Public PAYG rule input.

    Subscription procurement terms never enter this request pricing API.
    """

    # 通用写入端点维护供应商倍率；明确审批的豁免由账号授权流程管理。
    enterprise_id: Annotated[int, Field(strict=True, gt=0)] | None = None
    # 调用 Field 获取 provider_id，供后续业务分支继续处理。
    provider_id: int = Field(gt=0)
    # 调用 Field 获取 provider_account_id，供后续业务分支继续处理。
    provider_account_id: int | None = Field(default=None, gt=0)
    # 准备 scope_type，作为当前流程的中间状态或输出数据。
    scope_type: Literal["provider_default", "account_contract"]
    # 准备 pricing_mode，作为当前流程的中间状态或输出数据。
    pricing_mode: Literal["payg"] = "payg"
    # No base prices, currencies, manual conversion or minima are supplier configuration.
    tier_pricing: TierPricing = Field(default_factory=TierPricing)
    # 保存 upstream_billing_multiplier 的阶段状态，供 pricing_schemas 后续判断与输出复用
    upstream_billing_multiplier: Factor = "1"
    # 经 Field 取得 payg_schedule，供 pricing_schemas 后续步骤使用
    payg_schedule: PaygSchedule = Field(default_factory=PaygSchedule)


# 业务意图：Optional, independent provider statement evidence shown beside simulation.
class ActualBillingEvidenceCreate(StrictRequest):
    """Optional, independent provider statement evidence shown beside simulation."""

    # 准备 amount，作为当前流程的中间状态或输出数据。
    amount: DecimalText
    # 调用 Field 获取 currency，供后续业务分支继续处理。
    currency: str = Field(min_length=3, max_length=3)
    # 调用 Field 获取 source，供后续业务分支继续处理。
    source: str = Field(min_length=1, max_length=64)
    # 准备 observed_at，作为当前流程的中间状态或输出数据。
    observed_at: datetime
    # 调用 Field 获取 source_reference，供后续业务分支继续处理。
    source_reference: str | None = Field(default=None, max_length=512)


# 业务意图：定义类型 PricingSimulationCreate 相关的领域状态、数据契约或服务边界。
class PricingSimulationCreate(StrictRequest):
    # 试算与生产统一读取模型用量，不接受次数或积分换算参数。
    """定义类型 PricingSimulationCreate 相关的领域状态、数据契约或服务边界。"""

    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: Annotated[int, Field(strict=True, gt=0)] | None = None
    # 调用 Field 获取 collection_id，供后续业务分支继续处理。
    collection_id: int = Field(gt=0)
    # 调用 Field 获取 service_tier，供后续业务分支继续处理。
    service_tier: str = Field(default="default", min_length=1, max_length=32)
    # 准备 occurred_at，作为当前流程的中间状态或输出数据。
    occurred_at: datetime | None = None
    # 试算可显式选择同企业草稿；省略时绑定当前发布目录。
    catalog_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 quantities，供后续业务分支继续处理。
    quantities: dict[str, DecimalText] = Field(default_factory=dict)
    # 调用 Field 获取 usage_evidence，供后续业务分支继续处理。
    usage_evidence: dict = Field(default_factory=dict)
    # 准备 actual_billing_evidence，作为当前流程的中间状态或输出数据。
    actual_billing_evidence: ActualBillingEvidenceCreate | None = None

    # 定义函数 normalize_tier，接收 cls, value
    @field_validator("service_tier")
    @classmethod
    def normalize_tier(cls, value: str) -> str:

        # 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
        from app.domains.accounting.contracts import RateCatalogError

        # 复用共享边界 app.domains.accounting.rate_resolver，避免在本模块复制其规则
        from app.domains.accounting.rate_resolver import normalize_service_tier

        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将 normalize_service_tier、value 交还调用方，作为 normalize_tier 的处理结果
            return normalize_service_tier(value)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except RateCatalogError as exc:
            # 终止 normalize_tier 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("unsupported service tier") from exc


# 业务意图：定义类型 PricingRuleRead 相关的领域状态、数据契约或服务边界。
class PricingRuleRead(AuditFields):
    # Read 模型保留所有冻结字段，便于前端审计发布版本而不是只展示当前价格。
    """定义类型 PricingRuleRead 相关的领域状态、数据契约或服务边界。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id: int
    # 准备 provider_account_id，作为当前流程的中间状态或输出数据。
    provider_account_id: int | None = None
    # 准备 scope_type，作为当前流程的中间状态或输出数据。
    scope_type: Literal[
        "provider_default",
        "account_contract",
    ]
    # 准备 version_no，作为当前流程的中间状态或输出数据。
    version_no: int
    # 准备 pricing_mode，作为当前流程的中间状态或输出数据。
    pricing_mode: Literal["payg", "exempt"]
    # 准备 native_unit_kind，作为当前流程的中间状态或输出数据。
    native_unit_kind: Literal["currency", "none"]
    # 准备 native_unit_code，作为当前流程的中间状态或输出数据。
    native_unit_code: str
    # 准备 native_to_quota_eq_rate，作为当前流程的中间状态或输出数据。
    native_to_quota_eq_rate: str
    # 准备 upstream_billing_multiplier，作为当前流程的中间状态或输出数据。
    tier_pricing: dict | None = None
    # 保存 upstream_billing_multiplier 的阶段状态，供 pricing_schemas 后续判断与输出复用
    upstream_billing_multiplier: str | None = None
    # 准备 minimum_native_charge，作为当前流程的中间状态或输出数据。
    minimum_native_charge: str
    # 原样展示已保存日历，订阅账号和按量账号使用相同的峰谷计费规则。
    payg_schedule: dict | None = None
    # 准备 native_scale，作为当前流程的中间状态或输出数据。
    native_scale: int
    # 准备 quota_eq_scale，作为当前流程的中间状态或输出数据。
    quota_eq_scale: int
    # 准备 rounding_mode，作为当前流程的中间状态或输出数据。
    rounding_mode: str
    # 准备 rounding_scope，作为当前流程的中间状态或输出数据。
    rounding_scope: str
    # 准备 absolute_tolerance，作为当前流程的中间状态或输出数据。
    absolute_tolerance: str
    # 准备 formula_version，作为当前流程的中间状态或输出数据。
    formula_version: str
    # 准备 effective_from，作为当前流程的中间状态或输出数据。
    effective_from: datetime
    # 准备 effective_to，作为当前流程的中间状态或输出数据。
    effective_to: datetime | None = None
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: Literal["draft", "published", "retired"]
    # 准备 checksum，作为当前流程的中间状态或输出数据。
    checksum: str | None = None
    # 准备 created_by_user_id，作为当前流程的中间状态或输出数据。
    created_by_user_id: int
    # 准备 published_by_user_id，作为当前流程的中间状态或输出数据。
    published_by_user_id: int | None = None
    # 准备 published_at，作为当前流程的中间状态或输出数据。
    published_at: datetime | None = None


# 业务意图：定义类型 PricingRuleDetailRead 相关的领域状态、数据契约或服务边界。
class PricingRuleDetailRead(BaseModel):
    """定义类型 PricingRuleDetailRead 相关的领域状态、数据契约或服务边界。"""

    # 准备 rule，作为当前流程的中间状态或输出数据。
    rule: PricingRuleRead


# 业务意图：Governance result and independent cost evidence, deliberately side by side.
class PricingSimulationRead(BaseModel):
    """Governance result and independent cost evidence, deliberately side by side."""

    # actual billing evidence 仅并列展示，明确标记不会影响 governance valuation。
    valuation: dict
    # 准备 actual_billing_evidence，作为当前流程的中间状态或输出数据。
    actual_billing_evidence: dict | None = None
    # 准备 actual_bill_affects_governance，作为当前流程的中间状态或输出数据。
    actual_bill_affects_governance: Literal[False] = False


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "ActualBillingEvidenceCreate",
    "ApiEnvelope",
    "PageData",
    "PricingRuleCreate",
    "PricingRuleDetailRead",
    "PricingRuleRead",
    "PricingSimulationCreate",
    "PricingSimulationRead",
]
