"""Explicit OpenAPI schemas for canonical pricing administration."""

# 模块说明：实现 rate_schemas 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime 依赖，使 rate_schemas 使用标准接口完成其职责
from datetime import datetime

# 装配 Annotated, Literal, TypeVar 依赖，使 rate_schemas 使用标准接口完成其职责
from typing import Annotated, Literal, TypeVar

# HTTP instants carry offsets; persistence normalizes validated values separately.
from pydantic import BaseModel, ConfigDict, Field


# 调用 TypeVar 获取 T，供后续业务分支继续处理。
T = TypeVar("T")
# 对外金额统一按字符串传输，避免 JSON 浮点数破坏 Decimal 精度。
DecimalString = str


# 业务意图：定义类型 StrictRequest 相关的领域状态、数据契约或服务边界。
class StrictRequest(BaseModel):
    # 管理写接口拒绝未知字段，防止客户端误拼字段被静默忽略。
    """定义类型 StrictRequest 相关的领域状态、数据契约或服务边界。"""

    # 调用 ConfigDict 获取 model_config，供后续业务分支继续处理。
    model_config = ConfigDict(extra="forbid")


# 业务意图：定义类型 ApiEnvelope 相关的领域状态、数据契约或服务边界。
class ApiEnvelope[T](BaseModel):
    # 所有管理接口复用同一响应外壳，便于请求追踪和错误码处理。
    """定义类型 ApiEnvelope 相关的领域状态、数据契约或服务边界。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code: int
    # 准备 message，作为当前流程的中间状态或输出数据。
    message: str
    # 准备 data，作为当前流程的中间状态或输出数据。
    data: T
    # 准备 request_id，作为当前流程的中间状态或输出数据。
    request_id: str


# 业务意图：定义类型 PageData 相关的领域状态、数据契约或服务边界。
class PageData[T](BaseModel):
    # 分页响应同时携带当前页参数和总数，避免客户端自行推断。
    """定义类型 PageData 相关的领域状态、数据契约或服务边界。"""

    # 准备 items，作为当前流程的中间状态或输出数据。
    items: list[T]
    # 准备 page，作为当前流程的中间状态或输出数据。
    page: int
    # 准备 per_page，作为当前流程的中间状态或输出数据。
    per_page: int
    # 准备 total，作为当前流程的中间状态或输出数据。
    total: int


# 业务意图：定义类型 ModelCollectionCreate 相关的领域状态、数据契约或服务边界。
class RateCatalogCreate(StrictRequest):
    # enterprise_id 可省略以使用当前用户上下文，但显式值必须为正整数。
    """定义类型 RateCatalogCreate 相关的领域状态、数据契约或服务边界。"""

    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: Annotated[int, Field(strict=True, gt=0)] | None = None
    # 目录名称供操作界面展示，业务归属和版本由服务端分配。
    name: str = Field(default="Model original prices", min_length=1, max_length=128)


# 业务意图：Read-only projection of the database-backed valuation settings.
class QuotaEqSettingsRead(BaseModel):
    """Read-only projection of the database-backed valuation settings."""

    # 设置是只读投影，静态汇率以字符串保留精度。
    quota_eq_currency: Literal["CNY", "USD"]
    # 准备 static_rates，作为当前流程的中间状态或输出数据。
    static_rates: dict[str, str]


# 业务意图：定义类型 CatalogRateCreate 相关的领域状态、数据契约或服务边界。


# 业务意图：定义类型 CollectionAliasCreate 相关的领域状态、数据契约或服务边界。
class AuditFields(BaseModel):
    # 读模型统一暴露审计字段，写模型不允许调用方伪造这些值。
    """定义类型 AuditFields 相关的领域状态、数据契约或服务边界。"""

    # 准备 created_at，作为当前流程的中间状态或输出数据。
    created_at: datetime | None = None
    # 准备 updated_at，作为当前流程的中间状态或输出数据。
    updated_at: datetime | None = None
    # 准备 version，作为当前流程的中间状态或输出数据。
    version: int | None = None


# 业务意图：定义类型 ModelCollectionRead 相关的领域状态、数据契约或服务边界。
class RateCatalogRead(AuditFields):
    # 目录读模型包含版本和校验和，支持历史快照复核。
    """定义类型 RateCatalogRead 相关的领域状态、数据契约或服务边界。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 catalog_code，作为当前流程的中间状态或输出数据。
    catalog_code: str
    # 草稿保留复制来源版本，发布时据此拒绝过期草稿覆盖新目录。
    base_catalog_id: int | None = None
    # 准备 quota_eq_currency，作为当前流程的中间状态或输出数据。
    quota_eq_currency: Literal["CNY", "USD"]
    # 准备 version_no，作为当前流程的中间状态或输出数据。
    version_no: int
    # 准备 name，作为当前流程的中间状态或输出数据。
    name: str
    # 准备 source_type，作为当前流程的中间状态或输出数据。
    source_type: Literal["official", "internal_standard", "mixed"]
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: Literal["draft", "published", "retired"]
    # 准备 effective_from，作为当前流程的中间状态或输出数据。
    effective_from: datetime
    # 准备 effective_to，作为当前流程的中间状态或输出数据。
    effective_to: datetime | None = None
    # 准备 checksum，作为当前流程的中间状态或输出数据。
    checksum: str | None = None
    # 准备 published_by_user_id，作为当前流程的中间状态或输出数据。
    published_by_user_id: int | None = None
    # 准备 published_at，作为当前流程的中间状态或输出数据。
    published_at: datetime | None = None


# 业务意图：定义类型 CatalogRateRead 相关的领域状态、数据契约或服务边界。
class CatalogRateRead(AuditFields):
    # 读接口完整返回费率来源和换算证据，但金额仍保持字符串精度。
    """定义类型 CatalogRateRead 相关的领域状态、数据契约或服务边界。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 catalog_id，作为当前流程的中间状态或输出数据。
    catalog_id: int
    # 准备 collection_id，作为当前流程的中间状态或输出数据。
    # 同时返回稳定模型身份与可读 code，页面编辑无需让用户查数据库 ID。
    model_code: str
    # 固定 collection_id 的字段类型边界，供构造与后续校验保持一致
    collection_id: int
    # 准备 service_tier，作为当前流程的中间状态或输出数据。
    service_tier: str
    # 准备 usage_dimension，作为当前流程的中间状态或输出数据。
    usage_dimension: str
    # 准备 quantity_unit，作为当前流程的中间状态或输出数据。
    quantity_unit: Literal["token", "request", "image", "second"]
    # 准备 unit_size，作为当前流程的中间状态或输出数据。
    unit_size: DecimalString
    # 金额仍为模型原币种价格，QUOTA-EQ 换算在准入时统一冻结。
    price_amount: DecimalString
    # 固定 currency 的字段类型边界，供构造与后续校验保持一致
    currency: Literal["CNY", "USD"]


# 业务意图：定义类型 CollectionAliasRead 相关的领域状态、数据契约或服务边界。
# Public schemas for enterprise catalog read/write.
__all__ = [
    "ApiEnvelope",
    "CatalogRateRead",
    "PageData",
    "QuotaEqSettingsRead",
    "RateCatalogCreate",
    "RateCatalogRead",
]
