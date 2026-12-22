"""Real Redis pool saturation, cancellation and HTTP backpressure regressions."""

# 所有命令只连接测试自建的随机端口与认证实例，不访问业务 Redis。
import asyncio

# 装配 AsyncIterator, Iterator 依赖，使 test_redis_pool_waiting 使用标准接口完成其职责
from collections.abc import AsyncIterator, Iterator

# 装配 asynccontextmanager 依赖，使 test_redis_pool_waiting 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 装配 AsyncMock, Mock 依赖，使 test_redis_pool_waiting 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import HTTPException

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_redis_pool_waiting 使用标准接口完成其职责
import pytest

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
from redis.asyncio import Redis

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
from redis.asyncio.connection import AbstractConnection

# 装配 main 依赖，使 test_redis_pool_waiting 使用标准接口完成其职责
from app import main

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import health

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import GlobalRateLimitMiddleware

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit

# 复用真实实现 app.domains.platform.services.user_request_limiter，避免在本模块复制其规则
from app.domains.platform.services.user_request_limiter import (
    UserConcurrencyExceededError,
    UserLimitBackendUnavailableError,
    UserRequestLimiter,
)

# 复用真实实现 app.utils，避免在本模块复制其规则
from app.utils import redis_client

# 复用真实实现 test.support.redis_server，避免在本模块复制其规则
from test.support.redis_server import OwnedRedis, owned_redis


# 模块内复用隔离服务；每个用例独立创建应用连接池，避免共享等待任务。
@pytest.fixture(scope="module")
def redis_server() -> Iterator[OwnedRedis]:
    """Start and stop only the Redis child owned by this test module."""
    # 生命周期工具核对私有目录与口令，并仅终止自身启动的进程。
    with owned_redis() as server:
        # 向调用方逐项交付 server
        yield server


@pytest.fixture
async def pooled_redis(monkeypatch: pytest.MonkeyPatch, redis_server: OwnedRedis) -> AsyncIterator[Redis]:
    """Build the production pool with a single slot and its five-second budget."""
    # 使用生产工厂验证 env 对应配置真正传入连接池，单槽池使竞争可控。
    for name, value in {
        "REDIS_HOST": "127.0.0.1",
        "REDIS_PORT": redis_server.port,
        "REDIS_PASSWORD": redis_server.password,
        "REDIS_DB": 0,
        "REDIS_MAX_CONNECTIONS": 1,
        "REDIS_POOL_TIMEOUT": 5.0,
        "REDIS_COMMAND_LOG": False,
    }.items():
        # 为 pooled_redis 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(redis_client.settings, name, value)
    # 模型入口的审计独立于 lifespan；显式替换持久化入口，避免触碰开发数据库。
    monkeypatch.setattr(request_audit, "emit", AsyncMock())
    # 不复用测试前可能存在的应用句柄，退出时由 monkeypatch 恢复原引用。
    monkeypatch.setattr(redis_client, "_redis_pool", None)
    # 为 pooled_redis 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "_connection_pool", None)
    # 为 pooled_redis 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "_last_reconnect_attempt", 0)
    # 为 pooled_redis 准备 client 场景数据
    client = await redis_client.get_redis()
    # 核对 client 满足 pooled_redis 的预期契约
    assert client is not None
    # 核对 client.connection_pool.max_connections 满足 pooled_redis 的预期契约
    assert client.connection_pool.max_connections == 1
    # 核对 client.connection_pool.timeout 满足 pooled_redis 的预期契约
    assert client.connection_pool.timeout == 5.0
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 client
        yield client
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 用例失败和取消也必须归还应用拥有的全部套接字。
        await redis_client.close_redis()


@asynccontextmanager
async def occupy_pool(client: Redis) -> AsyncIterator[AbstractConnection]:
    """Hold the only slot without issuing a blocking server-side command."""
    # 人工借用真实连接模拟其他在途操作，Redis 服务本身保持健康。
    pool = client.connection_pool
    # 为 occupy_pool 准备 connection 场景数据
    connection = await pool.get_connection()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 connection
        yield connection
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 使用原池归还，不能因全局句柄变化而把连接交给新池。
        await pool.release(connection)


async def test_waiter_survives_200ms_and_reuses_released_slot(pooled_redis: Redis) -> None:
    """A short burst queues beyond 200ms and resumes without a pool reset."""
    # 占满池后发起真实 Lua 限流，确认它等待而不是即时失败或本地放行。
    async with occupy_pool(pooled_redis):
        # 为 waiter_survives_200ms_and_reuses_released_slot 准备 pending 场景数据
        pending = asyncio.create_task(redis_client.rate_limit_check("pool:wait", 10))
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 asyncio.sleep 完成 test_waiter_survives_200ms_and_reuses_released_slot 此阶段的边界操作
            await asyncio.sleep(0.25)
            # 核对 pending.done 满足 waiter_survives_200ms_and_reuses_released_slot 的预期契约
            assert not pending.done()
        # 捕获此处列出的异常，按该分支的规则处理失败
        except BaseException:
            # 断言失败也回收排队任务，避免干扰后续测试。
            pending.cancel()
            # 等待 asyncio.gather 完成 test_waiter_survives_200ms_and_reuses_released_slot 此阶段的边界操作
            await asyncio.gather(pending, return_exceptions=True)
            # 终止 test_waiter_survives_200ms_and_reuses_released_slot 此条失败路径，将异常交给调用方决定后续处理
            raise
    # 归还后立即取得同一池的连接；计数仅发生一次。
    assert await asyncio.wait_for(pending, 1)
    # 核对 redis_client._redis_pool、pooled_redis 满足 waiter_survives_200ms_and_reuses_released_slot 的预期契约
    assert redis_client._redis_pool is pooled_redis
    # 核对 pooled_redis.get 满足 waiter_survives_200ms_and_reuses_released_slot 的预期契约
    assert await pooled_redis.get("pool:wait") == "1"


async def test_pool_timeout_preserves_inflight_connection_and_shared_counter(
    pooled_redis: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pool saturation returns 503 without disconnecting neighbors or falling back."""
    # 缩短单个用例等待预算；故障恢复与内存放行均不应被调用。
    pool = pooled_redis.connection_pool
    # 为 pool_timeout_preserves_inflight_connection_and_shared_counter 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(pool, "timeout", 0.03)
    # 为 pool_timeout_preserves_inflight_connection_and_shared_counter 准备 (reset, memory) 场景数据
    reset, memory = AsyncMock(), Mock()
    # 为 pool_timeout_preserves_inflight_connection_and_shared_counter 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "reset_redis", reset)
    # 为 pool_timeout_preserves_inflight_connection_and_shared_counter 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "_memory_rate_limit_check", memory)
    # 把资源使用限定在 occupy_pool(pooled_redis) 内，退出时交还上下文管理器收尾
    async with occupy_pool(pooled_redis) as connection:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 pool_timeout_preserves_inflight_connection_and_shared_counter 通过
        with pytest.raises(HTTPException) as caught:
            # 等待 redis_client.rate_limit_check 完成 test_pool_timeout_preserves_inflight_connection_and_shared_counter 此阶…
            await redis_client.rate_limit_check("pool:timeout", 10)
        # 对当前请求返回稳定的重试提示，不泄露底层错误信息。
        assert caught.value.status_code == 503
        # 核对 caught.value.detail 满足 pool_timeout_preserves_inflight_connection_and_shared_counter 的预期契约
        assert caught.value.detail == "REDIS_POOL_BUSY"
        # 核对 caught.value.headers 满足 pool_timeout_preserves_inflight_connection_and_shared_counter 的预期契约
        assert caught.value.headers["Retry-After"] == "1"
        # 核对 pool_timeout_preserves_inflight_connection_and_shared_counter 的调用或失败契约，防止仅返回成功而漏验副作用
        reset.assert_not_awaited()
        # 核对 pool_timeout_preserves_inflight_connection_and_shared_counter 的调用或失败契约，防止仅返回成功而漏验副作用
        memory.assert_not_called()
        # 核对 redis_client._redis_pool、pooled_redis 满足 pool_timeout_preserves_inflight_connection_and_shared_counter 的预期…
        assert redis_client._redis_pool is pooled_redis
        # 核对 redis_client._connection_pool、pool 满足 pool_timeout_preserves_inflight_connection_and_shared_counter 的预期契约
        assert redis_client._connection_pool is pool
        # 已借出的套接字仍然可用，排队失败不能断开正在执行的邻居。
        await connection.send_command("PING")
        # 核对 connection.read_response 满足 pool_timeout_preserves_inflight_connection_and_shared_counter 的预期契约
        assert await connection.read_response() == "PONG"
    # 超时请求没有消耗共享计数，释放连接后无需重建池即可恢复。
    assert await pooled_redis.get("pool:timeout") is None
    # 核对 redis_client.rate_limit_check 满足 pool_timeout_preserves_inflight_connection_and_shared_counter 的预期契约
    assert await redis_client.rate_limit_check("pool:timeout", 10)
    # 核对 pooled_redis.get 满足 pool_timeout_preserves_inflight_connection_and_shared_counter 的预期契约
    assert await pooled_redis.get("pool:timeout") == "1"


@pytest.mark.parametrize("cancel_directly", [False, True])
async def test_cancellation_and_shorter_deadline_leave_no_waiting_request(
    pooled_redis: Redis, monkeypatch: pytest.MonkeyPatch, cancel_directly: bool
) -> None:
    """Caller cancellation wins over the five-second pool wait without a fallback."""
    # 外部取消不是 Redis 服务故障，也不能被转换为新的本地允许额度。
    reset, memory = AsyncMock(), Mock()
    # 为 cancellation_and_shorter_deadline_leave_no_waiting_request 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "reset_redis", reset)
    # 为 cancellation_and_shorter_deadline_leave_no_waiting_request 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "_memory_rate_limit_check", memory)
    # 把资源使用限定在 occupy_pool(pooled_redis) 内，退出时交还上下文管理器收尾
    async with occupy_pool(pooled_redis):
        # 依据 cancel_directly 区分处理路径，保证 test_cancellation_and_shorter_deadline_leave_no_waiting_request 只执行适用分支
        if cancel_directly:
            # 在借连接阶段取消请求，取消信号必须原样抵达调用方。
            pending = asyncio.create_task(redis_client.rate_limit_check("pool:cancel", 10))
            # 等待 asyncio.sleep 完成 test_cancellation_and_shorter_deadline_leave_no_waiting_request 此阶段的边界操作
            await asyncio.sleep(0)
            # 调用 pending.cancel 完成 test_cancellation_and_shorter_deadline_leave_no_waiting_request 此阶段的边界操作
            pending.cancel()
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 cancellation_and_shorter_deadline_leave_no_waiting_request 通过
            with pytest.raises(asyncio.CancelledError):
                # 求值 await pending
                await pending
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 模拟心跳或探针的更短总预算，不能被池内默认 5 秒覆盖。
            with pytest.raises(TimeoutError):
                # 把资源使用限定在 asyncio.timeout(0.03) 内，退出时交还上下文管理器收尾
                async with asyncio.timeout(0.03):
                    # 等待 redis_client.rate_limit_check 完成 test_cancellation_and_shorter_deadline_leave_no_waiting_reque…
                    await redis_client.rate_limit_check("pool:cancel", 10)
    # 取消未占用新连接或写入计数；后续请求继续借用原池。
    reset.assert_not_awaited()
    # 核对 cancellation_and_shorter_deadline_leave_no_waiting_request 的调用或失败契约，防止仅返回成功而漏验副作用
    memory.assert_not_called()
    # 核对 pooled_redis.get 满足 cancellation_and_shorter_deadline_leave_no_waiting_request 的预期契约
    assert await pooled_redis.get("pool:cancel") is None
    # 核对 pooled_redis.ping 满足 cancellation_and_shorter_deadline_leave_no_waiting_request 的预期契约
    assert await pooled_redis.ping()


async def test_readiness_deadline_is_shorter_than_pool_wait(pooled_redis: Redis) -> None:
    """The real readiness check cancels Redis waiting within its own budget."""
    # 数据库探针为空操作；Redis 探针实际等待满池，验证探针总预算仍生效。
    probe = health.Readiness(AsyncMock(), pooled_redis.ping, timeout=0.03, cache_seconds=0)
    # 调用 probe.mark_started 完成 test_readiness_deadline_is_shorter_than_pool_wait 此阶段的边界操作
    probe.mark_started()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 occupy_pool(pooled_redis) 内，退出时交还上下文管理器收尾
        async with occupy_pool(pooled_redis):
            # 保留 result 的实际执行结果，供 readiness_deadline_is_shorter_than_pool_wait 核对行为
            result = await probe.sample()
            # 核对 result.redis 满足 readiness_deadline_is_shorter_than_pool_wait 的预期契约
            assert result.redis == "timeout"
            # 核对 result.ready 满足 readiness_deadline_is_shorter_than_pool_wait 的预期契约
            assert not result.ready
        # 连接归还后恢复就绪，超时探针未遗留占位。
        assert (await probe.sample()).ready
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 即使断言失败也停止探针自己的采样任务。
        await probe.close()


async def test_user_lease_is_preserved_and_failures_do_not_create_allowances(
    pooled_redis: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Admission and streaming renewal retain the shared limiter's failure rules."""
    # 先建立真实用户租约，再制造 Redis 池竞争；租约不应因借连接失败而被清空。
    limiter = UserRequestLimiter(pooled_redis)
    # 为 user_lease_is_preserved_and_failures_do_not_create_allowances 准备 lease 场景数据
    lease = await limiter.acquire(user_id=9071, requests_per_minute=0, max_concurrency=1)
    # 为 user_lease_is_preserved_and_failures_do_not_create_allowances 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(pooled_redis.connection_pool, "timeout", 0.03)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 occupy_pool(pooled_redis) 内，退出时交还上下文管理器收尾
        async with occupy_pool(pooled_redis):
            # 新请求与流式续租都必须报告共享后端不可用，不产生进程内豁免。
            with pytest.raises(UserLimitBackendUnavailableError):
                # 等待 limiter.acquire 完成 test_user_lease_is_preserved_and_failures_do_not_create_allowances 此阶段的边界操作
                await limiter.acquire(user_id=9072, requests_per_minute=0, max_concurrency=1)
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 user_lease_is_preserved_and_failures_do_not_create_allowances 通过
            with pytest.raises(UserLimitBackendUnavailableError):
                # 等待 limiter.renew 完成 test_user_lease_is_preserved_and_failures_do_not_create_allowances 此阶段的边界操作
                await limiter.renew(lease)
        # 池恢复后旧租约仍能续期，并继续阻止同用户超额并发。
        await limiter.renew(lease)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 user_lease_is_preserved_and_failures_do_not_create_allowances 通过
        with pytest.raises(UserConcurrencyExceededError):
            # 等待 limiter.acquire 完成 test_user_lease_is_preserved_and_failures_do_not_create_allowances 此阶段的边界操作
            await limiter.acquire(user_id=9071, requests_per_minute=0, max_concurrency=1)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 正常回收私有服务中的测试租约。
        await limiter.release(lease)


@pytest.mark.parametrize("route_limit", [False, True])
@pytest.mark.parametrize(
    ("language", "message"),
    [("zh-CN", "服务繁忙，请稍后重试"), ("en", "The service is busy. Please retry shortly.")],
)
async def test_pool_busy_http_response_keeps_retry_hint_and_translation(
    pooled_redis: Redis, monkeypatch: pytest.MonkeyPatch, route_limit: bool, language: str, message: str
) -> None:
    """Both global middleware and route-level login-style checks return HTTP 503."""
    # 使用完整应用注册与中间件，跳过 lifespan 以免访问真实数据库。
    monkeypatch.setattr(main.settings, "DEBUG", True)
    # 为 pool_busy_http_response_keeps_retry_hint_and_translation 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(pooled_redis.connection_pool, "timeout", 0.03)
    # 为 pool_busy_http_response_keeps_retry_hint_and_translation 准备 path 场景数据
    path = "/api/v1/redis-pool-check"
    # 依据 route_limit 区分处理路径，保证 test_pool_busy_http_response_keeps_retry_hint_and_translation 只执行适用分支
    if route_limit:
        # 模拟全局检查已放行、随后登录限流才遇到池满的第二个异常边界。
        monkeypatch.setattr(GlobalRateLimitMiddleware, "EXEMPT_PATHS", GlobalRateLimitMiddleware.EXEMPT_PATHS | {path})
    # 为 pool_busy_http_response_keeps_retry_hint_and_translation 准备 app 场景数据
    app = main.create_app()

    @app.get(path)
    async def check_rate() -> dict[str, bool]:
        """Exercise the same rate-limit call used by login and two-factor routes."""
        # 路由异常应由生产 HTTPException 处理器翻译并保留重试响应头。
        return {"allowed": await redis_client.rate_limit_check("pool:http", 10)}

    # 请求仅访问内存 ASGI 应用；Redis 依然是上面的隔离真实服务。
    async with (
        occupy_pool(pooled_redis),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        # 保留 response 的实际执行结果，供 pool_busy_http_response_keeps_retry_hint_and_translation 核对行为
        response = await client.get(path, headers={"Accept-Language": language})
    # 不能误报 429/500，也不能因为路由外异常丢掉 Retry-After 或翻译。
    assert response.status_code == 503
    # 核对 response.headers 满足 pool_busy_http_response_keeps_retry_hint_and_translation 的预期契约
    assert response.headers["retry-after"] == "1"
    # 核对 response.headers 满足 pool_busy_http_response_keeps_retry_hint_and_translation 的预期契约
    assert response.headers["cache-control"] == "no-store"
    # 核对 message、response.json 满足 pool_busy_http_response_keeps_retry_hint_and_translation 的预期契约
    assert response.json()["message"] == message
    # 核对 response.text 满足 pool_busy_http_response_keeps_retry_hint_and_translation 的预期契约
    assert "No connection available" not in response.text
    # 核对 redis_client._redis_pool、pooled_redis 满足 pool_busy_http_response_keeps_retry_hint_and_translation 的预期契约
    assert redis_client._redis_pool is pooled_redis


@pytest.mark.parametrize("path", ["/v1/chat/completions", "/v1/responses", "/v1/messages"])
async def test_model_entry_pool_busy_keeps_protocol_error(
    pooled_redis: Redis, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    """Streaming API clients receive the existing model-protocol error envelope."""
    # 池繁忙发生在鉴权与上游调用之前；完整入口仍应保留模型协议与可重试提示。
    monkeypatch.setattr(main, "PROCESS_ROLE", "gateway")
    # 为 model_entry_pool_busy_keeps_protocol_error 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main.settings, "DEBUG", True)
    # 为 model_entry_pool_busy_keeps_protocol_error 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(pooled_redis.connection_pool, "timeout", 0.03)
    # 为 model_entry_pool_busy_keeps_protocol_error 准备 app 场景数据
    app = main.create_app()
    # 把资源使用限定在 occupy_pool(pooled_redis), httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with (
        occupy_pool(pooled_redis),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        # 保留 response 的实际执行结果，供 model_entry_pool_busy_keeps_protocol_error 核对行为
        response = await client.post(
            path, json={"model": "pool-test", "stream": True}, headers={"Accept-Language": "en"}
        )
    # 不能返回管理接口包裹或尝试开始输出流，调用方能够识别错误码并重试。
    assert response.status_code == 503
    # 核对 response.headers 满足 model_entry_pool_busy_keeps_protocol_error 的预期契约
    assert response.headers["retry-after"] == "1"
    # 核对 response.headers 满足 model_entry_pool_busy_keeps_protocol_error 的预期契约
    assert response.headers["x-bustoken-accounting-version"] == "1"
    # 核对 response.json 满足 model_entry_pool_busy_keeps_protocol_error 的预期契约
    assert response.json()["error"]["code"] == "REDIS_POOL_BUSY"
    # 核对 response.json 满足 model_entry_pool_busy_keeps_protocol_error 的预期契约
    assert response.json()["error"]["message"] == "The service is busy. Please retry shortly."
    # 依据 path 区分处理路径，保证 test_model_entry_pool_busy_keeps_protocol_error 只执行适用分支
    if path == "/v1/messages":
        # Anthropic 协议同时要求顶层与错误对象内的类型标记。
        assert response.json()["type"] == "error"
        # 核对 response.json 满足 model_entry_pool_busy_keeps_protocol_error 的预期契约
        assert response.json()["error"]["type"] == "api_error"
