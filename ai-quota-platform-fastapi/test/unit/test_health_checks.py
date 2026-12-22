"""R04 probe routing, resource bounds and shared Poller health behavior."""

# 依赖均为可控异步替身；HTTP 测试走完整应用中间件，不访问业务数据库。
from __future__ import annotations

# 装配 asyncio 依赖，使 test_health_checks 使用标准接口完成其职责
import asyncio

# 装配 datetime, timedelta 依赖，使 test_health_checks 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 json 依赖，使 test_health_checks 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_health_checks 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_health_checks 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_health_checks 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_health_checks 使用标准接口完成其职责
import pytest

# 装配 bootstrap, main, poller 依赖，使 test_health_checks 使用标准接口完成其职责
from app import bootstrap, main, poller

# 复用真实实现 app.background，避免在本模块复制其规则
from app.background import health as background_health

# 复用真实实现 app.background.claims，避免在本模块复制其规则
from app.background.claims import utc_text

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import health

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import Settings

# 复用真实实现 app.utils，避免在本模块复制其规则
from app.utils import redis_client


@pytest.mark.parametrize("path", ["/health/live", "/health/ready"])
@pytest.mark.parametrize("method", ["GET", "HEAD"])
async def test_probe_paths_bypass_business_limits_and_redirect(
    path: str, method: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real registered probes work over HTTP even when ordinary traffic is throttled."""
    # 生产模式、非回环客户端、业务限流拒绝同时存在，探针仍返回真实状态。
    monkeypatch.setattr(main.settings, "DEBUG", False)
    # 为 probe_paths_bypass_business_limits_and_redirect 准备 limit 场景数据
    limit = AsyncMock(return_value=False)
    # 为 probe_paths_bypass_business_limits_and_redirect 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "rate_limit_check", limit)
    # 为 probe_paths_bypass_business_limits_and_redirect 准备 (db, redis) 场景数据
    db, redis = AsyncMock(), AsyncMock()
    # 为 probe_paths_bypass_business_limits_and_redirect 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(health, "check_database", db)
    # 为 probe_paths_bypass_business_limits_and_redirect 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(health, "check_redis", redis)
    # 为 probe_paths_bypass_business_limits_and_redirect 准备 app 场景数据
    app = main.create_app()
    # 调用 app.state.readiness.mark_started 完成 test_probe_paths_bypass_business_limits_and_redirect 此阶段的边界操作
    app.state.readiness.mark_started()
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, client=("192.0.2.1", 3000)), base_url="http://probe.test"
    ) as client:
        # 保留 response 的实际执行结果，供 probe_paths_bypass_business_limits_and_redirect 核对行为
        response = await client.request(method, path)
    # 核对 response.status_code 满足 probe_paths_bypass_business_limits_and_redirect 的预期契约
    assert response.status_code == 200
    # 核对 response.headers 满足 probe_paths_bypass_business_limits_and_redirect 的预期契约
    assert response.headers["cache-control"] == "no-store"
    # 核对 response.headers 满足 probe_paths_bypass_business_limits_and_redirect 的预期契约
    assert "location" not in response.headers
    # 核对 limit.called 满足 probe_paths_bypass_business_limits_and_redirect 的预期契约
    assert not limit.called
    # 核对 db.await_count、redis.await_count、int、path 满足 probe_paths_bypass_business_limits_and_redirect 的预期契约
    assert db.await_count == redis.await_count == int(path != "/health/live")
    # 依据 method 区分处理路径，保证 test_probe_paths_bypass_business_limits_and_redirect 只执行适用分支
    if method == "HEAD":
        # 核对 response.content 满足 probe_paths_bypass_business_limits_and_redirect 的预期契约
        assert not response.content


@pytest.mark.parametrize("path", ["/health", "/health/live/other", "/health/ready/other", "/api/v1/health", "/api/v1/health/other"])
async def test_similar_paths_keep_business_redirect(path: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """A shared probe allowlist must not become a general HTTPS bypass."""
    # 相似路径没有注册为探针，HTTP 仍被重定向。
    monkeypatch.setattr(main.settings, "DEBUG", False)
    # 为 similar_paths_keep_business_redirect 准备 app 场景数据
    app = main.create_app()
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, client=("192.0.2.1", 3000)), base_url="http://probe.test"
    ) as client:
        # 核对 Await.status_code、client.get、path 满足 similar_paths_keep_business_redirect 的预期契约
        assert (await client.get(path)).status_code == 301
        # 核对 Await.status_code、client.post 满足 similar_paths_keep_business_redirect 的预期契约
        assert (await client.post("/health/live")).status_code == 301


@pytest.mark.parametrize("prefix", ["/api/v1", "/custom"])
async def test_business_prefix_has_no_probe(prefix: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Only root probes are available, regardless of the configured API prefix."""
    monkeypatch.setattr(main.settings, "API_URL_PREFIX", prefix)
    monkeypatch.setattr(redis_client, "rate_limit_check", AsyncMock(return_value=True))
    app = main.create_app()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test") as client:
        for method in ("GET", "HEAD"):
            assert (await client.request(method, f"{prefix}/health")).status_code == 404


async def test_readiness_lifecycle_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    """Startup/shutdown and dependency errors are 503; liveness stays dependency-free."""
    # 业务前缀不影响根路径的探针。
    monkeypatch.setattr(main.settings, "API_URL_PREFIX", "/custom")
    monkeypatch.setattr(main.settings, "HEALTH_CHECK_CACHE_SECONDS", 0)
    monkeypatch.setattr(redis_client, "rate_limit_check", AsyncMock(return_value=False))
    db, redis = AsyncMock(), AsyncMock()
    monkeypatch.setattr(health, "check_database", db)
    monkeypatch.setattr(health, "check_redis", redis)
    app = main.create_app()
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get("/health/ready")).status_code == 503
        assert not db.called
        app.state.readiness.mark_started()
        assert (await client.get("/health/ready")).status_code == 200
        for dependency in (db, redis):
            dependency.side_effect = RuntimeError("private password / host must not leak")
            response = await client.get("/health/ready")
            assert response.status_code == 503
            assert "private" not in response.text and response.headers["retry-after"] == "2"
            assert (await client.get("/health/live")).status_code == 200
            dependency.side_effect = None
            assert (await client.get("/health/ready")).status_code == 200
        await app.state.readiness.close()
        before = db.await_count
        assert (await client.get("/health/ready")).json()["data"]["status"] == "stopping"
        assert db.await_count == before


async def test_probe_coalescing_cache_and_caller_cancellation() -> None:
    """A burst and disconnected caller still own only one two-dependency check."""
    # 通过事件保持刷新在途，验证请求取消不取消其他探针的共享结果。
    entered, release = asyncio.Event(), asyncio.Event()
    # 为 probe_coalescing_cache_and_caller_cancellation 准备 calls 场景数据
    calls = [0]

    # 定义异步函数 check，封装此处处理步骤
    async def check() -> None:
        # 推进 calls[0] 的累计状态，让后续判定包含本轮处理结果
        calls[0] += 1
        # 调用 entered.set 完成 check 此阶段的边界操作
        entered.set()
        # 等待 release.wait 完成 check 此阶段的边界操作
        await release.wait()

    # 为 probe_coalescing_cache_and_caller_cancellation 准备 probe 场景数据
    probe = health.Readiness(check, check, timeout=1, cache_seconds=10)
    # 调用 probe.mark_started 完成 test_probe_coalescing_cache_and_caller_cancellation 此阶段的边界操作
    probe.mark_started()
    # 按此处筛选与映射规则准备 callers，限定后续处理的数据范围
    callers = [asyncio.create_task(probe.sample()) for _ in range(32)]
    # 等待 entered.wait 完成 test_probe_coalescing_cache_and_caller_cancellation 此阶段的边界操作
    await entered.wait()
    # 调用 callers[索引].cancel 完成 test_probe_coalescing_cache_and_caller_cancellation 此阶段的边界操作
    callers[0].cancel()
    # 调用 release.set 完成 test_probe_coalescing_cache_and_caller_cancellation 此阶段的边界操作
    release.set()
    # 保留 results 的实际执行结果，供 probe_coalescing_cache_and_caller_cancellation 核对行为
    results = await asyncio.gather(*callers, return_exceptions=True)
    # 核对 isinstance、asyncio.CancelledError、results 满足 probe_coalescing_cache_and_caller_cancellation 的预期契约
    assert isinstance(results[0], asyncio.CancelledError)
    # 核对 all、result.ready、results 满足 probe_coalescing_cache_and_caller_cancellation 的预期契约
    assert all(result.ready for result in results[1:])
    # 核对 Await.ready、calls、probe.sample 满足 probe_coalescing_cache_and_caller_cancellation 的预期契约
    assert (await probe.sample()).ready and calls == [2]
    # 人为推进单调时钟缓存期限，不依赖长时间 sleep。
    probe._expires_at = 0
    # 核对 Await.ready、calls、probe.sample 满足 probe_coalescing_cache_and_caller_cancellation 的预期契约
    assert (await probe.sample()).ready and calls == [4]
    # 完成 probe.close 的资源收尾，避免 test_probe_coalescing_cache_and_caller_cancellation 结束后继续占用该资源
    await probe.close()


async def test_probe_timeout_and_shutdown_release_work() -> None:
    """Hanging dependency calls are bounded and owned tasks are cancelled on shutdown."""
    # 真实等待点在 finally 记录释放，验证超时不会只返回错误而遗留任务。
    active = [0]

    # 定义异步函数 hang，封装此处处理步骤
    async def hang() -> None:
        # 推进 active[0] 的累计状态，让后续判定包含本轮处理结果
        active[0] += 1
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 asyncio.Event(…).wait 完成 hang 此阶段的边界操作
            await asyncio.Event().wait()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 推进 active[0] 的累计状态，让后续判定包含本轮处理结果
            active[0] -= 1

    # 为 probe_timeout_and_shutdown_release_work 准备 probe 场景数据
    probe = health.Readiness(hang, hang, timeout=0.02, cache_seconds=0)
    # 调用 probe.mark_started 完成 test_probe_timeout_and_shutdown_release_work 此阶段的边界操作
    probe.mark_started()
    # 保留 result 的实际执行结果，供 probe_timeout_and_shutdown_release_work 核对行为
    result = await probe.sample()
    # 核对 result.database、result.redis、active 满足 probe_timeout_and_shutdown_release_work 的预期契约
    assert result.database == result.redis == "timeout" and active == [0]
    # 为 probe_timeout_and_shutdown_release_work 准备 pending 场景数据
    pending = asyncio.create_task(probe.sample())
    # 逐轮处理 active，使 test_probe_timeout_and_shutdown_release_work 按声明的范围推进
    while active[0] == 0:
        # 等待 asyncio.sleep 完成 test_probe_timeout_and_shutdown_release_work 此阶段的边界操作
        await asyncio.sleep(0)
    # 完成 probe.close 的资源收尾，避免 test_probe_timeout_and_shutdown_release_work 结束后继续占用该资源
    await probe.close()
    # 等待 asyncio.gather 完成 test_probe_timeout_and_shutdown_release_work 此阶段的边界操作
    await asyncio.gather(pending, return_exceptions=True)
    # 核对 active、Await.ready、probe.sample 满足 probe_timeout_and_shutdown_release_work 的预期契约
    assert active == [0] and not (await probe.sample()).ready


async def test_failed_startup_never_advertises_readiness(monkeypatch: pytest.MonkeyPatch) -> None:
    """Schema startup failure withdraws readiness and releases API resources."""
    # 失败发生在 yield 之前，仍须执行相同清理路径。
    app = main.create_app()
    # 为 failed_startup_never_advertises_readiness 准备 (close, dispose) 场景数据
    close, dispose = AsyncMock(), AsyncMock()
    # 为 failed_startup_never_advertises_readiness 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main.settings, "validate_production_config", lambda: None)
    # 为 failed_startup_never_advertises_readiness 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main, "configure_scheduled_task_logging", lambda **kw: None)
    # 为 failed_startup_never_advertises_readiness 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bootstrap, "validate_application_schema", AsyncMock(side_effect=RuntimeError("schema")))
    # 为 failed_startup_never_advertises_readiness 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "close_redis", close)
    # 为 failed_startup_never_advertises_readiness 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main, "engine", SimpleNamespace(dispose=dispose))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 failed_startup_never_advertises_readiness 通过
    with pytest.raises(RuntimeError, match="schema"):
        # 把资源使用限定在 main.lifespan(app) 内，退出时交还上下文管理器收尾
        async with main.lifespan(app):
            # 核对 failed_startup_never_advertises_readiness 的调用或失败契约，防止仅返回成功而漏验副作用
            pytest.fail("invalid schema entered serving phase")
    # 核对 app.state.readiness.phase 满足 failed_startup_never_advertises_readiness 的预期契约
    assert app.state.readiness.phase == "stopping"
    # 核对 failed_startup_never_advertises_readiness 的调用或失败契约，防止仅返回成功而漏验副作用
    close.assert_awaited_once()
    # 核对 failed_startup_never_advertises_readiness 的调用或失败契约，防止仅返回成功而漏验副作用
    dispose.assert_awaited_once()


# 固定数据库时钟让宽限、陈旧成功及未来时间判断可重复。
NOW = datetime(2026, 9, 21, 1)
# 为 health_checks 准备 CONFIG 场景数据
CONFIG = Settings(_env_file=None, DEBUG=True)


def snapshot(**changes: object) -> dict[str, Any]:
    """Build a completed shared task, including durable first-seen metadata."""
    # 样例来自其他副本的成功执行，覆盖共享记录而非本进程心跳。
    item = {
        "name": "gateway-recovery",
        "enabled_here": True,
        "state": "waiting",
        "configured_interval_seconds": 10,
        "consecutive_failures": 0,
        "last_success_at": utc_text(NOW - timedelta(seconds=10)),
        "first_seen_at": utc_text(NOW - timedelta(hours=1)),
        "last_attempt": {"started_at": utc_text(NOW - timedelta(seconds=20)), "owner": "another-replica"},
    }
    # 通过 item.update 维护 snapshot 的阶段集合，使后续成员处理基于最新状态
    item.update(changes)
    # 将 utc_text、NOW、item 交还调用方，作为 snapshot 的处理结果
    return {"checked_at": utc_text(NOW), "jobs": [item]}


@pytest.mark.parametrize(
    "changes,reason,healthy",
    [
        ({}, "waiting", True),
        ({"state": "running"}, "running", True),
        ({"state": "never_run", "last_success_at": None}, "never_run", False),
        ({"state": "lease_expired"}, "lease_expired", False),
        ({"state": "overdue"}, "overdue", False),
        ({"consecutive_failures": 3}, "repeated_failures", False),
        ({"consecutive_failures": 1}, "retrying", True),
        ({"last_success_at": utc_text(NOW - timedelta(seconds=301))}, "success_stale", False),
        ({"state": "running", "last_success_at": None}, "no_success", False),
        ({"state": "running", "last_success_at": None, "first_seen_at": utc_text(NOW)}, "starting", True),
        ({"last_success_at": "invalid"}, "invalid_progress", False),
        ({"first_seen_at": "invalid"}, "invalid_progress", False),
        ({"first_seen_at": utc_text(NOW + timedelta(seconds=1))}, "invalid_progress", False),
        ({"last_success_at": utc_text(NOW + timedelta(seconds=1))}, "invalid_progress", False),
        ({"consecutive_failures": "3"}, "invalid_progress", False),
        ({"state": "unknown"}, "invalid_progress", False),
    ],
)
def test_poller_shared_health_decisions(changes: dict[str, object], reason: str, healthy: bool) -> None:
    """Failures, fresh results and stuck renewals use one consistent policy."""
    # 保留 result 的实际执行结果，供 poller_shared_health_decisions 核对行为
    result = background_health.assess_job_status(snapshot(**changes), config=CONFIG)
    # 核对 healthy、reason、result 满足 poller_shared_health_decisions 的预期契约
    assert result["healthy"] is healthy and result["jobs"][0]["reason"] == reason


def test_poller_disabled_shards_long_intervals_and_fixed_grace() -> None:
    """Local task selection, long schedules and fixed deployment grace avoid false alarms."""
    # 未启用任务不参与判断；共享状态不要求属于当前进程 owner。
    result = background_health.assess_job_status(snapshot(enabled_here=False), config=CONFIG)
    # 核对 result 满足 poller_disabled_shards_long_intervals_and_fixed_grace 的预期契约
    assert result["healthy"] and result["status"] == "disabled"
    # 保留 result 的实际执行结果，供 poller_disabled_shards_long_intervals_and_fixed_grace 核对行为
    result = background_health.assess_job_status(
        snapshot(configured_interval_seconds=86400, last_success_at=utc_text(NOW - timedelta(hours=24))),
        config=CONFIG,
    )
    # 核对 result 满足 poller_disabled_shards_long_intervals_and_fixed_grace 的预期契约
    assert result["healthy"]
    # 为 poller_disabled_shards_long_intervals_and_fixed_grace 准备 missing 场景数据
    missing = snapshot(state="never_run", last_success_at=None)
    # 核对 background_health.assess_job_status、missing、CONFIG、NOW 满足 poller_disabled_shards_long_intervals_and_fixed_grac…
    assert background_health.assess_job_status(missing, config=CONFIG, startup_at=NOW)["healthy"]
    # 核对 background_health.assess_job_status、missing、CONFIG、NOW、timedelta 满足 poller_disabled_shards_long_intervals_and_…
    assert not background_health.assess_job_status(missing, config=CONFIG, startup_at=NOW - timedelta(seconds=121))[
        "healthy"
    ]
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 poller_disabled_shards_long_intervals_and_fixed_grace 通过
    with pytest.raises(ValueError):
        # 调用 background_health.assess_job_status 完成 test_poller_disabled_shards_long_intervals_and_fixed_grace 此阶段的边界操作
        background_health.assess_job_status(missing, config=CONFIG, startup_at=NOW + timedelta(seconds=1))


@pytest.mark.parametrize("failure", ["timeout", "error"])
async def test_poller_health_read_failure_is_bounded_and_safe(failure: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Monitoring gets non-secret failure results when shared-state reads fail."""

    # 真实等待模拟读取超时，异常文本用于断言诊断脱敏。
    async def read(*args: object, **kwargs: object) -> dict[str, object]:
        # 依据 failure 区分处理路径，保证 read 只执行适用分支
        if failure == "timeout":
            # 等待 asyncio.Event(…).wait 完成 read 此阶段的边界操作
            await asyncio.Event().wait()
        # 终止 read 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("private credentials")

    # 为 poller_health_read_failure_is_bounded_and_safe 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(background_health, "read_job_status", read)
    # 为 poller_health_read_failure_is_bounded_and_safe 准备 config 场景数据
    config = CONFIG.model_copy(update={"POLLER_HEALTH_TIMEOUT_SECONDS": 0.02})
    # 保留 result 的实际执行结果，供 poller_health_read_failure_is_bounded_and_safe 核对行为
    result = await background_health.read_poller_health((), config=config)
    # 核对 result、json.dumps 满足 poller_health_read_failure_is_bounded_and_safe 的预期契约
    assert not result["healthy"] and "private" not in json.dumps(result)


@pytest.mark.parametrize("result", [0, 1])
def test_poller_cli_health_exit_code(result: int, monkeypatch: pytest.MonkeyPatch) -> None:
    """CLI returns the shared decision, preserving fixed startup time and task selection."""

    # 隔离进程入口，用真实解析器验证操作模式与时区处理。
    import sys

    # 为 poller_cli_health_exit_code 准备 execute 场景数据
    execute = AsyncMock(return_value=result)
    # 为 poller_cli_health_exit_code 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(poller, "async_main", execute)
    # 为 poller_cli_health_exit_code 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr("app.core.service_role.select_process_role", lambda role: role)
    # 为 poller_cli_health_exit_code 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(poller, "configure_logging", lambda **kwargs: None)
    # 为 poller_cli_health_exit_code 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        sys, "argv", ["poller", "--health", "--jobs", "gateway-recovery", "--startup-at", "2026-09-21T01:00:00Z"]
    )
    # 核对 result、poller.main 满足 poller_cli_health_exit_code 的预期契约
    assert poller.main() == result
    # 核对 NOW、execute.call_args.kwargs 满足 poller_cli_health_exit_code 的预期契约
    assert execute.call_args.kwargs["startup_at"] == NOW
    # 核对 execute.call_args.kwargs 满足 poller_cli_health_exit_code 的预期契约
    assert execute.call_args.kwargs["enabled_jobs"] == "gateway-recovery"


@pytest.mark.parametrize(
    "name,value",
    [
        ("HEALTH_CHECK_TIMEOUT_SECONDS", 0),
        ("HEALTH_CHECK_TIMEOUT_SECONDS", float("inf")),
        ("HEALTH_CHECK_CACHE_SECONDS", -1),
        ("POLLER_HEALTH_FAILURE_THRESHOLD", 0),
    ],
)
def test_invalid_probe_budget_is_rejected(name: str, value: float) -> None:
    """Environment mistakes cannot make probes unbounded or silently disable checks."""
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 invalid_probe_budget_is_rejected 通过
    with pytest.raises(ValueError):
        # 调用 Settings 完成 test_invalid_probe_budget_is_rejected 此阶段的边界操作
        Settings(_env_file=None, **{name: value})


@pytest.mark.parametrize("healthy", [True, False])
async def test_poller_health_mode_is_read_only(
    healthy: bool, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The real CLI branch reads health without schema scanning or starting a Poller."""

    # 复用真实实现 app.background，避免在本模块复制其规则
    from app.background import registry, runtime

    # 复用真实实现 app.core，避免在本模块复制其规则
    from app.core import database

    # 只替换依赖边界，执行实际 async_main 的模式选择与清理。
    monkeypatch.setattr(poller, "prepare_process", lambda role="poller": None)
    # 为 poller_health_mode_is_read_only 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main.settings, "validate_production_config", lambda: None)
    # 为 poller_health_mode_is_read_only 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(registry, "get_jobs", lambda config, **kwargs: ())
    # 为 poller_health_mode_is_read_only 准备 read 场景数据
    read = AsyncMock(return_value={"healthy": healthy, "status": "healthy" if healthy else "unhealthy"})
    # 为 poller_health_mode_is_read_only 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(background_health, "read_poller_health", read)
    # 为 poller_health_mode_is_read_only 准备 schema 场景数据
    schema = AsyncMock(side_effect=AssertionError("health must not scan startup schema"))
    # 为 poller_health_mode_is_read_only 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bootstrap, "validate_application_schema", schema)
    # 为 poller_health_mode_is_read_only 准备 run 场景数据
    run = AsyncMock(side_effect=AssertionError("health must not start Poller"))
    # 为 poller_health_mode_is_read_only 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime.Poller, "run", run)
    # 为 poller_health_mode_is_read_only 准备 (close, dispose) 场景数据
    close, dispose = AsyncMock(), AsyncMock()
    # 为 poller_health_mode_is_read_only 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "close_redis", close)
    # 为 poller_health_mode_is_read_only 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(database, "engine", SimpleNamespace(dispose=dispose))
    # 核对 healthy、poller.async_main 满足 poller_health_mode_is_read_only 的预期契约
    assert await poller.async_main(health=True) == (0 if healthy else 1)
    # 核对 healthy、json.loads、capsys.readouterr(…).out、capsys.readouterr 满足 poller_health_mode_is_read_only 的预期契约
    assert json.loads(capsys.readouterr().out)["healthy"] is healthy
    # 核对 run.called、schema.called 满足 poller_health_mode_is_read_only 的预期契约
    assert not run.called and not schema.called
    # 核对 poller_health_mode_is_read_only 的调用或失败契约，防止仅返回成功而漏验副作用
    close.assert_awaited_once()
    # 核对 poller_health_mode_is_read_only 的调用或失败契约，防止仅返回成功而漏验副作用
    dispose.assert_awaited_once()


def test_poller_cli_startup_error_is_nonzero_and_sanitized(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Configuration and setup failures cannot emit secret tracebacks or exit successfully."""

    # 装配 sys 依赖，使 test_poller_cli_startup_error_is_nonzero_and_sanitized 使用标准接口完成其职责
    import sys

    # 为 poller_cli_startup_error_is_nonzero_and_sanitized 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(poller, "configure_logging", lambda **kwargs: None)
    # 为 poller_cli_startup_error_is_nonzero_and_sanitized 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(poller, "async_main", AsyncMock(side_effect=RuntimeError("private password")))
    # 为 poller_cli_startup_error_is_nonzero_and_sanitized 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(sys, "argv", ["poller", "--health"])
    # 核对 poller.main 满足 poller_cli_startup_error_is_nonzero_and_sanitized 的预期契约
    assert poller.main() == 1
    # 保留 output 的实际执行结果，供 poller_cli_startup_error_is_nonzero_and_sanitized 核对行为
    output = capsys.readouterr()
    # 核对 output.out、output.err 满足 poller_cli_startup_error_is_nonzero_and_sanitized 的预期契约
    assert "private" not in output.out + output.err
    # 核对 json.loads、output.out 满足 poller_cli_startup_error_is_nonzero_and_sanitized 的预期契约
    assert json.loads(output.out)["reason"] == "check_failed"


@pytest.mark.parametrize(
    "args",
    [
        ["--health", "--status"],
        ["--startup-at", "2026-09-21T01:00:00Z"],
        ["--health", "--startup-at", "2026-09-21T01:00:00"],
    ],
)
def test_poller_health_rejects_ambiguous_cli(args: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    """Mode conflicts and timezone-free startup timestamps fail at argument parsing."""

    # 装配 sys 依赖，使 test_poller_health_rejects_ambiguous_cli 使用标准接口完成其职责
    import sys

    # 为 poller_health_rejects_ambiguous_cli 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(sys, "argv", ["poller", *args])
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 poller_health_rejects_ambiguous_cli 通过
    with pytest.raises(SystemExit) as error:
        # 调用 poller.main 完成 test_poller_health_rejects_ambiguous_cli 此阶段的边界操作
        poller.main()
    # 核对 error.value.code 满足 poller_health_rejects_ambiguous_cli 的预期契约
    assert error.value.code == 2
