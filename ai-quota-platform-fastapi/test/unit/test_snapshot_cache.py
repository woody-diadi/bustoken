"""Snapshot isolation, bounded storage and cancellation-safe singleflight."""

# All loaders are controlled coroutines; no database or deployment settings participate.
import asyncio

# 装配 AsyncMock 依赖，使 test_snapshot_cache 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_snapshot_cache 使用标准接口完成其职责
import pytest

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import snapshot_cache as module


async def test_singleflight_and_copy_isolation() -> None:
    """Concurrent consumers share one fill without sharing mutable nested metadata."""
    # 为 singleflight_and_copy_isolation 准备 cache 场景数据
    cache = module.SnapshotCache[dict]()
    # 为 singleflight_and_copy_isolation 准备 (entered, release) 场景数据
    entered, release = asyncio.Event(), asyncio.Event()
    # 为 singleflight_and_copy_isolation 准备 original 场景数据
    original = {"metadata": {"values": [1]}}
    # 为 singleflight_and_copy_isolation 准备 calls 场景数据
    calls = 0

    async def load() -> tuple[dict, int]:
        """Hold a fill until every reader has had a chance to wait."""
        # 复用并允许修改外层函数的状态 calls
        nonlocal calls
        # 推进 calls 的累计状态，让后续判定包含本轮处理结果
        calls += 1
        # 调用 entered.set 完成 load 此阶段的边界操作
        entered.set()
        # 等待 release.wait 完成 load 此阶段的边界操作
        await release.wait()
        # 将 original 交还调用方，作为 load 的处理结果
        return original, 20

    # 为 singleflight_and_copy_isolation 准备 owner 场景数据
    owner = asyncio.create_task(cache.get_or_load((7, 1, "digest"), load))
    # 等待 entered.wait 完成 test_singleflight_and_copy_isolation 此阶段的边界操作
    await entered.wait()
    # 按此处筛选与映射规则准备 readers，限定后续处理的数据范围
    readers = [asyncio.create_task(cache.get_or_load((7, 1, "digest"), load)) for _ in range(10)]
    # 等待 asyncio.sleep 完成 test_singleflight_and_copy_isolation 此阶段的边界操作
    await asyncio.sleep(0)
    # 调用 release.set 完成 test_singleflight_and_copy_isolation 此阶段的边界操作
    release.set()
    # 为 singleflight_and_copy_isolation 准备 values 场景数据
    values = await asyncio.gather(owner, *readers)
    # 核对 calls 满足 singleflight_and_copy_isolation 的预期契约
    assert calls == 1
    # 通过 values[索引][索引][索引].append 维护 test_singleflight_and_copy_isolation 的阶段集合，使后续成员处理基于最新状态
    values[0]["metadata"]["values"].append(2)
    # 通过 values[索引][索引][索引].append 维护 test_singleflight_and_copy_isolation 的阶段集合，使后续成员处理基于最新状态
    values[1]["metadata"]["values"].append(3)
    # 核对 cache.get_or_load、load 满足 singleflight_and_copy_isolation 的预期契约
    assert (await cache.get_or_load((7, 1, "digest"), load)) == {"metadata": {"values": [1]}}
    # 核对 cache._flights 满足 singleflight_and_copy_isolation 的预期契约
    assert not cache._flights


@pytest.mark.parametrize("cancel_owner", [False, True])
async def test_cancellation_does_not_orphan_loaders_or_poison_waiters(cancel_owner: bool) -> None:
    """Cancelled owners propagate cancellation; waiting readers retry without detached session work."""
    # 为 cancellation_does_not_orphan_loaders_or_poison_waiters 准备 cache 场景数据
    cache = module.SnapshotCache[str]()
    # 为 cancellation_does_not_orphan_loaders_or_poison_waiters 准备 (entered, release) 场景数据
    entered, release = asyncio.Event(), asyncio.Event()
    # 为 cancellation_does_not_orphan_loaders_or_poison_waiters 准备 calls 场景数据
    calls = 0

    async def load() -> tuple[str, int]:
        """The caller owns every await and must unwind it on cancellation."""
        # 复用并允许修改外层函数的状态 calls
        nonlocal calls
        # 推进 calls 的累计状态，让后续判定包含本轮处理结果
        calls += 1
        # 调用 entered.set 完成 load 此阶段的边界操作
        entered.set()
        # 等待 release.wait 完成 load 此阶段的边界操作
        await release.wait()
        # 将 此分支约定的值 交还调用方，作为 load 的处理结果
        return "ok", 2

    # 为 cancellation_does_not_orphan_loaders_or_poison_waiters 准备 owner 场景数据
    owner = asyncio.create_task(cache.get_or_load("key", load))
    # 等待 entered.wait 完成 test_cancellation_does_not_orphan_loaders_or_poison_waiters 此阶段的边界操作
    await entered.wait()
    # 为 cancellation_does_not_orphan_loaders_or_poison_waiters 准备 waiter 场景数据
    waiter = asyncio.create_task(cache.get_or_load("key", load))
    # 等待 asyncio.sleep 完成 test_cancellation_does_not_orphan_loaders_or_poison_waiters 此阶段的边界操作
    await asyncio.sleep(0)
    # 为 cancellation_does_not_orphan_loaders_or_poison_waiters 准备 (cancelled, survivor) 场景数据
    cancelled, survivor = (owner, waiter) if cancel_owner else (waiter, owner)
    # 调用 cancelled.cancel 完成 test_cancellation_does_not_orphan_loaders_or_poison_waiters 此阶段的边界操作
    cancelled.cancel()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 cancellation_does_not_orphan_loaders_or_poison_waiters 通过
    with pytest.raises(asyncio.CancelledError):
        # 求值 await cancelled
        await cancelled
    # 调用 release.set 完成 test_cancellation_does_not_orphan_loaders_or_poison_waiters 此阶段的边界操作
    release.set()
    # 核对 survivor 满足 cancellation_does_not_orphan_loaders_or_poison_waiters 的预期契约
    assert await survivor == "ok"
    # 核对 calls、cancel_owner 满足 cancellation_does_not_orphan_loaders_or_poison_waiters 的预期契约
    assert calls == (2 if cancel_owner else 1)
    # 核对 cache._flights 满足 cancellation_does_not_orphan_loaders_or_poison_waiters 的预期契约
    assert not cache._flights


async def test_limits_expiry_and_version_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tenant/version/digest separation and LRU/byte/TTL limits are independent of successful loads."""
    # 为 limits_expiry_and_version_keys 准备 clock 场景数据
    clock = [0.0]
    # 为 limits_expiry_and_version_keys 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(module, "monotonic", lambda: clock[0])
    # 为 limits_expiry_and_version_keys 准备 cache 场景数据
    cache = module.SnapshotCache[str](capacity=2, max_bytes=5, ttl=10)
    # 为 limits_expiry_and_version_keys 准备 loader 场景数据
    loader = AsyncMock(return_value=("value", 3))
    # 等待 cache.get_or_load 完成 test_limits_expiry_and_version_keys 此阶段的边界操作
    await cache.get_or_load((7, 1, "a"), loader)
    # 等待 cache.get_or_load 完成 test_limits_expiry_and_version_keys 此阶段的边界操作
    await cache.get_or_load((7, 1, "a"), loader)
    # 核对 loader.await_count 满足 limits_expiry_and_version_keys 的预期契约
    assert loader.await_count == 1
    # 等待 cache.get_or_load 完成 test_limits_expiry_and_version_keys 此阶段的边界操作
    await cache.get_or_load((8, 1, "a"), loader)
    # 核对 cache._bytes、len、cache._entries 满足 limits_expiry_and_version_keys 的预期契约
    assert len(cache._entries) == 1 and cache._bytes == 3
    # 等待 cache.get_or_load 完成 test_limits_expiry_and_version_keys 此阶段的边界操作
    await cache.get_or_load((8, 2, "b"), loader)
    # 为 limits_expiry_and_version_keys 准备 clock[0] 场景数据
    clock[0] = 11
    # 等待 cache.get_or_load 完成 test_limits_expiry_and_version_keys 此阶段的边界操作
    await cache.get_or_load((8, 2, "b"), loader)
    # 核对 loader.await_count 满足 limits_expiry_and_version_keys 的预期契约
    assert loader.await_count == 4
    # Invalid/oversized aggregates are returned but cannot evict valid entries or become cache hits.
    for weight in (0, 6):
        # 为 limits_expiry_and_version_keys 准备 uncached 场景数据
        uncached = AsyncMock(return_value=("too large or unverified", weight))
        # 等待 cache.get_or_load 完成 test_limits_expiry_and_version_keys 此阶段的边界操作
        await cache.get_or_load("uncached", uncached)
        # 等待 cache.get_or_load 完成 test_limits_expiry_and_version_keys 此阶段的边界操作
        await cache.get_or_load("uncached", uncached)
        # 核对 uncached.await_count 满足 limits_expiry_and_version_keys 的预期契约
        assert uncached.await_count == 2
    # 核对 len、cache._entries 满足 limits_expiry_and_version_keys 的预期契约
    assert len(cache._entries) == 1


async def test_failed_fill_retries_and_distinct_flights_are_bounded() -> None:
    """Exceptions never become cached values; unique-key bursts do not grow the lock table."""
    # 为 failed_fill_retries_and_distinct_flights_are_bounded 准备 cache 场景数据
    cache = module.SnapshotCache[str](capacity=1)
    # 为 failed_fill_retries_and_distinct_flights_are_bounded 准备 failed 场景数据
    failed = AsyncMock(side_effect=RuntimeError("load failed"))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 failed_fill_retries_and_distinct_flights_are_bounded 通过
    with pytest.raises(RuntimeError, match="load failed"):
        # 等待 cache.get_or_load 完成 test_failed_fill_retries_and_distinct_flights_are_bounded 此阶段的边界操作
        await cache.get_or_load("failed", failed)
    # 核对 cache._entries、cache._flights 满足 failed_fill_retries_and_distinct_flights_are_bounded 的预期契约
    assert not cache._entries and not cache._flights
    # 为 failed_fill_retries_and_distinct_flights_are_bounded 准备 (entered, release) 场景数据
    entered, release = asyncio.Event(), asyncio.Event()

    async def blocked() -> tuple[str, int]:
        """Occupy the only fill slot while unrelated keys use an uncached load."""
        # 调用 entered.set 完成 blocked 此阶段的边界操作
        entered.set()
        # 等待 release.wait 完成 blocked 此阶段的边界操作
        await release.wait()
        # 将 此分支约定的值 交还调用方，作为 blocked 的处理结果
        return "first", 5

    # 为 failed_fill_retries_and_distinct_flights_are_bounded 准备 task 场景数据
    task = asyncio.create_task(cache.get_or_load("first", blocked))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 entered.wait 完成 test_failed_fill_retries_and_distinct_flights_are_bounded 此阶段的边界操作
        await entered.wait()
        # 为 failed_fill_retries_and_distinct_flights_are_bounded 准备 fallback 场景数据
        fallback = AsyncMock(return_value=("second", 6))
        # 核对 cache.get_or_load、fallback 满足 failed_fill_retries_and_distinct_flights_are_bounded 的预期契约
        assert await cache.get_or_load("second", fallback) == "second"
        # 核对 cache._entries、len、cache._flights 满足 failed_fill_retries_and_distinct_flights_are_bounded 的预期契约
        assert len(cache._flights) == 1 and "second" not in cache._entries
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 release.set 完成 test_failed_fill_retries_and_distinct_flights_are_bounded 此阶段的边界操作
        release.set()
        # 求值 await task
        await task


@pytest.mark.parametrize("same_key", [False, True])
async def test_reload_budget_bounds_waiters_and_bypass(same_key: bool) -> None:
    """Both same-key waiters and distinct-key bypasses obey a finite caller/load budget."""
    # A one-entry cache forces the second distinct key down its uncached path.
    cache = module.SnapshotCache[str](capacity=1, max_loads=1, max_pending=2)
    # 等待 cache.get_or_load 完成 test_reload_budget_bounds_waiters_and_bypass 此阶段的边界操作
    await cache.get_or_load("warm", AsyncMock(return_value=("cached", 6)))
    # 为 reload_budget_bounds_waiters_and_bypass 准备 (entered, release) 场景数据
    entered, release = asyncio.Event(), asyncio.Event()
    # 为 reload_budget_bounds_waiters_and_bypass 准备 calls 场景数据
    calls = 0

    async def load() -> tuple[str, int]:
        """Only the permit holder is allowed to reach database work."""
        # 复用并允许修改外层函数的状态 calls
        nonlocal calls
        # 推进 calls 的累计状态，让后续判定包含本轮处理结果
        calls += 1
        # 调用 entered.set 完成 load 此阶段的边界操作
        entered.set()
        # 等待 release.wait 完成 load 此阶段的边界操作
        await release.wait()
        # 将 此分支约定的值 交还调用方，作为 load 的处理结果
        return "value", 5

    # 为 reload_budget_bounds_waiters_and_bypass 准备 owner 场景数据
    owner = asyncio.create_task(cache.get_or_load("first", load))
    # 等待 entered.wait 完成 test_reload_budget_bounds_waiters_and_bypass 此阶段的边界操作
    await entered.wait()
    # 为 reload_budget_bounds_waiters_and_bypass 准备 waiter 场景数据
    waiter = asyncio.create_task(cache.get_or_load("first" if same_key else "second", load))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Queue admission has no scheduling window; overflow cannot invoke the loader.
        await asyncio.sleep(0)
        # 核对 cache._pending、calls 满足 reload_budget_bounds_waiters_and_bypass 的预期契约
        assert cache._pending == 2 and calls == 1
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 reload_budget_bounds_waiters_and_bypass 通过
        with pytest.raises(module.SnapshotLoadUnavailable) as caught:
            # 等待 cache.get_or_load 完成 test_reload_budget_bounds_waiters_and_bypass 此阶段的边界操作
            await cache.get_or_load("overflow", load)
        # 核对 caught.value.reason、calls 满足 reload_budget_bounds_waiters_and_bypass 的预期契约
        assert caught.value.reason == "busy" and calls == 1
        # Existing hits remain available even when every reload/wait slot is occupied.
        assert await cache.get_or_load("warm", load) == "cached"
        # 调用 release.set 完成 test_reload_budget_bounds_waiters_and_bypass 此阶段的边界操作
        release.set()
        # 核对 asyncio.gather、owner、waiter 满足 reload_budget_bounds_waiters_and_bypass 的预期契约
        assert await asyncio.gather(owner, waiter) == ["value", "value"]
        # 核对 calls、same_key 满足 reload_budget_bounds_waiters_and_bypass 的预期契约
        assert calls == (1 if same_key else 2)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Failed assertions must not leave tasks bound to this test's event loop.
        release.set()
        # 等待 asyncio.gather 完成 test_reload_budget_bounds_waiters_and_bypass 此阶段的边界操作
        await asyncio.gather(owner, waiter, return_exceptions=True)
    # 核对 cache._pending、cache._flights 满足 reload_budget_bounds_waiters_and_bypass 的预期契约
    assert cache._pending == 0 and not cache._flights


@pytest.mark.parametrize("ending", ["timeout", "cancel", "loader_timeout", "error"])
async def test_reload_failures_release_capacity_and_never_cache(ending: str) -> None:
    """Timeouts and cancellation unwind the owned loader before another fill is admitted."""
    # A short synthetic deadline tests ownership without a real-time performance assertion.
    cache = module.SnapshotCache[str](max_loads=1, max_pending=1, load_timeout=0.03)
    # 为 reload_failures_release_capacity_and_never_cache 准备 (entered, cleaned) 场景数据
    entered, cleaned = asyncio.Event(), asyncio.Event()
    # 为 reload_failures_release_capacity_and_never_cache 准备 original 场景数据
    original = TimeoutError("database timeout") if ending == "loader_timeout" else ValueError("broken loader")

    async def load() -> tuple[str, int]:
        """Expose completion of cleanup before the cache's permit can be reused."""
        # 调用 entered.set 完成 load 此阶段的边界操作
        entered.set()
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 用 ending 守住此处前置约束，不满足合法路径时立即拒绝继续
            if ending in {"loader_timeout", "error"}:
                # 终止 load 此条失败路径，将异常交给调用方决定后续处理
                raise original
            # 等待 asyncio.Event(…).wait 完成 load 此阶段的边界操作
            await asyncio.Event().wait()
            # 将 此分支约定的值 交还调用方，作为 load 的处理结果
            return "never", 5
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 调用 cleaned.set 完成 load 此阶段的边界操作
            cleaned.set()

    # 为 reload_failures_release_capacity_and_never_cache 准备 task 场景数据
    task = asyncio.create_task(cache.get_or_load("failed", load))
    # 等待 entered.wait 完成 test_reload_failures_release_capacity_and_never_cache 此阶段的边界操作
    await entered.wait()
    # 依据 ending 区分处理路径，保证 test_reload_failures_release_capacity_and_never_cache 只执行适用分支
    if ending == "cancel":
        # 调用 task.cancel 完成 test_reload_failures_release_capacity_and_never_cache 此阶段的边界操作
        task.cancel()
    # 保留 result 的实际执行结果，供 reload_failures_release_capacity_and_never_cache 核对行为
    result = (await asyncio.gather(task, return_exceptions=True))[0]
    # The cache may translate only its own deadline; caller/DB failures retain identity.
    if ending == "timeout":
        # 核对 isinstance、result、module.SnapshotLoadUnavailable、result.reason 满足 reload_failures_release_capacity_and_nev…
        assert isinstance(result, module.SnapshotLoadUnavailable) and result.reason == "timeout"
    # 依据 ending 区分处理路径，保证 test_reload_failures_release_capacity_and_never_cache 只执行适用分支
    elif ending == "cancel":
        # 核对 isinstance、result、asyncio.CancelledError 满足 reload_failures_release_capacity_and_never_cache 的预期契约
        assert isinstance(result, asyncio.CancelledError)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 result、original 满足 reload_failures_release_capacity_and_never_cache 的预期契约
        assert result is original
    # 核对 cleaned.is_set、cache._pending、cache._flights、cache._entries 满足 reload_failures_release_capacity_and_never_cach…
    assert cleaned.is_set() and cache._pending == 0 and not cache._flights and not cache._entries
    # 核对 cache.get_or_load、AsyncMock 满足 reload_failures_release_capacity_and_never_cache 的预期契约
    assert await cache.get_or_load("healthy", AsyncMock(return_value=("ok", 2))) == "ok"


async def test_singleflight_waiter_deadline_does_not_cancel_owner() -> None:
    """An impatient peer cannot cancel another request's session or take its permit."""
    # 为 singleflight_waiter_deadline_does_not_cancel_owner 准备 cache 场景数据
    cache = module.SnapshotCache[str](load_timeout=5)
    # 为 singleflight_waiter_deadline_does_not_cancel_owner 准备 (entered, release) 场景数据
    entered, release = asyncio.Event(), asyncio.Event()

    # 定义异步函数 load，封装此处处理步骤
    async def load() -> tuple[str, int]:
        # The owner's original deadline is fixed before the test shortens future callers' budget.
        entered.set()
        # 等待 release.wait 完成 load 此阶段的边界操作
        await release.wait()
        # 将 此分支约定的值 交还调用方，作为 load 的处理结果
        return "ok", 2

    # 为 singleflight_waiter_deadline_does_not_cancel_owner 准备 owner 场景数据
    owner = asyncio.create_task(cache.get_or_load("key", load))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 entered.wait 完成 test_singleflight_waiter_deadline_does_not_cancel_owner 此阶段的边界操作
        await entered.wait()
        # 为 singleflight_waiter_deadline_does_not_cancel_owner 准备 cache._load_timeout 场景数据
        cache._load_timeout = 0.01
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 singleflight_waiter_deadline_does_not_cancel_owner 通过
        with pytest.raises(module.SnapshotLoadUnavailable):
            # 等待 cache.get_or_load 完成 test_singleflight_waiter_deadline_does_not_cancel_owner 此阶段的边界操作
            await cache.get_or_load("key", load)
        # 核对 cache._pending、owner.done 满足 singleflight_waiter_deadline_does_not_cancel_owner 的预期契约
        assert not owner.done() and cache._pending == 1
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 release.set 完成 test_singleflight_waiter_deadline_does_not_cancel_owner 此阶段的边界操作
        release.set()
        # 核对 owner 满足 singleflight_waiter_deadline_does_not_cancel_owner 的预期契约
        assert await owner == "ok"
    # 核对 cache._flights 满足 singleflight_waiter_deadline_does_not_cancel_owner 的预期契约
    assert not cache._flights
