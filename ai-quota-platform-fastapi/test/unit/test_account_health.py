"""Policy boundaries for optional account cooldown; no deployment dependencies."""

# 装配 asyncio 依赖，使 test_account_health 使用标准接口完成其职责
import asyncio

# 装配 UTC, datetime 依赖，使 test_account_health 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 SimpleNamespace 依赖，使 test_account_health 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_account_health 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_account_health 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import account_health as health

# 复用真实实现 app.domains.supply.account_health_policy，避免在本模块复制其规则
from app.domains.supply.account_health_policy import HealthPolicy, initial_settings, runtime_policy


# 为 account_health 准备 POLICY 场景数据
POLICY = HealthPolicy(version=1, **initial_settings().model_dump())


# 验证 missing_or_invalid_policy_never_uses_suggested_defaults 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "config", [None, {}, {"unrelated": True}, {"account_health": None}, {"account_health": {"version": 1}}]
)
async def test_missing_or_invalid_policy_never_uses_suggested_defaults(config, monkeypatch):
    # 为 missing_or_invalid_policy_never_uses_suggested_defaults 准备 policy 场景数据
    policy = runtime_policy(config)
    # 核对 policy 满足 missing_or_invalid_policy_never_uses_suggested_defaults 的预期契约
    assert policy is None
    # 为 missing_or_invalid_policy_never_uses_suggested_defaults 准备 getter 场景数据
    getter = AsyncMock(side_effect=AssertionError("must not connect"))
    # 为 missing_or_invalid_policy_never_uses_suggested_defaults 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(health, "get_redis", getter)
    # 核对 health.available、policy 满足 missing_or_invalid_policy_never_uses_suggested_defaults 的预期契约
    assert await health.available(None, None, policy)
    # 等待 Await.finish 完成 test_missing_or_invalid_policy_never_uses_suggested_defaults 此阶段的边界操作
    await (await health.acquire(None, None, policy)).finish(status=429)
    # 核对 missing_or_invalid_policy_never_uses_suggested_defaults 的调用或失败契约，防止仅返回成功而漏验副作用
    getter.assert_not_awaited()


# 验证 retry_after_uses_saved_fallback_and_limit 场景，使用独立测试输入和断言
def test_retry_after_uses_saved_fallback_and_limit():
    # 为 retry_after_uses_saved_fallback_and_limit 准备 policy 场景数据
    policy = POLICY.model_copy(update={"rate_limit_seconds": 12, "max_cooldown_seconds": 45})
    # 核对 health.retry_after_seconds、policy 满足 retry_after_uses_saved_fallback_and_limit 的预期契约
    assert health.retry_after_seconds({}, policy) == 12
    # 核对 health.retry_after_seconds、policy 满足 retry_after_uses_saved_fallback_and_limit 的预期契约
    assert health.retry_after_seconds({"Retry-After": "invalid"}, policy) == 12
    # 核对 health.retry_after_seconds、policy 满足 retry_after_uses_saved_fallback_and_limit 的预期契约
    assert health.retry_after_seconds({"Retry-After": "3600"}, policy) == 45


# 验证 retry_after 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "value,expected",
    [
        ("7", 7),
        ("0", 1),
        ("-1", 1),
        ("nan", 60),
        ("inf", 60),
        ("nonsense", 60),
        ("999999999", 86400),
        ("Fri, 23 Oct 2026 00:01:00 GMT", 60),
    ],
)
def test_retry_after(value, expected):
    # 核对 expected、health.retry_after_seconds、value、POLICY、datetime 满足 retry_after 的预期契约
    assert (
        health.retry_after_seconds({"Retry-After": value}, now=datetime(2026, 10, 23, tzinfo=UTC), policy=POLICY)
        == expected
    )


# 定义函数 identity，封装此处处理步骤
def identity():
    # 将 SimpleNamespace 交还调用方，作为 identity 的处理结果
    return (SimpleNamespace(id=4, enterprise_id=7), SimpleNamespace(id=2, api_base_url="https://example.test"))


# 验证 optional_redis_failure_and_timeout_preserve_availability 场景，使用独立测试输入和断言
async def test_optional_redis_failure_and_timeout_preserve_availability(monkeypatch):
    # 为 optional_redis_failure_and_timeout_preserve_availability 准备 POLICY 场景数据
    POLICY = globals()["POLICY"].model_copy(update={"redis_timeout_ms": 10})
    # 为 optional_redis_failure_and_timeout_preserve_availability 准备 (account, provider) 场景数据
    account, provider = identity()
    # 为 optional_redis_failure_and_timeout_preserve_availability 准备 redis 场景数据
    redis = SimpleNamespace(eval=AsyncMock(side_effect=RuntimeError("secret connection string")))
    # 为 optional_redis_failure_and_timeout_preserve_availability 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(health, "get_redis", AsyncMock(return_value=redis))
    # 核对 health.available、account、provider、POLICY 满足 optional_redis_failure_and_timeout_preserve_availability 的预期契约
    assert await health.available(account, provider, policy=POLICY)
    # 为 optional_redis_failure_and_timeout_preserve_availability 准备 permit 场景数据
    permit = await health.acquire(account, provider, policy=POLICY)
    # 等待 permit.finish 完成 test_optional_redis_failure_and_timeout_preserve_availability 此阶段的边界操作
    await permit.finish(status=429)
    # 核对 permit.key 满足 optional_redis_failure_and_timeout_preserve_availability 的预期契约
    assert permit.key == ""

    # 定义异步函数 stalled，封装此处处理步骤
    async def stalled():
        # 等待 asyncio.Event(…).wait 完成 stalled 此阶段的边界操作
        await asyncio.Event().wait()

    # 为 optional_redis_failure_and_timeout_preserve_availability 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(health, "get_redis", stalled)
    # 核对 health.available、account、provider、POLICY 满足 optional_redis_failure_and_timeout_preserve_availability 的预期契约
    assert await health.available(account, provider, policy=POLICY)
    # 为 optional_redis_failure_and_timeout_preserve_availability 准备 task 场景数据
    task = asyncio.create_task(health.acquire(account, provider, policy=POLICY))
    # 等待 asyncio.sleep 完成 test_optional_redis_failure_and_timeout_preserve_availability 此阶段的边界操作
    await asyncio.sleep(0)
    # 调用 task.cancel 完成 test_optional_redis_failure_and_timeout_preserve_availability 此阶段的边界操作
    task.cancel()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 optional_redis_failure_and_timeout_preserve_availability 通过
    with pytest.raises(asyncio.CancelledError):
        # 求值 await task
        await task


# 验证 disabled_does_not_access_redis_or_require_identity 场景，使用独立测试输入和断言
async def test_disabled_does_not_access_redis_or_require_identity(monkeypatch):
    # 为 disabled_does_not_access_redis_or_require_identity 准备 policy 场景数据
    policy = POLICY.model_copy(update={"enabled": False})
    # 为 disabled_does_not_access_redis_or_require_identity 准备 getter 场景数据
    getter = AsyncMock(side_effect=AssertionError("must not connect"))
    # 为 disabled_does_not_access_redis_or_require_identity 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(health, "get_redis", getter)
    # 核对 health.available、policy 满足 disabled_does_not_access_redis_or_require_identity 的预期契约
    assert await health.available(None, None, policy=policy)
    # 等待 Await.finish 完成 test_disabled_does_not_access_redis_or_require_identity 此阶段的边界操作
    await (await health.acquire(None, None, policy=policy)).finish(status=429)
    # 核对 disabled_does_not_access_redis_or_require_identity 的调用或失败契约，防止仅返回成功而漏验副作用
    getter.assert_not_awaited()


# 验证 cooldown_race_returns_503_without_network_or_charge 场景，使用独立测试输入和断言
@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("protocol", ["openai_chat", "openai_responses", "anthropic_messages"])
async def test_cooldown_race_returns_503_without_network_or_charge(monkeypatch, stream, protocol):

    # 复用真实实现 test.unit.test_gateway_transport_failures，避免在本模块复制其规则
    from test.unit.test_gateway_transport_failures import _assert_no_usage_released, _invoke_api

    # Model a cooldown appearing after the candidate snapshot; use the real API/state machine/transport gate.
    monkeypatch.setattr(health, "acquire", AsyncMock(side_effect=health.AccountCoolingDown))

    # 定义函数 unexpected，接收 _request
    def unexpected(_request):
        # 终止 unexpected 此条失败路径，将异常交给调用方决定后续处理
        raise AssertionError("a cooled account must not receive HTTP traffic")

    # 保留 (response, lifecycle, limiter) 的实际执行结果，供 cooldown_race_returns_503_without_network_or_charge 核对行为
    response, lifecycle, limiter = await _invoke_api(
        monkeypatch,
        unexpected,
        protocol=protocol,
        stream=stream,
        max_attempts=1,
    )
    # 核对 response.status_code 满足 cooldown_race_returns_503_without_network_or_charge 的预期契约
    assert response.status_code == 503
    # 核对 response.headers 满足 cooldown_race_returns_503_without_network_or_charge 的预期契约
    assert response.headers["retry-after"] == "1"
    # 核对 response.json 满足 cooldown_race_returns_503_without_network_or_charge 的预期契约
    assert response.json()["error"]["code"] == "account_cooling_down"
    # 调用 _assert_no_usage_released 完成 test_cooldown_race_returns_503_without_network_or_charge 此阶段的边界操作
    _assert_no_usage_released(lifecycle, attempts=1)
    # 核对 cooldown_race_returns_503_without_network_or_charge 的调用或失败契约，防止仅返回成功而漏验副作用
    limiter.release.assert_awaited_once()
