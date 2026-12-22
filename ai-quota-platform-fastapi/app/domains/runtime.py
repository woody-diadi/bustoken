"""Request-time adapters shared by the QUOTA-EQ domain composition root.

BE-05 intentionally removes the former budget/grant/entitlement runtime.  The
gateway now receives its durable lifecycle and upstream adapters from the
application composition root; this module retains only authentication, scope,
credential, clock, and safe serialization helpers.

请求期适配：访问密钥认证、会计范围解析、供应商凭据材料与网关运行时组装。不再包含已移除的预算/授权运行时。
"""

# 模块说明：实现 runtime 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 base64 依赖，使 runtime 使用标准接口完成其职责
import base64

# 装配 Awaitable, Callable, Mapping, Sequence 依赖，使 runtime 使用标准接口完成其职责
from collections.abc import Awaitable, Callable, Mapping, Sequence

# 装配 dataclass 依赖，使 runtime 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 UTC, datetime 依赖，使 runtime 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 lru_cache 依赖，使 runtime 使用标准接口完成其职责
from functools import lru_cache

# 装配 hashlib 依赖，使 runtime 使用标准接口完成其职责
import hashlib

# 装配 hmac 依赖，使 runtime 使用标准接口完成其职责
import hmac

# 装配 json 依赖，使 runtime 使用标准接口完成其职责
import json

# 装配 os 依赖，使 runtime 使用标准接口完成其职责
import os

# 装配 secrets 依赖，使 runtime 使用标准接口完成其职责
import secrets

# 装配 Any, overload 依赖，使 runtime 使用标准接口完成其职责
from typing import Any, overload

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# Authentication needs scalar identity/limits only, never the mapper-default relationship graph.
from sqlalchemy.orm import Load

# Optional timing retains only fixed labels and identifier digests.
from app.core import performance

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import async_session

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import AccountingScope, ScopeSnapshot

# 复用共享边界 app.domains.credentials，避免在本模块复制其规则
from app.domains.credentials import (
    CredentialScope,
    CredentialSecretBinding,
    CredentialSecretReference,
    HMACSHA256Fingerprinter,
    ProviderApiKeyCredential,
    ProviderCredential,
    SqlAlchemyCredentialRepository,
)

# 复用共享边界 app.domains.credentials.config，避免在本模块复制其规则
from app.domains.credentials.config import load_key_provider_from_env

# 复用共享边界 app.domains.credentials.key_provider，避免在本模块复制其规则
from app.domains.credentials.key_provider import LocalKeyringProvider

# 复用共享边界 app.domains.credentials.vault，避免在本模块复制其规则
from app.domains.credentials.vault import CredentialVault

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import (
    AccessKey,
    Department,
    Project,
    ProjectDepartmentAllocation,
)

# 仅共用安全状态读取，保留运行时独立的字段隐藏与序列化格式。
from app.domains.model_support import serialize_loaded_columns

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User as PlatformUser

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider, ProviderAccount

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_now as utc_now


# 准备 _UTC，作为当前流程的中间状态或输出数据。
_UTC = UTC
# 准备 _KEY_PREFIX，作为当前流程的中间状态或输出数据。
_KEY_PREFIX = "bt2_"


# 业务意图：Safe stable error raised at a domain application boundary.
class DomainRuntimeError(RuntimeError):
    """Safe stable error raised at a domain application boundary.

    域边界稳定错误，默认 HTTP 409。
    """

    # 业务意图：保存稳定错误码与 HTTP 状态。
    def __init__(self, code: str, message: str | None = None, *, status_code: int = 409) -> None:
        """保存稳定错误码与 HTTP 状态。"""

        # 准备 self.code，作为当前流程的中间状态或输出数据。
        self.code = code
        # 准备 self.status_code，作为当前流程的中间状态或输出数据。
        self.status_code = status_code
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(message or code)


# 业务意图：转为数据库使用的 UTC naive。
def db_datetime(value: datetime) -> datetime:
    """转为数据库使用的 UTC naive。"""

    # 准备 normalized，作为当前流程的中间状态或输出数据。
    normalized = value if value.tzinfo is not None else value.replace(tzinfo=_UTC)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return normalized.astimezone(_UTC).replace(tzinfo=None)


# 非空输入一定返回非空时间；重载保留调用方已经完成的空值检查。
@overload
def utc_value(value: datetime) -> datetime: ...


# 可空输入保留原有空值语义。
@overload
def utc_value(value: None) -> None: ...


# 业务意图：None 保持为空，naive 视为 UTC。
def utc_value(value: datetime | None) -> datetime | None:
    """None 保持为空，naive 视为 UTC。"""

    # 根据 value is None 选择对应业务分支。
    if value is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 根据 value.tzinfo is None 选择对应业务分支。
    if value.tzinfo is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value.replace(tzinfo=_UTC)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.astimezone(_UTC)


# 业务意图：递归把 Decimal/datetime/bytes 转成可公开 JSON。
def _json_value(value: Any) -> Any:
    """递归把 Decimal/datetime/bytes 转成可公开 JSON。"""

    # 装配 Decimal 依赖，使 _json_value 使用标准接口完成其职责
    from decimal import Decimal

    # 根据 isinstance(value, Decimal) 选择对应业务分支。
    if isinstance(value, Decimal):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return str(value)
    # 根据 isinstance(value, datetime) 选择对应业务分支。
    if isinstance(value, datetime):
        # 调用 utc_value 获取 normalized，供后续业务分支继续处理。
        normalized = utc_value(value)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return normalized.isoformat() if normalized else None
    # 根据 isinstance(value, bytes) 选择对应业务分支。
    if isinstance(value, bytes):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value.hex()
    # 根据 isinstance(value, Mapping) 选择对应业务分支。
    if isinstance(value, Mapping):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {str(key): _json_value(item) for key, item in value.items()}
    # 根据 isinstance(value, (list, tuple, set, frozenset)) 选择对应业务分支。
    if isinstance(value, (list, tuple, set, frozenset)):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [_json_value(item) for item in value]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：导出模型字段，自动隐藏 secret/cipher 列。
def model_public_dict(model: Any, *, secret_fields: Sequence[str] = ()) -> dict[str, Any]:
    """导出模型字段，自动隐藏 secret/cipher 列。"""

    # 调用 set 获取 blocked，供后续业务分支继续处理。
    blocked = set(secret_fields)
    # 继续使用物理列名及原 secret/cipher 过滤，惰性执行每个字段的可见性判断。
    names = (
        column.name
        for column in model.__table__.columns
        if column.name not in blocked and "secret" not in column.name and "cipher" not in column.name
    )
    # 将 serialize_loaded_columns、model、names、_json_value 交还调用方，作为 model_public_dict 的处理结果
    return serialize_loaded_columns(model, names, serializer=_json_value)


# 业务意图：解码至少 32 字节的 base64 密钥材料。
def _decode_key_material(value: object, field_name: str) -> bytes:
    """解码至少 32 字节的 base64 密钥材料。"""

    # 根据 not isinstance(value, str) or not value.strip() 选择对应业务分支。
    if not isinstance(value, str) or not value.strip():
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be a base64 string")
    # 调用 strip 获取 encoded，供后续业务分支继续处理。
    encoded = value.strip()
    # 根据 encoded.startswith('base64:') 选择对应业务分支。
    if encoded.startswith("base64:"):
        # 准备 encoded，作为当前流程的中间状态或输出数据。
        encoded = encoded[7:]
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 b64decode 获取 material，供后续业务分支继续处理。
        material = base64.b64decode(encoded, validate=True)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (TypeError, ValueError):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} is not valid base64") from None
    # 根据 len(material) < 32 选择对应业务分支。
    if len(material) < 32:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must contain at least 32 bytes")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return material


# 业务意图：HMAC pepper keyring; plaintext keys are never persisted.
@lru_cache(maxsize=1)
def _parsed_access_peppers(raw: str) -> tuple[tuple[str, bytes], ...]:
    """Reuse decoding only for byte-identical configuration, never for authentication decisions."""
    # Immutable material is copied into each keyring; environment changes cannot select an old entry.
    decoded = json.loads(raw)
    # 用 isinstance、decoded、dict 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(decoded, dict):
        # 终止 _parsed_access_peppers 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("keyring must be an object")
    # 将 tuple、key、_decode_key_material、value、decoded.items 交还调用方，作为 _parsed_access_peppers 的处理结果
    return tuple((key, _decode_key_material(value, f"pepper {key}")) for key, value in decoded.items())


@lru_cache(maxsize=1)
def _parsed_fingerprint_keys(raw: str) -> tuple[tuple[str, bytes], ...]:
    """Avoid repeating JSON/base64 decoding while preserving per-call active-key validation."""
    # Separate one-entry caches avoid cross-purpose eviction and retain no decrypted provider credential.
    decoded = json.loads(raw)
    # 用 isinstance、decoded、dict 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(decoded, dict):
        # 终止 _parsed_fingerprint_keys 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("fingerprint keyring must be an object")
    # 将 tuple、key、_decode_key_material、value、decoded.items 交还调用方，作为 _parsed_fingerprint_keys 的处理结果
    return tuple((key, _decode_key_material(value, f"fingerprint {key}")) for key, value in decoded.items())


class AccessKeyKeyring:
    """HMAC pepper keyring; plaintext keys are never persisted.

    HMAC pepper 钥匙串，明文访问密钥从不落库。
    """

    # 业务意图：校验 pepper 集合完整且每把钥匙不少于 32 字节。
    def __init__(self, keys: Mapping[str, bytes], *, active_key_id: str) -> None:
        """校验 pepper 集合完整且每把钥匙不少于 32 字节。"""

        # 准备 normalized，作为当前流程的中间状态或输出数据。
        normalized = {str(key): bytes(value) for key, value in keys.items()}
        # 根据 not normalized or active_key_id not in normalized 选择对应业务分支。
        if not normalized or active_key_id not in normalized:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("AccessKey pepper keyring is incomplete")
        # 根据 any((len(value) < 32 for value in normalized.values())) 选择对应业务分支。
        if any(len(value) < 32 for value in normalized.values()):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("AccessKey pepper keys must contain at least 32 bytes")
        # 准备 self._keys，作为当前流程的中间状态或输出数据。
        self._keys = normalized
        # 准备 self.active_key_id，作为当前流程的中间状态或输出数据。
        self.active_key_id = active_key_id

    # 业务意图：从环境加载 pepper；DEBUG 下可用 SECRET_KEY 派生开发钥匙。
    @classmethod
    def from_environment(cls) -> AccessKeyKeyring:
        """从环境加载 pepper；DEBUG 下可用 SECRET_KEY 派生开发钥匙。"""

        # 调用 strip 获取 raw，供后续业务分支继续处理。
        raw = str(
            os.environ.get("ACCESS_KEY_PEPPERS_JSON")
            if "ACCESS_KEY_PEPPERS_JSON" in os.environ
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else getattr(settings, "ACCESS_KEY_PEPPERS_JSON", "")
        ).strip()
        # 调用 strip 获取 active，供后续业务分支继续处理。
        active = str(
            os.environ.get("ACCESS_KEY_ACTIVE_PEPPER_ID")
            if "ACCESS_KEY_ACTIVE_PEPPER_ID" in os.environ
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else getattr(settings, "ACCESS_KEY_ACTIVE_PEPPER_ID", "")
        ).strip()
        # 仅开发模式允许从 SECRET_KEY 派生 pepper，生产必须显式配置。
        if not raw and getattr(settings, "DEBUG", False):
            # 调用 digest 获取 material，供后续业务分支继续处理。
            material = hashlib.sha256(str(settings.SECRET_KEY).encode()).digest()
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return cls({"debug-derived": material}, active_key_id="debug-derived")
        # 根据 not raw or not active 选择对应业务分支。
        if not raw or not active:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise DomainRuntimeError("access_key_keyring_unavailable", status_code=503)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 loads 获取 decoded，供后续业务分支继续处理。
            # Construct a fresh wrapper so callers cannot mutate the cached immutable material.
            keys = dict(_parsed_access_peppers(raw))
            # 将 cls、keys、active 交还调用方，作为 from_environment 的处理结果
            return cls(keys, active_key_id=active)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (ValueError, json.JSONDecodeError) as error:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise DomainRuntimeError("access_key_keyring_invalid", str(error), status_code=503) from error

    # 业务意图：用指定或当前 pepper 计算 HMAC-SHA256。
    def digest(self, value: str, *, key_id: str | None = None) -> bytes:
        """用指定或当前 pepper 计算 HMAC-SHA256。"""

        # 准备 selected，作为当前流程的中间状态或输出数据。
        selected = key_id or self.active_key_id
        # 调用 get 获取 material，供后续业务分支继续处理。
        material = self._keys.get(selected)
        # 根据 material is None 选择对应业务分支。
        if material is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise DomainRuntimeError("access_key_pepper_unavailable", status_code=503)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return hmac.digest(material, value.encode(), "sha256")

    # 业务意图：生成 bt2_ 前缀明文密钥、前缀、哈希和 pepper id。
    def generate(self) -> tuple[str, str, bytes, str]:
        """生成 bt2_ 前缀明文密钥、前缀、哈希和 pepper id。"""

        # 准备 raw，作为当前流程的中间状态或输出数据。
        raw = _KEY_PREFIX + secrets.token_urlsafe(32)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return raw, raw[:16], self.digest(raw), self.active_key_id


# 业务意图：认证通过的访问密钥及其属主用户。
@dataclass(frozen=True)
class AuthenticatedAccessKey:
    """认证通过的访问密钥及其属主用户。"""

    # 准备 key，作为当前流程的中间状态或输出数据。
    key: AccessKey
    # 准备 user，作为当前流程的中间状态或输出数据。
    user: PlatformUser


# 业务意图：用 HMAC pepper 校验明文访问密钥。
class AccessKeyAuthenticator:
    """用 HMAC pepper 校验明文访问密钥。"""

    # 业务意图：绑定密钥环。
    def __init__(self, keyring: AccessKeyKeyring) -> None:
        """绑定密钥环。"""

        # 准备 self.keyring，作为当前流程的中间状态或输出数据。
        self.keyring = keyring

    # 业务意图：按前缀查出候选，常量时间比较哈希，并校验用户与企业可用。
    # Time the existing boundary without changing its transaction or exception semantics.
    @performance.timed("auth")
    async def authenticate(self, session: AsyncSession, raw_key: str) -> AuthenticatedAccessKey:
        """按前缀查出候选，常量时间比较哈希，并校验用户与企业可用。"""

        # 根据 not isinstance(raw_key, str) or not 20 <= len(raw_key) <= 512 选择对应业务分支。
        if not isinstance(raw_key, str) or not 20 <= len(raw_key) <= 512:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise DomainRuntimeError("invalid_access_key", "invalid API key", status_code=401)
        # LEFT JOIN retains unmatched owners/enterprises so HMAC rejection keeps its original priority.
        rows = (
            await session.execute(
                select(AccessKey, PlatformUser, Enterprise)
                .outerjoin(
                    PlatformUser,
                    (PlatformUser.id == AccessKey.owner_user_id)
                    & (PlatformUser.enterprise_id == AccessKey.enterprise_id)
                    & PlatformUser.is_active.is_(True)
                    & PlatformUser.deleted_at.is_(None),
                )
                .outerjoin(Enterprise, Enterprise.id == AccessKey.enterprise_id)
                .where(AccessKey.key_prefix == raw_key[:16], AccessKey.status == "active")
                # Keep this query local: User's selectin enterprise/department/custom-role loaders are unused here.
                .options(Load(PlatformUser).raiseload("*"))
            )
        ).all()
        # 调用 utc_now 获取 now，供后续业务分支继续处理。
        now = utc_now()
        # 准备 matched，作为当前流程的中间状态或输出数据。
        matched: tuple[AccessKey, PlatformUser | None, Enterprise | None] | None = None
        # Keep every prefix collision eligible for the original per-key expiry/pepper/HMAC checks.
        for candidate, owner, enterprise in rows:
            # Keep the state check here as a second boundary even though the
            # candidate query is already restricted to active rows.
            if candidate.status != "active":
                # 根据当前条件调整循环控制流。
                continue
            # 根据 candidate.expires_at is not None and utc_value(candidate.expires_at) <= now 选择对应业务分支。
            if candidate.expires_at is not None and utc_value(candidate.expires_at) <= now:
                # 根据当前条件调整循环控制流。
                continue
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 digest 获取 expected，供后续业务分支继续处理。
                expected = self.keyring.digest(raw_key, key_id=candidate.pepper_key_id)
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except DomainRuntimeError:
                # 根据当前条件调整循环控制流。
                continue
            # 根据 candidate.key_hash is not None and hmac.compare_digest(bytes(candidate.key_hash),… 选择对应业务分支。
            if candidate.key_hash is not None and hmac.compare_digest(bytes(candidate.key_hash), expected):
                # 准备 matched，作为当前流程的中间状态或输出数据。
                matched = (candidate, owner, enterprise)
                # 根据当前条件调整循环控制流。
                break
        # 根据 matched is None 选择对应业务分支。
        if matched is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise DomainRuntimeError("invalid_access_key", "invalid API key", status_code=401)
        # Only the HMAC-matched row may expose owner or enterprise availability errors.
        key, user, enterprise = matched
        # 根据 user is None 选择对应业务分支。
        if user is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise DomainRuntimeError("access_key_owner_unavailable", status_code=401)
        if enterprise is None or not enterprise.is_active:
            # 终止 authenticate 此条失败路径，将异常交给调用方决定后续处理
            raise DomainRuntimeError("enterprise_disabled", status_code=401)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return AuthenticatedAccessKey(key, user)


# 业务意图：Resolve one immutable accounting scope for an authenticated Key.
class ScopeResolver:
    """Resolve one immutable accounting scope for an authenticated Key.

    为已认证 Key 解析唯一会计范围。
    """

    # 业务意图：把已认证密钥解析成不可变会计范围。
    async def resolve(
        self,
        session: AsyncSession,
        authenticated: AuthenticatedAccessKey,
        *,
        client_type: str,
        now: datetime,
    ) -> ScopeSnapshot:
        """把已认证密钥解析成不可变会计范围。"""

        # 准备 key，作为当前流程的中间状态或输出数据。
        key = authenticated.key
        # 准备 user，作为当前流程的中间状态或输出数据。
        user = authenticated.user
        # 根据 not key.allowed_client_types or client_type not in set(key.allowed_client_types) 选择对应业务分支。
        if not key.allowed_client_types or client_type not in set(key.allowed_client_types):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise DomainRuntimeError("client_type_not_allowed", status_code=403)
        # 根据 user.role not in {'employee', 'department_admin'} 选择对应业务分支。
        if user.role not in {"employee", "department_admin"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise DomainRuntimeError("access_key_caller_role_forbidden", status_code=403)
        # 根据 key.owner_user_id != user.id or key.enterprise_id != user.enterprise_id 选择对应业务分支。
        if key.owner_user_id != user.id or key.enterprise_id != user.enterprise_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise DomainRuntimeError("access_key_owner_scope_mismatch", status_code=403)
        # 根据 user.enterprise_id is None or user.department_id is None 选择对应业务分支。
        if user.enterprise_id is None or user.department_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise DomainRuntimeError("user_scope_incomplete", status_code=403)
        # 调用 scalar_one_or_none 获取 department，供后续业务分支继续处理。
        department = (
            await session.execute(
                select(Department).where(
                    Department.id == user.department_id,
                    Department.enterprise_id == user.enterprise_id,
                    Department.status == "active",
                )
            )
        ).scalar_one_or_none()
        # 根据 department is None 选择对应业务分支。
        if department is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise DomainRuntimeError("primary_department_unavailable", status_code=403)
        # department 范围直接用密钥上的部门，不再回落到用户主部门。
        if key.scope_type == "department":
            # 根据 key.department_id is None or key.department_id != department.id 选择对应业务分支。
            if key.department_id is None or key.department_id != department.id:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise DomainRuntimeError("access_key_scope_invalid", status_code=403)
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return ScopeSnapshot(
                accounting_scope=AccountingScope.DEPARTMENT,
                user_id=user.id,
                user_primary_department_id=department.id,
                access_key_id=key.id,
                department_id=key.department_id,
                attributes={"access_key_prefix": key.key_prefix},
            )
        # 根据 key.scope_type != 'project' or key.project_id is None or key.project_department_a… 选择对应业务分支。
        if key.scope_type != "project" or key.project_id is None or key.project_department_allocation_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise DomainRuntimeError("access_key_scope_invalid", status_code=403)
        # Project and allocation share one failure code; their explicit tenant predicates protect both JOIN sides.
        project_scope = (
            await session.execute(
                select(Project, ProjectDepartmentAllocation)
                .join(
                    ProjectDepartmentAllocation,
                    (ProjectDepartmentAllocation.project_id == Project.id)
                    & (ProjectDepartmentAllocation.enterprise_id == Project.enterprise_id),
                )
                .where(
                    Project.id == key.project_id,
                    Project.enterprise_id == user.enterprise_id,
                    Project.lifecycle == "active",
                    ProjectDepartmentAllocation.id == key.project_department_allocation_id,
                    ProjectDepartmentAllocation.enterprise_id == user.enterprise_id,
                    ProjectDepartmentAllocation.status == "active",
                    ProjectDepartmentAllocation.department_id == department.id,
                    ProjectDepartmentAllocation.valid_from <= db_datetime(now),
                    (
                        ProjectDepartmentAllocation.valid_until.is_(None)
                        | (ProjectDepartmentAllocation.valid_until > db_datetime(now))
                    ),
                )
            )
        ).one_or_none()
        # A missing JOIN side must remain a scope rejection rather than authorize a fallback.
        project, allocation = project_scope if project_scope is not None else (None, None)
        # 根据 project is None or allocation is None or allocation.project_id != project.id or (… 选择对应业务分支。
        if (
            project is None
            or allocation is None
            or allocation.project_id != project.id
            or allocation.department_id != department.id
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise DomainRuntimeError("access_key_scope_unavailable", status_code=403)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ScopeSnapshot(
            accounting_scope=AccountingScope.PROJECT,
            user_id=user.id,
            user_primary_department_id=department.id,
            access_key_id=key.id,
            project_id=project.id,
            project_department_allocation_id=allocation.id,
            attributes={"access_key_prefix": key.key_prefix},
        )


# 业务意图：供应商请求需要附加的 header/query 凭据。
@dataclass(frozen=True)
class CredentialMaterial:
    """供应商请求需要附加的 header/query 凭据。"""

    # 准备 headers，作为当前流程的中间状态或输出数据。
    headers: Mapping[str, str]
    # 准备 query，作为当前流程的中间状态或输出数据。
    query: Mapping[str, str]


# 业务意图：从金库取出供应商 API Key 并按 placement 装配。
class CredentialResolver:
    """从金库取出供应商 API Key 并按 placement 装配。"""

    # 业务意图：绑定密钥提供者与指纹器。
    def __init__(self, *, key_provider: Any, fingerprinter: HMACSHA256Fingerprinter) -> None:
        """绑定密钥提供者与指纹器。"""

        # 准备 self.key_provider，作为当前流程的中间状态或输出数据。
        self.key_provider = key_provider
        # 准备 self.fingerprinter，作为当前流程的中间状态或输出数据。
        self.fingerprinter = fingerprinter

    # 业务意图：读取并装配一次上游凭据，用完关闭明文。
    async def material(
        self,
        session: AsyncSession,
        *,
        account: ProviderAccount,
        provider: Provider,
        enterprise_id: int,
    ) -> CredentialMaterial:
        """读取并装配一次上游凭据，用完关闭明文。"""

        # none 认证的账户不读金库，避免无凭据账户被误判缺失。
        if account.auth_scheme == "none":
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return CredentialMaterial({}, {})
        # 根据 account.credential_id is None 选择对应业务分支。
        if account.credential_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise DomainRuntimeError("provider_credential_missing", status_code=503)
        # 调用 scalar_one_or_none 获取 credential，供后续业务分支继续处理。
        credential = (
            await session.execute(
                select(ProviderCredential).where(
                    ProviderCredential.id == account.credential_id,
                    ProviderCredential.scope_key == account.scope_key,
                )
            )
        ).scalar_one_or_none()
        # 根据 credential is None 选择对应业务分支。
        if credential is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise DomainRuntimeError("provider_credential_missing", status_code=503)
        # 准备 scope，作为当前流程的中间状态或输出数据。
        scope = CredentialScope.system() if account.scope_key == "system" else CredentialScope.enterprise(enterprise_id)
        # 根据 credential.credential_type != 'api_key' 选择对应业务分支。
        if credential.credential_type != "api_key":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise DomainRuntimeError("provider_credential_type_invalid", status_code=503)
        # 调用 scalar_one_or_none 获取 subtype，供后续业务分支继续处理。
        subtype = (
            await session.execute(
                select(ProviderApiKeyCredential).where(
                    ProviderApiKeyCredential.credential_id == credential.id,
                    ProviderApiKeyCredential.scope_key == account.scope_key,
                )
            )
        ).scalar_one_or_none()
        # 根据 subtype is None 选择对应业务分支。
        if subtype is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise DomainRuntimeError("provider_api_key_binding_missing", status_code=503)
        # 调用 CredentialSecretReference 获取 reference，供后续业务分支继续处理。
        reference = CredentialSecretReference(
            scope=scope,
            credential_id=credential.credential_id,
            binding=CredentialSecretBinding("provider_api_key", "api_key"),
        )
        # 调用 CredentialVault 获取 vault，供后续业务分支继续处理。
        vault = CredentialVault(SqlAlchemyCredentialRepository(session), self.key_provider, self.fingerprinter)
        # 调用 read_secret 获取 read，供后续业务分支继续处理。
        read = await vault.read_secret(reference)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 reveal_text 获取 secret，供后续业务分支继续处理。
            secret = read.secret.reveal_text()
        # reveal 后必须 close，凭据明文不能带出本次组装。
        finally:
            # 调用 close 完成当前阶段的外部交互或状态处理。
            read.close()
        # 准备 value，作为当前流程的中间状态或输出数据。
        value = f"{subtype.value_prefix or ''}{secret}"
        # 根据 subtype.placement == 'query' 选择对应业务分支。
        if subtype.placement == "query":
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return CredentialMaterial({}, {subtype.parameter_name: value})
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return CredentialMaterial({subtype.parameter_name: value}, {})


# 业务意图：加载凭证指纹钥匙串；DEBUG 可派生开发钥匙。
def _fingerprint_keyring() -> HMACSHA256Fingerprinter:
    """加载凭证指纹钥匙串；DEBUG 可派生开发钥匙。"""

    # 调用 strip 获取 raw，供后续业务分支继续处理。
    raw = os.getenv("CREDENTIAL_FINGERPRINT_KEYS_JSON", "").strip()
    # 调用 strip 获取 active，供后续业务分支继续处理。
    active = os.getenv("CREDENTIAL_FINGERPRINT_ACTIVE_KEY_ID", "").strip()
    # 根据 not raw and getattr(settings, 'DEBUG', False) 选择对应业务分支。
    if not raw and getattr(settings, "DEBUG", False):
        # 调用 digest 获取 material，供后续业务分支继续处理。
        material = hashlib.sha256((str(settings.SECRET_KEY) + ":fingerprint").encode()).digest()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return HMACSHA256Fingerprinter({"debug-derived": material}, active_key_id="debug-derived")
    # 根据 not raw or not active 选择对应业务分支。
    if not raw or not active:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise DomainRuntimeError("credential_fingerprint_keyring_unavailable", status_code=503)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 loads 获取 values，供后续业务分支继续处理。
        # Rotation checks still read environment and active ID on every call.
        keys = dict(_parsed_fingerprint_keys(raw))
        # 将 HMACSHA256Fingerprinter、keys、active 交还调用方，作为 _fingerprint_keyring 的处理结果
        return HMACSHA256Fingerprinter(keys, active_key_id=active)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (ValueError, json.JSONDecodeError) as error:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise DomainRuntimeError("credential_fingerprint_keyring_invalid", str(error), status_code=503) from error


# 业务意图：加载凭证 KEK；DEBUG 可走内存钥匙串。
def _credential_key_provider():
    """加载凭证 KEK；DEBUG 可走内存钥匙串。"""

    # 根据 not os.getenv('CREDENTIAL_KEY_PROVIDER', '').strip() and getattr(settings, 'DEBUG… 选择对应业务分支。
    if not os.getenv("CREDENTIAL_KEY_PROVIDER", "").strip() and getattr(settings, "DEBUG", False):
        # 调用 digest 获取 material，供后续业务分支继续处理。
        material = hashlib.sha256((str(settings.SECRET_KEY) + ":credential-kek").encode()).digest()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return LocalKeyringProvider(
            {"debug-derived": material},
            active_key_id="debug-derived",
            source="memory",
        )
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return load_key_provider_from_env()
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as error:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise DomainRuntimeError("credential_key_provider_unavailable", str(error), status_code=503) from error


# 准备 GatewayRuntimeBuilder，作为当前流程的中间状态或输出数据。
GatewayRuntimeBuilder = Callable[
    [async_sessionmaker[AsyncSession], Mapping[str, Any]],
    Awaitable[Mapping[str, Any]],
]
# 准备 _gateway_runtime_builder，作为当前流程的中间状态或输出数据。
_gateway_runtime_builder: GatewayRuntimeBuilder | None = None


# 业务意图：Register the BE-07 composition adapter without restoring legacy fallbacks.
def configure_gateway_runtime(builder: GatewayRuntimeBuilder | None) -> None:
    """Register the BE-07 composition adapter without restoring legacy fallbacks.

    注册网关组合适配器，不恢复旧预算运行时。
    """

    # 明确当前作用域对外部状态的读写边界。
    global _gateway_runtime_builder
    # 准备 _gateway_runtime_builder，作为当前流程的中间状态或输出数据。
    _gateway_runtime_builder = builder


# 业务意图：组装网关共用运行时；若已注册 BE-07 适配器则合并其结果。
async def build_runtime(*, session_factory: async_sessionmaker[AsyncSession] = async_session) -> dict[str, Any]:
    """组装网关共用运行时；若已注册 BE-07 适配器则合并其结果。"""

    # 复用共享边界 app.domains.platform.services.user_request_limiter，避免在本模块复制其规则
    from app.domains.platform.services.user_request_limiter import get_user_request_limiter

    # 复用共享边界 app.utils.redis_client，避免在本模块复制其规则
    from app.utils.redis_client import get_redis

    # 调用 get_redis 获取 redis，供后续业务分支继续处理。
    redis = await get_redis()
    # 调用 from_environment 获取 keyring，供后续业务分支继续处理。
    keyring = AccessKeyKeyring.from_environment()
    # 准备 common，作为当前流程的中间状态或输出数据。
    common: dict[str, Any] = {
        "session_factory": session_factory,
        "redis": redis,
        "access_keys": AccessKeyAuthenticator(keyring),
        "scope_resolver": ScopeResolver(),
        "keyring": keyring,
        "user_request_limiter": get_user_request_limiter(redis),
    }
    # 根据 _gateway_runtime_builder is None 选择对应业务分支。
    if _gateway_runtime_builder is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return common
    # 调用 _gateway_runtime_builder 获取 configured，供后续业务分支继续处理。
    configured = await _gateway_runtime_builder(session_factory, common)
    # 调用 update 完成当前阶段的外部交互或状态处理。
    common.update(configured)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return common


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "AccessKeyAuthenticator",
    "AccessKeyKeyring",
    "AuthenticatedAccessKey",
    "CredentialMaterial",
    "CredentialResolver",
    "DomainRuntimeError",
    "ScopeResolver",
    "build_runtime",
    "configure_gateway_runtime",
    "db_datetime",
    "model_public_dict",
    "utc_now",
    "utc_value",
]
