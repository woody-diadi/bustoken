"""运行时预算的配置覆盖与故障边界回归，不依赖外部服务。"""

# 使用真实适配器和内存端口，验证环境参数最终改变运行行为。
import asyncio

# 装配 AsyncIterator 依赖，使 test_gateway_runtime_config 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 timedelta 依赖，使 test_gateway_runtime_config 使用标准接口完成其职责
from datetime import timedelta

# 装配 SimpleNamespace 依赖，使 test_gateway_runtime_config 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock, Mock 依赖，使 test_gateway_runtime_config 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 装配 TTLCache 依赖，使 test_gateway_runtime_config 使用标准接口完成其职责
from cachetools import TTLCache

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import ValidationError

# 装配 pytest 依赖，使 test_gateway_runtime_config 使用标准接口完成其职责
import pytest

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import Settings, settings

# 复用真实实现 app.domains.accounting.gateway_fakes，避免在本模块复制其规则
from app.domains.accounting.gateway_fakes import FakeGatewayLifecycle, FakeUpstream

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import GatewayStateMachine, UpstreamDispatchError

# 复用真实实现 app.domains.accounting.proxy_api，避免在本模块复制其规则
from app.domains.accounting.proxy_api import _traced_sse_chunks

# 复用真实实现 app.domains.accounting.upstream_http，避免在本模块复制其规则
from app.domains.accounting.upstream_http import ProductionHttpUpstream

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit

# 复用真实实现 app.domains.integrations.response_capture，避免在本模块复制其规则
from app.domains.integrations.response_capture import ResponseCapture, SSEErrorCapture

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import user_request_limiter

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import error_mapping_cache

# 复用真实实现 app.domains.supply.error_mapping，避免在本模块复制其规则
from app.domains.supply.error_mapping import MessageRule, ResponseErrorMapper

# 复用真实实现 app.utils，避免在本模块复制其规则
from app.utils import redis_client, upstream_client

# 复用真实实现 test.unit.test_be08_gateway_adapters，避免在本模块复制其规则
from test.unit.test_be08_gateway_adapters import command, upstream_with_transport

# 复用真实实现 test.unit.test_gateway_state_machine，避免在本模块复制其规则
from test.unit.test_gateway_state_machine import NOW, _admission, _evidence


@pytest.mark.parametrize(
    "values",
    [
        {"REDIS_CONNECT_TIMEOUT": 0},
        {"REDIS_SOCKET_TIMEOUT": float("inf")},
        {"REDIS_HEALTH_CHECK_INTERVAL": -1},
        {"REDIS_RECONNECT_INTERVAL_SECONDS": 0},
        {"REDIS_CLOSE_TIMEOUT": float("nan")},
        {"REDIS_LOCAL_RATE_CACHE_MAX_ENTRIES": 0},
        {"REDIS_LOCAL_RATE_CACHE_TTL_SECONDS": 59},
        {"UPSTREAM_HTTP_CONNECT_TIMEOUT": 0},
        {"UPSTREAM_HTTP_MIN_REQUEST_TIMEOUT": 11, "UPSTREAM_HTTP_MAX_REQUEST_TIMEOUT": 10},
        {"GATEWAY_ATTEMPT_DEADLINE_SECONDS": 0},
        {"GATEWAY_HEARTBEAT_INTERVAL_SECONDS": float("inf")},
        {"GATEWAY_HEARTBEAT_INTERVAL_SECONDS": 60},
        {"GATEWAY_QUOTA_RESERVATION_SECONDS": 30},
        {"GATEWAY_HEARTBEAT_INTERVAL_SECONDS": 30, "USER_REQUEST_LEASE_TTL_SECONDS": 60},
        {"GATEWAY_UNKNOWN_USAGE_TTL_SECONDS": 0},
        {"GATEWAY_MAX_BILLABLE_ATTEMPTS": 0},
        {"ERROR_MAPPING_REDIS_TIMEOUT_SECONDS": 0},
        {"ERROR_MAPPING_DB_TIMEOUT_SECONDS": 2},
        {"ERROR_MAPPING_FILL_LOCK_SECONDS": 1.4},
        {"ERROR_MAPPING_FILL_WAIT_SECONDS": 2},
        {"REQUEST_AUDIT_DB_TIMEOUT_SECONDS": 0},
        {"REQUEST_AUDIT_RESPONSE_MAX_BYTES": 0},
        {"UPSTREAM_HTTP_MAX_RESPONSE_BYTES": 0},
        {"UPSTREAM_SSE_EVENT_MAX_BYTES": 0},
    ],
)
def test_invalid_runtime_budgets_are_rejected(values: dict[str, float]) -> None:
    """容量、时间和相互依赖的预算在进程启动前校验。"""
    # 不读取开发机 .env，保证失败确实来自待验证字段。
    with pytest.raises(ValidationError):
        # 调用 Settings 完成 test_invalid_runtime_budgets_are_rejected 此阶段的边界操作
        Settings(_env_file=None, **values)


def test_runtime_budgets_load_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """整组非默认环境参数能够通过校验并参与部署。"""
    # 覆盖两个依赖组：租约大于两轮心跳，填充锁覆盖 DB 和 Redis 预算。
    values = {
        "REDIS_CONNECT_TIMEOUT": "2.5",
        "REDIS_SOCKET_TIMEOUT": "3.5",
        "REDIS_HEALTH_CHECK_INTERVAL": "0",
        "REDIS_RECONNECT_INTERVAL_SECONDS": "8",
        "REDIS_CLOSE_TIMEOUT": "2",
        "REDIS_LOCAL_RATE_CACHE_MAX_ENTRIES": "200",
        "REDIS_LOCAL_RATE_CACHE_TTL_SECONDS": "90",
        "UPSTREAM_HTTP_CONNECT_TIMEOUT": "1.5",
        "UPSTREAM_HTTP_MIN_REQUEST_TIMEOUT": "0.5",
        "UPSTREAM_HTTP_MAX_REQUEST_TIMEOUT": "12",
        "GATEWAY_ATTEMPT_DEADLINE_SECONDS": "20",
        "GATEWAY_HEARTBEAT_INTERVAL_SECONDS": "3",
        "GATEWAY_RESOURCE_LEASE_SECONDS": "70",
        "GATEWAY_QUOTA_RESERVATION_SECONDS": "90",
        "USER_REQUEST_LEASE_TTL_SECONDS": "180",
        "GATEWAY_UNKNOWN_USAGE_TTL_SECONDS": "95",
        "GATEWAY_MAX_BILLABLE_ATTEMPTS": "4",
        "ERROR_MAPPING_REDIS_TIMEOUT_SECONDS": "0.05",
        "ERROR_MAPPING_DB_TIMEOUT_SECONDS": "0.1",
        "ERROR_MAPPING_FILL_LOCK_SECONDS": "0.3",
        "ERROR_MAPPING_FILL_WAIT_SECONDS": "0.4",
        "REQUEST_AUDIT_DB_TIMEOUT_SECONDS": "0.4",
        "REQUEST_AUDIT_RESPONSE_MAX_BYTES": "256",
        "UPSTREAM_HTTP_MAX_RESPONSE_BYTES": "4096",
        "UPSTREAM_SSE_EVENT_MAX_BYTES": "1024",
    }
    # 逐轮处理 values.items，使 test_runtime_budgets_load_from_environment 按声明的范围推进
    for key, value in values.items():
        # 为 runtime_budgets_load_from_environment 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setenv(key, value)
    # 为 runtime_budgets_load_from_environment 准备 configured 场景数据
    configured = Settings(_env_file=None)
    # 核对 all、getattr、configured、key、float 满足 runtime_budgets_load_from_environment 的预期契约
    assert all(getattr(configured, key) == float(value) for key, value in values.items())


async def test_redis_pool_receives_network_budgets(monkeypatch: pytest.MonkeyPatch) -> None:
    """新池采用配置的网络超时，健康检查允许显式关闭。"""
    # 网络创建点使用替身；生产建池、探活和释放路径仍实际执行。
    pool = SimpleNamespace(disconnect=AsyncMock())
    # 为 redis_pool_receives_network_budgets 准备 client 场景数据
    client = SimpleNamespace(ping=AsyncMock(), aclose=AsyncMock())
    # 为 redis_pool_receives_network_budgets 准备 factory 场景数据
    factory = Mock(return_value=pool)
    # 为 redis_pool_receives_network_budgets 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client.BlockingConnectionPool, "from_url", factory)
    # 为 redis_pool_receives_network_budgets 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client.aioredis, "Redis", Mock(return_value=client))
    # 为 redis_pool_receives_network_budgets 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "REDIS_COMMAND_LOG", False)
    # 为 redis_pool_receives_network_budgets 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "REDIS_CONNECT_TIMEOUT", 1.25)
    # 为 redis_pool_receives_network_budgets 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "REDIS_SOCKET_TIMEOUT", 2.75)
    # 为 redis_pool_receives_network_budgets 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "REDIS_HEALTH_CHECK_INTERVAL", 0)
    # 为 redis_pool_receives_network_budgets 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "_redis_pool", None)
    # 为 redis_pool_receives_network_budgets 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "_connection_pool", None)
    # 为 redis_pool_receives_network_budgets 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "_last_reconnect_attempt", 0)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 核对 client、redis_client.get_redis 满足 redis_pool_receives_network_budgets 的预期契约
        assert await redis_client.get_redis() is client
        # 为 redis_pool_receives_network_budgets 准备 options 场景数据
        options = factory.call_args.kwargs
        # 核对 options 满足 redis_pool_receives_network_budgets 的预期契约
        assert options["socket_connect_timeout"] == 1.25
        # 核对 options 满足 redis_pool_receives_network_budgets 的预期契约
        assert options["socket_timeout"] == 2.75
        # 核对 options 满足 redis_pool_receives_network_budgets 的预期契约
        assert options["health_check_interval"] == 0
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 等待 redis_client.close_redis 完成 test_redis_pool_receives_network_budgets 此阶段的边界操作
        await redis_client.close_redis()
    # 核对 redis_pool_receives_network_budgets 的调用或失败契约，防止仅返回成功而漏验副作用
    client.aclose.assert_awaited_once()
    # 核对 redis_pool_receives_network_budgets 的调用或失败契约，防止仅返回成功而漏验副作用
    pool.disconnect.assert_awaited_once()


async def test_redis_cleanup_budget_still_releases_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    """客户端关闭超时也继续释放独立拥有的连接池。"""
    # 永不自行完成的关闭协程会被配置预算取消，不真实等待五秒。
    cancelled = asyncio.Event()

    async def stalled_close() -> None:
        """记录生产清理路径对阻塞关闭的取消。"""
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 asyncio.Event(…).wait 完成 stalled_close 此阶段的边界操作
            await asyncio.Event().wait()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 调用 cancelled.set 完成 stalled_close 此阶段的边界操作
            cancelled.set()

    # 为 redis_cleanup_budget_still_releases_pool 准备 pool 场景数据
    pool = SimpleNamespace(disconnect=AsyncMock())
    # 为 redis_cleanup_budget_still_releases_pool 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "REDIS_CLOSE_TIMEOUT", 0.01)
    # 为 redis_cleanup_budget_still_releases_pool 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "_redis_pool", SimpleNamespace(aclose=stalled_close))
    # 为 redis_cleanup_budget_still_releases_pool 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "_connection_pool", pool)
    # 等待 asyncio.wait_for 完成 test_redis_cleanup_budget_still_releases_pool 此阶段的边界操作
    await asyncio.wait_for(redis_client.close_redis(), timeout=0.5)
    # 核对 cancelled.is_set 满足 redis_cleanup_budget_still_releases_pool 的预期契约
    assert cancelled.is_set()
    # 核对 redis_cleanup_budget_still_releases_pool 的调用或失败契约，防止仅返回成功而漏验副作用
    pool.disconnect.assert_awaited_once()
    # 核对 redis_client._redis_pool、redis_client._connection_pool 满足 redis_cleanup_budget_still_releases_pool 的预期契约
    assert redis_client._redis_pool is None and redis_client._connection_pool is None


def test_local_rate_cache_refreshes_active_window_and_bounds_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    """活跃 IP 不能因缓存首次写入过期而绕过限流，闲置键仍会淘汰。"""
    # 同步推进窗口时钟和缓存时钟，避免真实等待一分钟。
    clock = [0.0]
    # 为 local_rate_cache_refreshes_active_window_and_bounds_keys 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "REDIS_LOCAL_RATE_CACHE_MAX_ENTRIES", 2)
    # 为 local_rate_cache_refreshes_active_window_and_bounds_keys 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "REDIS_LOCAL_RATE_CACHE_TTL_SECONDS", 60)
    # 为 local_rate_cache_refreshes_active_window_and_bounds_keys 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "TTLCache", lambda **values: TTLCache(timer=lambda: clock[0], **values))
    # 为 local_rate_cache_refreshes_active_window_and_bounds_keys 准备 cache 场景数据
    cache = redis_client._create_memory_rate_cache()
    # 为 local_rate_cache_refreshes_active_window_and_bounds_keys 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "_memory_rate_cache", cache)
    # 为 local_rate_cache_refreshes_active_window_and_bounds_keys 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client.time, "time", lambda: clock[0])
    # 逐轮处理 此处限定的输入，使 test_local_rate_cache_refreshes_active_window_and_bounds_keys 按声明的范围推进
    for instant in (0, 50, 61):
        # 为 local_rate_cache_refreshes_active_window_and_bounds_keys 准备 clock[0] 场景数据
        clock[0] = instant
        # 核对 redis_client._memory_rate_limit_check 满足 local_rate_cache_refreshes_active_window_and_bounds_keys 的预期契约
        assert redis_client._memory_rate_limit_check("active", 2, 60)
    # 为 local_rate_cache_refreshes_active_window_and_bounds_keys 准备 clock[0] 场景数据
    clock[0] = 62
    # 核对 redis_client._memory_rate_limit_check 满足 local_rate_cache_refreshes_active_window_and_bounds_keys 的预期契约
    assert not redis_client._memory_rate_limit_check("active", 2, 60)
    # 容量边界仍有效，持续访问只延长当前键的闲置时间。
    assert redis_client._memory_rate_limit_check("second", 2, 60)
    # 核对 redis_client._memory_rate_limit_check 满足 local_rate_cache_refreshes_active_window_and_bounds_keys 的预期契约
    assert redis_client._memory_rate_limit_check("third", 2, 60)
    # 核对 cache、len 满足 local_rate_cache_refreshes_active_window_and_bounds_keys 的预期契约
    assert len(cache) == 2 and "active" not in cache
    # 为 local_rate_cache_refreshes_active_window_and_bounds_keys 准备 clock[0] 场景数据
    clock[0] = 123
    # 核对 len、cache 满足 local_rate_cache_refreshes_active_window_and_bounds_keys 的预期契约
    assert len(cache) == 0


@pytest.mark.parametrize("streaming", [False, True])
@pytest.mark.parametrize(("provider_ms", "expected"), [(0, 0.5), (2000, 2), (100000, 12)])
async def test_http_timeouts_apply_to_both_dispatch_modes(
    monkeypatch: pytest.MonkeyPatch, streaming: bool, provider_ms: int, expected: float
) -> None:
    """普通和流式请求均使用配置上下界与建连预算。"""
    # 在真实 HTTPX 请求扩展处断言，防止只改配置字段而未传入网络层。
    monkeypatch.setattr(settings, "UPSTREAM_HTTP_MIN_REQUEST_TIMEOUT", 0.5)
    # 为 http_timeouts_apply_to_both_dispatch_modes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "UPSTREAM_HTTP_MAX_REQUEST_TIMEOUT", 12)
    # 为 http_timeouts_apply_to_both_dispatch_modes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "UPSTREAM_HTTP_CONNECT_TIMEOUT", 1.5)
    # 为 http_timeouts_apply_to_both_dispatch_modes 准备 seen 场景数据
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        """记录发往传输层的超时并提供可关闭的最小响应。"""
        # 通过 seen.append 维护 handler 的阶段集合，使后续成员处理基于最新状态
        seen.append(request.extensions["timeout"])
        # 将 httpx.Response 交还调用方，作为 handler 的处理结果
        if streaming:
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=b"data: [DONE]\n\n")
        return httpx.Response(200, json={"usage": {"prompt_tokens": 1, "completion_tokens": 1}})

    # 把资源使用限定在 upstream_client.create_upstream_client(transport=… 内，退出时交还上下文管理器收尾
    async with upstream_client.create_upstream_client(transport=httpx.MockTransport(handler)) as client:
        # 为 http_timeouts_apply_to_both_dispatch_modes 准备 adapter 场景数据
        adapter = upstream_with_transport(monkeypatch, handler, client=client)
        # 为 http_timeouts_apply_to_both_dispatch_modes 准备 (provider, _, _, _, _) 场景数据
        provider, _, _, _, _ = await adapter._load_binding(command())
        # 为 http_timeouts_apply_to_both_dispatch_modes 准备 provider.request_timeout_ms 场景数据
        provider.request_timeout_ms = provider_ms
        # 依据 streaming 区分处理路径，保证 test_http_timeouts_apply_to_both_dispatch_modes 只执行适用分支
        if streaming:
            # 保留 response 的实际执行结果，供 http_timeouts_apply_to_both_dispatch_modes 核对行为
            response = await adapter.open_stream(command())
            # 完成 response.aclose 的资源收尾，避免 test_http_timeouts_apply_to_both_dispatch_modes 结束后继续占用该资源
            await response.aclose()
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 等待 adapter.dispatch 完成 test_http_timeouts_apply_to_both_dispatch_modes 此阶段的边界操作
            await adapter.dispatch(command())
    # 核对 seen、expected、min 满足 http_timeouts_apply_to_both_dispatch_modes 的预期契约
    assert seen == [{"connect": min(1.5, expected), "read": expected, "write": expected, "pool": min(5, expected)}]


@pytest.mark.parametrize("streaming", [False, True])
async def test_default_attempt_deadline_uses_config_and_preserves_override(
    monkeypatch: pytest.MonkeyPatch, streaming: bool
) -> None:
    """配置影响新派发命令，显式指定的截止时间仍有优先级。"""
    # 使用状态机实际生成命令，隔离网络和持久化。
    monkeypatch.setattr(settings, "GATEWAY_ATTEMPT_DEADLINE_SECONDS", 47)
    # 逐轮处理 NOW、timedelta，使 test_default_attempt_deadline_uses_config_and_preserves_override 按声明的范围推进
    for explicit in (None, NOW + timedelta(seconds=9)):
        # 为 default_attempt_deadline_uses_config_and_preserves_override 准备 upstream 场景数据
        upstream = FakeUpstream()
        # 保留 upstream.dispatch_result 的实际执行结果，供 default_attempt_deadline_uses_config_and_preserves_override 核对行为
        upstream.dispatch_result = _evidence()
        # 为 default_attempt_deadline_uses_config_and_preserves_override 准备 machine 场景数据
        machine = GatewayStateMachine(FakeGatewayLifecycle(), upstream)
        # 为 default_attempt_deadline_uses_config_and_preserves_override 准备 (request, _) 场景数据
        request, _ = await machine.admit(_admission())
        # 为 default_attempt_deadline_uses_config_and_preserves_override 准备 arguments 场景数据
        arguments = dict(attempt_no=1, outbound_body={}, protocol="openai_chat", now=NOW, deadline=explicit)
        # 依据 streaming 区分处理路径，保证 test_default_attempt_deadline_uses_config_and_preserves_override 只执行适用分支
        if streaming:
            # 为 default_attempt_deadline_uses_config_and_preserves_override 准备 (_, dispatch, _) 场景数据
            _, dispatch, _ = await machine.prepare_stream_attempt(request, **arguments)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 等待 machine.dispatch_attempt 完成 test_default_attempt_deadline_uses_config_and_preserves_override 此阶段的边界操作
            await machine.dispatch_attempt(request, final_attempt=True, **arguments)
            # 为 default_attempt_deadline_uses_config_and_preserves_override 准备 dispatch 场景数据
            dispatch = upstream.dispatch_commands[0]
        # 核对 dispatch.deadline、explicit、NOW、timedelta 满足 default_attempt_deadline_uses_config_and_preserves_override 的预…
        assert dispatch.deadline == (explicit or NOW + timedelta(seconds=47))


async def test_user_lease_acquisition_and_renewal_share_configured_ttl(monkeypatch: pytest.MonkeyPatch) -> None:
    """员工并发槽位的首次申请和续租写入同一配置期限。"""
    # 观察真实 Lua 调用参数，保持用户键和令牌的生产生成逻辑。
    monkeypatch.setattr(settings, "USER_REQUEST_LEASE_TTL_SECONDS", 180)
    # 为 user_lease_acquisition_and_renewal_share_configured_ttl 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(user_request_limiter.time, "time", lambda: 1000)
    # 为 user_lease_acquisition_and_renewal_share_configured_ttl 准备 redis 场景数据
    redis = SimpleNamespace(eval=AsyncMock(side_effect=([0, 0], 1)))
    # 为 user_lease_acquisition_and_renewal_share_configured_ttl 准备 limiter 场景数据
    limiter = user_request_limiter.UserRequestLimiter(redis)
    # 为 user_lease_acquisition_and_renewal_share_configured_ttl 准备 lease 场景数据
    lease = await limiter.acquire(user_id=31, requests_per_minute=50, max_concurrency=2)
    # 等待 limiter.renew 完成 test_user_lease_acquisition_and_renewal_share_configured_ttl 此阶段的边界操作
    await limiter.renew(lease)
    # 为 user_lease_acquisition_and_renewal_share_configured_ttl 准备 (acquire, renew) 场景数据
    acquire, renew = redis.eval.await_args_list
    # 核对 acquire.args 满足 user_lease_acquisition_and_renewal_share_configured_ttl 的预期契约
    assert acquire.args[-2] == 1180000
    # 核对 renew.args 满足 user_lease_acquisition_and_renewal_share_configured_ttl 的预期契约
    assert renew.args[-3:] == (1180000, 180000, 1000000)
    # 核对 lease.token、acquire.args、renew.args 满足 user_lease_acquisition_and_renewal_share_configured_ttl 的预期契约
    assert acquire.args[-1] == lease.token == renew.args[-4]


async def test_error_mapping_redis_operation_obeys_auxiliary_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    """错误映射读取不能被共享池较长的等待预算拖住。"""
    # 旧版固定 0.2 秒会返回成功；新的 0.01 秒预算应中断本次读取。
    monkeypatch.setattr(settings, "ERROR_MAPPING_REDIS_TIMEOUT_SECONDS", 0.01)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 error_mapping_redis_operation_obeys_auxiliary_budget 通过
    with pytest.raises(TimeoutError):
        # 等待 error_mapping_cache._redis_operation 完成 test_error_mapping_redis_operation_obeys_auxiliary_budget 此阶段的边界操作
        await error_mapping_cache._redis_operation(asyncio.sleep(0.1))


@pytest.mark.parametrize("redis_available", [False, True])
async def test_error_mapping_db_budget_degrades_and_lock_uses_config(
    monkeypatch: pytest.MonkeyPatch, redis_available: bool
) -> None:
    """缓存缺失与 Redis 故障两条回源路径都超时透传原错误。"""
    # 用非默认毫秒锁和延迟加载区分旧的硬编码预算。
    monkeypatch.setattr(settings, "ERROR_MAPPING_DB_TIMEOUT_SECONDS", 0.01)
    # 为 error_mapping_db_budget_degrades_and_lock_uses_config 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "ERROR_MAPPING_FILL_LOCK_SECONDS", 0.4561)
    # 为 error_mapping_db_budget_degrades_and_lock_uses_config 准备 redis 场景数据
    redis = SimpleNamespace(eval=AsyncMock(side_effect=([2, ""], 1)))

    async def loader(enterprise_id: int, provider_id: int) -> ResponseErrorMapper:
        """本应返回映射规则，但慢于本次配置的回源预算。"""
        # 等待 asyncio.sleep 完成 loader 此阶段的边界操作
        await asyncio.sleep(0.1)
        # 将 ResponseErrorMapper、enterprise_id、provider_id、Message… 交还调用方，作为 loader 的处理结果
        return ResponseErrorMapper(enterprise_id, provider_id, (MessageRule(1, "exact", "old", "new"),))

    # 为 error_mapping_db_budget_degrades_and_lock_uses_config 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(error_mapping_cache, "get_redis", AsyncMock(return_value=redis if redis_available else None))
    # 为 error_mapping_db_budget_degrades_and_lock_uses_config 准备 mapper 场景数据
    mapper = await error_mapping_cache.ErrorMappingCache().load(7, 2, loader)
    # 核对 mapper.rules 满足 error_mapping_db_budget_degrades_and_lock_uses_config 的预期契约
    assert not mapper.rules
    # 依据 redis_available 区分处理路径，保证 test_error_mapping_db_budget_degrades_and_lock_uses_config 只执行适用分支
    if redis_available:
        # 取整后的 PX 不能早于用户配置的锁期限，发布仍走令牌围栏。
        assert redis.eval.await_args_list[0].args[-1] == 457
        # 核对 redis.eval.await_count 满足 error_mapping_db_budget_degrades_and_lock_uses_config 的预期契约
        assert redis.eval.await_count == 2


async def test_request_audit_timeout_delivers_same_event_to_spool(monkeypatch: pytest.MonkeyPatch) -> None:
    """审计数据库超时转入原有持久兜底，不丢失序号和状态。"""

    # 固定延迟高于自定义预算、低于旧默认值，确保真的触发了超时切换。
    attempted = []

    async def delayed_persist(_snapshot: dict) -> None:
        """模拟慢数据库，不访问真实服务。"""
        # 通过 attempted.append 维护 delayed_persist 的阶段集合，使后续成员处理基于最新状态
        attempted.append(_snapshot)
        # 等待 asyncio.sleep 完成 delayed_persist 此阶段的边界操作
        await asyncio.sleep(0.1)

    # 为 request_audit_timeout_delivers_same_event_to_spool 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "REQUEST_AUDIT_DB_TIMEOUT_SECONDS", 0.01)
    # 为 request_audit_timeout_delivers_same_event_to_spool 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(request_audit, "persist", delayed_persist)
    # 为 request_audit_timeout_delivers_same_event_to_spool 准备 spool 场景数据
    spool = Mock()

    # 定义异步函数 durable_spool，接收 snapshot
    async def durable_spool(snapshot):
        # This test isolates the configured DB timeout. Real worker timing and
        # timed-out spool receipts have separate durable-handoff coverage.
        spool(snapshot)

    # 为 request_audit_timeout_delivers_same_event_to_spool 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(request_audit, "_deliver_spool", durable_spool)
    # 为 request_audit_timeout_delivers_same_event_to_spool 准备 context 场景数据
    context = request_audit.AuditContext({"id": "config-test", "sequence": 0})
    # 为 request_audit_timeout_delivers_same_event_to_spool 准备 token 场景数据
    token = request_audit.current.set(context)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 request_audit.emit 完成 test_request_audit_timeout_delivers_same_event_to_spool 此阶段的边界操作
        await request_audit.emit()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 request_audit.current.reset 完成 test_request_audit_timeout_delivers_same_event_to_spool 此阶段的边界操作
        request_audit.current.reset(token)
    # 核对 len、attempted 满足 request_audit_timeout_delivers_same_event_to_spool 的预期契约
    assert len(attempted) == 1
    # A timeout must resend the exact immutable envelope, including its original
    # event identity, rather than rebuilding it from mutable request metadata.
    spool.assert_called_once_with(attempted[0])
    # 核对 context.snapshot、key、value、attempted[索引].items、attempted 满足 request_audit_timeout_delivers_same_event_to_spool…
    assert {key: value for key, value in attempted[0].items() if key != "_delivery"} == context.snapshot
    # 核对 attempted 满足 request_audit_timeout_delivers_same_event_to_spool 的预期契约
    assert attempted[0]["_delivery"]["event_id"] == "config-test:1"
    # 核对 context.recording_failed、context.snapshot 满足 request_audit_timeout_delivers_same_event_to_spool 的预期契约
    assert context.snapshot["sequence"] == 1 and not context.recording_failed


@pytest.mark.parametrize("streaming", [False, True])
async def test_http_response_limit_is_configured_and_releases_response(
    monkeypatch: pytest.MonkeyPatch, streaming: bool
) -> None:
    """构造器不显式覆盖上限时，普通和流式均遵守部署预算。"""
    # 响应超过自定义 32 字节、远小于旧的 16 MiB，验证配置确实生效。
    monkeypatch.setattr(settings, "UPSTREAM_HTTP_MAX_RESPONSE_BYTES", 32)
    # 保留 response 的实际执行结果，供 http_response_limit_is_configured_and_releases_response 核对行为
    response = httpx.Response(200, content=b"x" * 64)
    # 把资源使用限定在 upstream_client.create_upstream_client(transport=… 内，退出时交还上下文管理器收尾
    async with upstream_client.create_upstream_client(transport=httpx.MockTransport(lambda _: response)) as client:
        # 为 http_response_limit_is_configured_and_releases_response 准备 fixture 场景数据
        fixture = upstream_with_transport(monkeypatch, None, client=client)
        # 为 http_response_limit_is_configured_and_releases_response 准备 adapter 场景数据
        adapter = ProductionHttpUpstream(SimpleNamespace(), SimpleNamespace(), client=client)
        # 为 http_response_limit_is_configured_and_releases_response 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(adapter, "_load_binding", fixture._load_binding)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 http_response_limit_is_configured_and_releases_response 通过
        with pytest.raises(UpstreamDispatchError, match="upstream_response_too_large"):
            # 依据 streaming 区分处理路径，保证 test_http_response_limit_is_configured_and_releases_response 只执行适用分支
            if streaming:
                # 为 http_response_limit_is_configured_and_releases_response 准备 stream 场景数据
                stream = await adapter.open_stream(command())
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 逐轮处理 stream.iter_bytes，使 test_http_response_limit_is_configured_and_releases_response 按声明的范围推进
                    async for _ in stream.iter_bytes():
                        # 此分支无需额外操作，保留合法的空语句体
                        pass
                # 无论前面成功或失败，均执行此处的最终收尾
                finally:
                    # 完成 stream.aclose 的资源收尾，避免 test_http_response_limit_is_configured_and_releases_response 结束后继续占用该资源
                    await stream.aclose()
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 等待 adapter.dispatch 完成 test_http_response_limit_is_configured_and_releases_response 此阶段的边界操作
                await adapter.dispatch(command())
        # 核对 response.is_closed 满足 http_response_limit_is_configured_and_releases_response 的预期契约
        assert response.is_closed
        # 核对 client.is_closed 满足 http_response_limit_is_configured_and_releases_response 的预期契约
        assert not client.is_closed


@pytest.mark.parametrize("chunk_size", [1, 4096])
def test_error_capture_limits_complete_and_fragmented_events(monkeypatch: pytest.MonkeyPatch, chunk_size: int) -> None:
    """超大错误帧被跳过后能继续选择后续错误，普通内容不进入记录。"""
    # 事件上限与审计前缀是两个独立预算，创建后对当前请求冻结。
    monkeypatch.setattr(settings, "UPSTREAM_SSE_EVENT_MAX_BYTES", 80)
    # 为 error_capture_limits_complete_and_fragmented_events 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "REQUEST_AUDIT_RESPONSE_MAX_BYTES", 24)
    # 为 error_capture_limits_complete_and_fragmented_events 准备 capture 场景数据
    capture = ResponseCapture(content_type="text/event-stream")
    # 为 error_capture_limits_complete_and_fragmented_events 准备 selector 场景数据
    selector = SSEErrorCapture(capture)
    # 为 error_capture_limits_complete_and_fragmented_events 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "REQUEST_AUDIT_RESPONSE_MAX_BYTES", 2000)
    # 为 error_capture_limits_complete_and_fragmented_events 准备 normal 场景数据
    normal = b'data: {"choices":[{"delta":"private"}]}\n\n'
    # 为 error_capture_limits_complete_and_fragmented_events 准备 oversized 场景数据
    oversized = b'data: {"error":{"message":"' + b"x" * 150 + b'"}}\n\n'
    # 为 error_capture_limits_complete_and_fragmented_events 准备 valid 场景数据
    valid = b'data: {"error":{"message":"valid"}}\n\n'
    # 为 error_capture_limits_complete_and_fragmented_events 准备 data 场景数据
    data = normal + oversized + valid
    # 逐轮处理 range、chunk_size、len、data，使 test_error_capture_limits_complete_and_fragmented_events 按声明的范围推进
    for start in range(0, len(data), chunk_size):
        # 调用 selector.feed 完成 test_error_capture_limits_complete_and_fragmented_events 此阶段的边界操作
        selector.feed(data[start : start + chunk_size])
    # 调用 selector.feed 完成 test_error_capture_limits_complete_and_fragmented_events 此阶段的边界操作
    selector.feed(b"", final=True)
    # 为 error_capture_limits_complete_and_fragmented_events 准备 snapshot 场景数据
    snapshot = capture.snapshot(complete=True)
    # 核对 snapshot 满足 error_capture_limits_complete_and_fragmented_events 的预期契约
    assert snapshot is not None
    # 核对 snapshot、valid[索引].decode、valid 满足 error_capture_limits_complete_and_fragmented_events 的预期契约
    assert snapshot["body"] == valid[:24].decode()
    # 核对 snapshot、len、valid 满足 error_capture_limits_complete_and_fragmented_events 的预期契约
    assert snapshot["total_bytes"] == len(valid)
    # 核对 snapshot 满足 error_capture_limits_complete_and_fragmented_events 的预期契约
    assert snapshot["truncated"] and not snapshot["complete"]
    # 核对 len、selector.pending 满足 error_capture_limits_complete_and_fragmented_events 的预期契约
    assert len(selector.pending) == 0


@pytest.mark.parametrize("chunk_size", [1, 4096])
async def test_sse_relay_rejects_complete_and_fragmented_oversized_event(
    monkeypatch: pytest.MonkeyPatch, chunk_size: int
) -> None:
    """对外中继与记录捕获共享事件上限，超大完整 chunk 也不能绕过。"""
    # 正常小事件仍先送出，然后在超大事件超过预算时停止。
    monkeypatch.setattr(settings, "UPSTREAM_SSE_EVENT_MAX_BYTES", 32)
    # 为 sse_relay_rejects_complete_and_fragmented_oversized_event 准备 small 场景数据
    small = b"data: ok\n\n"
    # 为 sse_relay_rejects_complete_and_fragmented_oversized_event 准备 data 场景数据
    data = small + b"data: " + b"x" * 64 + b"\n\n"

    async def chunks() -> AsyncIterator[bytes]:
        """生成不同网络分片形状，保持协议内容完全相同。"""
        # 逐轮处理 range、chunk_size、len、data，使 chunks 按声明的范围推进
        for start in range(0, len(data), chunk_size):
            # 向调用方逐项交付 data[start:start + chunk_size]
            yield data[start : start + chunk_size]

    # 为 sse_relay_rejects_complete_and_fragmented_oversized_event 准备 received 场景数据
    received = []
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 sse_relay_rejects_complete_and_fragmented_oversized_event 通过
    with pytest.raises(ValueError):
        # 逐轮处理 _traced_sse_chunks、chunks，使 test_sse_relay_rejects_complete_and_fragmented_oversized_event 按声明的范围推进
        async for chunk in _traced_sse_chunks(chunks()):
            # 通过 received.append 维护 test_sse_relay_rejects_complete_and_fragmented_oversized_event 的阶段集合，使后续成员处理基于最新状态
            received.append(chunk)
    # 核对 received、small 满足 sse_relay_rejects_complete_and_fragmented_oversized_event 的预期契约
    assert received == [small]


async def test_mapping_wait_budget_does_not_start_competing_database_fill(monkeypatch: pytest.MonkeyPatch) -> None:
    """其他 worker 持有填充锁时，到达等待上限就透传，不另起数据库查询。"""
    # 用逻辑时钟推进每次 Redis 往返，避免受 CI 机器调度速度影响。
    clock = [0.0]

    async def busy(*_arguments: object) -> list:
        """每次检查耗费逻辑时间，但始终由另一个 worker 持锁。"""
        # 推进 clock[0] 的累计状态，让后续判定包含本轮处理结果
        clock[0] += 0.03
        # 将 此分支约定的值 交还调用方，作为 busy 的处理结果
        return [3, ""]

    # 为 mapping_wait_budget_does_not_start_competing_database_fill 准备 redis 场景数据
    redis = SimpleNamespace(eval=AsyncMock(side_effect=busy))
    # 为 mapping_wait_budget_does_not_start_competing_database_fill 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "ERROR_MAPPING_FILL_WAIT_SECONDS", 0.05)
    # 为 mapping_wait_budget_does_not_start_competing_database_fill 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(error_mapping_cache, "monotonic", lambda: clock[0])
    # 为 mapping_wait_budget_does_not_start_competing_database_fill 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(error_mapping_cache, "get_redis", AsyncMock(return_value=redis))
    # 为 mapping_wait_budget_does_not_start_competing_database_fill 准备 loader 场景数据
    loader = AsyncMock()
    # 保留 result 的实际执行结果，供 mapping_wait_budget_does_not_start_competing_database_fill 核对行为
    result = await error_mapping_cache.ErrorMappingCache().load(7, 2, loader)
    # 核对 result.rules、redis.eval.await_count 满足 mapping_wait_budget_does_not_start_competing_database_fill 的预期契约
    assert not result.rules and redis.eval.await_count == 2
    # 核对 mapping_wait_budget_does_not_start_competing_database_fill 的调用或失败契约，防止仅返回成功而漏验副作用
    loader.assert_not_awaited()


def test_mapping_budget_accepts_exact_decimal_boundary() -> None:
    """小数秒合法等式不会因二进制浮点误差导致启动失败。"""
    # 1.1 + 0.1 在浮点表示中可能略大于 1.2，配置语义仍是相等。
    configured = Settings(
        _env_file=None,
        ERROR_MAPPING_REDIS_TIMEOUT_SECONDS=0.1,
        ERROR_MAPPING_DB_TIMEOUT_SECONDS=0.5,
        ERROR_MAPPING_FILL_LOCK_SECONDS=1.1,
        ERROR_MAPPING_FILL_WAIT_SECONDS=1.2,
    )
    # 核对 configured.ERROR_MAPPING_FILL_WAIT_SECONDS 满足 mapping_budget_accepts_exact_decimal_boundary 的预期契约
    assert configured.ERROR_MAPPING_FILL_WAIT_SECONDS == 1.2
