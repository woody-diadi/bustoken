"""Fail-closed application service for generic credentials.

``CredentialVault`` owns no transaction boundary.  Router/service wiring must
run mutations in a caller-owned transaction and roll it back on every raised
exception.  The repository performs no commits, and the vault never holds a
database row lock while calling a key provider.
"""

# 模块说明：实现 vault 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Sequence 依赖，使 vault 使用标准接口完成其职责
from collections.abc import Sequence

# 装配 hmac 依赖，使 vault 使用标准接口完成其职责
import hmac

# 装配 re 依赖，使 vault 使用标准接口完成其职责
import re

# 装配 NoReturn 依赖，使 vault 使用标准接口完成其职责
from typing import NoReturn

# 复用共享边界 app.domains.credentials.contracts，避免在本模块复制其规则
from app.domains.credentials.contracts import (
    DEFAULT_CREDENTIAL_SECRET_POLICY,
    CredentialAuditResult,
    CredentialEnvelopeCandidate,
    CredentialEnvelopeRecord,
    CredentialEnvelopeWrite,
    CredentialKeyInventoryResult,
    CredentialKeyUnavailableError,
    CredentialMutationResult,
    CredentialNotFoundError,
    CredentialPolicyError,
    CredentialReadResult,
    CredentialRecord,
    CredentialRepositoryConflictError,
    CredentialScope,
    CredentialSecretBinding,
    CredentialSecretMutationResult,
    CredentialSecretPolicy,
    CredentialSecretReference,
    CredentialStateError,
    CredentialUnreadableError,
    CredentialVaultError,
    CredentialVersionConflictError,
    FingerprintKeyUnavailableError,
    HMACSHA256Fingerprinter,
    SecretFingerprinter,
    SecretLease,
)

# 复用共享边界 app.domains.credentials.envelope，避免在本模块复制其规则
from app.domains.credentials.envelope import (
    EnvelopeContext,
    SecretEnvelopeService,
)

# 复用共享边界 app.domains.credentials.errors，避免在本模块复制其规则
from app.domains.credentials.errors import (
    CredentialCryptoError,
    KeyProviderError,
    KeyProviderUnavailableError,
)

# 复用共享边界 app.domains.credentials.key_provider，避免在本模块复制其规则
from app.domains.credentials.key_provider import KeyProvider

# 复用共享边界 app.domains.credentials.repository，避免在本模块复制其规则
from app.domains.credentials.repository import CredentialRepository


# 调用 compile 获取 _DOMAIN_RE，供后续业务分支继续处理。
_DOMAIN_RE = re.compile(r"[a-z][a-z0-9_]{0,63}")
# 调用 compile 获取 _REASON_CODE_RE，供后续业务分支继续处理。
_REASON_CODE_RE = re.compile(r"[a-z][a-z0-9_.-]{0,127}")
# 调用 compile 获取 _KEY_ID_RE，供后续业务分支继续处理。
_KEY_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}")
# 准备 _MAX_SECRET_BYTES，作为当前流程的中间状态或输出数据。
_MAX_SECRET_BYTES = 1024 * 1024


# 业务意图：校验并返回用于 CAS 的正整数版本号。
def _expected_version(value: object, field_name: str) -> int:
    """校验并返回用于 CAS 的正整数版本号。

    Args:
        value: 调用方提供的期望版本。
        field_name: 错误消息中使用的字段名。

    Returns:
        已确认不是布尔值且大于零的版本号。

    Raises:
        ValueError: 值不是正整数时抛出。
    """
    # 布尔值虽然继承 int，但不能作为版本号；CAS 版本必须从 1 开始。
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be a positive integer")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：把凭证明文转换为 UTF-8 字节并执行非空和大小校验。
def _secret_bytes(secret: str | bytes) -> bytes:
    """把凭证明文转换为 UTF-8 字节并执行非空和大小校验。

    Args:
        secret: UTF-8 字符串或已经编码的字节串。

    Returns:
        可交给加密信封服务处理的字节串。

    Raises:
        TypeError: 输入不是字符串或字节串时抛出。
        ValueError: 明文为空或超过允许大小时抛出。
    """
    # 统一为字节后，后续加密和指纹计算使用同一份明文表示。
    if isinstance(secret, str):
        # 调用 encode 获取 normalized，供后续业务分支继续处理。
        normalized = secret.encode("utf-8")
    # 根据 isinstance(secret, bytes) 选择对应业务分支。
    elif isinstance(secret, bytes):
        # 已经是字节串时保持原始内容，避免二次编码改变秘密材料。
        normalized = secret
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 其他类型没有明确的序列化契约，拒绝隐式转换。
        raise TypeError("credential secret must be str or bytes")
    # 空明文不能形成可用凭证，超过上限则拒绝无界内存和存储占用。
    if not normalized:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("credential secret must not be empty")
    # 根据 len(normalized) > _MAX_SECRET_BYTES 选择对应业务分支。
    if len(normalized) > _MAX_SECRET_BYTES:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("credential secret is too large")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return normalized


# 业务意图：Stable application boundary for encrypted credential lifecycle actions.
class CredentialVault:
    """Stable application boundary for encrypted credential lifecycle actions."""

    # 业务意图：组装凭证仓储、密钥提供方、指纹器和秘密绑定策略。
    def __init__(
        self,
        repository: CredentialRepository,
        key_provider: KeyProvider,
        fingerprinter: SecretFingerprinter,
        *,
        policy: CredentialSecretPolicy = DEFAULT_CREDENTIAL_SECRET_POLICY,
    ) -> None:
        """组装凭证仓储、密钥提供方、指纹器和秘密绑定策略。

        初始化阶段只验证依赖的最小接口，不执行数据库访问或密钥材料读取。
        """
        # 依赖必须符合明确的凭证契约，不能让错误对象在首次请求时才失败。
        if not isinstance(key_provider, KeyProvider):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise TypeError("key_provider must implement KeyProvider")
        # 根据 not isinstance(fingerprinter, HMACSHA256Fingerprinter) and (not callable(getattr(… 选择对应业务分支。
        if (
            not isinstance(fingerprinter, HMACSHA256Fingerprinter)
            and not callable(getattr(fingerprinter, "fingerprint", None))
        ) or not isinstance(getattr(fingerprinter, "active_key_id", None), str):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise TypeError("fingerprinter must implement SecretFingerprinter")
        # 根据 not callable(getattr(repository, 'get_credential', None)) 选择对应业务分支。
        if not callable(getattr(repository, "get_credential", None)):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise TypeError("repository must implement CredentialRepository")
        # 根据 not callable(getattr(policy, 'allows', None)) 选择对应业务分支。
        if not callable(getattr(policy, "allows", None)):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise TypeError("policy must implement CredentialSecretPolicy")
        # 准备 self._repository，作为当前流程的中间状态或输出数据。
        self._repository = repository
        # 准备 self._key_provider，作为当前流程的中间状态或输出数据。
        self._key_provider = key_provider
        # 调用 SecretEnvelopeService 获取 self._envelopes，供后续业务分支继续处理。
        self._envelopes = SecretEnvelopeService(key_provider)
        # 准备 self._fingerprinter，作为当前流程的中间状态或输出数据。
        self._fingerprinter = fingerprinter
        # 准备 self._policy，作为当前流程的中间状态或输出数据。
        self._policy = policy

    # 业务意图：构造不包含秘密内容的凭证操作审计结果。
    @staticmethod
    def _audit(
        *,
        operation: str,
        outcome: str,
        code: str,
        scope: CredentialScope,
        credential_id: int | None,
        binding: CredentialSecretBinding | None = None,
        previous_version: int | None = None,
        active_version: int | None = None,
        key_id: str | None = None,
        details: dict[str, str | int | bool | None] | None = None,
    ) -> CredentialAuditResult:
        """构造不包含秘密内容的凭证操作审计结果。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return CredentialAuditResult(
            operation=operation,
            outcome=outcome,
            code=code,
            scope_key=scope.scope_key,
            credential_id=credential_id,
            purpose=binding.purpose if binding is not None else None,
            previous_version=previous_version,
            active_version=active_version,
            key_id=key_id,
            details=details or {},
        )

    # 业务意图：用统一的拒绝审计信息创建并抛出领域错误。
    def _error(
        self,
        error_type: type[CredentialVaultError],
        *,
        operation: str,
        code: str,
        scope: CredentialScope,
        credential_id: int | None,
        binding: CredentialSecretBinding | None = None,
        previous_version: int | None = None,
        details: dict[str, str | int | bool | None] | None = None,
    ) -> NoReturn:
        """用统一的拒绝审计信息创建并抛出领域错误。"""
        # 显式终止当前流程并向上层传递可识别的错误。
        raise error_type(
            self._audit(
                operation=operation,
                outcome="rejected",
                code=code,
                scope=scope,
                credential_id=credential_id,
                binding=binding,
                previous_version=previous_version,
                details=details,
            )
        )

    # 业务意图：按租户作用域读取凭证身份，不存在时转换为领域错误。
    async def _credential(
        self,
        *,
        operation: str,
        scope: CredentialScope,
        credential_id: int,
    ) -> CredentialRecord:
        """按租户作用域读取凭证身份，不存在时转换为领域错误。"""
        # 调用 get_credential 获取 record，供后续业务分支继续处理。
        record = await self._repository.get_credential(
            scope=scope,
            credential_id=credential_id,
        )
        # 不泄露跨租户或已删除记录的存在性，统一报告凭证不存在。
        if record is None:
            # 调用 _error 完成当前阶段的外部交互或状态处理。
            self._error(
                CredentialNotFoundError,
                operation=operation,
                code="credential_not_found",
                scope=scope,
                credential_id=credential_id,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return record

    # 业务意图：读取秘密信封记录，并将仓储返回的坏数据映射为不可读错误。
    async def _envelope_record(
        self,
        *,
        operation: str,
        reference: CredentialSecretReference,
    ) -> CredentialEnvelopeRecord | None:
        """读取秘密信封记录，并将仓储返回的坏数据映射为不可读错误。"""
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return await self._repository.get_envelope(reference)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (TypeError, ValueError):
            # 仓储无法解析信封时不继续尝试解密，避免把坏数据当作秘密使用。
            self._error(
                CredentialUnreadableError,
                operation=operation,
                code="credential_envelope_invalid",
                scope=reference.scope,
                credential_id=reference.credential_id,
                binding=reference.binding,
            )

    # 业务意图：校验凭证域是否允许当前秘密类型和用途的绑定。
    def _authorize_binding(
        self,
        *,
        operation: str,
        credential: CredentialRecord,
        binding: CredentialSecretBinding,
    ) -> None:
        """校验凭证域是否允许当前秘密类型和用途的绑定。"""
        # 域策略拒绝绑定时不访问密钥提供方，也不产生秘密相关副作用。
        if not self._policy.allows(credential.domain, binding):
            # 调用 _error 完成当前阶段的外部交互或状态处理。
            self._error(
                CredentialPolicyError,
                operation=operation,
                code="credential_binding_not_allowed",
                scope=credential.scope,
                credential_id=credential.id,
                binding=binding,
            )

    # 业务意图：拒绝对非 active 凭证执行读取或秘密变更。
    def _require_active(
        self,
        *,
        operation: str,
        credential: CredentialRecord,
        binding: CredentialSecretBinding | None = None,
    ) -> None:
        """拒绝对非 active 凭证执行读取或秘密变更。"""
        # disabled/revoked 凭证即使仍保留历史信封，也不能继续使用。
        if credential.status != "active":
            # 调用 _error 完成当前阶段的外部交互或状态处理。
            self._error(
                CredentialStateError,
                operation=operation,
                code="credential_not_active",
                scope=credential.scope,
                credential_id=credential.id,
                binding=binding,
                details={"status": credential.status},
            )

    # 业务意图：确认密钥提供方健康、类型和 active key 与当前实例一致。
    async def _require_provider_ready(
        self,
        *,
        operation: str,
        reference: CredentialSecretReference,
    ) -> None:
        """确认密钥提供方健康、类型和 active key 与当前实例一致。"""
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 health 获取 health，供后续业务分支继续处理。
            health = await self._key_provider.health()
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except KeyProviderError:
            # 健康检查失败时按密钥不可用处理，不把网络/配置异常伪装成业务错误。
            self._error(
                CredentialKeyUnavailableError,
                operation=operation,
                code="credential_key_provider_unavailable",
                scope=reference.scope,
                credential_id=reference.credential_id,
                binding=reference.binding,
            )
        # 健康报告必须与当前 provider 和 active key 对齐，防止轮换期间使用漂移配置。
        if (
            not health.ready
            or health.provider_type != self._key_provider.provider_type
            or health.active_key_id != self._key_provider.active_key_id
        ):
            # 调用 _error 完成当前阶段的外部交互或状态处理。
            self._error(
                CredentialKeyUnavailableError,
                operation=operation,
                code="credential_key_provider_not_ready",
                scope=reference.scope,
                credential_id=reference.credential_id,
                binding=reference.binding,
            )

    # 业务意图：把底层加密异常转换为稳定的凭证领域错误码。
    def _translate_crypto_error(
        self,
        *,
        operation: str,
        reference: CredentialSecretReference,
        error: CredentialCryptoError,
    ) -> None:
        """把底层加密异常转换为稳定的凭证领域错误码。"""
        # provider 暂不可用与普通 provider 错误都不能向调用方暴露底层异常细节。
        if isinstance(error, KeyProviderUnavailableError):
            # 调用 _error 完成当前阶段的外部交互或状态处理。
            self._error(
                CredentialKeyUnavailableError,
                operation=operation,
                code="credential_key_provider_unavailable",
                scope=reference.scope,
                credential_id=reference.credential_id,
                binding=reference.binding,
            )
        # 根据 isinstance(error, KeyProviderError) 选择对应业务分支。
        if isinstance(error, KeyProviderError):
            # 调用 _error 完成当前阶段的外部交互或状态处理。
            self._error(
                CredentialKeyUnavailableError,
                operation=operation,
                code="credential_key_unavailable",
                scope=reference.scope,
                credential_id=reference.credential_id,
                binding=reference.binding,
            )
        # 调用 _error 完成当前阶段的外部交互或状态处理。
        self._error(
            CredentialUnreadableError,
            operation=operation,
            code="credential_secret_unreadable",
            scope=reference.scope,
            credential_id=reference.credential_id,
            binding=reference.binding,
        )

    # 业务意图：Create a secret-free credential identity root.
    async def create_credential(
        self,
        *,
        scope: CredentialScope,
        domain: str,
        label: str,
    ) -> CredentialMutationResult:
        """Create a secret-free credential identity root."""

        # 身份域名和标签先做规范化约束，避免生成不可稳定引用的凭证根。
        if not isinstance(domain, str) or not _DOMAIN_RE.fullmatch(domain):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("credential domain must be canonical lower_snake_case")
        # 根据 not isinstance(label, str) or not label.strip() or label != label.strip() or (len… 选择对应业务分支。
        if (
            not isinstance(label, str)
            or not label.strip()
            or label != label.strip()
            or len(label) > 128
            or any(ord(character) < 0x20 for character in label)
        ):
            # 标签不能带首尾空白、控制字符或超出持久化字段上限。
            raise ValueError("credential label is invalid")
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 create_credential 获取 record，供后续业务分支继续处理。
            record = await self._repository.create_credential(
                scope=scope,
                domain=domain,
                label=label,
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except CredentialRepositoryConflictError:
            # 并发创建冲突转换为版本冲突语义，调用方可安全重读当前记录。
            self._error(
                CredentialVersionConflictError,
                operation="create",
                code="credential_already_exists",
                scope=scope,
                credential_id=None,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return CredentialMutationResult(
            credential=record,
            audit=self._audit(
                operation="create",
                outcome="succeeded",
                code="credential_created",
                scope=scope,
                credential_id=record.id,
                active_version=record.version,
            ),
        )

    # 业务意图：Create or CAS-replace the one active version for a secret purpose.
    async def activate_secret_version(
        self,
        reference: CredentialSecretReference,
        secret: str | bytes,
        *,
        expected_version: int | None,
    ) -> CredentialSecretMutationResult:
        """Create or CAS-replace the one active version for a secret purpose."""

        # 准备 operation，作为当前流程的中间状态或输出数据。
        operation = "activate"
        # 调用 _credential 获取 credential，供后续业务分支继续处理。
        credential = await self._credential(
            operation=operation,
            scope=reference.scope,
            credential_id=reference.credential_id,
        )
        # 调用 _require_active 完成当前阶段的外部交互或状态处理。
        self._require_active(
            operation=operation,
            credential=credential,
            binding=reference.binding,
        )
        # 调用 _authorize_binding 完成当前阶段的外部交互或状态处理。
        self._authorize_binding(
            operation=operation,
            credential=credential,
            binding=reference.binding,
        )
        # 调用 _envelope_record 获取 previous，供后续业务分支继续处理。
        previous = await self._envelope_record(
            operation=operation,
            reference=reference,
        )
        # 无 expected_version 只允许首次创建；已有信封必须显式走 CAS 替换。
        if expected_version is None:
            # 根据 previous is not None 选择对应业务分支。
            if previous is not None:
                # 调用 _error 完成当前阶段的外部交互或状态处理。
                self._error(
                    CredentialVersionConflictError,
                    operation=operation,
                    code="credential_secret_version_conflict",
                    scope=reference.scope,
                    credential_id=reference.credential_id,
                    binding=reference.binding,
                    previous_version=previous.version,
                )
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 _expected_version 获取 normalized_expected，供后续业务分支继续处理。
            normalized_expected = _expected_version(
                expected_version,
                "expected_version",
            )
            # 根据 previous is None 选择对应业务分支。
            if previous is None:
                # 指定 CAS 版本却没有当前信封，不能把更新误当成首次创建。
                self._error(
                    CredentialNotFoundError,
                    operation=operation,
                    code="credential_secret_not_found",
                    scope=reference.scope,
                    credential_id=reference.credential_id,
                    binding=reference.binding,
                )
            # 根据 previous.version != normalized_expected 选择对应业务分支。
            if previous.version != normalized_expected:
                # 版本不一致说明并发修改，拒绝覆盖其他请求刚写入的秘密。
                self._error(
                    CredentialVersionConflictError,
                    operation=operation,
                    code="credential_secret_version_conflict",
                    scope=reference.scope,
                    credential_id=reference.credential_id,
                    binding=reference.binding,
                    previous_version=previous.version,
                )

        # 调用 _secret_bytes 获取 plaintext，供后续业务分支继续处理。
        plaintext = _secret_bytes(secret)
        # 调用 _require_provider_ready 完成当前阶段的外部交互或状态处理。
        await self._require_provider_ready(
            operation=operation,
            reference=reference,
        )
        # 调用 EnvelopeContext 获取 context，供后续业务分支继续处理。
        context = EnvelopeContext(
            scope_key=reference.scope.scope_key,
            enterprise_id=reference.scope.enterprise_id,
            credential_id=reference.credential_id,
            credential_type=reference.binding.credential_type,
            purpose=reference.binding.purpose,
        )
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 encrypt 获取 envelope，供后续业务分支继续处理。
            envelope = await self._envelopes.encrypt(plaintext, context)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except CredentialCryptoError as error:
            # 加密失败只转换错误，不向仓储写入半成品记录。
            self._translate_crypto_error(
                operation=operation,
                reference=reference,
                error=error,
            )
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 fingerprint 获取 fingerprint，供后续业务分支继续处理。
            fingerprint = self._fingerprinter.fingerprint(
                plaintext,
                key_id=self._fingerprinter.active_key_id,
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except FingerprintKeyUnavailableError:
            # 指纹密钥不可用时不能形成可验证的信封，保持操作失败且不落库。
            self._error(
                CredentialKeyUnavailableError,
                operation=operation,
                code="credential_fingerprint_key_unavailable",
                scope=reference.scope,
                credential_id=reference.credential_id,
                binding=reference.binding,
                previous_version=previous.version if previous is not None else None,
            )
        # 调用 CredentialEnvelopeWrite 获取 write，供后续业务分支继续处理。
        write = CredentialEnvelopeWrite(
            reference=reference,
            key_provider=self._key_provider.provider_type,
            envelope=envelope,
            fingerprint_key_id=self._fingerprinter.active_key_id,
            secret_fingerprint=fingerprint,
        )

        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        activated: CredentialEnvelopeRecord | None
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 根据 expected_version is None 选择对应业务分支。
            if expected_version is None:
                # 首次激活使用插入；更新场景由仓储按 expected_version 执行 CAS。
                activated = await self._repository.insert_envelope(write)
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 调用 replace_envelope 获取 activated，供后续业务分支继续处理。
                activated = await self._repository.replace_envelope(
                    write,
                    expected_version=expected_version,
                )
                # 根据 activated is None 选择对应业务分支。
                if activated is None:
                    # 仓储返回空值表示 CAS 未命中，不能返回一个未经确认的版本。
                    self._error(
                        CredentialVersionConflictError,
                        operation=operation,
                        code="credential_secret_version_conflict",
                        scope=reference.scope,
                        credential_id=reference.credential_id,
                        binding=reference.binding,
                        previous_version=expected_version,
                    )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except CredentialRepositoryConflictError:
            # 唯一键或版本竞争统一转换为稳定的秘密版本冲突。
            self._error(
                CredentialVersionConflictError,
                operation=operation,
                code="credential_secret_version_conflict",
                scope=reference.scope,
                credential_id=reference.credential_id,
                binding=reference.binding,
                previous_version=expected_version,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return CredentialSecretMutationResult(
            reference=reference,
            envelope_version=activated.version,
            key_id=activated.envelope.key_id,
            audit=self._audit(
                operation=operation,
                outcome="succeeded",
                code="credential_secret_activated",
                scope=reference.scope,
                credential_id=reference.credential_id,
                binding=reference.binding,
                previous_version=previous.version if previous is not None else None,
                active_version=activated.version,
                key_id=activated.envelope.key_id,
            ),
        )

    # 业务意图：Decrypt the current version into a redacted, explicitly closed lease.
    async def read_secret(
        self,
        reference: CredentialSecretReference,
        *,
        expected_version: int | None = None,
    ) -> CredentialReadResult:
        """Decrypt the current version into a redacted, explicitly closed lease."""

        # 准备 operation，作为当前流程的中间状态或输出数据。
        operation = "read"
        # 调用 _credential 获取 credential，供后续业务分支继续处理。
        credential = await self._credential(
            operation=operation,
            scope=reference.scope,
            credential_id=reference.credential_id,
        )
        # 调用 _require_active 完成当前阶段的外部交互或状态处理。
        self._require_active(
            operation=operation,
            credential=credential,
            binding=reference.binding,
        )
        # 调用 _authorize_binding 完成当前阶段的外部交互或状态处理。
        self._authorize_binding(
            operation=operation,
            credential=credential,
            binding=reference.binding,
        )
        # 调用 _envelope_record 获取 record，供后续业务分支继续处理。
        record = await self._envelope_record(
            operation=operation,
            reference=reference,
        )
        # 没有当前信封时不允许通过空值继续构造解密上下文。
        if record is None:
            # 调用 _error 完成当前阶段的外部交互或状态处理。
            self._error(
                CredentialNotFoundError,
                operation=operation,
                code="credential_secret_not_found",
                scope=reference.scope,
                credential_id=reference.credential_id,
                binding=reference.binding,
            )
        # 根据 expected_version is not None 选择对应业务分支。
        if expected_version is not None:
            # 调用 _expected_version 获取 normalized_expected，供后续业务分支继续处理。
            normalized_expected = _expected_version(
                expected_version,
                "expected_version",
            )
            # 根据 record.version != normalized_expected 选择对应业务分支。
            if record.version != normalized_expected:
                # 读取也支持版本校验，防止调用方使用已经过期的秘密快照。
                self._error(
                    CredentialVersionConflictError,
                    operation=operation,
                    code="credential_secret_version_conflict",
                    scope=reference.scope,
                    credential_id=reference.credential_id,
                    binding=reference.binding,
                    previous_version=record.version,
                )
        # 根据 record.key_provider != self._key_provider.provider_type 选择对应业务分支。
        if record.key_provider != self._key_provider.provider_type:
            # 当前部署不能解开由另一种 provider 产生的信封。
            self._error(
                CredentialKeyUnavailableError,
                operation=operation,
                code="credential_key_provider_mismatch",
                scope=reference.scope,
                credential_id=reference.credential_id,
                binding=reference.binding,
                previous_version=record.version,
            )
        # 调用 EnvelopeContext 获取 context，供后续业务分支继续处理。
        context = EnvelopeContext(
            scope_key=reference.scope.scope_key,
            enterprise_id=reference.scope.enterprise_id,
            credential_id=reference.credential_id,
            credential_type=reference.binding.credential_type,
            purpose=reference.binding.purpose,
        )
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 decrypt 获取 plaintext，供后续业务分支继续处理。
            plaintext = await self._envelopes.decrypt(record.envelope, context)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except CredentialCryptoError as error:
            # 解密或密钥访问失败都按不可读/不可用错误收敛。
            self._translate_crypto_error(
                operation=operation,
                reference=reference,
                error=error,
            )
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 fingerprint 获取 fingerprint，供后续业务分支继续处理。
            fingerprint = self._fingerprinter.fingerprint(
                plaintext,
                key_id=record.fingerprint_key_id,
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except FingerprintKeyUnavailableError:
            # 无法读取历史指纹密钥时不能跳过完整性验证。
            self._error(
                CredentialKeyUnavailableError,
                operation=operation,
                code="credential_fingerprint_key_unavailable",
                scope=reference.scope,
                credential_id=reference.credential_id,
                binding=reference.binding,
                previous_version=record.version,
            )
        # 根据 not hmac.compare_digest(fingerprint, record.secret_fingerprint) 选择对应业务分支。
        if not hmac.compare_digest(fingerprint, record.secret_fingerprint):
            # 指纹不匹配说明密文、指纹或密钥绑定异常，禁止返回明文。
            self._error(
                CredentialUnreadableError,
                operation=operation,
                code="credential_fingerprint_mismatch",
                scope=reference.scope,
                credential_id=reference.credential_id,
                binding=reference.binding,
                previous_version=record.version,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return CredentialReadResult(
            secret=SecretLease(plaintext),
            envelope_version=record.version,
            key_id=record.envelope.key_id,
            audit=self._audit(
                operation=operation,
                outcome="succeeded",
                code="credential_secret_read",
                scope=reference.scope,
                credential_id=reference.credential_id,
                binding=reference.binding,
                active_version=record.version,
                key_id=record.envelope.key_id,
            ),
        )

    # 业务意图：Rewrap only the DEK and persist it with an envelope-version CAS.
    async def rewrap_secret(
        self,
        reference: CredentialSecretReference,
        *,
        expected_version: int,
        target_key_id: str | None = None,
        dry_run: bool = False,
    ) -> CredentialSecretMutationResult:
        """Rewrap only the DEK and persist it with an envelope-version CAS."""

        # 准备 operation，作为当前流程的中间状态或输出数据。
        operation = "rewrap"
        # 调用 _expected_version 获取 normalized_expected，供后续业务分支继续处理。
        normalized_expected = _expected_version(
            expected_version,
            "expected_version",
        )
        # 调用 _credential 获取 credential，供后续业务分支继续处理。
        credential = await self._credential(
            operation=operation,
            scope=reference.scope,
            credential_id=reference.credential_id,
        )
        # 调用 _authorize_binding 完成当前阶段的外部交互或状态处理。
        self._authorize_binding(
            operation=operation,
            credential=credential,
            binding=reference.binding,
        )
        # 调用 _envelope_record 获取 record，供后续业务分支继续处理。
        record = await self._envelope_record(
            operation=operation,
            reference=reference,
        )
        # 根据 record is None 选择对应业务分支。
        if record is None:
            # 调用 _error 完成当前阶段的外部交互或状态处理。
            self._error(
                CredentialNotFoundError,
                operation=operation,
                code="credential_secret_not_found",
                scope=reference.scope,
                credential_id=reference.credential_id,
                binding=reference.binding,
            )
        # 根据 record.version != normalized_expected 选择对应业务分支。
        if record.version != normalized_expected:
            # 重包只允许针对调用方已确认的当前版本执行。
            self._error(
                CredentialVersionConflictError,
                operation=operation,
                code="credential_secret_version_conflict",
                scope=reference.scope,
                credential_id=reference.credential_id,
                binding=reference.binding,
                previous_version=record.version,
            )
        # 根据 record.key_provider != self._key_provider.provider_type 选择对应业务分支。
        if record.key_provider != self._key_provider.provider_type:
            # 先确认旧信封属于当前 provider，再请求新的包装密钥。
            self._error(
                CredentialKeyUnavailableError,
                operation=operation,
                code="credential_key_provider_mismatch",
                scope=reference.scope,
                credential_id=reference.credential_id,
                binding=reference.binding,
                previous_version=record.version,
            )
        # 根据 target_key_id is not None and (not isinstance(target_key_id, str) or not _KEY_ID_… 选择对应业务分支。
        if target_key_id is not None and (
            not isinstance(target_key_id, str) or not _KEY_ID_RE.fullmatch(target_key_id)
        ):
            # 目标 key ID 只接受 provider 约定的安全字符集。
            raise ValueError("target_key_id is invalid")
        # 准备 selected_key_id，作为当前流程的中间状态或输出数据。
        selected_key_id = target_key_id or self._key_provider.active_key_id
        # 根据 record.envelope.key_id == selected_key_id 选择对应业务分支。
        if record.envelope.key_id == selected_key_id:
            # 已经使用目标 key 时保持幂等，不增加 envelope 版本。
            return CredentialSecretMutationResult(
                reference=reference,
                envelope_version=record.version,
                key_id=record.envelope.key_id,
                audit=self._audit(
                    operation=operation,
                    outcome="noop",
                    code="credential_secret_already_on_key",
                    scope=reference.scope,
                    credential_id=reference.credential_id,
                    binding=reference.binding,
                    previous_version=record.version,
                    active_version=record.version,
                    key_id=record.envelope.key_id,
                ),
            )
        # 调用 _require_provider_ready 完成当前阶段的外部交互或状态处理。
        await self._require_provider_ready(
            operation=operation,
            reference=reference,
        )
        # 调用 EnvelopeContext 获取 context，供后续业务分支继续处理。
        context = EnvelopeContext(
            scope_key=reference.scope.scope_key,
            enterprise_id=reference.scope.enterprise_id,
            credential_id=reference.credential_id,
            credential_type=reference.binding.credential_type,
            purpose=reference.binding.purpose,
        )
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 rewrap 获取 rewrapped，供后续业务分支继续处理。
            rewrapped = await self._envelopes.rewrap(
                record.envelope,
                context,
                target_key_id=selected_key_id,
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except CredentialCryptoError as error:
            # 重包失败不触碰原信封，保留原版本供恢复或再次尝试。
            self._translate_crypto_error(
                operation=operation,
                reference=reference,
                error=error,
            )
        # 根据 dry_run 选择对应业务分支。
        if dry_run:
            # dry_run 只返回计划结果，不写入新的信封版本。
            return CredentialSecretMutationResult(
                reference=reference,
                envelope_version=record.version,
                key_id=rewrapped.key_id,
                audit=self._audit(
                    operation=operation,
                    outcome="planned",
                    code="credential_secret_rewrap_planned",
                    scope=reference.scope,
                    credential_id=reference.credential_id,
                    binding=reference.binding,
                    previous_version=record.version,
                    active_version=record.version,
                    key_id=rewrapped.key_id,
                ),
            )
        # 调用 CredentialEnvelopeWrite 获取 write，供后续业务分支继续处理。
        write = CredentialEnvelopeWrite(
            reference=reference,
            key_provider=record.key_provider,
            envelope=rewrapped,
            fingerprint_key_id=record.fingerprint_key_id,
            secret_fingerprint=record.secret_fingerprint,
            migrated_from=record.migrated_from,
            migration_batch_id=record.migration_batch_id,
        )
        # 调用 replace_envelope 获取 updated，供后续业务分支继续处理。
        updated = await self._repository.replace_envelope(
            write,
            expected_version=normalized_expected,
        )
        # 根据 updated is None 选择对应业务分支。
        if updated is None:
            # CAS 未命中时不把重包结果视为已持久化。
            self._error(
                CredentialVersionConflictError,
                operation=operation,
                code="credential_secret_version_conflict",
                scope=reference.scope,
                credential_id=reference.credential_id,
                binding=reference.binding,
                previous_version=normalized_expected,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return CredentialSecretMutationResult(
            reference=reference,
            envelope_version=updated.version,
            key_id=updated.envelope.key_id,
            audit=self._audit(
                operation=operation,
                outcome="succeeded",
                code="credential_secret_rewrapped",
                scope=reference.scope,
                credential_id=reference.credential_id,
                binding=reference.binding,
                previous_version=record.version,
                active_version=updated.version,
                key_id=updated.envelope.key_id,
            ),
        )

    # 业务意图：Disable a credential with a root-version CAS.
    async def disable_credential(
        self,
        *,
        scope: CredentialScope,
        credential_id: int,
        expected_version: int,
        reason_code: str,
    ) -> CredentialMutationResult:
        """Disable a credential with a root-version CAS."""

        # 调用 _expected_version 获取 normalized_expected，供后续业务分支继续处理。
        normalized_expected = _expected_version(
            expected_version,
            "expected_version",
        )
        # 根据 not isinstance(reason_code, str) or not _REASON_CODE_RE.fullmatch(reason_code) 选择对应业务分支。
        if not isinstance(reason_code, str) or not _REASON_CODE_RE.fullmatch(reason_code):
            # 禁用原因是审计字段，必须使用可稳定检索的受控标识。
            raise ValueError("credential disable reason_code is invalid")
        # 调用 _credential 获取 credential，供后续业务分支继续处理。
        credential = await self._credential(
            operation="disable",
            scope=scope,
            credential_id=credential_id,
        )
        # 根据 credential.version != normalized_expected 选择对应业务分支。
        if credential.version != normalized_expected:
            # 凭证根版本过期时拒绝覆盖最新状态。
            self._error(
                CredentialVersionConflictError,
                operation="disable",
                code="credential_version_conflict",
                scope=scope,
                credential_id=credential_id,
                previous_version=credential.version,
            )
        # 根据 credential.status == 'disabled' and credential.disabled_reason == reason_code 选择对应业务分支。
        if credential.status == "disabled" and credential.disabled_reason == reason_code:
            # 相同原因的重复禁用不重复更新版本，保持操作幂等。
            return CredentialMutationResult(
                credential=credential,
                audit=self._audit(
                    operation="disable",
                    outcome="noop",
                    code="credential_already_disabled",
                    scope=scope,
                    credential_id=credential_id,
                    previous_version=credential.version,
                    active_version=credential.version,
                ),
            )
        # 调用 set_credential_status 获取 updated，供后续业务分支继续处理。
        updated = await self._repository.set_credential_status(
            scope=scope,
            credential_id=credential_id,
            expected_version=normalized_expected,
            status="disabled",
            disabled_reason=reason_code,
        )
        # 根据 updated is None 选择对应业务分支。
        if updated is None:
            # 状态 CAS 未命中表示其他操作者已修改凭证。
            self._error(
                CredentialVersionConflictError,
                operation="disable",
                code="credential_version_conflict",
                scope=scope,
                credential_id=credential_id,
                previous_version=normalized_expected,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return CredentialMutationResult(
            credential=updated,
            audit=self._audit(
                operation="disable",
                outcome="succeeded",
                code="credential_disabled",
                scope=scope,
                credential_id=credential_id,
                previous_version=credential.version,
                active_version=updated.version,
            ),
        )

    # 业务意图：Delete a disabled/revoked root and all envelopes with a CAS.
    async def destroy_credential(
        self,
        *,
        scope: CredentialScope,
        credential_id: int,
        expected_version: int,
    ) -> CredentialAuditResult:
        """Delete a disabled/revoked root and all envelopes with a CAS."""

        # 调用 _expected_version 获取 normalized_expected，供后续业务分支继续处理。
        normalized_expected = _expected_version(
            expected_version,
            "expected_version",
        )
        # 调用 _credential 获取 credential，供后续业务分支继续处理。
        credential = await self._credential(
            operation="destroy",
            scope=scope,
            credential_id=credential_id,
        )
        # 根据 credential.version != normalized_expected 选择对应业务分支。
        if credential.version != normalized_expected:
            # 销毁前再次校验根版本，避免删除并发更新后的凭证。
            self._error(
                CredentialVersionConflictError,
                operation="destroy",
                code="credential_version_conflict",
                scope=scope,
                credential_id=credential_id,
                previous_version=credential.version,
            )
        # 根据 credential.status not in {'disabled', 'revoked'} 选择对应业务分支。
        if credential.status not in {"disabled", "revoked"}:
            # 只有终止状态的凭证才允许删除身份根和关联信封。
            self._error(
                CredentialStateError,
                operation="destroy",
                code="credential_must_be_disabled_before_destroy",
                scope=scope,
                credential_id=credential_id,
                previous_version=credential.version,
                details={"status": credential.status},
            )
        # 调用 delete_credential 获取 deleted，供后续业务分支继续处理。
        deleted = await self._repository.delete_credential(
            scope=scope,
            credential_id=credential_id,
            expected_version=normalized_expected,
        )
        # 根据 not deleted 选择对应业务分支。
        if not deleted:
            # 仓储未删除表示 CAS 失败，不能报告销毁成功。
            self._error(
                CredentialVersionConflictError,
                operation="destroy",
                code="credential_version_conflict",
                scope=scope,
                credential_id=credential_id,
                previous_version=normalized_expected,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._audit(
            operation="destroy",
            outcome="succeeded",
            code="credential_destroyed",
            scope=scope,
            credential_id=credential_id,
            previous_version=credential.version,
        )

    # 业务意图：Return a safe rotation gate metric for the configured provider.
    async def old_key_remaining(
        self,
        *,
        key_id: str,
        scope: CredentialScope | None = None,
    ) -> CredentialKeyInventoryResult:
        """Return a safe rotation gate metric for the configured provider."""

        # 根据 not isinstance(key_id, str) or not _KEY_ID_RE.fullmatch(key_id) 选择对应业务分支。
        if not isinstance(key_id, str) or not _KEY_ID_RE.fullmatch(key_id):
            # 轮换门禁只接受可审计的 key ID，避免把任意字符串传入查询。
            raise ValueError("key_id is invalid")
        # 调用 count_envelopes_by_key 获取 remaining，供后续业务分支继续处理。
        remaining = await self._repository.count_envelopes_by_key(
            key_provider=self._key_provider.provider_type,
            key_id=key_id,
            scope=scope,
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return CredentialKeyInventoryResult(
            key_provider=self._key_provider.provider_type,
            key_id=key_id,
            remaining=remaining,
            scope_key=scope.scope_key if scope is not None else None,
        )

    # 业务意图：List safe candidate metadata; callers must resolve canonical type.
    async def list_rewrap_candidates(
        self,
        *,
        key_id: str,
        after_id: int = 0,
        limit: int = 100,
        scope: CredentialScope | None = None,
    ) -> Sequence[CredentialEnvelopeCandidate]:
        """List safe candidate metadata; callers must resolve canonical type."""

        # 根据 not isinstance(key_id, str) or not _KEY_ID_RE.fullmatch(key_id) 选择对应业务分支。
        if not isinstance(key_id, str) or not _KEY_ID_RE.fullmatch(key_id):
            # 候选扫描和剩余量统计使用同一 key ID 校验规则。
            raise ValueError("key_id is invalid")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self._repository.list_envelopes_by_key(
            key_provider=self._key_provider.provider_type,
            key_id=key_id,
            after_id=after_id,
            limit=limit,
            scope=scope,
        )
