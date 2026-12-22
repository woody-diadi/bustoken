# Explicit fixture imports are collected by pytest.
"""Real key authentication, admission, Redis leases and MySQL accounting with controlled HTTP."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from redis.asyncio import Redis
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import settings
from app.domains.accounting.gateway import GatewayError, GatewayOrchestrator
from app.domains.accounting.gateway_admission import ProductionGatewayAdmission
from app.domains.accounting.gateway_production import SqlAlchemyGatewayLifecycle
from app.domains.accounting.gateway_runtime import GatewayStateMachine
from app.domains.accounting.models import GatewayRequest
from app.domains.accounting.rate_models import ModelCollectionSource
from app.domains.accounting.upstream_http import ProductionHttpUpstream
from app.domains.governance.models import AccessKey, QuotaCycle
from app.domains.platform.models.user import User
from app.domains.platform.services.user_request_limiter import UserRequestLimiter
from app.domains.runtime import (
    AccessKeyAuthenticator,
    AccessKeyKeyring,
    CredentialMaterial,
    ScopeResolver,
)
from app.domains.supply.model_identity import binding_endpoint_identity
from app.domains.supply.models import (
    AccountPool,
    AccountPoolMembership,
    Provider,
    ProviderAccount,
    RoutingPolicy,
)
from app.domains.supply.provider_catalog import ProviderAccountModel
from test.integration.test_collection_gateway_lifecycle_mysql import (
    lifecycle_redis as lifecycle_redis,
)
from test.integration.test_collection_gateway_lifecycle_mysql import (
    settlement_schema as settlement_schema,
)
from test.integration.test_provider_account_creation_mysql import _account_engine
from test.support.component_licensing import install_component_license
from test.support.payg import publish_fixture_payg
from test.unit.test_licensing_p1 import issuer as issuer


@pytest.mark.asyncio
@pytest.mark.parametrize("extra", ["0", "1"])
async def test_first_call_and_cap_dates(settlement_schema, lifecycle_redis, issuer, monkeypatch, extra):
    """Freshly issued keys and the independently managed cycle."""
    status, has_usage = 200, True
    pool_algorithm = "priority"

    engine = _account_engine(settlement_schema)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    redis = Redis(
        host="127.0.0.1",
        port=lifecycle_redis.port,
        password=lifecycle_redis.password,
        db=0,
        decode_responses=False,
    )
    import base64
    import json
    import secrets

    monkeypatch.setenv("ACCESS_KEY_ACTIVE_PEPPER_ID", "test")
    monkeypatch.setenv(
        "ACCESS_KEY_PEPPERS_JSON", json.dumps({"test": base64.b64encode(secrets.token_bytes(32)).decode()})
    )
    keyring = AccessKeyKeyring.from_environment()
    raw_key = "collection-test-" + uuid4().hex
    now = datetime.now(UTC)
    limiter = UserRequestLimiter(redis)
    admission = ProductionGatewayAdmission(
        sessions,
        common={
            "access_keys": AccessKeyAuthenticator(keyring),
            "scope_resolver": ScopeResolver(),
            "user_request_limiter": limiter,
        },
    )
    try:
        async with sessions.begin() as db:
            # Local disposable demo data only. Start in the supported "no cap configured" state.
            from app.domains.supply.models import (
                ProviderUsageCapPolicy,
                ProviderUsageCapPolicyLine,
                ProviderUsageCapProjection,
                ProviderUsageCapReservation,
            )

            await db.execute(delete(ProviderUsageCapProjection).where(ProviderUsageCapProjection.id == 7901))
            await db.execute(delete(ProviderUsageCapReservation).where(ProviderUsageCapReservation.id == 7301))
            await db.execute(delete(ProviderUsageCapPolicyLine).where(ProviderUsageCapPolicyLine.id == 4311))
            await db.execute(delete(ProviderUsageCapPolicy).where(ProviderUsageCapPolicy.id == 4301))
            await publish_fixture_payg(db)
            user = await db.get(User, 100)
            user.is_active = True
            user.role = "employee"
            key = await db.get(AccessKey, 40)
            key.key_prefix = raw_key[:16]
            key.key_hash = keyring.digest(raw_key, key_id="test")
            key.pepper_key_id = "test"
            key.hash_version = 1
            key.status = "active"
            key.allowed_client_types = ["openai_chat"]
            key.claimed_at = now.replace(tzinfo=None)
            provider = await db.get(Provider, 1001)
            provider.status = "active"
            account = await db.get(ProviderAccount, 3101)
            account.manual_status = "enabled"
            account.availability_mode = "unlimited"
            account.base_url = "http://127.0.0.1:18081/v1"
            pool = await db.get(AccountPool, 3001)
            pool.status = "active"
            pool.routing_policy = pool_algorithm
            membership = await db.get(AccountPoolMembership, 3201)
            membership.enabled = True
            binding = await db.get(ProviderAccountModel, 3111)
            binding.is_active = True
            binding.is_manually_disabled = False
            binding.discovery_status = "available"
            binding.endpoint_identity = binding_endpoint_identity(account, provider)
            source = await db.get(ModelCollectionSource, 3121)
            source.endpoint_identity = binding.endpoint_identity
            policy = await db.get(RoutingPolicy, 3311)
            policy.condition_type = "default"
            cycle = await db.get(QuotaCycle, 4201)
            cycle.period_start = (now - timedelta(days=1)).replace(tzinfo=None)
            cycle.period_end = (now + timedelta(days=30)).replace(tzinfo=None)
        await install_component_license(sessions, issuer, monkeypatch, components=())

        from starlette.requests import Request

        from app.domains.governance.api import (
            claim_access_key_issuance,
            create_access_key_issuance,
        )
        from app.domains.governance.models import (
            AccessKeyIssuance,
            QuotaBalanceProjection,
            QuotaCyclePolicy,
        )

        async with sessions.begin() as db:
            for uid in (101, 103):
                (await db.get(User, uid)).is_active = True
            source = await db.get(QuotaBalanceProjection, 7807)
            source.credited_quota_eq = source.available_quota_eq = Decimal(100)
        req = Request(
            {
                "type": "http",
                "path": "/api/v1/access-key-issuances",
                "method": "POST",
                "headers": [(b"idempotency-key", b"first-key")],
                "query_string": b"",
            }
        )
        issue_body = {
            "owner_user_id": 103,
            "name": "sample",
            "scope_type": "department",
            "department_id": 11,
            "allocated_quota_eq": "10",
            "allowed_client_types": ["openai_chat"],
        }
        async with sessions() as db:
            result = await create_access_key_issuance(req, issue_body, db, await db.get(User, 101))
            assert result.status_code == 201
            issuance_id = json.loads(result.body)["data"]["id"]
        async with sessions() as db:
            claim = await claim_access_key_issuance(issuance_id, req, 1, db, await db.get(User, 103))
            assert claim.status_code == 200
            raw_key = json.loads(claim.body)["data"]["key"]
        async with sessions() as db:
            issued = await db.get(AccessKeyIssuance, issuance_id)
            key_account = issued.key_quota_account_id
            balance = await db.scalar(
                select(QuotaBalanceProjection).where(QuotaBalanceProjection.quota_account_id == key_account)
            )
            pol = await db.scalar(select(QuotaCyclePolicy.id).where(QuotaCyclePolicy.quota_account_id == key_account))
            cy = await db.scalar(select(QuotaCycle.id).where(QuotaCycle.quota_account_id == key_account))
            assert balance.available_quota_eq == 10 and pol is not None and cy is not None
        calls = []

        def upstream(request):
            calls.append(request.method)
            payload = (
                {"error": {"message": "fixture error"}}
                if status >= 400
                else {"choices": [{"message": {"content": "ok", "role": "assistant"}}]}
            )
            if has_usage:
                payload["usage"] = {"prompt_tokens": 100, "completion_tokens": 10}
            return httpx.Response(status, json=payload, headers={"retry-after": "7"})

        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as client:
            adapter = ProductionHttpUpstream(
                sessions,
                SimpleNamespace(material=AsyncMock(return_value=CredentialMaterial({}, {}))),
                client=client,
            )
            lifecycle = SqlAlchemyGatewayLifecycle(
                sessions, redis=redis, defer_settlement=settings.GATEWAY_ASYNC_SETTLEMENT_ENABLED
            )
            machine = GatewayStateMachine(lifecycle, adapter)
            orchestrator = GatewayOrchestrator(
                {
                    "gateway_state_machine": machine,
                    "gateway_admission": admission,
                    "user_request_limiter": limiter,
                    "session_factory": sessions,
                }
            )
            body = {
                "model": "deepseek-chat",
                "messages": [{"role": "user", "content": "test"}],
                "max_tokens": 20,
            }
            try:
                result = await orchestrator.handle_non_stream(
                    raw_key=raw_key,
                    body=body,
                    protocol="openai_chat",
                    idempotency_key="review-1",
                    client_ip="127.0.0.1",
                )
                outcome = result.status_code, "OK"
            except GatewayError as e:
                outcome = e.status_code, e.code
            async with sessions() as db:
                row = await db.scalar(select(GatewayRequest).where(GatewayRequest.client_idempotency_key == "review-1"))
                assert row.status == "accounted" and Decimal(row.accumulated_quota_eq) > 0
                first_amount = row.accumulated_quota_eq
            assert outcome == (200, "OK") and len(calls) == 1
            from app.domains.governance.api import create_quota_cycle_policy
            from app.domains.governance.reset_runtime import run_quota_cycle_pass

            async with sessions() as db:
                polbody = {
                    "quota_account_id": key_account,
                    "funding_quota_account_id": issued.source_quota_account_id,
                    "period_type": "monthly",
                    "anchor_day": 1,
                    "allocation_quota_eq": extra,
                }
                pr = await create_quota_cycle_policy(req, polbody, db, await db.get(User, 101))
                assert pr.status_code == 201
            assert await run_quota_cycle_pass(sessions) >= 1
            async with sessions() as db:
                cy = (
                    await db.scalars(
                        select(QuotaCycle).where(
                            QuotaCycle.quota_account_id == key_account, QuotaCycle.status == "active"
                        )
                    )
                ).one()
                bal = await db.scalar(
                    select(QuotaBalanceProjection).where(QuotaBalanceProjection.quota_account_id == key_account)
                )
                assert cy.credited_quota_eq == bal.available_quota_eq == 10 - first_amount + int(extra)
            result = await orchestrator.handle_non_stream(
                raw_key=raw_key,
                body=body,
                protocol="openai_chat",
                idempotency_key="review-2",
                client_ip="127.0.0.1",
            )
            assert result.status_code == 200 and len(calls) == 2
            from app.domains.supply.api import (
                create_provider_cap_policy,
                publish_provider_cap_policy,
                replace_provider_cap_lines,
            )

            async with sessions() as db:
                b = {"enterprise_id": 1, "scope_type": "access_key", "scope_id": issued.access_key_id, "version_no": 1}
                r = await create_provider_cap_policy(
                    req, {**b, "effective_from_cycle_key": "2099-01"}, db, await db.get(User, 101)
                )
                assert r.status_code == 409
                r = await create_provider_cap_policy(req, b, db, await db.get(User, 101))
                assert r.status_code == 201
                draft = json.loads(r.body)["data"]
                boundary = datetime.fromisoformat(draft["effective_from_cycle_key"])
                assert boundary > datetime.now(UTC) and boundary.day == 1
            lines = {"enterprise_id": 1, "lines": [{"provider_id": 1001, "ratio": "1"}]}
            identity = None
            for version, status_code in [(1, 200), (1, 409), (2, 200)]:
                async with sessions() as db:
                    r = await replace_provider_cap_lines(
                        draft["id"], req, {**lines, "version": version}, db, await db.get(User, 101)
                    )
                    assert r.status_code == status_code
                    if status_code == 200:
                        value = json.loads(r.body)["data"]
                        assert value["version"] == version + 1
                        if identity is not None:
                            assert value["items"][0]["id"] == identity
                        identity = value["items"][0]["id"]
            async with sessions() as db:
                r = await publish_provider_cap_policy(
                    draft["id"],
                    req,
                    {"enterprise_id": 1, "next_cycle_key": draft["effective_from_cycle_key"], "version": 3},
                    db,
                    await db.get(User, 101),
                )
                assert r.status_code == 200
            async with sessions() as db:
                from app.domains.supply.api import resolve_provider_cap_policy_view

                for instant, expected in ((now, False), (boundary, True)):
                    r = await resolve_provider_cap_policy_view(
                        req,
                        1,
                        issued.access_key_id,
                        11,
                        instant.astimezone(UTC).isoformat(),
                        db,
                        await db.get(User, 101),
                    )
                    assert bool(json.loads(r.body)["data"]["policy"]) is expected
    finally:
        await redis.aclose()
        await engine.dispose()
