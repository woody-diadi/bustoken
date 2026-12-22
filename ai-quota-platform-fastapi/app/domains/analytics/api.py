"""Tenant-scoped analytics with separate QUOTA-EQ and actual-cost namespaces.

租户范围内的分析接口，QUOTA-EQ 与实际成本分命名空间返回。

需登录。企业锁定，管理员可不选企业。成本明细仅 COST_VISIBLE_ROLES（admin/enterprise_owner/finance_admin/operations_admin）可见。provider/provider_account 拆分对非成本角色返回 403。控制分录（usage_record_id 为空）仅在无细筛时并入成本。

各图表按企业日历统计。请求按接收时间，结算用量按入账时间，成本按分录发生时间。
"""

# 模块说明：实现 api 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime 依赖，使 api 使用标准接口完成其职责
from datetime import datetime

# 装配 Decimal 依赖，使 api 使用标准接口完成其职责
from decimal import Decimal

# 装配 Annotated, Any, Literal 依赖，使 api 使用标准接口完成其职责
from typing import Annotated, Any, Literal

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, Query, Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse

# HTTP instants require an explicit offset; naive UTC is reserved for persistence.
from pydantic import AwareDatetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import ColumnElement, case, func, literal, select, union_all

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt, UsageRecord

# 复用共享边界 app.domains.analytics.schemas，避免在本模块复制其规则
from app.domains.analytics.schemas import (
    AnalyticsOverviewRead,
    AnalyticsSlaRead,
    AnalyticsTrendRead,
    ApiEnvelope,
)

# 复用共享边界 app.domains.analytics.time_buckets，避免在本模块复制其规则
from app.domains.analytics.time_buckets import bucket_expression, previous_window, report_window

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import (
    COST_VISIBLE_ROLES,
    ApiBoundaryError,
    enterprise_scope,
    error_response,
    response,
)

# Business-day defaults and SQL buckets share the enterprise calendar.
from app.domains.business_time import business_timezone
from app.domains.cost_postings import posting_conditions

# 复用共享边界 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import ProviderAccountCostVersion, UsageCostEntry, UsageCostProjection

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaAccount, QuotaBalanceProjection

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User
from app.domains.platform.services.licensing_enforcement import require_sla_operation

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderAccount

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.domains.usage_visibility import net_usage

# 复用共享边界 app.domains.usage_visibility，避免在本模块复制其规则
from app.domains.usage_visibility import visible_usage_conditions as _scope_conditions

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import db_datetime as _db_time

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_now


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1", tags=["Accounting Analytics"])


# 业务意图：计算等长的上一对比窗口 [start-(end-start), start)。
def _comparison_period(
    start_at: datetime | None,
    end_at: datetime | None,
) -> tuple[datetime, datetime] | None:
    """计算等长的上一对比窗口 [start-(end-start), start)。"""
    # 根据 start_at is None or end_at is None or end_at <= start_at 选择对应业务分支。
    if start_at is None or end_at is None or end_at <= start_at:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 上一窗口与当前等长，并紧挨在 start_at 之前。
    return start_at - (end_at - start_at), start_at


# 业务意图：解析生效企业：管理员可不选，普通用户不能越权改 enterprise_id。
def _owner(user: User, requested: int | None) -> int | None:
    """解析生效企业：管理员可不选，普通用户不能越权改 enterprise_id。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return enterprise_scope(user, requested, required=False)


# 业务意图：叠加角色范围、维度过滤和时间窗（accounted_at 左闭右开）。
def _filters(
    user: User,
    owner: int | None,
    *,
    start_at: datetime | None,
    end_at: datetime | None,
    department_id: int | None = None,
    project_id: int | None = None,
    user_id: int | None = None,
    access_key_id: int | None = None,
    provider_id: int | None = None,
    provider_account_id: int | None = None,
    requested_model_raw: str | None = None,
    collection_id: int | None = None,
    target_pool_id: int | None = None,
    client_type: str | None = None,
    availability_mode: str | None = None,
    cost_mode: str | None = None,
    usage_quality: str | None = None,
    stream: bool | None = None,
) -> list[Any]:
    """叠加角色范围、维度过滤和时间窗（accounted_at 左闭右开）。"""
    # 调用 _scope_conditions 获取 conditions，供后续业务分支继续处理。
    conditions = _scope_conditions(user, owner)
    # 遍历 ((UsageRecord.department_id, department_id), (UsageRecord.project_id, p…，逐项执行当前集合的处理逻辑。
    for column, value in (
        (UsageRecord.department_id, department_id),
        (UsageRecord.project_id, project_id),
        (UsageRecord.user_id, user_id),
        (UsageRecord.access_key_id, access_key_id),
        (UsageRecord.provider_id, provider_id),
        (UsageRecord.provider_account_id, provider_account_id),
        (UsageRecord.requested_model_raw, requested_model_raw),
        (UsageRecord.requested_collection_id, collection_id),
        (UsageRecord.target_pool_id, target_pool_id),
        (UsageRecord.client_type, client_type),
        (UsageRecord.usage_quality, usage_quality),
        (UsageRecord.stream, stream),
    ):
        # 根据 value is not None 选择对应业务分支。
        if value is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(column == value)
    # 根据 start_at is not None 选择对应业务分支。
    if start_at is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(UsageRecord.accounted_at >= _db_time(start_at))
    # 根据 end_at is not None 选择对应业务分支。
    if end_at is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(UsageRecord.accounted_at < _db_time(end_at))
    # 根据 availability_mode is not None or cost_mode is not None 选择对应业务分支。
    if availability_mode is not None:
        conditions.append(
            UsageRecord.provider_account_id.in_(
                select(ProviderAccount.id).where(ProviderAccount.availability_mode == availability_mode)
            )
        )
    if cost_mode is not None:
        conditions.append(
            UsageRecord.provider_attempt_id.in_(
                select(ProviderAttempt.id)
                .join(
                    ProviderAccountCostVersion,
                    ProviderAccountCostVersion.id == ProviderAttempt.cost_version_id_at_dispatch,
                )
                .where(ProviderAccountCostVersion.cost_mode == cost_mode)
            )
        )
    return conditions


# 业务意图：汇总请求数、各 token 分项、QUOTA-EQ 和活跃用户/项目。
def _request_scope(user: User, owner: int | None, start: datetime, end: datetime, filters: dict) -> list[Any]:
    """A request counts once, even when multiple attempts match the selected supplier."""
    conditions = _scope_conditions(user, owner, GatewayRequest)
    conditions.extend([GatewayRequest.received_at >= _db_time(start), GatewayRequest.received_at < _db_time(end)])
    for key, column in (
        ("department_id", GatewayRequest.department_id),
        ("project_id", GatewayRequest.project_id),
        ("user_id", GatewayRequest.user_id),
        ("access_key_id", GatewayRequest.access_key_id),
        ("requested_model_raw", GatewayRequest.requested_model_raw),
        ("collection_id", GatewayRequest.requested_collection_id),
        ("stream", GatewayRequest.stream),
        ("client_type", GatewayRequest.client_type),
    ):
        if filters[key] is not None:
            conditions.append(column == filters[key])
    attempts = []
    for key, attempt_field in (
        ("provider_id", ProviderAttempt.provider_id),
        ("provider_account_id", ProviderAttempt.account_id),
        ("target_pool_id", ProviderAttempt.target_pool_id),
        ("usage_quality", ProviderAttempt.usage_quality),
    ):
        if filters[key] is not None:
            attempts.append(attempt_field == filters[key])
    if filters["availability_mode"] is not None:
        attempts.append(
            ProviderAttempt.account_id.in_(
                select(ProviderAccount.id).where(ProviderAccount.availability_mode == filters["availability_mode"])
            )
        )
    if filters["cost_mode"] is not None:
        attempts.append(
            ProviderAttempt.cost_version_id_at_dispatch.in_(
                select(ProviderAccountCostVersion.id).where(
                    ProviderAccountCostVersion.cost_mode == filters["cost_mode"]
                )
            )
        )
    if attempts:
        conditions.append(
            select(ProviderAttempt.id)
            .where(
                ProviderAttempt.enterprise_id == GatewayRequest.enterprise_id,
                ProviderAttempt.request_id == GatewayRequest.request_id,
                *attempts,
            )
            .exists()
        )
    return conditions


def _cost_window(
    owner: int | None, dimensions: list[Any], start_at: datetime | None, end_at: datetime | None, include_control: bool
) -> list[Any]:
    """Use only the posting timestamp for financial periods, including late adjustments."""
    return posting_conditions(
        owner,
        dimensions,
        _db_time(start_at) if start_at else None,
        _db_time(end_at) if end_at else None,
        include_control,
    )


async def _governance_summary(db: AsyncSession, conditions: list[Any], calls: list[Any]) -> dict[str, Any]:
    """汇总请求数、各 token 分项、QUOTA-EQ 和活跃用户/项目。"""
    # 调用 one 获取 row，供后续业务分支继续处理。
    row = (
        await db.execute(
            select(
                func.coalesce(func.sum(net_usage(UsageRecord.request_count)), 0),
                func.coalesce(func.sum(net_usage(UsageRecord.input_tokens)), 0),
                func.coalesce(func.sum(net_usage(UsageRecord.output_tokens)), 0),
                func.coalesce(func.sum(net_usage(UsageRecord.cache_read_tokens)), 0),
                func.coalesce(func.sum(net_usage(UsageRecord.cache_creation_tokens)), 0),
                func.coalesce(func.sum(net_usage(UsageRecord.reasoning_tokens)), 0),
                func.coalesce(func.sum(net_usage(UsageRecord.quota_eq_amount)), 0),
                func.coalesce(
                    func.sum(
                        case((UsageRecord.usage_quality == "exact", net_usage(UsageRecord.request_count)), else_=0)
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case((UsageRecord.usage_quality == "estimated", net_usage(UsageRecord.request_count)), else_=0)
                    ),
                    0,
                ),
                func.count(func.distinct(UsageRecord.user_id)),
                func.count(func.distinct(UsageRecord.project_id)),
                select(func.count(GatewayRequest.id)).where(*calls).scalar_subquery(),
            ).where(*conditions)
        )
    ).one()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "requests": int(row[11] or 0),
        "settled_requests": int(row[0] or 0),
        "input_tokens": int(row[1] or 0),
        "output_tokens": int(row[2] or 0),
        "cache_read_tokens": int(row[3] or 0),
        "cache_creation_tokens": int(row[4] or 0),
        "reasoning_tokens": int(row[5] or 0),
        "total_tokens": sum(int(row[index] or 0) for index in range(1, 6)),
        "quota_eq_amount": Decimal(str(row[6] or 0)),
        "exact_usage_requests": int(row[7] or 0),
        "estimated_usage_requests": int(row[8] or 0),
        "active_users": int(row[9] or 0),
        "active_projects": int(row[10] or 0),
    }


# 业务意图：按可见 access_key 额度账户汇总占用。
async def _quota_utilization(db: AsyncSession, usage_conditions: list[Any]) -> dict[str, Any]:
    """按可见 access_key 额度账户汇总占用。

    占用=已借记+已预留；比率为占用/已入账，分母为 0 时返回 0。
    """
    # 调用 distinct 获取 visible_access_keys，供后续业务分支继续处理。
    visible_access_keys = select(UsageRecord.access_key_id).where(*usage_conditions).distinct()
    # 调用 one 获取 row，供后续业务分支继续处理。
    row = (
        await db.execute(
            select(
                func.coalesce(func.sum(QuotaBalanceProjection.credited_quota_eq), 0),
                func.coalesce(func.sum(QuotaBalanceProjection.debited_quota_eq), 0),
                func.coalesce(func.sum(QuotaBalanceProjection.reserved_quota_eq), 0),
            )
            .join(
                QuotaAccount,
                (QuotaAccount.enterprise_id == QuotaBalanceProjection.enterprise_id)
                & (QuotaAccount.id == QuotaBalanceProjection.quota_account_id),
            )
            .where(
                QuotaAccount.scope_type == "access_key",
                QuotaAccount.access_key_id.in_(visible_access_keys),
            )
        )
    ).one()
    # 调用 Decimal 获取 credited，供后续业务分支继续处理。
    credited = Decimal(str(row[0] or 0))
    # 调用 Decimal 获取 debited，供后续业务分支继续处理。
    debited = Decimal(str(row[1] or 0))
    # 调用 Decimal 获取 reserved，供后续业务分支继续处理。
    reserved = Decimal(str(row[2] or 0))
    # 准备 utilized，作为当前流程的中间状态或输出数据。
    utilized = debited + reserved
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "credited_quota_eq": credited,
        "debited_quota_eq": debited,
        "reserved_quota_eq": reserved,
        "utilized_quota_eq": utilized,
        "utilization_ratio": utilized / credited if credited > 0 else Decimal("0"),
    }


# 业务意图：按币种汇总实际净成本。
async def _actual_cost_summary(
    db: AsyncSession,
    *,
    owner: int | None,
    usage_conditions: list[Any],
    dimensions: list[Any],
    start_at: datetime | None,
    end_at: datetime | None,
    include_control_entries: bool,
) -> dict[str, Any]:
    """按币种汇总实际净成本。

    debit 为正、其余为负。include_control_entries 为真时并入 usage_record_id 为空的控制分录。
    """
    # 调用 where 获取 visible_usage_ids，供后续业务分支继续处理。
    visible_usage_ids = select(UsageRecord.id).where(*usage_conditions)
    # 调用 in_ 获取 usage_scope，供后续业务分支继续处理。
    conditions = _cost_window(owner, dimensions, start_at, end_at, include_control_entries)
    signed = case(
        (UsageCostEntry.direction == "debit", UsageCostEntry.base_amount),
        else_=-UsageCostEntry.base_amount,
    )
    # 调用 all 获取 rows，供后续业务分支继续处理。
    rows = (
        await db.execute(
            select(
                UsageCostEntry.base_currency,
                UsageCostEntry.entry_type,
                func.coalesce(func.sum(signed), 0),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                UsageCostEntry.source_statement_item_id.is_not(None),
                                signed,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
            )
            .where(*conditions)
            .group_by(UsageCostEntry.base_currency, UsageCostEntry.entry_type)
            .order_by(UsageCostEntry.base_currency, UsageCostEntry.entry_type)
        )
    ).all()
    # 准备 pending_conditions，作为当前流程的中间状态或输出数据。
    pending_conditions: list[ColumnElement[bool]] = [
        UsageCostProjection.usage_record_id.in_(visible_usage_ids),
        UsageCostProjection.pending_subscription_allocation.is_(True),
    ]
    # 根据 owner is not None 选择对应业务分支。
    if owner is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        pending_conditions.append(UsageCostProjection.enterprise_id == owner)
    # 调用 all 获取 pending_rows，供后续业务分支继续处理。
    pending_rows = (
        await db.execute(
            select(UsageCostProjection.base_currency, func.count())
            .where(*pending_conditions)
            .group_by(UsageCostProjection.base_currency)
            .order_by(UsageCostProjection.base_currency)
        )
    ).all()
    # 准备 values，作为当前流程的中间状态或输出数据。
    values: dict[str, dict[str, Any]] = {}

    # 业务意图：按币种懒创建成本累加桶。
    def currency_value(currency: str) -> dict[str, Any]:
        """按币种懒创建成本累加桶。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return values.setdefault(
            currency,
            {
                "base_currency": currency,
                "recognized_base_cost": Decimal("0"),
                "statement_confirmed_base_cost": Decimal("0"),
                "payg_base_cost": Decimal("0"),
                "pending_subscription_allocation_count": 0,
                "subscription_idle_base_cost": Decimal("0"),
                "zero_quota_eq_unallocated_base_cost": Decimal("0"),
                "late_allocation_variance_base_cost": Decimal("0"),
                "reconciliation_adjustment_base_cost": Decimal("0"),
            },
        )

    # 遍历 rows，逐项执行当前集合的处理逻辑。
    for currency, entry_type, amount, statement_amount in rows:
        # 调用 currency_value 获取 item，供后续业务分支继续处理。
        item = currency_value(currency)
        # 调用 Decimal 获取 signed_amount，供后续业务分支继续处理。
        signed_amount = Decimal(str(amount or 0))
        # 准备 item['recognized_base_cost']，作为当前流程的中间状态或输出数据。
        item["recognized_base_cost"] += signed_amount
        # 调用 Decimal 获取 item['statement_confirmed_base_cost']，供后续业务分支继续处理。
        item["statement_confirmed_base_cost"] += Decimal(str(statement_amount or 0))
        # 根据 entry_type in {'payg_usage', 'statement_usage', 'credit_consumption'} 选择对应业务分支。
        if entry_type in {"payg_usage", "statement_usage", "credit_consumption"}:
            # 准备 item['payg_base_cost']，作为当前流程的中间状态或输出数据。
            item["payg_base_cost"] += signed_amount
        # 根据 entry_type == 'subscription_idle' 选择对应业务分支。
        elif entry_type == "subscription_idle":
            # 准备 item['subscription_idle_base_cost']，作为当前流程的中间状态或输出数据。
            item["subscription_idle_base_cost"] += signed_amount
        # 根据 entry_type == 'zero_quota_eq_unallocated' 选择对应业务分支。
        elif entry_type == "zero_quota_eq_unallocated":
            # 准备 item['zero_quota_eq_unallocated_base_cost']，作为当前流程的中间状态或输出数据。
            item["zero_quota_eq_unallocated_base_cost"] += signed_amount
        # 根据 entry_type == 'late_allocation_variance' 选择对应业务分支。
        elif entry_type == "late_allocation_variance":
            # 准备 item['late_allocation_variance_base_cost']，作为当前流程的中间状态或输出数据。
            item["late_allocation_variance_base_cost"] += signed_amount
        # 根据 entry_type == 'reconciliation_adjustment' 选择对应业务分支。
        elif entry_type == "reconciliation_adjustment":
            # 准备 item['reconciliation_adjustment_base_cost']，作为当前流程的中间状态或输出数据。
            item["reconciliation_adjustment_base_cost"] += signed_amount
    # 遍历 pending_rows，逐项执行当前集合的处理逻辑。
    for currency, count in pending_rows:
        # 调用 int 获取 currency_value(currency)['pending_subscription_allocation_c…，供后续业务分支继续处理。
        currency_value(currency)["pending_subscription_allocation_count"] = int(count or 0)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "by_base_currency": [values[currency] for currency in sorted(values)],
        "source": "usage_cost_entries_net",
    }


# 业务意图：企业用量总览：治理用量、上期对比、额度占用；成本角色额外返回实际成本。
@router.get("/analytics/overview", response_model=ApiEnvelope[AnalyticsOverviewRead])
async def analytics_overview(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    start_at: AwareDatetime | None = Query(None),
    end_at: AwareDatetime | None = Query(None),
    department_id: Annotated[int | None, Query(gt=0)] = None,
    project_id: Annotated[int | None, Query(gt=0)] = None,
    user_id: Annotated[int | None, Query(gt=0)] = None,
    access_key_id: Annotated[int | None, Query(gt=0)] = None,
    provider_id: Annotated[int | None, Query(gt=0)] = None,
    provider_account_id: Annotated[int | None, Query(gt=0)] = None,
    requested_model_raw: str | None = None,
    collection_id: Annotated[int | None, Query(gt=0)] = None,
    target_pool_id: Annotated[int | None, Query(gt=0)] = None,
    client_type: str | None = None,
    availability_mode: str | None = None,
    cost_mode: str | None = None,
    usage_quality: str | None = None,
    stream: bool | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """企业用量总览：治理用量、上期对比、额度占用；成本角色额外返回实际成本。

    权限要求：需登录。企业锁定，管理员可不选企业。成本字段仅 admin/enterprise_owner/finance_admin/operations_admin 可见，其他人 actual_cost_redacted=true。

    关键参数：start_at/end_at 按 accounted_at 左闭右开；上期窗口与当前等长。控制分录仅在未传部门/项目/用户/Key/供应等细筛时并入。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _owner 获取 owner，供后续业务分支继续处理。
        owner = _owner(current_user, enterprise_id)
        # The same enterprise gets identical natural-day boundaries in every browser.
        zone = await business_timezone(db, owner)
        # 经 report_window 取得 (start_at, end_at)，供 analytics_overview 后续步骤使用
        start_at, end_at = report_window(start_at, end_at, utc_now(), zone)
        # 调用 _filters 获取 conditions，供后续业务分支继续处理。
        filters: dict[str, Any] = {
            "department_id": department_id,
            "project_id": project_id,
            "user_id": user_id,
            "access_key_id": access_key_id,
            "provider_id": provider_id,
            "provider_account_id": provider_account_id,
            "requested_model_raw": requested_model_raw,
            "collection_id": collection_id,
            "target_pool_id": target_pool_id,
            "client_type": client_type,
            "availability_mode": availability_mode,
            "cost_mode": cost_mode,
            "usage_quality": usage_quality,
            "stream": stream,
        }
        dimensions = _filters(current_user, owner, start_at=None, end_at=None, **filters)
        conditions = _filters(current_user, owner, start_at=start_at, end_at=end_at, **filters)
        governance = await _governance_summary(
            db, conditions, _request_scope(current_user, owner, start_at, end_at, filters)
        )
        previous_bounds = previous_window(start_at, end_at, zone)
        previous = await _governance_summary(
            db,
            _filters(current_user, owner, start_at=previous_bounds[0], end_at=previous_bounds[1], **filters),
            _request_scope(current_user, owner, *previous_bounds, filters),
        )
        cost_visible = getattr(current_user, "role", None) in COST_VISIBLE_ROLES
        # 调用 _quota_utilization 获取 quota_utilization，供后续业务分支继续处理。
        quota_utilization = await _quota_utilization(db, conditions)
        # 任一细筛存在就排除控制分录。
        include_control_entries = all(value is None for value in filters.values())
        actual_cost = (
            await _actual_cost_summary(
                db,
                owner=owner,
                usage_conditions=conditions,
                dimensions=dimensions,
                start_at=start_at,
                end_at=end_at,
                include_control_entries=include_control_entries,
            )
            if cost_visible
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            {
                "timezone": zone,
                "period_start": start_at,
                "period_end": end_at,
                "governance_usage": governance,
                "governance_usage_previous": previous,
                "quota_utilization": quota_utilization,
                "actual_cost": actual_cost,
                "actual_cost_redacted": not cost_visible,
                "previous_period_start": previous_bounds[0] if previous_bounds else None,
                "previous_period_end": previous_bounds[1] if previous_bounds else None,
            },
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)


# 业务意图：按小时或天输出请求、token、QUOTA-EQ 趋势；成本角色附加实际成本。
@router.get("/analytics/trend", response_model=ApiEnvelope[AnalyticsTrendRead])
async def analytics_trend(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    start_at: AwareDatetime | None = Query(None),
    end_at: AwareDatetime | None = Query(None),
    department_id: Annotated[int | None, Query(gt=0)] = None,
    project_id: Annotated[int | None, Query(gt=0)] = None,
    user_id: Annotated[int | None, Query(gt=0)] = None,
    access_key_id: Annotated[int | None, Query(gt=0)] = None,
    provider_id: Annotated[int | None, Query(gt=0)] = None,
    provider_account_id: Annotated[int | None, Query(gt=0)] = None,
    requested_model_raw: str | None = None,
    collection_id: Annotated[int | None, Query(gt=0)] = None,
    target_pool_id: Annotated[int | None, Query(gt=0)] = None,
    client_type: str | None = None,
    availability_mode: str | None = None,
    cost_mode: str | None = None,
    usage_quality: str | None = None,
    stream: bool | None = None,
    granularity: Literal["hour", "day"] = Query("day"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """按小时或天输出请求、token、QUOTA-EQ 趋势；成本角色附加实际成本。

    权限要求：需登录。企业锁定，管理员可不选企业。非成本角色 actual_cost_redacted=true。

    关键参数：granularity 为 hour 或 day，默认 day。有 project/department/provider 细筛时，成本只跟随可见用量；无细筛时可含控制分录。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _owner 获取 owner，供后续业务分支继续处理。
        owner = _owner(current_user, enterprise_id)
        # The same enterprise gets identical natural-day boundaries in every browser.
        zone = await business_timezone(db, owner)
        # 经 report_window 取得 (start_at, end_at)，供 analytics_trend 后续步骤使用
        start_at, end_at = report_window(start_at, end_at, utc_now(), zone)

        # 业务意图：按 accounted_at 分桶加载治理用量。
        filters: dict[str, Any] = {
            "department_id": department_id,
            "project_id": project_id,
            "user_id": user_id,
            "access_key_id": access_key_id,
            "provider_id": provider_id,
            "provider_account_id": provider_account_id,
            "requested_model_raw": requested_model_raw,
            "collection_id": collection_id,
            "target_pool_id": target_pool_id,
            "client_type": client_type,
            "availability_mode": availability_mode,
            "cost_mode": cost_mode,
            "usage_quality": usage_quality,
            "stream": stream,
        }
        dimensions = _filters(current_user, owner, start_at=None, end_at=None, **filters)
        include_control = all(value is None for value in filters.values())

        async def load_usage(window_start: datetime, window_end: datetime) -> list[dict[str, Any]]:
            """Combine calls and settlement facts on their respective clocks without multiplying attempts."""
            conditions = _filters(current_user, owner, start_at=window_start, end_at=window_end, **filters)
            calls = _request_scope(current_user, owner, window_start, window_end, filters)
            call_bucket = bucket_expression(GatewayRequest.received_at, window_start, window_end, zone, granularity)
            bucket = bucket_expression(UsageRecord.accounted_at, window_start, window_end, zone, granularity)
            tokens = (
                UsageRecord.input_tokens
                + UsageRecord.output_tokens
                + UsageRecord.cache_read_tokens
                + UsageRecord.cache_creation_tokens
                + UsageRecord.reasoning_tokens
            )
            facts = union_all(
                select(
                    call_bucket.label("bucket"),
                    func.count(GatewayRequest.id).label("requests"),
                    literal(0).label("tokens"),
                    literal(0).label("quota"),
                )
                .where(*calls)
                .group_by("bucket"),
                select(
                    bucket.label("bucket"),
                    literal(0),
                    func.sum(net_usage(tokens)),
                    func.sum(net_usage(UsageRecord.quota_eq_amount)),
                )
                .where(*conditions)
                .group_by("bucket"),
            ).subquery()
            rows = (
                await db.execute(
                    select(
                        facts.c.bucket,
                        func.sum(facts.c.requests),
                        func.sum(facts.c.tokens),
                        func.sum(facts.c.quota),
                    )
                    .group_by(facts.c.bucket)
                    .order_by(facts.c.bucket)
                )
            ).all()
            return [
                {
                    "bucket": bucket_value,
                    "requests": int(request_count or 0),
                    "tokens": int(tokens or 0),
                    "quota_eq_amount": Decimal(str(quota_eq or 0)),
                    "actual_cost_by_base_currency": [],
                }
                for bucket_value, request_count, tokens, quota_eq in rows
            ]

        # 业务意图：按 occurred_at 分桶加载实际净成本；非成本角色直接返回空。
        async def load_cost(
            window_start: datetime,
            window_end: datetime,
        ) -> dict[str, list[dict[str, Any]]]:
            """按 occurred_at 分桶加载实际净成本；非成本角色直接返回空。"""
            # 趋势里的成本序列对非成本角色直接留空。
            if getattr(current_user, "role", None) not in COST_VISIBLE_ROLES:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return {}
            # 趋势有细筛时成本必须能关联到可见用量。
            cost_conditions = _cost_window(owner, dimensions, window_start, window_end, include_control)
            bucket = bucket_expression(UsageCostEntry.occurred_at, window_start, window_end, zone, granularity)
            # 调用 case 获取 signed，供后续业务分支继续处理。
            signed = case(
                (UsageCostEntry.direction == "debit", UsageCostEntry.base_amount),
                else_=-UsageCostEntry.base_amount,
            )
            # 调用 all 获取 rows，供后续业务分支继续处理。
            rows = (
                await db.execute(
                    select(
                        bucket.label("bucket"),
                        UsageCostEntry.base_currency,
                        func.coalesce(func.sum(signed), 0),
                        func.coalesce(
                            func.sum(
                                case(
                                    (UsageCostEntry.source_statement_item_id.is_not(None), signed),
                                    else_=0,
                                )
                            ),
                            0,
                        ),
                    )
                    .where(*cost_conditions)
                    .group_by(bucket, UsageCostEntry.base_currency)
                    .order_by(bucket, UsageCostEntry.base_currency)
                )
            ).all()
            # 准备 result，作为当前流程的中间状态或输出数据。
            result: dict[str, list[dict[str, Any]]] = {}
            # 遍历 rows，逐项执行当前集合的处理逻辑。
            for bucket_value, currency, recognized, confirmed in rows:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                result.setdefault(str(bucket_value), []).append(
                    {
                        "base_currency": currency,
                        "recognized_base_cost": Decimal(str(recognized or 0)),
                        "statement_confirmed_base_cost": Decimal(str(confirmed or 0)),
                    }
                )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return result

        # 业务意图：合并用量与成本桶，补上只有成本没有用量的时间点。
        async def load_window(
            window_start: datetime,
            window_end: datetime,
        ) -> list[dict[str, Any]]:
            """合并用量与成本桶，补上只有成本没有用量的时间点。"""
            # 调用 load_usage 获取 (items, usage_conditions)，供后续业务分支继续处理。
            items = await load_usage(window_start, window_end)
            # 调用 load_cost 获取 costs，供后续业务分支继续处理。
            costs = await load_cost(window_start, window_end)
            # 遍历 items，逐项执行当前集合的处理逻辑。
            for item in items:
                # 调用 get 获取 item['actual_cost_by_base_currency']，供后续业务分支继续处理。
                item["actual_cost_by_base_currency"] = costs.get(str(item["bucket"]), [])
            # 遍历 costs.items()，逐项执行当前集合的处理逻辑。
            for bucket_value, currency_items in costs.items():
                # 根据 not any((str(item['bucket']) == bucket_value for item in items)) 选择对应业务分支。
                if not any(str(item["bucket"]) == bucket_value for item in items):
                    # 调用 append 完成当前阶段的外部交互或状态处理。
                    items.append(
                        {
                            "bucket": bucket_value,
                            "requests": 0,
                            "tokens": 0,
                            "quota_eq_amount": Decimal("0"),
                            "actual_cost_by_base_currency": currency_items,
                        }
                    )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return sorted(items, key=lambda item: str(item["bucket"]))

        # 调用 _comparison_period 获取 previous_bounds，供后续业务分支继续处理。
        previous_bounds = previous_window(start_at, end_at, zone)
        # 调用 load_window 获取 items，供后续业务分支继续处理。
        items = await load_window(start_at, end_at)
        # 准备 previous_items，作为当前流程的中间状态或输出数据。
        previous_items = await load_window(*previous_bounds) if previous_bounds else []
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            {
                "timezone": zone,
                "period_start": start_at,
                "period_end": end_at,
                "granularity": granularity,
                "items": items,
                "previous_items": previous_items,
                "actual_cost_redacted": getattr(current_user, "role", None) not in COST_VISIBLE_ROLES,
            },
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)


# 业务意图：按指定维度拆分请求数与 QUOTA-EQ。
@router.get("/analytics/breakdown")
async def analytics_breakdown(
    request: Request,
    dimension: Literal[
        "department",
        "project",
        "user",
        "access_key",
        "provider",
        "provider_account",
        "requested_model",
        "collection",
        "account_pool",
        "remote_model",
        "usage_quality",
    ] = Query(...),
    enterprise_id: int | None = Query(None, gt=0),
    start_at: AwareDatetime | None = Query(None),
    end_at: AwareDatetime | None = Query(None),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """按指定维度拆分请求数与 QUOTA-EQ。

    权限要求：需登录。enterprise 锁定规则同总览。dimension 为 provider 或 provider_account 时，非成本角色返回 403 supply_identity_redacted。

    关键参数：dimension 必填；page 从 1 起，per_page 默认 50、最大 200。按 QUOTA-EQ 降序。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 根据 dimension in {'provider', 'provider_account'} and getattr(current_user, 'role', N… 选择对应业务分支。
        if (
            # 供应身份对非成本角色脱敏，直接 403。
            dimension in {"provider", "provider_account", "account_pool", "remote_model"}
            and getattr(current_user, "role", None) not in COST_VISIBLE_ROLES
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("supply_identity_redacted", status_code=403)
        # 调用 _owner 获取 owner，供后续业务分支继续处理。
        owner = _owner(current_user, enterprise_id)
        # 调用 _filters 获取 conditions，供后续业务分支继续处理。
        conditions = _filters(current_user, owner, start_at=start_at, end_at=end_at)
        # 准备 columns，作为当前流程的中间状态或输出数据。
        columns = {
            "department": UsageRecord.department_id,
            "project": UsageRecord.project_id,
            "user": UsageRecord.user_id,
            "access_key": UsageRecord.access_key_id,
            "provider": UsageRecord.provider_id,
            "provider_account": UsageRecord.provider_account_id,
            "requested_model": UsageRecord.requested_model_raw,
            "collection": UsageRecord.requested_collection_id,
            "account_pool": UsageRecord.target_pool_id,
            "remote_model": UsageRecord.remote_model_id,
            "usage_quality": UsageRecord.usage_quality,
        }
        # 准备 column，作为当前流程的中间状态或输出数据。
        column = columns[dimension]
        # 调用 all 获取 rows，供后续业务分支继续处理。
        rows = (
            await db.execute(
                select(
                    UsageRecord.enterprise_id,
                    column,
                    func.coalesce(func.sum(net_usage(UsageRecord.request_count)), 0),
                    func.coalesce(func.sum(net_usage(UsageRecord.quota_eq_amount)), 0),
                )
                .where(*conditions)
                .group_by(UsageRecord.enterprise_id, column)
                .order_by(func.sum(net_usage(UsageRecord.quota_eq_amount)).desc())
                .offset((page - 1) * per_page)
                .limit(per_page)
            )
        ).all()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            {
                "dimension": dimension,
                "items": [
                    {
                        "enterprise_id": row_enterprise_id,
                        "key": key,
                        "requests": int(requests or 0),
                        "quota_eq_amount": Decimal(str(quota_eq or 0)),
                    }
                    for row_enterprise_id, key, requests, quota_eq in rows
                ],
                "page": page,
                "per_page": per_page,
            },
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)


# 业务意图：返回请求成功率和按状态计数。
@router.get("/analytics/sla", response_model=ApiEnvelope[AnalyticsSlaRead])
async def analytics_sla(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    start_at: AwareDatetime | None = Query(None),
    end_at: AwareDatetime | None = Query(None),
    department_id: Annotated[int | None, Query(gt=0)] = None,
    project_id: Annotated[int | None, Query(gt=0)] = None,
    user_id: Annotated[int | None, Query(gt=0)] = None,
    access_key_id: Annotated[int | None, Query(gt=0)] = None,
    provider_id: Annotated[int | None, Query(gt=0)] = None,
    provider_account_id: Annotated[int | None, Query(gt=0)] = None,
    requested_model_raw: str | None = None,
    collection_id: Annotated[int | None, Query(gt=0)] = None,
    target_pool_id: Annotated[int | None, Query(gt=0)] = None,
    client_type: str | None = None,
    availability_mode: str | None = None,
    cost_mode: str | None = None,
    usage_quality: str | None = None,
    stream: bool | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Count gateway outcomes and settlement states for the same visible requests."""
    await require_sla_operation(db)
    try:
        owner = _owner(current_user, enterprise_id)
        zone = await business_timezone(db, owner)
        start_at, end_at = report_window(start_at, end_at, utc_now(), zone)
        filters: dict[str, Any] = {
            "department_id": department_id,
            "project_id": project_id,
            "user_id": user_id,
            "access_key_id": access_key_id,
            "provider_id": provider_id,
            "provider_account_id": provider_account_id,
            "requested_model_raw": requested_model_raw,
            "collection_id": collection_id,
            "target_pool_id": target_pool_id,
            "client_type": client_type,
            "availability_mode": availability_mode,
            "cost_mode": cost_mode,
            "usage_quality": usage_quality,
            "stream": stream,
        }
        conditions = _request_scope(current_user, owner, start_at, end_at, filters)
        last_attempt = (
            select(ProviderAttempt.status)
            .where(
                ProviderAttempt.enterprise_id == GatewayRequest.enterprise_id,
                ProviderAttempt.request_id == GatewayRequest.request_id,
            )
            .order_by(ProviderAttempt.attempt_no.desc())
            .limit(1)
            .correlate(GatewayRequest)
            .scalar_subquery()
        )
        outcome = case(
            (func.coalesce(GatewayRequest.failure_code, "") != "", "failed"),
            (GatewayRequest.status.in_(("unknown_usage", "failed", "released")), "failed"),
            (
                last_attempt.in_(
                    ("failed_pre_first_byte", "failed_post_first_byte", "partial", "unknown_usage", "cancelled")
                ),
                "failed",
            ),
            (last_attempt == "succeeded", "succeeded"),
            (GatewayRequest.status == "accounted", "succeeded"),
            else_="pending",
        )
        scope = (
            select(GatewayRequest.status.label("settlement"), outcome.label("outcome")).where(*conditions).subquery()
        )
        rows = (
            await db.execute(
                select(scope.c.settlement, scope.c.outcome, func.count()).group_by(scope.c.settlement, scope.c.outcome)
            )
        ).all()
        counts: dict[str, int] = {}
        outcomes = {"succeeded": 0, "failed": 0, "pending": 0}
        for status, call, count in rows:
            counts[status] = counts.get(status, 0) + int(count)
            outcomes[call] += int(count)
        total = sum(counts.values())
        return response(
            request,
            {
                "requests": total,
                "successes": outcomes["succeeded"],
                "success_rate": Decimal(outcomes["succeeded"]) / total if total else None,
                "error_rate": Decimal(outcomes["failed"]) / total if total else None,
                "status_counts": counts,
                "outcome_counts": outcomes,
                "timezone": zone,
                "period_start": start_at,
                "period_end": end_at,
            },
        )
    except ApiBoundaryError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["_comparison_period", "router"]
