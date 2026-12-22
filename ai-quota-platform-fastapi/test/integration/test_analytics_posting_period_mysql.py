# Explicit fixture imports are collected by pytest.
"""Late entries belong to the posting window and gateway totals share the visible request set."""

import csv
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from io import StringIO

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.database import get_db
from app.core.deps import get_current_user
from app.domains.accounting.api import usage_file_chunks
from app.domains.accounting.models import OutboxEvent
from app.domains.analytics.api import router
from app.domains.analytics.models import UsageDaily, UsageHourly
from app.domains.background_runtime import _process_outbox_event
from app.domains.costing.contracts import EntryType
from app.domains.costing.repository import SqlAlchemyCostingRepository
from app.domains.platform.models.user import User
from test.integration.test_provider_account_creation_mysql import _account_engine
from test.integration.test_statement_settlement_mysql import (
    settlement_schema as settlement_schema,
)
from test.support.component_licensing import install_component_license
from test.unit.test_licensing_p1 import issuer as issuer


@pytest.mark.asyncio
async def test_posting_window(settlement_schema, issuer, monkeypatch):
    engine = _account_engine(settlement_schema)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with sessions.begin() as db:
            owner = await db.get(User, 101)
            other = await db.get(User, 103)
            repo = SqlAlchemyCostingRepository(db)
            posted_at = datetime(2026, 9, 6, 1)
            cost = await repo.get_entry_by_id(1, 8701)
            change = replace(
                cost.draft,
                idempotency_key="review-adjustment",
                entry_type=EntryType.RECONCILIATION_ADJUSTMENT,
                payload_hash="1a" * 32,
                occurred_at=posted_at.replace(tzinfo=UTC),
                recognition_basis="provider_statement",
                reason_code="provider_statement_difference",
            )
            adjustment = await repo.append_entry(change)
            assert (await repo.append_entry(change)).id == adjustment.id
        async with sessions.begin() as db:
            event = (
                await db.scalars(
                    select(OutboxEvent).where(
                        OutboxEvent.event_type == "cost_posted", OutboxEvent.aggregate_id == str(adjustment.id)
                    )
                )
            ).one()
            await _process_outbox_event(db, event)
            hour = await db.scalar(
                select(UsageHourly).where(UsageHourly.enterprise_id == 1, UsageHourly.bucket_start == posted_at)
            )
            day = await db.scalar(
                select(UsageDaily).where(UsageDaily.enterprise_id == 1, UsageDaily.bucket_date == posted_at.date())
            )
            assert hour.request_count == day.request_count == 0
            assert hour.recognized_base_cost == day.recognized_base_cost == change.signed_base_amount
        await install_component_license(sessions, issuer, monkeypatch, components=("operations.sla",))

        async def database():
            async with sessions() as session:
                yield session

        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_db] = database
        app.dependency_overrides[get_current_user] = lambda: owner
        observed = []
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            for begin, end in [("08-01", "09-01"), ("09-01", "10-01"), ("08-01", "10-01")]:
                params = {"start_at": f"2026-{begin}T00:00:00Z", "end_at": f"2026-{end}T00:00:00Z"}

                async def load(path, filters=None, params=params):
                    res = await client.get("/api/v1/analytics/" + path, params={**params, **(filters or {})})
                    assert res.status_code == 200
                    payload = res.json()["data"]
                    items = (
                        payload["actual_cost"]["by_base_currency"]
                        if path == "overview"
                        else [c for item in payload["items"] for c in item["actual_cost_by_base_currency"]]
                    )
                    return sum((Decimal(str(row["recognized_base_cost"])) for row in items), Decimal(0))

                values = (
                    await load("overview"),
                    await load("trend"),
                    await load("trend", {"provider_id": 1001}),
                )
                assert values[0] == values[1] == values[2]
                if begin == "09-01":
                    chunks = usage_file_chunks(engine, owner, {**params, "enterprise_id": 1, "provider_id": 1001})
                    data = b"".join([page async for page in chunks]).decode("utf-8-sig")
                    rows = list(csv.DictReader(StringIO(data)))
                    assert len(rows) == 1
                    assert rows[0]["accounting_kind"] == "cost_posting"
                    assert rows[0]["cost_entry_id"] == adjustment.entry_id
                    assert Decimal(rows[0]["recognized_base_cost"]) == values[0]
                    assert Decimal(rows[0]["quota_eq_amount"]) == 0
                observed.append(values)
            assert observed[1][0] == observed[1][2] > 0
            assert observed[0][0] + observed[1][0] == observed[2][0]
            params = {
                "start_at": "2026-08-01T00:00:00Z",
                "end_at": "2026-09-01T00:00:00Z",
                "provider_id": 1002,
            }

            def as_user(who):
                return lambda: who

            for principal in (owner, other):
                if principal == other:
                    params.pop("provider_id")

                app.dependency_overrides[get_current_user] = as_user(principal)
                data = []
                for path in ("overview", "trend", "sla"):
                    res = await client.get("/api/v1/analytics/" + path, params=params)
                    assert res.status_code == 200
                    body = res.json()["data"]
                    if path == "overview":
                        data.append(body["governance_usage"]["requests"])
                    if path == "trend":
                        data.append(sum(x["requests"] for x in body["items"]))
                    if path == "sla":
                        data.extend([body["requests"], body["success_rate"], body["status_counts"]])
                assert data[:3] == [0, 0, 0] and data[3] is None
                assert data[4] == {}
    finally:
        await engine.dispose()
