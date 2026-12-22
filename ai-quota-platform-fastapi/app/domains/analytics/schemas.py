"""Typed FE-05 analytics response contracts."""

# 模块说明：实现 schemas 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 date, datetime 依赖，使 schemas 使用标准接口完成其职责
from datetime import date, datetime

# 装配 Literal, TypeVar 依赖，使 schemas 使用标准接口完成其职责
from typing import Literal, TypeVar

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel


# 调用 TypeVar 获取 T，供后续业务分支继续处理。
T = TypeVar("T")


# 业务意图：统一封装分析接口响应及其请求标识。
class ApiEnvelope[T](BaseModel):
    """统一封装分析接口响应及其请求标识。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code: int
    # 准备 message，作为当前流程的中间状态或输出数据。
    message: str
    # 准备 data，作为当前流程的中间状态或输出数据。
    data: T
    # 准备 request_id，作为当前流程的中间状态或输出数据。
    request_id: str


# 业务意图：治理分析中的请求、令牌、配额和活跃主体统计。
class GovernanceUsageRead(BaseModel):
    """治理分析中的请求、令牌、配额和活跃主体统计。"""

    # 准备 requests，作为当前流程的中间状态或输出数据。
    requests: int
    settled_requests: int
    input_tokens: int
    # 准备 output_tokens，作为当前流程的中间状态或输出数据。
    output_tokens: int
    # 准备 cache_read_tokens，作为当前流程的中间状态或输出数据。
    cache_read_tokens: int
    # 准备 cache_creation_tokens，作为当前流程的中间状态或输出数据。
    cache_creation_tokens: int
    # 准备 reasoning_tokens，作为当前流程的中间状态或输出数据。
    reasoning_tokens: int
    # 准备 total_tokens，作为当前流程的中间状态或输出数据。
    total_tokens: int
    # 准备 quota_eq_amount，作为当前流程的中间状态或输出数据。
    quota_eq_amount: str
    # 准备 exact_usage_requests，作为当前流程的中间状态或输出数据。
    exact_usage_requests: int
    # 准备 estimated_usage_requests，作为当前流程的中间状态或输出数据。
    estimated_usage_requests: int
    # 准备 active_users，作为当前流程的中间状态或输出数据。
    active_users: int
    # 准备 active_projects，作为当前流程的中间状态或输出数据。
    active_projects: int


# 业务意图：描述配额记账、预留和实际利用率的读模型。
class QuotaUtilizationRead(BaseModel):
    """描述配额记账、预留和实际利用率的读模型。"""

    # 准备 credited_quota_eq，作为当前流程的中间状态或输出数据。
    credited_quota_eq: str
    # 准备 debited_quota_eq，作为当前流程的中间状态或输出数据。
    debited_quota_eq: str
    # 准备 reserved_quota_eq，作为当前流程的中间状态或输出数据。
    reserved_quota_eq: str
    # 准备 utilized_quota_eq，作为当前流程的中间状态或输出数据。
    utilized_quota_eq: str
    # 准备 utilization_ratio，作为当前流程的中间状态或输出数据。
    utilization_ratio: str


# 业务意图：按基础货币拆分的实际成本与对账指标。
class ActualCostCurrencyRead(BaseModel):
    """按基础货币拆分的实际成本与对账指标。"""

    # 准备 base_currency，作为当前流程的中间状态或输出数据。
    base_currency: str
    # 准备 recognized_base_cost，作为当前流程的中间状态或输出数据。
    recognized_base_cost: str
    # 准备 statement_confirmed_base_cost，作为当前流程的中间状态或输出数据。
    statement_confirmed_base_cost: str
    # 准备 payg_base_cost，作为当前流程的中间状态或输出数据。
    payg_base_cost: str
    # 准备 pending_subscription_allocation_count，作为当前流程的中间状态或输出数据。
    pending_subscription_allocation_count: int
    # 准备 subscription_idle_base_cost，作为当前流程的中间状态或输出数据。
    subscription_idle_base_cost: str
    # 准备 zero_quota_eq_unallocated_base_cost，作为当前流程的中间状态或输出数据。
    zero_quota_eq_unallocated_base_cost: str
    # 准备 late_allocation_variance_base_cost，作为当前流程的中间状态或输出数据。
    late_allocation_variance_base_cost: str
    # 准备 reconciliation_adjustment_base_cost，作为当前流程的中间状态或输出数据。
    reconciliation_adjustment_base_cost: str


# 业务意图：封装实际成本的货币明细及其数据来源。
class ActualCostRead(BaseModel):
    """封装实际成本的货币明细及其数据来源。"""

    # 准备 by_base_currency，作为当前流程的中间状态或输出数据。
    by_base_currency: list[ActualCostCurrencyRead]
    # 准备 source，作为当前流程的中间状态或输出数据。
    source: Literal["usage_cost_entries_net"]


# 业务意图：分析总览响应，包含治理使用量、配额利用率和实际成本。
class AnalyticsOverviewRead(BaseModel):
    """分析总览响应，包含治理使用量、配额利用率和实际成本。"""

    # Consumers can explain the business calendar while rendering instants in local time.
    timezone: str
    # 固定 period_start 的字段类型边界，供构造与后续校验保持一致
    period_start: datetime
    # 固定 period_end 的字段类型边界，供构造与后续校验保持一致
    period_end: datetime

    # 准备 governance_usage，作为当前流程的中间状态或输出数据。
    governance_usage: GovernanceUsageRead
    # 准备 governance_usage_previous，作为当前流程的中间状态或输出数据。
    governance_usage_previous: GovernanceUsageRead | None = None
    # 准备 quota_utilization，作为当前流程的中间状态或输出数据。
    quota_utilization: QuotaUtilizationRead
    # 准备 actual_cost，作为当前流程的中间状态或输出数据。
    actual_cost: ActualCostRead | None = None
    # 准备 actual_cost_redacted，作为当前流程的中间状态或输出数据。
    actual_cost_redacted: bool
    # 准备 previous_period_start，作为当前流程的中间状态或输出数据。
    previous_period_start: datetime | None = None
    # 准备 previous_period_end，作为当前流程的中间状态或输出数据。
    previous_period_end: datetime | None = None


# 业务意图：趋势数据中按基础货币统计的成本明细。
class TrendCostCurrencyRead(BaseModel):
    """趋势数据中按基础货币统计的成本明细。"""

    # 准备 base_currency，作为当前流程的中间状态或输出数据。
    base_currency: str
    # 准备 recognized_base_cost，作为当前流程的中间状态或输出数据。
    recognized_base_cost: str
    # 准备 statement_confirmed_base_cost，作为当前流程的中间状态或输出数据。
    statement_confirmed_base_cost: str


# 业务意图：单个时间桶中的请求、令牌、配额和成本统计。
class TrendItemRead(BaseModel):
    """单个时间桶中的请求、令牌、配额和成本统计。"""

    # 准备 bucket，作为当前流程的中间状态或输出数据。
    bucket: date | datetime | str
    # 准备 requests，作为当前流程的中间状态或输出数据。
    requests: int
    # 准备 tokens，作为当前流程的中间状态或输出数据。
    tokens: int
    # 准备 quota_eq_amount，作为当前流程的中间状态或输出数据。
    quota_eq_amount: str
    # 准备 actual_cost_by_base_currency，作为当前流程的中间状态或输出数据。
    actual_cost_by_base_currency: list[TrendCostCurrencyRead]


# 业务意图：分析趋势响应及其粒度、当前周期和对比周期数据。
class AnalyticsTrendRead(BaseModel):
    """分析趋势响应及其粒度、当前周期和对比周期数据。"""

    # Consumers can explain the business calendar while rendering instants in local time.
    timezone: str
    # 固定 period_start 的字段类型边界，供构造与后续校验保持一致
    period_start: datetime
    # 固定 period_end 的字段类型边界，供构造与后续校验保持一致
    period_end: datetime

    # 准备 granularity，作为当前流程的中间状态或输出数据。
    granularity: Literal["hour", "day"]
    # 准备 items，作为当前流程的中间状态或输出数据。
    items: list[TrendItemRead]
    # 准备 previous_items，作为当前流程的中间状态或输出数据。
    previous_items: list[TrendItemRead]
    # 准备 actual_cost_redacted，作为当前流程的中间状态或输出数据。
    actual_cost_redacted: bool


# 业务意图：分析总览中的 SLA 请求量、成功率和状态计数。
class AnalyticsSlaRead(BaseModel):
    """分析总览中的 SLA 请求量、成功率和状态计数。"""

    # 准备 requests，作为当前流程的中间状态或输出数据。
    requests: int
    # 准备 success_rate，作为当前流程的中间状态或输出数据。
    successes: int
    success_rate: str | None
    error_rate: str | None
    status_counts: dict[str, int]
    outcome_counts: dict[str, int]
    timezone: str
    period_start: datetime
    period_end: datetime


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "ActualCostCurrencyRead",
    "ActualCostRead",
    "AnalyticsOverviewRead",
    "AnalyticsSlaRead",
    "AnalyticsTrendRead",
    "ApiEnvelope",
    "GovernanceUsageRead",
    "QuotaUtilizationRead",
    "TrendItemRead",
]
