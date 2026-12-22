"""Validate the authentication guard's production Lua against an owned, isolated Redis process."""

# Real concurrent clients expose atomicity and expiry bugs that a mocked eval cannot detect.
import asyncio

# 装配 AsyncIterator 依赖，使 test_auth_throttle_redis 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 AsyncMock 依赖，使 test_auth_throttle_redis 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 uuid 依赖，使 test_auth_throttle_redis 使用标准接口完成其职责
import uuid

# 装配 pytest 依赖，使 test_auth_throttle_redis 使用标准接口完成其职责
import pytest

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
import redis.asyncio as redis_async

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import auth_throttle as guard

# 复用真实实现 test.support.redis_server，避免在本模块复制其规则
from test.support.redis_server import owned_redis


@pytest.fixture
async def private_redis(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[redis_async.Redis]:
    """Use only a password-protected child Redis and a fresh key namespace for each test."""
    # Keep unrelated thresholds permissive; individual tests select the detection dimension under examination.
    for name, value in {
        "AUTH_FAILURE_IP_LIMIT": 100,
        "AUTH_FAILURE_IP_ACCOUNT_LIMIT": 100,
        "AUTH_FAILURE_NETWORK_LIMIT": 1000,
        "AUTH_FAILURE_NETWORK_ACCOUNT_LIMIT": 1000,
        "AUTH_FAILURE_ACCOUNT_LIMIT": 100,
        "AUTH_COOLDOWN_BASE_SECONDS": 60,
        "AUTH_COOLDOWN_MAX_SECONDS": 1800,
    }.items():
        # 为 private_redis 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(guard.settings, name, value)
    # Random test-only HMAC material separates histories without clearing unrelated Redis keys.
    monkeypatch.setattr(guard.settings, "JWT_SECRET_KEY", uuid.uuid4().hex)
    # 把资源使用限定在 owned_redis() 内，退出时交还上下文管理器收尾
    with owned_redis() as server:
        # 把资源使用限定在 redis_async.Redis(host='127.0.0.1', port=server.p… 内，退出时交还上下文管理器收尾
        async with redis_async.Redis(
            host="127.0.0.1", port=server.port, password=server.password, decode_responses=True
        ) as client:
            # Keep the production serialization and Lua path active instead of emulating Redis commands.
            monkeypatch.setattr(guard, "get_redis", AsyncMock(return_value=client))
            # 向调用方逐项交付 client
            yield client


async def test_concurrent_clients_share_one_distinct_target_budget(
    private_redis: redis_async.Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Concurrent workers cannot each admit their own fresh cross-account allowance."""
    # Twenty different accounts exceed the fourth distinct failed target even with concurrent eval calls.
    monkeypatch.setattr(guard.settings, "AUTH_FAILURE_IP_ACCOUNT_LIMIT", 4)
    # 保留 results 的实际执行结果，供 concurrent_clients_share_one_distinct_target_budget 核对行为
    results = await asyncio.gather(*(guard.record_failure("198.51.100.1", f"user:{number}") for number in range(20)))
    # 核对 results.count 满足 concurrent_clients_share_one_distinct_target_budget 的预期契约
    assert results.count(0) == 3 and results.count(60) == 17
    # 为 concurrent_clients_share_one_distinct_target_budget 准备 (actors, _) 场景数据
    actors, _ = guard._actors("198.51.100.1", "user:next")
    # 为 concurrent_clients_share_one_distinct_target_budget 准备 source 场景数据
    source = actors[0].key
    # 核对 private_redis.zcard、source 满足 concurrent_clients_share_one_distinct_target_budget 的预期契约
    assert await private_redis.zcard(source + ":count") == 4
    # 核对 private_redis.zcard、source 满足 concurrent_clients_share_one_distinct_target_budget 的预期契约
    assert await private_redis.zcard(source + ":targets") == 4
    # 核对 private_redis.get、source 满足 concurrent_clients_share_one_distinct_target_budget 的预期契约
    assert await private_redis.get(source + ":strikes") == "1"
    # A separate connection sees the same decision; blocked checks neither record a failure nor renew its TTL.
    async with redis_async.Redis(connection_pool=private_redis.connection_pool) as another_client:
        # 为 concurrent_clients_share_one_distinct_target_budget 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(guard, "get_redis", AsyncMock(return_value=another_client))
        # 为 concurrent_clients_share_one_distinct_target_budget 准备 previous_ttl 场景数据
        previous_ttl = await private_redis.pttl(source + ":cooldown")
        # 核对 guard.check_attempt 满足 concurrent_clients_share_one_distinct_target_budget 的预期契约
        assert await guard.check_attempt("198.51.100.1", "user:next") == 60
        # 核对 previous_ttl、private_redis.pttl、source 满足 concurrent_clients_share_one_distinct_target_budget 的预期契约
        assert 0 < await private_redis.pttl(source + ":cooldown") <= previous_ttl
        # 核对 private_redis.zcard、source 满足 concurrent_clients_share_one_distinct_target_budget 的预期契约
        assert await private_redis.zcard(source + ":count") == 4
    # 核对 guard._states 满足 concurrent_clients_share_one_distinct_target_budget 的预期契约
    assert not guard._states


@pytest.mark.parametrize("prefix", ["198.51.100.", "2001:db8::"])
async def test_network_rotation_and_unrelated_network_isolation(
    private_redis: redis_async.Redis, monkeypatch: pytest.MonkeyPatch, prefix: str
) -> None:
    """Real Lua correlates adjacent source addresses without blocking unrelated networks."""
    # Neither individual source nor individual account reaches a limit in this scenario.
    monkeypatch.setattr(guard.settings, "AUTH_FAILURE_NETWORK_ACCOUNT_LIMIT", 2)
    # 核对 guard.record_failure、prefix 满足 network_rotation_and_unrelated_network_isolation 的预期契约
    assert await guard.record_failure(prefix + "1", "user:1") == 0
    # 核对 guard.record_failure、prefix 满足 network_rotation_and_unrelated_network_isolation 的预期契约
    assert await guard.record_failure(prefix + "2", "user:2") == 60
    # 核对 guard.check_attempt、prefix 满足 network_rotation_and_unrelated_network_isolation 的预期契约
    assert await guard.check_attempt(prefix + "3", "user:3") == 60
    # 核对 guard.check_attempt 满足 network_rotation_and_unrelated_network_isolation 的预期契约
    assert await guard.check_attempt("192.0.2.1", "user:3") == 0
    # 核对 guard._states 满足 network_rotation_and_unrelated_network_isolation 的预期契约
    assert not guard._states


async def test_server_time_prunes_old_samples_without_losing_recent_history(
    private_redis: redis_async.Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lua keeps a true rolling window and retains the recent side of an expired first observation."""
    # Seed realistic event ages using the same server clock, avoiding hour-long sleeps or a mocked Lua interpreter.
    monkeypatch.setattr(guard.settings, "AUTH_FAILURE_IP_LIMIT", 3)
    # 为 server_time_prunes_old_samples_without_losing_recent_history 准备 (actors, _) 场景数据
    actors, _ = guard._actors("198.51.100.1", "user:1")
    # 为 server_time_prunes_old_samples_without_losing_recent_history 准备 source 场景数据
    source = actors[0].key
    # 为 server_time_prunes_old_samples_without_losing_recent_history 准备 (seconds, micros) 场景数据
    seconds, micros = await private_redis.time()
    # 为 server_time_prunes_old_samples_without_losing_recent_history 准备 now 场景数据
    now = seconds * 1000 + micros / 1000
    # 等待 private_redis.zadd 完成 test_server_time_prunes_old_samples_without_losing_recent_history 此阶段的边界操作
    await private_redis.zadd(source + ":count", {"expired": now - 3601000, "recent": now - 30000})
    # 核对 guard.record_failure 满足 server_time_prunes_old_samples_without_losing_recent_history 的预期契约
    assert await guard.record_failure("198.51.100.1", "user:1") == 0
    # 核对 private_redis.zcard、source 满足 server_time_prunes_old_samples_without_losing_recent_history 的预期契约
    assert await private_redis.zcard(source + ":count") == 2
    # 核对 private_redis.zscore、source 满足 server_time_prunes_old_samples_without_losing_recent_history 的预期契约
    assert await private_redis.zscore(source + ":count", "expired") is None
    # 核对 guard.record_failure 满足 server_time_prunes_old_samples_without_losing_recent_history 的预期契约
    assert await guard.record_failure("198.51.100.1", "user:1") == 60
    # 核对 private_redis.ttl、source 满足 server_time_prunes_old_samples_without_losing_recent_history 的预期契约
    assert 0 < await private_redis.ttl(source + ":count") <= 3600
    # 核对 guard._states 满足 server_time_prunes_old_samples_without_losing_recent_history 的预期契约
    assert not guard._states


async def test_daily_account_history_spans_sources_and_expired_hourly_events(
    private_redis: redis_async.Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The daily account budget catches failures whose separate source windows would already have expired."""
    # Preserve six- and twelve-hour observations but discard the event older than one day.
    monkeypatch.setattr(guard.settings, "AUTH_FAILURE_ACCOUNT_LIMIT", 3)
    # 为 daily_account_history_spans_sources_and_expired_hourly_events 准备 (actors, _) 场景数据
    actors, _ = guard._actors("198.51.100.1", "user:1")
    # 为 daily_account_history_spans_sources_and_expired_hourly_events 准备 account 场景数据
    account = actors[-1].key
    # 为 daily_account_history_spans_sources_and_expired_hourly_events 准备 (seconds, micros) 场景数据
    seconds, micros = await private_redis.time()
    # 为 daily_account_history_spans_sources_and_expired_hourly_events 准备 now 场景数据
    now = seconds * 1000 + micros / 1000
    # 等待 private_redis.zadd 完成 test_daily_account_history_spans_sources_and_expired_hourly_events 此阶段的边界操作
    await private_redis.zadd(
        account + ":count", {"expired": now - 86401000, "six-hours": now - 21600000, "twelve-hours": now - 43200000}
    )
    # 核对 guard.record_failure 满足 daily_account_history_spans_sources_and_expired_hourly_events 的预期契约
    assert await guard.record_failure("203.0.113.1", "user:1") == 60
    # 核对 guard.check_attempt 满足 daily_account_history_spans_sources_and_expired_hourly_events 的预期契约
    assert await guard.check_attempt("192.0.2.1", "user:1") == 60
    # 核对 guard.check_attempt 满足 daily_account_history_spans_sources_and_expired_hourly_events 的预期契约
    assert await guard.check_attempt("192.0.2.1", "user:2") == 0
    # 核对 private_redis.zcard、account 满足 daily_account_history_spans_sources_and_expired_hourly_events 的预期契约
    assert await private_redis.zcard(account + ":count") == 3
    # 核对 private_redis.ttl、account 满足 daily_account_history_spans_sources_and_expired_hourly_events 的预期契约
    assert 0 < await private_redis.ttl(account + ":count") <= 86400
    # 核对 guard._states 满足 daily_account_history_spans_sources_and_expired_hourly_events 的预期契约
    assert not guard._states


async def test_cooldown_expiry_escalation_cap_and_bounded_samples(
    private_redis: redis_async.Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Redis expiry admits a new attempt while continued failures double and cap the retry delay."""
    # Shorten only test delays; the production escalation and server-managed expiry remain active.
    monkeypatch.setattr(guard.settings, "AUTH_FAILURE_ACCOUNT_LIMIT", 1)
    # 为 cooldown_expiry_escalation_cap_and_bounded_samples 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(guard.settings, "AUTH_COOLDOWN_BASE_SECONDS", 1)
    # 为 cooldown_expiry_escalation_cap_and_bounded_samples 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(guard.settings, "AUTH_COOLDOWN_MAX_SECONDS", 4)
    # 为 cooldown_expiry_escalation_cap_and_bounded_samples 准备 (actors, _) 场景数据
    actors, _ = guard._actors("198.51.100.1", "user:1")
    # 为 cooldown_expiry_escalation_cap_and_bounded_samples 准备 account 场景数据
    account = actors[-1].key
    # 核对 guard.record_failure 满足 cooldown_expiry_escalation_cap_and_bounded_samples 的预期契约
    assert await guard.record_failure("198.51.100.1", "user:1") == 1
    # 等待 asyncio.sleep 完成 test_cooldown_expiry_escalation_cap_and_bounded_samples 此阶段的边界操作
    await asyncio.sleep(1.05)
    # 核对 guard.check_attempt 满足 cooldown_expiry_escalation_cap_and_bounded_samples 的预期契约
    assert await guard.check_attempt("198.51.100.1", "user:1") == 0
    # 核对 guard.record_failure 满足 cooldown_expiry_escalation_cap_and_bounded_samples 的预期契约
    assert await guard.record_failure("198.51.100.1", "user:1") == 2
    # 逐轮处理 此处限定的输入，使 test_cooldown_expiry_escalation_cap_and_bounded_samples 按声明的范围推进
    for expected in (4, 4):
        # Only this owned test's cooldown is removed to simulate later expiry without waiting for the full delay.
        await private_redis.delete(account + ":cooldown")
        # 核对 expected、guard.record_failure 满足 cooldown_expiry_escalation_cap_and_bounded_samples 的预期契约
        assert await guard.record_failure("198.51.100.1", "user:1") == expected
    # 核对 private_redis.get、account 满足 cooldown_expiry_escalation_cap_and_bounded_samples 的预期契约
    assert await private_redis.get(account + ":strikes") == "4"
    # 核对 private_redis.zcard、account 满足 cooldown_expiry_escalation_cap_and_bounded_samples 的预期契约
    assert await private_redis.zcard(account + ":count") == 1
    # 核对 private_redis.ttl、account 满足 cooldown_expiry_escalation_cap_and_bounded_samples 的预期契约
    assert 0 < await private_redis.ttl(account + ":strikes") <= 86400
    # 核对 guard._states 满足 cooldown_expiry_escalation_cap_and_bounded_samples 的预期契约
    assert not guard._states
