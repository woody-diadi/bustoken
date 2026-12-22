"""Tenant-scoped platform call totals, independent of upstream quota windows."""

# 统计使用实际派发与有效账务事实，不读上游配额或重置时间。
from datetime import datetime, timedelta

# 装配 Decimal 依赖，使 account_window_usage 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any 依赖，使 account_window_usage 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import and_, case, func, literal, select, union_all

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import aliased

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import TOKEN_DIMENSIONS

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import ProviderAttempt, UsageRecord

# 复用共享边界 app.domains.business_time，避免在本模块复制其规则
from app.domains.business_time import business_timezone

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import AmountType

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderAccount

# 复用共享边界 app.utils.business_calendar，避免在本模块复制其规则
from app.utils.business_calendar import business_period

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import db_datetime


def platform_usage_periods(now: datetime, timezone: str | None = None) -> dict[str, tuple[datetime, datetime]]:
    """Return rolling five-hour and owner-calendar day/week windows in naive UTC."""
    # A calendar interval is independent of the viewer and may cross a DST offset change.
    zone = timezone or settings.BUSINESS_TIMEZONE
    # 经 db_datetime 取得 end，供 platform_usage_periods 后续步骤使用
    end = db_datetime(now)
    # 经 db_datetime 取得 today，供 platform_usage_periods 后续步骤使用
    today = db_datetime(business_period(now, zone, "today")[0])
    # 经 db_datetime 取得 week，供 platform_usage_periods 后续步骤使用
    week = db_datetime(business_period(now, zone, "week")[0])
    # 将 end、today、week、timedelta 交还调用方，作为 platform_usage_periods 的处理结果
    return {"five_hour": (end - timedelta(hours=5), end), "today": (today, end), "weekly": (week, end)}


def _usage_statement(periods: list[dict[str, Any]]) -> Any:
    """Aggregate attempts and their effective usage without mixing currencies."""
    # 每页窗口组成一个小型派生表，查询次数不随账号数量增长。
    intervals = union_all(
        *[select(*(literal(value).label(key) for key, value in period.items())) for period in periods]
    ).subquery("preview_periods")
    # 同一账号的每次真实派发算一次请求；prepared/cancelled-before-dispatch 不计入。
    dispatch = and_(
        ProviderAttempt.account_id == intervals.c.account_id,
        ProviderAttempt.account_scope_key == intervals.c.scope_key,
        ProviderAttempt.enterprise_id == intervals.c.enterprise_id,
        ProviderAttempt.dispatch_started_at >= intervals.c.start_at,
        ProviderAttempt.dispatch_started_at < intervals.c.end_at,
    )
    # 冲正记录只用于排除原事实，replacement 按原派发时间归属，避免更正重复累计。
    reversal = aliased(UsageRecord)
    # 经 select(…).where(…).exists 取得 reversed_fact，供 _usage_statement 后续步骤使用
    reversed_fact = (
        select(reversal.id)
        .where(
            reversal.enterprise_id == UsageRecord.enterprise_id,
            reversal.reversal_of_id == UsageRecord.id,
            reversal.accounting_kind == "reversal",
        )
        .exists()
    )
    # 经 and_ 取得 effective_usage，供 _usage_statement 后续步骤使用
    effective_usage = and_(
        UsageRecord.enterprise_id == ProviderAttempt.enterprise_id,
        UsageRecord.provider_attempt_id == ProviderAttempt.id,
        UsageRecord.provider_account_id == ProviderAttempt.account_id,
        UsageRecord.account_scope_key == ProviderAttempt.account_scope_key,
        UsageRecord.accounting_kind.in_(("usage", "replacement")),
        ~reversed_fact,
    )
    # 金额直接读取冻结的原生估值，供应商原生额度和 QUOTA-EQ 不能伪装成法币。
    snapshot = UsageRecord.governance_pricing_snapshot
    # 保存 rule 的阶段状态，供 _usage_statement 后续判断与输出复用
    rule = snapshot["attempt_pricing"]["pricing_rule"]
    # 经 case 取得 currency，供 _usage_statement 后续步骤使用
    currency = case((rule["native_unit_kind"].as_string() == "currency", rule["native_unit_code"].as_string()))
    # 经 case 取得 amount，供 _usage_statement 后续步骤使用
    amount = case((currency.is_not(None), snapshot["actual_valuation"]["native_amount"].as_string().cast(AmountType)))
    # 规范化 Token 维度互斥，缓存与推理 Token 各计一次；未知用量通过完整性字段暴露。
    tokens = sum(getattr(UsageRecord, name) for name in TOKEN_DIMENSIONS)
    # 将 select(…).select_from(…).join(…).outerjoin(…).gro…、in… 交还调用方，作为 _usage_statement 的处理结果
    return (
        select(
            intervals.c.preview_id,
            currency.label("currency"),
            func.count(ProviderAttempt.id).label("request_count"),
            func.count(UsageRecord.id).label("usage_count"),
            func.coalesce(func.sum(tokens), 0).label("total_tokens"),
            func.sum(amount).label("amount"),
            func.count(amount).label("amount_count"),
        )
        .select_from(intervals)
        .join(ProviderAttempt, dispatch)
        .outerjoin(UsageRecord, effective_usage)
        .group_by(intervals.c.preview_id, currency)
    )


async def account_usage_summary(
    db: AsyncSession,
    account: ProviderAccount,
    now: datetime,
    enterprise_id: int,
) -> dict[str, Any]:
    """Aggregate all three independent periods for one authorized account."""
    # 调用方完成账号授权；共享系统账号也只统计当前企业的派发。
    periods, summaries = [], []
    # Resolve after authorization; platform-wide resources still report in the selected enterprise scope.
    zone = await business_timezone(db, enterprise_id)
    # 逐轮处理 platform_usage_periods(…).items、platform_usage_periods、now、zo…，使 account_usage_summary 按声明的范围推进
    for key, (start, end) in platform_usage_periods(now, zone).items():
        # 通过 summaries.append 维护 account_usage_summary 的阶段集合，使后续成员处理基于最新状态
        summaries.append(
            {
                "period": key,
                "request_count": 0,
                "total_tokens": 0,
                "amounts": [],
                "incomplete": False,
                "start_at": start.isoformat() + "Z",
                "end_at": end.isoformat() + "Z",
            }
        )
        # 通过 periods.append 维护 account_usage_summary 的阶段集合，使后续成员处理基于最新状态
        periods.append(
            {
                "preview_id": len(summaries) - 1,
                "account_id": account.id,
                "enterprise_id": enterprise_id,
                "scope_key": account.scope_key,
                "start_at": start,
                "end_at": end,
            }
        )
    # 一次聚合三个时段，币种分开，冲正/替换由公共查询排除重复事实。
    rows = (await db.execute(_usage_statement(periods))).all()
    # 逐轮处理 rows，使 account_usage_summary 按声明的范围推进
    for row in rows:
        # 保存 summary 的阶段状态，供 account_usage_summary 后续判断与输出复用
        summary = summaries[row.preview_id]
        # 推进 summary['request_count'] 的累计状态，让后续判定包含本轮处理结果
        summary["request_count"] += row.request_count
        # 推进 summary['total_tokens'] 的累计状态，让后续判定包含本轮处理结果
        summary["total_tokens"] += int(row.total_tokens)
        # 推进 summary['incomplete'] 的累计状态，让后续判定包含本轮处理结果
        summary["incomplete"] |= row.usage_count < row.request_count or row.amount_count < row.usage_count
        # 依据 row.currency、row.amount 区分处理路径，保证 account_usage_summary 只执行适用分支
        if row.currency and row.amount is not None:
            # 通过 summary[索引].append 维护 account_usage_summary 的阶段集合，使后续成员处理基于最新状态
            summary["amounts"].append({"currency": row.currency, "amount": format(Decimal(row.amount), "f")})
    # 将 zone、summaries 交还调用方，作为 account_usage_summary 的处理结果
    return {"timezone": zone, "basis": "platform_dispatch", "items": summaries}
