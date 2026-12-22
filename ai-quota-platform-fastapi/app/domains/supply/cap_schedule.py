"""Calculate provider cap boundaries from the owning account's governance calendar."""

from datetime import UTC
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.governance.contracts import as_utc
from app.domains.governance.models import QuotaAccount, QuotaCycle, QuotaCyclePolicy
from app.domains.governance.repository import SqlAlchemyGovernanceRepository
from app.domains.governance.reset_runtime import cycle_bounds
from app.domains.platform.models.enterprise import Enterprise
from app.domains.supply.api_support import SupplyApiError


async def _subject(
    db: AsyncSession,
    enterprise_id: int,
    scope: str,
    subject: int,
    *,
    lock: bool,
) -> QuotaAccount:
    """Resolve only an active subject in the selected tenant."""
    value = {
        "enterprise": QuotaAccount.enterprise_id,
        "access_key": QuotaAccount.access_key_id,
        "department": QuotaAccount.department_id,
    }.get(scope)
    if value is None:
        raise SupplyApiError("invalid_request", "invalid cap scope", status_code=400)
    statement = select(QuotaAccount).where(
        QuotaAccount.enterprise_id == enterprise_id,
        QuotaAccount.scope_type == scope,
        value == subject,
        QuotaAccount.status == "active",
    )
    account = await db.scalar(statement.with_for_update(read=True) if lock else statement)
    if account is None:
        raise SupplyApiError("provider_cap_scope_not_found", "active cap account not found", status_code=404)
    return account


async def next_boundary(db: AsyncSession, enterprise_id: int, scope: str, subject: int) -> str:
    """Use the closest enabled parent calendar or the tenant's first day of next month."""
    account: QuotaAccount | None = await _subject(db, enterprise_id, scope, subject, lock=True)
    seen = set()
    policy = None
    while account is not None and account.id not in seen:
        seen.add(account.id)
        policy = await db.scalar(
            select(QuotaCyclePolicy)
            .where(
                QuotaCyclePolicy.enterprise_id == enterprise_id,
                QuotaCyclePolicy.quota_account_id == account.id,
                QuotaCyclePolicy.enabled.is_(True),
            )
            .with_for_update(read=True)
            .execution_options(populate_existing=True)
        )
        if policy is not None or not account.parent_quota_account_id:
            break
        account = await db.scalar(
            select(QuotaAccount)
            .where(
                QuotaAccount.enterprise_id == enterprise_id,
                QuotaAccount.id == account.parent_quota_account_id,
            )
            .with_for_update(read=True)
        )
    if policy is None:
        zone = await db.scalar(select(Enterprise.financial_timezone).where(Enterprise.id == enterprise_id))
        policy = QuotaCyclePolicy(
            period_type="monthly",
            timezone=zone or "UTC",
            anchor_day=1,
            anchor_hour=0,
            anchor_minute=0,
            allocation_quota_eq=0,
            calendar_rule_version="calendar-v1",
        )
    now = as_utc(await SqlAlchemyGovernanceRepository(db).database_time())
    _, end = cycle_bounds(policy, now)
    return end.astimezone(ZoneInfo(policy.timezone)).isoformat()


async def current_boundary(db: AsyncSession, enterprise_id: int, scope: str, subject: int) -> str:
    """A preview for an active key uses the same period start as dispatch."""
    account = await _subject(db, enterprise_id, scope, subject, lock=False)
    now = await SqlAlchemyGovernanceRepository(db).database_time()
    start = await db.scalar(
        select(QuotaCycle.period_start)
        .where(
            QuotaCycle.enterprise_id == enterprise_id,
            QuotaCycle.quota_account_id == account.id,
            QuotaCycle.status == "active",
            ~QuotaCycle.cycle_key.startswith("issuance:"),
            QuotaCycle.period_start <= now,
            QuotaCycle.period_end > now,
        )
        .order_by(QuotaCycle.period_start.desc())
        .limit(1)
    )
    return as_utc(start or now).astimezone(UTC).isoformat()
