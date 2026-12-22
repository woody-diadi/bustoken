"""Durable normal settlement; evidence, liability and fencing survive process loss."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 dataclass, replace 依赖，使 gateway_settlement 使用标准接口完成其职责
from dataclasses import dataclass, replace

# 装配 UTC, datetime, timedelta 依赖，使 gateway_settlement 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 gateway_settlement 使用标准接口完成其职责
from decimal import Decimal

# 装配 logging 依赖，使 gateway_settlement 使用标准接口完成其职责
import logging

# 装配 Any 依赖，使 gateway_settlement 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import and_, case, func, or_, select

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.log_context，避免在本模块复制其规则
from app.core.log_context import trace_id_context

# 复用共享边界 app.domains.accounting.gateway_pricing，避免在本模块复制其规则
from app.domains.accounting.gateway_pricing import FrozenAttemptPricing

# 复用共享边界 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import DispatchEvidence, GatewayStateError

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt

# 复用共享边界 app.domains.accounting.request_locks，避免在本模块复制其规则
from app.domains.accounting.request_locks import attempt_row, request_row

# 复用共享边界 app.domains.accounting.service_tier_observation，避免在本模块复制其规则
from app.domains.accounting.service_tier_observation import reconcile_service_tier

# 复用共享边界 app.domains.accounting.settlement_maintenance，避免在本模块复制其规则
from app.domains.accounting.settlement_maintenance import attempt_limit

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaReservation

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountWindowReservation, ProviderUsageCapProjection, ProviderUsageCapReservation

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import db_datetime


# 经 logging.getLogger 取得 logger，供 gateway_settlement 后续步骤使用
logger = logging.getLogger(__name__)


def terminal_amount(
    request: GatewayRequest, attempt: ProviderAttempt, evidence: DispatchEvidence, *, at: datetime
) -> Decimal:
    """Use the same immutable pricing/tier contract as final accounting for the retained amount."""
    # 用 evidence.normalization 守住此处前置约束，不满足合法路径时立即拒绝继续
    if evidence.normalization is None:
        # 终止 terminal_amount 此条失败路径，将异常交给调用方决定后续处理
        raise GatewayStateError("usage_evidence_missing")
    # 经 FrozenAttemptPricing.from_snapshot 取得 pricing，供 terminal_amount 后续步骤使用
    pricing = FrozenAttemptPricing.from_snapshot(dict(attempt.pricing_snapshot or {}))
    # 经 reconcile_service_tier 取得 (tier, _)，供 terminal_amount 后续步骤使用
    tier, _ = reconcile_service_tier(
        pricing.service_tier,
        dict((attempt.raw_usage_snapshot or {}).get("service_tier_observation") or {}),
        (attempt.pricing_snapshot or {}).get("response_tier_contract", "opaque"),
    )
    # 依据 pricing.for_service_tier(…).service_tier、tier、request.client_typ… 区分处理路径，保证 terminal_amount 只执行适用分支
    if not request.client_type.startswith("openai_") or pricing.for_service_tier(tier).service_tier != tier:
        # 保存 tier 的阶段状态，供 terminal_amount 后续判断与输出复用
        tier = pricing.service_tier
    # 将 pricing.value_actual(…).quota_eq_amount、pricing.value… 交还调用方，作为 terminal_amount 的处理结果
    return pricing.value_actual(
        evidence.normalization.normalized_quantities,
        evidence={"raw_usage": evidence.normalization.raw_usage.to_json()},
        occurred_at=at,
        billing_service_tier=tier,
    ).quota_eq_amount


async def retain_supply_liability(session: Any, attempt: ProviderAttempt, amount: Decimal) -> None:
    """Expand pending holds without confirming consumption or releasing their monetary responsibility."""
    # 异步调用完成后保留 cap，供 retain_supply_liability 后续步骤使用
    cap = await session.scalar(
        select(ProviderUsageCapReservation)
        .where(
            ProviderUsageCapReservation.enterprise_id == attempt.enterprise_id,
            ProviderUsageCapReservation.request_id == attempt.request_id,
            ProviderUsageCapReservation.attempt_no == attempt.attempt_no,
            ProviderUsageCapReservation.provider_id == attempt.provider_id,
        )
        .with_for_update()
    )
    # 依据 cap、cap.status 区分处理路径，保证 retain_supply_liability 只执行适用分支
    if cap is not None and cap.status == "reserved":
        # 经 max 取得 delta，供 retain_supply_liability 后续步骤使用
        delta = max(Decimal("0"), amount - cap.authorized_quota_eq)
        # 依据 delta 区分处理路径，保证 retain_supply_liability 只执行适用分支
        if delta:
            # 按查询约定提取 projection，让后续逻辑区分空结果和实际记录
            projection = (
                await session.execute(
                    select(ProviderUsageCapProjection)
                    .where(
                        ProviderUsageCapProjection.enterprise_id == cap.enterprise_id,
                        ProviderUsageCapProjection.access_key_id == cap.access_key_id,
                        ProviderUsageCapProjection.quota_cycle_id == cap.quota_cycle_id,
                        ProviderUsageCapProjection.provider_id == cap.provider_id,
                    )
                    .with_for_update()
                )
            ).scalar_one()
            # 推进 cap.authorized_quota_eq 的累计状态，让后续判定包含本轮处理结果
            cap.authorized_quota_eq += delta
            # 推进 cap.version 的累计状态，让后续判定包含本轮处理结果
            cap.version += 1
            # 推进 projection.inflight_quota_eq 的累计状态，让后续判定包含本轮处理结果
            projection.inflight_quota_eq += delta
            # 推进 projection.version 的累计状态，让后续判定包含本轮处理结果
            projection.version += 1
    # 按查询约定提取 windows，让后续逻辑区分空结果和实际记录
    windows = (
        (
            await session.execute(
                select(AccountWindowReservation)
                .where(
                    AccountWindowReservation.scope_key == attempt.account_scope_key,
                    AccountWindowReservation.account_id == attempt.account_id,
                    AccountWindowReservation.request_id == attempt.request_id,
                    AccountWindowReservation.attempt_no == attempt.attempt_no,
                )
                .with_for_update()
            )
        )
        .scalars()
        .all()
    )
    # 逐轮处理 windows，使 retain_supply_liability 按声明的范围推进
    for window in windows:
        # 依据 window.status 区分处理路径，保证 retain_supply_liability 只执行适用分支
        if window.status == "reserved":
            # 经 max 取得 window.estimated_quota_eq，供 retain_supply_liability 后续步骤使用
            window.estimated_quota_eq = max(window.estimated_quota_eq, amount)
            # Unlike execution leases, a pending financial hold has no wall-clock expiry.
            window.settlement_quality = "pending"
            # 推进 window.version 的累计状态，让后续判定包含本轮处理结果
            window.version += 1


# 定义 SettlementClaim，集中描述该类型的数据与行为
@dataclass(frozen=True)
class SettlementClaim:
    # 固定 request 的字段类型边界，供构造与后续校验保持一致
    request: Any
    # 固定 attempt 的字段类型边界，供构造与后续校验保持一致
    attempt: Any
    # 固定 generation 的字段类型边界，供构造与后续校验保持一致
    generation: int
    # 固定 trace_id 的字段类型边界，供构造与后续校验保持一致
    trace_id: str


def due_predicate(now: datetime) -> Any:
    """Only queued work and expired leases are eligible for immediate settlement."""
    # 将 or_、ProviderAttempt.settlement_status.is_、and_、Provid… 交还调用方，作为 due_predicate 的处理结果
    return or_(
        and_(
            ProviderAttempt.settlement_status.in_(("pending", "retry")),
            or_(
                ProviderAttempt.settlement_next_attempt_at.is_(None), ProviderAttempt.settlement_next_attempt_at <= now
            ),
        ),
        and_(
            ProviderAttempt.settlement_status == "processing",
            or_(ProviderAttempt.settlement_lease_until.is_(None), ProviderAttempt.settlement_lease_until <= now),
        ),
    )


# 定义函数 due，接收 row, now
def due(row: Any, now: datetime) -> bool:
    # 根据 row.settlement_status 识别可提前完成的路径，避免继续执行后续步骤
    if row.settlement_status in {"pending", "retry"}:
        # 将 row.settlement_next_attempt_at、now 交还调用方，作为 due 的处理结果
        return row.settlement_next_attempt_at is None or row.settlement_next_attempt_at <= now
    # 将 row.settlement_status、row.settlement_lease_until、now 交还调用方，作为 due 的处理结果
    return row.settlement_status == "processing" and (
        row.settlement_lease_until is None or row.settlement_lease_until <= now
    )


class GatewaySettlementWorker:
    """Independent immediate consumer sharing request/attempt mutexes with online and recovery writers."""

    # 定义函数 __init__，接收 self, lifecycle
    def __init__(self, lifecycle: Any) -> None:
        # 保存 self.lifecycle 的阶段状态，供 __init__ 后续判断与输出复用
        self.lifecycle = lifecycle
        # 保存 self.sessions 的阶段状态，供 __init__ 后续判断与输出复用
        self.sessions = lifecycle._session_factory

    # 定义异步函数 claim，接收 self, now, limit
    async def claim(self, *, now: datetime, limit: int) -> list[SettlementClaim]:

        # 复用共享边界 app.domains.accounting.gateway_production，避免在本模块复制其规则
        from app.domains.accounting.gateway_production import attempt_state_from_model, request_state_from_model

        # 经 db_datetime 取得 when，供 claim 后续步骤使用
        when = db_datetime(now)
        # 将数据库操作限定在 self.sessions() 的生命周期内，由上下文完成退出处理
        async with self.sessions() as session:
            # 按查询约定提取 identities，让后续逻辑区分空结果和实际记录
            identities = (
                await session.execute(
                    select(ProviderAttempt.enterprise_id, ProviderAttempt.request_id, ProviderAttempt.attempt_no)
                    .join(
                        GatewayRequest,
                        and_(
                            GatewayRequest.enterprise_id == ProviderAttempt.enterprise_id,
                            GatewayRequest.request_id == ProviderAttempt.request_id,
                        ),
                    )
                    .where(
                        GatewayRequest.status == "accounting_pending",
                        ProviderAttempt.status.in_(("succeeded", "partial")),
                        due_predicate(when),
                    )
                    .order_by(ProviderAttempt.terminal_at, ProviderAttempt.id)
                    .limit(max(1, min(limit, 500)))
                )
            ).all()
        # 为 claim 固定 claims 的成员与顺序，后续处理以此集合为边界
        claims = []
        # 逐轮处理 identities，使 claim 按声明的范围推进
        for enterprise_id, request_id, attempt_no in identities:
            # 将数据库操作限定在 self.sessions(), session.begin() 的生命周期内，由上下文完成退出处理
            async with self.sessions() as session, session.begin():
                # 异步调用完成后保留 request，供 claim 后续步骤使用
                request = await request_row(
                    session, enterprise_id=enterprise_id, request_id=request_id, skip_locked=True
                )
                # 依据 request、request.status 区分处理路径，保证 claim 只执行适用分支
                if request is None or request.status != "accounting_pending":
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
                # 异步调用完成后保留 attempt，供 claim 后续步骤使用
                attempt = await attempt_row(
                    session, enterprise_id=enterprise_id, request_id=request_id, attempt_no=attempt_no, skip_locked=True
                )
                # 依据 attempt、attempt.status、due、when 区分处理路径，保证 claim 只执行适用分支
                if attempt is None or attempt.status not in {"succeeded", "partial"} or not due(attempt, when):
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
                # 依据 attempt.settlement_attempts、attempt_limit、request 区分处理路径，保证 claim 只执行适用分支
                if attempt.settlement_attempts >= attempt_limit(request, attempt):
                    # 保存 attempt.settlement_status 的阶段状态，供 claim 后续判断与输出复用
                    attempt.settlement_status = "permanent"
                    # 保存 attempt.settlement_last_error 的阶段状态，供 claim 后续判断与输出复用
                    attempt.settlement_last_error = "settlement_claim_limit_exhausted"
                    # 保存 attempt.settlement_lease_until 的阶段状态，供 claim 后续判断与输出复用
                    attempt.settlement_lease_until = None
                    # 推进 attempt.version 的累计状态，让后续判定包含本轮处理结果
                    attempt.version += 1
                    # 记录 claim 此路径的可观察结果，供问题定位与运行追踪使用
                    logger.error("gateway_settlement_permanent request_id=%s attempt_no=%s", request_id, attempt_no)
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
                # 推进 attempt.version 的累计状态，让后续判定包含本轮处理结果
                attempt.version += 1
                # 推进 attempt.settlement_attempts 的累计状态，让后续判定包含本轮处理结果
                attempt.settlement_attempts += 1
                # 保存 attempt.settlement_status 的阶段状态，供 claim 后续判断与输出复用
                attempt.settlement_status = "processing"
                # 保存 attempt.settlement_lease_until 的阶段状态，供 claim 后续判断与输出复用
                attempt.settlement_lease_until = when + timedelta(seconds=settings.GATEWAY_SETTLEMENT_LEASE_SECONDS)
                # 保存 attempt.heartbeat_at 的阶段状态，供 claim 后续判断与输出复用
                attempt.heartbeat_at = when
                # 异步调用完成后保留 reservation，供 claim 后续步骤使用
                reservation = await self.lifecycle._quota_by_request(session, enterprise_id, request_id, attempt_no)
                # 通过 claims.append 维护 claim 的阶段集合，使后续成员处理基于最新状态
                claims.append(
                    SettlementClaim(
                        request_state_from_model(request, reservation),
                        replace(
                            attempt_state_from_model(attempt, protocol=request.client_type),
                            recovery_version=attempt.version,
                        ),
                        attempt.settlement_attempts,
                        str((request.estimate_snapshot or {}).get("trace_id") or ""),
                    )
                )
        # 将 claims 交还调用方，作为 claim 的处理结果
        return claims

    # 定义异步函数 failed，接收 self, claim, error, now
    async def failed(self, claim: SettlementClaim, error: Exception, *, now: datetime) -> str:
        # Only stable codes/class names are stored; SQL/provider payloads may contain secrets.
        code = str(getattr(error, "code", type(error).__name__))[:255]
        # 将数据库操作限定在 self.sessions(), session.begin() 的生命周期内，由上下文完成退出处理
        async with self.sessions() as session, session.begin():
            # 异步调用完成后保留 request，供 failed 后续步骤使用
            request = await request_row(
                session, enterprise_id=claim.request.identity.enterprise_id, request_id=claim.request.request_id
            )
            # 根据 request 识别可提前完成的路径，避免继续执行后续步骤
            if request is None:
                # 将 此分支约定的值 交还调用方，作为 failed 的处理结果
                return "lost"
            # 异步调用完成后保留 row，供 failed 后续步骤使用
            row = await attempt_row(
                session,
                enterprise_id=request.enterprise_id,
                request_id=request.request_id,
                attempt_no=claim.attempt.attempt_no,
            )
            # 根据 row、row.settlement_status、row.settlement_attempts、claim.generati… 识别可提前完成的路径，避免继续执行后续步骤
            if row is None or row.settlement_status != "processing" or row.settlement_attempts != claim.generation:
                # 将 此分支约定的值 交还调用方，作为 failed 的处理结果
                return "lost"
            # 保存 permanent 的阶段状态，供 failed 后续判断与输出复用
            permanent = code in {
                "usage_fact_payload_conflict",
                "attempt_evidence_conflict",
                "frozen_pricing_rule_mismatch",
                "accounting_evidence_invalid",
                "accounting_evidence_missing",
            }
            # 保存 permanent 的阶段状态，供 failed 后续判断与输出复用
            permanent = permanent or row.settlement_attempts >= attempt_limit(request, row)
            # 保存 row.settlement_status 的阶段状态，供 failed 后续判断与输出复用
            row.settlement_status = "permanent" if permanent else "retry"
            # 保存 row.settlement_last_error 的阶段状态，供 failed 后续判断与输出复用
            row.settlement_last_error = code
            # 保存 row.settlement_lease_until 的阶段状态，供 failed 后续判断与输出复用
            row.settlement_lease_until = None
            # 保存 row.settlement_next_attempt_at 的阶段状态，供 failed 后续判断与输出复用
            row.settlement_next_attempt_at = (
                None
                if permanent
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else db_datetime(now) + timedelta(seconds=min(300, 2 ** min(row.settlement_attempts, 8)))
            )
            # A failed job remains accounting_pending with all unconfirmed liability intact.
            row.version += 1
            # 将 row.settlement_status 交还调用方，作为 failed 的处理结果
            return row.settlement_status

    async def backlog(self, *, now: datetime | None = None) -> dict[str, Any]:
        """Report retained tasks, including permanent failures, independently of this pass's work."""
        # 将数据库操作限定在 self.sessions() 的生命周期内，由上下文完成退出处理
        async with self.sessions() as session:
            # 经 Await.one 取得 row，供 backlog 后续步骤使用
            row = (
                await session.execute(
                    select(
                        func.count(ProviderAttempt.id),
                        func.sum(case((ProviderAttempt.settlement_status == "permanent", 1), else_=0)),
                        func.min(ProviderAttempt.terminal_at),
                        func.sum(QuotaReservation.remaining_reserved_quota_eq),
                    )
                    .select_from(ProviderAttempt)
                    .join(
                        GatewayRequest,
                        and_(
                            GatewayRequest.enterprise_id == ProviderAttempt.enterprise_id,
                            GatewayRequest.request_id == ProviderAttempt.request_id,
                        ),
                    )
                    .outerjoin(
                        QuotaReservation,
                        and_(
                            QuotaReservation.enterprise_id == ProviderAttempt.enterprise_id,
                            QuotaReservation.id == ProviderAttempt.quota_reservation_id,
                        ),
                    )
                    .where(
                        GatewayRequest.status == "accounting_pending",
                        ProviderAttempt.status.in_(("succeeded", "partial")),
                    )
                )
            ).one()
        # 将 int、str、row、max、Decimal 交还调用方，作为 backlog 的处理结果
        return {
            "pending_tasks": int(row[0]),
            "permanent_tasks": int(row[1] or 0),
            "oldest_pending_seconds": max(0, int((db_datetime(now or datetime.now(UTC)) - row[2]).total_seconds()))
            if row[2]
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else 0,
            "pending_quota_eq": str(row[3] or Decimal("0")),
        }

    # 定义异步函数 run_once，接收 self, limit, now
    async def run_once(self, *, limit: int = 100, now: datetime | None = None) -> dict[str, int]:
        # 为 run_once 固定 counts 的成员与顺序，后续处理以此集合为边界
        counts = {"claimed": 0, "succeeded": 0, "retry": 0, "permanent": 0, "lost": 0}
        # Claim just before each execution: a large batch must not age out its last item's lease.
        for _ in range(max(1, min(limit, 500))):
            # 保存 at 的阶段状态，供 run_once 后续判断与输出复用
            at = now or datetime.now(UTC)
            # 异步调用完成后保留 claims，供 run_once 后续步骤使用
            claims = await self.claim(now=at, limit=1)
            # 依据 claims 区分处理路径，保证 run_once 只执行适用分支
            if not claims:
                # 结束当前循环，继续执行循环后的步骤
                break
            # 保存 claim 的阶段状态，供 run_once 后续判断与输出复用
            claim = claims[0]
            # 推进 counts['claimed'] 的累计状态，让后续判定包含本轮处理结果
            counts["claimed"] += 1
            # 把资源使用限定在 trace_id_context(claim.trace_id) 内，退出时交还上下文管理器收尾
            with trace_id_context(claim.trace_id):
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 等待 self.lifecycle.resume_accounting 完成 run_once 此阶段的边界操作
                    await self.lifecycle.resume_accounting(claim.request, claim.attempt, at=at)
                # 捕获此处列出的异常，按该分支的规则处理失败
                except Exception as error:
                    # 异步调用完成后保留 outcome，供 run_once 后续步骤使用
                    outcome = await self.failed(claim, error, now=now or datetime.now(UTC))
                    # 推进 counts[outcome] 的累计状态，让后续判定包含本轮处理结果
                    counts[outcome] += 1
                    # 记录 run_once 此路径的可观察结果，供问题定位与运行追踪使用
                    logger.error(
                        "gateway_settlement_failed request_id=%s attempt_no=%s disposition=%s trace_missing=%s error_code=%s",
                        claim.request.request_id,
                        claim.attempt.attempt_no,
                        outcome,
                        not bool(claim.trace_id),
                        getattr(error, "code", type(error).__name__),
                    )
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 推进 counts['succeeded'] 的累计状态，让后续判定包含本轮处理结果
                    counts["succeeded"] += 1
        # 将 counts 交还调用方，作为 run_once 的处理结果
        return counts
