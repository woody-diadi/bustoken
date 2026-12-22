"""Local Redis Lua, independent clients, stale leases and isolated TCP faults."""

# 装配 asyncio 依赖，使 test_r10_user_limiter_redis 使用标准接口完成其职责
import asyncio

# 装配 AsyncIterator 依赖，使 test_r10_user_limiter_redis 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 time 依赖，使 test_r10_user_limiter_redis 使用标准接口完成其职责
import time

# 装配 uuid4 依赖，使 test_r10_user_limiter_redis 使用标准接口完成其职责
from uuid import uuid4

# 装配 pytest 依赖，使 test_r10_user_limiter_redis 使用标准接口完成其职责
import pytest

# 装配 pytest_asyncio 依赖，使 test_r10_user_limiter_redis 使用标准接口完成其职责
import pytest_asyncio

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
from redis.asyncio import Redis

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
from redis.backoff import NoBackoff

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
from redis.retry import Retry

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.domains.platform.services.user_request_limiter，避免在本模块复制其规则
from app.domains.platform.services.user_request_limiter import (
    UserConcurrencyExceededError,
    UserLimitBackendUnavailableError,
    UserRateLimitExceededError,
    UserRequestLease,
    UserRequestLimiter,
)


class IsolatedLimiter(UserRequestLimiter):
    """Keep every test key separate from application users."""

    # 定义函数 __init__，接收 self, redis
    def __init__(self, redis: Redis) -> None:
        # 自有随机前缀允许精确清理，不使用 FLUSHDB 或停止共享服务。
        super().__init__(redis)
        # 为 __init__ 准备 self.prefix 场景数据
        self.prefix = "r10:test:" + uuid4().hex
        # 为 __init__ 准备 self.keys 场景数据
        self.keys: set[str] = set()

    # 定义函数 _key，接收 self, user_id, kind
    def _key(self, user_id: int, kind: str) -> str:
        # 收集测试自身的键，异常结束也能回收。
        key = f"{self.prefix}:{user_id}:{kind}"
        # 通过 self.keys.add 维护 _key 的阶段集合，使后续成员处理基于最新状态
        self.keys.add(key)
        # 将 key 交还调用方，作为 _key 的处理结果
        return key

    # 定义函数 _rate_key，接收 self, user_id
    def _rate_key(self, user_id: int) -> str:
        # 使用生产脚本，仅隔离命名空间。
        return self._key(user_id, "rpm")

    # 定义函数 _concurrency_key，接收 self, user_id
    def _concurrency_key(self, user_id: int) -> str:
        # 速率和并发维持相同的用户隔离边界。
        return self._key(user_id, "concurrency")


def client(*, port: int | None = None, timeout_seconds: float = 5.0) -> Redis:
    """Give healthy bursts the normal connection budget; bound injected faults separately."""
    # 健康连接沿用生产默认的 5 秒预算，避免覆盖率/调度抖动被误判成限流结果。
    # 代理端口仅用于自有 TCP 故障，由调用方显式选择较短超时。
    return Redis(
        host=settings.REDIS_HOST if port is None else "127.0.0.1",
        port=settings.REDIS_PORT if port is None else port,
        password=settings.REDIS_PASSWORD, db=settings.REDIS_DB,
        socket_timeout=timeout_seconds, socket_connect_timeout=timeout_seconds,
        retry=Retry(NoBackoff(), 0), decode_responses=False,
    )


@pytest_asyncio.fixture
async def limiter() -> AsyncIterator[IsolatedLimiter]:
    """Require Redis for these integration cases rather than silently skipping."""
    # 依赖不就绪就是本地集成失败，不能作为通过的发布证据。
    redis = client()
    # 为 limiter 准备 isolated 场景数据
    isolated = IsolatedLimiter(redis)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 核对 redis.ping 满足 limiter 的预期契约
        assert await redis.ping()
        # 向调用方逐项交付 isolated
        yield isolated
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 依据 isolated.keys 区分处理路径，保证 limiter 只执行适用分支
        if isolated.keys:
            # 等待 redis.delete 完成 limiter 此阶段的边界操作
            await redis.delete(*isolated.keys)
        # 完成 redis.aclose 的资源收尾，避免 limiter 结束后继续占用该资源
        await redis.aclose()


async def test_expired_member_cannot_be_resurrected(limiter: IsolatedLimiter) -> None:
    """A member whose ZSET score expired cannot renew even if the key survives."""
    # 保留同键其他租约，让过期成员仍在 ZSET 中，复现延迟清理窗口。
    lease = await limiter.acquire(user_id=7, requests_per_minute=0, max_concurrency=2)
    # 为 expired_member_cannot_be_resurrected 准备 key 场景数据
    key = limiter._concurrency_key(7)
    # 等待 limiter.redis.zadd 完成 test_expired_member_cannot_be_resurrected 此阶段的边界操作
    await limiter.redis.zadd(key, {lease.token: int(time.time() * 1000) - 1})
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 expired_member_cannot_be_resurrected 通过
    with pytest.raises(UserLimitBackendUnavailableError):
        # 等待 limiter.renew 完成 test_expired_member_cannot_be_resurrected 此阶段的边界操作
        await limiter.renew(lease)
    # 核对 limiter.redis.zscore、key、lease.token 满足 expired_member_cannot_be_resurrected 的预期契约
    assert await limiter.redis.zscore(key, lease.token) is None
    # 为 expired_member_cannot_be_resurrected 准备 replacement 场景数据
    replacement = await limiter.acquire(user_id=7, requests_per_minute=0, max_concurrency=2)
    # 等待 limiter.renew 完成 test_expired_member_cannot_be_resurrected 此阶段的边界操作
    await limiter.renew(replacement)


async def test_independent_workers_share_concurrency(limiter: IsolatedLimiter) -> None:
    """Separate clients cannot each consume the same user's allowance."""
    # 两个服务实例共用真实 Redis 键，验证跨 worker 全局上限。
    second_client = client()
    # 为 independent_workers_share_concurrency 准备 second 场景数据
    second = IsolatedLimiter(second_client)
    # 为 independent_workers_share_concurrency 准备 second.prefix 场景数据
    second.prefix = limiter.prefix
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 保留 results 的实际执行结果，供 independent_workers_share_concurrency 核对行为
        results = await asyncio.gather(
            *(service.acquire(user_id=7, requests_per_minute=0, max_concurrency=5)
              for service in [limiter, second] * 25), return_exceptions=True
        )
        # 核对 sum、isinstance、item、UserRequestLease、results 满足 independent_workers_share_concurrency 的预期契约
        assert sum(isinstance(item, UserRequestLease) for item in results) == 5
        # 核对 sum、isinstance、item、UserConcurrencyExceededError、results 满足 independent_workers_share_concurrency 的预期契约
        assert sum(isinstance(item, UserConcurrencyExceededError) for item in results) == 45
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 通过 limiter.keys.update 维护 test_independent_workers_share_concurrency 的阶段集合，使后续成员处理基于最新状态
        limiter.keys.update(second.keys)
        # 完成 second_client.aclose 的资源收尾，避免 test_independent_workers_share_concurrency 结束后继续占用该资源
        await second_client.aclose()


async def test_partial_network_loss_and_reconnect(limiter: IsolatedLimiter) -> None:
    """Cut only the test proxy connection, reject work, then reconnect normally."""
    # 仅关闭自有 TCP 中继；不停止、重配或清空真实 Redis。
    blocked = False
    # 为 partial_network_loss_and_reconnect 准备 writers 场景数据
    writers: set[asyncio.StreamWriter] = set()
    # 为 partial_network_loss_and_reconnect 准备 tasks 场景数据
    tasks: set[asyncio.Task] = set()

    # 定义异步函数 pipe，接收 reader, writer
    async def pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        # 原样转发 Redis 协议，确保走真实连接池和 Lua 路径。
        while data := await reader.read(65536):
            # 通过 writer.write 交付 pipe 的输出，使调用方或后续步骤取得结果
            writer.write(data)
            # 等待 writer.drain 完成 pipe 此阶段的边界操作
            await writer.drain()

    # 定义异步函数 relay，接收 reader, writer
    async def relay(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        # 网络隔离只作用于这个测试客户端。
        task = asyncio.current_task()
        # 通过 tasks.add 维护 relay 的阶段集合，使后续成员处理基于最新状态
        tasks.add(task)
        # 为 relay 准备 remote 场景数据
        remote = None
        # 通过 writers.add 维护 relay 的阶段集合，使后续成员处理基于最新状态
        writers.add(writer)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 根据 blocked 识别可提前完成的路径，避免继续执行后续步骤
            if blocked:
                # 在 relay 此路径结束处理，避免落入后续不适用的操作
                return
            # 为 relay 准备 (remote_reader, remote) 场景数据
            remote_reader, remote = await asyncio.open_connection(settings.REDIS_HOST, settings.REDIS_PORT)
            # 通过 writers.add 维护 relay 的阶段集合，使后续成员处理基于最新状态
            writers.add(remote)
            # 为 relay 准备 forward 场景数据
            forward = asyncio.create_task(pipe(reader, remote))
            # 为 relay 准备 backward 场景数据
            backward = asyncio.create_task(pipe(remote_reader, writer))
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 等待 asyncio.wait 完成 relay 此阶段的边界操作
                await asyncio.wait([forward, backward], return_when=asyncio.FIRST_COMPLETED)
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 调用 forward.cancel 完成 relay 此阶段的边界操作
                forward.cancel()
                # 调用 backward.cancel 完成 relay 此阶段的边界操作
                backward.cancel()
                # 等待 asyncio.gather 完成 relay 此阶段的边界操作
                await asyncio.gather(forward, backward, return_exceptions=True)
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 逐轮处理 writer、remote，使 relay 按声明的范围推进
            for stream in (writer, remote):
                # 依据 stream 区分处理路径，保证 relay 只执行适用分支
                if stream is not None:
                    # 通过 writers.discard 维护 relay 的阶段集合，使后续成员处理基于最新状态
                    writers.discard(stream)
                    # 完成 stream.close 的资源收尾，避免 relay 结束后继续占用该资源
                    stream.close()
                    # 等待 stream.wait_closed 完成 relay 此阶段的边界操作
                    await stream.wait_closed()
            # 通过 tasks.discard 维护 relay 的阶段集合，使后续成员处理基于最新状态
            tasks.discard(task)

    # 为 partial_network_loss_and_reconnect 准备 server 场景数据
    server = await asyncio.start_server(relay, "127.0.0.1", 0)
    # 为 partial_network_loss_and_reconnect 准备 proxy 场景数据
    proxy = client(port=server.sockets[0].getsockname()[1], timeout_seconds=0.25)
    # 为 partial_network_loss_and_reconnect 准备 affected 场景数据
    affected = IsolatedLimiter(proxy)
    # 为 partial_network_loss_and_reconnect 准备 affected.prefix 场景数据
    affected.prefix = limiter.prefix
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 partial_network_loss_and_reconnect 准备 lease 场景数据
        lease = await affected.acquire(user_id=7, requests_per_minute=0, max_concurrency=1)
        # 为 partial_network_loss_and_reconnect 准备 blocked 场景数据
        blocked = True
        # 逐轮处理 list、writers，使 test_partial_network_loss_and_reconnect 按声明的范围推进
        for writer in list(writers):
            # 完成 writer.close 的资源收尾，避免 test_partial_network_loss_and_reconnect 结束后继续占用该资源
            writer.close()
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 partial_network_loss_and_reconnect 通过
        with pytest.raises(UserLimitBackendUnavailableError):
            # 等待 affected.renew 完成 test_partial_network_loss_and_reconnect 此阶段的边界操作
            await affected.renew(lease)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 partial_network_loss_and_reconnect 通过
        with pytest.raises(UserLimitBackendUnavailableError):
            # 等待 affected.acquire 完成 test_partial_network_loss_and_reconnect 此阶段的边界操作
            await affected.acquire(user_id=7, requests_per_minute=0, max_concurrency=1)
        # 健康 worker 仍看到既有占位，故障期间不会凭空新增额度。
        with pytest.raises(UserConcurrencyExceededError):
            # 等待 limiter.acquire 完成 test_partial_network_loss_and_reconnect 此阶段的边界操作
            await limiter.acquire(user_id=7, requests_per_minute=0, max_concurrency=1)
        # 为 partial_network_loss_and_reconnect 准备 blocked 场景数据
        blocked = False
        # 等待 affected.release 完成 test_partial_network_loss_and_reconnect 此阶段的边界操作
        await affected.release(lease)
        # 为 partial_network_loss_and_reconnect 准备 recovered 场景数据
        recovered = await affected.acquire(user_id=7, requests_per_minute=0, max_concurrency=1)
        # 等待 affected.renew 完成 test_partial_network_loss_and_reconnect 此阶段的边界操作
        await affected.renew(recovered)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 通过 limiter.keys.update 维护 test_partial_network_loss_and_reconnect 的阶段集合，使后续成员处理基于最新状态
        limiter.keys.update(affected.keys)
        # 完成 proxy.aclose 的资源收尾，避免 test_partial_network_loss_and_reconnect 结束后继续占用该资源
        await proxy.aclose()
        # 完成 server.close 的资源收尾，避免 test_partial_network_loss_and_reconnect 结束后继续占用该资源
        server.close()
        # 等待 server.wait_closed 完成 test_partial_network_loss_and_reconnect 此阶段的边界操作
        await server.wait_closed()
        # 逐轮处理 list、writers，使 test_partial_network_loss_and_reconnect 按声明的范围推进
        for writer in list(writers):
            # 完成 writer.close 的资源收尾，避免 test_partial_network_loss_and_reconnect 结束后继续占用该资源
            writer.close()
        # 等待 asyncio.gather 完成 test_partial_network_loss_and_reconnect 此阶段的边界操作
        await asyncio.gather(*list(tasks), return_exceptions=True)


@pytest.mark.asyncio
async def test_user_rpm_limit_rejects_requests_after_limit(limiter: UserRequestLimiter) -> None:
    """验证 方法 test_user_rpm_limit_rejects_requests_after_limit 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 UserRequestLimiter 获取 limiter，供后续业务分支继续处理。

    # 调用 acquire 完成当前阶段的外部交互或状态处理。
    await limiter.acquire(user_id=7, requests_per_minute=2, max_concurrency=0)
    # 调用 acquire 完成当前阶段的外部交互或状态处理。
    await limiter.acquire(user_id=7, requests_per_minute=2, max_concurrency=0)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(UserRateLimitExceededError) as exc_info:
        # 调用 acquire 完成当前阶段的外部交互或状态处理。
        await limiter.acquire(user_id=7, requests_per_minute=2, max_concurrency=0)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert 1 <= exc_info.value.retry_after <= 60

@pytest.mark.asyncio
async def test_user_concurrency_slot_is_reusable_after_release(limiter: UserRequestLimiter) -> None:
    """验证 方法 test_user_concurrency_slot_is_reusable_after_release 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 UserRequestLimiter 获取 limiter，供后续业务分支继续处理。
    # 调用 acquire 获取 lease，供后续业务分支继续处理。
    lease = await limiter.acquire(user_id=7, requests_per_minute=0, max_concurrency=1)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(UserConcurrencyExceededError):
        # 调用 acquire 完成当前阶段的外部交互或状态处理。
        await limiter.acquire(user_id=7, requests_per_minute=0, max_concurrency=1)

    # 调用 release 完成当前阶段的外部交互或状态处理。
    await limiter.release(lease)
    # 调用 acquire 获取 replacement，供后续业务分支继续处理。
    replacement = await limiter.acquire(user_id=7, requests_per_minute=0, max_concurrency=1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert replacement.token is not None

@pytest.mark.asyncio
async def test_rate_limit_has_precedence_over_concurrency_limit(limiter: UserRequestLimiter) -> None:
    """验证 方法 test_rate_limit_has_precedence_over_concurrency_limit 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 UserRequestLimiter 获取 limiter，供后续业务分支继续处理。
    # 调用 acquire 完成当前阶段的外部交互或状态处理。
    await limiter.acquire(user_id=7, requests_per_minute=1, max_concurrency=1)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(UserRateLimitExceededError):
        # 调用 acquire 完成当前阶段的外部交互或状态处理。
        await limiter.acquire(user_id=7, requests_per_minute=1, max_concurrency=1)

@pytest.mark.asyncio
async def test_concurrency_burst_is_bounded_and_releases_all_slots(limiter: UserRequestLimiter) -> None:
    """A burst admits exactly the configured leases and cannot block another user."""
    # A hundred admissions compete for five slots in the process-local fallback.
    # 调用 gather 获取 results，供后续业务分支继续处理。
    results = await asyncio.gather(
        *(limiter.acquire(user_id=7, requests_per_minute=0, max_concurrency=5) for _ in range(100)),
        return_exceptions=True,
    )
    # Every admission must be classified, with unique leases for exactly the configured capacity.
    accepted = [value for value in results if isinstance(value, UserRequestLease)]
    # 准备 rejected，作为当前流程的中间状态或输出数据。
    rejected = [value for value in results if isinstance(value, UserConcurrencyExceededError)]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(accepted) == 5
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(rejected) == 95
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len({lease.token for lease in accepted}) == 5
    # Saturating one user must not consume another user's capacity; releasing all leases restores it.
    other = await limiter.acquire(user_id=8, requests_per_minute=0, max_concurrency=1)
    # 调用 gather 完成当前阶段的外部交互或状态处理。
    await asyncio.gather(*(limiter.release(lease) for lease in [*accepted, other]))
    # Reacquire the entire original capacity to detect leaked slots after release.
    renewed = await asyncio.gather(
        *(limiter.acquire(user_id=7, requests_per_minute=0, max_concurrency=5) for _ in range(5)),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(renewed) == 5 and all(lease.token for lease in renewed)
    # 调用 gather 完成当前阶段的外部交互或状态处理。
    await asyncio.gather(*(limiter.release(lease) for lease in renewed))

@pytest.mark.asyncio
async def test_rpm_burst_is_bounded_and_isolated_by_user(limiter: UserRequestLimiter) -> None:
    """Rate admission counts every request without sharing another user's window."""
    # A single fixed window admits twenty requests and rejects the remaining eighty.
    # 调用 gather 获取 results，供后续业务分支继续处理。
    results = await asyncio.gather(
        *(limiter.acquire(user_id=7, requests_per_minute=20, max_concurrency=0) for _ in range(100)),
        return_exceptions=True,
    )
    # Backend faults must fail explicitly, with safe exception types for diagnosing timing failures.
    backend_errors = [value for value in results if isinstance(value, UserLimitBackendUnavailableError)]
    # 核对 backend_errors 满足 rpm_burst_is_bounded_and_isolated_by_user 的预期契约
    assert not backend_errors, [type(error.__cause__).__name__ for error in backend_errors]
    # Count typed outcomes so an unrelated exception cannot be mistaken for correct rate enforcement.
    assert sum(isinstance(value, UserRequestLease) for value in results) == 20
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sum(isinstance(value, UserRateLimitExceededError) for value in results) == 80
    # Another user's first request has an independent rate window.
    other = await limiter.acquire(user_id=8, requests_per_minute=1, max_concurrency=0)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert other.user_id == 8
