"""Reconcile an estimated usage fact under the original request and reservation locks."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.accounting.contracts import FactConflictError, UsageFact
from app.domains.accounting.models import ProviderAttempt
from app.domains.accounting.request_locks import request_row
from app.domains.governance.contracts import ZERO, SettlementInstruction, db_time
from app.domains.governance.ledger import QuotaLedgerService
from app.domains.governance.repository import SqlAlchemyGovernanceRepository
from app.domains.supply.models import (
    AccountWindowReservation,
    ProviderUsageCapProjection,
    ProviderUsageCapReservation,
)


async def settle_correction(db: AsyncSession, target: UsageFact, reversal: UsageFact, replacement: UsageFact) -> None:
    """The fact pair is the unique receipt. Only the delta reaches the projections."""
    context = target.context
    tenant, identity = context.enterprise_id, context.request_id
    request = await request_row(db, enterprise_id=tenant, request_id=identity)
    attempt = await db.scalar(
        select(ProviderAttempt)
        .where(
            ProviderAttempt.enterprise_id == tenant,
            ProviderAttempt.request_id == identity,
            ProviderAttempt.id == context.provider_attempt_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if (
        request is None
        or attempt is None
        or attempt.usage_quality != "estimated"
        or not attempt.reconciliation_required
        or attempt.settlement_status != "completed"
        or target.id is None
        or reversal.id is None
        or replacement.id is None
        or context.quota_reservation_id is None
    ):
        raise FactConflictError("estimate_not_pending")
    repository = SqlAlchemyGovernanceRepository(db)
    reservation = await repository.reservation(tenant, context.quota_reservation_id, lock=True)
    if (
        reservation is None
        or reservation.request_id != identity
        or reservation.attempt_no != attempt.attempt_no
        or reservation.settled_quota_eq != target.quota_eq_amount
    ):
        raise FactConflictError("estimate_reservation_mismatch")

    ledger = QuotaLedgerService(repository)
    for fact in (reversal, replacement):
        # A zero estimate has no debit to reverse.
        if fact is reversal and fact.quota_eq_amount == ZERO:
            continue
        assert fact.id is not None
        await ledger.settle(
            tenant,
            SettlementInstruction(
                reservation_id=reservation.id,
                usage_record_id=fact.id,
                quota_eq_amount=fact.quota_eq_amount,
                final_attempt=True,
                occurred_at=fact.accounted_at,
                accounting_kind=fact.accounting_kind.value,
                reversal_of_usage_record_id=fact.reversal_of_id,
            ),
        )

    exact = replacement.quota_eq_amount
    delta = exact - target.quota_eq_amount
    cap = await db.scalar(
        select(ProviderUsageCapReservation)
        .where(
            ProviderUsageCapReservation.enterprise_id == tenant,
            ProviderUsageCapReservation.request_id == identity,
            ProviderUsageCapReservation.attempt_no == attempt.attempt_no,
            ProviderUsageCapReservation.provider_id == attempt.provider_id,
        )
        .with_for_update()
    )
    if cap is None or cap.status not in {"settled", "late_settled"} or cap.settled_quota_eq != target.quota_eq_amount:
        raise FactConflictError("estimate_cap_mismatch")
    projection = await db.scalar(
        select(ProviderUsageCapProjection)
        .where(
            ProviderUsageCapProjection.enterprise_id == tenant,
            ProviderUsageCapProjection.access_key_id == cap.access_key_id,
            ProviderUsageCapProjection.quota_cycle_id == cap.quota_cycle_id,
            ProviderUsageCapProjection.provider_id == cap.provider_id,
        )
        .with_for_update()
    )
    if projection is None or projection.settled_quota_eq < cap.settled_quota_eq:
        raise FactConflictError("estimate_projection_mismatch")
    projection.settled_quota_eq += delta
    projection.last_usage_record_id = replacement.id
    projection.version += 1
    cap.settled_quota_eq = exact
    cap.settled_at = db_time(replacement.accounted_at)
    cap.overrun_quota_eq = max(ZERO, exact - cap.authorized_quota_eq)
    cap.candidate_exempt_quota_eq = min(
        exact, max(ZERO, projection.settled_quota_eq + projection.inflight_quota_eq - cap.regular_cap_quota_eq_snapshot)
    )
    cap.version += 1

    windows = await db.scalars(
        select(AccountWindowReservation)
        .where(
            AccountWindowReservation.enterprise_id == tenant,
            AccountWindowReservation.scope_key == attempt.account_scope_key,
            AccountWindowReservation.request_id == identity,
            AccountWindowReservation.attempt_no == attempt.attempt_no,
        )
        .order_by(AccountWindowReservation.id)
        .with_for_update()
    )
    for row in windows:
        if (
            row.status not in {"settled", "late_settled"}
            or row.settlement_quality != "estimated"
            or row.confirmed_quota_eq != target.quota_eq_amount
        ):
            raise FactConflictError("estimate_window_mismatch")
        row.confirmed_quota_eq = exact
        row.overrun_quota_eq = max(ZERO, exact - row.estimated_quota_eq)
        row.settlement_quality = "exact"
        row.version += 1

    request.accumulated_quota_eq = Decimal(request.accumulated_quota_eq) + delta
    request.version += 1
    attempt.usage_quality = "exact"
    attempt.reconciliation_required = False
    attempt.version += 1
