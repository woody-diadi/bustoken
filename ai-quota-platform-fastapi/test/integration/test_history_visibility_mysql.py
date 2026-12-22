"""Audit time, history, scoped export filters and strict cycle switches."""

from datetime import UTC, datetime

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.exceptions import global_exception_handler
from app.domains.governance.api import router as governance_router
from app.domains.platform.api.audit import router as audit_router
from app.domains.platform.api.operation_history import router as history_router
from app.domains.platform.models.audit_log import AuditLog
from app.domains.platform.models.enterprise import Enterprise
from app.domains.platform.models.user import User
from test.integration.test_provider_account_creation_mysql import _account_engine
from test.integration.test_statement_settlement_mysql import (
    settlement_schema as settlement_schema,
)


@pytest.mark.asyncio
async def test_boundary_inputs(settlement_schema):
    engine = _account_engine(settlement_schema)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with sessions.begin() as db:
            owner = await db.get(User, 101)
            admin = User(id=100, role="admin")
            foreign = Enterprise(code="foreign-audit", name="Example B")
            db.add(foreign)
            await db.flush()
            db.add(
                AuditLog(
                    action="sample-clock",
                    user_id=100,
                    enterprise_id=foreign.id,
                    created_at=datetime(2026, 8, 10, 15, 59, 58, tzinfo=UTC),
                    resource_type="other",
                    is_privileged=True,
                )
            )
            for part in (0, 500000):
                db.add(
                    AuditLog(
                        action="sample-clock",
                        user_id=101,
                        enterprise_id=1,
                        resource_type="quota",
                        is_privileged=False,
                        created_at=datetime(2026, 8, 10, 15, 59, 59, part, tzinfo=UTC),
                    )
                )

        async def database():
            async with sessions() as session:
                yield session

        app = FastAPI()
        app.add_exception_handler(Exception, global_exception_handler)
        app.include_router(audit_router)
        app.include_router(governance_router)
        app.dependency_overrides[get_db] = database
        app.dependency_overrides[get_current_user] = lambda: owner
        async with AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
        ) as client:
            pages = []
            for end in ("2026-08-10T23:59:59+08:00", "2026-08-10T23:59:59.999999+08:00", "2026-02-30"):
                r = await client.get(
                    "/api/v1/audit/logs",
                    params={
                        "action": "sample-clock",
                        "start_date": "2026-08-10T00:00:00+08:00",
                        "end_date": end,
                    },
                )
                pages.append((r.status_code, (r.json().get("data") or {}).get("total")))
            assert pages == [(200, 1), (200, 2), (422, None)]
            changes = []
            for switch in (False, "false", True, True):
                b = {
                    "quota_account_id": 4001,
                    "period_type": "monthly",
                    "anchor_day": 1,
                    "enabled": switch,
                    "queue_enabled": switch,
                    "allocation_quota_eq": "1",
                }
                r = await client.post("/api/v1/quota-cycle-policies", json=b)
                result = r.json().get("data") or {}
                changes.append((r.status_code, result.get("enabled"), result.get("queue_enabled")))
            assert changes == [(201, False, False), (400, None, None), (201, True, True), (409, None, None)]
            app.dependency_overrides[get_current_user] = lambda: admin
            for query in ({"enterprise_id": 1}, {"resource_type": "quota"}, {"is_privileged": False}):
                params = {"action": "sample-clock", **query}
                page = await client.get("/api/v1/audit/logs", params=params)
                download = await client.get("/api/v1/audit-logs/export", params={**params, "format": "json"})
                assert page.status_code == download.status_code == 200
                logs = download.json()
                assert page.json()["data"]["total"] == 2
                assert len(logs) == 2 and {row["enterprise_id"] for row in logs} == {1}
                assert logs == page.json()["data"]["logs"]
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_history_for_own_operation(settlement_schema):
    engine = _account_engine(settlement_schema)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with sessions.begin() as db:
            owner = await db.get(User, 101)
            assert owner.role == "enterprise_owner" and owner.enterprise_id == 1
            owner.is_active = True
            ids = []
            for label, time_utc in (
                ("A", datetime(2026, 8, 9, 16, 5)),
                ("B", datetime(2026, 8, 10, 15, 59, 59, 500000)),
                ("C", datetime(2026, 8, 10, 16, 5)),
            ):
                row = AuditLog(
                    user_id=owner.id,
                    enterprise_id=1,
                    action="review-local-history",
                    comment=label,
                    detail={"revision": label, "password": "sensitive-" + label},
                    resource_type="sample",
                    resource_id="review-owned",
                    is_privileged=False,
                    created_at=time_utc,
                )
                db.add(row)
                await db.flush()
                ids.append(row.id)

        async def database():
            async with sessions() as db:
                yield db

        app = FastAPI()
        app.include_router(history_router)
        app.dependency_overrides[get_db] = database
        app.dependency_overrides[get_current_user] = lambda: owner
        path = "/api/v1/operation-history"
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:

            async def listing(**params):
                response = await client.get(path, params={"action": "review-local-history", **params})
                assert response.status_code == 200
                value = response.json()
                assert set(value) == {"items", "total", "page", "per_page"}
                assert len(value["items"]) == value["total"]
                assert all(item["user_id"] == owner.id and item["enterprise_id"] == 1 for item in value["items"])
                return [item["comment"] for item in value["items"]]

            baseline = await listing()
            local = await listing(start_date="2026-08-10T00:00:00+08:00", end_date="2026-08-10T23:59:59.999999+08:00")
            utc = await listing(start_date="2026-08-09T16:00:00Z", end_date="2026-08-10T15:59:59.999999Z")
            exact = await listing(start_date="2026-08-09T16:00:00Z", end_date="2026-08-10T15:59:59Z")
            assert baseline == ["C", "B", "A"]
            assert local == utc == ["B", "A"] and exact == ["A"]
            no_offset = await client.get(path, params={"end_date": "2026-08-10T00:00:00"})
            assert no_offset.status_code == 422
            assert (await client.get(f"{path}/{ids[0]}/diff")).json() == {"comparable": False}
            compared = await client.get(f"{path}/{row.id}/diff")
            assert compared.status_code == 200 and "sensitive-" not in compared.text
            body = compared.json()
            assert body["comparable"] is True
            assert body["diff"] == [{"path": ["revision"], "op": "replace", "before": "B", "after": "C"}]
            assert body["before"]["password"] == body["after"]["password"] == "[REDACTED]"
            async with sessions() as db:
                outsider = await db.get(User, 104)
                db.expunge(outsider)
            app.dependency_overrides[get_current_user] = lambda: outsider
            assert (await client.get(f"{path}/{row.id}/diff")).status_code == 404
            assert (await client.get(path, params={"user_id": 101})).json()["total"] == 0
    finally:
        await engine.dispose()
