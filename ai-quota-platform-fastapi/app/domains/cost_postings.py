"""Date-bounded immutable cost postings shared by reports, CSV and scheduled statements."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import case, false, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only

from app.domains.accounting.models import UsageRecord
from app.domains.costing.models import UsageCostEntry as Entry
from app.utils.bulk import query_pages


def posting_conditions(
    owner: int | None, dimensions: list[Any], start_at: datetime | None, end_at: datetime | None, include_control: bool
) -> list[Any]:
    """Resolve dimension and tenant permissions without filtering the original usage date."""
    visible = Entry.usage_record_id.in_(select(UsageRecord.id).where(*dimensions))
    conditions = [or_(visible, Entry.usage_record_id.is_(None)) if include_control else visible]
    if owner is not None:
        conditions.append(Entry.enterprise_id == owner)
    if start_at is not None:
        conditions.append(Entry.occurred_at >= start_at)
    if end_at is not None:
        conditions.append(Entry.occurred_at < end_at)
    return conditions


@dataclass(frozen=True)
class PostingTotals:
    currency: str
    recognized: Decimal
    confirmed: Decimal

    def fields(self) -> dict:
        return {
            "base_currency": self.currency,
            "recognized_base_cost": format(self.recognized, "f"),
            "statement_confirmed_base_cost": format(self.confirmed, "f"),
        }


@dataclass
class PostingWindow:
    owner: int | None
    dimensions: list[Any]
    start: datetime | None
    end: datetime | None
    include_control: bool
    maximum: int | None = None
    extra_count: int = 0

    def _time(self) -> list:
        terms = []
        if self.start is not None:
            terms.append(Entry.occurred_at >= self.start)
        if self.end is not None:
            terms.append(Entry.occurred_at < self.end)
        if self.maximum is not None:
            terms.append(Entry.id <= self.maximum)
        if self.owner is not None:
            terms.append(Entry.enterprise_id == self.owner)
        return terms

    def _extra(self):
        outside = []
        if self.start is not None:
            outside.append(UsageRecord.accounted_at < self.start)
        if self.end is not None:
            outside.append(UsageRecord.accounted_at >= self.end)
        control = Entry.usage_record_id.is_(None) if self.include_control else false()
        other_period = (
            Entry.usage_record_id.in_(select(UsageRecord.id).where(*self.dimensions, or_(*outside)))
            if outside
            else false()
        )
        return select(Entry).where(*self._time(), or_(control, other_period))

    async def prepare(self, session: AsyncSession, *, maximum: int | None = None) -> int:
        """Freeze the posting watermark as well as the usage watermark for delayed mail."""
        self.maximum = (
            maximum
            if maximum is not None
            else int(await session.scalar(select(func.max(Entry.id)).where(*self._time())) or 0)
        )
        self.extra_count = int(
            await session.scalar(self._extra().with_only_columns(func.count(Entry.id), maintain_column_froms=True)) or 0
        )
        return self.extra_count

    async def amounts(self, session: AsyncSession, ids: list[int]) -> dict[int, PostingTotals]:
        """Rows have already passed usage visibility and are keyed by globally unique PK."""
        signed = case((Entry.direction == "debit", Entry.base_amount), else_=-Entry.base_amount)
        result = await session.execute(
            select(
                Entry.usage_record_id,
                Entry.base_currency,
                func.sum(signed),
                func.sum(case((Entry.source_statement_item_id.is_not(None), signed), else_=0)),
            )
            .where(*self._time(), Entry.usage_record_id.in_(ids))
            .group_by(Entry.usage_record_id, Entry.base_currency)
        )
        values: dict[int, PostingTotals] = {}
        for row_id, currency, total, confirmed in result.all():
            if row_id in values:
                raise ValueError("actual_cost_base_currency_mismatch")
            values[row_id] = PostingTotals(currency, total, confirmed)
        return values

    async def other_postings(self, session: AsyncSession):
        """Yield adjustments to earlier usage and controls without duplicating billable quantities."""
        statement = self._extra().options(
            load_only(
                Entry.id,
                Entry.entry_id,
                Entry.usage_record_id,
                Entry.occurred_at,
                Entry.direction,
                Entry.source_statement_item_id,
                Entry.base_amount,
                Entry.base_currency,
                Entry.provider_account_id,
                Entry.entry_type,
                raiseload=True,
            )
        )
        async for entries in query_pages(
            session, statement, keys=[Entry.occurred_at, Entry.id], total=self.extra_count, descending=True
        ):
            ids = {entry.usage_record_id for entry in entries if entry.usage_record_id is not None}
            facts = (
                (
                    await session.scalars(
                        select(UsageRecord)
                        .where(UsageRecord.id.in_(ids), *self.dimensions)
                        .options(
                            load_only(
                                UsageRecord.id,
                                UsageRecord.request_id,
                                UsageRecord.user_id,
                                UsageRecord.access_key_id,
                                UsageRecord.department_id,
                                UsageRecord.project_id,
                                UsageRecord.requested_model_raw,
                                UsageRecord.requested_collection_id,
                                UsageRecord.remote_model_id,
                                UsageRecord.provider_id,
                                UsageRecord.provider_account_id,
                                UsageRecord.target_pool_id,
                                raiseload=True,
                            )
                        )
                    )
                ).all()
                if ids
                else []
            )
            by_id = {row.id: row for row in facts}
            batch = []
            for entry in entries:
                value = entry.base_amount if entry.direction == "debit" else -entry.base_amount
                cost = PostingTotals(
                    entry.base_currency, value, value if entry.source_statement_item_id is not None else Decimal(0)
                )
                usage = by_id.get(entry.usage_record_id)
                if entry.usage_record_id is not None and usage is None:
                    raise ValueError("posting_usage_visibility_changed")
                batch.append((entry, usage, cost))
            yield batch


def posting_fields(entry: Entry, usage: UsageRecord | None, cost: PostingTotals) -> dict[str, Any]:
    return {
        "accounting_kind": "cost_posting",
        "cost_entry_id": entry.entry_id,
        "cost_occurred_at": entry.occurred_at.isoformat(timespec="microseconds") + "Z",
        "cost_entry_type": entry.entry_type,
        **{
            field: getattr(usage, field, None)
            for field in (
                "request_id",
                "user_id",
                "access_key_id",
                "department_id",
                "project_id",
                "requested_model_raw",
                "requested_collection_id",
                "remote_model_id",
                "provider_id",
                "target_pool_id",
            )
        },
        "provider_account_id": entry.provider_account_id,
        "collection_id": getattr(usage, "requested_collection_id", None),
        "total_tokens": 0,
        "quota_eq_amount": "0",
        "input_tokens": 0,
        "output_tokens": 0,
        "cache_read_tokens": 0,
        "cache_creation_tokens": 0,
        "reasoning_tokens": 0,
        **cost.fields(),
    }
