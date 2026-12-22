"""Typed HTTP read models for immutable request, attempt, and usage facts."""

# 模块说明：实现 schemas 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime 依赖，使 schemas 使用标准接口完成其职责
from datetime import datetime

# 装配 Literal, TypeVar 依赖，使 schemas 使用标准接口完成其职责
from typing import Literal, TypeVar

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, ConfigDict


# 调用 TypeVar 获取 T，供后续业务分支继续处理。
T = TypeVar("T")


# 业务意图：定义类型 ApiEnvelope 相关的领域状态、数据契约或服务边界。
class ApiEnvelope[T](BaseModel):
    # 统一响应外壳承载错误码、业务数据和请求追踪号。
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
    # 列表接口显式返回页数，客户端不需要根据 total 自行计算边界。
    """定义类型 PageData 相关的领域状态、数据契约或服务边界。"""

    # 准备 items，作为当前流程的中间状态或输出数据。
    items: list[T]
    # 准备 page，作为当前流程的中间状态或输出数据。
    page: int
    # 准备 per_page，作为当前流程的中间状态或输出数据。
    per_page: int
    # 准备 total，作为当前流程的中间状态或输出数据。
    total: int
    # 准备 pages，作为当前流程的中间状态或输出数据。
    pages: int


# 业务意图：Allow audit columns while keeping the FE-05 contract explicit.
class CacheObservationRead(BaseModel):
    """A ratio over confirmed native input evidence, with missing evidence kept unknown."""

    # 固定 status 的字段类型边界，供构造与后续校验保持一致
    status: Literal["known", "unknown"]
    # 固定 reason 的字段类型边界，供构造与后续校验保持一致
    reason: Literal[
        "reported",
        "missing_usage",
        "missing_cache_field",
        "missing_input_field",
        "invalid_usage",
        "unsupported_protocol",
        "not_exact",
        "incomplete_attempt",
    ]
    # 保存 cache_read_field_present 的阶段状态，供 schemas 后续判断与输出复用
    cache_read_field_present: bool | None = None
    # 保存 cache_write_field_present 的阶段状态，供 schemas 后续判断与输出复用
    cache_write_field_present: bool | None = None
    # 保存 cache_write_tokens 的阶段状态，供 schemas 后续判断与输出复用
    cache_write_tokens: int | None = None
    # 保存 cache_read_tokens 的阶段状态，供 schemas 后续判断与输出复用
    cache_read_tokens: int | None = None
    # 保存 total_input_tokens 的阶段状态，供 schemas 后续判断与输出复用
    total_input_tokens: int | None = None
    # 保存 read_ratio 的阶段状态，供 schemas 后续判断与输出复用
    read_ratio: float | None = None


class CacheSummaryRead(BaseModel):
    """Coverage includes all request attempts; token sums include only known complete attempts."""

    # 保存 basis 的阶段状态，供 schemas 后续判断与输出复用
    basis: Literal["attempt"] = "attempt"
    # 固定 attempts 的字段类型边界，供构造与后续校验保持一致
    attempts: int
    # 固定 known_attempts 的字段类型边界，供构造与后续校验保持一致
    known_attempts: int
    # 固定 unknown_attempts 的字段类型边界，供构造与后续校验保持一致
    unknown_attempts: int
    # 保存 coverage_ratio 的阶段状态，供 schemas 后续判断与输出复用
    coverage_ratio: float | None = None
    # 固定 cache_read_tokens 的字段类型边界，供构造与后续校验保持一致
    cache_read_tokens: int
    # 固定 total_input_tokens 的字段类型边界，供构造与后续校验保持一致
    total_input_tokens: int
    # 保存 read_ratio 的阶段状态，供 schemas 后续判断与输出复用
    read_ratio: float | None = None


class RoutingDiagnosticRead(BaseModel):
    """Account affinity decisions are not claims about upstream cache domain changes."""

    # 保存 session_hmac 的阶段状态，供 schemas 后续判断与输出复用
    session_hmac: str | None = None
    # 保存 prefix_hmac 的阶段状态，供 schemas 后续判断与输出复用
    prefix_hmac: str | None = None
    # 保存 account_group_hmac 的阶段状态，供 schemas 后续判断与输出复用
    account_group_hmac: str | None = None
    # 保存 selection_ms 的阶段状态，供 schemas 后续判断与输出复用
    selection_ms: float | None = None
    # 保存 ttft_ms 的阶段状态，供 schemas 后续判断与输出复用
    ttft_ms: float | None = None
    # 固定 attempt_no 的字段类型边界，供构造与后续校验保持一致
    attempt_no: int
    # 固定 reason 的字段类型边界，供构造与后续校验保持一致
    reason: Literal[
        "response_continuation",
        "affinity_retained",
        "no_affinity_key",
        "no_active_binding",
        "retry_excluded_binding",
        "bound_account_unavailable",
        "bound_account_not_candidate",
        "retry_failover",
        "unknown",
    ]


class FactRead(BaseModel):
    """Allow audit columns while keeping the FE-05 contract explicit."""

    # 事实读模型允许新增审计字段，但核心 FE-05 字段仍由子模型显式声明。
    model_config = ConfigDict(extra="allow")
    # 保存 service_tier_audit 的阶段状态，供 schemas 后续判断与输出复用
    service_tier_audit: dict | None = None


# 业务意图：定义类型 UsageFactRead 相关的领域状态、数据契约或服务边界。
class UsageFactRead(FactRead):
    # UsageFact 是不可变计费事实，既保留原始证据也保留治理/成本快照。
    """定义类型 UsageFactRead 相关的领域状态、数据契约或服务边界。"""

    # 保存 cache_observation 的阶段状态，供 schemas 后续判断与输出复用
    cache_observation: CacheObservationRead | None = None

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 request_id，作为当前流程的中间状态或输出数据。
    request_id: str
    # 准备 provider_attempt_id，作为当前流程的中间状态或输出数据。
    provider_attempt_id: int
    # 准备 accounting_kind，作为当前流程的中间状态或输出数据。
    accounting_kind: Literal["usage", "reversal", "replacement"]
    # 准备 fact_key，作为当前流程的中间状态或输出数据。
    fact_key: str
    # 准备 reversal_of_id，作为当前流程的中间状态或输出数据。
    reversal_of_id: int | None = None
    # 准备 replacement_of_id，作为当前流程的中间状态或输出数据。
    replacement_of_id: int | None = None
    # 准备 user_id，作为当前流程的中间状态或输出数据。
    user_id: int
    # 准备 access_key_id，作为当前流程的中间状态或输出数据。
    access_key_id: int
    # 准备 accounting_scope，作为当前流程的中间状态或输出数据。
    accounting_scope: Literal["department", "project"]
    # 准备 department_id，作为当前流程的中间状态或输出数据。
    department_id: int | None = None
    # 准备 project_id，作为当前流程的中间状态或输出数据。
    project_id: int | None = None
    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id: int | None = None
    # 准备 provider_account_id，作为当前流程的中间状态或输出数据。
    provider_account_id: int | None = None
    # 准备 client_type，作为当前流程的中间状态或输出数据。
    client_type: str
    # 准备 requested_model_raw，作为当前流程的中间状态或输出数据。
    requested_model_raw: str
    # 准备 requested_collection_id，作为当前流程的中间状态或输出数据。
    requested_collection_id: int
    # 准备 served_collection_id，作为当前流程的中间状态或输出数据。
    served_collection_id: int
    # 账务事实和实际尝试的来源快照；敏感供应字段按原角色规则脱敏。
    collection_version: int | None = None
    # 保存 target_pool_id 的阶段状态，供 schemas 后续判断与输出复用
    target_pool_id: int | None = None
    # 保存 route_target_id 的阶段状态，供 schemas 后续判断与输出复用
    route_target_id: str | None = None
    # 保存 account_model_binding_id 的阶段状态，供 schemas 后续判断与输出复用
    account_model_binding_id: int | None = None
    # 保存 remote_model_id 的阶段状态，供 schemas 后续判断与输出复用
    remote_model_id: str | None = None
    # 准备 valuation_model_id，作为当前流程的中间状态或输出数据。
    valuation_model_id: int
    # 准备 normalized_service_tier，作为当前流程的中间状态或输出数据。
    normalized_service_tier: str
    # 准备 request_count，作为当前流程的中间状态或输出数据。
    request_count: int
    # 准备 input_tokens，作为当前流程的中间状态或输出数据。
    input_tokens: int
    # 准备 output_tokens，作为当前流程的中间状态或输出数据。
    output_tokens: int
    # 准备 cache_read_tokens，作为当前流程的中间状态或输出数据。
    cache_read_tokens: int
    # 准备 cache_creation_tokens，作为当前流程的中间状态或输出数据。
    cache_creation_tokens: int
    # 准备 reasoning_tokens，作为当前流程的中间状态或输出数据。
    reasoning_tokens: int
    # 准备 usage_quality，作为当前流程的中间状态或输出数据。
    usage_quality: Literal["exact", "estimated"]
    # 准备 evidence_mode，作为当前流程的中间状态或输出数据。
    evidence_mode: str
    # 准备 quota_eq_amount，作为当前流程的中间状态或输出数据。
    quota_eq_amount: str
    # 准备 quota_eq_pricing_rule_id，作为当前流程的中间状态或输出数据。
    quota_eq_pricing_rule_id: int | None = None
    # 准备 governance_pricing_snapshot，作为当前流程的中间状态或输出数据。
    governance_pricing_snapshot: dict | None = None
    # 准备 raw_usage_snapshot，作为当前流程的中间状态或输出数据。
    raw_usage_snapshot: dict
    # 准备 normalized_quantity_snapshot，作为当前流程的中间状态或输出数据。
    normalized_quantity_snapshot: dict
    # 准备 usage_normalization_version，作为当前流程的中间状态或输出数据。
    usage_normalization_version: str
    # 准备 valuation_formula_version，作为当前流程的中间状态或输出数据。
    valuation_formula_version: str
    # 准备 accounted_at，作为当前流程的中间状态或输出数据。
    accounted_at: datetime
    # 准备 archive_tier，作为当前流程的中间状态或输出数据。
    archive_tier: Literal["hot", "warm", "cold"]
    # 准备 cost_mode，作为当前流程的中间状态或输出数据。
    cost_mode: Literal["payg", "subscription", "zero_cost"] | None = None
    # 准备 base_currency，作为当前流程的中间状态或输出数据。
    base_currency: str | None = None
    # 准备 recognized_base_cost，作为当前流程的中间状态或输出数据。
    recognized_base_cost: str | None = None
    # 准备 statement_confirmed_base_cost，作为当前流程的中间状态或输出数据。
    statement_confirmed_base_cost: str | None = None
    # 准备 pending_subscription_allocation，作为当前流程的中间状态或输出数据。
    pending_subscription_allocation: bool | None = None
    # 准备 cost_allocation_status，作为当前流程的中间状态或输出数据。
    cost_allocation_status: (
        Literal["pending", "pending_subscription", "allocated", "failed", "not_applicable"] | None
    ) = None
    # 准备 costing_status，作为当前流程的中间状态或输出数据。
    costing_status: Literal["pending", "valued", "failed", "not_applicable"] | None = None
    # 准备 reconciliation_status，作为当前流程的中间状态或输出数据。
    reconciliation_status: Literal["pending", "matched", "confirmed", "disputed", "not_applicable"] | None = None
    # 准备 cost_failure_code，作为当前流程的中间状态或输出数据。
    cost_failure_code: str | None = None


# 业务意图：定义类型 GatewayRequestRead 相关的领域状态、数据契约或服务边界。
class GatewayRequestRead(FactRead):
    # 请求读模型展示准入、累计估值和成本聚合状态，不暴露 ORM 关系对象。
    """定义类型 GatewayRequestRead 相关的领域状态、数据契约或服务边界。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 request_id，作为当前流程的中间状态或输出数据。
    request_id: str
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 user_id，作为当前流程的中间状态或输出数据。
    user_id: int
    # 准备 access_key_id，作为当前流程的中间状态或输出数据。
    access_key_id: int
    # 准备 accounting_scope，作为当前流程的中间状态或输出数据。
    accounting_scope: Literal["department", "project"]
    # 准备 department_id，作为当前流程的中间状态或输出数据。
    department_id: int | None = None
    # 准备 project_id，作为当前流程的中间状态或输出数据。
    project_id: int | None = None
    # 准备 client_type，作为当前流程的中间状态或输出数据。
    client_type: str
    # 准备 requested_model_raw，作为当前流程的中间状态或输出数据。
    requested_model_raw: str
    # 准备 estimated_quota_eq，作为当前流程的中间状态或输出数据。
    estimated_quota_eq: str | None = None
    # 准备 accumulated_quota_eq，作为当前流程的中间状态或输出数据。
    accumulated_quota_eq: str
    # 准备 billable_attempt_count，作为当前流程的中间状态或输出数据。
    billable_attempt_count: int
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: str
    # 准备 failure_code，作为当前流程的中间状态或输出数据。
    failure_code: str | None = None
    # 准备 received_at，作为当前流程的中间状态或输出数据。
    received_at: datetime
    # 准备 admitted_at，作为当前流程的中间状态或输出数据。
    admitted_at: datetime | None = None
    # 准备 completed_at，作为当前流程的中间状态或输出数据。
    completed_at: datetime | None = None
    # 准备 accounted_at，作为当前流程的中间状态或输出数据。
    accounted_at: datetime | None = None
    # 准备 cost_mode，作为当前流程的中间状态或输出数据。
    cost_mode: str | None = None
    # 准备 base_currency，作为当前流程的中间状态或输出数据。
    base_currency: str | None = None
    # 准备 recognized_base_cost，作为当前流程的中间状态或输出数据。
    recognized_base_cost: str | None = None
    # 准备 statement_confirmed_base_cost，作为当前流程的中间状态或输出数据。
    statement_confirmed_base_cost: str | None = None
    # 准备 pending_subscription_allocation_count，作为当前流程的中间状态或输出数据。
    pending_subscription_allocation_count: int | None = None
    # 准备 costing_status，作为当前流程的中间状态或输出数据。
    costing_status: str | None = None
    # 准备 reconciliation_status，作为当前流程的中间状态或输出数据。
    reconciliation_status: str | None = None


# 业务意图：定义类型 ProviderAttemptRead 相关的领域状态、数据契约或服务边界。
class ProviderAttemptRead(FactRead):
    # attempt 读模型覆盖调度、原始用量、成本解析和未知用量对账信息。
    """定义类型 ProviderAttemptRead 相关的领域状态、数据契约或服务边界。"""

    # 保存 cache_observation 的阶段状态，供 schemas 后续判断与输出复用
    cache_observation: CacheObservationRead | None = None

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 request_id，作为当前流程的中间状态或输出数据。
    request_id: str
    # 准备 attempt_no，作为当前流程的中间状态或输出数据。
    attempt_no: int
    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id: int | None = None
    # 准备 account_id，作为当前流程的中间状态或输出数据。
    account_id: int | None = None
    # 准备 provider_model_id，作为当前流程的中间状态或输出数据。
    provider_model_id: int
    # 准备 served_collection_id，作为当前流程的中间状态或输出数据。
    served_collection_id: int
    # 账务事实和实际尝试的来源快照；敏感供应字段按原角色规则脱敏。
    collection_version: int | None = None
    # 保存 target_pool_id 的阶段状态，供 schemas 后续判断与输出复用
    target_pool_id: int | None = None
    # 保存 route_target_id 的阶段状态，供 schemas 后续判断与输出复用
    route_target_id: str | None = None
    # 保存 account_model_binding_id 的阶段状态，供 schemas 后续判断与输出复用
    account_model_binding_id: int | None = None
    # 保存 remote_model_id 的阶段状态，供 schemas 后续判断与输出复用
    remote_model_id: str | None = None
    # 准备 valuation_model_id，作为当前流程的中间状态或输出数据。
    valuation_model_id: int
    # 准备 quota_reservation_id，作为当前流程的中间状态或输出数据。
    quota_reservation_id: int | None = None
    # 准备 quota_eq_pricing_rule_id，作为当前流程的中间状态或输出数据。
    quota_eq_pricing_rule_id: int | None = None
    # 准备 pricing_rule_checksum，作为当前流程的中间状态或输出数据。
    pricing_rule_checksum: str | None = None
    # 准备 pricing_snapshot，作为当前流程的中间状态或输出数据。
    pricing_snapshot: dict | None = None
    # 准备 estimated_quota_eq，作为当前流程的中间状态或输出数据。
    estimated_quota_eq: str | None = None
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: str
    # 准备 status_code，作为当前流程的中间状态或输出数据。
    status_code: int | None = None
    # 准备 latency_ms，作为当前流程的中间状态或输出数据。
    latency_ms: int | None = None
    # 准备 raw_input_tokens，作为当前流程的中间状态或输出数据。
    raw_input_tokens: int | None = None
    # 准备 raw_output_tokens，作为当前流程的中间状态或输出数据。
    raw_output_tokens: int | None = None
    # 准备 raw_cache_read_tokens，作为当前流程的中间状态或输出数据。
    raw_cache_read_tokens: int | None = None
    # 准备 raw_cache_creation_tokens，作为当前流程的中间状态或输出数据。
    raw_cache_creation_tokens: int | None = None
    # 准备 raw_reasoning_tokens，作为当前流程的中间状态或输出数据。
    raw_reasoning_tokens: int | None = None
    # 准备 usage_quality，作为当前流程的中间状态或输出数据。
    usage_quality: str | None = None
    # 准备 raw_usage_snapshot，作为当前流程的中间状态或输出数据。
    raw_usage_snapshot: dict | None = None
    # 准备 usage_normalization_version，作为当前流程的中间状态或输出数据。
    usage_normalization_version: str | None = None
    # 准备 cost_version_id_at_dispatch，作为当前流程的中间状态或输出数据。
    cost_version_id_at_dispatch: int | None = None
    # 准备 cost_resolution_status，作为当前流程的中间状态或输出数据。
    cost_resolution_status: str
    # 准备 may_have_consumed，作为当前流程的中间状态或输出数据。
    may_have_consumed: bool
    # 准备 reconciliation_required，作为当前流程的中间状态或输出数据。
    reconciliation_required: bool
    # 准备 error_code，作为当前流程的中间状态或输出数据。
    error_code: str | None = None
    # 准备 error_summary，作为当前流程的中间状态或输出数据。
    error_summary: str | None = None
    # 准备 prepared_at，作为当前流程的中间状态或输出数据。
    prepared_at: datetime
    # 准备 dispatch_started_at，作为当前流程的中间状态或输出数据。
    dispatch_started_at: datetime | None = None
    # 准备 terminal_at，作为当前流程的中间状态或输出数据。
    terminal_at: datetime | None = None


# 业务意图：定义类型 GatewayRequestDetailRead 相关的领域状态、数据契约或服务边界。
class GatewayRequestDetailRead(BaseModel):
    # 详情响应把请求、尝试和事实按请求聚合，保持查询端的单一入口。
    """定义类型 GatewayRequestDetailRead 相关的领域状态、数据契约或服务边界。"""

    # 准备 request，作为当前流程的中间状态或输出数据。
    request: GatewayRequestRead
    # 准备 attempts，作为当前流程的中间状态或输出数据。
    attempts: list[ProviderAttemptRead]
    # 准备 usage_facts，作为当前流程的中间状态或输出数据。
    usage_facts: list[UsageFactRead]
    # 保存 cache_summary 的阶段状态，供 schemas 后续判断与输出复用
    cache_summary: CacheSummaryRead | None = None
    # 保存 routing_diagnostics 的阶段状态，供 schemas 后续判断与输出复用
    routing_diagnostics: list[RoutingDiagnosticRead] | None = None


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "ApiEnvelope",
    "GatewayRequestDetailRead",
    "GatewayRequestRead",
    "PageData",
    "ProviderAttemptRead",
    "UsageFactRead",
]
