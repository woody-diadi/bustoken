# Explicit fixture imports are collected by pytest.
"""Real key authentication, admission, Redis leases and MySQL accounting with controlled HTTP."""

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import settings
from app.domains.accounting.gateway import GatewayError, GatewayOrchestrator
from app.domains.accounting.gateway_admission import ProductionGatewayAdmission
from app.domains.accounting.gateway_production import SqlAlchemyGatewayLifecycle
from app.domains.accounting.gateway_runtime import GatewayStateMachine
from app.domains.accounting.models import GatewayRequest, ProviderAttempt, UsageRecord
from app.domains.accounting.rate_models import ModelCollectionSource
from app.domains.accounting.upstream_http import ProductionHttpUpstream
from app.domains.governance.models import (
    AccessKey,
    QuotaBalanceProjection,
    QuotaCycle,
    QuotaCyclePolicy,
    QuotaCycleWaitingRequest,
    QuotaReservation,
)
from app.domains.governance.reset_runtime import run_quota_cycle_pass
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
@pytest.mark.parametrize(
    "status,has_usage,client_status,lifecycle_status,expected_usage",
    [
        (200, "cycle-closing", 409, "waiting_quota_cycle", None),
        (200, "cycle-expired", 409, "waiting_quota_cycle", None),
        (200, "total-only", 502, "unknown_usage", None),
        (200, "partial", 502, "unknown_usage", None),
        (200, "unrecognized", 502, "unknown_usage", None),
        (200, "full", 200, "accounted", (100, 10, "0.0000112")),
        (200, "missing", 502, "unknown_usage", None),
        (302, "missing", 502, "released", None),
        (503, "missing", 503, "unknown_usage", None),
        (408, "missing", 408, "unknown_usage", None),
        (429, "missing", 429, "released", None),
        (429, "full", 429, "accounted", (100, 10, "0.0000112")),
    ],
)
async def test_metering_and_response(
    settlement_schema,
    lifecycle_redis,
    issuer,
    monkeypatch,
    status,
    has_usage,
    client_status,
    lifecycle_status,
    expected_usage,
):
    """Capture both the actual handler status and the stored financial result."""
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
    import secrets

    keyring = AccessKeyKeyring({"test": secrets.token_bytes(32)}, active_key_id="test")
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
            if has_usage.startswith("cycle-"):
                cycle.period_start = (now - timedelta(days=90)).replace(tzinfo=None)
                cycle.period_end = (now - timedelta(days=45)).replace(tzinfo=None)
                cycle_policy = await db.get(QuotaCyclePolicy, 4101)
                cycle_policy.queue_enabled = True
                cycle_policy.next_cycle_at = cycle.period_end
                funding = await db.scalar(
                    select(QuotaBalanceProjection).where(
                        QuotaBalanceProjection.quota_account_id == cycle_policy.funding_quota_account_id
                    )
                )
                funding.credited_quota_eq += 100
                funding.available_quota_eq += 100
                cycle.status = "closing" if has_usage == "cycle-closing" else "active"
            else:
                cycle.period_start = (now - timedelta(days=1)).replace(tzinfo=None)
                cycle.period_end = (now + timedelta(days=30)).replace(tzinfo=None)
        await install_component_license(sessions, issuer, monkeypatch, components=())
        calls = []

        def upstream(request):
            calls.append(request.method)
            payload = (
                {"error": {"message": "fixture error"}}
                if status >= 400
                else {"choices": [{"message": {"content": "ok", "role": "assistant"}}]}
            )
            if has_usage in {"full", "cycle-closing", "cycle-expired"}:
                payload["usage"] = {"prompt_tokens": 100, "completion_tokens": 10}
            if has_usage == "total-only":
                payload["usage"] = {"total_tokens": 110}
            if has_usage == "partial":
                payload["usage"] = {"total_tokens": 110, "completion_tokens": 10}
            if has_usage == "unrecognized":
                payload["usage"] = {"server_processing_ms": 150}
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

            async def send(operation):
                try:
                    result = await orchestrator.handle_non_stream(
                        raw_key=raw_key,
                        body=body,
                        protocol="openai_chat",
                        idempotency_key=operation,
                        client_ip="127.0.0.1",
                    )
                    return result.status_code, "OK"
                except GatewayError as exc:
                    return exc.status_code, exc.code

            outcome = await send("review-1")
            async with sessions() as db:
                row = await db.scalar(select(GatewayRequest).where(GatewayRequest.client_idempotency_key == "review-1"))
                assert row and row.status == lifecycle_status
                fact = await db.scalar(select(UsageRecord).where(UsageRecord.request_id == row.request_id))
            assert len(calls) == (0 if has_usage.startswith("cycle-") else 1)
            assert outcome[0] == client_status
            if has_usage.startswith("cycle-"):
                assert row.admitted_at is None and row.estimate_snapshot["waiting_quote_hash"]
                if has_usage == "cycle-closing":
                    pending = {
                        "deadline": "timed_out",
                        "client-deadline": "timed_out",
                        "cancel": "cancelled",
                        "price": "retry_required",
                    }
                    for identity in pending:
                        assert await send(identity) == (409, "quota_cycle_closing")
                    async with sessions.begin() as db:
                        for identity in pending:
                            ticket = await db.scalar(
                                select(QuotaCycleWaitingRequest)
                                .join(GatewayRequest, GatewayRequest.request_id == QuotaCycleWaitingRequest.request_id)
                                .where(GatewayRequest.client_idempotency_key == identity)
                            )
                            assert ticket.state == "waiting" and ticket.request_metadata["quote_hash"]
                            if identity.endswith("deadline"):
                                ticket.deadline_at = (now - timedelta(seconds=1)).replace(tzinfo=None)
                            elif identity == "cancel":
                                ticket.state = "cancelled"
                            else:
                                ticket.request_metadata = {**ticket.request_metadata, "quote_hash": "0" * 64}
                    # A client can discover the expiry before the worker, with the same terminal outcome.
                    assert await send("client-deadline") == (409, "quota_cycle_wait_timed_out")
                assert await run_quota_cycle_pass(sessions) == 1
                if has_usage == "cycle-closing":
                    assert await send("deadline") == (409, "quota_cycle_wait_timed_out")
                    assert await send("client-deadline") == (409, "quota_cycle_wait_timed_out")
                    assert await send("cancel") == (409, "quota_cycle_wait_cancelled")
                    assert await send("price") == (409, "quota_cycle_quote_changed")
                    async with sessions() as db:
                        for identity, state in pending.items():
                            failure, ticket = (
                                await db.execute(
                                    select(GatewayRequest, QuotaCycleWaitingRequest)
                                    .join(
                                        QuotaCycleWaitingRequest,
                                        GatewayRequest.request_id == QuotaCycleWaitingRequest.request_id,
                                    )
                                    .where(GatewayRequest.client_idempotency_key == identity)
                                )
                            ).one()
                            assert failure.status == "failed" and failure.completed_at is not None
                            assert ticket.state == state and ticket.failure_code == failure.failure_code
                            assert failure.received_at <= failure.admitted_at == failure.completed_at
                            assert failure.billable_attempt_count == 0 and failure.accumulated_quota_eq == 0
                            assert failure.estimate_snapshot["waiting_quote_hash"]
                            for entity in (ProviderAttempt, QuotaReservation, UsageRecord):
                                assert (
                                    await db.scalar(select(entity.id).where(entity.request_id == failure.request_id))
                                    is None
                                )
                    assert not calls
                results = await asyncio.gather(send("review-1"), send("review-1"))
                assert 200 in [code for code, _ in results]
                assert all(code in (200, 409) for code, _ in results)
                async with sessions() as db:
                    ticket = await db.scalar(
                        select(QuotaCycleWaitingRequest).where(QuotaCycleWaitingRequest.request_id == row.request_id)
                    )
                    assert ticket.state == "released" and ticket.released_to_quota_cycle_id
                    assert ticket.request_metadata["claimed_at"]
                    assert (await db.get(GatewayRequest, row.id)).status == "accounted"
                assert len(calls) == 1
            if expected_usage is None:
                assert fact is None
            if expected_usage is not None:
                i, o, amount = expected_usage
                assert (fact.input_tokens, fact.output_tokens, fact.quota_eq_amount) == (
                    i,
                    o,
                    Decimal(amount),
                )
    finally:
        await redis.aclose()
        await engine.dispose()
