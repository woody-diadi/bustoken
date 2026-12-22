"""F37. Exercise budget and alert thresholds independently using approved financial periods."""

from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker
from starlette.requests import Request

from app.domains.alerting import evaluators
from app.domains.costing import api
from app.domains.costing.budget_mutations import create_financial_budget_draft
from app.domains.costing.models import FinancialBudgetPeriod, UsageCostEntry
from app.domains.platform.models.user import User
from test.integration.test_provider_account_creation_mysql import _account_engine
from test.integration.test_statement_settlement_mysql import clone
from test.integration.test_statement_settlement_mysql import settlement_schema as settlement_schema


@pytest.mark.asyncio
async def test_budget_warning_settings(settlement_schema, monkeypatch):
    engine = _account_engine(settlement_schema)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with sessions.begin() as db:
            (await db.get(User, 101)).is_active = True
            cost = await db.get(UsageCostEntry, 8701)
            for month in (9, 10, 11):
                name = f"review-budget-{month}"
                db.add(
                    clone(
                        cost,
                        entry_id=name,
                        idempotency_key=name,
                        entry_type="reconciliation_adjustment",
                        settlement_amount=Decimal(10),
                        base_amount=Decimal(72),
                        occurred_at=datetime(2026, month, 6, 1),
                        recognition_basis="provider_statement",
                        reason_code="provider_statement_difference",
                    )
                )
        for month, planned, ratio, observations in [
            (9, "120", "0.5", (1, 1)),
            (10, "120", "0.9", (0, 0)),
            (11, "0", "0.5", (1, 1)),
        ]:
            async with sessions() as db:
                row = await create_financial_budget_draft(
                    db,
                    enterprise_id=1,
                    actor_user_id=101,
                    payload={
                        "scope_type": "enterprise",
                        "period_start": datetime(2026, month, 1, tzinfo=UTC),
                        "period_end": datetime(2026, month + 1, 1, tzinfo=UTC),
                        "planned_amount": planned,
                        "warning_ratio": ratio,
                    },
                )
                budget_id = row.id
            async with sessions() as db:
                request = Request(
                    {
                        "type": "http",
                        "method": "POST",
                        "path": f"/financial-budget-periods/{budget_id}/approve",
                        "headers": [],
                        "query_string": b"",
                    }
                )
                result = await api.approve_financial_budget(budget_id, request, db, await db.get(User, 101))
                assert result.status_code == 200
            async with sessions() as db:
                approved = await db.get(FinancialBudgetPeriod, budget_id)
                assert approved.warning_ratio == Decimal(ratio) and approved.status == "active"
                now = datetime(2026, month, 10)
                monkeypatch.setattr(evaluators, "_now", lambda current=now: current)
                actual = await evaluators._budget_actual(db, approved)
                assert actual == 72
                counts = []
                for threshold in (80, 50):
                    policy = SimpleNamespace(
                        enterprise_id=1,
                        settings={"operator": "gte", "threshold_percent": threshold, "scope_types": ["enterprise"]},
                    )
                    counts.append(len(await evaluators.evaluate_financial_budget(db, policy)))
                assert tuple(counts) == observations
    finally:
        await engine.dispose()
