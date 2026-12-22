"""Real Lua/concurrency plus production HTTP adapter tests against a private Redis.

HTTP transport and database binding are synthetic; no deployment credentials or
database are used. Redis and the gateway adapter execute their production code.
"""

# 装配 asyncio 依赖，使 test_account_health_redis 使用标准接口完成其职责
import asyncio

# 装配 hashlib 依赖，使 test_account_health_redis 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 test_account_health_redis 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_account_health_redis 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_account_health_redis 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_account_health_redis 使用标准接口完成其职责
import pytest

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
import redis.asyncio as redis_async

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import ConsumptionDisposition, UpstreamDispatchError

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import account_health as health

# 复用真实实现 app.domains.supply.account_health_policy，避免在本模块复制其规则
from app.domains.supply.account_health_policy import HealthPolicy, initial_settings

# 复用真实实现 test.support.redis_server，避免在本模块复制其规则
from test.support.redis_server import owned_redis

# 复用真实实现 test.unit.test_be08_gateway_adapters，避免在本模块复制其规则
from test.unit.test_be08_gateway_adapters import command, upstream_with_transport


# 为 account_health_redis 准备 POLICY 场景数据
POLICY = HealthPolicy(version=1, **initial_settings().model_dump())


# 定义异步函数 private_redis，接收 monkeypatch
@pytest.fixture
async def private_redis(monkeypatch):
    # 把资源使用限定在 owned_redis() 内，退出时交还上下文管理器收尾
    with owned_redis() as server:
        # 把资源使用限定在 redis_async.Redis(host='127.0.0.1', port=server.p… 内，退出时交还上下文管理器收尾
        async with redis_async.Redis(
            host="127.0.0.1",
            port=server.port,
            password=server.password,
            decode_responses=True,
        ) as client:
            # 为 private_redis 替换此处依赖，使测试输入和外部副作用可控
            monkeypatch.setattr(health, "get_redis", AsyncMock(return_value=client))
            # 向调用方逐项交付 client
            yield client


# 定义函数 identity，接收 account_id, enterprise_id
def identity(account_id=4, enterprise_id=7):
    # 为 identity 准备 account 场景数据
    account = SimpleNamespace(
        id=account_id,
        enterprise_id=enterprise_id,
        provider_id=2,
        credential_generation=1,
        credential_id=9,
        auth_scheme="bearer",
        manual_status="enabled",
        provider_scope_key=f"enterprise:{enterprise_id}",
        scope_key=f"enterprise:{enterprise_id}",
    )
    # 为 identity 准备 provider 场景数据
    provider = SimpleNamespace(
        id=2,
        api_base_url="https://example.test",
        status="active",
        provider_type="openai_api",
        scope_key=f"enterprise:{enterprise_id}",
        enterprise_id=enterprise_id,
    )
    # 将 account、provider 交还调用方，作为 identity 的处理结果
    return account, provider


# 定义异步函数 expire_cooldown，接收 redis, account, provider
async def expire_cooldown(redis, account, provider):
    # 等待 redis.hset 完成 expire_cooldown 此阶段的边界操作
    await redis.hset(health.health_key(account, provider, policy=POLICY), "until", 1)


# 验证 configured_thresholds_cooldowns_and_policy_revision_isolation 场景，使用独立测试输入和断言
async def test_configured_thresholds_cooldowns_and_policy_revision_isolation(private_redis):
    # 为 configured_thresholds_cooldowns_and_policy_revision_isolation 准备 (account, provider) 场景数据
    account, provider = identity()
    # 为 configured_thresholds_cooldowns_and_policy_revision_isolation 准备 policy 场景数据
    policy = HealthPolicy(
        **{
            **POLICY.model_dump(),
            "failure_threshold": 2,
            "failure_window_seconds": 5,
            "cooldown_seconds": 7,
            "rate_limit_seconds": 9,
            "auth_cooldown_seconds": 11,
            "max_cooldown_seconds": 17,
            "probe_lease_seconds": 1,
            "state_retention_seconds": 31,
        }
    )
    # 为 configured_thresholds_cooldowns_and_policy_revision_isolation 准备 old_inflight 场景数据
    old_inflight = await health.acquire(account, provider, policy)
    # 逐轮处理 range，使 test_configured_thresholds_cooldowns_and_policy_revision_isolation 按声明的范围推进
    for _ in range(2):
        # 等待 Await.finish 完成 test_configured_thresholds_cooldowns_and_policy_revision_isolation 此阶段的边界操作
        await (await health.acquire(account, provider, policy)).finish(status=503)
    # 为 configured_thresholds_cooldowns_and_policy_revision_isolation 准备 key 场景数据
    key = health.health_key(account, provider, policy)
    # 核对 health.available、account、provider、policy 满足 configured_thresholds_cooldowns_and_policy_revision_isolation 的预期契约
    assert not await health.available(account, provider, policy)
    # 为 configured_thresholds_cooldowns_and_policy_revision_isolation 准备 now 场景数据
    now = await private_redis.time()
    # 核对 float、now、private_redis.hget、key 满足 configured_thresholds_cooldowns_and_policy_revision_isolation 的预期契约
    assert 5 < float(await private_redis.hget(key, "until")) - now[0] <= 8
    # 核对 private_redis.ttl、key 满足 configured_thresholds_cooldowns_and_policy_revision_isolation 的预期契约
    assert 0 < await private_redis.ttl(key) <= 38
    # 为 configured_thresholds_cooldowns_and_policy_revision_isolation 准备 replacement 场景数据
    replacement = policy.model_copy(update={"version": 2})
    # 核对 health.available、account、provider、replacement 满足 configured_thresholds_cooldowns_and_policy_revision_isolation…
    assert await health.available(account, provider, replacement)
    # 等待 old_inflight.finish 完成 test_configured_thresholds_cooldowns_and_policy_revision_isolation 此阶段的边界操作
    await old_inflight.finish(status=401)
    # 核对 health.available、account、provider、replacement 满足 configured_thresholds_cooldowns_and_policy_revision_isolation…
    assert await health.available(account, provider, replacement)
    # All accounts share settings but never failure counters or cooldown keys.
    assert await health.available(*identity(account_id=5), replacement)
    # 等待 Await.finish 完成 test_configured_thresholds_cooldowns_and_policy_revision_isolation 此阶段的边界操作
    await (await health.acquire(account, provider, replacement)).finish(status=429, headers={"Retry-After": "999"})
    # 为 configured_thresholds_cooldowns_and_policy_revision_isolation 准备 key 场景数据
    key = health.health_key(account, provider, replacement)
    # 为 configured_thresholds_cooldowns_and_policy_revision_isolation 准备 now 场景数据
    now = await private_redis.time()
    # 核对 float、now、private_redis.hget、key 满足 configured_thresholds_cooldowns_and_policy_revision_isolation 的预期契约
    assert 15 < float(await private_redis.hget(key, "until")) - now[0] <= 18
    # 核对 health.available、account、provider、replacement.model_copy 满足 configured_thresholds_cooldowns_and_policy_revisio…
    assert await health.available(account, provider, replacement.model_copy(update={"enabled": False}))
    # 核对 health.available、account、provider 满足 configured_thresholds_cooldowns_and_policy_revision_isolation 的预期契约
    assert await health.available(account, provider, None)


# 验证 failure_threshold_success_reset_and_stale_window 场景，使用独立测试输入和断言
async def test_failure_threshold_success_reset_and_stale_window(private_redis):
    # 为 failure_threshold_success_reset_and_stale_window 准备 (account, provider) 场景数据
    account, provider = identity()
    # 为 failure_threshold_success_reset_and_stale_window 准备 key 场景数据
    key = health.health_key(account, provider, policy=POLICY)
    # 逐轮处理 range，使 test_failure_threshold_success_reset_and_stale_window 按声明的范围推进
    for _ in range(2):
        # 等待 Await.finish 完成 test_failure_threshold_success_reset_and_stale_window 此阶段的边界操作
        await (await health.acquire(account, provider, policy=POLICY)).finish(status=503)
        # 核对 health.available、account、provider、POLICY 满足 failure_threshold_success_reset_and_stale_window 的预期契约
        assert await health.available(account, provider, policy=POLICY)
    # 等待 Await.finish 完成 test_failure_threshold_success_reset_and_stale_window 此阶段的边界操作
    await (await health.acquire(account, provider, policy=POLICY)).finish(status=200, successful=True)
    # 核对 private_redis.hget、key 满足 failure_threshold_success_reset_and_stale_window 的预期契约
    assert await private_redis.hget(key, "failures") == "0"
    # 等待 Await.finish 完成 test_failure_threshold_success_reset_and_stale_window 此阶段的边界操作
    await (await health.acquire(account, provider, policy=POLICY)).finish(status=503)
    # 等待 private_redis.hset 完成 test_failure_threshold_success_reset_and_stale_window 此阶段的边界操作
    await private_redis.hset(key, "last_failure", 1)
    # 等待 Await.finish 完成 test_failure_threshold_success_reset_and_stale_window 此阶段的边界操作
    await (await health.acquire(account, provider, policy=POLICY)).finish(status=503)
    # 核对 private_redis.hget、key 满足 failure_threshold_success_reset_and_stale_window 的预期契约
    assert await private_redis.hget(key, "failures") == "1"
    # 逐轮处理 range，使 test_failure_threshold_success_reset_and_stale_window 按声明的范围推进
    for _ in range(2):
        # 等待 Await.finish 完成 test_failure_threshold_success_reset_and_stale_window 此阶段的边界操作
        await (await health.acquire(account, provider, policy=POLICY)).finish(error_code="upstream_connect_failed")
    # 核对 health.available、account、provider、POLICY 满足 failure_threshold_success_reset_and_stale_window 的预期契约
    assert not await health.available(account, provider, policy=POLICY)
    # 核对 private_redis.ttl、key 满足 failure_threshold_success_reset_and_stale_window 的预期契约
    assert 0 < await private_redis.ttl(key) <= 86430
    # 核对 health.available、POLICY、identity 满足 failure_threshold_success_reset_and_stale_window 的预期契约
    assert await health.available(*identity(account_id=5), policy=POLICY)


# 验证 atomic_single_probe_and_late_outcome_fencing 场景，使用独立测试输入和断言
async def test_atomic_single_probe_and_late_outcome_fencing(private_redis):
    # 为 atomic_single_probe_and_late_outcome_fencing 准备 (account, provider) 场景数据
    account, provider = identity()
    # 为 atomic_single_probe_and_late_outcome_fencing 准备 late_success 场景数据
    late_success = await health.acquire(account, provider, policy=POLICY)
    # 为 atomic_single_probe_and_late_outcome_fencing 准备 late_failure 场景数据
    late_failure = await health.acquire(account, provider, policy=POLICY)
    # 等待 Await.finish 完成 test_atomic_single_probe_and_late_outcome_fencing 此阶段的边界操作
    await (await health.acquire(account, provider, policy=POLICY)).finish(status=429, headers={"Retry-After": "45"})
    # 等待 late_success.finish 完成 test_atomic_single_probe_and_late_outcome_fencing 此阶段的边界操作
    await late_success.finish(status=200, successful=True)
    # 核对 health.available、account、provider、POLICY 满足 atomic_single_probe_and_late_outcome_fencing 的预期契约
    assert not await health.available(account, provider, policy=POLICY)
    # 等待 expire_cooldown 完成 test_atomic_single_probe_and_late_outcome_fencing 此阶段的边界操作
    await expire_cooldown(private_redis, account, provider)
    # 为 atomic_single_probe_and_late_outcome_fencing 准备 attempts 场景数据
    attempts = await asyncio.gather(
        *(health.acquire(account, provider, policy=POLICY) for _ in range(25)), return_exceptions=True
    )
    # 按此处筛选与映射规则准备 permits，限定后续处理的数据范围
    permits = [item for item in attempts if isinstance(item, health.HealthPermit)]
    # 核对 len、permits 满足 atomic_single_probe_and_late_outcome_fencing 的预期契约
    assert len(permits) == 1
    # 核对 sum、isinstance、item、health.AccountCoolingDown、attempts 满足 atomic_single_probe_and_late_outcome_fencing 的预期契约
    assert sum(isinstance(item, health.AccountCoolingDown) for item in attempts) == 24
    # 核对 health.available、account、provider、POLICY 满足 atomic_single_probe_and_late_outcome_fencing 的预期契约
    assert not await health.available(account, provider, policy=POLICY)
    # 为 atomic_single_probe_and_late_outcome_fencing 准备 probe 场景数据
    probe = permits[0]
    # 等待 probe.finish 完成 test_atomic_single_probe_and_late_outcome_fencing 此阶段的边界操作
    await probe.finish(status=503)
    # 核对 probe.heartbeat.done 满足 atomic_single_probe_and_late_outcome_fencing 的预期契约
    assert probe.heartbeat.done()
    # 核对 health.available、account、provider、POLICY 满足 atomic_single_probe_and_late_outcome_fencing 的预期契约
    assert not await health.available(account, provider, policy=POLICY)
    # 等待 expire_cooldown 完成 test_atomic_single_probe_and_late_outcome_fencing 此阶段的边界操作
    await expire_cooldown(private_redis, account, provider)
    # 为 atomic_single_probe_and_late_outcome_fencing 准备 recovered 场景数据
    recovered = await health.acquire(account, provider, policy=POLICY)
    # 等待 recovered.finish 完成 test_atomic_single_probe_and_late_outcome_fencing 此阶段的边界操作
    await recovered.finish(status=200, successful=True)
    # 等待 late_failure.finish 完成 test_atomic_single_probe_and_late_outcome_fencing 此阶段的边界操作
    await late_failure.finish(status=429)
    # 核对 health.available、account、provider、POLICY 满足 atomic_single_probe_and_late_outcome_fencing 的预期契约
    assert await health.available(account, provider, policy=POLICY)


# 验证 probe_expiry_and_credential_tenant_endpoint_isolation 场景，使用独立测试输入和断言
async def test_probe_expiry_and_credential_tenant_endpoint_isolation(private_redis):
    # 为 probe_expiry_and_credential_tenant_endpoint_isolation 准备 (account, provider) 场景数据
    account, provider = identity()
    # 等待 Await.finish 完成 test_probe_expiry_and_credential_tenant_endpoint_isolation 此阶段的边界操作
    await (await health.acquire(account, provider, policy=POLICY)).finish(status=401)
    # 核对 account.manual_status 满足 probe_expiry_and_credential_tenant_endpoint_isolation 的预期契约
    assert account.manual_status == "enabled"
    # 核对 health.available、account、provider、POLICY 满足 probe_expiry_and_credential_tenant_endpoint_isolation 的预期契约
    assert not await health.available(account, provider, policy=POLICY)
    # 逐轮处理 此处限定的输入，使 test_probe_expiry_and_credential_tenant_endpoint_isolation 按声明的范围推进
    for changes in ({"credential_generation": 2}, {"enterprise_id": 8}, {"base_url": "https://other.test"}):
        # 为 probe_expiry_and_credential_tenant_endpoint_isolation 准备 changed 场景数据
        changed = SimpleNamespace(**{**vars(account), **changes})
        # 核对 health.available、changed、provider、POLICY 满足 probe_expiry_and_credential_tenant_endpoint_isolation 的预期契约
        assert await health.available(changed, provider, policy=POLICY)
    # 等待 expire_cooldown 完成 test_probe_expiry_and_credential_tenant_endpoint_isolation 此阶段的边界操作
    await expire_cooldown(private_redis, account, provider)
    # 为 probe_expiry_and_credential_tenant_endpoint_isolation 准备 old 场景数据
    old = await health.acquire(account, provider, policy=POLICY)
    # 等待 private_redis.hset 完成 test_probe_expiry_and_credential_tenant_endpoint_isolation 此阶段的边界操作
    await private_redis.hset(health.health_key(account, provider, policy=POLICY), "probe_until", 1)
    # 为 probe_expiry_and_credential_tenant_endpoint_isolation 准备 new 场景数据
    new = await health.acquire(account, provider, policy=POLICY)
    # 等待 old.finish 完成 test_probe_expiry_and_credential_tenant_endpoint_isolation 此阶段的边界操作
    await old.finish(status=200, successful=True)
    # 核对 health.available、account、provider、POLICY 满足 probe_expiry_and_credential_tenant_endpoint_isolation 的预期契约
    assert not await health.available(account, provider, policy=POLICY)
    # Client cancellation releases the probe without a failure or an invented success.
    await new.finish()
    # 核对 health.available、account、provider、POLICY 满足 probe_expiry_and_credential_tenant_endpoint_isolation 的预期契约
    assert await health.available(account, provider, policy=POLICY)
    # 为 probe_expiry_and_credential_tenant_endpoint_isolation 准备 again 场景数据
    again = await health.acquire(account, provider, policy=POLICY)
    # 核对 again.probe 满足 probe_expiry_and_credential_tenant_endpoint_isolation 的预期契约
    assert again.probe
    # 等待 again.finish 完成 test_probe_expiry_and_credential_tenant_endpoint_isolation 此阶段的边界操作
    await again.finish(status=200, successful=True)


# 验证 429_preserves_response_and_blocks_next_http_call 场景，使用独立测试输入和断言
@pytest.mark.parametrize("streaming", [False, True])
async def test_429_preserves_response_and_blocks_next_http_call(private_redis, monkeypatch, streaming):
    # 为 429_preserves_response_and_blocks_next_http_call 准备 calls 场景数据
    calls = []

    # 定义函数 handler，接收 request
    def handler(request):
        # 通过 calls.append 维护 handler 的阶段集合，使后续成员处理基于最新状态
        calls.append(request)
        # 将 httpx.Response 交还调用方，作为 handler 的处理结果
        return httpx.Response(429, content=b'{"error":{"message":"limited"}}', headers={"retry-after": "21"})

    # 为 429_preserves_response_and_blocks_next_http_call 准备 adapter 场景数据
    adapter = upstream_with_transport(monkeypatch, handler, health_policy=POLICY)
    # 为 429_preserves_response_and_blocks_next_http_call 准备 (provider, account, _, _, _) 场景数据
    provider, account, _, _, _ = await adapter._load_binding(command())
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 依据 streaming 区分处理路径，保证 test_429_preserves_response_and_blocks_next_http_call 只执行适用分支
        if streaming:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 429_preserves_response_and_blocks_next_http_call 通过
            with pytest.raises(UpstreamDispatchError) as failure:
                # 等待 adapter.open_stream 完成 test_429_preserves_response_and_blocks_next_http_call 此阶段的边界操作
                await adapter.open_stream(command())
            # 核对 failure.value.upstream_status_code 满足 429_preserves_response_and_blocks_next_http_call 的预期契约
            assert failure.value.upstream_status_code == 429
            # 核对 failure.value.upstream_headers 满足 429_preserves_response_and_blocks_next_http_call 的预期契约
            assert failure.value.upstream_headers["retry-after"] == "21"
            # 核对 failure.value.retryable 满足 429_preserves_response_and_blocks_next_http_call 的预期契约
            assert failure.value.retryable
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 保留 result 的实际执行结果，供 429_preserves_response_and_blocks_next_http_call 核对行为
            result = await adapter.dispatch(command())
            # 核对 result.retryable、result.status_code、result.headers 满足 429_preserves_response_and_blocks_next_http_call…
            assert result.status_code == 429 and result.headers["retry-after"] == "21" and result.retryable
        # 核对 health.available、account、provider、POLICY 满足 429_preserves_response_and_blocks_next_http_call 的预期契约
        assert not await health.available(account, provider, policy=POLICY)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 429_preserves_response_and_blocks_next_http_call 通过
        with pytest.raises(UpstreamDispatchError, match="account_cooling_down") as blocked:
            # 求值 await (adapter.open_stream(command()) if streaming else adapter.dispatch(command(…
            await (adapter.open_stream(command()) if streaming else adapter.dispatch(command()))
        # 核对 blocked.value.disposition、ConsumptionDisposition.CONFIRMED_NO_US… 满足 429_preserves_response_and_blocks_nex…
        assert blocked.value.disposition == ConsumptionDisposition.CONFIRMED_NO_USAGE
        # 核对 blocked.value.retryable 满足 429_preserves_response_and_blocks_next_http_call 的预期契约
        assert blocked.value.retryable
        # 核对 len、calls 满足 429_preserves_response_and_blocks_next_http_call 的预期契约
        assert len(calls) == 1
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 adapter._client.aclose 的资源收尾，避免 test_429_preserves_response_and_blocks_next_http_call 结束后继续占用该资源
        await adapter._client.aclose()


# 验证 stream_probe_waits_for_completion 场景，使用独立测试输入和断言
@pytest.mark.parametrize("kind", ["success", "transport", "cancel", "error_frame"])
async def test_stream_probe_waits_for_completion(private_redis, monkeypatch, kind):
    # 定义 Bytes，集中描述该类型的数据与行为
    class Bytes(httpx.AsyncByteStream):
        # 定义异步函数 __aiter__，接收 self
        async def __aiter__(self):
            # 向调用方逐项交付 b'data: {"choices":[{"delta":{"content":"hello"}}]}\n\n'
            yield b'data: {"choices":[{"delta":{"content":"hello"}}]}\n\n'
            # 用 kind 守住此处前置约束，不满足合法路径时立即拒绝继续
            if kind == "transport":
                # 终止 __aiter__ 此条失败路径，将异常交给调用方决定后续处理
                raise httpx.ReadError("synthetic")
            # 依据 kind 区分处理路径，保证 __aiter__ 只执行适用分支
            if kind == "error_frame":
                # 向调用方逐项交付 b'data: {"type":"error","error":{"message":"failed"}}\n\n'
                yield b'data: {"type":"error","error":{"message":"failed"}}\n\n'
            # 向调用方逐项交付 b'data: {"usage":{"prompt_tokens":1,"completion_tokens":1}}\n\ndata: [DONE]\n\n'
            yield b'data: {"usage":{"prompt_tokens":1,"completion_tokens":1}}\n\ndata: [DONE]\n\n'

    # 为 stream_probe_waits_for_completion 准备 adapter 场景数据
    adapter = upstream_with_transport(
        monkeypatch,
        lambda _: httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=Bytes()),
        health_policy=POLICY,
    )
    # 为 stream_probe_waits_for_completion 准备 (provider, account, _, _, _) 场景数据
    provider, account, _, _, _ = await adapter._load_binding(command())
    # 等待 Await.finish 完成 test_stream_probe_waits_for_completion 此阶段的边界操作
    await (await health.acquire(account, provider, policy=POLICY)).finish(status=429)
    # 等待 expire_cooldown 完成 test_stream_probe_waits_for_completion 此阶段的边界操作
    await expire_cooldown(private_redis, account, provider)
    # 为 stream_probe_waits_for_completion 准备 stream 场景数据
    stream = await adapter.open_stream(command())
    # 核对 health.available、account、provider、POLICY 满足 stream_probe_waits_for_completion 的预期契约
    assert not await health.available(account, provider, policy=POLICY)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 依据 kind 区分处理路径，保证 test_stream_probe_waits_for_completion 只执行适用分支
        if kind == "transport":
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 stream_probe_waits_for_completion 通过
            with pytest.raises(httpx.ReadError):
                # 逐轮处理 stream.iter_bytes，使 test_stream_probe_waits_for_completion 按声明的范围推进
                async for _ in stream.iter_bytes():
                    # 此分支无需额外操作，保留合法的空语句体
                    pass
        # 依据 kind 区分处理路径，保证 test_stream_probe_waits_for_completion 只执行适用分支
        elif kind != "cancel":
            # 逐轮处理 stream.iter_bytes，使 test_stream_probe_waits_for_completion 按声明的范围推进
            async for _ in stream.iter_bytes():
                # 此分支无需额外操作，保留合法的空语句体
                pass
            # 调用 stream.evidence 完成 test_stream_probe_waits_for_completion 此阶段的边界操作
            stream.evidence()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 stream.aclose 的资源收尾，避免 test_stream_probe_waits_for_completion 结束后继续占用该资源
        await stream.aclose()
        # 完成 adapter._client.aclose 的资源收尾，避免 test_stream_probe_waits_for_completion 结束后继续占用该资源
        await adapter._client.aclose()
    # 核对 stream._health.heartbeat.done 满足 stream_probe_waits_for_completion 的预期契约
    assert stream._health.heartbeat.done()
    # 为 stream_probe_waits_for_completion 准备 key 场景数据
    key = health.health_key(account, provider, policy=POLICY)
    # 依据 kind 区分处理路径，保证 test_stream_probe_waits_for_completion 只执行适用分支
    if kind == "success":
        # 核对 private_redis.hget、key 满足 stream_probe_waits_for_completion 的预期契约
        assert await private_redis.hget(key, "until") == "0"
    # 依据 kind 区分处理路径，保证 test_stream_probe_waits_for_completion 只执行适用分支
    elif kind == "transport":
        # 核对 health.available、account、provider、POLICY 满足 stream_probe_waits_for_completion 的预期契约
        assert not await health.available(account, provider, policy=POLICY)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 private_redis.hget、key 满足 stream_probe_waits_for_completion 的预期契约
        assert await private_redis.hget(key, "until") == "1"
        # 核对 private_redis.hget、key 满足 stream_probe_waits_for_completion 的预期契约
        assert await private_redis.hget(key, "probe") is None


# 验证 stream_probe_requires_protocol_completion_without_requiring_usage 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "protocol,prefix,terminal,wrong_terminal",
    [
        (
            "openai_chat",
            b'data: {"choices":[{"delta":{"content":"hello"}}]}\n\n',
            b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n',
            b'data: {"type":"message_stop"}\n\n',
        ),
        (
            "openai_responses",
            b'data: {"type":"response.created","response":{"status":"in_progress"}}\n\n',
            b'data: {"type":"response.completed","response":{"status":"completed"}}\n\n',
            b'data: [DONE]\n\n',
        ),
        (
            "anthropic_messages",
            b'data: {"type":"message_start","message":{"role":"assistant"}}\n\n',
            b'data: {"type":"message_delta","delta":{"stop_reason":"end_turn"}}\n\n'
            b'data: {"type":"message_stop"}\n\n',
            b'data: [DONE]\n\n',
        ),
    ],
)
@pytest.mark.parametrize(
    "kind",
    [
        "incomplete",
        "complete",
        "missing_usage",
        "error_frame",
        "cancel_after_terminal",
        "transport_after_terminal",
        "wrong_terminal",
    ],
)
async def test_stream_probe_requires_protocol_completion_and_usage(
    private_redis, monkeypatch, protocol, prefix, terminal, wrong_terminal, kind
):
    # These valid completion frames intentionally contain no usage. Health must
    # distinguish protocol completion from both transport EOF and accounting evidence.
    if kind == "complete":
        if protocol == "openai_chat":
            prefix += b'data: {"usage":{"prompt_tokens":2,"completion_tokens":1}}\n\n'
        elif protocol == "openai_responses":
            terminal = b'data: {"type":"response.completed","response":{"status":"completed","usage":{"input_tokens":2,"output_tokens":1}}}\n\n'
        else:
            prefix = b'data: {"type":"message_start","message":{"role":"assistant","usage":{"input_tokens":2}}}\n\n'
            terminal = (
                b'data: {"type":"message_delta","usage":{"output_tokens":1}}\n\ndata: {"type":"message_stop"}\n\n'
            )
    wire = prefix
    # 依据 kind 区分处理路径，保证 test_stream_probe_requires_protocol_completion_and_usage 只执行适用分支
    if kind == "error_frame":
        # 推进 wire 的累计状态，让后续判定包含本轮处理结果
        wire += b'data: {"type":"error","error":{"message":"failed"}}\n\n'
    # 依据 kind 区分处理路径，保证 test_stream_probe_requires_protocol_completion_and_usage 只执行适用分支
    if kind == "wrong_terminal":
        # 推进 wire 的累计状态，让后续判定包含本轮处理结果
        wire += wrong_terminal
    # 依据 kind 区分处理路径，保证 test_stream_probe_requires_protocol_completion_and_usage 只执行适用分支
    elif kind != "incomplete":
        # 推进 wire 的累计状态，让后续判定包含本轮处理结果
        wire += terminal
    # 为 stream_probe_requires_protocol_completion_without_requiring_usage 准备 waiting 场景数据
    waiting = asyncio.Event()

    # 定义 Bytes，集中描述该类型的数据与行为
    class Bytes(httpx.AsyncByteStream):
        # 定义异步函数 __aiter__，接收 self
        async def __aiter__(self):
            # Split even the terminal marker across chunks; the relay must keep every byte.
            for start in range(0, len(wire), 7):
                # 向调用方逐项交付 wire[start:start + 7]
                yield wire[start : start + 7]
            # 依据 kind 区分处理路径，保证 __aiter__ 只执行适用分支
            if kind == "cancel_after_terminal":
                # 调用 waiting.set 完成 __aiter__ 此阶段的边界操作
                waiting.set()
                # 等待 asyncio.Event(…).wait 完成 __aiter__ 此阶段的边界操作
                await asyncio.Event().wait()
            # 用 kind 守住此处前置约束，不满足合法路径时立即拒绝继续
            if kind == "transport_after_terminal":
                # 终止 __aiter__ 此条失败路径，将异常交给调用方决定后续处理
                raise httpx.ReadError("synthetic")

    # 为 stream_probe_requires_protocol_completion_without_requiring_usage 准备 adapter 场景数据
    adapter = upstream_with_transport(
        monkeypatch,
        lambda _: httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=Bytes()),
        health_policy=POLICY,
    )
    # 为 stream_probe_requires_protocol_completion_without_requiring_usage 准备 request 场景数据
    request = command(protocol=protocol)
    # 为 stream_probe_requires_protocol_completion_without_requiring_usage 准备 (provider, account, _, _, _) 场景数据
    provider, account, _, _, _ = await adapter._load_binding(request)
    # 等待 Await.finish 完成 test_stream_probe_requires_protocol_completion_and_usage 此阶段的边界操作
    await (await health.acquire(account, provider, policy=POLICY)).finish(status=429)
    # 等待 expire_cooldown 完成 test_stream_probe_requires_protocol_completion_and_usage 此阶段的边界操作
    await expire_cooldown(private_redis, account, provider)
    # 为 stream_probe_requires_protocol_completion_without_requiring_usage 准备 stream 场景数据
    stream = await adapter.open_stream(request)
    # 为 stream_probe_requires_protocol_completion_without_requiring_usage 准备 key 场景数据
    key = health.health_key(account, provider, policy=POLICY)
    # 为 stream_probe_requires_protocol_completion_without_requiring_usage 准备 received 场景数据
    received = []

    # 定义异步函数 consume，封装此处处理步骤
    async def consume():
        # 逐轮处理 stream.iter_bytes，使 consume 按声明的范围推进
        async for chunk in stream.iter_bytes():
            # 通过 received.append 维护 consume 的阶段集合，使后续成员处理基于最新状态
            received.append(chunk)

    # 为 stream_probe_requires_protocol_completion_without_requiring_usage 准备 consumer 场景数据
    consumer = asyncio.create_task(consume())
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 核对 health.available、account、provider、POLICY 满足 stream_probe_requires_protocol_completion_without_requiring_us…
        assert not await health.available(account, provider, policy=POLICY)
        # 依据 kind 区分处理路径，保证 test_stream_probe_requires_protocol_completion_and_usage 只执行适用分支
        if kind == "cancel_after_terminal":
            # 等待 asyncio.wait_for 完成 test_stream_probe_requires_protocol_completion_and_usage 此阶段的边界操作
            await asyncio.wait_for(waiting.wait(), 2)
            # 调用 consumer.cancel 完成 test_stream_probe_requires_protocol_completion_and_usage 此阶段的边界操作
            consumer.cancel()
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 stream_probe_requires_protocol_completion_without_requiring_usage 通过
            with pytest.raises(asyncio.CancelledError):
                # 求值 await consumer
                await consumer
        # 依据 kind 区分处理路径，保证 test_stream_probe_requires_protocol_completion_and_usage 只执行适用分支
        elif kind == "transport_after_terminal":
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 stream_probe_requires_protocol_completion_without_requiring_usage 通过
            with pytest.raises(httpx.ReadError):
                # 求值 await consumer
                await consumer
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 求值 await consumer
            await consumer
            # 为 stream_probe_requires_protocol_completion_without_requiring_usage 准备 evidence 场景数据
            evidence = stream.evidence()
            # 核对 evidence.normalization 满足 stream_probe_requires_protocol_completion_without_requiring_usage 的预期契约
            if kind == "complete":
                assert evidence.normalization.normalized_quantities.total_tokens == 3
                assert evidence.disposition == ConsumptionDisposition.USAGE_CONFIRMED
            else:
                assert evidence.normalization is None
                assert evidence.disposition == ConsumptionDisposition.POSSIBLY_CONSUMED
                if kind == "missing_usage":
                    assert evidence.error_code == "upstream_usage_incomplete"
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 依据 consumer.done 区分处理路径，保证 test_stream_probe_requires_protocol_completion_and_usage 只执行适用分支
        if not consumer.done():
            # 调用 consumer.cancel 完成 test_stream_probe_requires_protocol_completion_and_usage 此阶段的边界操作
            consumer.cancel()
            # 等待 asyncio.gather 完成 test_stream_probe_requires_protocol_completion_and_usage 此阶段的边界操作
            await asyncio.gather(consumer, return_exceptions=True)
        # 完成 stream.aclose 的资源收尾，避免 test_stream_probe_requires_protocol_completion_and_usage 结束后继续占用该资源
        await stream.aclose()
        # 完成 adapter._client.aclose 的资源收尾，避免 test_stream_probe_requires_protocol_completion_and_usage 结束后…
        await adapter._client.aclose()

    # 核对 wire、Constant.join、received 满足 stream_probe_requires_protocol_completion_without_requiring_usage 的预期契约
    assert b"".join(received) == wire
    # 核对 stream._health.heartbeat.done 满足 stream_probe_requires_protocol_completion_without_requiring_usage 的预期契约
    assert stream._health.heartbeat.done()
    # 核对 private_redis.hget、key 满足 stream_probe_requires_protocol_completion_without_requiring_usage 的预期契约
    assert await private_redis.hget(key, "probe") is None
    # 依据 kind 区分处理路径，保证 test_stream_probe_requires_protocol_completion_and_usage 只执行适用分支
    if kind == "complete":
        # 核对 private_redis.hget、key 满足 stream_probe_requires_protocol_completion_without_requiring_usage 的预期契约
        assert await private_redis.hget(key, "until") == "0"
        # 核对 private_redis.hget、key 满足 stream_probe_requires_protocol_completion_without_requiring_usage 的预期契约
        assert await private_redis.hget(key, "failures") == "0"
        # A recovered account admits concurrent ordinary requests again.
        permits = [await health.acquire(account, provider, policy=POLICY) for _ in range(2)]
        # 核对 all、permit.probe、permits 满足 stream_probe_requires_protocol_completion_without_requiring_usage 的预期契约
        assert all(not permit.probe for permit in permits)
        # 逐轮处理 permits，使 test_stream_probe_requires_protocol_completion_and_usage 按声明的范围推进
        for permit in permits:
            # 等待 permit.finish 完成 test_stream_probe_requires_protocol_completion_and_usage 此阶段的边界操作
            await permit.finish()
    # 依据 kind 区分处理路径，保证 test_stream_probe_requires_protocol_completion_and_usage 只执行适用分支
    elif kind == "transport_after_terminal":
        # 核对 health.available、account、provider、POLICY 满足 stream_probe_requires_protocol_completion_without_requiring_us…
        assert not await health.available(account, provider, policy=POLICY)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 private_redis.hget、key 满足 stream_probe_requires_protocol_completion_without_requiring_usage 的预期契约
        assert await private_redis.hget(key, "until") == "1"
        # 核对 private_redis.hget、key 满足 stream_probe_requires_protocol_completion_without_requiring_usage 的预期契约
        assert await private_redis.hget(key, "failures") == "1"
        # EOF/errors/cancellation release this probe, but never restore full concurrency.
        probe = await health.acquire(account, provider, policy=POLICY)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 核对 probe.probe 满足 stream_probe_requires_protocol_completion_without_requiring_usage 的预期契约
            assert probe.probe
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 stream_probe_requires_protocol_completion_without_requiring_usage 通过
            with pytest.raises(health.AccountCoolingDown):
                # 等待 health.acquire 完成 test_stream_probe_requires_protocol_completion_and_usage 此阶段的边界操作
                await health.acquire(account, provider, policy=POLICY)
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 等待 probe.finish 完成 test_stream_probe_requires_protocol_completion_and_usage 此阶段的边界操作
            await probe.finish()


# 验证 request_errors_and_local_saturation_do_not_damage_account 场景，使用独立测试输入和断言
@pytest.mark.parametrize("status,error_code", [(400, None), (403, None), (404, None), (None, "upstream_pool_busy")])
async def test_request_errors_and_local_saturation_do_not_damage_account(private_redis, status, error_code):
    # 为 request_errors_and_local_saturation_do_not_damage_account 准备 (account, provider) 场景数据
    account, provider = identity()
    # 逐轮处理 range，使 test_request_errors_and_local_saturation_do_not_damage_account 按声明的范围推进
    for _ in range(4):
        # 等待 Await.finish 完成 test_request_errors_and_local_saturation_do_not_damage_account 此阶段的边界操作
        await (await health.acquire(account, provider, policy=POLICY)).finish(status=status, error_code=error_code)
    # 核对 private_redis.exists、health.health_key、account、provider、POLICY 满足 request_errors_and_local_saturation_do_not_d…
    assert not await private_redis.exists(health.health_key(account, provider, policy=POLICY))


# 验证 gateway_skips_cooled_account_in_frozen_candidates 场景，使用独立测试输入和断言
async def test_gateway_skips_cooled_account_in_frozen_candidates(private_redis, monkeypatch):

    # 复用真实实现 test.unit.test_be08_gateway_production_lifecycle，避免在本模块复制其规则
    from test.unit.test_be08_gateway_production_lifecycle import _lifecycle, _Result, _Session

    # 为 gateway_skips_cooled_account_in_frozen_candidates 准备 pairs 场景数据
    pairs = [identity(4), identity(5)]
    # 按此处筛选与映射规则准备 candidates，限定后续处理的数据范围
    candidates = [
        dict(
            provider_account_id=a.id,
            provider_id=p.id,
            provider_model_id=8,
            served_collection_id=10,
            provider_scope_key=p.scope_key,
            account_scope_key=a.scope_key,
            provider_model_name="model",
        )
        for a, p in pairs
    ]
    # 为 gateway_skips_cooled_account_in_frozen_candidates 准备 request 场景数据
    request = SimpleNamespace(
        enterprise_id=7,
        request_id="frozen",
        routing_candidate_snapshot={
            "candidates": candidates,
            "candidate_checksum": hashlib.sha256(
                json.dumps(candidates, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest(),
        },
    )
    # 为 gateway_skips_cooled_account_in_frozen_candidates 准备 model 场景数据
    model = SimpleNamespace(is_active=True, availability_status="available", provider_id=2)
    # 为 gateway_skips_cooled_account_in_frozen_candidates 准备 capability 场景数据
    capability = SimpleNamespace(is_manually_disabled=False, discovery_status="available", remote_model_id="model")
    # 为 gateway_skips_cooled_account_in_frozen_candidates 准备 lifecycle 场景数据
    lifecycle = _lifecycle()
    # 为 gateway_skips_cooled_account_in_frozen_candidates 准备 lifecycle._candidate_rows 场景数据
    lifecycle._candidate_rows = AsyncMock(return_value={(a.id, 8): (p, a, model, capability) for a, p in pairs})
    # 为 gateway_skips_cooled_account_in_frozen_candidates 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        "app.domains.supply.collection_candidates.validate_frozen_collection_candidate", AsyncMock(return_value=True)
    )
    # 为 gateway_skips_cooled_account_in_frozen_candidates 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        "app.domains.supply.collection_candidates.candidate_account_available", AsyncMock(return_value=True)
    )
    # 为 gateway_skips_cooled_account_in_frozen_candidates 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr("app.domains.supply.account_health_policy.load_policy", AsyncMock(return_value=POLICY))
    # 等待 Await.finish 完成 test_gateway_skips_cooled_account_in_frozen_candidates 此阶段的边界操作
    await (await health.acquire(*pairs[0], policy=POLICY)).finish(status=429)
    # 核对 candidates、lifecycle._select_candidate、request、_Session、_Result 满足 gateway_skips_cooled_account_in_frozen_cand…
    assert await lifecycle._select_candidate(_Session([_Result(values=[])]), request, 1) == candidates[1]
    # 核对 candidates、request.routing_candidate_snapshot 满足 gateway_skips_cooled_account_in_frozen_candidates 的预期契约
    assert request.routing_candidate_snapshot["candidates"] == candidates


# 验证 transport_failure_cooldown_keeps_consumption_and_retry_rules 场景，使用独立测试输入和断言
@pytest.mark.parametrize("kind", ["connect", "read", "pool", "server"])
async def test_transport_failure_cooldown_keeps_consumption_and_retry_rules(private_redis, monkeypatch, kind):
    # 定义函数 handler，接收 _request
    def handler(_request):
        # 根据 kind 识别可提前完成的路径，避免继续执行后续步骤
        if kind == "server":
            # 将 httpx.Response 交还调用方，作为 handler 的处理结果
            return httpx.Response(503, json={"error": {"message": "unavailable"}})
        # 终止 handler 此条失败路径，将异常交给调用方决定后续处理
        raise {
            "connect": httpx.ConnectError,
            "read": httpx.ReadTimeout,
            "pool": httpx.PoolTimeout,
        }[kind]("synthetic")

    # 为 transport_failure_cooldown_keeps_consumption_and_retry_rules 准备 adapter 场景数据
    adapter = upstream_with_transport(monkeypatch, handler, health_policy=POLICY)
    # 为 transport_failure_cooldown_keeps_consumption_and_retry_rules 准备 (provider, account, _, _, _) 场景数据
    provider, account, _, _, _ = await adapter._load_binding(command())
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 逐轮处理 range，使 test_transport_failure_cooldown_keeps_consumption_and_retry_rules 按声明的范围推进
        for _ in range(3):
            # 依据 kind 区分处理路径，保证 test_transport_failure_cooldown_keeps_consumption_and_retry_rules 只执行适用分支
            if kind == "server":
                # 保留 result 的实际执行结果，供 transport_failure_cooldown_keeps_consumption_and_retry_rules 核对行为
                result = await adapter.dispatch(command())
                # 核对 result.retryable、result.disposition、ConsumptionDisposition.POSSI… 满足 transport_failure_cooldown_ke…
                assert not result.retryable and result.disposition == ConsumptionDisposition.POSSIBLY_CONSUMED
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 核对此路径按约定抛出异常，避免把无错误返回误判为 transport_failure_cooldown_keeps_consumption_and_retry_rules 通过
                with pytest.raises(UpstreamDispatchError) as failure:
                    # 等待 adapter.dispatch 完成 test_transport_failure_cooldown_keeps_consumption_and_retry_rules 此阶段的边界操作
                    await adapter.dispatch(command())
                # 核对 failure.value.retryable、kind 满足 transport_failure_cooldown_keeps_consumption_and_retry_rules 的预期契约
                assert failure.value.retryable == (kind == "connect")
                # 核对 failure.value.disposition、ConsumptionDisposition.POSSIBLY_CONSUM… 满足 transport_failure_cooldown_ke…
                assert failure.value.disposition == (
                    ConsumptionDisposition.POSSIBLY_CONSUMED
                    if kind == "read"
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else ConsumptionDisposition.CONFIRMED_NO_USAGE
                )
        # 核对 kind、health.available、account、provider、POLICY 满足 transport_failure_cooldown_keeps_consumption_and_retry_ru…
        assert await health.available(account, provider, policy=POLICY) == (kind == "pool")
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 adapter._client.aclose 的资源收尾，避免 test_transport_failure_cooldown_keeps_consumption_and_retry_rules 结束后继续占用该…
        await adapter._client.aclose()


# 验证 long_probe_renews_and_cancelled_network_releases_it 场景，使用独立测试输入和断言
async def test_long_probe_renews_and_cancelled_network_releases_it(private_redis, monkeypatch):
    # 为 long_probe_renews_and_cancelled_network_releases_it 准备 POLICY 场景数据
    POLICY = globals()["POLICY"].model_copy(update={"probe_lease_seconds": 1})
    # 为 long_probe_renews_and_cancelled_network_releases_it 准备 entered 场景数据
    entered = asyncio.Event()

    # 定义异步函数 handler，接收 _request
    async def handler(_request):
        # 调用 entered.set 完成 handler 此阶段的边界操作
        entered.set()
        # 等待 asyncio.Event(…).wait 完成 handler 此阶段的边界操作
        await asyncio.Event().wait()

    # 为 long_probe_renews_and_cancelled_network_releases_it 准备 adapter 场景数据
    adapter = upstream_with_transport(monkeypatch, handler, health_policy=POLICY)
    # 为 long_probe_renews_and_cancelled_network_releases_it 准备 (provider, account, _, _, _) 场景数据
    provider, account, _, _, _ = await adapter._load_binding(command())
    # 等待 Await.finish 完成 test_long_probe_renews_and_cancelled_network_releases_it 此阶段的边界操作
    await (await health.acquire(account, provider, policy=POLICY)).finish(status=429)
    # 等待 expire_cooldown 完成 test_long_probe_renews_and_cancelled_network_releases_it 此阶段的边界操作
    await expire_cooldown(private_redis, account, provider)
    # 为 long_probe_renews_and_cancelled_network_releases_it 准备 task 场景数据
    task = asyncio.create_task(adapter.dispatch(command()))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 asyncio.wait_for 完成 test_long_probe_renews_and_cancelled_network_releases_it 此阶段的边界操作
        await asyncio.wait_for(entered.wait(), 2)
        # 等待 asyncio.sleep 完成 test_long_probe_renews_and_cancelled_network_releases_it 此阶段的边界操作
        await asyncio.sleep(1.1)
        # 核对 health.available、account、provider、POLICY 满足 long_probe_renews_and_cancelled_network_releases_it 的预期契约
        assert not await health.available(account, provider, policy=POLICY)
        # 调用 task.cancel 完成 test_long_probe_renews_and_cancelled_network_releases_it 此阶段的边界操作
        task.cancel()
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 long_probe_renews_and_cancelled_network_releases_it 通过
        with pytest.raises(asyncio.CancelledError):
            # 求值 await task
            await task
        # 核对 private_redis.hget、health.health_key、account、provider、POLICY 满足 long_probe_renews_and_cancelled_network_re…
        assert await private_redis.hget(health.health_key(account, provider, policy=POLICY), "probe") is None
        # 核对 any、t、asyncio.all_tasks、t.get_name、t.done 满足 long_probe_renews_and_cancelled_network_releases_it 的预期契约
        assert not any(t.get_name() == "account-health-probe" and not t.done() for t in asyncio.all_tasks())
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 依据 task.done 区分处理路径，保证 test_long_probe_renews_and_cancelled_network_releases_it 只执行适用分支
        if not task.done():
            # 调用 task.cancel 完成 test_long_probe_renews_and_cancelled_network_releases_it 此阶段的边界操作
            task.cancel()
            # 等待 asyncio.gather 完成 test_long_probe_renews_and_cancelled_network_releases_it 此阶段的边界操作
            await asyncio.gather(task, return_exceptions=True)
        # 完成 adapter._client.aclose 的资源收尾，避免 test_long_probe_renews_and_cancelled_network_releases_it 结束后继续占用该资源
        await adapter._client.aclose()
