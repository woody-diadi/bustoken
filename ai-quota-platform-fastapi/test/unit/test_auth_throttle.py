"""Exercise cross-account detection, long histories, retry escalation and storage failure boundaries."""

# Controlled clocks and private state make long-window tests deterministic without contacting deployment Redis.
import json

# 装配 SimpleNamespace 依赖，使 test_auth_throttle 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_auth_throttle 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import HTTPException

# 装配 pytest 依赖，使 test_auth_throttle 使用标准接口完成其职责
import pytest

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
from redis.exceptions import ConnectionError as RedisConnectionError

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import auth_throttle as guard

# 复用真实实现 app.i18n，避免在本模块复制其规则
from app.i18n import get_message


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Keep unrelated dimensions permissive while individual tests select one detection trigger."""
    # Replace only this module's clock; JWT and persisted UTC timestamps retain their normal behavior.
    current = [100.0]
    # 为 clock 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(guard, "time", SimpleNamespace(monotonic=lambda: current[0]))
    # Short test cooldowns exercise the real doubling/capping algorithm without long sleeps.
    for name, value in {
        "AUTH_FAILURE_IP_LIMIT": 100,
        "AUTH_FAILURE_IP_ACCOUNT_LIMIT": 100,
        "AUTH_FAILURE_NETWORK_LIMIT": 1000,
        "AUTH_FAILURE_NETWORK_ACCOUNT_LIMIT": 1000,
        "AUTH_FAILURE_ACCOUNT_LIMIT": 100,
        "AUTH_COOLDOWN_BASE_SECONDS": 1,
        "AUTH_COOLDOWN_MAX_SECONDS": 4,
    }.items():
        # 为 clock 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(guard.settings, name, value)
    # 将 current 交还调用方，作为 clock 的处理结果
    return current


async def test_one_source_rotating_accounts_is_cooled_down(clock: list[float], monkeypatch: pytest.MonkeyPatch) -> None:
    """Distinct failed targets trigger protection even though each account has only one error."""
    # A two-target threshold isolates the association rule from raw volume and per-account lockouts.
    monkeypatch.setattr(guard.settings, "AUTH_FAILURE_IP_ACCOUNT_LIMIT", 2)
    # 核对 guard.record_failure 满足 one_source_rotating_accounts_is_cooled_down 的预期契约
    assert await guard.record_failure("198.51.100.1", "user:1") == 0
    # 核对 guard.record_failure 满足 one_source_rotating_accounts_is_cooled_down 的预期契约
    assert await guard.record_failure("198.51.100.1", "user:2") == 1
    # 核对 guard.check_attempt 满足 one_source_rotating_accounts_is_cooled_down 的预期契约
    assert await guard.check_attempt("198.51.100.1", "user:3") == 1
    # An unrelated source and account are unaffected, avoiding a site-wide unauthenticated lockout.
    assert await guard.check_attempt("203.0.113.1", "user:3") == 0
    # 核对 all、key、guard._states 满足 one_source_rotating_accounts_is_cooled_down 的预期契约
    assert all("198.51.100.1" not in key and "user:" not in key for key in guard._states)


@pytest.mark.parametrize(
    "sources",
    [
        ["198.51.100.1", "198.51.100.2", "198.51.100.3"],
        ["2001:db8::1", "2001:db8::2", "2001:db8::3"],
    ],
)
async def test_adjacent_sources_share_network_detection(
    clock: list[float], monkeypatch: pytest.MonkeyPatch, sources: list[str]
) -> None:
    """Proxy rotation inside a network cannot bypass distinct-account failure association."""
    # Keep each source and account below its own threshold so only the network can block this pattern.
    monkeypatch.setattr(guard.settings, "AUTH_FAILURE_NETWORK_ACCOUNT_LIMIT", 2)
    # 核对 guard.record_failure、sources 满足 adjacent_sources_share_network_detection 的预期契约
    assert await guard.record_failure(sources[0], "user:1") == 0
    # 核对 guard.record_failure、sources 满足 adjacent_sources_share_network_detection 的预期契约
    assert await guard.record_failure(sources[1], "user:2") == 1
    # 核对 guard.check_attempt、sources 满足 adjacent_sources_share_network_detection 的预期契约
    assert await guard.check_attempt(sources[2], "user:3") == 1


async def test_mapped_ipv4_uses_the_same_source_budget(clock: list[float], monkeypatch: pytest.MonkeyPatch) -> None:
    """Alternative textual IP encodings do not create another source allowance."""
    # Two invalid credentials through equivalent address forms must count against one exact-source limit.
    monkeypatch.setattr(guard.settings, "AUTH_FAILURE_IP_LIMIT", 2)
    # 核对 guard.record_failure 满足 mapped_ipv4_uses_the_same_source_budget 的预期契约
    assert await guard.record_failure("198.51.100.1", "user:1") == 0
    # 核对 guard.record_failure 满足 mapped_ipv4_uses_the_same_source_budget 的预期契约
    assert await guard.record_failure("::ffff:198.51.100.1", "user:1") == 1
    # 核对 guard.check_attempt 满足 mapped_ipv4_uses_the_same_source_budget 的预期契约
    assert await guard.check_attempt("198.51.100.1", "user:2") == 1


async def test_daily_account_history_spans_sources_and_hours(
    clock: list[float], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Low-rate guesses remain associated with the account beyond source observation windows."""
    # Separate networks and six-hour gaps ensure neither IP nor network failure volume can cause this block.
    monkeypatch.setattr(guard.settings, "AUTH_FAILURE_ACCOUNT_LIMIT", 3)
    # 逐轮处理 range，使 test_daily_account_history_spans_sources_and_hours 按声明的范围推进
    for number in range(3):
        # 推进 clock[0] 的累计状态，让后续判定包含本轮处理结果
        clock[0] += 21600
        # 核对 guard.record_failure、number 满足 daily_account_history_spans_sources_and_hours 的预期契约
        assert await guard.record_failure(f"198.51.{number}.1", "user:1") == (1 if number == 2 else 0)
    # 核对 guard.check_attempt 满足 daily_account_history_spans_sources_and_hours 的预期契约
    assert await guard.check_attempt("192.0.2.1", "user:1") == 1
    # 核对 guard.check_attempt 满足 daily_account_history_spans_sources_and_hours 的预期契约
    assert await guard.check_attempt("192.0.2.1", "user:2") == 0


async def test_repeated_failures_double_cooldown_without_extending_blocked_requests(
    clock: list[float], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The retry delay escalates only after expiry and respects both its cap and daily retention."""
    # Every actual failure breaches this test threshold; blocked retries must not count as new failures.
    monkeypatch.setattr(guard.settings, "AUTH_FAILURE_ACCOUNT_LIMIT", 1)
    # 核对 guard.record_failure 满足 repeated_failures_double_cooldown_without_extending_blocked_requests 的预期契约
    assert await guard.record_failure("198.51.100.1", "user:1") == 1
    # 推进 clock[0] 的累计状态，让后续判定包含本轮处理结果
    clock[0] += 0.5
    # 核对 guard.record_failure 满足 repeated_failures_double_cooldown_without_extending_blocked_requests 的预期契约
    assert await guard.record_failure("198.51.100.1", "user:1") == 1
    # 核对 max、state.strikes、guard._states.values 满足 repeated_failures_double_cooldown_without_extending_blocked_requests…
    assert max(state.strikes for state in guard._states.values()) == 1
    # 推进 clock[0] 的累计状态，让后续判定包含本轮处理结果
    clock[0] += 0.51
    # 核对 guard.record_failure 满足 repeated_failures_double_cooldown_without_extending_blocked_requests 的预期契约
    assert await guard.record_failure("198.51.100.1", "user:1") == 2
    # 推进 clock[0] 的累计状态，让后续判定包含本轮处理结果
    clock[0] += 2.01
    # 核对 guard.record_failure 满足 repeated_failures_double_cooldown_without_extending_blocked_requests 的预期契约
    assert await guard.record_failure("198.51.100.1", "user:1") == 4
    # 推进 clock[0] 的累计状态，让后续判定包含本轮处理结果
    clock[0] += 4.01
    # 核对 guard.record_failure 满足 repeated_failures_double_cooldown_without_extending_blocked_requests 的预期契约
    assert await guard.record_failure("198.51.100.1", "user:1") == 4
    # Escalation is temporary, rather than an irreversible account freeze caused by anonymous traffic.
    clock[0] += 86401
    # 核对 guard.record_failure 满足 repeated_failures_double_cooldown_without_extending_blocked_requests 的预期契约
    assert await guard.record_failure("198.51.100.1", "user:1") == 1


async def test_hourly_volume_resets_but_repeat_attack_retains_its_level(
    clock: list[float], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Old rolling observations expire while escalation persists across attacks during the same day."""
    # A later pair of failures should trigger the second cooldown, rather than retain a full old window.
    monkeypatch.setattr(guard.settings, "AUTH_FAILURE_IP_LIMIT", 2)
    # 核对 guard.record_failure 满足 hourly_volume_resets_but_repeat_attack_retains_its_level 的预期契约
    assert await guard.record_failure("198.51.100.1", "user:1") == 0
    # 核对 guard.record_failure 满足 hourly_volume_resets_but_repeat_attack_retains_its_level 的预期契约
    assert await guard.record_failure("198.51.100.1", "user:1") == 1
    # 推进 clock[0] 的累计状态，让后续判定包含本轮处理结果
    clock[0] += 3601
    # 核对 guard.record_failure 满足 hourly_volume_resets_but_repeat_attack_retains_its_level 的预期契约
    assert await guard.record_failure("198.51.100.1", "user:1") == 0
    # 核对 guard.record_failure 满足 hourly_volume_resets_but_repeat_attack_retains_its_level 的预期契约
    assert await guard.record_failure("198.51.100.1", "user:1") == 2


async def test_window_boundary_does_not_discard_recent_failures(
    clock: list[float], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Recent failures on both sides of the first event's expiry still belong to one rolling window."""
    # A fixed counter would drop the second event when the first event expires and miss this repeated burst.
    monkeypatch.setattr(guard.settings, "AUTH_FAILURE_IP_LIMIT", 3)
    # 核对 guard.record_failure 满足 window_boundary_does_not_discard_recent_failures 的预期契约
    assert await guard.record_failure("198.51.100.1", "user:1") == 0
    # 推进 clock[0] 的累计状态，让后续判定包含本轮处理结果
    clock[0] += 3599
    # 核对 guard.record_failure 满足 window_boundary_does_not_discard_recent_failures 的预期契约
    assert await guard.record_failure("198.51.100.1", "user:1") == 0
    # 推进 clock[0] 的累计状态，让后续判定包含本轮处理结果
    clock[0] += 2
    # 核对 guard.record_failure 满足 window_boundary_does_not_discard_recent_failures 的预期契约
    assert await guard.record_failure("198.51.100.1", "user:1") == 0
    # 推进 clock[0] 的累计状态，让后续判定包含本轮处理结果
    clock[0] += 1
    # 核对 guard.record_failure 满足 window_boundary_does_not_discard_recent_failures 的预期契约
    assert await guard.record_failure("198.51.100.1", "user:1") == 1


async def test_invented_names_do_not_allocate_daily_account_state(clock: list[float]) -> None:
    """Random nonexistent usernames remain bounded by shared hourly source state."""
    # Only real database identities get a daily account bucket; source association still observes invented names.
    for number in range(20):
        # 核对 guard.record_failure、number 满足 invented_names_do_not_allocate_daily_account_state 的预期契约
        assert await guard.record_failure("198.51.100.1", f"unknown:invented-{number}") == 0
    # 核对 len、guard._states 满足 invented_names_do_not_allocate_daily_account_state 的预期契约
    assert len(guard._states) == 2


async def test_service_outage_retains_local_protection(clock: list[float], monkeypatch: pytest.MonkeyPatch) -> None:
    """A Redis service failure must not turn longer authentication limits into unconditional acceptance."""
    # Network errors follow the existing reconnect policy, using the same source and account identities locally.
    client = SimpleNamespace(eval=AsyncMock(side_effect=RedisConnectionError("unavailable")))
    # 为 service_outage_retains_local_protection 准备 reset 场景数据
    reset = AsyncMock()
    # 为 service_outage_retains_local_protection 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(guard, "get_redis", AsyncMock(return_value=client))
    # 为 service_outage_retains_local_protection 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(guard, "reset_redis", reset)
    # 为 service_outage_retains_local_protection 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(guard.settings, "AUTH_FAILURE_ACCOUNT_LIMIT", 1)
    # 核对 guard.record_failure 满足 service_outage_retains_local_protection 的预期契约
    assert await guard.record_failure("198.51.100.1", "user:1") == 1
    # 核对 guard.check_attempt 满足 service_outage_retains_local_protection 的预期契约
    assert await guard.check_attempt("198.51.100.1", "user:1") == 1
    # 核对 reset.await_count 满足 service_outage_retains_local_protection 的预期契约
    assert reset.await_count == 2


async def test_pool_saturation_does_not_create_local_allowance(
    clock: list[float], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A healthy but busy shared pool returns retryable 503 instead of opening an independent budget."""
    # Match the redis-py pool exhaustion contract, including its chained timeout cause.
    failure = RedisConnectionError("No connection available.")
    # 为 pool_saturation_does_not_create_local_allowance 准备 failure.__cause__ 场景数据
    failure.__cause__ = TimeoutError()
    # 为 pool_saturation_does_not_create_local_allowance 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        guard, "get_redis", AsyncMock(return_value=SimpleNamespace(eval=AsyncMock(side_effect=failure)))
    )
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 pool_saturation_does_not_create_local_allowance 通过
    with pytest.raises(HTTPException) as caught:
        # 等待 guard.record_failure 完成 test_pool_saturation_does_not_create_local_allowance 此阶段的边界操作
        await guard.record_failure("198.51.100.1", "user:1")
    # 核对 caught.value.status_code、guard._states 满足 pool_saturation_does_not_create_local_allowance 的预期契约
    assert caught.value.status_code == 503 and not guard._states


@pytest.mark.parametrize("language", ["zh-CN", "en"])
def test_cooldown_has_translated_retry_details(language: str) -> None:
    """Clients receive one consistent delay and a usable translation in both supported languages."""
    # Validate the actual error catalog as well as the machine-readable retry contract.
    translated = get_message("AUTH_LOGIN_THROTTLED", lang=language, category="errors", seconds=120)
    # 核对 translated 满足 cooldown_has_translated_retry_details 的预期契约
    assert "120" in translated and translated != "AUTH_LOGIN_THROTTLED"
    # 保留 response 的实际执行结果，供 cooldown_has_translated_retry_details 核对行为
    response = guard.cooldown_response(120)
    # 核对 response.headers 满足 cooldown_has_translated_retry_details 的预期契约
    assert response.headers["Retry-After"] == "120" and response.headers["Cache-Control"] == "no-store"
    # 核对 json.loads、response.body 满足 cooldown_has_translated_retry_details 的预期契约
    assert json.loads(response.body)["data"] == {"error_code": "AUTH_LOGIN_THROTTLED", "retry_after": 120}
