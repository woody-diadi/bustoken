"""Application tests for the generic Accounting CredentialVault."""

# 模块说明：实现 test_credential_vault 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 test_credential_vault 使用标准接口完成其职责
import asyncio

# 装配 replace 依赖，使 test_credential_vault 使用标准接口完成其职责
from dataclasses import replace

# 装配 datetime 依赖，使 test_credential_vault 使用标准接口完成其职责
from datetime import datetime

# 装配 logging 依赖，使 test_credential_vault 使用标准接口完成其职责
import logging

# 装配 AsyncMock, Mock 依赖，使 test_credential_vault 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 装配 pytest 依赖，使 test_credential_vault 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects import mysql

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用真实实现 app.domains.credentials.contracts，避免在本模块复制其规则
from app.domains.credentials.contracts import (
    CredentialKeyUnavailableError,
    CredentialNotFoundError,
    CredentialPolicyError,
    CredentialScope,
    CredentialSecretBinding,
    CredentialSecretMutationResult,
    CredentialSecretReference,
    CredentialStateError,
    CredentialUnreadableError,
    CredentialVersionConflictError,
    FingerprintKeyUnavailableError,
    HMACSHA256Fingerprinter,
    SecretLease,
)

# 复用真实实现 app.domains.credentials.fakes，避免在本模块复制其规则
from app.domains.credentials.fakes import (
    FakeKeyProvider,
    InMemoryCredentialRepository,
)

# 复用真实实现 app.domains.credentials.repository，避免在本模块复制其规则
from app.domains.credentials.repository import SqlAlchemyCredentialRepository

# 复用真实实现 app.domains.credentials.vault，避免在本模块复制其规则
from app.domains.credentials.vault import CredentialVault


# 调用 bytes 获取 OLD_KEK，供后续业务分支继续处理。
OLD_KEK = bytes(range(32))
# 调用 bytes 获取 NEW_KEK，供后续业务分支继续处理。
NEW_KEK = bytes(range(32, 64))
# 调用 bytes 获取 FINGERPRINT_KEY，供后续业务分支继续处理。
FINGERPRINT_KEY = bytes(range(64, 96))
# 调用 bytes 获取 NEW_FINGERPRINT_KEY，供后续业务分支继续处理。
NEW_FINGERPRINT_KEY = bytes(range(96, 128))
# 准备 FINGERPRINT_KEY_ID，作为当前流程的中间状态或输出数据。
FINGERPRINT_KEY_ID = "fingerprint-v1"
# 调用 getLogger 获取 LOGGER，供后续业务分支继续处理。
LOGGER = logging.getLogger(__name__)


# 业务意图：为测试场景构造 方法 fingerprinter 所需的输入、状态或替身。
def fingerprinter(
    *,
    keys: dict[str, bytes] | None = None,
    active: str = FINGERPRINT_KEY_ID,
) -> HMACSHA256Fingerprinter:
    """为测试场景构造 方法 fingerprinter 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return HMACSHA256Fingerprinter(
        keys or {FINGERPRINT_KEY_ID: FINGERPRINT_KEY},
        active_key_id=active,
    )


# 业务意图：为测试场景构造 方法 provider 所需的输入、状态或替身。
def provider(
    *,
    keys: dict[str, bytes] | None = None,
    active: str = "old",
    decrypt_only: set[str] | None = None,
    fail_operations: set[str] | None = None,
) -> FakeKeyProvider:
    """为测试场景构造 方法 provider 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return FakeKeyProvider(
        keys or {"old": OLD_KEK},
        active_key_id=active,
        decrypt_only_key_ids=decrypt_only or set(),
        fail_operations=fail_operations or set(),
    )


# 业务意图：为测试场景构造 方法 reference 所需的输入、状态或替身。
def reference(
    *,
    scope: CredentialScope,
    credential_id: int,
    credential_type: str = "provider_api_key",
    purpose: str = "api_key",
) -> CredentialSecretReference:
    """为测试场景构造 方法 reference 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return CredentialSecretReference(
        scope=scope,
        credential_id=credential_id,
        binding=CredentialSecretBinding(
            credential_type=credential_type,
            purpose=purpose,
        ),
    )


# 业务意图：为测试场景构造 方法 provision_provider_api_key 所需的输入、状态或替身。
async def provision_provider_api_key(
    repository: InMemoryCredentialRepository,
    key_provider: FakeKeyProvider,
    *,
    scope: CredentialScope | None = None,
    secret: str = "provider-secret-value",
) -> tuple[CredentialVault, CredentialSecretReference]:
    """为测试场景构造 方法 provision_provider_api_key 所需的输入、状态或替身。"""
    # 准备 selected_scope，作为当前流程的中间状态或输出数据。
    selected_scope = scope or CredentialScope.enterprise(7)
    # 调用 CredentialVault 获取 vault，供后续业务分支继续处理。
    vault = CredentialVault(repository, key_provider, fingerprinter())
    # 调用 create_credential 获取 created，供后续业务分支继续处理。
    created = await vault.create_credential(
        scope=selected_scope,
        domain="provider",
        label="provider-account",
    )
    # 调用 reference 获取 secret_reference，供后续业务分支继续处理。
    secret_reference = reference(
        scope=selected_scope,
        credential_id=created.credential.id,
    )
    # 调用 activate_secret_version 获取 activated，供后续业务分支继续处理。
    activated = await vault.activate_secret_version(
        secret_reference,
        secret,
        expected_version=None,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert activated.envelope_version == 1
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return vault, secret_reference


# 业务意图：验证 方法 test_create_activate_and_read_enterprise_and_system_credentials 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_create_activate_and_read_enterprise_and_system_credentials():
    """验证 方法 test_create_activate_and_read_enterprise_and_system_credentials 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 InMemoryCredentialRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemoryCredentialRepository()
    # 调用 provider 获取 key_provider，供后续业务分支继续处理。
    key_provider = provider()
    # 调用 provision_provider_api_key 获取 (vault, secret_reference)，供后续业务分支继续处理。
    vault, secret_reference = await provision_provider_api_key(
        repository,
        key_provider,
    )

    # 调用 get_envelope 获取 persisted，供后续业务分支继续处理。
    persisted = await repository.get_envelope(secret_reference)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert persisted is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert persisted.migrated_from == "native_v2"
    assert persisted.migration_batch_id is None
    assert persisted.envelope.ciphertext != b"provider-secret-value"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert b"provider-secret-value" not in persisted.envelope.ciphertext
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(persisted.envelope.aad_digest) == 32
    # 保证内部不变量成立，避免无效状态继续传播。
    assert persisted.fingerprint_key_id == FINGERPRINT_KEY_ID
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(persisted.secret_fingerprint) == 32
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "provider-secret-value" not in repr(persisted)

    # 调用 read_secret 获取 read，供后续业务分支继续处理。
    read = await vault.read_secret(secret_reference, expected_version=1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "provider-secret-value" not in repr(read)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with read:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert read.secret.reveal_text() == "provider-secret-value"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert read.secret.closed is True
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError, match="lease is closed"):
        # 调用 reveal_bytes 完成当前阶段的外部交互或状态处理。
        read.secret.reveal_bytes()

    # 调用 system 获取 system_scope，供后续业务分支继续处理。
    system_scope = CredentialScope.system()
    # 调用 CredentialVault 获取 system_vault，供后续业务分支继续处理。
    system_vault = CredentialVault(repository, key_provider, fingerprinter())
    # 调用 create_credential 获取 system_root，供后续业务分支继续处理。
    system_root = await system_vault.create_credential(
        scope=system_scope,
        domain="notification",
        label="platform-smtp",
    )
    # 调用 reference 获取 system_reference，供后续业务分支继续处理。
    system_reference = reference(
        scope=system_scope,
        credential_id=system_root.credential.id,
        credential_type="notification",
        purpose="smtp_password",
    )
    # 调用 activate_secret_version 完成当前阶段的外部交互或状态处理。
    await system_vault.activate_secret_version(
        system_reference,
        "system-smtp-password",
        expected_version=None,
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with await system_vault.read_secret(system_reference) as system_read:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert system_read.secret.reveal_text() == "system-smtp-password"


# 业务意图：验证 方法 test_cross_scope_type_and_purpose_access_fail_closed 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_cross_scope_type_and_purpose_access_fail_closed():
    """验证 方法 test_cross_scope_type_and_purpose_access_fail_closed 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 InMemoryCredentialRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemoryCredentialRepository()
    # 调用 provision_provider_api_key 获取 (vault, secret_reference)，供后续业务分支继续处理。
    vault, secret_reference = await provision_provider_api_key(
        repository,
        provider(),
    )

    # 调用 reference 获取 cross_enterprise，供后续业务分支继续处理。
    cross_enterprise = reference(
        scope=CredentialScope.enterprise(8),
        credential_id=secret_reference.credential_id,
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialNotFoundError) as enterprise_error:
        # 调用 read_secret 完成当前阶段的外部交互或状态处理。
        await vault.read_secret(cross_enterprise)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert str(enterprise_error.value) == "credential_not_found"

    # 调用 reference 获取 cross_system，供后续业务分支继续处理。
    cross_system = reference(
        scope=CredentialScope.system(),
        credential_id=secret_reference.credential_id,
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialNotFoundError):
        # 调用 read_secret 完成当前阶段的外部交互或状态处理。
        await vault.read_secret(cross_system)

    # 调用 create_credential 获取 notification，供后续业务分支继续处理。
    notification = await vault.create_credential(
        scope=secret_reference.scope,
        domain="notification",
        label="notification-purpose-test",
    )
    # 调用 reference 获取 different_valid_purpose，供后续业务分支继续处理。
    different_valid_purpose = reference(
        scope=secret_reference.scope,
        credential_id=notification.credential.id,
        credential_type="notification",
        purpose="webhook_secret",
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialNotFoundError) as purpose_error:
        # 调用 read_secret 完成当前阶段的外部交互或状态处理。
        await vault.read_secret(different_valid_purpose)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert purpose_error.value.audit.code == "credential_secret_not_found"

    # 调用 reference 获取 mismatched_type，供后续业务分支继续处理。
    mismatched_type = reference(
        scope=secret_reference.scope,
        credential_id=secret_reference.credential_id,
        credential_type="notification",
        purpose="api_key",
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialPolicyError) as type_error:
        # 调用 read_secret 完成当前阶段的外部交互或状态处理。
        await vault.read_secret(mismatched_type)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert type_error.value.audit.code == "credential_binding_not_allowed"


# 业务意图：验证 方法 test_ciphertext_and_aad_tampering_fail_without_secret_logging 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_ciphertext_and_aad_tampering_fail_without_secret_logging(caplog):
    """验证 方法 test_ciphertext_and_aad_tampering_fail_without_secret_logging 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 secret，作为当前流程的中间状态或输出数据。
    secret = "do-not-leak-this-token"
    # 调用 InMemoryCredentialRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemoryCredentialRepository()
    # 调用 provision_provider_api_key 获取 (vault, secret_reference)，供后续业务分支继续处理。
    vault, secret_reference = await provision_provider_api_key(
        repository,
        provider(),
        secret=secret,
    )
    # 调用 get_envelope 获取 persisted，供后续业务分支继续处理。
    persisted = await repository.get_envelope(secret_reference)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert persisted is not None
    # 调用 bytearray 获取 corrupted，供后续业务分支继续处理。
    corrupted = bytearray(persisted.envelope.ciphertext)
    # 准备 corrupted[0]，作为当前流程的中间状态或输出数据。
    corrupted[0] ^= 1
    # 调用 replace_persisted_envelope_for_test 完成当前阶段的外部交互或状态处理。
    await repository.replace_persisted_envelope_for_test(
        secret_reference,
        replace(persisted.envelope, ciphertext=bytes(corrupted)),
    )

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with caplog.at_level(logging.ERROR):
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(CredentialUnreadableError) as error:
            # 调用 read_secret 完成当前阶段的外部交互或状态处理。
            await vault.read_secret(secret_reference)
        # 调用 error 完成当前阶段的外部交互或状态处理。
        LOGGER.error("credential read rejected: %r audit=%r", error.value, error.value.audit)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.audit.code == "credential_secret_unreadable"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert secret not in str(error.value)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert secret not in repr(error.value)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert secret not in caplog.text

    # 调用 InMemoryCredentialRepository 获取 fresh_repository，供后续业务分支继续处理。
    fresh_repository = InMemoryCredentialRepository()
    # 调用 provision_provider_api_key 获取 (fresh_vault, fresh_reference)，供后续业务分支继续处理。
    fresh_vault, fresh_reference = await provision_provider_api_key(
        fresh_repository,
        provider(),
        secret=secret,
    )
    # 调用 get_envelope 获取 fresh，供后续业务分支继续处理。
    fresh = await fresh_repository.get_envelope(fresh_reference)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert fresh is not None
    # 调用 bytearray 获取 changed_digest，供后续业务分支继续处理。
    changed_digest = bytearray(fresh.envelope.aad_digest)
    # 准备 changed_digest[-1]，作为当前流程的中间状态或输出数据。
    changed_digest[-1] ^= 1
    # 调用 replace_persisted_envelope_for_test 完成当前阶段的外部交互或状态处理。
    await fresh_repository.replace_persisted_envelope_for_test(
        fresh_reference,
        replace(fresh.envelope, aad_digest=bytes(changed_digest)),
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialUnreadableError):
        # 调用 read_secret 完成当前阶段的外部交互或状态处理。
        await fresh_vault.read_secret(fresh_reference)


# 业务意图：验证 方法 test_concurrent_activation_uses_envelope_version_cas 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_concurrent_activation_uses_envelope_version_cas():
    """验证 方法 test_concurrent_activation_uses_envelope_version_cas 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 InMemoryCredentialRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemoryCredentialRepository()
    # 调用 provision_provider_api_key 获取 (vault, secret_reference)，供后续业务分支继续处理。
    vault, secret_reference = await provision_provider_api_key(
        repository,
        provider(),
        secret="initial-secret",
    )

    # 准备 first_secret，作为当前流程的中间状态或输出数据。
    first_secret = "concurrent-winner-a"
    # 准备 second_secret，作为当前流程的中间状态或输出数据。
    second_secret = "concurrent-winner-b"
    # 调用 gather 获取 outcomes，供后续业务分支继续处理。
    outcomes = await asyncio.gather(
        vault.activate_secret_version(
            secret_reference,
            first_secret,
            expected_version=1,
        ),
        vault.activate_secret_version(
            secret_reference,
            second_secret,
            expected_version=1,
        ),
        return_exceptions=True,
    )
    # 准备 successes，作为当前流程的中间状态或输出数据。
    successes = [outcome for outcome in outcomes if isinstance(outcome, CredentialSecretMutationResult)]
    # 准备 conflicts，作为当前流程的中间状态或输出数据。
    conflicts = [outcome for outcome in outcomes if isinstance(outcome, CredentialVersionConflictError)]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(successes) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(conflicts) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert successes[0].envelope_version == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert conflicts[0].audit.code == "credential_secret_version_conflict"

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with await vault.read_secret(
        secret_reference,
        expected_version=2,
    ) as read:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert read.secret.reveal_text() in {first_secret, second_secret}


# 业务意图：验证 方法 test_key_provider_unavailable_blocks_reads_and_writes 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_key_provider_unavailable_blocks_reads_and_writes():
    """验证 方法 test_key_provider_unavailable_blocks_reads_and_writes 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 InMemoryCredentialRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemoryCredentialRepository()
    # 调用 provision_provider_api_key 获取 (_, secret_reference)，供后续业务分支继续处理。
    _, secret_reference = await provision_provider_api_key(
        repository,
        provider(),
    )
    # 调用 provider 获取 unavailable，供后续业务分支继续处理。
    unavailable = provider(fail_operations={"unwrap", "health"})
    # 调用 CredentialVault 获取 vault，供后续业务分支继续处理。
    vault = CredentialVault(repository, unavailable, fingerprinter())

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialKeyUnavailableError) as read_error:
        # 调用 read_secret 完成当前阶段的外部交互或状态处理。
        await vault.read_secret(secret_reference)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert read_error.value.audit.code == "credential_key_provider_unavailable"

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialKeyUnavailableError) as write_error:
        # 调用 activate_secret_version 完成当前阶段的外部交互或状态处理。
        await vault.activate_secret_version(
            secret_reference,
            "replacement-must-not-persist",
            expected_version=1,
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert write_error.value.audit.code == "credential_key_provider_unavailable"
    # 调用 get_envelope 获取 persisted，供后续业务分支继续处理。
    persisted = await repository.get_envelope(secret_reference)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert persisted is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert persisted.version == 1


# 业务意图：验证 方法 test_fingerprint_key_version_is_exact_and_rotates_on_next_activation 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_fingerprint_key_version_is_exact_and_rotates_on_next_activation():
    """验证 方法 test_fingerprint_key_version_is_exact_and_rotates_on_next_activation 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 InMemoryCredentialRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemoryCredentialRepository()
    # 调用 provider 获取 key_provider，供后续业务分支继续处理。
    key_provider = provider()
    # 调用 provision_provider_api_key 获取 (_, secret_reference)，供后续业务分支继续处理。
    _, secret_reference = await provision_provider_api_key(
        repository,
        key_provider,
        secret="fingerprint-versioned-secret",
    )
    # 调用 get_envelope 获取 old_record，供后续业务分支继续处理。
    old_record = await repository.get_envelope(secret_reference)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert old_record is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert old_record.fingerprint_key_id == "fingerprint-v1"

    # 调用 fingerprinter 获取 rotated_fingerprinter，供后续业务分支继续处理。
    rotated_fingerprinter = fingerprinter(
        keys={
            "fingerprint-v1": FINGERPRINT_KEY,
            "fingerprint-v2": NEW_FINGERPRINT_KEY,
        },
        active="fingerprint-v2",
    )
    # 调用 CredentialVault 获取 rotated_vault，供后续业务分支继续处理。
    rotated_vault = CredentialVault(
        repository,
        key_provider,
        rotated_fingerprinter,
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with await rotated_vault.read_secret(secret_reference) as old_read:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert old_read.secret.reveal_text() == "fingerprint-versioned-secret"

    # 调用 activate_secret_version 获取 activated，供后续业务分支继续处理。
    activated = await rotated_vault.activate_secret_version(
        secret_reference,
        "new-version-new-fingerprint-key",
        expected_version=1,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert activated.envelope_version == 2
    # 调用 get_envelope 获取 new_record，供后续业务分支继续处理。
    new_record = await repository.get_envelope(secret_reference)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert new_record is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert new_record.fingerprint_key_id == "fingerprint-v2"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert new_record.secret_fingerprint != old_record.secret_fingerprint

    # 调用 CredentialVault 获取 missing_persisted_fingerprint_key_vault，供后续业务分支继续处理。
    missing_persisted_fingerprint_key_vault = CredentialVault(
        repository,
        key_provider,
        fingerprinter(
            keys={"fingerprint-v1": FINGERPRINT_KEY},
            active="fingerprint-v1",
        ),
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialKeyUnavailableError) as unavailable:
        # 调用 read_secret 完成当前阶段的外部交互或状态处理。
        await missing_persisted_fingerprint_key_vault.read_secret(secret_reference)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert unavailable.value.audit.code == "credential_fingerprint_key_unavailable"


# 业务意图：验证 方法 test_rewrap_dry_run_cas_and_old_key_inventory 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_rewrap_dry_run_cas_and_old_key_inventory():
    """验证 方法 test_rewrap_dry_run_cas_and_old_key_inventory 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 InMemoryCredentialRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemoryCredentialRepository()
    # 调用 provision_provider_api_key 获取 (_, secret_reference)，供后续业务分支继续处理。
    _, secret_reference = await provision_provider_api_key(
        repository,
        provider(),
        secret="secret-survives-rewrap",
    )
    # 调用 get_envelope 获取 before，供后续业务分支继续处理。
    before = await repository.get_envelope(secret_reference)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert before is not None

    # 调用 provider 获取 rotated_provider，供后续业务分支继续处理。
    rotated_provider = provider(
        keys={"old": OLD_KEK, "new": NEW_KEK},
        active="new",
        decrypt_only={"old"},
    )
    # 调用 CredentialVault 获取 rotated_vault，供后续业务分支继续处理。
    rotated_vault = CredentialVault(
        repository,
        rotated_provider,
        fingerprinter(),
    )
    # 调用 rewrap_secret 获取 dry_run，供后续业务分支继续处理。
    dry_run = await rotated_vault.rewrap_secret(
        secret_reference,
        expected_version=1,
        dry_run=True,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert dry_run.audit.outcome == "planned"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert dry_run.key_id == "new"
    # 调用 get_envelope 获取 after_dry_run，供后续业务分支继续处理。
    after_dry_run = await repository.get_envelope(secret_reference)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert after_dry_run is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert after_dry_run.version == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert after_dry_run.envelope.key_id == "old"

    # 调用 rewrap_secret 获取 rewrapped，供后续业务分支继续处理。
    rewrapped = await rotated_vault.rewrap_secret(
        secret_reference,
        expected_version=1,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rewrapped.envelope_version == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rewrapped.key_id == "new"
    # 调用 get_envelope 获取 after，供后续业务分支继续处理。
    after = await repository.get_envelope(secret_reference)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert after is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert after.envelope.ciphertext == before.envelope.ciphertext
    # 保证内部不变量成立，避免无效状态继续传播。
    assert after.envelope.nonce == before.envelope.nonce
    # 保证内部不变量成立，避免无效状态继续传播。
    assert after.envelope.aad_digest == before.envelope.aad_digest
    # 保证内部不变量成立，避免无效状态继续传播。
    assert after.envelope.wrapped_dek != before.envelope.wrapped_dek

    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await rotated_vault.old_key_remaining(key_id="old")).remaining == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await rotated_vault.old_key_remaining(key_id="new")).remaining == 1
    # 调用 list_rewrap_candidates 获取 candidates，供后续业务分支继续处理。
    candidates = await rotated_vault.list_rewrap_candidates(key_id="new")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(candidates) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "ciphertext" not in repr(candidates[0])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "wrapped" not in repr(candidates[0])

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with await rotated_vault.read_secret(
        secret_reference,
        expected_version=2,
    ) as read:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert read.secret.reveal_text() == "secret-survives-rewrap"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialVersionConflictError):
        # 调用 rewrap_secret 完成当前阶段的外部交互或状态处理。
        await rotated_vault.rewrap_secret(
            secret_reference,
            expected_version=1,
        )


# 业务意图：验证 方法 test_disable_then_destroy_requires_root_version_cas 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_disable_then_destroy_requires_root_version_cas():
    """验证 方法 test_disable_then_destroy_requires_root_version_cas 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 InMemoryCredentialRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemoryCredentialRepository()
    # 调用 provision_provider_api_key 获取 (vault, secret_reference)，供后续业务分支继续处理。
    vault, secret_reference = await provision_provider_api_key(
        repository,
        provider(),
    )

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialStateError) as active_destroy:
        # 调用 destroy_credential 完成当前阶段的外部交互或状态处理。
        await vault.destroy_credential(
            scope=secret_reference.scope,
            credential_id=secret_reference.credential_id,
            expected_version=1,
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert active_destroy.value.audit.code == "credential_must_be_disabled_before_destroy"

    # 调用 disable_credential 获取 disabled，供后续业务分支继续处理。
    disabled = await vault.disable_credential(
        scope=secret_reference.scope,
        credential_id=secret_reference.credential_id,
        expected_version=1,
        reason_code="operator.request",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert disabled.credential.status == "disabled"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert disabled.credential.version == 2
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialStateError):
        # 调用 read_secret 完成当前阶段的外部交互或状态处理。
        await vault.read_secret(secret_reference)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialVersionConflictError):
        # 调用 destroy_credential 完成当前阶段的外部交互或状态处理。
        await vault.destroy_credential(
            scope=secret_reference.scope,
            credential_id=secret_reference.credential_id,
            expected_version=1,
        )
    # 调用 destroy_credential 获取 audit，供后续业务分支继续处理。
    audit = await vault.destroy_credential(
        scope=secret_reference.scope,
        credential_id=secret_reference.credential_id,
        expected_version=2,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert audit.code == "credential_destroyed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await repository.get_credential(
            scope=secret_reference.scope,
            credential_id=secret_reference.credential_id,
        )
        is None
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await repository.get_envelope(secret_reference) is None


# 业务意图：验证 方法 test_scope_policy_fingerprinter_and_fake_representations_are_secret_safe 覆盖的业务场景、约束条件和异常边界。
def test_scope_policy_fingerprinter_and_fake_representations_are_secret_safe():
    """验证 方法 test_scope_policy_fingerprinter_and_fake_representations_are_secret_safe 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError):
        # 调用 CredentialScope 完成当前阶段的外部交互或状态处理。
        CredentialScope(scope_key="enterprise:8", enterprise_id=7)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError):
        # 调用 CredentialScope 完成当前阶段的外部交互或状态处理。
        CredentialScope(scope_key="system", enterprise_id=7)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError):
        # 调用 HMACSHA256Fingerprinter 完成当前阶段的外部交互或状态处理。
        HMACSHA256Fingerprinter(
            {"fingerprint-v1": b"weak"},
            active_key_id="fingerprint-v1",
        )

    # 调用 fingerprinter 获取 fingerprint_service，供后续业务分支继续处理。
    fingerprint_service = fingerprinter()
    # 调用 fingerprint 获取 digest，供后续业务分支继续处理。
    digest = fingerprint_service.fingerprint(b"test-secret")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(digest) == 32
    # 保证内部不变量成立，避免无效状态继续传播。
    assert b"test-secret" not in digest
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "test-secret" not in repr(fingerprint_service)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="fingerprint key id"):
        # 调用 fingerprint 完成当前阶段的外部交互或状态处理。
        fingerprint_service.fingerprint(b"test-secret", key_id="")

    # 调用 provider 获取 key_provider，供后续业务分支继续处理。
    key_provider = provider()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "key_material=<redacted>" in repr(key_provider)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert str(OLD_KEK) not in repr(key_provider)

    # 调用 SecretLease 获取 binary_secret，供后续业务分支继续处理。
    binary_secret = SecretLease(b"\xffbinary-secret-must-not-leak")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialUnreadableError) as decode_error:
        # 调用 reveal_text 完成当前阶段的外部交互或状态处理。
        binary_secret.reveal_text()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert decode_error.value.__cause__ is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "binary-secret-must-not-leak" not in str(decode_error.value)
    # 调用 close 完成当前阶段的外部交互或状态处理。
    binary_secret.close()


# 业务意图：验证 方法 test_activate_translates_missing_fingerprint_key_to_safe_error 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_activate_translates_missing_fingerprint_key_to_safe_error():
    """验证 方法 test_activate_translates_missing_fingerprint_key_to_safe_error 覆盖的业务场景、约束条件和异常边界。"""

    # 业务意图：封装测试场景使用的类型 UnavailableFingerprinter 状态、数据或协议替身。
    class UnavailableFingerprinter:
        """封装测试场景使用的类型 UnavailableFingerprinter 状态、数据或协议替身。"""

        # 准备 active_key_id，作为当前流程的中间状态或输出数据。
        active_key_id = "fingerprint-missing"

        # 业务意图：为测试场景构造 方法 fingerprint 所需的输入、状态或替身。
        def fingerprint(self, _secret: bytes, *, key_id: str | None = None) -> bytes:
            """为测试场景构造 方法 fingerprint 所需的输入、状态或替身。"""
            # 显式终止当前流程并向上层传递可识别的错误。
            raise FingerprintKeyUnavailableError("fingerprint key unavailable")

    # 调用 InMemoryCredentialRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemoryCredentialRepository()
    # 调用 CredentialVault 获取 vault，供后续业务分支继续处理。
    vault = CredentialVault(repository, provider(), UnavailableFingerprinter())
    # 调用 create_credential 获取 created，供后续业务分支继续处理。
    created = await vault.create_credential(
        scope=CredentialScope.enterprise(7),
        domain="provider",
        label="missing-fingerprint-key",
    )
    # 调用 reference 获取 secret_reference，供后续业务分支继续处理。
    secret_reference = reference(
        scope=CredentialScope.enterprise(7),
        credential_id=created.credential.id,
    )

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialKeyUnavailableError) as error:
        # 调用 activate_secret_version 完成当前阶段的外部交互或状态处理。
        await vault.activate_secret_version(
            secret_reference,
            "must-not-leak",
            expected_version=None,
        )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.audit.code == "credential_fingerprint_key_unavailable"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "must-not-leak" not in str(error.value)


# 业务意图：验证 方法 test_sqlalchemy_repository_queries_exact_scope_and_keeps_aad_digest_separate 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_sqlalchemy_repository_queries_exact_scope_and_keeps_aad_digest_separate():
    """验证 方法 test_sqlalchemy_repository_queries_exact_scope_and_keeps_aad_digest_separate 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 AsyncSession 获取 session，供后续业务分支继续处理。
    session = AsyncSession()
    # 调用 Mock 获取 result，供后续业务分支继续处理。
    result = Mock()
    # 准备 result.mappings.return_value.one_or_none.return_value，作为当前流程的中间状态或输出数据。
    result.mappings.return_value.one_or_none.return_value = None
    # 调用 AsyncMock 获取 session.execute，供后续业务分支继续处理。
    session.execute = AsyncMock(return_value=result)
    # 调用 SqlAlchemyCredentialRepository 获取 repository，供后续业务分支继续处理。
    repository = SqlAlchemyCredentialRepository(session)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await repository.get_credential(
            scope=CredentialScope.enterprise(7),
            credential_id=42,
        )
        is None
    )
    # 准备 statement，作为当前流程的中间状态或输出数据。
    statement = session.execute.await_args.args[0]
    # 调用 str 获取 rendered，供后续业务分支继续处理。
    rendered = str(
        statement.compile(
            dialect=mysql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "credentials.id = 42" in rendered
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "credentials.scope_key = 'enterprise:7'" in rendered
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "credentials.enterprise_id = 7" in rendered

    # 调用 bytes 获取 aad_digest，供后续业务分支继续处理。
    aad_digest = bytes(reversed(range(32)))
    # 调用 bytes 获取 secret_fingerprint，供后续业务分支继续处理。
    secret_fingerprint = bytes(range(32))
    # 准备 model，作为当前流程的中间状态或输出数据。
    model = {
        "id": 11,
        "enterprise_id": 7,
        "scope_key": "enterprise:7",
        "credential_id": 42,
        "secret_purpose": "api_key",
        "encryption_version": 2,
        "algorithm": "AES-256-GCM",
        "key_provider": "fake_key_provider",
        "key_id": "old",
        "ciphertext": b"ciphertext-with-auth-tag",
        "nonce": b"n" * 12,
        "wrapped_dek": b"w" * 40,
        "aad_version": 2,
        "aad_digest": aad_digest,
        "fingerprint_key_id": FINGERPRINT_KEY_ID,
        "secret_fingerprint": secret_fingerprint,
        "migrated_from": "native_v2",
        "migration_batch_id": None,
        "encrypted_at": datetime(2026, 7, 18, 10, 0, 0),
        "rewrapped_at": None,
        "version": 3,
    }
    # 调用 Mock 获取 envelope_result，供后续业务分支继续处理。
    envelope_result = Mock()
    # 准备 envelope_result.mappings.return_value.one_or_none.return_va…，作为当前流程的中间状态或输出数据。
    envelope_result.mappings.return_value.one_or_none.return_value = model
    # 调用 AsyncMock 获取 session.execute，供后续业务分支继续处理。
    session.execute = AsyncMock(return_value=envelope_result)
    # 调用 reference 获取 secret_reference，供后续业务分支继续处理。
    secret_reference = reference(
        scope=CredentialScope.enterprise(7),
        credential_id=42,
    )
    # 调用 get_envelope 获取 persisted，供后续业务分支继续处理。
    persisted = await repository.get_envelope(secret_reference)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert persisted is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert persisted.envelope.aad_digest == aad_digest
    # 保证内部不变量成立，避免无效状态继续传播。
    assert persisted.secret_fingerprint == secret_fingerprint
    # 保证内部不变量成立，避免无效状态继续传播。
    assert persisted.envelope.aad_digest != persisted.secret_fingerprint
    # 调用 close 完成当前阶段的外部交互或状态处理。
    await session.close()
