"""Redis fencing, fallback limiting, and outbox replay tests for scheduler snapshots."""

# 模块说明：实现 test_be08_snapshot_operations 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime, timedelta 依赖，使 test_be08_snapshot_operations 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 pytest 依赖，使 test_be08_snapshot_operations 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.supply.scheduler_runtime.snapshots，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.snapshots import (
    CandidateSnapshot,
    FallbackQpsLimiter,
    KnownSnapshotBuckets,
    PeriodicSnapshotRebuilder,
    RedisSchedulerSnapshotStore,
    SnapshotBackendUnavailableError,
    SnapshotBucket,
    SnapshotFenceError,
    SnapshotMetadata,
    SnapshotOutboxBatch,
    SnapshotOutboxEvent,
    SnapshotOutboxPoller,
    SnapshotReadStatus,
    serialize_candidate_snapshot,
)


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 8, tzinfo=UTC)


# 业务意图：封装测试场景使用的类型 Redis 状态、数据或协议替身。
class Redis:
    """封装测试场景使用的类型 Redis 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, replies=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.replies，供后续业务分支继续处理。
        self.replies = list(replies)
        # 准备 self.calls，作为当前流程的中间状态或输出数据。
        self.calls = []

    # 业务意图：为测试场景构造 方法 eval 所需的输入、状态或替身。
    async def eval(self, script, numkeys, *values):
        """为测试场景构造 方法 eval 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.calls.append((script, numkeys, values))
        # 调用 pop 获取 result，供后续业务分支继续处理。
        result = self.replies.pop(0)
        # 根据 isinstance(result, BaseException) 选择对应业务分支。
        if isinstance(result, BaseException):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise result
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return result


# 业务意图：为测试场景构造 方法 snapshot 所需的输入、状态或替身。
def snapshot(*, fresh_until=NOW + timedelta(minutes=1)):
    """为测试场景构造 方法 snapshot 所需的输入、状态或替身。"""
    # 调用 SnapshotMetadata 获取 metadata，供后续业务分支继续处理。
    metadata = SnapshotMetadata(
        version=2,
        fencing_token=3,
        outbox_watermark=4,
        generated_at=NOW,
        data_fresh_until=fresh_until,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return CandidateSnapshot(SnapshotBucket("enterprise:7", 11, "gpt-5", 7), (), metadata)


# 业务意图：验证 方法 test_redis_snapshot_publish_read_invalidate_and_fence_contract 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_redis_snapshot_publish_read_invalidate_and_fence_contract() -> None:
    """验证 方法 test_redis_snapshot_publish_read_invalidate_and_fence_contract 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 snapshot 获取 item，供后续业务分支继续处理。
    item = snapshot()
    # 调用 serialize_candidate_snapshot 获取 payload，供后续业务分支继续处理。
    payload = serialize_candidate_snapshot(item)

    # 业务意图：为测试场景构造 方法 epoch 所需的输入、状态或替身。
    def epoch(value):
        """为测试场景构造 方法 epoch 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return str(int(value.timestamp() * 1000)).encode()

    # 调用 Redis 获取 redis，供后续业务分支继续处理。
    redis = Redis(
        (
            [b"APPLIED"],
            [
                b"HIT",
                b"2",
                b"3",
                b"4",
                epoch(NOW),
                epoch(NOW + timedelta(minutes=1)),
                payload,
                epoch(NOW),
            ],
            [b"INVALIDATED"],
            [b"FENCE", b"4"],
        )
    )
    # 调用 RedisSchedulerSnapshotStore 获取 store，供后续业务分支继续处理。
    store = RedisSchedulerSnapshotStore(redis, key_prefix="be08")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await store.publish_candidates(item)
    # 调用 read_candidates 获取 read，供后续业务分支继续处理。
    read = await store.read_candidates(item.bucket)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert read.status is SnapshotReadStatus.HIT
    # 保证内部不变量成立，避免无效状态继续传播。
    assert read.snapshot.bucket == item.bucket
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await store.invalidate_candidates(item.bucket, expected_fencing_token=3)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(SnapshotFenceError):
        # 调用 invalidate_candidates 完成当前阶段的外部交互或状态处理。
        await store.invalidate_candidates(item.bucket, expected_fencing_token=3)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(call[1] == 1 for call in redis.calls)


# 业务意图：验证 方法 test_redis_snapshot_stale_miss_rejection_and_unavailable_paths 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_redis_snapshot_stale_miss_rejection_and_unavailable_paths() -> None:
    """验证 方法 test_redis_snapshot_stale_miss_rejection_and_unavailable_paths 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 snapshot 获取 item，供后续业务分支继续处理。
    item = snapshot()
    # 调用 serialize_candidate_snapshot 获取 payload，供后续业务分支继续处理。
    payload = serialize_candidate_snapshot(item)

    # 业务意图：为测试场景构造 方法 epoch 所需的输入、状态或替身。
    def epoch(value):
        """为测试场景构造 方法 epoch 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return str(int(value.timestamp() * 1000))

    # 调用 Redis 获取 redis，供后续业务分支继续处理。
    redis = Redis(
        (
            ["STALE", "2", "3", "4"],
            ["EXPIRED"],
            ["MISS", epoch(NOW)],
            [
                "HIT",
                "2",
                "3",
                "4",
                epoch(NOW - timedelta(minutes=2)),
                epoch(NOW - timedelta(seconds=1)),
                payload,
                epoch(NOW),
            ],
            ["MISSING"],
        )
    )
    # 调用 RedisSchedulerSnapshotStore 获取 store，供后续业务分支继续处理。
    store = RedisSchedulerSnapshotStore(redis)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not await store.publish_candidates(item)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not await store.publish_candidates(item)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await store.read_candidates(item.bucket)).status is SnapshotReadStatus.MISS
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await store.read_candidates(item.bucket)).status is SnapshotReadStatus.STALE
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not await store.invalidate_candidates(item.bucket, expected_fencing_token=3)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(SnapshotBackendUnavailableError):
        # 调用 read_candidates 完成当前阶段的外部交互或状态处理。
        await RedisSchedulerSnapshotStore(None).read_candidates(item.bucket)
    # 调用 RedisSchedulerSnapshotStore 获取 failing，供后续业务分支继续处理。
    failing = RedisSchedulerSnapshotStore(Redis((RuntimeError("redis down"),)))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(SnapshotBackendUnavailableError, match="Redis read failed"):
        # 调用 read_candidates 完成当前阶段的外部交互或状态处理。
        await failing.read_candidates(item.bucket)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError):
        # 调用 RedisSchedulerSnapshotStore 完成当前阶段的外部交互或状态处理。
        RedisSchedulerSnapshotStore(redis, key_prefix="bad prefix")


# 业务意图：验证 方法 test_fallback_limiter_expires_fixed_window_entries 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_fallback_limiter_expires_fixed_window_entries() -> None:
    """验证 方法 test_fallback_limiter_expires_fixed_window_entries 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 iter 获取 ticks，供后续业务分支继续处理。
    ticks = iter((0.0, 0.1, 1.1))
    # 调用 FallbackQpsLimiter 获取 limiter，供后续业务分支继续处理。
    limiter = FallbackQpsLimiter(1, monotonic=lambda: next(ticks))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await limiter.try_acquire()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not await limiter.try_acquire()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await limiter.try_acquire()


# 业务意图：封装测试场景使用的类型 Outbox 状态、数据或协议替身。
class Outbox:
    """封装测试场景使用的类型 Outbox 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, batches):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.batches，供后续业务分支继续处理。
        self.batches = list(batches)
        # 准备 self.calls，作为当前流程的中间状态或输出数据。
        self.calls = []

    # 业务意图：为测试场景构造 方法 fetch_after 所需的输入、状态或替身。
    async def fetch_after(self, watermark, limit):
        """为测试场景构造 方法 fetch_after 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.calls.append((watermark, limit))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.batches.pop(0)


# 业务意图：验证 方法 test_snapshot_outbox_advances_only_after_processing_and_rebuilds_backlog 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_snapshot_outbox_advances_only_after_processing_and_rebuilds_backlog() -> None:
    """验证 方法 test_snapshot_outbox_advances_only_after_processing_and_rebuilds_backlog 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SnapshotBucket 获取 bucket，供后续业务分支继续处理。
    bucket = SnapshotBucket("enterprise:7", 11, "gpt-5", 7)
    # 准备 events，作为当前流程的中间状态或输出数据。
    events = (
        SnapshotOutboxEvent(1, NOW - timedelta(minutes=2), buckets=(bucket,)),
        SnapshotOutboxEvent(2, NOW - timedelta(minutes=1), route_pool_ids=(11,)),
    )
    # 调用 Outbox 获取 source，供后续业务分支继续处理。
    source = Outbox(
        (SnapshotOutboxBatch(events, head_watermark=5, oldest_pending_created_at=NOW - timedelta(minutes=2)),)
    )
    # 准备 processed，作为当前流程的中间状态或输出数据。
    processed = []
    # 准备 rebuilds，作为当前流程的中间状态或输出数据。
    rebuilds = []

    # 业务意图：为测试场景构造 方法 process 所需的输入、状态或替身。
    async def process(event):
        """为测试场景构造 方法 process 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        processed.append(event.sequence)

    # 业务意图：为测试场景构造 方法 rebuild 所需的输入、状态或替身。
    async def rebuild(reason, watermark, head):
        """为测试场景构造 方法 rebuild 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        rebuilds.append((reason, watermark, head))

    # 调用 SnapshotOutboxPoller 获取 poller，供后续业务分支继续处理。
    poller = SnapshotOutboxPoller(
        source,
        process,
        batch_size=10,
        backlog_rebuild_threshold=3,
        lag_rebuild_threshold=timedelta(minutes=1),
        rebuild_hook=rebuild,
        utcnow=lambda: NOW,
        monotonic=lambda: 10.0,
    )
    # 调用 poll_once 获取 result，供后续业务分支继续处理。
    result = await poller.poll_once()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert processed == [1, 2]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert poller.watermark == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.rebuild_reason == "backlog_and_lag"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.rebuild_succeeded
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rebuilds == [("backlog_and_lag", 2, 5)]


# 业务意图：验证 方法 test_periodic_rebuilder_tracks_success_failure_and_due_time 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_periodic_rebuilder_tracks_success_failure_and_due_time() -> None:
    """验证 方法 test_periodic_rebuilder_tracks_success_failure_and_due_time 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 KnownSnapshotBuckets 获取 buckets，供后续业务分支继续处理。
    buckets = KnownSnapshotBuckets()
    # 调用 SnapshotBucket 获取 first，供后续业务分支继续处理。
    first = SnapshotBucket("enterprise:7", 1, "a", 7)
    # 调用 SnapshotBucket 获取 second，供后续业务分支继续处理。
    second = SnapshotBucket("enterprise:7", 2, "b", 7)
    # 调用 register 完成当前阶段的外部交互或状态处理。
    buckets.register(second)
    # 调用 register 完成当前阶段的外部交互或状态处理。
    buckets.register(first)
    # 准备 calls，作为当前流程的中间状态或输出数据。
    calls = []

    # 业务意图：为测试场景构造 方法 rebuild 所需的输入、状态或替身。
    async def rebuild(bucket):
        """为测试场景构造 方法 rebuild 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        calls.append(bucket)
        # 根据 bucket == second 选择对应业务分支。
        if bucket == second:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("temporary")

    # 调用 iter 获取 clock，供后续业务分支继续处理。
    clock = iter((5.0, 5.1))
    # 调用 PeriodicSnapshotRebuilder 获取 worker，供后续业务分支继续处理。
    worker = PeriodicSnapshotRebuilder(buckets, rebuild, interval=timedelta(seconds=10), monotonic=lambda: next(clock))
    # 调用 run_once_if_due 获取 result，供后续业务分支继续处理。
    result = await worker.run_once_if_due(force=True)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.rebuilt == (first,)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.failed == (second,)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not (await worker.run_once_if_due()).attempted
