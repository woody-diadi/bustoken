"""Streaming encryption and explicit MySQL transport for recovery bundles.

MySQL dumps are streamed directly into AES-256-GCM encryption.
Dump and import do not create a plaintext SQL temporary file. The backup KEK must come from a base64-encoded 32-byte key file outside
version control: either an external path or the ignored ``var/secrets`` path.
"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 base64 依赖，使 database_backup 使用标准接口完成其职责
import base64

# 装配 Iterator, Mapping 依赖，使 database_backup 使用标准接口完成其职责
from collections.abc import Iterator, Mapping

# 装配 contextmanager 依赖，使 database_backup 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 ContextVar 依赖，使 database_backup 使用标准接口完成其职责
from contextvars import ContextVar

# 装配 dataclass, field 依赖，使 database_backup 使用标准接口完成其职责
from dataclasses import dataclass, field

# 装配 hashlib 依赖，使 database_backup 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 database_backup 使用标准接口完成其职责
import json

# 装配 os 依赖，使 database_backup 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 database_backup 使用标准接口完成其职责
from pathlib import Path

# 装配 re 依赖，使 database_backup 使用标准接口完成其职责
import re

# 装配 secrets 依赖，使 database_backup 使用标准接口完成其职责
import secrets

# 装配 shutil 依赖，使 database_backup 使用标准接口完成其职责
import shutil

# 装配 subprocess 依赖，使 database_backup 使用标准接口完成其职责
import subprocess

# 装配 Thread 依赖，使 database_backup 使用标准接口完成其职责
from threading import Thread

# 装配 IO 依赖，使 database_backup 使用标准接口完成其职责
from typing import IO

# 依赖 cryptography 的正式接口处理加密材料与真实性校验
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

# 装配 pymysql 依赖，使 database_backup 使用标准接口完成其职责
import pymysql

from tools.mysql_client_support import client_arguments, client_environment, execute_sql


PROJECT_ROOT = Path(__file__).resolve().parents[1]
# 准备 LOCAL_SECRET_ROOT，作为当前流程的中间状态或输出数据。
LOCAL_SECRET_ROOT = PROJECT_ROOT / "var/secrets"
# 准备 BACKUP_KEY_FILE_ENV，作为当前流程的中间状态或输出数据。
BACKUP_KEY_FILE_ENV = "BUSTOKEN_BACKUP_KEY_FILE"
# This literal is authenticated by every current recovery bundle. It is part of the stream AAD.
STREAM_AAD_FORMAT = "bustoken-development-database-backup/v1"
# 准备 BACKUP_KEY_METADATA_FORMAT，作为当前流程的中间状态或输出数据。
BACKUP_KEY_METADATA_FORMAT = "bustoken-database-backup-key/v1"
# 准备 STREAM_CHUNK_SIZE，作为当前流程的中间状态或输出数据。
STREAM_CHUNK_SIZE = 1024 * 1024
# 准备 MAX_KEY_FILE_BYTES，作为当前流程的中间状态或输出数据。
MAX_KEY_FILE_BYTES = 4096
# 准备 MAX_STDERR_BYTES，作为当前流程的中间状态或输出数据。
MAX_STDERR_BYTES = 1024 * 1024
# 调用 compile 获取 MYSQL_IDENTIFIER，供后续业务分支继续处理。
MYSQL_IDENTIFIER = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
# 调用 compile 获取 KEY_ID_PATTERN，供后续业务分支继续处理。
KEY_ID_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9._:-]{0,127}$")
# 准备 DISALLOWED_DATABASES，作为当前流程的中间状态或输出数据。
DISALLOWED_DATABASES = {
    "",
    "information_schema",
    "mysql",
    "performance_schema",
    "sys",
    "test",
}


# 业务意图：Backup or restore input failed a security precondition.
class BackupSecurityError(RuntimeError):
    """Backup or restore input failed a security precondition."""


# 业务意图：Encrypted backup authentication or integrity validation failed.
class BackupAuthenticationError(BackupSecurityError):
    """Encrypted backup authentication or integrity validation failed."""


# 业务意图：Validated local backup KEK and its non-secret stable identifier.
@dataclass(frozen=True)
class BackupKey:
    """Validated local backup KEK and its non-secret stable identifier."""

    # 准备 material，作为当前流程的中间状态或输出数据。
    material: bytes = field(repr=False)
    # 准备 key_id，作为当前流程的中间状态或输出数据。
    key_id: str
    # 准备 source_path，作为当前流程的中间状态或输出数据。
    source_path: Path


# 业务意图：Integrity and AEAD metadata produced while encrypting a byte stream.
@dataclass(frozen=True)
class EncryptedStreamResult:
    """Integrity and AEAD metadata produced while encrypting a byte stream."""

    # 准备 plaintext_sha256，作为当前流程的中间状态或输出数据。
    plaintext_sha256: str
    # 准备 ciphertext_sha256，作为当前流程的中间状态或输出数据。
    ciphertext_sha256: str
    # 准备 plaintext_bytes，作为当前流程的中间状态或输出数据。
    plaintext_bytes: int
    # 准备 ciphertext_bytes，作为当前流程的中间状态或输出数据。
    ciphertext_bytes: int
    # 准备 nonce，作为当前流程的中间状态或输出数据。
    nonce: bytes
    # 准备 tag，作为当前流程的中间状态或输出数据。
    tag: bytes


# 业务意图：Integrity metadata calculated during authenticated decryption.
@dataclass(frozen=True)
class DecryptedStreamResult:
    """Integrity metadata calculated during authenticated decryption."""

    # 准备 plaintext_sha256，作为当前流程的中间状态或输出数据。
    plaintext_sha256: str
    # 准备 ciphertext_sha256，作为当前流程的中间状态或输出数据。
    ciphertext_sha256: str
    # 准备 plaintext_bytes，作为当前流程的中间状态或输出数据。
    plaintext_bytes: int
    # 准备 ciphertext_bytes，作为当前流程的中间状态或输出数据。
    ciphertext_bytes: int


# 业务意图：为维护工具提供 方法 _is_within 的输入处理、校验或结果生成。
def _is_within(path: Path, root: Path) -> bool:
    """为维护工具提供 方法 _is_within 的输入处理、校验或结果生成。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 relative_to 完成当前阶段的外部交互或状态处理。
        path.relative_to(root)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return True


# 业务意图：校验 方法 _validate_mysql_identifier 负责的输入或发布约束，并在不满足时报告失败。
def _validate_mysql_identifier(value: str, *, label: str = "database") -> str:
    """校验 方法 _validate_mysql_identifier 负责的输入或发布约束，并在不满足时报告失败。"""
    # 根据 not MYSQL_IDENTIFIER.fullmatch(value) 选择对应业务分支。
    if not MYSQL_IDENTIFIER.fullmatch(value):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError(f"{label} must match {MYSQL_IDENTIFIER.pattern!r}; got {value!r}")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


def _quote_mysql_identifier(value: str, *, label: str) -> str:
    """Quote a MySQL identifier after checking the recovery tool's allowlist."""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return f"`{_validate_mysql_identifier(value, label=label)}`"


# 业务意图：为维护工具提供 方法 _resolve_backup_key_file 的输入处理、校验或结果生成。
def _resolve_backup_key_file(
    cli_value: str | Path | None,
    *,
    environ: Mapping[str, str] | None = None,
) -> Path:
    """为维护工具提供 方法 _resolve_backup_key_file 的输入处理、校验或结果生成。"""
    # 准备 environment，作为当前流程的中间状态或输出数据。
    environment = os.environ if environ is None else environ
    # 调用 get 获取 env_value，供后续业务分支继续处理。
    env_value = environment.get(BACKUP_KEY_FILE_ENV)
    # 根据 cli_value and env_value 选择对应业务分支。
    if cli_value and env_value:
        # 调用 resolve 获取 cli_resolved，供后续业务分支继续处理。
        cli_resolved = Path(cli_value).expanduser().resolve()
        # 调用 resolve 获取 env_resolved，供后续业务分支继续处理。
        env_resolved = Path(env_value).expanduser().resolve()
        # 根据 cli_resolved != env_resolved 选择对应业务分支。
        if cli_resolved != env_resolved:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise BackupSecurityError(f"--backup-key-file conflicts with {BACKUP_KEY_FILE_ENV}")

    # 准备 selected，作为当前流程的中间状态或输出数据。
    selected = cli_value or env_value
    # 根据 not selected 选择对应业务分支。
    if not selected:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError(f"configure --backup-key-file or {BACKUP_KEY_FILE_ENV}")

    # 调用 expanduser 获取 candidate，供后续业务分支继续处理。
    candidate = Path(selected).expanduser()
    # 调用 Path 获取 lexical，供后续业务分支继续处理。
    lexical = Path(os.path.abspath(candidate))
    # 根据 candidate.is_symlink() 选择对应业务分支。
    if candidate.is_symlink():
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError("backup key file must not be a symbolic link")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 resolve 获取 resolved，供后续业务分支继续处理。
        resolved = candidate.resolve(strict=True)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except OSError as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError("backup key file is missing or unreadable") from exc
    # 根据 not resolved.is_file() 选择对应业务分支。
    if not resolved.is_file():
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError("backup key path must be a regular file")

    # 调用 resolve 获取 workspace，供后续业务分支继续处理。
    workspace = PROJECT_ROOT.resolve()
    # 调用 resolve 获取 local_secret_root，供后续业务分支继续处理。
    local_secret_root = LOCAL_SECRET_ROOT.resolve()
    # 准备 in_workspace，作为当前流程的中间状态或输出数据。
    in_workspace = _is_within(lexical, workspace) or _is_within(
        resolved,
        workspace,
    )
    # 准备 in_local_secret_root，作为当前流程的中间状态或输出数据。
    in_local_secret_root = _is_within(lexical, local_secret_root) and _is_within(
        resolved,
        local_secret_root,
    )
    # 根据 in_workspace and (not in_local_secret_root) 选择对应业务分支。
    if in_workspace and not in_local_secret_root:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError("backup key file must live outside Git or under ignored var/secrets")
    # 根据 resolved.stat().st_size > MAX_KEY_FILE_BYTES 选择对应业务分支。
    if resolved.stat().st_size > MAX_KEY_FILE_BYTES:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError("backup key file is unexpectedly large")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return resolved


# 业务意图：为维护工具提供 方法 _looks_weak_key 的输入处理、校验或结果生成。
def _looks_weak_key(material: bytes) -> bool:
    """为维护工具提供 方法 _looks_weak_key 的输入处理、校验或结果生成。"""
    # 根据 len(set(material)) < 16 选择对应业务分支。
    if len(set(material)) < 16:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return True
    # 遍历 (1, 2, 4, 8, 16)，逐项执行当前集合的处理逻辑。
    for period in (1, 2, 4, 8, 16):
        # 根据 material == material[:period] * (len(material) // period) 选择对应业务分支。
        if material == material[:period] * (len(material) // period):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return True
    # 准备 increments，作为当前流程的中间状态或输出数据。
    increments = {(material[index + 1] - material[index]) % 256 for index in range(len(material) - 1)}
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return len(increments) == 1


# 业务意图：校验 方法 _validate_key_id 负责的输入或发布约束，并在不满足时报告失败。
def _validate_key_id(value: str) -> str:
    """校验 方法 _validate_key_id 负责的输入或发布约束，并在不满足时报告失败。"""
    # 根据 not KEY_ID_PATTERN.fullmatch(value) 选择对应业务分支。
    if not KEY_ID_PATTERN.fullmatch(value):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError(f"key_id must match {KEY_ID_PATTERN.pattern!r}; got {value!r}")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：为维护工具提供 方法 backup_key_metadata_path 的输入处理、校验或结果生成。
def backup_key_metadata_path(key_path: Path) -> Path:
    """为维护工具提供 方法 backup_key_metadata_path 的输入处理、校验或结果生成。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return key_path.with_name(f"{key_path.name}.meta.json")


# 业务意图：为维护工具提供 方法 _key_id_from_metadata 的输入处理、校验或结果生成。
def _key_id_from_metadata(path: Path, material: bytes) -> str | None:
    """为维护工具提供 方法 _key_id_from_metadata 的输入处理、校验或结果生成。"""
    # 调用 backup_key_metadata_path 获取 metadata_path，供后续业务分支继续处理。
    metadata_path = backup_key_metadata_path(path)
    # 根据 not metadata_path.exists() 选择对应业务分支。
    if not metadata_path.exists():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 根据 metadata_path.is_symlink() 选择对应业务分支。
    if metadata_path.is_symlink():
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError("backup key metadata must not be a symbolic link")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 根据 metadata_path.stat().st_size > MAX_KEY_FILE_BYTES 选择对应业务分支。
        if metadata_path.stat().st_size > MAX_KEY_FILE_BYTES:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise BackupSecurityError("backup key metadata is unexpectedly large")
        # 调用 loads 获取 metadata，供后续业务分支继续处理。
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError("backup key metadata is invalid") from exc
    # 根据 not isinstance(metadata, dict) 选择对应业务分支。
    if not isinstance(metadata, dict):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError("backup key metadata root must be an object")
    # 根据 metadata.get('format') != BACKUP_KEY_METADATA_FORMAT 选择对应业务分支。
    if metadata.get("format") != BACKUP_KEY_METADATA_FORMAT:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError("unsupported backup key metadata format")
    # 调用 hexdigest 获取 expected_sha256，供后续业务分支继续处理。
    expected_sha256 = hashlib.sha256(material).hexdigest()
    # 根据 metadata.get('key_sha256') != expected_sha256 选择对应业务分支。
    if metadata.get("key_sha256") != expected_sha256:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError("backup key metadata does not match key material")
    # 调用 get 获取 key_id，供后续业务分支继续处理。
    key_id = metadata.get("key_id")
    # 根据 not isinstance(key_id, str) 选择对应业务分支。
    if not isinstance(key_id, str):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError("backup key metadata key_id is missing")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _validate_key_id(key_id)


# 业务意图：Load a strong base64 32-byte KEK from a Git-external file.
def load_backup_key(
    cli_value: str | Path | None,
    *,
    environ: Mapping[str, str] | None = None,
) -> BackupKey:
    """Load a strong base64 32-byte KEK from a Git-external file."""

    # 调用 _resolve_backup_key_file 获取 path，供后续业务分支继续处理。
    path = _resolve_backup_key_file(cli_value, environ=environ)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 strip 获取 encoded，供后续业务分支继续处理。
        encoded = path.read_bytes().strip()
        # 调用 b64decode 获取 material，供后续业务分支继续处理。
        material = base64.b64decode(encoded, validate=True)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (OSError, ValueError) as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError("backup key file must contain only valid base64") from exc
    # 根据 len(material) != 32 选择对应业务分支。
    if len(material) != 32:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError("backup KEK must decode to exactly 32 bytes")
    # 根据 _looks_weak_key(material) 选择对应业务分支。
    if _looks_weak_key(material):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError("backup KEK failed the weak-key safety check")

    # 准备 fingerprint，作为当前流程的中间状态或输出数据。
    fingerprint = hashlib.sha256(material).hexdigest()[:20]
    # 调用 _key_id_from_metadata 获取 key_id，供后续业务分支继续处理。
    key_id = _key_id_from_metadata(path, material)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return BackupKey(
        material=material,
        key_id=key_id or f"backup-kek-sha256-{fingerprint}",
        source_path=path,
    )


# 业务意图：Return the exact public fields authenticated as AES-GCM AAD.
def backup_aad_fields(
    *,
    database: str,
    created_at: str,
    key_id: str,
) -> dict[str, object]:
    """Return the exact public fields authenticated as AES-GCM AAD."""

    # 调用 _validate_mysql_identifier 完成当前阶段的外部交互或状态处理。
    _validate_mysql_identifier(database)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "database": database,
        "created_at": created_at,
        "format": STREAM_AAD_FORMAT,
        "key_id": key_id,
    }


# 业务意图：为维护工具提供 方法 canonical_backup_aad 的输入处理、校验或结果生成。
def canonical_backup_aad(fields: Mapping[str, object]) -> bytes:
    """为维护工具提供 方法 canonical_backup_aad 的输入处理、校验或结果生成。"""
    # 准备 required，作为当前流程的中间状态或输出数据。
    required = {"database", "created_at", "format", "key_id"}
    # 根据 set(fields) != required 选择对应业务分支。
    if set(fields) != required:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError("backup AAD fields are incomplete or unexpected")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return json.dumps(
        dict(fields),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


# 业务意图：Stream plaintext into AES-256-GCM ciphertext without disk plaintext.
def encrypt_stream(
    source: IO[bytes],
    destination: IO[bytes],
    *,
    key: BackupKey,
    aad: bytes,
    max_bytes: int | None = None,
) -> EncryptedStreamResult:
    """Stream plaintext into AES-256-GCM ciphertext without disk plaintext."""

    # 调用 token_bytes 获取 nonce，供后续业务分支继续处理。
    nonce = secrets.token_bytes(12)
    # 调用 encryptor 获取 encryptor，供后续业务分支继续处理。
    encryptor = Cipher(
        algorithms.AES(key.material),
        modes.GCM(nonce),
    ).encryptor()
    # 调用 authenticate_additional_data 完成当前阶段的外部交互或状态处理。
    encryptor.authenticate_additional_data(aad)
    # 调用 sha256 获取 plaintext_hash，供后续业务分支继续处理。
    plaintext_hash = hashlib.sha256()
    # 调用 sha256 获取 ciphertext_hash，供后续业务分支继续处理。
    ciphertext_hash = hashlib.sha256()
    # 准备 plaintext_bytes，作为当前流程的中间状态或输出数据。
    plaintext_bytes = 0
    # 准备 ciphertext_bytes，作为当前流程的中间状态或输出数据。
    ciphertext_bytes = 0

    # 持续处理当前状态，直到业务退出条件成立。
    while True:
        # 调用 read 获取 chunk，供后续业务分支继续处理。
        chunk = source.read(STREAM_CHUNK_SIZE)
        # 根据 not chunk 选择对应业务分支。
        if not chunk:
            # 根据当前条件调整循环控制流。
            break
        # 调用 update 完成当前阶段的外部交互或状态处理。
        plaintext_hash.update(chunk)
        # 调用 len 获取 plaintext_bytes，供后续业务分支继续处理。
        plaintext_bytes += len(chunk)
        # 导出和附件共享总字节预算，源文件增长也不能绕过限制。
        if max_bytes is not None and plaintext_bytes > max_bytes:
            # 终止 encrypt_stream 此条失败路径，将异常交给调用方决定后续处理
            raise BackupSecurityError("backup plaintext byte budget exceeded")
        # 调用 update 获取 encrypted，供后续业务分支继续处理。
        encrypted = encryptor.update(chunk)
        # 根据 encrypted 选择对应业务分支。
        if encrypted:
            # 调用 write 完成当前阶段的外部交互或状态处理。
            destination.write(encrypted)
            # 调用 update 完成当前阶段的外部交互或状态处理。
            ciphertext_hash.update(encrypted)
            # 调用 len 获取 ciphertext_bytes，供后续业务分支继续处理。
            ciphertext_bytes += len(encrypted)

    # 调用 finalize 获取 final，供后续业务分支继续处理。
    final = encryptor.finalize()
    # 根据 final 选择对应业务分支。
    if final:
        # 调用 write 完成当前阶段的外部交互或状态处理。
        destination.write(final)
        # 调用 update 完成当前阶段的外部交互或状态处理。
        ciphertext_hash.update(final)
        # 调用 len 获取 ciphertext_bytes，供后续业务分支继续处理。
        ciphertext_bytes += len(final)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return EncryptedStreamResult(
        plaintext_sha256=plaintext_hash.hexdigest(),
        ciphertext_sha256=ciphertext_hash.hexdigest(),
        plaintext_bytes=plaintext_bytes,
        ciphertext_bytes=ciphertext_bytes,
        nonce=nonce,
        tag=encryptor.tag,
    )


# 业务意图：Authenticate/decrypt ciphertext, optionally streaming plaintext onward.
def decrypt_stream(
    source: IO[bytes],
    *,
    key: BackupKey,
    aad: bytes,
    nonce: bytes,
    tag: bytes,
    destination: IO[bytes] | None = None,
) -> DecryptedStreamResult:
    """Authenticate/decrypt ciphertext, optionally streaming plaintext onward."""

    # 依赖 cryptography 的正式接口处理加密材料与真实性校验
    from cryptography.exceptions import InvalidTag

    # 根据 len(nonce) != 12 or len(tag) != 16 选择对应业务分支。
    if len(nonce) != 12 or len(tag) != 16:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupAuthenticationError("invalid AES-GCM nonce or tag length")
    # 调用 decryptor 获取 decryptor，供后续业务分支继续处理。
    decryptor = Cipher(
        algorithms.AES(key.material),
        modes.GCM(nonce, tag),
    ).decryptor()
    # 调用 authenticate_additional_data 完成当前阶段的外部交互或状态处理。
    decryptor.authenticate_additional_data(aad)
    # 调用 sha256 获取 plaintext_hash，供后续业务分支继续处理。
    plaintext_hash = hashlib.sha256()
    # 调用 sha256 获取 ciphertext_hash，供后续业务分支继续处理。
    ciphertext_hash = hashlib.sha256()
    # 准备 plaintext_bytes，作为当前流程的中间状态或输出数据。
    plaintext_bytes = 0
    # 准备 ciphertext_bytes，作为当前流程的中间状态或输出数据。
    ciphertext_bytes = 0

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 持续处理当前状态，直到业务退出条件成立。
        while True:
            # 调用 read 获取 chunk，供后续业务分支继续处理。
            chunk = source.read(STREAM_CHUNK_SIZE)
            # 根据 not chunk 选择对应业务分支。
            if not chunk:
                # 根据当前条件调整循环控制流。
                break
            # 调用 update 完成当前阶段的外部交互或状态处理。
            ciphertext_hash.update(chunk)
            # 调用 len 获取 ciphertext_bytes，供后续业务分支继续处理。
            ciphertext_bytes += len(chunk)
            # 调用 update 获取 plaintext，供后续业务分支继续处理。
            plaintext = decryptor.update(chunk)
            # 根据 plaintext 选择对应业务分支。
            if plaintext:
                # 调用 update 完成当前阶段的外部交互或状态处理。
                plaintext_hash.update(plaintext)
                # 调用 len 获取 plaintext_bytes，供后续业务分支继续处理。
                plaintext_bytes += len(plaintext)
                # 根据 destination is not None 选择对应业务分支。
                if destination is not None:
                    # 调用 write 完成当前阶段的外部交互或状态处理。
                    destination.write(plaintext)
        # 调用 finalize 获取 final，供后续业务分支继续处理。
        final = decryptor.finalize()
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except InvalidTag as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupAuthenticationError("backup authentication failed; wrong key, AAD, tag, or ciphertext") from exc
    # 根据 final 选择对应业务分支。
    if final:
        # 调用 update 完成当前阶段的外部交互或状态处理。
        plaintext_hash.update(final)
        # 调用 len 获取 plaintext_bytes，供后续业务分支继续处理。
        plaintext_bytes += len(final)
        # 根据 destination is not None 选择对应业务分支。
        if destination is not None:
            # 调用 write 完成当前阶段的外部交互或状态处理。
            destination.write(final)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return DecryptedStreamResult(
        plaintext_sha256=plaintext_hash.hexdigest(),
        ciphertext_sha256=ciphertext_hash.hexdigest(),
        plaintext_bytes=plaintext_bytes,
        ciphertext_bytes=ciphertext_bytes,
    )


# 业务意图：为维护工具提供 方法 _find_mysql_tool 的输入处理、校验或结果生成。
def _find_mysql_tool(name: str) -> str:
    """为维护工具提供 方法 _find_mysql_tool 的输入处理、校验或结果生成。"""
    # 调用 which 获取 executable，供后续业务分支继续处理。
    executable = shutil.which(name)
    # 根据 executable 选择对应业务分支。
    if executable:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return executable
    # 遍历 ('9.0', '8.4', '8.0')，逐项执行当前集合的处理逻辑。
    for version in ("9.0", "8.4", "8.0"):
        # 调用 Path 获取 candidate，供后续业务分支继续处理。
        candidate = Path(f"C:/Program Files/MySQL/MySQL Server {version}/bin/{name}.exe")
        # 根据 candidate.exists() 选择对应业务分支。
        if candidate.exists():
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return str(candidate)
    # 显式终止当前流程并向上层传递可识别的错误。
    raise RuntimeError(f"{name} was not found; install the MySQL client tools")


# 业务意图：Keep credentials out of process arguments.
def _client_env() -> dict[str, str]:
    """Keep credentials out of process arguments."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return client_environment(current_connection().password)


# 业务意图：Build maintenance client arguments with the configured connection.
def _mysql_args(executable: str) -> list[str]:
    """Build maintenance client arguments with the configured connection."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    connection = current_connection()
    # 将 client_arguments、executable、connection.host、connectio… 交还调用方，作为 _mysql_args 的处理结果
    return client_arguments(
        executable,
        host=connection.host,
        port=connection.port,
        user=connection.user,
        options=(
            "--no-defaults",
            "--protocol=TCP",
            *(("--ssl-mode=VERIFY_IDENTITY", f"--ssl-ca={connection.ssl_ca}") if connection.ssl_ca else ()),
        ),
    )


# 业务意图：Execute maintenance SQL and preserve the existing stderr-only error policy.
def _run_sql(executable: str, sql: str) -> None:
    """Execute maintenance SQL and preserve the existing stderr-only error policy."""
    # 调用 execute_sql 获取 result，供后续业务分支继续处理。
    result = execute_sql(_mysql_args(executable), sql, _client_env())
    # 根据 result.returncode != 0 选择对应业务分支。
    if result.returncode != 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError(result.stderr.strip() or "mysql client failed")


# 业务意图：为维护工具提供 方法 _connect 的输入处理、校验或结果生成。
def _connect(*, database: str | None = None) -> pymysql.connections.Connection:
    """为维护工具提供 方法 _connect 的输入处理、校验或结果生成。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    connection = current_connection()
    # 将 pymysql.connect、connection.host、connection.port、conne… 交还调用方，作为 _connect 的处理结果
    return pymysql.connect(
        host=connection.host,
        port=connection.port,
        user=connection.user,
        password=connection.password,
        database=database,
        charset="utf8mb4",
        autocommit=True,
        connect_timeout=10,
        read_timeout=300,
        write_timeout=300,
        ssl={"ca": connection.ssl_ca, "check_hostname": True} if connection.ssl_ca else None,
    )


# 业务意图：为维护工具提供 方法 _collect_stderr 的输入处理、校验或结果生成。
def _collect_stderr(process) -> tuple[Thread, bytearray]:
    """为维护工具提供 方法 _collect_stderr 的输入处理、校验或结果生成。"""
    # 调用 bytearray 获取 collected，供后续业务分支继续处理。
    collected = bytearray()

    # 业务意图：为维护工具提供 方法 drain 的输入处理、校验或结果生成。
    def drain() -> None:
        """为维护工具提供 方法 drain 的输入处理、校验或结果生成。"""
        # 根据 process.stderr is None 选择对应业务分支。
        if process.stderr is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 持续处理当前状态，直到业务退出条件成立。
        while True:
            # 调用 read 获取 chunk，供后续业务分支继续处理。
            chunk = process.stderr.read(65536)
            # 根据 not chunk 选择对应业务分支。
            if not chunk:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return
            # 准备 remaining，作为当前流程的中间状态或输出数据。
            remaining = MAX_STDERR_BYTES - len(collected)
            # 根据 remaining > 0 选择对应业务分支。
            if remaining > 0:
                # 调用 extend 完成当前阶段的外部交互或状态处理。
                collected.extend(chunk[:remaining])

    # 调用 Thread 获取 thread，供后续业务分支继续处理。
    thread = Thread(target=drain, name="mysql-stderr-drain", daemon=True)
    # 调用 start 完成当前阶段的外部交互或状态处理。
    thread.start()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return thread, collected


# 业务意图：为维护工具提供 方法 _terminate_process 的输入处理、校验或结果生成。
def _terminate_process(process) -> None:
    """为维护工具提供 方法 _terminate_process 的输入处理、校验或结果生成。"""
    # 根据 process.poll() is None 选择对应业务分支。
    if process.poll() is None:
        # 调用 kill 完成当前阶段的外部交互或状态处理。
        process.kill()
    # 调用 wait 完成当前阶段的外部交互或状态处理。
    process.wait()


# 业务意图：Stream mysqldump stdout directly to an authenticated ciphertext file.
def _dump_database_encrypted(
    database: str,
    destination: Path,
    *,
    backup_key: BackupKey,
    aad: bytes,
    max_bytes: int | None = None,
) -> EncryptedStreamResult:
    """Stream mysqldump stdout directly to an authenticated ciphertext file."""

    # 调用 _find_mysql_tool 获取 executable，供后续业务分支继续处理。
    executable = _find_mysql_tool("mysqldump")
    # 准备 args，作为当前流程的中间状态或输出数据。
    args = [
        *_mysql_args(executable),
        "--single-transaction",
        "--routines",
        "--events",
        "--triggers",
        "--hex-blob",
        "--set-gtid-purged=OFF",
        database,
    ]
    # 调用 Popen 获取 process，供后续业务分支继续处理。
    process = subprocess.Popen(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=_client_env(),
        shell=False,
    )
    # 调用 _collect_stderr 获取 (stderr_thread, stderr_bytes)，供后续业务分支继续处理。
    stderr_thread, stderr_bytes = _collect_stderr(process)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 根据 process.stdout is None 选择对应业务分支。
        if process.stdout is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("mysqldump stdout pipe was not created")
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with destination.open("xb") as encrypted_file:
            # 调用 encrypt_stream 获取 result，供后续业务分支继续处理。
            result = encrypt_stream(
                process.stdout,
                encrypted_file,
                key=backup_key,
                aad=aad,
                max_bytes=max_bytes,
            )
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            encrypted_file.flush()
            # 调用 fsync 完成当前阶段的外部交互或状态处理。
            os.fsync(encrypted_file.fileno())
        # 调用 wait 获取 return_code，供后续业务分支继续处理。
        return_code = process.wait()
        # 调用 join 完成当前阶段的外部交互或状态处理。
        stderr_thread.join()
        # 根据 return_code != 0 选择对应业务分支。
        if return_code != 0:
            # 调用 strip 获取 error，供后续业务分支继续处理。
            error = stderr_bytes.decode("utf-8", errors="replace").strip()
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError(error or "mysqldump failed")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return result
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BaseException:
        # 调用 _terminate_process 完成当前阶段的外部交互或状态处理。
        _terminate_process(process)
        # 调用 join 完成当前阶段的外部交互或状态处理。
        stderr_thread.join()
        # 调用 unlink 完成当前阶段的外部交互或状态处理。
        destination.unlink(missing_ok=True)
        # 显式终止当前流程并向上层传递可识别的错误。
        raise
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 根据 process.stdout is not None 选择对应业务分支。
        if process.stdout is not None:
            # 调用 close 完成当前阶段的外部交互或状态处理。
            process.stdout.close()
        # 根据 process.stderr is not None 选择对应业务分支。
        if process.stderr is not None:
            # 调用 close 完成当前阶段的外部交互或状态处理。
            process.stderr.close()


@dataclass(frozen=True)
class MySQLConnection:
    """Explicit database endpoint; passwords never appear in repr or command arguments."""

    # 连接身份与凭据分开，恢复计划中的口令仅引用环境变量。
    host: str
    # 固定 port 的字段类型边界，供构造与后续校验保持一致
    port: int
    # 固定 user 的字段类型边界，供构造与后续校验保持一致
    user: str
    # 经 field 取得 password，供 database_backup 后续步骤使用
    password: str = field(repr=False)
    # 远程端点的 CA 路径由恢复计划校验，本机回环连接可省略。
    ssl_ca: str | None = None


# 经 ContextVar 取得 _CONNECTION，供 database_backup 后续步骤使用
_CONNECTION: ContextVar[MySQLConnection | None] = ContextVar("backup_mysql_connection", default=None)


def current_connection() -> MySQLConnection:
    """Require an explicit source or target from the reviewed plan."""
    connection = _CONNECTION.get()
    if connection is None:
        raise BackupSecurityError("MySQL connection must be selected by the recovery plan")
    return connection


@contextmanager
def use_connection(connection: MySQLConnection) -> Iterator[None]:
    """Scope all shared MySQL helpers to one endpoint without mutating application settings."""
    # 无论验证、导出或导入如何退出，都恢复之前的连接上下文。
    token = _CONNECTION.set(connection)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 空值
        yield
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 _CONNECTION.reset 完成 use_connection 此阶段的边界操作
        _CONNECTION.reset(token)
