"""Compare a new project with the existing active fixture, then close each."""

from datetime import timedelta
from decimal import Decimal
import json
import secrets

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker
from starlette.requests import Request

from app.domains.governance import api
from app.domains.governance.models import (
    AccessKey,
    AccessKeyIssuance,
    Project,
    QuotaAccount,
    QuotaBalanceProjection,
    QuotaTransaction,
)
from app.domains.governance.schemas import (
    ProjectCloseRequest,
    ProjectDepartmentAllocationRequest,
    ProjectQuotaAllocationRequest,
)
from app.domains.platform.models.user import User
from app.utils.time_utils import utc_naive_now
from test.integration.test_gateway_background_claims_mysql import claims_schema as claims_schema
from test.integration.test_provider_account_creation_mysql import _account_engine


def _request(operation, tag):
    return Request(
        {
            "type": "http",
            "path": "/api/v1/projects/" + operation,
            "method": "POST",
            "headers": [(b"idempotency-key", tag.encode())],
            "query_string": b"",
        }
    )


def _describe(phase, response):
    result = json.loads(response.body)["data"]
    assert result is not None, phase
    return result


async def _create(sessions, code, *, existing=False):
    async with sessions.begin() as db:
        for uid in (100, 101, 103):
            (await db.get(User, uid)).is_active = True
        if existing:
            manager = await db.get(QuotaBalanceProjection, 7803)
            manager.credited_quota_eq = manager.available_quota_eq = Decimal(100)
            return 20
        parent = await db.scalar(select(QuotaBalanceProjection).where(QuotaBalanceProjection.quota_account_id == 4001))
        if parent is None:
            from app.domains.governance.repository import SqlAlchemyGovernanceRepository

            parent = await SqlAlchemyGovernanceRepository(db).projection(1, 4001, create=True)
        if parent.available_quota_eq < 100:
            parent.credited_quota_eq += Decimal(100)
            parent.available_quota_eq += Decimal(100)
    async with sessions() as db:
        response = await api.create_project(
            _request("", code),
            {"code": code, "name": code, "project_manager_id": 100},
            db,
            await db.get(User, 101),
        )
        data = _describe("create", response)
        assert response.status_code == 201 and data["lifecycle"] == "planned"
        return data["id"]


async def _fund(sessions, project):
    async with sessions() as db:
        response = await api.project_quota_allocation(
            project,
            _request(f"{project}/quota-allocations", f"fund-{project}"),
            ProjectQuotaAllocationRequest(amount_quota_eq="20", operation_reason_code="project_initial_funding"),
            db,
            await db.get(User, 101),
        )
        return response.status_code, _describe("fund", response)


@pytest.mark.asyncio
@pytest.mark.parametrize("existing", [False, True])
async def test_funding_needs_launch_and_preserves_prior_cancellation(claims_schema, existing):
    engine = _account_engine(claims_schema)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        project = await _create(sessions, "qa_funded", existing=existing)
        status, _ = await _fund(sessions, project)
        assert status == 201
        async with sessions() as db:
            response = await api.create_project_department_allocation(
                project,
                _request(f"{project}/department-allocations", f"department-{project}"),
                ProjectDepartmentAllocationRequest(
                    department_id=11, amount_quota_eq="15", operation_reason_code="department_initial_funding"
                ),
                db,
                await db.get(User, 100),
            )
            alloc = _describe("department", response)
            assert response.status_code == 201
        async with sessions() as db:
            p = await db.get(Project, project)
            available = await db.scalar(
                select(QuotaBalanceProjection.available_quota_eq)
                .join(QuotaAccount, QuotaAccount.id == QuotaBalanceProjection.quota_account_id)
                .where(QuotaAccount.project_department_allocation_id == alloc["id"])
            )
            assert p.lifecycle == ("active" if existing else "planned") and available == 15

        async def issue(user_id, name="project-key", amount="10"):
            async with sessions() as db:
                user = await db.get(User, user_id)
                return await api.create_access_key_issuance(
                    _request("issuance", f"issue-{project}-{name}"),
                    {
                        "owner_user_id": 103,
                        "scope_type": "project",
                        "name": name,
                        "project_id": project,
                        "project_department_allocation_id": alloc["id"],
                        "allocated_quota_eq": amount,
                        "allowed_client_types": ["openai_chat"],
                    },
                    db,
                    user,
                )

        if not existing:
            assert (await issue(101)).status_code == 403
            for actor, expected in ((100, 403), (101, 200), (101, 200)):
                async with sessions() as db:
                    response = await api.activate_project_route(
                        project, _request("activate", "start"), 1, db, await db.get(User, actor)
                    )
                    assert response.status_code == expected
                    if expected == 200:
                        assert _describe("start", response)["lifecycle"] == "active"
        assert (await issue(100)).status_code == 403
        assert (await issue(101)).status_code == 403
        async with sessions.begin() as db:
            head = await db.get(User, 101)
            head.role, head.department_id = "department_admin", 11
        response = await issue(101)
        assert response.status_code == 201
        data = _describe("issue", response)
        open_response = await issue(101, "still-pending", "2")
        assert open_response.status_code == 201
        pending_id = _describe("pending", open_response)["id"]
        async with sessions.begin() as db:
            head = await db.get(User, 101)
            head.role = "enterprise_owner"
            issuance = data["id"]
        async with sessions() as db:
            response = await api.cancel_access_key_issuance(
                issuance,
                _request("cancel", "retract"),
                {"reason": "withdrawn separately"},
                1,
                db,
                await db.get(User, 101),
            )
            _describe("cancel", response)
            assert response.status_code == 200
        async with sessions() as db:
            withdrawn = await db.get(AccessKeyIssuance, issuance)
            assert withdrawn.cancel_reason == "withdrawn separately" and withdrawn.terminal_operator_user_id == 101
            tx = withdrawn.return_transaction_id
            assert tx is not None
            response = await api.end_project(project, _request("end", "end-active"), 1, db, await db.get(User, 100))
            assert _describe("end-active", response)["lifecycle"] == "closing"

        async def close():
            async with sessions() as db:
                return await api.close_project_route(
                    project,
                    _request("close", f"close-active-{project}"),
                    ProjectCloseRequest(operation_reason_code="project_completed"),
                    db,
                    await db.get(User, 100),
                )

        if existing:
            # The acceptance schema gives key 40 a historical debit and allocation, but no
            # issuance. An inconsistent placeholder may neither be ignored nor refunded.
            blocked = await close()
            assert blocked.status_code == 409, blocked.body
            assert _describe("blocked", blocked)["error_code"] == "access_key_issuance_state_conflict"
            async with sessions.begin() as db:
                assert (await db.get(AccessKeyIssuance, pending_id)).status == "pending"
                assert (await db.get(QuotaBalanceProjection, 7801)).available_quota_eq == 19
                key = await db.get(AccessKey, 40)
                key.status, key.claimed_at = "active", utc_naive_now()
                key.key_prefix, key.key_hash = "fixture", secrets.token_bytes(32)
                key.hash_version, key.pepper_key_id = 1, "fixture"
                db.add(
                    AccessKeyIssuance(
                        enterprise_id=1,
                        access_key_id=40,
                        owner_user_id=key.owner_user_id,
                        authorized_by_user_id=key.issuer_user_id,
                        source_quota_account_id=4004,
                        key_quota_account_id=4005,
                        allocated_quota_eq=Decimal(20),
                        allocation_transaction_id=7502,
                        claimed_at=key.claimed_at,
                        claim_expires_at=key.claimed_at + timedelta(days=1),
                        status="claimed",
                    )
                )
        response = await close()
        assert response.status_code == 200, response.body
        assert _describe("close-active", response)["status"] == "completed"
        assert _describe("same-close", await close())["id"] == _describe("close-active", response)["id"]
        async with sessions() as db:
            row = await db.get(AccessKeyIssuance, issuance)
            assert (
                row.cancel_reason == "withdrawn separately"
                and row.terminal_operator_user_id == 101
                and row.return_transaction_id == tx
            )
            pending = await db.get(AccessKeyIssuance, pending_id)
            assert pending.status == "cancelled" and pending.cancel_reason == "project_close"
            assert pending.terminal_operator_user_id == 100
            assert pending.return_transaction_id and pending.return_transaction_id != tx
            if existing:
                claimed = await db.scalar(select(AccessKeyIssuance).where(AccessKeyIssuance.access_key_id == 40))
                assert (await db.get(AccessKey, 40)).status == "revoked"
                returned = await db.get(QuotaTransaction, claimed.return_transaction_id)
                assert returned.quota_eq_amount == 19 and returned.target_quota_account_id == 4004
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_end_of_never_funded_project(claims_schema):
    engine = _account_engine(claims_schema)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        project = await _create(sessions, "qa_cancel")
        async with sessions() as db:
            response = await api.end_project(
                project, _request(f"{project}/end", "cancel"), 1, db, await db.get(User, 101)
            )
            assert _describe("end", response)["lifecycle"] == "closing"
        async with sessions() as db:
            response = await api.close_project_route(
                project,
                _request(f"{project}/close", "close"),
                ProjectCloseRequest(operation_reason_code="project_completed"),
                db,
                await db.get(User, 101),
            )
            data = _describe("close", response)
            assert response.status_code == 200 and data["status"] == "completed"
        second = await _create(sessions, "qa_conflict")
        async with sessions() as db:
            conflict = await api.close_project_route(
                second,
                _request(f"{second}/close", "close"),
                ProjectCloseRequest(operation_reason_code="project_completed"),
                db,
                await db.get(User, 101),
            )
            assert conflict.status_code == 409
            assert _describe("conflict", conflict)["error_code"] == "idempotency_conflict"
            assert (await db.get(Project, second)).lifecycle == "planned"
        _, data = await _fund(sessions, project)
        assert data["error_code"] == "project_not_open"
        async with sessions() as db:
            assert (await db.get(Project, project)).lifecycle == "completed"
            response = await api.activate_project_route(
                project, _request("activate", "late"), 1, db, await db.get(User, 101)
            )
            assert response.status_code == 409
    finally:
        await engine.dispose()
