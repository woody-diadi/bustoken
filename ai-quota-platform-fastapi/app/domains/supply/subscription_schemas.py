"""供应商订阅产品与账户绑定的 HTTP Schema。"""

# 模块说明：实现 subscription_schemas 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime 依赖，使 subscription_schemas 使用标准接口完成其职责
from datetime import datetime

# 装配 Annotated, Literal, cast 依赖，使 subscription_schemas 使用标准接口完成其职责
from typing import Annotated, Literal, cast

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, ConfigDict, Field, ValidationError, ValidatorFunctionWrapHandler, field_validator

# 依赖 pydantic_core 的正式接口处理输入结构和字段约束
from pydantic_core import PydanticCustomError

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import _current_language

# 复用共享边界 app.domains.accounting.rate_schemas，避免在本模块复制其规则
from app.domains.accounting.rate_schemas import ApiEnvelope, AuditFields, PageData

# 复用共享边界 app.i18n，避免在本模块复制其规则
from app.i18n import get_message


# 准备 DecimalText，作为当前流程的中间状态或输出数据。
DecimalText = Annotated[str, Field(pattern=r"^\d+(?:\.\d+)?$")]
# 金额在 HTTP 边界以十进制文本传输，避免 JSON 浮点丢失精度。


class StrictRequest(BaseModel):
    """拒绝未声明字段的请求基类。"""

    # 调用 ConfigDict 获取 model_config，供后续业务分支继续处理。
    model_config = ConfigDict(extra="forbid")


# 业务意图：创建供应商订阅产品身份的请求。
class SubscriptionProductCreate(StrictRequest):
    """创建供应商订阅产品身份的请求。"""

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 provider_id，供后续业务分支继续处理。
    provider_id: int = Field(gt=0)
    # 调用 Field 获取 code，供后续业务分支继续处理。
    code: str = Field(pattern=r"^[a-z][a-z0-9_.-]{0,63}$")
    # 调用 Field 获取 name，供后续业务分支继续处理。
    name: str = Field(min_length=1, max_length=128)
    # 调用 Field 获取 description，供后续业务分支继续处理。
    description: str | None = Field(default=None, max_length=512)

    # 业务意图：保留代码格式及 OpenAPI 约束，仅将格式错误接入请求语言。
    @field_validator("code", mode="wrap")
    @classmethod
    def validate_product_code(cls, value: object, handler: ValidatorFunctionWrapHandler) -> str:
        """保留代码格式及 OpenAPI 约束，仅将格式错误接入请求语言。"""
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return cast(str, handler(value))
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except ValidationError as exc:
            # 根据 any((error['type'] == 'string_pattern_mismatch' for error in exc.errors())) 选择对应业务分支。
            if any(error["type"] == "string_pattern_mismatch" for error in exc.errors()):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise PydanticCustomError(
                    "subscription_product_code_invalid",
                    get_message("SUBSCRIPTION_PRODUCT_CODE_INVALID", lang=_current_language.get(None)),
                ) from None
            # 显式终止当前流程并向上层传递可识别的错误。
            raise


# 业务意图：创建订阅产品版本草稿的请求。
class SubscriptionProductVersionCreate(StrictRequest):
    """创建订阅产品版本草稿的请求。"""

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 准备 subscription_amount，作为当前流程的中间状态或输出数据。
    subscription_amount: DecimalText
    # 调用 Field 获取 payment_currency，供后续业务分支继续处理。
    payment_currency: str = Field(pattern=r"^[A-Z]{3}$")
    # 准备 billing_interval，作为当前流程的中间状态或输出数据。
    billing_interval: Literal[
        "daily",
        "weekly",
        "monthly",
        "quarterly",
        "yearly",
        "custom",
    ] = "monthly"
    # 调用 Field 获取 billing_interval_count，供后续业务分支继续处理。
    billing_interval_count: int = Field(default=1, gt=0)
    # 调用 Field 获取 custom_billing_rrule，供后续业务分支继续处理。
    custom_billing_rrule: str | None = Field(default=None, max_length=1024)
    # 调用 Field 获取 source_reference，供后续业务分支继续处理。
    source_reference: str | None = Field(default=None, max_length=512)


# 业务意图：发布产品版本并选择账户激活策略的请求。
class SubscriptionProductPublish(StrictRequest):
    """发布产品版本并选择账户激活策略的请求。"""

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 准备 activation_mode，作为当前流程的中间状态或输出数据。
    activation_mode: Literal["next_cycle", "immediate"] = "next_cycle"
    # 准备 apply_to_all_accounts，作为当前流程的中间状态或输出数据。
    apply_to_all_accounts: bool = False


# 业务意图：将账户绑定到已发布订阅产品的请求。
class SubscriptionAccountBind(StrictRequest):
    """将账户绑定到已发布订阅产品的请求。"""

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 subscription_product_id，供后续业务分支继续处理。
    subscription_product_id: int = Field(gt=0)
    # 准备 activation_mode，作为当前流程的中间状态或输出数据。
    activation_mode: Literal["next_cycle", "immediate"] = "next_cycle"
    # 调用 Field 获取 billing_timezone，供后续业务分支继续处理。
    billing_timezone: str = Field(default="UTC", min_length=1, max_length=64)
    # 准备 recognition_method，作为当前流程的中间状态或输出数据。
    recognition_method: Literal[
        "billing_cycle",
        "calendar_month_straight_line",
        "custom_cost_period",
    ] = "billing_cycle"
    # 准备 recognition_proration_basis，作为当前流程的中间状态或输出数据。
    recognition_proration_basis: (
        Literal[
            "equal_calendar_months",
            "actual_service_days",
            "custom",
        ]
        | None
    ) = None


# 业务意图：订阅产品身份响应。
class SubscriptionProductRead(AuditFields):
    """订阅产品身份响应。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int | None = None
    # 准备 scope，作为当前流程的中间状态或输出数据。
    scope: Literal["system", "enterprise"]
    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str
    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id: int
    # 准备 provider_scope_key，作为当前流程的中间状态或输出数据。
    provider_scope_key: str
    # 准备 code，作为当前流程的中间状态或输出数据。
    code: str
    # 准备 name，作为当前流程的中间状态或输出数据。
    name: str
    # 准备 description，作为当前流程的中间状态或输出数据。
    description: str | None = None
    # 准备 builtin_product_code，作为当前流程的中间状态或输出数据。
    builtin_product_code: str | None = None
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: Literal["active", "disabled"]
    # 准备 created_by_user_id，作为当前流程的中间状态或输出数据。
    created_by_user_id: int | None = None


# 业务意图：订阅产品商业版本响应。
class SubscriptionProductVersionRead(AuditFields):
    """订阅产品商业版本响应。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int | None = None
    # 准备 product_id，作为当前流程的中间状态或输出数据。
    product_id: int
    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id: int
    # 准备 version_no，作为当前流程的中间状态或输出数据。
    version_no: int
    # 准备 subscription_amount，作为当前流程的中间状态或输出数据。
    subscription_amount: str
    # 准备 payment_currency，作为当前流程的中间状态或输出数据。
    payment_currency: str
    # 准备 billing_interval，作为当前流程的中间状态或输出数据。
    billing_interval: str
    # 准备 billing_interval_count，作为当前流程的中间状态或输出数据。
    billing_interval_count: int
    # 准备 custom_billing_rrule，作为当前流程的中间状态或输出数据。
    custom_billing_rrule: str | None = None
    # 准备 formula_version，作为当前流程的中间状态或输出数据。
    formula_version: str
    # 准备 source_reference，作为当前流程的中间状态或输出数据。
    source_reference: str | None = None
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


# 业务意图：产品及其版本列表响应。
class SubscriptionProductDetailRead(BaseModel):
    """产品及其版本列表响应。"""

    # 准备 product，作为当前流程的中间状态或输出数据。
    product: SubscriptionProductRead
    # 准备 versions，作为当前流程的中间状态或输出数据。
    versions: list[SubscriptionProductVersionRead]


# 业务意图：产品版本发布结果响应。
class SubscriptionProductPublishRead(BaseModel):
    """产品版本发布结果响应。"""

    # 准备 version，作为当前流程的中间状态或输出数据。
    version: SubscriptionProductVersionRead
    # 准备 synchronized_accounts，作为当前流程的中间状态或输出数据。
    synchronized_accounts: int


# 业务意图：账户绑定成本版本响应。
class SubscriptionAccountBindingRead(BaseModel):
    """账户绑定成本版本响应。"""

    # 准备 account_id，作为当前流程的中间状态或输出数据。
    account_id: int
    # 准备 product_id，作为当前流程的中间状态或输出数据。
    product_id: int
    # 准备 subscription_product_version_id，作为当前流程的中间状态或输出数据。
    subscription_product_version_id: int
    # 准备 cost_version_id，作为当前流程的中间状态或输出数据。
    cost_version_id: int
    # 准备 effective_from，作为当前流程的中间状态或输出数据。
    effective_from: datetime
    # 准备 activation_mode，作为当前流程的中间状态或输出数据。
    activation_mode: Literal["next_cycle", "immediate"]


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "ApiEnvelope",
    "PageData",
    "SubscriptionAccountBind",
    "SubscriptionAccountBindingRead",
    "SubscriptionProductCreate",
    "SubscriptionProductDetailRead",
    "SubscriptionProductPublish",
    "SubscriptionProductPublishRead",
    "SubscriptionProductRead",
    "SubscriptionProductVersionCreate",
    "SubscriptionProductVersionRead",
]
