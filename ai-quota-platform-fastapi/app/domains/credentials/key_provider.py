"""Key-provider contracts and local/Vault Transit implementations.

密钥提供者契约及本地/Vault Transit 实现。

负责 DEK 的 wrap/unwrap/rewrap：仅 ACTIVE 密钥可加密，ACTIVE/DECRYPT_ONLY 可解密，
RETIRED/UNAVAILABLE 拒绝读取。本地实现使用 AES Key Wrap；Vault 实现通过 Transit
encrypt/decrypt API，密文格式 vault:vN:...。配置期校验密钥环与 TLS/loopback 约束，
运行期 fail-closed，不缓存明文 DEK。
"""

# 模块说明：实现 key_provider 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 base64 依赖，使 key_provider 使用标准接口完成其职责
import base64

# 装配 Iterable, Mapping 依赖，使 key_provider 使用标准接口完成其职责
from collections.abc import Iterable, Mapping

# 装配 dataclass 依赖，使 key_provider 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 Enum, StrEnum 依赖，使 key_provider 使用标准接口完成其职责
from enum import Enum, StrEnum

# 装配 json 依赖，使 key_provider 使用标准接口完成其职责
import json

# 装配 math 依赖，使 key_provider 使用标准接口完成其职责
import math

# 装配 re 依赖，使 key_provider 使用标准接口完成其职责
import re

# 装配 MappingProxyType 依赖，使 key_provider 使用标准接口完成其职责
from types import MappingProxyType

# 装配 Any, Protocol, runtime_checkable 依赖，使 key_provider 使用标准接口完成其职责
from typing import Any, Protocol, runtime_checkable

# 装配 quote, urlparse 依赖，使 key_provider 使用标准接口完成其职责
from urllib.parse import quote, urlparse

# 依赖 cryptography 的正式接口处理加密材料与真实性校验
from cryptography.hazmat.primitives.keywrap import (
    InvalidUnwrap,
    aes_key_unwrap,
    aes_key_wrap,
)

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 复用共享边界 app.domains.credentials.errors，避免在本模块复制其规则
from app.domains.credentials.errors import (
    CredentialConfigurationError,
    KeyNotFoundError,
    KeyProviderUnavailableError,
    KeyStateError,
    KeyWrapError,
)


# 调用 compile 获取 _KEY_ID_RE，供后续业务分支继续处理。
_KEY_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}")
# 调用 compile 获取 _VAULT_NAME_RE，供后续业务分支继续处理。
_VAULT_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")
# 调用 compile 获取 _VAULT_NAMESPACE_RE，供后续业务分支继续处理。
_VAULT_NAMESPACE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./-]{0,127}")
# 调用 compile 获取 _VAULT_CIPHERTEXT_RE，供后续业务分支继续处理。
_VAULT_CIPHERTEXT_RE = re.compile(r"vault:v[1-9][0-9]*:[A-Za-z0-9+/=_-]+")
# 准备 _LOOPBACK_HOSTS，作为当前流程的中间状态或输出数据。
_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


# 业务意图：Lifecycle states with explicit write/read semantics.
class KeyStatus(StrEnum):
    """Lifecycle states with explicit write/read semantics.

    密钥生命周期：ACTIVE 可写可读，DECRYPT_ONLY 只读，RETIRED/UNAVAILABLE 拒绝。

    """

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 key_provider 后续判断与输出复用
    __format__ = Enum.__format__

    # 准备 ACTIVE，作为当前流程的中间状态或输出数据。
    ACTIVE = "active"
    # 准备 DECRYPT_ONLY，作为当前流程的中间状态或输出数据。
    DECRYPT_ONLY = "decrypt_only"
    # 准备 RETIRED，作为当前流程的中间状态或输出数据。
    RETIRED = "retired"
    # 准备 UNAVAILABLE，作为当前流程的中间状态或输出数据。
    UNAVAILABLE = "unavailable"


# 业务意图：Non-secret readiness result suitable for health endpoints and alerts.
@dataclass(frozen=True)
class KeyProviderHealth:
    """Non-secret readiness result suitable for health endpoints and alerts.

    不含密钥材料的就绪结果，供健康检查与告警。

    """

    # 准备 provider_type，作为当前流程的中间状态或输出数据。
    provider_type: str
    # 准备 ready，作为当前流程的中间状态或输出数据。
    ready: bool
    # 准备 active_key_id，作为当前流程的中间状态或输出数据。
    active_key_id: str
    # 准备 key_statuses，作为当前流程的中间状态或输出数据。
    key_statuses: Mapping[str, str]
    # 准备 diagnostics，作为当前流程的中间状态或输出数据。
    diagnostics: Mapping[str, Any]

    # 业务意图：构造不可变健康结果，状态值转为字符串并冻结映射。
    @classmethod
    def build(
        cls,
        *,
        provider_type: str,
        ready: bool,
        active_key_id: str,
        key_statuses: Mapping[str, KeyStatus],
        diagnostics: Mapping[str, Any],
    ) -> KeyProviderHealth:
        """构造不可变健康结果，状态值转为字符串并冻结映射。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return cls(
            provider_type=provider_type,
            ready=ready,
            active_key_id=active_key_id,
            key_statuses=MappingProxyType({key_id: status.value for key_id, status in key_statuses.items()}),
            diagnostics=MappingProxyType(dict(diagnostics)),
        )


# 业务意图：Wrap/unwrap/rewrap DEKs by exact key_id with fail-closed readiness.
@runtime_checkable
class KeyProvider(Protocol):
    """Wrap/unwrap/rewrap DEKs by exact key_id with fail-closed readiness.

    按精确 key_id wrap/unwrap/rewrap DEK，就绪性 fail-closed。

    """

    # 业务意图：Return the stable non-secret provider identifier persisted in envelopes.
    @property
    def provider_type(self) -> str:
        """Return the stable non-secret provider identifier persisted in envelopes.

        返回写入信封的稳定非密提供者标识。

        """

    # 业务意图：Return the only key allowed for new wraps.
    @property
    def active_key_id(self) -> str:
        """Return the only key allowed for new wraps.

        返回唯一允许新 wrap 的密钥。

        """

    # 业务意图：Return the configured lifecycle state for an exact key_id.
    def key_status(self, key_id: str) -> KeyStatus:
        """Return the configured lifecycle state for an exact key_id.

        返回精确 key_id 的配置生命周期状态。

        """

    # 业务意图：Return non-secret operational readiness or raise a stable provider error.
    async def health(self) -> KeyProviderHealth:
        """Return non-secret operational readiness or raise a stable provider error.

        返回非密运维就绪性，或抛出稳定提供者错误。

        """

    # 业务意图：Wrap a 32-byte DEK; key_id must be ACTIVE.
    async def wrap_key(self, key_id: str, plaintext_key: bytes, *, context: bytes) -> bytes:
        """Wrap a 32-byte DEK; key_id must be ACTIVE.

        包装 32 字节 DEK；key_id 必须为 ACTIVE。

        """

    # 业务意图：Unwrap with the exact ACTIVE or DECRYPT_ONLY key_id only.
    async def unwrap_key(self, key_id: str, wrapped_key: bytes, *, context: bytes) -> bytes:
        """Unwrap with the exact ACTIVE or DECRYPT_ONLY key_id only.

        仅允许 ACTIVE 或 DECRYPT_ONLY 的精确 key_id 解包。

        """

    # 业务意图：Move a wrapped DEK from a readable old key to an ACTIVE new key.
    async def rewrap_key(
        self,
        old_key_id: str,
        new_key_id: str,
        wrapped_key: bytes,
        *,
        context: bytes,
    ) -> bytes:
        """Move a wrapped DEK from a readable old key to an ACTIVE new key.

        将 wrapped DEK 从可读旧密钥迁移到 ACTIVE 新密钥。

        """


# 业务意图：规范化并校验逻辑 key_id 字符集与长度。
def _normalize_key_id(value: object) -> str:
    """规范化并校验逻辑 key_id 字符集与长度。"""
    # 根据 not isinstance(value, str) or value != value.strip() or (not _KEY_ID_RE.fullmatch… 选择对应业务分支。
    if not isinstance(value, str) or value != value.strip() or not _KEY_ID_RE.fullmatch(value):
        # key_id 会进入信封与 provider 路径，禁止空白/非法字符避免身份歧义。
        raise CredentialConfigurationError("credential key_id is invalid")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：将一组 key_id 规范化并拒绝重复。
def _normalized_set(values: Iterable[str]) -> set[str]:
    """将一组 key_id 规范化并拒绝重复。"""
    # 准备 normalized，作为当前流程的中间状态或输出数据。
    normalized = [_normalize_key_id(value) for value in values]
    # 根据 len(normalized) != len(set(normalized)) 选择对应业务分支。
    if len(normalized) != len(set(normalized)):
        # 同一状态列表内重复配置通常意味着生成配置错误，不能静默去重。
        raise CredentialConfigurationError("credential key status contains duplicate key_id values")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return set(normalized)


# 业务意图：校验密钥环：唯一、覆盖完整，且每个 key 恰好一个生命周期状态。
def _validate_key_ids(
    key_ids: Iterable[str],
    *,
    active_key_id: str,
    decrypt_only_key_ids: Iterable[str],
    retired_key_ids: Iterable[str],
    unavailable_key_ids: Iterable[str],
) -> dict[str, KeyStatus]:
    """校验密钥环：唯一、覆盖完整，且每个 key 恰好一个生命周期状态。"""
    # 准备 raw_ids，作为当前流程的中间状态或输出数据。
    raw_ids = [_normalize_key_id(key_id) for key_id in key_ids]
    # 根据 not raw_ids or len(raw_ids) != len(set(raw_ids)) 选择对应业务分支。
    if not raw_ids or len(raw_ids) != len(set(raw_ids)):
        # keyring 不能为空且不能有重复身份，否则 active/read 选择不可确定。
        raise CredentialConfigurationError("credential keyring must contain unique named keys")
    # 调用 set 获取 normalized_ids，供后续业务分支继续处理。
    normalized_ids = set(raw_ids)
    # 调用 _normalize_key_id 获取 active，供后续业务分支继续处理。
    active = _normalize_key_id(active_key_id)
    # 根据 active not in normalized_ids 选择对应业务分支。
    if active not in normalized_ids:
        # active 必须是已声明的 key，不能通过孤立配置绕过 keyring 清单。
        raise CredentialConfigurationError("active credential key is missing")

    # 每个 key 必须且只能落入一个生命周期桶，防止轮换配置歧义
    status_groups = {
        KeyStatus.ACTIVE: {active},
        KeyStatus.DECRYPT_ONLY: _normalized_set(decrypt_only_key_ids),
        KeyStatus.RETIRED: _normalized_set(retired_key_ids),
        KeyStatus.UNAVAILABLE: _normalized_set(unavailable_key_ids),
    }
    # 调用 set 获取 assigned，供后续业务分支继续处理。
    assigned: set[str] = set()
    # 遍历 status_groups.items()，逐项执行当前集合的处理逻辑。
    for status, values in status_groups.items():
        # 根据 assigned & values 选择对应业务分支。
        if assigned & values:
            # 一个 key 同时处于多个生命周期桶会造成读写权限冲突。
            raise CredentialConfigurationError(f"credential key has conflicting {status.value} state")
        # 调用 update 完成当前阶段的外部交互或状态处理。
        assigned.update(values)
    # 根据 assigned != normalized_ids 选择对应业务分支。
    if assigned != normalized_ids:
        # 漏配状态的 key 不能被隐式当作可读或可写。
        raise CredentialConfigurationError("every credential key must have exactly one lifecycle state")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {key_id: status for status, values in status_groups.items() for key_id in values}


# 业务意图：启发式拒绝过短或熵明显不足的 32 字节 KEK。
def _is_weak_kek(material: bytes) -> bool:
    """启发式拒绝过短或熵明显不足的 32 字节 KEK。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return len(material) != 32 or len(set(material)) < 8


# 业务意图：就地清零 bytearray，降低 DEK 明文驻留。
def _wipe(buffer: bytearray) -> None:
    """就地清零 bytearray，降低 DEK 明文驻留。"""
    # bytearray 可变，逐字节覆盖以缩短中间密钥在进程内的可见时间。
    for index in range(len(buffer)):
        # 准备 buffer[index]，作为当前流程的中间状态或输出数据。
        buffer[index] = 0


# 业务意图：Explicit multi-key AES-256 keyring for isolated local/test use.
class LocalKeyringProvider:
    """Explicit multi-key AES-256 keyring for isolated local/test use.

    显式多密钥 AES-256 密钥环，仅用于隔离的本地/测试场景。

    """

    # 业务意图：加载多密钥 AES-256 密钥环并固定生命周期状态。
    def __init__(
        self,
        keys: Mapping[str, bytes],
        *,
        active_key_id: str,
        decrypt_only_key_ids: Iterable[str] = (),
        retired_key_ids: Iterable[str] = (),
        unavailable_key_ids: Iterable[str] = (),
        source: str = "memory",
        source_security: str = "not_applicable",
        source_checks: Mapping[str, bool | str] | None = None,
    ) -> None:
        """加载多密钥 AES-256 密钥环并固定生命周期状态。"""
        # 准备 copied_keys，作为当前流程的中间状态或输出数据。
        copied_keys: dict[str, bytes] = {}
        # 遍历 keys.items()，逐项执行当前集合的处理逻辑。
        for raw_key_id, raw_material in keys.items():
            # 复制输入映射，避免调用方之后修改原始 key material 影响 provider 状态。
            key_id = _normalize_key_id(raw_key_id)
            # 根据 key_id in copied_keys 选择对应业务分支。
            if key_id in copied_keys:
                # 规范化后重复的 key_id 不能依赖 dict 行为静默覆盖。
                raise CredentialConfigurationError("local credential keyring has duplicate key_id values")
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 bytes 获取 material，供后续业务分支继续处理。
                material = bytes(raw_material)
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except (TypeError, ValueError) as exc:
                # 只接受可明确转换为 bytes 的材料，不把任意对象 repr 当作密钥。
                raise CredentialConfigurationError("local credential key material is invalid") from exc
            # 根据 _is_weak_kek(material) 选择对应业务分支。
            if _is_weak_kek(material):
                # KEK 必须通过长度与字节多样性检查，拒绝弱材料进入 AES-KW。
                raise CredentialConfigurationError("local credential KEKs must be strong, exactly 32-byte values")
            # 准备 copied_keys[key_id]，作为当前流程的中间状态或输出数据。
            copied_keys[key_id] = material
        # 根据 len(set(copied_keys.values())) != len(copied_keys) 选择对应业务分支。
        if len(set(copied_keys.values())) != len(copied_keys):
            # 不同逻辑 key 不能复用同一 KEK，否则轮换审计会失去实际隔离。
            raise CredentialConfigurationError("local credential keyring reuses key material")

        # 调用 _validate_key_ids 获取 statuses，供后续业务分支继续处理。
        statuses = _validate_key_ids(
            copied_keys,
            active_key_id=active_key_id,
            decrypt_only_key_ids=decrypt_only_key_ids,
            retired_key_ids=retired_key_ids,
            unavailable_key_ids=unavailable_key_ids,
        )
        # 根据 source not in {'memory', 'env', 'file'} 选择对应业务分支。
        if source not in {"memory", "env", "file"}:
            # source 只用于非敏感健康诊断，仍需限制为已知来源。
            raise CredentialConfigurationError("local credential key source is invalid")

        # 调用 MappingProxyType 获取 self._keys，供后续业务分支继续处理。
        self._keys = MappingProxyType(copied_keys)
        # 调用 _normalize_key_id 获取 self._active_key_id，供后续业务分支继续处理。
        self._active_key_id = _normalize_key_id(active_key_id)
        # 调用 MappingProxyType 获取 self._key_statuses，供后续业务分支继续处理。
        self._key_statuses = MappingProxyType(statuses)
        # 准备 self._source，作为当前流程的中间状态或输出数据。
        self._source = source
        # 准备 self._source_security，作为当前流程的中间状态或输出数据。
        self._source_security = source_security
        # 调用 MappingProxyType 获取 self._source_checks，供后续业务分支继续处理。
        self._source_checks = MappingProxyType(dict(source_checks or {}))

    # 业务意图：返回持久化到信封的提供者类型 local_keyring。
    @property
    def provider_type(self) -> str:
        """返回持久化到信封的提供者类型 local_keyring。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "local_keyring"

    # 业务意图：返回唯一允许新 wrap 的密钥 ID。
    @property
    def active_key_id(self) -> str:
        """返回唯一允许新 wrap 的密钥 ID。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._active_key_id

    # 业务意图：查询精确 key_id 的生命周期状态。
    def key_status(self, key_id: str) -> KeyStatus:
        """查询精确 key_id 的生命周期状态。"""
        # 调用 _normalize_key_id 获取 normalized，供后续业务分支继续处理。
        normalized = _normalize_key_id(key_id)
        # 调用 get 获取 status，供后续业务分支继续处理。
        status = self._key_statuses.get(normalized)
        # 根据 status is None 选择对应业务分支。
        if status is None:
            # 未知 key 不降级为 unavailable 状态，直接报告不存在以阻止误读。
            raise KeyNotFoundError("credential key is unavailable")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return status

    # 业务意图：确保密钥可解密：拒绝 RETIRED/UNAVAILABLE。
    def _require_readable(self, key_id: str) -> str:
        """确保密钥可解密：拒绝 RETIRED/UNAVAILABLE。"""
        # 调用 _normalize_key_id 获取 normalized，供后续业务分支继续处理。
        normalized = _normalize_key_id(key_id)
        # 调用 key_status 获取 status，供后续业务分支继续处理。
        status = self.key_status(normalized)
        # 根据 status is KeyStatus.RETIRED 选择对应业务分支。
        if status is KeyStatus.RETIRED:
            # retired 只保留历史标识，不再允许解密读取。
            raise KeyStateError("credential key is retired")
        # 根据 status is KeyStatus.UNAVAILABLE 选择对应业务分支。
        if status is KeyStatus.UNAVAILABLE:
            # unavailable 代表 provider 当前不可用，交由上层按可重试故障处理。
            raise KeyProviderUnavailableError("credential key is unavailable")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return normalized

    # 业务意图：本地密钥环就绪性：active 必须为 ACTIVE。
    async def health(self) -> KeyProviderHealth:
        """本地密钥环就绪性：active 必须为 ACTIVE。"""
        # 健康结果只暴露状态与来源诊断，不返回任何 KEK 或明文材料。
        return KeyProviderHealth.build(
            provider_type="local_keyring",
            ready=self.key_status(self._active_key_id) is KeyStatus.ACTIVE,
            active_key_id=self._active_key_id,
            key_statuses=self._key_statuses,
            diagnostics={
                "source": self._source,
                "source_security": self._source_security,
                "source_checks": self._source_checks,
                "kek_count": len(self._keys),
            },
        )

    # 业务意图：仅 ACTIVE 密钥可用 AES-KW 包装 32 字节 DEK。
    async def wrap_key(self, key_id: str, plaintext_key: bytes, *, context: bytes) -> bytes:
        """仅 ACTIVE 密钥可用 AES-KW 包装 32 字节 DEK。"""
        # 根据 not isinstance(context, bytes) or not context 选择对应业务分支。
        if not isinstance(context, bytes) or not context:
            # context 由上层 AAD 提供，用于保持接口契约；本地 AES-KW 不直接使用它。
            raise KeyWrapError("credential wrapping context is required")
        # 调用 _normalize_key_id 获取 normalized，供后续业务分支继续处理。
        normalized = _normalize_key_id(key_id)
        # 根据 self.key_status(normalized) is not KeyStatus.ACTIVE 选择对应业务分支。
        if self.key_status(normalized) is not KeyStatus.ACTIVE:
            # 只有 active key 能产生新包装，历史 key 只能用于读取。
            raise KeyStateError("credential key is not active for encryption")
        # 根据 len(plaintext_key) != 32 选择对应业务分支。
        if len(plaintext_key) != 32:
            # DEK 长度固定为 AES-256，其他长度不进入 RFC 3394 包装。
            raise KeyWrapError("credential DEK must be exactly 32 bytes")
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # RFC 3394 AES Key Wrap，本地 KEK 不离进程
            return aes_key_wrap(self._keys[normalized], plaintext_key)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception as exc:
            # 统一转换密码学底层失败，避免将实现细节或密钥信息传播出去。
            raise KeyWrapError("credential DEK wrapping failed") from exc

    # 业务意图：用 ACTIVE/DECRYPT_ONLY 密钥解包 DEK。
    async def unwrap_key(self, key_id: str, wrapped_key: bytes, *, context: bytes) -> bytes:
        """用 ACTIVE/DECRYPT_ONLY 密钥解包 DEK。"""
        # 根据 not isinstance(context, bytes) or not context 选择对应业务分支。
        if not isinstance(context, bytes) or not context:
            # 即使本地算法不使用 context，也保持与 Vault provider 相同的调用前置条件。
            raise KeyWrapError("credential wrapping context is required")
        # 调用 _require_readable 获取 normalized，供后续业务分支继续处理。
        normalized = self._require_readable(key_id)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 aes_key_unwrap 获取 plaintext_key，供后续业务分支继续处理。
            plaintext_key = aes_key_unwrap(self._keys[normalized], wrapped_key)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (InvalidUnwrap, ValueError) as exc:
            # 错误包装或认证失败都归为稳定的解包错误，不返回部分材料。
            raise KeyWrapError("credential DEK unwrapping failed") from exc
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception as exc:
            # 其他 provider/类型错误同样 fail-closed。
            raise KeyWrapError("credential DEK unwrapping failed") from exc
        # 根据 len(plaintext_key) != 32 选择对应业务分支。
        if len(plaintext_key) != 32:
            # 解包后的长度再次校验，防止异常实现返回非 AES-256 DEK。
            raise KeyWrapError("unwrapped credential DEK has an invalid size")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return plaintext_key

    # 业务意图：unwrap 旧密钥再 wrap 到 ACTIVE 新密钥，并擦除中间明文。
    async def rewrap_key(
        self,
        old_key_id: str,
        new_key_id: str,
        wrapped_key: bytes,
        *,
        context: bytes,
    ) -> bytes:
        """unwrap 旧密钥再 wrap 到 ACTIVE 新密钥，并擦除中间明文。"""
        # rewrap 在进程内短暂还原 DEK，finally 必须擦除
        plaintext_key = await self.unwrap_key(old_key_id, wrapped_key, context=context)
        # 调用 bytearray 获取 buffer，供后续业务分支继续处理。
        buffer = bytearray(plaintext_key)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return await self.wrap_key(new_key_id, bytes(buffer), context=context)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 调用 _wipe 完成当前阶段的外部交互或状态处理。
            _wipe(buffer)


# 业务意图：Fail-closed HashiCorp Vault Transit adapter with logical key lifecycles.
class VaultTransitKeyProvider:
    """Fail-closed HashiCorp Vault Transit adapter with logical key lifecycles.

    fail-closed 的 HashiCorp Vault Transit 适配器，含逻辑密钥生命周期。

    """

    # 准备 _MAX_RESPONSE_BYTES，作为当前流程的中间状态或输出数据。
    _MAX_RESPONSE_BYTES = 64 * 1024
    # 准备 _MAX_TOKEN_BYTES，作为当前流程的中间状态或输出数据。
    _MAX_TOKEN_BYTES = 4096

    # 业务意图：配置 fail-closed 的 Vault Transit 适配器。
    def __init__(
        self,
        *,
        base_url: str,
        token: str,
        key_names: Mapping[str, str],
        active_key_id: str,
        decrypt_only_key_ids: Iterable[str] = (),
        retired_key_ids: Iterable[str] = (),
        unavailable_key_ids: Iterable[str] = (),
        mount_path: str = "transit",
        namespace: str | None = None,
        timeout_seconds: float = 5.0,
        verify_tls: bool = True,
        allow_insecure_http: bool = False,
        token_source: str = "env",
        token_source_security: str = "not_applicable",
        token_source_checks: Mapping[str, bool | str] | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        """配置 fail-closed 的 Vault Transit 适配器。

        校验：token 可打印字符与长度、地址必须为无凭据 origin、HTTPS 强制校验证书，
        HTTP 仅允许显式 loopback 不安全模式、mount/namespace 字符集与超时范围。
        """
        # 准备 normalized_names，作为当前流程的中间状态或输出数据。
        normalized_names: dict[str, str] = {}
        # 遍历 key_names.items()，逐项执行当前集合的处理逻辑。
        for raw_key_id, raw_key_name in key_names.items():
            # 先复制并规范化逻辑 ID/Transit 名称，provider 内部不依赖调用方可变映射。
            key_id = _normalize_key_id(raw_key_id)
            # 根据 not isinstance(raw_key_name, str) or raw_key_name != raw_key_name.strip() 选择对应业务分支。
            if not isinstance(raw_key_name, str) or raw_key_name != raw_key_name.strip():
                # Transit 名称不能带首尾空白，否则配置与 Vault 实际 key 可能不一致。
                raise CredentialConfigurationError("Vault Transit key name is invalid")
            # 准备 key_name，作为当前流程的中间状态或输出数据。
            key_name = raw_key_name
            # 根据 key_id in normalized_names 选择对应业务分支。
            if key_id in normalized_names:
                # 规范化后的逻辑 ID 不能覆盖已声明 key。
                raise CredentialConfigurationError("Vault credential keyring has duplicate key_id values")
            # 根据 not _VAULT_NAME_RE.fullmatch(key_name) 选择对应业务分支。
            if not _VAULT_NAME_RE.fullmatch(key_name):
                # 名称会进入 URL 路径，只接受 Vault key 名称白名单字符。
                raise CredentialConfigurationError("Vault Transit key name is invalid")
            # 准备 normalized_names[key_id]，作为当前流程的中间状态或输出数据。
            normalized_names[key_id] = key_name
        # 根据 len(set(normalized_names.values())) != len(normalized_names) 选择对应业务分支。
        if len(set(normalized_names.values())) != len(normalized_names):
            # 多个逻辑 ID 不得指向同一 Transit key，避免轮换审计产生伪分离。
            raise CredentialConfigurationError("Vault Transit key names must be unique")

        # 调用 _validate_key_ids 获取 statuses，供后续业务分支继续处理。
        statuses = _validate_key_ids(
            normalized_names,
            active_key_id=active_key_id,
            decrypt_only_key_ids=decrypt_only_key_ids,
            retired_key_ids=retired_key_ids,
            unavailable_key_ids=unavailable_key_ids,
        )

        # 根据 not isinstance(token, str) or token != token.strip() 选择对应业务分支。
        if not isinstance(token, str) or token != token.strip():
            # token 不允许首尾空白，避免文件换行或复制错误被当成认证材料。
            raise CredentialConfigurationError("Vault token is missing or invalid")
        # 准备 normalized_token，作为当前流程的中间状态或输出数据。
        normalized_token = token
        # 根据 not normalized_token or len(normalized_token.encode('utf-8')) > self._MAX_TOKEN_B… 选择对应业务分支。
        if (
            not normalized_token
            or len(normalized_token.encode("utf-8")) > self._MAX_TOKEN_BYTES
            or any(ord(character) < 0x21 or ord(character) > 0x7E for character in normalized_token)
        ):
            # token 必须是非空、有限长度的可打印 ASCII，且不把控制字符送往 HTTP。
            raise CredentialConfigurationError("Vault token is missing or invalid")

        # 根据 not isinstance(base_url, str) or base_url != base_url.strip() 选择对应业务分支。
        if not isinstance(base_url, str) or base_url != base_url.strip():
            # 地址只接受配置原文无首尾空白，后续再校验为无凭据 origin。
            raise CredentialConfigurationError("Vault address is invalid")
        # 准备 normalized_url，作为当前流程的中间状态或输出数据。
        normalized_url = base_url
        # 调用 urlparse 获取 parsed_url，供后续业务分支继续处理。
        parsed_url = urlparse(normalized_url)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 准备 _，作为当前流程的中间状态或输出数据。
            _ = parsed_url.port
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except ValueError as exc:
            # 非法端口在 urlparse 访问 port 时才抛出，统一转换为配置错误。
            raise CredentialConfigurationError("Vault address is invalid") from exc
        # 根据 not parsed_url.hostname or parsed_url.username or parsed_url.password or parsed_u… 选择对应业务分支。
        if (
            not parsed_url.hostname
            or parsed_url.username
            or parsed_url.password
            or parsed_url.query
            or parsed_url.fragment
            or parsed_url.path not in {"", "/"}
        ):
            # 不接受 query/path/凭据，避免把秘密或隐藏路由拼入所有 Transit 请求。
            raise CredentialConfigurationError("Vault address must be an origin without credentials")
        # 生产路径：强制 HTTPS 且禁止关闭证书校验
        if parsed_url.scheme == "https":
            # 根据 not verify_tls 选择对应业务分支。
            if not verify_tls:
                # HTTPS 连接不得通过配置关闭证书校验。
                raise CredentialConfigurationError("Vault TLS verification cannot be disabled")
            # 根据 allow_insecure_http 选择对应业务分支。
            if allow_insecure_http:
                # 明文 HTTP 开关不能与 HTTPS 地址同时出现，防止配置意图混淆。
                raise CredentialConfigurationError("insecure HTTP opt-in is only valid for loopback HTTP")
        # 仅开发 loopback 可显式放开明文 HTTP
        elif parsed_url.scheme == "http":
            # 根据 not allow_insecure_http or verify_tls or parsed_url.hostname.casefold() not in _L… 选择对应业务分支。
            if not allow_insecure_http or verify_tls or parsed_url.hostname.casefold() not in _LOOPBACK_HOSTS:
                # 明文只允许显式开启且目标为 loopback，生产远端必须使用 HTTPS。
                raise CredentialConfigurationError("Vault HTTP requires explicit loopback-only insecure mode")
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 其他协议没有可验证的 TLS 语义，不作为 Vault 传输层接受。
            raise CredentialConfigurationError("Vault address must use verified HTTPS")

        # 根据 not isinstance(mount_path, str) or mount_path != mount_path.strip() 选择对应业务分支。
        if not isinstance(mount_path, str) or mount_path != mount_path.strip():
            # mount path 是 URL 路径组成部分，先拒绝首尾空白再拆段校验。
            raise CredentialConfigurationError("Vault Transit mount path is invalid")
        # 调用 split 获取 mount_segments，供后续业务分支继续处理。
        mount_segments = mount_path.strip("/").split("/")
        # 根据 not mount_segments or any((not _VAULT_NAME_RE.fullmatch(segment) for segment in m… 选择对应业务分支。
        if not mount_segments or any(not _VAULT_NAME_RE.fullmatch(segment) for segment in mount_segments):
            # 每段都必须是安全的 Transit mount 名称，不能通过路径片段跳出预期端点。
            raise CredentialConfigurationError("Vault Transit mount path is invalid")

        # 准备 normalized_namespace，作为当前流程的中间状态或输出数据。
        normalized_namespace = None
        # 根据 namespace is not None 选择对应业务分支。
        if namespace is not None:
            # 根据 not isinstance(namespace, str) or namespace != namespace.strip() 选择对应业务分支。
            if not isinstance(namespace, str) or namespace != namespace.strip():
                # 显式 namespace 也不能带首尾空白，避免请求头绑定到错误租户。
                raise CredentialConfigurationError("Vault namespace is invalid")
            # 准备 normalized_namespace，作为当前流程的中间状态或输出数据。
            normalized_namespace = namespace
            # 调用 split 获取 namespace_segments，供后续业务分支继续处理。
            namespace_segments = normalized_namespace.split("/")
            # 根据 not _VAULT_NAMESPACE_RE.fullmatch(normalized_namespace) or any((segment in {'', '… 选择对应业务分支。
            if not _VAULT_NAMESPACE_RE.fullmatch(normalized_namespace) or any(
                segment in {"", ".", ".."} for segment in namespace_segments
            ):
                # 拒绝空段与路径跳转片段，保持 namespace 为受控标识而非路径表达式。
                raise CredentialConfigurationError("Vault namespace is invalid")

        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 float 获取 normalized_timeout，供后续业务分支继续处理。
            normalized_timeout = float(timeout_seconds)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (TypeError, ValueError, OverflowError):
            # timeout 必须可解析为有限数值，配置错误不能静默使用默认超时。
            raise CredentialConfigurationError("Vault timeout is invalid") from None
        # 根据 not math.isfinite(normalized_timeout) or not 0.1 <= normalized_timeout <= 30 选择对应业务分支。
        if not math.isfinite(normalized_timeout) or not 0.1 <= normalized_timeout <= 30:
            # 限制单次网络等待在可运维范围内，避免无限等待或过度激进超时。
            raise CredentialConfigurationError("Vault timeout must be between 0.1 and 30 seconds")
        # 根据 not isinstance(verify_tls, bool) or not isinstance(allow_insecure_http, bool) 选择对应业务分支。
        if not isinstance(verify_tls, bool) or not isinstance(allow_insecure_http, bool):
            # TLS 开关必须是真正的 bool，拒绝 truthy 字符串绕过安全配置。
            raise CredentialConfigurationError("Vault TLS configuration is invalid")
        # 根据 token_source not in {'env', 'file'} 选择对应业务分支。
        if token_source not in {"env", "file"}:
            # token 来源仅用于非敏感诊断，仍限制为已知来源。
            raise CredentialConfigurationError("Vault token source is invalid")

        # 调用 rstrip 获取 self._base_url，供后续业务分支继续处理。
        self._base_url = normalized_url.rstrip("/")
        # 准备 self._token，作为当前流程的中间状态或输出数据。
        self._token = normalized_token
        # 调用 MappingProxyType 获取 self._key_names，供后续业务分支继续处理。
        self._key_names = MappingProxyType(normalized_names)
        # 调用 _normalize_key_id 获取 self._active_key_id，供后续业务分支继续处理。
        self._active_key_id = _normalize_key_id(active_key_id)
        # 调用 MappingProxyType 获取 self._key_statuses，供后续业务分支继续处理。
        self._key_statuses = MappingProxyType(statuses)
        # 调用 join 获取 self._mount_path，供后续业务分支继续处理。
        self._mount_path = "/".join(mount_segments)
        # 准备 self._namespace，作为当前流程的中间状态或输出数据。
        self._namespace = normalized_namespace
        # 准备 self._timeout_seconds，作为当前流程的中间状态或输出数据。
        self._timeout_seconds = normalized_timeout
        # 调用 bool 获取 self._verify_tls，供后续业务分支继续处理。
        self._verify_tls = bool(verify_tls)
        # 调用 bool 获取 self._allow_insecure_http，供后续业务分支继续处理。
        self._allow_insecure_http = bool(allow_insecure_http)
        # 准备 self._token_source，作为当前流程的中间状态或输出数据。
        self._token_source = token_source
        # 准备 self._token_source_security，作为当前流程的中间状态或输出数据。
        self._token_source_security = token_source_security
        # 调用 MappingProxyType 获取 self._token_source_checks，供后续业务分支继续处理。
        self._token_source_checks = MappingProxyType(dict(token_source_checks or {}))
        # 准备 self._client，作为当前流程的中间状态或输出数据。
        self._client = client

    # 业务意图：返回 vault_transit 提供者标识。
    @property
    def provider_type(self) -> str:
        """返回 vault_transit 提供者标识。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "vault_transit"

    # 业务意图：返回唯一允许新 wrap 的逻辑密钥。
    @property
    def active_key_id(self) -> str:
        """返回唯一允许新 wrap 的逻辑密钥。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._active_key_id

    # 业务意图：查询逻辑密钥状态；未知即 KeyNotFoundError。
    def key_status(self, key_id: str) -> KeyStatus:
        """查询逻辑密钥状态；未知即 KeyNotFoundError。"""
        # 调用 _normalize_key_id 获取 normalized，供后续业务分支继续处理。
        normalized = _normalize_key_id(key_id)
        # 调用 get 获取 status，供后续业务分支继续处理。
        status = self._key_statuses.get(normalized)
        # 根据 status is None 选择对应业务分支。
        if status is None:
            # 未知逻辑 key 不得回退到任何已知状态，避免误用其他 Transit key。
            raise KeyNotFoundError("credential key is unavailable")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return status

    # 业务意图：拒绝 RETIRED/UNAVAILABLE 后返回规范化 key_id。
    def _require_readable(self, key_id: str) -> str:
        """拒绝 RETIRED/UNAVAILABLE 后返回规范化 key_id。"""
        # 调用 _normalize_key_id 获取 normalized，供后续业务分支继续处理。
        normalized = _normalize_key_id(key_id)
        # 调用 key_status 获取 status，供后续业务分支继续处理。
        status = self.key_status(normalized)
        # 根据 status is KeyStatus.RETIRED 选择对应业务分支。
        if status is KeyStatus.RETIRED:
            # retired key 仅保留历史可追踪性，不能再解密凭证。
            raise KeyStateError("credential key is retired")
        # 根据 status is KeyStatus.UNAVAILABLE 选择对应业务分支。
        if status is KeyStatus.UNAVAILABLE:
            # unavailable 代表暂不可用，交给上层按 provider 故障处理。
            raise KeyProviderUnavailableError("credential key is unavailable")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return normalized

    # 业务意图：构造 Transit encrypt/decrypt 的绝对 URL。
    def _endpoint(self, operation: str, key_id: str) -> str:
        """构造 Transit encrypt/decrypt 的绝对 URL。"""
        # 调用 _normalize_key_id 获取 normalized，供后续业务分支继续处理。
        normalized = _normalize_key_id(key_id)
        # 调用 get 获取 key_name，供后续业务分支继续处理。
        key_name = self._key_names.get(normalized)
        # 根据 key_name is None 选择对应业务分支。
        if key_name is None:
            # URL 构造前再次确认逻辑 ID 有对应 Transit 名称。
            raise KeyNotFoundError("credential key is unavailable")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return f"{self._base_url}/v1/{self._mount_path}/{operation}/{quote(key_name, safe='')}"

    # 业务意图：构建含 X-Vault-Token 与可选 Namespace 的请求头。
    def _headers(self) -> dict[str, str]:
        """构建含 X-Vault-Token 与可选 Namespace 的请求头。"""
        # 准备 headers，作为当前流程的中间状态或输出数据。
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "X-Vault-Token": self._token,
        }
        # 根据 self._namespace 选择对应业务分支。
        if self._namespace:
            # 只有配置了 namespace 才添加请求头，避免空值改变 Vault 路由语义。
            headers["X-Vault-Namespace"] = self._namespace
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return headers

    # 业务意图：调用 Transit API 并映射 HTTP 错误为稳定提供者异常。
    async def _post(self, endpoint: str, payload: dict[str, str]) -> dict[str, Any]:
        """调用 Transit API 并映射 HTTP 错误为稳定提供者异常。"""
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 根据 self._client is not None 选择对应业务分支。
            if self._client is not None:
                # 注入 client 供测试/调用方复用连接；未注入时为单次请求创建临时 client。
                response = await self._client.post(
                    endpoint,
                    headers=self._headers(),
                    json=payload,
                    timeout=self._timeout_seconds,
                    follow_redirects=False,
                )
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:

                # 连接按 worker 生命周期复用；独立 CLI 调用仍在退出时关闭临时连接。
                # The worker owns connections; token/namespace/timeout still come from this provider.
                from app.utils.vault_client import vault_http_client

                # 把资源使用限定在 vault_http_client(verify=self._verify_tls, timeou… 内，退出时交还上下文管理器收尾
                async with vault_http_client(verify=self._verify_tls, timeout=self._timeout_seconds) as client:
                    # 调用 post 获取 response，供后续业务分支继续处理。
                    response = await client.post(
                        endpoint, headers=self._headers(), json=payload, timeout=self._timeout_seconds
                    )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except httpx.TimeoutException:
            # 超时没有可靠的 Transit 结果，按 provider 不可用处理。
            raise KeyProviderUnavailableError("Vault Transit request timed out") from None
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except httpx.NetworkError:
            # 网络不可达时不重试/伪造密文，交由上层重试策略决定。
            raise KeyProviderUnavailableError("Vault Transit is unavailable") from None
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except httpx.HTTPError:
            # 其他 HTTP 客户端错误统一收敛为非敏感 provider 故障。
            raise KeyProviderUnavailableError("Vault Transit request failed") from None

        # 5xx/限流统一视为提供者不可用，触发 fail-closed
        if response.status_code >= 500 or response.status_code == 429:
            # 服务端错误和限流均可能是暂态，不能把响应当作有效密钥结果。
            raise KeyProviderUnavailableError("Vault Transit is unavailable")
        # 根据 response.status_code in {401, 403} 选择对应业务分支。
        if response.status_code in {401, 403}:
            # 认证/授权失败禁止降级到别的 key 或本地实现。
            raise KeyProviderUnavailableError("Vault Transit authorization failed")
        # 根据 response.status_code >= 400 选择对应业务分支。
        if response.status_code >= 400:
            # 其他客户端错误表示请求被拒绝，统一阻断当前密钥操作。
            raise KeyProviderUnavailableError("Vault Transit request was rejected")
        # 根据 len(response.content) > self._MAX_RESPONSE_BYTES 选择对应业务分支。
        if len(response.content) > self._MAX_RESPONSE_BYTES:
            # 读取 JSON 前限制响应体，防止异常服务端响应造成无界内存消耗。
            raise KeyProviderUnavailableError("Vault Transit response is too large")
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 json 获取 body，供后续业务分支继续处理。
            body = response.json()
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (json.JSONDecodeError, ValueError):
            # 成功 HTTP 状态不等于可信 Transit payload，必须继续校验 JSON 形状。
            raise KeyProviderUnavailableError("Vault Transit response is invalid") from None
        # 根据 not isinstance(body, dict) or not isinstance(body.get('data'), dict) 选择对应业务分支。
        if not isinstance(body, dict) or not isinstance(body.get("data"), dict):
            # 只接受带对象 data 的 Vault 响应，避免从错误响应中读取伪字段。
            raise KeyProviderUnavailableError("Vault Transit response is invalid")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        data = body["data"]
        # 前置形状校验保证对象，局部变量将该约束传递给返回契约。
        assert isinstance(data, dict)
        # 将 data 交还调用方，作为 _post 的处理结果
        return data

    # 业务意图：探测 /v1/sys/health；initialized 且未 sealed 视为 ready。
    async def health(self) -> KeyProviderHealth:
        """探测 /v1/sys/health；initialized 且未 sealed 视为 ready。"""
        # 准备 endpoint，作为当前流程的中间状态或输出数据。
        endpoint = f"{self._base_url}/v1/sys/health"
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 根据 self._client is not None 选择对应业务分支。
            if self._client is not None:
                # 健康检查复用注入 client，与 Transit 请求共享测试/连接配置。
                response = await self._client.get(
                    endpoint,
                    headers=self._headers(),
                    timeout=self._timeout_seconds,
                    follow_redirects=False,
                )
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:

                # 未注入 client 时借用 worker 连接，沿用当前 TLS/超时配置。
                # The worker owns connections; token/namespace/timeout still come from this provider.
                from app.utils.vault_client import vault_http_client

                # 把资源使用限定在 vault_http_client(verify=self._verify_tls, timeou… 内，退出时交还上下文管理器收尾
                async with vault_http_client(verify=self._verify_tls, timeout=self._timeout_seconds) as client:
                    # 调用 get 获取 response，供后续业务分支继续处理。
                    response = await client.get(endpoint, headers=self._headers(), timeout=self._timeout_seconds)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except httpx.TimeoutException:
            # 健康探测超时不能报告 ready，避免把不可达 Vault 当作可用。
            raise KeyProviderUnavailableError("Vault health request timed out") from None
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except httpx.NetworkError:
            # 网络失败同样不提供降级密钥路径。
            raise KeyProviderUnavailableError("Vault is unavailable") from None
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except httpx.HTTPError:
            # HTTP 客户端异常不泄露底层信息，统一映射为健康探测失败。
            raise KeyProviderUnavailableError("Vault health request failed") from None
        # 根据 response.status_code not in {200, 429, 472, 473} 选择对应业务分支。
        if response.status_code not in {200, 429, 472, 473}:
            # 这些状态是 Vault 可能返回的健康/未初始化/封存状态，其余状态视为异常。
            raise KeyProviderUnavailableError("Vault health response was rejected")
        # 根据 len(response.content) > self._MAX_RESPONSE_BYTES 选择对应业务分支。
        if len(response.content) > self._MAX_RESPONSE_BYTES:
            # 健康接口也受响应大小限制，避免用诊断端点消耗无界内存。
            raise KeyProviderUnavailableError("Vault health response is too large")
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 json 获取 body，供后续业务分支继续处理。
            body = response.json()
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (json.JSONDecodeError, ValueError):
            # 只有可解析 JSON 才能判断 initialized/sealed 状态。
            raise KeyProviderUnavailableError("Vault health response is invalid") from None
        # 根据 not isinstance(body, dict) 选择对应业务分支。
        if not isinstance(body, dict):
            # 健康响应必须是对象，数组或标量不能推导 provider 状态。
            raise KeyProviderUnavailableError("Vault health response is invalid")
        # 调用 get 获取 initialized，供后续业务分支继续处理。
        initialized = body.get("initialized")
        # 调用 get 获取 sealed，供后续业务分支继续处理。
        sealed = body.get("sealed")
        # 根据 not isinstance(initialized, bool) or not isinstance(sealed, bool) 选择对应业务分支。
        if not isinstance(initialized, bool) or not isinstance(sealed, bool):
            # 关键状态字段类型错误时 fail-closed，不把 truthy 值当作健康信号。
            raise KeyProviderUnavailableError("Vault health response is invalid")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return KeyProviderHealth.build(
            provider_type="vault_transit",
            ready=initialized and not sealed,
            active_key_id=self._active_key_id,
            key_statuses=self._key_statuses,
            diagnostics={
                "initialized": initialized,
                "sealed": sealed,
                "standby": bool(body.get("standby", False)),
                "tls_verified": self._base_url.startswith("https://") and self._verify_tls,
                "insecure_loopback_http": self._base_url.startswith("http://"),
                "namespace_configured": self._namespace is not None,
                "token_source": self._token_source,
                "token_source_security": self._token_source_security,
                "token_source_checks": self._token_source_checks,
            },
        )

    # 业务意图：将非空 context 编码为 Vault 所需 base64。
    @staticmethod
    def _encoded_context(context: bytes) -> str:
        """将非空 context 编码为 Vault 所需 base64。"""
        # 根据 not isinstance(context, bytes) or not context 选择对应业务分支。
        if not isinstance(context, bytes) or not context:
            # context 绑定信封身份，缺失时不能发起无绑定的 Transit 操作。
            raise KeyWrapError("credential wrapping context is required")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return base64.b64encode(context).decode("ascii")

    # 业务意图：经 Transit encrypt 包装 DEK；仅 ACTIVE。
    async def wrap_key(self, key_id: str, plaintext_key: bytes, *, context: bytes) -> bytes:
        """经 Transit encrypt 包装 DEK；仅 ACTIVE。

        返回 ASCII 编码的 vault:vN:... 密文字节。
        """
        # 调用 _normalize_key_id 获取 normalized，供后续业务分支继续处理。
        normalized = _normalize_key_id(key_id)
        # 根据 self.key_status(normalized) is not KeyStatus.ACTIVE 选择对应业务分支。
        if self.key_status(normalized) is not KeyStatus.ACTIVE:
            # 新包装只能使用 active key，旧状态只支持读取/迁移。
            raise KeyStateError("credential key is not active for encryption")
        # 根据 len(plaintext_key) != 32 选择对应业务分支。
        if len(plaintext_key) != 32:
            # Transit 包装对象必须是固定长度的 AES-256 DEK。
            raise KeyWrapError("credential DEK must be exactly 32 bytes")
        # 调用 _post 获取 data，供后续业务分支继续处理。
        data = await self._post(
            self._endpoint("encrypt", normalized),
            {
                "plaintext": base64.b64encode(plaintext_key).decode("ascii"),
                "context": self._encoded_context(context),
            },
        )
        # 调用 get 获取 ciphertext，供后续业务分支继续处理。
        ciphertext = data.get("ciphertext")
        # 根据 not isinstance(ciphertext, str) or not _VAULT_CIPHERTEXT_RE.fullmatch(ciphertext) 选择对应业务分支。
        if not isinstance(ciphertext, str) or not _VAULT_CIPHERTEXT_RE.fullmatch(ciphertext):
            # 只接受 Vault 版本化密文格式，防止错误 payload 被持久化进信封。
            raise KeyProviderUnavailableError("Vault Transit ciphertext is invalid")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ciphertext.encode("ascii")

    # 业务意图：经 Transit decrypt 解包 DEK；校验 vault 密文格式。
    async def unwrap_key(self, key_id: str, wrapped_key: bytes, *, context: bytes) -> bytes:
        """经 Transit decrypt 解包 DEK；校验 vault 密文格式。"""
        # 调用 _require_readable 获取 normalized，供后续业务分支继续处理。
        normalized = self._require_readable(key_id)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 decode 获取 encoded_wrapped_key，供后续业务分支继续处理。
            encoded_wrapped_key = wrapped_key.decode("ascii")
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except UnicodeDecodeError as exc:
            # Vault 密文是 ASCII；非 ASCII 输入不应进入远端请求。
            raise KeyWrapError("Vault Transit ciphertext is invalid") from exc
        # 根据 not _VAULT_CIPHERTEXT_RE.fullmatch(encoded_wrapped_key) 选择对应业务分支。
        if not _VAULT_CIPHERTEXT_RE.fullmatch(encoded_wrapped_key):
            # 先校验版本化格式，再调用 decrypt，减少无效/伪造请求。
            raise KeyWrapError("Vault Transit ciphertext is invalid")
        # 调用 _post 获取 data，供后续业务分支继续处理。
        data = await self._post(
            self._endpoint("decrypt", normalized),
            {
                "ciphertext": encoded_wrapped_key,
                "context": self._encoded_context(context),
            },
        )
        # 调用 get 获取 plaintext，供后续业务分支继续处理。
        plaintext = data.get("plaintext")
        # 根据 not isinstance(plaintext, str) 选择对应业务分支。
        if not isinstance(plaintext, str):
            # Transit 成功响应仍需包含字符串 plaintext 字段才能继续解包。
            raise KeyProviderUnavailableError("Vault Transit plaintext is missing")
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 b64decode 获取 plaintext_key，供后续业务分支继续处理。
            plaintext_key = base64.b64decode(plaintext, validate=True)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (ValueError, TypeError):
            # 远端返回的 plaintext 必须是严格 base64，禁止容错解码。
            raise KeyProviderUnavailableError("Vault Transit plaintext is invalid") from None
        # 根据 len(plaintext_key) != 32 选择对应业务分支。
        if len(plaintext_key) != 32:
            # 远端解包结果必须恢复为固定长度 DEK，异常结果直接丢弃。
            raise KeyProviderUnavailableError("Vault Transit returned an invalid DEK")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return plaintext_key

    # 业务意图：本地组合 unwrap+wrap 完成逻辑密钥轮换，并擦除中间 DEK。
    async def rewrap_key(
        self,
        old_key_id: str,
        new_key_id: str,
        wrapped_key: bytes,
        *,
        context: bytes,
    ) -> bytes:
        """本地组合 unwrap+wrap 完成逻辑密钥轮换，并擦除中间 DEK。"""
        # unwrap 可能短暂产生明文 DEK，finally 确保轮换成功或失败都进入清理路径。
        plaintext_key = await self.unwrap_key(old_key_id, wrapped_key, context=context)
        # 调用 bytearray 获取 buffer，供后续业务分支继续处理。
        buffer = bytearray(plaintext_key)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return await self.wrap_key(new_key_id, bytes(buffer), context=context)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 调用 _wipe 完成当前阶段的外部交互或状态处理。
            _wipe(buffer)
