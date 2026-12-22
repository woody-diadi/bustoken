"""Application contracts for fail-closed credential secret access.

The public objects in this module deliberately exclude ciphertext, wrapped
keys, fingerprints, and plaintext from their representations.  A caller may
log an audit result or an application error, but must never log a repository
record or the contents of a :class:`SecretLease`.

fail-closed 凭证密钥访问的应用契约。

公开对象的 repr 刻意排除 ciphertext、wrapped_key、fingerprint 与明文；
可记录审计结果或应用错误，但不得日志输出仓储记录或 SecretLease 内容。

凭证类型（credential_type）与用途（purpose）经策略白名单约束；
敏感字段在 dataclass 上使用 field(repr=False) 标注。
"""

# 模块说明：实现 contracts 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Iterable, Mapping 依赖，使 contracts 使用标准接口完成其职责
from collections.abc import Iterable, Mapping

# 装配 dataclass, field 依赖，使 contracts 使用标准接口完成其职责
from dataclasses import dataclass, field

# 装配 UTC, datetime 依赖，使 contracts 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 hmac 依赖，使 contracts 使用标准接口完成其职责
import hmac

# 装配 re 依赖，使 contracts 使用标准接口完成其职责
import re

# 装配 MappingProxyType 依赖，使 contracts 使用标准接口完成其职责
from types import MappingProxyType

# 装配 Protocol 依赖，使 contracts 使用标准接口完成其职责
from typing import Protocol

# 复用共享边界 app.domains.credentials.envelope，避免在本模块复制其规则
from app.domains.credentials.envelope import SecretEnvelope

# 复用共享边界 app.utils.validation，避免在本模块复制其规则
from app.utils.validation import positive_int as _positive_int


# 调用 compile 获取 _CANONICAL_NAME_RE，供后续业务分支继续处理。
_CANONICAL_NAME_RE = re.compile(r"[a-z][a-z0-9_]{0,63}")
# 调用 compile 获取 _PURPOSE_RE，供后续业务分支继续处理。
_PURPOSE_RE = re.compile(r"[a-z][a-z0-9_]{0,31}")
# 调用 compile 获取 _REASON_CODE_RE，供后续业务分支继续处理。
_REASON_CODE_RE = re.compile(r"[a-z][a-z0-9_.-]{0,127}")
# 调用 compile 获取 _KEY_ID_RE，供后续业务分支继续处理。
_KEY_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}")
# 调用 compile 获取 _FINGERPRINT_KEY_ID_RE，供后续业务分支继续处理。
_FINGERPRINT_KEY_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,254}")
# 调用 frozenset 获取 _CREDENTIAL_STATUSES，供后续业务分支继续处理。
_CREDENTIAL_STATUSES = frozenset({"active", "disabled", "reauth_required", "unreadable", "revoked"})
# 调用 frozenset 获取 _MIGRATION_SOURCES，供后续业务分支继续处理。
_MIGRATION_SOURCES = frozenset({"native_v2", "fernet_v1", "plaintext_legacy"})


# 业务意图：校验 lower_snake_case 规范名。
def _canonical_name(value: object, field_name: str) -> str:
    """校验 lower_snake_case 规范名。"""
    # 根据 not isinstance(value, str) or not _CANONICAL_NAME_RE.fullmatch(value) 选择对应业务分支。
    if not isinstance(value, str) or not _CANONICAL_NAME_RE.fullmatch(value):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be a canonical lower_snake_case name")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：校验密钥用途名（更短的 snake_case）。
def _purpose(value: object) -> str:
    """校验密钥用途名（更短的 snake_case）。"""
    # 根据 not isinstance(value, str) or not _PURPOSE_RE.fullmatch(value) 选择对应业务分支。
    if not isinstance(value, str) or not _PURPOSE_RE.fullmatch(value):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("purpose must be a canonical lower_snake_case name")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：Exact persisted ownership boundary used in every repository predicate.
@dataclass(frozen=True)
class CredentialScope:
    """Exact persisted ownership boundary used in every repository predicate.

    每条仓储谓词使用的精确所有权边界（多租户隔离）。

    """

    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int | None

    # 业务意图：校验 system/enterprise 两种 scope 的不变式。
    def __post_init__(self) -> None:
        """校验 system/enterprise 两种 scope 的不变式。"""
        # 根据 self.scope_key == 'system' 选择对应业务分支。
        if self.scope_key == "system":
            # 根据 self.enterprise_id is not None 选择对应业务分支。
            if self.enterprise_id is not None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("system credential scope must have enterprise_id=None")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 调用 _positive_int 获取 enterprise_id，供后续业务分支继续处理。
        enterprise_id = _positive_int(self.enterprise_id, "enterprise_id")
        # 根据 self.scope_key != f'enterprise:{enterprise_id}' 选择对应业务分支。
        if self.scope_key != f"enterprise:{enterprise_id}":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("enterprise credential scope_key does not match enterprise_id")

    # 业务意图：构造系统级作用域（enterprise_id 必须为 None）。
    @classmethod
    def system(cls) -> CredentialScope:
        """构造系统级作用域（enterprise_id 必须为 None）。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return cls(scope_key="system", enterprise_id=None)

    # 业务意图：构造企业作用域，scope_key 形如 enterprise:{id}。
    @classmethod
    def enterprise(cls, enterprise_id: int) -> CredentialScope:
        """构造企业作用域，scope_key 形如 enterprise:{id}。"""
        # 调用 _positive_int 获取 normalized，供后续业务分支继续处理。
        normalized = _positive_int(enterprise_id, "enterprise_id")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return cls(scope_key=f"enterprise:{normalized}", enterprise_id=normalized)


# 业务意图：Canonical type and purpose bound into the envelope AAD.
@dataclass(frozen=True)
class CredentialSecretBinding:
    """Canonical type and purpose bound into the envelope AAD.

    写入信封 AAD 的规范类型与用途绑定。

    Attributes:
        credential_type: 凭证类型（如 provider_api_key）。
        purpose: 密钥用途（如 api_key、client_secret）。

    """

    # 准备 credential_type，作为当前流程的中间状态或输出数据。
    credential_type: str
    # 准备 purpose，作为当前流程的中间状态或输出数据。
    purpose: str

    # 业务意图：规范化并校验 credential_type 与 purpose。
    def __post_init__(self) -> None:
        """规范化并校验 credential_type 与 purpose。"""
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "credential_type",
            _canonical_name(self.credential_type, "credential_type"),
        )
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "purpose", _purpose(self.purpose))


# 业务意图：Opaque reference needed to retrieve one active secret version.
@dataclass(frozen=True)
class CredentialSecretReference:
    """Opaque reference needed to retrieve one active secret version.

    检索某一活动密钥版本所需的不透明引用。

    """

    # 准备 scope，作为当前流程的中间状态或输出数据。
    scope: CredentialScope
    # 准备 credential_id，作为当前流程的中间状态或输出数据。
    credential_id: int
    # 准备 binding，作为当前流程的中间状态或输出数据。
    binding: CredentialSecretBinding

    # 业务意图：校验 credential_id 为正整数。
    def __post_init__(self) -> None:
        """校验 credential_id 为正整数。"""
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "credential_id",
            _positive_int(self.credential_id, "credential_id"),
        )


# 业务意图：Non-secret credential root snapshot.
@dataclass(frozen=True)
class CredentialRecord:
    """Non-secret credential root snapshot.

    非密凭证根快照（无 ciphertext/明文）。

    """

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 scope，作为当前流程的中间状态或输出数据。
    scope: CredentialScope
    # 准备 domain，作为当前流程的中间状态或输出数据。
    domain: str
    # 准备 label，作为当前流程的中间状态或输出数据。
    label: str
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: str
    # 准备 version，作为当前流程的中间状态或输出数据。
    version: int
    # 准备 disabled_reason，作为当前流程的中间状态或输出数据。
    disabled_reason: str | None = None

    # 业务意图：校验根记录 id/domain/status/version 约束。
    def __post_init__(self) -> None:
        """校验根记录 id/domain/status/version 约束。"""
        # 调用 _positive_int 完成当前阶段的外部交互或状态处理。
        _positive_int(self.id, "credential_id")
        # 调用 _canonical_name 完成当前阶段的外部交互或状态处理。
        _canonical_name(self.domain, "domain")
        # 根据 self.status not in _CREDENTIAL_STATUSES 选择对应业务分支。
        if self.status not in _CREDENTIAL_STATUSES:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("credential status is invalid")
        # 调用 _positive_int 完成当前阶段的外部交互或状态处理。
        _positive_int(self.version, "credential version")


# 业务意图：Internal active envelope snapshot.
@dataclass(frozen=True)
class CredentialEnvelopeRecord:
    """Internal active envelope snapshot.

    Secret-bearing and encrypted fields are excluded from ``repr``.  This
    record is a repository/application boundary and must not be serialized to
    an API response.

    内部活动信封快照。

    敏感/密文字段通过 repr=False 排除；此记录为仓储/应用边界，禁止序列化到 API。

    """

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 reference，作为当前流程的中间状态或输出数据。
    reference: CredentialSecretReference
    # 准备 key_provider，作为当前流程的中间状态或输出数据。
    key_provider: str
    # 敏感：密文字段禁止进入默认 repr/日志
    envelope: SecretEnvelope = field(repr=False)
    # 准备 fingerprint_key_id，作为当前流程的中间状态或输出数据。
    fingerprint_key_id: str
    # 敏感：指纹虽不可逆，仍不在日志中打印
    secret_fingerprint: bytes = field(repr=False)
    # 准备 migrated_from，作为当前流程的中间状态或输出数据。
    migrated_from: str
    # 准备 migration_batch_id，作为当前流程的中间状态或输出数据。
    migration_batch_id: str | None
    # 准备 version，作为当前流程的中间状态或输出数据。
    version: int

    # 业务意图：校验信封元数据与敏感字段长度（指纹 32 字节）。
    def __post_init__(self) -> None:
        """校验信封元数据与敏感字段长度（指纹 32 字节）。"""
        # 调用 _positive_int 完成当前阶段的外部交互或状态处理。
        _positive_int(self.id, "envelope id")
        # 调用 _canonical_name 完成当前阶段的外部交互或状态处理。
        _canonical_name(self.key_provider, "key_provider")
        # 根据 len(self.key_provider) > 32 选择对应业务分支。
        if len(self.key_provider) > 32:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("key_provider must fit the persisted envelope field")
        # 根据 not isinstance(self.fingerprint_key_id, str) or not _FINGERPRINT_KEY_ID_RE.fullma… 选择对应业务分支。
        if not isinstance(self.fingerprint_key_id, str) or not _FINGERPRINT_KEY_ID_RE.fullmatch(
            self.fingerprint_key_id
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("credential fingerprint_key_id is invalid")
        # 根据 len(self.secret_fingerprint) != 32 选择对应业务分支。
        if len(self.secret_fingerprint) != 32:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("secret fingerprint must be exactly 32 bytes")
        # 根据 self.migrated_from not in _MIGRATION_SOURCES 选择对应业务分支。
        if self.migrated_from not in _MIGRATION_SOURCES:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("credential migration source is invalid")
        # 调用 _positive_int 完成当前阶段的外部交互或状态处理。
        _positive_int(self.version, "envelope version")


# 业务意图：Secret-bearing repository command excluded from normal representations.
@dataclass(frozen=True)
class CredentialEnvelopeWrite:
    """Secret-bearing repository command excluded from normal representations.

    含密写命令，默认表示中排除敏感字段。

    """

    # 准备 reference，作为当前流程的中间状态或输出数据。
    reference: CredentialSecretReference
    # 准备 key_provider，作为当前流程的中间状态或输出数据。
    key_provider: str
    # 调用 field 获取 envelope，供后续业务分支继续处理。
    envelope: SecretEnvelope = field(repr=False)
    # 准备 fingerprint_key_id，作为当前流程的中间状态或输出数据。
    fingerprint_key_id: str
    # 调用 field 获取 secret_fingerprint，供后续业务分支继续处理。
    secret_fingerprint: bytes = field(repr=False)
    # 准备 migrated_from，作为当前流程的中间状态或输出数据。
    migrated_from: str = "native_v2"
    # 准备 migration_batch_id，作为当前流程的中间状态或输出数据。
    migration_batch_id: str | None = None

    # 业务意图：校验写命令中的 provider、指纹与迁移元数据。
    def __post_init__(self) -> None:
        """校验写命令中的 provider、指纹与迁移元数据。"""
        # 调用 _canonical_name 完成当前阶段的外部交互或状态处理。
        _canonical_name(self.key_provider, "key_provider")
        # 根据 len(self.key_provider) > 32 选择对应业务分支。
        if len(self.key_provider) > 32:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("key_provider must fit the persisted envelope field")
        # 根据 not isinstance(self.fingerprint_key_id, str) or not _FINGERPRINT_KEY_ID_RE.fullma… 选择对应业务分支。
        if not isinstance(self.fingerprint_key_id, str) or not _FINGERPRINT_KEY_ID_RE.fullmatch(
            self.fingerprint_key_id
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("credential fingerprint_key_id is invalid")
        # 根据 len(self.secret_fingerprint) != 32 选择对应业务分支。
        if len(self.secret_fingerprint) != 32:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("secret fingerprint must be exactly 32 bytes")
        # 根据 self.migrated_from not in _MIGRATION_SOURCES 选择对应业务分支。
        if self.migrated_from not in _MIGRATION_SOURCES:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("credential migration source is invalid")
        # 根据 self.migration_batch_id is not None and (not self.migration_batch_id or len(self.… 选择对应业务分支。
        if self.migration_batch_id is not None and (
            not self.migration_batch_id
            or len(self.migration_batch_id) > 64
            or any(ord(character) < 0x20 for character in self.migration_batch_id)
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("credential migration batch id is invalid")


# 业务意图：Non-secret rotation candidate that does not guess an AAD credential type.
@dataclass(frozen=True)
class CredentialEnvelopeCandidate:
    """Non-secret rotation candidate that does not guess an AAD credential type.

    非密轮换候选，不猜测 AAD 中的 credential_type。

    """

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 scope，作为当前流程的中间状态或输出数据。
    scope: CredentialScope
    # 准备 credential_id，作为当前流程的中间状态或输出数据。
    credential_id: int
    # 准备 purpose，作为当前流程的中间状态或输出数据。
    purpose: str
    # 准备 key_provider，作为当前流程的中间状态或输出数据。
    key_provider: str
    # 准备 key_id，作为当前流程的中间状态或输出数据。
    key_id: str
    # 准备 version，作为当前流程的中间状态或输出数据。
    version: int

    # 业务意图：校验轮换候选的非密字段。
    def __post_init__(self) -> None:
        """校验轮换候选的非密字段。"""
        # 调用 _positive_int 完成当前阶段的外部交互或状态处理。
        _positive_int(self.id, "envelope id")
        # 调用 _positive_int 完成当前阶段的外部交互或状态处理。
        _positive_int(self.credential_id, "credential_id")
        # 调用 _purpose 完成当前阶段的外部交互或状态处理。
        _purpose(self.purpose)
        # 调用 _canonical_name 完成当前阶段的外部交互或状态处理。
        _canonical_name(self.key_provider, "key_provider")
        # 根据 len(self.key_provider) > 32 选择对应业务分支。
        if len(self.key_provider) > 32:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("key_provider must fit the persisted envelope field")
        # 根据 not isinstance(self.key_id, str) or not _KEY_ID_RE.fullmatch(self.key_id) 选择对应业务分支。
        if not isinstance(self.key_id, str) or not _KEY_ID_RE.fullmatch(self.key_id):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("credential key_id is invalid")
        # 调用 _positive_int 完成当前阶段的外部交互或状态处理。
        _positive_int(self.version, "envelope version")


# 业务意图：Structured, non-secret operation result safe for audit logging.
@dataclass(frozen=True)
class CredentialAuditResult:
    """Structured, non-secret operation result safe for audit logging.

    可安全写入审计日志的结构化非密操作结果。

    """

    # 准备 operation，作为当前流程的中间状态或输出数据。
    operation: str
    # 准备 outcome，作为当前流程的中间状态或输出数据。
    outcome: str
    # 准备 code，作为当前流程的中间状态或输出数据。
    code: str
    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str
    # 准备 credential_id，作为当前流程的中间状态或输出数据。
    credential_id: int | None
    # 准备 purpose，作为当前流程的中间状态或输出数据。
    purpose: str | None
    # 准备 previous_version，作为当前流程的中间状态或输出数据。
    previous_version: int | None = None
    # 准备 active_version，作为当前流程的中间状态或输出数据。
    active_version: int | None = None
    # 准备 key_id，作为当前流程的中间状态或输出数据。
    key_id: str | None = None
    # 调用 field 获取 occurred_at，供后续业务分支继续处理。
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    # 调用 field 获取 details，供后续业务分支继续处理。
    details: Mapping[str, str | int | bool | None] = field(default_factory=dict)

    # 业务意图：校验审计 outcome/code，并冻结 details 映射。
    def __post_init__(self) -> None:
        """校验审计 outcome/code，并冻结 details 映射。"""
        # 根据 self.outcome not in {'succeeded', 'rejected', 'planned', 'noop'} 选择对应业务分支。
        if self.outcome not in {"succeeded", "rejected", "planned", "noop"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("credential audit outcome is invalid")
        # 根据 not _REASON_CODE_RE.fullmatch(self.operation) 选择对应业务分支。
        if not _REASON_CODE_RE.fullmatch(self.operation):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("credential audit operation is invalid")
        # 根据 not _REASON_CODE_RE.fullmatch(self.code) 选择对应业务分支。
        if not _REASON_CODE_RE.fullmatch(self.code):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("credential audit code is invalid")
        # 根据 self.credential_id is not None 选择对应业务分支。
        if self.credential_id is not None:
            # 调用 _positive_int 完成当前阶段的外部交互或状态处理。
            _positive_int(self.credential_id, "credential_id")
        # 根据 self.purpose is not None 选择对应业务分支。
        if self.purpose is not None:
            # 调用 _purpose 完成当前阶段的外部交互或状态处理。
            _purpose(self.purpose)
        # 根据 self.previous_version is not None 选择对应业务分支。
        if self.previous_version is not None:
            # 调用 _positive_int 完成当前阶段的外部交互或状态处理。
            _positive_int(self.previous_version, "previous_version")
        # 根据 self.active_version is not None 选择对应业务分支。
        if self.active_version is not None:
            # 调用 _positive_int 完成当前阶段的外部交互或状态处理。
            _positive_int(self.active_version, "active_version")
        # 调用 dict 获取 safe_details，供后续业务分支继续处理。
        safe_details = dict(self.details)
        # 遍历 safe_details.items()，逐项执行当前集合的处理逻辑。
        for name, value in safe_details.items():
            # 调用 _canonical_name 完成当前阶段的外部交互或状态处理。
            _canonical_name(name, "audit detail name")
            # 根据 not isinstance(value, (str, int, bool, type(None))) 选择对应业务分支。
            if not isinstance(value, (str, int, bool, type(None))):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("credential audit detail value is invalid")
            # 根据 isinstance(value, str) and (len(value) > 255 or any((ord(character) < 32 for char… 选择对应业务分支。
            if isinstance(value, str) and (len(value) > 255 or any(ord(character) < 0x20 for character in value)):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("credential audit detail value is invalid")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "details", MappingProxyType(safe_details))


# 业务意图：Stable fail-closed application error with a non-secret audit payload.
class CredentialVaultError(RuntimeError):
    """Stable fail-closed application error with a non-secret audit payload.

    带非密审计载荷的稳定 fail-closed 应用错误。

    """

    # 准备 default_code，作为当前流程的中间状态或输出数据。
    default_code = "credential_operation_failed"

    # 业务意图：保存非密审计载荷并以 code 作为异常消息。
    def __init__(self, audit: CredentialAuditResult) -> None:
        """保存非密审计载荷并以 code 作为异常消息。"""
        # 准备 self.audit，作为当前流程的中间状态或输出数据。
        self.audit = audit
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(audit.code)

    # 业务意图：仅输出 code 与 credential_id，避免泄漏细节。
    def __repr__(self) -> str:
        """仅输出 code 与 credential_id，避免泄漏细节。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return f"{type(self).__name__}(code={self.audit.code!r}, credential_id={self.audit.credential_id!r})"


# 业务意图：The exact scoped credential or secret was not found.
class CredentialNotFoundError(CredentialVaultError):
    """The exact scoped credential or secret was not found.

    精确 scope 下凭证或密钥不存在。

    """


# 业务意图：A domain/type/purpose combination is not explicitly allowed.
class CredentialPolicyError(CredentialVaultError):
    """A domain/type/purpose combination is not explicitly allowed.

    domain/type/purpose 组合未被显式允许。

    """


# 业务意图：The credential lifecycle state blocks the requested use.
class CredentialStateError(CredentialVaultError):
    """The credential lifecycle state blocks the requested use.

    凭证生命周期状态阻止本次使用。

    """


# 业务意图：An optimistic concurrency compare-and-swap did not win.
class CredentialVersionConflictError(CredentialVaultError):
    """An optimistic concurrency compare-and-swap did not win.

    乐观并发 CAS 未获胜。

    """


# 业务意图：A persisted envelope cannot be safely interpreted or decrypted.
class CredentialUnreadableError(CredentialVaultError):
    """A persisted envelope cannot be safely interpreted or decrypted.

    已持久化信封无法安全解释或解密。

    """


# 业务意图：The configured key provider cannot safely serve the operation.
class CredentialKeyUnavailableError(CredentialVaultError):
    """The configured key provider cannot safely serve the operation.

    配置的密钥提供者无法安全服务本次操作。

    """


# 业务意图：Internal repository conflict translated by the application service.
class CredentialRepositoryConflictError(RuntimeError):
    """Internal repository conflict translated by the application service.

    仓储冲突，由应用服务翻译为领域错误。

    """


# 业务意图：One-way secret fingerprinting with a key independent from the KEK.
class SecretFingerprinter(Protocol):
    """One-way secret fingerprinting with a key independent from the KEK.

    与 KEK 独立的单向密钥指纹协议。

    """

    # 业务意图：Return the logical fingerprint key used for new writes.
    @property
    def active_key_id(self) -> str:
        """Return the logical fingerprint key used for new writes.

        返回新写入使用的逻辑指纹密钥。

        """

    # 业务意图：Return a non-reversible fingerprint using an exact configured key.
    def fingerprint(
        self,
        secret: bytes,
        *,
        key_id: str | None = None,
    ) -> bytes:
        """Return a non-reversible fingerprint using an exact configured key.

        使用精确配置密钥返回不可逆指纹。

        """


# 业务意图：The persisted fingerprint key id is not configured for verification.
class FingerprintKeyUnavailableError(RuntimeError):
    """The persisted fingerprint key id is not configured for verification.

    持久化的 fingerprint_key_id 未配置，无法校验。

    """


# 业务意图：Versioned HMAC keyring that is independent from credential KEKs.
class HMACSHA256Fingerprinter:
    """Versioned HMAC keyring that is independent from credential KEKs.

    版本化 HMAC 密钥环，与凭证 KEK 相互独立。

    """

    # 业务意图：构建与 KEK 独立的指纹密钥环。
    def __init__(
        self,
        keys: Mapping[str, bytes],
        *,
        active_key_id: str,
    ) -> None:
        """构建与 KEK 独立的指纹密钥环。"""
        # 准备 copied，作为当前流程的中间状态或输出数据。
        copied: dict[str, bytes] = {}
        # 遍历 keys.items()，逐项执行当前集合的处理逻辑。
        for raw_key_id, raw_material in keys.items():
            # 根据 not isinstance(raw_key_id, str) or not _FINGERPRINT_KEY_ID_RE.fullmatch(raw_key_i… 选择对应业务分支。
            if not isinstance(raw_key_id, str) or not _FINGERPRINT_KEY_ID_RE.fullmatch(raw_key_id):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("credential fingerprint key id is invalid")
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 bytes 获取 material，供后续业务分支继续处理。
                material = bytes(raw_material)
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except (TypeError, ValueError) as exc:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("credential fingerprint key is invalid") from exc
            # 根据 len(material) < 32 or len(set(material)) < 8 选择对应业务分支。
            if len(material) < 32 or len(set(material)) < 8:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("credential fingerprint key must be at least 32 strong bytes")
            # 准备 copied[raw_key_id]，作为当前流程的中间状态或输出数据。
            copied[raw_key_id] = material
        # 根据 not copied 选择对应业务分支。
        if not copied:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("credential fingerprint keyring must not be empty")
        # 根据 len(set(copied.values())) != len(copied) 选择对应业务分支。
        if len(set(copied.values())) != len(copied):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("credential fingerprint keyring reuses key material")
        # 根据 active_key_id not in copied 选择对应业务分支。
        if active_key_id not in copied:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("active credential fingerprint key is missing")
        # 调用 MappingProxyType 获取 self._keys，供后续业务分支继续处理。
        self._keys = MappingProxyType(copied)
        # 准备 self._active_key_id，作为当前流程的中间状态或输出数据。
        self._active_key_id = active_key_id

    # 业务意图：返回新写入使用的逻辑指纹密钥 ID。
    @property
    def active_key_id(self) -> str:
        """返回新写入使用的逻辑指纹密钥 ID。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._active_key_id

    # 业务意图：对明文做版本化 HMAC-SHA256 指纹（不可逆）。
    def fingerprint(
        self,
        secret: bytes,
        *,
        key_id: str | None = None,
    ) -> bytes:
        """对明文做版本化 HMAC-SHA256 指纹（不可逆）。"""
        # 根据 not isinstance(secret, bytes) or not secret 选择对应业务分支。
        if not isinstance(secret, bytes) or not secret:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("credential secret must be non-empty bytes")
        # 准备 selected_key_id，作为当前流程的中间状态或输出数据。
        selected_key_id = self._active_key_id if key_id is None else key_id
        # 根据 not _FINGERPRINT_KEY_ID_RE.fullmatch(selected_key_id) 选择对应业务分支。
        if not _FINGERPRINT_KEY_ID_RE.fullmatch(selected_key_id):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("credential fingerprint key id is invalid")
        # 调用 get 获取 material，供后续业务分支继续处理。
        material = self._keys.get(selected_key_id)
        # 根据 material is None 选择对应业务分支。
        if material is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise FingerprintKeyUnavailableError("credential fingerprint key is unavailable")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return hmac.digest(
            material,
            # 域分离前缀，避免与其它 HMAC 用途撞密钥
            (b"accounting-v2/credential-fingerprint/v1\x00" + selected_key_id.encode("ascii") + b"\x00" + secret),
            "sha256",
        )

    # 业务意图：脱敏表示指纹密钥环。
    def __repr__(self) -> str:
        """脱敏表示指纹密钥环。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (
            "HMACSHA256Fingerprinter("
            f"active_key_id={self._active_key_id!r}, "
            f"key_count={len(self._keys)}, key_material=<redacted>)"
        )


# 业务意图：Explicit allowlist for domain/type/purpose AAD identities.
class CredentialSecretPolicy(Protocol):
    """Explicit allowlist for domain/type/purpose AAD identities.

    domain/type/purpose AAD 身份的显式白名单协议。

    """

    # 业务意图：Return whether this exact binding is allowed for the domain.
    def allows(self, domain: str, binding: CredentialSecretBinding) -> bool:
        """Return whether this exact binding is allowed for the domain.

        返回该 binding 是否允许用于给定 domain。

        """


# 业务意图：Immutable exact-match credential secret policy.
class StaticCredentialSecretPolicy:
    """Immutable exact-match credential secret policy.

    不可变精确匹配凭证密钥策略。

    """

    # 业务意图：从 (domain, type, purpose) 三元组构建不可变白名单。
    def __init__(self, rules: Iterable[tuple[str, str, str]]) -> None:
        """从 (domain, type, purpose) 三元组构建不可变白名单。"""
        # 调用 set 获取 normalized，供后续业务分支继续处理。
        normalized: set[tuple[str, str, str]] = set()
        # 遍历 rules，逐项执行当前集合的处理逻辑。
        for domain, credential_type, purpose in rules:
            # 调用 add 完成当前阶段的外部交互或状态处理。
            normalized.add(
                (
                    _canonical_name(domain, "domain"),
                    _canonical_name(credential_type, "credential_type"),
                    _purpose(purpose),
                )
            )
        # 根据 not normalized 选择对应业务分支。
        if not normalized:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("credential secret policy must contain at least one rule")
        # 调用 frozenset 获取 self._rules，供后续业务分支继续处理。
        self._rules = frozenset(normalized)

    # 业务意图：判断 domain+binding 是否在白名单中。
    def allows(self, domain: str, binding: CredentialSecretBinding) -> bool:
        """判断 domain+binding 是否在白名单中。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (
            domain,
            binding.credential_type,
            binding.purpose,
        ) in self._rules


# 调用 StaticCredentialSecretPolicy 获取 DEFAULT_CREDENTIAL_SECRET_POLICY，供后续业务分支继续处理。
DEFAULT_CREDENTIAL_SECRET_POLICY = StaticCredentialSecretPolicy(
    {
        ("provider", "provider_api_key", "api_key"),
        ("employee_sso", "employee_sso", "client_secret"),
        ("employee_sso", "employee_sso", "private_key"),
        ("oa", "oa", "app_secret"),
        ("oa", "oa", "webhook_secret"),
        ("content_safety", "content_safety", "api_key"),
        ("content_safety", "content_safety", "client_secret"),
        ("notification", "notification", "smtp_password"),
        ("notification", "notification", "webhook_secret"),
        ("integration", "integration", "api_key"),
        ("integration", "integration", "client_secret"),
        ("integration", "integration", "oauth_token_set"),
        ("system", "system", "client_secret"),
        ("system", "system", "private_key"),
    }
)


# 业务意图：Short-lived plaintext holder with redacted representation and wiping.
class SecretLease:
    """Short-lived plaintext holder with redacted representation and wiping.

    短生命周期明文持有者：脱敏 repr + 可擦除缓冲。

    """

    # 业务意图：拷贝明文到可擦除缓冲区。
    def __init__(self, plaintext: bytes) -> None:
        """拷贝明文到可擦除缓冲区。"""
        # 调用 bytearray 获取 self._buffer，供后续业务分支继续处理。
        self._buffer = bytearray()
        # 准备 self._closed，作为当前流程的中间状态或输出数据。
        self._closed = True
        # 根据 not isinstance(plaintext, bytes) or not plaintext 选择对应业务分支。
        if not isinstance(plaintext, bytes) or not plaintext:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("credential plaintext must be non-empty bytes")
        # 拷贝后由 close/__del__ 负责擦除
        self._buffer = bytearray(plaintext)
        # 准备 self._closed，作为当前流程的中间状态或输出数据。
        self._closed = False

    # 业务意图：租约是否已关闭（明文已擦除）。
    @property
    def closed(self) -> bool:
        """租约是否已关闭（明文已擦除）。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._closed

    # 业务意图：在未关闭时返回明文副本。
    def reveal_bytes(self) -> bytes:
        """在未关闭时返回明文副本。"""
        # 根据 self._closed 选择对应业务分支。
        if self._closed:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("credential secret lease is closed")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return bytes(self._buffer)

    # 业务意图：在未关闭时按 UTF-8 解码明文。
    def reveal_text(self) -> str:
        """在未关闭时按 UTF-8 解码明文。"""
        # 根据 self._closed 选择对应业务分支。
        if self._closed:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("credential secret lease is closed")
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return bytes(self._buffer).decode("utf-8")
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except UnicodeDecodeError:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CredentialUnreadableError(
                CredentialAuditResult(
                    operation="read",
                    outcome="rejected",
                    code="credential_secret_not_utf8",
                    scope_key="redacted",
                    credential_id=None,
                    purpose=None,
                )
            ) from None

    # 业务意图：将缓冲区就地清零并标记关闭。
    def close(self) -> None:
        """将缓冲区就地清零并标记关闭。"""
        # 根据 not self._closed 选择对应业务分支。
        if not self._closed:
            # 遍历 range(len(self._buffer))，逐项执行当前集合的处理逻辑。
            for index in range(len(self._buffer)):
                # 准备 self._buffer[index]，作为当前流程的中间状态或输出数据。
                self._buffer[index] = 0
            # 准备 self._closed，作为当前流程的中间状态或输出数据。
            self._closed = True

    # 业务意图：上下文管理进入；已关闭则拒绝。
    def __enter__(self) -> SecretLease:
        """上下文管理进入；已关闭则拒绝。"""
        # 根据 self._closed 选择对应业务分支。
        if self._closed:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("credential secret lease is closed")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：退出时确保 close。
    def __exit__(self, _exc_type, _exc_value, _traceback) -> None:
        """退出时确保 close。"""
        # 调用 close 完成当前阶段的外部交互或状态处理。
        self.close()

    # 业务意图：脱敏表示，永不输出明文。
    def __repr__(self) -> str:
        """脱敏表示，永不输出明文。"""
        # 准备 state，作为当前流程的中间状态或输出数据。
        state = "closed" if self._closed else "open"
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return f"SecretLease(<redacted>, state={state})"

    # 业务意图：析构兜底关闭，尽量擦除残留。
    def __del__(self) -> None:
        """析构兜底关闭，尽量擦除残留。"""
        # 根据 hasattr(self, '_buffer') and hasattr(self, '_closed') 选择对应业务分支。
        if hasattr(self, "_buffer") and hasattr(self, "_closed"):
            # 调用 close 完成当前阶段的外部交互或状态处理。
            self.close()


# 业务意图：Read metadata plus a plaintext lease whose representation is redacted.
@dataclass(repr=False)
class CredentialReadResult:
    """Read metadata plus a plaintext lease whose representation is redacted.

    读元数据 + 明文租约；表示层强制脱敏。

    """

    # 准备 secret，作为当前流程的中间状态或输出数据。
    secret: SecretLease
    # 准备 audit，作为当前流程的中间状态或输出数据。
    audit: CredentialAuditResult
    # 准备 envelope_version，作为当前流程的中间状态或输出数据。
    envelope_version: int
    # 准备 key_id，作为当前流程的中间状态或输出数据。
    key_id: str

    # 业务意图：关闭内嵌 SecretLease。
    def close(self) -> None:
        """关闭内嵌 SecretLease。"""
        # 调用 close 完成当前阶段的外部交互或状态处理。
        self.secret.close()

    # 业务意图：进入读结果上下文并打开租约。
    def __enter__(self) -> CredentialReadResult:
        """进入读结果上下文并打开租约。"""
        # 调用 __enter__ 完成当前阶段的外部交互或状态处理。
        self.secret.__enter__()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：退出时关闭租约。
    def __exit__(self, exc_type, exc_value, traceback) -> None:
        """退出时关闭租约。"""
        # 调用 __exit__ 完成当前阶段的外部交互或状态处理。
        self.secret.__exit__(exc_type, exc_value, traceback)

    # 业务意图：脱敏表示读结果。
    def __repr__(self) -> str:
        """脱敏表示读结果。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (
            "CredentialReadResult(secret=<redacted>, "
            f"envelope_version={self.envelope_version!r}, key_id={self.key_id!r})"
        )


# 业务意图：Non-secret credential root mutation result.
@dataclass(frozen=True)
class CredentialMutationResult:
    """Non-secret credential root mutation result.

    非密凭证根变更结果。

    """

    # 准备 credential，作为当前流程的中间状态或输出数据。
    credential: CredentialRecord
    # 准备 audit，作为当前流程的中间状态或输出数据。
    audit: CredentialAuditResult


# 业务意图：Non-secret active envelope version mutation result.
@dataclass(frozen=True)
class CredentialSecretMutationResult:
    """Non-secret active envelope version mutation result.

    非密活动信封版本变更结果。

    """

    # 准备 reference，作为当前流程的中间状态或输出数据。
    reference: CredentialSecretReference
    # 准备 envelope_version，作为当前流程的中间状态或输出数据。
    envelope_version: int
    # 准备 key_id，作为当前流程的中间状态或输出数据。
    key_id: str
    # 准备 audit，作为当前流程的中间状态或输出数据。
    audit: CredentialAuditResult


# 业务意图：Safe old-key remaining inventory for rotation gates.
@dataclass(frozen=True)
class CredentialKeyInventoryResult:
    """Safe old-key remaining inventory for rotation gates.

    旧密钥剩余库存，供轮换门闸安全使用。

    """

    # 准备 key_provider，作为当前流程的中间状态或输出数据。
    key_provider: str
    # 准备 key_id，作为当前流程的中间状态或输出数据。
    key_id: str
    # 准备 remaining，作为当前流程的中间状态或输出数据。
    remaining: int
    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str | None

    # 业务意图：校验轮换库存计数与 key 标识。
    def __post_init__(self) -> None:
        """校验轮换库存计数与 key 标识。"""
        # 调用 _canonical_name 完成当前阶段的外部交互或状态处理。
        _canonical_name(self.key_provider, "key_provider")
        # 根据 len(self.key_provider) > 32 选择对应业务分支。
        if len(self.key_provider) > 32:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("key_provider must fit the persisted envelope field")
        # 根据 not isinstance(self.key_id, str) or not _KEY_ID_RE.fullmatch(self.key_id) 选择对应业务分支。
        if not isinstance(self.key_id, str) or not _KEY_ID_RE.fullmatch(self.key_id):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("credential key_id is invalid")
        # 根据 isinstance(self.remaining, bool) or not isinstance(self.remaining, int) or self.r… 选择对应业务分支。
        if isinstance(self.remaining, bool) or not isinstance(self.remaining, int) or self.remaining < 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("credential key remaining count is invalid")
