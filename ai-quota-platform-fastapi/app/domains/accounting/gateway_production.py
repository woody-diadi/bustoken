"""
Production composition and SQL lifecycle for the durable gateway.

生产环境网关生命周期实现。

将状态机端口落到 MySQL 行锁事务：准入、选号、租约、证据、入账与恢复。
"""

# 模块说明：实现 gateway_production 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# Deadlock backoff yields without holding a session or suppressing cancellation.
import asyncio

# 装配 Mapping 依赖，使 gateway_production 使用标准接口完成其职责
from collections.abc import Mapping

# 装配 suppress 依赖，使 gateway_production 使用标准接口完成其职责
from contextlib import suppress

# 装配 replace 依赖，使 gateway_production 使用标准接口完成其职责
from dataclasses import replace

# 装配 UTC, datetime, timedelta 依赖，使 gateway_production 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 gateway_production 使用标准接口完成其职责
from decimal import Decimal

# 装配 hashlib 依赖，使 gateway_production 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 gateway_production 使用标准接口完成其职责
import json

# Match the server-reported constraint, never duplicate values supplied by clients.
import re

# 装配 perf_counter 依赖，使 gateway_production 使用标准接口完成其职责
from time import perf_counter

# 装配 Any, Literal, overload 依赖，使 gateway_production 使用标准接口完成其职责
from typing import Any, Literal, overload

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import or_, select, tuple_

# Only MySQL's explicit transaction-victim error may retry admission.
from sqlalchemy.exc import IntegrityError, OperationalError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 网关各入口共享部署配置；不改变已持久化的请求或租约事实。
# Optional timing retains only fixed labels and identifier digests.
from app.core import performance

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.domains.accounting.application，避免在本模块复制其规则
from app.domains.accounting.application import (
    RecordGovernanceUsageCommand,
    build_governance_usage_fact,
    ensure_usage_outbox,
)

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import (
    AccountingScope,
    CollectionAliasIdentity,
    EvidenceMode,
    ModelCollectionIdentity,
    ModelIdentitySnapshot,
    NormalizedQuantitySnapshot,
    RawUsageSnapshot,
    ScopeSnapshot,
    UsageFactContext,
    UsageQuality,
    # 准入候选价格以规范摘要封存，恢复时用于检测快照缺失或被修改。
    canonical_digest,
)

# 复用共享边界 app.domains.accounting.gateway_pricing，避免在本模块复制其规则
from app.domains.accounting.gateway_pricing import (
    FrozenAttemptPricing,
    GatewayAttemptPricingService,
)

# 复用共享边界 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import (
    CAPACITY_FAILURES,
    AdmissionCommand,
    AdmissionContext,
    AttemptLifecycleStatus,
    DispatchEvidence,
    GatewayAdmissionPricing,
    GatewayAttemptState,
    GatewayLifecyclePort,
    GatewayRecoveryWorker,
    GatewayRequestState,
    GatewayStateError,
    GatewayStateMachine,
    PrepareAttemptCommand,
    RequestIdentity,
    RequestLifecycleStatus,
    outbound_payload_hash,
    upstream_idempotency_key,
)

# Timing writes share the locked first-observation rule across all terminal paths.
from app.domains.accounting.gateway_sql import SqlAlchemyProviderAttemptPort, record_attempt_timing

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt

# 复用共享边界 app.domains.accounting.normalization，避免在本模块复制其规则
from app.domains.accounting.normalization import normalize_raw_usage

# 复用共享边界 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import ModelCollection

# 复用共享边界 app.domains.accounting.rate_resolver，避免在本模块复制其规则
from app.domains.accounting.rate_resolver import normalize_service_tier

# 复用共享边界 app.domains.accounting.repository，避免在本模块复制其规则
from app.domains.accounting.repository import SqlAlchemyAccountingRepository

# Recovery and online transitions must use the same request-first point locks.
from app.domains.accounting.request_locks import attempt_row as read_attempt_row

# 复用共享边界 app.domains.accounting.request_locks，避免在本模块复制其规则
from app.domains.accounting.request_locks import request_row as read_request_row

# 复用共享边界 app.domains.accounting.service_tier_observation，避免在本模块复制其规则
from app.domains.accounting.service_tier_observation import reconcile_service_tier, response_contract

# 复用共享边界 app.domains.accounting.service_tier_policy，避免在本模块复制其规则
from app.domains.accounting.service_tier_policy import ClientTier, evaluate_policy, load_policy_snapshot

# 复用共享边界 app.domains.accounting.upstream_http，避免在本模块复制其规则
from app.domains.accounting.upstream_http import ProductionHttpUpstream, endpoint_identity

# 复用共享边界 app.domains.costing.effective_account_cost，避免在本模块复制其规则
from app.domains.costing.effective_account_cost import effective_account_cost

# 复用共享边界 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import ProviderAccountCostVersion

# 复用共享边界 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import (
    GovernanceError,
    QuotaReservationReleaseReason,
    ReservationAuthorization,
    SettlementInstruction,
    cycle_is_open,
)

# 复用共享边界 app.domains.governance.ledger，避免在本模块复制其规则
from app.domains.governance.ledger import QuotaLedgerService

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaAccount, QuotaCycle, QuotaCycleWaitingRequest, QuotaReservation

# 复用共享边界 app.domains.governance.repository，避免在本模块复制其规则
from app.domains.governance.repository import SqlAlchemyGovernanceRepository

# 复用共享边界 app.domains.governance.reset_runtime，避免在本模块复制其规则
from app.domains.governance.reset_runtime import QuotaCycleGate

# 复用共享边界 app.domains.runtime，避免在本模块复制其规则
from app.domains.runtime import CredentialResolver, _credential_key_provider, _fingerprint_keyring

# 复用共享边界 app.domains.supply.model_identity，避免在本模块复制其规则
from app.domains.supply.model_identity import upstream_model_name

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    AccountLease,
    AccountWindowGuardrailPolicy,
    AccountWindowReservation,
    Provider,
    ProviderAccount,
    ProviderUsageCapPolicy,
    ProviderUsageCapReservation,
)

# 复用共享边界 app.domains.supply.provider_cap_repository，避免在本模块复制其规则
from app.domains.supply.provider_cap_repository import SqlAlchemyProviderCapRepository

# 复用共享边界 app.domains.supply.provider_caps，避免在本模块复制其规则
from app.domains.supply.provider_caps import (
    ProviderCapError,
    ProviderCapReservationService,
    ReserveProviderCapCommand,
    boundary_time,
    reservation_boundary,
    resolve_policy,
)

# 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel

# 复用共享边界 app.domains.supply.provider_registry，避免在本模块复制其规则
from app.domains.supply.provider_registry import ProviderCapability, provider_supports

# 复用共享边界 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.contracts import (
    AccountLeaseBackendUnavailableError,
    AccountLeaseCapacityError,
    AccountLeaseError,
    AcquireAccountLeaseCommand,
    ConfirmWindowsCommand,
    ReleaseWindowsCommand,
    ReserveWindowsCommand,
    WindowReservationError,
    WindowType,
)

# 复用共享边界 app.domains.supply.scheduler_runtime.leases，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.leases import (
    AccountLeaseManager,
    SqlAlchemyAccountLeaseRepository,
)

# 复用共享边界 app.domains.supply.scheduler_runtime.redis_account_slots，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.redis_account_slots import (
    RedisAccountLeaseSlotBackend,
)

# 复用共享边界 app.domains.supply.scheduler_runtime.repository，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.repository import (
    SqlAlchemyWindowReservationRepository,
)

# 复用共享边界 app.domains.supply.scheduler_runtime.reservations，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.reservations import WindowReservationService

# Session bindings share the successful accounting transaction and existing pool boundaries.
from app.domains.supply.stickiness import StickyRoute, load_sticky_account_id, save_sticky_binding

# 复用共享边界 app.domains.supply.subscription_models，避免在本模块复制其规则
from app.domains.supply.subscription_models import ProviderSubscriptionProductVersion


# 业务意图：确保 UTC aware datetime。
def _utc(value: datetime) -> datetime:
    """确保 UTC aware datetime。"""
    # naive 值按 UTC 解释，aware 值统一转换到 UTC。
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


# 业务意图：转为 DB naive datetime。
def _db(value: datetime) -> datetime:
    """转为 DB naive datetime。"""
    # 数据库字段不带时区，先统一 UTC 再移除 tzinfo。
    return _utc(value).replace(tzinfo=None)


# 业务意图：从 JSON 恢复 ScopeSnapshot。
def _scope_from_json(value: Mapping[str, Any]) -> ScopeSnapshot:
    """从 JSON 恢复 ScopeSnapshot。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return ScopeSnapshot(
        accounting_scope=AccountingScope(str(value["accounting_scope"])),
        user_id=int(value["user_id"]),
        user_primary_department_id=int(value["user_primary_department_id"]),
        access_key_id=int(value["access_key_id"]),
        department_id=(int(value["department_id"]) if value.get("department_id") else None),
        project_id=(int(value["project_id"]) if value.get("project_id") else None),
        project_department_allocation_id=(
            int(value["project_department_allocation_id"]) if value.get("project_department_allocation_id") else None
        ),
        attributes=dict(value.get("attributes") or {}),
    )


# 业务意图：从 JSON 恢复 ModelCollectionIdentity。
def _canonical_from_json(value: Mapping[str, Any]) -> ModelCollectionIdentity:
    """从 JSON 恢复 ModelCollectionIdentity。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return ModelCollectionIdentity(
        id=int(value["id"]),
        code=str(value["code"]),
        model_family=str(value["model_family"]),
    )


# 业务意图：从 JSON 恢复 CollectionAliasIdentity。
def _alias_from_json(value: Mapping[str, Any]) -> CollectionAliasIdentity:
    """从 JSON 恢复 CollectionAliasIdentity。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return CollectionAliasIdentity(
        id=int(value["id"]),
        alias=str(value["alias"]),
        normalized_alias=str(value["normalized_alias"]),
        client_type=(str(value["client_type"]) if value.get("client_type") else None),
        normalization_version=str(value["normalization_version"]),
        collection=_canonical_from_json(dict(value["collection"])),
    )


# 业务意图：从 ORM/快照恢复准入估值结构。


# 业务意图：Restore route-independent model identity and estimated quantities.
def _pricing_input_from_model(row: GatewayRequest) -> GatewayAdmissionPricing | None:
    """Restore route-independent model identity and estimated quantities."""
    # 调用 dict 获取 snapshot，供后续业务分支继续处理。
    snapshot = dict(row.estimate_snapshot or {})
    # 没有 admission 时间或快照时不能恢复路由无关的估值输入。
    if not snapshot or row.admitted_at is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # alias 与 estimated quantities 必须从同一快照恢复，保持重试一致。
        return GatewayAdmissionPricing(
            requested_model_raw=row.requested_model_raw,
            collection_alias=_alias_from_json(dict(snapshot["collection_alias"])),
            normalized_service_tier=str(row.normalized_service_tier),
            estimated_quantities=NormalizedQuantitySnapshot.from_json(dict(snapshot["estimated_quantities"])),
            admitted_at=_utc(row.admitted_at),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (KeyError, TypeError, ValueError):
        # 任意字段不完整都回退为缺失，让状态机阻止后续 attempt。
        return None


# 业务意图：Require a persisted integer identifier before building frozen gateway state.
def _require_int(value: int | None, field_name: str) -> int:
    """Require a persisted integer identifier before building frozen gateway state."""
    # 持久化绑定缺失时不能用默认值继续构造冻结身份。
    if value is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GatewayStateError("gateway_request_binding_incomplete", status_code=503)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return int(value)


# 业务意图：Pure ORM-to-state mapper; no process-local state is consulted.
def request_state_from_model(
    row: GatewayRequest,
    reservation: QuotaReservation | None,
) -> GatewayRequestState:
    """
    Pure ORM-to-state mapper; no process-local state is consulted.

    ORM GatewayRequest → GatewayRequestState。

    将 ORM GatewayRequest 映射为运行时 GatewayRequestState。
    """

    # 准备 context，作为当前流程的中间状态或输出数据。
    context = None
    # 调用 dict 获取 routing，供后续业务分支继续处理。
    routing = dict(row.routing_candidate_snapshot or {})
    # 只有存在路由策略和候选快照时才恢复完整 AdmissionContext。
    if row.routing_policy_id is not None and routing:
        # 调用 _scope_from_json 获取 scope，供后续业务分支继续处理。
        scope = _scope_from_json(dict(row.scope_snapshot))
        # 调用 dict 获取 retry，供后续业务分支继续处理。
        retry = dict((row.estimate_snapshot or {}).get("retry_policy") or {})
        # 调用 AdmissionContext 获取 context，供后续业务分支继续处理。
        context = AdmissionContext(
            user_id=int(row.user_id),
            user_primary_department_id=int(row.user_primary_department_id),
            accounting_scope=AccountingScope(row.accounting_scope),
            department_id=(int(row.department_id) if row.department_id is not None else None),
            project_id=(int(row.project_id) if row.project_id is not None else None),
            project_department_allocation_id=(
                int(row.project_department_allocation_id) if row.project_department_allocation_id is not None else None
            ),
            scope_snapshot=scope,
            quota_account_id=_require_int(row.quota_account_id, "quota_account_id"),
            routing_policy_id=_require_int(row.routing_policy_id, "routing_policy_id"),
            routing_policy_version=_require_int(row.routing_policy_version, "routing_policy_version"),
            routing_candidate_snapshot=routing,
            max_billable_attempts=int(retry.get("max_billable_attempts", 1)),
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return GatewayRequestState(
        request_id=row.request_id,
        identity=RequestIdentity(
            enterprise_id=int(row.enterprise_id),
            access_key_id=int(row.access_key_id),
            client_type=row.client_type,
            client_idempotency_key=row.client_idempotency_key,
            payload_hash=row.request_payload_hash,
        ),
        status=RequestLifecycleStatus(row.status),
        failure_code=getattr(row, "failure_code", None),
        received_at=_utc(row.received_at),
        admitted_at=(_utc(row.admitted_at) if row.admitted_at is not None else None),
        estimated_quota_eq=(Decimal(row.estimated_quota_eq) if row.estimated_quota_eq is not None else None),
        quota_reservation_id=(int(reservation.id) if reservation is not None else None),
        billable_attempt_count=int(row.billable_attempt_count),
        accumulated_quota_eq=Decimal(row.accumulated_quota_eq),
        admission_context=context,
        pricing_input=_pricing_input_from_model(row),
    )


# 业务意图：Pure provider-attempt mapper carrying every dispatch binding.
def attempt_state_from_model(
    row: ProviderAttempt,
    *,
    protocol: str,
) -> GatewayAttemptState:
    """
    Pure provider-attempt mapper carrying every dispatch binding.

    ORM ProviderAttempt → GatewayAttemptState。

    将 ORM ProviderAttempt 映射为运行时 GatewayAttemptState。
    """

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return GatewayAttemptState(
        request_id=row.request_id,
        attempt_no=int(row.attempt_no),
        status=AttemptLifecycleStatus(row.status),
        prepared_at=_utc(row.prepared_at),
        heartbeat_at=_utc(row.heartbeat_at or row.prepared_at),
        outbound_payload_hash=row.outbound_payload_hash,
        upstream_idempotency_key=str(row.upstream_idempotency_key),
        may_have_consumed=bool(row.may_have_consumed),
        first_byte_received=bool(row.first_byte_received),
        dispatch_started_at=(_utc(row.dispatch_started_at) if row.dispatch_started_at is not None else None),
        terminal_at=(_utc(row.terminal_at) if row.terminal_at is not None else None),
        latency_ms=row.latency_ms,
        unknown_usage_deadline_at=(
            _utc(row.unknown_usage_deadline_at) if row.unknown_usage_deadline_at is not None else None
        ),
        reconciliation_required=bool(row.reconciliation_required),
        enterprise_id=int(row.enterprise_id),
        provider_id=int(row.provider_id),
        provider_scope_key=row.provider_scope_key,
        provider_account_id=int(row.account_id),
        account_scope_key=row.account_scope_key,
        provider_model_id=int(row.provider_model_id),
        served_collection_id=int(row.served_collection_id),
        valuation_model_id=int(row.valuation_model_id),
        quota_reservation_id=(int(row.quota_reservation_id) if row.quota_reservation_id is not None else None),
        pricing_rule_id=(int(row.quota_eq_pricing_rule_id) if row.quota_eq_pricing_rule_id is not None else None),
        pricing_rule_checksum=row.pricing_rule_checksum,
        pricing_snapshot=(dict(row.pricing_snapshot) if row.pricing_snapshot is not None else None),
        estimated_quota_eq=(Decimal(row.estimated_quota_eq) if row.estimated_quota_eq is not None else None),
        cost_version_id_at_dispatch=(
            int(row.cost_version_id_at_dispatch) if row.cost_version_id_at_dispatch is not None else None
        ),
        cost_resolution_status=row.cost_resolution_status,
        failure_code=getattr(row, "error_code", None),
        protocol=protocol,
        provider_model_name=row.remote_model_id,
    )


# 业务意图：Own every short SQL transaction around the non-atomic network boundary.
class SqlAlchemyGatewayLifecycle(GatewayLifecyclePort):
    """
    Own every short SQL transaction around the non-atomic network boundary.

    生产网关生命周期 SQLAlchemy 实现。
    """

    # 业务意图：注入 session 工厂、Redis 与可选依赖。
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        redis: Any,
        defer_settlement: bool = False,
    ) -> None:
        """注入 session 工厂、Redis 与可选依赖。"""
        # 准备 self._session_factory，作为当前流程的中间状态或输出数据。
        self._session_factory = session_factory
        # 保存 self.defer_settlement 的阶段状态，供 __init__ 后续判断与输出复用
        self.defer_settlement = defer_settlement
        # 调用 RedisAccountLeaseSlotBackend 获取 self._slot_backend，供后续业务分支继续处理。
        self._slot_backend = RedisAccountLeaseSlotBackend(redis)
        # 调用 SqlAlchemyProviderAttemptPort 获取 self._attempt_port，供后续业务分支继续处理。
        self._attempt_port = SqlAlchemyProviderAttemptPort(session_factory)

    # 业务意图：准入落库：幂等重放或 _insert_admission。
    async def admit(self, command: AdmissionCommand) -> tuple[GatewayRequestState, bool]:
        """准入落库；仅对完整回滚后的 MySQL 死锁事务最多重试两次。"""
        # admission context 是额度账户、路由和重试策略的冻结边界。
        if command.context is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("admission_context_missing", status_code=503)
        # Admission has no upstream I/O; every attempt reuses the frozen identity and payload.
        retries = 0
        # 逐轮处理 此处限定的输入，使 admit 按声明的范围推进
        while True:
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # The helper exits both transaction/session contexts before an error reaches this boundary.
                return await self._admit_once(command)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except GovernanceError as exc:
                raise GatewayStateError(exc.code, status_code=exc.status_code) from exc
            except OperationalError as error:
                if error.orig is None or not error.orig.args or error.orig.args[0] != 1213 or retries >= 2:
                    # 终止 admit 此条失败路径，将异常交给调用方决定后续处理
                    raise
                # Release contention for 20/40 ms; task cancellation remains observable before opening a fresh session.
                await asyncio.sleep(0.02 * (2**retries))
                # 推进 retries 的累计状态，让后续判定包含本轮处理结果
                retries += 1

    async def _admit_once(self, command: AdmissionCommand) -> tuple[GatewayRequestState, bool]:
        """Execute admission and its unique-key replay with independently owned transactions."""
        # Discovery must end before the write transaction: an RR snapshot predating the quota lock is unsafe.
        existing = await self._replay_admission(command)
        if existing is not None:
            if (
                isinstance(existing, GatewayRequestState)
                and existing.status is RequestLifecycleStatus.WAITING_QUOTA_CYCLE
            ):
                async with self._session_factory() as session, session.begin():
                    return await self._insert_admission(session, command, resuming=True)
            return existing, True
        # Claim the new request identity before quota; missing-key probes must never retain gap locks here.
        try:
            # 将数据库操作限定在 self._session_factory(), session.begin() 的生命周期内，由上下文完成退出处理
            async with self._session_factory() as session, session.begin():
                # 将 self._insert_admission、session、command 交还调用方，作为 _admit_once 的处理结果
                return await self._insert_admission(session, command)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except IntegrityError as error:
            # Only the client-idempotency unique constraint authorizes replay; FK/other unique failures stay failures.
            args = error.orig.args if error.orig is not None else ()
            # 用 command.identity.client_idempotency_key、len、args、re.search、str 守住此处前置约束，不满足合法路径时立即拒绝继续
            if (
                command.identity.client_idempotency_key is None
                or len(args) < 2
                or args[0] != 1062
                or re.search(r"for key ['`](?:[^'`]+\.)?uq_gateway_requests_client_idempotency['`]$", str(args[1]))
                is None
            ):
                # 终止 _admit_once 此条失败路径，将异常交给调用方决定后续处理
                raise GatewayStateError("gateway_admission_integrity_conflict") from None
            # The failed INSERT transaction is already rolled back and closed; read the committed winner afresh.
            existing = await self._replay_admission(command)
            # 用 existing 守住此处前置约束，不满足合法路径时立即拒绝继续
            if existing is None:
                # 终止 _admit_once 此条失败路径，将异常交给调用方决定后续处理
                raise GatewayStateError("gateway_admission_integrity_conflict") from None
            # 将 existing 交还调用方，作为 _admit_once 的处理结果
            return existing, True

    async def _replay_admission(self, command: AdmissionCommand) -> GatewayRequestState | None:
        """Discover without locks, then validate a present request under its exact row lock."""
        # Missing client keys denote independent requests and need no read connection.
        if command.identity.client_idempotency_key is None:
            # 将 此分支约定的值 交还调用方，作为 _replay_admission 的处理结果
            return None
        # Copy only the PK while the read session owns its ORM state; closing it releases the RR snapshot.
        async with self._session_factory() as discovery:
            # 异步调用完成后保留 candidate，供 _replay_admission 后续步骤使用
            candidate = await self._idempotent_request(discovery, command)
            # 保存 request_pk 的阶段状态，供 _replay_admission 后续判断与输出复用
            request_pk = int(candidate.id) if candidate is not None else None
        # 根据 request_pk 识别可提前完成的路径，避免继续执行后续步骤
        if request_pk is None:
            # 将 此分支约定的值 交还调用方，作为 _replay_admission 的处理结果
            return None
        # Re-read current state and full identity. A deleted/rebound candidate cannot be replayed from the old snapshot.
        async with self._session_factory() as session, session.begin():
            # 异步调用完成后保留 existing，供 _replay_admission 后续步骤使用
            existing = await self._idempotent_request(session, command, request_pk=request_pk)
            # 将 existing、request_state_from_model 交还调用方，作为 _replay_admission 的处理结果
            return request_state_from_model(existing, None) if existing is not None else None

    # 业务意图：插入 GatewayRequest；route-specific 价格与预留延迟到 prepare_attempt。
    @staticmethod
    async def _quote_admission_routes(
        session: AsyncSession, command: AdmissionCommand, admitted_at: datetime
    ) -> tuple[dict[str, dict[str, Any]], dict[str, ProviderAccount]]:
        """Quote every route under the same pricing locks for waiting and live requests."""
        context = command.context
        assert context is not None
        # Freeze every candidate before releasing the admission transaction's publication gate.
        frozen_routes: dict[str, dict[str, Any]] = {}
        policy_snapshot = await load_policy_snapshot(session, command.identity.enterprise_id)
        raw_tier = command.request_snapshot.get("client_service_tier")
        client_tier = (
            ClientTier(**raw_tier)
            if isinstance(raw_tier, dict)
            else ClientTier(
                True, command.pricing_input.normalized_service_tier, command.pricing_input.normalized_service_tier
            )
        )
        from app.domains.accounting.pricing_materials import RequestPricingMaterials
        from app.domains.accounting.pricing_resolver import PricingRuleResolutionContext

        attempt_pricing = GatewayAttemptPricingService(
            session, materials=RequestPricingMaterials(session, command.identity.enterprise_id, admitted_at)
        )
        await attempt_pricing.preload(
            [
                PricingRuleResolutionContext(
                    command.identity.enterprise_id,
                    int(candidate["provider_id"]),
                    int(candidate["provider_account_id"]),
                    admitted_at,
                )
                for candidate in context.routing_candidate_snapshot["candidates"]
            ]
        )
        # Hold owner-scoped account identities for this admission instead of issuing one PK read per candidate.
        candidate_account_ids = {
            int(candidate["provider_account_id"]) for candidate in context.routing_candidate_snapshot["candidates"]
        }
        route_accounts = {
            account.id: account
            for account in (
                await session.execute(
                    select(ProviderAccount).where(
                        ProviderAccount.enterprise_id == command.identity.enterprise_id,
                        ProviderAccount.id.in_(candidate_account_ids),
                    )
                )
            )
            .scalars()
            .all()
        }
        if route_accounts.keys() != candidate_account_ids:
            raise GatewayStateError("no_schedulable_account", status_code=503)
        # Only allowed routes need credential evidence; blocked routes must not fail on unused credentials.
        credential_routes: dict[str, ProviderAccount] = {}
        for candidate in context.routing_candidate_snapshot["candidates"]:
            route_account = route_accounts[int(candidate["provider_account_id"])]
            # Procurement periods do not select request prices; all routes freeze the same pricing contract.
            mode = route_account.governance_mode
            route_key = (
                f"{candidate['provider_id']}:{candidate['provider_account_id']}:{candidate['provider_model_id']}"
            )
            account_type = "apikey" if route_account.auth_scheme == "api_key" else "unknown"
            decision = evaluate_policy(
                policy_snapshot,
                client_tier,
                user_id=context.user_id,
                account_type=account_type,
                outbound_model=str(candidate["provider_model_name"]),
                is_openai=command.protocol.startswith("openai_"),
            )
            provider = await session.get(Provider, int(candidate["provider_id"]))
            contract = policy_snapshot.response_contracts.get(str(route_account.id)) or response_contract(
                route_account.base_url or (provider.api_base_url if provider else ""), account_type=account_type
            )
            envelope: dict[str, Any] = {
                "mode": mode,
                "response_tier_contract": contract,
            }
            if command.protocol.startswith("openai_"):
                envelope["service_tier_policy"] = decision.as_dict()
            if decision.action == "block":
                frozen_routes[route_key] = envelope
                continue
            credential_routes[route_key] = route_account
            envelope["endpoint_identity"] = endpoint_identity(
                route_account.base_url or (provider.api_base_url if provider else ""), command.protocol
            )
            from app.domains.accounting.protocol_headers import outbound_protocol_headers

            try:
                envelope["protocol_headers"] = outbound_protocol_headers(
                    (provider.adapter_config or {}).get("protocol_headers") if provider else None,
                    context.routing_candidate_snapshot.get("client_protocol_headers"),
                    protocol=command.protocol,
                    session_digest=context.routing_candidate_snapshot.get("sticky_key_hash"),
                )
            except ValueError as error:
                raise GatewayStateError(str(error), status_code=400) from None
            price = await attempt_pricing.prepare(
                enterprise_id=command.identity.enterprise_id,
                provider_id=int(candidate["provider_id"]),
                provider_account_id=int(route_account.id),
                provider_model_id=int(candidate["provider_model_id"]),
                collection_id=int(candidate["served_collection_id"]),
                service_tier=normalize_service_tier(decision.outgoing_tier)
                if command.protocol.startswith("openai_")
                else command.pricing_input.normalized_service_tier,
                estimated_quantities=command.pricing_input.estimated_quantities,
                governance_mode=mode,
                governance_exemption_reason=route_account.governance_exemption_reason,
                governance_exemption_approved_by_user_id=route_account.governance_exemption_approved_by_user_id,
                governance_exemption_approved_at=route_account.governance_exemption_approved_at,
                at=admitted_at,
            )
            # Retries and later account switches restore this envelope, never a newly published rule.
            frozen_routes[route_key] = {**envelope, "pricing": price.to_json()}

        return frozen_routes, credential_routes

    @staticmethod
    def _bind_admission_inputs(
        row: GatewayRequest, command: AdmissionCommand, context: AdmissionContext, snapshot: dict[str, object]
    ) -> None:
        """Persist the actual evaluated inputs, even when the cycle gate postpones the decision."""
        row.requested_collection_id = command.pricing_input.collection_alias.collection.id
        row.collection_alias_id = command.pricing_input.collection_alias.id
        row.normalized_service_tier = command.pricing_input.normalized_service_tier
        row.estimate_snapshot = snapshot
        row.estimated_quota_eq = None
        row.routing_policy_id = context.routing_policy_id
        row.routing_policy_version = context.routing_policy_version
        row.routing_candidate_snapshot = dict(context.routing_candidate_snapshot)
        row.quota_account_id = context.quota_account_id

    @staticmethod
    def _wait_quote_hash(routes: dict[str, dict[str, Any]]) -> str:
        """Bind all rates, tier alternatives, time factors and estimated amounts, excluding the clock reading."""

        def terms(quote: dict[str, Any]) -> dict[str, Any]:
            return {
                "route": quote["route"],
                "estimate": {key: value for key, value in quote["estimate"].items() if key != "occurred_at"},
                "governance_policy": quote["governance_policy"],
                "downgrade_quotes": {key: terms(item) for key, item in quote["downgrade_quotes"].items()},
            }

        return canonical_digest(
            {key: terms(route["pricing"]) if "pricing" in route else None for key, route in routes.items()}
        )

    async def _insert_admission(
        self, session: AsyncSession, command: AdmissionCommand, *, resuming: bool = False
    ) -> tuple[GatewayRequestState, bool]:
        """插入请求并冻结全部按量候选价格；具体账号的额度预留延迟到 prepare_attempt。"""

        # First lock in a fresh transaction: publication and admission share one database cutover boundary.
        from app.domains.accounting.pricing_lock import lock_pricing_configuration

        # 等待发布事务后才取服务器时间，确保本请求全部候选处于同一个发布边界。
        admitted_at = await lock_pricing_configuration(session, command.identity.enterprise_id)
        # 保存 context 的阶段状态，供 _insert_admission 后续判断与输出复用
        context = command.context
        # 保证内部不变量成立，避免无效状态继续传播。
        assert context is not None
        # 调用 str 获取 request_id，供后续业务分支继续处理。
        request_id = str(command.request_snapshot.get("request_id") or "")
        # request_id 由准入阶段生成，长度限制与数据库/幂等契约保持一致。
        if not request_id or len(request_id) > 64:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("request_id_invalid", status_code=503)

        # 准备 estimate_snapshot，作为当前流程的中间状态或输出数据。
        from app.core.log_context import get_trace_id

        # 为 _insert_admission 固定 estimate_snapshot 的成员与顺序，后续处理以此集合为边界
        estimate_snapshot: dict[str, object] = {
            "trace_id": get_trace_id(),
            "client_service_tier": command.request_snapshot.get("client_service_tier"),
            "collection_alias": command.pricing_input.collection_alias.to_json(),
            "estimated_quantities": command.pricing_input.estimated_quantities.to_json(),
            "retry_policy": dict(command.request_snapshot.get("retry_policy") or {}),
        }
        # 调用 GatewayRequest 获取 row，供后续业务分支继续处理。
        ticket: QuotaCycleWaitingRequest | None = None
        if resuming:
            original = await self._locked_request(session, command.identity.enterprise_id, request_id)
            if (
                original.request_payload_hash != command.identity.payload_hash
                or original.access_key_id != command.identity.access_key_id
                or original.client_idempotency_key != command.identity.client_idempotency_key
                or original.client_type != command.protocol
                or original.stream != command.stream
                or original.user_id != context.user_id
                or original.user_primary_department_id != context.user_primary_department_id
                or original.accounting_scope != context.accounting_scope.value
                or original.department_id != context.department_id
                or original.project_id != context.project_id
                or original.project_department_allocation_id != context.project_department_allocation_id
            ):
                raise GatewayStateError("idempotency_payload_conflict", status_code=409)
            if original.status != "waiting_quota_cycle":
                return request_state_from_model(original, None), True
            row = original
        else:
            row = GatewayRequest(
                request_id=request_id,
                enterprise_id=command.identity.enterprise_id,
                client_idempotency_key=command.identity.client_idempotency_key,
                request_payload_hash=command.identity.payload_hash,
                accounting_kind="usage",
                user_id=context.user_id,
                user_primary_department_id=context.user_primary_department_id,
                access_key_id=command.identity.access_key_id,
                accounting_scope=context.accounting_scope.value,
                department_id=context.department_id,
                project_id=context.project_id,
                project_department_allocation_id=context.project_department_allocation_id,
                scope_snapshot=context.scope_snapshot.to_json(),
                client_type=command.protocol,
                requested_model_raw=command.requested_model_raw,
                stream=command.stream,
                accumulated_quota_eq=Decimal("0"),
                billable_attempt_count=0,
                status="waiting_quota_cycle",
                received_at=_db(command.received_at),
            )
            # Claim Request before Quota, matching online/recovery ownership. Leave quota_account_id NULL until guarded.
            session.add(row)
            # The unique index decides concurrent first admissions; any later failure rolls this INSERT back as well.
            await session.flush()
            # Take the exact account lock before any consistent read of its cycle; no absent-idempotency gap is held.
        account = (
            await session.execute(
                select(QuotaAccount)
                .where(
                    QuotaAccount.enterprise_id == command.identity.enterprise_id,
                    QuotaAccount.id == context.quota_account_id,
                    QuotaAccount.access_key_id == command.identity.access_key_id,
                    QuotaAccount.status == "active",
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        # The request and all admission changes remain uncommitted until tenant/key/account validation succeeds.
        if account is None:
            # 终止 _insert_admission 此条失败路径，将异常交给调用方决定后续处理
            raise GatewayStateError("quota_account_unavailable", status_code=503)
        # 调用 _utc 获取 expires_at，供后续业务分支继续处理。
        expires_at = _utc(command.received_at + timedelta(seconds=settings.GATEWAY_QUOTA_RESERVATION_SECONDS))
        # 调用 get 获取 raw_expiry，供后续业务分支继续处理。
        raw_expiry = command.request_snapshot.get("reservation_expires_at")
        # 未提供期限时读取部署配置；若快照带有期限则优先使用其冻结值。
        if isinstance(raw_expiry, str):
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 _utc 获取 expires_at，供后续业务分支继续处理。
                expires_at = _utc(datetime.fromisoformat(raw_expiry))
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except ValueError:
                # 不可解析的期限会破坏配额周期一致性，不能静默回退默认值。
                raise GatewayStateError("reservation_expiry_invalid", status_code=503) from None
        # 调用 ensure_open 获取 cycle_result，供后续业务分支继续处理。
        if resuming:
            ticket = await session.scalar(
                select(QuotaCycleWaitingRequest)
                .where(
                    QuotaCycleWaitingRequest.enterprise_id == row.enterprise_id,
                    QuotaCycleWaitingRequest.request_id == row.request_id,
                )
                .order_by(QuotaCycleWaitingRequest.id.desc())
                .limit(1)
                .with_for_update()
            )
            if ticket is None or (
                ticket.access_key_id != row.access_key_id
                or ticket.quota_account_id != account.id
                or ticket.request_payload_hash != row.request_payload_hash
            ):
                raise GatewayStateError("quota_cycle_ticket_invalid", status_code=409)
            from app.domains.governance.reset_runtime import finish_wait_if_expired

            server_now = await SqlAlchemyGovernanceRepository(session).database_time()
            if finish_wait_if_expired(row, ticket, server_now):
                return request_state_from_model(row, None), True
            if ticket.state != "released":
                return request_state_from_model(row, None), False
            row.scope_snapshot = context.scope_snapshot.to_json()
            row.version += 1
        cycle_result = await QuotaCycleGate(self._session_factory).ensure_open(
            session,
            enterprise_id=command.identity.enterprise_id,
            quota_account_id=context.quota_account_id,
            access_key_id=command.identity.access_key_id,
            request_id=request_id,
            quota_account_version=int(account.version),
            request_metadata={"client_type": command.protocol, "stream": command.stream},
            request_payload_hash=command.identity.payload_hash,
            deadline_at=expires_at,
        )
        # 周期门返回非 QuotaCycle 时表示请求已被门控/收尾，保留当前行并停止推进。
        if cycle_result is None:
            raise GatewayStateError("quota_cycle_unavailable", status_code=409)
        if ticket is not None and (
            not isinstance(cycle_result, QuotaCycle) or cycle_result.id != ticket.released_to_quota_cycle_id
        ):
            raise GatewayStateError("quota_cycle_release_changed", status_code=409)
        frozen_routes, credential_routes = await self._quote_admission_routes(session, command, admitted_at)
        if not isinstance(cycle_result, QuotaCycle):
            # Waiting has no admission time or reservation. If it expires, the worker must
            # be able to finalize the request without rebuilding its model or routing context.
            quote_hash = self._wait_quote_hash(frozen_routes)
            cycle_result.request_metadata = {**cycle_result.request_metadata, "quote_hash": quote_hash}
            estimate_snapshot["waiting_quote_hash"] = quote_hash
            self._bind_admission_inputs(row, command, context, estimate_snapshot)
            await session.flush()
            return request_state_from_model(row, None), False
        if ticket is not None:
            if ticket.request_metadata.get("quote_hash") != self._wait_quote_hash(frozen_routes):
                ticket.state = "retry_required"
                ticket.failure_code = row.failure_code = "quota_cycle_quote_changed"
                ticket.version += 1
                row.status = "failed"
                row.admitted_at = row.completed_at = max(_db(admitted_at), _db(row.received_at))
                await session.flush()
                return request_state_from_model(row, None), True
            ticket.request_metadata = {**ticket.request_metadata, "claimed_at": admitted_at.isoformat()}
            ticket.version += 1
        estimate_snapshot["quota_cycle_id"] = int(cycle_result.id)

        # 复用共享边界 app.domains.governance.overdraft，避免在本模块复制其规则
        from app.domains.governance.overdraft import freeze_policy, load_policy

        # 经 freeze_policy 取得 estimate_snapshot['overdraft']，供 _insert_admission 后续步骤使用
        estimate_snapshot["overdraft"] = freeze_policy(
            await load_policy(session, command.identity.enterprise_id), cycle_result, now=admitted_at
        )
        # 调用 isoformat 获取 estimate_snapshot['reservation_expires_at']，供后续业务分支继续处理。
        estimate_snapshot["reservation_expires_at"] = expires_at.isoformat()
        # Freeze version selectors once within this transaction; later prepare/dispatch still check live identity.
        from app.domains.accounting.response_affinity import credential_identities

        # 异步调用完成后保留 frozen_credentials，供 _insert_admission 后续步骤使用
        frozen_credentials = await credential_identities(session, list(credential_routes.values()))
        # 逐轮处理 credential_routes.items，使 _insert_admission 按声明的范围推进
        for route_key, route_account in credential_routes.items():
            # 保存 frozen_routes[route_key]['credential_identity'] 的阶段状态，供 _insert_admission 后续判断与输出复用
            frozen_routes[route_key]["credential_identity"] = frozen_credentials[route_account.id]

        # Persist the complete candidate set atomically with admission.
        from app.domains.accounting.pricing_snapshot import pack_admission_routes

        # 经 pack_admission_routes 取得 compact_routes，供 _insert_admission 后续步骤使用
        compact_routes = pack_admission_routes(frozen_routes)
        # 保存 estimate_snapshot['admission_routes'] 的阶段状态，供 _insert_admission 后续判断与输出复用
        estimate_snapshot["admission_routes"] = compact_routes
        # 经 canonical_digest 取得 estimate_snapshot['admission_routes_checksum']，供 _insert_admission 后续步骤使用
        estimate_snapshot["admission_routes_checksum"] = canonical_digest(compact_routes)
        self._bind_admission_inputs(row, command, context, estimate_snapshot)
        row.status = "admitted"
        # 持久化锁内服务器准入时点；实际结算沿用它确定峰谷，不采用完成时间。
        row.admitted_at = _db(admitted_at)
        # 只有完成周期校验并写入路由快照后，request 才进入 admitted。
        await session.flush()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return request_state_from_model(row, None), False

    # 业务意图：准备 attempt 的对外入口。
    # Time the existing boundary without changing its transaction or exception semantics.
    @performance.timed("attempt.prepare")
    async def prepare_attempt(self, command: PrepareAttemptCommand) -> tuple[GatewayAttemptState, bool]:
        """准备 attempt 的对外入口。"""
        # 准备 lease_grants，作为当前流程的中间状态或输出数据。
        lease_grants: list[Any] = []
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 事务方法将 Redis slot grant 放入列表，异常时由本层执行补偿释放。
            return await self._prepare_with_capacity_fallback(command, lease_grants)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except BaseException as error:
            # 数据库事务回滚后仍需回收最后一次 slot claim，避免并发槽泄漏。
            if lease_grants:
                # 准备 grant，作为当前流程的中间状态或输出数据。
                grant = lease_grants[-1]
                # The Redis TTL is the final fail-closed recovery path.
                with suppress(Exception):
                    # 调用 release 完成当前阶段的外部交互或状态处理。
                    await self._slot_backend.release(
                        claim=grant.slot_claim,
                        expected_version=grant.slot_claim.version,
                        now=command.prepared_at,
                    )
            # 根据 isinstance(error, (AccountLeaseError, WindowReservationError, ProviderCapError, G… 选择对应业务分支。
            if isinstance(
                error, (AccountLeaseError, WindowReservationError, ProviderCapError, GovernanceError, GatewayStateError)
            ):
                # 非法状态/序号由调用方处理，不能把另一条正在运行的尝试标成失败。
                if isinstance(error, GatewayStateError) and error.code in {
                    "gateway_request_not_dispatchable",
                    "attempt_sequence_invalid",
                    "request_admission_snapshot_missing",
                }:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise
                # 调用 lower 获取 code，供后续业务分支继续处理。
                code = str(error.code).lower()
                # 准备 status，作为当前流程的中间状态或输出数据。
                status = 429 if isinstance(error, AccountLeaseCapacityError) else getattr(error, "status_code", 503)
                # 调用 _fail_unstarted_request 完成当前阶段的外部交互或状态处理。
                await self._fail_unstarted_request(
                    command,
                    code=code,
                    **(
                        {"service_tier_policy": error.service_tier_policy}
                        if isinstance(error, GatewayStateError) and error.service_tier_policy
                        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                        else {}
                    ),
                )
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError(
                    code, status_code=status, message=str(error) if code == "service_tier_blocked" else None
                ) from None
            # 显式终止当前流程并向上层传递可识别的错误。
            raise

    async def _prepare_with_capacity_fallback(
        self, command: PrepareAttemptCommand, lease_grants: list[Any]
    ) -> tuple[GatewayAttemptState, bool]:
        """Retry only rolled-back, unsent capacity refusals against another admitted account."""
        # 经 set 取得 excluded，供 _prepare_with_capacity_fallback 后续步骤使用
        excluded: set[int] = set()
        # 保存 context 的阶段状态，供 _prepare_with_capacity_fallback 后续判断与输出复用
        context = command.request.admission_context
        # 保存 candidates 的阶段状态，供 _prepare_with_capacity_fallback 后续判断与输出复用
        candidates = list(context.routing_candidate_snapshot.get("candidates", ())) if context else []
        # 为 _prepare_with_capacity_fallback 固定 capacity_codes 的成员与顺序，后续处理以此集合为边界
        while True:
            # 为 _prepare_with_capacity_fallback 固定 selected 的成员与顺序，后续处理以此集合为边界
            selected: list[int] = []
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 将 self._prepare_attempt_transaction、command、lease_grant… 交还调用方，作为 _prepare_with_capacity_fallback 的处理…
                return await self._prepare_attempt_transaction(
                    command,
                    lease_grants,
                    excluded_account_ids=excluded,
                    selected_accounts=selected,
                )
            # 捕获此处列出的异常，按该分支的规则处理失败
            except (AccountLeaseError, WindowReservationError, ProviderCapError) as error:
                # Database context has rolled back all quota/cap/window writes before this handler.
                if str(error.code).lower() not in CAPACITY_FAILURES or not selected:
                    # 终止 _prepare_with_capacity_fallback 此条失败路径，将异常交给调用方决定后续处理
                    raise
                # 逐轮处理 lease_grants，使 _prepare_with_capacity_fallback 按声明的范围推进
                for grant in lease_grants:
                    # 等待 self._slot_backend.release 完成 _prepare_with_capacity_fallback 此阶段的边界操作
                    await self._slot_backend.release(
                        claim=grant.slot_claim, expected_version=grant.slot_claim.version, now=command.prepared_at
                    )
                # 通过 lease_grants.clear 维护 _prepare_with_capacity_fallback 的阶段集合，使后续成员处理基于最新状态
                lease_grants.clear()
                # 通过 excluded.add 维护 _prepare_with_capacity_fallback 的阶段集合，使后续成员处理基于最新状态
                excluded.add(selected[-1])
                # 用 any、excluded、item、candidates、int 守住此处前置约束，不满足合法路径时立即拒绝继续
                if not any(int(item["provider_account_id"]) not in excluded for item in candidates):
                    # 终止 _prepare_with_capacity_fallback 此条失败路径，将异常交给调用方决定后续处理
                    raise

    # 业务意图：Finish a rejected preparation after its quota, cap and lease transaction rolled back.
    async def _fail_unstarted_request(
        self, command: PrepareAttemptCommand, *, code: str, service_tier_policy: dict | None = None
    ) -> None:
        """Finish a rejected preparation after its quota, cap and lease transaction rolled back."""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._session_factory() as session, session.begin():
            # 调用 _locked_request 获取 row，供后续业务分支继续处理。
            row = await self._locked_request(
                session,
                command.request.identity.enterprise_id,
                command.request.request_id,
            )
            # 根据 row.status == 'admitted' and row.billable_attempt_count < command.attempt_no 选择对应业务分支。
            if row.status == "admitted" and row.billable_attempt_count < command.attempt_no:
                # 准备 row.status，作为当前流程的中间状态或输出数据。
                row.status = "failed"
                # 准备 row.failure_code，作为当前流程的中间状态或输出数据。
                row.failure_code = code
                # 依据 service_tier_policy 区分处理路径，保证 _fail_unstarted_request 只执行适用分支
                if service_tier_policy is not None:
                    # 为 _fail_unstarted_request 固定 row.estimate_snapshot 的成员与顺序，后续处理以此集合为边界
                    row.estimate_snapshot = {
                        **dict(row.estimate_snapshot or {}),
                        "rejected_service_tier_policy": service_tier_policy,
                    }
                # 调用 _db 获取 row.completed_at，供后续业务分支继续处理。
                row.completed_at = _db(command.prepared_at)
                # 调用 flush 完成当前阶段的外部交互或状态处理。
                await session.flush()

    # 业务意图：事务内准备 attempt.
    async def _prepare_attempt_transaction(
        self,
        command: PrepareAttemptCommand,
        lease_grants: list[Any],
        *,
        excluded_account_ids: set[int] | None = None,
        selected_accounts: list[int] | None = None,
    ) -> tuple[GatewayAttemptState, bool]:
        """
        事务内准备 attempt.

        选账户 → 占 lease/窗口 → 写 ProviderAttempt → 生成 UpstreamDispatchCommand。
        账户切换时机在此按候选顺序与健康度决定。
        """
        # 准备 request_state，作为当前流程的中间状态或输出数据。
        request_state = command.request
        # attempt 必须继承 admission 阶段冻结的路由和用量输入，不能现场重建。
        if request_state.admission_context is None or request_state.pricing_input is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("request_admission_snapshot_missing", status_code=503)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._session_factory() as session, session.begin():
            # 先锁 request，再锁/查 attempt，保证序号和幂等判断使用同一事务视图。
            request = await self._locked_request(
                session, request_state.identity.enterprise_id, request_state.request_id
            )
            # 调用 _locked_attempt 获取 existing，供后续业务分支继续处理。
            existing = await self._prepared_attempt(
                session,
                request_state.identity.enterprise_id,
                request_state.request_id,
                command.attempt_no,
            )
            # 已存在 attempt 只允许幂等恢复，不重复占用账户/窗口。
            if existing is not None:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return attempt_state_from_model(
                    existing,
                    protocol=request.client_type,
                ), True
            # 只有 admitted 请求可以首次准备 provider attempt。
            if request.status != "admitted":
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError("gateway_request_not_dispatchable")
            # attempt 序号必须连续，阻止跳号或并发重复占用。
            if command.attempt_no != int(request.billable_attempt_count) + 1:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError("attempt_sequence_invalid")
            # 调用 _select_candidate 获取 candidate，供后续业务分支继续处理。
            routing_diagnostic: dict[str, str] = {}
            # 为 selection_started 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
            selection_started = perf_counter()
            # 异步调用完成后保留 candidate，供 _prepare_attempt_transaction 后续步骤使用
            candidate = await self._select_candidate(
                session,
                request,
                command.attempt_no,
                at=command.prepared_at,
                diagnostic=routing_diagnostic,
                excluded_account_ids=excluded_account_ids,
            )
            # 依据 selected_accounts 区分处理路径，保证 _prepare_attempt_transaction 只执行适用分支
            if selected_accounts is not None:
                # 通过 selected_accounts.append 维护 _prepare_attempt_transaction 的阶段集合，使后续成员处理基于最新状态
                selected_accounts.append(int(candidate["provider_account_id"]))
            # 保存 selection_ms 的阶段状态，供 _prepare_attempt_transaction 后续判断与输出复用
            selection_ms = (perf_counter() - selection_started) * 1000
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # Retries and account switches can only use route prices persisted by the original admission.
                snapshot = dict(request.estimate_snapshot or {})
                # 经 snapshot.get 取得 frozen_routes，供 _prepare_attempt_transaction 后续步骤使用
                frozen_routes = snapshot.get("admission_routes")
                # 候选集合不可缺失或摘要不符，错误必须在预留和上游网络调用之前终止。
                if not isinstance(frozen_routes, dict) or canonical_digest(frozen_routes) != snapshot.get(
                    "admission_routes_checksum"
                ):
                    # 终止 _prepare_attempt_transaction 此条失败路径，将异常交给调用方决定后续处理
                    raise GatewayStateError("payg_admission_snapshot_invalid", status_code=503)
                # 只恢复本次实际选中路线的准入快照，禁止借用其他候选的单价。
                route_key = (
                    f"{candidate['provider_id']}:{candidate['provider_account_id']}:{candidate['provider_model_id']}"
                )

                # 复用共享边界 app.domains.accounting.pricing_snapshot，避免在本模块复制其规则
                from app.domains.accounting.pricing_snapshot import expand_admission_route

                # 经 expand_admission_route 取得 frozen_route，供 _prepare_attempt_transaction 后续步骤使用
                frozen_route = expand_admission_route(frozen_routes, route_key)
                # 经 frozen_route.get 取得 policy，供 _prepare_attempt_transaction 后续步骤使用
                policy = frozen_route.get("service_tier_policy", {})
                # 依据 policy.get 区分处理路径，保证 _prepare_attempt_transaction 只执行适用分支
                if policy.get("action") == "block":
                    # 经 GatewayStateError 取得 blocked，供 _prepare_attempt_transaction 后续步骤使用
                    blocked = GatewayStateError(
                        "service_tier_blocked", status_code=403, message=policy.get("block_message")
                    )
                    # 经 dict 取得 blocked.service_tier_policy，供 _prepare_attempt_transaction 后续步骤使用
                    blocked.service_tier_policy = dict(policy)
                    # 终止 _prepare_attempt_transaction 此条失败路径，将异常交给调用方决定后续处理
                    raise blocked
                # Restore the admitted monetary or exempt snapshot without querying current pricing.
                pricing = FrozenAttemptPricing.from_json(frozen_route["pricing"])
                # A valid digest must also belong to this tenant, route, model and service tier.
                if (
                    pricing.rule.enterprise_id != request.enterprise_id
                    or pricing.rule.pricing_mode.value != frozen_route["mode"]
                    or pricing.route_key
                    != (
                        int(candidate["provider_id"]),
                        int(candidate["provider_account_id"]),
                        int(candidate["provider_model_id"]),
                        int(candidate["served_collection_id"]),
                        normalize_service_tier(policy.get("outgoing_tier"))
                        if policy and request.client_type.startswith("openai_")
                        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                        else str(request.normalized_service_tier),
                    )
                ):
                    # 终止 _prepare_attempt_transaction 此条失败路径，将异常交给调用方决定后续处理
                    raise GatewayStateError("payg_admission_snapshot_invalid", status_code=503)
            # A corrupted snapshot fails before reservation or upstream network IO.
            except GatewayStateError:
                # 终止 _prepare_attempt_transaction 此条失败路径，将异常交给调用方决定后续处理
                raise
            # 捕获此处列出的异常，按该分支的规则处理失败
            except (KeyError, TypeError, ValueError, RuntimeError) as error:
                # 规则解析错误在网络 IO 前转换为稳定的状态机错误。
                code = str(getattr(error, "code", "gateway_pricing_rule_invalid"))
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError(code, status_code=503) from None
            # candidate 来自 admission 冻结快照，并在 _select_candidate 中重新验证当前可用性。
            selected_account = await session.get(
                ProviderAccount,
                int(candidate["provider_account_id"]),
            )
            # 根据 selected_account is None 选择对应业务分支。
            if selected_account is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError("no_schedulable_account", status_code=503)

            # 复用共享边界 app.domains.accounting.response_affinity，避免在本模块复制其规则
            from app.domains.accounting.response_affinity import credential_identity

            # 异步调用完成后保留 response_credential，供 _prepare_attempt_transaction 后续步骤使用
            response_credential = await credential_identity(session, selected_account)
            # 用 response_credential、frozen_route.get 守住此处前置约束，不满足合法路径时立即拒绝继续
            if response_credential != frozen_route.get("credential_identity"):
                # 终止 _prepare_attempt_transaction 此条失败路径，将异常交给调用方决定后续处理
                raise GatewayStateError("attempt_credential_changed", status_code=409)
            # 经 BoolOp.get 取得 continuation，供 _prepare_attempt_transaction 后续步骤使用
            continuation = (request.routing_candidate_snapshot or {}).get("response_continuation")
            # 用 continuation、response_credential、continuation.get、frozen_route.g… 守住此处前置约束，不满足合法路径时立即拒绝继续
            if continuation and (
                continuation.get("credential_identity") != response_credential
                or continuation.get("endpoint_identity") != frozen_route.get("endpoint_identity")
                or continuation.get("upstream_model_name") != candidate.get("provider_model_name")
            ):
                # 终止 _prepare_attempt_transaction 此条失败路径，将异常交给调用方决定后续处理
                raise GatewayStateError("response_route_unavailable", status_code=409)
            # 调用 _resolve_cost 获取 (cost_version, cost_status)，供后续业务分支继续处理。
            cost_version, cost_status = await self._resolve_cost(
                session,
                enterprise_id=request.enterprise_id,
                account_scope_key=str(candidate["account_scope_key"]),
                account_id=int(candidate["provider_account_id"]),
                at=command.prepared_at,
            )
            # 准备 cost_id，作为当前流程的中间状态或输出数据。
            cost_id = int(cost_version.id) if cost_version is not None else None
            # 准备 product_version_id，作为当前流程的中间状态或输出数据。
            product_version_id = (
                int(cost_version.subscription_product_version_id)
                if cost_version is not None and cost_version.subscription_product_version_id is not None
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else None
            )
            # 准备 product_version，作为当前流程的中间状态或输出数据。
            product_version = None
            # subscription cost version 若存在，必须恢复到同一 provider/enterprise 产品。
            if product_version_id is not None:
                # 调用 get 获取 product_version，供后续业务分支继续处理。
                product_version = await session.get(
                    ProviderSubscriptionProductVersion,
                    product_version_id,
                )
                # 根据 product_version is None or int(product_version.provider_id) != int(selected_accou… 选择对应业务分支。
                if (
                    product_version is None
                    or int(product_version.provider_id) != int(selected_account.provider_id)
                    or int(product_version.enterprise_id or 0) != int(selected_account.enterprise_id or 0)
                ):
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise GatewayStateError(
                        "subscription_product_cost_version_mismatch",
                        status_code=503,
                    )
                # subscription cost mode 不能缺少对应产品版本。
            # 根据 cost_version is not None and cost_version.cost_mode == 'subscription' 选择对应业务分支。
            elif cost_version is not None and cost_version.cost_mode == "subscription":
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError(
                    "subscription_product_cost_version_missing",
                    status_code=503,
                )
            # 准备 estimate_snapshot，作为当前流程的中间状态或输出数据。
            estimate_snapshot: dict[str, object] = {
                "admission": request_state.pricing_input.to_json(),
                "attempt_pricing": pricing.to_snapshot(),
            }
            # 调用 dict 获取 request_snapshot，供后续业务分支继续处理。
            request_snapshot = dict(request.estimate_snapshot or {})
            # 依据 request_snapshot.get 区分处理路径，保证 _prepare_attempt_transaction 只执行适用分支
            if request_snapshot.get("overdraft") is not None:
                # 经 dict 取得 estimate_snapshot['overdraft']，供 _prepare_attempt_transaction 后续步骤使用
                estimate_snapshot["overdraft"] = dict(request_snapshot["overdraft"])
            # 调用 get 获取 cycle_id，供后续业务分支继续处理。
            cycle_id = request_snapshot.get("quota_cycle_id")
            # 配额周期 id 和 active 状态是本次预留的资金边界。
            if cycle_id is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError("quota_cycle_unavailable", status_code=409)
            # 调用 get 获取 cycle，供后续业务分支继续处理。
            repository = SqlAlchemyGovernanceRepository(session)
            cycle = await repository.cycle(request.enterprise_id, int(cycle_id), lock=True)
            budget_time = await repository.database_time()
            if (
                cycle is None
                or cycle.quota_account_id != request.quota_account_id
                or not cycle_is_open(cycle, budget_time)
            ):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError("quota_cycle_unavailable", status_code=409)
            # 调用 get 获取 raw_expiry，供后续业务分支继续处理。
            raw_expiry = request_snapshot.get("reservation_expires_at")
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 _utc 获取 expires_at，供后续业务分支继续处理。
                expires_at = _utc(datetime.fromisoformat(str(raw_expiry)))
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except (TypeError, ValueError):
                # 预留期限来自准入快照，无法解析时拒绝而不使用当前时间猜测。
                raise GatewayStateError("reservation_expiry_invalid", status_code=503) from None
            # Hash the already selected outbound model before quota reservation holds the shared account mutex.
            # These deterministic values need no balance/ledger state and remain in the same rollback boundary.
            payload_digest = outbound_payload_hash(
                {**command.outbound_body, "model": str(candidate["provider_model_name"])}
            )
            # 经 upstream_idempotency_key 取得 upstream_key，供 _prepare_attempt_transaction 后续步骤使用
            upstream_key = upstream_idempotency_key(request.request_id, command.attempt_no, payload_digest)
            # Load policy metadata in the existing transaction before taking the shared quota mutex.
            # This does not cache balances or change quota -> cap -> window -> Redis lease write ordering.
            cap_repository = SqlAlchemyProviderCapRepository(session)
            # 异步调用完成后保留 cap_policy，供 _prepare_attempt_transaction 后续步骤使用
            issuance = cycle.cycle_key.startswith("issuance:")
            cap_policy = await self._provider_cap_policy(
                session,
                cap_repository,
                enterprise_id=request.enterprise_id,
                access_key_id=request.access_key_id,
                department_id=request.user_primary_department_id,
                cycle_key=_utc(budget_time if issuance else cycle.period_start).isoformat(),
            )
            # Actual window reservation still locks and checks these expected versions at its original boundary.
            policies = await self._window_policies(
                session,
                scope_key=str(candidate["account_scope_key"]),
                account_id=int(candidate["provider_account_id"]),
            )
            # 先创建 route-bound quota reservation，再创建 provider cap/window/lease。
            # Observe this operation inside its existing transaction and cancellation boundary.
            with performance.phase("quota.reserve"):
                # 异步调用完成后保留 reservation，供 _prepare_attempt_transaction 后续步骤使用
                reservation = await QuotaLedgerService(SqlAlchemyGovernanceRepository(session)).create_reservation(
                    ReservationAuthorization(
                        enterprise_id=request.enterprise_id,
                        request_id=request.request_id,
                        attempt_no=command.attempt_no,
                        quota_account_id=_require_int(request.quota_account_id, "quota_account_id"),
                        access_key_id=request.access_key_id,
                        estimated_quota_eq=pricing.quota_eq_amount,
                        pricing_rule_id=pricing.rule.id,
                        pricing_rule_checksum=pricing.rule.checksum,
                        provider_id=pricing.provider_id,
                        provider_account_id=pricing.provider_account_id,
                        provider_model_id=pricing.provider_model_id,
                        requested_collection_id=pricing.collection_id,
                        service_tier=pricing.service_tier,
                        estimate_snapshot=estimate_snapshot,
                        max_billable_attempts=1,
                        expires_at=expires_at,
                        quota_cycle_id=int(cycle.id),
                    )
                )
            # Freeze the cap mode at first preparation; later configuration cannot silently change a retry.
            cap_mode = "configured" if cap_policy is not None else "default_key_quota"
            # 经 request_snapshot.get 取得 prior_cap_mode，供 _prepare_attempt_transaction 后续步骤使用
            prior_cap_mode = request_snapshot.get("provider_cap_mode")
            # 用 prior_cap_mode、cap_mode 守住此处前置约束，不满足合法路径时立即拒绝继续
            if prior_cap_mode is not None and prior_cap_mode != cap_mode:
                # 终止 _prepare_attempt_transaction 此条失败路径，将异常交给调用方决定后续处理
                raise GatewayStateError("provider_cap_configuration_changed", status_code=409)
            # 为 _prepare_attempt_transaction 固定 request.estimate_snapshot 的成员与顺序，后续处理以此集合为边界
            request.estimate_snapshot = {**request_snapshot, "provider_cap_mode": cap_mode}
            # 调用 reserve 完成当前阶段的外部交互或状态处理。
            await ProviderCapReservationService(cap_repository).reserve(
                ReserveProviderCapCommand(
                    enterprise_id=request.enterprise_id,
                    access_key_id=request.access_key_id,
                    quota_cycle_id=cycle.id,
                    cycle_key=reservation_boundary(_utc(cycle.period_start), cap_policy, issuance=issuance),
                    provider_id=int(candidate["provider_id"]),
                    request_id=request.request_id,
                    attempt_no=command.attempt_no,
                    policy=cap_policy,
                    cycle_issued_quota_eq=Decimal(cycle.credited_quota_eq),
                    cycle_exemption_quota_eq=Decimal("0"),
                    default_overdraft_quota_eq=Decimal(
                        str((request_snapshot.get("overdraft") or {}).get("limit_quota_eq", "0"))
                        if cap_policy is None
                        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                        else "0"
                    ),
                    authorized_quota_eq=pricing.quota_eq_amount,
                    expires_at=command.prepared_at + timedelta(seconds=settings.GATEWAY_RESOURCE_LEASE_SECONDS),
                ),
                issuance=issuance,
            )
            # 调用 ProviderAttempt 获取 attempt，供后续业务分支继续处理。
            attempt = ProviderAttempt(
                enterprise_id=request.enterprise_id,
                request_id=request.request_id,
                attempt_no=command.attempt_no,
                provider_id=int(candidate["provider_id"]),
                provider_scope_key=str(candidate["provider_scope_key"]),
                account_id=int(candidate["provider_account_id"]),
                account_scope_key=str(candidate["account_scope_key"]),
                provider_model_id=int(candidate["provider_model_id"]),
                target_pool_id=int(candidate["target_pool_id"]),
                route_target_id=str(candidate["target_id"]),
                collection_version=int(candidate["collection_version"]),
                account_model_binding_id=int(candidate["account_model_binding_id"]),
                collection_source_id=int(candidate["collection_source_id"]),
                remote_model_id=str(candidate["provider_model_name"]),
                served_collection_id=int(candidate["served_collection_id"]),
                valuation_model_id=pricing.collection_id,
                quota_reservation_id=reservation.id,
                quota_eq_pricing_rule_id=pricing.rule.id,
                pricing_rule_checksum=pricing.rule.checksum,
                pricing_snapshot={
                    **pricing.to_snapshot(),
                    "protocol": request.client_type,
                    "provider_cap_mode": cap_mode,
                    "upstream_model_name": str(candidate["provider_model_name"]),
                    "routing_diagnostic": {**routing_diagnostic, "selection_ms": selection_ms},
                    "protocol_headers": frozen_route.get("protocol_headers", {}),
                    "credential_identity": response_credential,
                    "target_pool_id": int(candidate["target_pool_id"]),
                    "target_id": str(candidate["target_id"]),
                    "account_model_binding_id": int(candidate["account_model_binding_id"]),
                    "collection_source_id": int(candidate["collection_source_id"]),
                    "binding_endpoint_identity": candidate["endpoint_identity"],
                    "response_store": command.outbound_body.get("store") is not False,
                    **({"service_tier_policy": policy} if policy else {}),
                    **(
                        {"response_tier_contract": frozen_route["response_tier_contract"]}
                        if "response_tier_contract" in frozen_route
                        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                        else {}
                    ),
                    **(
                        {"endpoint_identity": frozen_route["endpoint_identity"]}
                        if "endpoint_identity" in frozen_route
                        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                        else {}
                    ),
                },
                estimated_quota_eq=pricing.quota_eq_amount,
                status="prepared",
                cost_version_id_at_dispatch=cost_id,
                cost_resolution_status=cost_status,
                may_have_consumed=False,
                reconciliation_required=False,
                upstream_idempotency_key=upstream_key,
                outbound_payload_hash=payload_digest,
                prepared_at=_db(command.prepared_at),
                heartbeat_at=_db(command.prepared_at),
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            session.add(attempt)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await session.flush()
            # 有窗口策略时同步创建账户窗口预留；没有策略则跳过窗口服务。
            if policies:
                # 调用 reserve 完成当前阶段的外部交互或状态处理。
                await WindowReservationService(SqlAlchemyWindowReservationRepository(session)).reserve(
                    ReserveWindowsCommand(
                        enterprise_id=(None if attempt.account_scope_key == "system" else request.enterprise_id),
                        scope_key=attempt.account_scope_key,
                        account_id=attempt.account_id,
                        request_id=request.request_id,
                        attempt_no=attempt.attempt_no,
                        estimated_quota_eq={window_type: pricing.quota_eq_amount for window_type in policies},
                        now=command.prepared_at,
                        expires_at=command.prepared_at + timedelta(seconds=settings.GATEWAY_RESOURCE_LEASE_SECONDS),
                        expected_policy_versions=policies,
                    )
                )
            # 准备 request.billable_attempt_count，作为当前流程的中间状态或输出数据。
            request.billable_attempt_count = attempt.attempt_no
            # 准备 request.estimated_quota_eq，作为当前流程的中间状态或输出数据。
            request.estimated_quota_eq = pricing.quota_eq_amount
            # 准备 request.status，作为当前流程的中间状态或输出数据。
            request.status = "reserved"
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await session.flush()
            # 最后占用账户并发 lease；slot grant 记录到外层用于异常补偿。
            # Observe this operation inside its existing transaction and cancellation boundary.
            with performance.phase("provider.slot"):
                # 异步调用完成后保留 lease_grant，供 _prepare_attempt_transaction 后续步骤使用
                lease_grant = await self._lease_manager(session).acquire(
                    AcquireAccountLeaseCommand(
                        enterprise_id=(None if attempt.account_scope_key == "system" else request.enterprise_id),
                        scope_key=attempt.account_scope_key,
                        account_id=attempt.account_id,
                        request_id=request.request_id,
                        attempt_no=attempt.attempt_no,
                        lease_id=self._lease_id(
                            attempt.account_scope_key,
                            request.request_id,
                            attempt.attempt_no,
                            attempt.account_id,
                        ),
                        max_concurrency=int(candidate["max_concurrency"]),
                        now=command.prepared_at,
                        expires_at=command.prepared_at + timedelta(seconds=settings.GATEWAY_RESOURCE_LEASE_SECONDS),
                    )
                )
            # 调用 append 完成当前阶段的外部交互或状态处理。
            lease_grants.append(lease_grant)
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return attempt_state_from_model(
                attempt,
                protocol=request.client_type,
            ), False

    # 业务意图：标记 dispatching 与 may_have_consumed。
    async def mark_dispatching(self, attempt: GatewayAttemptState, *, at: datetime) -> GatewayAttemptState:
        """标记 dispatching 与 may_have_consumed。"""
        # 调用 mark_dispatching 获取 row，供后续业务分支继续处理。
        row = await self._attempt_port.mark_dispatching(
            enterprise_id=self._enterprise(attempt),
            request_id=attempt.request_id,
            attempt_no=attempt.attempt_no,
            at=at,
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return attempt_state_from_model(
            row,
            protocol=str(attempt.protocol),
        )

    # 业务意图：刷新 attempt/lease 心跳。
    async def heartbeat(self, attempt: GatewayAttemptState, *, at: datetime) -> GatewayAttemptState:
        """刷新 attempt/lease 心跳。"""
        # A production heartbeat requires Redis ownership; it must never fall back to SQL-only renewal.
        if self._slot_backend is None:
            # 终止 heartbeat 此条失败路径，将异常交给调用方决定后续处理
            raise AccountLeaseBackendUnavailableError("distributed slot backend is not configured")
        # One transaction preserves lock order and renews existing ownership without replaying acquisition.
        row = await self._attempt_port.heartbeat(
            enterprise_id=self._enterprise(attempt),
            request_id=attempt.request_id,
            attempt_no=attempt.attempt_no,
            at=at,
            slot_backend=self._slot_backend,
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return attempt_state_from_model(
            row,
            protocol=str(attempt.protocol),
        )

    # 业务意图：写入 raw usage 证据，请求置 accounting_pending。
    async def persist_attempt_evidence(
        self,
        request: GatewayRequestState,
        attempt: GatewayAttemptState,
        evidence: DispatchEvidence,
        *,
        at: datetime,
    ) -> tuple[GatewayRequestState, GatewayAttemptState]:
        """写入 raw usage 证据，请求置 accounting_pending。"""
        # 调用 persist_attempt_evidence 获取 row，供后续业务分支继续处理。
        row = await self._attempt_port.persist_attempt_evidence(
            enterprise_id=request.identity.enterprise_id,
            request_id=request.request_id,
            attempt_no=attempt.attempt_no,
            evidence=evidence,
            at=at,
            # Carry the measured network interval into the evidence transaction.
            latency_ms=attempt.latency_ms,
            # 将领取版本传到真正持有数据库行锁的写入边界。
            expected_recovery_version=attempt.recovery_version,
            enqueue_settlement=self.defer_settlement,
            terminal_hook=self._handoff_terminal,
        )
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 self.release_execution_resources 完成 persist_attempt_evidence 此阶段的边界操作
            await self.release_execution_resources(attempt, at=at)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except Exception as error:
            # The durable consumer and existing lease TTL still own cleanup after a backend outage.
            # Never roll back acknowledged evidence or turn a successful upstream call into zero usage.
            import logging

            # 记录 persist_attempt_evidence 此路径的可观察结果，供问题定位与运行追踪使用
            logging.getLogger(__name__).error(
                "gateway_execution_release_deferred request_id=%s attempt_no=%s error_code=%s",
                attempt.request_id,
                attempt.attempt_no,
                getattr(error, "code", type(error).__name__),
            )
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._session_factory() as session:
            # 调用 _locked_request 获取 request_row，供后续业务分支继续处理。
            request_row = await self._locked_request(
                session, request.identity.enterprise_id, request.request_id, lock=False
            )
            # 调用 _quota_by_request 获取 reservation，供后续业务分支继续处理。
            reservation = await self._quota_by_request(
                session,
                request.identity.enterprise_id,
                request.request_id,
                attempt.attempt_no,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (
            replace(request_state_from_model(request_row, reservation), response_snapshot=evidence.payload),
            replace(
                attempt_state_from_model(
                    row,
                    protocol=str(attempt.protocol),
                ),
                response_snapshot=evidence.payload,
                # 证据写入递增版本，后续入账沿用新领取版本。
                recovery_version=row.version,
            ),
        )

    async def _handoff_terminal(
        self,
        session: AsyncSession,
        request: GatewayRequest,
        attempt: ProviderAttempt,
        evidence: DispatchEvidence,
        *,
        at: datetime,
    ) -> None:
        """Retain actual financial exposure and release only execution ownership, atomically with evidence."""

        # 复用共享边界 app.domains.accounting.gateway_settlement，避免在本模块复制其规则
        from app.domains.accounting.gateway_settlement import retain_supply_liability, terminal_amount

        # 复用共享边界 app.domains.governance.ledger，避免在本模块复制其规则
        from app.domains.governance.ledger import retain_pending_liability

        # 异步调用完成后保留 reservation，供 _handoff_terminal 后续步骤使用
        reservation = await self._locked_quota(session, request.enterprise_id, request.request_id, attempt.attempt_no)
        # 经 terminal_amount 取得 amount，供 _handoff_terminal 后续步骤使用
        amount = terminal_amount(request, attempt, evidence, at=at)
        # 等待 retain_pending_liability 完成 _handoff_terminal 此阶段的边界操作
        await retain_pending_liability(session, reservation, amount, at)
        # 等待 retain_supply_liability 完成 _handoff_terminal 此阶段的边界操作
        await retain_supply_liability(session, attempt, amount)
        # Response identity is already written by the evidence port. Session stickiness must also
        # be committed before a caller can immediately continue its successful conversation.
        await self._remember_successful_route(session, request, attempt, evidence, final_attempt=True, at=at)

    async def release_execution_resources(self, attempt: GatewayAttemptState, *, at: datetime) -> None:
        """Release execution slots after durable evidence; retain cap/window/quota financial holds."""
        # 将数据库操作限定在 self._session_factory(), session.begin() 的生命周期内，由上下文完成退出处理
        async with self._session_factory() as session, session.begin():
            # 等待 self._locked_request 完成 release_execution_resources 此阶段的边界操作
            await self._locked_request(session, self._enterprise(attempt), attempt.request_id)
            # 异步调用完成后保留 row，供 release_execution_resources 后续步骤使用
            row = await self._locked_attempt(session, self._enterprise(attempt), attempt.request_id, attempt.attempt_no)
            # 依据 row.status 区分处理路径，保证 release_execution_resources 只执行适用分支
            if row.status in {"succeeded", "partial"}:
                # 等待 self._release_lease 完成 release_execution_resources 此阶段的边界操作
                await self._release_lease(session, row, at=at)

    # 恢复副作用在行锁内校验领取版本。
    @staticmethod
    def _check_recovery_claim(row: ProviderAttempt, attempt: GatewayAttemptState) -> None:
        """Reject stale recovery snapshots under the attempt row lock."""
        # 所有恢复副作用均在检查之后，版本由心跳、派发和终态写入共同推进。
        if attempt.recovery_version is not None and row.version != attempt.recovery_version:
            # 终止 _check_recovery_claim 此条失败路径，将异常交给调用方决定后续处理
            raise GatewayStateError("recovery_claim_lost")

    # 额度结算：写不可变 UsageFact，确认/调整预冻结，保留供应结算的恢复入口。
    async def account_usage(
        self,
        request: GatewayRequestState,
        attempt: GatewayAttemptState,
        evidence: DispatchEvidence,
        *,
        final_attempt: bool,
        at: datetime,
    ) -> tuple[GatewayRequestState, GatewayAttemptState, Decimal]:
        """
        用量入账并结算预冻结额度.

        调用会计应用服务写 UsageFact，释放/确认 reservation，推进请求终态。
        """
        # 入账必须携带终态 normalization；没有 provider usage 不能确认金额。
        if evidence.normalization is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("usage_evidence_missing")
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._session_factory() as session, session.begin():
            # 调用 _locked_request 获取 request_row，供后续业务分支继续处理。
            request_row = await self._locked_request(session, request.identity.enterprise_id, request.request_id)
            # 调用 _locked_attempt 获取 attempt_row，供后续业务分支继续处理。
            attempt_row = await self._locked_attempt(
                session, request.identity.enterprise_id, request.request_id, attempt.attempt_no
            )
            # 调用 _locked_quota 获取 reservation，供后续业务分支继续处理。
            # 写入前核对领取版本，旧恢复者不能释放或覆盖新状态。
            self._check_recovery_claim(attempt_row, attempt)
            # 异步调用完成后保留 reservation，供 account_usage 后续步骤使用
            reservation = await self._locked_quota(
                session,
                request.identity.enterprise_id,
                request.request_id,
                attempt.attempt_no,
            )
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 从 attempt 快照恢复冻结定价，不重新解析当前生效规则。
                if attempt_row.pricing_snapshot is None:
                    # 终止 account_usage 此条失败路径，将异常交给调用方决定后续处理
                    raise TypeError("frozen_pricing_snapshot_invalid")
                # 经 FrozenAttemptPricing.from_snapshot 取得 pricing，供 account_usage 后续步骤使用
                pricing = FrozenAttemptPricing.from_snapshot(dict(attempt_row.pricing_snapshot))
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except (KeyError, TypeError, ValueError, RuntimeError) as error:
                # 快照损坏时停止结算，避免用猜测价格写入 UsageFact。
                code = str(getattr(error, "code", "frozen_pricing_snapshot_invalid"))
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError(code, status_code=503) from None
            # pricing rule 必须同时匹配 attempt 与 quota reservation 的 id/checksum。
            if (
                pricing.rule.id != attempt_row.quota_eq_pricing_rule_id
                or pricing.rule.checksum != attempt_row.pricing_rule_checksum
                or pricing.rule.id != reservation.pricing_rule_id
                or pricing.rule.checksum != reservation.pricing_rule_checksum
            ):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError("frozen_pricing_rule_mismatch", status_code=409)
            # 调用 _alias_from_json 获取 alias，供后续业务分支继续处理。
            assert request_row.estimate_snapshot is not None
            # 经 _alias_from_json 取得 alias，供 account_usage 后续步骤使用
            alias = _alias_from_json(dict(request_row.estimate_snapshot["collection_alias"]))
            # 调用 _collection_identity 获取 served，供后续业务分支继续处理。
            served = alias.collection
            # 调用 UsageFactContext 获取 context，供后续业务分支继续处理。
            tier_observation = dict((attempt_row.raw_usage_snapshot or {}).get("service_tier_observation") or {})
            # 经 dict 取得 tier_policy，供 account_usage 后续步骤使用
            tier_policy = dict(attempt_row.pricing_snapshot.get("service_tier_policy") or {})
            # 经 reconcile_service_tier 取得 (billing_tier, tier_reason)，供 account_usage 后续步骤使用
            billing_tier, tier_reason = reconcile_service_tier(
                pricing.service_tier,
                tier_observation,
                attempt_row.pricing_snapshot.get("response_tier_contract", "opaque"),
            )
            # 依据 request_row.client_type.startswith 区分处理路径，保证 account_usage 只执行适用分支
            if not request_row.client_type.startswith("openai_"):
                # 为 account_usage 固定 (billing_tier, tier_reason) 的成员与顺序，后续处理以此集合为边界
                billing_tier, tier_reason = pricing.service_tier, "non_openai_contract"
            # 经 pricing.for_service_tier 取得 selected_pricing，供 account_usage 后续步骤使用
            selected_pricing = pricing.for_service_tier(billing_tier)
            # 依据 selected_pricing.service_tier、billing_tier 区分处理路径，保证 account_usage 只执行适用分支
            if selected_pricing.service_tier != billing_tier:
                # 为 account_usage 固定 (billing_tier, tier_reason) 的成员与顺序，后续处理以此集合为边界
                billing_tier, tier_reason = pricing.service_tier, "frozen_downgrade_unavailable"
            # 经 UsageFactContext 取得 context，供 account_usage 后续步骤使用
            context = UsageFactContext(
                enterprise_id=request_row.enterprise_id,
                request_id=request_row.request_id,
                provider_attempt_id=attempt_row.id,
                quota_reservation_id=reservation.id,
                scope=_scope_from_json(request_row.scope_snapshot),
                provider_id=attempt_row.provider_id,
                provider_scope_key=attempt_row.provider_scope_key,
                provider_account_id=attempt_row.account_id,
                account_scope_key=attempt_row.account_scope_key,
                client_type=request_row.client_type,
                routing_snapshot={
                    **dict(request_row.routing_candidate_snapshot or {}),
                    **(
                        {"trace_id": request_row.estimate_snapshot["trace_id"]}
                        if isinstance(request_row.estimate_snapshot.get("trace_id"), str)
                        and request_row.estimate_snapshot["trace_id"]
                        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                        else {}
                    ),
                    "actual_target_id": attempt_row.route_target_id,
                    "actual_pool_id": attempt_row.target_pool_id,
                    "collection_version": attempt_row.collection_version,
                    "account_model_binding_id": attempt_row.account_model_binding_id,
                    "collection_source_id": attempt_row.collection_source_id,
                    "remote_model_id": attempt_row.remote_model_id,
                },
                model_identity=ModelIdentitySnapshot(
                    requested_model_raw=request_row.requested_model_raw,
                    collection_alias=alias,
                    served_collection=served,
                    valuation_model=served,
                ),
                normalized_service_tier=billing_tier,
                # 目录 ID 仅供事实审计；金额依据完整冻结快照，不重新查询该目录。
                quota_eq_rate_catalog_id=pricing.rule.catalog_snapshot.get("id"),
                stream=bool(request_row.stream),
                cost_version_id_at_dispatch=attempt_row.cost_version_id_at_dispatch,
            )
            # 调用 _utc 获取 accounted_at，供后续业务分支继续处理。
            accounted_at = _utc(attempt_row.terminal_at or at)
            # 入账只能使用已经持久化的原始证据，不直接信任本次内存对象。
            if attempt_row.raw_usage_snapshot is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError("persisted_usage_evidence_missing", status_code=503)
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 按 dispatch 时冻结的 pricing mode 重新归一化 raw usage。
                normalization = normalize_raw_usage(
                    RawUsageSnapshot.from_json(dict(attempt_row.raw_usage_snapshot)),
                )
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except (TypeError, ValueError) as error:
                # 已落库但无法按冻结规则复算时，保留状态机错误供恢复处理。
                raise GatewayStateError(
                    "persisted_usage_evidence_invalid",
                    status_code=503,
                ) from error
            # 调用 build_governance_usage_fact 获取 fact，供后续业务分支继续处理。
            fact = build_governance_usage_fact(
                RecordGovernanceUsageCommand(
                    context=context,
                    normalization=normalization,
                    pricing=pricing,
                    billing_service_tier=billing_tier,
                    usage_quality=UsageQuality.EXACT,
                    evidence_mode=EvidenceMode.RESPONSE_USAGE,
                    evidence_snapshot={
                        "service_tier": {
                            "client": request_row.estimate_snapshot.get("client_service_tier"),
                            "policy": tier_policy,
                            "response_observation": tier_observation,
                            "billing_tier": billing_tier,
                            "reason": tier_reason,
                            "price_source": selected_pricing.rule.catalog_snapshot.get("tier_price_source"),
                            "tier_multiplier": selected_pricing.rule.catalog_snapshot.get("tier_multiplier"),
                            "response_contract": attempt_row.pricing_snapshot.get("response_tier_contract", "opaque"),
                        },
                        "raw_usage_hash": attempt_row.raw_usage_hash,
                        "upstream_request_id": attempt_row.upstream_request_id,
                        "status_code": attempt_row.status_code,
                    },
                    accounted_at=accounted_at,
                )
            )
            # 调用 SqlAlchemyAccountingRepository 获取 repository，供后续业务分支继续处理。
            repository = SqlAlchemyAccountingRepository(session)
            # 调用 get_fact_by_key 获取 existing，供后续业务分支继续处理。
            existing = await repository.get_fact_by_key(request_row.enterprise_id, fact.fact_key)
            # 准备 fact_replayed，作为当前流程的中间状态或输出数据。
            fact_replayed = existing is not None
            # UsageFact 按 fact_key 幂等；同 key 不同 payload 视为账务冲突。
            if existing is not None:
                # 根据 existing.fact_payload_hash != fact.fact_payload_hash 选择对应业务分支。
                if existing.fact_payload_hash != fact.fact_payload_hash:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise GatewayStateError("usage_fact_payload_conflict")
                # 准备 fact，作为当前流程的中间状态或输出数据。
                fact = existing
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 调用 append_fact 获取 fact，供后续业务分支继续处理。
                fact = await repository.append_fact(fact)
            # 准备 usage_record_id，作为当前流程的中间状态或输出数据。
            usage_record_id = fact.id
            # 没有主键无法把账务事实绑定到 reservation settlement。
            if usage_record_id is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError("usage_fact_id_missing", status_code=503)
            # 调用 settle 完成当前阶段的外部交互或状态处理。
            await QuotaLedgerService(SqlAlchemyGovernanceRepository(session)).settle(
                request_row.enterprise_id,
                SettlementInstruction(
                    reservation_id=reservation.id,
                    usage_record_id=int(usage_record_id),
                    quota_eq_amount=fact.quota_eq_amount,
                    final_attempt=True,
                    occurred_at=accounted_at,
                ),
            )
            # 调用 append_outbox 完成当前阶段的外部交互或状态处理。
            await ensure_usage_outbox(repository, fact, replayed=fact_replayed)
            # 只有首次写入 UsageFact 才增加请求累计值，幂等重放不重复累计。
            if not fact_replayed:
                # 准备 request_row.accumulated_quota_eq，作为当前流程的中间状态或输出数据。
                request_row.accumulated_quota_eq = Decimal(request_row.accumulated_quota_eq) + fact.quota_eq_amount
            # 准备 request_row.status，作为当前流程的中间状态或输出数据。
            # 供应结算尚未提交，必须继续对恢复扫描可见。
            request_row.status = "accounting_pending"
            # 调用 _db 获取 request_row.accounted_at，供后续业务分支继续处理。
            request_row.accounted_at = _db(accounted_at)
            # 准备 request_row.completed_at，作为当前流程的中间状态或输出数据。
            request_row.completed_at = _db(accounted_at) if final_attempt else None
            # 准备 attempt_row.status，作为当前流程的中间状态或输出数据。
            attempt_row.status = "succeeded"
            # 调用 _db 获取 attempt_row.terminal_at，供后续业务分支继续处理。
            attempt_row.terminal_at = _db(accounted_at)
            # Both normal and streamed successes reach this persisted transaction.
            # New handoffs evaluated the original terminal payload/cancellation flag atomically.
            # A recovered evidence object intentionally omits that payload and cannot reclassify success.
            if attempt_row.settlement_status is None:
                # 等待 self._remember_successful_route 完成 account_usage 此阶段的边界操作
                await self._remember_successful_route(
                    session, request_row, attempt_row, evidence, final_attempt=final_attempt, at=accounted_at
                )
            # flush 后从 ORM 重新映射，返回包含最新 request/attempt 版本的状态。
            # 入账完成会推进版本，旧恢复快照即使证据相同也不能继续改写。
            attempt_row.version += 1
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await session.flush()
            # 调用 request_state_from_model 获取 request_result，供后续业务分支继续处理。
            request_result = request_state_from_model(request_row, reservation)
            # 调用 attempt_state_from_model 获取 attempt_result，供后续业务分支继续处理。
            attempt_result = attempt_state_from_model(
                attempt_row,
                protocol=request_row.client_type,
            )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return (
                replace(request_result, response_snapshot=evidence.payload),
                replace(
                    attempt_result,
                    response_snapshot=evidence.payload,
                    recovery_version=attempt_row.version if attempt.recovery_version is not None else None,
                ),
                fact.quota_eq_amount,
            )

    # 仅成功完成的请求在同一结算事务内更新会话偏好。
    async def _remember_successful_route(
        self,
        session: AsyncSession,
        request: GatewayRequest,
        attempt: ProviderAttempt,
        evidence: DispatchEvidence,
        *,
        final_attempt: bool,
        at: datetime,
    ) -> None:
        """Bind only a completed successful response, in the same transaction as its usage fact."""
        # Usage can also be billed on an error; status alone on ProviderAttempt is insufficient.
        if not final_attempt or evidence.cancelled_upstream or evidence.status_code is None:
            # 在 _remember_successful_route 此路径结束处理，避免落入后续不适用的操作
            return
        # 根据 evidence.status_code 识别可提前完成的路径，避免继续执行后续步骤
        if not 200 <= evidence.status_code < 300:
            # 在 _remember_successful_route 此路径结束处理，避免落入后续不适用的操作
            return
        # 根据 isinstance、evidence.payload、Mapping、evidence.payload.get 识别可提前完成的路径，避免继续执行后续步骤
        if isinstance(evidence.payload, Mapping) and (
            evidence.payload.get("error") or evidence.payload.get("status") in {"failed", "incomplete", "cancelled"}
        ):
            # 在 _remember_successful_route 此路径结束处理，避免落入后续不适用的操作
            return
        # The frozen pool scope must agree with the dispatched account before touching its binding.
        route = StickyRoute.from_snapshot(
            dict(request.routing_candidate_snapshot or {}), pool_id=attempt.target_pool_id
        )
        # 根据 route、route.scope_key、attempt.account_scope_key 识别可提前完成的路径，避免继续执行后续步骤
        if route is None or route.scope_key != attempt.account_scope_key:
            # 在 _remember_successful_route 此路径结束处理，避免落入后续不适用的操作
            return
        # 等待 save_sticky_binding 完成 _remember_successful_route 此阶段的边界操作
        await save_sticky_binding(session, route, account_id=attempt.account_id, at=at)

    # 确认未消费时释放预留与供应占用，不创建或续期会话绑定。
    async def finish_without_usage(
        self,
        request: GatewayRequestState,
        attempt: GatewayAttemptState,
        *,
        final_attempt: bool,
        at: datetime,
    ) -> tuple[GatewayRequestState, GatewayAttemptState]:
        """确认未消费路径：释放预留与供应占用。"""
        # 通过同一事务锁 request/attempt/quota，确保释放与状态推进不可分离。
        async with self._session_factory() as session, session.begin():
            # 调用 _locked_request 获取 request_row，供后续业务分支继续处理。
            request_row = await self._locked_request(session, request.identity.enterprise_id, request.request_id)
            # 调用 _locked_attempt 获取 attempt_row，供后续业务分支继续处理。
            attempt_row = await self._locked_attempt(
                session, request.identity.enterprise_id, request.request_id, attempt.attempt_no
            )
            # 调用 _locked_quota 获取 reservation，供后续业务分支继续处理。
            # 写入前核对领取版本，旧恢复者不能释放或覆盖新状态。
            self._check_recovery_claim(attempt_row, attempt)
            # 同一种已完成的无用量结论允许只读重放，不再次释放资源或改写计时。
            if attempt_row.status in {"cancelled", "failed_pre_first_byte"}:
                # 异步调用完成后保留 reservation，供 finish_without_usage 后续步骤使用
                reservation = await self._locked_quota(
                    session,
                    request.identity.enterprise_id,
                    request.request_id,
                    attempt.attempt_no,
                )
                # 将 request_state_from_model、request_row、reservation、atte… 交还调用方，作为 finish_without_usage 的处理结果
                return (
                    request_state_from_model(request_row, reservation),
                    attempt_state_from_model(
                        attempt_row,
                        protocol=request_row.client_type,
                    ),
                )
            # 已有确定终态时，不允许晚到的无用量或未知结果降级状态。
            if attempt_row.status not in {"prepared", "dispatching", "unknown_usage"}:
                # 终止 finish_without_usage 此条失败路径，将异常交给调用方决定后续处理
                raise GatewayStateError(
                    "recovery_claim_lost" if attempt.recovery_version is not None else "attempt_already_terminal"
                )
            # 异步调用完成后保留 reservation，供 finish_without_usage 后续步骤使用
            reservation = await self._locked_quota(
                session,
                request.identity.enterprise_id,
                request.request_id,
                attempt.attempt_no,
            )
            # 先释放 cap/window/lease，再释放 QUOTA-EQ reservation。
            await self._release_supply_rows(session, attempt_row, at=at)
            # 调用 release_reservation 完成当前阶段的外部交互或状态处理。
            await QuotaLedgerService(SqlAlchemyGovernanceRepository(session)).release_reservation(
                enterprise_id=request_row.enterprise_id,
                reservation_id=reservation.id,
                reason=QuotaReservationReleaseReason.GATEWAY_NO_USAGE.value,
                occurred_at=at,
            )
            # 准备 attempt_row.status，作为当前流程的中间状态或输出数据。
            attempt_row.status = "cancelled" if attempt_row.status == "prepared" else "failed_pre_first_byte"
            # 准备 attempt_row.may_have_consumed，作为当前流程的中间状态或输出数据。
            attempt_row.may_have_consumed = False
            # 确认未消费后清除未知债务标记，满足 deadline 必须伴随可能消费的数据库约束。
            attempt_row.unknown_usage_deadline_at = None
            # 保存 attempt_row.reconciliation_required 的阶段状态，供 finish_without_usage 后续判断与输出复用
            attempt_row.reconciliation_required = False
            # Release/recovery replays cannot replace the first observed network end or its duration.
            record_attempt_timing(attempt_row, at=at, latency_ms=attempt.latency_ms)
            # final_attempt 决定请求释放后终态，重试 attempt 则回到 admitted。
            request_row.status = "released" if final_attempt else "admitted"
            if attempt.failure_code:
                attempt_row.error_code = attempt.failure_code[:64]
                if final_attempt:
                    request_row.failure_code = attempt_row.error_code
            # 准备 request_row.completed_at，作为当前流程的中间状态或输出数据。
            request_row.completed_at = attempt_row.terminal_at if final_attempt else None
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            # 终态写入使同批的其他恢复领取失效。
            attempt_row.version += 1
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await session.flush()
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return (
                request_state_from_model(request_row, reservation),
                attempt_state_from_model(
                    attempt_row,
                    protocol=request_row.client_type,
                ),
            )

    # 进入 unknown 负债：等待恢复探测或 deadline 估算入账
    async def mark_unknown(
        self,
        request: GatewayRequestState,
        attempt: GatewayAttemptState,
        *,
        deadline_at: datetime,
        at: datetime,
    ) -> tuple[GatewayRequestState, GatewayAttemptState]:
        """写入 unknown_usage 与 deadline。"""
        # unknown 仍要释放本地 lease，但不能释放额度 reservation 或 cap/window 责任。
        async with self._session_factory() as session, session.begin():
            # 调用 _locked_request 获取 request_row，供后续业务分支继续处理。
            request_row = await self._locked_request(session, request.identity.enterprise_id, request.request_id)
            # 调用 _locked_attempt 获取 attempt_row，供后续业务分支继续处理。
            attempt_row = await self._locked_attempt(
                session, request.identity.enterprise_id, request.request_id, attempt.attempt_no
            )
            # 调用 _locked_quota 获取 reservation，供后续业务分支继续处理。
            # 写入前核对领取版本，旧恢复者不能释放或覆盖新状态。
            self._check_recovery_claim(attempt_row, attempt)
            # 已有确定终态时，不允许晚到的无用量或未知结果降级状态。
            if attempt_row.status not in {"prepared", "dispatching", "unknown_usage"}:
                # 终止 mark_unknown 此条失败路径，将异常交给调用方决定后续处理
                raise GatewayStateError(
                    "recovery_claim_lost" if attempt.recovery_version is not None else "attempt_already_terminal"
                )
            # 异步调用完成后保留 reservation，供 mark_unknown 后续步骤使用
            reservation = await self._locked_quota(
                session,
                request.identity.enterprise_id,
                request.request_id,
                attempt.attempt_no,
            )
            # 调用 _release_lease 完成当前阶段的外部交互或状态处理。
            await self._release_lease(session, attempt_row, at=at)
            # 标记 reconciliation_required，让恢复 worker 继续探测 provider 终态。
            attempt_row.status = "unknown_usage"
            # 准备 attempt_row.may_have_consumed，作为当前流程的中间状态或输出数据。
            attempt_row.may_have_consumed = True
            # 准备 attempt_row.reconciliation_required，作为当前流程的中间状态或输出数据。
            attempt_row.reconciliation_required = True
            # 准备 attempt_row.usage_quality，作为当前流程的中间状态或输出数据。
            attempt_row.usage_quality = "unknown"
            if attempt.incomplete_usage is not None:
                attempt_row.raw_usage_snapshot = {"unverified_counters": dict(attempt.incomplete_usage)}
                attempt_row.raw_usage_hash = canonical_digest(attempt_row.raw_usage_snapshot)
            if attempt.failure_code:
                request_row.failure_code = attempt_row.error_code = attempt.failure_code[:64]
            # Interrupted ordinary requests retain the generic reconciliation deadline.
            attempt_row.unknown_usage_deadline_at = _db(deadline_at)
            # Unknown usage still has an observed interruption, independent of later reconciliation.
            record_attempt_timing(attempt_row, at=at, latency_ms=attempt.latency_ms)
            # 准备 request_row.status，作为当前流程的中间状态或输出数据。
            request_row.status = "unknown_usage"
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            # 终态写入使同批的其他恢复领取失效。
            attempt_row.version += 1
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await session.flush()
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return (
                request_state_from_model(request_row, reservation),
                attempt_state_from_model(
                    attempt_row,
                    protocol=request_row.client_type,
                ),
            )

    # 业务意图：结算供应窗口计数/租约。
    @classmethod
    async def settle_attempt_limits(
        cls,
        session: AsyncSession,
        attempt_row: ProviderAttempt,
        *,
        confirmed_quota_eq: Decimal,
        at: datetime,
        quality: str,
    ) -> None:
        """Transfer both limits to settled amounts in the current request transaction."""
        cap = await cls._cap_row(session, attempt_row)
        if cap is not None:
            await ProviderCapReservationService(SqlAlchemyProviderCapRepository(session)).settle(
                cap.id, confirmed_quota_eq
            )
        windows = await cls._window_rows(session, attempt_row)
        if windows:
            await WindowReservationService(SqlAlchemyWindowReservationRepository(session)).confirm(
                ConfirmWindowsCommand(
                    scope_key=attempt_row.account_scope_key,
                    request_id=attempt_row.request_id,
                    attempt_no=attempt_row.attempt_no,
                    confirmed_quota_eq={WindowType(row.window_type): confirmed_quota_eq for row in windows},
                    reservation_fences={WindowType(row.window_type): int(row.version) for row in windows},
                    now=at,
                    settlement_quality=quality,
                )
            )

    async def settle_supply(
        self,
        attempt: GatewayAttemptState,
        *,
        confirmed_quota_eq: Decimal,
        at: datetime,
    ) -> None:
        """结算供应窗口计数/租约。"""
        # 供应侧结算独立于 QUOTA-EQ ledger，用已确认金额推进 cap/window/lease。
        async with self._session_factory() as session, session.begin():
            # 与入账保持相同锁序，并把请求终态和供应结算放在同一事务中。
            request_row = await self._locked_request(session, self._enterprise(attempt), attempt.request_id)
            # 调用 _locked_attempt 获取 attempt_row，供后续业务分支继续处理。
            attempt_row = await self._locked_attempt(
                session,
                self._enterprise(attempt),
                attempt.request_id,
                attempt.attempt_no,
            )
            # 调用 _cap_row 获取 cap，供后续业务分支继续处理。
            # 丢失领取权的恢复不能结算新版本的占用。
            self._check_recovery_claim(attempt_row, attempt)
            # 异步调用完成后保留 cap，供 settle_supply 后续步骤使用
            await self.settle_attempt_limits(
                session, attempt_row, confirmed_quota_eq=confirmed_quota_eq, at=at, quality="exact"
            )
            await self._release_lease(session, attempt_row, at=at)

            # 只有供应侧全部成功，才关闭可恢复状态；重复调用保持终态不变。
            attempt_row.settlement_status = "completed"
            # 保存 attempt_row.settlement_lease_until 的阶段状态，供 settle_supply 后续判断与输出复用
            attempt_row.settlement_lease_until = None
            # 保存 attempt_row.settlement_next_attempt_at 的阶段状态，供 settle_supply 后续判断与输出复用
            attempt_row.settlement_next_attempt_at = None
            # 保存 attempt_row.settlement_last_error 的阶段状态，供 settle_supply 后续判断与输出复用
            attempt_row.settlement_last_error = None
            # 依据 request_row.status 区分处理路径，保证 settle_supply 只执行适用分支
            if request_row.status == "accounting_pending":
                # 保存 request_row.status 的阶段状态，供 settle_supply 后续判断与输出复用
                request_row.status = "accounted" if request_row.completed_at is not None else "admitted"
                # 推进 attempt_row.version 的累计状态，让后续判定包含本轮处理结果
                attempt_row.version += 1

    # 业务意图：查询心跳过期或 unknown 候选并持久领取。
    async def recovery_candidates(
        self, *, stale_before: datetime, limit: int
    ) -> tuple[tuple[GatewayRequestState, GatewayAttemptState], ...]:
        """查询心跳过期或 unknown 候选。"""
        # Discovery does not own rows; close its RR snapshot before any request/attempt claim.
        async with self._session_factory() as session:
            # 按查询约定提取 candidates，让后续逻辑区分空结果和实际记录
            candidates = (
                await session.execute(
                    select(ProviderAttempt.enterprise_id, ProviderAttempt.request_id, ProviderAttempt.attempt_no)
                    .join(
                        GatewayRequest,
                        (GatewayRequest.enterprise_id == ProviderAttempt.enterprise_id)
                        & (GatewayRequest.request_id == ProviderAttempt.request_id),
                    )
                    .where(
                        ProviderAttempt.heartbeat_at <= _db(stale_before),
                        ProviderAttempt.settlement_status.is_(None),
                        or_(
                            ProviderAttempt.status.in_(("prepared", "dispatching", "unknown_usage")),
                            # 不能因为请求 pending 而重新领取该请求更早的失败尝试。
                            (GatewayRequest.status == "accounting_pending")
                            & ProviderAttempt.status.in_(("succeeded", "partial")),
                        ),
                    )
                    .order_by(ProviderAttempt.heartbeat_at, ProviderAttempt.id)
                    .limit(max(1, min(limit, 5000)))
                )
            ).all()
        # 为 recovery_candidates 固定 result 的成员与顺序，后续处理以此集合为边界
        result: list[tuple[GatewayRequestState, GatewayAttemptState]] = []
        # Each request releases its locks before the next one; never reverse the online request→attempt order.
        for enterprise_id, request_id, attempt_no in candidates:
            # 将数据库操作限定在 self._session_factory(), session.begin() 的生命周期内，由上下文完成退出处理
            async with self._session_factory() as session, session.begin():
                # 异步调用完成后保留 request_row，供 recovery_candidates 后续步骤使用
                request_row = await read_request_row(
                    session, enterprise_id=enterprise_id, request_id=request_id, skip_locked=True
                )
                # 依据 request_row 区分处理路径，保证 recovery_candidates 只执行适用分支
                if request_row is None:
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
                # 异步调用完成后保留 attempt_row，供 recovery_candidates 后续步骤使用
                attempt_row = await read_attempt_row(
                    session,
                    enterprise_id=enterprise_id,
                    request_id=request_id,
                    attempt_no=attempt_no,
                    skip_locked=True,
                )
                # A heartbeat, terminal transition or another claim can make a discovered candidate ineligible.
                if (
                    attempt_row is None
                    or attempt_row.settlement_status is not None
                    or attempt_row.heartbeat_at is None
                    or attempt_row.heartbeat_at > _db(stale_before)
                    or not (
                        attempt_row.status in {"prepared", "dispatching", "unknown_usage"}
                        or (
                            request_row.status == "accounting_pending"
                            and attempt_row.status in {"succeeded", "partial"}
                        )
                    )
                ):
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
                # 短事务内持久领取并续心跳，其他 worker 不会在同一 stale 窗口重复领取。
                attempt_row.version += 1
                # 经 _db 取得 attempt_row.heartbeat_at，供 recovery_candidates 后续步骤使用
                attempt_row.heartbeat_at = _db(datetime.now(UTC))
                # 调用 _quota_by_request 获取 reservation，供后续业务分支继续处理。
                reservation = await self._quota_by_request(
                    session,
                    request_row.enterprise_id,
                    request_row.request_id,
                    attempt_row.attempt_no,
                )
                # 调用 append 完成当前阶段的外部交互或状态处理。
                result.append(
                    (
                        request_state_from_model(request_row, reservation),
                        replace(
                            attempt_state_from_model(
                                attempt_row,
                                protocol=request_row.client_type,
                            ),
                            recovery_version=attempt_row.version,
                        ),
                    )
                )
        # Only return durable claims; upstream I/O remains outside all database transactions.
        return tuple(result)

    # 业务意图：恢复路径补入账。
    async def resume_accounting(
        self,
        request: GatewayRequestState,
        attempt: GatewayAttemptState,
        *,
        at: datetime,
    ) -> tuple[GatewayRequestState, GatewayAttemptState]:
        """恢复路径补入账。"""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._session_factory() as session:
            # 调用 _locked_attempt 获取 row，供后续业务分支继续处理。
            row = await self._locked_attempt(
                session,
                request.identity.enterprise_id,
                request.request_id,
                attempt.attempt_no,
                lock=False,
            )
            # 没有 raw usage 时无法恢复入账，必须保留 accounting evidence missing。
            if row.raw_usage_snapshot is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError("accounting_evidence_missing")
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 恢复路径仍使用 attempt 快照的冻结价格和原始 usage。
                FrozenAttemptPricing.from_snapshot(dict(row.pricing_snapshot or {}))
                # 恢复结算统一重放持久化的模型用量证据。
                normalization = normalize_raw_usage(
                    RawUsageSnapshot.from_json(dict(row.raw_usage_snapshot)),
                )
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except (KeyError, TypeError, ValueError, RuntimeError) as error:
                # 恢复证据损坏不能降级为估算金额。
                raise GatewayStateError("accounting_evidence_invalid", status_code=503) from error
            # 调用 DispatchEvidence 获取 evidence，供后续业务分支继续处理。
            evidence = DispatchEvidence(
                payload=None,
                normalization=normalization,
                first_byte_received=bool(row.first_byte_received),
                status_code=row.status_code,
                upstream_request_id=row.upstream_request_id,
            )
        # 调用 account_usage 获取 (updated_request, updated_attempt, _amount)，供后续业务分支继续处理。
        updated_request, updated_attempt, _amount = await self.account_usage(
            request,
            attempt,
            evidence,
            final_attempt=True,
            at=at,
        )
        # 入账成功后再确认供应 cap/window/lease，保持供应侧责任与事实一致。
        await self.settle_supply(updated_attempt, confirmed_quota_eq=_amount, at=at)
        # 供应事务已提交，恢复调用者也必须看到已完成而非财务事务的中间状态。
        return replace(updated_request, status=RequestLifecycleStatus.ACCOUNTED), updated_attempt

    # 业务意图：按幂等键加载已存在请求。
    async def _idempotent_request(
        self, session: AsyncSession, command: AdmissionCommand, *, request_pk: int | None = None
    ) -> GatewayRequest | None:
        """按幂等键加载已存在请求。"""
        # 没有客户端幂等键时不做跨请求匹配，每次都进入新的 admission。
        if command.identity.client_idempotency_key is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(GatewayRequest).where(
            GatewayRequest.enterprise_id == command.identity.enterprise_id,
            GatewayRequest.access_key_id == command.identity.access_key_id,
            GatewayRequest.client_type == command.identity.client_type,
            GatewayRequest.client_idempotency_key == command.identity.client_idempotency_key,
        )
        # Only a previously discovered PK permits locking; a missing identity probe stays a nonlocking read.
        if request_pk is not None:
            # 经 statement.where(…).with_for_update(…).execution_options 取得 statement，供 _idempotent_request 后续步骤使用
            statement = (
                statement.where(GatewayRequest.id == request_pk)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        # 调用 scalar_one_or_none 获取 row，供后续业务分支继续处理。
        row = (await session.execute(statement)).scalar_one_or_none()
        # Validate the current locked record, never replay or reject based solely on the discovery snapshot.
        if request_pk is not None and row is not None and row.request_payload_hash != command.identity.payload_hash:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("idempotency_payload_conflict")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return row

    # 业务意图：从冻结路由候选中选择下一账户。
    async def _select_candidate(
        self,
        session: AsyncSession,
        request: GatewayRequest,
        attempt_no: int,
        *,
        at: datetime | None = None,
        diagnostic: dict[str, str] | None = None,
        excluded_account_ids: set[int] | None = None,
    ) -> dict[str, Any]:
        """从冻结路由候选中选择下一账户。"""
        # 调用 dict 获取 snapshot，供后续业务分支继续处理。
        snapshot = dict(request.routing_candidate_snapshot or {})
        # 调用 list 获取 candidates，供后续业务分支继续处理。
        candidates = list(snapshot.get("candidates") or [])
        # 调用 get 获取 expected_checksum，供后续业务分支继续处理。
        expected_checksum = snapshot.get("candidate_checksum")
        # 调用 hexdigest 获取 actual_checksum，供后续业务分支继续处理。
        actual_checksum = hashlib.sha256(
            json.dumps(candidates, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        # 路由候选快照不可被修改；checksum 不匹配时禁止重新选路。
        if expected_checksum != actual_checksum:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("routing_candidate_snapshot_invalid", status_code=409)
        # 经 snapshot.get 取得 continuation，供 _select_candidate 后续步骤使用
        continuation = snapshot.get("response_continuation")
        # 依据 continuation 区分处理路径，保证 _select_candidate 只执行适用分支
        if continuation:
            # 按此处筛选与映射规则准备 candidates，限定后续处理的数据范围
            candidates = [
                item
                for item in candidates
                if all(
                    item.get(key) == continuation.get(key)
                    for key in ("provider_id", "provider_account_id", "provider_model_id")
                )
            ]
            # 用 candidates 守住此处前置约束，不满足合法路径时立即拒绝继续
            if not candidates:
                # 终止 _select_candidate 此条失败路径，将异常交给调用方决定后续处理
                raise GatewayStateError("response_route_unavailable", status_code=409)
        # Reorder a local copy only after verifying the original candidate checksum.
        route = None
        # 保存 sticky_account_id 的阶段状态，供 _select_candidate 后续判断与输出复用
        sticky_account_id = None
        # 逐轮处理 dict.fromkeys、item.get、candidates，使 _select_candidate 按声明的范围推进
        for pool_id in dict.fromkeys(item.get("target_pool_id") for item in candidates):
            # 经 StickyRoute.from_snapshot 取得 pool_route，供 _select_candidate 后续步骤使用
            pool_route = StickyRoute.from_snapshot(snapshot, pool_id=pool_id)
            # 依据 pool_route 区分处理路径，保证 _select_candidate 只执行适用分支
            if pool_route is None:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 保存 route 的阶段状态，供 _select_candidate 后续判断与输出复用
            route = pool_route
            # 异步调用完成后保留 bound，供 _select_candidate 后续步骤使用
            bound = await load_sticky_account_id(session, pool_route, at=at or datetime.now(UTC))
            # 依据 bound 区分处理路径，保证 _select_candidate 只执行适用分支
            if bound is not None:
                # 保存 sticky_account_id 的阶段状态，供 _select_candidate 后续判断与输出复用
                sticky_account_id = bound
                # 依据 any、item、candidates、bound、pool_id 区分处理路径，保证 _select_candidate 只执行适用分支
                if any(
                    item.get("provider_account_id") == bound and item.get("target_pool_id") == pool_id
                    for item in candidates
                ):
                    # 结束当前循环，继续执行循环后的步骤
                    break
        # 依据 sticky_account_id 区分处理路径，保证 _select_candidate 只执行适用分支
        if sticky_account_id is not None:
            # 调用 candidates.sort 完成 _select_candidate 此阶段的边界操作
            candidates.sort(key=lambda candidate: candidate.get("provider_account_id") != sticky_account_id)
        # 当前请求已失败的账号仍排除在重试候选外。
        used = set(
            (
                await session.execute(
                    select(ProviderAttempt.account_id).where(
                        ProviderAttempt.enterprise_id == request.enterprise_id,
                        ProviderAttempt.request_id == request.request_id,
                        ProviderAttempt.attempt_no < attempt_no,
                    )
                )
            )
            .scalars()
            .all()
        )
        # 通过 used.update 维护 _select_candidate 的阶段集合，使后续成员处理基于最新状态
        used.update(excluded_account_ids or ())

        # 复用共享边界 app.domains.supply，避免在本模块复制其规则
        from app.domains.supply import account_health

        # 复用共享边界 app.domains.supply.account_health_policy，避免在本模块复制其规则
        from app.domains.supply.account_health_policy import load_policy

        # 异步调用完成后保留 health_policy，供 _select_candidate 后续步骤使用
        health_policy = await load_policy(session, request.enterprise_id)
        # 每次最多预读 16 个账号/模型组合；结果只属于本事务，不缓存可变资格或改变冻结顺序。
        candidate_rows: dict[
            tuple[int, int], tuple[Provider, ProviderAccount, ProviderModel, ProviderAccountModel]
        ] = {}
        # 保存 batch_end 的阶段状态，供 _select_candidate 后续判断与输出复用
        batch_end = 0
        # 逐轮处理 enumerate、candidates，使 _select_candidate 按声明的范围推进
        for index, candidate in enumerate(candidates):
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 候选快照字段全部转成明确类型，坏快照统一视为路由冲突。
                account_id = int(candidate["provider_account_id"])
                # 调用 int 获取 provider_id，供后续业务分支继续处理。
                provider_id = int(candidate["provider_id"])
                # 调用 int 获取 provider_model_id，供后续业务分支继续处理。
                provider_model_id = int(candidate["provider_model_id"])
                # 调用 int 获取 served_collection_id，供后续业务分支继续处理。
                served_collection_id = int(candidate["served_collection_id"])
                # 调用 str 获取 provider_scope_key，供后续业务分支继续处理。
                provider_scope_key = str(candidate["provider_scope_key"])
                # 调用 str 获取 account_scope_key，供后续业务分支继续处理。
                account_scope_key = str(candidate["account_scope_key"])
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except (KeyError, TypeError, ValueError):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError(
                    "routing_candidate_snapshot_invalid",
                    status_code=409,
                ) from None
            # 失败 attempt 已占用的账户只跳过当前候选，不改变候选快照。
            if account_id in used:
                # 根据当前条件调整循环控制流。
                continue
            # 已使用的账号不查询；分块只在首次遇到尚未预读的有效候选时加载。
            if index >= batch_end:
                # 异步调用完成后保留 candidate_rows，供 _select_candidate 后续步骤使用
                candidate_rows = await self._candidate_rows(session, candidates[index : index + 16], used)
                # 保存 batch_end 的阶段状态，供 _select_candidate 后续判断与输出复用
                batch_end = index + 16
            # 经 candidate_rows.get 取得 row，供 _select_candidate 后续步骤使用
            row = candidate_rows.get((account_id, provider_model_id))
            # 依据 row 区分处理路径，保证 _select_candidate 只执行适用分支
            if row is None:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 保存 (provider, account, model, capability) 的阶段状态，供 _select_candidate 后续判断与输出复用
            provider, account, model, capability = row
            # 根据 provider is None or account is None or model is None or (capability is None) or (… 选择对应业务分支。
            if (
                provider is None
                or account is None
                or model is None
                or capability is None
                or provider.status != "active"
                or not provider_supports(provider, ProviderCapability.INFERENCE)
                or provider.scope_key != provider_scope_key
                or provider.enterprise_id != request.enterprise_id
                or account.manual_status != "enabled"
                or account.provider_id != provider_id
                or account.provider_scope_key != provider_scope_key
                or account.scope_key != account_scope_key
                or account.enterprise_id != request.enterprise_id
                or not model.is_active
                or model.availability_status != "available"
                or model.provider_id != provider_id
                or capability.is_manually_disabled
                or capability.discovery_status != "available"
                or not capability.remote_model_id.strip()
                or upstream_model_name(capability) != candidate.get("provider_model_name")
            ):
                # 记录存在但已禁用、越界或能力不匹配时继续尝试下一个账户。
                continue

            # 复用共享边界 app.domains.supply.collection_candidates，避免在本模块复制其规则
            from app.domains.supply.collection_candidates import (
                candidate_account_available,
                validate_frozen_collection_candidate,
            )

            # A previous request may have cooled this account since admission froze the candidates.
            if not await account_health.available(account, provider, health_policy):
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue

            # 依据 validate_frozen_collection_candidate、session、request.enterprise_… 区分处理路径，保证 _select_candidate 只执行适用分支
            if not await validate_frozen_collection_candidate(
                session,
                enterprise_id=request.enterprise_id,
                collection_id=served_collection_id,
                candidate=candidate,
            ):
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 依据 candidate_account_available、session、account、at、datetime.now 区分处理路径，保证 _select_candidate 只执行适用分支
            if not await candidate_account_available(session, account, now=at or datetime.now(UTC)):
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            if diagnostic is not None:
                # Observe the completed decision without changing candidates, eligibility or ordering.
                if continuation:
                    # 保存 reason 的阶段状态，供 _select_candidate 后续判断与输出复用
                    reason = "response_continuation"
                # 依据 sticky_account_id、account_id 区分处理路径，保证 _select_candidate 只执行适用分支
                elif sticky_account_id == account_id:
                    # 保存 reason 的阶段状态，供 _select_candidate 后续判断与输出复用
                    reason = "affinity_retained"
                # 依据 sticky_account_id 区分处理路径，保证 _select_candidate 只执行适用分支
                elif sticky_account_id is not None:
                    # 依据 sticky_account_id、used 区分处理路径，保证 _select_candidate 只执行适用分支
                    if sticky_account_id in used:
                        # 保存 reason 的阶段状态，供 _select_candidate 后续判断与输出复用
                        reason = "retry_excluded_binding"
                    # 依据 any、sticky_account_id、item、candidates、item.get 区分处理路径，保证 _select_candidate 只执行适用分支
                    elif not any(item.get("provider_account_id") == sticky_account_id for item in candidates):
                        # 保存 reason 的阶段状态，供 _select_candidate 后续判断与输出复用
                        reason = "bound_account_not_candidate"
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else:
                        # 保存 reason 的阶段状态，供 _select_candidate 后续判断与输出复用
                        reason = "bound_account_unavailable"
                # 依据 used 区分处理路径，保证 _select_candidate 只执行适用分支
                elif used:
                    # 保存 reason 的阶段状态，供 _select_candidate 后续判断与输出复用
                    reason = "retry_failover"
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 保存 reason 的阶段状态，供 _select_candidate 后续判断与输出复用
                    reason = "no_affinity_key" if route is None else "no_active_binding"
                # 保存 diagnostic['reason'] 的阶段状态，供 _select_candidate 后续判断与输出复用
                diagnostic["reason"] = reason
            # 将 dict、candidate 交还调用方，作为 _select_candidate 的处理结果
            return dict(candidate)
        # 候选全部耗尽时交给状态机按 retry/503 规则处理。
        if continuation:
            # 终止 _select_candidate 此条失败路径，将异常交给调用方决定后续处理
            raise GatewayStateError("response_route_unavailable", status_code=409)
        # 终止 _select_candidate 此条失败路径，将异常交给调用方决定后续处理
        raise GatewayStateError("no_schedulable_account", status_code=503)

    @staticmethod
    async def _candidate_rows(
        session: AsyncSession, candidates: list[dict[str, Any]], used: set[int]
    ) -> dict[tuple[int, int], tuple[Provider, ProviderAccount, ProviderModel, ProviderAccountModel]]:
        """Batch live candidate metadata in the caller's transaction and ORM tenant context."""
        # 预读坏快照不能提前改变错误顺序；主循环仍在实际访问该候选时完整校验并拒绝。
        pairs = set()
        # 逐轮处理 candidates，使 _candidate_rows 按声明的范围推进
        for candidate in candidates:
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 经 int 取得 account_id，供 _candidate_rows 后续步骤使用
                account_id = int(candidate["provider_account_id"])
                # 经 int 取得 model_id，供 _candidate_rows 后续步骤使用
                model_id = int(candidate["provider_model_id"])
            # 捕获此处列出的异常，按该分支的规则处理失败
            except (KeyError, TypeError, ValueError):
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 依据 account_id、used 区分处理路径，保证 _candidate_rows 只执行适用分支
            if account_id not in used:
                # 通过 pairs.add 维护 _candidate_rows 的阶段集合，使后续成员处理基于最新状态
                pairs.add((account_id, model_id))
        # 根据 pairs 识别可提前完成的路径，避免继续执行后续步骤
        if not pairs:
            # 将 此分支约定的值 交还调用方，作为 _candidate_rows 的处理结果
            return {}
        # 四个实体均经过 ORM 可见性过滤；精确账号/模型对避免 IN 列表的笛卡尔扩大。
        rows = await session.execute(
            select(Provider, ProviderAccount, ProviderModel, ProviderAccountModel)
            .select_from(ProviderAccountModel)
            .join(ProviderAccount, ProviderAccount.id == ProviderAccountModel.provider_account_id)
            .join(Provider, Provider.id == ProviderAccount.provider_id)
            .join(ProviderModel, ProviderModel.id == ProviderAccountModel.provider_model_id)
            .where(
                tuple_(ProviderAccountModel.provider_account_id, ProviderAccountModel.provider_model_id).in_(
                    sorted(pairs)
                ),
                ProviderAccountModel.is_active.is_(True),
            )
        )
        # 数据库返回顺序不参与选路，所有状态和冻结身份仍由原判定逐项检查。
        return {
            (account.id, model.id): (provider, account, model, capability)
            for provider, account, model, capability in rows.all()
        }

    # 业务意图：读取供应商并发/配额上限策略。
    async def _provider_cap_policy(
        self,
        session: AsyncSession,
        repository: SqlAlchemyProviderCapRepository,
        *,
        enterprise_id: int,
        access_key_id: int,
        department_id: int,
        cycle_key: str,
    ) -> Any:
        """读取供应商并发/配额上限策略。"""

        # 复用共享边界 app.core.enterprise_context，避免在本模块复制其规则
        from app.core.enterprise_context import get_current_enterprise_id, is_current_admin

        # 经 get_current_enterprise_id 取得 context_owner，供 _provider_cap_policy 后续步骤使用
        context_owner = get_current_enterprise_id()
        # 用 context_owner、enterprise_id、is_current_admin 守住此处前置约束，不满足合法路径时立即拒绝继续
        if context_owner is not None and context_owner != enterprise_id and not is_current_admin():
            # 终止 _provider_cap_policy 此条失败路径，将异常交给调用方决定后续处理
            raise GatewayStateError("enterprise_scope_invalid", status_code=403)
        # Lock current rows and the absent range: a concurrent first policy cannot race this default.
        rows = list(
            (
                await session.execute(
                    select(ProviderUsageCapPolicy)
                    .where(ProviderUsageCapPolicy.enterprise_id == enterprise_id)
                    .with_for_update(read=True)
                    .execution_options(populate_existing=True)
                )
            )
            .scalars()
            .all()
        )
        # 根据 rows 识别可提前完成的路径，避免继续执行后续步骤
        if not rows:
            # 将 此分支约定的值 交还调用方，作为 _provider_cap_policy 的处理结果
            return None
        # Any configured draft/expired/disabled policy prohibits the implicit default.
        policies = await repository.policies_from_rows([row for row in rows if row.status == "published"])
        # 经 resolve_policy 取得 policy，供 _provider_cap_policy 后续步骤使用
        policy = resolve_policy(
            policies,
            enterprise_id=enterprise_id,
            access_key_id=access_key_id,
            department_id=department_id,
            cycle_key=cycle_key,
        )
        # 用 policy 守住此处前置约束，不满足合法路径时立即拒绝继续
        if policy is None:
            # A tenant's first future policy cannot retroactively disable the current Key budget.
            # Fail closed for malformed, already effective, retired or expired configurations.
            try:
                if all(
                    row.status in {"draft", "published"}
                    and row.effective_from_cycle_key
                    and boundary_time(row.effective_from_cycle_key) > boundary_time(cycle_key)
                    for row in rows
                ):
                    return None
            except ProviderCapError:
                pass
            raise GatewayStateError("provider_cap_policy_unavailable", status_code=503)
        # 将 policy 交还调用方，作为 _provider_cap_policy 的处理结果
        return policy

    # 业务意图：解析 attempt 成本版本。
    async def _resolve_cost(
        self,
        session: AsyncSession,
        *,
        enterprise_id: int,
        account_scope_key: str,
        account_id: int,
        at: datetime,
    ) -> tuple[ProviderAccountCostVersion | None, str]:
        """解析 attempt 成本版本。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await effective_account_cost(
            session,
            enterprise_id=enterprise_id,
            account_scope_key=account_scope_key,
            account_id=account_id,
            at=at,
        )

    # 业务意图：加载账户滑动窗口策略。
    async def _window_policies(
        self, session: AsyncSession, *, scope_key: str, account_id: int
    ) -> dict[WindowType, int]:
        """加载账户滑动窗口策略。"""
        # 调用 all 获取 rows，供后续业务分支继续处理。
        rows = (
            (
                await session.execute(
                    select(AccountWindowGuardrailPolicy)
                    .where(
                        AccountWindowGuardrailPolicy.scope_key == scope_key,
                        AccountWindowGuardrailPolicy.account_id == account_id,
                        AccountWindowGuardrailPolicy.enabled.is_(True),
                    )
                    .order_by(
                        AccountWindowGuardrailPolicy.window_type,
                        AccountWindowGuardrailPolicy.configured_at.desc(),
                        AccountWindowGuardrailPolicy.version.desc(),
                    )
                )
            )
            .scalars()
            .all()
        )
        # 准备 result，作为当前流程的中间状态或输出数据。
        result: dict[WindowType, int] = {}
        # 同一 window_type 按查询排序保留最新/最高版本策略。
        for row in rows:
            # 调用 setdefault 完成当前阶段的外部交互或状态处理。
            result.setdefault(WindowType(row.window_type), int(row.version))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return result

    # 业务意图：释放供应侧占用行。
    async def _release_supply_rows(self, session: AsyncSession, attempt: ProviderAttempt, *, at: datetime) -> None:
        """释放供应侧占用行。"""
        # 调用 _cap_row 获取 cap，供后续业务分支继续处理。
        cap = await self._cap_row(session, attempt)
        # provider cap 存在时释放；系统账户可能没有 cap 行。
        if cap is not None:
            # 调用 release 完成当前阶段的外部交互或状态处理。
            await ProviderCapReservationService(SqlAlchemyProviderCapRepository(session)).release(cap.id)
        # 调用 _window_rows 获取 windows，供后续业务分支继续处理。
        windows = await self._window_rows(session, attempt)
        # 只在存在窗口 reservation 时执行带 fence 的释放。
        if windows:
            # 调用 release 完成当前阶段的外部交互或状态处理。
            await WindowReservationService(SqlAlchemyWindowReservationRepository(session)).release(
                ReleaseWindowsCommand(
                    scope_key=attempt.account_scope_key,
                    request_id=attempt.request_id,
                    attempt_no=attempt.attempt_no,
                    reservation_fences={WindowType(row.window_type): int(row.version) for row in windows},
                    now=at,
                )
            )
        # 调用 _release_lease 完成当前阶段的外部交互或状态处理。
        await self._release_lease(session, attempt, at=at)

    # 业务意图：释放账户租约。
    async def _release_lease(self, session: AsyncSession, attempt: ProviderAttempt, *, at: datetime) -> None:
        """释放账户租约。"""
        # 调用 _replay_lease_grant 获取 grant，供后续业务分支继续处理。
        grant = await self._replay_lease_grant(session, attempt, at=at)
        # 已释放/过期 lease 会返回 None，重复收尾保持幂等。
        if grant is not None:
            # 调用 release 完成当前阶段的外部交互或状态处理。
            await self._lease_manager(session).release(grant, now=at)

    # 业务意图：幂等重放租约授予。
    async def _replay_lease_grant(self, session: AsyncSession, attempt: ProviderAttempt, *, at: datetime) -> Any:
        """幂等重放租约授予。"""
        # 调用 scalar_one_or_none 获取 row，供后续业务分支继续处理。
        row = (
            await session.execute(
                select(AccountLease)
                .where(
                    AccountLease.scope_key == attempt.account_scope_key,
                    AccountLease.request_id == attempt.request_id,
                    AccountLease.attempt_no == attempt.attempt_no,
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        # 只有仍存在、未释放且未过期的 lease 才能恢复成管理器 grant。
        if row is None or row.released_at is not None or row.expires_at <= _db(at):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 调用 get 获取 account，供后续业务分支继续处理。
        account = await session.get(ProviderAccount, attempt.account_id)
        # 缺少账户资料时不能猜测 max_concurrency 来重放租约。
        if account is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("provider_account_missing", status_code=503)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self._lease_manager(session).acquire(
            AcquireAccountLeaseCommand(
                enterprise_id=row.enterprise_id,
                scope_key=row.scope_key,
                account_id=row.account_id,
                request_id=row.request_id,
                attempt_no=row.attempt_no,
                lease_id=row.lease_id,
                max_concurrency=account.max_concurrency,
                now=_utc(row.acquired_at),
                expires_at=_utc(row.expires_at),
            )
        )

    # 业务意图：获取租约管理器。
    def _lease_manager(self, session: AsyncSession) -> AccountLeaseManager:
        """获取租约管理器。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return AccountLeaseManager(
            SqlAlchemyAccountLeaseRepository(session),
            slot_backend=self._slot_backend,
        )

    # 业务意图：构造租约 id。
    @staticmethod
    def _lease_id(scope_key: str, request_id: str, attempt_no: int, account_id: int) -> str:
        """构造租约 id。"""
        # 调用 hexdigest 获取 digest，供后续业务分支继续处理。
        digest = hashlib.sha256(f"{scope_key}\0{request_id}\0{attempt_no}\0{account_id}".encode()).hexdigest()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return f"lease-{digest[:58]}"

    # 业务意图：加载企业行。
    @staticmethod
    def _enterprise(attempt: GatewayAttemptState) -> int:
        """加载企业行。"""
        # 供应商系统 attempt 之外的生命周期操作都必须绑定 enterprise。
        if attempt.enterprise_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("attempt_enterprise_missing", status_code=503)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return attempt.enterprise_id

    # 业务意图：加载规范模型身份。
    @staticmethod
    async def _collection_identity(session: AsyncSession, model_id: int) -> ModelCollectionIdentity:
        """加载规范模型身份。"""
        # 调用 get 获取 row，供后续业务分支继续处理。
        row = await session.get(ModelCollection, model_id)
        # UsageFact 需要规范模型身份；缺失时不能写入不完整事实。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("collection_missing", status_code=503)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ModelCollectionIdentity(id=int(row.id), code=row.code, model_family=row.model_family)

    # 业务意图：行锁 GatewayRequest。
    @staticmethod
    async def _locked_request(
        session: AsyncSession,
        enterprise_id: int,
        request_id: str,
        *,
        lock: bool = True,
    ) -> GatewayRequest:
        """行锁 GatewayRequest。"""
        # Read-only callers retain their mode; writers refresh the row after acquiring ownership.
        row = await read_request_row(session, enterprise_id=enterprise_id, request_id=request_id, lock=lock)
        # request 不存在时用稳定的 404 状态机错误终止当前事务。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("gateway_request_not_found", status_code=404)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return row

    @staticmethod
    async def _prepared_attempt(
        session: AsyncSession, enterprise_id: int, request_id: str, attempt_no: int
    ) -> ProviderAttempt | None:
        """Probe preparation identity after locking its request in a fresh transaction."""
        # The caller opens a new transaction and acquires the request mutex before this first consistent read.
        # A concurrent preparation must commit before that mutex is granted, so its attempt is visible under RR.
        row = await SqlAlchemyGatewayLifecycle._locked_attempt(
            session, enterprise_id, request_id, attempt_no, required=False, lock=False
        )
        # 根据 row 识别可提前完成的路径，避免继续执行后续步骤
        if row is None:
            # The request mutex serializes same-request creation; do not lock a gap shared by unrelated requests.
            return None
        # Preserve an existing attempt's current row lock and refresh any mutable ORM state by exact primary key.
        return (
            await session.execute(
                select(ProviderAttempt)
                .where(ProviderAttempt.id == row.id, ProviderAttempt.enterprise_id == enterprise_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        ).scalar_one()

    # 实现 locked attempt 的业务逻辑，并保持调用方可观察的行为稳定。
    @overload
    @staticmethod
    async def _locked_attempt(
        session: AsyncSession,
        enterprise_id: int,
        request_id: str,
        attempt_no: int,
        *,
        required: Literal[True] = True,
        lock: bool = True,
        # 执行当前表达式，保持其副作用和初始化时序。
    ) -> ProviderAttempt: ...

    # 实现 locked attempt 的业务逻辑，并保持调用方可观察的行为稳定。
    @overload
    @staticmethod
    async def _locked_attempt(
        session: AsyncSession,
        enterprise_id: int,
        request_id: str,
        attempt_no: int,
        *,
        required: Literal[False],
        lock: bool = True,
        # 执行当前表达式，保持其副作用和初始化时序。
    ) -> ProviderAttempt | None: ...

    # 业务意图：行锁 ProviderAttempt。
    @staticmethod
    async def _locked_attempt(
        session: AsyncSession,
        enterprise_id: int,
        request_id: str,
        attempt_no: int,
        *,
        required: bool = True,
        lock: bool = True,
    ) -> ProviderAttempt | None:
        """行锁 ProviderAttempt。"""
        # Missing-row behavior stays local while the common reader owns tenant predicates and freshness.
        row = await read_attempt_row(
            session, enterprise_id=enterprise_id, request_id=request_id, attempt_no=attempt_no, lock=lock
        )
        # 缺行只有在 required 模式下才是错误，探测模式返回 None 继续创建。
        if row is None and required:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("provider_attempt_not_found", status_code=404)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return row

    # 业务意图：按请求和 attempt 定位路由专属额度预留。
    @staticmethod
    async def _quota_by_request(
        session: AsyncSession,
        enterprise_id: int,
        request_id: str,
        attempt_no: int,
    ) -> QuotaReservation | None:
        """按请求和 attempt 定位路由专属额度预留。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (
            await session.execute(
                select(QuotaReservation).where(
                    QuotaReservation.enterprise_id == enterprise_id,
                    QuotaReservation.request_id == request_id,
                    QuotaReservation.attempt_no == attempt_no,
                )
            )
        ).scalar_one_or_none()

    # 业务意图：行锁额度预留。
    @classmethod
    async def _locked_quota(
        cls,
        session: AsyncSession,
        enterprise_id: int,
        request_id: str,
        attempt_no: int,
    ) -> QuotaReservation:
        """行锁额度预留。"""
        # 调用 scalar_one_or_none 获取 row，供后续业务分支继续处理。
        row = (
            await session.execute(
                select(QuotaReservation)
                .where(
                    QuotaReservation.enterprise_id == enterprise_id,
                    QuotaReservation.request_id == request_id,
                    QuotaReservation.attempt_no == attempt_no,
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        # quota reservation 缺失表示 attempt 不能继续结算或释放。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("quota_reservation_not_found", status_code=404)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return row

    # 业务意图：加载供应商 cap 行。
    @staticmethod
    async def _cap_row(session: AsyncSession, attempt: ProviderAttempt) -> ProviderUsageCapReservation | None:
        """加载供应商 cap 行。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (
            await session.execute(
                select(ProviderUsageCapReservation)
                .where(
                    ProviderUsageCapReservation.enterprise_id == attempt.enterprise_id,
                    ProviderUsageCapReservation.request_id == attempt.request_id,
                    ProviderUsageCapReservation.attempt_no == attempt.attempt_no,
                    ProviderUsageCapReservation.provider_id == attempt.provider_id,
                )
                .with_for_update()
            )
        ).scalar_one_or_none()

    # 业务意图：加载账户窗口行。
    @staticmethod
    async def _window_rows(session: AsyncSession, attempt: ProviderAttempt) -> tuple[AccountWindowReservation, ...]:
        """加载账户窗口行。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(
            (
                await session.execute(
                    select(AccountWindowReservation)
                    .where(
                        AccountWindowReservation.enterprise_id == attempt.enterprise_id,
                        AccountWindowReservation.scope_key == attempt.account_scope_key,
                        AccountWindowReservation.request_id == attempt.request_id,
                        AccountWindowReservation.attempt_no == attempt.attempt_no,
                    )
                    .with_for_update()
                )
            )
            .scalars()
            .all()
        )


# 业务意图：Build all production gateway adapters from shared application resources.
async def build_gateway_runtime(
    session_factory: async_sessionmaker[AsyncSession],
    common: Mapping[str, Any],
) -> Mapping[str, Any]:
    """
    Build all production gateway adapters from shared application resources.

    装配生产状态机/生命周期/上游的工厂函数。
    """

    # 延迟导入避免装配模块与流式 adapter 的循环依赖。
    from app.domains.accounting.gateway_admission import ProductionGatewayAdmission

    # 复用共享边界 app.domains.accounting.gateway_streaming，避免在本模块复制其规则
    from app.domains.accounting.gateway_streaming import ProductionGatewayStreamAdapter

    # Redis 用于账户并发 slot；其余依赖从共享 runtime 资源解析。
    redis = common.get("redis")
    # 调用 SqlAlchemyGatewayLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = SqlAlchemyGatewayLifecycle(
        session_factory, redis=redis, defer_settlement=settings.GATEWAY_ASYNC_SETTLEMENT_ENABLED
    )
    # 调用 CredentialResolver 获取 credentials，供后续业务分支继续处理。
    credentials = CredentialResolver(
        key_provider=_credential_key_provider(),
        fingerprinter=_fingerprint_keyring(),
    )
    # 调用 ProductionHttpUpstream 获取 upstream，供后续业务分支继续处理。
    upstream = ProductionHttpUpstream(session_factory, credentials)
    # 状态机组合生命周期端口与上游端口，统一处理 dispatch/settle/recovery。
    machine = GatewayStateMachine(lifecycle, upstream)
    # admission 与 stream adapter 共享同一状态机和 session 工厂，保证所有权一致。
    return {
        "gateway_admission": ProductionGatewayAdmission(session_factory, dict(common)),
        "gateway_state_machine": machine,
        "gateway_stream": ProductionGatewayStreamAdapter(
            session_factory=session_factory,
            admission=ProductionGatewayAdmission(session_factory, dict(common)),
            machine=machine,
            user_request_limiter=common.get("user_request_limiter"),
        ),
        "gateway_lifecycle_factory": lambda: lifecycle,
        "gateway_recovery_worker": GatewayRecoveryWorker(lifecycle, upstream),
    }


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "SqlAlchemyGatewayLifecycle",
    "attempt_state_from_model",
    "build_gateway_runtime",
    "request_state_from_model",
]
