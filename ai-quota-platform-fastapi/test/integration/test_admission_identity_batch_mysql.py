"""Admission credential selectors preserve live scalar identities without reading secrets."""

# 装配 AsyncIterator 依赖，使 test_admission_identity_batch_mysql 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 Any 依赖，使 test_admission_identity_batch_mysql 使用标准接口完成其职责
from typing import Any

# 装配 pytest 依赖，使 test_admission_identity_batch_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

# 复用真实实现 app.domains.accounting.response_affinity，避免在本模块复制其规则
from app.domains.accounting.response_affinity import credential_identities, credential_identity

# 复用真实实现 app.domains.credentials.contracts，避免在本模块复制其规则
from app.domains.credentials.contracts import HMACSHA256Fingerprinter

# 复用真实实现 app.domains.credentials.fakes，避免在本模块复制其规则
from app.domains.credentials.fakes import FakeKeyProvider

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import provider_credentials

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider, ProviderAccount

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import account_schema as account_schema

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import clone


# 为 admission_identity_batch_mysql 准备 pytestmark 场景数据
pytestmark = [pytest.mark.integration, pytest.mark.asyncio]
# 声明类型别名 IdentityCase，统一相关类型约束
type IdentityCase = tuple[AsyncEngine, async_sessionmaker[AsyncSession], list[ProviderAccount]]


@pytest.fixture
async def identity_case(account_schema: str, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[IdentityCase]:
    """Create real encrypted records in two scopes; only the wrapping key provider is fake."""
    # Keep SQL constraints and vault writes real while avoiding external key-service dependencies.
    engine = _account_engine(account_schema)
    # 为 identity_case 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 identity_case 准备 keys 场景数据
    keys = FakeKeyProvider({"test": bytes(range(32))}, active_key_id="test")
    # 为 identity_case 准备 fingerprints 场景数据
    fingerprints = HMACSHA256Fingerprinter({"test": bytes(range(32, 64))}, active_key_id="test")
    # 为 identity_case 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(provider_credentials, "_credential_key_provider", lambda: keys)
    # 为 identity_case 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(provider_credentials, "_fingerprint_keyring", lambda: fingerprints)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 通过 db.add 维护 identity_case 的阶段集合，使后续成员处理基于最新状态
            db.add(Enterprise(id=99031, code="identity-other", name="Identity other"))
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 为 identity_case 准备 other 场景数据
            other = clone(await db.get(Provider, 1001), enterprise_id=99031, scope_key="enterprise:99031")
            # 通过 db.add 维护 identity_case 的阶段集合，使后续成员处理基于最新状态
            db.add(other)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 为 identity_case 准备 identifiers 场景数据
            identifiers: list[int] = []
            # 逐轮处理 other.id，使 identity_case 按声明的范围推进
            for tenant, provider, label in ((1, 1001, "shared"), (1, 1001, "independent"), (99031, other.id, "other")):
                # 通过 identifiers.append 维护 identity_case 的阶段集合，使后续成员处理基于最新状态
                identifiers.append(
                    await provider_credentials.create_api_key_credential(
                        db,
                        enterprise_id=tenant,
                        provider_id=provider,
                        label=label,
                        secret=f"synthetic-identity-{label}-never-an-upstream-credential",
                    )
                )

        # These transient account selectors deliberately include invalid combinations impossible to save.
        # The read boundary must remain fail closed even if handed stale or adversarial selector evidence.
        def account(index: int, scope: str, credential: int | None, scheme: str = "api_key") -> ProviderAccount:
            """Build an unsaved selector so invalid input can exercise the read boundary."""
            # 将 ProviderAccount、index、scope、credential、scheme 交还调用方，作为 account 的处理结果
            return ProviderAccount(
                id=index,
                enterprise_id=int(scope.split(":")[1]),
                scope_key=scope,
                credential_id=credential,
                auth_scheme=scheme,
            )

        # 按此处筛选与映射规则准备 accounts，限定后续处理的数据范围
        accounts = [account(index, "enterprise:1", identifiers[0]) for index in range(1, 11)]
        # 推进 accounts 的累计状态，让后续判定包含本轮处理结果
        accounts += [
            account(11, "enterprise:1", identifiers[1]),
            account(12, "enterprise:99031", identifiers[2]),
            account(13, "enterprise:99031", identifiers[0]),
            account(14, "enterprise:1", identifiers[2]),
            account(15, "enterprise:1", 99999999),
            account(16, "enterprise:1", None),
            account(17, "enterprise:1", identifiers[0], "unsupported"),
            account(18, "enterprise:1", None, "none"),
        ]
        # 向调用方逐项交付 (engine, sessions, accounts)
        yield engine, sessions, accounts
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 identity_case 结束后继续占用该资源
        await engine.dispose()


async def test_batch_matches_scalar_across_scopes_with_one_selector_only_query(identity_case: IdentityCase) -> None:
    """Batching preserves every scalar result using one query containing no secret fields."""
    # 为 batch_matches_scalar_across_scopes_with_one_selector_only_query 准备 (engine, sessions, accounts) 场景数据
    engine, sessions, accounts = identity_case
    # 为 batch_matches_scalar_across_scopes_with_one_selector_only_query 准备 statements 场景数据
    statements: list[str] = []

    def record(conn: Any, cursor: Any, statement: str, parameters: Any, context: Any, executemany: bool) -> None:
        """Observe statement shape only; never retain parameter values."""
        # 通过 statements.append 维护 record 的阶段集合，使后续成员处理基于最新状态
        statements.append(statement)

    # 调用 event.listen 完成 test_batch_matches_scalar_across_scopes_with_one_selector_only_query 此阶段的边界操作
    event.listen(engine.sync_engine, "before_cursor_execute", record)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # Count only batch reads, then compare against the independent live scalar implementation.
            frozen = await credential_identities(db, accounts)
            # 核对 len、statements 满足 batch_matches_scalar_across_scopes_with_one_selector_only_query 的预期契约
            assert len(statements) == 1
            # 为 batch_matches_scalar_across_scopes_with_one_selector_only_query 准备 projection 场景数据
            projection = statements[0].replace("\n", " ").split(" FROM ")[0]
            # 核对 projection 满足 batch_matches_scalar_across_scopes_with_one_selector_only_query 的预期契约
            assert "*" not in projection
            # 逐轮处理 此处限定的输入，使 test_batch_matches_scalar_across_scopes_with_one_selector_only_query 按声明的范围推进
            for forbidden in (
                "ciphertext",
                "nonce",
                "wrapped_dek",
                "secret_fingerprint",
                "secret_value",
                "envelope_payload",
            ):
                # 核对 forbidden、projection.lower 满足 batch_matches_scalar_across_scopes_with_one_selector_only_query 的预期契约
                assert forbidden not in projection.lower()
            assert projection.count(",") == 5  # scope + provider id/root id + three version selectors only.
            # 按此处筛选与映射规则准备 expected，限定后续处理的数据范围
            expected = {account.id: await credential_identity(db, account) for account in accounts}
            # 核对 frozen、expected 满足 batch_matches_scalar_across_scopes_with_one_selector_only_query 的预期契约
            assert frozen == expected
            # 核对 frozen、all、index、range 满足 batch_matches_scalar_across_scopes_with_one_selector_only_query 的预期契约
            assert frozen[1] and all(frozen[index] == frozen[1] for index in range(1, 11))
            # 核对 len、frozen 满足 batch_matches_scalar_across_scopes_with_one_selector_only_query 的预期契约
            assert len({frozen[1], frozen[11], frozen[12]}) == 3
            # 核对 all、index、frozen、range 满足 batch_matches_scalar_across_scopes_with_one_selector_only_query 的预期契约
            assert all(frozen[index] is None for index in range(13, 18))
            # 核对 frozen 满足 batch_matches_scalar_across_scopes_with_one_selector_only_query 的预期契约
            assert frozen[18] == "none"
            # Selectors without usable credentials must short-circuit without any database access.
            statements.clear()
            # 核对 credential_identities、db 满足 batch_matches_scalar_across_scopes_with_one_selector_only_query 的预期契约
            assert await credential_identities(db, []) == {}
            # 核对 credential_identities、db、accounts 满足 batch_matches_scalar_across_scopes_with_one_selector_only_query 的…
            assert await credential_identities(db, accounts[15:]) == {16: None, 17: None, 18: "none"}
            # 核对 statements 满足 batch_matches_scalar_across_scopes_with_one_selector_only_query 的预期契约
            assert statements == []
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 通过 event.remove 维护 test_batch_matches_scalar_across_scopes_with_one_selector_only_query 的阶段集合，使后续成员处理基于最新状态
        event.remove(engine.sync_engine, "before_cursor_execute", record)


async def test_rotation_changes_live_identity_without_mutating_admission_snapshot(identity_case: IdentityCase) -> None:
    """Real vault rotation invalidates live selectors but cannot rewrite an earlier frozen mapping."""
    # 为 rotation_changes_live_identity_without_mutating_admission_snapshot 准备 (_, sessions, accounts) 场景数据
    _, sessions, accounts = identity_case
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as db:
        # 为 rotation_changes_live_identity_without_mutating_admission_snapshot 准备 frozen 场景数据
        frozen = await credential_identities(db, accounts)
    # 为 rotation_changes_live_identity_without_mutating_admission_snapshot 准备 before 场景数据
    before = dict(frozen)
    # Use the real encrypted-vault rotation transaction, not a manually incremented identity version.
    async with sessions.begin() as db:
        # 等待 provider_credentials.rotate_api_key_secret 完成 test_rotation_changes_live_identity_without_mutating_admissi…
        await provider_credentials.rotate_api_key_secret(db, account=accounts[0], secret="synthetic-rotated-identity")
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as db:
        # 为 rotation_changes_live_identity_without_mutating_admission_snapshot 准备 live 场景数据
        live = await credential_identity(db, accounts[0])
        # 为 rotation_changes_live_identity_without_mutating_admission_snapshot 准备 refreshed 场景数据
        refreshed = await credential_identities(db, accounts)
        # 核对 live、frozen 满足 rotation_changes_live_identity_without_mutating_admission_snapshot 的预期契约
        assert live and live != frozen[1]
        # 核对 all、live、index、refreshed、range 满足 rotation_changes_live_identity_without_mutating_admission_snapshot 的预期契约
        assert all(refreshed[index] == live for index in range(1, 11))
        # 核对 refreshed、frozen 满足 rotation_changes_live_identity_without_mutating_admission_snapshot 的预期契约
        assert refreshed[11] == frozen[11]
        # 核对 refreshed、frozen 满足 rotation_changes_live_identity_without_mutating_admission_snapshot 的预期契约
        assert refreshed[12] == frozen[12]
        # 核对 all、index、refreshed、frozen、range 满足 rotation_changes_live_identity_without_mutating_admission_snapshot 的预期…
        assert all(refreshed[index] == frozen[index] for index in range(13, 19))
        # 核对 frozen、before 满足 rotation_changes_live_identity_without_mutating_admission_snapshot 的预期契约
        assert frozen == before
