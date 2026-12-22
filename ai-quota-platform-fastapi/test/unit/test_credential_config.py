"""Strict configuration and file-rotation tests for credential key providers."""

# 模块说明：实现 test_credential_config 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 base64 依赖，使 test_credential_config 使用标准接口完成其职责
import base64

# 装配 json 依赖，使 test_credential_config 使用标准接口完成其职责
import json

# 装配 os 依赖，使 test_credential_config 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_credential_config 使用标准接口完成其职责
from pathlib import Path

# 装配 Any 依赖，使 test_credential_config 使用标准接口完成其职责
from typing import Any

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_credential_config 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.credentials.config，避免在本模块复制其规则
from app.domains.credentials.config import load_key_provider_from_env

# 复用真实实现 app.domains.credentials.envelope，避免在本模块复制其规则
from app.domains.credentials.envelope import EnvelopeContext, SecretEnvelopeService

# 复用真实实现 app.domains.credentials.errors，避免在本模块复制其规则
from app.domains.credentials.errors import CredentialConfigurationError

# 复用真实实现 app.domains.credentials.key_provider，避免在本模块复制其规则
from app.domains.credentials.key_provider import (
    KeyStatus,
    LocalKeyringProvider,
    VaultTransitKeyProvider,
)


# 调用 bytes 获取 KEY_A，供后续业务分支继续处理。
KEY_A = bytes(range(32))
# 调用 bytes 获取 KEY_B，供后续业务分支继续处理。
KEY_B = bytes(range(32, 64))
# 调用 bytes 获取 KEY_C，供后续业务分支继续处理。
KEY_C = bytes(range(64, 96))
# 调用 bytes 获取 KEY_D，供后续业务分支继续处理。
KEY_D = bytes(range(96, 128))


# 业务意图：为测试场景构造 方法 _encoded 所需的输入、状态或替身。
def _encoded(material: bytes) -> str:
    """为测试场景构造 方法 _encoded 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return base64.b64encode(material).decode("ascii")


# 业务意图：为测试场景构造 方法 _local_payload 所需的输入、状态或替身。
def _local_payload(
    entries: dict[str, tuple[str, bytes]] | None = None,
) -> dict[str, object]:
    """为测试场景构造 方法 _local_payload 所需的输入、状态或替身。"""
    # 准备 selected，作为当前流程的中间状态或输出数据。
    selected = entries or {"active": ("active", KEY_A)}
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "keys": {
            key_id: {"status": status, "material_b64": _encoded(material)}
            for key_id, (status, material) in selected.items()
        }
    }


# 业务意图：为测试场景构造 方法 _local_env 所需的输入、状态或替身。
def _local_env(payload: dict[str, object] | None = None) -> dict[str, str]:
    """为测试场景构造 方法 _local_env 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "CREDENTIAL_KEY_PROVIDER": "local",
        "CREDENTIAL_LOCAL_KEYRING_JSON": json.dumps(payload or _local_payload()),
    }


# 业务意图：为测试场景构造 方法 _vault_payload 所需的输入、状态或替身。
def _vault_payload() -> dict[str, object]:
    """为测试场景构造 方法 _vault_payload 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "keys": {
            "active": {"status": "active", "transit_key": "credential-active"},
            "old": {"status": "decrypt_only", "transit_key": "credential-old"},
            "retired": {"status": "retired", "transit_key": "credential-retired"},
            "offline": {"status": "unavailable", "transit_key": "credential-offline"},
        }
    }


# 业务意图：为测试场景构造 方法 _vault_env 所需的输入、状态或替身。
def _vault_env(**updates: str) -> dict[str, str]:
    """为测试场景构造 方法 _vault_env 所需的输入、状态或替身。"""
    # 准备 source，作为当前流程的中间状态或输出数据。
    source = {
        "CREDENTIAL_KEY_PROVIDER": "vault_transit",
        "CREDENTIAL_VAULT_ADDR": "https://vault.example",
        "CREDENTIAL_VAULT_TOKEN": "vault-test-token",
        "CREDENTIAL_VAULT_KEYS_JSON": json.dumps(_vault_payload()),
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    source.update(updates)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return source


# 业务意图：为测试场景构造 方法 _write_secret 所需的输入、状态或替身。
def _write_secret(path: Path, content: str) -> Path:
    """为测试场景构造 方法 _write_secret 所需的输入、状态或替身。"""
    # 调用 write_text 完成当前阶段的外部交互或状态处理。
    path.write_text(content, encoding="utf-8")
    # 根据 os.name != 'nt' 选择对应业务分支。
    if os.name != "nt":
        # 调用 chmod 完成当前阶段的外部交互或状态处理。
        path.chmod(0o600)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return path


# 业务意图：为测试场景构造 方法 _context 所需的输入、状态或替身。
def _context() -> EnvelopeContext:
    """为测试场景构造 方法 _context 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return EnvelopeContext(
        scope_key="enterprise:7",
        enterprise_id=7,
        credential_id=42,
        credential_type="provider_api_key",
        purpose="api_key",
    )


def test_provider_name_must_be_a_configuration_value() -> None:
    """A stored envelope type cannot select a provider in the environment."""
    with pytest.raises(CredentialConfigurationError, match="unsupported credential key provider"):
        load_key_provider_from_env({"CREDENTIAL_KEY_PROVIDER": "local_keyring"})


@pytest.mark.asyncio
async def test_local_env_supports_explicit_multi_key_lifecycle():
    """验证 方法 test_local_env_supports_explicit_multi_key_lifecycle 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _local_payload 获取 payload，供后续业务分支继续处理。
    payload = _local_payload(
        {
            "active": ("active", KEY_A),
            "old": ("decrypt_only", KEY_B),
            "retired": ("retired", KEY_C),
            "offline": ("unavailable", KEY_D),
        }
    )
    # 调用 _local_env 获取 source，供后续业务分支继续处理。
    source = _local_env(payload)

    # 调用 load_key_provider_from_env 获取 provider，供后续业务分支继续处理。
    provider = load_key_provider_from_env(source)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert isinstance(provider, LocalKeyringProvider)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert provider.active_key_id == "active"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert provider.key_status("old") is KeyStatus.DECRYPT_ONLY
    # 保证内部不变量成立，避免无效状态继续传播。
    assert provider.key_status("retired") is KeyStatus.RETIRED
    # 保证内部不变量成立，避免无效状态继续传播。
    assert provider.key_status("offline") is KeyStatus.UNAVAILABLE
    # 调用 health 获取 health，供后续业务分支继续处理。
    health = await provider.health()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert health.ready is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert health.diagnostics["source"] == "env"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert health.diagnostics["source_security"] == "process_environment"


# 业务意图：验证 方法 test_local_invalid_configuration_matrix_fails_closed 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize(
    ("payload", "expected_fragment"),
    [
        ({"keys": {}, "unknown": True}, "unknown fields"),
        (
            {
                "keys": {
                    "active": {
                        "status": "active",
                        "material_b64": _encoded(KEY_A),
                        "unknown": True,
                    }
                }
            },
            "unknown fields",
        ),
        (
            _local_payload(
                {
                    "one": ("active", KEY_A),
                    "two": ("active", KEY_B),
                }
            ),
            "exactly one active",
        ),
        (
            _local_payload({"old": ("decrypt_only", KEY_A)}),
            "exactly one active",
        ),
        (
            _local_payload({"active": ("active", b"x" * 32)}),
            "strong",
        ),
        (
            _local_payload({"active": ("active", KEY_A[:-1])}),
            "32-byte",
        ),
        (
            _local_payload(
                {
                    "active": ("active", KEY_A),
                    "old": ("decrypt_only", KEY_A),
                }
            ),
            "reuses key material",
        ),
    ],
)
def test_local_invalid_configuration_matrix_fails_closed(
    payload: dict[str, object],
    expected_fragment: str,
):
    """验证 方法 test_local_invalid_configuration_matrix_fails_closed 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialConfigurationError) as exc_info:
        # 调用 load_key_provider_from_env 完成当前阶段的外部交互或状态处理。
        load_key_provider_from_env(_local_env(payload))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert expected_fragment in str(exc_info.value)


# 业务意图：验证 方法 test_local_rejects_invalid_base64_duplicate_json_and_unknown_environment 覆盖的业务场景、约束条件和异常边界。
def test_local_rejects_invalid_base64_duplicate_json_and_unknown_environment():
    """验证 方法 test_local_rejects_invalid_base64_duplicate_json_and_unknown_environment 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 invalid_base64，作为当前流程的中间状态或输出数据。
    invalid_base64 = {
        "keys": {
            "active": {
                "status": "active",
                "material_b64": "not-base64",
            }
        }
    }
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialConfigurationError, match="material is invalid"):
        # 调用 load_key_provider_from_env 完成当前阶段的外部交互或状态处理。
        load_key_provider_from_env(_local_env(invalid_base64))

    # 调用 _encoded 获取 encoded，供后续业务分支继续处理。
    encoded = _encoded(KEY_A)
    # 准备 duplicate_json，作为当前流程的中间状态或输出数据。
    duplicate_json = (
        '{"keys":{"active":{"status":"active","material_b64":"'
        + encoded
        + '"},"active":{"status":"active","material_b64":"'
        + encoded
        + '"}}}'
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialConfigurationError, match="strict valid JSON"):
        # 调用 load_key_provider_from_env 完成当前阶段的外部交互或状态处理。
        load_key_provider_from_env(
            {
                "CREDENTIAL_KEY_PROVIDER": "local",
                "CREDENTIAL_LOCAL_KEYRING_JSON": duplicate_json,
            }
        )

    # 调用 _local_env 获取 source，供后续业务分支继续处理。
    source = _local_env()
    # 准备 source['CREDENTIAL_LOCAL_UNKNOWN']，作为当前流程的中间状态或输出数据。
    source["CREDENTIAL_LOCAL_UNKNOWN"] = "must-not-be-accepted"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialConfigurationError, match="unknown credential"):
        # 调用 load_key_provider_from_env 完成当前阶段的外部交互或状态处理。
        load_key_provider_from_env(source)


# 业务意图：验证 方法 test_local_env_and_file_sources_are_mutually_exclusive 覆盖的业务场景、约束条件和异常边界。
def test_local_env_and_file_sources_are_mutually_exclusive(tmp_path: Path):
    """验证 方法 test_local_env_and_file_sources_are_mutually_exclusive 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _write_secret 获取 key_file，供后续业务分支继续处理。
    key_file = _write_secret(tmp_path / "keyring.json", json.dumps(_local_payload()))
    # 调用 _local_env 获取 source，供后续业务分支继续处理。
    source = _local_env()
    # 调用 str 获取 source['CREDENTIAL_LOCAL_KEYRING_FILE']，供后续业务分支继续处理。
    source["CREDENTIAL_LOCAL_KEYRING_FILE"] = str(key_file)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialConfigurationError, match="exactly one"):
        # 调用 load_key_provider_from_env 完成当前阶段的外部交互或状态处理。
        load_key_provider_from_env(source)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialConfigurationError, match="exactly one"):
        # 调用 load_key_provider_from_env 完成当前阶段的外部交互或状态处理。
        load_key_provider_from_env({"CREDENTIAL_KEY_PROVIDER": "local"})


# 业务意图：验证 方法 test_local_keyring_file_is_external_and_reports_permission_limits 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_local_keyring_file_is_external_and_reports_permission_limits(tmp_path: Path):
    """验证 方法 test_local_keyring_file_is_external_and_reports_permission_limits 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _write_secret 获取 key_file，供后续业务分支继续处理。
    key_file = _write_secret(tmp_path / "keyring.json", json.dumps(_local_payload()))

    # 调用 load_key_provider_from_env 获取 provider，供后续业务分支继续处理。
    provider = load_key_provider_from_env(
        {
            "CREDENTIAL_KEY_PROVIDER": "local",
            "CREDENTIAL_LOCAL_KEYRING_FILE": str(key_file),
        }
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert isinstance(provider, LocalKeyringProvider)
    # 调用 health 获取 health，供后续业务分支继续处理。
    health = await provider.health()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert health.diagnostics["source"] == "file"
    # 准备 checks，作为当前流程的中间状态或输出数据。
    checks = health.diagnostics["source_checks"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert checks["absolute_path"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert checks["regular_file"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert checks["symlink_free"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert checks["outside_detected_git_worktrees"] is True
    # 根据 os.name == 'nt' 选择对应业务分支。
    if os.name == "nt":
        # 保证内部不变量成立，避免无效状态继续传播。
        assert health.diagnostics["source_security"] == "windows_acl_not_verified"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert checks["owner_only_permissions"] == "not_reliably_verifiable"
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert health.diagnostics["source_security"] == "posix_owner_only"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert checks["owner_only_permissions"] is True


# 业务意图：验证 方法 test_secret_files_reject_relative_git_internal_missing_and_symlink_paths 覆盖的业务场景、约束条件和异常边界。
def test_secret_files_reject_relative_git_internal_missing_and_symlink_paths(tmp_path: Path):
    """验证 方法 test_secret_files_reject_relative_git_internal_missing_and_symlink_paths 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialConfigurationError, match="must be absolute"):
        # 调用 load_key_provider_from_env 完成当前阶段的外部交互或状态处理。
        load_key_provider_from_env(
            {
                "CREDENTIAL_KEY_PROVIDER": "local",
                "CREDENTIAL_LOCAL_KEYRING_FILE": "relative-keyring.json",
            }
        )

    # 准备 repository_file，作为当前流程的中间状态或输出数据。
    repository_file = Path.cwd() / "pyproject.toml"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialConfigurationError, match="outside the Git worktree"):
        # 调用 load_key_provider_from_env 完成当前阶段的外部交互或状态处理。
        load_key_provider_from_env(
            {
                "CREDENTIAL_KEY_PROVIDER": "local",
                "CREDENTIAL_LOCAL_KEYRING_FILE": str(repository_file),
            }
        )

    # 准备 missing_file，作为当前流程的中间状态或输出数据。
    missing_file = tmp_path / "missing-secret-name-must-not-leak.json"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialConfigurationError) as exc_info:
        # 调用 load_key_provider_from_env 完成当前阶段的外部交互或状态处理。
        load_key_provider_from_env(
            {
                "CREDENTIAL_KEY_PROVIDER": "local",
                "CREDENTIAL_LOCAL_KEYRING_FILE": str(missing_file),
            }
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert str(missing_file) not in str(exc_info.value)

    # 调用 _write_secret 获取 target，供后续业务分支继续处理。
    target = _write_secret(tmp_path / "target.json", json.dumps(_local_payload()))
    # 准备 link，作为当前流程的中间状态或输出数据。
    link = tmp_path / "linked.json"
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 symlink_to 完成当前阶段的外部交互或状态处理。
        link.symlink_to(target)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except OSError:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialConfigurationError, match="must not use symlinks"):
        # 调用 load_key_provider_from_env 完成当前阶段的外部交互或状态处理。
        load_key_provider_from_env(
            {
                "CREDENTIAL_KEY_PROVIDER": "local",
                "CREDENTIAL_LOCAL_KEYRING_FILE": str(link),
            }
        )


# 业务意图：验证 方法 test_posix_secret_file_requires_owner_only_permissions 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.skipif(os.name == "nt", reason="Windows ACLs are not reliably represented by mode bits")
def test_posix_secret_file_requires_owner_only_permissions(tmp_path: Path):
    """验证 方法 test_posix_secret_file_requires_owner_only_permissions 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _write_secret 获取 key_file，供后续业务分支继续处理。
    key_file = _write_secret(tmp_path / "keyring.json", json.dumps(_local_payload()))
    # 调用 chmod 完成当前阶段的外部交互或状态处理。
    key_file.chmod(0o644)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialConfigurationError, match="owner-only"):
        # 调用 load_key_provider_from_env 完成当前阶段的外部交互或状态处理。
        load_key_provider_from_env(
            {
                "CREDENTIAL_KEY_PROVIDER": "local",
                "CREDENTIAL_LOCAL_KEYRING_FILE": str(key_file),
            }
        )


# 业务意图：验证 方法 test_keyring_file_rotation_supports_decrypt_only_and_multi_key_rewrap 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_keyring_file_rotation_supports_decrypt_only_and_multi_key_rewrap(tmp_path: Path):
    """验证 方法 test_keyring_file_rotation_supports_decrypt_only_and_multi_key_rewrap 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _write_secret 获取 key_file，供后续业务分支继续处理。
    key_file = _write_secret(
        tmp_path / "rotating-keyring.json",
        json.dumps(_local_payload({"old": ("active", KEY_A)})),
    )
    # 准备 source，作为当前流程的中间状态或输出数据。
    source = {
        "CREDENTIAL_KEY_PROVIDER": "local",
        "CREDENTIAL_LOCAL_KEYRING_FILE": str(key_file),
    }
    # 调用 SecretEnvelopeService 获取 old_service，供后续业务分支继续处理。
    old_service = SecretEnvelopeService(load_key_provider_from_env(source))
    # 调用 encrypt 获取 envelope，供后续业务分支继续处理。
    envelope = await old_service.encrypt("file-rotated-secret", _context())

    # 调用 _write_secret 完成当前阶段的外部交互或状态处理。
    _write_secret(
        key_file,
        json.dumps(
            _local_payload(
                {
                    "old": ("decrypt_only", KEY_A),
                    "new": ("active", KEY_B),
                }
            )
        ),
    )
    # 调用 SecretEnvelopeService 获取 rotated_service，供后续业务分支继续处理。
    rotated_service = SecretEnvelopeService(load_key_provider_from_env(source))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await rotated_service.decrypt_text(envelope, _context()) == "file-rotated-secret"

    # 调用 rewrap 获取 rewrapped，供后续业务分支继续处理。
    rewrapped = await rotated_service.rewrap(envelope, _context())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rewrapped.key_id == "new"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rewrapped.ciphertext == envelope.ciphertext
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rewrapped.wrapped_dek != envelope.wrapped_dek
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await rotated_service.decrypt_text(rewrapped, _context()) == "file-rotated-secret"


# 业务意图：验证 方法 test_vault_env_configures_multi_key_lifecycle 覆盖的业务场景、约束条件和异常边界。
def test_vault_env_configures_multi_key_lifecycle():
    """验证 方法 test_vault_env_configures_multi_key_lifecycle 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 load_key_provider_from_env 获取 provider，供后续业务分支继续处理。
    provider = load_key_provider_from_env(_vault_env())

    # 保证内部不变量成立，避免无效状态继续传播。
    assert isinstance(provider, VaultTransitKeyProvider)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert provider.active_key_id == "active"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert provider.key_status("old") is KeyStatus.DECRYPT_ONLY
    # 保证内部不变量成立，避免无效状态继续传播。
    assert provider.key_status("retired") is KeyStatus.RETIRED
    # 保证内部不变量成立，避免无效状态继续传播。
    assert provider.key_status("offline") is KeyStatus.UNAVAILABLE


# 业务意图：验证 方法 test_vault_token_file_and_health_report_windows_acl_limit 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_vault_token_file_and_health_report_windows_acl_limit(tmp_path: Path):
    """验证 方法 test_vault_token_file_and_health_report_windows_acl_limit 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _write_secret 获取 token_file，供后续业务分支继续处理。
    token_file = _write_secret(tmp_path / "vault-token", "vault-file-token\n")

    # 业务意图：为测试场景构造 方法 handler 所需的输入、状态或替身。
    def handler(request: httpx.Request) -> httpx.Response:
        """为测试场景构造 方法 handler 所需的输入、状态或替身。"""
        # 保证内部不变量成立，避免无效状态继续传播。
        assert request.url.path == "/v1/sys/health"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert request.headers["X-Vault-Token"] == "vault-file-token"
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(
            200,
            json={"initialized": True, "sealed": False, "standby": False},
        )

    # 调用 MockTransport 获取 transport，供后续业务分支继续处理。
    transport = httpx.MockTransport(handler)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with httpx.AsyncClient(transport=transport) as client:
        # 调用 _vault_env 获取 source，供后续业务分支继续处理。
        source = _vault_env()
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del source["CREDENTIAL_VAULT_TOKEN"]
        # 调用 str 获取 source['CREDENTIAL_VAULT_TOKEN_FILE']，供后续业务分支继续处理。
        source["CREDENTIAL_VAULT_TOKEN_FILE"] = str(token_file)
        # 调用 load_key_provider_from_env 获取 provider，供后续业务分支继续处理。
        provider = load_key_provider_from_env(source, http_client=client)
        # 调用 health 获取 health，供后续业务分支继续处理。
        health = await provider.health()

    # 保证内部不变量成立，避免无效状态继续传播。
    assert health.ready is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert health.diagnostics["token_source"] == "file"
    # 准备 checks，作为当前流程的中间状态或输出数据。
    checks = health.diagnostics["token_source_checks"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert checks["outside_detected_git_worktrees"] is True
    # 根据 os.name == 'nt' 选择对应业务分支。
    if os.name == "nt":
        # 保证内部不变量成立，避免无效状态继续传播。
        assert health.diagnostics["token_source_security"] == "windows_acl_not_verified"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert checks["owner_only_permissions"] == "not_reliably_verifiable"
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert health.diagnostics["token_source_security"] == "posix_owner_only"


# 业务意图：验证 方法 test_vault_token_sources_are_mutually_exclusive_or_required 覆盖的业务场景、约束条件和异常边界。
def test_vault_token_sources_are_mutually_exclusive_or_required(tmp_path: Path):
    """验证 方法 test_vault_token_sources_are_mutually_exclusive_or_required 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _write_secret 获取 token_file，供后续业务分支继续处理。
    token_file = _write_secret(tmp_path / "vault-token", "vault-file-token")
    # 调用 _vault_env 获取 source，供后续业务分支继续处理。
    source = _vault_env(CREDENTIAL_VAULT_TOKEN_FILE=str(token_file))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialConfigurationError, match="exactly one"):
        # 调用 load_key_provider_from_env 完成当前阶段的外部交互或状态处理。
        load_key_provider_from_env(source)

    # 调用 _vault_env 获取 source，供后续业务分支继续处理。
    source = _vault_env()
    # 清理不再需要的状态或资源，避免残留影响后续流程。
    del source["CREDENTIAL_VAULT_TOKEN"]
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialConfigurationError, match="exactly one"):
        # 调用 load_key_provider_from_env 完成当前阶段的外部交互或状态处理。
        load_key_provider_from_env(source)


# 业务意图：验证 方法 test_explicit_loopback_http_requires_both_insecure_flags 覆盖的业务场景、约束条件和异常边界。
def test_explicit_loopback_http_requires_both_insecure_flags():
    """验证 方法 test_explicit_loopback_http_requires_both_insecure_flags 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 load_key_provider_from_env 获取 provider，供后续业务分支继续处理。
    provider = load_key_provider_from_env(
        _vault_env(
            CREDENTIAL_VAULT_ADDR="http://127.0.0.1:8200",
            CREDENTIAL_VAULT_ALLOW_INSECURE_HTTP="true",
            CREDENTIAL_VAULT_VERIFY_TLS="false",
        )
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert isinstance(provider, VaultTransitKeyProvider)


# 业务意图：验证 方法 test_vault_address_tls_namespace_timeout_matrix_fails_closed 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize(
    "updates",
    [
        {"CREDENTIAL_VAULT_ADDR": "http://vault.example:8200"},
        {
            "CREDENTIAL_VAULT_ADDR": "http://127.0.0.1:8200",
            "CREDENTIAL_VAULT_ALLOW_INSECURE_HTTP": "true",
        },
        {
            "CREDENTIAL_VAULT_ADDR": "https://vault.example",
            "CREDENTIAL_VAULT_VERIFY_TLS": "false",
        },
        {
            "CREDENTIAL_VAULT_ADDR": "https://vault.example",
            "CREDENTIAL_VAULT_ALLOW_INSECURE_HTTP": "true",
        },
        {"CREDENTIAL_VAULT_ADDR": "https://user:pass@vault.example"},
        {"CREDENTIAL_VAULT_ADDR": "https://vault.example/secret/path"},
        {"CREDENTIAL_VAULT_ADDR": "https://vault.example?token=secret"},
        {"CREDENTIAL_VAULT_NAMESPACE": "../root"},
        {"CREDENTIAL_VAULT_NAMESPACE": "team//child"},
        {"CREDENTIAL_VAULT_TIMEOUT_SECONDS": "0"},
        {"CREDENTIAL_VAULT_TIMEOUT_SECONDS": "30.1"},
        {"CREDENTIAL_VAULT_TIMEOUT_SECONDS": "nan"},
        {"CREDENTIAL_VAULT_TIMEOUT_SECONDS": "not-a-number"},
        {"CREDENTIAL_VAULT_VERIFY_TLS": "sometimes"},
    ],
)
def test_vault_address_tls_namespace_timeout_matrix_fails_closed(
    updates: dict[str, str],
):
    """验证 方法 test_vault_address_tls_namespace_timeout_matrix_fails_closed 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialConfigurationError):
        # 调用 load_key_provider_from_env 完成当前阶段的外部交互或状态处理。
        load_key_provider_from_env(_vault_env(**updates))


# 业务意图：验证 方法 test_vault_rejects_unknown_fields_and_token_file_inside_git 覆盖的业务场景、约束条件和异常边界。
def test_vault_rejects_unknown_fields_and_token_file_inside_git():
    """验证 方法 test_vault_rejects_unknown_fields_and_token_file_inside_git 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _vault_env 获取 source，供后续业务分支继续处理。
    source = _vault_env(CREDENTIAL_VAULT_UNKNOWN="secret")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialConfigurationError, match="unknown credential"):
        # 调用 load_key_provider_from_env 完成当前阶段的外部交互或状态处理。
        load_key_provider_from_env(source)

    # 调用 _vault_env 获取 source，供后续业务分支继续处理。
    source = _vault_env()
    # 清理不再需要的状态或资源，避免残留影响后续流程。
    del source["CREDENTIAL_VAULT_TOKEN"]
    # 调用 str 获取 source['CREDENTIAL_VAULT_TOKEN_FILE']，供后续业务分支继续处理。
    source["CREDENTIAL_VAULT_TOKEN_FILE"] = str(Path.cwd() / "pyproject.toml")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialConfigurationError, match="outside the Git worktree"):
        # 调用 load_key_provider_from_env 完成当前阶段的外部交互或状态处理。
        load_key_provider_from_env(source)


# 业务意图：验证 方法 test_configuration_errors_do_not_leak_material_tokens_paths_or_file_content 覆盖的业务场景、约束条件和异常边界。
def test_configuration_errors_do_not_leak_material_tokens_paths_or_file_content(
    tmp_path: Path,
):
    """验证 方法 test_configuration_errors_do_not_leak_material_tokens_paths_or_file_content 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 material_marker，作为当前流程的中间状态或输出数据。
    material_marker = "material-marker-must-not-leak"
    # 准备 invalid_keyring，作为当前流程的中间状态或输出数据。
    invalid_keyring = {
        "keys": {
            "active": {
                "status": "active",
                "material_b64": material_marker,
            }
        }
    }
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialConfigurationError) as local_error:
        # 调用 load_key_provider_from_env 完成当前阶段的外部交互或状态处理。
        load_key_provider_from_env(_local_env(invalid_keyring))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert material_marker not in str(local_error.value)

    # 准备 token_marker，作为当前流程的中间状态或输出数据。
    token_marker = "vault-token-must-not-leak with-whitespace"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialConfigurationError) as vault_error:
        # 调用 load_key_provider_from_env 完成当前阶段的外部交互或状态处理。
        load_key_provider_from_env(_vault_env(CREDENTIAL_VAULT_TOKEN=token_marker))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert token_marker not in str(vault_error.value)

    # 准备 content_marker，作为当前流程的中间状态或输出数据。
    content_marker = "file-content-must-not-leak"
    # 调用 _write_secret 获取 secret_file，供后续业务分支继续处理。
    secret_file = _write_secret(tmp_path / "secret-path-must-not-leak.json", content_marker)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CredentialConfigurationError) as file_error:
        # 调用 load_key_provider_from_env 完成当前阶段的外部交互或状态处理。
        load_key_provider_from_env(
            {
                "CREDENTIAL_KEY_PROVIDER": "local",
                "CREDENTIAL_LOCAL_KEYRING_FILE": str(secret_file),
            }
        )
    # 调用 str 获取 rendered，供后续业务分支继续处理。
    rendered = str(file_error.value)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert content_marker not in rendered
    # 保证内部不变量成立，避免无效状态继续传播。
    assert str(secret_file) not in rendered


@pytest.mark.parametrize("factory", [_local_env, _vault_env])
def test_provider_accepts_runtime_fingerprint_fields_but_rejects_typos(factory: Any) -> None:
    """Known fingerprint configuration coexists with either KEK backend without relaxing unknown-field rejection."""
    # A full application environment legitimately contains both kinds of credential settings.
    source = factory()
    # 为 provider_accepts_runtime_fingerprint_fields_but_rejects_typos 准备 source['CREDENTIAL_FINGERPRINT_KEYS_JSON'] 场景数据
    source["CREDENTIAL_FINGERPRINT_KEYS_JSON"] = '{"fp-test":"managed-by-the-fingerprinter"}'
    # 为 provider_accepts_runtime_fingerprint_fields_but_rejects_typos 准备 source['CREDENTIAL_FINGERPRINT_ACTIVE_KEY_ID']…
    source["CREDENTIAL_FINGERPRINT_ACTIVE_KEY_ID"] = "fp-test"
    # 核对 load_key_provider_from_env、source 满足 provider_accepts_runtime_fingerprint_fields_but_rejects_typos 的预期契约
    assert load_key_provider_from_env(source) is not None
    # Only the two supported names are separated; misspelled provider/fingerprint settings still fail closed.
    source["CREDENTIAL_FINGERPRINT_KEYS_JSNO"] = "typo"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 provider_accepts_runtime_fingerprint_fields_but_rejects_typos 通过
    with pytest.raises(Exception, match="unknown credential configuration field"):
        # 调用 load_key_provider_from_env 完成 test_provider_accepts_runtime_fingerprint_fields_but_rejects_typos 此阶段的边界操作
        load_key_provider_from_env(source)
