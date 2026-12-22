"""R05 full-lifetime admission, protocol compatibility and bounded telemetry."""

# Exercise actual middleware and app composition, including cancellation and audit ordering.
from __future__ import annotations

# 装配 asyncio 依赖，使 test_request_capacity 使用标准接口完成其职责
import asyncio

# 装配 UTC, datetime, timedelta 依赖，使 test_request_capacity 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 json 依赖，使 test_request_capacity 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_request_capacity 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_request_capacity 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_request_capacity 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import create_async_engine

# 装配 Message, Scope 依赖，使 test_request_capacity 使用标准接口完成其职责
from starlette.types import Message, Scope

# 装配 main 依赖，使 test_request_capacity 使用标准接口完成其职责
from app import main

# 复用真实实现 app.background.resources，避免在本模块复制其规则
from app.background.resources import BACKLOG_SAMPLE_LIMIT, summarize_backlog

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import capacity, health, resources

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import Settings

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit


def scope(path: str = "/work", method: str = "GET") -> Scope:
    """Build a real HTTP scope with the same probe allowlist as the production app."""
    # Avoid real dependencies while preserving exact path/method matching.
    return {
        "type": "http",
        "method": method,
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": [],
        "scheme": "http",
        "server": ("test", 80),
        "app": SimpleNamespace(state=SimpleNamespace(health_paths=health.PROBE_PATHS)),
    }


@pytest.mark.parametrize("ending", ["complete", "cancel", "exception", "disconnect", "send_error"])
async def test_stream_keeps_slot_until_cleanup(ending: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Headers, body writes and cleanup cannot release capacity early or leak it."""
    # Hold both the stream and its cleanup; rejection must not invoke another application.
    monkeypatch.setattr(capacity.settings, "REQUEST_MAX_CONCURRENT", 1)
    # 为 stream_keeps_slot_until_cleanup 准备 budget 场景数据
    budget = capacity.RequestCapacity()
    # 按此处筛选与映射规则准备 (started, release, cleanup, finish)，限定后续处理的数据范围
    started, release, cleanup, finish = (asyncio.Event() for _ in range(4))
    # 为 stream_keeps_slot_until_cleanup 准备 calls 场景数据
    calls = 0

    async def app(request_scope: Scope, receive: object, send: object) -> None:
        """Expose each lifecycle phase without relying on timing sleeps."""
        # 复用并允许修改外层函数的状态 calls
        nonlocal calls
        # 推进 calls 的累计状态，让后续判定包含本轮处理结果
        calls += 1
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 send 完成 app 此阶段的边界操作
            await send(
                {
                    "type": "http.response.start",
                    "status": 200,
                    "headers": [(b"content-type", b"text/event-stream; charset=utf-8")],
                }
            )
            # 调用 started.set 完成 app 此阶段的边界操作
            started.set()
            # 等待 release.wait 完成 app 此阶段的边界操作
            await release.wait()
            # 用 ending 守住此处前置约束，不满足合法路径时立即拒绝继续
            if ending == "exception":
                # 终止 app 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError("injected")
            # 依据 ending 区分处理路径，保证 app 只执行适用分支
            if ending == "disconnect":
                # 核对 receive 满足 app 的预期契约
                assert (await receive())["type"] == "http.disconnect"
            # 等待 send 完成 app 此阶段的边界操作
            await send({"type": "http.response.body", "body": b"data: done\n\n"})
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Even after body completion, request-owned cleanup retains the capacity slot.
            cleanup.set()
            # 等待 finish.wait 完成 app 此阶段的边界操作
            await finish.wait()

    async def send(message: Message) -> None:
        """Emulate a client socket failure on the body write."""
        # 用 ending、message 守住此处前置约束，不满足合法路径时立即拒绝继续
        if ending == "send_error" and message["type"] == "http.response.body":
            # 终止 send 此条失败路径，将异常交给调用方决定后续处理
            raise OSError("client closed")

    # 为 stream_keeps_slot_until_cleanup 准备 wrapped 场景数据
    wrapped = capacity.RequestCapacityMiddleware(app, budget)
    # 为 stream_keeps_slot_until_cleanup 准备 receive 场景数据
    receive = AsyncMock(return_value={"type": "http.disconnect"})
    # 为 stream_keeps_slot_until_cleanup 准备 task 场景数据
    task = asyncio.create_task(wrapped(scope(), receive, send))
    # 等待 asyncio.wait_for 完成 test_stream_keeps_slot_until_cleanup 此阶段的边界操作
    await asyncio.wait_for(started.wait(), 1)
    # 核对 budget.snapshot 满足 stream_keeps_slot_until_cleanup 的预期契约
    assert budget.snapshot(1)["active"] == budget.snapshot(1)["sse_active"] == 1
    # 为 stream_keeps_slot_until_cleanup 准备 rejected 场景数据
    rejected = AsyncMock()
    # 等待 wrapped 完成 test_stream_keeps_slot_until_cleanup 此阶段的边界操作
    await wrapped(scope("/another"), receive, rejected)
    # 核对 calls、rejected.call_args_list[索引].args、rejected.call_args_list 满足 stream_keeps_slot_until_cleanup 的预期契约
    assert rejected.call_args_list[0].args[0]["status"] == 503 and calls == 1
    # Drive each termination path and prove the slot survives until finally completes.
    if ending == "cancel":
        # 调用 task.cancel 完成 test_stream_keeps_slot_until_cleanup 此阶段的边界操作
        task.cancel()
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 调用 release.set 完成 test_stream_keeps_slot_until_cleanup 此阶段的边界操作
        release.set()
    # 等待 asyncio.wait_for 完成 test_stream_keeps_slot_until_cleanup 此阶段的边界操作
    await asyncio.wait_for(cleanup.wait(), 1)
    # 核对 budget.snapshot 满足 stream_keeps_slot_until_cleanup 的预期契约
    assert budget.snapshot(1)["active"] == 1
    # 调用 finish.set 完成 test_stream_keeps_slot_until_cleanup 此阶段的边界操作
    finish.set()
    # 保留 result 的实际执行结果，供 stream_keeps_slot_until_cleanup 核对行为
    result = (await asyncio.gather(task, return_exceptions=True))[0]
    # 核对 ending、isinstance、result、RuntimeError、OSError 满足 stream_keeps_slot_until_cleanup 的预期契约
    assert (
        isinstance(result, (RuntimeError, OSError, asyncio.CancelledError))
        if ending in {"exception", "send_error", "cancel"}
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else result is None
    )
    # 核对 budget.snapshot 满足 stream_keeps_slot_until_cleanup 的预期契约
    assert budget.snapshot(1) == {
        "limit": 1,
        "active": 0,
        "sse_active": 0,
        "peak": 1,
        "rejected_total": 1,
        "waiting": 0,
    }
    # 核对 budget.acquire 满足 stream_keeps_slot_until_cleanup 的预期契约
    assert budget.acquire(1)
    # 调用 budget.release 完成 test_stream_keeps_slot_until_cleanup 此阶段的边界操作
    budget.release(streaming=False)


@pytest.mark.parametrize("path", ["/health/live", "/health/ready"])
@pytest.mark.parametrize("method", ["GET", "HEAD"])
async def test_probes_work_at_capacity(path: str, method: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Only registered probes bypass a saturated full application."""
    # Readiness dependencies are controlled, while actual middleware composition remains enabled.
    monkeypatch.setattr(capacity.settings, "REQUEST_MAX_CONCURRENT", 1)
    # 为 probes_work_at_capacity 准备 budget 场景数据
    budget = capacity.RequestCapacity()
    # 为 probes_work_at_capacity 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(capacity, "request_capacity", budget)
    # 为 probes_work_at_capacity 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(health, "check_database", AsyncMock())
    # 为 probes_work_at_capacity 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(health, "check_redis", AsyncMock())
    # 为 probes_work_at_capacity 准备 app 场景数据
    app = main.create_app()
    # 调用 app.state.readiness.mark_started 完成 test_probes_work_at_capacity 此阶段的边界操作
    app.state.readiness.mark_started()
    # 核对 budget.acquire 满足 probes_work_at_capacity 的预期契约
    assert budget.acquire(1)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            # 核对 Await.status_code、client.request、method、path 满足 probes_work_at_capacity 的预期契约
            assert (await client.request(method, path)).status_code == 200
            # 核对 Await.status_code、client.post、path 满足 probes_work_at_capacity 的预期契约
            assert (await client.post(path)).status_code == 503
            # 核对 Await.status_code、client.get、path 满足 probes_work_at_capacity 的预期契约
            assert (await client.get(path + "/other")).status_code == 503
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 budget.release 完成 test_probes_work_at_capacity 此阶段的边界操作
        budget.release(streaming=False)
        # 完成 app.state.readiness.close 的资源收尾，避免 test_probes_work_at_capacity 结束后继续占用该资源
        await app.state.readiness.close()


@pytest.mark.parametrize("path", ["/v1/chat/completions", "/v1/messages", "/v1/responses", "/api/v1/users"])
async def test_full_app_rejects_before_audit_and_input(path: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """All protocol envelopes and CORS remain usable without reading a rejected body or writing audit."""
    # The first occupied slot represents a live request; the tested arrival must never reach the DB.
    monkeypatch.setattr(main, "PROCESS_ROLE", "gateway" if path.startswith("/v1/") else "management")
    # 为 full_app_rejects_before_audit_and_input 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(capacity.settings, "REQUEST_MAX_CONCURRENT", 1)
    # 为 full_app_rejects_before_audit_and_input 准备 budget 场景数据
    budget = capacity.RequestCapacity()
    # 为 full_app_rejects_before_audit_and_input 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(capacity, "request_capacity", budget)
    # 为 full_app_rejects_before_audit_and_input 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main.settings, "CORS_ORIGINS", "https://client.test")
    # 为 full_app_rejects_before_audit_and_input 准备 emit 场景数据
    emit = AsyncMock()
    # 为 full_app_rejects_before_audit_and_input 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(request_audit, "emit", emit)
    # 为 full_app_rejects_before_audit_and_input 准备 app 场景数据
    app = main.create_app()
    # 核对 budget.acquire 满足 full_app_rejects_before_audit_and_input 的预期契约
    assert budget.acquire(1)
    # 为 full_app_rejects_before_audit_and_input 准备 request_scope 场景数据
    request_scope = scope(path, "POST")
    # 为 full_app_rejects_before_audit_and_input 准备 request_scope['app'] 场景数据
    request_scope["app"] = app
    # 为 full_app_rejects_before_audit_and_input 准备 request_scope['headers'] 场景数据
    request_scope["headers"] = [(b"accept-language", b"en"), (b"origin", b"https://client.test")]
    # 为 full_app_rejects_before_audit_and_input 准备 (receive, send) 场景数据
    receive, send = AsyncMock(side_effect=AssertionError("must not read input")), AsyncMock()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 app 完成 test_full_app_rejects_before_audit_and_input 此阶段的边界操作
        await app(request_scope, receive, send)
        # 按此处筛选与映射规则准备 (start, body)，限定后续处理的数据范围
        start, body = [call.args[0] for call in send.call_args_list]
        # 核对 start 满足 full_app_rejects_before_audit_and_input 的预期契约
        assert start["status"] == 503
        # 为 full_app_rejects_before_audit_and_input 准备 headers 场景数据
        headers = dict(start["headers"])
        # 核对 headers 满足 full_app_rejects_before_audit_and_input 的预期契约
        assert headers[b"retry-after"] == b"1" and b"access-control-allow-origin" in headers
        # 恢复 data 的结构化输入，后续逻辑只处理解析后的数据形状
        data = json.loads(body["body"])
        # 依据 path.startswith 区分处理路径，保证 test_full_app_rejects_before_audit_and_input 只执行适用分支
        if path.startswith("/v1/"):
            # 核对 data 满足 full_app_rejects_before_audit_and_input 的预期契约
            assert data["error"]["code"] == "REQUEST_CAPACITY_EXCEEDED"
            # 核对 data 满足 full_app_rejects_before_audit_and_input 的预期契约
            assert "request capacity" in data["error"]["message"]
            # 核对 headers 满足 full_app_rejects_before_audit_and_input 的预期契约
            assert headers[b"x-bustoken-accounting-version"] == b"1"
            # 依据 path 区分处理路径，保证 test_full_app_rejects_before_audit_and_input 只执行适用分支
            if path == "/v1/messages":
                # 核对 data 满足 full_app_rejects_before_audit_and_input 的预期契约
                assert data["type"] == "error"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对 data 满足 full_app_rejects_before_audit_and_input 的预期契约
            assert data["code"] == 503 and "request capacity" in data["message"]
        # 核对 receive.called、emit.called 满足 full_app_rejects_before_audit_and_input 的预期契约
        assert not receive.called and not emit.called
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 budget.release 完成 test_full_app_rejects_before_audit_and_input 此阶段的边界操作
        budget.release(streaming=False)


async def test_websocket_and_lifespan_admission(monkeypatch: pytest.MonkeyPatch) -> None:
    """Non-HTTP service lifetime bypasses slots while sockets cannot bypass capacity."""
    # No current websocket route is required to keep the shared middleware's behavior safe.
    monkeypatch.setattr(capacity.settings, "REQUEST_MAX_CONCURRENT", 1)
    # 为 websocket_and_lifespan_admission 准备 (budget, app, send) 场景数据
    budget, app, send = capacity.RequestCapacity(), AsyncMock(), AsyncMock()
    # 为 websocket_and_lifespan_admission 准备 wrapped 场景数据
    wrapped = capacity.RequestCapacityMiddleware(app, budget)
    # 核对 budget.acquire 满足 websocket_and_lifespan_admission 的预期契约
    assert budget.acquire(1)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 wrapped 完成 test_websocket_and_lifespan_admission 此阶段的边界操作
        await wrapped({"type": "websocket"}, AsyncMock(), send)
        # 核对 websocket_and_lifespan_admission 的调用或失败契约，防止仅返回成功而漏验副作用
        send.assert_awaited_once_with({"type": "websocket.close", "code": 1013})
        # 等待 wrapped 完成 test_websocket_and_lifespan_admission 此阶段的边界操作
        await wrapped({"type": "lifespan"}, AsyncMock(), send)
        # 核对 app.await_count 满足 websocket_and_lifespan_admission 的预期契约
        assert app.await_count == 1
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 budget.release 完成 test_websocket_and_lifespan_admission 此阶段的边界操作
        budget.release(streaming=False)


def test_backlog_precision_and_timezone() -> None:
    """Large queues expose lower-bound counts; future timestamps do not produce negative ages."""
    # A capped count is explicitly distinguishable from an exact count of 1000.
    now = datetime(2026, 9, 21)
    # 为 backlog_precision_and_timezone 准备 times 场景数据
    times = [(now - timedelta(seconds=30)).replace(tzinfo=UTC)] * (BACKLOG_SAMPLE_LIMIT + 1)
    # 核对 summarize_backlog、times、now 满足 backlog_precision_and_timezone 的预期契约
    assert summarize_backlog(times, now) == {"count": 1000, "count_capped": True, "oldest_age_seconds": 30}
    # 核对 summarize_backlog、now 满足 backlog_precision_and_timezone 的预期契约
    assert summarize_backlog([], now)["oldest_age_seconds"] is None
    # 核对 summarize_backlog、now、timedelta 满足 backlog_precision_and_timezone 的预期契约
    assert summarize_backlog([now + timedelta(seconds=1)], now)["oldest_age_seconds"] == 0


async def test_resource_sampler_bounds_failures_and_shutdown(caplog: pytest.LogCaptureFixture) -> None:
    """One private sampler times out a stuck collector and is cancelled before pool disposal."""
    # An engine can expose pool counters without ever opening a connection.
    engine = create_async_engine("mysql+aiomysql://inert:inert@127.0.0.1/inert", pool_size=2, max_overflow=1)
    # 为 resource_sampler_bounds_failures_and_shutdown 准备 config 场景数据
    config = Settings(_env_file=None, DEBUG=True).model_copy(
        update={"RESOURCE_LOG_INTERVAL_SECONDS": 0.01, "RESOURCE_SAMPLE_TIMEOUT_SECONDS": 0.01}
    )
    # 为 resource_sampler_bounds_failures_and_shutdown 准备 (active, peak) 场景数据
    active, peak = 0, 0

    async def stuck() -> dict[str, object]:
        """Keep collection alive until its configured timeout cancels it."""
        # 复用并允许修改外层函数的状态 active, peak
        nonlocal active, peak
        # 推进 active 的累计状态，让后续判定包含本轮处理结果
        active += 1
        # 为 stuck 准备 peak 场景数据
        peak = max(peak, active)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 asyncio.Event(…).wait 完成 stuck 此阶段的边界操作
            await asyncio.Event().wait()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 推进 active 的累计状态，让后续判定包含本轮处理结果
            active -= 1
        # 将 此分支约定的值 交还调用方，作为 stuck 的处理结果
        return {}

    # 调用 caplog.set_level 完成 test_resource_sampler_bounds_failures_and_shutdown 此阶段的边界操作
    caplog.set_level("INFO", logger="app.core.resources")
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 resources.monitor_resources('poller', config, eng… 内，退出时交还上下文管理器收尾
        async with resources.monitor_resources("poller", config, engine, extra=stuck):
            # 把资源使用限定在 asyncio.timeout(2) 内，退出时交还上下文管理器收尾
            async with asyncio.timeout(2):
                # 逐轮处理 any、record.message、caplog.records，使 test_resource_sampler_bounds_failures_and_shutdown 按声明的范围推进
                while not any("unavailable" in record.message for record in caplog.records):
                    # 等待 asyncio.sleep 完成 test_resource_sampler_bounds_failures_and_shutdown 此阶段的边界操作
                    await asyncio.sleep(0.01)
            # 为 resource_sampler_bounds_failures_and_shutdown 准备 snapshot 场景数据
            snapshot = resources.resource_snapshot("management", config, engine)
            # 核对 snapshot 满足 resource_sampler_bounds_failures_and_shutdown 的预期契约
            assert snapshot["database_pool"]["checked_out"] == 0
            # 核对 snapshot 满足 resource_sampler_bounds_failures_and_shutdown 的预期契约
            assert snapshot["rss_bytes"] is None or snapshot["rss_bytes"] > 0
        # 核对 active、peak 满足 resource_sampler_bounds_failures_and_shutdown 的预期契约
        assert active == 0 and peak == 1
        # 核对 any、task、task.get_name、asyncio.all_tasks 满足 resource_sampler_bounds_failures_and_shutdown 的预期契约
        assert not any(task.get_name() == "resources:poller" for task in asyncio.all_tasks())
        # 核对 caplog.text 满足 resource_sampler_bounds_failures_and_shutdown 的预期契约
        assert "inert" not in caplog.text
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_resource_sampler_bounds_failures_and_shutdown 结束后继续占用该资源
        await engine.dispose()


@pytest.mark.parametrize(
    "values",
    [
        {"DB_POOL_SIZE": 0},
        {"DB_MAX_OVERFLOW": -1},
        {"DB_POOL_TIMEOUT": 0},
        {"POLLER_DB_POOL_SIZE": 0},
        {"POLLER_DB_MAX_OVERFLOW": -1},
        {"REQUEST_MAX_CONCURRENT": 0},
        {"RESOURCE_LOG_INTERVAL_SECONDS": 0},
    ],
)
def test_unbounded_resource_configuration_is_rejected(values: dict[str, int]) -> None:
    """Configuration cannot silently disable request/connection bounds."""
    # SQLAlchemy sentinel values for unlimited pools would invalidate all deployment budget arithmetic.
    with pytest.raises(ValueError):
        # 调用 Settings 完成 test_unbounded_resource_configuration_is_rejected 此阶段的边界操作
        Settings(_env_file=None, **values)


async def test_backpressured_final_send_holds_capacity(monkeypatch: pytest.MonkeyPatch) -> None:
    """A blocked socket send still owns its slot, even for the final response body."""
    # Simulate transport backpressure directly rather than relying on OS socket buffer size.
    monkeypatch.setattr(capacity.settings, "REQUEST_MAX_CONCURRENT", 1)
    # 为 backpressured_final_send_holds_capacity 准备 budget 场景数据
    budget = capacity.RequestCapacity()
    # 为 backpressured_final_send_holds_capacity 准备 (sending, writable) 场景数据
    sending, writable = asyncio.Event(), asyncio.Event()

    async def app(request_scope: Scope, receive: object, send: object) -> None:
        """Send a single final body through a deliberately blocked transport."""
        # Body completion is not observed until the awaited send actually succeeds.
        await send({"type": "http.response.body", "body": b"done", "more_body": False})

    async def send(message: Message) -> None:
        """Represent a slow client that has stopped consuming socket bytes."""
        # 调用 sending.set 完成 send 此阶段的边界操作
        sending.set()
        # 等待 writable.wait 完成 send 此阶段的边界操作
        await writable.wait()

    # 为 backpressured_final_send_holds_capacity 准备 task 场景数据
    task = asyncio.create_task(capacity.RequestCapacityMiddleware(app, budget)(scope(), AsyncMock(), send))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 asyncio.wait_for 完成 test_backpressured_final_send_holds_capacity 此阶段的边界操作
        await asyncio.wait_for(sending.wait(), 1)
        # 核对 budget.acquire、budget.snapshot 满足 backpressured_final_send_holds_capacity 的预期契约
        assert not budget.acquire(1) and budget.snapshot(1)["active"] == 1
        # 调用 writable.set 完成 test_backpressured_final_send_holds_capacity 此阶段的边界操作
        writable.set()
        # 求值 await task
        await task
        # 核对 budget.snapshot 满足 backpressured_final_send_holds_capacity 的预期契约
        assert budget.snapshot(1)["active"] == 0
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # A failed assertion must not strand an ASGI task in the test event loop.
        task.cancel()
        # 等待 asyncio.gather 完成 test_backpressured_final_send_holds_capacity 此阶段的边界操作
        await asyncio.gather(task, return_exceptions=True)


async def test_framework_500_send_retains_capacity(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unhandled route errors must retain admission while the framework sends its 500."""
    # Exercise production composition: plain add_middleware cannot cover the outer ServerErrorMiddleware.
    monkeypatch.setattr(capacity.settings, "REQUEST_MAX_CONCURRENT", 1)
    # 为 framework_500_send_retains_capacity 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main.settings, "CORS_ORIGINS", "https://client.test")
    # 为 framework_500_send_retains_capacity 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main.settings, "DEBUG", False)
    # 为 framework_500_send_retains_capacity 准备 budget 场景数据
    budget = capacity.RequestCapacity()
    # 为 framework_500_send_retains_capacity 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(capacity, "request_capacity", budget)
    # 为 framework_500_send_retains_capacity 准备 app 场景数据
    app = main.create_app()

    @app.get("/r05-failure")
    async def fail() -> None:
        """Raise outside the registered business exception vocabulary."""
        # 终止 fail 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("injected unhandled error")

    # 为 framework_500_send_retains_capacity 准备 (sending, writable) 场景数据
    sending, writable = asyncio.Event(), asyncio.Event()
    # 为 framework_500_send_retains_capacity 准备 sent 场景数据
    sent: list[Message] = []

    async def send(message: Message) -> None:
        """Block the framework-generated error body as a slow transport would."""
        # 通过 sent.append 维护 send 的阶段集合，使后续成员处理基于最新状态
        sent.append(message)
        # 依据 message 区分处理路径，保证 send 只执行适用分支
        if message["type"] == "http.response.body":
            # 调用 sending.set 完成 send 此阶段的边界操作
            sending.set()
            # 等待 writable.wait 完成 send 此阶段的边界操作
            await writable.wait()

    # 为 framework_500_send_retains_capacity 准备 request_scope 场景数据
    request_scope = scope("/r05-failure")
    # 通过 request_scope.update 维护 test_framework_500_send_retains_capacity 的阶段集合，使后续成员处理基于最新状态
    request_scope.update(scheme="https", app=app)
    # 为 framework_500_send_retains_capacity 准备 request_scope['headers'] 场景数据
    request_scope["headers"] = [(b"origin", b"https://client.test")]
    # 为 framework_500_send_retains_capacity 准备 task 场景数据
    task = asyncio.create_task(
        app(request_scope, AsyncMock(return_value={"type": "http.request", "body": b"", "more_body": False}), send)
    )
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 asyncio.wait_for 完成 test_framework_500_send_retains_capacity 此阶段的边界操作
        await asyncio.wait_for(sending.wait(), 3)
        # 核对 sent 满足 framework_500_send_retains_capacity 的预期契约
        assert sent[0]["status"] == 500
        # 核对 dict、sent 满足 framework_500_send_retains_capacity 的预期契约
        assert dict(sent[0]["headers"])[b"access-control-allow-origin"] == b"https://client.test"
        # 核对 budget.acquire、budget.snapshot 满足 framework_500_send_retains_capacity 的预期契约
        assert budget.snapshot(1)["active"] == 1 and not budget.acquire(1)
        # 调用 writable.set 完成 test_framework_500_send_retains_capacity 此阶段的边界操作
        writable.set()
        # 保留 result 的实际执行结果，供 framework_500_send_retains_capacity 核对行为
        result = (await asyncio.gather(task, return_exceptions=True))[0]
        # 核对 isinstance、result、Exception 满足 framework_500_send_retains_capacity 的预期契约
        assert isinstance(result, Exception)
        # 核对 budget.snapshot 满足 framework_500_send_retains_capacity 的预期契约
        assert budget.snapshot(1)["active"] == 0
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 writable.set 完成 test_framework_500_send_retains_capacity 此阶段的边界操作
        writable.set()
        # 调用 task.cancel 完成 test_framework_500_send_retains_capacity 此阶段的边界操作
        task.cancel()
        # 等待 asyncio.gather 完成 test_framework_500_send_retains_capacity 此阶段的边界操作
        await asyncio.gather(task, return_exceptions=True)
