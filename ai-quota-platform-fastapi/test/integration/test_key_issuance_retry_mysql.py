"""First issuance, replay and first-period funding use one ledger transaction."""

# Explicit fixture imports are collected by pytest.
from datetime import UTC, datetime, timedelta
from decimal import Decimal
import json

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker
from starlette.requests import Request

from app.domains.governance.api import create_access_key_issuance
from app.domains.governance.models import AccessKeyIssuance, QuotaBalanceProjection, QuotaCycle, QuotaCyclePolicy
from app.domains.platform.models.user import User
from test.integration.test_gateway_background_claims_mysql import (
    claims_schema as claims_schema,
)
from test.integration.test_provider_account_creation_mysql import _account_engine


@pytest.mark.asyncio
async def test_issuance_retry(claims_schema):
    engine = _account_engine(claims_schema)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with sessions.begin() as s:
            for i in (101, 103):
                user = await s.get(User, i)
                user.is_active = True
            source = await s.get(QuotaBalanceProjection, 7807)
            source.credited_quota_eq = source.available_quota_eq = Decimal(100)

        async def issue(key, expiry=None, amount="10"):
            req = Request(
                {
                    "type": "http",
                    "path": "/api/v1/access-key-issuances",
                    "method": "POST",
                    "headers": [(b"idempotency-key", key.encode())],
                    "query_string": b"",
                }
            )
            body = {
                "owner_user_id": 103,
                "name": "sample",
                "scope_type": "department",
                "department_id": 11,
                "allocated_quota_eq": amount,
                "allowed_client_types": ["openai_chat"],
            }
            if expiry:
                body["claim_expires_at"] = expiry
            async with sessions() as s:
                result = await create_access_key_issuance(req, body, s, await s.get(User, 101))
            async with sessions() as s:
                n = await s.scalar(select(func.count()).select_from(AccessKeyIssuance))
                available = (await s.get(QuotaBalanceProjection, 7807)).available_quota_eq
            data = json.loads(result.body)["data"]
            return result.status_code, data.get("id"), n, available

        first = await issue("one")
        same = await issue("one")
        assert (await issue("one", amount="11"))[0] == 409
        async with sessions() as s:
            row = await s.get(AccessKeyIssuance, first[1])
            cycle = (
                await s.scalars(select(QuotaCycle).where(QuotaCycle.quota_account_id == row.key_quota_account_id))
            ).one()
            assert cycle.status == "active" and cycle.credited_quota_eq == 10
            assert not (await s.get(QuotaCyclePolicy, cycle.policy_id)).enabled
            assert row.claim_expires_at - row.created_at == timedelta(days=1)
        again = await issue("two")
        expired = (datetime.now(UTC) + timedelta(days=1)).isoformat()
        explicit = await issue("three", expired)
        replay = await issue("three", expired)
        assert explicit == replay
        assert first[0] == 201 and first[3] == 90
        assert same == first
        assert again[0] == 201 and again[3] == 80 and again[2] == 2
    finally:
        await engine.dispose()
