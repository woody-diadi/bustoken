"""Deterministic in-memory fakes for scheduler and concurrency tests.

（中文补充）这些内存桩刻意复刻真实后端的原子性语义：
- ``asyncio.Lock`` 模拟数据库行锁 / Redis Lua 脚本的原子临界区，保证
  “容量检查 + 写入”这一跨步骤操作在单进程内不被打断；
- ``lease_guard`` 的快照回滚模拟事务的提交/回滚边界；
- 所有版本围栏检查与真实实现一致，用于验证 CAS 冲突路径。
"""

# 模块说明：实现 fakes 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 fakes 使用标准接口完成其职责
import asyncio

# 装配 AsyncIterator, Sequence 依赖，使 fakes 使用标准接口完成其职责
from collections.abc import AsyncIterator, Sequence

# 装配 asynccontextmanager 依赖，使 fakes 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 装配 replace 依赖，使 fakes 使用标准接口完成其职责
from dataclasses import replace

# 装配 datetime 依赖，使 fakes 使用标准接口完成其职责
from datetime import datetime

# 装配 Decimal 依赖，使 fakes 使用标准接口完成其职责
from decimal import Decimal

# 复用共享边界 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.contracts import (
    ZERO,
    AccountLeaseBackendUnavailableError,
    AccountLeaseConflictError,
    AccountLeaseFenceError,
    AccountLeaseRecord,
    AccountLeaseSlotAcquireResult,
    AccountLeaseSlotClaim,
    AcquireAccountLeaseCommand,
    CandidateFacts,
    ClaimBackendUnavailableError,
    ClaimHandle,
    PoolRoute,
    ReserveWindowsCommand,
    SchedulingRequest,
    WindowBucket,
    WindowPolicy,
    WindowRepositoryUnavailableError,
    WindowReservation,
    WindowReservationConflictError,
    WindowType,
    WindowUsage,
)


# 业务意图：One fake implementing both read scheduling and window persistence.
class InMemorySupplySchedulerRepository:
    """One fake implementing both read scheduling and window persistence."""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(
        self,
        *,
        candidates: Sequence[CandidateFacts] = (),
        policies: Sequence[WindowPolicy] = (),
        pool_routes: Sequence[PoolRoute] = (),
    ) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.candidates，供后续业务分支继续处理。
        self.candidates = list(candidates)
        # 调用 list 获取 self.policies，供后续业务分支继续处理。
        self.policies = list(policies)
        # 准备 self.pool_routes，作为当前流程的中间状态或输出数据。
        self.pool_routes = {route.pool_id: route for route in pool_routes}
        # 遍历 self.candidates，逐项执行当前集合的处理逻辑。
        for candidate in self.candidates:
            # 调用 get 获取 route，供后续业务分支继续处理。
            route = self.pool_routes.get(candidate.pool_id)
            # 根据 route is None 选择对应业务分支。
            if route is None:
                # 调用 PoolRoute 获取 self.pool_routes[candidate.pool_id]，供后续业务分支继续处理。
                self.pool_routes[candidate.pool_id] = PoolRoute(
                    scope_key=candidate.scope_key,
                    pool_id=candidate.pool_id,
                    provider_id=candidate.provider_id,
                )
            # 根据 route.scope_key != candidate.scope_key or route.provider_id != candidate.provider… 选择对应业务分支。
            elif route.scope_key != candidate.scope_key or route.provider_id != candidate.provider_id:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("candidate does not match configured pool route")
        # 准备 self.reservations，作为当前流程的中间状态或输出数据。
        self.reservations: dict[int, WindowReservation] = {}
        # 准备 self.sticky_bindings，作为当前流程的中间状态或输出数据。
        self.sticky_bindings: dict[tuple[str, int, bytes], int] = {}
        # 准备 self._next_reservation_id，作为当前流程的中间状态或输出数据。
        self._next_reservation_id = 1
        # 互斥锁模拟真实实现中“行锁 / Lua 脚本”的原子临界区：所有并发写操作
        # 都串行化，确保容量检查与写入之间不会被其它协程插入。
        self._guard = asyncio.Lock()
        # 调用 set 获取 self.fail_operations，供后续业务分支继续处理。
        self.fail_operations: set[str] = set()
        # 准备 self.route_loads，作为当前流程的中间状态或输出数据。
        self.route_loads: list[int] = []
        # 准备 self.candidate_loads，作为当前流程的中间状态或输出数据。
        self.candidate_loads: list[int] = []

    # 业务意图：按 方法 _fail 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    def _fail(self, operation: str) -> None:
        """按 方法 _fail 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 根据 operation in self.fail_operations 选择对应业务分支。
        if operation in self.fail_operations:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise WindowRepositoryUnavailableError(operation)

    # 业务意图：按 方法 load_pool_route 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    async def load_pool_route(
        self,
        pool_id: int,
    ) -> PoolRoute | None:
        """按 方法 load_pool_route 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 调用 _fail 完成当前阶段的外部交互或状态处理。
        self._fail("load_pool_route")
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.route_loads.append(pool_id)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.pool_routes.get(pool_id)

    # 业务意图：按 方法 load_candidates 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    async def load_candidates(
        self,
        request: SchedulingRequest,
    ) -> tuple[CandidateFacts, ...]:
        """按 方法 load_candidates 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 调用 _fail 完成当前阶段的外部交互或状态处理。
        self._fail("load_candidates")
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.candidate_loads.append(request.pool_id)
        # 准备 sticky_account，作为当前流程的中间状态或输出数据。
        sticky_account = (
            self.sticky_bindings.get(
                (
                    request.scope_key,
                    request.pool_id,
                    request.sticky_key_hash,
                )
            )
            if request.sticky_key_hash is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(
            replace(candidate, sticky=candidate.account_id == sticky_account)
            if sticky_account is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else candidate
            for candidate in self.candidates
            if candidate.scope_key == request.scope_key and candidate.pool_id == request.pool_id
        )

    # 业务意图：按 方法 reservation_guard 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    @asynccontextmanager
    async def reservation_guard(self) -> AsyncIterator[None]:
        # 模拟真实实现的事务边界（reservation_guard + SELECT ... FOR UPDATE）：
        # 临界区内完成的“读历史策略 -> 查已占用 -> 容量核对 -> 插入”整体生效，
        # 不会在中间暴露部分状态给并发读者。
        """按 方法 reservation_guard 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 调用 _fail 完成当前阶段的外部交互或状态处理。
        self._fail("reservation_guard")
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._guard:
            # 执行当前表达式，保持其副作用和初始化时序。
            yield

    # 业务意图：按 方法 lock_policy_history 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    async def lock_policy_history(
        self,
        *,
        scope_key: str,
        account_id: int,
    ) -> tuple[WindowPolicy, ...]:
        """按 方法 lock_policy_history 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 调用 _fail 完成当前阶段的外部交互或状态处理。
        self._fail("lock_policy_history")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(
            policy for policy in self.policies if policy.scope_key == scope_key and policy.account_id == account_id
        )

    # 业务意图：按 方法 list_attempt_reservations 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    async def list_attempt_reservations(
        self,
        *,
        scope_key: str,
        request_id: str,
        attempt_no: int,
        for_update: bool,
    ) -> tuple[WindowReservation, ...]:
        """按 方法 list_attempt_reservations 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del for_update
        # 调用 _fail 完成当前阶段的外部交互或状态处理。
        self._fail("list_attempt_reservations")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(
            sorted(
                (
                    reservation
                    for reservation in self.reservations.values()
                    if reservation.scope_key == scope_key
                    and reservation.request_id == request_id
                    and reservation.attempt_no == attempt_no
                ),
                key=lambda item: item.window_type.value,
            )
        )

    # 业务意图：按 方法 window_usage 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    async def window_usage(
        self,
        *,
        scope_key: str,
        account_id: int,
        window_type: WindowType,
        bucket: WindowBucket,
        now: datetime,
        exclude_reservation_ids: Sequence[int] = (),
    ) -> WindowUsage:
        """按 方法 window_usage 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 调用 _fail 完成当前阶段的外部交互或状态处理。
        self._fail("window_usage")
        # 调用 set 获取 excluded，供后续业务分支继续处理。
        excluded = set(exclude_reservation_ids)
        # 准备 confirmed，作为当前流程的中间状态或输出数据。
        confirmed = ZERO
        # 准备 reserved，作为当前流程的中间状态或输出数据。
        reserved = ZERO
        # 遍历 self.reservations.values()，逐项执行当前集合的处理逻辑。
        for reservation in self.reservations.values():
            # 根据 reservation.id in excluded or reservation.scope_key != scope_key or reservation.a… 选择对应业务分支。
            if (
                reservation.id in excluded
                or reservation.scope_key != scope_key
                or reservation.account_id != account_id
                or reservation.window_type is not window_type
                or reservation.window_started_at != bucket.starts_at
                or reservation.window_ends_at != bucket.ends_at
            ):
                # 根据当前条件调整循环控制流。
                continue
            # 根据 reservation.status in {'settled', 'late_settled'} 选择对应业务分支。
            if reservation.status in {"settled", "late_settled"}:
                # 准备 confirmed，作为当前流程的中间状态或输出数据。
                confirmed += reservation.confirmed_quota_eq
            # 根据 reservation.status == 'reserved' and reservation.expires_at > now 选择对应业务分支。
            elif reservation.status == "reserved" and (
                reservation.expires_at > now or reservation.settlement_quality == "pending"
            ):
                # 准备 reserved，作为当前流程的中间状态或输出数据。
                reserved += reservation.estimated_quota_eq
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return WindowUsage(confirmed=confirmed, reserved=reserved)

    # 业务意图：按 方法 insert_reservation 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    async def insert_reservation(
        self,
        *,
        policy: WindowPolicy,
        bucket: WindowBucket,
        command: ReserveWindowsCommand,
        estimated_quota_eq: Decimal,
        expires_at: datetime,
    ) -> WindowReservation:
        """按 方法 insert_reservation 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 调用 _fail 完成当前阶段的外部交互或状态处理。
        self._fail("insert_reservation")
        # 根据 any((reservation.scope_key == command.scope_key and reservation.request_id == com… 选择对应业务分支。
        if any(
            reservation.scope_key == command.scope_key
            and reservation.request_id == command.request_id
            and reservation.attempt_no == command.attempt_no
            and reservation.window_type is policy.window_type
            for reservation in self.reservations.values()
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise WindowReservationConflictError("duplicate in-memory reservation")
        # 调用 WindowReservation 获取 reservation，供后续业务分支继续处理。
        reservation = WindowReservation(
            id=self._next_reservation_id,
            enterprise_id=command.enterprise_id,
            scope_key=command.scope_key,
            account_id=command.account_id,
            policy_id=policy.id,
            policy_version=policy.version,
            request_id=command.request_id,
            attempt_no=command.attempt_no,
            window_type=policy.window_type,
            window_started_at=bucket.starts_at,
            window_ends_at=bucket.ends_at,
            estimated_quota_eq=estimated_quota_eq,
            confirmed_quota_eq=ZERO,
            settlement_quality=None,
            overrun_quota_eq=ZERO,
            status="reserved",
            expires_at=expires_at,
            heartbeat_at=command.now,
            settled_at=None,
            released_at=None,
            created_at=command.now,
            version=1,
        )
        # 准备 self.reservations[reservation.id]，作为当前流程的中间状态或输出数据。
        self.reservations[reservation.id] = reservation
        # 准备 self._next_reservation_id，作为当前流程的中间状态或输出数据。
        self._next_reservation_id += 1
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return reservation

    # 业务意图：按 方法 transition_reservation 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    async def transition_reservation(
        self,
        *,
        reservation: WindowReservation,
        expected_version: int,
        status: str,
        confirmed_quota_eq: Decimal,
        settlement_quality: str | None,
        overrun_quota_eq: Decimal,
        at: datetime,
    ) -> WindowReservation:
        """按 方法 transition_reservation 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 调用 _fail 完成当前阶段的外部交互或状态处理。
        self._fail("transition_reservation")
        # 调用 get 获取 current，供后续业务分支继续处理。
        current = self.reservations.get(reservation.id)
        # 根据 current is None or current.scope_key != reservation.scope_key or current.version… 选择对应业务分支。
        if current is None or current.scope_key != reservation.scope_key or current.version != expected_version:
            # 版本围栏冲突：真实实现由“行锁 + version 校验”保证同一时刻只有
            # 一个写入者能推进状态，这里用字典比对等价模拟。
            raise WindowReservationConflictError("in-memory reservation CAS conflict")
        # 调用 replace 获取 updated，供后续业务分支继续处理。
        updated = replace(
            current,
            status=status,
            confirmed_quota_eq=confirmed_quota_eq,
            settlement_quality=settlement_quality,
            overrun_quota_eq=overrun_quota_eq,
            heartbeat_at=at,
            settled_at=at if status in {"settled", "late_settled"} else None,
            released_at=at if status in {"released", "expired"} else None,
            version=current.version + 1,
        )
        # 准备 self.reservations[current.id]，作为当前流程的中间状态或输出数据。
        self.reservations[current.id] = updated
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return updated


# 业务意图：Failure-injectable Redis/claim test double.
class FakeRedisWindowClaimAccelerator:
    """Failure-injectable Redis/claim test double.

    Claims are hints only.  The reservation repository lock and CAS rules remain
    authoritative when this fake is unavailable or reports contention.
    """

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.fail_acquire，作为当前流程的中间状态或输出数据。
        self.fail_acquire = False
        # 准备 self.fail_release，作为当前流程的中间状态或输出数据。
        self.fail_release = False
        # 准备 self.force_contention，作为当前流程的中间状态或输出数据。
        self.force_contention = False
        # 准备 self._counter，作为当前流程的中间状态或输出数据。
        self._counter = 0
        # 准备 self._by_key，作为当前流程的中间状态或输出数据。
        self._by_key: dict[tuple[str, int, str, int], ClaimHandle] = {}
        # 准备 self._by_id，作为当前流程的中间状态或输出数据。
        self._by_id: dict[str, tuple[str, int, str, int]] = {}

    # 业务意图：按 方法 acquire 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    async def acquire(
        self,
        *,
        scope_key: str,
        account_id: int,
        request_id: str,
        attempt_no: int,
    ) -> ClaimHandle | None:
        """按 方法 acquire 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 根据 self.fail_acquire 选择对应业务分支。
        if self.fail_acquire:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ClaimBackendUnavailableError("fake redis unavailable")
        # 准备 key，作为当前流程的中间状态或输出数据。
        key = (scope_key, account_id, request_id, attempt_no)
        # 根据 self.force_contention or key in self._by_key 选择对应业务分支。
        if self.force_contention or key in self._by_key:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 准备 self._counter，作为当前流程的中间状态或输出数据。
        self._counter += 1
        # 调用 ClaimHandle 获取 handle，供后续业务分支继续处理。
        handle = ClaimHandle(f"claim:{self._counter}")
        # 准备 self._by_key[key]，作为当前流程的中间状态或输出数据。
        self._by_key[key] = handle
        # 准备 self._by_id[handle.claim_id]，作为当前流程的中间状态或输出数据。
        self._by_id[handle.claim_id] = key
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return handle

    # 业务意图：按 方法 release 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    async def release(self, handle: ClaimHandle) -> None:
        """按 方法 release 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 根据 self.fail_release 选择对应业务分支。
        if self.fail_release:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ClaimBackendUnavailableError("fake redis release failed")
        # 调用 pop 获取 key，供后续业务分支继续处理。
        key = self._by_id.pop(handle.claim_id, None)
        # 根据 key is not None 选择对应业务分支。
        if key is not None:
            # 调用 pop 完成当前阶段的外部交互或状态处理。
            self._by_key.pop(key, None)


# 业务意图：Atomic, TTL-aware Redis-slot test double with fencing versions.
class FakeAtomicAccountSlotBackend:
    """Atomic, TTL-aware Redis-slot test double with fencing versions."""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 set 获取 self.fail_operations，供后续业务分支继续处理。
        self.fail_operations: set[str] = set()
        # 互斥锁等价模拟 Redis Lua 脚本的原子临界区：acquire 中的
        # “清过期 -> 去重 -> 容量核对 -> 插入”必须整体不被打断，否则两个进程
        # 可能同时通过容量检查而超卖并发槽位。
        self._guard = asyncio.Lock()
        # 准备 self._counter，作为当前流程的中间状态或输出数据。
        self._counter = 0
        # 准备 self._claims，作为当前流程的中间状态或输出数据。
        self._claims: dict[str, AccountLeaseSlotClaim] = {}
        # 准备 self._claim_by_lease，作为当前流程的中间状态或输出数据。
        self._claim_by_lease: dict[tuple[str, int, str], str] = {}

    # 业务意图：按 方法 _fail 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    def _fail(self, operation: str) -> None:
        """按 方法 _fail 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 根据 operation in self.fail_operations 选择对应业务分支。
        if operation in self.fail_operations:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountLeaseBackendUnavailableError(f"fake slot backend {operation} failed")

    # 业务意图：按 方法 _purge 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    def _purge(self, now: datetime) -> None:
        # 模拟 Lua 脚本的 TTL 过期回收：到期槽位在每次操作前被清除，
        # 保证“过期即失效、可被重新占用”这一不变式。
        """按 方法 _purge 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 调用 tuple 获取 expired_ids，供后续业务分支继续处理。
        expired_ids = tuple(claim_id for claim_id, claim in self._claims.items() if claim.expires_at <= now)
        # 遍历 expired_ids，逐项执行当前集合的处理逻辑。
        for claim_id in expired_ids:
            # 调用 pop 获取 claim，供后续业务分支继续处理。
            claim = self._claims.pop(claim_id)
            # 调用 pop 完成当前阶段的外部交互或状态处理。
            self._claim_by_lease.pop(
                (claim.scope_key, claim.account_id, claim.lease_id),
                None,
            )

    # 业务意图：按 方法 acquire 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    async def acquire(
        self,
        command: AcquireAccountLeaseCommand,
    ) -> AccountLeaseSlotAcquireResult:
        """按 方法 acquire 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 调用 _fail 完成当前阶段的外部交互或状态处理。
        self._fail("acquire")
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._guard:
            # 调用 _purge 完成当前阶段的外部交互或状态处理。
            self._purge(command.now)
            # 准备 lease_key，作为当前流程的中间状态或输出数据。
            lease_key = (
                command.scope_key,
                command.account_id,
                command.lease_id,
            )
            # 调用 get 获取 existing_id，供后续业务分支继续处理。
            existing_id = self._claim_by_lease.get(lease_key)
            # 根据 existing_id is not None 选择对应业务分支。
            if existing_id is not None:
                # 同一 lease_id 重复获取视为重放（REPLAYED 语义），直接返回
                # 已存在的槽位，避免同一请求重复占用并发容量。
                return AccountLeaseSlotAcquireResult(
                    claim=self._claims[existing_id],
                    retry_at=None,
                )
            # 调用 tuple 获取 account_claims，供后续业务分支继续处理。
            account_claims = tuple(
                claim
                for claim in self._claims.values()
                if claim.scope_key == command.scope_key and claim.account_id == command.account_id
            )
            # 根据 len(account_claims) >= command.max_concurrency 选择对应业务分支。
            if len(account_claims) >= command.max_concurrency:
                # 容量已满：返回最早到期槽位的时间作为 retry_at，调用方据此
                # 退避等待，而不是盲目轮询。
                return AccountLeaseSlotAcquireResult(
                    claim=None,
                    retry_at=min(claim.expires_at for claim in account_claims),
                )
            # 准备 self._counter，作为当前流程的中间状态或输出数据。
            self._counter += 1
            # 调用 AccountLeaseSlotClaim 获取 claim，供后续业务分支继续处理。
            claim = AccountLeaseSlotClaim(
                claim_id=f"slot:{self._counter}",
                scope_key=command.scope_key,
                account_id=command.account_id,
                lease_id=command.lease_id,
                expires_at=command.expires_at,
                version=1,
            )
            # 准备 self._claims[claim.claim_id]，作为当前流程的中间状态或输出数据。
            self._claims[claim.claim_id] = claim
            # 准备 self._claim_by_lease[lease_key]，作为当前流程的中间状态或输出数据。
            self._claim_by_lease[lease_key] = claim.claim_id
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return AccountLeaseSlotAcquireResult(
                claim=claim,
                retry_at=None,
            )

    async def read_claim(
        self, *, scope_key: str, account_id: int, lease_id: str, now: datetime
    ) -> AccountLeaseSlotClaim:
        """Observe an existing live claim without acquiring capacity or changing its expiry."""
        # Use the same failure and atomicity boundaries as the production read-only Redis operation.
        self._fail("read_claim")
        # 把资源使用限定在 self._guard 内，退出时交还上下文管理器收尾
        async with self._guard:
            # 经 self._claim_by_lease.get 取得 identity，供 read_claim 后续步骤使用
            identity = self._claim_by_lease.get((scope_key, account_id, lease_id))
            # 保存 claim 的阶段状态，供 read_claim 后续判断与输出复用
            claim = self._claims.get(identity) if identity is not None else None
            # 用 claim、claim.expires_at、now 守住此处前置约束，不满足合法路径时立即拒绝继续
            if claim is None or claim.expires_at <= now:
                # 终止 read_claim 此条失败路径，将异常交给调用方决定后续处理
                raise AccountLeaseFenceError("fake slot is missing or expired")
            # 将 claim 交还调用方，作为 read_claim 的处理结果
            return claim

    # 业务意图：按 方法 heartbeat 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    async def heartbeat(
        self,
        *,
        claim: AccountLeaseSlotClaim,
        expected_version: int,
        now: datetime,
        expires_at: datetime,
    ) -> AccountLeaseSlotClaim:
        """按 方法 heartbeat 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 调用 _fail 完成当前阶段的外部交互或状态处理。
        self._fail("heartbeat")
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._guard:
            # 调用 _purge 完成当前阶段的外部交互或状态处理。
            self._purge(now)
            # 调用 get 获取 current，供后续业务分支继续处理。
            current = self._claims.get(claim.claim_id)
            # 根据 current is None or current.scope_key != claim.scope_key or current.account_id !=… 选择对应业务分支。
            if (
                current is None
                or current.scope_key != claim.scope_key
                or current.account_id != claim.account_id
                or current.lease_id != claim.lease_id
                or current.version != expected_version
            ):
                # 围栏校验：槽位已被释放、过期或被他人续期（版本递增）时，
                # 旧持有者的心跳必须失败，禁止延长一个已不属于它的槽位。
                raise AccountLeaseFenceError("fake slot heartbeat fence is stale")
            # 根据 expires_at <= now 选择对应业务分支。
            if expires_at <= now:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("slot heartbeat expiry must follow now")
            # 调用 replace 获取 updated，供后续业务分支继续处理。
            updated = replace(
                current,
                expires_at=expires_at,
                version=current.version + 1,
            )
            # 准备 self._claims[current.claim_id]，作为当前流程的中间状态或输出数据。
            self._claims[current.claim_id] = updated
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return updated

    # 业务意图：按 方法 release 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    async def release(
        self,
        *,
        claim: AccountLeaseSlotClaim,
        expected_version: int,
        now: datetime,
    ) -> None:
        """按 方法 release 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 调用 _fail 完成当前阶段的外部交互或状态处理。
        self._fail("release")
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._guard:
            # 调用 _purge 完成当前阶段的外部交互或状态处理。
            self._purge(now)
            # 调用 get 获取 current，供后续业务分支继续处理。
            current = self._claims.get(claim.claim_id)
            # 根据 current is None or current.scope_key != claim.scope_key or current.account_id !=… 选择对应业务分支。
            if (
                current is None
                or current.scope_key != claim.scope_key
                or current.account_id != claim.account_id
                or current.lease_id != claim.lease_id
                or current.version != expected_version
            ):
                # 围栏校验：仅持有者本人（claim_id + version 匹配）可释放槽位，
                # 防止旧请求误释放他人重新占用的槽位。
                raise AccountLeaseFenceError("fake slot release fence is stale")
            # 调用 pop 完成当前阶段的外部交互或状态处理。
            self._claims.pop(current.claim_id)
            # 调用 pop 完成当前阶段的外部交互或状态处理。
            self._claim_by_lease.pop(
                (
                    current.scope_key,
                    current.account_id,
                    current.lease_id,
                ),
                None,
            )

    # 业务意图：按 方法 active_count 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    async def active_count(
        self,
        *,
        scope_key: str,
        account_id: int,
        now: datetime,
    ) -> int:
        """按 方法 active_count 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._guard:
            # 调用 _purge 完成当前阶段的外部交互或状态处理。
            self._purge(now)
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return sum(
                claim.scope_key == scope_key and claim.account_id == account_id for claim in self._claims.values()
            )


# 业务意图：Transactional in-memory lease audit repository.
class InMemoryAccountLeaseRepository:
    """Transactional in-memory lease audit repository."""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.leases，作为当前流程的中间状态或输出数据。
        self.leases: dict[int, AccountLeaseRecord] = {}
        # 调用 set 获取 self.fail_operations，供后续业务分支继续处理。
        self.fail_operations: set[str] = set()
        # 准备 self._next_id，作为当前流程的中间状态或输出数据。
        self._next_id = 1
        # 调用 Lock 获取 self._guard，供后续业务分支继续处理。
        self._guard = asyncio.Lock()

    # 业务意图：按 方法 _fail 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    def _fail(self, operation: str) -> None:
        """按 方法 _fail 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 根据 operation in self.fail_operations 选择对应业务分支。
        if operation in self.fail_operations:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountLeaseConflictError(f"in-memory lease {operation} failed")

    # 业务意图：按 方法 lease_guard 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    @asynccontextmanager
    async def lease_guard(self) -> AsyncIterator[None]:
        """按 方法 lease_guard 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 调用 _fail 完成当前阶段的外部交互或状态处理。
        self._fail("lease_guard")
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._guard:
            # 快照回滚模拟数据库事务边界：临界区内任意异常都会把 leases 字典
            # 恢复到进入前状态，等价于 UoW 回滚。
            snapshot = dict(self.leases)
            # 准备 next_id，作为当前流程的中间状态或输出数据。
            next_id = self._next_id
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 执行当前表达式，保持其副作用和初始化时序。
                yield
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except BaseException:
                # 准备 self.leases，作为当前流程的中间状态或输出数据。
                self.leases = snapshot
                # 准备 self._next_id，作为当前流程的中间状态或输出数据。
                self._next_id = next_id
                # 显式终止当前流程并向上层传递可识别的错误。
                raise

    # 业务意图：按 方法 get_attempt_lease 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    async def get_attempt_lease(
        self,
        *,
        scope_key: str,
        request_id: str,
        attempt_no: int,
        for_update: bool,
    ) -> AccountLeaseRecord | None:
        """按 方法 get_attempt_lease 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del for_update
        # 调用 _fail 完成当前阶段的外部交互或状态处理。
        self._fail("get_attempt_lease")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return next(
            (
                record
                for record in self.leases.values()
                if record.scope_key == scope_key and record.request_id == request_id and record.attempt_no == attempt_no
            ),
            None,
        )

    # 业务意图：按 方法 get_lease 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    async def get_lease(
        self,
        *,
        scope_key: str,
        lease_id: str,
        for_update: bool,
    ) -> AccountLeaseRecord | None:
        """按 方法 get_lease 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del for_update
        # 调用 _fail 完成当前阶段的外部交互或状态处理。
        self._fail("get_lease")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return next(
            (
                record
                for record in self.leases.values()
                if record.scope_key == scope_key and record.lease_id == lease_id
            ),
            None,
        )

    # 业务意图：按 方法 insert_lease 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    async def insert_lease(
        self,
        command: AcquireAccountLeaseCommand,
    ) -> AccountLeaseRecord:
        """按 方法 insert_lease 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 调用 _fail 完成当前阶段的外部交互或状态处理。
        self._fail("insert_lease")
        # 根据 any((record.lease_id == command.lease_id or (record.scope_key == command.scope_ke… 选择对应业务分支。
        if any(
            record.lease_id == command.lease_id
            or (
                record.scope_key == command.scope_key
                and record.request_id == command.request_id
                and record.attempt_no == command.attempt_no
            )
            for record in self.leases.values()
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountLeaseConflictError("duplicate in-memory lease")
        # 调用 AccountLeaseRecord 获取 record，供后续业务分支继续处理。
        record = AccountLeaseRecord(
            id=self._next_id,
            lease_id=command.lease_id,
            enterprise_id=command.enterprise_id,
            scope_key=command.scope_key,
            account_id=command.account_id,
            request_id=command.request_id,
            attempt_no=command.attempt_no,
            acquired_at=command.now,
            expires_at=command.expires_at,
            heartbeat_at=None,
            released_at=None,
            version=1,
        )
        # 准备 self.leases[record.id]，作为当前流程的中间状态或输出数据。
        self.leases[record.id] = record
        # 准备 self._next_id，作为当前流程的中间状态或输出数据。
        self._next_id += 1
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return record

    # 业务意图：按 方法 heartbeat_lease 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    async def heartbeat_lease(
        self,
        *,
        record: AccountLeaseRecord,
        expected_version: int,
        now: datetime,
        expires_at: datetime,
    ) -> AccountLeaseRecord:
        """按 方法 heartbeat_lease 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 调用 _fail 完成当前阶段的外部交互或状态处理。
        self._fail("heartbeat_lease")
        # 调用 get 获取 current，供后续业务分支继续处理。
        current = self.leases.get(record.id)
        # 根据 current is None or current.scope_key != record.scope_key or current.lease_id != r… 选择对应业务分支。
        if (
            current is None
            or current.scope_key != record.scope_key
            or current.lease_id != record.lease_id
            or current.version != expected_version
            or current.released_at is not None
            or current.expires_at <= now
        ):
            # 续期围栏：版本、未释放、未过期三条件缺一不可——已释放或已过期的
            # 租约不允许被续期，防止“复活”已回收的租约。
            raise AccountLeaseFenceError("in-memory heartbeat row fence is stale")
        # 调用 replace 获取 updated，供后续业务分支继续处理。
        updated = replace(
            current,
            heartbeat_at=now,
            expires_at=expires_at,
            version=current.version + 1,
        )
        # 准备 self.leases[current.id]，作为当前流程的中间状态或输出数据。
        self.leases[current.id] = updated
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return updated

    # 业务意图：按 方法 release_lease 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    async def release_lease(
        self,
        *,
        record: AccountLeaseRecord,
        expected_version: int,
        now: datetime,
    ) -> AccountLeaseRecord:
        """按 方法 release_lease 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 调用 _fail 完成当前阶段的外部交互或状态处理。
        self._fail("release_lease")
        # 调用 get 获取 current，供后续业务分支继续处理。
        current = self.leases.get(record.id)
        # 根据 current is None or current.scope_key != record.scope_key or current.lease_id != r… 选择对应业务分支。
        if (
            current is None
            or current.scope_key != record.scope_key
            or current.lease_id != record.lease_id
            or current.version != expected_version
            or current.released_at is not None
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountLeaseFenceError("in-memory release row fence is stale")
        # 调用 replace 获取 updated，供后续业务分支继续处理。
        updated = replace(
            current,
            released_at=now,
            version=current.version + 1,
        )
        # 准备 self.leases[current.id]，作为当前流程的中间状态或输出数据。
        self.leases[current.id] = updated
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return updated

    # 业务意图：按 方法 recover_expired_leases 的测试替身契约执行可控操作，并保留状态变化供断言检查。
    async def recover_expired_leases(
        self,
        *,
        scope_key: str,
        account_id: int,
        now: datetime,
    ) -> tuple[AccountLeaseRecord, ...]:
        # 超时回收：把“未释放且已过 expires_at”的租约全部标记为已回收
        # （released_at = 回收时刻），使并发槽位（若还有）可被再次获取。
        # 真实实现通过 SELECT ... FOR UPDATE + 逐行 CAS 保证并发安全。
        """按 方法 recover_expired_leases 的测试替身契约执行可控操作，并保留状态变化供断言检查。"""
        # 调用 _fail 完成当前阶段的外部交互或状态处理。
        self._fail("recover_expired_leases")
        # 准备 recovered，作为当前流程的中间状态或输出数据。
        recovered: list[AccountLeaseRecord] = []
        # 遍历 tuple(self.leases.items())，逐项执行当前集合的处理逻辑。
        for record_id, record in tuple(self.leases.items()):
            # 根据 record.scope_key != scope_key or record.account_id != account_id or record.releas… 选择对应业务分支。
            if (
                record.scope_key != scope_key
                or record.account_id != account_id
                or record.released_at is not None
                or record.expires_at > now
            ):
                # 根据当前条件调整循环控制流。
                continue
            # 调用 replace 获取 updated，供后续业务分支继续处理。
            updated = replace(
                record,
                released_at=now,
                version=record.version + 1,
            )
            # 准备 self.leases[record_id]，作为当前流程的中间状态或输出数据。
            self.leases[record_id] = updated
            # 调用 append 完成当前阶段的外部交互或状态处理。
            recovered.append(updated)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(recovered)
