"""Security-focused tests for the credential encryption foundation."""

# 模块说明：实现 test_credential_crypto 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 base64 依赖，使 test_credential_crypto 使用标准接口完成其职责
import base64

# 装配 replace 依赖，使 test_credential_crypto 使用标准接口完成其职责
from dataclasses import replace

# 装配 json 依赖，使 test_credential_crypto 使用标准接口完成其职责
import json

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_credential_crypto 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.credentials.config，避免在本模块复制其规则
from app.domains.credentials.config import load_key_provider_from_env

# 复用真实实现 app.domains.credentials.envelope，避免在本模块复制其规则
from app.domains.credentials.envelope import (
    AAD_VERSION,
    ENCRYPTION_VERSION,
    EnvelopeContext,
    SecretEnvelope,
    SecretEnvelopeService,
)

# 复用真实实现 app.domains.credentials.errors，避免在本模块复制其规则
from app.domains.credentials.errors import (
    AADMismatchError,
    CredentialConfigurationError,
    EnvelopeValidationError,
    KeyNotFoundError,
    KeyProviderUnavailableError,
    KeyStateError,
    KeyWrapError,
    SecretDecryptionError,
)

# 复用真实实现 app.domains.credentials.key_provider，避免在本模块复制其规则
from app.domains.credentials.key_provider import (
    KeyStatus,
    LocalKeyringProvider,
    VaultTransitKeyProvider,
)


# 调用 bytes 获取 OLD_KEK，供后续业务分支继续处理。
OLD_KEK = bytes(range(32))
# 调用 bytes 获取 NEW_KEK，供后续业务分支继续处理。
NEW_KEK = bytes(range(32, 64))
# 调用 bytes 获取 WRONG_KEK，供后续业务分支继续处理。
WRONG_KEK = bytes(reversed(range(32)))
# 调用 bytes 获取 RETIRED_KEK，供后续业务分支继续处理。
RETIRED_KEK = bytes(range(64, 96))
# 调用 bytes 获取 UNAVAILABLE_KEK，供后续业务分支继续处理。
UNAVAILABLE_KEK = bytes(range(96, 128))


# 业务意图：为测试场景构造 方法 context 所需的输入、状态或替身。
def context(
    *,
    scope_key: str = "enterprise:7",
    enterprise_id: int | None = 7,
    credential_id: int = 42,
    credential_type: str = "provider_api_key",
    purpose: str = "api_key",
) -> EnvelopeContext:
    """为测试场景构造 方法 context 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return EnvelopeContext(
        scope_key=scope_key,
        enterprise_id=enterprise_id,
        credential_id=credential_id,
        credential_type=credential_type,
        purpose=purpose,
    )


# 业务意图：为测试场景构造 方法 local_provider 所需的输入、状态或替身。
def local_provider(
    keys: dict[str, bytes],
    *,
    active: str,
    decrypt_only: set[str] | None = None,
) -> LocalKeyringProvider:
    """为测试场景构造 方法 local_provider 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return LocalKeyringProvider(
        keys,
        active_key_id=active,
        decrypt_only_key_ids=decrypt_only or set(),
    )


# 业务意图：验证 方法 test_missing_key_configuration_fails_closed 覆盖的业务场景、约束条件和异常边界。
def test_missing_key_configuration_fails_closed():
    """验证 方法 test_missing_key_configuration_fails_closed 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialConfigurationError):
        # 调用 load_key_provider_from_env 完成当前阶段的外部交互或状态处理。
        load_key_provider_from_env({})

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialConfigurationError):
        # 调用 load_key_provider_from_env 完成当前阶段的外部交互或状态处理。
        load_key_provider_from_env(
            {
                "CREDENTIAL_KEY_PROVIDER": "local",
                "CREDENTIAL_LOCAL_KEYRING_JSON": json.dumps({"keys": {}}),
            }
        )


# 业务意图：验证 方法 test_missing_envelope_key_fails_closed 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_missing_envelope_key_fails_closed():
    """验证 方法 test_missing_envelope_key_fails_closed 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SecretEnvelopeService 获取 old_service，供后续业务分支继续处理。
    old_service = SecretEnvelopeService(local_provider({"old": OLD_KEK}, active="old"))
    # 调用 encrypt 获取 envelope，供后续业务分支继续处理。
    envelope = await old_service.encrypt("refresh-token", context())

    # 调用 SecretEnvelopeService 获取 new_service，供后续业务分支继续处理。
    new_service = SecretEnvelopeService(local_provider({"new": NEW_KEK}, active="new"))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(KeyNotFoundError):
        # 调用 decrypt 完成当前阶段的外部交互或状态处理。
        await new_service.decrypt(envelope, context())


# 业务意图：验证 方法 test_wrong_key_material_fails_closed 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_wrong_key_material_fails_closed():
    """验证 方法 test_wrong_key_material_fails_closed 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SecretEnvelopeService 获取 original，供后续业务分支继续处理。
    original = SecretEnvelopeService(local_provider({"shared-id": OLD_KEK}, active="shared-id"))
    # 调用 encrypt 获取 envelope，供后续业务分支继续处理。
    envelope = await original.encrypt("access-token", context())

    # 调用 SecretEnvelopeService 获取 wrong，供后续业务分支继续处理。
    wrong = SecretEnvelopeService(local_provider({"shared-id": WRONG_KEK}, active="shared-id"))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(KeyWrapError):
        # 调用 decrypt 完成当前阶段的外部交互或状态处理。
        await wrong.decrypt(envelope, context())


# 业务意图：验证 方法 test_ciphertext_tampering_fails_authenticated_decryption 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_ciphertext_tampering_fails_authenticated_decryption():
    """验证 方法 test_ciphertext_tampering_fails_authenticated_decryption 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SecretEnvelopeService 获取 service，供后续业务分支继续处理。
    service = SecretEnvelopeService(local_provider({"active": OLD_KEK}, active="active"))
    # 调用 encrypt 获取 envelope，供后续业务分支继续处理。
    envelope = await service.encrypt("id-token", context())
    # 调用 bytearray 获取 tampered，供后续业务分支继续处理。
    tampered = bytearray(envelope.ciphertext)
    # 准备 tampered[0]，作为当前流程的中间状态或输出数据。
    tampered[0] ^= 1

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(SecretDecryptionError):
        # 调用 decrypt 完成当前阶段的外部交互或状态处理。
        await service.decrypt(replace(envelope, ciphertext=bytes(tampered)), context())


# 业务意图：验证 方法 test_system_scope_with_null_enterprise_encrypts_and_binds_explicit_scope_key 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_system_scope_with_null_enterprise_encrypts_and_binds_explicit_scope_key():
    """验证 方法 test_system_scope_with_null_enterprise_encrypts_and_binds_explicit_scope_key 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SecretEnvelopeService 获取 service，供后续业务分支继续处理。
    service = SecretEnvelopeService(local_provider({"active": OLD_KEK}, active="active"))
    # 调用 context 获取 system_context，供后续业务分支继续处理。
    system_context = context(
        scope_key="system",
        enterprise_id=None,
        credential_type="notification",
        purpose="smtp_password",
    )

    # 调用 loads 获取 aad_payload，供后续业务分支继续处理。
    aad_payload = json.loads(system_context.aad())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert aad_payload == {
        "aad_version": AAD_VERSION,
        "credential_id": "42",
        "credential_type": "notification",
        "encryption_version": ENCRYPTION_VERSION,
        "purpose": "smtp_password",
        "scope_key": "system",
        "enterprise_id": None,
    }
    # 调用 encrypt 获取 envelope，供后续业务分支继续处理。
    envelope = await service.encrypt("system-smtp-secret", system_context)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await service.decrypt_text(envelope, system_context) == "system-smtp-secret"

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(EnvelopeValidationError, match="scope_key is required"):
        # 调用 encrypt 完成当前阶段的外部交互或状态处理。
        await service.encrypt(
            "scope-key-must-not-be-inferred",
            context(scope_key="", enterprise_id=7),
        )


# 业务意图：验证 方法 test_aad_scope_enterprise_and_credential_identity_cannot_be_swapped 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_aad_scope_enterprise_and_credential_identity_cannot_be_swapped():
    """验证 方法 test_aad_scope_enterprise_and_credential_identity_cannot_be_swapped 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SecretEnvelopeService 获取 service，供后续业务分支继续处理。
    service = SecretEnvelopeService(local_provider({"active": OLD_KEK}, active="active"))
    # 调用 encrypt 获取 envelope，供后续业务分支继续处理。
    envelope = await service.encrypt("workspace-secret", context(credential_id=42))

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AADMismatchError):
        # 调用 decrypt 完成当前阶段的外部交互或状态处理。
        await service.decrypt(envelope, context(credential_id=43))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AADMismatchError):
        # 调用 decrypt 完成当前阶段的外部交互或状态处理。
        await service.decrypt(
            envelope,
            context(scope_key="enterprise:other", enterprise_id=7),
        )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AADMismatchError):
        # 调用 rewrap 完成当前阶段的外部交互或状态处理。
        await service.rewrap(
            envelope,
            context(scope_key="enterprise:8", enterprise_id=8),
        )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AADMismatchError):
        # 调用 decrypt 完成当前阶段的外部交互或状态处理。
        await service.decrypt(
            envelope,
            context(scope_key="system", enterprise_id=None),
        )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AADMismatchError):
        # 调用 decrypt 完成当前阶段的外部交互或状态处理。
        await service.decrypt(
            envelope,
            context(credential_type="employee_sso"),
        )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AADMismatchError):
        # 调用 decrypt 完成当前阶段的外部交互或状态处理。
        await service.decrypt(
            envelope,
            context(purpose="client_secret"),
        )


# 业务意图：验证 方法 test_rotation_rewraps_only_dek_and_allows_old_key_retirement 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_rotation_rewraps_only_dek_and_allows_old_key_retirement():
    """验证 方法 test_rotation_rewraps_only_dek_and_allows_old_key_retirement 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SecretEnvelopeService 获取 old_service，供后续业务分支继续处理。
    old_service = SecretEnvelopeService(local_provider({"old": OLD_KEK}, active="old"))
    # 调用 encrypt 获取 envelope，供后续业务分支继续处理。
    envelope = await old_service.encrypt("rotating-refresh-token", context())

    # 调用 local_provider 获取 rotated_provider，供后续业务分支继续处理。
    rotated_provider = local_provider(
        {"old": OLD_KEK, "new": NEW_KEK},
        active="new",
        decrypt_only={"old"},
    )
    # 调用 SecretEnvelopeService 获取 rotated_service，供后续业务分支继续处理。
    rotated_service = SecretEnvelopeService(rotated_provider)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await rotated_service.decrypt_text(envelope, context()) == "rotating-refresh-token"

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(KeyStateError):
        # 调用 wrap_key 完成当前阶段的外部交互或状态处理。
        await rotated_provider.wrap_key("old", b"d" * 32, context=context().aad())

    # 调用 rewrap 获取 rewrapped，供后续业务分支继续处理。
    rewrapped = await rotated_service.rewrap(envelope, context())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rewrapped.key_id == "new"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rewrapped.ciphertext == envelope.ciphertext
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rewrapped.nonce == envelope.nonce
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rewrapped.wrapped_dek != envelope.wrapped_dek
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rewrapped.rewrapped_at is not None

    # 调用 SecretEnvelopeService 获取 new_only_service，供后续业务分支继续处理。
    new_only_service = SecretEnvelopeService(local_provider({"new": NEW_KEK}, active="new"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await new_only_service.decrypt_text(rewrapped, context()) == "rotating-refresh-token"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(KeyNotFoundError):
        # 调用 decrypt 完成当前阶段的外部交互或状态处理。
        await new_only_service.decrypt(envelope, context())

    # 调用 to_dict 获取 serialized，供后续业务分支继续处理。
    serialized = rewrapped.to_dict()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert SecretEnvelope.from_dict(serialized) == rewrapped
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "rotating-refresh-token" not in json.dumps(serialized)


# 业务意图：验证 方法 test_key_lifecycle_health_and_fail_closed_write_read_semantics 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_key_lifecycle_health_and_fail_closed_write_read_semantics():
    """验证 方法 test_key_lifecycle_health_and_fail_closed_write_read_semantics 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 LocalKeyringProvider 获取 provider，供后续业务分支继续处理。
    provider = LocalKeyringProvider(
        {
            "active": NEW_KEK,
            "readable-old": OLD_KEK,
            "retired": RETIRED_KEK,
            "offline": UNAVAILABLE_KEK,
        },
        active_key_id="active",
        decrypt_only_key_ids={"readable-old"},
        retired_key_ids={"retired"},
        unavailable_key_ids={"offline"},
    )

    # 调用 health 获取 health，供后续业务分支继续处理。
    health = await provider.health()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert health.ready is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert health.active_key_id == "active"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert health.key_statuses == {
        "active": KeyStatus.ACTIVE.value,
        "readable-old": KeyStatus.DECRYPT_ONLY.value,
        "retired": KeyStatus.RETIRED.value,
        "offline": KeyStatus.UNAVAILABLE.value,
    }

    # 遍历 ('readable-old', 'retired', 'offline')，逐项执行当前集合的处理逻辑。
    for key_id in ("readable-old", "retired", "offline"):
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(KeyStateError):
            # 调用 wrap_key 完成当前阶段的外部交互或状态处理。
            await provider.wrap_key(key_id, b"d" * 32, context=context().aad())

    # 调用 local_provider 获取 retired_source，供后续业务分支继续处理。
    retired_source = local_provider({"retired": RETIRED_KEK}, active="retired")
    # 调用 wrap_key 获取 retired_wrapped，供后续业务分支继续处理。
    retired_wrapped = await retired_source.wrap_key(
        "retired",
        b"d" * 32,
        context=context().aad(),
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(KeyStateError):
        # 调用 unwrap_key 完成当前阶段的外部交互或状态处理。
        await provider.unwrap_key("retired", retired_wrapped, context=context().aad())
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(KeyProviderUnavailableError):
        # 调用 unwrap_key 完成当前阶段的外部交互或状态处理。
        await provider.unwrap_key("offline", retired_wrapped, context=context().aad())


# 业务意图：验证 方法 test_vault_transit_http_contract_and_responses 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_vault_transit_http_contract_and_responses():
    """验证 方法 test_vault_transit_http_contract_and_responses 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 state，作为当前流程的中间状态或输出数据。
    state: dict[str, bytes | str] = {}

    # 业务意图：为测试场景构造 方法 handler 所需的输入、状态或替身。
    def handler(request: httpx.Request) -> httpx.Response:
        """为测试场景构造 方法 handler 所需的输入、状态或替身。"""
        # 保证内部不变量成立，避免无效状态继续传播。
        assert request.headers["X-Vault-Token"] == "vault-test-token"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert request.headers["X-Vault-Namespace"] == "team-a"
        # 调用 loads 获取 payload，供后续业务分支继续处理。
        payload = json.loads(request.content)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert base64.b64decode(payload["context"], validate=True)

        # 根据 request.url.path == '/v1/transit/encrypt/credential-active' 选择对应业务分支。
        if request.url.path == "/v1/transit/encrypt/credential-active":
            # 调用 b64decode 获取 state['dek']，供后续业务分支继续处理。
            state["dek"] = base64.b64decode(payload["plaintext"], validate=True)
            # 准备 state['context']，作为当前流程的中间状态或输出数据。
            state["context"] = payload["context"]
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return httpx.Response(200, json={"data": {"ciphertext": "vault:v7:wrapped-dek"}})
        # 根据 request.url.path == '/v1/transit/decrypt/credential-active' 选择对应业务分支。
        if request.url.path == "/v1/transit/decrypt/credential-active":
            # 保证内部不变量成立，避免无效状态继续传播。
            assert payload["ciphertext"] == "vault:v7:wrapped-dek"
            # 保证内部不变量成立，避免无效状态继续传播。
            assert payload["context"] == state["context"]
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return httpx.Response(
                200,
                json={"data": {"plaintext": base64.b64encode(state["dek"]).decode("ascii")}},
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(404)

    # 调用 MockTransport 获取 transport，供后续业务分支继续处理。
    transport = httpx.MockTransport(handler)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with httpx.AsyncClient(transport=transport) as client:
        # 调用 VaultTransitKeyProvider 获取 provider，供后续业务分支继续处理。
        provider = VaultTransitKeyProvider(
            base_url="https://vault.example",
            token="vault-test-token",
            namespace="team-a",
            key_names={"active": "credential-active"},
            active_key_id="active",
            client=client,
        )
        # 调用 SecretEnvelopeService 获取 service，供后续业务分支继续处理。
        service = SecretEnvelopeService(provider)
        # 调用 encrypt 获取 envelope，供后续业务分支继续处理。
        envelope = await service.encrypt("vault-backed-secret", context())
        # 保证内部不变量成立，避免无效状态继续传播。
        assert envelope.key_id == "active"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert envelope.wrapped_dek == b"vault:v7:wrapped-dek"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert await service.decrypt_text(envelope, context()) == "vault-backed-secret"


# 业务意图：验证 方法 test_vault_multi_key_rewrap_uses_exact_old_and_active_key_ids 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_vault_multi_key_rewrap_uses_exact_old_and_active_key_ids():
    """验证 方法 test_vault_multi_key_rewrap_uses_exact_old_and_active_key_ids 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 bytes 获取 dek，供后续业务分支继续处理。
    dek = bytes(range(32))

    # 业务意图：为测试场景构造 方法 handler 所需的输入、状态或替身。
    def handler(request: httpx.Request) -> httpx.Response:
        """为测试场景构造 方法 handler 所需的输入、状态或替身。"""
        # 调用 loads 获取 payload，供后续业务分支继续处理。
        payload = json.loads(request.content)
        # 根据 request.url.path == '/v1/transit/decrypt/credential-old' 选择对应业务分支。
        if request.url.path == "/v1/transit/decrypt/credential-old":
            # 保证内部不变量成立，避免无效状态继续传播。
            assert payload["ciphertext"] == "vault:v3:old-wrapped"
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return httpx.Response(
                200,
                json={"data": {"plaintext": base64.b64encode(dek).decode("ascii")}},
            )
        # 根据 request.url.path == '/v1/transit/encrypt/credential-active' 选择对应业务分支。
        if request.url.path == "/v1/transit/encrypt/credential-active":
            # 保证内部不变量成立，避免无效状态继续传播。
            assert base64.b64decode(payload["plaintext"], validate=True) == dek
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return httpx.Response(
                200,
                json={"data": {"ciphertext": "vault:v4:new-wrapped"}},
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(404)

    # 调用 MockTransport 获取 transport，供后续业务分支继续处理。
    transport = httpx.MockTransport(handler)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with httpx.AsyncClient(transport=transport) as client:
        # 调用 VaultTransitKeyProvider 获取 provider，供后续业务分支继续处理。
        provider = VaultTransitKeyProvider(
            base_url="https://vault.example",
            token="vault-test-token",
            key_names={
                "old": "credential-old",
                "active": "credential-active",
            },
            active_key_id="active",
            decrypt_only_key_ids={"old"},
            client=client,
        )
        # 调用 rewrap_key 获取 rewrapped，供后续业务分支继续处理。
        rewrapped = await provider.rewrap_key(
            "old",
            "active",
            b"vault:v3:old-wrapped",
            context=context().aad(),
        )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert rewrapped == b"vault:v4:new-wrapped"


# 业务意图：验证 方法 test_vault_invalid_response_fails_closed_without_plaintext_fallback 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_vault_invalid_response_fails_closed_without_plaintext_fallback():
    """验证 方法 test_vault_invalid_response_fails_closed_without_plaintext_fallback 覆盖的业务场景、约束条件和异常边界。"""

    # 业务意图：为测试场景构造 方法 handler 所需的输入、状态或替身。
    def handler(_request: httpx.Request) -> httpx.Response:
        """为测试场景构造 方法 handler 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(200, json={"data": {"ciphertext": "not-a-vault-ciphertext"}})

    # 调用 MockTransport 获取 transport，供后续业务分支继续处理。
    transport = httpx.MockTransport(handler)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with httpx.AsyncClient(transport=transport) as client:
        # 调用 VaultTransitKeyProvider 获取 provider，供后续业务分支继续处理。
        provider = VaultTransitKeyProvider(
            base_url="https://vault.example",
            token="vault-test-token",
            key_names={"active": "credential-active"},
            active_key_id="active",
            client=client,
        )
        # 调用 SecretEnvelopeService 获取 service，供后续业务分支继续处理。
        service = SecretEnvelopeService(provider)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(KeyProviderUnavailableError):
            # 调用 encrypt 完成当前阶段的外部交互或状态处理。
            await service.encrypt("must-never-fall-back", context())


# 业务意图：验证 方法 test_vault_network_errors_are_stable_and_do_not_leak_secrets 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_vault_network_errors_are_stable_and_do_not_leak_secrets():
    """验证 方法 test_vault_network_errors_are_stable_and_do_not_leak_secrets 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 token，作为当前流程的中间状态或输出数据。
    token = "vault-token-must-not-leak"
    # 准备 transport_secret，作为当前流程的中间状态或输出数据。
    transport_secret = "transport-detail-must-not-leak"

    # 业务意图：为测试场景构造 方法 handler 所需的输入、状态或替身。
    def handler(request: httpx.Request) -> httpx.Response:
        """为测试场景构造 方法 handler 所需的输入、状态或替身。"""
        # 显式终止当前流程并向上层传递可识别的错误。
        raise httpx.ConnectError(transport_secret, request=request)

    # 调用 MockTransport 获取 transport，供后续业务分支继续处理。
    transport = httpx.MockTransport(handler)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with httpx.AsyncClient(transport=transport) as client:
        # 调用 VaultTransitKeyProvider 获取 provider，供后续业务分支继续处理。
        provider = VaultTransitKeyProvider(
            base_url="https://vault.example",
            token=token,
            key_names={"active": "credential-active"},
            active_key_id="active",
            client=client,
        )
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(KeyProviderUnavailableError) as exc_info:
            # 调用 wrap_key 完成当前阶段的外部交互或状态处理。
            await provider.wrap_key("active", b"d" * 32, context=context().aad())

    # 调用 str 获取 rendered，供后续业务分支继续处理。
    rendered = str(exc_info.value)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rendered == "Vault Transit is unavailable"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert token not in rendered
    # 保证内部不变量成立，避免无效状态继续传播。
    assert transport_secret not in rendered
