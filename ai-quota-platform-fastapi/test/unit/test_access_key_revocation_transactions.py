"""Real transactions preserve revoking without forgiving unresolved provider usage."""

# Disposable SQLite retains production checks and commit semantics; it does not test MySQL row locks.
from collections.abc import AsyncIterator

# 装配 datetime, timedelta 依赖，使 test_access_key_revocation_transactions 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 Decimal 依赖，使 test_access_key_revocation_transactions 使用标准接口完成其职责
from decimal import Decimal

# 装配 json 依赖，使 test_access_key_revocation_transactions 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_access_key_revocation_transactions 使用标准接口完成其职责
from pathlib import Path

# 装配 Any 依赖，使 test_access_key_revocation_transactions 使用标准接口完成其职责
from typing import Any

# 装配 pytest 依赖，使 test_access_key_revocation_transactions 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Integer, MetaData, event, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Exercise the production API, repository, ledger and authenticator rather than transaction doubles.
from app.domains.accounting.models import GatewayRequest, ProviderAttempt

# 复用真实实现 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用真实实现 app.domains.governance，避免在本模块复制其规则
from app.domains.governance import api

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import GovernanceError, GovernancePrincipal

# 复用真实实现 app.domains.governance.key_lifecycle，避免在本模块复制其规则
from app.domains.governance.key_lifecycle import AccessKeyLifecycleService, GovernanceKeyring

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import (
    AccessKey,
    AccessKeyIssuance,
    Department,
    Project,
    QuotaAccount,
    QuotaBalanceProjection,
    QuotaCycle,
    QuotaTransaction,
)

# 复用真实实现 app.domains.governance.repository，避免在本模块复制其规则
from app.domains.governance.repository import SqlAlchemyGovernanceRepository

# 复用真实实现 app.domains.runtime，避免在本模块复制其规则
from app.domains.runtime import AccessKeyAuthenticator, AccessKeyKeyring, DomainRuntimeError

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import request, user


# All secrets and identifiers belong exclusively to the fixture database.
RAW_KEY = "bt2_transaction_test_key_123456789"
# 为 access_key_revocation_transactions 准备 PEPPER 场景数据
PEPPER = b"test-only-pepper-material-32bytes!"
# 为 access_key_revocation_transactions 准备 NOW 场景数据
NOW = datetime(2026, 9, 19)


@pytest.fixture
async def key_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Seed a claimed quota-backed key with real refundable balance."""
    # Clone metadata so SQLite integer autoincrement does not modify production mappings.
    metadata = MetaData()
    # 逐轮处理 Base.metadata.tables.values，使 key_db 按声明的范围推进
    for table in Base.metadata.tables.values():
        # 调用 table.to_metadata 完成 key_db 此阶段的边界操作
        table.to_metadata(metadata)
    # Authentication joins owner and enterprise even when revoked keys produce no candidates.
    tables = (
        "enterprises",
        "users",
        "departments",
        "projects",
        "access_keys",
        "quota_accounts",
        "quota_balance_projections",
        "quota_cycles",
        "quota_transactions",
        "quota_ledger_entries",
        "access_key_issuances",
        "gateway_requests",
        "provider_attempts",
    )
    # 逐轮处理 tables，使 key_db 按声明的范围推进
    for name in tables:
        # 为 key_db 准备 metadata.tables[name].c.id.type 场景数据
        metadata.tables[name].c.id.type = Integer()
    # No application database URL or external upstream participates in these tests.
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'keys.sqlite'}")

    @event.listens_for(engine.sync_engine, "connect")
    def functions(connection: Any, _record: Any) -> None:
        """Provide functions used by production CHECK constraints."""
        # Keep checks intact while supplying SQLite equivalents of MySQL built-ins.
        connection.create_function("CHAR_LENGTH", 1, len)
        # 调用 connection.create_function 完成 functions 此阶段的边界操作
        connection.create_function("GREATEST", -1, max)

    # 为 key_db 准备 keyring 场景数据
    keyring = GovernanceKeyring({"test": PEPPER}, active_key_id="test")
    # 为 key_db 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(GovernanceKeyring, "from_environment", classmethod(lambda cls: keyring))
    # 为 key_db 准备 factory 场景数据
    factory = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Only selected domain tables are created; foreign-key/locking acceptance remains a MySQL concern.
        async with engine.begin() as connection:
            # 逐轮处理 tables，使 key_db 按声明的范围推进
            for name in tables:
                # 等待 connection.run_sync 完成 key_db 此阶段的边界操作
                await connection.run_sync(metadata.tables[name].create)
        # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
        async with factory() as session:
            # Fixed parent and key accounts make the eventual reclaim direction observable.
            session.add_all(
                [
                    Department(id=3, enterprise_id=7, code="dev", name="Engineering"),
                    AccessKey(
                        id=1,
                        enterprise_id=7,
                        owner_user_id=9,
                        issuer_user_id=9,
                        name="employee",
                        scope_type="department",
                        department_id=3,
                        status="active",
                        key_prefix=RAW_KEY[:16],
                        key_hash=keyring.digest(RAW_KEY),
                        pepper_key_id="test",
                        hash_version=1,
                    ),
                    QuotaAccount(
                        id=1,
                        enterprise_id=7,
                        code="parent",
                        name="Parent",
                        scope_type="department",
                        department_id=3,
                        subject_key="department:3",
                        status="active",
                    ),
                    QuotaAccount(
                        id=2,
                        enterprise_id=7,
                        code="key",
                        name="Key",
                        scope_type="access_key",
                        access_key_id=1,
                        subject_key="access_key:1",
                        parent_quota_account_id=1,
                        status="active",
                    ),
                    QuotaBalanceProjection(id=1, enterprise_id=7, quota_account_id=1),
                    QuotaBalanceProjection(
                        id=2,
                        enterprise_id=7,
                        quota_account_id=2,
                        credited_quota_eq=Decimal(5),
                        reserved_quota_eq=Decimal(2),
                        available_quota_eq=Decimal(3),
                    ),
                    QuotaCycle(
                        id=1,
                        enterprise_id=7,
                        policy_id=1,
                        quota_account_id=2,
                        cycle_key="issuance:1",
                        period_start=NOW,
                        period_end=NOW + timedelta(days=365),
                        status="active",
                        credited_quota_eq=Decimal(5),
                    ),
                    AccessKeyIssuance(
                        id=1,
                        enterprise_id=7,
                        access_key_id=1,
                        owner_user_id=9,
                        authorized_by_user_id=9,
                        source_quota_account_id=1,
                        key_quota_account_id=2,
                        allocated_quota_eq=Decimal(5),
                        allocation_transaction_id=999,
                        status="claimed",
                        created_at=NOW,
                        claim_expires_at=NOW + timedelta(days=1),
                    ),
                    GatewayRequest(
                        id=1,
                        enterprise_id=7,
                        request_id="pending",
                        request_payload_hash="a" * 64,
                        user_id=9,
                        user_primary_department_id=3,
                        access_key_id=1,
                        accounting_scope="department",
                        department_id=3,
                        scope_snapshot={},
                        client_type="openai_chat",
                        requested_model_raw="test",
                        received_at=NOW,
                    ),
                ]
            )
            # 提交事务，使本次数据库变更生效
            await session.commit()
        # 向调用方逐项交付 factory
        yield factory
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Dispose handles before TemporaryDirectory cleanup on Windows, including failing cases.
        await engine.dispose()


async def add_attempt(factory: async_sessionmaker[AsyncSession], status: str) -> None:
    """Persist one unsettled attempt matching the key's gateway request."""
    # The real repository join must detect all three unsettled statuses.
    async with factory() as session:
        # 通过 session.add 维护 add_attempt 的阶段集合，使后续成员处理基于最新状态
        session.add(
            ProviderAttempt(
                id=1,
                enterprise_id=7,
                request_id="pending",
                attempt_no=1,
                provider_id=1,
                provider_scope_key="system",
                account_id=1,
                account_scope_key="system",
                provider_model_id=1,
                served_collection_id=1,
                collection_version=1,
                target_pool_id=1,
                route_target_id="revocation-pool",
                account_model_binding_id=1,
                collection_source_id=1,
                remote_model_id="test-upstream",
                valuation_model_id=1,
                status=status,
                outbound_payload_hash="b" * 64,
                prepared_at=NOW,
            )
        )
        # 提交事务，使本次数据库变更生效
        await session.commit()


# The OA system path must not turn missing interactive identities into a general bypass.
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("role", "reason", "terminal_status"),
    [
        ("admin", "external_offboard", "revoked"),
        ("system", "manual", "revoked"),
        ("system", "external_offboard", "expired"),
    ],
)
async def test_system_offboard_exception_does_not_expand_interactive_permissions(
    key_db: async_sessionmaker[AsyncSession], role: str, reason: str, terminal_status: str
) -> None:
    """Only the explicit system offboarding command may revoke without a persisted user."""
    # Rejected principals must leave the real key active and never reach the refund boundary.
    async with key_db() as session:
        # 为 system_offboard_exception_does_not_expand_interactive_permissions 准备 service 场景数据
        service = AccessKeyLifecycleService(SqlAlchemyGovernanceRepository(session))
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 system_offboard_exception_does_not_expand_interactive_permissions 通过
        with pytest.raises(GovernanceError) as rejected:
            # 等待 service.revoke 完成 test_system_offboard_exception_does_not_expand_interactive_permissions 此阶段的边界操作
            await service.revoke(
                principal=GovernancePrincipal(enterprise_id=7, user_id=None, role=role),
                key_id=1,
                reason=reason,
                terminal_status=terminal_status,
            )
        # 核对 rejected.value.status_code 满足 system_offboard_exception_does_not_expand_interactive_permissions 的预期契约
        assert rejected.value.status_code == 403
        # 核对 Await.status、session.get、AccessKey 满足 system_offboard_exception_does_not_expand_interactive_permissions 的预…
        assert (await session.get(AccessKey, 1)).status == "active"
        # 核对 Await.all、session.scalars、select、QuotaTransaction 满足 system_offboard_exception_does_not_expand_interactive…
        assert not (await session.scalars(select(QuotaTransaction))).all()


@pytest.mark.asyncio
async def test_project_closure_cannot_revoke_an_unrelated_department_key(key_db):
    from app.domains.governance.models import Project

    async with key_db() as session:
        service = AccessKeyLifecycleService(SqlAlchemyGovernanceRepository(session))
        project = Project(id=5, enterprise_id=7, project_manager_id=99, lifecycle="closing")
        with pytest.raises(GovernanceError) as rejected:
            await service.revoke(
                principal=GovernancePrincipal(enterprise_id=7, user_id=99, role="project_manager"),
                key_id=1,
                reason="project_close",
                closing_project=project,
            )
        assert rejected.value.status_code == 403
        assert (await session.get(AccessKey, 1)).status == "active"
        assert not (await session.scalars(select(QuotaTransaction))).all()


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["prepared", "dispatching", "unknown_usage"])
async def test_draining_persists_blocks_auth_and_retry_refunds_once(
    key_db: async_sessionmaker[AsyncSession], status: str
) -> None:
    """409 persists revoking, retains pending liability, and allows exactly one later refund."""
    # Invoke the production route so its commit/rollback choice is under test.
    await add_attempt(key_db, status)
    # 把资源使用限定在 key_db() 内，退出时交还上下文管理器收尾
    async with key_db() as session:
        # 保留 response 的实际执行结果，供 draining_persists_blocks_auth_and_retry_refunds_once 核对行为
        response = await api.revoke_access_key(1, request(), {}, None, session, user("enterprise_owner"))
        # 核对 response.status_code 满足 draining_persists_blocks_auth_and_retry_refunds_once 的预期契约
        assert response.status_code == 409
        # 核对 json.loads、response.body 满足 draining_persists_blocks_auth_and_retry_refunds_once 的预期契约
        assert json.loads(response.body)["data"]["error_code"] == "access_key_revocation_draining"
    # A new identity map proves committed state, not merely an in-memory mutation.
    async with key_db() as session:
        # 为 draining_persists_blocks_auth_and_retry_refunds_once 准备 key 场景数据
        key = await session.get(AccessKey, 1)
        # 为 draining_persists_blocks_auth_and_retry_refunds_once 准备 balance 场景数据
        balance = await session.get(QuotaBalanceProjection, 2)
        # 为 draining_persists_blocks_auth_and_retry_refunds_once 准备 attempt 场景数据
        attempt = await session.get(ProviderAttempt, 1)
        # 核对 key、key.status 满足 draining_persists_blocks_auth_and_retry_refunds_once 的预期契约
        assert key is not None and key.status == "revoking"
        cycle = await session.get(QuotaCycle, 1)
        assert cycle is not None and cycle.status == "active"
        # 核对 balance、balance.reserved_quota_eq、Decimal 满足 draining_persists_blocks_auth_and_retry_refunds_once 的预期契约
        assert balance is not None and balance.reserved_quota_eq == Decimal(2)
        # 核对 attempt、attempt.status、status 满足 draining_persists_blocks_auth_and_retry_refunds_once 的预期契约
        assert attempt is not None and attempt.status == status
        # 核对 Await.all、session.scalars、select、QuotaTransaction 满足 draining_persists_blocks_auth_and_retry_refunds_once …
        assert not (await session.scalars(select(QuotaTransaction))).all()

        # Revoking removes the real credential from active authentication candidates.
        with pytest.raises(DomainRuntimeError) as rejected:
            # 等待 AccessKeyAuthenticator(…).authenticate 完成 test_draining_persists_blocks_auth_and_retry_refunds_once 此阶…
            await AccessKeyAuthenticator(AccessKeyKeyring({"test": PEPPER}, active_key_id="test")).authenticate(
                session, RAW_KEY
            )
        # 核对 rejected.value.status_code 满足 draining_persists_blocks_auth_and_retry_refunds_once 的预期契约
        assert rejected.value.status_code == 401
        # Represent completed upstream settlement without invoking an external provider.
        attempt.status = "succeeded"
        # 为 balance.reserved_quota_eq 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
        balance.reserved_quota_eq = Decimal(0)
        # 为 balance.debited_quota_eq 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
        balance.debited_quota_eq = Decimal(2)
        # 提交事务，使本次数据库变更生效
        await session.commit()
    # Each retry uses an independent transaction and must converge on the same refund.
    for _ in range(2):
        # 把资源使用限定在 key_db() 内，退出时交还上下文管理器收尾
        async with key_db() as session:
            # 保留 response 的实际执行结果，供 draining_persists_blocks_auth_and_retry_refunds_once 核对行为
            response = await api.revoke_access_key(1, request(), {}, None, session, user("enterprise_owner"))
            # 核对 response.status_code 满足 draining_persists_blocks_auth_and_retry_refunds_once 的预期契约
            assert response.status_code == 200
    # 把资源使用限定在 key_db() 内，退出时交还上下文管理器收尾
    async with key_db() as session:
        # 为 draining_persists_blocks_auth_and_retry_refunds_once 准备 key 场景数据
        key = await session.get(AccessKey, 1)
        # 为 draining_persists_blocks_auth_and_retry_refunds_once 准备 parent 场景数据
        parent = await session.get(QuotaBalanceProjection, 1)
        # 按查询约定提取 transactions，让后续逻辑区分空结果和实际记录
        transactions = (await session.scalars(select(QuotaTransaction))).all()
        # 核对 key、key.status 满足 draining_persists_blocks_auth_and_retry_refunds_once 的预期契约
        assert key is not None and key.status == "revoked"
        cycle = await session.get(QuotaCycle, 1)
        assert cycle is not None and cycle.status == "closed" and cycle.completed_at is not None
        # 核对 parent、parent.available_quota_eq、Decimal 满足 draining_persists_blocks_auth_and_retry_refunds_once 的预期契约
        assert parent is not None and parent.available_quota_eq == Decimal(3)
        # 核对 transactions[索引].quota_eq_amount、len、transactions、Decimal 满足 draining_persists_blocks_auth_and_retry_refun…
        assert len(transactions) == 1 and transactions[0].quota_eq_amount == Decimal(3)


@pytest.mark.asyncio
async def test_failed_drain_commit_rolls_back(
    key_db: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Never claim a durable drain if committing its state failed."""
    # A flush followed by a commit failure models an actual written but uncommitted status.
    await add_attempt(key_db, "dispatching")
    # 把资源使用限定在 key_db() 内，退出时交还上下文管理器收尾
    async with key_db() as session:

        async def fail_commit() -> None:
            """Fail after issuing the status UPDATE."""
            # Flush is deliberately real so rollback must undo the database write.
            await session.flush()
            # 终止 fail_commit 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("commit failed")

        # 为 failed_drain_commit_rolls_back 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(session, "commit", fail_commit)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 failed_drain_commit_rolls_back 通过
        with pytest.raises(RuntimeError, match="commit failed"):
            # 等待 api.revoke_access_key 完成 test_failed_drain_commit_rolls_back 此阶段的边界操作
            await api.revoke_access_key(1, request(), {}, None, session, user("enterprise_owner"))
        # 核对 session.in_transaction 满足 failed_drain_commit_rolls_back 的预期契约
        assert not session.in_transaction()
    # The route failure must restore active rather than leaving an acknowledged partial transition.
    async with key_db() as session:
        # 为 failed_drain_commit_rolls_back 准备 key 场景数据
        key = await session.get(AccessKey, 1)
        # 核对 key、key.status 满足 failed_drain_commit_rolls_back 的预期契约
        assert key is not None and key.status == "active"


@pytest.mark.asyncio
async def test_employee_key_subjects_follow_visible_rows(key_db: async_sessionmaker[AsyncSession]) -> None:
    """Employees receive names for their own key subjects without directory access."""
    # Include own project keys, a peer's key, and a malformed cross-tenant reference to prove isolation.
    async with key_db() as session:
        # 调用 session.add_all 完成 test_employee_key_subjects_follow_visible_rows 此阶段的边界操作
        session.add_all(
            [
                Project(id=4, enterprise_id=7, code="owned", name="Own project", project_manager_id=9),
                Department(id=8, enterprise_id=8, code="foreign", name="Foreign secret"),
                AccessKey(
                    id=2,
                    enterprise_id=7,
                    owner_user_id=9,
                    issuer_user_id=9,
                    name="project",
                    scope_type="project",
                    project_id=4,
                    project_department_allocation_id=1,
                    status="pending_claim",
                ),
                AccessKey(
                    id=3,
                    enterprise_id=7,
                    owner_user_id=10,
                    issuer_user_id=9,
                    name="peer",
                    scope_type="department",
                    department_id=3,
                    status="pending_claim",
                ),
                AccessKey(
                    id=4,
                    enterprise_id=7,
                    owner_user_id=9,
                    issuer_user_id=9,
                    name="missing",
                    scope_type="department",
                    department_id=8,
                    status="pending_claim",
                ),
                AccessKeyIssuance(
                    id=2,
                    enterprise_id=7,
                    access_key_id=2,
                    owner_user_id=9,
                    authorized_by_user_id=9,
                    source_quota_account_id=1,
                    key_quota_account_id=4,
                    allocated_quota_eq=Decimal(1),
                    allocation_transaction_id=998,
                    status="pending",
                    created_at=NOW,
                    claim_expires_at=NOW + timedelta(days=1),
                ),
            ]
        )
        # 提交事务，使本次数据库变更生效
        await session.commit()
    # The read API enforces ownership before deriving any subject names.
    async with key_db() as session:
        # 保留 response 的实际执行结果，供 employee_key_subjects_follow_visible_rows 核对行为
        response = await api.list_access_keys(request(), None, 1, 20, session, user("employee"))
        # 为 employee_key_subjects_follow_visible_rows 准备 items 场景数据
        items = json.loads(response.body)["data"]["items"]
        # 核对 row、items 满足 employee_key_subjects_follow_visible_rows 的预期契约
        assert {row["id"]: row["subject_name"] for row in items} == {1: "Engineering", 2: "Own project", 4: None}
        # 核对 all、row、items 满足 employee_key_subjects_follow_visible_rows 的预期契约
        assert all("key_hash" not in row and "pepper_key_id" not in row for row in items)
        # Pending issuance metadata uses its visible key set, including project subjects.
        pending = await api.list_access_key_issuances(
            request(), None, None, "pending", 1, 20, session, user("employee")
        )
        # 为 employee_key_subjects_follow_visible_rows 准备 items 场景数据
        items = json.loads(pending.body)["data"]["items"]
        # 核对 len、items 满足 employee_key_subjects_follow_visible_rows 的预期契约
        assert len(items) == 1 and items[0]["subject_name"] == "Own project"


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["business", "runtime"])
async def test_other_revoke_failures_roll_back(
    key_db: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    """A failure after marking revoking cannot gain the special drain commit behavior."""

    # Force a failure at the refund boundary, after the service mutated the key status.
    async def fail_refund(self: AccessKeyLifecycleService, *args: Any, **kwargs: Any) -> None:
        """Fail without producing any refund facts."""
        # Match even the public drain code to prove that only the typed outcome permits a commit.
        if failure == "business":
            # 终止 fail_refund 此条失败路径，将异常交给调用方决定后续处理
            raise GovernanceError("access_key_revocation_draining", "unrelated failure")
        # 终止 fail_refund 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("refund failure")

    # 为 other_revoke_failures_roll_back 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(AccessKeyLifecycleService, "_return_key_account", fail_refund)
    # 把资源使用限定在 key_db() 内，退出时交还上下文管理器收尾
    async with key_db() as session:
        # 依据 failure 区分处理路径，保证 test_other_revoke_failures_roll_back 只执行适用分支
        if failure == "runtime":
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 other_revoke_failures_roll_back 通过
            with pytest.raises(RuntimeError, match="refund failure"):
                # 等待 api.revoke_access_key 完成 test_other_revoke_failures_roll_back 此阶段的边界操作
                await api.revoke_access_key(1, request(), {}, None, session, user("enterprise_owner"))
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对 Await.status_code、api.revoke_access_key、session、request、user 满足 other_revoke_failures_roll_back 的预期契约
            assert (
                await api.revoke_access_key(1, request(), {}, None, session, user("enterprise_owner"))
            ).status_code == 409
        # The route itself must close failed transactions, not rely on eventual session teardown.
        assert not session.in_transaction()
    # 把资源使用限定在 key_db() 内，退出时交还上下文管理器收尾
    async with key_db() as session:
        # 为 other_revoke_failures_roll_back 准备 key 场景数据
        key = await session.get(AccessKey, 1)
        # 核对 key、key.status 满足 other_revoke_failures_roll_back 的预期契约
        assert key is not None and key.status == "active"
        # 核对 Await.all、session.scalars、select、QuotaTransaction 满足 other_revoke_failures_roll_back 的预期契约
        assert not (await session.scalars(select(QuotaTransaction))).all()


@pytest.mark.asyncio
@pytest.mark.parametrize("stage", ["estimated", "pending", "processing", "retry", "permanent"])
async def test_zero_reserved_amount_does_not_clear_unresolved_key_liability(key_db, stage):
    """Refunds wait for settlement or confirmation even when the active reservation is zero."""
    await add_attempt(key_db, "partial")
    async with key_db.begin() as session:
        attempt = await session.get(ProviderAttempt, 1)
        attempt.settlement_status = "completed" if stage == "estimated" else stage
        attempt.reconciliation_required = stage == "estimated"
        attempt.usage_quality = "estimated" if stage == "estimated" else "exact"
        balance = await session.get(QuotaBalanceProjection, 2)
        balance.reserved_quota_eq = Decimal(0)
        balance.debited_quota_eq = Decimal(2)
    async with key_db() as session:
        response = await api.revoke_access_key(1, request(), {}, None, session, user("enterprise_owner"))
        assert response.status_code == 409
        assert json.loads(response.body)["data"]["error_code"] == "access_key_revocation_draining"
    async with key_db.begin() as session:
        assert (await session.get(AccessKey, 1)).status == "revoking"
        assert (await session.get(QuotaCycle, 1)).status == "active"
        assert not (await session.scalars(select(QuotaTransaction))).all()
        attempt = await session.get(ProviderAttempt, 1)
        attempt.settlement_status = "completed"
        attempt.reconciliation_required = False
        attempt.usage_quality = "exact"
    async with key_db() as session:
        assert (
            await api.revoke_access_key(1, request(), {}, None, session, user("enterprise_owner"))
        ).status_code == 200
        assert (await session.get(QuotaCycle, 1)).status == "closed"
        [refund] = (await session.scalars(select(QuotaTransaction))).all()
        assert refund.quota_eq_amount == Decimal(3)
