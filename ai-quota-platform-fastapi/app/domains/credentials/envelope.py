"""Versioned AES-256-GCM envelopes for system- and enterprise-scoped credentials.

版本化 AES-256-GCM 加密信封：将明文凭证封装为可安全落库的密文结构。

密文结构（SecretEnvelope）包含 ciphertext、nonce、wrapped_dek（KEK 包装后的 DEK）、
AAD 版本与摘要、加密时间戳。DEK 由 KeyProvider 按 key_id wrap；AAD 绑定
scope/类型/用途，防止跨租户或跨用途替换密文。
"""

# 模块说明：实现 envelope 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 base64 依赖，使 envelope 使用标准接口完成其职责
import base64

# 装配 Mapping 依赖，使 envelope 使用标准接口完成其职责
from collections.abc import Mapping

# 装配 dataclass, replace 依赖，使 envelope 使用标准接口完成其职责
from dataclasses import dataclass, replace

# 装配 UTC, datetime 依赖，使 envelope 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 hashlib 依赖，使 envelope 使用标准接口完成其职责
import hashlib

# 装配 hmac 依赖，使 envelope 使用标准接口完成其职责
import hmac

# 装配 json 依赖，使 envelope 使用标准接口完成其职责
import json

# 装配 os 依赖，使 envelope 使用标准接口完成其职责
import os

# 装配 Any, cast 依赖，使 envelope 使用标准接口完成其职责
from typing import Any, cast

# 依赖 cryptography 的正式接口处理加密材料与真实性校验
from cryptography.exceptions import InvalidTag

# 依赖 cryptography 的正式接口处理加密材料与真实性校验
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# 复用共享边界 app.domains.credentials.errors，避免在本模块复制其规则
from app.domains.credentials.errors import (
    AADMismatchError,
    EnvelopeValidationError,
    KeyWrapError,
    SecretDecryptionError,
)

# 复用共享边界 app.domains.credentials.key_provider，避免在本模块复制其规则
from app.domains.credentials.key_provider import KeyProvider


# 准备 ENCRYPTION_VERSION，作为当前流程的中间状态或输出数据。
ENCRYPTION_VERSION = 2
# 准备 AAD_VERSION，作为当前流程的中间状态或输出数据。
AAD_VERSION = 2
# 准备 ALGORITHM，作为当前流程的中间状态或输出数据。
ALGORITHM = "AES-256-GCM"
# 准备 _DEK_BYTES，作为当前流程的中间状态或输出数据。
_DEK_BYTES = 32
# 准备 _NONCE_BYTES，作为当前流程的中间状态或输出数据。
_NONCE_BYTES = 12
# 准备 _TAG_BYTES，作为当前流程的中间状态或输出数据。
_TAG_BYTES = 16
# 调用 frozenset 获取 _ENVELOPE_FIELDS，供后续业务分支继续处理。
_ENVELOPE_FIELDS = frozenset(
    {
        "encryption_version",
        "algorithm",
        "key_id",
        "ciphertext",
        "nonce",
        "wrapped_dek",
        "aad_version",
        "aad_digest",
        "encrypted_at",
        "rewrapped_at",
    }
)


# 业务意图：将标识字段规范化为非空字符串，供 AAD 绑定使用。
def _nonempty(value: object, field: str) -> str:
    """将标识字段规范化为非空字符串，供 AAD 绑定使用。

    Args:
        value: 原始字段值。
        field: 字段名，用于错误信息。

    Returns:
        规范化后的字符串。

    Raises:
        EnvelopeValidationError: 字段缺失或为空。
    """
    # 根据 value is None or isinstance(value, bool) 选择对应业务分支。
    if value is None or isinstance(value, bool):
        # bool 不能作为稳定身份编号，且 None 会破坏 AAD 的绑定语义。
        raise EnvelopeValidationError(f"{field} is required for credential AAD")
    # 调用 str 获取 normalized，供后续业务分支继续处理。
    normalized = str(value)
    # 根据 not normalized.strip() 选择对应业务分支。
    if not normalized.strip():
        # 空白标识会让不同记录生成相同或不可追踪的 AAD。
        raise EnvelopeValidationError(f"{field} is required for credential AAD")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return normalized


# 业务意图：可选标识字段：None 保持为 None，否则按非空规则校验。
def _optional_identity(value: object | None, field: str) -> str | None:
    """可选标识字段：None 保持为 None，否则按非空规则校验。"""
    # 根据 value is None 选择对应业务分支。
    if value is None:
        # system credential 的 enterprise_id 可以为空，但显式传值仍需校验。
        return None
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _nonempty(value, field)


# 业务意图：Persisted credential identity bound to an encrypted secret.
@dataclass(frozen=True)
class EnvelopeContext:
    """Persisted credential identity bound to an encrypted secret.

    ``scope_key`` must be copied from the owning database record. It is never
    inferred from ``enterprise_id``: system credentials use an explicit scope key
    with ``enterprise_id=None``; enterprise credentials bind both stored values.

    封装写入 AAD 的身份字段：scope_key、enterprise_id、credential_id、类型与用途。

    """

    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int | str | None
    # 准备 credential_id，作为当前流程的中间状态或输出数据。
    credential_id: int | str
    # 准备 credential_type，作为当前流程的中间状态或输出数据。
    credential_type: str
    # 准备 purpose，作为当前流程的中间状态或输出数据。
    purpose: str

    # 业务意图：构造绑定到密文的 AAD（附加认证数据）字节串。
    def aad(
        self,
        *,
        encryption_version: int = ENCRYPTION_VERSION,
        aad_version: int = AAD_VERSION,
    ) -> bytes:
        """构造绑定到密文的 AAD（附加认证数据）字节串。

        使用排序键的紧凑 JSON，保证同一身份跨进程生成一致 AAD。
        """
        # 准备 payload，作为当前流程的中间状态或输出数据。
        payload = {
            "aad_version": aad_version,
            "credential_id": _nonempty(self.credential_id, "credential_id"),
            "credential_type": _nonempty(self.credential_type, "credential_type"),
            "encryption_version": encryption_version,
            "purpose": _nonempty(self.purpose, "purpose"),
            "scope_key": _nonempty(self.scope_key, "scope_key"),
            "enterprise_id": _optional_identity(self.enterprise_id, "enterprise_id"),
        }
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return json.dumps(
            payload,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")


# 业务意图：将二进制字段编码为 ASCII base64，便于 JSON 序列化。
def _b64encode(value: bytes) -> str:
    """将二进制字段编码为 ASCII base64，便于 JSON 序列化。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return base64.b64encode(value).decode("ascii")


# 业务意图：严格校验并解码 base64 字段。
def _b64decode(value: Any, field: str) -> bytes:
    """严格校验并解码 base64 字段。"""
    # 根据 not isinstance(value, str) or not value 选择对应业务分支。
    if not isinstance(value, str) or not value:
        # 缺字段和空字符串都不能被解释成空二进制材料。
        raise EnvelopeValidationError(f"{field} is missing")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # validate=True 拒绝容错字符，确保持久化格式可被唯一还原。
        return base64.b64decode(value, validate=True)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (ValueError, TypeError) as exc:
        # 由统一的信封校验错误承接解析失败，不把 base64 异常泄漏给调用方。
        raise EnvelopeValidationError(f"{field} is not valid base64") from exc


# 业务意图：解析带时区的 ISO 时间并归一到 UTC。
def _parse_datetime(value: Any, field: str) -> datetime:
    """解析带时区的 ISO 时间并归一到 UTC。"""
    # 根据 not isinstance(value, str) or not value 选择对应业务分支。
    if not isinstance(value, str) or not value:
        # 信封时间缺失时无法判断审计顺序，必须拒绝。
        raise EnvelopeValidationError(f"{field} is missing")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 兼容 RFC3339 的 Z 写法，再由 datetime 统一解析。
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 不接受模糊时间格式，避免不同进程还原出不同的加密时间。
        raise EnvelopeValidationError(f"{field} is invalid") from exc
    # 根据 parsed.tzinfo is None 选择对应业务分支。
    if parsed.tzinfo is None:
        # 持久化时间必须携带时区，不能把本地 wall time 当作 UTC。
        raise EnvelopeValidationError(f"{field} must include a timezone")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return parsed.astimezone(UTC)


# 业务意图：Self-describing encrypted secret safe to persist as structured data.
@dataclass(frozen=True)
class SecretEnvelope:
    """Self-describing encrypted secret safe to persist as structured data.

    自描述加密信封，字段均可安全持久化（不含明文）。

    Attributes:
        encryption_version: 加密格式版本号。
        algorithm: 对称算法标识，当前固定 AES-256-GCM。
        key_id: 包装 DEK 所用的逻辑密钥 ID。
        ciphertext: AES-GCM 输出（含 auth tag）。
        nonce: 12 字节随机 nonce。
        wrapped_dek: 经 KeyProvider 包装后的 32 字节 DEK。
        aad_version: AAD schema 版本。
        aad_digest: AAD 的 SHA-256 摘要，用于快速身份核对。
        encrypted_at: 加密完成时间（timezone-aware）。
        rewrapped_at: 最近一次仅轮换 DEK 包装的时间。

    """

    # 准备 encryption_version，作为当前流程的中间状态或输出数据。
    encryption_version: int
    # 准备 algorithm，作为当前流程的中间状态或输出数据。
    algorithm: str
    # 准备 key_id，作为当前流程的中间状态或输出数据。
    key_id: str
    # 准备 ciphertext，作为当前流程的中间状态或输出数据。
    ciphertext: bytes
    # 准备 nonce，作为当前流程的中间状态或输出数据。
    nonce: bytes
    # 准备 wrapped_dek，作为当前流程的中间状态或输出数据。
    wrapped_dek: bytes
    # 准备 aad_version，作为当前流程的中间状态或输出数据。
    aad_version: int
    # 准备 aad_digest，作为当前流程的中间状态或输出数据。
    aad_digest: bytes
    # 准备 encrypted_at，作为当前流程的中间状态或输出数据。
    encrypted_at: datetime
    # 准备 rewrapped_at，作为当前流程的中间状态或输出数据。
    rewrapped_at: datetime | None = None

    # 业务意图：将信封序列化为可 JSON 化的字典（二进制字段 base64）。
    def to_dict(self) -> dict[str, Any]:
        """将信封序列化为可 JSON 化的字典（二进制字段 base64）。"""
        # rewrapped_at 仅在发生过 DEK 轮换时存在，未轮换信封保持 JSON null。
        return {
            "encryption_version": self.encryption_version,
            "algorithm": self.algorithm,
            "key_id": self.key_id,
            "ciphertext": _b64encode(self.ciphertext),
            "nonce": _b64encode(self.nonce),
            "wrapped_dek": _b64encode(self.wrapped_dek),
            "aad_version": self.aad_version,
            "aad_digest": _b64encode(self.aad_digest),
            "encrypted_at": self.encrypted_at.astimezone(UTC).isoformat(),
            "rewrapped_at": (self.rewrapped_at.astimezone(UTC).isoformat() if self.rewrapped_at else None),
        }

    # 业务意图：从字典反序列化信封并校验字段集合。
    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> SecretEnvelope:
        """从字典反序列化信封并校验字段集合。"""
        # 根据 not isinstance(payload, Mapping) 选择对应业务分支。
        if not isinstance(payload, Mapping):
            # 只有对象才能表达完整信封，列表/标量不进入字段校验。
            raise EnvelopeValidationError("credential envelope must be an object")
        # 根据 any((field not in _ENVELOPE_FIELDS for field in payload)) 选择对应业务分支。
        if any(field not in _ENVELOPE_FIELDS for field in payload):
            # 拒绝未知字段，避免调用方误把另一版本格式当作当前信封。
            raise EnvelopeValidationError("credential envelope contains unknown fields")
        # 调用 get 获取 rewrapped_raw，供后续业务分支继续处理。
        rewrapped_raw = payload.get("rewrapped_at")
        # 版本/算法/键身份在解密或轮换前由 _validate_envelope 验证；此处保留原始值，
        # 不提前改变畸形信封的拒绝时机，cast 仅描述验证成功后的字段契约。
        # 可选轮换时间只在字段有值时解析，缺失/显式 null 均还原为 None。
        return cls(
            encryption_version=cast(int, payload.get("encryption_version")),
            algorithm=cast(str, payload.get("algorithm")),
            key_id=cast(str, payload.get("key_id")),
            ciphertext=_b64decode(payload.get("ciphertext"), "ciphertext"),
            nonce=_b64decode(payload.get("nonce"), "nonce"),
            wrapped_dek=_b64decode(payload.get("wrapped_dek"), "wrapped_dek"),
            aad_version=cast(int, payload.get("aad_version")),
            aad_digest=_b64decode(payload.get("aad_digest"), "aad_digest"),
            encrypted_at=_parse_datetime(payload.get("encrypted_at"), "encrypted_at"),
            rewrapped_at=(_parse_datetime(rewrapped_raw, "rewrapped_at") if rewrapped_raw is not None else None),
        )


# 业务意图：就地清零 bytearray，降低 DEK 明文在内存中的残留时间。
def _wipe(buffer: bytearray) -> None:
    """就地清零 bytearray，降低 DEK 明文在内存中的残留时间。"""
    # 逐字节覆盖可变缓冲区；调用方仍需避免额外复制 DEK 明文。
    for index in range(len(buffer)):
        # 准备 buffer[index]，作为当前流程的中间状态或输出数据。
        buffer[index] = 0


# 业务意图：Encrypt, decrypt, and rewrap secrets without plaintext fallback.
class SecretEnvelopeService:
    """Encrypt, decrypt, and rewrap secrets without plaintext fallback.

    无明文回退的加解密与 DEK 再包装服务。

    """

    # 业务意图：绑定密钥提供者，用于 wrap/unwrap DEK。
    def __init__(self, key_provider: KeyProvider) -> None:
        """绑定密钥提供者，用于 wrap/unwrap DEK。"""
        # 根据 not isinstance(key_provider, KeyProvider) 选择对应业务分支。
        if not isinstance(key_provider, KeyProvider):
            # 没有完整 KeyProvider 契约时无法保证 DEK 的包装与轮换安全。
            raise TypeError("key_provider must implement KeyProvider")
        # 准备 self._key_provider，作为当前流程的中间状态或输出数据。
        self._key_provider = key_provider

    # 业务意图：校验信封版本、算法、nonce/密文长度与时间戳时区。
    @staticmethod
    def _validate_envelope(envelope: SecretEnvelope) -> None:
        """校验信封版本、算法、nonce/密文长度与时间戳时区。"""
        # 根据 envelope.encryption_version != ENCRYPTION_VERSION 选择对应业务分支。
        if envelope.encryption_version != ENCRYPTION_VERSION:
            # 格式版本不匹配时不能猜测字段含义或尝试降级解密。
            raise EnvelopeValidationError("unsupported credential encryption version")
        # 根据 envelope.algorithm != ALGORITHM 选择对应业务分支。
        if envelope.algorithm != ALGORITHM:
            # 当前服务只承诺 AES-256-GCM，其他算法必须由专门迁移路径处理。
            raise EnvelopeValidationError("unsupported credential encryption algorithm")
        # 根据 envelope.aad_version != AAD_VERSION 选择对应业务分支。
        if envelope.aad_version != AAD_VERSION:
            # AAD 结构版本变化会改变身份绑定，不能用旧版本继续解密。
            raise EnvelopeValidationError("unsupported credential AAD version")
        # 根据 not isinstance(envelope.key_id, str) or not envelope.key_id.strip() 选择对应业务分支。
        if not isinstance(envelope.key_id, str) or not envelope.key_id.strip():
            # 缺少逻辑 key_id 就无法选择 unwrap 密钥，也无法追踪轮换来源。
            raise EnvelopeValidationError("credential envelope key_id is missing")
        # 根据 len(envelope.nonce) != _NONCE_BYTES 选择对应业务分支。
        if len(envelope.nonce) != _NONCE_BYTES:
            # AES-GCM nonce 长度固定，错误长度可能破坏认证安全边界。
            raise EnvelopeValidationError("credential envelope nonce is invalid")
        # 根据 len(envelope.ciphertext) < _TAG_BYTES 选择对应业务分支。
        if len(envelope.ciphertext) < _TAG_BYTES:
            # 密文至少要包含 GCM authentication tag，过短值不可能有效解密。
            raise EnvelopeValidationError("credential envelope ciphertext is invalid")
        # 根据 not envelope.wrapped_dek 选择对应业务分支。
        if not envelope.wrapped_dek:
            # 没有 wrapped DEK 就无法获得解密密钥，即使 ciphertext 存在也不能回退。
            raise EnvelopeValidationError("credential envelope wrapped DEK is missing")
        # 根据 len(envelope.aad_digest) != hashlib.sha256().digest_size 选择对应业务分支。
        if len(envelope.aad_digest) != hashlib.sha256().digest_size:
            # 摘要长度固定为 SHA-256 输出，长度异常表示信封已损坏或格式不兼容。
            raise EnvelopeValidationError("credential envelope AAD digest is invalid")
        # 根据 envelope.encrypted_at.tzinfo is None 选择对应业务分支。
        if envelope.encrypted_at.tzinfo is None:
            # 加密时间用于审计和轮换判断，必须保留明确时区。
            raise EnvelopeValidationError("credential envelope timestamp must be timezone-aware")

    # 业务意图：按信封版本重建 AAD，并用常量时间比较校验 aad_digest。
    @staticmethod
    def _aad_for(envelope: SecretEnvelope, context: EnvelopeContext) -> bytes:
        """按信封版本重建 AAD，并用常量时间比较校验 aad_digest。"""
        # 调用 aad 获取 aad，供后续业务分支继续处理。
        aad = context.aad(
            encryption_version=envelope.encryption_version,
            aad_version=envelope.aad_version,
        )
        # 根据 not hmac.compare_digest(hashlib.sha256(aad).digest(), envelope.aad_digest) 选择对应业务分支。
        if not hmac.compare_digest(hashlib.sha256(aad).digest(), envelope.aad_digest):
            # 常量时间比较防止通过耗时差异探测身份摘要，错误时禁止继续 unwrap。
            raise AADMismatchError("credential envelope identity does not match")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return aad

    # 业务意图：生成随机 DEK，AES-GCM 加密明文并用 active key wrap DEK。
    async def encrypt(
        self,
        secret: str | bytes,
        context: EnvelopeContext,
    ) -> SecretEnvelope:
        """生成随机 DEK，AES-GCM 加密明文并用 active key wrap DEK。

        失败路径不返回部分信封；finally 中擦除 DEK 明文。
        """
        # 根据 isinstance(secret, str) 选择对应业务分支。
        if isinstance(secret, str):
            # 文本秘密只在进入加密 API 时编码，信封本身永远不保存明文。
            plaintext = secret.encode("utf-8")
        # 根据 isinstance(secret, bytes) 选择对应业务分支。
        elif isinstance(secret, bytes):
            # bytes 视为调用方已确定编码的秘密材料，直接交给 AES-GCM。
            plaintext = secret
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 不接受可隐式转换的对象，避免把调试对象 repr 当作凭证。
            raise TypeError("credential secret must be str or bytes")
        # 根据 not plaintext 选择对应业务分支。
        if not plaintext:
            # 空秘密没有业务价值，也会掩盖配置遗漏。
            raise EnvelopeValidationError("credential secret must not be empty")

        # 调用 aad 获取 aad，供后续业务分支继续处理。
        aad = context.aad()
        # 准备 key_id，作为当前流程的中间状态或输出数据。
        key_id = self._key_provider.active_key_id
        # 每密文独立 DEK，降低单一 KEK 直接暴露面
        dek = bytearray(os.urandom(_DEK_BYTES))
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 urandom 获取 nonce，供后续业务分支继续处理。
            nonce = os.urandom(_NONCE_BYTES)
            # 调用 encrypt 获取 ciphertext，供后续业务分支继续处理。
            ciphertext = AESGCM(bytes(dek)).encrypt(nonce, plaintext, aad)
            # 调用 wrap_key 获取 wrapped_dek，供后续业务分支继续处理。
            wrapped_dek = await self._key_provider.wrap_key(
                key_id,
                bytes(dek),
                context=aad,
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (EnvelopeValidationError, KeyWrapError):
            # 已知配置/包装错误原样传播，finally 仍负责清理 DEK。
            raise
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception:
            # Never return plaintext or a partial envelope on any failure.
            # 未知加密失败不转换成成功响应，调用方只能看到异常而非半成品。
            raise
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 调用 _wipe 完成当前阶段的外部交互或状态处理。
            _wipe(dek)

        # 调用 SecretEnvelope 获取 envelope，供后续业务分支继续处理。
        envelope = SecretEnvelope(
            encryption_version=ENCRYPTION_VERSION,
            algorithm=ALGORITHM,
            key_id=key_id,
            ciphertext=ciphertext,
            nonce=nonce,
            wrapped_dek=wrapped_dek,
            aad_version=AAD_VERSION,
            aad_digest=hashlib.sha256(aad).digest(),
            encrypted_at=datetime.now(UTC),
        )
        # 调用 _validate_envelope 完成当前阶段的外部交互或状态处理。
        self._validate_envelope(envelope)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return envelope

    # 业务意图：校验信封与 AAD 后 unwrap DEK，再 AES-GCM 解密。
    async def decrypt(
        self,
        envelope: SecretEnvelope,
        context: EnvelopeContext,
    ) -> bytes:
        """校验信封与 AAD 后 unwrap DEK，再 AES-GCM 解密。"""
        # 调用 _validate_envelope 完成当前阶段的外部交互或状态处理。
        self._validate_envelope(envelope)
        # 调用 _aad_for 获取 aad，供后续业务分支继续处理。
        aad = self._aad_for(envelope, context)
        # 调用 unwrap_key 获取 plaintext_dek，供后续业务分支继续处理。
        plaintext_dek = await self._key_provider.unwrap_key(
            envelope.key_id,
            envelope.wrapped_dek,
            context=aad,
        )
        # 根据 len(plaintext_dek) != _DEK_BYTES 选择对应业务分支。
        if len(plaintext_dek) != _DEK_BYTES:
            # unwrap 结果必须恢复固定长度 DEK，异常长度不能交给 AES-GCM。
            raise KeyWrapError("unwrapped credential DEK has an invalid size")

        # 调用 bytearray 获取 dek，供后续业务分支继续处理。
        dek = bytearray(plaintext_dek)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return AESGCM(bytes(dek)).decrypt(envelope.nonce, envelope.ciphertext, aad)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except InvalidTag as exc:
            # authentication tag 失败代表密文、AAD 或密钥不匹配，统一转为解密错误。
            raise SecretDecryptionError("credential secret authentication failed") from exc
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception as exc:
            # 其他底层解密失败也不向上暴露密码学实现细节。
            raise SecretDecryptionError("credential secret decryption failed") from exc
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 调用 _wipe 完成当前阶段的外部交互或状态处理。
            _wipe(dek)

    # 业务意图：解密并为 UTF-8 文本。
    async def decrypt_text(
        self,
        envelope: SecretEnvelope,
        context: EnvelopeContext,
    ) -> str:
        """解密并为 UTF-8 文本。"""
        # 调用 decrypt 获取 plaintext，供后续业务分支继续处理。
        plaintext = await self.decrypt(envelope, context)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return plaintext.decode("utf-8")
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except UnicodeDecodeError:
            # decrypt 返回的 bytes 不保证是文本，只有 UTF-8 成功才进入文本接口。
            raise SecretDecryptionError("credential secret is not valid UTF-8") from None

    # 业务意图：Rewrap only the DEK; the secret ciphertext is not decrypted.
    async def rewrap(
        self,
        envelope: SecretEnvelope,
        context: EnvelopeContext,
        *,
        target_key_id: str | None = None,
    ) -> SecretEnvelope:
        """Rewrap only the DEK; the secret ciphertext is not decrypted.

        仅 rewrap DEK，不解密业务密文，用于密钥轮换。

        """

        # 调用 _validate_envelope 完成当前阶段的外部交互或状态处理。
        self._validate_envelope(envelope)
        # 调用 _aad_for 获取 aad，供后续业务分支继续处理。
        aad = self._aad_for(envelope, context)
        # 轮换目标默认落到当前 ACTIVE 密钥
        new_key_id = target_key_id or self._key_provider.active_key_id
        # rewrap 只替换 DEK 外层包装，不触碰 ciphertext，避免重新加密带来明文暴露面。
        wrapped_dek = await self._key_provider.rewrap_key(
            envelope.key_id,
            new_key_id,
            envelope.wrapped_dek,
            context=aad,
        )
        # 根据 not isinstance(wrapped_dek, bytes) or not wrapped_dek 选择对应业务分支。
        if not isinstance(wrapped_dek, bytes) or not wrapped_dek:
            # provider 返回空或非 bytes 表示轮换没有产生可持久化的包装结果。
            raise KeyWrapError("rewrapped credential DEK is invalid")
        # 调用 replace 获取 rewrapped，供后续业务分支继续处理。
        rewrapped = replace(
            envelope,
            key_id=new_key_id,
            wrapped_dek=wrapped_dek,
            rewrapped_at=datetime.now(UTC),
        )
        # 调用 _validate_envelope 完成当前阶段的外部交互或状态处理。
        self._validate_envelope(rewrapped)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return rewrapped
