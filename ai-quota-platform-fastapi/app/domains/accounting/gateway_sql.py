"""
SQLAlchemy adapters for the durable provider-attempt network boundary.

网关 ProviderAttempt 的 SQL 辅助与行锁操作。

封装尝试启动、心跳、证据持久化等需要 SELECT ... FOR UPDATE 的边界。
"""

# 模块说明：实现 gateway_sql 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Awaitable, Callable 依赖，使 gateway_sql 使用标准接口完成其职责
from collections.abc import Awaitable, Callable

# 装配 datetime, timedelta 依赖，使 gateway_sql 使用标准接口完成其职责
from datetime import datetime, timedelta

# Typed SQL statements keep precise lease identity predicates reusable across lifecycle methods.
from sqlalchemy import Select, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 网关各入口共享部署配置；不改变已持久化的请求或租约事实。
from app.core.config import settings

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import UsageNormalizationResult, canonical_digest

# 复用共享边界 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import DispatchEvidence, GatewayStateError

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt

# Online transitions and background recovery share exact tenant/request ownership reads.
from app.domains.accounting.request_locks import attempt_row as read_attempt_row

# 复用共享边界 app.domains.accounting.request_locks，避免在本模块复制其规则
from app.domains.accounting.request_locks import request_row as read_request_row

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.contracts import cycle_is_open
from app.domains.governance.models import QuotaReservation
from app.domains.governance.repository import SqlAlchemyGovernanceRepository

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    AccountLease,
    AccountWindowReservation,
    ProviderUsageCapProjection,
    ProviderUsageCapReservation,
)

# 复用共享边界 app.domains.supply.scheduler_runtime.attempts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.attempts import AttemptStartCommand

# Heartbeat restores an existing Redis fence while the ordered SQL lease lock is still held.
from app.domains.supply.scheduler_runtime.contracts import (
    AccountLeaseBackendUnavailableError,
    AccountLeaseFenceError,
    AccountLeaseSlotBackend,
)

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import db_datetime as _db_time


def _attempt_cap_query(
    enterprise_id: int, request_id: str, attempt_no: int
) -> Select[tuple[ProviderUsageCapReservation]]:
    """Lock only the cap bound to this tenant's immutable prepared provider."""
    # The request mutex protects the binding; this read does not move the attempt lock ahead of cap/lease.
    provider = (
        select(ProviderAttempt.provider_id)
        .where(
            ProviderAttempt.enterprise_id == enterprise_id,
            ProviderAttempt.request_id == request_id,
            ProviderAttempt.attempt_no == attempt_no,
        )
        .scalar_subquery()
    )
    # Complete the existing unique key: a prefix scan holds next-key gaps that can block a different
    # request's INSERT while its transaction owns the projection we need for dispatch or heartbeat.
    return (
        select(ProviderUsageCapReservation)
        .where(
            ProviderUsageCapReservation.enterprise_id == enterprise_id,
            ProviderUsageCapReservation.request_id == request_id,
            ProviderUsageCapReservation.attempt_no == attempt_no,
            ProviderUsageCapReservation.provider_id == provider,
        )
        .with_for_update()
    )


def _attempt_lease_query(enterprise_id: int, request_id: str, attempt_no: int) -> Select[tuple[AccountLease]]:
    """Locate a lease through the attempt's tenant-checked immutable supply scope."""
    # The caller already holds the request lock. Read the immutable binding without moving
    # the attempt lock ahead of lease; the scalar lookup uses the attempt's unique tenant key.
    scope = (
        select(ProviderAttempt.account_scope_key)
        .where(
            ProviderAttempt.enterprise_id == enterprise_id,
            ProviderAttempt.request_id == request_id,
            ProviderAttempt.attempt_no == attempt_no,
        )
        .scalar_subquery()
    )
    # Supplying every unique-index component avoids locking an unrelated lease-index scan.
    # The actual supply scope may be system-owned, so it cannot be inferred from the tenant ID.
    return (
        select(AccountLease)
        .where(
            AccountLease.scope_key == scope,
            AccountLease.request_id == request_id,
            AccountLease.attempt_no == attempt_no,
        )
        .with_for_update()
    )


# 业务意图：从 attempt 构造必填上游身份绑定.
def _required_identity(command: AttemptStartCommand) -> None:
    """
    从 attempt 构造必填上游身份绑定.

    Args:
        attempt: 已持久化的 ProviderAttempt。

    Returns:
        UpstreamIdentityBinding。

    Raises:
        GatewayStateError: 缺少 provider/account 等关键字段。
    """
    # 这些身份字段参与 provider 请求和费率结算，缺一不可。
    values = (
        command.provider_model_id,
        command.served_collection_id,
        command.valuation_model_id,
    )
    # 根据 any((value is None or value <= 0 for value in values)) 选择对应业务分支。
    if any(value is None or value <= 0 for value in values):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GatewayStateError("attempt_model_identity_incomplete", status_code=503)
    # payload hash 必须是标准 SHA-256 长度，作为幂等绑定的一部分。
    if command.outbound_payload_hash is None or len(command.outbound_payload_hash) != 64:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GatewayStateError("attempt_payload_hash_missing", status_code=503)
    # 上游幂等键缺失时无法安全恢复未知消费。
    if command.upstream_idempotency_key is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GatewayStateError("upstream_idempotency_key_missing", status_code=503)
    # 成本解析状态只能落在状态机约定的有限集合内。
    if command.cost_resolution_status not in {
        "pending",
        "resolved",
        "missing",
        "not_applicable",
    }:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GatewayStateError("cost_resolution_status_invalid", status_code=503)


# All terminal writes run while the attempt row is locked by their caller.
def record_attempt_timing(attempt: ProviderAttempt, *, at: datetime, latency_ms: int | None) -> None:
    """Write the first terminal observation, preserving replay/recovery timing and unknown samples."""
    # A later replay or recovery must not replace the observed upstream end with its processing time.
    if attempt.terminal_at is not None:
        # 在 record_attempt_timing 此路径结束处理，避免落入后续不适用的操作
        return
    # 经 _db_time 取得 attempt.terminal_at，供 record_attempt_timing 后续步骤使用
    attempt.terminal_at = _db_time(at)
    # Only an actually dispatched, locally measured attempt contributes a duration sample.
    if attempt.dispatch_started_at is not None and latency_ms is not None:
        # 保存 attempt.latency_ms 的阶段状态，供 record_attempt_timing 后续判断与输出复用
        attempt.latency_ms = latency_ms


# 业务意图：Insert/replay prepared attempts in a short committed transaction.
class SqlAlchemyProviderAttemptPort:
    """
    Insert/replay prepared attempts in a short committed transaction.

    生产级尝试端口：启动尝试、心跳、证据落库与状态推进的 SQLAlchemy 实现。
    """

    # 业务意图：注入 async session 工厂。
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        """注入 async session 工厂。"""
        # 准备 self._session_factory，作为当前流程的中间状态或输出数据。
        self._session_factory = session_factory

    # 业务意图：在事务中启动一次供应商尝试并占用账户租约.
    async def start_attempt(self, command: AttemptStartCommand) -> tuple[ProviderAttempt, bool]:
        """
        在事务中启动一次供应商尝试并占用账户租约.

        关键步骤：锁定请求 → 校验状态 → 写入 ProviderAttempt → 占用 AccountLease /
        并发窗口 → 返回可派发的身份绑定。失败路径由调用方根据状态机处理。

        Args:
            见方法签名：企业、请求、尝试号、路由候选与费率冻结信息等。

        Returns:
            启动后的 ProviderAttempt（或端口约定结构）。
        """
        # 调用 _required_identity 完成当前阶段的外部交互或状态处理。
        _required_identity(command)
        # start_attempt 的所有读取和写入必须在同一短事务中完成并提交。
        async with self._session_factory() as session, session.begin():
            # 调用 scalar_one_or_none 获取 request，供后续业务分支继续处理。
            request = (
                await session.execute(
                    select(GatewayRequest)
                    .where(
                        GatewayRequest.enterprise_id == command.enterprise_id,
                        GatewayRequest.request_id == command.request_id,
                    )
                    .with_for_update()
                )
            ).scalar_one_or_none()
            # request 不存在时不能凭空创建孤立 attempt。
            if request is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError("gateway_request_not_found", status_code=404)
            # 只有 reserved/upstream_running 请求允许继续启动 provider attempt。
            if request.status not in {"reserved", "upstream_running"}:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError("gateway_request_not_dispatchable")
            # 调用 scalar_one_or_none 获取 existing，供后续业务分支继续处理。
            existing = (
                await session.execute(
                    select(ProviderAttempt)
                    .where(
                        ProviderAttempt.enterprise_id == command.enterprise_id,
                        ProviderAttempt.request_id == command.request_id,
                        ProviderAttempt.attempt_no == command.attempt_no,
                    )
                    .with_for_update()
                )
            ).scalar_one_or_none()
            # 已存在的 attempt 走幂等重放，先比较所有不可变路由身份。
            if existing is not None:
                # 准备 immutable，作为当前流程的中间状态或输出数据。
                immutable = (
                    existing.provider_id,
                    existing.account_id,
                    existing.provider_model_id,
                    existing.target_pool_id,
                    existing.route_target_id,
                    existing.account_model_binding_id,
                    existing.collection_source_id,
                    existing.remote_model_id,
                    existing.collection_version,
                    existing.served_collection_id,
                    existing.valuation_model_id,
                    existing.outbound_payload_hash,
                    existing.upstream_idempotency_key,
                )
                # 准备 requested，作为当前流程的中间状态或输出数据。
                requested = (
                    command.binding.provider_id,
                    command.binding.provider_account_id,
                    command.provider_model_id,
                    command.target_pool_id,
                    command.route_target_id,
                    command.account_model_binding_id,
                    command.collection_source_id,
                    command.remote_model_id,
                    command.collection_version,
                    command.served_collection_id,
                    command.valuation_model_id,
                    command.outbound_payload_hash,
                    command.upstream_idempotency_key,
                )
                # 根据 immutable != requested 选择对应业务分支。
                if immutable != requested:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise GatewayStateError("attempt_idempotency_conflict")
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return existing, True
            # 新 attempt 先写 prepared，再由 mark_dispatching 建立网络责任栅栏。
            prepared_at = _db_time(command.started_at)
            # 调用 ProviderAttempt 获取 row，供后续业务分支继续处理。
            row = ProviderAttempt(
                enterprise_id=command.enterprise_id,
                request_id=command.request_id,
                attempt_no=command.attempt_no,
                provider_id=command.binding.provider_id,
                provider_scope_key=command.binding.supply_scope_key,
                account_id=command.binding.provider_account_id,
                account_scope_key=command.binding.supply_scope_key,
                provider_model_id=command.provider_model_id,
                target_pool_id=command.target_pool_id,
                route_target_id=command.route_target_id,
                collection_version=command.collection_version,
                account_model_binding_id=command.account_model_binding_id,
                collection_source_id=command.collection_source_id,
                remote_model_id=command.remote_model_id,
                served_collection_id=command.served_collection_id,
                valuation_model_id=command.valuation_model_id,
                status="prepared",
                cost_version_id_at_dispatch=command.cost_version_id_at_dispatch,
                cost_resolution_status=command.cost_resolution_status,
                may_have_consumed=False,
                reconciliation_required=False,
                upstream_idempotency_key=command.upstream_idempotency_key,
                outbound_payload_hash=command.outbound_payload_hash,
                prepared_at=prepared_at,
                heartbeat_at=prepared_at,
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            session.add(row)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await session.flush()
            # 请求的 billable attempt 计数随实际创建的 attempt 单调推进。
            request.billable_attempt_count = max(int(request.billable_attempt_count), command.attempt_no)
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return row, False

    # 业务意图：Revalidate all liabilities in fixed order, then commit the network fence.
    async def mark_dispatching(
        self,
        *,
        enterprise_id: int,
        request_id: str,
        attempt_no: int,
        at: datetime,
    ) -> ProviderAttempt:
        """
        Revalidate all liabilities in fixed order, then commit the network fence.

        将 attempt 标记为 dispatching 且 may_have_consumed，表示上游可能已计费。
        """

        # 所有过期判断使用同一个数据库时间基准，避免锁内比较漂移。
        now = _db_time(at)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._session_factory() as session, session.begin():
            # 固定先锁 request，再按 quota/cap/window/lease/attempt 顺序锁资源。
            request = await self._locked_request(session, enterprise_id, request_id)
            # 调用 scalar_one_or_none 获取 quota，供后续业务分支继续处理。
            quota = (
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
            # quota reservation 必须仍可用，才能把 attempt 推入网络阶段。
            if quota is None or quota.status not in {"active", "partially_settled"}:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError("quota_reservation_inactive")
            # 按 attempt 的完整供应商唯一键锁预留，避免范围锁与并发预留的投影锁成环。
            caps = (await session.execute(_attempt_cap_query(enterprise_id, request_id, attempt_no))).scalars().all()
            # 先锁 cap 对应 projection，防止并发释放/扣减改变可用窗口。
            for cap in caps:
                # 保持完整唯一键和 FOR UPDATE 锁序，只读取锁定行的标识而不构造无用 ORM 对象。
                await session.execute(
                    select(ProviderUsageCapProjection.id)
                    .where(
                        ProviderUsageCapProjection.enterprise_id == cap.enterprise_id,
                        ProviderUsageCapProjection.access_key_id == cap.access_key_id,
                        ProviderUsageCapProjection.quota_cycle_id == cap.quota_cycle_id,
                        ProviderUsageCapProjection.provider_id == cap.provider_id,
                    )
                    .with_for_update()
                )
            # 所有 cap 必须存在且未过期，缺一项都不能发送 provider 请求。
            if not caps or any(cap.status != "reserved" or cap.expires_at <= now for cap in caps):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError("provider_cap_reservation_inactive")
            # 调用 all 获取 windows，供后续业务分支继续处理。
            windows = (
                (
                    await session.execute(
                        select(AccountWindowReservation)
                        .where(
                            AccountWindowReservation.enterprise_id == enterprise_id,
                            AccountWindowReservation.request_id == request_id,
                            AccountWindowReservation.attempt_no == attempt_no,
                        )
                        .with_for_update()
                    )
                )
                .scalars()
                .all()
            )
            # 账户窗口 reservation 过期意味着本 attempt 不能继续占用该账户。
            if any(window.status != "reserved" or window.expires_at <= now for window in windows):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError("window_reservation_inactive")
            # 按 attempt 的完整供应 scope 唯一键锁定租约，保持 lease 在 attempt 之前的锁顺序。
            lease = (
                await session.execute(_attempt_lease_query(enterprise_id, request_id, attempt_no))
            ).scalar_one_or_none()
            # lease 是账户并发占用的最后一道网络前检查。
            if lease is None or lease.released_at is not None or lease.expires_at <= now:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError("account_lease_inactive")
            # 调用 _locked_attempt 获取 attempt，供后续业务分支继续处理。
            attempt = await self._locked_attempt(session, enterprise_id, request_id, attempt_no)
            # 重复调用 mark_dispatching 返回已建立的 fence，保持幂等。
            if attempt.status == "dispatching":
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return attempt
            # 只有 prepared 且尚未标记消费的 attempt 才能建立责任栅栏。
            if attempt.status != "prepared" or attempt.may_have_consumed:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError("attempt_not_prepared")
            # 等待 self._validate_prepared_source 完成 mark_dispatching 此阶段的边界操作
            await self._validate_prepared_source(session, attempt)
            repository = SqlAlchemyGovernanceRepository(session)
            cycle = (
                await repository.cycle(enterprise_id, quota.quota_cycle_id, lock=True) if quota.quota_cycle_id else None
            )
            if (
                cycle is None
                or cycle.quota_account_id != quota.quota_account_id
                or not cycle_is_open(cycle, await repository.database_time())
            ):
                raise GatewayStateError("quota_cycle_unavailable", status_code=409)
            # 准备 attempt.status，作为当前流程的中间状态或输出数据。
            attempt.status = "dispatching"
            # 准备 attempt.may_have_consumed，作为当前流程的中间状态或输出数据。
            attempt.may_have_consumed = True
            # 准备 attempt.dispatch_started_at，作为当前流程的中间状态或输出数据。
            attempt.dispatch_started_at = now
            # 准备 attempt.heartbeat_at，作为当前流程的中间状态或输出数据。
            attempt.heartbeat_at = now
            # 准备 attempt.version，作为当前流程的中间状态或输出数据。
            attempt.version += 1
            # 准备 attempt.updated_at，作为当前流程的中间状态或输出数据。
            attempt.updated_at = now
            # request 状态与 attempt fence 同事务提交，避免出现半步状态。
            request.status = "upstream_running"
            # 准备 request.version，作为当前流程的中间状态或输出数据。
            request.version += 1
            # 准备 request.updated_at，作为当前流程的中间状态或输出数据。
            request.updated_at = now
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return attempt

    @staticmethod
    async def _validate_prepared_source(session: AsyncSession, attempt: ProviderAttempt) -> None:
        """Recheck revocation in the same transaction that establishes network liability."""

        # 复用共享边界 app.domains.supply.collection_candidates，避免在本模块复制其规则
        from app.domains.supply.collection_candidates import validate_frozen_collection_candidate

        # 保存 pricing 的阶段状态，供 _validate_prepared_source 后续判断与输出复用
        pricing = attempt.pricing_snapshot or {}
        # 为 _validate_prepared_source 固定 candidate 的成员与顺序，后续处理以此集合为边界
        candidate = {
            "provider_id": attempt.provider_id,
            "provider_account_id": attempt.account_id,
            "provider_model_id": attempt.provider_model_id,
            "provider_model_name": attempt.remote_model_id,
            "target_pool_id": attempt.target_pool_id,
            "account_model_binding_id": attempt.account_model_binding_id,
            "collection_source_id": attempt.collection_source_id,
            "endpoint_identity": pricing.get("binding_endpoint_identity"),
            "protocol": pricing.get("protocol"),
        }
        # 用 validate_frozen_collection_candidate、session、attempt.enterprise_… 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not await validate_frozen_collection_candidate(
            session,
            attempt.enterprise_id,
            attempt.served_collection_id,
            candidate,
        ):
            # 终止 _validate_prepared_source 此条失败路径，将异常交给调用方决定后续处理
            raise GatewayStateError("collection_source_revoked", status_code=409)

    # 业务意图：Renew quota/cap/window/lease/attempt while preserving lock order.
    async def heartbeat(
        self,
        *,
        enterprise_id: int,
        request_id: str,
        attempt_no: int,
        at: datetime,
        ttl: timedelta | None = None,
        slot_backend: AccountLeaseSlotBackend | None = None,
    ) -> ProviderAttempt:
        """
        Renew quota/cap/window/lease/attempt while preserving lock order.

        刷新 attempt 与 account lease 的心跳与过期时间，防止被误判 stale。
        """

        # 禁止非正 TTL，避免心跳把租约过期时间向过去推进。
        # SQL 责任与 Redis 账号槽位续租使用同一 TTL，避免只延长一侧形成假活跃。
        if ttl is None:
            # 经 timedelta 取得 ttl，供 heartbeat 后续步骤使用
            ttl = timedelta(seconds=settings.GATEWAY_RESOURCE_LEASE_SECONDS)
        # 用 ttl、timedelta 守住此处前置约束，不满足合法路径时立即拒绝继续
        if ttl <= timedelta(0):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("heartbeat ttl must be positive")
        # 调用 _db_time 获取 now，供后续业务分支继续处理。
        now = _db_time(at)
        # 调用 _db_time 获取 expires，供后续业务分支继续处理。
        expires = _db_time(at + ttl)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._session_factory() as session, session.begin():
            # 心跳复用与 dispatch 相同的锁顺序，避免跨资源死锁。
            await self._locked_request(session, enterprise_id, request_id)
            # 调用 scalar_one_or_none 获取 quota，供后续业务分支继续处理。
            quota = (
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
            # quota 失活时不再延长任何下游 reservation。
            if quota is None or quota.status not in {"active", "partially_settled"}:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError("quota_reservation_inactive")
            # 准备 quota.heartbeat_at，作为当前流程的中间状态或输出数据。
            quota.heartbeat_at = now
            # 调用 max 获取 quota.expires_at，供后续业务分支继续处理。
            quota.expires_at = max(quota.expires_at, expires)
            # 准备 quota.version，作为当前流程的中间状态或输出数据。
            quota.version += 1
            # 心跳复用派发的精确供应商绑定，保留 request/quota/cap/projection 的原有锁序。
            caps = (await session.execute(_attempt_cap_query(enterprise_id, request_id, attempt_no))).scalars().all()
            # 缺少本 attempt 的供应商预留时必须回滚，不能借其他供应商的行续租。
            if not caps:
                # 终止 heartbeat 此条失败路径，将异常交给调用方决定后续处理
                raise GatewayStateError("provider_cap_reservation_inactive")
            # 每个 cap 都要同步刷新其 projection 对应的 reservation 生命周期。
            for cap in caps:
                # projection 仅用于存在性检查；保留完整唯一键和原锁序，减少传输列及 ORM 装载。
                projection = (
                    await session.execute(
                        select(ProviderUsageCapProjection.id)
                        .where(
                            ProviderUsageCapProjection.enterprise_id == cap.enterprise_id,
                            ProviderUsageCapProjection.access_key_id == cap.access_key_id,
                            ProviderUsageCapProjection.quota_cycle_id == cap.quota_cycle_id,
                            ProviderUsageCapProjection.provider_id == cap.provider_id,
                        )
                        .with_for_update()
                    )
                ).scalar_one_or_none()
                # cap 或 projection 缺失都说明 provider 窗口不能继续承担责任。
                if cap.status != "reserved" or projection is None:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise GatewayStateError("provider_cap_reservation_inactive")
                # 调用 max 获取 cap.expires_at，供后续业务分支继续处理。
                cap.expires_at = max(cap.expires_at, expires)
                # 准备 cap.version，作为当前流程的中间状态或输出数据。
                cap.version += 1
            # 调用 all 获取 windows，供后续业务分支继续处理。
            windows = (
                (
                    await session.execute(
                        select(AccountWindowReservation)
                        .where(
                            AccountWindowReservation.enterprise_id == enterprise_id,
                            AccountWindowReservation.request_id == request_id,
                            AccountWindowReservation.attempt_no == attempt_no,
                        )
                        .with_for_update()
                    )
                )
                .scalars()
                .all()
            )
            # 窗口过期时间不能超过自然窗口结束时间。
            for window in windows:
                # 根据 window.status != 'reserved' 选择对应业务分支。
                if window.status != "reserved":
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise GatewayStateError("window_reservation_inactive")
                # 准备 window.heartbeat_at，作为当前流程的中间状态或输出数据。
                window.heartbeat_at = now
                # 调用 min 获取 window.expires_at，供后续业务分支继续处理。
                window.expires_at = min(window.window_ends_at, max(window.expires_at, expires))
                # 准备 window.version，作为当前流程的中间状态或输出数据。
                window.version += 1
            # 心跳沿用精确供应 scope 定位，不扩大租约锁范围，也不改变后续 attempt 行锁。
            lease = (
                await session.execute(_attempt_lease_query(enterprise_id, request_id, attempt_no))
            ).scalar_one_or_none()
            # 已释放或过期的 lease 已失去所有权，心跳不能将它重新激活。
            if lease is None or lease.released_at is not None or lease.expires_at <= now:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError("account_lease_inactive")
            # 准备 lease.heartbeat_at，作为当前流程的中间状态或输出数据。
            lease.heartbeat_at = now
            # 调用 max 获取 lease.expires_at，供后续业务分支继续处理。
            lease.expires_at = max(lease.expires_at, expires)
            # 准备 lease.version，作为当前流程的中间状态或输出数据。
            lease.version += 1
            # 调用 _locked_attempt 获取 attempt，供后续业务分支继续处理。
            attempt = await self._locked_attempt(session, enterprise_id, request_id, attempt_no)
            # 只有已建立网络责任的 dispatching attempt 才允许续租。
            if attempt.status != "dispatching" or not attempt.may_have_consumed:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError("attempt_not_dispatching")
            # Production renews Redis under the same request/lease locks, then commits each SQL version once.
            # Read-only claim restoration cannot resurrect an expired slot; Redis heartbeat still performs CAS.
            if slot_backend is not None:
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 异步调用完成后保留 claim，供 heartbeat 后续步骤使用
                    claim = await slot_backend.read_claim(
                        scope_key=lease.scope_key, account_id=lease.account_id, lease_id=lease.lease_id, now=at
                    )
                    # 用 claim.scope_key、claim.account_id、claim.lease_id、lease.scope_key、… 守住此处前置约束，不满足合法路径时立即拒绝继续
                    if (claim.scope_key, claim.account_id, claim.lease_id) != (
                        lease.scope_key,
                        lease.account_id,
                        lease.lease_id,
                    ):
                        # 终止 heartbeat 此条失败路径，将异常交给调用方决定后续处理
                        raise AccountLeaseFenceError("slot claim does not match locked lease")
                    # 等待 slot_backend.heartbeat 完成 heartbeat 此阶段的边界操作
                    await slot_backend.heartbeat(
                        claim=claim,
                        expected_version=claim.version,
                        now=at,
                        expires_at=at + (lease.expires_at - now),
                    )
                # 捕获此处列出的异常，按该分支的规则处理失败
                except (AccountLeaseBackendUnavailableError, AccountLeaseFenceError):
                    # The caller's transaction rolls back quota/cap/window/lease changes on any ownership failure.
                    raise
                # 捕获此处列出的异常，按该分支的规则处理失败
                except Exception as error:
                    # 终止 heartbeat 此条失败路径，将异常交给调用方决定后续处理
                    raise AccountLeaseBackendUnavailableError("slot backend renewal failed") from error
            # 准备 attempt.heartbeat_at，作为当前流程的中间状态或输出数据。
            attempt.heartbeat_at = now
            # 准备 attempt.version，作为当前流程的中间状态或输出数据。
            attempt.version += 1
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return attempt

    # 业务意图：Persist terminal raw evidence before the accounting transaction.
    async def persist_attempt_evidence(
        self,
        *,
        enterprise_id: int,
        request_id: str,
        attempt_no: int,
        evidence: DispatchEvidence,
        at: datetime,
        # Recovery callers without a live clock preserve a missing duration instead of estimating it.
        latency_ms: int | None = None,
        # 恢复写入必须匹配领取版本，正常派发不携带此参数。
        expected_recovery_version: int | None = None,
        enqueue_settlement: bool = False,
        terminal_hook: Callable[..., Awaitable[None]] | None = None,
    ) -> ProviderAttempt:
        """
        Persist terminal raw evidence before the accounting transaction.

        在入账事务前持久化终态 raw usage 证据，并将请求置为 accounting_pending。
        """

        # accounting_pending 只能接收已完成归一化的终态证据。
        if evidence.normalization is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("terminal usage evidence is required")
        # 调用 _db_time 获取 now，供后续业务分支继续处理。
        now = _db_time(at)
        # 准备 normalization，作为当前流程的中间状态或输出数据。
        normalization: UsageNormalizationResult = evidence.normalization
        # 准备 raw，作为当前流程的中间状态或输出数据。
        raw = normalization.raw_usage
        # raw_json/hash 一起持久化，后续重放可验证 provider 原始证据未被替换。
        raw_json = raw.to_json()
        # 依据 evidence.service_tier_observation 区分处理路径，保证 persist_attempt_evidence 只执行适用分支
        if evidence.service_tier_observation:
            # 经 dict 取得 raw_json['service_tier_observation']，供 persist_attempt_evidence 后续步骤使用
            raw_json["service_tier_observation"] = dict(evidence.service_tier_observation)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._session_factory() as session, session.begin():
            # 调用 _locked_request 获取 request，供后续业务分支继续处理。
            request = await self._locked_request(session, enterprise_id, request_id)
            # 调用 _locked_attempt 获取 attempt，供后续业务分支继续处理。
            attempt = await self._locked_attempt(session, enterprise_id, request_id, attempt_no)
            # 已终态 attempt 只允许同证据幂等重放，冲突证据必须拒绝。
            # 在同一行锁内验证恢复所有权，避免 stale 快照覆盖已提交结果。
            if expected_recovery_version is not None and attempt.version != expected_recovery_version:
                # 终止 persist_attempt_evidence 此条失败路径，将异常交给调用方决定后续处理
                raise GatewayStateError("recovery_claim_lost")
            # 依据 attempt.status 区分处理路径，保证 persist_attempt_evidence 只执行适用分支
            if attempt.status in {"succeeded", "partial"}:
                # 用 expected_recovery_version、attempt.settlement_status、attempt.sett… 守住此处前置约束，不满足合法路径时立即拒绝继续
                if (
                    expected_recovery_version is None
                    and (attempt.settlement_attempts or 0) > 0
                    and attempt.settlement_status != "completed"
                ):
                    # 终止 persist_attempt_evidence 此条失败路径，将异常交给调用方决定后续处理
                    raise GatewayStateError("recovery_claim_lost")
                # 根据 attempt.raw_usage_hash != canonical_digest(raw_json) 选择对应业务分支。
                if attempt.raw_usage_hash != canonical_digest(raw_json):
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise GatewayStateError("attempt_evidence_conflict")
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return attempt
            # 只有 dispatching 且已标记可能消费的 attempt 才能写入成功证据。
            # unknown 的确定用量只允许当前恢复领取者补证据。
            allowed = {"dispatching", "unknown_usage"} if expected_recovery_version is not None else {"dispatching"}
            # 用 attempt.status、allowed、attempt.may_have_consumed 守住此处前置约束，不满足合法路径时立即拒绝继续
            if attempt.status not in allowed or not attempt.may_have_consumed:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError("attempt_not_dispatching")
            # 准备 attempt.status，作为当前流程的中间状态或输出数据。
            attempt.status = "succeeded"
            # 准备 attempt.status_code，作为当前流程的中间状态或输出数据。
            attempt.status_code = evidence.status_code
            if evidence.error_code or (evidence.status_code is not None and not 200 <= evidence.status_code < 300):
                request.failure_code = attempt.error_code = (evidence.error_code or "upstream_http_error")[:64]
            # 准备 attempt.first_byte_received，作为当前流程的中间状态或输出数据。
            attempt.first_byte_received = evidence.first_byte_received
            # 准备 attempt.raw_input_tokens，作为当前流程的中间状态或输出数据。
            attempt.raw_input_tokens = raw.raw_input_tokens
            # 准备 attempt.raw_output_tokens，作为当前流程的中间状态或输出数据。
            attempt.raw_output_tokens = raw.raw_output_tokens
            # 准备 attempt.raw_cache_read_tokens，作为当前流程的中间状态或输出数据。
            attempt.raw_cache_read_tokens = raw.raw_cache_read_tokens
            # 准备 attempt.raw_cache_creation_tokens，作为当前流程的中间状态或输出数据。
            attempt.raw_cache_creation_tokens = raw.raw_cache_creation_tokens
            # 准备 attempt.raw_reasoning_tokens，作为当前流程的中间状态或输出数据。
            attempt.raw_reasoning_tokens = raw.raw_reasoning_tokens
            # 准备 attempt.raw_usage_snapshot，作为当前流程的中间状态或输出数据。
            attempt.raw_usage_snapshot = raw_json
            # 依据 evidence.ttft_ms 区分处理路径，保证 persist_attempt_evidence 只执行适用分支
            if evidence.ttft_ms is not None:
                # 为 persist_attempt_evidence 固定 attempt.pricing_snapshot 的成员与顺序，后续处理以此集合为边界
                attempt.pricing_snapshot = {
                    **dict(attempt.pricing_snapshot or {}),
                    "cache_timing": {"ttft_ms": evidence.ttft_ms},
                }
            # 依据 raw.protocol、evidence.status_code、BoolOp.get、attempt.pricing_sna… 区分处理路径，保证 persist_attempt_evidence 只…
            if (
                raw.protocol == "openai_responses"
                and evidence.status_code is not None
                and 200 <= evidence.status_code < 300
                and (attempt.pricing_snapshot or {}).get("response_store") is True
                and (attempt.pricing_snapshot or {}).get("credential_identity")
            ):
                # 复用共享边界 app.domains.accounting.response_affinity，避免在本模块复制其规则
                from app.domains.accounting.response_affinity import response_id

                # 经 response_id 取得 attempt.upstream_response_id，供 persist_attempt_evidence 后续步骤使用
                attempt.upstream_response_id = response_id(raw.upstream_request_id)
            # 调用 canonical_digest 获取 attempt.raw_usage_hash，供后续业务分支继续处理。
            attempt.raw_usage_hash = canonical_digest(raw_json)
            # 准备 attempt.usage_normalization_version，作为当前流程的中间状态或输出数据。
            attempt.usage_normalization_version = normalization.usage_normalization_version
            # 准备 attempt.upstream_request_id，作为当前流程的中间状态或输出数据。
            attempt.upstream_request_id = evidence.upstream_request_id
            # 准备 attempt.upstream_reported_model，作为当前流程的中间状态或输出数据。
            attempt.upstream_reported_model = raw.upstream_reported_model
            # 准备 attempt.usage_quality，作为当前流程的中间状态或输出数据。
            attempt.usage_quality = "exact"
            # 已获得确定用量，关闭未知用量的后续截止处理。
            attempt.unknown_usage_deadline_at = None
            # 保存 attempt.reconciliation_required 的阶段状态，供 persist_attempt_evidence 后续判断与输出复用
            attempt.reconciliation_required = False
            # Evidence replay preserves the original terminal sample under the existing row lock.
            record_attempt_timing(attempt, at=at, latency_ms=latency_ms)
            # 准备 attempt.heartbeat_at，作为当前流程的中间状态或输出数据。
            attempt.heartbeat_at = now
            # 准备 attempt.version，作为当前流程的中间状态或输出数据。
            attempt.version += 1
            # 准备 request.status，作为当前流程的中间状态或输出数据。
            request.status = "accounting_pending"
            # 保存 attempt.settlement_status 的阶段状态，供 persist_attempt_evidence 后续判断与输出复用
            attempt.settlement_status = "pending" if enqueue_settlement else "processing"
            # 保存 attempt.settlement_attempts 的阶段状态，供 persist_attempt_evidence 后续判断与输出复用
            attempt.settlement_attempts = 0
            # 保存 attempt.settlement_next_attempt_at 的阶段状态，供 persist_attempt_evidence 后续判断与输出复用
            attempt.settlement_next_attempt_at = now
            # 保存 attempt.settlement_lease_until 的阶段状态，供 persist_attempt_evidence 后续判断与输出复用
            attempt.settlement_lease_until = (
                None if enqueue_settlement else now + timedelta(seconds=settings.GATEWAY_SETTLEMENT_LEASE_SECONDS)
            )
            # 依据 terminal_hook 区分处理路径，保证 persist_attempt_evidence 只执行适用分支
            if terminal_hook is not None:
                # 等待 terminal_hook 完成 persist_attempt_evidence 此阶段的边界操作
                await terminal_hook(session, request, attempt, evidence, at=at)
            # 准备 request.version，作为当前流程的中间状态或输出数据。
            request.version += 1
            # 准备 request.updated_at，作为当前流程的中间状态或输出数据。
            request.updated_at = now
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return attempt

    # 业务意图：按 enterprise_id+request_id 行锁加载 GatewayRequest。
    @staticmethod
    async def _locked_request(session: AsyncSession, enterprise_id: int, request_id: str) -> GatewayRequest:
        """按 enterprise_id+request_id 行锁加载 GatewayRequest。"""
        # Refresh current ownership state after waiting, retaining this adapter's missing-request error.
        row = await read_request_row(session, enterprise_id=enterprise_id, request_id=request_id)
        # 行不存在时用稳定状态机错误向上层报告，避免返回 None 造成隐式绕过。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("gateway_request_not_found", status_code=404)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return row

    # 业务意图：按 enterprise_id+request_id+attempt_no 行锁加载 ProviderAttempt。
    @staticmethod
    async def _locked_attempt(
        session: AsyncSession,
        enterprise_id: int,
        request_id: str,
        attempt_no: int,
    ) -> ProviderAttempt:
        """按 enterprise_id+request_id+attempt_no 行锁加载 ProviderAttempt。"""
        # The request guard precedes this complete unique identity in every writing caller.
        row = await read_attempt_row(session, enterprise_id=enterprise_id, request_id=request_id, attempt_no=attempt_no)
        # attempt 不存在意味着请求与 provider 责任链断裂，必须中止当前事务。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("provider_attempt_not_found", status_code=404)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return row


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["SqlAlchemyProviderAttemptPort"]
