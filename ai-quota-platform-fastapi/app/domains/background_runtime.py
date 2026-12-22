"""Durable background pipeline for analytics, exports, and retained jobs.

后台流水线：订阅生命周期、用量聚合、outbox 投递、成本补偿、导出调度与 SLA/审计任务。任务按批次 skip_locked，失败重试不阻断主循环。
"""

# 模块说明：实现 background_runtime 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime, timedelta 依赖，使 background_runtime 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 hashlib 依赖，使 background_runtime 使用标准接口完成其职责
import hashlib

# 装配 Path 依赖，使 background_runtime 使用标准接口完成其职责
from pathlib import Path
from typing import Any

# Health projections aggregate bounded scalar output instead of loading attempt payloads.
from sqlalchemy import case, delete, exists, func, or_, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import load_only

# 复用共享边界 app.background.item_logging，避免在本模块复制其规则
from app.background.item_logging import item_scope, log_item_result

# 复用共享边界 app.background.results，避免在本模块复制其规则
from app.background.results import record_pass_counts

# Optional timing retains only fixed labels and identifier digests.
from app.core import performance

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import async_session

# 复用共享边界 app.core.event_context，避免在本模块复制其规则
from app.core.event_context import event_context

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import OutboxEvent, ProviderAttempt, UsageRecord

# 复用共享边界 app.domains.alerting.transports，避免在本模块复制其规则
from app.domains.alerting.transports import deliver_smtp, deliver_webhook

# 复用共享边界 app.domains.analytics.models，避免在本模块复制其规则
from app.domains.analytics.models import (
    AccountHealthHourly,
    UsageStatement,
    UsageStatementLine,
)

# 复用共享边界 app.utils.bulk，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError

# 复用共享边界 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import ExportSchedule, NotificationChannel

# 复用共享边界 app.domains.configuration.secrets，避免在本模块复制其规则
from app.domains.configuration.secrets import read_configuration_secret
from app.domains.cost_postings import PostingTotals, PostingWindow, posting_fields

# 复用共享边界 app.domains.costing.application，避免在本模块复制其规则
from app.domains.costing.application import SubscriptionClosingService

# 复用共享边界 app.domains.costing.background，避免在本模块复制其规则
from app.domains.costing.background import SubscriptionLifecycleWorker, UsageValuedCostingConsumer

# 复用共享边界 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import CloseUnitRef, CostingError

# 复用共享边界 app.domains.costing.lifecycle，避免在本模块复制其规则
from app.domains.costing.lifecycle import SqlAlchemySubscriptionLifecycle

# 复用共享边界 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import (
    SubscriptionBillingCycle,
    SubscriptionCostPeriod,
    UsageCostProjection,
)

# 复用共享边界 app.domains.costing.repository，避免在本模块复制其规则
from app.domains.costing.repository import (
    SqlAlchemyCostingRepository,
    SqlAlchemyCostingUnitOfWorkFactory,
)
from app.domains.export_delivery import EVENT as EMAIL_EXPORT
from app.domains.export_delivery import run_email_export_pass

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 新周期任务开始前检查，已承接的投递和基础通知收尾继续原流程。
from app.domains.platform.services.licensing_enforcement import require_report_delivery

# Shared calendar preserves month-end anchors, DST behavior and stable export windows.
from app.domains.schedule_calendar import next_run as _next_run

# 复用共享边界 app.domains.schedule_calendar，避免在本模块复制其规则
from app.domains.schedule_calendar import schedule_period as _schedule_period

# 复用共享边界 app.domains.usage_aggregation，避免在本模块复制其规则
from app.domains.usage_aggregation import (
    CostTotals,
    UsageTotals,
    rebuild_usage_buckets,
)

# 单条重试、报表导出和批量投影共享同一组金额与时间规则。
from app.domains.usage_aggregation import (
    _cost_measures as _cost_measures,
)

# 复用共享边界 app.domains.usage_aggregation，避免在本模块复制其规则
from app.domains.usage_aggregation import (
    _hash as _hash,
)

# 复用共享边界 app.domains.usage_aggregation，避免在本模块复制其规则
from app.domains.usage_aggregation import (
    _signed as _signed,
)

# 复用共享边界 app.domains.usage_aggregation，避免在本模块复制其规则
from app.domains.usage_aggregation import (
    _update_watermark as _update_watermark,
)

# 复用共享边界 app.domains.usage_aggregation，避免在本模块复制其规则
from app.domains.usage_aggregation import (
    _usage_measures as _usage_measures,
)
from app.utils import bulk
from app.utils.bulk import bounded_work

# 复用共享边界 app.utils.file_io，避免在本模块复制其规则
from app.utils.file_io import file_sha256

# 复用共享边界 app.utils.record_export，避免在本模块复制其规则
from app.utils.record_export import archived_record_writer, record_file_writer, schedule_stem

# 复用共享边界 app.utils.serialization，避免在本模块复制其规则
from app.utils.serialization import json_value

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_naive_now as _now


# 业务意图：物化订阅周期并处理迟到入账窗口。
async def run_subscription_lifecycle_pass() -> dict[str, int]:
    """物化订阅周期并处理迟到入账窗口。

    使用当前 UTC 时间和配置的物化 horizon 调用 lifecycle worker，并把 worker 返回
    的创建/就绪数量及其他明细写入当前 Poller pass 的计数上下文。
    """

    # 调用 SqlAlchemySubscriptionLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = SqlAlchemySubscriptionLifecycle(
        async_session,
        late_arrival_grace_seconds=settings.SUBSCRIPTION_LATE_ARRIVAL_GRACE_SECONDS,
    )
    # 调用 run_once 获取 result，供后续业务分支继续处理。
    result = await SubscriptionLifecycleWorker(lifecycle).run_once(
        at=datetime.now(UTC),
        horizon_days=settings.SUBSCRIPTION_MATERIALIZATION_HORIZON_DAYS,
    )
    # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
    record_pass_counts(succeeded=result["created"] + result["ready"], details=result)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result


# 业务意图：Close typed cycle/period units in bounded, re-entrant chunks.
async def run_subscription_closing_pass(*, limit: int = 100) -> dict[str, int]:
    """Close typed cycle/period units in bounded, re-entrant chunks.

    有界可重入关账；savepoint 隔离单条失败，SKIP LOCKED 防止双关。
    """

    # 把调用方批量大小限制在 1 到 5000，避免单个事务锁住无限数量的关账单元。
    counts = {"closed": 0, "closing": 0, "failed": 0}
    # 调用 max 获取 bounded_limit，供后续业务分支继续处理。
    bounded_limit = max(1, min(limit, 5000))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session, session.begin():
        # 准备 references，作为当前流程的中间状态或输出数据。
        references: list[CloseUnitRef] = []
        # 先锁定已有成本周期；排序保证同一批次优先处理最早结束的周期。
        periods = (
            (
                await session.execute(
                    select(SubscriptionCostPeriod.id)
                    .where(SubscriptionCostPeriod.status.in_(("ready", "closing", "failed")))
                    .order_by(SubscriptionCostPeriod.period_end, SubscriptionCostPeriod.id)
                    .limit(bounded_limit)
                    .with_for_update(skip_locked=True)
                )
            )
            .scalars()
            .all()
        )
        # 调用 extend 完成当前阶段的外部交互或状态处理。
        references.extend(CloseUnitRef.cost_period(int(unit_id)) for unit_id in periods)
        # 调用 max 获取 remaining，供后续业务分支继续处理。
        remaining = max(0, bounded_limit - len(references))
        # 只有周期查询未填满批次时，才补充没有子成本周期的 billing cycle。
        if remaining:
            # 调用 exists 获取 child_exists，供后续业务分支继续处理。
            child_exists = exists(
                select(SubscriptionCostPeriod.id).where(
                    SubscriptionCostPeriod.subscription_cycle_id == SubscriptionBillingCycle.id
                )
            )
            # 调用 all 获取 cycles，供后续业务分支继续处理。
            cycles = (
                (
                    await session.execute(
                        select(SubscriptionBillingCycle.id)
                        .where(
                            SubscriptionBillingCycle.status.in_(("ready", "closing", "failed")),
                            ~child_exists,
                        )
                        .order_by(
                            SubscriptionBillingCycle.period_end,
                            SubscriptionBillingCycle.id,
                        )
                        .limit(remaining)
                        .with_for_update(skip_locked=True)
                    )
                )
                .scalars()
                .all()
            )
            # 调用 extend 完成当前阶段的外部交互或状态处理。
            references.extend(CloseUnitRef.billing_cycle(int(unit_id)) for unit_id in cycles)

        # 认领锁保持到结果落库。savepoint 让一条坏数据不影响同批其余单。
        # Keep the SKIP LOCKED claim until each unit's result is durable.  A
        # savepoint isolates one malformed unit without releasing the remaining
        # claims to a competing worker.
        # 每个引用在独立 savepoint 中运行；成功结果 flush 后才计入本批统计。
        for reference in references:
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            with item_scope(reference.kind, {"unit_id": reference.unit_id}):
                # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
                try:
                    # 在受控上下文中执行操作，退出时自动释放或提交资源。
                    async with session.begin_nested():
                        # 调用 run_batch 获取 result，供后续业务分支继续处理。
                        result = await SubscriptionClosingService(SqlAlchemyCostingRepository(session)).run_batch(
                            reference, at=datetime.now(UTC)
                        )
                        # 调用 flush 完成当前阶段的外部交互或状态处理。
                        await session.flush()
                    # 准备 counts[result.status]，作为当前流程的中间状态或输出数据。
                    counts[result.status] += 1
                    # 根据 result.status != 'closed' 选择对应业务分支。
                    if result.status != "closed":
                        # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
                        log_item_result(
                            "failed" if result.status == "failed" else "pending",
                            entity=reference.kind,
                            identifiers={"unit_id": reference.unit_id},
                            reason_code="subscription_closing_" + result.status,
                            routine=result.status == "closing",
                        )
                # 捕获当前阶段的失败并按统一错误语义向上层传递。
                except CostingError as error:
                    # 可预期的成本业务错误转成 failed 状态；单条失败不回滚同批其他已处理单元。
                    async with session.begin_nested():
                        # 准备 model，作为当前流程的中间状态或输出数据。
                        model = (
                            await session.get(SubscriptionCostPeriod, reference.unit_id)
                            if reference.kind == "cost_period"
                            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                            else await session.get(SubscriptionBillingCycle, reference.unit_id)
                        )
                        # 记录仍存在时推进版本并标记失败；缺失行无需额外写入。
                        if model is not None:
                            # 准备 model.status，作为当前流程的中间状态或输出数据。
                            model.status = "failed"
                            # 准备 model.version，作为当前流程的中间状态或输出数据。
                            model.version += 1
                            # 调用 flush 完成当前阶段的外部交互或状态处理。
                            await session.flush()
                    # 准备 counts['failed']，作为当前流程的中间状态或输出数据。
                    counts["failed"] += 1
                    # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
                    log_item_result(
                        "failed",
                        entity=reference.kind,
                        identifiers={"unit_id": reference.unit_id},
                        reason_code=error.code,
                        error=error,
                    )
    # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
    record_pass_counts(
        claimed=len(references),
        succeeded=counts["closed"],
        failed=counts["failed"],
        pending=counts["closing"],
        details=counts,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return counts


# 业务意图：清除分钟、秒和微秒，把时间对齐到所在 UTC 小时桶起点。
def _hour(value: datetime) -> datetime:
    """清除分钟、秒和微秒，把时间对齐到所在 UTC 小时桶起点。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.replace(minute=0, second=0, microsecond=0)


# 单事件回退与直接调用共用批重建，保持一个事实/成本计算入口。
async def _rebuild_usage_bucket(session, *, enterprise_id: int, bucket_start: datetime) -> None:
    """Rebuild one hour and its day in the caller's transaction."""
    # Sample once without introducing a nested transaction or independent projection commit.
    await rebuild_usage_buckets(session, {(enterprise_id, bucket_start)}, watermark_at=_now())


# 业务意图：按小时重算供应商账户健康；无尝试时删除旧桶并结束。
async def _rebuild_account_health_bucket(
    session,
    *,
    enterprise_id: int,
    account_id: int,
    bucket_start: datetime,
) -> None:
    """按小时重算供应商账户健康；无尝试时删除旧桶并结束。"""

    # 同次重建共用采样时刻，开放时间桶的新鲜度不得晚于水位。
    watermark_at = _now()
    # 准备 bucket_end，作为当前流程的中间状态或输出数据。
    bucket_end = bucket_start + timedelta(hours=1)
    # SQL 保留原成功/在途/错误分类，避免将 pricing/raw_usage 等大字段搬入 Python。
    terminal_success = {"succeeded", "partial", "unknown_usage"}
    # 经 Await.one 取得 totals，供 _rebuild_account_health_bucket 后续步骤使用
    totals = (
        await session.execute(
            select(
                func.count().label("requests"),
                func.sum(case((ProviderAttempt.status.in_(terminal_success), 1), else_=0)).label("successes"),
                func.sum(case((ProviderAttempt.status.not_in(terminal_success | {"started"}), 1), else_=0)).label(
                    "errors"
                ),
                func.sum(case((ProviderAttempt.status_code == 429, 1), else_=0)).label("rate_limited"),
                func.sum(case((ProviderAttempt.attempt_no > 1, 1), else_=0)).label("failovers"),
                func.coalesce(func.sum(ProviderAttempt.latency_ms), 0).label("latency_total"),
                func.coalesce(func.max(ProviderAttempt.latency_ms), 0).label("latency_max"),
            ).where(
                ProviderAttempt.enterprise_id == enterprise_id,
                ProviderAttempt.account_id == account_id,
                ProviderAttempt.dispatch_started_at >= bucket_start,
                ProviderAttempt.dispatch_started_at < bucket_end,
            )
        )
    ).one()
    # 调用 execute 完成当前阶段的外部交互或状态处理。
    await session.execute(
        delete(AccountHealthHourly).where(
            AccountHealthHourly.enterprise_id == enterprise_id,
            AccountHealthHourly.provider_account_id == account_id,
            AccountHealthHourly.bucket_start == bucket_start,
        )
    )
    # 先删旧桶；没有新尝试时删除即完成，避免留下过期的健康快照。
    if not totals.requests:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return
    # 准备 dimensions，作为当前流程的中间状态或输出数据。
    dimensions = {"provider_account_id": account_id}
    # 调用 _hash 获取 identity，供后续业务分支继续处理。
    identity = _hash(dimensions)
    # 调用 add 完成当前阶段的外部交互或状态处理。
    session.add(
        AccountHealthHourly(
            enterprise_id=enterprise_id,
            scope_type="provider_account",
            scope_key=str(account_id),
            dimension_hash=identity,
            filter_hash=identity,
            dimensions=dimensions,
            provider_account_id=account_id,
            bucket_start=bucket_start,
            bucket_end=bucket_end,
            request_count=int(totals.requests),
            success_count=int(totals.successes),
            error_count=int(totals.errors),
            rate_limited_count=int(totals.rate_limited),
            failover_count=int(totals.failovers),
            circuit_open_count=0,
            quota_probe_count=0,
            quota_probe_error_count=0,
            latency_total_ms=int(totals.latency_total),
            latency_max_ms=int(totals.latency_max),
            concurrency_peak=1,
            five_hour_utilization=None,
            weekly_utilization=None,
            monthly_utilization=None,
            earliest_retry_at=None,
            watermark_at=watermark_at,
            data_fresh_until=min(bucket_end, watermark_at),
            is_stale=False,
            data_quality="exact",
            version=1,
        )
    )
    # 调用 _update_watermark 完成当前阶段的外部交互或状态处理。
    await _update_watermark(
        session,
        enterprise_id=enterprise_id,
        aggregate_name="account_health",
        watermark_at=watermark_at,
        data_fresh_until=min(bucket_end, watermark_at),
    )


# 业务意图：消费一条 outbox：成本入账、用量桶与账户健康重建。
async def _process_outbox_event(
    session,
    event: OutboxEvent,
    *,
    usage_buckets: set[tuple[int, datetime]] | None = None,
    health_buckets: set[tuple[int, int, datetime]] | None = None,
    consume_cost: bool = True,
) -> None:
    """消费一条 outbox：成本入账、用量桶与账户健康重建。

    业务副作用仍由外层 dispatch 事务提交；本函数只根据事件类型消费成本、找出
    受影响的用量/尝试并重建对应投影。
    """

    # usage_valued 事件交给 costing consumer，使用 event_id/payload_hash 保持其幂等边界。
    if event.event_type == "cost_posted":
        bucket = _hour(datetime.fromisoformat(event.payload["posting_hour"]))
        if usage_buckets is None:
            await _rebuild_usage_bucket(session, enterprise_id=event.enterprise_id, bucket_start=bucket)
        else:
            usage_buckets.add((event.enterprise_id, bucket))
        return
    if consume_cost and event.event_type == "usage_valued":
        # 调用 UsageValuedCostingConsumer 获取 consumer，供后续业务分支继续处理。
        consumer = UsageValuedCostingConsumer(SqlAlchemyCostingUnitOfWorkFactory(async_session))
        # 调用 consume 完成当前阶段的外部交互或状态处理。
        await consumer.consume(
            event_id=event.event_id,
            payload_hash=event.payload_hash,
            payload=event.payload or {},
        )
    # Each usage fact, including a correction, has its own event and canonical record ID.
    usage_record_id = (event.payload or {}).get("usage_record_id")
    if isinstance(usage_record_id, int) and not isinstance(usage_record_id, bool):
        # Select only bucket coordinates and retain the session's enterprise filter.
        record = (
            await session.execute(
                select(UsageRecord.enterprise_id, UsageRecord.accounted_at).where(UsageRecord.id == usage_record_id)
            )
        ).one_or_none()
        if record is not None:
            bucket = _hour(record.accounted_at)
            if usage_buckets is None:
                await _rebuild_usage_bucket(session, enterprise_id=record.enterprise_id, bucket_start=bucket)
            else:
                usage_buckets.add((record.enterprise_id, bucket))
    # provider_attempt 事件可能只影响账户健康，不一定携带 usage_record_id。
    if event.aggregate_type == "provider_attempt":
        # 调用 get 获取 request_id，供后续业务分支继续处理。
        request_id = (event.payload or {}).get("request_id")
        # 调用 get 获取 attempt_no，供后续业务分支继续处理。
        attempt_no = (event.payload or {}).get("attempt_no")
        # 只有 request_id 和 attempt_no 类型完整时才查询具体尝试，避免用脏 payload 误匹配。
        if isinstance(request_id, str) and isinstance(attempt_no, int):
            # 调用 scalar 获取 attempt，供后续业务分支继续处理。
            attempt = await session.scalar(
                select(ProviderAttempt).where(
                    ProviderAttempt.request_id == request_id,
                    ProviderAttempt.attempt_no == attempt_no,
                )
            )
            # 找不到尝试时没有账户维度可重建，事件仍可由外层标记已处理。
            if attempt is not None:
                # 调用 _rebuild_account_health_bucket 完成当前阶段的外部交互或状态处理。
                bucket = _hour(attempt.dispatch_started_at or attempt.prepared_at or attempt.created_at)
                # 依据 health_buckets 区分处理路径，保证 _process_outbox_event 只执行适用分支
                if health_buckets is None:
                    # 单条消费保留即时健康投影行为。
                    await _rebuild_account_health_bucket(
                        session, enterprise_id=attempt.enterprise_id, account_id=attempt.account_id, bucket_start=bucket
                    )
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 同一账户小时在整批完成后只重建一次。
                    health_buckets.add((attempt.enterprise_id, attempt.account_id, bucket))


# 候选扫描不持行锁，也不把一致性快照带入成本与投影事务。
async def _outbox_candidate_ids(limit: int) -> list[int]:
    """短只读事务发现到期事件，结束后才允许新事务认领。"""
    # 将数据库操作限定在 async_session() 的生命周期内，由上下文完成退出处理
    async with async_session() as session:
        # 未发布索引范围仅作普通读取，绝不锁 supremum 或阻塞新 outbox INSERT。
        return list(
            (
                await session.scalars(
                    select(OutboxEvent.id)
                    .where(
                        OutboxEvent.published_at.is_(None),
                        OutboxEvent.available_at <= _now(),
                        OutboxEvent.event_type != EMAIL_EXPORT,
                    )
                    .order_by(OutboxEvent.id)
                    .limit(limit)
                )
            ).all()
        )


# 精确 PK 当前读不创建 RR 一致性快照，后续独立成本提交仍对首次投影读取可见。
async def _claim_outbox_events(session, candidate_ids: list[int]) -> list[OutboxEvent]:
    """只锁候选主键并重检资格，跳过其他消费者持有或已发布的事件。"""
    # 为 _claim_outbox_events 固定 claimed 的成员与顺序，后续处理以此集合为边界
    claimed: list[OutboxEvent] = []
    # 逐轮处理 candidate_ids，使 _claim_outbox_events 按声明的范围推进
    for event_id in candidate_ids:
        # 每个查询使用完整唯一主键，避免 IN/状态范围计划产生间隙锁。
        event = await session.scalar(
            select(OutboxEvent).where(OutboxEvent.id == event_id).with_for_update(skip_locked=True)
        )
        # 候选扫描不是认领事实；时间和发布状态必须以当前锁定版本为准。
        if (
            event is not None
            and event.event_type != EMAIL_EXPORT
            and event.published_at is None
            and event.available_at <= _now()
        ):
            # 通过 claimed.append 维护 _claim_outbox_events 的阶段集合，使后续成员处理基于最新状态
            claimed.append(event)
    # 将 claimed 交还调用方，作为 _claim_outbox_events 的处理结果
    return claimed


def _outbox_identity(event: OutboxEvent) -> dict:
    """Restore the trace recorded on the event without querying mutable request state."""
    # 保存 payload 的阶段状态，供 _outbox_identity 后续判断与输出复用
    payload = event.payload or {}
    # 经 payload.get 取得 trace，供 _outbox_identity 后续步骤使用
    trace = payload.get("trace_id")
    # 经 payload.get 取得 request_id，供 _outbox_identity 后续步骤使用
    request_id = payload.get("request_id")
    # 经 payload.get 取得 enterprise_id，供 _outbox_identity 后续步骤使用
    enterprise_id = payload.get("enterprise_id", getattr(event, "enterprise_id", None))
    # 将 event.event_id、request_id、enterprise_id、payload.get、t… 交还调用方，作为 _outbox_identity 的处理结果
    return {
        "schema_version": 1,
        "event_id": event.event_id,
        "request_id": request_id,
        "provider_attempt_id": payload.get("provider_attempt_id"),
        "attempt_no": payload.get("attempt_no"),
        "enterprise_id": enterprise_id,
        "trace_id": trace if isinstance(trace, str) else "",
    }


# 批处理只合并投影重算；成本事件的独立幂等事务和发布原子边界保持不变。
# Time the existing boundary without changing its transaction or exception semantics.
@performance.timed("outbox.pass")
async def run_outbox_dispatch_pass() -> int:
    """有界认领事件、合并桶重建；坏事件回退单条处理并独立退避。"""
    # 候选快照先结束，锁事务内只使用精确已存在主键，避免范围尾部 gap 阻塞新事件。
    candidate_ids = await _outbox_candidate_ids(settings.OUTBOX_DISPATCH_BATCH_SIZE)
    # 将数据库操作限定在 async_session() 的生命周期内，由上下文完成退出处理
    async with async_session() as session:
        # 异步调用完成后保留 events，供 run_outbox_dispatch_pass 后续步骤使用
        events = await _claim_outbox_events(session, candidate_ids)
        # 依据 events 区分处理路径，保证 run_outbox_dispatch_pass 只执行适用分支
        if not events:
            # 没有认领行时不创建成本事务或重建空桶。
            record_pass_counts(claimed=0)
            # 将 此分支约定的值 交还调用方，作为 run_outbox_dispatch_pass 的处理结果
            return 0
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 按此处筛选与映射规则准备 identities，限定后续处理的数据范围
            identities = {event.event_id: _outbox_identity(event) for event in events}
            # 先完成所有独立成本提交，再做任何普通 SELECT，避免 RR 快照遗漏本批后续成本。
            consumer = UsageValuedCostingConsumer(SqlAlchemyCostingUnitOfWorkFactory(async_session))
            # 逐轮处理 events，使 run_outbox_dispatch_pass 按声明的范围推进
            for event in events:
                # 依据 event.event_type 区分处理路径，保证 run_outbox_dispatch_pass 只执行适用分支
                if event.event_type == "usage_valued":
                    # 重试仍以原始 event_id/payload_hash 仲裁，不生成替代事件。
                    with event_context(identities[event.event_id]):
                        # 等待 consumer.consume 完成 run_outbox_dispatch_pass 此阶段的边界操作
                        await consumer.consume(
                            event_id=event.event_id, payload_hash=event.payload_hash, payload=event.payload or {}
                        )
            # 两种去重键均包含租户，不跨企业或时间桶合并事实。
            usage_buckets: set[tuple[int, datetime]] = set()
            # 经 set 取得 health_buckets，供 run_outbox_dispatch_pass 后续步骤使用
            health_buckets: set[tuple[int, int, datetime]] = set()
            # 逐轮处理 events，使 run_outbox_dispatch_pass 按声明的范围推进
            for event in events:
                # 把资源使用限定在 event_context(identities[event.event_id]) 内，退出时交还上下文管理器收尾
                with event_context(identities[event.event_id]):
                    # 等待 _process_outbox_event 完成 run_outbox_dispatch_pass 此阶段的边界操作
                    await _process_outbox_event(
                        session, event, usage_buckets=usage_buckets, health_buckets=health_buckets, consume_cost=False
                    )
            # 所有必要投影在同一个事务内完成；任一失败都会撤销全部发布标记。
            # 同企业同日共享一次事实遍历；独立成本提交仍先于首次普通读取。
            await rebuild_usage_buckets(session, usage_buckets, watermark_at=_now())
            # 逐轮处理 sorted、health_buckets，使 run_outbox_dispatch_pass 按声明的范围推进
            for enterprise_id, account_id, bucket in sorted(health_buckets):
                # 等待 _rebuild_account_health_bucket 完成 run_outbox_dispatch_pass 此阶段的边界操作
                await _rebuild_account_health_bucket(
                    session, enterprise_id=enterprise_id, account_id=account_id, bucket_start=bucket
                )
            # 仅投影全部成功后标记发布，并和投影一起提交。
            published_at = _now()
            # 逐轮处理 events，使 run_outbox_dispatch_pass 按声明的范围推进
            for event in events:
                # 保存 event.published_at 的阶段状态，供 run_outbox_dispatch_pass 后续判断与输出复用
                event.published_at = published_at
                # 推进 event.publish_attempts 的累计状态，让后续判定包含本轮处理结果
                event.publish_attempts += 1
                # 保存 event.last_error_code 的阶段状态，供 run_outbox_dispatch_pass 后续判断与输出复用
                event.last_error_code = None
            # 提交事务，使本次数据库变更生效
            await session.commit()
            # Completion throughput counts only committed projection work.
            performance.count("outbox.completed", len(events))
            # 调用 record_pass_counts 完成 run_outbox_dispatch_pass 此阶段的边界操作
            record_pass_counts(claimed=len(events), succeeded=len(events))
            # 将 len、events 交还调用方，作为 run_outbox_dispatch_pass 的处理结果
            return len(events)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except Exception:
            # 先释放整批锁和撤销投影；已提交成本可由原幂等键安全重放。
            await session.rollback()
    # 独立事务逐条重试定位坏事件；其退避后下一轮可继续处理其他正常事件。
    # A rollback followed by individual replay is an observable fallback, not extra throughput.
    performance.count("outbox.fallback")
    # 将 _run_outbox_dispatch_individual_pass 交还调用方，作为 run_outbox_dispatch_pass 的处理结果
    return await _run_outbox_dispatch_individual_pass()


# 业务意图：逐条认领未发布事件；失败指数退避后中断本轮。
async def _run_outbox_dispatch_individual_pass() -> int:
    """逐条认领未发布事件；失败指数退避后中断本轮。

    每个事件在独立 session 中处理并提交；当前事件失败会回滚其业务写入、记录
    受限指数退避，再结束本轮；下一轮会按新的 available_at 重新选择事件。
    """

    # 准备 processed，作为当前流程的中间状态或输出数据。
    processed = 0
    # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
    record_pass_counts(claimed=0)
    # 批次上限由配置决定；没有固定重试次数，下一次 Poller pass 会继续处理失败事件。
    while processed < settings.OUTBOX_DISPATCH_BATCH_SIZE:
        # 回退单条认领也禁止锁开放范围；候选读与锁事务使用不同 session。
        candidate_ids = await _outbox_candidate_ids(1)
        # 将数据库操作限定在 async_session() 的生命周期内，由上下文完成退出处理
        async with async_session() as session:
            # 异步调用完成后保留 events，供 _run_outbox_dispatch_individual_pass 后续步骤使用
            events = await _claim_outbox_events(session, candidate_ids)
            # 保存 event 的阶段状态，供 _run_outbox_dispatch_individual_pass 后续判断与输出复用
            event = events[0] if events else None
            # 没有到期未发布事件时本轮自然结束。
            if event is None:
                # 根据当前条件调整循环控制流。
                break
            # 准备 event_id，作为当前流程的中间状态或输出数据。
            event_id = event.id
            # 准备 event_key，作为当前流程的中间状态或输出数据。
            event_key = event.event_id
            # 准备 item_ids，作为当前流程的中间状态或输出数据。
            item_ids: dict[str, int | str | None] = {
                "event_id": event_key,
                "enterprise_id": event.enterprise_id,
                "aggregate_id": event.aggregate_id,
            }
            # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
            record_pass_counts(claimed=1)
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            with event_context(_outbox_identity(event)), item_scope("outbox_event", item_ids):
                # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
                try:
                    # 先消费并更新 published_at；只有业务处理成功才让事件停止被重试。
                    await _process_outbox_event(session, event)
                    # 调用 _now 获取 event.published_at，供后续业务分支继续处理。
                    event.published_at = _now()
                    # 准备 event.publish_attempts，作为当前流程的中间状态或输出数据。
                    event.publish_attempts += 1
                    # 成功才标 published_at，保证同一 event_id 可安全重试。
                    event.last_error_code = None
                    # 调用 commit 完成当前阶段的外部交互或状态处理。
                    await session.commit()
                    # 准备 processed，作为当前流程的中间状态或输出数据。
                    processed += 1
                    # Fallback throughput counts only the item whose transaction just committed.
                    performance.count("outbox.completed")
                    # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
                    record_pass_counts(succeeded=1)
                # 捕获当前阶段的失败并按统一错误语义向上层传递。
                except Exception as exc:
                    # 回滚当前 session 的投影/成本写入，再用独立 session 持久化失败诊断和退避时间。
                    await session.rollback()
                    # 准备 retry_at，作为当前流程的中间状态或输出数据。
                    retry_at = None
                    # 在受控上下文中执行操作，退出时自动释放或提交资源。
                    async with async_session() as failure_session:
                        # 重新锁定事件，避免失败诊断覆盖其他 worker 已经更新的状态。
                        failed = await failure_session.get(OutboxEvent, event_id, with_for_update=True)
                        # 事件仍存在时累计尝试次数并设置最多 300 秒的指数退避；缺失时只保留日志。
                        if failed is not None:
                            # 准备 failed.publish_attempts，作为当前流程的中间状态或输出数据。
                            failed.publish_attempts += 1
                            # 准备 failed.last_error_code，作为当前流程的中间状态或输出数据。
                            failed.last_error_code = type(exc).__name__[:64]
                            # 退避上限 300 秒，避免毒消息把循环打满。
                            failed.available_at = _now() + timedelta(
                                seconds=min(300, 2 ** min(failed.publish_attempts, 8))
                            )
                            # 准备 retry_at，作为当前流程的中间状态或输出数据。
                            retry_at = failed.available_at
                            # 调用 commit 完成当前阶段的外部交互或状态处理。
                            await failure_session.commit()
                    # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
                    log_item_result(
                        "failed",
                        entity="outbox_event",
                        identifiers=item_ids,
                        error=exc,
                        retry_at=retry_at,
                    )
                    # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
                    record_pass_counts(failed=1)
                    # Persisted retry state is a failed attempt, not a completed queue item.
                    performance.count("outbox.failed")
                    # 本轮遇到第一个失败就停止，避免在同一顺序队列后继续堆积重试压力。
                    break
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return processed


# 业务意图：Retry usage facts whose independent actual-cost projection is pending.
async def run_costing_compensation_pass() -> dict[str, int]:
    """Retry usage facts whose independent actual-cost projection is pending.

    补偿 costing_status=pending 的用量事实。
    """

    # 补偿批次与 outbox 批次共用上限，但仍至少处理一个候选。
    limit = max(1, min(settings.OUTBOX_DISPATCH_BATCH_SIZE, 5000))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session:
        # 调用 list 获取 usage_record_ids，供后续业务分支继续处理。
        usage_record_ids = list(
            (
                await session.execute(
                    select(UsageCostProjection.usage_record_id)
                    .where(UsageCostProjection.costing_status == "pending")
                    .order_by(UsageCostProjection.updated_at, UsageCostProjection.id)
                    .limit(limit)
                )
            ).scalars()
        )
        # 没有 pending 投影时不创建 consumer，也不查询事件，直接报告空批次。
        if not usage_record_ids:
            # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
            record_pass_counts(claimed=0)
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return {"valued": 0, "pending": 0, "failed": 0, "not_applicable": 0}
        # 调用 list 获取 events，供后续业务分支继续处理。
        events = list(
            (
                await session.execute(
                    select(OutboxEvent)
                    .where(
                        OutboxEvent.event_type == "usage_valued",
                        OutboxEvent.aggregate_id.in_([str(value) for value in usage_record_ids]),
                    )
                    .order_by(OutboxEvent.id)
                )
            )
            .scalars()
            .all()
        )
    # 调用 UsageValuedCostingConsumer 获取 consumer，供后续业务分支继续处理。
    consumer = UsageValuedCostingConsumer(SqlAlchemyCostingUnitOfWorkFactory(async_session))
    # 准备 counts，作为当前流程的中间状态或输出数据。
    counts = {"valued": 0, "pending": 0, "failed": 0, "not_applicable": 0}
    # 每个 usage_valued 事件独立交给幂等 consumer，按其返回状态累加分类计数。
    for event in events:
        # 准备 item_ids，作为当前流程的中间状态或输出数据。
        item_ids = {
            "event_id": event.event_id,
            "usage_record_id": event.aggregate_id,
            "enterprise_id": event.enterprise_id,
            "request_id": (event.payload or {}).get("request_id"),
        }
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with item_scope("costing_event", item_ids):
            # 调用 consume 获取 result，供后续业务分支继续处理。
            result = await consumer.consume(
                event_id=event.event_id,
                payload_hash=event.payload_hash,
                payload=event.payload or {},
            )
        # 准备 counts[result.status]，作为当前流程的中间状态或输出数据。
        counts[result.status] += 1
        # 根据 result.status != 'valued' 选择对应业务分支。
        if result.status != "valued":
            # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
            log_item_result(
                "skipped" if result.status == "not_applicable" else result.status,
                entity="costing_event",
                identifiers=item_ids,
                reason_code=result.failure_code
                or ("subscription_allocation_pending" if result.status == "pending" else result.status),
                routine=result.status == "not_applicable"
                or (result.status == "pending" and result.failure_code is None),
            )
    # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
    record_pass_counts(
        claimed=len(events),
        succeeded=counts["valued"],
        failed=counts["failed"],
        skipped=counts["not_applicable"],
        pending=counts["pending"],
        details=counts,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return counts


# 业务意图：校验 scope_key 的类型前缀并解析其中的整数范围 ID。
def _schedule_scope_id(schedule: ExportSchedule) -> int:
    """校验 scope_key 的类型前缀并解析其中的整数范围 ID。"""

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 partition 获取 (scope_type, separator, scope_value)，供后续业务分支继续处理。
        scope_type, separator, scope_value = schedule.scope_key.partition(":")
        # 分隔符和前缀都必须与 schedule.scope_type 一致，防止把其他范围的 ID 套到当前查询。
        if separator != ":" or scope_type != schedule.scope_type:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError
        # int 负责拒绝空值和非数字范围；异常统一转换为稳定的导出配置错误。
        return int(scope_value)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (AttributeError, TypeError, ValueError):
        # scope_key 缺失、格式错误或 ID 非数字都不向查询层传播实现细节。
        raise ValueError("export_scope_key_invalid") from None


# 业务意图：按企业、时间窗口、显式范围和 filter_spec 构造用量过滤条件。
def _schedule_usage_conditions(
    schedule: ExportSchedule, period_start: datetime | None, period_end: datetime | None
) -> list:
    """按企业、时间窗口、显式范围和 filter_spec 构造用量过滤条件。"""

    # 准备 conditions，作为当前流程的中间状态或输出数据。
    conditions = [UsageRecord.enterprise_id == schedule.enterprise_id]
    if period_start is not None:
        conditions.append(UsageRecord.accounted_at >= period_start)
    if period_end is not None:
        conditions.append(UsageRecord.accounted_at < period_end)
    scope_columns = {
        "department": UsageRecord.department_id,
        "project": UsageRecord.project_id,
        "user": UsageRecord.user_id,
        "access_key": UsageRecord.access_key_id,
        "provider": UsageRecord.provider_id,
        "provider_account": UsageRecord.provider_account_id,
        "account_pool": UsageRecord.target_pool_id,
        "collection": UsageRecord.requested_collection_id,
    }
    # enterprise 及 account_pool 等间接范围不在这里追加整型列条件；可直接映射的范围先校验并过滤。
    if schedule.scope_type in scope_columns:
        # 调用 _schedule_scope_id 获取 scope_id，供后续业务分支继续处理。
        scope_id = _schedule_scope_id(schedule)
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(scope_columns[schedule.scope_type] == scope_id)
    # 准备 filter_columns，作为当前流程的中间状态或输出数据。
    filter_columns = {
        "department_id": UsageRecord.department_id,
        "project_id": UsageRecord.project_id,
        "user_id": UsageRecord.user_id,
        "access_key_id": UsageRecord.access_key_id,
        "provider_id": UsageRecord.provider_id,
        "provider_account_id": UsageRecord.provider_account_id,
        "requested_model_raw": UsageRecord.requested_model_raw,
        "requested_collection_id": UsageRecord.requested_collection_id,
        "served_collection_id": UsageRecord.served_collection_id,
        "target_pool_id": UsageRecord.target_pool_id,
        "remote_model_id": UsageRecord.remote_model_id,
        "valuation_model_id": UsageRecord.valuation_model_id,
        "client_type": UsageRecord.client_type,
        "usage_quality": UsageRecord.usage_quality,
        "stream": UsageRecord.stream,
    }
    # 只接受白名单字段，忽略未知键和 None 值，避免导出配置意外扩大查询或生成 IS NULL 条件。
    for key, value in (schedule.filter_spec or {}).items():
        # 调用 get 获取 column，供后续业务分支继续处理。
        column = filter_columns.get(key)
        # 根据 column is not None and value is not None 选择对应业务分支。
        if column is not None and value is not None:
            # 每个有效过滤项与企业/时间/范围条件共同生效。
            conditions.append(column == value)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return conditions


# 业务意图：冻结一版用量报表及按 requested model 划分的明细行。
class _StatementTotals:
    """Keep aggregates and ordered trace digests, never the entire set of ORM rows."""

    def __init__(self) -> None:
        self.total = UsageTotals()
        self.groups: dict[tuple, tuple[UsageTotals, Any, int]] = {}
        self.watermark = 0

        self.currencies: dict[str, CostTotals] = {}

    def add(self, row, amount: PostingTotals | None, entry=None) -> None:
        cost = CostTotals(amount.currency, amount.recognized, amount.confirmed) if amount else CostTotals()
        key = (
            getattr(row, "requested_collection_id", None),
            getattr(row, "requested_model_raw", None),
            getattr(row, "remote_model_id", None),
            getattr(row, "provider_id", None),
            getattr(row, "provider_account_id", None) if row else entry.provider_account_id,
            getattr(row, "target_pool_id", None),
            cost.currency,
        )
        if key not in self.groups:
            self.groups[key] = (UsageTotals(), hashlib.sha256(b"["), 0)
        group, trace, count = self.groups[key]
        if cost.currency:
            self.currencies.setdefault(cost.currency, CostTotals()).add(cost)
        if entry is None:
            self.watermark = max(row.id, self.watermark)
            trace.update((("," if count else "") + str(row.id)).encode())
            self.total.add(row, CostTotals())
            group.add(row, cost)
        else:
            trace.update((("," if count else "") + f'"cost:{entry.id}"').encode())
            group.cost.add(cost)
        self.groups[key] = group, trace, count + 1


async def _freeze_usage_statement(
    session,
    schedule: ExportSchedule,
    *,
    period_start: datetime,
    period_end: datetime,
    rows: list[UsageRecord] | _StatementTotals,
    partial: bool,
) -> UsageStatement:
    """冻结一版用量报表及按 requested model 划分的明细行。

    同企业、范围和周期已有 ``statement_revision=1`` 时直接复用，保证重试不会
    重复写入同一版报表；``partial`` 只记录本次候选超过导出上限这一数据质量状态。
    """

    # 调用 scalar 获取 existing，供后续业务分支继续处理。
    existing: UsageStatement | None = await session.scalar(
        select(UsageStatement).where(
            UsageStatement.enterprise_id == schedule.enterprise_id,
            UsageStatement.scope_type == schedule.scope_type,
            UsageStatement.scope_key == schedule.scope_key,
            UsageStatement.period_start == period_start,
            UsageStatement.period_end == period_end,
            UsageStatement.statement_revision == 1,
        )
        # statement_revision=1 已存在视为幂等，不重复冻结。
    )
    # 根据 existing is not None 选择对应业务分支。
    if existing is not None:
        # 调度重试复用已冻结对象；调用方仍可继续生成当前导出文件。
        return existing
    # 调用 _now 获取 generated_at，供后续业务分支继续处理。
    generated_at = _now()
    # 调用 dict 获取 dimensions，供后续业务分支继续处理。
    dimensions = dict(schedule.filter_spec or {})
    # 调用 _hash 获取 identity，供后续业务分支继续处理。
    identity = _hash(dimensions)
    # 准备 trace_ids，作为当前流程的中间状态或输出数据。
    totals = rows if isinstance(rows, _StatementTotals) else _StatementTotals()
    if isinstance(rows, list):
        costs = await PostingWindow(schedule.enterprise_id, [], period_start, period_end, False).amounts(
            session, [row.id for row in rows]
        )
        for row in rows:
            totals.add(row, costs.get(row.id))
    if len(totals.currencies) == 1:
        totals.total.cost = next(iter(totals.currencies.values()))
    elif totals.currencies:
        dimensions["posted_costs"] = [
            json_value(totals.currencies[code].measures()) for code in sorted(totals.currencies)
        ]
    # 准备 statement_key，作为当前流程的中间状态或输出数据。
    statement_key = hashlib.sha256(
        f"{schedule.id}:{period_start.isoformat()}:{period_end.isoformat()}".encode()
    ).hexdigest()[:24]
    # 调用 _usage_measures 获取 statement_measures，供后续业务分支继续处理。
    statement_measures = totals.total.measures()
    statement = UsageStatement(
        enterprise_id=schedule.enterprise_id,
        scope_type=schedule.scope_type,
        scope_key=schedule.scope_key,
        dimension_hash=identity,
        filter_hash=schedule.filter_hash,
        dimensions=dimensions,
        statement_no=f"usage-{statement_key}",
        statement_revision=1,
        period_start=period_start,
        period_end=period_end,
        status="published",
        source_event_watermark=str(totals.watermark),
        generated_at=generated_at,
        generated_by_user_id=None,
        budget_utilization=None,
        watermark_at=generated_at,
        data_fresh_until=period_end,
        is_stale=False,
        # 超过行数上限时只保留截断数据并标 partial；完整数据才标 exact。
        data_quality="partial" if partial else "exact",
        version=1,
        **statement_measures,
    )
    # 调用 add 完成当前阶段的外部交互或状态处理。
    session.add(statement)
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await session.flush()
    # 准备 groups，作为当前流程的中间状态或输出数据。
    # 同名别名可改指向或跨企业存在；按冻结集合和实际落点拆分，避免历史归属被合并。
    for line_no, source_identity in enumerate(
        sorted(totals.groups, key=lambda key: tuple((value is not None, value) for value in key)), 1
    ):
        group, trace, count = totals.groups[source_identity]
        trace.update(b"]")
        line_dimensions: dict[str, int | str] = dict(
            zip(
                (
                    "collection_id",
                    "requested_model_raw",
                    "remote_model_id",
                    "provider_id",
                    "provider_account_id",
                    "target_pool_id",
                    "base_currency",
                ),
                source_identity,
                strict=True,
            )
        )
        # 保存 line_dimensions['unit'] 的阶段状态，供 _freeze_usage_statement 后续判断与输出复用
        line_dimensions["unit"] = "QUOTA_EQ"
        # 经 _hash 取得 line_identity，供 _freeze_usage_statement 后续步骤使用
        line_identity = _hash(line_dimensions)
        # 调用 _usage_measures 获取 line_measures，供后续业务分支继续处理。
        line_measures = group.measures()
        session.add(
            UsageStatementLine(
                enterprise_id=schedule.enterprise_id,
                scope_type=schedule.scope_type,
                scope_key=schedule.scope_key,
                dimension_hash=line_identity,
                filter_hash=schedule.filter_hash,
                dimensions=line_dimensions,
                statement_id=statement.id,
                line_no=line_no,
                period_start=period_start,
                period_end=period_end,
                source_record_count=count,
                source_trace_hash=trace.digest(),
                watermark_at=generated_at,
                data_fresh_until=period_end,
                is_stale=False,
                # 明细行与主报表保持相同的数据完整性标记。
                data_quality="partial" if partial else "exact",
                version=1,
                **line_measures,
            )
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return statement


# 业务意图：按活动通知渠道投递导出文件；``in_app`` 仅保留落盘结果。
async def _deliver_export_schedule(
    session,
    schedule: ExportSchedule,
    output_path: Path,
    *,
    compressed: bool = False,
) -> None:
    """按活动通知渠道投递导出文件；``in_app`` 仅保留落盘结果。"""

    # 没配置通知渠道时导出已完成，直接返回，不尝试读取凭证或外发。
    if getattr(schedule, "notification_channel_id", None) is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return
    # 调用 scalar 获取 channel，供后续业务分支继续处理。
    channel = await session.scalar(
        select(NotificationChannel).where(
            NotificationChannel.id == schedule.notification_channel_id,
            NotificationChannel.enterprise_id == schedule.enterprise_id,
            NotificationChannel.status == "active",
        )
    )
    # 渠道必须属于同一 enterprise 且处于 active，否则禁止跨租户/停用渠道投递。
    if channel is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("export_notification_channel_unavailable")
    # in_app 不需要密钥和外部网络，文件落盘后即可结束投递步骤。
    if compressed and channel.channel_type != "smtp":
        raise ApiBoundaryError("EXPORT_SMTP_REQUIRED", status_code=409)
    if channel.channel_type == "in_app":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return
    # SMTP/webhook/IM 都需要对应凭证；缺失时把配置错误交给导出调度器标记 error。
    if channel.credential_id is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("export_notification_credential_missing")
    # SMTP 读取密码用途的 secret，其他外部通知通道读取 webhook secret。
    purpose = "smtp_password" if channel.channel_type == "smtp" else "webhook_secret"
    # 调用 read_configuration_secret 获取 secret，供后续业务分支继续处理。
    secret = await read_configuration_secret(
        session,
        enterprise_id=schedule.enterprise_id,
        credential_id=channel.credential_id,
        domain="notification",
        purpose=purpose,
    )
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = {
        "report_type": (schedule.filter_spec or {}).get("report_type", "usage"),
        "schedule_id": schedule.id,
        "schedule_code": schedule.schedule_code,
        "generated_at": json_value(_now()),
        "file_name": output_path.name,
        "file_sha256": file_sha256(output_path),
    }
    # SMTP 需要附件路径；其余外部通道只发送包含文件摘要的 JSON payload。
    if compressed:
        from app.domains.export_delivery import deliver_archive

        await deliver_archive(output_path, channel.public_config, secret, payload)
        return
    if channel.channel_type == "smtp":
        # 调用 deliver_smtp 完成当前阶段的外部交互或状态处理。
        await deliver_smtp(
            channel.public_config,
            payload,
            secret,
            attachment_path=output_path,
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return
    # webhook 和 im 共用 webhook 传输适配；成功返回后投递流程结束。
    if channel.channel_type in {"webhook", "im"}:
        # 调用 deliver_webhook 完成当前阶段的外部交互或状态处理。
        await deliver_webhook(channel.public_config, payload, secret)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return
    # 显式终止当前流程并向上层传递可识别的错误。
    raise ValueError("export_notification_channel_type_invalid")


# 业务意图：生成 SLA 或用量导出文件，并冻结对应的用量报表。
@bounded_work
async def _write_export(session, schedule: ExportSchedule, now: datetime) -> None:
    """生成 SLA 或用量导出文件，并冻结对应的用量报表。"""

    # SLA 报告交给专用服务生成；生成成功后再按同一通知渠道投递并结束本函数。
    # 保护内部直接执行入口，拒绝时尚未生成文件或向外发送内容。
    await require_report_delivery(session, schedule.filter_spec)
    # SLA 使用专门内容生成器，其他用量日程沿用原文件格式。
    if (schedule.filter_spec or {}).get("report_type") == "sla":
        # 复用共享边界 app.domains.analytics.sla_service，避免在本模块复制其规则
        from app.domains.analytics.sla_service import write_scheduled_report

        # 调用 write_scheduled_report 获取 output_path，供后续业务分支继续处理。
        output_path = await write_scheduled_report(session, schedule, now)
        # 调用 _deliver_export_schedule 完成当前阶段的外部交互或状态处理。
        await _deliver_export_schedule(session, schedule, output_path)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return

    # 非 SLA 导出读取用量记录、成本投影和品牌信息，并在配置目录生成目标格式文件。
    from app.domains.platform.services.branding import resolve_public_brand

    # 调用 Path 获取 output_dir，供后续业务分支继续处理。
    output_dir = Path(settings.EXPORT_OUTPUT_DIRECTORY)
    # 调用 mkdir 完成当前阶段的外部交互或状态处理。
    output_dir.mkdir(parents=True, exist_ok=True)
    # 调用 _schedule_period 获取 (period_start, period_end)，供后续业务分支继续处理。
    period_start, period_end = _schedule_period(schedule, now)
    # Apply indirect pool scope before admission so filtering cannot hide truncation.
    conditions = _schedule_usage_conditions(schedule, period_start, period_end)
    dimensions = _schedule_usage_conditions(schedule, None, None)
    window = PostingWindow(
        schedule.enterprise_id,
        dimensions,
        period_start,
        period_end,
        schedule.scope_type == "enterprise" and len(dimensions) == 1,
    )
    extra_count = await window.prepare(session)
    # 为 _write_export 固定 columns 的成员与顺序，后续处理以此集合为边界
    columns = [
        UsageRecord.id,
        # 成本分页现在显式按租户查索引，禁止在raiseload对象上隐式补读。
        UsageRecord.enterprise_id,
        UsageRecord.request_id,
        UsageRecord.accounted_at,
        UsageRecord.accounting_kind,
        UsageRecord.requested_model_raw,
        UsageRecord.requested_collection_id,
        UsageRecord.collection_version,
        UsageRecord.provider_id,
        UsageRecord.provider_account_id,
        UsageRecord.target_pool_id,
        UsageRecord.route_target_id,
        UsageRecord.account_model_binding_id,
        UsageRecord.remote_model_id,
        UsageRecord.request_count,
        UsageRecord.input_tokens,
        UsageRecord.output_tokens,
        UsageRecord.cache_read_tokens,
        UsageRecord.cache_creation_tokens,
        UsageRecord.reasoning_tokens,
        UsageRecord.quota_eq_amount,
    ]
    # Financial statements require complete admitted input; excess rows fail instead of publishing partial totals.
    statement = select(UsageRecord).where(*conditions).options(load_only(*columns, raiseload=True))
    try:
        # Decide the channel on the full row count, including adjustments to older usage.
        total = await bulk.check_query_budget(
            session,
            statement,
            columns=columns,
            max_rows=max(0, bulk.DIRECT_DOWNLOAD_ROWS - extra_count),
        )
    except ApiBoundaryError as exc:
        if exc.code != "BULK_TOO_MANY_ROWS":
            raise
        total = int(await session.scalar(select(func.count()).select_from(UsageRecord).where(*conditions)) or 0)
    large = total + extra_count > bulk.DIRECT_DOWNLOAD_ROWS
    if large:
        if not getattr(schedule, "notification_channel_id", None):
            raise ApiBoundaryError("EXPORT_SMTP_REQUIRED", status_code=409)
        from app.domains.export_delivery import _channel

        await _channel(session, schedule.enterprise_id, schedule.notification_channel_id)
    accumulator = _StatementTotals()
    brand = await resolve_public_brand(session, enterprise_id=schedule.enterprise_id)
    # 准备 stem，作为当前流程的中间状态或输出数据。
    stem = schedule_stem(schedule.enterprise_id, schedule.id, now)
    # 准备 fields，作为当前流程的中间状态或输出数据。
    fields = [
        "brand_name",
        "brand_copyright",
        "request_id",
        "accounted_at",
        "accounting_kind",
        "cost_entry_id",
        "cost_entry_type",
        "cost_occurred_at",
        "requested_model_raw",
        "collection_id",
        "collection_version",
        "provider_id",
        "provider_account_id",
        "target_pool_id",
        "route_target_id",
        "account_model_binding_id",
        "remote_model_id",
        "total_tokens",
        "quota_eq_amount",
        "recognized_base_cost",
        "statement_confirmed_base_cost",
        "base_currency",
    ]
    # The file writer handles all formats; only one page's costs and rendered rows are retained.
    output_path = output_dir / f"{stem}.{'zip' if large else schedule.format}"
    writer = archived_record_writer if large else record_file_writer
    with writer(output_path, fields, format=schedule.format) as append:
        # 逐轮处理 range、settings.BULK_READ_BATCH_SIZE、len、rows，使 _write_export 按声明的范围推进
        async for page in bulk.query_pages(
            session, statement, keys=[UsageRecord.accounted_at, UsageRecord.id], total=total, descending=True
        ):
            costs = await window.amounts(session, [row.id for row in page])
            for row in page:
                accumulator.add(row, costs.get(row.id))
            append(
                {
                    "brand_name": brand["display_name"],
                    "brand_copyright": brand["copyright_text"],
                    "request_id": row.request_id,
                    "accounted_at": json_value(row.accounted_at),
                    "accounting_kind": row.accounting_kind,
                    "requested_model_raw": row.requested_model_raw,
                    "collection_id": row.requested_collection_id,
                    "collection_version": row.collection_version,
                    "provider_id": row.provider_id,
                    "provider_account_id": row.provider_account_id,
                    "target_pool_id": row.target_pool_id,
                    "route_target_id": row.route_target_id,
                    "account_model_binding_id": row.account_model_binding_id,
                    "remote_model_id": row.remote_model_id,
                    "total_tokens": sum(
                        getattr(row, name)
                        for name in (
                            "input_tokens",
                            "output_tokens",
                            "cache_read_tokens",
                            "cache_creation_tokens",
                            "reasoning_tokens",
                        )
                    ),
                    "quota_eq_amount": str(row.quota_eq_amount or 0),
                    **(
                        costs[row.id].fields()
                        if row.id in costs
                        else {
                            "recognized_base_cost": None,
                            "statement_confirmed_base_cost": None,
                            "base_currency": None,
                        }
                    ),
                }
                for row in page
            )
        async for entries in window.other_postings(session):
            for entry, usage, cost in entries:
                accumulator.add(usage, cost, entry)
            append(
                {field: payload.get(field) for field in fields}
                for payload in (
                    {
                        "brand_name": brand["display_name"],
                        "brand_copyright": brand["copyright_text"],
                        **posting_fields(*item),
                    }
                    for item in entries
                )
            )
        await _freeze_usage_statement(
            session,
            schedule,
            period_start=period_start,
            period_end=period_end,
            rows=accumulator,
            partial=False,
        )
    if getattr(schedule, "notification_channel_id", None) is not None:
        await _deliver_export_schedule(session, schedule, output_path, compressed=large)


async def _claim_export_schedules(session, now: datetime) -> list[ExportSchedule]:
    """Lock due schedules, without locking a tenant for the entire file-generation transaction.

    Eligibility is checked when claiming: deactivation prevents later claims,
    while an already accepted export finishes under its existing transaction.
    A locking JOIN would also take an Enterprise X lock, blocking gateway
    admission/foreign-key writes and skipping exports while admission holds S.
    """
    # 经 select(…).where(…).exists 取得 active_enterprise，供 _claim_export_schedules 后续步骤使用
    active_enterprise = (
        select(Enterprise.id)
        .where(Enterprise.id == ExportSchedule.enterprise_id, Enterprise.is_active.is_(True))
        .exists()
    )
    # 将 list、Await.scalars(…).all、Await.scalars、session.execu… 交还调用方，作为 _claim_export_schedules 的处理结果
    return list(
        (
            await session.execute(
                select(ExportSchedule)
                .where(
                    ExportSchedule.status == "active",
                    ExportSchedule.next_run_at <= now,
                    or_(ExportSchedule.enterprise_id.is_(None), active_enterprise),
                )
                .order_by(ExportSchedule.next_run_at)
                .limit(settings.EXPORT_SCHEDULE_BATCH_SIZE)
                .with_for_update(skip_locked=True)
            )
        )
        .scalars()
        .all()
    )


# 业务意图：锁定到期导出日程并生成文件；失败把日程标为 ``error`` 供人工处理。
async def run_exports_pass() -> int:
    """Keep the existing license checks for schedules and drain on-demand emails independently."""
    completed = await run_export_schedule_pass()
    return completed + await run_email_export_pass()


async def run_export_schedule_pass() -> int:
    """锁定到期导出日程并生成文件；失败把日程标为 ``error`` 供人工处理。"""

    # 准备 completed，作为当前流程的中间状态或输出数据。
    completed = 0
    # 准备 failed_count，作为当前流程的中间状态或输出数据。
    failed_count = 0
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session:
        # 只领取 active、到期且企业仍 active 的日程；skip_locked 允许其他 worker 处理不同日程。
        schedules = await _claim_export_schedules(session, _now())
        # 调用 _now 获取 now，供后续业务分支继续处理。
        now = _now()
        # 同一事务内逐条生成并推进 next_run_at，确保文件和日程状态一起提交。
        for schedule in schedules:
            # 准备 item_ids，作为当前流程的中间状态或输出数据。
            item_ids: dict[str, int | str | None] = {
                "schedule_id": schedule.id,
                "schedule_code": schedule.schedule_code,
                "enterprise_id": schedule.enterprise_id,
            }
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 成功生成并投递后才记录 last_run/next_run，避免失败日程被误标完成。
                async with session.begin_nested():
                    # 领取后核对授权，失败沿用 error/last_error_code 供人工恢复。
                    await require_report_delivery(session, schedule.filter_spec)
                    # 等待 _write_export 完成 run_export_schedule_pass 此阶段的边界操作
                    await _write_export(session, schedule, now)
                # 准备 schedule.last_run_at，作为当前流程的中间状态或输出数据。
                # Persist the logical boundary, so delayed runs and retries cannot shift coverage.
                schedule.last_run_at = _schedule_period(schedule, now)[1]
                # 调用 _next_run 获取 schedule.next_run_at，供后续业务分支继续处理。
                schedule.next_run_at = _next_run(schedule, now)
                # 准备 schedule.last_error_code，作为当前流程的中间状态或输出数据。
                schedule.last_error_code = None
                # 准备 schedule.version，作为当前流程的中间状态或输出数据。
                schedule.version += 1
                # 准备 completed，作为当前流程的中间状态或输出数据。
                completed += 1
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except Exception as exc:
                # 单条导出失败转为 error 并继续同批其他日程；事务最终仍提交成功项和失败诊断。
                schedule.status = "error"
                # 准备 schedule.last_error_code，作为当前流程的中间状态或输出数据。
                schedule.last_error_code = str(getattr(exc, "code", type(exc).__name__))[:64]
                # 准备 schedule.version，作为当前流程的中间状态或输出数据。
                schedule.version += 1
                # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
                log_item_result(
                    "failed",
                    entity="export_schedule",
                    identifiers=item_ids,
                    error=exc,
                )
                # 准备 failed_count，作为当前流程的中间状态或输出数据。
                failed_count += 1
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await session.commit()
    # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
    record_pass_counts(claimed=len(schedules), succeeded=completed, failed=failed_count)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return completed


# 业务意图：Execute queued audit verification/report jobs and expire report files.
async def run_audit_compliance_pass() -> dict[str, int]:
    """Execute queued audit verification/report jobs and expire report files.

    执行排队的审计核验/报告并清理过期文件。
    """

    # 复用共享边界 app.domains.platform.services.audit_compliance，避免在本模块复制其规则
    from app.domains.platform.services.audit_compliance import (
        run_audit_compliance_jobs_pass,
    )

    # 专用服务在当前 session 内处理队列，显式提交其结果。
    async with async_session() as session:
        # 调用 run_audit_compliance_jobs_pass 获取 result，供后续业务分支继续处理。
        result = await run_audit_compliance_jobs_pass(session)
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await session.commit()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return result


# 业务意图：调用本地推理 worker 同步模型目录，并返回其业务计数。
async def run_local_inference_pass() -> dict[str, int]:
    """调用本地推理 worker 同步模型目录，并返回其业务计数。"""

    # 复用共享边界 app.domains.supply.local_inference_worker，避免在本模块复制其规则
    from app.domains.supply.local_inference_worker import (
        run_local_inference_model_sync_pass,
    )

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await run_local_inference_model_sync_pass()


# 业务意图：在一个数据库事务中执行排队的 SLA 运维作业并记录 pass 计数。
async def run_sla_operations_pass() -> dict[str, int]:
    """在一个数据库事务中执行排队的 SLA 运维作业并记录 pass 计数。"""

    # 复用共享边界 app.domains.analytics.sla_service，避免在本模块复制其规则
    from app.domains.analytics.sla_service import run_sla_operation_jobs_pass

    # 专用服务返回完成/失败/过期数量；提交后这些状态才对 Poller 后续读取可见。
    async with async_session() as session:
        # 调用 run_sla_operation_jobs_pass 获取 result，供后续业务分支继续处理。
        result = await run_sla_operation_jobs_pass(session)
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await session.commit()
        # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
        record_pass_counts(
            claimed=result["completed"] + result["failed"] + result["expired"],
            succeeded=result["completed"] + result["expired"],
            failed=result["failed"],
            details=result,
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return result
