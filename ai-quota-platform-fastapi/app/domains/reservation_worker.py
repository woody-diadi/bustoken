"""Recover reservations with request ownership and one short transaction per item."""

# Discovery never carries locks or ORM objects into a financial write transaction.
from __future__ import annotations

# 装配 asyncio 依赖，使 reservation_worker 使用标准接口完成其职责
import asyncio

# 装配 dataclass 依赖，使 reservation_worker 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 UTC, datetime, timedelta 依赖，使 reservation_worker 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 reservation_worker 使用标准接口完成其职责
from decimal import Decimal

# 装配 logging 依赖，使 reservation_worker 使用标准接口完成其职责
import logging

# 装配 Any, cast 依赖，使 reservation_worker 使用标准接口完成其职责
from typing import Any, cast

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.sql.elements import ColumnElement

# 复用共享边界 app.background.item_logging，避免在本模块复制其规则
from app.background.item_logging import item_scope, log_item_result

# 复用共享边界 app.background.results，避免在本模块复制其规则
from app.background.results import record_pass_counts

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import async_session

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt

# 复用共享边界 app.domains.accounting.request_locks，避免在本模块复制其规则
from app.domains.accounting.request_locks import attempt_row, request_row

# 复用共享边界 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import QuotaReservationReleaseReason, db_time

# 复用共享边界 app.domains.governance.ledger，避免在本模块复制其规则
from app.domains.governance.ledger import QuotaLedgerService

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaReservation

# 复用共享边界 app.domains.governance.repository，避免在本模块复制其规则
from app.domains.governance.repository import SqlAlchemyGovernanceRepository

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    AccountLease,
    AccountWindowReservation,
    ProviderAccount,
    ProviderUsageCapProjection,
    ProviderUsageCapReservation,
)


# The shared expiry protocol is intentionally limited to these three reservation models.
_Reservation = QuotaReservation | AccountWindowReservation | ProviderUsageCapReservation
# 保存 _ReservationModel 的阶段状态，供 reservation_worker 后续判断与输出复用
_ReservationModel = type[QuotaReservation] | type[AccountWindowReservation] | type[ProviderUsageCapReservation]


# Status sets retain the existing unresolved-liability policy.
logger = logging.getLogger("app.scheduled_tasks.reservation_worker")
# 为 reservation_worker 固定 _UNRESOLVED_ATTEMPT_STATUSES 的成员与顺序，后续处理以此集合为边界
_UNRESOLVED_ATTEMPT_STATUSES = {"dispatching", "unknown_usage"}
# 为 reservation_worker 固定 _RECOVERABLE_ATTEMPT_STATUSES 的成员与顺序，后续处理以此集合为边界
_RECOVERABLE_ATTEMPT_STATUSES = {"prepared", "dispatching"}
# Keep stable item-log entity names while sharing the reservation transaction protocol.
_RESERVATION_KINDS = {
    QuotaReservation: "quota_reservation",
    AccountWindowReservation: "window_reservation",
    ProviderUsageCapReservation: "provider_cap_reservation",
}


@dataclass(frozen=True)
class _Candidate:
    """Immutable routing hints; all mutable eligibility is re-read under locks."""

    # A candidate is never an authorization to release its underlying resource.
    id: int
    # 固定 enterprise_id 的字段类型边界，供构造与后续校验保持一致
    enterprise_id: int
    # 固定 request_id 的字段类型边界，供构造与后续校验保持一致
    request_id: str
    # 保存 attempt_no 的阶段状态，供 reservation_worker 后续判断与输出复用
    attempt_no: int | None = None
    # 保存 quota_account_id 的阶段状态，供 reservation_worker 后续判断与输出复用
    quota_account_id: int | None = None


def _now() -> datetime:
    """Return the ledger's naive UTC time representation."""
    # 将 db_time、datetime.now、UTC 交还调用方，作为 _now 的处理结果
    return db_time(datetime.now(UTC))


async def _has_unresolved_quota_liability(session: AsyncSession, candidate: _Candidate) -> bool | None:
    """Read keys after the account guard; skipped current rows mean unknown eligibility."""
    # R serializes attempt membership; Account protects the first RR view used later by ledger SUM.
    numbers = (
        (
            await session.execute(
                select(ProviderAttempt.attempt_no)
                .where(
                    ProviderAttempt.enterprise_id == candidate.enterprise_id,
                    ProviderAttempt.request_id == candidate.request_id,
                )
                .order_by(ProviderAttempt.attempt_no)
            )
        )
        .scalars()
        .all()
    )
    # 逐轮处理 numbers，使 _has_unresolved_quota_liability 按声明的范围推进
    for number in numbers:
        # Exact existing identities avoid prefix gaps; never wait after taking a financial account.
        attempt = await attempt_row(
            session,
            enterprise_id=candidate.enterprise_id,
            request_id=candidate.request_id,
            attempt_no=number,
            lock=True,
            skip_locked=True,
        )
        # 根据 attempt 识别可提前完成的路径，避免继续执行后续步骤
        if attempt is None:
            # 将 此分支约定的值 交还调用方，作为 _has_unresolved_quota_liability 的处理结果
            return None
        # 根据 attempt.status、_UNRESOLVED_ATTEMPT_STATUSES 识别可提前完成的路径，避免继续执行后续步骤
        if attempt.status in _UNRESOLVED_ATTEMPT_STATUSES:
            # 将 此分支约定的值 交还调用方，作为 _has_unresolved_quota_liability 的处理结果
            return True
    # 将 此分支约定的值 交还调用方，作为 _has_unresolved_quota_liability 的处理结果
    return False


def _unresolved_candidate_liability(model: _ReservationModel) -> ColumnElement[bool]:
    """Exclude retained liabilities before LIMIT; claims still recheck current rows under locks."""
    # Quota retains liability for any unresolved attempt on the request, including other attempt numbers.
    conditions = [
        ProviderAttempt.enterprise_id == model.enterprise_id,
        ProviderAttempt.request_id == model.request_id,
    ]
    # 经 ProviderAttempt.status.in_ 取得 unresolved，供 _unresolved_candidate_liability 后续步骤使用
    unresolved: ColumnElement[bool] = ProviderAttempt.status.in_(_UNRESOLVED_ATTEMPT_STATUSES)
    # 依据 model、QuotaReservation 区分处理路径，保证 _unresolved_candidate_liability 只执行适用分支
    if model is not QuotaReservation:
        # Supply reservations retain only their own attempt, including nonterminal potential consumption.
        conditions.append(ProviderAttempt.attempt_no == model.attempt_no)
        # 保存 unresolved 的阶段状态，供 _unresolved_candidate_liability 后续判断与输出复用
        unresolved = unresolved | (
            ProviderAttempt.may_have_consumed.is_(True)
            & (
                ProviderAttempt.terminal_at.is_(None)
                | ProviderAttempt.reconciliation_required.is_(True)
                | (
                    ProviderAttempt.status.in_(("succeeded", "partial"))
                    & (ProviderAttempt.settlement_status.is_(None) | (ProviderAttempt.settlement_status != "completed"))
                )
            )
        )
    # 将 select(…).where(…).correlate(…).exists、select(…).wher… 交还调用方，作为 _unresolved_candidate_liability 的处理结果
    return select(ProviderAttempt.id).where(*conditions, unresolved).correlate(model).exists()


async def _reservation_candidates(model: _ReservationModel, *, now: datetime, limit: int) -> list[_Candidate]:
    """Discover expiry identities and close the read view before processing any item."""
    # The three reservation types share the same immutable request identity and expiry protocol.
    columns = [model.id, model.enterprise_id, model.request_id]
    # 依据 model、QuotaReservation 区分处理路径，保证 _reservation_candidates 只执行适用分支
    if model is QuotaReservation:
        # 通过 columns.append 维护 _reservation_candidates 的阶段集合，使后续成员处理基于最新状态
        columns.append(model.quota_account_id)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 通过 columns.append 维护 _reservation_candidates 的阶段集合，使后续成员处理基于最新状态
        columns.append(model.attempt_no)
    # 保存 statuses 的阶段状态，供 _reservation_candidates 后续判断与输出复用
    statuses = {"active", "partially_settled"} if model is QuotaReservation else {"reserved"}
    # 将数据库操作限定在 async_session() 的生命周期内，由上下文完成退出处理
    async with async_session() as discovery:
        # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
        rows = (
            await discovery.execute(
                select(*columns)
                .where(
                    model.status.in_(statuses),
                    model.expires_at <= db_time(now),
                    ~_unresolved_candidate_liability(model),
                    ~select(GatewayRequest.id)
                    .where(
                        GatewayRequest.enterprise_id == model.enterprise_id,
                        GatewayRequest.request_id == model.request_id,
                        GatewayRequest.status == "accounting_pending",
                    )
                    .correlate(model)
                    .exists(),
                )
                .order_by(model.expires_at, model.id)
                .limit(limit)
            )
        ).all()
        # 将 row、rows、model、QuotaReservation、_Candidate 交还调用方，作为 _reservation_candidates 的处理结果
        return [
            (
                _Candidate(row[0], row[1], row[2], quota_account_id=row[3])
                if model is QuotaReservation
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else _Candidate(*row)
            )
            for row in rows
        ]


def _pending(kind: str, candidate: _Candidate, *, reason: str = "unresolved_upstream_liability") -> None:
    """Report retained financial liability without turning it into a release."""
    # Log only stable resource identifiers, preserving existing pending accounting.
    record_pass_counts(pending=1)
    # 调用 log_item_result 完成 _pending 此阶段的边界操作
    log_item_result(
        "pending",
        entity=kind,
        identifiers={
            "reservation_id": candidate.id,
            "enterprise_id": candidate.enterprise_id,
            "request_id": candidate.request_id,
        },
        reason_code=reason,
    )


async def _expire_one_reservation(
    session: AsyncSession, model: _ReservationModel, candidate: _Candidate, *, now: datetime
) -> bool:
    """Recheck request/attempt ownership before touching one reservation and its ledger."""
    # Skip another owner's request instead of waiting while holding a child resource.
    request = await request_row(
        session, enterprise_id=candidate.enterprise_id, request_id=candidate.request_id, lock=True, skip_locked=True
    )
    # 根据 request 识别可提前完成的路径，避免继续执行后续步骤
    if request is None:
        # 将 此分支约定的值 交还调用方，作为 _expire_one_reservation 的处理结果
        return False
    # 依据 request.status 区分处理路径，保证 _expire_one_reservation 只执行适用分支
    if request.status == "accounting_pending":
        # 调用 _pending 完成 _expire_one_reservation 此阶段的边界操作
        _pending(_RESERVATION_KINDS[model], candidate, reason="accounting_pending")
        # 将 此分支约定的值 交还调用方，作为 _expire_one_reservation 的处理结果
        return False
    # 依据 model、QuotaReservation 区分处理路径，保证 _expire_one_reservation 只执行适用分支
    if model is QuotaReservation:
        # The hint is revalidated against Q later; never establish a read view before this guard.
        if candidate.quota_account_id is None:
            # 将 此分支约定的值 交还调用方，作为 _expire_one_reservation 的处理结果
            return False
        # 异步调用完成后保留 account，供 _expire_one_reservation 后续步骤使用
        account = await SqlAlchemyGovernanceRepository(session).account(
            candidate.enterprise_id, candidate.quota_account_id, lock=True
        )
        # 根据 account 识别可提前完成的路径，避免继续执行后续步骤
        if account is None:
            # 将 此分支约定的值 交还调用方，作为 _expire_one_reservation 的处理结果
            return False
        # 异步调用完成后保留 unresolved，供 _expire_one_reservation 后续步骤使用
        unresolved = await _has_unresolved_quota_liability(session, candidate)
        # 依据 unresolved 区分处理路径，保证 _expire_one_reservation 只执行适用分支
        if unresolved is None:
            # 调用 _pending 完成 _expire_one_reservation 此阶段的边界操作
            _pending(_RESERVATION_KINDS[model], candidate, reason="liability_rows_busy")
            # 将 此分支约定的值 交还调用方，作为 _expire_one_reservation 的处理结果
            return False
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # Window/cap candidates always carry an attempt key; quota is the sole nullable case.
        assert candidate.attempt_no is not None
        # Missing attempt remains releasable as before; the parent request must still exist.
        attempt = await attempt_row(
            session,
            enterprise_id=candidate.enterprise_id,
            request_id=candidate.request_id,
            attempt_no=candidate.attempt_no,
            lock=True,
        )
        # 保存 unresolved 的阶段状态，供 _expire_one_reservation 后续判断与输出复用
        unresolved = attempt is not None and (
            attempt.status in _UNRESOLVED_ATTEMPT_STATUSES
            or (
                attempt.may_have_consumed
                and (
                    attempt.terminal_at is None
                    or attempt.reconciliation_required
                    or (attempt.status in {"succeeded", "partial"} and attempt.settlement_status != "completed")
                )
            )
        )
    # 依据 unresolved 区分处理路径，保证 _expire_one_reservation 只执行适用分支
    if unresolved:
        # 调用 _pending 完成 _expire_one_reservation 此阶段的边界操作
        _pending(_RESERVATION_KINDS[model], candidate)
        # 将 此分支约定的值 交还调用方，作为 _expire_one_reservation 的处理结果
        return False
    # Lock only the exact reservation after R/A; recheck expiry and identity after any wait.
    loaded = (
        await session.execute(
            select(model)
            .where(model.id == candidate.id, model.enterprise_id == candidate.enterprise_id)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    # 经 cast 取得 row，供 _expire_one_reservation 后续步骤使用
    row = cast(_Reservation | None, loaded)
    # 保存 statuses 的阶段状态，供 _expire_one_reservation 后续判断与输出复用
    statuses = {"active", "partially_settled"} if model is QuotaReservation else {"reserved"}
    # 根据 row、row.request_id、candidate.request_id、row.status、statuses 识别可提前完成的路径，避免继续执行后续步骤
    if (
        row is None
        or row.request_id != candidate.request_id
        or row.status not in statuses
        or row.expires_at > db_time(now)
        or (model is QuotaReservation and cast(QuotaReservation, row).quota_account_id != candidate.quota_account_id)
        or (
            model is not QuotaReservation
            and cast(AccountWindowReservation | ProviderUsageCapReservation, row).attempt_no != candidate.attempt_no
        )
    ):
        # 将 此分支约定的值 交还调用方，作为 _expire_one_reservation 的处理结果
        return False
    # 依据 model、QuotaReservation 区分处理路径，保证 _expire_one_reservation 只执行适用分支
    if model is QuotaReservation:
        # Existing ledger retains release event idempotency and account/projection conservation.
        await QuotaLedgerService(SqlAlchemyGovernanceRepository(session)).release_reservation(
            enterprise_id=candidate.enterprise_id,
            reservation_id=row.id,
            reason=QuotaReservationReleaseReason.RESERVATION_EXPIRED.value,
            expired=True,
            occurred_at=now,
        )
        # 将 此分支约定的值 交还调用方，作为 _expire_one_reservation 的处理结果
        return True
    # 依据 model、ProviderUsageCapReservation 区分处理路径，保证 _expire_one_reservation 只执行适用分支
    if model is ProviderUsageCapReservation:
        # 经 cast 取得 cap，供 _expire_one_reservation 后续步骤使用
        cap = cast(ProviderUsageCapReservation, row)
        # The projection identity is exact; a missing projection retains existing release semantics.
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
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        # 依据 projection 区分处理路径，保证 _expire_one_reservation 只执行适用分支
        if projection is not None:
            # 经 max 取得 projection.inflight_quota_eq，供 _expire_one_reservation 后续步骤使用
            projection.inflight_quota_eq = max(Decimal("0"), projection.inflight_quota_eq - cap.authorized_quota_eq)
            # 保存 projection.last_reservation_id 的阶段状态，供 _expire_one_reservation 后续判断与输出复用
            projection.last_reservation_id = cap.id
            # 推进 projection.version 的累计状态，让后续判定包含本轮处理结果
            projection.version += 1
            # 保存 projection.updated_at 的阶段状态，供 _expire_one_reservation 后续判断与输出复用
            projection.updated_at = now
        # 保存 cap.released_quota_eq 的阶段状态，供 _expire_one_reservation 后续判断与输出复用
        cap.released_quota_eq = cap.authorized_quota_eq
    # Status and corresponding liability updates commit together in the caller's item transaction.
    row.status = "released" if model is ProviderUsageCapReservation else "expired"
    # 保存 row.released_at 的阶段状态，供 _expire_one_reservation 后续判断与输出复用
    row.released_at = now
    # 推进 row.version 的累计状态，让后续判定包含本轮处理结果
    row.version += 1
    # 保存 row.updated_at 的阶段状态，供 _expire_one_reservation 后续判断与输出复用
    row.updated_at = now
    # 将 此分支约定的值 交还调用方，作为 _expire_one_reservation 的处理结果
    return True


async def _expire_reservations(model: _ReservationModel, *, now: datetime, limit: int) -> int:
    """Share only reservation discovery and transaction ownership across three sweepers."""
    # 异步调用完成后保留 candidates，供 _expire_reservations 后续步骤使用
    candidates = await _reservation_candidates(model, now=now, limit=limit)
    # 保存 changed 的阶段状态，供 _expire_reservations 后续判断与输出复用
    changed = 0
    # 逐轮处理 candidates，使 _expire_reservations 按声明的范围推进
    for candidate in candidates:
        # No prior item's request, reservation or account lock survives this context.
        async with async_session() as session, session.begin():
            # 把资源使用限定在 item_scope(_RESERVATION_KINDS[model], {'reservati… 内，退出时交还上下文管理器收尾
            with item_scope(
                _RESERVATION_KINDS[model],
                {
                    "reservation_id": candidate.id,
                    "enterprise_id": candidate.enterprise_id,
                    "request_id": candidate.request_id,
                },
            ):
                # 推进 changed 的累计状态，让后续判定包含本轮处理结果
                changed += await _expire_one_reservation(session, model, candidate, now=now)
    # 将 changed 交还调用方，作为 _expire_reservations 的处理结果
    return changed


async def _expire_quota_reservations(*, now: datetime, limit: int) -> int:
    """Expire governance reservations without releasing unresolved upstream liability."""
    # 将 _expire_reservations、QuotaReservation、now、limit 交还调用方，作为 _expire_quota_reservations 的处理结果
    return await _expire_reservations(QuotaReservation, now=now, limit=limit)


async def _expire_window_reservations(*, now: datetime, limit: int) -> int:
    """Expire eligible account windows using the common request ownership boundary."""
    # 将 _expire_reservations、AccountWindowReservation、now、lim… 交还调用方，作为 _expire_window_reservations 的处理结果
    return await _expire_reservations(AccountWindowReservation, now=now, limit=limit)


async def _expire_provider_cap_reservations(*, now: datetime, limit: int) -> int:
    """Release eligible cap inflight amounts in the same transaction as their status."""
    # 将 _expire_reservations、ProviderUsageCapReservation、now、… 交还调用方，作为 _expire_provider_cap_reservations 的处理结果
    return await _expire_reservations(ProviderUsageCapReservation, now=now, limit=limit)


def _transition_stale_attempt(
    attempt: ProviderAttempt,
    request: GatewayRequest,
    *,
    now: datetime,
    unknown_usage_sla_seconds: int,
) -> str:
    """执行崩溃恢复的持久化部分，不重发网络请求。

    ``prepared`` 表示尚未安全发出上游请求，可以取消；``dispatching`` 无法证明
    上游是否收到请求，因此转为 ``unknown_usage`` 并等待对账。
    """

    # prepared 只能在明确没有消费可能时取消；若标记为已消费说明数据状态自相矛盾。
    if attempt.status == "prepared":
        # 根据 attempt.may_have_consumed 选择对应业务分支。
        if attempt.may_have_consumed:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("prepared attempt cannot be marked consumed")
        # 准备 attempt.status，作为当前流程的中间状态或输出数据。
        attempt.status = "cancelled"
        # 准备 attempt.error_code，作为当前流程的中间状态或输出数据。
        attempt.error_code = "prepared_heartbeat_expired"
        # 准备 attempt.error_summary，作为当前流程的中间状态或输出数据。
        attempt.error_summary = "prepared attempt cancelled before network dispatch"
        # 准备 attempt.terminal_at，作为当前流程的中间状态或输出数据。
        attempt.terminal_at = now
        # 准备 request.status，作为当前流程的中间状态或输出数据。
        request.status = "failed"
        # 准备 request.failure_code，作为当前流程的中间状态或输出数据。
        request.failure_code = "prepared_heartbeat_expired"
        # 准备 request.completed_at，作为当前流程的中间状态或输出数据。
        request.completed_at = now
        # 准备 disposition，作为当前流程的中间状态或输出数据。
        disposition = "prepared_cancelled"
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 当前恢复器只允许 dispatching 进入未知用量路径，其他状态不是可恢复候选。
        if attempt.status != "dispatching":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("attempt is not recoverable")
        # 准备 attempt.status，作为当前流程的中间状态或输出数据。
        attempt.status = "unknown_usage"
        # 准备 attempt.may_have_consumed，作为当前流程的中间状态或输出数据。
        attempt.may_have_consumed = True
        # 准备 attempt.reconciliation_required，作为当前流程的中间状态或输出数据。
        attempt.reconciliation_required = True
        # 准备 attempt.error_code，作为当前流程的中间状态或输出数据。
        attempt.error_code = "dispatch_heartbeat_expired"
        # 准备 attempt.error_summary，作为当前流程的中间状态或输出数据。
        attempt.error_summary = "dispatch outcome requires upstream reconciliation"
        # credits 计价没有可用的时间 SLA；其他计价模式至少保留 60 秒对账期限。
        pricing_rule = dict(dict(getattr(attempt, "pricing_snapshot", None) or {}).get("pricing_rule") or {})
        # 准备 attempt.unknown_usage_deadline_at，作为当前流程的中间状态或输出数据。
        attempt.unknown_usage_deadline_at = (
            None
            if pricing_rule.get("pricing_mode") == "credits"
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else now + timedelta(seconds=max(60, int(unknown_usage_sla_seconds)))
        )
        # 准备 attempt.terminal_at，作为当前流程的中间状态或输出数据。
        attempt.terminal_at = now
        # 准备 request.status，作为当前流程的中间状态或输出数据。
        request.status = "unknown_usage"
        # 准备 request.failure_code，作为当前流程的中间状态或输出数据。
        request.failure_code = "dispatch_heartbeat_expired"
        # 准备 disposition，作为当前流程的中间状态或输出数据。
        disposition = "dispatch_unknown"
    # 尝试和请求都推进版本/更新时间，供并发读者识别本次恢复写入。
    for row in (attempt, request):
        # 根据 hasattr(row, 'version') 选择对应业务分支。
        if hasattr(row, "version"):
            # 测试替身或不同模型可能没有 version；存在时才推进乐观版本。
            row.version += 1
        # 根据 hasattr(row, 'updated_at') 选择对应业务分支。
        if hasattr(row, "updated_at"):
            # 同理，只有模型提供更新时间字段时才写入恢复时刻。
            row.updated_at = now
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return disposition


async def _expire_prepared_resource_rows(
    session: AsyncSession,
    model: _ReservationModel,
    *,
    filters: tuple[ColumnElement[bool], ...],
    values: dict[str, Any],
) -> None:
    """Expire existing request resources by primary key without range UPDATE gaps."""
    # Caller owns R/A; new same-request children require an FK share lock on R and cannot appear here.
    ids = (await session.execute(select(model.id).where(*filters).order_by(model.id))).scalars().all()
    # 逐轮处理 ids，使 _expire_prepared_resource_rows 按声明的范围推进
    for row_id in ids:
        # Recheck original ownership/status in each current UPDATE; empty sets issue no write statement.
        await session.execute(update(model).where(model.id == row_id, *filters).values(**values))


async def _recover_stale_gateway_attempts(*, now: datetime, limit: int) -> dict[str, int]:
    """Discover stale identities without locks, then recover each request atomically."""
    # Recheck the same deadline under the attempt lock; a fresh heartbeat disqualifies a hint.
    stale_before = db_time(
        now - timedelta(seconds=max(15, int(getattr(settings, "GATEWAY_ATTEMPT_HEARTBEAT_TIMEOUT_SECONDS", 120))))
    )
    # 将数据库操作限定在 async_session() 的生命周期内，由上下文完成退出处理
    async with async_session() as discovery:
        # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
        rows = (
            await discovery.execute(
                select(
                    ProviderAttempt.id,
                    ProviderAttempt.enterprise_id,
                    ProviderAttempt.request_id,
                    ProviderAttempt.attempt_no,
                )
                .where(
                    ProviderAttempt.status.in_(_RECOVERABLE_ATTEMPT_STATUSES),
                    ProviderAttempt.heartbeat_at <= stale_before,
                )
                .order_by(ProviderAttempt.heartbeat_at, ProviderAttempt.id)
                .limit(limit)
            )
        ).all()
        # 按此处筛选与映射规则准备 candidates，限定后续处理的数据范围
        candidates = [_Candidate(*row) for row in rows]
    # 为 _recover_stale_gateway_attempts 固定 counts 的成员与顺序，后续处理以此集合为边界
    counts = {"prepared_cancelled": 0, "dispatch_unknown": 0}
    # 逐轮处理 candidates，使 _recover_stale_gateway_attempts 按声明的范围推进
    for candidate in candidates:
        # A new session has neither stale ORM state nor a discovery RR snapshot.
        async with async_session() as session, session.begin():
            # 异步调用完成后保留 request，供 _recover_stale_gateway_attempts 后续步骤使用
            request = await request_row(
                session,
                enterprise_id=candidate.enterprise_id,
                request_id=candidate.request_id,
                lock=True,
                skip_locked=True,
            )
            # 依据 request 区分处理路径，保证 _recover_stale_gateway_attempts 只执行适用分支
            if request is None:
                # Distinguish a busy parent from historical orphan data; neither authorizes a child write.
                existing = await request_row(
                    session, enterprise_id=candidate.enterprise_id, request_id=candidate.request_id, lock=False
                )
                # 依据 existing 区分处理路径，保证 _recover_stale_gateway_attempts 只执行适用分支
                if existing is None:
                    # 调用 record_pass_counts 完成 _recover_stale_gateway_attempts 此阶段的边界操作
                    record_pass_counts(failed=1)
                    # 调用 log_item_result 完成 _recover_stale_gateway_attempts 此阶段的边界操作
                    log_item_result(
                        "failed",
                        entity="gateway_attempt",
                        identifiers={
                            "attempt_id": candidate.id,
                            "enterprise_id": candidate.enterprise_id,
                            "request_id": candidate.request_id,
                            "attempt_no": candidate.attempt_no,
                        },
                        reason_code="gateway_request_missing",
                    )
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # Stale candidates originate directly from a non-null attempt number.
            assert candidate.attempt_no is not None
            # 异步调用完成后保留 attempt，供 _recover_stale_gateway_attempts 后续步骤使用
            attempt = await attempt_row(
                session,
                enterprise_id=candidate.enterprise_id,
                request_id=candidate.request_id,
                attempt_no=candidate.attempt_no,
                lock=True,
            )
            # 依据 attempt、attempt.id、candidate.id、attempt.status、_RECOVERABLE_ATTE… 区分处理路径，保证 _recover_stale_gateway_att…
            if (
                attempt is None
                or attempt.id != candidate.id
                or attempt.status not in _RECOVERABLE_ATTEMPT_STATUSES
                or attempt.heartbeat_at is None
                or attempt.heartbeat_at > stale_before
            ):
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # Account configuration is read without FOR UPDATE JOIN, avoiding incidental account locks.
            sla = (
                await session.execute(
                    select(ProviderAccount.unknown_usage_sla_seconds).where(
                        ProviderAccount.id == attempt.account_id,
                        ProviderAccount.scope_key == attempt.account_scope_key,
                    )
                )
            ).scalar_one_or_none()
            # 依据 sla 区分处理路径，保证 _recover_stale_gateway_attempts 只执行适用分支
            if sla is None:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 把资源使用限定在 item_scope('gateway_attempt', {'attempt_id': atte… 内，退出时交还上下文管理器收尾
            with item_scope(
                "gateway_attempt",
                {
                    "attempt_id": attempt.id,
                    "enterprise_id": attempt.enterprise_id,
                    "request_id": attempt.request_id,
                    "attempt_no": attempt.attempt_no,
                },
            ):
                # 经 _transition_stale_attempt 取得 disposition，供 _recover_stale_gateway_attempts 后续步骤使用
                disposition = _transition_stale_attempt(attempt, request, now=now, unknown_usage_sla_seconds=sla)
                # 依据 disposition 区分处理路径，保证 _recover_stale_gateway_attempts 只执行适用分支
                if disposition == "prepared_cancelled":
                    # Preserve request-wide quota matching; window/cap retain exact attempt ownership.
                    await _expire_prepared_resource_rows(
                        session,
                        QuotaReservation,
                        filters=(
                            QuotaReservation.enterprise_id == attempt.enterprise_id,
                            QuotaReservation.request_id == attempt.request_id,
                            QuotaReservation.status.in_({"active", "partially_settled"}),
                        ),
                        values=dict(
                            expires_at=now, heartbeat_at=now, version=QuotaReservation.version + 1, updated_at=now
                        ),
                    )
                    # 等待 _expire_prepared_resource_rows 完成 _recover_stale_gateway_attempts 此阶段的边界操作
                    await _expire_prepared_resource_rows(
                        session,
                        AccountWindowReservation,
                        filters=(
                            AccountWindowReservation.enterprise_id == attempt.enterprise_id,
                            AccountWindowReservation.request_id == attempt.request_id,
                            AccountWindowReservation.attempt_no == attempt.attempt_no,
                            AccountWindowReservation.status == "reserved",
                        ),
                        values=dict(
                            expires_at=now,
                            heartbeat_at=now,
                            version=AccountWindowReservation.version + 1,
                            updated_at=now,
                        ),
                    )
                    # 等待 _expire_prepared_resource_rows 完成 _recover_stale_gateway_attempts 此阶段的边界操作
                    await _expire_prepared_resource_rows(
                        session,
                        ProviderUsageCapReservation,
                        filters=(
                            ProviderUsageCapReservation.enterprise_id == attempt.enterprise_id,
                            ProviderUsageCapReservation.request_id == attempt.request_id,
                            ProviderUsageCapReservation.attempt_no == attempt.attempt_no,
                            ProviderUsageCapReservation.status == "reserved",
                        ),
                        values=dict(expires_at=now, version=ProviderUsageCapReservation.version + 1, updated_at=now),
                    )
                # Slot leases are not financial liability; both outcomes release them only after other locks.
                await session.execute(
                    update(AccountLease)
                    .where(
                        AccountLease.scope_key == attempt.account_scope_key,
                        AccountLease.request_id == attempt.request_id,
                        AccountLease.attempt_no == attempt.attempt_no,
                        AccountLease.released_at.is_(None),
                    )
                    .values(released_at=now, heartbeat_at=now, version=AccountLease.version + 1, updated_at=now)
                )
                # 推进 counts[disposition] 的累计状态，让后续判定包含本轮处理结果
                counts[disposition] += 1
                # 调用 log_item_result 完成 _recover_stale_gateway_attempts 此阶段的边界操作
                log_item_result(
                    "unknown" if disposition == "dispatch_unknown" else "skipped",
                    entity="gateway_attempt",
                    identifiers={
                        "attempt_id": attempt.id,
                        "enterprise_id": attempt.enterprise_id,
                        "request_id": attempt.request_id,
                        "attempt_no": attempt.attempt_no,
                    },
                    reason_code=attempt.error_code,
                )
    # 将 counts 交还调用方，作为 _recover_stale_gateway_attempts 的处理结果
    return counts


async def run_reservation_expiry_pass(*, batch_size: int | None = None) -> dict[str, int]:
    """Recover stale requests first, then expire each liability in its own request transaction."""
    # Four discovery passes and their writes never share a transaction or retained row locks.
    limit = max(1, min(batch_size or settings.RESERVATION_SWEEPER_BATCH_SIZE, 5000))
    # 经 _now 取得 now，供 run_reservation_expiry_pass 后续步骤使用
    now = _now()
    # 异步调用完成后保留 recovery，供 run_reservation_expiry_pass 后续步骤使用
    recovery = await _recover_stale_gateway_attempts(now=now, limit=limit)
    # 异步调用完成后保留 quota，供 run_reservation_expiry_pass 后续步骤使用
    quota = await _expire_quota_reservations(now=now, limit=limit)
    # 异步调用完成后保留 window，供 run_reservation_expiry_pass 后续步骤使用
    window = await _expire_window_reservations(now=now, limit=limit)
    # 异步调用完成后保留 provider_cap，供 run_reservation_expiry_pass 后续步骤使用
    provider_cap = await _expire_provider_cap_reservations(now=now, limit=limit)
    # 为 run_reservation_expiry_pass 固定 result 的成员与顺序，后续处理以此集合为边界
    result = {
        "gateway_prepared_cancelled": recovery["prepared_cancelled"],
        "gateway_dispatch_unknown": recovery["dispatch_unknown"],
        "quota": quota,
        "window": window,
        "provider_cap": provider_cap,
    }
    # Unknown dispatch remains pending rather than counted as financially released.
    record_pass_counts(
        succeeded=sum(result.values()) - recovery["dispatch_unknown"],
        pending=recovery["dispatch_unknown"],
        details=result,
    )
    # 将 result 交还调用方，作为 run_reservation_expiry_pass 的处理结果
    return result


# 业务意图：按配置间隔循环扫尾；普通失败只记日志，取消仍向外传播。
async def reservation_expiry_loop() -> None:
    """按配置间隔循环扫尾；普通失败只记日志，取消仍向外传播。"""

    # 最短间隔为 5 秒，防止异常配置造成高频扫描。
    interval = max(5, int(settings.RESERVATION_SWEEPER_INTERVAL_SECONDS))
    # 循环没有固定次数上限，直到进程取消；每轮失败后仍等待下一次间隔。
    while True:
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 run_reservation_expiry_pass 完成当前阶段的外部交互或状态处理。
            await run_reservation_expiry_pass()
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except asyncio.CancelledError:
            # 取消是服务关闭信号，必须重新抛出以结束后台 task。
            raise
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception:
            # 其他异常只影响本轮；保留日志后继续定时扫描。
            logger.exception("Reservation expiry pass failed")
        # 成功或失败后都等待配置间隔，下一轮重新获取数据库状态。
        await asyncio.sleep(interval)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["reservation_expiry_loop", "run_reservation_expiry_pass"]
