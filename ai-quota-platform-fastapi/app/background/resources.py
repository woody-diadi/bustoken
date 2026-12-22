"""Read capped backlog ages and reuse shared Poller health, without running jobs."""

# Queries select timestamps only and have both SQL and coroutine time limits.
from __future__ import annotations

# 装配 UTC, datetime 依赖，使 resources 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Any 依赖，使 resources 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Select, select

# 复用共享边界 app.background.claims，避免在本模块复制其规则
from app.background.claims import _database_now

# 复用共享边界 app.background.health，避免在本模块复制其规则
from app.background.health import read_poller_health

# 复用共享边界 app.background.registry，避免在本模块复制其规则
from app.background.registry import Job

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import Settings

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import async_session

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, OutboxEvent

# Audit backlog is sampled only with opt-in diagnostics and uses its existing pending index.
from app.domains.integrations.request_audit_models import RequestAuditEvent


# Operational samples are lower bounds above this cap, not silently truncated exact counts.
BACKLOG_SAMPLE_LIMIT = 1000


def summarize_backlog(times: list[datetime], now: datetime) -> dict[str, Any]:
    """Describe a sorted, capped timestamp sample with explicit count precision."""
    # MySQL's gateway and outbox columns use different timezone adapters; compare in naive UTC.
    oldest = times[0] if times else None
    # 依据 oldest、oldest.tzinfo 区分处理路径，保证 summarize_backlog 只执行适用分支
    if oldest is not None and oldest.tzinfo is not None:
        # 经 oldest.astimezone(…).replace 取得 oldest，供 summarize_backlog 后续步骤使用
        oldest = oldest.astimezone(UTC).replace(tzinfo=None)
    # 将 min、BACKLOG_SAMPLE_LIMIT、len、times、oldest 交还调用方，作为 summarize_backlog 的处理结果
    return {
        "count": min(len(times), BACKLOG_SAMPLE_LIMIT),
        "count_capped": len(times) > BACKLOG_SAMPLE_LIMIT,
        "oldest_age_seconds": max(0.0, (now - oldest).total_seconds()) if oldest is not None else None,
    }


async def read_background_resources(jobs: tuple[Job, ...], config: Settings) -> dict[str, Any]:
    """Collect shared job health and two critical durable queues under the caller deadline."""
    # Reuse R04 for leases/failures/staleness; do not introduce another health interpretation.
    health = await read_poller_health(jobs, config=config)
    # 为 read_background_resources 固定 queues 的成员与顺序，后续处理以此集合为边界
    queues: dict[str, Any] = {}
    # 将数据库操作限定在 async_session() 的生命周期内，由上下文完成退出处理
    async with async_session() as session:
        # Shared DB time makes backlog age independent of the observer host's clock.
        now = await _database_now(session)
        # 为 read_background_resources 固定 statements 的成员与顺序，后续处理以此集合为边界
        statements: dict[str, Select[Any]] = {
            "gateway_unfinished": select(GatewayRequest.received_at)
            .where(
                GatewayRequest.status.in_(
                    [
                        "waiting_quota_cycle",
                        "admitted",
                        "reserved",
                        "upstream_running",
                        "accounting_pending",
                        "unknown_usage",
                    ]
                )
            )
            .order_by(GatewayRequest.received_at),
            "outbox_due": select(OutboxEvent.available_at)
            .where(OutboxEvent.published_at.is_(None), OutboxEvent.available_at <= now.replace(tzinfo=UTC))
            .order_by(OutboxEvent.available_at),
        }
        # Reuse the existing cap and deadline; no new query is issued when diagnostics are disabled.
        if config.PERFORMANCE_OBSERVATION_ENABLED:
            # Unknown responsibility needs its own age/count; it must not disappear inside all unfinished requests.
            statements["gateway_unknown_usage"] = (
                select(GatewayRequest.received_at)
                .where(GatewayRequest.status == "unknown_usage")
                .order_by(GatewayRequest.received_at)
            )
            # 经 select(…).where(…).order_by 取得 statements['request_audit_pending']，供 read_background_resources 后续步骤使用
            statements["request_audit_pending"] = (
                select(RequestAuditEvent.created_at)
                .where(RequestAuditEvent.projected_at.is_(None))
                .order_by(RequestAuditEvent.created_at)
            )
        # 逐轮处理 statements.items，使 read_background_resources 按声明的范围推进
        for name, statement in statements.items():
            # Even a large queue transfers at most 1001 timestamps; MySQL also bounds query execution.
            bounded = statement.limit(BACKLOG_SAMPLE_LIMIT + 1).prefix_with(
                "/*+ MAX_EXECUTION_TIME(1000) */", dialect="mysql"
            )
            # 经 list 取得 times，供 read_background_resources 后续步骤使用
            times = list((await session.scalars(bounded)).all())
            # 经 summarize_backlog 取得 queues[name]，供 read_background_resources 后续步骤使用
            queues[name] = summarize_backlog(times, now)
    # 将 health、queues 交还调用方，作为 read_background_resources 的处理结果
    return {"status": "available", "health": health, "queues": queues}
