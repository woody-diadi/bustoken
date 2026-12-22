"""Exercise alert configuration and OA offboarding through HTTP and disposable MySQL."""

# 装配 timedelta 依赖，使 test_enterprise_alerting_oa_mysql 使用标准接口完成其职责
from datetime import timedelta

# 装配 Decimal 依赖，使 test_enterprise_alerting_oa_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 hashlib 依赖，使 test_enterprise_alerting_oa_mysql 使用标准接口完成其职责
import hashlib

# 装配 hmac 依赖，使 test_enterprise_alerting_oa_mysql 使用标准接口完成其职责
import hmac

# 装配 json 依赖，使 test_enterprise_alerting_oa_mysql 使用标准接口完成其职责
import json

# 装配 AsyncMock 依赖，使 test_enterprise_alerting_oa_mysql 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_enterprise_alerting_oa_mysql 使用标准接口完成其职责
import pytest

# 装配 pytest_asyncio 依赖，使 test_enterprise_alerting_oa_mysql 使用标准接口完成其职责
import pytest_asyncio

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.domains.alerting，避免在本模块复制其规则
from app.domains.alerting import api as alert_api

# 复用真实实现 app.domains.alerting，避免在本模块复制其规则
from app.domains.alerting import runtime as alert_runtime

# 复用真实实现 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import OAConfig

# 复用真实实现 app.domains.credentials.models，避免在本模块复制其规则
from app.domains.credentials.models import Credential

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import AccessKey, AccessKeyIssuance, QuotaBalanceProjection, QuotaTransaction

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import api as oa_api

# 复用真实实现 app.domains.platform.models.oa_offboard_log，避免在本模块复制其规则
from app.domains.platform.models.oa_offboard_log import OAOffboardLog

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_naive_now

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _engine

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema


# Only an independently owned temporary schema receives synthetic identities and policies.
@pytest.fixture(scope="module")
def enterprise_flow_schema():
    """Install the release DDL and inert acceptance records, then remove our schema."""
    # 把资源使用限定在 temporary_acceptance_schema() 内，退出时交还上下文管理器收尾
    with temporary_acceptance_schema() as schema:
        # 向调用方逐项交付 schema
        yield schema


# Keep real HTTP validation, role checks, transactions and notification workers in the test.
@pytest_asyncio.fixture
async def enterprise_flow(enterprise_flow_schema, monkeypatch):
    """Substitute the database location and authenticated test principal only."""
    # 为 enterprise_flow 准备 engine 场景数据
    engine = _engine(enterprise_flow_schema)
    # 为 enterprise_flow 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 enterprise_flow 准备 principal 场景数据
    principal = {"user_id": 101}
    # 为 enterprise_flow 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 enterprise_flow 此阶段的边界操作
    app.include_router(alert_api.router)
    # 调用 app.include_router 完成 enterprise_flow 此阶段的边界操作
    app.include_router(oa_api.router)

    # Every HTTP request gets a fresh session so uncommitted state cannot mask persistence bugs.
    async def isolated_db():
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as session:
            # 向调用方逐项交付 session
            yield session

    # Authentication is outside this regression; the production authorization dependency still runs.
    async def test_user():
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as session:
            # 将 session.get、User、principal 交还调用方，作为 test_user 的处理结果
            return await session.get(User, principal["user_id"])

    # 为 enterprise_flow 准备 app.dependency_overrides[get_db] 场景数据
    app.dependency_overrides[get_db] = isolated_db
    # 为 enterprise_flow 准备 app.dependency_overrides[get_current_user] 场景数据
    app.dependency_overrides[get_current_user] = test_user
    # 为 enterprise_flow 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(alert_runtime, "async_session", sessions)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # A claimed key requires its complete non-secret hash bundle under the release DDL.
        async with sessions.begin() as session:
            # 等待 session.execute 完成 enterprise_flow 此阶段的边界操作
            await session.execute(
                update(AccessKey)
                .where(AccessKey.id == 40)
                .values(
                    status="active",
                    key_prefix="test-only",
                    key_hash=b"isolated-acceptance-key-hash",
                    hash_version=1,
                    pepper_key_id="test-only",
                )
            )
        # Use an explicit loopback source to exercise the OA IP gate without external networking.
        transport = ASGITransport(app=app, client=("127.0.0.1", 12345))
        # 把资源使用限定在 AsyncClient(transport=transport, base_url='http:/… 内，退出时交还上下文管理器收尾
        async with AsyncClient(transport=transport, base_url="http://acceptance.local") as client:
            # 向调用方逐项交付 (sessions, client, principal)
            yield sessions, client, principal
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Release pooled connections before the owning fixture drops its temporary database.
        await engine.dispose()


# Verify the enterprise owner's create/edit path and the actual in-app delivery it enables.
@pytest.mark.asyncio
async def test_enterprise_owner_policy_persists_and_delivers_in_app(enterprise_flow):
    """Save a policy, enforce role/tenant boundaries, and deliver one deduplicated alert."""
    # 为 enterprise_owner_policy_persists_and_delivers_in_app 准备 (sessions, client, principal) 场景数据
    sessions, client, principal = enterprise_flow
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as session:
        # Activate only disposable fixture users; use a near-expiry key as the alert source.
        await session.execute(update(User).where(User.id.in_([101, 102, 103])).values(is_active=True))
        # 等待 session.execute 完成 test_enterprise_owner_policy_persists_and_delivers_in_app 此阶段的边界操作
        await session.execute(
            update(AccessKey)
            .where(AccessKey.id == 40)
            .values(status="active", expires_at=utc_naive_now() + timedelta(hours=1))
        )

    # Owners need no enterprise_id override; the server resolves their tenant from their identity.
    endpoint = "/api/v1/enterprise-alerting"
    # 保留 response 的实际执行结果，供 enterprise_owner_policy_persists_and_delivers_in_app 核对行为
    response = await client.post(
        f"{endpoint}/policies",
        json={
            "scenario_code": "access_key_expiry",
            "name": "Expiry acceptance",
            "enabled": True,
            "recipients": [{"channel_type": "in_app", "user_ids": [103]}],
        },
    )
    # 核对 response.status_code 满足 enterprise_owner_policy_persists_and_delivers_in_app 的预期契约
    assert response.status_code == 201, response.text
    # 为 enterprise_owner_policy_persists_and_delivers_in_app 准备 policy_id 场景数据
    policy_id = response.json()["data"]["id"]
    # 为 enterprise_owner_policy_persists_and_delivers_in_app 准备 saved 场景数据
    saved = await client.put(
        f"{endpoint}/policies/{policy_id}", json={"name": "Updated expiry", "severity": "critical"}
    )
    # 核对 saved.status_code 满足 enterprise_owner_policy_persists_and_delivers_in_app 的预期契约
    assert saved.status_code == 200, saved.text
    # 为 enterprise_owner_policy_persists_and_delivers_in_app 准备 listed 场景数据
    listed = (await client.get(f"{endpoint}/policies")).json()["data"]["items"]
    # 核对 listed 满足 enterprise_owner_policy_persists_and_delivers_in_app 的预期契约
    assert listed[0]["name"] == "Updated expiry" and listed[0]["severity"] == "critical"
    # 核对 Await.status_code、client.get、endpoint 满足 enterprise_owner_policy_persists_and_delivers_in_app 的预期契约
    assert (await client.get(f"{endpoint}/policies", params={"enterprise_id": 999})).status_code == 403

    # A department administrator cannot change policies even though the owner can.
    principal["user_id"] = 102
    # 核对 Await.status_code、client.put、endpoint、policy_id 满足 enterprise_owner_policy_persists_and_delivers_in_app 的预期契约
    assert (await client.put(f"{endpoint}/policies/{policy_id}", json={"enabled": False})).status_code == 403

    # Run production evaluators against MySQL; an in-app-only recipient cannot send SMTP mail.
    counts = await alert_runtime.run_enterprise_alerting_pass()
    # 核对 counts 满足 enterprise_owner_policy_persists_and_delivers_in_app 的预期契约
    assert counts["failed"] == 0 and counts["opened"] == 1, counts
    # 为 enterprise_owner_policy_persists_and_delivers_in_app 准备 repeated 场景数据
    repeated = await alert_runtime.run_enterprise_alerting_pass()
    # 核对 repeated 满足 enterprise_owner_policy_persists_and_delivers_in_app 的预期契约
    assert repeated["failed"] == 0 and repeated["opened"] == 0 and repeated["reminded"] == 0, repeated
    # 为 enterprise_owner_policy_persists_and_delivers_in_app 准备 principal['user_id'] 场景数据
    principal["user_id"] = 103
    # 为 enterprise_owner_policy_persists_and_delivers_in_app 准备 inbox 场景数据
    inbox = (await client.get(f"{endpoint}/inbox")).json()["data"]
    # 核对 inbox 满足 enterprise_owner_policy_persists_and_delivers_in_app 的预期契约
    assert inbox["total"] == 1 and inbox["unread"] == 1
    # 核对 Await.status_code、client.post、endpoint、inbox 满足 enterprise_owner_policy_persists_and_delivers_in_app 的预期契约
    assert (await client.post(f"{endpoint}/inbox/{inbox['items'][0]['id']}/read")).status_code == 200
    # 核对 Await.json、client.get、endpoint 满足 enterprise_owner_policy_persists_and_delivers_in_app 的预期契约
    assert (await client.get(f"{endpoint}/inbox")).json()["data"]["unread"] == 0

    # Unbound users must not see another recipient's alert; disable the owned test policy afterward.
    principal["user_id"] = 101
    # 核对 Await.json、client.get、endpoint 满足 enterprise_owner_policy_persists_and_delivers_in_app 的预期契约
    assert (await client.get(f"{endpoint}/inbox")).json()["data"]["total"] == 0
    # 核对 Await.status_code、client.put、endpoint、policy_id 满足 enterprise_owner_policy_persists_and_delivers_in_app 的预期契约
    assert (await client.put(f"{endpoint}/policies/{policy_id}", json={"enabled": False})).status_code == 200


# Exercise real key revocation and quota refund instead of replacing reclaim_access_key.
@pytest.mark.asyncio
async def test_oa_signed_offboard_persists_refund_and_is_idempotent(enterprise_flow, monkeypatch):
    """An authenticated OA event disables its employee and refunds each key exactly once."""
    # 为 oa_signed_offboard_persists_refund_and_is_idempotent 准备 (sessions, client, _) 场景数据
    sessions, client, _ = enterprise_flow
    # 为 oa_signed_offboard_persists_refund_and_is_idempotent 准备 secret 场景数据
    secret = "isolated-oa-acceptance-secret"
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as session:
        # Configure a synthetic OA credential; secret storage is tested separately from the callback.
        credential = Credential(
            enterprise_id=1,
            scope="enterprise",
            scope_key="enterprise:1",
            domain="oa",
            label="OA acceptance",
            status="active",
        )
        # 通过 session.add 维护 test_oa_signed_offboard_persists_refund_and_is_idempotent 的阶段集合，使后续成员处理基于最新状态
        session.add(credential)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await session.flush()
        # 为 oa_signed_offboard_persists_refund_and_is_idempotent 准备 config 场景数据
        config = OAConfig(
            enterprise_id=1,
            credential_id=credential.id,
            name="OA acceptance",
            allowed_ips=["127.0.0.1"],
            is_active=True,
        )
        # 通过 session.add 维护 test_oa_signed_offboard_persists_refund_and_is_idempotent 的阶段集合，使后续成员处理基于最新状态
        session.add(config)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await session.flush()
        # 为 oa_signed_offboard_persists_refund_and_is_idempotent 准备 config_id 场景数据
        config_id = config.id
        # 等待 session.execute 完成 test_oa_signed_offboard_persists_refund_and_is_idempotent 此阶段的边界操作
        await session.execute(
            update(User).where(User.id == 100).values(is_active=True, email="offboard@example.invalid")
        )
        # 等待 session.execute 完成 test_oa_signed_offboard_persists_refund_and_is_idempotent 此阶段的边界操作
        await session.execute(update(AccessKey).where(AccessKey.id == 40).values(status="active"))
        # Complete the inert key's issuance provenance so the real ledger can return its remaining 19 units.
        allocation = await session.scalar(select(QuotaTransaction).where(QuotaTransaction.id == 7502))
        # 核对 allocation 满足 oa_signed_offboard_persists_refund_and_is_idempotent 的预期契约
        assert allocation is not None
        # 通过 session.add 维护 test_oa_signed_offboard_persists_refund_and_is_idempotent 的阶段集合，使后续成员处理基于最新状态
        session.add(
            AccessKeyIssuance(
                enterprise_id=1,
                access_key_id=40,
                owner_user_id=100,
                authorized_by_user_id=100,
                source_quota_account_id=4004,
                key_quota_account_id=4005,
                allocated_quota_eq=Decimal("20"),
                allocation_transaction_id=allocation.id,
                claim_expires_at=utc_naive_now() + timedelta(days=1),
                status="claimed",
            )
        )
    # 为 oa_signed_offboard_persists_refund_and_is_idempotent 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(oa_api, "read_configuration_secret", AsyncMock(return_value=secret))

    # Reject an invalid signature without changing the user, key or ledger.
    endpoint = f"/api/v1/integrations/oa/{config_id}/offboard"
    # 为 oa_signed_offboard_persists_refund_and_is_idempotent 准备 payload 场景数据
    payload = json.dumps({"event_id": "offboard-acceptance-1", "email": "offboard@example.invalid"}).encode()
    # 为 oa_signed_offboard_persists_refund_and_is_idempotent 准备 rejected 场景数据
    rejected = await client.post(endpoint, content=payload, headers={"x-oa-signature": "invalid"})
    # 核对 rejected.status_code 满足 oa_signed_offboard_persists_refund_and_is_idempotent 的预期契约
    assert rejected.status_code == 401
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as session:
        # 核对 Await.is_active、session.get、User 满足 oa_signed_offboard_persists_refund_and_is_idempotent 的预期契约
        assert (await session.get(User, 100)).is_active is True
        # 核对 Await.status、session.get、AccessKey 满足 oa_signed_offboard_persists_refund_and_is_idempotent 的预期契约
        assert (await session.get(AccessKey, 40)).status == "active"

    # Sign exactly the transmitted body, then repeat in a fresh HTTP request/session.
    signature = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    # 保留 response 的实际执行结果，供 oa_signed_offboard_persists_refund_and_is_idempotent 核对行为
    response = await client.post(endpoint, content=payload, headers={"x-oa-signature": signature})
    # 核对 response.status_code 满足 oa_signed_offboard_persists_refund_and_is_idempotent 的预期契约
    assert response.status_code == 200, response.text
    # 为 oa_signed_offboard_persists_refund_and_is_idempotent 准备 first 场景数据
    first = response.json()["data"]
    # 核对 first 满足 oa_signed_offboard_persists_refund_and_is_idempotent 的预期契约
    assert first["status"] == "success" and first["keys_disabled"] == 1
    # 核对 Decimal、str、first 满足 oa_signed_offboard_persists_refund_and_is_idempotent 的预期契约
    assert Decimal(str(first["released_quota"])) == Decimal("19")
    # 为 oa_signed_offboard_persists_refund_and_is_idempotent 准备 repeated 场景数据
    repeated = await client.post(endpoint, content=payload, headers={"x-oa-signature": signature})
    # 核对 repeated.status_code 满足 oa_signed_offboard_persists_refund_and_is_idempotent 的预期契约
    assert repeated.status_code == 200, repeated.text
    # 核对 first、repeated.json 满足 oa_signed_offboard_persists_refund_and_is_idempotent 的预期契约
    assert repeated.json()["data"] == first

    # Re-read persisted balances and event count to catch rolled-back or duplicated side effects.
    async with sessions() as session:
        # 核对 Await.is_active、session.get、User 满足 oa_signed_offboard_persists_refund_and_is_idempotent 的预期契约
        assert (await session.get(User, 100)).is_active is False
        # 核对 Await.status、session.get、AccessKey 满足 oa_signed_offboard_persists_refund_and_is_idempotent 的预期契约
        assert (await session.get(AccessKey, 40)).status == "revoked"
        # 核对 session.scalar、select(…).select_from、OAOffboardLog、select、func.c… 满足 oa_signed_offboard_persists_refund_an…
        assert await session.scalar(select(func.count()).select_from(OAOffboardLog)) == 1
        # 为 oa_signed_offboard_persists_refund_and_is_idempotent 准备 key_balance 场景数据
        key_balance = await session.scalar(
            select(QuotaBalanceProjection).where(QuotaBalanceProjection.quota_account_id == 4005)
        )
        # 为 oa_signed_offboard_persists_refund_and_is_idempotent 准备 parent_balance 场景数据
        parent_balance = await session.scalar(
            select(QuotaBalanceProjection).where(QuotaBalanceProjection.quota_account_id == 4004)
        )
        # 核对 key_balance.available_quota_eq、Decimal 满足 oa_signed_offboard_persists_refund_and_is_idempotent 的预期契约
        assert key_balance.available_quota_eq == Decimal("0")
        # 核对 parent_balance.available_quota_eq、Decimal 满足 oa_signed_offboard_persists_refund_and_is_idempotent 的预期契约
        assert parent_balance.available_quota_eq == Decimal("19")
