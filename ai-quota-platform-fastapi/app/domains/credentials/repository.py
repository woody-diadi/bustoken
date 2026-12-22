"""Async repositories for credential roots and active secret envelopes.

The SQLAlchemy implementation never commits or rolls back the caller's outer
transaction.  Insert races are isolated with a savepoint; all mutable paths
use an exact scope predicate plus an optimistic ``version`` compare-and-swap.

凭证根与活动密钥信封的异步仓储。

返回路径始终携带密文字段（SecretEnvelope），不在仓储层解密；
所有读/写谓词都绑定 CredentialScope（system 或 enterprise:{id}），实现多租户隔离。
变更使用 version CAS；插入冲突通过 savepoint 隔离，避免污染外层事务。
"""

# 模块说明：实现 repository 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Mapping, Sequence 依赖，使 repository 使用标准接口完成其职责
from collections.abc import Mapping, Sequence

# 装配 UTC, datetime 依赖，使 repository 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Any, Protocol, cast 依赖，使 repository 使用标准接口完成其职责
from typing import Any, Protocol, cast

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Table, delete, func, insert, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import CursorResult

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import IntegrityError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.credentials.contracts，避免在本模块复制其规则
from app.domains.credentials.contracts import (
    CredentialEnvelopeCandidate,
    CredentialEnvelopeRecord,
    CredentialEnvelopeWrite,
    CredentialRecord,
    CredentialRepositoryConflictError,
    CredentialScope,
    CredentialSecretBinding,
    CredentialSecretReference,
)

# 复用共享边界 app.domains.credentials.envelope，避免在本模块复制其规则
from app.domains.credentials.envelope import SecretEnvelope

# 复用共享边界 app.domains.credentials.models，避免在本模块复制其规则
from app.domains.credentials.models import Credential, CredentialSecretEnvelope

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_naive_now as _utc_now_db


# 准备 _AAD_DIGEST_BYTES，作为当前流程的中间状态或输出数据。
_AAD_DIGEST_BYTES = 32
# 准备 _FINGERPRINT_BYTES，作为当前流程的中间状态或输出数据。
_FINGERPRINT_BYTES = 32
# 调用 cast 获取 _CREDENTIALS，供后续业务分支继续处理。
_CREDENTIALS = cast(Table, Credential.__table__)
# 调用 cast 获取 _ENVELOPES，供后续业务分支继续处理。
_ENVELOPES = cast(Table, CredentialSecretEnvelope.__table__)


# 业务意图：将 timezone-aware 时间转为库内 naive UTC。
def _to_db_datetime(value: datetime | None) -> datetime | None:
    """将 timezone-aware 时间转为库内 naive UTC。"""
    # 根据 value is None 选择对应业务分支。
    if value is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 根据 value.tzinfo is None 选择对应业务分支。
    if value.tzinfo is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("credential envelope timestamp must be timezone-aware")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.astimezone(UTC).replace(tzinfo=None)


# 业务意图：将库内时间还原为 timezone-aware UTC。
def _to_utc_datetime(value: datetime | None) -> datetime | None:
    """将库内时间还原为 timezone-aware UTC。"""
    # 根据 value is None 选择对应业务分支。
    if value is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 根据 value.tzinfo is None 选择对应业务分支。
    if value.tzinfo is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value.replace(tzinfo=UTC)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.astimezone(UTC)


# 业务意图：构造精确的多租户 scope 过滤条件。
def _scope_predicate(columns, scope: CredentialScope):
    """构造精确的多租户 scope 过滤条件。

    同时匹配 scope_key 与 enterprise_id（system 时要求 enterprise_id IS NULL）。
    """
    # 准备 predicates，作为当前流程的中间状态或输出数据。
    predicates = [columns.scope_key == scope.scope_key]
    # 根据 scope.enterprise_id is None 选择对应业务分支。
    if scope.enterprise_id is None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        predicates.append(columns.enterprise_id.is_(None))
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        predicates.append(columns.enterprise_id == scope.enterprise_id)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return tuple(predicates)


# 业务意图：兼容 Mapping 与 ORM/Row 对象的字段读取。
def _stored_value(record: object, name: str):
    """兼容 Mapping 与 ORM/Row 对象的字段读取。"""
    # 根据 isinstance(record, Mapping) 选择对应业务分支。
    if isinstance(record, Mapping):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return record[name]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return getattr(record, name)


# 业务意图：将持久化行映射为非密 CredentialRecord。
def _credential_record(record: object) -> CredentialRecord:
    """将持久化行映射为非密 CredentialRecord。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return CredentialRecord(
        id=_stored_value(record, "id"),
        scope=CredentialScope(
            scope_key=_stored_value(record, "scope_key"),
            enterprise_id=_stored_value(record, "enterprise_id"),
        ),
        domain=_stored_value(record, "domain"),
        label=_stored_value(record, "label"),
        status=_stored_value(record, "status"),
        version=_stored_value(record, "version"),
        disabled_reason=_stored_value(record, "disabled_reason"),
    )


# 业务意图：将持久化行还原为含密文信封的 CredentialEnvelopeRecord。
def _envelope_record(
    model: object,
    binding: CredentialSecretBinding,
) -> CredentialEnvelopeRecord:
    """将持久化行还原为含密文信封的 CredentialEnvelopeRecord。

    注意：此处返回密文结构（ciphertext/wrapped_dek），不包含明文密钥。
    """
    # 调用 bytes 获取 aad_digest，供后续业务分支继续处理。
    aad_digest = bytes(_stored_value(model, "aad_digest"))
    # 调用 bytes 获取 fingerprint，供后续业务分支继续处理。
    fingerprint = bytes(_stored_value(model, "secret_fingerprint"))
    # 根据 len(aad_digest) != _AAD_DIGEST_BYTES 选择对应业务分支。
    if len(aad_digest) != _AAD_DIGEST_BYTES:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("persisted credential AAD digest is invalid")
    # 根据 len(fingerprint) != _FINGERPRINT_BYTES 选择对应业务分支。
    if len(fingerprint) != _FINGERPRINT_BYTES:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("persisted credential fingerprint is invalid")
    # 调用 _to_utc_datetime 获取 encrypted_at，供后续业务分支继续处理。
    encrypted_at = _to_utc_datetime(_stored_value(model, "encrypted_at"))
    # 根据 encrypted_at is None 选择对应业务分支。
    if encrypted_at is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("persisted credential encrypted_at is missing")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return CredentialEnvelopeRecord(
        id=_stored_value(model, "id"),
        reference=CredentialSecretReference(
            scope=CredentialScope(
                scope_key=_stored_value(model, "scope_key"),
                enterprise_id=_stored_value(model, "enterprise_id"),
            ),
            credential_id=_stored_value(model, "credential_id"),
            binding=binding,
        ),
        key_provider=_stored_value(model, "key_provider"),
        envelope=SecretEnvelope(
            encryption_version=_stored_value(model, "encryption_version"),
            algorithm=_stored_value(model, "algorithm"),
            key_id=_stored_value(model, "key_id"),
            ciphertext=bytes(_stored_value(model, "ciphertext")),
            nonce=bytes(_stored_value(model, "nonce")),
            wrapped_dek=bytes(_stored_value(model, "wrapped_dek")),
            aad_version=_stored_value(model, "aad_version"),
            aad_digest=aad_digest,
            encrypted_at=encrypted_at,
            rewrapped_at=_to_utc_datetime(_stored_value(model, "rewrapped_at")),
        ),
        fingerprint_key_id=_stored_value(model, "fingerprint_key_id"),
        secret_fingerprint=fingerprint,
        migrated_from=_stored_value(model, "migrated_from"),
        migration_batch_id=_stored_value(model, "migration_batch_id"),
        version=_stored_value(model, "version"),
    )


# 业务意图：将写命令展开为 INSERT/UPDATE 列字典（密文字段原样落库）。
def _envelope_values(write: CredentialEnvelopeWrite) -> dict[str, object]:
    """将写命令展开为 INSERT/UPDATE 列字典（密文字段原样落库）。"""
    # 准备 envelope，作为当前流程的中间状态或输出数据。
    envelope = write.envelope
    # 根据 len(envelope.aad_digest) != _AAD_DIGEST_BYTES 选择对应业务分支。
    if len(envelope.aad_digest) != _AAD_DIGEST_BYTES:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("credential AAD digest must be exactly 32 bytes")
    # 根据 len(write.secret_fingerprint) != _FINGERPRINT_BYTES 选择对应业务分支。
    if len(write.secret_fingerprint) != _FINGERPRINT_BYTES:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("credential fingerprint must be exactly 32 bytes")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "enterprise_id": write.reference.scope.enterprise_id,
        "scope_key": write.reference.scope.scope_key,
        "credential_id": write.reference.credential_id,
        "secret_purpose": write.reference.binding.purpose,
        "encryption_version": envelope.encryption_version,
        "algorithm": envelope.algorithm,
        "key_provider": write.key_provider,
        "key_id": envelope.key_id,
        # 落库密文本身，仓储层绝不解密
        "ciphertext": envelope.ciphertext,
        "nonce": envelope.nonce,
        "wrapped_dek": envelope.wrapped_dek,
        "aad_version": envelope.aad_version,
        "aad_digest": envelope.aad_digest,
        "fingerprint_key_id": write.fingerprint_key_id,
        "secret_fingerprint": write.secret_fingerprint,
        "migrated_from": write.migrated_from,
        "migration_batch_id": write.migration_batch_id,
        "encrypted_at": _to_db_datetime(envelope.encrypted_at),
        "rewrapped_at": _to_db_datetime(envelope.rewrapped_at),
    }


# 业务意图：Persistence boundary used by :class:`CredentialVault`.
class CredentialRepository(Protocol):
    """Persistence boundary used by :class:`CredentialVault`.

    CredentialVault 依赖的持久化端口；实现必须 fail-closed 且带 scope。

    """

    # 业务意图：Create a non-secret credential root in the current transaction.
    async def create_credential(
        self,
        *,
        scope: CredentialScope,
        domain: str,
        label: str,
    ) -> CredentialRecord:
        """Create a non-secret credential root in the current transaction.

        在当前事务创建非密凭证根。

        """

    # 业务意图：Load one credential by its exact persisted scope.
    async def get_credential(
        self,
        *,
        scope: CredentialScope,
        credential_id: int,
    ) -> CredentialRecord | None:
        """Load one credential by its exact persisted scope.

        按精确持久化 scope 加载一条凭证。

        """

    # 业务意图：Load the current active envelope for one purpose.
    async def get_envelope(
        self,
        reference: CredentialSecretReference,
    ) -> CredentialEnvelopeRecord | None:
        """Load the current active envelope for one purpose.

        加载某一 purpose 的当前活动信封（密文）。

        """

    # 业务意图：Create version 1 of an active secret slot.
    async def insert_envelope(
        self,
        write: CredentialEnvelopeWrite,
    ) -> CredentialEnvelopeRecord:
        """Create version 1 of an active secret slot.

        创建活动密钥槽的第一版密文。

        """

    # 业务意图：CAS-replace one active secret slot and increment its version.
    async def replace_envelope(
        self,
        write: CredentialEnvelopeWrite,
        *,
        expected_version: int,
    ) -> CredentialEnvelopeRecord | None:
        """CAS-replace one active secret slot and increment its version.

        CAS 替换活动密钥槽并递增 version。

        """

    # 业务意图：CAS-update credential lifecycle state.
    async def set_credential_status(
        self,
        *,
        scope: CredentialScope,
        credential_id: int,
        expected_version: int,
        status: str,
        disabled_reason: str | None,
    ) -> CredentialRecord | None:
        """CAS-update credential lifecycle state.

        CAS 更新凭证生命周期状态。

        """

    # 业务意图：CAS-delete a root; database cascades remove its envelopes.
    async def delete_credential(
        self,
        *,
        scope: CredentialScope,
        credential_id: int,
        expected_version: int,
    ) -> bool:
        """CAS-delete a root; database cascades remove its envelopes.

        CAS 删除凭证根；库级联删除其信封。

        """

    # 业务意图：Count remaining active slots still wrapped by one logical key.
    async def count_envelopes_by_key(
        self,
        *,
        key_provider: str,
        key_id: str,
        scope: CredentialScope | None = None,
    ) -> int:
        """Count remaining active slots still wrapped by one logical key.

        统计仍由某一逻辑密钥包装的活动槽数量。

        """

    # 业务意图：Page deterministic rewrap candidates without row locks.
    async def list_envelopes_by_key(
        self,
        *,
        key_provider: str,
        key_id: str,
        after_id: int = 0,
        limit: int = 100,
        scope: CredentialScope | None = None,
    ) -> Sequence[CredentialEnvelopeCandidate]:
        """Page deterministic rewrap candidates without row locks.

        无行锁分页列出确定性 rewrap 候选。

        """


# 业务意图：Production async SQLAlchemy repository for the credential registry.
class SqlAlchemyCredentialRepository:
    """Production async SQLAlchemy repository for the credential registry.

    生产环境异步 SQLAlchemy 凭证注册表仓储。

    """

    # 业务意图：绑定调用方提供的 AsyncSession，不接管提交/回滚。
    def __init__(self, session: AsyncSession) -> None:
        """绑定调用方提供的 AsyncSession，不接管提交/回滚。"""
        # 根据 not isinstance(session, AsyncSession) 选择对应业务分支。
        if not isinstance(session, AsyncSession):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise TypeError("session must be an AsyncSession")
        # 准备 self.session，作为当前流程的中间状态或输出数据。
        self.session = session

    # 业务意图：在当前事务中创建非密凭证根（version=1）。
    async def create_credential(
        self,
        *,
        scope: CredentialScope,
        domain: str,
        label: str,
    ) -> CredentialRecord:
        """在当前事务中创建非密凭证根（version=1）。"""
        # 准备 values，作为当前流程的中间状态或输出数据。
        values = {
            "enterprise_id": scope.enterprise_id,
            "scope": "system" if scope.enterprise_id is None else "enterprise",
            "scope_key": scope.scope_key,
            "domain": domain,
            "label": label,
            "status": "active",
            "version": 1,
        }
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # savepoint：唯一键冲突不回滚外层事务
            async with self.session.begin_nested():
                # 调用 cast 获取 result，供后续业务分支继续处理。
                result = cast(CursorResult[Any], await self.session.execute(insert(_CREDENTIALS).values(**values)))
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except IntegrityError:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CredentialRepositoryConflictError("credential root conflicts with an existing record") from None
        # 准备 credential_id，作为当前流程的中间状态或输出数据。
        primary_key = result.inserted_primary_key
        # INSERT 成功必须返回新主键，不能构造没有身份的凭证。
        assert primary_key is not None
        # 保存 credential_id 的阶段状态，供 create_credential 后续判断与输出复用
        credential_id = primary_key[0]
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return CredentialRecord(
            id=credential_id,
            scope=scope,
            domain=domain,
            label=label,
            status="active",
            version=1,
        )

    # 业务意图：按 id + 精确 scope 加载凭证根；越权 scope 视为不存在。
    async def get_credential(
        self,
        *,
        scope: CredentialScope,
        credential_id: int,
    ) -> CredentialRecord | None:
        """按 id + 精确 scope 加载凭证根；越权 scope 视为不存在。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(_CREDENTIALS).where(
            _CREDENTIALS.c.id == credential_id,
            # 强制多租户谓词，防止跨 enterprise 读写
            *_scope_predicate(_CREDENTIALS.c, scope),
        )
        # 调用 one_or_none 获取 record，供后续业务分支继续处理。
        record = (await self.session.execute(statement)).mappings().one_or_none()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _credential_record(record) if record is not None else None

    # 业务意图：加载某一 purpose 的当前活动密文信封。
    async def get_envelope(
        self,
        reference: CredentialSecretReference,
    ) -> CredentialEnvelopeRecord | None:
        """加载某一 purpose 的当前活动密文信封。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(_ENVELOPES).where(
            _ENVELOPES.c.credential_id == reference.credential_id,
            _ENVELOPES.c.secret_purpose == reference.binding.purpose,
            *_scope_predicate(_ENVELOPES.c, reference.scope),
        )
        # 调用 one_or_none 获取 record，供后续业务分支继续处理。
        record = (await self.session.execute(statement)).mappings().one_or_none()
        # 根据 record is None 选择对应业务分支。
        if record is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _envelope_record(record, reference.binding)

    # 业务意图：创建活动密钥槽的 version=1 密文记录。
    async def insert_envelope(
        self,
        write: CredentialEnvelopeWrite,
    ) -> CredentialEnvelopeRecord:
        """创建活动密钥槽的 version=1 密文记录。"""
        # 调用 _envelope_values 获取 values，供后续业务分支继续处理。
        values = _envelope_values(write)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with self.session.begin_nested():
                # 调用 cast 获取 result，供后续业务分支继续处理。
                result = cast(
                    CursorResult[Any], await self.session.execute(insert(_ENVELOPES).values(**values, version=1))
                )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except IntegrityError:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CredentialRepositoryConflictError(
                "credential secret version conflicts with an existing record"
            ) from None
        # 准备 record，作为当前流程的中间状态或输出数据。
        primary_key = result.inserted_primary_key
        # INSERT 成功必须返回密文记录身份。
        assert primary_key is not None
        # 为 insert_envelope 固定 record 的成员与顺序，后续处理以此集合为边界
        record = {
            "id": primary_key[0],
            **values,
            "version": 1,
        }
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _envelope_record(record, write.reference.binding)

    # 业务意图：CAS 替换活动密文槽并递增 version。
    async def replace_envelope(
        self,
        write: CredentialEnvelopeWrite,
        *,
        expected_version: int,
    ) -> CredentialEnvelopeRecord | None:
        """CAS 替换活动密文槽并递增 version。"""
        # 调用 _envelope_values 获取 values，供后续业务分支继续处理。
        values = _envelope_values(write)
        # 调用 update 完成当前阶段的外部交互或状态处理。
        values.update(
            {
                "version": expected_version + 1,
                "updated_at": _utc_now_db(),
            }
        )
        # 调用 values 获取 statement，供后续业务分支继续处理。
        statement = (
            update(_ENVELOPES)
            .where(
                _ENVELOPES.c.credential_id == write.reference.credential_id,
                _ENVELOPES.c.secret_purpose == write.reference.binding.purpose,
                _ENVELOPES.c.version == expected_version,
                *_scope_predicate(
                    _ENVELOPES.c,
                    write.reference.scope,
                ),
            )
            .values(**values)
        )
        # 调用 cast 获取 result，供后续业务分支继续处理。
        result = cast(CursorResult[Any], await self.session.execute(statement))
        # 根据 result.rowcount != 1 选择对应业务分支。
        if result.rowcount != 1:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self.get_envelope(write.reference)

    # 业务意图：CAS 更新凭证生命周期状态。
    async def set_credential_status(
        self,
        *,
        scope: CredentialScope,
        credential_id: int,
        expected_version: int,
        status: str,
        disabled_reason: str | None,
    ) -> CredentialRecord | None:
        """CAS 更新凭证生命周期状态。"""
        # 调用 values 获取 statement，供后续业务分支继续处理。
        statement = (
            update(_CREDENTIALS)
            .where(
                _CREDENTIALS.c.id == credential_id,
                _CREDENTIALS.c.version == expected_version,
                *_scope_predicate(_CREDENTIALS.c, scope),
            )
            .values(
                status=status,
                disabled_reason=disabled_reason,
                version=expected_version + 1,
                updated_at=_utc_now_db(),
            )
        )
        # 调用 cast 获取 result，供后续业务分支继续处理。
        result = cast(CursorResult[Any], await self.session.execute(statement))
        # 根据 result.rowcount != 1 选择对应业务分支。
        if result.rowcount != 1:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self.get_credential(
            scope=scope,
            credential_id=credential_id,
        )

    # 业务意图：CAS 删除凭证根；信封依赖数据库级联清理。
    async def delete_credential(
        self,
        *,
        scope: CredentialScope,
        credential_id: int,
        expected_version: int,
    ) -> bool:
        """CAS 删除凭证根；信封依赖数据库级联清理。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = delete(_CREDENTIALS).where(
            _CREDENTIALS.c.id == credential_id,
            _CREDENTIALS.c.version == expected_version,
            *_scope_predicate(_CREDENTIALS.c, scope),
        )
        # 调用 cast 获取 result，供后续业务分支继续处理。
        result = cast(CursorResult[Any], await self.session.execute(statement))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return result.rowcount == 1

    # 业务意图：统计仍由指定逻辑密钥包装的活动槽数量（轮换门闸）。
    async def count_envelopes_by_key(
        self,
        *,
        key_provider: str,
        key_id: str,
        scope: CredentialScope | None = None,
    ) -> int:
        """统计仍由指定逻辑密钥包装的活动槽数量（轮换门闸）。"""
        # 准备 predicates，作为当前流程的中间状态或输出数据。
        predicates = [
            _ENVELOPES.c.key_provider == key_provider,
            _ENVELOPES.c.key_id == key_id,
        ]
        # 根据 scope is not None 选择对应业务分支。
        if scope is not None:
            # 调用 extend 完成当前阶段的外部交互或状态处理。
            predicates.extend(_scope_predicate(_ENVELOPES.c, scope))
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(func.count(_ENVELOPES.c.id)).where(*predicates)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return int((await self.session.execute(statement)).scalar_one())

    # 业务意图：按 id 游标分页列出 rewrap 候选元数据（无行锁、无密文）。
    async def list_envelopes_by_key(
        self,
        *,
        key_provider: str,
        key_id: str,
        after_id: int = 0,
        limit: int = 100,
        scope: CredentialScope | None = None,
    ) -> Sequence[CredentialEnvelopeCandidate]:
        """按 id 游标分页列出 rewrap 候选元数据（无行锁、无密文）。"""
        # 根据 isinstance(after_id, bool) or not isinstance(after_id, int) or after_id < 0 选择对应业务分支。
        if isinstance(after_id, bool) or not isinstance(after_id, int) or after_id < 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("after_id must be a non-negative integer")
        # 根据 isinstance(limit, bool) or not isinstance(limit, int) or (not 1 <= limit <= 1000) 选择对应业务分支。
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("limit must be between 1 and 1000")
        # 准备 predicates，作为当前流程的中间状态或输出数据。
        predicates = [
            _ENVELOPES.c.key_provider == key_provider,
            _ENVELOPES.c.key_id == key_id,
            # 稳定游标分页，供密钥轮换批处理
            _ENVELOPES.c.id > after_id,
        ]
        # 根据 scope is not None 选择对应业务分支。
        if scope is not None:
            # 调用 extend 完成当前阶段的外部交互或状态处理。
            predicates.extend(_scope_predicate(_ENVELOPES.c, scope))
        # 调用 limit 获取 statement，供后续业务分支继续处理。
        statement = select(_ENVELOPES).where(*predicates).order_by(_ENVELOPES.c.id).limit(limit)
        # 调用 all 获取 records，供后续业务分支继续处理。
        records = (await self.session.execute(statement)).mappings().all()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(
            CredentialEnvelopeCandidate(
                id=record["id"],
                scope=CredentialScope(
                    scope_key=record["scope_key"],
                    enterprise_id=record["enterprise_id"],
                ),
                credential_id=record["credential_id"],
                purpose=record["secret_purpose"],
                key_provider=record["key_provider"],
                key_id=record["key_id"],
                version=record["version"],
            )
            for record in records
        )
