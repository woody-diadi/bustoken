"""SLA operations aggregation, durable jobs, and report generation.

SLA 运营聚合、持久任务与报表生成。

成功=status 为 accounted 且无 failure_code；错误=failed/unknown_usage 或带 failure_code。进行中请求计入总数，但不计入成功或错误。

P50/P95/P99 剔除 None 与负值后，按最近秩 round_half_up((n-1)*p) 取值，不做插值。请求窗用 received_at，尝试窗用 prepared_at，均为左闭右开。

STALE_AFTER=5 分钟判定数据是否过期；REPORT_TTL=7 天后过期清理；DEFINITION_VERSION=sla-operations-v2。healthy_accounts 只统计健康查询第一页最多 200 条，total_accounts 才是全量。monthly 回看 30 天，不是自然月。
"""

# 模块说明：实现 sla_service 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Iterable 依赖，使 sla_service 使用标准接口完成其职责
from collections.abc import Iterable

# 装配 csv 依赖，使 sla_service 使用标准接口完成其职责
import csv

# 装配 datetime, timedelta 依赖，使 sla_service 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 ROUND_HALF_UP, Decimal 依赖，使 sla_service 使用标准接口完成其职责
from decimal import ROUND_HALF_UP, Decimal

# 装配 hashlib 依赖，使 sla_service 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 sla_service 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 sla_service 使用标准接口完成其职责
from pathlib import Path

# 装配 Any 依赖，使 sla_service 使用标准接口完成其职责
from typing import Any

# 装配 uuid 依赖，使 sla_service 使用标准接口完成其职责
import uuid

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import and_, func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import load_only

# 复用共享边界 app.background.item_logging，避免在本模块复制其规则
from app.background.item_logging import log_item_result

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import apply_enterprise_filter, async_session

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt

# 复用共享边界 app.domains.analytics.models，避免在本模块复制其规则
from app.domains.analytics.models import AccountHealthHourly, SlaOperationJob

# 复用共享边界 app.domains.analytics.time_buckets，避免在本模块复制其规则
from app.domains.analytics.time_buckets import calendar_buckets

# 复用共享边界 app.domains.business_time，避免在本模块复制其规则
from app.domains.business_time import business_timezone

# 复用共享边界 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import ExportSchedule

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# SLA 日程同时需要报表自动分发和 SLA 内容两项权益。
from app.domains.platform.services.licensing_enforcement import require_report_delivery, require_sla_operation

# SLA and usage exports share one calendar implementation and frozen timezone snapshot.
from app.domains.schedule_calendar import schedule_period

# 复用共享边界 app.domains.supply.local_inference_runtime，避免在本模块复制其规则
from app.domains.supply.local_inference_runtime import LOCAL_PROVIDER_TYPES

# 复用共享边界 app.domains.supply.local_inference_service，避免在本模块复制其规则
from app.domains.supply.local_inference_service import probe_account

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    AccountPool,
    AccountPoolMembership,
    Provider,
    ProviderAccount,
)

# 持久化任务快照使用统一 JSON 格式，执行时把时间窗口恢复为数据库 UTC 类型。
from app.utils.bulk import bounded_query_rows, bounded_work

# 复用共享边界 app.utils.business_calendar，避免在本模块复制其规则
from app.utils.business_calendar import business_period

# 复用共享边界 app.utils.file_io，避免在本模块复制其规则
from app.utils.file_io import atomic_text_output, file_sha256

# 复用共享边界 app.utils.serialization，避免在本模块复制其规则
from app.utils.record_export import schedule_stem
from app.utils.serialization import json_value

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import as_utc, db_datetime

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_naive_now as utc_now


# 报表与新鲜度口径版本，变更时需同步前后端解读。
DEFINITION_VERSION = "sla-operations-v2"
# 成功报表保留 7 天后过期删除文件。
REPORT_TTL = timedelta(days=7)
# 水位落后超过 5 分钟即标 stale。
STALE_AFTER = timedelta(minutes=5)
# 成功还必须没有 failure_code，避免已入账但仍失败的请求被算成功。
SUCCESS_STATUSES = frozenset({"accounted"})
# 进行中状态两边都不计，只进总数。
TERMINAL_ERROR_STATUSES = frozenset({"failed", "unknown_usage"})


# 新分析和任务准入统一走服务层；HTTP 角色、租户边界仍由原 API 负责。
async def account_health_rows(
    db: AsyncSession,
    *,
    enterprise_id: int | None,
    provider_id: int | None = None,
    pool_id: int | None = None,
    account_id: int | None = None,
    page: int = 1,
    per_page: int = 50,
) -> dict[str, Any]:
    """许可有效时提供新的 SLA 健康分析；基础健康轮询不经过此入口。"""
    # 准入在读取健康细节之前完成，组件缩减和超额人数即时生效。
    await require_sla_operation(db)
    # 将 _account_health_rows、db、enterprise_id、provider_id、poo… 交还调用方，作为 account_health_rows 的处理结果
    return await _account_health_rows(
        db,
        enterprise_id=enterprise_id,
        provider_id=provider_id,
        pool_id=pool_id,
        account_id=account_id,
        page=page,
        per_page=per_page,
    )


async def summary(db: AsyncSession, **filters: Any) -> dict[str, Any]:
    """提供经过当前授权准入的 SLA 汇总。"""
    # 验签和人数检查先于昂贵聚合，也覆盖内部直接调用公共服务。
    await require_sla_operation(db)
    # 将 _summary、db、filters 交还调用方，作为 summary 的处理结果
    return await _summary(db, **filters)


async def trends(db: AsyncSession, *, granularity: str, **filters: Any) -> dict[str, Any]:
    """提供经过当前授权准入的 SLA 趋势。"""
    # 权益检查完成即释放许可行锁，不贯穿趋势扫描。
    await require_sla_operation(db)
    # 将 _trends、db、granularity、filters 交还调用方，作为 trends 的处理结果
    return await _trends(db, granularity=granularity, **filters)


async def report_preview(db: AsyncSession, filters: dict[str, Any]) -> dict[str, Any]:
    """单独购买 SLA 可人工预览报告，不要求自动分发组件。"""
    # 组合查询只准入一次；已受理的持久任务另用私有计算入口完成收尾。
    await require_sla_operation(db)
    # 将 _report_preview、db、filters 交还调用方，作为 report_preview 的处理结果
    return await _report_preview(db, filters)


# 业务意图：计算分子/分母并六位四舍五入；分母<=0 时返回 0。
def _decimal_ratio(numerator: int, denominator: int) -> Decimal:
    """计算分子/分母并六位四舍五入；分母<=0 时返回 0。"""
    # 根据 denominator <= 0 选择对应业务分支。
    if denominator <= 0:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Decimal("0")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (Decimal(numerator) / Decimal(denominator)).quantize(
        Decimal("0.000001"),
        rounding=ROUND_HALF_UP,
    )


# 业务意图：计算延迟分位。
def _percentile(values: Iterable[int | None], percentile: Decimal) -> int | None:
    """计算延迟分位。

    剔除 None 与负值后排序；单样本直接返回；多样本用 round_half_up((n-1)*p) 取最近秩，不插值。
    """
    # 调用 sorted 获取 ordered，供后续业务分支继续处理。
    ordered = sorted(int(value) for value in values if value is not None and int(value) >= 0)
    # 根据 not ordered 选择对应业务分支。
    if not ordered:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 根据 len(ordered) == 1 选择对应业务分支。
    if len(ordered) == 1:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ordered[0]
    # 最近秩而不是线性插值，保证 P99 落在真实样本上。
    position = (Decimal(len(ordered) - 1) * percentile).quantize(
        Decimal("1"),
        rounding=ROUND_HALF_UP,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return ordered[int(position)]


# 业务意图：把时间对齐到小时或自然日零点。
def _bucket_start(value: datetime, granularity: str, timezone: str = "UTC") -> datetime:
    """Align an instant in its business calendar while retaining distinct repeated hours."""
    # Fractional DST overlaps and gaps use the same boundaries as SQL-based accounting charts.
    start, end = business_period(value, timezone)
    # 根据 granularity 识别可提前完成的路径，避免继续执行后续步骤
    if granularity == "day":
        # 将 start 交还调用方，作为 _bucket_start 的处理结果
        return start
    # 经 as_utc(…).replace 取得 instant，供 _bucket_start 后续步骤使用
    instant = as_utc(value).replace(tzinfo=None)
    # 逐轮处理 calendar_buckets、start、end、timezone，使 _bucket_start 按声明的范围推进
    for left, right, _label in calendar_buckets(start, end, timezone, "hour"):
        # 根据 left、instant、right 识别可提前完成的路径，避免继续执行后续步骤
        if left <= instant < right:
            # 将 as_utc、left 交还调用方，作为 _bucket_start 的处理结果
            return as_utc(left)
    # 终止 _bucket_start 此条失败路径，将异常交给调用方决定后续处理
    raise ValueError("business_calendar_boundary_invalid")


# 业务意图：按最新水位判断数据是否超过 5 分钟过期。
def _freshness(candidates: Iterable[datetime | None], *, now: datetime) -> dict[str, Any]:
    """按最新水位判断数据是否超过 5 分钟过期。"""
    # 调用 max 获取 watermark，供后续业务分支继续处理。
    watermark = max((value for value in candidates if value is not None), default=None)
    # 根据 watermark is None 选择对应业务分支。
    if watermark is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "watermark_at": now,
            "data_fresh_until": now,
            "is_stale": False,
            "data_quality": "unknown",
            "definition_version": DEFINITION_VERSION,
        }
    # 准备 stale，作为当前流程的中间状态或输出数据。
    stale = now - watermark > STALE_AFTER
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "watermark_at": watermark,
        "data_fresh_until": watermark,
        "is_stale": stale,
        "data_quality": "stale" if stale else "exact",
        "definition_version": DEFINITION_VERSION,
    }


# 业务意图：组装网关请求过滤条件，时间窗落在 received_at。
def _request_conditions(
    *,
    enterprise_id: int | None,
    start_at: datetime | None,
    end_at: datetime | None,
    model_id: int | None,
    protocol: str | None,
) -> list[Any]:
    """组装网关请求过滤条件，时间窗落在 received_at。"""
    # 准备 conditions，作为当前流程的中间状态或输出数据。
    conditions: list[Any] = []
    # 根据 enterprise_id is not None 选择对应业务分支。
    if enterprise_id is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(GatewayRequest.enterprise_id == enterprise_id)
    # 根据 start_at is not None 选择对应业务分支。
    if start_at is not None:
        # 请求统计窗按接入时间，左闭右开。
        conditions.append(GatewayRequest.received_at >= start_at)
    # 根据 end_at is not None 选择对应业务分支。
    if end_at is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(GatewayRequest.received_at < end_at)
    # 根据 model_id is not None 选择对应业务分支。
    if model_id is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(GatewayRequest.requested_collection_id == model_id)
    # 根据 protocol 选择对应业务分支。
    if protocol:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(GatewayRequest.client_type == protocol)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return conditions


# 业务意图：组装上游尝试过滤条件，时间窗落在 prepared_at。
def _attempt_conditions(
    *,
    enterprise_id: int | None,
    start_at: datetime | None,
    end_at: datetime | None,
    provider_id: int | None,
    account_id: int | None,
) -> list[Any]:
    """组装上游尝试过滤条件，时间窗落在 prepared_at。"""
    # 准备 conditions，作为当前流程的中间状态或输出数据。
    conditions: list[Any] = []
    # 根据 enterprise_id is not None 选择对应业务分支。
    if enterprise_id is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(ProviderAttempt.enterprise_id == enterprise_id)
    # 根据 start_at is not None 选择对应业务分支。
    if start_at is not None:
        # 延迟统计窗按尝试准备时间，左闭右开。
        conditions.append(ProviderAttempt.prepared_at >= start_at)
    # 根据 end_at is not None 选择对应业务分支。
    if end_at is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(ProviderAttempt.prepared_at < end_at)
    # 根据 provider_id is not None 选择对应业务分支。
    if provider_id is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(ProviderAttempt.provider_id == provider_id)
    # 根据 account_id is not None 选择对应业务分支。
    if account_id is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(ProviderAttempt.account_id == account_id)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return conditions


# 业务意图：读取启用中的池成员账号；pool_id 为空时不过滤。
def _pool_account_ids(pool_id: int | None) -> Any:
    """Return a membership subquery; an empty pool naturally matches no records."""
    if pool_id is None:
        # 将 此分支约定的值 交还调用方，作为 _pool_account_ids 的处理结果
        return None
    # 将 apply_enterprise_filter、select(…).where、AccountPoolMe… 交还调用方，作为 _pool_account_ids 的处理结果
    return apply_enterprise_filter(
        select(AccountPoolMembership.account_id).where(
            AccountPoolMembership.pool_id == pool_id,
            AccountPoolMembership.enabled.is_(True),
        )
    )


# 业务意图：按请求窗与可选供应过滤加载网关请求。
async def _request_rows(
    db: AsyncSession,
    *,
    enterprise_id: int | None,
    start_at: datetime | None,
    end_at: datetime | None,
    provider_id: int | None,
    pool_id: int | None,
    account_id: int | None,
    model_id: int | None,
    protocol: str | None,
) -> list[GatewayRequest]:
    """按请求窗与可选供应过滤加载网关请求。

    指定 provider/pool/account 时用 exists 子查询关联尝试，空池直接返回空列表。
    """
    # 调用 where 获取 statement，供后续业务分支继续处理。
    statement = select(GatewayRequest).where(
        *_request_conditions(
            enterprise_id=enterprise_id,
            start_at=start_at,
            end_at=end_at,
            model_id=model_id,
            protocol=protocol,
        )
    )
    # 根据 provider_id is not None or account_id is not None or pool_id is not None 选择对应业务分支。
    if provider_id is not None or account_id is not None or pool_id is not None:
        # 调用 _pool_account_ids 获取 account_ids，供后续业务分支继续处理。
        account_ids = _pool_account_ids(pool_id)
        # 准备 attempt_filters，作为当前流程的中间状态或输出数据。
        attempt_filters = [ProviderAttempt.enterprise_id == GatewayRequest.enterprise_id]
        # 调用 append 完成当前阶段的外部交互或状态处理。
        attempt_filters.append(ProviderAttempt.request_id == GatewayRequest.request_id)
        # 根据 provider_id is not None 选择对应业务分支。
        if provider_id is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            attempt_filters.append(ProviderAttempt.provider_id == provider_id)
        # 根据 account_id is not None 选择对应业务分支。
        if account_id is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            attempt_filters.append(ProviderAttempt.account_id == account_id)
        # 根据 account_ids is not None 选择对应业务分支。
        if account_ids is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            attempt_filters.append(ProviderAttempt.account_id.in_(account_ids))
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = statement.where(select(ProviderAttempt.id).where(*attempt_filters).exists())
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    # Only scalar fields used by exact SLA calculations may be loaded.
    columns = [GatewayRequest.id, GatewayRequest.received_at, GatewayRequest.status, GatewayRequest.failure_code]
    # 将 bounded_query_rows、db、statement.options、columns、setti… 交还调用方，作为 _request_rows 的处理结果
    return await bounded_query_rows(
        db,
        statement.options(load_only(*columns, raiseload=True)),
        keys=[GatewayRequest.received_at, GatewayRequest.id],
        columns=columns,
        max_rows=settings.SLA_MAX_INPUT_ROWS,
    )


# 业务意图：按尝试窗加载上游尝试，并可回连请求上的模型/协议过滤。
async def _attempt_rows(
    db: AsyncSession,
    *,
    enterprise_id: int | None,
    start_at: datetime | None,
    end_at: datetime | None,
    provider_id: int | None,
    pool_id: int | None,
    account_id: int | None,
    model_id: int | None,
    protocol: str | None,
) -> list[ProviderAttempt]:
    """按尝试窗加载上游尝试，并可回连请求上的模型/协议过滤。"""
    # 调用 where 获取 statement，供后续业务分支继续处理。
    statement = select(ProviderAttempt).where(
        *_attempt_conditions(
            enterprise_id=enterprise_id,
            start_at=start_at,
            end_at=end_at,
            provider_id=provider_id,
            account_id=account_id,
        )
    )
    # 调用 _pool_account_ids 获取 account_ids，供后续业务分支继续处理。
    account_ids = _pool_account_ids(pool_id)
    # 根据 account_ids is not None 选择对应业务分支。
    if account_ids is not None:
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = statement.where(ProviderAttempt.account_id.in_(account_ids))
    # 根据 model_id is not None or protocol 选择对应业务分支。
    if model_id is not None or protocol:
        # 准备 request_filters，作为当前流程的中间状态或输出数据。
        request_filters = [GatewayRequest.enterprise_id == ProviderAttempt.enterprise_id]
        # 调用 append 完成当前阶段的外部交互或状态处理。
        request_filters.append(GatewayRequest.request_id == ProviderAttempt.request_id)
        # 根据 model_id is not None 选择对应业务分支。
        if model_id is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            request_filters.append(GatewayRequest.requested_collection_id == model_id)
        # 根据 protocol 选择对应业务分支。
        if protocol:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            request_filters.append(GatewayRequest.client_type == protocol)
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = statement.where(select(GatewayRequest.id).where(*request_filters).exists())
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    # Only scalar fields used by exact SLA calculations may be loaded.
    columns = [ProviderAttempt.id, ProviderAttempt.prepared_at, ProviderAttempt.terminal_at, ProviderAttempt.latency_ms]
    # 将 bounded_query_rows、db、statement.options、columns、setti… 交还调用方，作为 _attempt_rows 的处理结果
    return await bounded_query_rows(
        db,
        statement.options(load_only(*columns, raiseload=True)),
        keys=[ProviderAttempt.prepared_at, ProviderAttempt.id],
        columns=columns,
        max_rows=settings.SLA_MAX_INPUT_ROWS,
    )


# 业务意图：根据手工配置与本地推理健康检查返回状态，不执行账号恢复。
def _account_health_status(account: ProviderAccount) -> str:
    """根据手工配置与本地推理健康检查返回状态，不执行账号恢复。"""
    # 根据 account.manual_status != 'enabled' 选择对应业务分支。
    if account.manual_status != "enabled":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "unavailable"
    # 根据 account.last_probe_status in {'unavailable', 'unauthorized', 'protocol_mismatch'} 选择对应业务分支。
    if account.last_probe_status in {"unavailable", "unauthorized", "protocol_mismatch"}:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "unavailable"
    # 根据 account.last_probe_status == 'degraded' 选择对应业务分支。
    if account.last_probe_status == "degraded":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "degraded"
    # 根据 account.last_probe_status == 'healthy' 选择对应业务分支。
    if account.last_probe_status == "healthy":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "healthy"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return "unknown"


# 业务意图：分页返回供应账号健康快照，并附带所属资源池。
@bounded_work
async def _account_health_rows(
    db: AsyncSession,
    *,
    enterprise_id: int | None,
    provider_id: int | None = None,
    pool_id: int | None = None,
    account_id: int | None = None,
    page: int = 1,
    per_page: int = 50,
) -> dict[str, Any]:
    """分页返回供应账号健康快照，并附带所属资源池。"""
    # 准备 conditions，作为当前流程的中间状态或输出数据。
    conditions: list[Any] = []
    # 根据 enterprise_id is not None 选择对应业务分支。
    if enterprise_id is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(ProviderAccount.enterprise_id == enterprise_id)
    # 根据 provider_id is not None 选择对应业务分支。
    if provider_id is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(ProviderAccount.provider_id == provider_id)
    # 根据 account_id is not None 选择对应业务分支。
    if account_id is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(ProviderAccount.id == account_id)
    # 调用 _pool_account_ids 获取 account_ids，供后续业务分支继续处理。
    account_ids = _pool_account_ids(pool_id)
    # 根据 account_ids is not None 选择对应业务分支。
    if account_ids is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(ProviderAccount.id.in_(account_ids))
    # 调用 int 获取 total，供后续业务分支继续处理。
    total = int(await db.scalar(select(func.count()).select_from(ProviderAccount).where(*conditions)) or 0)
    # 调用 all 获取 records，供后续业务分支继续处理。
    records = (
        await db.execute(
            select(ProviderAccount, Provider)
            .join(Provider, Provider.id == ProviderAccount.provider_id)
            .where(*conditions)
            .order_by(Provider.name, ProviderAccount.account_label)
            .offset((page - 1) * per_page)
            .limit(per_page)
        )
    ).all()
    # 准备 visible_ids，作为当前流程的中间状态或输出数据。
    visible_ids = [account.id for account, _provider in records]
    # 准备 memberships，作为当前流程的中间状态或输出数据。
    memberships: dict[int, list[dict[str, Any]]] = {value: [] for value in visible_ids}
    # 根据 visible_ids 选择对应业务分支。
    if visible_ids:
        # Pool membership fanout is bounded even though the account page itself is small.
        member_key = AccountPoolMembership.id.label("membership_id")
        # 异步调用完成后保留 pool_rows，供 _account_health_rows 后续步骤使用
        pool_rows = await bounded_query_rows(
            db,
            select(
                member_key,
                AccountPoolMembership.account_id,
                AccountPool.id.label("pool_id"),
                AccountPool.name.label("pool_name"),
            )
            .join(AccountPool, AccountPool.id == AccountPoolMembership.pool_id)
            .where(
                AccountPoolMembership.account_id.in_(visible_ids),
                AccountPoolMembership.enabled.is_(True),
            ),
            keys=[member_key],
            max_rows=settings.SLA_MAX_INPUT_ROWS,
            mappings=True,
        )
        # 逐轮处理 pool_rows，使 _account_health_rows 按声明的范围推进
        for member in pool_rows:
            # 通过 memberships.setdefault(…).append 维护 _account_health_rows 的阶段集合，使后续成员处理基于最新状态
            memberships.setdefault(member["account_id"], []).append(
                {
                    "id": member["pool_id"],
                    "name": member["pool_name"],
                }
            )
    # 调用 utc_now 获取 now，供后续业务分支继续处理。
    now = utc_now()
    # 准备 items，作为当前流程的中间状态或输出数据。
    items = []
    # 遍历 records，逐项执行当前集合的处理逻辑。
    for account, provider in records:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        items.append(
            {
                "account_id": account.id,
                "account_label": account.account_label,
                "enterprise_id": account.enterprise_id,
                "provider_id": provider.id,
                "provider_name": provider.name,
                "pools": memberships.get(account.id, []),
                "health_status": _account_health_status(account),
                "manual_status": account.manual_status,
                "last_probe_status": account.last_probe_status,
                "last_probe_at": account.last_probe_at,
                "last_probe_latency_ms": account.last_probe_latency_ms,
                "last_probe_code": account.last_probe_code,
                "last_probe_message": account.last_probe_message,
                "failure_reason": account.last_probe_message,
            }
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "items": items,
        "total": total,
        "page": page,
        "per_page": per_page,
        **_freshness((account.last_probe_at for account, _provider in records), now=now),
    }


# 业务意图：统计没有任何 healthy/degraded 成员的启用资源池数。
async def _unavailable_pool_count(db: AsyncSession, *, enterprise_id: int | None) -> int:
    """Count active pools without an enabled healthy/degraded member in SQL."""
    # 为 _unavailable_pool_count 固定 conditions 的成员与顺序，后续处理以此集合为边界
    conditions = [AccountPool.status == "active"]
    # 依据 enterprise_id 区分处理路径，保证 _unavailable_pool_count 只执行适用分支
    if enterprise_id is not None:
        # 通过 conditions.append 维护 _unavailable_pool_count 的阶段集合，使后续成员处理基于最新状态
        conditions.append(AccountPool.enterprise_id == enterprise_id)
    # Match _account_health_status without fetching accounts or every membership.
    available = (
        select(AccountPoolMembership.id)
        .join(
            ProviderAccount,
            ProviderAccount.id == AccountPoolMembership.account_id,
        )
        .where(
            AccountPoolMembership.pool_id == AccountPool.id,
            AccountPoolMembership.enabled.is_(True),
            ProviderAccount.enterprise_id.is_not_distinct_from(AccountPool.enterprise_id),
            ProviderAccount.manual_status == "enabled",
            ProviderAccount.last_probe_status.in_(("healthy", "degraded")),
        )
        .exists()
    )
    # 将 int、db.scalar、select(…).select_from(…).where、conditio… 交还调用方，作为 _unavailable_pool_count 的处理结果
    return int(await db.scalar(select(func.count()).select_from(AccountPool).where(*conditions, ~available)) or 0)


# 业务意图：汇总窗口内请求成功率、错误率、延迟分位与账号健康。
@bounded_work
async def _summary(
    db: AsyncSession,
    **filters: Any,
) -> dict[str, Any]:
    """汇总窗口内请求成功率、错误率、延迟分位与账号健康。

    healthy_accounts 只统计健康查询第一页最多 200 条；total_accounts 使用完整计数。
    """
    # 调用 _request_rows 获取 requests，供后续业务分支继续处理。
    requests = await _request_rows(db, **filters)
    # 调用 _attempt_rows 获取 attempts，供后续业务分支继续处理。
    attempts = await _attempt_rows(db, **filters)
    # 调用 len 获取 total，供后续业务分支继续处理。
    total = len(requests)
    # 调用 sum 获取 successes，供后续业务分支继续处理。
    successes = sum(1 for row in requests if row.status in SUCCESS_STATUSES and not row.failure_code)
    # 调用 sum 获取 errors，供后续业务分支继续处理。
    errors = sum(1 for row in requests if row.status in TERMINAL_ERROR_STATUSES or bool(row.failure_code))
    # 已完成入口准入，内部组合计算不再次检查或长期持有许可锁。
    health = await _account_health_rows(
        db,
        enterprise_id=filters.get("enterprise_id"),
        provider_id=filters.get("provider_id"),
        pool_id=filters.get("pool_id"),
        account_id=filters.get("account_id"),
        page=1,
        # 健康账号数只扫第一页最多 200 条，和 total_accounts 口径不同。
        per_page=200,
    )
    # 调用 sum 获取 healthy_accounts，供后续业务分支继续处理。
    healthy_accounts = sum(1 for row in health["items"] if row["health_status"] == "healthy")
    # 准备 health_watermark_conditions，作为当前流程的中间状态或输出数据。
    health_watermark_conditions: list[Any] = []
    # 根据 filters.get('enterprise_id') is not None 选择对应业务分支。
    if filters.get("enterprise_id") is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        health_watermark_conditions.append(AccountHealthHourly.enterprise_id == filters["enterprise_id"])
    # 根据 filters.get('account_id') is not None 选择对应业务分支。
    if filters.get("account_id") is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        health_watermark_conditions.append(AccountHealthHourly.provider_account_id == filters["account_id"])
    # 调用 scalar 获取 health_watermark，供后续业务分支继续处理。
    health_watermark = await db.scalar(
        select(func.max(AccountHealthHourly.watermark_at)).where(*health_watermark_conditions)
    )
    # 调用 utc_now 获取 now，供后续业务分支继续处理。
    now = utc_now()
    # 调用 _freshness 获取 freshness，供后续业务分支继续处理。
    freshness = _freshness(
        [
            *(row.received_at for row in requests),
            *(row.terminal_at or row.prepared_at for row in attempts),
            *(row["last_probe_at"] for row in health["items"]),
            health_watermark,
        ],
        now=now,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "requests": total,
        "successes": successes,
        "errors": errors,
        "success_rate": _decimal_ratio(successes, total),
        "error_rate": _decimal_ratio(errors, total),
        "p50_latency_ms": _percentile((row.latency_ms for row in attempts), Decimal("0.50")),
        "p95_latency_ms": _percentile((row.latency_ms for row in attempts), Decimal("0.95")),
        "p99_latency_ms": _percentile((row.latency_ms for row in attempts), Decimal("0.99")),
        "healthy_accounts": healthy_accounts,
        "total_accounts": health["total"],
        "unavailable_pools": await _unavailable_pool_count(
            db,
            enterprise_id=filters.get("enterprise_id"),
        ),
        **freshness,
    }


# 业务意图：按小时或天输出成功率、延迟分位、路由失败和账号可用率。
@bounded_work
async def _trends(db: AsyncSession, *, granularity: str, **filters: Any) -> dict[str, Any]:
    """按小时或天输出成功率、延迟分位、路由失败和账号可用率。

    请求按 received_at 分桶，延迟按 prepared_at 分桶；路由失败看 failure_code 是否包含 route。
    """
    # 调用 _request_rows 获取 requests，供后续业务分支继续处理。
    # Frozen report snapshots may supply their timezone; live queries use the owner calendar.
    zone = filters.pop("timezone", None) or await business_timezone(db, filters.get("enterprise_id"))
    # 异步调用完成后保留 requests，供 _trends 后续步骤使用
    requests = await _request_rows(db, **filters)
    # 调用 _attempt_rows 获取 attempts，供后续业务分支继续处理。
    attempts = await _attempt_rows(db, **filters)
    # 准备 buckets，作为当前流程的中间状态或输出数据。
    buckets: dict[datetime, dict[str, Any]] = {}
    # 遍历 requests，逐项执行当前集合的处理逻辑。
    for row in requests:
        # 调用 _bucket_start 获取 bucket，供后续业务分支继续处理。
        bucket = _bucket_start(row.received_at, granularity, zone)
        # 调用 setdefault 获取 item，供后续业务分支继续处理。
        item = buckets.setdefault(
            bucket,
            {"requests": 0, "successes": 0, "errors": 0, "latencies": [], "routing_failures": 0},
        )
        # 准备 item['requests']，作为当前流程的中间状态或输出数据。
        item["requests"] += 1
        # 根据 row.status in SUCCESS_STATUSES and (not row.failure_code) 选择对应业务分支。
        if row.status in SUCCESS_STATUSES and not row.failure_code:
            # 准备 item['successes']，作为当前流程的中间状态或输出数据。
            item["successes"] += 1
        # 根据 row.status in TERMINAL_ERROR_STATUSES or row.failure_code 选择对应业务分支。
        if row.status in TERMINAL_ERROR_STATUSES or row.failure_code:
            # 准备 item['errors']，作为当前流程的中间状态或输出数据。
            item["errors"] += 1
            # 路由失败靠 failure_code 文本包含 route，不是独立状态。
            if row.failure_code and "route" in row.failure_code.lower():
                # 准备 item['routing_failures']，作为当前流程的中间状态或输出数据。
                item["routing_failures"] += 1
    # 遍历 attempts，逐项执行当前集合的处理逻辑。
    for attempt_row in attempts:
        # 调用 _bucket_start 获取 bucket，供后续业务分支继续处理。
        bucket = _bucket_start(attempt_row.prepared_at, granularity, zone)
        # 调用 setdefault 获取 item，供后续业务分支继续处理。
        item = buckets.setdefault(
            bucket,
            {"requests": 0, "successes": 0, "errors": 0, "latencies": [], "routing_failures": 0},
        )
        # 根据 attempt_row.latency_ms is not None 选择对应业务分支。
        if attempt_row.latency_ms is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            item["latencies"].append(attempt_row.latency_ms)
    # 准备 health_conditions，作为当前流程的中间状态或输出数据。
    health_conditions: list[Any] = []
    # 调用 get 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id = filters.get("enterprise_id")
    # 根据 enterprise_id is not None 选择对应业务分支。
    if enterprise_id is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        health_conditions.append(AccountHealthHourly.enterprise_id == enterprise_id)
    # 根据 filters.get('start_at') is not None 选择对应业务分支。
    if filters.get("start_at") is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        health_conditions.append(AccountHealthHourly.bucket_start >= filters["start_at"])
    # 根据 filters.get('end_at') is not None 选择对应业务分支。
    if filters.get("end_at") is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        health_conditions.append(AccountHealthHourly.bucket_start < filters["end_at"])
    # 调用 list 获取 health_rows，供后续业务分支继续处理。
    # Health samples share the request/attempt input budget and stable batch ordering.
    health_columns = [
        AccountHealthHourly.id,
        AccountHealthHourly.bucket_start,
        AccountHealthHourly.bucket_end,
        AccountHealthHourly.success_count,
        AccountHealthHourly.error_count,
    ]
    # 异步调用完成后保留 health_rows，供 _trends 后续步骤使用
    health_rows = await bounded_query_rows(
        db,
        select(AccountHealthHourly).where(*health_conditions).options(load_only(*health_columns, raiseload=True)),
        keys=[AccountHealthHourly.bucket_start, AccountHealthHourly.id],
        columns=health_columns,
        max_rows=settings.SLA_MAX_INPUT_ROWS,
    )
    # 准备 availability，作为当前流程的中间状态或输出数据。
    availability: dict[datetime, list[Decimal]] = {}
    # 遍历 health_rows，逐项执行当前集合的处理逻辑。
    for health_row in health_rows:
        # 调用 _bucket_start 获取 bucket，供后续业务分支继续处理。
        bucket = _bucket_start(health_row.bucket_start, granularity, zone)
        # 准备 denominator，作为当前流程的中间状态或输出数据。
        denominator = health_row.success_count + health_row.error_count
        # 调用 append 完成当前阶段的外部交互或状态处理。
        availability.setdefault(bucket, []).append(_decimal_ratio(health_row.success_count, denominator))
    # 准备 points，作为当前流程的中间状态或输出数据。
    points = []
    # 遍历 sorted(buckets.items())，逐项执行当前集合的处理逻辑。
    for bucket, item in sorted(buckets.items()):
        # 调用 get 获取 account_rates，供后续业务分支继续处理。
        account_rates = availability.get(bucket, [])
        # 调用 append 完成当前阶段的外部交互或状态处理。
        points.append(
            {
                "bucket_start": bucket,
                "requests": item["requests"],
                "success_rate": _decimal_ratio(item["successes"], item["requests"]),
                "error_rate": _decimal_ratio(item["errors"], item["requests"]),
                "p50_latency_ms": _percentile(item["latencies"], Decimal("0.50")),
                "p95_latency_ms": _percentile(item["latencies"], Decimal("0.95")),
                "p99_latency_ms": _percentile(item["latencies"], Decimal("0.99")),
                "routing_failures": item["routing_failures"],
                "account_availability_rate": (
                    sum(account_rates, Decimal("0")) / Decimal(len(account_rates)) if account_rates else None
                ),
            }
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "granularity": granularity,
        "points": points,
        **_freshness(
            [
                *(row.received_at for row in requests),
                *(row.bucket_end for row in health_rows),
            ],
            now=utc_now(),
        ),
    }


# 业务意图：把最近 500 条手动探测任务折叠成运营事件并分页。
async def events(
    db: AsyncSession,
    *,
    enterprise_id: int | None,
    page: int,
    per_page: int,
) -> dict[str, Any]:
    """把最近 500 条手动探测任务折叠成运营事件并分页。"""
    # 准备 job_conditions，作为当前流程的中间状态或输出数据。
    job_conditions = [SlaOperationJob.job_type == "probe"]
    # 根据 enterprise_id is not None 选择对应业务分支。
    if enterprise_id is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        job_conditions.append(SlaOperationJob.enterprise_id == enterprise_id)
    # 调用 list 获取 probe_rows，供后续业务分支继续处理。
    probe_rows = list(
        (
            await db.execute(
                select(SlaOperationJob).where(*job_conditions).order_by(SlaOperationJob.created_at.desc()).limit(500)
            )
        )
        .scalars()
        .all()
    )
    # 准备 normalized，作为当前流程的中间状态或输出数据。
    normalized: list[dict[str, Any]] = [
        {
            "id": f"probe:{row.id}",
            "event_type": "manual_probe",
            "severity": "info" if row.status == "succeeded" else "warning",
            "status": row.status,
            "scope_type": "enterprise" if row.enterprise_id is not None else "system",
            "scope_key": f"enterprise:{row.enterprise_id}" if row.enterprise_id is not None else "system",
            "message": row.error_code or "manual_probe",
            "occurred_at": row.finished_at or row.created_at,
            "alert_id": None,
            "audit_action": "sla.probe.create",
        }
        for row in probe_rows
    ]
    # 调用 sort 完成当前阶段的外部交互或状态处理。
    normalized.sort(key=lambda row: row["occurred_at"] or datetime.min, reverse=True)
    # 调用 len 获取 total，供后续业务分支继续处理。
    total = len(normalized)
    # 准备 start，作为当前流程的中间状态或输出数据。
    start = (page - 1) * per_page
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "items": normalized[start : start + per_page],
        "total": total,
        "page": page,
        "per_page": per_page,
        **_freshness((row["occurred_at"] for row in normalized), now=utc_now()),
    }


# 业务意图：对任务载荷做稳定 SHA-256，供幂等冲突检测。
def request_hash(payload: dict[str, Any]) -> str:
    """对任务载荷做稳定 SHA-256，供幂等冲突检测。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()


# 业务意图：按幂等键创建或复用 SLA 任务。
async def create_job(
    db: AsyncSession,
    *,
    user: User,
    enterprise_id: int | None,
    job_type: str,
    target_type: str,
    target_id: int | None,
    idempotency_key: str,
    filters: dict[str, Any],
    output_format: str | None = None,
) -> tuple[SlaOperationJob, bool]:
    """按幂等键创建或复用 SLA 任务。

    同一用户同一幂等键若哈希不同则视为冲突。

    Returns:
        (job, created) 二元组。

    Raises:
        ValueError: idempotency_conflict。
    """
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = {
        "enterprise_id": enterprise_id,
        "job_type": job_type,
        "target_type": target_type,
        "target_id": target_id,
        "filters": filters,
        "output_format": output_format,
    }
    # 调用 request_hash 获取 digest，供后续业务分支继续处理。
    digest = request_hash(payload)
    # 调用 scalar 获取 existing，供后续业务分支继续处理。
    existing = await db.scalar(
        select(SlaOperationJob).where(
            SlaOperationJob.requested_by == user.id,
            SlaOperationJob.idempotency_key == idempotency_key,
        )
    )
    # 根据 existing is not None 选择对应业务分支。
    if existing is not None:
        # 根据 existing.request_hash != digest 选择对应业务分支。
        if existing.request_hash != digest:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("idempotency_conflict")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return existing, False
    # 幂等重放沿用已受理任务；只有新任务在入队前核对当前 SLA 权益。
    await require_sla_operation(db)
    # 调用 SlaOperationJob 获取 job，供后续业务分支继续处理。
    job = SlaOperationJob(
        id=str(uuid.uuid4()),
        enterprise_id=enterprise_id,
        job_type=job_type,
        target_type=target_type,
        target_id=target_id,
        status="queued",
        idempotency_key=idempotency_key,
        request_hash=digest,
        requested_by=user.id,
        # 保存独立 JSON 安全副本，不改变用于幂等校验的原始请求及哈希协议。
        filter_snapshot=json_value(filters),
        output_format=output_format,
        version=1,
    )
    # 调用 add 完成当前阶段的外部交互或状态处理。
    db.add(job)
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await db.flush()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return job, True


# 业务意图：把任务记录转成 API 可读结构，含下载是否就绪。
def serialize_job(job: SlaOperationJob) -> dict[str, Any]:
    """把任务记录转成 API 可读结构，含下载是否就绪。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "id": job.id,
        "enterprise_id": job.enterprise_id,
        "job_type": job.job_type,
        "target_type": job.target_type,
        "target_id": job.target_id,
        "status": job.status,
        "filter_snapshot": job.filter_snapshot,
        "result_snapshot": job.result_snapshot,
        "output_format": job.output_format,
        "file_sha256": job.file_sha256,
        "download_ready": job.status == "succeeded" and bool(job.object_key),
        "error_code": job.error_code,
        "error_detail": job.error_detail,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
        "expires_at": job.expires_at,
        "created_at": job.created_at,
    }


# 业务意图：Run operator-requested local health checks without an account state machine.
async def _execute_probe_job(db: AsyncSession, job: SlaOperationJob) -> None:
    """Run operator-requested local health checks without an account state machine."""
    # 准备 condition，作为当前流程的中间状态或输出数据。
    condition = ProviderAccount.id == job.target_id
    # 根据 job.target_type != 'provider_account' 选择对应业务分支。
    if job.target_type != "provider_account":
        # 调用 in_ 获取 condition，供后续业务分支继续处理。
        condition = ProviderAccount.id.in_(
            select(AccountPoolMembership.account_id).where(
                AccountPoolMembership.pool_id == job.target_id,
                AccountPoolMembership.enabled.is_(True),
            )
        )
    # 根据 job.enterprise_id is not None 选择对应业务分支。
    if job.enterprise_id is not None:
        # 调用 and_ 获取 condition，供后续业务分支继续处理。
        condition = and_(condition, ProviderAccount.enterprise_id == job.enterprise_id)
    # 调用 all 获取 rows，供后续业务分支继续处理。
    rows = (
        await db.execute(
            select(ProviderAccount, Provider.provider_type)
            .join(Provider, Provider.id == ProviderAccount.provider_id)
            .where(condition)
            .order_by(ProviderAccount.id)
            .limit(100)
        )
    ).all()
    # 准备 items，作为当前流程的中间状态或输出数据。
    items = []
    # 遍历 rows，逐项执行当前集合的处理逻辑。
    for account, provider_type in rows:
        # 准备 (account_id, provider_id)，作为当前流程的中间状态或输出数据。
        account_id, provider_id = account.id, account.provider_id
        # 调用 utc_now 获取 started_at，供后续业务分支继续处理。
        started_at = utc_now()
        # 根据 provider_type in LOCAL_PROVIDER_TYPES and account.manual_status == 'enabled' 选择对应业务分支。
        if provider_type in LOCAL_PROVIDER_TYPES and account.manual_status == "enabled":
            # probe_account owns its transaction; keep the SLA job session intact.
            async with async_session() as probe_db:
                # 调用 get 获取 probe_target，供后续业务分支继续处理。
                probe_target = await probe_db.get(ProviderAccount, account_id)
                # 根据 probe_target is None or probe_target.manual_status != 'enabled' 选择对应业务分支。
                if probe_target is None or probe_target.manual_status != "enabled":
                    # 准备 result，作为当前流程的中间状态或输出数据。
                    result = {
                        "status": "unavailable",
                        "diagnostic_code": "probe_target_not_found",
                        "safe_message": "Local account is no longer available",
                    }
                # 处理前置分支未命中后的兜底路径，并完成必要收尾。
                else:
                    # 调用 probe_account 获取 result，供后续业务分支继续处理。
                    result = await probe_account(probe_db, probe_target)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 准备 result，作为当前流程的中间状态或输出数据。
            result = {
                "status": "unavailable",
                "diagnostic_code": "remote_health_probe_not_configured",
                "safe_message": "Use the read-only quota connection test for remote providers",
            }
        # 调用 append 完成当前阶段的外部交互或状态处理。
        items.append(
            {
                "account_id": account_id,
                "provider_id": provider_id,
                "status": "succeeded" if result["status"] == "healthy" else "failed",
                "reason_code": result["diagnostic_code"],
                "message": result["safe_message"],
                "started_at": started_at.isoformat(),
                "finished_at": utc_now().isoformat(),
            }
        )
    # 准备 job.result_snapshot，作为当前流程的中间状态或输出数据。
    job.result_snapshot = {"items": items}
    # 根据 not items 选择对应业务分支。
    if not items:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("probe_target_not_found")
    # 根据 all((item['status'] == 'failed' for item in items)) 选择对应业务分支。
    if all(item["status"] == "failed" for item in items):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("probe_failed")


# 业务意图：组装 SLA 报表预览：摘要、趋势、健康明细与统计窗口。
@bounded_work
async def _report_preview(db: AsyncSession, filters: dict[str, Any]) -> dict[str, Any]:
    """组装 SLA 报表预览：摘要、趋势、健康明细与统计窗口。"""
    # 准备 query_filters，作为当前流程的中间状态或输出数据。
    query_filters = {
        key: filters.get(key)
        for key in (
            "enterprise_id",
            "start_at",
            "end_at",
            "provider_id",
            "pool_id",
            "account_id",
            "model_id",
            "protocol",
        )
    }
    zone = filters.get("timezone") or await business_timezone(db, filters.get("enterprise_id"))
    report_summary = await _summary(db, **query_filters)
    # 趋势与摘要共享已准入的同一筛选快照。
    report_trends = await _trends(
        db,
        timezone=zone,
        granularity=filters.get("granularity", "day"),
        **query_filters,
    )
    # 健康明细复用组合计算，不将新操作门禁施加于已受理任务收尾。
    health = await _account_health_rows(
        db,
        enterprise_id=filters.get("enterprise_id"),
        provider_id=filters.get("provider_id"),
        pool_id=filters.get("pool_id"),
        account_id=filters.get("account_id"),
        page=1,
        per_page=200,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "summary": report_summary,
        "trends": report_trends["points"],
        "account_health": health["items"],
        "statistical_window": {
            "start_at": filters.get("start_at"),
            "end_at": filters.get("end_at"),
            "timezone": zone,
        },
        "watermark_at": report_summary["watermark_at"],
        "data_fresh_until": report_summary["data_fresh_until"],
        "is_stale": report_summary["is_stale"],
        "definition_version": DEFINITION_VERSION,
    }


# 业务意图：把 object_key 解析到导出目录内的绝对路径，拒绝目录穿越。
def _report_path(job: SlaOperationJob) -> Path:
    """把 object_key 解析到导出目录内的绝对路径，拒绝目录穿越。"""
    # 根据 not job.object_key 选择对应业务分支。
    if not job.object_key:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise FileNotFoundError("sla_report_not_ready")
    # 调用 resolve 获取 root，供后续业务分支继续处理。
    root = Path(settings.EXPORT_OUTPUT_DIRECTORY).resolve()
    # 调用 resolve 获取 path，供后续业务分支继续处理。
    path = (root / job.object_key).resolve()
    # 根据 root != path and root not in path.parents 选择对应业务分支。
    if root != path and root not in path.parents:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise FileNotFoundError("sla_report_path_invalid")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return path


# 业务意图：返回已生成报表路径，文件不存在则报错。
def report_path(job: SlaOperationJob) -> Path:
    """返回已生成报表路径，文件不存在则报错。"""
    # 调用 _report_path 获取 path，供后续业务分支继续处理。
    path = _report_path(job)
    # 根据 not path.is_file() 选择对应业务分支。
    if not path.is_file():
        # 显式终止当前流程并向上层传递可识别的错误。
        raise FileNotFoundError("sla_report_missing")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return path


# 业务意图：把预览写成 json 或 csv，并记录 sha256 与 7 天过期时间。
@bounded_work
async def _write_report_job(db: AsyncSession, job: SlaOperationJob) -> None:
    """把预览写成 json 或 csv，并记录 sha256 与 7 天过期时间。"""
    # JSON 读取后的时间为字符串；查询前恢复 UTC datetime，保持预览与异步报告的时间窗一致。
    filters = dict(job.filter_snapshot or {})
    # 逐轮处理 此处限定的输入，使 _write_report_job 按声明的范围推进
    for field in ("start_at", "end_at"):
        # 经 filters.get 取得 value，供 _write_report_job 后续步骤使用
        value = filters.get(field)
        # 依据 isinstance、value、str 区分处理路径，保证 _write_report_job 只执行适用分支
        if isinstance(value, str):
            # 经 db_datetime 取得 filters[field]，供 _write_report_job 后续步骤使用
            filters[field] = db_datetime(datetime.fromisoformat(value))
    # 仅转换执行副本，持久化快照仍使用 ISO 时间。
    # 持久任务已受理，复用计算入口完成原有责任。
    payload = await _report_preview(db, filters)
    # 准备 output_dir，作为当前流程的中间状态或输出数据。
    output_dir = Path(settings.EXPORT_OUTPUT_DIRECTORY) / "sla"
    # 调用 mkdir 完成当前阶段的外部交互或状态处理。
    output_dir.mkdir(parents=True, exist_ok=True)
    # 准备 suffix，作为当前流程的中间状态或输出数据。
    suffix = job.output_format or "csv"
    # 准备 path，作为当前流程的中间状态或输出数据。
    path = output_dir / f"{job.id}.{suffix}"
    # 根据 suffix == 'json' 选择对应业务分支。
    if suffix == "json":
        # 调用 write_text 完成当前阶段的外部交互或状态处理。
        with atomic_text_output(path) as handle:
            # 通过 json.dump 交付 _write_report_job 的输出，使调用方或后续步骤取得结果
            json.dump(payload, handle, ensure_ascii=False, default=str, indent=2)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 准备 summary_row，作为当前流程的中间状态或输出数据。
        summary_row = payload["summary"]
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with atomic_text_output(path, bom=True) as handle:
            # 调用 DictWriter 获取 writer，供后续业务分支继续处理。
            writer = csv.DictWriter(
                handle,
                fieldnames=[
                    "definition_version",
                    "start_at",
                    "end_at",
                    "timezone",
                    "watermark_at",
                    "data_fresh_until",
                    "is_stale",
                    "requests",
                    "success_rate",
                    "error_rate",
                    "p50_latency_ms",
                    "p95_latency_ms",
                    "p99_latency_ms",
                    "healthy_accounts",
                    "unavailable_pools",
                ],
            )
            # 调用 writeheader 完成当前阶段的外部交互或状态处理。
            writer.writeheader()
            # 调用 writerow 完成当前阶段的外部交互或状态处理。
            writer.writerow(
                {
                    "definition_version": DEFINITION_VERSION,
                    "start_at": payload["statistical_window"]["start_at"],
                    "end_at": payload["statistical_window"]["end_at"],
                    "timezone": payload["statistical_window"]["timezone"],
                    "watermark_at": payload["watermark_at"],
                    "data_fresh_until": payload["data_fresh_until"],
                    "is_stale": payload["is_stale"],
                    "requests": summary_row["requests"],
                    "success_rate": summary_row["success_rate"],
                    "error_rate": summary_row["error_rate"],
                    "p50_latency_ms": summary_row["p50_latency_ms"],
                    "p95_latency_ms": summary_row["p95_latency_ms"],
                    "p99_latency_ms": summary_row["p99_latency_ms"],
                    "healthy_accounts": summary_row["healthy_accounts"],
                    "unavailable_pools": summary_row["unavailable_pools"],
                }
            )
    # 调用 str 获取 job.object_key，供后续业务分支继续处理。
    job.object_key = str(path.relative_to(Path(settings.EXPORT_OUTPUT_DIRECTORY)))
    # 调用 hexdigest 获取 job.file_sha256，供后续业务分支继续处理。
    job.file_sha256 = file_sha256(path)
    # 结果中的 Decimal 与时间水位也必须先转成 JSON，避免文件已生成但最终提交失败。
    job.result_snapshot = json_value(
        {
            "summary": payload["summary"],
            "watermark_at": payload["watermark_at"],
            "data_fresh_until": payload["data_fresh_until"],
            "is_stale": payload["is_stale"],
            "definition_version": DEFINITION_VERSION,
        }
    )
    # 准备 job.expires_at，作为当前流程的中间状态或输出数据。
    job.expires_at = utc_now() + REPORT_TTL


# 业务意图：清理过期报表并领取 queued 任务执行探测或出报。
async def run_sla_operation_jobs_pass(db: AsyncSession, *, batch_size: int = 20) -> dict[str, int]:
    """清理过期报表并领取 queued 任务执行探测或出报。

    领取使用 skip_locked，避免多 worker 重复执行。
    """
    # 调用 utc_now 获取 now，供后续业务分支继续处理。
    now = utc_now()
    # 调用 list 获取 expired，供后续业务分支继续处理。
    expired = list(
        (
            await db.execute(
                select(SlaOperationJob).where(
                    SlaOperationJob.status == "succeeded",
                    SlaOperationJob.expires_at.is_not(None),
                    SlaOperationJob.expires_at <= now,
                )
            )
        )
        .scalars()
        .all()
    )
    # 遍历 expired，逐项执行当前集合的处理逻辑。
    for job in expired:
        # 根据 job.object_key 选择对应业务分支。
        if job.object_key:
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 _report_path 获取 path，供后续业务分支继续处理。
                path = _report_path(job)
                # 根据 path.exists() 选择对应业务分支。
                if path.exists():
                    # 调用 unlink 完成当前阶段的外部交互或状态处理。
                    path.unlink()
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except OSError as exc:
                # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
                log_item_result(
                    "failed",
                    entity="sla_report_cleanup",
                    identifiers={"job_id": job.id, "enterprise_id": job.enterprise_id},
                    reason_code="report_file_cleanup_failed",
                    error=exc,
                )
        # 准备 job.status，作为当前流程的中间状态或输出数据。
        job.status = "expired"
        # 准备 job.object_key，作为当前流程的中间状态或输出数据。
        job.object_key = None
        # 准备 job.version，作为当前流程的中间状态或输出数据。
        job.version += 1
    # 调用 list 获取 jobs，供后续业务分支继续处理。
    jobs = list(
        (
            await db.execute(
                select(SlaOperationJob)
                .where(SlaOperationJob.status == "queued")
                .order_by(SlaOperationJob.created_at)
                .limit(batch_size)
                # 多 worker 跳过已锁定任务，防止重复探测/出报。
                .with_for_update(skip_locked=True)
            )
        )
        .scalars()
        .all()
    )
    # 准备 completed，作为当前流程的中间状态或输出数据。
    completed = 0
    # 准备 failed，作为当前流程的中间状态或输出数据。
    failed = 0
    # 遍历 jobs，逐项执行当前集合的处理逻辑。
    for job in jobs:
        # 准备 job_ids，作为当前流程的中间状态或输出数据。
        job_ids = {"job_id": job.id, "enterprise_id": job.enterprise_id, "job_type": job.job_type}
        # 准备 job.status，作为当前流程的中间状态或输出数据。
        job.status = "running"
        # 调用 utc_now 获取 job.started_at，供后续业务分支继续处理。
        job.started_at = utc_now()
        # 准备 job.version，作为当前流程的中间状态或输出数据。
        job.version += 1
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 根据 job.job_type == 'probe' 选择对应业务分支。
            if job.job_type == "probe":
                # 调用 _execute_probe_job 完成当前阶段的外部交互或状态处理。
                await _execute_probe_job(db, job)
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 调用 _write_report_job 完成当前阶段的外部交互或状态处理。
                await _write_report_job(db, job)
            # 准备 job.status，作为当前流程的中间状态或输出数据。
            job.status = "succeeded"
            # 准备 completed，作为当前流程的中间状态或输出数据。
            completed += 1
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception as exc:
            # 准备 job.status，作为当前流程的中间状态或输出数据。
            job.status = "failed"
            # 准备 job.error_code，作为当前流程的中间状态或输出数据。
            job.error_code = str(exc)[:64] or type(exc).__name__[:64]
            # 准备 job.error_detail，作为当前流程的中间状态或输出数据。
            job.error_detail = type(exc).__name__
            # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
            log_item_result(
                "failed",
                entity="sla_job",
                identifiers=job_ids,
                error=exc,
            )
            # 准备 failed，作为当前流程的中间状态或输出数据。
            failed += 1
        # 调用 utc_now 获取 job.finished_at，供后续业务分支继续处理。
        job.finished_at = utc_now()
        # 准备 job.version，作为当前流程的中间状态或输出数据。
        job.version += 1
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {"completed": completed, "failed": failed, "expired": len(expired)}


# 业务意图：创建企业级 SLA 周期报表计划，下次执行时间为当前。
async def create_report_schedule(
    db: AsyncSession,
    *,
    enterprise_id: int,
    name: str,
    frequency: str,
    timezone_name: str,
    output_format: str,
    notification_channel_id: int | None,
    filters: dict[str, Any],
) -> ExportSchedule:
    """创建企业级 SLA 周期报表计划，下次执行时间为当前。"""
    # 构造日程前检查，绕过 HTTP 的服务调用仍遵守组件准入。
    await require_report_delivery(db, {"report_type": "sla"})
    # 准备 code，作为当前流程的中间状态或输出数据。
    code = f"sla-{uuid.uuid4().hex[:16]}"
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = {"report_type": "sla", **filters}
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return ExportSchedule(
        enterprise_id=enterprise_id,
        notification_channel_id=notification_channel_id,
        schedule_code=code,
        name=name,
        scope_type="enterprise",
        scope_key=f"enterprise:{enterprise_id}",
        filter_spec=payload,
        filter_hash=bytes.fromhex(request_hash(payload)),
        frequency=frequency,
        schedule_spec={"definition_version": DEFINITION_VERSION},
        timezone=timezone_name,
        format=output_format,
        # New schedules first run at the next complete natural-period boundary.
        next_run_at=business_period(
            utc_now(), timezone_name, {"daily": "today", "weekly": "week", "monthly": "month"}[frequency]
        )[1],
        status="active",
        version=1,
    )


# 业务意图：按计划频率回看窗口并写出周期报表。
async def write_scheduled_report(
    db: AsyncSession,
    schedule: ExportSchedule,
    now: datetime,
) -> Path:
    """按计划频率回看窗口并写出周期报表。

    月周期按计划快照中的业务时区计算自然月。
    """
    # 调用 dict 获取 filters，供后续业务分支继续处理。
    # 直接周期文件生成同样执行准入，人工历史报告不经过此守卫。
    await require_report_delivery(db, {"report_type": "sla"})
    # 经 dict 取得 filters，供 write_scheduled_report 后续步骤使用
    filters = dict(schedule.filter_spec or {})
    # 调用 pop 完成当前阶段的外部交互或状态处理。
    filters.pop("report_type", None)
    # 准备 filters['enterprise_id']，作为当前流程的中间状态或输出数据。
    filters["enterprise_id"] = schedule.enterprise_id
    # 调用 setdefault 完成当前阶段的外部交互或状态处理。
    filters.setdefault("granularity", "day")
    # 调用 setdefault 完成当前阶段的外部交互或状态处理。
    # Use logical due boundaries for identical retries and natural-month coverage.
    start, end = schedule_period(schedule, now)
    # 保存 filters['start_at'] 的阶段状态，供 write_scheduled_report 后续判断与输出复用
    filters["start_at"] = start
    # 保存 filters['end_at'] 的阶段状态，供 write_scheduled_report 后续判断与输出复用
    filters["end_at"] = end
    # 保存 filters['timezone'] 的阶段状态，供 write_scheduled_report 后续判断与输出复用
    filters["timezone"] = schedule.timezone
    # 本次周期执行已在入口检查 SLA 与分发权益，组合计算不重复准入。
    payload = await _report_preview(db, filters)
    # 准备 output_dir，作为当前流程的中间状态或输出数据。
    output_dir = Path(settings.EXPORT_OUTPUT_DIRECTORY) / "sla-scheduled"
    # 调用 mkdir 完成当前阶段的外部交互或状态处理。
    output_dir.mkdir(parents=True, exist_ok=True)
    # 准备 path，作为当前流程的中间状态或输出数据。
    path = output_dir / f"{schedule_stem(schedule.enterprise_id, schedule.id, now)}.{schedule.format}"
    # 根据 schedule.format == 'json' 选择对应业务分支。
    if schedule.format == "json":
        # 调用 write_text 完成当前阶段的外部交互或状态处理。
        with atomic_text_output(path) as handle:
            # 通过 json.dump 交付 write_scheduled_report 的输出，使调用方或后续步骤取得结果
            json.dump(payload, handle, ensure_ascii=False, default=str, indent=2)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with atomic_text_output(path, bom=True) as handle:
            # 调用 DictWriter 获取 writer，供后续业务分支继续处理。
            writer = csv.DictWriter(handle, fieldnames=list(payload["summary"].keys()))
            # 调用 writeheader 完成当前阶段的外部交互或状态处理。
            writer.writeheader()
            # 调用 writerow 完成当前阶段的外部交互或状态处理。
            writer.writerow(payload["summary"])
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return path


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "DEFINITION_VERSION",
    "account_health_rows",
    "create_job",
    "create_report_schedule",
    "events",
    "report_path",
    "report_preview",
    "run_sla_operation_jobs_pass",
    "serialize_job",
    "summary",
    "trends",
    "write_scheduled_report",
]
