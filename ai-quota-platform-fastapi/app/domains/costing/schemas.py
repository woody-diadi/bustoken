"""Explicit OpenAPI schemas for the FE-04 actual-cost administration surface."""

# 模块说明：实现 schemas 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 预算日期、精确比例及组合约束在 HTTP 和内部写入入口共用。
from datetime import datetime

# 装配 Decimal 依赖，使 schemas 使用标准接口完成其职责
from decimal import Decimal

# 装配 Literal, Self, TypeVar 依赖，使 schemas 使用标准接口完成其职责
from typing import Literal, Self, TypeVar

# HTTP instants carry offsets; persistence normalizes validated values separately.
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

# 依赖 pydantic_core 的正式接口处理输入结构和字段约束
from pydantic_core import PydanticCustomError

# 沿用请求语言上下文及 naive UTC 存储基准，不以本机时区解释接口日期。
from app.core.response import _current_language

# 复用共享边界 app.i18n，避免在本模块复制其规则
from app.i18n import get_message

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import as_utc, db_datetime


# 调用 TypeVar 获取 T，供后续业务分支继续处理。
T = TypeVar("T")
# 准备 DecimalPattern，作为当前流程的中间状态或输出数据。
DecimalPattern = r"^-?\d+(?:\.\d+)?$"
# 准备 NonNegativeDecimalPattern，作为当前流程的中间状态或输出数据。
NonNegativeDecimalPattern = r"^\d+(?:\.\d+)?$"


# 业务意图：拒绝未声明字段的写入请求基类，避免拼写错误静默进入业务层。
class StrictRequest(BaseModel):
    """拒绝未声明字段的写入请求基类，避免拼写错误静默进入业务层。"""

    # 调用 ConfigDict 获取 model_config，供后续业务分支继续处理。
    model_config = ConfigDict(extra="forbid")


# 业务意图：所有成本管理接口共用的成功/失败外层响应结构。
class ApiEnvelope[T](BaseModel):
    """所有成本管理接口共用的成功/失败外层响应结构。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code: int
    # 准备 message，作为当前流程的中间状态或输出数据。
    message: str
    # 准备 data，作为当前流程的中间状态或输出数据。
    data: T
    # 准备 request_id，作为当前流程的中间状态或输出数据。
    request_id: str


# 业务意图：分页列表载荷，携带当前页、页大小和总记录数。
class PageData[T](BaseModel):
    """分页列表载荷，携带当前页、页大小和总记录数。"""

    # 准备 items，作为当前流程的中间状态或输出数据。
    items: list[T]
    # 准备 page，作为当前流程的中间状态或输出数据。
    page: int
    # 准备 per_page，作为当前流程的中间状态或输出数据。
    per_page: int
    # 准备 total，作为当前流程的中间状态或输出数据。
    total: int


# 业务意图：创建 PAYG 成本版本草稿的输入；订阅字段由产品路径维护。
class CostVersionCreate(StrictRequest):
    """创建 PAYG 成本版本草稿的输入；订阅字段由产品路径维护。"""

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 准备 cost_mode，作为当前流程的中间状态或输出数据。
    cost_mode: Literal["payg"]
    # 准备 pricing_strategy，作为当前流程的中间状态或输出数据。
    pricing_strategy: Literal["dimension_rates", "statement_only"]
    # 调用 Field 获取 settlement_currency，供后续业务分支继续处理。
    settlement_currency: str = Field(min_length=3, max_length=3)
    # 准备 effective_from，作为当前流程的中间状态或输出数据。
    effective_from: AwareDatetime
    # 准备 effective_to，作为当前流程的中间状态或输出数据。
    effective_to: AwareDatetime | None = None
    # 调用 Field 获取 formula_version，供后续业务分支继续处理。
    formula_version: str = Field(default="cost-formula-v1", min_length=1, max_length=32)
    # 调用 Field 获取 minimum_charge，供后续业务分支继续处理。
    minimum_charge: str = Field(default="0", pattern=NonNegativeDecimalPattern)


# 业务意图：向 dimension_rates 草稿追加一条维度费率的输入。
class CostRateLineCreate(StrictRequest):
    """向 dimension_rates 草稿追加一条维度费率的输入。"""

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 provider_model_id，供后续业务分支继续处理。
    provider_model_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 service_tier，供后续业务分支继续处理。
    service_tier: str = Field(default="standard", min_length=1, max_length=32)
    # 调用 Field 获取 usage_dimension，供后续业务分支继续处理。
    usage_dimension: str = Field(min_length=1, max_length=32)
    # 准备 quantity_unit，作为当前流程的中间状态或输出数据。
    quantity_unit: Literal["token", "request", "image", "second"]
    # 调用 Field 获取 unit_size，供后续业务分支继续处理。
    unit_size: str = Field(pattern=NonNegativeDecimalPattern)
    # 调用 Field 获取 settlement_unit_rate，供后续业务分支继续处理。
    settlement_unit_rate: str = Field(pattern=NonNegativeDecimalPattern)
    # 调用 Field 获取 band_start_quantity，供后续业务分支继续处理。
    band_start_quantity: str | None = Field(default=None, pattern=NonNegativeDecimalPattern)
    # 调用 Field 获取 band_end_quantity，供后续业务分支继续处理。
    band_end_quantity: str | None = Field(default=None, pattern=NonNegativeDecimalPattern)


# 业务意图：创建企业汇率草稿的输入，生效区间用于后续发布冲突校验。
class FxVersionCreate(StrictRequest):
    """创建企业汇率草稿的输入，生效区间用于后续发布冲突校验。"""

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 from_currency，供后续业务分支继续处理。
    from_currency: str = Field(min_length=3, max_length=3)
    # 调用 Field 获取 to_currency，供后续业务分支继续处理。
    to_currency: str = Field(min_length=3, max_length=3)
    # 调用 Field 获取 rate，供后续业务分支继续处理。
    rate: str = Field(pattern=NonNegativeDecimalPattern)
    # 准备 source_type，作为当前流程的中间状态或输出数据。
    source_type: Literal["manual", "provider_statement", "finance_system"]
    # 调用 Field 获取 source_reference，供后续业务分支继续处理。
    source_reference: str | None = Field(default=None, max_length=512)
    # 准备 effective_from，作为当前流程的中间状态或输出数据。
    effective_from: AwareDatetime
    # 准备 effective_to，作为当前流程的中间状态或输出数据。
    effective_to: AwareDatetime | None = None


def _budget_input_error(code: str) -> PydanticCustomError:
    """生成可定位且随请求语言翻译的预算输入错误。"""
    # 自定义类型保留稳定业务码，HTTP 默认 422 与内部复验使用相同消息。
    return PydanticCustomError(code, get_message(code.upper(), lang=_current_language.get(None)))


# 业务意图：创建企业/部门/项目本位币预算草稿的输入。
class FinancialBudgetCreate(StrictRequest):
    """创建企业/部门/项目本位币预算草稿的输入。"""

    # 企业可由鉴权上下文补齐；显式 ID 只接受正整数，不把布尔或字符串转换成关联。
    enterprise_id: int | None = Field(default=None, gt=0, strict=True)
    # 准备 scope_type，作为当前流程的中间状态或输出数据。
    scope_type: Literal["enterprise", "department", "project"]
    # 部门 ID 的存在性由范围组合决定；传值时不允许任何隐式类型转换。
    department_id: int | None = Field(default=None, gt=0, strict=True)
    # 项目 ID 与部门 ID 互斥，正整数约束先于数据库主体查询执行。
    project_id: int | None = Field(default=None, gt=0, strict=True)
    # 准备 period_start，作为当前流程的中间状态或输出数据。
    period_start: AwareDatetime
    # 结束时间必须严格晚于开始时间，跨时区输入统一按 UTC 比较。
    period_end: AwareDatetime = Field(description="Must be strictly later than period_start, compared in UTC.")
    # 调用 Field 获取 planned_amount，供后续业务分支继续处理。
    planned_amount: str = Field(pattern=NonNegativeDecimalPattern)
    # 文本十进制保持精度；范围和六位小数可表示性由下方字段校验器保证。
    warning_ratio: str = Field(
        default="0.8",
        pattern=NonNegativeDecimalPattern,
        description="Greater than zero and at most one; exactly representable with six decimal places.",
    )

    @field_validator("period_start", "period_end", mode="before")
    @classmethod
    def validate_datetime_input(cls, value: object) -> object:
        """日期字段只接受日期文本或内部 datetime，不把 null、布尔及数字当时间戳。"""
        # JSON 数值和容器无法表达此接口要求的日期，禁止 Pydantic 时间戳隐式转换。
        if not isinstance(value, (str, datetime)):
            # 终止 validate_datetime_input 此条失败路径，将异常交给调用方决定后续处理
            raise _budget_input_error("financial_budget_datetime_invalid")
        # 数字字符串也可能被 Pydantic 当时间戳，日期文本必须具有 ISO 日期部分。
        if isinstance(value, str) and (len(value) < 10 or value[4] != "-" or value[7] != "-"):
            # 终止 validate_datetime_input 此条失败路径，将异常交给调用方决定后续处理
            raise _budget_input_error("financial_budget_datetime_invalid")
        # 将 value 交还调用方，作为 validate_datetime_input 的处理结果
        return value

    @field_validator("period_start", "period_end")
    @classmethod
    def normalize_budget_datetime(cls, value: datetime) -> datetime:
        """先统一 UTC，再确认时间可落 MySQL DATETIME 范围。"""
        # 极端时区可能使年份溢出；这仍属于输入错误，不能成为服务异常。
        try:
            # 经 db_datetime 取得 normalized，供 normalize_budget_datetime 后续步骤使用
            normalized: datetime = db_datetime(value)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except (ValueError, OverflowError) as error:
            # 终止 normalize_budget_datetime 此条失败路径，将异常交给调用方决定后续处理
            raise _budget_input_error("financial_budget_datetime_invalid") from error
        # 用 normalized.year 守住此处前置约束，不满足合法路径时立即拒绝继续
        if normalized.year < 1000:
            # 终止 normalize_budget_datetime 此条失败路径，将异常交给调用方决定后续处理
            raise _budget_input_error("financial_budget_datetime_invalid")
        # Keep the validated request unambiguous when services revalidate or serialize it.
        return as_utc(normalized)

    @field_validator("period_end")
    @classmethod
    def validate_budget_interval(cls, value: datetime, info: ValidationInfo) -> datetime:
        """把区间错误定位到结束字段，忽略已单独报错的开始字段。"""
        # 两端已经按相同 UTC 基准规范化，不能仅比较原文本或本地钟面时间。
        start = info.data.get("period_start")
        # 用 isinstance、start、datetime、value 守住此处前置约束，不满足合法路径时立即拒绝继续
        if isinstance(start, datetime) and value <= start:
            # 终止 validate_budget_interval 此条失败路径，将异常交给调用方决定后续处理
            raise _budget_input_error("financial_budget_interval_invalid")
        # 将 value 交还调用方，作为 validate_budget_interval 的处理结果
        return value

    @field_validator("warning_ratio")
    @classmethod
    def validate_warning_ratio(cls, value: str) -> str:
        """比例必须在 (0, 1] 内且可无损保存为六位小数。"""
        # Decimal 比较不经过 float；尾随零不损失精度，其他超精度输入明确拒绝。
        if not Decimal(0) < Decimal(value) <= Decimal(1):
            # 终止 validate_warning_ratio 此条失败路径，将异常交给调用方决定后续处理
            raise _budget_input_error("financial_budget_ratio_invalid")
        # 用 len、value.partition(…)[索引].rstrip、value.partition 守住此处前置约束，不满足合法路径时立即拒绝继续
        if len(value.partition(".")[2].rstrip("0")) > 6:
            # 终止 validate_warning_ratio 此条失败路径，将异常交给调用方决定后续处理
            raise _budget_input_error("financial_budget_ratio_precision")
        # 将 value 交还调用方，作为 validate_warning_ratio 的处理结果
        return value

    @model_validator(mode="after")
    def validate_scope_subject(self) -> Self:
        """所选预算范围必须且只能关联对应主体，不静默丢弃多余 ID。"""
        # 企业没有子主体，部门和项目必须各自单独指定；字段层已拒绝非法 ID。
        valid = {
            "enterprise": self.department_id is None and self.project_id is None,
            "department": self.department_id is not None and self.project_id is None,
            "project": self.department_id is None and self.project_id is not None,
        }
        # 用 valid、self.scope_type 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not valid[self.scope_type]:
            # 终止 validate_scope_subject 此条失败路径，将异常交给调用方决定后续处理
            raise _budget_input_error("financial_budget_scope_invalid")
        # 将 self 交还调用方，作为 validate_scope_subject 的处理结果
        return self


# 业务意图：成本读模型共用的审计时间与乐观版本字段。
class AuditFields(BaseModel):
    """成本读模型共用的审计时间与乐观版本字段。"""

    # 准备 created_at，作为当前流程的中间状态或输出数据。
    created_at: datetime | None = None
    # 准备 updated_at，作为当前流程的中间状态或输出数据。
    updated_at: datetime | None = None
    # 准备 version，作为当前流程的中间状态或输出数据。
    version: int | None = None


# 业务意图：供应商账户成本合同版本的公开读模型。
class CostVersionRead(AuditFields):
    """供应商账户成本合同版本的公开读模型。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 provider_account_id，作为当前流程的中间状态或输出数据。
    provider_account_id: int
    # 准备 subscription_product_version_id，作为当前流程的中间状态或输出数据。
    subscription_product_version_id: int | None = None
    # 准备 version_no，作为当前流程的中间状态或输出数据。
    version_no: int
    # 准备 cost_mode，作为当前流程的中间状态或输出数据。
    cost_mode: Literal["payg", "subscription", "zero_cost"]
    # 准备 pricing_strategy，作为当前流程的中间状态或输出数据。
    pricing_strategy: str | None = None
    # 准备 settlement_currency，作为当前流程的中间状态或输出数据。
    settlement_currency: str | None = None
    # 准备 effective_from，作为当前流程的中间状态或输出数据。
    effective_from: datetime
    # 准备 effective_to，作为当前流程的中间状态或输出数据。
    effective_to: datetime | None = None
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: Literal["draft", "active", "retired"]
    # 准备 formula_version，作为当前流程的中间状态或输出数据。
    formula_version: str
    # 准备 minimum_charge，作为当前流程的中间状态或输出数据。
    minimum_charge: str | None = None
    # 准备 subscription_fee_amount，作为当前流程的中间状态或输出数据。
    subscription_fee_amount: str | None = None
    # 准备 billing_interval，作为当前流程的中间状态或输出数据。
    billing_interval: str | None = None
    # 准备 billing_interval_count，作为当前流程的中间状态或输出数据。
    billing_interval_count: int | None = None
    # 准备 billing_cycle_anchor_at，作为当前流程的中间状态或输出数据。
    billing_cycle_anchor_at: datetime | None = None
    # 准备 billing_timezone，作为当前流程的中间状态或输出数据。
    billing_timezone: str | None = None
    # 准备 custom_billing_rrule，作为当前流程的中间状态或输出数据。
    custom_billing_rrule: str | None = None
    # 准备 recognition_method，作为当前流程的中间状态或输出数据。
    recognition_method: str | None = None
    # 准备 recognition_proration_basis，作为当前流程的中间状态或输出数据。
    recognition_proration_basis: str | None = None
    # 准备 periodic_cost_breakdown，作为当前流程的中间状态或输出数据。
    periodic_cost_breakdown: dict[str, str] | None = None
    # 准备 created_by_user_id，作为当前流程的中间状态或输出数据。
    created_by_user_id: int
    # 准备 approved_by_user_id，作为当前流程的中间状态或输出数据。
    approved_by_user_id: int | None = None


# 业务意图：维度费率行的公开读模型。
class CostRateLineRead(AuditFields):
    """维度费率行的公开读模型。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 cost_version_id，作为当前流程的中间状态或输出数据。
    cost_version_id: int
    # 准备 provider_model_id，作为当前流程的中间状态或输出数据。
    provider_model_id: int | None = None
    # 准备 service_tier，作为当前流程的中间状态或输出数据。
    service_tier: str
    # 准备 usage_dimension，作为当前流程的中间状态或输出数据。
    usage_dimension: str
    # 准备 quantity_unit，作为当前流程的中间状态或输出数据。
    quantity_unit: str
    # 准备 unit_size，作为当前流程的中间状态或输出数据。
    unit_size: str
    # 准备 settlement_unit_rate，作为当前流程的中间状态或输出数据。
    settlement_unit_rate: str
    # 准备 band_start_quantity，作为当前流程的中间状态或输出数据。
    band_start_quantity: str | None = None
    # 准备 band_end_quantity，作为当前流程的中间状态或输出数据。
    band_end_quantity: str | None = None


# 业务意图：企业汇率版本的公开读模型。
class FxVersionRead(AuditFields):
    """企业汇率版本的公开读模型。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 version_no，作为当前流程的中间状态或输出数据。
    version_no: int
    # 准备 from_currency，作为当前流程的中间状态或输出数据。
    from_currency: str
    # 准备 to_currency，作为当前流程的中间状态或输出数据。
    to_currency: str
    # 准备 rate，作为当前流程的中间状态或输出数据。
    rate: str
    # 准备 source_type，作为当前流程的中间状态或输出数据。
    source_type: str
    # 准备 source_reference，作为当前流程的中间状态或输出数据。
    source_reference: str | None = None
    # 准备 effective_from，作为当前流程的中间状态或输出数据。
    effective_from: datetime
    # 准备 effective_to，作为当前流程的中间状态或输出数据。
    effective_to: datetime | None = None
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: Literal["draft", "published", "retired"]
    # 准备 created_by_user_id，作为当前流程的中间状态或输出数据。
    created_by_user_id: int


# 业务意图：订阅计费周期及其关账控制水位的公开读模型。
class SubscriptionCycleRead(AuditFields):
    """订阅计费周期及其关账控制水位的公开读模型。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 provider_account_id，作为当前流程的中间状态或输出数据。
    provider_account_id: int
    # 准备 cost_version_id，作为当前流程的中间状态或输出数据。
    cost_version_id: int
    # 准备 cycle_no，作为当前流程的中间状态或输出数据。
    cycle_no: int
    # 准备 period_start，作为当前流程的中间状态或输出数据。
    period_start: datetime
    # 准备 period_end，作为当前流程的中间状态或输出数据。
    period_end: datetime
    # 准备 original_fee_amount，作为当前流程的中间状态或输出数据。
    original_fee_amount: str
    # 准备 original_fee_currency，作为当前流程的中间状态或输出数据。
    original_fee_currency: str
    # 准备 fx_rate_version_id，作为当前流程的中间状态或输出数据。
    fx_rate_version_id: int | None = None
    # 准备 fx_rate_to_base，作为当前流程的中间状态或输出数据。
    fx_rate_to_base: str
    # 准备 base_currency，作为当前流程的中间状态或输出数据。
    base_currency: str
    # 准备 base_fee_amount，作为当前流程的中间状态或输出数据。
    base_fee_amount: str
    # 准备 total_usage_quota_eq，作为当前流程的中间状态或输出数据。
    total_usage_quota_eq: str
    # 准备 allocated_base_cost，作为当前流程的中间状态或输出数据。
    allocated_base_cost: str
    # 准备 idle_base_cost，作为当前流程的中间状态或输出数据。
    idle_base_cost: str
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: Literal["open", "ready", "closing", "closed", "failed"]
    # 准备 late_arrival_grace_until，作为当前流程的中间状态或输出数据。
    late_arrival_grace_until: datetime
    # 准备 close_usage_cutoff_id，作为当前流程的中间状态或输出数据。
    close_usage_cutoff_id: int | None = None
    # 准备 close_cursor_usage_record_id，作为当前流程的中间状态或输出数据。
    close_cursor_usage_record_id: int | None = None
    # 准备 unresolved_attempt_count_at_close，作为当前流程的中间状态或输出数据。
    unresolved_attempt_count_at_close: int
    # 准备 allocation_formula_version，作为当前流程的中间状态或输出数据。
    allocation_formula_version: str
    # 准备 rounding_mode，作为当前流程的中间状态或输出数据。
    rounding_mode: str
    # 准备 rounding_scale，作为当前流程的中间状态或输出数据。
    rounding_scale: int
    # 准备 closed_at，作为当前流程的中间状态或输出数据。
    closed_at: datetime | None = None
    # 准备 closed_by_user_id，作为当前流程的中间状态或输出数据。
    closed_by_user_id: int | None = None


# 业务意图：账期内确认子期间及分摊状态的公开读模型。
class SubscriptionCostPeriodRead(AuditFields):
    """账期内确认子期间及分摊状态的公开读模型。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 subscription_cycle_id，作为当前流程的中间状态或输出数据。
    subscription_cycle_id: int
    # 准备 period_no，作为当前流程的中间状态或输出数据。
    period_no: int
    # 准备 cost_version_id，作为当前流程的中间状态或输出数据。
    cost_version_id: int
    # 准备 period_start，作为当前流程的中间状态或输出数据。
    period_start: datetime
    # 准备 period_end，作为当前流程的中间状态或输出数据。
    period_end: datetime
    # 准备 recognition_settlement_amount，作为当前流程的中间状态或输出数据。
    recognition_settlement_amount: str
    # 准备 settlement_currency，作为当前流程的中间状态或输出数据。
    settlement_currency: str
    # 准备 recognition_base_amount，作为当前流程的中间状态或输出数据。
    recognition_base_amount: str
    # 准备 total_usage_quota_eq，作为当前流程的中间状态或输出数据。
    total_usage_quota_eq: str
    # 准备 allocated_base_cost，作为当前流程的中间状态或输出数据。
    allocated_base_cost: str
    # 准备 idle_base_cost，作为当前流程的中间状态或输出数据。
    idle_base_cost: str
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: str
    # 准备 late_arrival_grace_until，作为当前流程的中间状态或输出数据。
    late_arrival_grace_until: datetime
    # 准备 close_usage_cutoff_id，作为当前流程的中间状态或输出数据。
    close_usage_cutoff_id: int | None = None
    # 准备 close_cursor_usage_record_id，作为当前流程的中间状态或输出数据。
    close_cursor_usage_record_id: int | None = None
    # 准备 unresolved_attempt_count_at_close，作为当前流程的中间状态或输出数据。
    unresolved_attempt_count_at_close: int
    # 准备 closed_at，作为当前流程的中间状态或输出数据。
    closed_at: datetime | None = None


# 业务意图：不可变成本分录及其汇率/确认依据的公开读模型。
class UsageCostEntryRead(AuditFields):
    """不可变成本分录及其汇率/确认依据的公开读模型。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 entry_id，作为当前流程的中间状态或输出数据。
    entry_id: str
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 usage_record_id，作为当前流程的中间状态或输出数据。
    usage_record_id: int | None = None
    # 准备 provider_account_id，作为当前流程的中间状态或输出数据。
    provider_account_id: int
    # 准备 cost_version_id，作为当前流程的中间状态或输出数据。
    cost_version_id: int | None = None
    # 准备 subscription_cycle_id，作为当前流程的中间状态或输出数据。
    subscription_cycle_id: int | None = None
    # 准备 subscription_cost_period_id，作为当前流程的中间状态或输出数据。
    subscription_cost_period_id: int | None = None
    # 准备 entry_type，作为当前流程的中间状态或输出数据。
    entry_type: str
    # 准备 direction，作为当前流程的中间状态或输出数据。
    direction: Literal["debit", "credit"]
    # 准备 quota_eq_amount，作为当前流程的中间状态或输出数据。
    quota_eq_amount: str | None = None
    # 准备 settlement_amount，作为当前流程的中间状态或输出数据。
    settlement_amount: str
    # 准备 settlement_currency，作为当前流程的中间状态或输出数据。
    settlement_currency: str
    # 准备 fx_rate_to_base，作为当前流程的中间状态或输出数据。
    fx_rate_to_base: str
    # 准备 base_amount，作为当前流程的中间状态或输出数据。
    base_amount: str
    # 准备 base_currency，作为当前流程的中间状态或输出数据。
    base_currency: str
    # 准备 recognition_basis，作为当前流程的中间状态或输出数据。
    recognition_basis: str
    # 准备 reason_code，作为当前流程的中间状态或输出数据。
    reason_code: str | None = None
    # 准备 approved_by_user_id，作为当前流程的中间状态或输出数据。
    approved_by_user_id: int | None = None
    # 准备 occurred_at，作为当前流程的中间状态或输出数据。
    occurred_at: datetime


# 业务意图：上游供应商账单明细与证据质量的公开读模型。
class ProviderStatementItemRead(AuditFields):
    """上游供应商账单明细与证据质量的公开读模型。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 batch_id，作为当前流程的中间状态或输出数据。
    batch_id: int
    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id: int
    # 准备 account_id，作为当前流程的中间状态或输出数据。
    account_id: int
    # 准备 external_id，作为当前流程的中间状态或输出数据。
    external_id: str
    # 准备 item_kind，作为当前流程的中间状态或输出数据。
    item_kind: Literal["usage", "charge", "refund", "adjustment", "balance_observation"]
    # 准备 period_start，作为当前流程的中间状态或输出数据。
    period_start: datetime
    # 准备 period_end，作为当前流程的中间状态或输出数据。
    period_end: datetime
    # 准备 input_tokens，作为当前流程的中间状态或输出数据。
    input_tokens: int | None = None
    # 准备 output_tokens，作为当前流程的中间状态或输出数据。
    output_tokens: int | None = None
    # 准备 cache_read_tokens，作为当前流程的中间状态或输出数据。
    cache_read_tokens: int | None = None
    # 准备 cache_creation_tokens，作为当前流程的中间状态或输出数据。
    cache_creation_tokens: int | None = None
    # 准备 reasoning_tokens，作为当前流程的中间状态或输出数据。
    reasoning_tokens: int | None = None
    # 准备 upstream_amount，作为当前流程的中间状态或输出数据。
    upstream_amount: str | None = None
    # 准备 currency，作为当前流程的中间状态或输出数据。
    currency: str | None = None
    # 准备 source，作为当前流程的中间状态或输出数据。
    source: str
    # 准备 source_reference，作为当前流程的中间状态或输出数据。
    source_reference: str | None = None
    # 准备 evidence_quality，作为当前流程的中间状态或输出数据。
    evidence_quality: Literal["exact", "estimated", "pending", "unknown"]
    # 准备 observed_at，作为当前流程的中间状态或输出数据。
    observed_at: datetime
    # 准备 confirmed_at，作为当前流程的中间状态或输出数据。
    confirmed_at: datetime | None = None
    # 准备 ingested_at，作为当前流程的中间状态或输出数据。
    ingested_at: datetime


# 业务意图：账单原始证据录入，与后续匹配结果使用不同的请求契约。
class ProviderStatementItemCreate(StrictRequest):
    """账单原始证据录入，与后续匹配结果使用不同的请求契约。"""

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 batch_id，供后续业务分支继续处理。
    batch_id: int = Field(gt=0)
    # 调用 Field 获取 provider_id，供后续业务分支继续处理。
    provider_id: int = Field(gt=0)
    # 调用 Field 获取 account_id，供后续业务分支继续处理。
    account_id: int = Field(gt=0)
    # 调用 Field 获取 external_id，供后续业务分支继续处理。
    external_id: str = Field(min_length=1, max_length=255)
    # 准备 item_kind，作为当前流程的中间状态或输出数据。
    item_kind: Literal["usage", "charge", "refund", "adjustment", "balance_observation"]
    # 准备 period_start，作为当前流程的中间状态或输出数据。
    period_start: AwareDatetime
    # 准备 period_end，作为当前流程的中间状态或输出数据。
    period_end: AwareDatetime
    # 准备 upstream_usage，作为当前流程的中间状态或输出数据。
    upstream_usage: dict | None = None
    # 调用 Field 获取 input_tokens，供后续业务分支继续处理。
    input_tokens: int | None = Field(default=None, ge=0)
    # 调用 Field 获取 output_tokens，供后续业务分支继续处理。
    output_tokens: int | None = Field(default=None, ge=0)
    # 调用 Field 获取 cache_read_tokens，供后续业务分支继续处理。
    cache_read_tokens: int | None = Field(default=None, ge=0)
    # 调用 Field 获取 cache_creation_tokens，供后续业务分支继续处理。
    cache_creation_tokens: int | None = Field(default=None, ge=0)
    # 调用 Field 获取 reasoning_tokens，供后续业务分支继续处理。
    reasoning_tokens: int | None = Field(default=None, ge=0)
    # 调用 Field 获取 upstream_amount，供后续业务分支继续处理。
    upstream_amount: str | None = Field(default=None, pattern=r"^-?\d{1,18}(?:\.\d{1,12})?$")
    # 调用 Field 获取 currency，供后续业务分支继续处理。
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    # 调用 Field 获取 source，供后续业务分支继续处理。
    source: str = Field(min_length=1, max_length=32)
    # 调用 Field 获取 source_reference，供后续业务分支继续处理。
    source_reference: str | None = Field(default=None, max_length=512)
    # 调用 Field 获取 raw_hash，供后续业务分支继续处理。
    raw_hash: str = Field(min_length=1, max_length=128)
    # 准备 payload_redacted，作为当前流程的中间状态或输出数据。
    payload_redacted: dict | None = None
    # 准备 amount_basis，作为当前流程的中间状态或输出数据。
    amount_basis: Literal["official_bill", "quota_valuation", "display_only"] | None = None
    # 准备 evidence_quality，作为当前流程的中间状态或输出数据。
    evidence_quality: Literal["exact", "estimated", "pending", "unknown"] = "pending"
    # 准备 observed_at，作为当前流程的中间状态或输出数据。
    observed_at: AwareDatetime
    # 准备 confirmed_at，作为当前流程的中间状态或输出数据。
    confirmed_at: AwareDatetime | None = None


# 业务意图：对账批次生命周期与处理计数的公开读模型。
class ReconciliationBatchRead(AuditFields):
    """对账批次生命周期与处理计数的公开读模型。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 batch_key，作为当前流程的中间状态或输出数据。
    batch_key: str
    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id: int
    # 准备 account_id，作为当前流程的中间状态或输出数据。
    account_id: int
    # 准备 source，作为当前流程的中间状态或输出数据。
    source: str
    # 准备 source_reference，作为当前流程的中间状态或输出数据。
    source_reference: str | None = None
    # 准备 input_watermark，作为当前流程的中间状态或输出数据。
    input_watermark: str
    # 准备 output_watermark，作为当前流程的中间状态或输出数据。
    output_watermark: str | None = None
    # 准备 matcher_rule_version，作为当前流程的中间状态或输出数据。
    matcher_rule_version: str
    # 准备 period_start，作为当前流程的中间状态或输出数据。
    period_start: datetime
    # 准备 period_end，作为当前流程的中间状态或输出数据。
    period_end: datetime
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: Literal["pending", "running", "completed", "failed", "cancelled"]
    # 准备 input_record_count，作为当前流程的中间状态或输出数据。
    input_record_count: int
    # 准备 matched_record_count，作为当前流程的中间状态或输出数据。
    matched_record_count: int
    # 准备 adjustment_record_count，作为当前流程的中间状态或输出数据。
    adjustment_record_count: int
    # 准备 started_at，作为当前流程的中间状态或输出数据。
    started_at: datetime
    # 准备 completed_at，作为当前流程的中间状态或输出数据。
    completed_at: datetime | None = None
    # 准备 last_error_code，作为当前流程的中间状态或输出数据。
    last_error_code: str | None = None


# 业务意图：以原始账单的完整周期对账；金额与分录范围只能由服务端计算。
class StatementSettlementCreate(StrictRequest):
    """以原始账单的完整周期对账；金额与分录范围只能由服务端计算。"""

    # 调用 Field 获取 statement_item_id，供后续业务分支继续处理。
    statement_item_id: int = Field(gt=0)
    # 准备 difference_type，作为当前流程的中间状态或输出数据。
    difference_type: Literal["payg_statement", "subscription_fixed_fee", "fx"]
    # 调用 Field 获取 subscription_cycle_id，供后续业务分支继续处理。
    subscription_cycle_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 base_rounding_scale，供后续业务分支继续处理。
    base_rounding_scale: int = Field(default=12, ge=0, le=12)
    # 调用 Field 获取 fx_rate_version_id，供后续业务分支继续处理。
    fx_rate_version_id: int | None = Field(default=None, gt=0)
    # 准备 fx_effective_at，作为当前流程的中间状态或输出数据。
    fx_effective_at: AwareDatetime | None = None
    # 调用 Field 获取 expected_plan_hash，供后续业务分支继续处理。
    expected_plan_hash: str | None = Field(default=None, min_length=64, max_length=64)


# 业务意图：账单控制总额、精度、汇率和每条分录的可审阅分配结果。
class StatementSettlementPreviewRead(BaseModel):
    """账单控制总额、精度、汇率和每条分录的可审阅分配结果。"""

    # 准备 formula_version，作为当前流程的中间状态或输出数据。
    formula_version: str
    # 准备 statement_item_id，作为当前流程的中间状态或输出数据。
    statement_item_id: int
    # 准备 statement_hash，作为当前流程的中间状态或输出数据。
    statement_hash: str
    # 准备 source_reference，作为当前流程的中间状态或输出数据。
    source_reference: str
    # 准备 subscription_cycle_id，作为当前流程的中间状态或输出数据。
    subscription_cycle_id: int | None
    # 准备 difference_type，作为当前流程的中间状态或输出数据。
    difference_type: str
    # 准备 base_rounding_scale，作为当前流程的中间状态或输出数据。
    base_rounding_scale: int
    # 准备 settlement_currency，作为当前流程的中间状态或输出数据。
    settlement_currency: str
    # 准备 base_currency，作为当前流程的中间状态或输出数据。
    base_currency: str
    # 准备 fx_rate，作为当前流程的中间状态或输出数据。
    fx_rate: str
    # 准备 fx_rate_version_id，作为当前流程的中间状态或输出数据。
    fx_rate_version_id: int | None
    # 准备 fx_effective_at，作为当前流程的中间状态或输出数据。
    fx_effective_at: str
    # 准备 original_settlement，作为当前流程的中间状态或输出数据。
    original_settlement: str
    # 准备 original_base，作为当前流程的中间状态或输出数据。
    original_base: str
    # 准备 confirmed_settlement，作为当前流程的中间状态或输出数据。
    confirmed_settlement: str
    # 准备 confirmed_base，作为当前流程的中间状态或输出数据。
    confirmed_base: str
    # 准备 settlement_difference，作为当前流程的中间状态或输出数据。
    settlement_difference: str
    # 准备 base_currency_difference，作为当前流程的中间状态或输出数据。
    base_currency_difference: str
    # 准备 rounding_difference_base，作为当前流程的中间状态或输出数据。
    rounding_difference_base: str
    # 准备 price_difference_base，作为当前流程的中间状态或输出数据。
    price_difference_base: str
    # 准备 fx_difference_base，作为当前流程的中间状态或输出数据。
    fx_difference_base: str
    # 准备 remaining_base_difference，作为当前流程的中间状态或输出数据。
    remaining_base_difference: str
    # 准备 line_count，作为当前流程的中间状态或输出数据。
    line_count: int
    # 准备 lines，作为当前流程的中间状态或输出数据。
    lines: list[dict]
    # 准备 plan_hash，作为当前流程的中间状态或输出数据。
    plan_hash: str


# 业务意图：创建带明确差异分类与证据快照的对账匹配输入。
class ReconciliationMatchCreate(StrictRequest):
    """创建带明确差异分类与证据快照的对账匹配输入。"""

    # 调用 Field 获取 match_key，供后续业务分支继续处理。
    match_key: str | None = Field(default=None, max_length=128)
    # 调用 Field 获取 statement_item_id，供后续业务分支继续处理。
    statement_item_id: int = Field(gt=0)
    # 调用 Field 获取 usage_record_id，供后续业务分支继续处理。
    usage_record_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 usage_cost_entry_id，供后续业务分支继续处理。
    usage_cost_entry_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 supersedes_match_id，供后续业务分支继续处理。
    supersedes_match_id: int | None = Field(default=None, gt=0)
    # 准备 match_quality，作为当前流程的中间状态或输出数据。
    match_quality: Literal["exact", "estimated", "pending", "unknown"] = "exact"
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: Literal["proposed", "confirmed", "rejected", "superseded"] = "proposed"
    # 准备 allocation_scope，作为当前流程的中间状态或输出数据。
    allocation_scope: Literal["request", "account", "period"] = "request"
    # 调用 Field 获取 matched_tokens，供后续业务分支继续处理。
    matched_tokens: int | None = Field(default=None, ge=0)
    # 调用 Field 获取 matched_amount，供后续业务分支继续处理。
    matched_amount: str | None = Field(default=None, pattern=DecimalPattern)
    # 调用 Field 获取 discrepancy，供后续业务分支继续处理。
    discrepancy: str | None = Field(default=None, pattern=DecimalPattern)
    # 调用 Field 获取 currency，供后续业务分支继续处理。
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    # 准备 difference_type，作为当前流程的中间状态或输出数据。
    difference_type: Literal["payg_statement", "subscription_fixed_fee", "fx", "unallocated", "other"]
    # 调用 Field 获取 note，供后续业务分支继续处理。
    note: str | None = Field(default=None, max_length=512)
    # 调用 Field 获取 base_currency_difference，供后续业务分支继续处理。
    base_currency_difference: str | None = Field(default=None, pattern=DecimalPattern)
    # 调用 Field 获取 evidence_snapshot，供后续业务分支继续处理。
    evidence_snapshot: dict = Field(default_factory=dict)


# 业务意图：账单与用量/分录匹配结果及差异证据的公开读模型。
class ReconciliationMatchRead(AuditFields):
    """账单与用量/分录匹配结果及差异证据的公开读模型。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 batch_id，作为当前流程的中间状态或输出数据。
    batch_id: int
    # 准备 match_key，作为当前流程的中间状态或输出数据。
    match_key: str
    # 准备 statement_item_id，作为当前流程的中间状态或输出数据。
    statement_item_id: int
    # 准备 usage_record_id，作为当前流程的中间状态或输出数据。
    usage_record_id: int | None = None
    # 准备 usage_cost_entry_id，作为当前流程的中间状态或输出数据。
    usage_cost_entry_id: int | None = None
    # 准备 supersedes_match_id，作为当前流程的中间状态或输出数据。
    supersedes_match_id: int | None = None
    # 准备 matcher_rule_version，作为当前流程的中间状态或输出数据。
    matcher_rule_version: str
    # 准备 match_quality，作为当前流程的中间状态或输出数据。
    match_quality: Literal["exact", "estimated", "pending", "unknown"]
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: Literal["proposed", "confirmed", "rejected", "superseded"]
    # 准备 allocation_scope，作为当前流程的中间状态或输出数据。
    allocation_scope: Literal["request", "account", "period"]
    # 准备 matched_tokens，作为当前流程的中间状态或输出数据。
    matched_tokens: int | None = None
    # 准备 matched_amount，作为当前流程的中间状态或输出数据。
    matched_amount: str | None = None
    # 准备 discrepancy，作为当前流程的中间状态或输出数据。
    discrepancy: str | None = None
    # 准备 currency，作为当前流程的中间状态或输出数据。
    currency: str | None = None
    # 准备 base_currency_difference，作为当前流程的中间状态或输出数据。
    base_currency_difference: str | None = None
    # 准备 base_currency，作为当前流程的中间状态或输出数据。
    base_currency: str | None = None
    # 准备 difference_type，作为当前流程的中间状态或输出数据。
    difference_type: Literal["payg_statement", "subscription_fixed_fee", "fx", "unallocated", "other"]
    # 准备 note，作为当前流程的中间状态或输出数据。
    note: str | None = None
    # 准备 evidence_snapshot，作为当前流程的中间状态或输出数据。
    evidence_snapshot: dict
    # 准备 matched_at，作为当前流程的中间状态或输出数据。
    matched_at: datetime


# 业务意图：预算期间、范围和审批状态的公开读模型。
class BudgetWarningSource(BaseModel):
    """Resolve a historically ambiguous threshold without changing the plan or ledger."""

    source: Literal["budget", "template"]


class FinancialBudgetRead(AuditFields):
    """预算期间、范围和审批状态的公开读模型。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 scope_type，作为当前流程的中间状态或输出数据。
    scope_type: Literal["enterprise", "department", "project"]
    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str
    # 准备 department_id，作为当前流程的中间状态或输出数据。
    department_id: int | None = None
    # 准备 project_id，作为当前流程的中间状态或输出数据。
    project_id: int | None = None
    # 准备 period_start，作为当前流程的中间状态或输出数据。
    period_start: datetime
    # 准备 period_end，作为当前流程的中间状态或输出数据。
    period_end: datetime
    # 准备 base_currency，作为当前流程的中间状态或输出数据。
    base_currency: str
    # 准备 planned_amount，作为当前流程的中间状态或输出数据。
    planned_amount: str
    # 准备 warning_ratio，作为当前流程的中间状态或输出数据。
    warning_ratio: str
    warning_source: Literal["zero", "template", "budget", "unconfirmed"] | None = None
    effective_warnings: list[dict] = Field(default_factory=list)
    status: Literal["draft", "active", "closed"]
    # 准备 created_by_user_id，作为当前流程的中间状态或输出数据。
    created_by_user_id: int
    # 准备 approved_by_user_id，作为当前流程的中间状态或输出数据。
    approved_by_user_id: int | None = None


# 业务意图：从不可变成本分录净值聚合出的看板总览。
class CostOverviewRead(BaseModel):
    """从不可变成本分录净值聚合出的看板总览。"""

    # 准备 debit_base_cost，作为当前流程的中间状态或输出数据。
    debit_base_cost: str
    # 准备 credit_base_cost，作为当前流程的中间状态或输出数据。
    credit_base_cost: str
    # 准备 recognized_base_cost，作为当前流程的中间状态或输出数据。
    recognized_base_cost: str
    # 准备 source，作为当前流程的中间状态或输出数据。
    source: Literal["usage_cost_entries_net"]


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "ApiEnvelope",
    "CostOverviewRead",
    "CostRateLineCreate",
    "CostRateLineRead",
    "CostVersionCreate",
    "CostVersionRead",
    "FinancialBudgetCreate",
    "FinancialBudgetRead",
    "FxVersionCreate",
    "FxVersionRead",
    "PageData",
    "ProviderStatementItemCreate",
    "ProviderStatementItemRead",
    "ReconciliationBatchRead",
    "ReconciliationMatchCreate",
    "ReconciliationMatchRead",
    "SubscriptionCostPeriodRead",
    "SubscriptionCycleRead",
    "UsageCostEntryRead",
]
