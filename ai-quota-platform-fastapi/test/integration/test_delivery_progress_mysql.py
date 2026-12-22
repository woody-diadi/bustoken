"""F38. Observe in-app verification after two transient sample-report failures.

Only the temporary sample writer raises a synthetic OSError. No delivery is sent.
"""

from datetime import timedelta
import errno

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.database import get_db
from app.core.deps import get_current_user
from app.domains.alerting import delivery_verification as verification
from app.domains.alerting.delivery_api import router
from app.domains.alerting.models import DeliveryTest
from app.domains.configuration.models import NotificationChannel
from app.domains.platform.models.user import User
from test.integration.test_provider_account_creation_mysql import _account_engine
from test.integration.test_statement_settlement_mysql import settlement_schema as settlement_schema
from test.support.component_licensing import install_component_license
from test.unit.test_licensing_p1 import issuer as issuer


@pytest.mark.asyncio
async def test_delivery_recovers_after_sample_error(settlement_schema, issuer, monkeypatch):
    engine = _account_engine(settlement_schema)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with sessions.begin() as db:
            owner = await db.get(User, 101)
            assert owner.enterprise_id == 1 and owner.role == "enterprise_owner"
            owner.is_active = True
            channel = NotificationChannel(
                enterprise_id=1,
                channel_code="review-in-app",
                name="Sample",
                channel_type="in_app",
                status="active",
                public_config={},
            )
            db.add(channel)
        await install_component_license(sessions, issuer, monkeypatch, components=("reports.delivery_automation",))

        async def database():
            async with sessions() as session:
                yield session

        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_db] = database
        app.dependency_overrides[get_current_user] = lambda: owner
        schedule = "/api/v1/exports/schedule-drafts/tests"
        channel_test = "/api/v1/notifications/channel-drafts/tests"
        body = {"notification_channel_id": channel.id, "format": "csv", "filter_spec": {}}
        in_app = {"channel_type": "in_app"}
        simulated = []

        def unavailable(*args, **kwargs):
            simulated.append(True)
            raise OSError(errno.ENOSPC, "simulated sample writer failure")

        async def pending_rows():
            async with sessions() as db:
                rows = list(
                    (
                        await db.scalars(
                            select(DeliveryTest).where(
                                DeliveryTest.enterprise_id == 1, DeliveryTest.status == "running"
                            )
                        )
                    ).all()
                )
                assert all(x.completed_at is None and x.test_type == "schedule_draft" for x in rows)
                return len(rows)

        async with AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
        ) as client:
            before = await client.post(schedule, json=body)
            assert before.status_code == 200 and before.json()["data"]["status"] == "succeeded"
            assert await pending_rows() == 0
            for expected in (1, 2):
                with monkeypatch.context() as injected:
                    injected.setattr(verification, "_write_sample_report", unavailable)
                    response = await client.post(schedule, json=body)
                assert response.status_code == 200 and len(simulated) == expected
                data = response.json()["data"]
                assert data["status"] == "failed" and data["failure_code"] == "delivery_test_sample_failed"
                assert data["completed_at"] and "simulated" not in response.text
                assert await pending_rows() == 0
                if expected == 1:
                    available = await client.post(channel_test, json=in_app)
                    assert available.status_code == 200 and available.json()["data"]["status"] == "succeeded"
            future = verification._now() + timedelta(days=2)
            monkeypatch.setattr(verification, "_now", lambda: future)
            retry_schedule = await client.post(schedule, json=body)
            retry_channel = await client.post(channel_test, json=in_app)
            for response in (retry_schedule, retry_channel):
                assert response.status_code == 200 and response.json()["data"]["status"] == "succeeded"
            assert await pending_rows() == 0
    finally:
        await engine.dispose()
