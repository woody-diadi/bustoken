"""Access-key issuance, one-time claim, rotation, and revocation drain."""

# 模块说明：实现 key_lifecycle 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 base64 依赖，使 key_lifecycle 使用标准接口完成其职责
import base64

# 装配 datetime 依赖，使 key_lifecycle 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 hashlib 依赖，使 key_lifecycle 使用标准接口完成其职责
import hashlib

# 装配 hmac 依赖，使 key_lifecycle 使用标准接口完成其职责
import hmac

# 装配 json 依赖，使 key_lifecycle 使用标准接口完成其职责
import json

# 装配 os 依赖，使 key_lifecycle 使用标准接口完成其职责
import os

# 装配 secrets 依赖，使 key_lifecycle 使用标准接口完成其职责
import secrets

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import (
    ISSUANCE_RULE_VERSION,
    ZERO,
    AccessKeyTerminalReason,
    GovernanceError,
    GovernancePrincipal,
    QuotaTransactionActorType,
    QuotaTransactionEventCode,
    as_utc,
    canonical_json,
    db_time,
    utc_now,
)

# 复用共享边界 app.domains.governance.ledger，避免在本模块复制其规则
from app.domains.governance.ledger import QuotaLedgerService

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import (
    AccessKey,
    AccessKeyIssuance,
    Project,
    QuotaAccount,
    QuotaCycle,
    QuotaCyclePolicy,
)

# 复用共享边界 app.domains.governance.repository，避免在本模块复制其规则
from app.domains.governance.repository import SqlAlchemyGovernanceRepository

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User as PlatformUser


# 准备 _KEY_PREFIX，作为当前流程的中间状态或输出数据。
_KEY_PREFIX = "bt2_"
# 调用 frozenset 获取 _ALLOWED_CLIENT_TYPES，供后续业务分支继续处理。
_ALLOWED_CLIENT_TYPES = frozenset({"openai_chat", "anthropic_messages", "openai_responses"})
# 调用 frozenset 获取 _KEY_OWNER_ROLES，供后续业务分支继续处理。
_KEY_OWNER_ROLES = frozenset({"employee", "department_admin"})


# 只有确认存在未决尝试后的排空结果可在 API 边界保留 revoking 状态。
class AccessKeyRevocationDraining(GovernanceError):
    """Signal that revoking must be persisted while unresolved attempts remain."""

    def __init__(self) -> None:
        """Keep the existing retryable conflict contract for a successful drain start."""
        # Only this lifecycle outcome permits the revoke API to commit instead of roll back.
        super().__init__(
            "access_key_revocation_draining",
            "The key now blocks new requests. Retry revocation after unresolved usage settles.",
            status_code=409,
            retryable=True,
        )


# 密钥材料管理与排空事务结果分离，避免其他治理异常获得提交语义。
class GovernanceKeyring:
    """HMAC keyring compatible with request authentication without stored secrets."""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, keys: dict[str, bytes], *, active_key_id: str) -> None:
        # 所有 pepper 必须达到最小强度，且活动版本必须存在，避免生成不可校验的 Key。
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 根据 not keys or active_key_id not in keys or any((len(value) < 32 for value in keys.v… 选择对应业务分支。
        if not keys or active_key_id not in keys or any(len(value) < 32 for value in keys.values()):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("access-key pepper keyring is incomplete")
        # 准备 self.keys，作为当前流程的中间状态或输出数据。
        self.keys = {str(key): bytes(value) for key, value in keys.items()}
        # 准备 self.active_key_id，作为当前流程的中间状态或输出数据。
        self.active_key_id = active_key_id

    # 业务意图：Load configured peppers; debug may derive an ephemeral development key.
    @classmethod
    def from_environment(cls) -> GovernanceKeyring:
        """Load configured peppers; debug may derive an ephemeral development key."""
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
        # DEBUG 环境没有显式配置时仅允许使用由应用密钥派生的临时 pepper。
        if not raw and getattr(settings, "DEBUG", False):
            # 调用 digest 获取 material，供后续业务分支继续处理。
            material = hashlib.sha256(str(settings.SECRET_KEY).encode()).digest()
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return cls({"debug-derived": material}, active_key_id="debug-derived")
        # 根据 not raw or not active 选择对应业务分支。
        if not raw or not active:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_keyring_unavailable",
                "access-key pepper keyring is not configured",
                status_code=503,
            )
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 配置值支持 base64 字符串，解码失败统一转成不可用配置错误。
            data = json.loads(raw)
            # 根据 not isinstance(data, dict) 选择对应业务分支。
            if not isinstance(data, dict):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("access-key pepper keyring must be an object")
            # 准备 keys，作为当前流程的中间状态或输出数据。
            keys: dict[str, bytes] = {}
            # 遍历 data.items()，逐项执行当前集合的处理逻辑。
            for key, value in data.items():
                # 准备 encoded，作为当前流程的中间状态或输出数据。
                encoded = value[7:] if isinstance(value, str) and value.startswith("base64:") else value
                # 每个版本都必须是字符串，避免隐式转换掩盖错误的密钥配置。
                if not isinstance(encoded, str):
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise ValueError("access-key pepper must be a base64 string")
                # 调用 b64decode 获取 keys[str(key)]，供后续业务分支继续处理。
                keys[str(key)] = base64.b64decode(encoded, validate=True)
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return cls(keys, active_key_id=active)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_keyring_invalid",
                "access-key pepper keyring is invalid",
                status_code=503,
            ) from exc

    # 业务意图：Return a non-reversible HMAC digest with the selected pepper.
    def digest(self, raw_key: str, *, key_id: str | None = None) -> bytes:
        """Return a non-reversible HMAC digest with the selected pepper."""
        # 准备 selected，作为当前流程的中间状态或输出数据。
        selected = key_id or self.active_key_id
        # 调用 get 获取 material，供后续业务分支继续处理。
        material = self.keys.get(selected)
        # 旧 Key 校验可指定历史 pepper；未命中时拒绝继续认证。
        if material is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_pepper_unavailable",
                "access-key pepper is unavailable",
                status_code=503,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return hmac.digest(material, raw_key.encode("utf-8"), "sha256")

    # 业务意图：Generate one plaintext key and the database-safe digest bundle.
    def generate(self) -> tuple[str, str, bytes, str]:
        """Generate one plaintext key and the database-safe digest bundle."""
        # 准备 raw，作为当前流程的中间状态或输出数据。
        raw = _KEY_PREFIX + secrets.token_urlsafe(32)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return raw, raw[:16], self.digest(raw), self.active_key_id


# 业务意图：Authorize, claim, rotate, drain, and refund quota-backed access keys.
class AccessKeyLifecycleService:
    """Authorize, claim, rotate, drain, and refund quota-backed access keys."""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(
        self,
        repository: SqlAlchemyGovernanceRepository,
        *,
        keyring: GovernanceKeyring | None = None,
    ) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.repository，作为当前流程的中间状态或输出数据。
        self.repository = repository
        # 调用 QuotaLedgerService 获取 self.ledger，供后续业务分支继续处理。
        self.ledger = QuotaLedgerService(repository)
        # 准备 self.keyring，作为当前流程的中间状态或输出数据。
        self.keyring = keyring or GovernanceKeyring.from_environment()

    # 业务意图：Create one pending Key, child quota account, and ledger allocation.
    async def issue(
        self,
        *,
        principal: GovernancePrincipal,
        owner_user_id: int,
        name: str,
        scope_type: str,
        department_id: int | None,
        project_id: int | None,
        project_department_allocation_id: int | None,
        source_quota_account_id: int,
        allocated_quota_eq,
        allowed_client_types: list[str],
        request_policy: dict | None,
        claim_expires_at: datetime | None,
        expires_at: datetime | None,
        idempotency_key: str,
    ) -> AccessKeyIssuance:
        """Create one pending Key, child quota account, and ledger allocation."""
        # 先规范化所有外部输入，再获取锁，保证后续幂等比较使用同一表示。
        amount = self._positive_amount(allocated_quota_eq)
        # 准备 name，作为当前流程的中间状态或输出数据。
        name = name.strip() if isinstance(name, str) else ""
        # 根据 not name or len(name) > 128 选择对应业务分支。
        if not name or len(name) > 128:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_name_invalid",
                "access-key name is invalid",
                status_code=400,
            )
        # 调用 _require_issuer 完成当前阶段的外部交互或状态处理。
        self._require_issuer(principal)
        # 调用 _validate_scope_shape 完成当前阶段的外部交互或状态处理。
        self._validate_scope_shape(
            scope_type,
            department_id,
            project_id,
            project_department_allocation_id,
        )
        # 根据 as_utc(claim_expires_at) <= utc_now() 选择对应业务分支。
        normalized_client_types = self._client_types(allowed_client_types)
        # 根据 request_policy is not None and (not isinstance(request_policy, dict)) 选择对应业务分支。
        if request_policy is not None and not isinstance(request_policy, dict):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_request_policy_invalid",
                "access-key request policy must be an object",
                status_code=400,
            )
        # 根据 not isinstance(owner_user_id, int) or isinstance(owner_user_id, bool) or owner_us… 选择对应业务分支。
        if not isinstance(owner_user_id, int) or isinstance(owner_user_id, bool) or owner_user_id <= 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "owner_user_id_required",
                "owner_user_id is required",
                status_code=400,
            )

        # 调用 account 获取 source，供后续业务分支继续处理。
        source = await self.repository.account(
            principal.enterprise_id,
            source_quota_account_id,
            lock=True,
        )
        # 资金来源必须在租户内锁定，防止校验通过后余额被并发转移。
        if source is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "quota_account_not_found",
                "source quota account was not found",
                status_code=404,
            )
        # 调用 _validate_scope 获取 target_department_id，供后续业务分支继续处理。
        target_department_id = await self._validate_scope(
            enterprise_id=principal.enterprise_id,
            scope_type=scope_type,
            department_id=department_id,
            project_id=project_id,
            project_department_allocation_id=project_department_allocation_id,
            source=source,
            issuer=principal,
        )
        # 调用 _owner 获取 owner，供后续业务分支继续处理。
        owner = await self._owner(principal.enterprise_id, owner_user_id, lock=True)
        # Key 所属部门必须与作用域解析出的有效部门一致。
        if owner.department_id != target_department_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_owner_scope_forbidden",
                "access-key owner is outside the authorized department scope",
                status_code=403,
            )

        # 调用 _issuance_transaction_key 获取 transaction_key，供后续业务分支继续处理。
        transaction_key = self.issuance_transaction_key(idempotency_key)
        # 调用 transaction_by_key 获取 existing_transaction，供后续业务分支继续处理。
        existing_transaction = await self.repository.transaction_by_key(
            principal.enterprise_id,
            transaction_key,
            lock=True,
        )
        # 已有分配交易表示重试：只校验 payload 是否一致，不重复创建额度事实。
        if existing_transaction is not None:
            # 调用 issuance_by_allocation_transaction 获取 issuance，供后续业务分支继续处理。
            issuance = await self.repository.issuance_by_allocation_transaction(
                principal.enterprise_id,
                existing_transaction.id,
            )
            # 根据 issuance is None 选择对应业务分支。
            if issuance is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError(
                    "access_key_issuance_conflict",
                    "issuance transaction exists without its issuance record",
                )
            # 调用 _validate_idempotent_issue 完成当前阶段的外部交互或状态处理。
            await self._validate_idempotent_issue(
                issuance=issuance,
                principal=principal,
                owner_user_id=owner_user_id,
                name=name,
                scope_type=scope_type,
                department_id=department_id,
                project_id=project_id,
                project_department_allocation_id=project_department_allocation_id,
                source_quota_account_id=source.id,
                allocated_quota_eq=amount,
                allowed_client_types=normalized_client_types,
                request_policy=request_policy,
                claim_expires_at=claim_expires_at,
                expires_at=expires_at,
            )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return issuance

        # pending_claim 阶段不保存明文，只有 claim/rotate 才在响应中生成一次。
        issued_at = as_utc(await self.repository.database_time())
        if claim_expires_at is None:
            claim_expires_at = issued_at + timedelta(hours=24)
        if as_utc(claim_expires_at) <= issued_at:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "claim_expiry_invalid",
                "claim expiry must be in the future",
                status_code=400,
            )
        # 根据 expires_at is not None and as_utc(expires_at) <= as_utc(claim_expires_at) 选择对应业务分支。
        if expires_at is not None and as_utc(expires_at) <= as_utc(claim_expires_at):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_expiry_invalid",
                "key expiry must be after claim expiry",
                status_code=400,
            )
        # 调用 _client_types 获取 normalized_client_types，供后续业务分支继续处理。
        key = AccessKey(
            enterprise_id=principal.enterprise_id,
            owner_user_id=owner_user_id,
            issuer_user_id=principal.user_id,
            name=name,
            key_prefix=None,
            key_hash=None,
            hash_version=None,
            pepper_key_id=None,
            scope_type=scope_type,
            department_id=department_id,
            project_id=project_id,
            project_department_allocation_id=project_department_allocation_id,
            allowed_client_types=normalized_client_types,
            request_policy=request_policy,
            status="pending_claim",
            expires_at=db_time(expires_at) if expires_at is not None else None,
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        self.repository.add(key)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await self.repository.flush()
        # Key 子账户先建立零值投影，随后由 allocation 交易写入可用额度。
        key_account = QuotaAccount(
            enterprise_id=principal.enterprise_id,
            code=f"access-key-{key.id}",
            name=f"{name[:121]} QUOTA-EQ",
            scope_type="access_key",
            subject_key=f"access_key:{key.id}",
            parent_quota_account_id=source.id,
            access_key_id=key.id,
            warning_threshold_ratio="0.800000",
            status="active",
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        self.repository.add(key_account)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await self.repository.flush()
        # 调用 projection 完成当前阶段的外部交互或状态处理。
        await self.repository.projection(
            principal.enterprise_id,
            key_account.id,
            create=True,
        )
        # 分配交易把额度从来源账户转入 Key 子账户，并成为签发审计的父事实。
        # The issuance already funds this period. Its policy is immutable and never due for renewal.
        policy = QuotaCyclePolicy(
            enterprise_id=principal.enterprise_id,
            quota_account_id=key_account.id,
            funding_quota_account_id=source.id,
            period_type="daily",
            timezone="UTC",
            calendar_rule_version=ISSUANCE_RULE_VERSION,
            allocation_quota_eq=ZERO,
            enabled=False,
            queue_enabled=False,
            next_cycle_at=None,
        )
        self.repository.add(policy)
        await self.repository.flush()
        initial = QuotaCycle(
            enterprise_id=principal.enterprise_id,
            policy_id=policy.id,
            quota_account_id=key_account.id,
            cycle_key=f"issuance:{key.id}",
            period_start=db_time(issued_at),
            period_end=db_time(expires_at or datetime(9999, 12, 30, tzinfo=UTC)),
            credited_quota_eq=amount,
            expired_quota_eq=ZERO,
            status="active",
            started_at=db_time(issued_at),
            reservation_liability_quota_eq=ZERO,
            released_after_close_quota_eq=ZERO,
            late_settled_quota_eq=ZERO,
        )
        self.repository.add(initial)
        await self.repository.flush()
        transaction = await self.ledger.post_transaction(
            enterprise_id=principal.enterprise_id,
            transaction_type="allocation",
            quota_cycle_id=initial.id,
            provider_cap_base_included=True,
            quota_eq_amount=amount,
            idempotency_key=transaction_key,
            source_quota_account_id=source.id,
            target_quota_account_id=key_account.id,
            operator_user_id=principal.user_id,
            event_code=QuotaTransactionEventCode.ACCESS_KEY_ISSUANCE,
            actor_type=QuotaTransactionActorType.USER,
        )
        # 调用 AccessKeyIssuance 获取 issuance，供后续业务分支继续处理。
        issuance = AccessKeyIssuance(
            enterprise_id=principal.enterprise_id,
            access_key_id=key.id,
            owner_user_id=owner_user_id,
            authorized_by_user_id=principal.user_id,
            source_quota_account_id=source.id,
            key_quota_account_id=key_account.id,
            allocated_quota_eq=amount,
            allocation_transaction_id=transaction.id,
            claim_expires_at=db_time(claim_expires_at),
            created_at=db_time(issued_at),
            status="pending",
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        self.repository.add(issuance)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await self.repository.flush()
        # 仅返回持久化后的签发记录，明文仍留到 owner claim 阶段。
        return issuance

    # 业务意图：Activate an owner's pending Key and return plaintext exactly once.
    async def validate_department_top_up(
        self,
        principal: GovernancePrincipal,
        source_id: int,
        target_id: int,
    ) -> None:
        """A department head may only fund a currently valid Key from its original parent."""
        self._require_issuer(principal)
        tenant = principal.enterprise_id
        if principal.role != "department_admin" or not principal.user_id:
            raise GovernanceError(
                "department_scope_forbidden", "only a department head can fund this key", status_code=403
            )
        manager = await self.repository.user(tenant, principal.user_id, lock=True)
        if (
            manager is None
            or not manager.is_active
            or manager.role != principal.role
            or manager.department_id != principal.department_id
        ):
            raise GovernanceError("department_scope_forbidden", "department assignment has changed", status_code=403)
        accounts = {a.id: a for a in await self.repository.accounts(tenant, (source_id, target_id), lock=True)}
        source, wallet = accounts.get(source_id), accounts.get(target_id)
        if (
            source is None
            or wallet is None
            or wallet.scope_type != "access_key"
            or not wallet.access_key_id
            or wallet.parent_quota_account_id != source.id
            or wallet.status != "active"
        ):
            raise GovernanceError("access_key_source_forbidden", "key account does not match source", status_code=403)
        key = await self.repository.key(tenant, wallet.access_key_id, lock=True)
        if (
            key is None
            or key.status != "active"
            or (key.expires_at is not None and as_utc(key.expires_at) <= utc_now())
        ):
            raise GovernanceError("access_key_scope_unavailable", "key is not active", status_code=409)
        department = await self._validate_scope(
            enterprise_id=tenant,
            scope_type=key.scope_type,
            department_id=key.department_id,
            project_id=key.project_id,
            project_department_allocation_id=key.project_department_allocation_id,
            source=source,
            issuer=principal,
        )
        employee = await self._owner(tenant, key.owner_user_id, lock=True)
        if employee.department_id != department:
            raise GovernanceError("access_key_owner_scope_forbidden", "key owner changed departments", status_code=403)

    async def claim(
        self,
        *,
        principal: GovernancePrincipal,
        issuance_id: int,
    ) -> tuple[AccessKeyIssuance, AccessKey, str]:
        """Activate an owner's pending Key and return plaintext exactly once."""
        # 调用 issuance 获取 issuance，供后续业务分支继续处理。
        issuance = await self.repository.issuance(
            principal.enterprise_id,
            issuance_id,
            lock=True,
        )
        # 先锁签发记录再锁关联 Key，确保同一签发流程不会被并发认领。
        if issuance is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_issuance_not_found",
                "access-key issuance was not found",
                status_code=404,
            )
        # 调用 key 获取 key，供后续业务分支继续处理。
        key = await self.repository.key(
            principal.enterprise_id,
            issuance.access_key_id,
            lock=True,
        )
        # 根据 key is None 选择对应业务分支。
        if key is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_issuance_conflict",
                "access-key issuance exists without its key",
            )
        # 认领同时校验租户、记录 owner 和当前身份，避免泄露或越权领取。
        if (
            issuance.enterprise_id != principal.enterprise_id
            or principal.user_id is None
            or issuance.owner_user_id != principal.user_id
            or key.owner_user_id != principal.user_id
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_claim_forbidden",
                "only the access-key owner can claim this key",
                status_code=403,
            )
        # 根据 issuance.status != 'pending' or key.status != 'pending_claim' 选择对应业务分支。
        if issuance.status != "pending" or key.status != "pending_claim":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_already_claimed",
                "access-key issuance is no longer claimable",
                status_code=409,
            )
        # A failed claim is read-only. The expiry worker performs any later refund.
        # 过期认领不在请求内退款，由统一 worker 负责回收已分配额度。
        if as_utc(issuance.claim_expires_at) <= utc_now():
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_claim_expired",
                "access-key claim authorization has expired",
                status_code=409,
            )
        # 调用 _validate_caller 完成当前阶段的外部交互或状态处理。
        await self._validate_caller(
            principal,
            key,
            forbidden_code="access_key_claim_forbidden",
        )

        # 调用 generate 获取 (raw_key, prefix, digest, pepper_id)，供后续业务分支继续处理。
        raw_key, prefix, digest, pepper_id = self.keyring.generate()
        # 数据库存储前只写摘要和版本；明文只随本次成功认领返回。
        key.key_prefix = prefix
        # 准备 key.key_hash，作为当前流程的中间状态或输出数据。
        key.key_hash = digest
        # 准备 key.hash_version，作为当前流程的中间状态或输出数据。
        key.hash_version = 1
        # 准备 key.pepper_key_id，作为当前流程的中间状态或输出数据。
        key.pepper_key_id = pepper_id
        # 准备 key.status，作为当前流程的中间状态或输出数据。
        key.status = "active"
        # 调用 db_time 获取 key.claimed_at，供后续业务分支继续处理。
        key.claimed_at = db_time(utc_now())
        # 准备 issuance.status，作为当前流程的中间状态或输出数据。
        issuance.status = "claimed"
        # 准备 issuance.claimed_by_user_id，作为当前流程的中间状态或输出数据。
        issuance.claimed_by_user_id = principal.user_id
        # 准备 issuance.claimed_at，作为当前流程的中间状态或输出数据。
        issuance.claimed_at = key.claimed_at
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return issuance, key, raw_key

    # 业务意图：Replace the digest of an owned active/disabled Key and return plaintext once.
    async def rotate(
        self,
        *,
        principal: GovernancePrincipal,
        key_id: int,
    ) -> tuple[AccessKey, str]:
        """Replace the digest of an owned active/disabled Key and return plaintext once."""
        # 调用 key 获取 key，供后续业务分支继续处理。
        key = await self.repository.key(principal.enterprise_id, key_id, lock=True)
        # 根据 key is None 选择对应业务分支。
        if key is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_not_found",
                "access key was not found",
                status_code=404,
            )
        # 根据 key.owner_user_id != principal.user_id 选择对应业务分支。
        if key.owner_user_id != principal.user_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_rotate_forbidden",
                "only the key owner can rotate this key",
                status_code=403,
            )
        # active/disabled 都允许轮换，其他终态不可重新生成凭证。
        if key.status not in {"active", "disabled"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_state_conflict",
                "only active or disabled keys can rotate",
            )
        # 调用 _validate_caller 完成当前阶段的外部交互或状态处理。
        await self._validate_caller(
            principal,
            key,
            forbidden_code="access_key_rotate_forbidden",
        )
        # 调用 generate 获取 (raw_key, prefix, digest, pepper_id)，供后续业务分支继续处理。
        raw_key, prefix, digest, pepper_id = self.keyring.generate()
        # 增加 hash 版本并更新 pepper，旧明文从数据库模型中不可恢复。
        key.key_prefix = prefix
        # 准备 key.key_hash，作为当前流程的中间状态或输出数据。
        key.key_hash = digest
        # 准备 key.hash_version，作为当前流程的中间状态或输出数据。
        key.hash_version = int(key.hash_version or 0) + 1
        # 准备 key.pepper_key_id，作为当前流程的中间状态或输出数据。
        key.pepper_key_id = pepper_id
        # 调用 db_time 获取 key.last_rotated_at，供后续业务分支继续处理。
        key.last_rotated_at = db_time(utc_now())
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return key, raw_key

    # 业务意图：Cancel an unclaimed authorization and refund its available quota once.
    async def cancel_pending(
        self,
        *,
        principal: GovernancePrincipal,
        issuance_id: int,
        reason: str,
    ) -> AccessKeyIssuance:
        """Cancel an unclaimed authorization and refund its available quota once."""
        # 调用 issuance 获取 issuance，供后续业务分支继续处理。
        issuance = await self.repository.issuance(
            principal.enterprise_id,
            issuance_id,
            lock=True,
        )
        # 根据 issuance is None 选择对应业务分支。
        if issuance is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_issuance_not_found",
                "access-key issuance was not found",
                status_code=404,
            )
        # 调用 key 获取 key，供后续业务分支继续处理。
        key = await self.repository.key(
            principal.enterprise_id,
            issuance.access_key_id,
            lock=True,
        )
        # 根据 key is None 选择对应业务分支。
        if key is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_issuance_conflict",
                "access-key issuance exists without its key",
            )
        # 调用 _require_key_manager 完成当前阶段的外部交互或状态处理。
        await self._require_key_manager(principal, key)
        # 已经取消或过期的 pending 记录是幂等终点，直接复用原状态。
        if issuance.status in {"cancelled", "expired"}:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return issuance
        # 根据 issuance.status != 'pending' 选择对应业务分支。
        if issuance.status != "pending":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_issuance_state_conflict",
                "claimed issuance cannot be cancelled",
            )
        # 先归还可用额度，再把签发记录置为取消，保证审计事实先于状态终结。
        await self._return_key_account(
            issuance,
            reason=reason,
            operator_user_id=principal.user_id,
            refund_idempotency_key=(f"access-key-cancel:{principal.enterprise_id}:{issuance.id}"),
        )
        # 准备 issuance.status，作为当前流程的中间状态或输出数据。
        issuance.status = "cancelled"
        # 调用 db_time 获取 issuance.cancelled_at，供后续业务分支继续处理。
        issuance.cancelled_at = db_time(utc_now())
        # 准备 issuance.cancel_reason，作为当前流程的中间状态或输出数据。
        issuance.cancel_reason = reason
        # 准备 issuance.terminal_operator_user_id，作为当前流程的中间状态或输出数据。
        issuance.terminal_operator_user_id = principal.user_id
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return issuance

    # 业务意图：Drain a Key, refund its remaining available quota, and terminate it.
    async def revoke(
        self,
        *,
        principal: GovernancePrincipal,
        key_id: int,
        reason: str,
        terminal_status: str = "revoked",
        refund_idempotency_key: str | None = None,
        closing_project: Project | None = None,
    ) -> AccessKey:
        """Drain a Key, refund its remaining available quota, and terminate it."""
        # worker 复用此入口时也只能写入两个明确的终态。
        if terminal_status not in {"revoked", "expired"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_terminal_status_invalid",
                "access-key terminal status is invalid",
            )
        # 调用 key 获取 key，供后续业务分支继续处理。
        key = await self.repository.key(principal.enterprise_id, key_id, lock=True)
        # 根据 key is None 选择对应业务分支。
        if key is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_not_found",
                "access key was not found",
                status_code=404,
            )
        # 仅受信任的系统离职回收可没有操作员；交互撤销仍要求真实用户及原有管理权限。
        if closing_project is not None:
            # This argument is the locked project supplied by close_project, never a client-provided reason.
            if not (
                reason == AccessKeyTerminalReason.PROJECT_CLOSE.value
                and terminal_status == "revoked"
                and closing_project.lifecycle == "closing"
                and closing_project.enterprise_id == principal.enterprise_id
                and key.scope_type == "project"
                and key.project_id == closing_project.id
                and principal.user_id is not None
                and (
                    principal.is_enterprise_operator
                    or (principal.role == "project_manager" and closing_project.project_manager_id == principal.user_id)
                )
            ):
                raise GovernanceError(
                    "project_manager_scope_forbidden", "key is not in the closing project", status_code=403
                )
        elif not (
            principal.is_system
            and reason == AccessKeyTerminalReason.EXTERNAL_OFFBOARD.value
            and terminal_status == "revoked"
        ):
            # 等待 self._require_key_manager 完成 revoke 此阶段的边界操作
            await self._require_key_manager(principal, key)
        # 调用 key_issuance 获取 issuance，供后续业务分支继续处理。
        issuance = await self.repository.key_issuance(
            principal.enterprise_id,
            key_id,
            lock=True,
        )
        # 已终止的 revoked 请求可直接幂等返回；pending_claim 走取消退款路径。
        if key.status == "revoked" and terminal_status == "revoked":
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return key
        # 根据 key.status == 'pending_claim' 选择对应业务分支。
        if key.status == "pending_claim":
            # An unclaimed placeholder has no credential material and must remain pending_claim.
            # The issuance is the authority for its terminal state and refund evidence.
            if issuance is not None and issuance.status in {"cancelled", "expired"}:
                return key
            if issuance is None or issuance.status != "pending":
                raise GovernanceError("access_key_issuance_state_conflict", "inconsistent pending issuance")
            # 调用 _return_key_account 完成当前阶段的外部交互或状态处理。
            await self._return_key_account(
                issuance,
                reason=reason,
                operator_user_id=principal.user_id,
                refund_idempotency_key=refund_idempotency_key,
            )
            # 准备 issuance.status，作为当前流程的中间状态或输出数据。
            issuance.status = "cancelled"
            # 调用 db_time 获取 issuance.cancelled_at，供后续业务分支继续处理。
            issuance.cancelled_at = db_time(utc_now())
            # 准备 issuance.cancel_reason，作为当前流程的中间状态或输出数据。
            issuance.cancel_reason = reason
            # 准备 issuance.terminal_operator_user_id，作为当前流程的中间状态或输出数据。
            issuance.terminal_operator_user_id = principal.user_id
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return key

        # 准备 key.status，作为当前流程的中间状态或输出数据。
        key.status = "revoking"
        # 先标记 draining，再检查未知尝试，阻止新的生命周期操作绕过排空。
        active_attempts = await self.repository.active_attempts_for_key(
            principal.enterprise_id,
            key.id,
        )
        # 根据 active_attempts 选择对应业务分支。
        if active_attempts:
            # 显式终止当前流程并向上层传递可识别的错误。
            # 排空不是失败回滚：调用边界必须持久化 revoking，保留未决账务供结算。
            raise AccessKeyRevocationDraining()
        # 根据 issuance is None 选择对应业务分支。
        if issuance is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_issuance_missing",
                "access-key issuance audit row is missing",
            )
        # 调用 _return_key_account 完成当前阶段的外部交互或状态处理。
        await self._return_key_account(
            issuance,
            reason=reason,
            operator_user_id=principal.user_id,
            refund_idempotency_key=refund_idempotency_key,
        )
        # 所有活动尝试已排空且额度已回收后，才写入 revoked/expired 终态。
        key.status = terminal_status
        # 准备 key.revocation_reason，作为当前流程的中间状态或输出数据。
        key.revocation_reason = reason
        # 根据 terminal_status == 'expired' 选择对应业务分支。
        if terminal_status == "expired":
            # 调用 db_time 获取 key.expired_at，供后续业务分支继续处理。
            key.expired_at = db_time(utc_now())
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 db_time 获取 key.revoked_at，供后续业务分支继续处理。
            key.revoked_at = db_time(utc_now())
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return key

    # 业务意图：Refund available quota to the immutable issuance source exactly once.
    async def _return_key_account(
        self,
        issuance: AccessKeyIssuance,
        *,
        reason: str,
        operator_user_id: int | None,
        refund_idempotency_key: str | None = None,
    ) -> None:
        """Refund available quota to the immutable issuance source exactly once."""
        # 调用 account 获取 key_account，供后续业务分支继续处理。
        key_account = await self.repository.account(
            issuance.enterprise_id,
            issuance.key_quota_account_id,
            lock=True,
        )
        # 调用 account 获取 source，供后续业务分支继续处理。
        source = await self.repository.account(
            issuance.enterprise_id,
            issuance.source_quota_account_id,
            lock=True,
        )
        # 同时锁住 Key 账户与原来源账户，保证退款转账不会与其他账务交错。
        if key_account is None or source is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_quota_account_missing",
                "access-key quota account is missing",
            )
        # 调用 projection 获取 projection，供后续业务分支继续处理。
        projection = await self.repository.projection(
            issuance.enterprise_id,
            key_account.id,
            lock=True,
            create=True,
        )
        # 根据 projection is None 选择对应业务分支。
        if projection is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_quota_projection_missing",
                "access-key quota projection is missing",
            )
        # 仍有冻结责任时不能关闭账户；必须先完成供应商结算或释放。
        if projection.reserved_quota_eq > ZERO:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_liability_unresolved",
                "positive key reservations must settle before refund",
                status_code=409,
            )
        # 根据 issuance.return_transaction_id is not None 选择对应业务分支。
        cycle = await self.repository.active_cycle(issuance.enterprise_id, key_account.id, lock=True)
        if cycle is not None:
            cycle.status = "closed"
            cycle.completed_at = db_time(utc_now())
        if issuance.return_transaction_id is not None:
            key_account.status = "closed"
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 调用 max 获取 amount，供后续业务分支继续处理。
        amount = max(projection.available_quota_eq, ZERO)
        # 只有正的可用余额需要生成 reclaim 交易；零余额直接关闭账户。
        if amount > ZERO:
            # 调用 post_transaction 获取 transaction，供后续业务分支继续处理。
            transaction = await self.ledger.post_transaction(
                enterprise_id=issuance.enterprise_id,
                transaction_type="reclaim",
                quota_eq_amount=amount,
                idempotency_key=(refund_idempotency_key or f"access-key-return:{issuance.enterprise_id}:{issuance.id}"),
                source_quota_account_id=key_account.id,
                target_quota_account_id=source.id,
                operator_user_id=operator_user_id,
                event_code=QuotaTransactionEventCode.ACCESS_KEY_RETURN,
                actor_type=(
                    QuotaTransactionActorType.USER if operator_user_id is not None else QuotaTransactionActorType.WORKER
                ),
            )
            # 准备 issuance.return_transaction_id，作为当前流程的中间状态或输出数据。
            issuance.return_transaction_id = transaction.id
        # 退款完成后关闭子账户，后续请求只能看到终止状态。
        key_account.status = "closed"

    # 业务意图：Refund expired pending authorizations from the background worker.
    async def expire_pending_issuances(
        self,
        *,
        now: datetime | None = None,
        batch_size: int = 100,
    ) -> int:
        """Refund expired pending authorizations from the background worker."""
        # 调用 db_time 获取 current，供后续业务分支继续处理。
        current = db_time(now or utc_now())
        # 调用 pending_issuances_due 获取 rows，供后续业务分支继续处理。
        rows = await self.repository.pending_issuances_due(current, batch_size)
        # 准备 processed，作为当前流程的中间状态或输出数据。
        processed = 0
        # 每条记录重新锁定关联 Key，并允许并发 worker 跳过已处理记录。
        for issuance in rows:
            # 调用 key 获取 key，供后续业务分支继续处理。
            key = await self.repository.key(
                issuance.enterprise_id,
                issuance.access_key_id,
                lock=True,
            )
            # 根据 key is None or issuance.status != 'pending' 选择对应业务分支。
            if key is None or issuance.status != "pending":
                # 记录已被其他流程终结时不重复退款，也不计入本批结果。
                continue
            # 调用 _return_key_account 完成当前阶段的外部交互或状态处理。
            await self._return_key_account(
                issuance,
                reason=AccessKeyTerminalReason.CLAIM_EXPIRED.value,
                operator_user_id=None,
                refund_idempotency_key=(f"access-key-expire:{issuance.enterprise_id}:{issuance.id}"),
            )
            # 准备 issuance.status，作为当前流程的中间状态或输出数据。
            issuance.status = "expired"
            # 准备 issuance.expired_at，作为当前流程的中间状态或输出数据。
            issuance.expired_at = current
            # 准备 processed，作为当前流程的中间状态或输出数据。
            processed += 1
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return processed

    # 业务意图：Enforce the smallest role set that may authorize or manage Keys.
    @staticmethod
    def _require_issuer(principal: GovernancePrincipal) -> None:
        """Enforce the smallest role set that may authorize or manage Keys."""
        # 只有平台管理员、企业 owner 和部门管理员能发起管理动作。
        if principal.role not in {"admin", "enterprise_owner", "department_admin"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "capability_forbidden",
                "user cannot manage access-key authorizations",
                status_code=403,
            )
        # 根据 principal.user_id is None 选择对应业务分支。
        if principal.user_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "issuer_identity_required",
                "access-key authorization requires a persisted user identity",
                status_code=403,
            )
        # 部门管理员的授权范围必须有可追溯的部门 ID。
        if principal.role == "department_admin" and principal.department_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "department_scope_forbidden",
                "department administrator has no department scope",
                status_code=403,
            )

    # 业务意图：校验 方法 _validate_scope_shape 使用的输入或领域约束，并在不满足时报告错误。
    @staticmethod
    def _validate_scope_shape(
        scope_type: str,
        department_id: int | None,
        project_id: int | None,
        project_department_allocation_id: int | None,
    ) -> None:
        # 作用域参数必须严格匹配 department 或 project 的互斥字段形状。
        """校验 方法 _validate_scope_shape 使用的输入或领域约束，并在不满足时报告错误。"""
        # 根据 scope_type not in {'department', 'project'} 选择对应业务分支。
        if scope_type not in {"department", "project"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_scope_invalid",
                "access-key scope must be department or project",
                status_code=400,
            )
        # 准备 department_shape，作为当前流程的中间状态或输出数据。
        department_shape = (
            scope_type == "department"
            and department_id is not None
            and project_id is None
            and project_department_allocation_id is None
        )
        # 准备 project_shape，作为当前流程的中间状态或输出数据。
        project_shape = (
            scope_type == "project"
            and department_id is None
            and project_id is not None
            and project_department_allocation_id is not None
        )
        # 统一拒绝混合或缺失 subject，避免后续查询出现模糊归属。
        if not department_shape and not project_shape:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_scope_invalid",
                "access-key scope subject is invalid",
                status_code=400,
            )

    # 业务意图：Load and validate one supported active owner in the same enterprise.
    async def _owner(
        self,
        enterprise_id: int,
        owner_user_id: int,
        *,
        lock: bool,
    ) -> PlatformUser:
        """Load and validate one supported active owner in the same enterprise."""
        # 调用 user 获取 owner，供后续业务分支继续处理。
        owner = await self.repository.user(enterprise_id, owner_user_id, lock=lock)
        # owner 查询已包含租户和软删除条件，随后再验证可用状态与角色。
        if owner is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_owner_not_found",
                "access-key owner was not found in this enterprise",
                status_code=404,
            )
        # 根据 not owner.is_active 选择对应业务分支。
        if not owner.is_active:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_owner_inactive",
                "access-key owner is inactive",
                status_code=403,
            )
        # 根据 owner.role not in _KEY_OWNER_ROLES 选择对应业务分支。
        if owner.role not in _KEY_OWNER_ROLES:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_owner_role_forbidden",
                "access-key owner role is not eligible for this scope",
                status_code=403,
            )
        # 根据 owner.department_id is None 选择对应业务分支。
        if owner.department_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_owner_scope_incomplete",
                "access-key owner has no department scope",
                status_code=403,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return owner

    # 业务意图：Validate one Key subject and return its effective department id.
    async def _validate_scope(
        self,
        *,
        enterprise_id: int,
        scope_type: str,
        department_id: int | None,
        project_id: int | None,
        project_department_allocation_id: int | None,
        source: QuotaAccount | None,
        issuer: GovernancePrincipal | None,
    ) -> int:
        """Validate one Key subject and return its effective department id."""
        # department Key 直接绑定部门；project Key 则必须通过有效分配解析部门。
        if scope_type == "department":
            # 根据 department_id is None 选择对应业务分支。
            if department_id is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError(
                    "access_key_scope_invalid",
                    "department scope is incomplete",
                    status_code=400,
                )
            # 调用 department 获取 department，供后续业务分支继续处理。
            department = await self.repository.department(
                enterprise_id,
                department_id,
                lock=True,
            )
            # 根据 department is None 选择对应业务分支。
            if department is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError(
                    "department_not_found",
                    "department was not found",
                    status_code=404,
                )
            # 根据 department.status != 'active' 选择对应业务分支。
            if department.status != "active":
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError(
                    "access_key_scope_unavailable",
                    "department scope is not active",
                    status_code=403,
                )
            # 部门管理员只能在自己的部门内发放 Key。
            if (
                issuer is not None
                and issuer.role == "department_admin"
                and (issuer.department_id != department_id or department.admin_user_id not in (None, issuer.user_id))
            ):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError(
                    "department_scope_forbidden",
                    "department admin can only manage keys for their own department",
                    status_code=403,
                )
            # 根据 source is not None 选择对应业务分支。
            if source is not None:
                # 发放阶段校验资金账户层级；claim 阶段 source=None 只重验作用域。
                await self._validate_department_source(
                    enterprise_id,
                    department_id,
                    source,
                )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return department_id

        # 根据 scope_type != 'project' or project_id is None or project_department_allocation_id… 选择对应业务分支。
        if scope_type != "project" or project_id is None or project_department_allocation_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_scope_invalid",
                "project scope is incomplete",
                status_code=400,
            )
        # 调用 project 获取 project，供后续业务分支继续处理。
        project = await self.repository.project(enterprise_id, project_id, lock=True)
        # 根据 project is None 选择对应业务分支。
        if project is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "project_not_found",
                "project was not found",
                status_code=404,
            )
        # 项目及其部门分配都必须在当前时间窗口内有效。
        now = utc_now()
        if (
            project.lifecycle != "active"
            or (project.start_at is not None and as_utc(project.start_at) > now)
            or (project.end_at is not None and as_utc(project.end_at) <= now)
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_scope_unavailable",
                "project is not active",
                status_code=403,
            )
        # 调用 allocation 获取 allocation，供后续业务分支继续处理。
        allocation = await self.repository.allocation(
            enterprise_id,
            project_department_allocation_id,
            lock=True,
        )
        # 根据 allocation is None or allocation.project_id != project_id 选择对应业务分支。
        if allocation is None or allocation.project_id != project_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "project_department_allocation_not_found",
                "project-department allocation was not found",
                status_code=404,
            )
        # 调用 utc_now 获取 current，供后续业务分支继续处理。
        current = utc_now()
        # 根据 allocation.status != 'active' or as_utc(allocation.valid_from) > current or (allo… 选择对应业务分支。
        if (
            allocation.status != "active"
            or as_utc(allocation.valid_from) > current
            or (allocation.valid_until is not None and as_utc(allocation.valid_until) <= current)
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_scope_unavailable",
                "project-department allocation is not active",
                status_code=403,
            )
        # 调用 department 获取 department，供后续业务分支继续处理。
        department = await self.repository.department(
            enterprise_id,
            allocation.department_id,
            lock=True,
        )
        # 根据 department is None or department.status != 'active' 选择对应业务分支。
        if department is None or department.status != "active":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_scope_unavailable",
                "project-department scope has no active department",
                status_code=403,
            )
        # 项目 Key 的有效部门仍限制部门管理员的操作边界。
        if issuer is not None and (
            issuer.role != "department_admin"
            or issuer.department_id != allocation.department_id
            or department.admin_user_id not in (None, issuer.user_id)
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "department_scope_forbidden",
                "project key allocation is outside the issuer department",
                status_code=403,
            )
        # 根据 source is not None 选择对应业务分支。
        if source is not None:
            # 项目资金来源必须是当前 allocation 对应的项目部门子账户。
            await self._validate_project_source(
                enterprise_id,
                project_id,
                allocation.id,
                source,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return int(allocation.department_id)

    # 业务意图：Require a canonical active department account under the root.
    async def _validate_department_source(
        self,
        enterprise_id: int,
        department_id: int,
        source: QuotaAccount,
    ) -> None:
        """Require a canonical active department account under the root."""
        # 来源账户的 scope、subject 和父账户关系共同构成部门资金边界。
        if (
            source.status != "active"
            or source.scope_type != "department"
            or source.department_id != department_id
            or source.subject_key != f"department:{department_id}"
            or source.parent_quota_account_id is None
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_source_forbidden",
                "department key must be funded by its canonical department account",
                status_code=403,
            )
        # 调用 account 获取 parent，供后续业务分支继续处理。
        parent = await self.repository.account(
            enterprise_id,
            source.parent_quota_account_id,
            lock=True,
        )
        # 父账户必须是同一企业唯一的 active root，不能借用其他层级账户。
        if (
            parent is None
            or parent.scope_type != "enterprise"
            or parent.subject_key != f"enterprise:{enterprise_id}"
            or parent.parent_quota_account_id is not None
            or parent.status != "active"
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_source_forbidden",
                "department quota account has no active enterprise root parent",
                status_code=403,
            )

    # 业务意图：Require a canonical active project-department account and project parent.
    async def _validate_project_source(
        self,
        enterprise_id: int,
        project_id: int,
        allocation_id: int,
        source: QuotaAccount,
    ) -> None:
        """Require a canonical active project-department account and project parent."""
        # 项目 Key 只能从精确 allocation 子账户扣款，防止跨项目转移额度。
        if (
            source.status != "active"
            or source.scope_type != "project_department"
            or source.project_department_allocation_id != allocation_id
            or source.subject_key != f"project_department:{allocation_id}"
            or source.parent_quota_account_id is None
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_source_forbidden",
                "project key must be funded by its project-department account",
                status_code=403,
            )
        # 调用 account 获取 parent，供后续业务分支继续处理。
        parent = await self.repository.account(
            enterprise_id,
            source.parent_quota_account_id,
            lock=True,
        )
        # 子账户父级还要匹配当前项目，单有 enterprise 条件不足以证明归属。
        if (
            parent is None
            or parent.scope_type != "project"
            or parent.project_id != project_id
            or parent.subject_key != f"project:{project_id}"
            or parent.status != "active"
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_source_forbidden",
                "project-department quota account has no matching project parent",
                status_code=403,
            )

    # 业务意图：Revalidate persisted owner identity and scope before secret release.
    async def _validate_caller(
        self,
        principal: GovernancePrincipal,
        key: AccessKey,
        *,
        forbidden_code: str,
    ) -> None:
        """Revalidate persisted owner identity and scope before secret release."""
        # 认领/轮换前重新读取 owner，防止用户角色或部门变更后沿用旧权限。
        if principal.user_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                forbidden_code,
                "access-key owner identity is required",
                status_code=403,
            )
        # 调用 _owner 获取 owner，供后续业务分支继续处理。
        owner = await self._owner(principal.enterprise_id, principal.user_id, lock=True)
        # 根据 principal.role != owner.role or principal.department_id != owner.department_id or… 选择对应业务分支。
        if (
            principal.role != owner.role
            or principal.department_id != owner.department_id
            or key.owner_user_id != owner.id
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                forbidden_code,
                "current user identity no longer matches the access-key owner",
                status_code=403,
            )
        # 调用 _validate_scope 获取 target_department_id，供后续业务分支继续处理。
        target_department_id = await self._validate_scope(
            enterprise_id=principal.enterprise_id,
            scope_type=key.scope_type,
            department_id=key.department_id,
            project_id=key.project_id,
            project_department_allocation_id=key.project_department_allocation_id,
            source=None,
            issuer=None,
        )
        # 根据 owner.department_id != target_department_id 选择对应业务分支。
        if owner.department_id != target_department_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_owner_scope_forbidden",
                "access-key owner is outside the current Key scope",
                status_code=403,
            )

    # 业务意图：Authorize cancellation/revocation without expanding project privileges.
    async def _require_key_manager(
        self,
        principal: GovernancePrincipal,
        key: AccessKey,
    ) -> None:
        """Authorize cancellation/revocation without expanding project privileges."""
        # 调用 _require_issuer 完成当前阶段的外部交互或状态处理。
        self._require_issuer(principal)
        # 根据 principal.role in {'admin', 'enterprise_owner'} 选择对应业务分支。
        if principal.role in {"admin", "enterprise_owner"}:
            # 企业级管理员可管理本企业任意 Key。
            return
        # 根据 key.scope_type == 'department' and key.department_id == principal.department_id 选择对应业务分支。
        if key.scope_type == "department" and key.department_id == principal.department_id:
            # 部门管理员只可管理本部门直接作用域的 Key。
            return
        # 根据 key.scope_type == 'project' and key.project_department_allocation_id is not None 选择对应业务分支。
        if key.scope_type == "project" and key.project_department_allocation_id is not None:
            # 调用 allocation 获取 allocation，供后续业务分支继续处理。
            allocation = await self.repository.allocation(
                principal.enterprise_id,
                key.project_department_allocation_id,
                lock=True,
            )
            # 根据 allocation is not None and allocation.department_id == principal.department_id 选择对应业务分支。
            if allocation is not None and allocation.department_id == principal.department_id:
                # 项目 Key 按其当前 allocation 的部门归属授权。
                return
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError(
            "department_scope_forbidden",
            "key is outside the issuer department",
            status_code=403,
        )

    # 业务意图：Reject reuse of an issuance idempotency key with a changed payload.
    async def _validate_idempotent_issue(
        self,
        *,
        issuance: AccessKeyIssuance,
        principal: GovernancePrincipal,
        owner_user_id: int,
        name: str,
        scope_type: str,
        department_id: int | None,
        project_id: int | None,
        project_department_allocation_id: int | None,
        source_quota_account_id: int,
        allocated_quota_eq: object,
        allowed_client_types: list[str],
        request_policy: dict | None,
        claim_expires_at: datetime | None,
        expires_at: datetime | None,
    ) -> None:
        """Reject reuse of an issuance idempotency key with a changed payload."""
        # 调用 key 获取 key，供后续业务分支继续处理。
        key = await self.repository.key(
            principal.enterprise_id,
            issuance.access_key_id,
            lock=True,
        )
        # 调用 bool 获取 same_expiry，供后续业务分支继续处理。
        same_expiry = bool(
            key is not None
            and (
                (key.expires_at is None and expires_at is None)
                or (
                    key.expires_at is not None
                    and expires_at is not None
                    and as_utc(key.expires_at) == as_utc(expires_at)
                )
            )
        )
        # 重新提交同一幂等键时，签发记录和 Key 的全部业务字段都必须一致。
        matches = bool(
            key is not None
            and issuance.owner_user_id == owner_user_id
            and issuance.authorized_by_user_id == principal.user_id
            and issuance.source_quota_account_id == source_quota_account_id
            and issuance.allocated_quota_eq == allocated_quota_eq
            and key.owner_user_id == owner_user_id
            and key.name == name
            and key.scope_type == scope_type
            and key.department_id == department_id
            and key.project_id == project_id
            and key.project_department_allocation_id == project_department_allocation_id
            and list(key.allowed_client_types or []) == allowed_client_types
            and canonical_json(key.request_policy) == canonical_json(request_policy)
            and as_utc(issuance.claim_expires_at)
            == (
                as_utc(claim_expires_at)
                if claim_expires_at is not None
                else as_utc(issuance.created_at) + timedelta(hours=24)
            )
            and same_expiry
        )
        # 根据 not matches 选择对应业务分支。
        if not matches:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "idempotency_conflict",
                "Idempotency-Key was already used with a different authorization",
                status_code=409,
            )

    # 业务意图：Normalize and validate the explicit gateway protocol allowlist.
    @staticmethod
    def _client_types(values: list[str]) -> list[str]:
        """Normalize and validate the explicit gateway protocol allowlist."""
        # 根据 not isinstance(values, list) or not values 选择对应业务分支。
        if not isinstance(values, list) or not values:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_client_types_invalid",
                "at least one allowed client type is required",
                status_code=400,
            )
        # 准备 normalized，作为当前流程的中间状态或输出数据。
        normalized: list[str] = []
        # 保留客户端声明顺序，同时去除重复协议类型供持久化和比较复用。
        for value in values:
            # 根据 not isinstance(value, str) or value not in _ALLOWED_CLIENT_TYPES 选择对应业务分支。
            if not isinstance(value, str) or value not in _ALLOWED_CLIENT_TYPES:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError(
                    "access_key_client_types_invalid",
                    "allowed client type is unsupported",
                    status_code=400,
                )
            # 根据 value not in normalized 选择对应业务分支。
            if value not in normalized:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                normalized.append(value)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return normalized

    # 业务意图：Validate the client key and derive a bounded ledger idempotency key.
    @staticmethod
    def issuance_transaction_key(idempotency_key: object) -> str:
        """Validate the client key and derive a bounded ledger idempotency key."""
        # 根据 not isinstance(idempotency_key, str) or not idempotency_key or len(idempotency_ke… 选择对应业务分支。
        if not isinstance(idempotency_key, str) or not idempotency_key or len(idempotency_key) > 128:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "idempotency_key_invalid",
                "Idempotency-Key must contain 1..128 characters",
                status_code=400,
            )
        # 准备 direct，作为当前流程的中间状态或输出数据。
        direct = f"access-key-issuance:{idempotency_key}"
        # 短键保留可读性，超长组合键改用固定摘要以满足数据库长度约束。
        if len(direct) <= 128:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return direct
        # 调用 hexdigest 获取 digest，供后续业务分支继续处理。
        digest = hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return f"access-key-issuance:{digest}"

    # 业务意图：Normalize a strictly positive QUOTA-EQ authorization amount.
    @staticmethod
    def _positive_amount(value):
        """Normalize a strictly positive QUOTA-EQ authorization amount."""

        # 复用共享边界 app.domains.governance.contracts，避免在本模块复制其规则
        from app.domains.governance.contracts import quantize_quota_eq

        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return quantize_quota_eq(value, allow_zero=False)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (TypeError, ValueError) as exc:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_amount_invalid",
                "access-key allocation must be a positive QUOTA-EQ amount",
                status_code=400,
            ) from exc


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["AccessKeyLifecycleService", "AccessKeyRevocationDraining", "GovernanceKeyring"]
