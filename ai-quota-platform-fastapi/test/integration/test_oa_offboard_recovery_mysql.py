"""Real MySQL and signed HTTP coverage for resumable OA offboarding."""

# Each test owns its release-schema database; no upstream or production identity participates.
import asyncio

# 装配 AsyncIterator, Iterator 依赖，使 test_oa_offboard_recovery_mysql 使用标准接口完成其职责
from collections.abc import AsyncIterator, Iterator

# 装配 timedelta 依赖，使 test_oa_offboard_recovery_mysql 使用标准接口完成其职责
from datetime import timedelta

# 装配 Decimal 依赖，使 test_oa_offboard_recovery_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 hashlib 依赖，使 test_oa_offboard_recovery_mysql 使用标准接口完成其职责
import hashlib

# 装配 hmac 依赖，使 test_oa_offboard_recovery_mysql 使用标准接口完成其职责
import hmac

# 装配 json 依赖，使 test_oa_offboard_recovery_mysql 使用标准接口完成其职责
import json

# 装配 Any 依赖，使 test_oa_offboard_recovery_mysql 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_oa_offboard_recovery_mysql 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import AsyncClient, Response

# 装配 pytest 依赖，使 test_oa_offboard_recovery_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import delete, func, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import ProviderAttempt

# 复用真实实现 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import OAConfig

# 复用真实实现 app.domains.credentials.models，避免在本模块复制其规则
from app.domains.credentials.models import Credential

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import GovernanceError

# 复用真实实现 app.domains.governance.key_lifecycle，避免在本模块复制其规则
from app.domains.governance.key_lifecycle import GovernanceKeyring

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import (
    AccessKey,
    AccessKeyIssuance,
    QuotaAccount,
    QuotaBalanceProjection,
    QuotaTransaction,
)

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import api as oa_api

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import oa_offboarding

# 复用真实实现 app.domains.platform.models.oa_offboard_log，避免在本模块复制其规则
from app.domains.platform.models.oa_offboard_log import OAOffboardLog

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.runtime，避免在本模块复制其规则
from app.domains.runtime import AccessKeyAuthenticator, AccessKeyKeyring, DomainRuntimeError

# 复用真实实现 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_naive_now

# 复用真实实现 test.integration.test_enterprise_alerting_oa_mysql，避免在本模块复制其规则
from test.integration.test_enterprise_alerting_oa_mysql import enterprise_flow as enterprise_flow

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema


# Only inert fixture secrets are signed; database handles are scoped to one test.
SECRET = "r06-isolated-oa-secret"
# 为 oa_offboard_recovery_mysql 准备 EMAIL 场景数据
EMAIL = "r06-employee@example.invalid"
# 为 oa_offboard_recovery_mysql 准备 Sessions 场景数据
Sessions = async_sessionmaker[AsyncSession]
# 为 oa_offboard_recovery_mysql 准备 Flow 场景数据
Flow = tuple[Sessions, AsyncClient, str]


@pytest.fixture
def enterprise_flow_schema() -> Iterator[str]:
    """Give every failure/retry case independent real tables and constraints."""
    # Reuse the guarded random schema lifecycle rather than resetting the configured database.
    with temporary_acceptance_schema() as schema:
        # 向调用方逐项交付 schema
        yield schema


@pytest.fixture
async def oa_flow(
    enterprise_flow: tuple[Sessions, AsyncClient, dict[str, int]], monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[Sessions, AsyncClient, str]]:
    """Activate the synthetic employee and attach complete refundable key provenance."""
    # 为 oa_flow 准备 (sessions, client, _) 场景数据
    sessions, client, _ = enterprise_flow
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as session:
        # Signature verification stays real; only reading the encrypted test credential is substituted.
        credential = Credential(
            enterprise_id=1,
            scope="enterprise",
            scope_key="enterprise:1",
            domain="oa",
            label="R06 acceptance",
            status="active",
        )
        # 通过 session.add 维护 oa_flow 的阶段集合，使后续成员处理基于最新状态
        session.add(credential)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await session.flush()
        # 为 oa_flow 准备 config 场景数据
        config = OAConfig(
            enterprise_id=1,
            credential_id=credential.id,
            name="R06 acceptance",
            allowed_ips=["127.0.0.1"],
            is_active=True,
        )
        # 通过 session.add 维护 oa_flow 的阶段集合，使后续成员处理基于最新状态
        session.add(config)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await session.flush()
        # 为 oa_flow 准备 endpoint 场景数据
        endpoint = f"/api/v1/integrations/oa/{config.id}/offboard"
        # 等待 session.execute 完成 oa_flow 此阶段的边界操作
        await session.execute(update(User).where(User.id == 100).values(is_active=True, email=EMAIL))
        # 通过 session.add 维护 oa_flow 的阶段集合，使后续成员处理基于最新状态
        session.add(
            AccessKeyIssuance(
                enterprise_id=1,
                access_key_id=40,
                owner_user_id=100,
                authorized_by_user_id=100,
                source_quota_account_id=4004,
                key_quota_account_id=4005,
                allocated_quota_eq=Decimal("20"),
                allocation_transaction_id=7502,
                claim_expires_at=utc_naive_now() + timedelta(days=1),
                status="claimed",
            )
        )
    # 为 oa_flow 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(oa_api, "read_configuration_secret", AsyncMock(return_value=SECRET))
    # 向调用方逐项交付 (sessions, client, endpoint)
    yield sessions, client, endpoint


async def notify(client: AsyncClient, endpoint: str, **changes: Any) -> Response:
    """Send a real signed callback with stable content unless a test changes it."""
    # HMAC covers the exact transmitted bytes, including conflict/replay payloads.
    payload = {"event_id": "r06-event", "email": EMAIL, **changes}
    # 为 notify 准备 raw 场景数据
    raw = json.dumps(payload).encode()
    # 为 notify 准备 signature 场景数据
    signature = hmac.new(SECRET.encode(), raw, hashlib.sha256).hexdigest()
    # 将 client.post、endpoint、raw、signature 交还调用方，作为 notify 的处理结果
    return await client.post(endpoint, content=raw, headers={"x-oa-signature": signature})


async def unsettled(sessions: Sessions, status: str) -> None:
    """Make the fixture key retain an unresolved provider attempt and reserved liability."""
    # The repository must query the real provider-attempt join and preserve both balances.
    async with sessions.begin() as session:
        # 等待 session.execute 完成 unsettled 此阶段的边界操作
        await session.execute(update(ProviderAttempt).where(ProviderAttempt.id == 7002).values(status=status))
        # 等待 session.execute 完成 unsettled 此阶段的边界操作
        await session.execute(
            update(QuotaBalanceProjection)
            .where(QuotaBalanceProjection.quota_account_id == 4005)
            .values(reserved_quota_eq=Decimal("2"), available_quota_eq=Decimal("17"))
        )


async def settled(sessions: Sessions) -> None:
    """Represent confirmed settlement locally without dispatching a paid upstream request."""
    # Two reserved units became known usage; only the remaining seventeen may be refunded.
    async with sessions.begin() as session:
        # 等待 session.execute 完成 settled 此阶段的边界操作
        await session.execute(update(ProviderAttempt).where(ProviderAttempt.id == 7002).values(status="succeeded"))
        # 等待 session.execute 完成 settled 此阶段的边界操作
        await session.execute(
            update(QuotaBalanceProjection)
            .where(QuotaBalanceProjection.quota_account_id == 4005)
            .values(reserved_quota_eq=Decimal("0"), debited_quota_eq=Decimal("3"))
        )


@pytest.mark.parametrize("status", ["prepared", "dispatching", "unknown_usage"])
async def test_oa_drain_persists_and_same_event_resumes_once(oa_flow: Flow, status: str) -> None:
    """Waiting for usage persists blocking state and later refunds exactly once."""
    # 为 oa_drain_persists_and_same_event_resumes_once 准备 (sessions, client, endpoint) 场景数据
    sessions, client, endpoint = oa_flow
    # 等待 unsettled 完成 test_oa_drain_persists_and_same_event_resumes_once 此阶段的边界操作
    await unsettled(sessions, status)
    # 为 oa_drain_persists_and_same_event_resumes_once 准备 first 场景数据
    first = await notify(client, endpoint)
    # 核对 first.status_code 满足 oa_drain_persists_and_same_event_resumes_once 的预期契约
    assert first.status_code == 409, first.text
    # 核对 first.json 满足 oa_drain_persists_and_same_event_resumes_once 的预期契约
    assert first.json()["data"]["error_code"] == "OA_OFFBOARD_DRAINING"
    # 核对 first.json 满足 oa_drain_persists_and_same_event_resumes_once 的预期契约
    assert first.json()["data"]["retryable"] is True
    # A fresh session distinguishes committed security state from merely mutated ORM objects.
    async with sessions() as session:
        # 核对 Await.is_active、session.get、User 满足 oa_drain_persists_and_same_event_resumes_once 的预期契约
        assert (await session.get(User, 100)).is_active is False
        # 核对 Await.status、session.get、AccessKey 满足 oa_drain_persists_and_same_event_resumes_once 的预期契约
        assert (await session.get(AccessKey, 40)).status == "revoking"
        # 核对 Await.status、status、session.get、ProviderAttempt 满足 oa_drain_persists_and_same_event_resumes_once 的预期契约
        assert (await session.get(ProviderAttempt, 7002)).status == status
        # 为 oa_drain_persists_and_same_event_resumes_once 准备 balance 场景数据
        balance = await session.scalar(
            select(QuotaBalanceProjection).where(QuotaBalanceProjection.quota_account_id == 4005)
        )
        # 核对 balance.reserved_quota_eq、balance.available_quota_eq、Decimal 满足 oa_drain_persists_and_same_event_resumes_o…
        assert balance.reserved_quota_eq == Decimal("2") and balance.available_quota_eq == Decimal("17")
        # 为 oa_drain_persists_and_same_event_resumes_once 准备 log 场景数据
        log = await session.scalar(select(OAOffboardLog))
        # 核对 log.status、log.keys_disabled 满足 oa_drain_persists_and_same_event_resumes_once 的预期契约
        assert log.status == "draining" and log.keys_disabled == 0
        # 核对 session.scalar、select(…).select_from(…).where、QuotaTransaction.t… 满足 oa_drain_persists_and_same_event_resu…
        assert (
            await session.scalar(
                select(func.count()).select_from(QuotaTransaction).where(QuotaTransaction.transaction_type == "reclaim")
            )
            == 0
        )
    # Replays during the wait remain retryable, then converge to the original successful event.
    assert (await notify(client, endpoint)).status_code == 409
    # 等待 settled 完成 test_oa_drain_persists_and_same_event_resumes_once 此阶段的边界操作
    await settled(sessions)
    # 为 oa_drain_persists_and_same_event_resumes_once 准备 completed 场景数据
    completed = await notify(client, endpoint)
    # 核对 completed.status_code 满足 oa_drain_persists_and_same_event_resumes_once 的预期契约
    assert completed.status_code == 200, completed.text
    # 核对 completed.json 满足 oa_drain_persists_and_same_event_resumes_once 的预期契约
    assert completed.json()["data"]["status"] == "success"
    # 核对 completed.json 满足 oa_drain_persists_and_same_event_resumes_once 的预期契约
    assert completed.json()["data"]["keys_disabled"] == 1
    # 核对 Decimal、str、completed.json 满足 oa_drain_persists_and_same_event_resumes_once 的预期契约
    assert Decimal(str(completed.json()["data"]["released_quota"])) == Decimal("17")
    # 核对 Await.json、completed.json、notify、client、endpoint 满足 oa_drain_persists_and_same_event_resumes_once 的预期契约
    assert (await notify(client, endpoint)).json() == completed.json()
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as session:
        # 核对 Await.status、session.get、AccessKey 满足 oa_drain_persists_and_same_event_resumes_once 的预期契约
        assert (await session.get(AccessKey, 40)).status == "revoked"
        # 核对 session.scalar、select(…).select_from、OAOffboardLog、select、func.c… 满足 oa_drain_persists_and_same_event_resu…
        assert await session.scalar(select(func.count()).select_from(OAOffboardLog)) == 1
        # 核对 session.scalar、select(…).select_from(…).where、QuotaTransaction.t… 满足 oa_drain_persists_and_same_event_resu…
        assert (
            await session.scalar(
                select(func.count()).select_from(QuotaTransaction).where(QuotaTransaction.transaction_type == "reclaim")
            )
            == 1
        )


async def clone_key(sessions: Sessions, key_id: int, *, status: str = "active", amount: str = "19") -> None:
    """Give a second synthetic key independent provenance and refundable balance."""
    # Clone only rows inside the fixture; the real ledger still creates every refund.
    async with sessions.begin() as session:
        # 为 clone_key 准备 key 场景数据
        key = dict((await session.execute(select(AccessKey.__table__).where(AccessKey.id == 40))).mappings().one())
        # 通过 key.update 维护 clone_key 的阶段集合，使后续成员处理基于最新状态
        key.update(id=key_id, name=f"R06 key {key_id}", status=status, key_hash=f"r06-hash-{key_id}".encode())
        # 依据 status 区分处理路径，保证 clone_key 只执行适用分支
        if status == "pending_claim":
            # 通过 key.update 维护 clone_key 的阶段集合，使后续成员处理基于最新状态
            key.update(key_hash=None, key_prefix=None, hash_version=None, pepper_key_id=None)
        # 等待 session.execute 完成 clone_key 此阶段的边界操作
        await session.execute(AccessKey.__table__.insert().values(**key))
        # 为 clone_key 准备 account 场景数据
        account = dict(
            (await session.execute(select(QuotaAccount.__table__).where(QuotaAccount.id == 4005))).mappings().one()
        )
        # 为 clone_key 准备 account_id 场景数据
        account_id = 5000 + key_id
        # 通过 account.update 维护 clone_key 的阶段集合，使后续成员处理基于最新状态
        account.update(id=account_id, access_key_id=key_id, code=f"R06-{key_id}", subject_key=f"access_key:{key_id}")
        # 等待 session.execute 完成 clone_key 此阶段的边界操作
        await session.execute(QuotaAccount.__table__.insert().values(**account))
        # 为 clone_key 准备 allocation 场景数据
        allocation = dict(
            (await session.execute(select(QuotaTransaction.__table__).where(QuotaTransaction.id == 7502)))
            .mappings()
            .one()
        )
        # 通过 allocation.pop 维护 clone_key 的阶段集合，使后续成员处理基于最新状态
        allocation.pop("id")
        # 通过 allocation.update 维护 clone_key 的阶段集合，使后续成员处理基于最新状态
        allocation.update(
            transaction_no=f"R06-ALLOCATION-{key_id}",
            idempotency_key=f"r06-allocation-{key_id}",
            target_quota_account_id=account_id,
            quota_eq_amount=max(Decimal(amount), Decimal("1")),
        )
        # 在当前会话执行查询并保留 result，由后续步骤按返回形状提取结果
        result = await session.execute(QuotaTransaction.__table__.insert().values(**allocation))
        # 通过 session.add 维护 clone_key 的阶段集合，使后续成员处理基于最新状态
        session.add(
            QuotaBalanceProjection(
                enterprise_id=1,
                quota_account_id=account_id,
                credited_quota_eq=max(Decimal(amount), Decimal("1")),
                debited_quota_eq=max(Decimal("1") - Decimal(amount), Decimal("0")),
                available_quota_eq=Decimal(amount),
            )
        )
        # 通过 session.add 维护 clone_key 的阶段集合，使后续成员处理基于最新状态
        session.add(
            AccessKeyIssuance(
                enterprise_id=1,
                access_key_id=key_id,
                owner_user_id=100,
                authorized_by_user_id=100,
                source_quota_account_id=4004,
                key_quota_account_id=account_id,
                allocated_quota_eq=max(Decimal(amount), Decimal("1")),
                allocation_transaction_id=result.inserted_primary_key[0],
                claim_expires_at=utc_naive_now() + timedelta(days=1),
                status="pending" if status == "pending_claim" else "claimed",
            )
        )


async def test_multiple_keys_resume_across_pages_and_concurrent_notifications(
    oa_flow: Flow, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One draining key cannot roll back later keys or count their refunds twice."""
    # 为 multiple_keys_resume_across_pages_and_concurrent_notifications 准备 (sessions, client, endpoint) 场景数据
    sessions, client, endpoint = oa_flow
    # A page size of one exercises the production cursor, including cancelled unclaimed credentials.
    monkeypatch.setattr(oa_offboarding.settings, "BULK_READ_BATCH_SIZE", 1)
    # 等待 clone_key 完成 test_multiple_keys_resume_across_pages_and_concurrent_notifications 此阶段的边界操作
    await clone_key(sessions, 60, status="pending_claim", amount="3")
    # 等待 clone_key 完成 test_multiple_keys_resume_across_pages_and_concurrent_notifications 此阶段的边界操作
    await clone_key(sessions, 61, status="disabled", amount="4")
    # 等待 clone_key 完成 test_multiple_keys_resume_across_pages_and_concurrent_notifications 此阶段的边界操作
    await clone_key(sessions, 62, status="revoking", amount="0")
    # 等待 unsettled 完成 test_multiple_keys_resume_across_pages_and_concurrent_notifications 此阶段的边界操作
    await unsettled(sessions, "unknown_usage")
    # 保留 responses 的实际执行结果，供 multiple_keys_resume_across_pages_and_concurrent_notifications 核对行为
    responses = await asyncio.gather(*(notify(client, endpoint) for _ in range(4)))
    # 核对 all、response.status_code、responses 满足 multiple_keys_resume_across_pages_and_concurrent_notifications 的预期契约
    assert all(response.status_code == 409 for response in responses)
    # 逐轮处理 responses，使 test_multiple_keys_resume_across_pages_and_concurrent_notifications 按声明的范围推进
    for response in responses:
        # 为 multiple_keys_resume_across_pages_and_concurrent_notifications 准备 log 场景数据
        log = response.json()["data"]["offboard"]
        # 核对 log 满足 multiple_keys_resume_across_pages_and_concurrent_notifications 的预期契约
        assert log["keys_disabled"] == 3
        # 核对 Decimal、str、log 满足 multiple_keys_resume_across_pages_and_concurrent_notifications 的预期契约
        assert Decimal(str(log["released_quota"])) == Decimal("7")
        # 核对 log 满足 multiple_keys_resume_across_pages_and_concurrent_notifications 的预期契约
        assert log["detail"]["pending_keys"] == 1
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as session:
        # 为 multiple_keys_resume_across_pages_and_concurrent_notifications 准备 issuance 场景数据
        issuance = await session.scalar(select(AccessKeyIssuance).where(AccessKeyIssuance.access_key_id == 60))
        # 核对 issuance.status 满足 multiple_keys_resume_across_pages_and_concurrent_notifications 的预期契约
        assert issuance.status == "cancelled"
        # 核对 Await.status、session.get、AccessKey 满足 multiple_keys_resume_across_pages_and_concurrent_notifications 的预期契约
        assert (await session.get(AccessKey, 61)).status == "revoked"
        # 核对 Await.status、session.get、AccessKey 满足 multiple_keys_resume_across_pages_and_concurrent_notifications 的预期契约
        assert (await session.get(AccessKey, 62)).status == "revoked"
        # 核对 session.scalar、select(…).select_from(…).where、QuotaTransaction.t… 满足 multiple_keys_resume_across_pages_and…
        assert (
            await session.scalar(
                select(func.count()).select_from(QuotaTransaction).where(QuotaTransaction.transaction_type == "reclaim")
            )
            == 2
        )
    # Releasing the old liability advances the same event; concurrent completion stays exactly once.
    await settled(sessions)
    # 保留 responses 的实际执行结果，供 multiple_keys_resume_across_pages_and_concurrent_notifications 核对行为
    responses = await asyncio.gather(*(notify(client, endpoint) for _ in range(4)))
    # 核对 all、response.status_code、responses 满足 multiple_keys_resume_across_pages_and_concurrent_notifications 的预期契约
    assert all(response.status_code == 200 for response in responses)
    # 核对 all、response、responses、response.json 满足 multiple_keys_resume_across_pages_and_concurrent_notifications 的预期契约
    assert all(response.json()["data"]["keys_disabled"] == 4 for response in responses)
    # 核对 all、response、responses、Decimal、str 满足 multiple_keys_resume_across_pages_and_concurrent_notifications 的预期契约
    assert all(Decimal(str(response.json()["data"]["released_quota"])) == Decimal("24") for response in responses)
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as session:
        # 核对 session.scalar、select(…).select_from、OAOffboardLog、select、func.c… 满足 multiple_keys_resume_across_pages_and…
        assert await session.scalar(select(func.count()).select_from(OAOffboardLog)) == 1
        # 核对 session.scalar、select(…).select_from(…).where、QuotaTransaction.t… 满足 multiple_keys_resume_across_pages_and…
        assert (
            await session.scalar(
                select(func.count()).select_from(QuotaTransaction).where(QuotaTransaction.transaction_type == "reclaim")
            )
            == 3
        )


@pytest.mark.parametrize("failure", ["business", "runtime", "commit", "cancel"])
async def test_oa_real_failures_roll_back_all_partial_changes(
    oa_flow: Flow, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    """Only the dedicated drain outcome may preserve partial progress."""
    # 为 oa_real_failures_roll_back_all_partial_changes 准备 (sessions, client, endpoint) 场景数据
    sessions, client, endpoint = oa_flow
    # 等待 clone_key 完成 test_oa_real_failures_roll_back_all_partial_changes 此阶段的边界操作
    await clone_key(sessions, 60)
    # 为 oa_real_failures_roll_back_all_partial_changes 准备 real_reclaim 场景数据
    real_reclaim = oa_offboarding.reclaim_access_key

    async def fail_reclaim(db: AsyncSession, *, key: AccessKey, idempotency_key: str) -> Decimal:
        """Allow the first real refund before forcing a later unrelated failure."""
        # 依据 key.id 区分处理路径，保证 fail_reclaim 只执行适用分支
        if key.id == 60:
            # Even a matching error code cannot impersonate the typed drain outcome.
            if failure == "business":
                # 终止 fail_reclaim 此条失败路径，将异常交给调用方决定后续处理
                raise GovernanceError("access_key_revocation_draining", "unrelated business failure")
            # 用 failure 守住此处前置约束，不满足合法路径时立即拒绝继续
            if failure == "cancel":
                # 终止 fail_reclaim 此条失败路径，将异常交给调用方决定后续处理
                raise asyncio.CancelledError()
            # 终止 fail_reclaim 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("r06 injected refund failure")
        # 将 real_reclaim、db、key、idempotency_key 交还调用方，作为 fail_reclaim 的处理结果
        return await real_reclaim(db, key=key, idempotency_key=idempotency_key)

    async def fail_commit(self: AsyncSession) -> None:
        """Flush writes so the route must actually undo database changes."""
        # 调用 self.flush 执行其约定操作
        await self.flush()
        # 终止 fail_commit 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("r06 injected commit failure")

    # 把资源使用限定在 monkeypatch.context() 内，退出时交还上下文管理器收尾
    with monkeypatch.context() as patch:
        # 依据 failure 区分处理路径，保证 test_oa_real_failures_roll_back_all_partial_changes 只执行适用分支
        if failure == "commit":
            # 为 oa_real_failures_roll_back_all_partial_changes 替换此处依赖，使测试输入和外部副作用可控
            patch.setattr(AsyncSession, "commit", fail_commit)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 为 oa_real_failures_roll_back_all_partial_changes 替换此处依赖，使测试输入和外部副作用可控
            patch.setattr(oa_offboarding, "reclaim_access_key", fail_reclaim)
        # 依据 failure 区分处理路径，保证 test_oa_real_failures_roll_back_all_partial_changes 只执行适用分支
        if failure == "business":
            # 保留 response 的实际执行结果，供 oa_real_failures_roll_back_all_partial_changes 核对行为
            response = await notify(client, endpoint)
            # 核对 response.status_code 满足 oa_real_failures_roll_back_all_partial_changes 的预期契约
            assert response.status_code == 409
            # 核对 response.json 满足 oa_real_failures_roll_back_all_partial_changes 的预期契约
            assert response.json()["data"]["retryable"] is False
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 为 oa_real_failures_roll_back_all_partial_changes 准备 expected 场景数据
            expected = asyncio.CancelledError if failure == "cancel" else RuntimeError
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 oa_real_failures_roll_back_all_partial_changes 通过
            with pytest.raises(expected):
                # 等待 notify 完成 test_oa_real_failures_roll_back_all_partial_changes 此阶段的边界操作
                await notify(client, endpoint)
    # A new connection must see neither disablement, refund nor successful event acknowledgement.
    async with sessions() as session:
        # 核对 Await.is_active、session.get、User 满足 oa_real_failures_roll_back_all_partial_changes 的预期契约
        assert (await session.get(User, 100)).is_active is True
        # 核对 Await.status、session.get、AccessKey 满足 oa_real_failures_roll_back_all_partial_changes 的预期契约
        assert (await session.get(AccessKey, 40)).status == "active"
        # 核对 Await.status、session.get、AccessKey 满足 oa_real_failures_roll_back_all_partial_changes 的预期契约
        assert (await session.get(AccessKey, 60)).status == "active"
        # 核对 session.scalar、select(…).select_from、OAOffboardLog、select、func.c… 满足 oa_real_failures_roll_back_all_partia…
        assert await session.scalar(select(func.count()).select_from(OAOffboardLog)) == 0
        # 核对 session.scalar、select(…).select_from(…).where、QuotaTransaction.t… 满足 oa_real_failures_roll_back_all_partia…
        assert (
            await session.scalar(
                select(func.count()).select_from(QuotaTransaction).where(QuotaTransaction.transaction_type == "reclaim")
            )
            == 0
        )
    # 核对 Await.status_code、notify、client、endpoint 满足 oa_real_failures_roll_back_all_partial_changes 的预期契约
    assert (await notify(client, endpoint)).status_code == 200


async def test_event_content_conflict_and_pinned_employee(oa_flow: Flow) -> None:
    """An event can resume its original employee but cannot be retargeted."""
    # 为 event_content_conflict_and_pinned_employee 准备 (sessions, client, endpoint) 场景数据
    sessions, client, endpoint = oa_flow
    # 等待 unsettled 完成 test_event_content_conflict_and_pinned_employee 此阶段的边界操作
    await unsettled(sessions, "dispatching")
    # 为 event_content_conflict_and_pinned_employee 准备 first 场景数据
    first = await notify(client, endpoint)
    # 核对 first.status_code 满足 event_content_conflict_and_pinned_employee 的预期契约
    assert first.status_code == 409
    # Move the old email to a different employee between callbacks.
    async with sessions.begin() as session:
        # 等待 session.execute 完成 test_event_content_conflict_and_pinned_employee 此阶段的边界操作
        await session.execute(update(User).where(User.id == 100).values(email="changed@example.invalid"))
        # 等待 session.execute 完成 test_event_content_conflict_and_pinned_employee 此阶段的边界操作
        await session.execute(update(User).where(User.id == 103).values(email=EMAIL, is_active=True))
    # 为 event_content_conflict_and_pinned_employee 准备 conflict 场景数据
    conflict = await notify(client, endpoint, reason="changed payload")
    # 核对 conflict.status_code、conflict.json 满足 event_content_conflict_and_pinned_employee 的预期契约
    assert conflict.status_code == 409 and conflict.json()["data"]["error_code"] == "OA_EVENT_CONFLICT"
    # 等待 settled 完成 test_event_content_conflict_and_pinned_employee 此阶段的边界操作
    await settled(sessions)
    # 为 event_content_conflict_and_pinned_employee 准备 completed 场景数据
    completed = await notify(client, endpoint)
    # 核对 completed.status_code 满足 event_content_conflict_and_pinned_employee 的预期契约
    assert completed.status_code == 200
    # 核对 completed.json 满足 event_content_conflict_and_pinned_employee 的预期契约
    assert completed.json()["data"]["user_id"] == 100
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as session:
        # 核对 Await.is_active、session.get、User 满足 event_content_conflict_and_pinned_employee 的预期契约
        assert (await session.get(User, 103)).is_active is True
    # Canonical content binding accepts JSON field reordering, without trusting a fresh email lookup.
    assert (await notify(client, endpoint)).json() == completed.json()


@pytest.mark.parametrize("case", ["unknown", "already_disabled", "cancelled", "missing_issuance"])
async def test_oa_existing_states_and_invalid_provenance(oa_flow: Flow, case: str) -> None:
    """Repeated notifications preserve terminal results and invalid provenance rolls back."""
    # 为 oa_existing_states_and_invalid_provenance 准备 (sessions, client, endpoint) 场景数据
    sessions, client, endpoint = oa_flow
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as session:
        # 依据 case 区分处理路径，保证 test_oa_existing_states_and_invalid_provenance 只执行适用分支
        if case == "unknown":
            # 等待 session.execute 完成 test_oa_existing_states_and_invalid_provenance 此阶段的边界操作
            await session.execute(update(User).where(User.id == 100).values(email="unmatched@example.invalid"))
        # 依据 case 区分处理路径，保证 test_oa_existing_states_and_invalid_provenance 只执行适用分支
        elif case == "already_disabled":
            # 等待 session.execute 完成 test_oa_existing_states_and_invalid_provenance 此阶段的边界操作
            await session.execute(update(User).where(User.id == 100).values(is_active=False))
        # 依据 case 区分处理路径，保证 test_oa_existing_states_and_invalid_provenance 只执行适用分支
        elif case == "cancelled":
            # 等待 clone_cancelled_key 完成 test_oa_existing_states_and_invalid_provenance 此阶段的边界操作
            await clone_cancelled_key(session)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 等待 session.execute 完成 test_oa_existing_states_and_invalid_provenance 此阶段的边界操作
            await session.execute(delete(AccessKeyIssuance).where(AccessKeyIssuance.access_key_id == 40))
    # 保留 response 的实际执行结果，供 oa_existing_states_and_invalid_provenance 核对行为
    response = await notify(client, endpoint)
    # 依据 case 区分处理路径，保证 test_oa_existing_states_and_invalid_provenance 只执行适用分支
    if case == "missing_issuance":
        # 核对 response.status_code 满足 oa_existing_states_and_invalid_provenance 的预期契约
        assert response.status_code == 409
        # 核对 response.json 满足 oa_existing_states_and_invalid_provenance 的预期契约
        assert response.json()["data"]["error_code"] == "access_key_issuance_missing"
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as session:
            # 核对 Await.is_active、session.get、User 满足 oa_existing_states_and_invalid_provenance 的预期契约
            assert (await session.get(User, 100)).is_active is True
            # 核对 session.scalar、select(…).select_from、OAOffboardLog、select、func.c… 满足 oa_existing_states_and_invalid_pr…
            assert await session.scalar(select(func.count()).select_from(OAOffboardLog)) == 0
        # 在 test_oa_existing_states_and_invalid_provenance 此路径结束处理，避免落入后续不适用的操作
        return
    # 核对 response.status_code 满足 oa_existing_states_and_invalid_provenance 的预期契约
    assert response.status_code == 200, response.text
    # 保留 result 的实际执行结果，供 oa_existing_states_and_invalid_provenance 核对行为
    result = response.json()["data"]
    # 为 oa_existing_states_and_invalid_provenance 准备 expected 场景数据
    expected = {"unknown": "user_not_found", "already_disabled": "already_disabled"}.get(case, "success")
    # 核对 expected、result 满足 oa_existing_states_and_invalid_provenance 的预期契约
    assert result["status"] == expected
    # 核对 Await.json、response.json、notify、client、endpoint 满足 oa_existing_states_and_invalid_provenance 的预期契约
    assert (await notify(client, endpoint)).json() == response.json()
    # 依据 case 区分处理路径，保证 test_oa_existing_states_and_invalid_provenance 只执行适用分支
    if case in {"unknown", "cancelled"}:
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as session:
            # 核对 session.scalar、select(…).select_from(…).where、QuotaTransaction.t… 满足 oa_existing_states_and_invalid_pr…
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(QuotaTransaction)
                    .where(QuotaTransaction.transaction_type == "reclaim")
                )
                == 0
            )


async def clone_cancelled_key(session: AsyncSession) -> None:
    """Model an already cancelled unclaimed issuance without inventing key secrets."""
    # The release schema intentionally leaves cancelled unclaimed keys in pending_claim.
    await session.execute(
        update(AccessKey)
        .where(AccessKey.id == 40)
        .values(
            status="pending_claim",
            key_hash=None,
            key_prefix=None,
            hash_version=None,
            pepper_key_id=None,
        )
    )
    # 等待 session.execute 完成 clone_cancelled_key 此阶段的边界操作
    await session.execute(
        update(AccessKeyIssuance)
        .where(AccessKeyIssuance.access_key_id == 40)
        .values(
            status="cancelled",
            cancelled_at=utc_naive_now(),
        )
    )


async def test_oa_drain_blocks_real_key_authentication(oa_flow: Flow) -> None:
    """Committed offboarding blocks the production authenticator immediately."""
    # 为 oa_drain_blocks_real_key_authentication 准备 (sessions, client, endpoint) 场景数据
    sessions, client, endpoint = oa_flow
    # 为 oa_drain_blocks_real_key_authentication 准备 raw_key 场景数据
    raw_key = "bt2_r06_test_credential_12345678901234567890"
    # 为 oa_drain_blocks_real_key_authentication 准备 pepper 场景数据
    pepper = b"r06-test-only-pepper-material-32b"
    # 为 oa_drain_blocks_real_key_authentication 准备 keyring 场景数据
    keyring = AccessKeyKeyring({"r06": pepper}, active_key_id="r06")
    # 为 oa_drain_blocks_real_key_authentication 准备 digest 场景数据
    digest = GovernanceKeyring({"r06": pepper}, active_key_id="r06").digest(raw_key)
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as session:
        # 等待 session.execute 完成 test_oa_drain_blocks_real_key_authentication 此阶段的边界操作
        await session.execute(
            update(AccessKey)
            .where(AccessKey.id == 40)
            .values(
                key_prefix=raw_key[:16],
                key_hash=digest,
                hash_version=1,
                pepper_key_id="r06",
            )
        )
    # Prove this is a usable fixture credential before the offboarding changes its state.
    async with sessions() as session:
        # 等待 AccessKeyAuthenticator(…).authenticate 完成 test_oa_drain_blocks_real_key_authentication 此阶段的边界操作
        await AccessKeyAuthenticator(keyring).authenticate(session, raw_key)
    # 等待 unsettled 完成 test_oa_drain_blocks_real_key_authentication 此阶段的边界操作
    await unsettled(sessions, "prepared")
    # 核对 Await.status_code、notify、client、endpoint 满足 oa_drain_blocks_real_key_authentication 的预期契约
    assert (await notify(client, endpoint)).status_code == 409
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as session:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 oa_drain_blocks_real_key_authentication 通过
        with pytest.raises(DomainRuntimeError) as rejected:
            # 等待 AccessKeyAuthenticator(…).authenticate 完成 test_oa_drain_blocks_real_key_authentication 此阶段的边界操作
            await AccessKeyAuthenticator(keyring).authenticate(session, raw_key)
        # 核对 rejected.value.status_code 满足 oa_drain_blocks_real_key_authentication 的预期契约
        assert rejected.value.status_code == 401


async def test_maximum_event_id_and_decimal_progress_survive_retries(oa_flow: Flow) -> None:
    """Long external IDs fit internal idempotency keys and integer logs cannot corrupt progress."""
    # 为 maximum_event_id_and_decimal_progress_survive_retries 准备 (sessions, client, endpoint) 场景数据
    sessions, client, endpoint = oa_flow
    # 等待 clone_key 完成 test_maximum_event_id_and_decimal_progress_survive_retries 此阶段的边界操作
    await clone_key(sessions, 60, amount="1.125")
    # 等待 unsettled 完成 test_maximum_event_id_and_decimal_progress_survive_retries 此阶段的边界操作
    await unsettled(sessions, "prepared")
    # 为 maximum_event_id_and_decimal_progress_survive_retries 准备 event_id 场景数据
    event_id = "事" * 128
    # 逐轮处理 range，使 test_maximum_event_id_and_decimal_progress_survive_retries 按声明的范围推进
    for _ in range(2):
        # 保留 response 的实际执行结果，供 maximum_event_id_and_decimal_progress_survive_retries 核对行为
        response = await notify(client, endpoint, event_id=event_id)
        # 核对 response.status_code 满足 maximum_event_id_and_decimal_progress_survive_retries 的预期契约
        assert response.status_code == 409, response.text
        # 为 maximum_event_id_and_decimal_progress_survive_retries 准备 detail 场景数据
        detail = response.json()["data"]["offboard"]["detail"]
        # 核对 Decimal、detail 满足 maximum_event_id_and_decimal_progress_survive_retries 的预期契约
        assert Decimal(detail["released_quota_eq"]) == Decimal("1.125")
        # The public log must retain the same fraction as the durable retry progress.
        assert Decimal(str(response.json()["data"]["offboard"]["released_quota"])) == Decimal("1.125")
    # 等待 settled 完成 test_maximum_event_id_and_decimal_progress_survive_retries 此阶段的边界操作
    await settled(sessions)
    # 保留 response 的实际执行结果，供 maximum_event_id_and_decimal_progress_survive_retries 核对行为
    response = await notify(client, endpoint, event_id=event_id)
    # 核对 response.status_code 满足 maximum_event_id_and_decimal_progress_survive_retries 的预期契约
    assert response.status_code == 200, response.text
    # 核对 Decimal、response.json 满足 maximum_event_id_and_decimal_progress_survive_retries 的预期契约
    assert Decimal(response.json()["data"]["detail"]["released_quota_eq"]) == Decimal("18.125")
    # The completed response is refreshed from MySQL, catching integer column coercion.
    assert Decimal(str(response.json()["data"]["released_quota"])) == Decimal("18.125")
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as session:
        # 按查询约定提取 refunds，让后续逻辑区分空结果和实际记录
        refunds = (
            await session.scalars(select(QuotaTransaction).where(QuotaTransaction.transaction_type == "reclaim"))
        ).all()
        # 核对 sum、Decimal、row.quota_eq_amount、refunds 满足 maximum_event_id_and_decimal_progress_survive_retries 的预期契约
        assert sum((row.quota_eq_amount for row in refunds), Decimal("0")) == Decimal("18.125")
        # 核对 all、row、refunds、len、row.idempotency_key 满足 maximum_event_id_and_decimal_progress_survive_retries 的预期契约
        assert all(len(row.idempotency_key) <= 128 for row in refunds)


@pytest.mark.asyncio
async def test_offboard_requires_matching_employee_number_when_present(oa_flow: Flow) -> None:
    """Identity conflicts are terminal and replay-safe. A missing number falls back to email."""
    sessions, client, endpoint = oa_flow
    async with sessions.begin() as db:
        await db.execute(update(User).where(User.id == 100).values(employee_no="E100"))
        await db.execute(update(User).where(User.id == 103).values(employee_no="E103", is_active=True))
    for _ in range(2):
        response = await notify(client, endpoint, employee_no="E103")
        assert response.status_code == 409 and response.json()["data"]["retryable"] is False
    async with sessions() as db:
        assert (await db.get(User, 100)).is_active
        assert (await db.get(User, 103)).is_active
    assert (await notify(client, endpoint, event_id="missing", email=None, employee_no="E100")).status_code == 400
    response = await notify(client, endpoint, event_id="matched", employee_no="E100")
    assert response.json()["data"]["status"] == "success"
    assert (await notify(client, endpoint, event_id="email-only")).json()["data"]["status"] == "already_disabled"
