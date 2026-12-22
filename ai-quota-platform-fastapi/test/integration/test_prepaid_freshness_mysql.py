"""F31. An exhausted, native-only balance and the freshness of percentage alarms."""

from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.domains.alerting import evaluators
from app.domains.supply.models import AccountQuotaWindow, ProviderAccount
from test.integration.test_provider_account_creation_mysql import _account_engine
from test.integration.test_statement_settlement_mysql import settlement_schema as settlement_schema
from test.unit import test_quota_source_runtime as fixture


@pytest.mark.asyncio
async def test_prepaid_observation(settlement_schema):
    upstream = fixture.deepseek_payload(available=False)
    upstream["balance_infos"] = [
        {"currency": "CNY", "total_balance": "0.00", "granted_balance": "0.00", "topped_up_balance": "0.00"}
    ]
    sample = fixture.fake_quota_response(upstream, observed_at=fixture.NOW + timedelta(seconds=1))
    source = fixture.ActiveHttpQuotaSource(
        fixture.deepseek_definition(),
        fixture.QuotaSourceValidator(fixture.StaticHostResolver({"api.deepseek.com": (fixture.PUBLIC_IP,)})),
        fixture.FakeQuotaTransport((sample,)),
        clock=lambda: fixture.NOW + timedelta(seconds=2),
    )
    result = await source.fetch(fixture.fetch_request())
    native = next(x for x in result.resources if x.native_resource_code == "CNY")
    assert native.status.value == "exhausted" and native.remaining_value == 0 and native.limit_value is None
    policy = SimpleNamespace(
        enterprise_id=1, settings={"operator": "lte", "threshold_percent": 20, "window_types": ["balance"]}
    )
    engine = _account_engine(settlement_schema)
    try:
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with sessions() as db:
            account = await db.get(ProviderAccount, 3101)
            row = await db.get(AccountQuotaWindow, 3801)
            account.availability_mode = "prepaid_balance"
            row.window_type = native.window_type.value
            row.native_resource_code = native.native_resource_code
            row.unit = native.unit
            row.status = native.status.value
            row.remaining_value = native.remaining_value
            row.limit_value = native.limit_value
            row.used_value = None
            row.utilization = None
            now = evaluators._now()
            row.observed_at = now - timedelta(hours=2)
            row.stale_at = now + timedelta(minutes=10)

            async def compare(phase, expected):
                await db.flush()
                prepaid = await evaluators.evaluate_upstream_prepaid_balance(db, policy)
                generic = await evaluators.evaluate_upstream_quota_window(db, policy)
                actual = len(prepaid), len(generic)
                assert prepaid.measured == generic.measured, phase
                assert actual == expected

            await compare("native", (1, 1))
            row.status = "available"
            row.remaining_value = Decimal("5")
            await compare("no-basis", (0, 0))
            policy.settings.update(balance_currency="USD", minimum_balance=10)
            await compare("other-currency", (0, 0))
            policy.settings.update(balance_currency="CNY")
            await compare("absolute", (1, 1))
            row.status = "warning"
            row.remaining_value = Decimal("5")
            row.limit_value = Decimal("100")
            row.used_value = Decimal("95")
            await compare("fresh", (1, 1))
            row.stale_at = now - timedelta(hours=1)
            await compare("stale", (0, 0))
            await db.rollback()
    finally:
        await engine.dispose()
