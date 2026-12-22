"""In-memory credential vault fakes for deterministic application tests.

These fakes preserve scope and compare-and-swap semantics.  They intentionally
do not emulate database transactions; a test that needs rollback/commit
behavior must use the SQLAlchemy repository against MySQL.

凭证金库的内存 Fake，供确定性应用层测试使用。

保留 scope 隔离与 CAS 语义，但故意不模拟数据库事务；
需要 rollback/commit 行为的测试应使用 SQLAlchemy 仓储对接 MySQL。

对应真实实现：``CredentialRepository`` / ``SqlAlchemyCredentialRepository``，
以及 ``KeyProvider``（生产多为 ``VaultTransitKeyProvider``）。
"""

# 模块说明：实现 fakes 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 fakes 使用标准接口完成其职责
import asyncio

# 装配 Iterable, Mapping, Sequence 依赖，使 fakes 使用标准接口完成其职责
from collections.abc import Iterable, Mapping, Sequence

# 装配 dataclass 依赖，使 fakes 使用标准接口完成其职责
from dataclasses import dataclass

# 复用共享边界 app.domains.credentials.contracts，避免在本模块复制其规则
from app.domains.credentials.contracts import (
    CredentialEnvelopeCandidate,
    CredentialEnvelopeRecord,
    CredentialEnvelopeWrite,
    CredentialRecord,
    CredentialRepositoryConflictError,
    CredentialScope,
    CredentialSecretReference,
)

# 复用共享边界 app.domains.credentials.envelope，避免在本模块复制其规则
from app.domains.credentials.envelope import SecretEnvelope

# 复用共享边界 app.domains.credentials.errors，避免在本模块复制其规则
from app.domains.credentials.errors import KeyProviderUnavailableError

# 复用共享边界 app.domains.credentials.key_provider，避免在本模块复制其规则
from app.domains.credentials.key_provider import (
    KeyProviderHealth,
    KeyStatus,
    LocalKeyringProvider,
)


# 业务意图：用调用方 reference 重写记录引用，避免测试中绑定对象身份漂移。
def _record_for_reference(
    record: CredentialEnvelopeRecord,
    reference: CredentialSecretReference,
) -> CredentialEnvelopeRecord:
    """用调用方 reference 重写记录引用，避免测试中绑定对象身份漂移。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return CredentialEnvelopeRecord(
        id=record.id,
        reference=reference,
        key_provider=record.key_provider,
        envelope=record.envelope,
        fingerprint_key_id=record.fingerprint_key_id,
        secret_fingerprint=record.secret_fingerprint,
        migrated_from=record.migrated_from,
        migration_batch_id=record.migration_batch_id,
        version=record.version,
    )


# 业务意图：Lock-protected fake with the same active-slot and CAS behavior as MySQL.
class InMemoryCredentialRepository:
    """Lock-protected fake with the same active-slot and CAS behavior as MySQL.

    带锁的内存 Fake，活动槽与 CAS 行为对齐 MySQL 实现。

    模拟 ``CredentialRepository`` / ``SqlAlchemyCredentialRepository``；
    差异：进程内 asyncio.Lock + dict，不落库，故意不模拟数据库事务。
    """

    # 业务意图：初始化序列号、锁与内存索引（凭证/标签/信封）。
    def __init__(self) -> None:
        """初始化序列号、锁与内存索引（凭证/标签/信封）。"""
        # 串行化内存 CAS，模拟单行互斥
        self._lock = asyncio.Lock()
        # 准备 self._credential_sequence，作为当前流程的中间状态或输出数据。
        self._credential_sequence = 0
        # 准备 self._envelope_sequence，作为当前流程的中间状态或输出数据。
        self._envelope_sequence = 0
        # 准备 self._credentials，作为当前流程的中间状态或输出数据。
        self._credentials: dict[tuple[str, int], CredentialRecord] = {}
        # 调用 set 获取 self._labels，供后续业务分支继续处理。
        self._labels: set[tuple[str, str, str]] = set()
        # 准备 self._envelopes，作为当前流程的中间状态或输出数据。
        self._envelopes: dict[tuple[str, int, str], CredentialEnvelopeRecord] = {}

    # 业务意图：构造 (scope_key, credential_id) 内存主键。
    @staticmethod
    def _credential_key(
        scope: CredentialScope,
        credential_id: int,
    ) -> tuple[str, int]:
        """构造 (scope_key, credential_id) 内存主键。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return scope.scope_key, credential_id

    # 业务意图：构造 (scope_key, credential_id, purpose) 活动槽主键。
    @staticmethod
    def _envelope_key(
        reference: CredentialSecretReference,
    ) -> tuple[str, int, str]:
        """构造 (scope_key, credential_id, purpose) 活动槽主键。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (
            reference.scope.scope_key,
            reference.credential_id,
            reference.binding.purpose,
        )

    # 业务意图：创建 active 凭证根；同 scope+domain+label 冲突即失败。
    async def create_credential(
        self,
        *,
        scope: CredentialScope,
        domain: str,
        label: str,
    ) -> CredentialRecord:
        """创建 active 凭证根；同 scope+domain+label 冲突即失败。"""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._lock:
            # 对齐 DB 唯一约束：scope+domain+label
            label_key = (scope.scope_key, domain, label)
            # 根据 label_key in self._labels 选择对应业务分支。
            if label_key in self._labels:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise CredentialRepositoryConflictError("credential root conflicts with an existing record")
            # 准备 self._credential_sequence，作为当前流程的中间状态或输出数据。
            self._credential_sequence += 1
            # 调用 CredentialRecord 获取 record，供后续业务分支继续处理。
            record = CredentialRecord(
                id=self._credential_sequence,
                scope=scope,
                domain=domain,
                label=label,
                status="active",
                version=1,
            )
            # 准备 self._credentials[self._credential_key(scope, record.id)]，作为当前流程的中间状态或输出数据。
            self._credentials[self._credential_key(scope, record.id)] = record
            # 调用 add 完成当前阶段的外部交互或状态处理。
            self._labels.add(label_key)
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return record

    # 业务意图：按 scope 精确匹配读取凭证根。
    async def get_credential(
        self,
        *,
        scope: CredentialScope,
        credential_id: int,
    ) -> CredentialRecord | None:
        """按 scope 精确匹配读取凭证根。"""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._lock:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._credentials.get(self._credential_key(scope, credential_id))

    # 业务意图：读取活动密文信封；不存在返回 None。
    async def get_envelope(
        self,
        reference: CredentialSecretReference,
    ) -> CredentialEnvelopeRecord | None:
        """读取活动密文信封；不存在返回 None。"""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._lock:
            # 调用 get 获取 record，供后续业务分支继续处理。
            record = self._envelopes.get(self._envelope_key(reference))
            # 根据 record is None 选择对应业务分支。
            if record is None:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return None
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _record_for_reference(record, reference)

    # 业务意图：插入 version=1 密文槽；要求根凭证已存在。
    async def insert_envelope(
        self,
        write: CredentialEnvelopeWrite,
    ) -> CredentialEnvelopeRecord:
        """插入 version=1 密文槽；要求根凭证已存在。"""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._lock:
            # 调用 _envelope_key 获取 key，供后续业务分支继续处理。
            key = self._envelope_key(write.reference)
            # 根据 key in self._envelopes 选择对应业务分支。
            if key in self._envelopes:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise CredentialRepositoryConflictError("credential secret version conflicts with an existing record")
            # 根据 self._credential_key(write.reference.scope, write.reference.credential_id) not in… 选择对应业务分支。
            if (
                self._credential_key(
                    write.reference.scope,
                    write.reference.credential_id,
                )
                not in self._credentials
            ):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise CredentialRepositoryConflictError("credential root does not exist")
            # 准备 self._envelope_sequence，作为当前流程的中间状态或输出数据。
            self._envelope_sequence += 1
            # 调用 CredentialEnvelopeRecord 获取 record，供后续业务分支继续处理。
            record = CredentialEnvelopeRecord(
                id=self._envelope_sequence,
                reference=write.reference,
                key_provider=write.key_provider,
                envelope=write.envelope,
                fingerprint_key_id=write.fingerprint_key_id,
                secret_fingerprint=write.secret_fingerprint,
                migrated_from=write.migrated_from,
                migration_batch_id=write.migration_batch_id,
                version=1,
            )
            # 准备 self._envelopes[key]，作为当前流程的中间状态或输出数据。
            self._envelopes[key] = record
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return record

    # 业务意图：CAS 替换密文槽；版本不符返回 None。
    async def replace_envelope(
        self,
        write: CredentialEnvelopeWrite,
        *,
        expected_version: int,
    ) -> CredentialEnvelopeRecord | None:
        """CAS 替换密文槽；版本不符返回 None。"""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._lock:
            # 调用 _envelope_key 获取 key，供后续业务分支继续处理。
            key = self._envelope_key(write.reference)
            # 调用 get 获取 current，供后续业务分支继续处理。
            current = self._envelopes.get(key)
            # 根据 current is None or current.version != expected_version 选择对应业务分支。
            if current is None or current.version != expected_version:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return None
            # 调用 CredentialEnvelopeRecord 获取 updated，供后续业务分支继续处理。
            updated = CredentialEnvelopeRecord(
                id=current.id,
                reference=write.reference,
                key_provider=write.key_provider,
                envelope=write.envelope,
                fingerprint_key_id=write.fingerprint_key_id,
                secret_fingerprint=write.secret_fingerprint,
                migrated_from=write.migrated_from,
                migration_batch_id=write.migration_batch_id,
                version=expected_version + 1,
            )
            # 准备 self._envelopes[key]，作为当前流程的中间状态或输出数据。
            self._envelopes[key] = updated
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return updated

    # 业务意图：CAS 更新状态与 disabled_reason。
    async def set_credential_status(
        self,
        *,
        scope: CredentialScope,
        credential_id: int,
        expected_version: int,
        status: str,
        disabled_reason: str | None,
    ) -> CredentialRecord | None:
        """CAS 更新状态与 disabled_reason。"""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._lock:
            # 调用 _credential_key 获取 key，供后续业务分支继续处理。
            key = self._credential_key(scope, credential_id)
            # 调用 get 获取 current，供后续业务分支继续处理。
            current = self._credentials.get(key)
            # 根据 current is None or current.version != expected_version 选择对应业务分支。
            if current is None or current.version != expected_version:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return None
            # 调用 CredentialRecord 获取 updated，供后续业务分支继续处理。
            updated = CredentialRecord(
                id=current.id,
                scope=current.scope,
                domain=current.domain,
                label=current.label,
                status=status,
                version=current.version + 1,
                disabled_reason=disabled_reason,
            )
            # 准备 self._credentials[key]，作为当前流程的中间状态或输出数据。
            self._credentials[key] = updated
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return updated

    # 业务意图：CAS 删除根及其全部信封槽。
    async def delete_credential(
        self,
        *,
        scope: CredentialScope,
        credential_id: int,
        expected_version: int,
    ) -> bool:
        """CAS 删除根及其全部信封槽。"""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._lock:
            # 调用 _credential_key 获取 key，供后续业务分支继续处理。
            key = self._credential_key(scope, credential_id)
            # 调用 get 获取 current，供后续业务分支继续处理。
            current = self._credentials.get(key)
            # 根据 current is None or current.version != expected_version 选择对应业务分支。
            if current is None or current.version != expected_version:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return False
            # 清理不再需要的状态或资源，避免残留影响后续流程。
            del self._credentials[key]
            # 调用 discard 完成当前阶段的外部交互或状态处理。
            self._labels.discard((scope.scope_key, current.domain, current.label))
            # 准备 envelope_keys，作为当前流程的中间状态或输出数据。
            envelope_keys = [
                envelope_key for envelope_key in self._envelopes if envelope_key[:2] == (scope.scope_key, credential_id)
            ]
            # 遍历 envelope_keys，逐项执行当前集合的处理逻辑。
            for envelope_key in envelope_keys:
                # 清理不再需要的状态或资源，避免残留影响后续流程。
                del self._envelopes[envelope_key]
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return True

    # 业务意图：统计指定 key_provider/key_id 下剩余信封数。
    async def count_envelopes_by_key(
        self,
        *,
        key_provider: str,
        key_id: str,
        scope: CredentialScope | None = None,
    ) -> int:
        """统计指定 key_provider/key_id 下剩余信封数。"""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._lock:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return sum(
                1
                for record in self._envelopes.values()
                if record.key_provider == key_provider
                and record.envelope.key_id == key_id
                and (scope is None or record.reference.scope.scope_key == scope.scope_key)
            )

    # 业务意图：按 id 升序分页返回 rewrap 候选元数据。
    async def list_envelopes_by_key(
        self,
        *,
        key_provider: str,
        key_id: str,
        after_id: int = 0,
        limit: int = 100,
        scope: CredentialScope | None = None,
    ) -> Sequence[CredentialEnvelopeCandidate]:
        """按 id 升序分页返回 rewrap 候选元数据。"""
        # 根据 isinstance(after_id, bool) or not isinstance(after_id, int) or after_id < 0 选择对应业务分支。
        if isinstance(after_id, bool) or not isinstance(after_id, int) or after_id < 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("after_id must be a non-negative integer")
        # 根据 isinstance(limit, bool) or not isinstance(limit, int) or (not 1 <= limit <= 1000) 选择对应业务分支。
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("limit must be between 1 and 1000")
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._lock:
            # 准备 records，作为当前流程的中间状态或输出数据。
            records = sorted(
                (
                    record
                    for record in self._envelopes.values()
                    if record.id > after_id
                    and record.key_provider == key_provider
                    and record.envelope.key_id == key_id
                    and (scope is None or record.reference.scope.scope_key == scope.scope_key)
                ),
                key=lambda record: record.id,
            )[:limit]
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return tuple(
                CredentialEnvelopeCandidate(
                    id=record.id,
                    scope=record.reference.scope,
                    credential_id=record.reference.credential_id,
                    purpose=record.reference.binding.purpose,
                    key_provider=record.key_provider,
                    key_id=record.envelope.key_id,
                    version=record.version,
                )
                for record in records
            )

    # 业务意图：Test-only corruption hook; production code must never call this.
    async def replace_persisted_envelope_for_test(
        self,
        reference: CredentialSecretReference,
        envelope: SecretEnvelope,
    ) -> None:
        """Test-only corruption hook; production code must never call this.

        仅测试用的腐蚀钩子；生产代码严禁调用。

        """

        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._lock:
            # 调用 _envelope_key 获取 key，供后续业务分支继续处理。
            key = self._envelope_key(reference)
            # 调用 get 获取 current，供后续业务分支继续处理。
            current = self._envelopes.get(key)
            # 根据 current is None 选择对应业务分支。
            if current is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise LookupError("credential envelope does not exist")
            # 调用 CredentialEnvelopeRecord 获取 self._envelopes[key]，供后续业务分支继续处理。
            self._envelopes[key] = CredentialEnvelopeRecord(
                id=current.id,
                reference=current.reference,
                key_provider=current.key_provider,
                envelope=envelope,
                fingerprint_key_id=current.fingerprint_key_id,
                secret_fingerprint=current.secret_fingerprint,
                migrated_from=current.migrated_from,
                migration_batch_id=current.migration_batch_id,
                version=current.version,
            )


# 业务意图：Non-secret key-provider call trace.
@dataclass(frozen=True)
class FakeKeyProviderCall:
    """Non-secret key-provider call trace.

    非密钥材料的 KeyProvider 调用轨迹条目。

    仅测试断言用，不含密钥材料。
    """

    # 准备 operation，作为当前流程的中间状态或输出数据。
    operation: str
    # 准备 key_id，作为当前流程的中间状态或输出数据。
    key_id: str
    # 准备 target_key_id，作为当前流程的中间状态或输出数据。
    target_key_id: str | None = None


# 业务意图：Controllable KeyProvider stub backed by real local AES key wrapping.
class FakeKeyProvider:
    """Controllable KeyProvider stub backed by real local AES key wrapping.

    可控的 KeyProvider 桩，密码学委托给真实本地 AES wrap。

    模拟 ``KeyProvider``（生产多为 ``VaultTransitKeyProvider``）；
    差异：可注入失败与调用轨迹，密码学仍走 ``LocalKeyringProvider``。
    """

    # 准备 provider_type，作为当前流程的中间状态或输出数据。
    provider_type = "fake_key_provider"
    # 调用 frozenset 获取 _OPERATIONS，供后续业务分支继续处理。
    _OPERATIONS = frozenset({"health", "wrap", "unwrap", "rewrap"})

    # 业务意图：用真实 LocalKeyringProvider 做密码学，叠加可注入故障与调用轨迹。
    def __init__(
        self,
        keys: Mapping[str, bytes],
        *,
        active_key_id: str,
        decrypt_only_key_ids: Iterable[str] = (),
        retired_key_ids: Iterable[str] = (),
        unavailable_key_ids: Iterable[str] = (),
        fail_operations: Iterable[str] = (),
    ) -> None:
        """用真实 LocalKeyringProvider 做密码学，叠加可注入故障与调用轨迹。"""
        # 调用 frozenset 获取 failures，供后续业务分支继续处理。
        failures = frozenset(fail_operations)
        # 根据 not failures.issubset(self._OPERATIONS) 选择对应业务分支。
        if not failures.issubset(self._OPERATIONS):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("fake key provider operation is invalid")
        # 调用 LocalKeyringProvider 获取 self._delegate，供后续业务分支继续处理。
        self._delegate = LocalKeyringProvider(
            keys,
            active_key_id=active_key_id,
            decrypt_only_key_ids=decrypt_only_key_ids,
            retired_key_ids=retired_key_ids,
            unavailable_key_ids=unavailable_key_ids,
        )
        # 准备 self._fail_operations，作为当前流程的中间状态或输出数据。
        self._fail_operations = failures
        # 供断言调用顺序与参数（不含密钥材料）
        self.calls: list[FakeKeyProviderCall] = []

    # 业务意图：转发底层 active_key_id。
    @property
    def active_key_id(self) -> str:
        """转发底层 active_key_id。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._delegate.active_key_id

    # 业务意图：转发底层密钥生命周期状态查询。
    def key_status(self, key_id: str) -> KeyStatus:
        """转发底层密钥生命周期状态查询。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._delegate.key_status(key_id)

    # 业务意图：若操作被配置为失败则抛出 KeyProviderUnavailableError。
    def _fail_if_requested(self, operation: str) -> None:
        """若操作被配置为失败则抛出 KeyProviderUnavailableError。"""
        # 根据 operation in self._fail_operations 选择对应业务分支。
        if operation in self._fail_operations:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise KeyProviderUnavailableError("fake credential key provider is unavailable")

    # 业务意图：记录调用后返回可覆盖 provider_type 的健康结果。
    async def health(self) -> KeyProviderHealth:
        """记录调用后返回可覆盖 provider_type 的健康结果。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.calls.append(FakeKeyProviderCall("health", self.active_key_id))
        # 调用 _fail_if_requested 完成当前阶段的外部交互或状态处理。
        self._fail_if_requested("health")
        # 调用 health 获取 delegate，供后续业务分支继续处理。
        delegate = await self._delegate.health()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return KeyProviderHealth.build(
            provider_type=self.provider_type,
            ready=delegate.ready,
            active_key_id=delegate.active_key_id,
            key_statuses={key_id: KeyStatus(status) for key_id, status in delegate.key_statuses.items()},
            diagnostics={"stub": True},
        )

    # 业务意图：记录 wrap 调用并可选失败，再委托本地 AES key wrap。
    async def wrap_key(
        self,
        key_id: str,
        plaintext_key: bytes,
        *,
        context: bytes,
    ) -> bytes:
        """记录 wrap 调用并可选失败，再委托本地 AES key wrap。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.calls.append(FakeKeyProviderCall("wrap", key_id))
        # 调用 _fail_if_requested 完成当前阶段的外部交互或状态处理。
        self._fail_if_requested("wrap")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self._delegate.wrap_key(
            key_id,
            plaintext_key,
            context=context,
        )

    # 业务意图：记录 unwrap 调用并可选失败，再委托本地 AES key unwrap。
    async def unwrap_key(
        self,
        key_id: str,
        wrapped_key: bytes,
        *,
        context: bytes,
    ) -> bytes:
        """记录 unwrap 调用并可选失败，再委托本地 AES key unwrap。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.calls.append(FakeKeyProviderCall("unwrap", key_id))
        # 调用 _fail_if_requested 完成当前阶段的外部交互或状态处理。
        self._fail_if_requested("unwrap")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self._delegate.unwrap_key(
            key_id,
            wrapped_key,
            context=context,
        )

    # 业务意图：记录 rewrap 调用并可选失败，再委托底层 rewrap。
    async def rewrap_key(
        self,
        old_key_id: str,
        new_key_id: str,
        wrapped_key: bytes,
        *,
        context: bytes,
    ) -> bytes:
        """记录 rewrap 调用并可选失败，再委托底层 rewrap。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.calls.append(FakeKeyProviderCall("rewrap", old_key_id, new_key_id))
        # 调用 _fail_if_requested 完成当前阶段的外部交互或状态处理。
        self._fail_if_requested("rewrap")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self._delegate.rewrap_key(
            old_key_id,
            new_key_id,
            wrapped_key,
            context=context,
        )

    # 业务意图：脱敏表示，不输出任何密钥材料。
    def __repr__(self) -> str:
        """脱敏表示，不输出任何密钥材料。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return f"FakeKeyProvider(active_key_id={self.active_key_id!r}, key_material=<redacted>)"
