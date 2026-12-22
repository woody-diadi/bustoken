"""HTTP schemas for database-backed QUOTA-EQ valuation settings."""

# 模块说明：实现 valuation_schemas 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime 依赖，使 valuation_schemas 使用标准接口完成其职责
from datetime import datetime

# 装配 Annotated, Literal 依赖，使 valuation_schemas 使用标准接口完成其职责
from typing import Annotated, Literal

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, ConfigDict, Field

# 复用共享边界 app.domains.accounting.rate_schemas，避免在本模块复制其规则
from app.domains.accounting.rate_schemas import ApiEnvelope, AuditFields


# 准备 DecimalText，作为当前流程的中间状态或输出数据。
DecimalText = Annotated[str, Field(pattern=r"^\d+(?:\.\d+)?$")]


# 业务意图：定义类型 StrictRequest 相关的领域状态、数据契约或服务边界。
class StrictRequest(BaseModel):
    # 配置写接口拒绝未知字段，防止客户端绕过显式契约传入额外状态。
    """定义类型 StrictRequest 相关的领域状态、数据契约或服务边界。"""

    # 调用 ConfigDict 获取 model_config，供后续业务分支继续处理。
    model_config = ConfigDict(extra="forbid")


# 业务意图：定义类型 ValuationPolicyWrite 相关的领域状态、数据契约或服务边界。
class ValuationPolicyWrite(StrictRequest):
    # 基准币种只接受部署支持的两个 ISO 代码。
    """定义类型 ValuationPolicyWrite 相关的领域状态、数据契约或服务边界。"""

    # 准备 quota_eq_currency，作为当前流程的中间状态或输出数据。
    quota_eq_currency: Literal["CNY", "USD"]


# 业务意图：定义类型 ConversionRateCreate 相关的领域状态、数据契约或服务边界。
class ConversionRateCreate(StrictRequest):
    # 汇率金额按十进制文本接收，生效时间和来源引用由服务层固化。
    """定义类型 ConversionRateCreate 相关的领域状态、数据契约或服务边界。"""

    # 准备 source_currency，作为当前流程的中间状态或输出数据。
    source_currency: Literal["CNY", "USD"]
    # 准备 rate，作为当前流程的中间状态或输出数据。
    rate: DecimalText
    # 准备 effective_from，作为当前流程的中间状态或输出数据。
    effective_from: datetime
    # 调用 Field 获取 source_reference，供后续业务分支继续处理。
    source_reference: str | None = Field(default=None, max_length=512)


# 业务意图：定义类型 ValuationPolicyRead 相关的领域状态、数据契约或服务边界。
class ValuationPolicyRead(AuditFields):
    # 读模型暴露锁定信息，帮助管理员判断基准是否还能变更。
    """定义类型 ValuationPolicyRead 相关的领域状态、数据契约或服务边界。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 quota_eq_currency，作为当前流程的中间状态或输出数据。
    quota_eq_currency: Literal["CNY", "USD"]
    # 准备 locked_at，作为当前流程的中间状态或输出数据。
    locked_at: datetime | None = None
    # 准备 locked_reason，作为当前流程的中间状态或输出数据。
    locked_reason: str | None = None
    # 准备 updated_by_user_id，作为当前流程的中间状态或输出数据。
    updated_by_user_id: int | None = None


# 业务意图：定义类型 ConversionRateRead 相关的领域状态、数据契约或服务边界。
class ConversionRateRead(AuditFields):
    # 版本、区间和 checksum 一并返回，便于复核实际命中的转换证据。
    """定义类型 ConversionRateRead 相关的领域状态、数据契约或服务边界。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 source_currency，作为当前流程的中间状态或输出数据。
    source_currency: Literal["CNY", "USD"]
    # 准备 quota_eq_currency，作为当前流程的中间状态或输出数据。
    quota_eq_currency: Literal["CNY", "USD"]
    # 准备 version_no，作为当前流程的中间状态或输出数据。
    version_no: int
    # 准备 rate，作为当前流程的中间状态或输出数据。
    rate: str
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: Literal["published", "retired"]
    # 准备 effective_from，作为当前流程的中间状态或输出数据。
    effective_from: datetime
    # 准备 effective_to，作为当前流程的中间状态或输出数据。
    effective_to: datetime | None = None
    # 准备 source_reference，作为当前流程的中间状态或输出数据。
    source_reference: str | None = None
    # 准备 checksum，作为当前流程的中间状态或输出数据。
    checksum: str
    # 准备 created_by_user_id，作为当前流程的中间状态或输出数据。
    created_by_user_id: int


# 业务意图：定义类型 ValuationSettingsRead 相关的领域状态、数据契约或服务边界。
class ValuationSettingsRead(BaseModel):
    # same_currency_rate 是不落库的恒等映射，跨币种 rates 则来自数据库。
    """定义类型 ValuationSettingsRead 相关的领域状态、数据契约或服务边界。"""

    # 准备 policy，作为当前流程的中间状态或输出数据。
    policy: ValuationPolicyRead | None = None
    # 准备 rates，作为当前流程的中间状态或输出数据。
    rates: list[ConversionRateRead]
    # 准备 same_currency_rate，作为当前流程的中间状态或输出数据。
    same_currency_rate: Literal["1"] = "1"


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "ApiEnvelope",
    "ConversionRateCreate",
    "ConversionRateRead",
    "ValuationPolicyRead",
    "ValuationPolicyWrite",
    "ValuationSettingsRead",
]
