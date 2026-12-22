"""Bounded, copy-isolated cache for explicitly versioned immutable database snapshots."""

# The caller must revalidate current publication/ownership before constructing a cache key.
import asyncio

# 装配 OrderedDict 依赖，使 snapshot_cache 使用标准接口完成其职责
from collections import OrderedDict

# 装配 Awaitable, Callable, Hashable 依赖，使 snapshot_cache 使用标准接口完成其职责
from collections.abc import Awaitable, Callable, Hashable

# 装配 deepcopy 依赖，使 snapshot_cache 使用标准接口完成其职责
from copy import deepcopy

# 装配 dataclass 依赖，使 snapshot_cache 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 monotonic 依赖，使 snapshot_cache 使用标准接口完成其职责
from time import monotonic

# 装配 Literal 依赖，使 snapshot_cache 使用标准接口完成其职责
from typing import Literal

# 复用共享边界 app.core，避免在本模块复制其规则
from app.core import performance


# Cache pressure is distinct from database errors; only HTTP boundaries decide retry semantics.
class SnapshotLoadUnavailable(RuntimeError):
    """A bounded cache reload could not finish within its local resource budget."""

    def __init__(self, reason: Literal["busy", "timeout"]) -> None:
        """Keep a fixed reason without SQL, cache keys or tenant identifiers."""
        # Callers can observe pressure without exposing sensitive snapshot identities.
        self.reason = reason
        # 调用 super(…).__init__ 完成 __init__ 此阶段的边界操作
        super().__init__("SNAPSHOT_RELOAD_UNAVAILABLE")


@dataclass
class _Flight:
    """Retain a per-key lock until the owner and all queued readers have left."""

    # 固定 lock 的字段类型边界，供构造与后续校验保持一致
    lock: asyncio.Lock
    # 保存 users 的阶段状态，供 snapshot_cache 后续判断与输出复用
    users: int = 0


# Values contain detached DTOs only: no Session, ORM instance, credential or mutable authorization state.
class SnapshotCache[T]:
    """Bound retained snapshots and concurrent fill locks without owning loader tasks."""

    def __init__(
        self,
        *,
        capacity: int = 128,
        max_bytes: int = 2 * 1024 * 1024,
        ttl: float = 300,
        clone: Callable[[T], T] = deepcopy,
        max_loads: int = 8,
        max_pending: int = 64,
        load_timeout: float = 5,
    ) -> None:
        """Limits apply per cache; serialized weight is supplied by the domain loader."""
        # Fixed finite limits are independent of tenant/cardinality; oversized values remain uncached.
        if capacity < 1 or max_bytes < 1 or ttl <= 0 or max_loads < 1 or max_pending < max_loads or load_timeout <= 0:
            # 终止 __init__ 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("snapshot cache limits must be positive")
        # 为 __init__ 固定 (self.capacity, self.max_bytes, self.ttl) 的成员与顺序，后续处理以此集合为边界
        self.capacity, self.max_bytes, self.ttl = capacity, max_bytes, ttl
        # Domain DTOs may use read-only mappings that deepcopy cannot pickle; their constructor supplies isolation.
        self._clone = clone
        # 经 OrderedDict 取得 self._entries，供 __init__ 后续步骤使用
        self._entries: OrderedDict[Hashable, tuple[float, int, T]] = OrderedDict()
        # 为 __init__ 固定 self._flights 的成员与顺序，后续处理以此集合为边界
        self._flights: dict[Hashable, _Flight] = {}
        # 保存 self._bytes 的阶段状态，供 __init__ 后续判断与输出复用
        self._bytes = 0
        # Bound callers as well as loaders; single-key waiters and uncached overflow share this budget.
        self._loads = asyncio.Semaphore(max_loads)
        # 为 __init__ 固定 (self._max_pending, self._load_timeout, self._pending) 的成员与顺序，后续处理以此集合为边界
        self._max_pending, self._load_timeout, self._pending = max_pending, load_timeout, 0

    def _read(self, key: Hashable) -> T | None:
        """Return an independent value and discard expired entries before a refill."""
        # 经 self._entries.get 取得 entry，供 _read 后续步骤使用
        entry = self._entries.get(key)
        # 根据 entry 识别可提前完成的路径，避免继续执行后续步骤
        if entry is None:
            # 将 此分支约定的值 交还调用方，作为 _read 的处理结果
            return None
        # 依据 entry、monotonic 区分处理路径，保证 _read 只执行适用分支
        if entry[0] <= monotonic():
            # 推进 self._bytes 的累计状态，让后续判定包含本轮处理结果
            self._bytes -= self._entries.pop(key)[1]
            # 将 此分支约定的值 交还调用方，作为 _read 的处理结果
            return None
        # 调用 self._entries.move_to_end 完成 _read 此阶段的边界操作
        self._entries.move_to_end(key)
        # 调用 performance.count 完成 _read 此阶段的边界操作
        performance.count("snapshot.hit")
        # 将 self._clone、entry 交还调用方，作为 _read 的处理结果
        return self._clone(entry[2])

    async def get_or_load(self, key: Hashable, loader: Callable[[], Awaitable[tuple[T, int]]]) -> T:
        """Coalesce same-key reads; cancellation never leaves a detached database operation."""
        # 保存 value 的本次读取快照，后续校验以同一份输入为准
        value = self._read(key)
        # 根据 value 识别可提前完成的路径，避免继续执行后续步骤
        if value is not None:
            # 将 value 交还调用方，作为 get_or_load 的处理结果
            return value
        # 调用 performance.count 完成 get_or_load 此阶段的边界操作
        performance.count("snapshot.miss")
        # This non-awaiting admission is atomic on the cache's worker loop; hits never queue behind fills.
        if self._pending >= self._max_pending:
            # 调用 performance.count 完成 get_or_load 此阶段的边界操作
            performance.count("snapshot.busy")
            # 终止 get_or_load 此条失败路径，将异常交给调用方决定后续处理
            raise SnapshotLoadUnavailable("busy")
        # 推进 self._pending 的累计状态，让后续判定包含本轮处理结果
        self._pending += 1
        # 经 asyncio.timeout 取得 deadline，供 get_or_load 后续步骤使用
        deadline = asyncio.timeout(self._load_timeout)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # One deadline covers singleflight, loader admission and the caller-owned DB operation.
            async with deadline:
                # 将 self._fill、key、loader 交还调用方，作为 get_or_load 的处理结果
                return await self._fill(key, loader)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except TimeoutError as exc:
            # A loader's own timeout is not cache pressure and retains its original identity.
            if not deadline.expired():
                # 终止 get_or_load 此条失败路径，将异常交给调用方决定后续处理
                raise
            # 调用 performance.count 完成 get_or_load 此阶段的边界操作
            performance.count("snapshot.timeout")
            # 终止 get_or_load 此条失败路径，将异常交给调用方决定后续处理
            raise SnapshotLoadUnavailable("timeout") from exc
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Cancellation unwinds the loader in-place before making its budget reusable.
            self._pending -= 1

    async def _load(self, loader: Callable[[], Awaitable[tuple[T, int]]]) -> tuple[T, int]:
        """Apply the same database-load bound to normal fills and intentional cache bypasses."""
        # No detached tasks or sessions: caller transaction rollback still owns cancellation cleanup.
        async with self._loads:
            # 把资源使用限定在 performance.phase('snapshot.load') 内，退出时交还上下文管理器收尾
            with performance.phase("snapshot.load"):
                # 将 loader 交还调用方，作为 _load 的处理结果
                return await loader()

    async def _fill(self, key: Hashable, loader: Callable[[], Awaitable[tuple[T, int]]]) -> T:
        """Coalesce accepted misses while keeping each request's own session and read view."""
        # Lock-table overflow may bypass storage, but never the reload semaphore or deadline.
        flight = self._flights.get(key)
        # 依据 flight 区分处理路径，保证 _fill 只执行适用分支
        if flight is None:
            # 依据 self.capacity、len、self._flights 区分处理路径，保证 _fill 只执行适用分支
            if len(self._flights) >= self.capacity:
                # Distinct-key bursts cannot create an unbounded table of pending locks or background tasks.
                performance.count("snapshot.bypass")
                # 将 self._load、loader 交还调用方，作为 _fill 的处理结果
                return (await self._load(loader))[0]
            # 经 _Flight 取得 flight, self._flights[key]，供 _fill 后续步骤使用
            flight = self._flights[key] = _Flight(asyncio.Lock())
        # 推进 flight.users 的累计状态，让后续判定包含本轮处理结果
        flight.users += 1
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 在 flight.lock 的协调范围内处理共享状态，避免未受控的并发交错
            async with flight.lock:
                # 保存 value 的本次读取快照，后续校验以同一份输入为准
                value = self._read(key)
                # 根据 value 识别可提前完成的路径，避免继续执行后续步骤
                if value is not None:
                    # 将 value 交还调用方，作为 _fill 的处理结果
                    return value
                # Run inside the owner's request/session; a failed/cancelled fill publishes no cache entry.
                value, weight = await self._load(loader)
                # 依据 weight、self.max_bytes 区分处理路径，保证 _fill 只执行适用分支
                if 0 < weight <= self.max_bytes:
                    # 逐轮处理 self._entries、self.capacity、self.max_bytes、len、self._bytes，使 _fill 按声明的范围推进
                    while self._entries and (
                        len(self._entries) >= self.capacity or self._bytes + weight > self.max_bytes
                    ):
                        # 推进 self._bytes 的累计状态，让后续判定包含本轮处理结果
                        self._bytes -= self._entries.popitem(last=False)[1][1]
                    # 为 _fill 固定 self._entries[key] 的成员与顺序，后续处理以此集合为边界
                    self._entries[key] = (monotonic() + self.ttl, weight, self._clone(value))
                    # 推进 self._bytes 的累计状态，让后续判定包含本轮处理结果
                    self._bytes += weight
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # Expose uncached/oversized loads instead of making an intentional bypass look like repeated misses.
                    performance.count("snapshot.bypass")
                # 将 value 交还调用方，作为 _fill 的处理结果
                return value
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Keep the shared lock discoverable while any waiter remains, including cancelled waiters.
            flight.users -= 1
            # 依据 flight.users 区分处理路径，保证 _fill 只执行适用分支
            if not flight.users:
                # 通过 self._flights.pop 维护 _fill 的阶段集合，使后续成员处理基于最新状态
                self._flights.pop(key, None)
