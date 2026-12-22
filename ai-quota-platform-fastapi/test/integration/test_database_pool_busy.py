"""Database checkout pressure through real routing, sessions and async QueuePool waits."""

# In-process HTTP and an isolated SQLite backend exercise the application pool without external services.
from __future__ import annotations

# 装配 asyncio 依赖，使 test_database_pool_busy 使用标准接口完成其职责
import asyncio

# 装配 AsyncIterator 依赖，使 test_database_pool_busy 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 json 依赖，使 test_database_pool_busy 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_database_pool_busy 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_database_pool_busy 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock, Mock 依赖，使 test_database_pool_busy 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# SQLite only backs the genuine SQLAlchemy queue; no MySQL throughput claim is made by these tests.
from fastapi import Depends, FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# MySQL connection-limit errors share the existing post-dispatch and SSE protection checks.
from pymysql.err import OperationalError as MySQLOperationalError

# 装配 pytest 依赖，使 test_database_pool_busy 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import OperationalError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import TimeoutError as SQLAlchemyTimeoutError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.pool import AsyncAdaptedQueuePool

# Preserve production middleware, protocol formatting and state-machine network boundaries.
from app import main

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import capacity, database

# 复用真实实现 app.core.database_overload，避免在本模块复制其规则
from app.core.database_overload import gateway_dispatch_scope, mark_upstream_started

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import proxy_api

# 复用真实实现 app.domains.accounting.gateway_fakes，避免在本模块复制其规则
from app.domains.accounting.gateway_fakes import FakeGatewayLifecycle, FakeUpstream

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import GatewayStateMachine

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit

# 复用真实实现 app.i18n，避免在本模块复制其规则
from app.i18n import get_message

# 复用真实实现 app.utils，避免在本模块复制其规则
from app.utils import redis_client

# 复用真实实现 test.integration.test_gateway_trace_id，避免在本模块复制其规则
from test.integration.test_gateway_trace_id import PROTOCOLS, assert_trace, request_options

# 复用真实实现 test.unit.test_gateway_state_machine，避免在本模块复制其规则
from test.unit.test_gateway_state_machine import NOW, _admission, _evidence


# All waits are tiny controlled functional cases, never concurrent load or a live server benchmark.
pytestmark = pytest.mark.integration


@pytest.fixture
async def pool_engine(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncEngine]:
    """Provide a real one-slot asynchronous pool independent of the developer's database."""
    # An explicitly selected pool class gives the same checkout queue used by async MySQL.
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=AsyncAdaptedQueuePool,
        pool_size=1,
        max_overflow=0,
        pool_timeout=0.03,
    )
    # 为 pool_engine 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(database, "engine", engine)
    # 为 pool_engine 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(database, "async_session", async_sessionmaker(engine, expire_on_commit=False))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 engine
        yield engine
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Close only this test-owned engine after its requests and connections have finished.
        await engine.dispose()


@pytest.fixture
def application(monkeypatch: pytest.MonkeyPatch, pool_engine: AsyncEngine) -> FastAPI:
    """Keep the real HTTP stack while disabling all external admission and audit I/O."""
    # Skipping lifespan alone is insufficient: request auditing also writes on model requests.
    monkeypatch.setattr(main, "PROCESS_ROLE", "gateway")
    # 为 application 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setenv("BUSTOKEN_PROCESS_ROLE", "gateway")
    # 为 application 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main.settings, "DEBUG", False)
    # 为 application 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(capacity, "request_capacity", capacity.RequestCapacity())
    # 为 application 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "rate_limit_check", AsyncMock(return_value=True))
    # 为 application 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(request_audit, "emit", AsyncMock())
    # 为 application 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "build_runtime", AsyncMock(return_value={}))
    # 将 main.create_app 交还调用方，作为 application 的处理结果
    return main.create_app()


async def _borrow_connection(*args: Any, **kwargs: Any) -> dict[str, int]:
    """Simulate a gateway admission service that owns its session instead of using get_db."""
    # The unmodified SQLAlchemy checkout must be the source of the exception.
    async with database.async_session() as session:
        # 将 int、session.scalar、text 交还调用方，作为 _borrow_connection 的处理结果
        return {"value": int(await session.scalar(text("select 1")) or 0)}


@pytest.mark.parametrize("language", ["zh-CN", "en"])
async def test_get_db_pool_busy_rolls_back_and_recovers(
    application: FastAPI,
    pool_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    language: str,
) -> None:
    """A full pool becomes 503, keeps the borrowed connection, and recovers without reset."""
    # Observe actual dependency cleanup without replacing its context manager or transaction methods.
    rollback = AsyncMock(wraps=AsyncSession.rollback)
    # 为 get_db_pool_busy_rolls_back_and_recovers 准备 close 场景数据
    close = AsyncMock(wraps=AsyncSession.close)

    class ObservedSession(AsyncSession):
        """Record cleanup while retaining real SQLAlchemy session behavior."""

        async def rollback(self) -> None:
            """Record the request's failed transaction cleanup."""
            # Delegate with this session so counters cannot hide a skipped rollback.
            await rollback(self)

        async def close(self) -> None:
            """Record explicit and context-manager closes."""
            # AsyncSession permits the idempotent close used by get_db and its context manager.
            await close(self)

    # 为 get_db_pool_busy_rolls_back_and_recovers 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(database, "async_session", async_sessionmaker(pool_engine, class_=ObservedSession))

    @application.get("/test/database-pool")
    async def query(session: AsyncSession = Depends(database.get_db)) -> dict[str, int]:
        """Exercise the production yield dependency through FastAPI."""
        # This first statement borrows the request's connection from the isolated pool.
        return {"value": int(await session.scalar(text("select 1")) or 0)}

    # Pool recreation would disrupt unrelated holders; assert neither pool replacement nor disposal.
    original_pool = pool_engine.pool
    # 为 get_db_pool_busy_rolls_back_and_recovers 准备 dispose 场景数据
    dispose = Mock(wraps=original_pool.dispose)
    # 为 get_db_pool_busy_rolls_back_and_recovers 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(original_pool, "dispose", dispose)
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="https://test") as client:
        # 把资源使用限定在 pool_engine.connect() 内，退出时交还上下文管理器收尾
        async with pool_engine.connect() as holder:
            # 保留 response 的实际执行结果，供 get_db_pool_busy_rolls_back_and_recovers 核对行为
            response = await client.get("/test/database-pool", headers={"Accept-Language": language})
            # 核对 response.status_code 满足 get_db_pool_busy_rolls_back_and_recovers 的预期契约
            assert response.status_code == 503
            # 核对 response.json 满足 get_db_pool_busy_rolls_back_and_recovers 的预期契约
            assert response.json()["data"]["error_code"] == "DATABASE_POOL_BUSY"
            # 核对 get_message、response.json、language 满足 get_db_pool_busy_rolls_back_and_recovers 的预期契约
            assert response.json()["message"] == get_message("DATABASE_POOL_BUSY", lang=language)
            # 核对 response.headers 满足 get_db_pool_busy_rolls_back_and_recovers 的预期契约
            assert response.headers["retry-after"] == "1"
            # 核对 response.headers 满足 get_db_pool_busy_rolls_back_and_recovers 的预期契约
            assert response.headers["cache-control"] == "no-store"
            # 为 get_db_pool_busy_rolls_back_and_recovers 准备 trace_id 场景数据
            trace_id = assert_trace(response)
            # Existing work retains its live connection after a competing checkout fails.
            assert await holder.scalar(text("select 7")) == 7
            # 核对 pool_engine.pool、original_pool、original_pool.checkedout 满足 get_db_pool_busy_rolls_back_and_recovers 的预…
            assert pool_engine.pool is original_pool and original_pool.checkedout() == 1
            # 核对 get_db_pool_busy_rolls_back_and_recovers 的调用或失败契约，防止仅返回成功而漏验副作用
            rollback.assert_awaited_once()
            # 核对 close.await_count 满足 get_db_pool_busy_rolls_back_and_recovers 的预期契约
            assert close.await_count >= 1
            # 核对 get_db_pool_busy_rolls_back_and_recovers 的调用或失败契约，防止仅返回成功而漏验副作用
            dispose.assert_not_called()
        # Returning the holder is sufficient; there is no manual reset or application restart.
        recovered = await client.get("/test/database-pool")
        # 核对 recovered.status_code、recovered.json 满足 get_db_pool_busy_rolls_back_and_recovers 的预期契约
        assert recovered.status_code == 200 and recovered.json() == {"value": 1}
        # 核对 original_pool.checkedout 满足 get_db_pool_busy_rolls_back_and_recovers 的预期契约
        assert original_pool.checkedout() == 0
        # 核对 get_db_pool_busy_rolls_back_and_recovers 的调用或失败契约，防止仅返回成功而漏验副作用
        dispose.assert_not_called()

    # The dedicated event ties saturation to its worker, phase and trace without logging SQL or DSNs.
    messages = [record.getMessage() for record in caplog.records if "database_pool_timeout pid=" in record.getMessage()]
    # 核对 len、messages 满足 get_db_pool_busy_rolls_back_and_recovers 的预期契约
    assert len(messages) == 1
    # 核对 all、field、messages、trace_id 满足 get_db_pool_busy_rolls_back_and_recovers 的预期契约
    assert all(
        field in messages[0] for field in ("pid=", "role=gateway", trace_id, "phase=request", "wait_seconds=0.03", "pool=")
    )
    # 核对 messages 满足 get_db_pool_busy_rolls_back_and_recovers 的预期契约
    assert "select 1" not in messages[0] and "sqlite+" not in messages[0]


@pytest.mark.parametrize(("path", "protocol"), PROTOCOLS)
@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("language", ["zh-CN", "en"])
async def test_gateway_owned_session_before_upstream_returns_busy(
    application: FastAPI,
    pool_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    protocol: str,
    stream: bool,
    language: str,
) -> None:
    """Both dispatch modes use the same pre-upstream busy response for independent sessions."""
    # Only the external service is isolated; real _dispatch creates and retains its stage context.
    admission = AsyncMock(side_effect=_borrow_connection)
    # 为 gateway_owned_session_before_upstream_returns_busy 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        proxy_api,
        "GatewayOrchestrator",
        lambda runtime: SimpleNamespace(handle_non_stream=admission, open_stream=admission),
    )
    # 为 gateway_owned_session_before_upstream_returns_busy 准备 options 场景数据
    options = request_options(protocol, stream=stream)
    # 为 gateway_owned_session_before_upstream_returns_busy 准备 options['headers']['Accept-Language'] 场景数据
    options["headers"]["Accept-Language"] = language
    # 把资源使用限定在 pool_engine.connect(), httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with (
        pool_engine.connect(),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="https://test") as client,
    ):
        # 保留 response 的实际执行结果，供 gateway_owned_session_before_upstream_returns_busy 核对行为
        response = await client.post(path, **options)

    # A request asking for streaming can still receive JSON before any stream has started.
    assert response.status_code == 503
    # 核对 response.headers 满足 gateway_owned_session_before_upstream_returns_busy 的预期契约
    assert response.headers["retry-after"] == "1" and response.headers["cache-control"] == "no-store"
    # 核对 response.headers 满足 gateway_owned_session_before_upstream_returns_busy 的预期契约
    assert response.headers["x-bustoken-accounting-version"] == "1"
    # 为 gateway_owned_session_before_upstream_returns_busy 准备 failure 场景数据
    failure = response.json()["error"]
    # 核对 failure 满足 gateway_owned_session_before_upstream_returns_busy 的预期契约
    assert failure["code"] == "DATABASE_POOL_BUSY"
    # 核对 failure、get_message、language 满足 gateway_owned_session_before_upstream_returns_busy 的预期契约
    assert failure["message"] == get_message("DATABASE_POOL_BUSY", lang=language)
    # 核对 failure、protocol 满足 gateway_owned_session_before_upstream_returns_busy 的预期契约
    assert failure["type"] == ("api_error" if protocol == "anthropic_messages" else "gateway_error")
    # 依据 protocol 区分处理路径，保证 test_gateway_owned_session_before_upstream_returns_busy 只执行适用分支
    if protocol == "anthropic_messages":
        # 核对 response.json 满足 gateway_owned_session_before_upstream_returns_busy 的预期契约
        assert response.json()["type"] == "error"
    # 核对 gateway_owned_session_before_upstream_returns_busy 的调用或失败契约，防止仅返回成功而漏验副作用
    assert_trace(response)
    # 核对 gateway_owned_session_before_upstream_returns_busy 的调用或失败契约，防止仅返回成功而漏验副作用
    admission.assert_awaited_once()


@pytest.mark.parametrize("mysql_errno", [None, 1040, 1203])
@pytest.mark.parametrize("stream", [False, True])
async def test_real_upstream_boundary_prevents_retryable_settlement_response(
    application: FastAPI,
    pool_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    stream: bool,
    mysql_errno: int | None,
) -> None:
    """Actual dispatch prevents advertising a safe retry after either kind of connection pressure."""
    # Reuse the real state machine with deterministic lifecycle and upstream ports.
    lifecycle = FakeGatewayLifecycle()
    # 为 real_upstream_boundary_prevents_retryable_settlement_response 准备 upstream 场景数据
    upstream = FakeUpstream()
    # 保留 upstream.dispatch_result 的实际执行结果，供 real_upstream_boundary_prevents_retryable_settlement_response 核对行为
    upstream.dispatch_result = _evidence()
    # 为 real_upstream_boundary_prevents_retryable_settlement_response 准备 opened 场景数据
    opened = AsyncMock(return_value=object())
    # 为 real_upstream_boundary_prevents_retryable_settlement_response 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(upstream, "open_stream", opened, raising=False)
    # 为 real_upstream_boundary_prevents_retryable_settlement_response 准备 machine 场景数据
    machine = GatewayStateMachine(lifecycle, upstream)
    # The original case uses a real queue timeout; added cases preserve the exact MySQL driver identity.
    borrow = (
        _borrow_connection
        if mysql_errno is None
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else AsyncMock(
            side_effect=OperationalError(None, None, MySQLOperationalError(mysql_errno, "private driver detail"))
        )
    )

    async def dispatch(**kwargs: Any) -> None:
        """Complete the network boundary, then exhaust a subsequent database checkout."""
        # A settlement failure must see the child-task marker after PeriodicHeartbeat.wait completes.
        request, _ = await machine.admit(_admission())
        # 依据 stream 区分处理路径，保证 dispatch 只执行适用分支
        if stream:
            # 为 dispatch 准备 (_, command, _) 场景数据
            _, command, _ = await machine.prepare_stream_attempt(
                request, attempt_no=1, outbound_body={"model": "gpt-5"}, protocol="openai_chat", now=NOW
            )
            # 核对 command 满足 dispatch 的预期契约
            assert command is not None
            # 等待 machine.open_upstream_stream 完成 dispatch 此阶段的边界操作
            await machine.open_upstream_stream(command)
            # 等待 borrow 完成 dispatch 此阶段的边界操作
            await borrow()
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # Fail the actual accounting transaction after a successful upstream response.
            monkeypatch.setattr(lifecycle, "account_usage", AsyncMock(side_effect=borrow))
            # 等待 machine.dispatch_attempt 完成 dispatch 此阶段的边界操作
            await machine.dispatch_attempt(
                request,
                attempt_no=1,
                outbound_body={"model": "gpt-5"},
                protocol="openai_chat",
                final_attempt=True,
                now=NOW,
            )

    # 为 real_upstream_boundary_prevents_retryable_settlement_response 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        proxy_api,
        "GatewayOrchestrator",
        lambda runtime: SimpleNamespace(handle_non_stream=dispatch, open_stream=dispatch),
    )
    # 把资源使用限定在 pool_engine.connect(), httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with (
        pool_engine.connect(),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application, raise_app_exceptions=False), base_url="https://test"
        ) as client,
    ):
        # 保留 response 的实际执行结果，供 real_upstream_boundary_prevents_retryable_settlement_response 核对行为
        response = await client.post("/v1/chat/completions", **request_options("openai_chat", stream=stream))

    # Keep the existing failure path and responsibility records; never label it safe to repeat.
    assert response.status_code == 500 and "retry-after" not in response.headers
    # 核对 response.text 满足 real_upstream_boundary_prevents_retryable_settlement_response 的预期契约
    assert "DATABASE_POOL_BUSY" not in response.text and "DATABASE_CONNECTION_BUSY" not in response.text
    # 核对 real_upstream_boundary_prevents_retryable_settlement_response 的调用或失败契约，防止仅返回成功而漏验副作用
    assert_trace(response)
    # 核对 len、upstream.dispatch_calls、stream 满足 real_upstream_boundary_prevents_retryable_settlement_response 的预期契约
    assert len(upstream.dispatch_calls) == (0 if stream else 1)
    # 核对 opened.await_count、stream 满足 real_upstream_boundary_prevents_retryable_settlement_response 的预期契约
    assert opened.await_count == (1 if stream else 0)
    # 核对 len、lifecycle.attempts 满足 real_upstream_boundary_prevents_retryable_settlement_response 的预期契约
    assert len(lifecycle.attempts) == 1
    # 核对 next(…).may_have_consumed、next、iter、lifecycle.attempts.values 满足 real_upstream_boundary_prevents_retryable_set…
    assert next(iter(lifecycle.attempts.values())).may_have_consumed
    # Require the actual pool handler so an unrelated TypeError cannot accidentally satisfy HTTP 500.
    assert any("phase=after_upstream_or_unknown" in record.getMessage() for record in caplog.records)


@pytest.mark.parametrize("mysql_errno", [None, 1040, 1203])
@pytest.mark.parametrize(("path", "protocol"), PROTOCOLS)
async def test_pool_timeout_after_stream_start_keeps_error_event_and_cleanup(
    application: FastAPI,
    pool_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    protocol: str,
    mysql_errno: int | None,
) -> None:
    """A started stream cannot become HTTP 503 or emit a normal success terminator."""
    # A real async generator makes closing observable even if the pool fails between SSE frames.
    closed: list[bool] = []

    async def chunks() -> AsyncIterator[bytes]:
        """Emit one frame, then encounter a real checkout timeout."""
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # This syntactically valid frame passes through the production SSE tracing wrapper.
            yield b'data: {"delta":"hello"}\n\n'
            # Server refusal after headers must use the same stream cleanup as a checkout timeout.
            if mysql_errno is not None:
                # 终止 chunks 此条失败路径，将异常交给调用方决定后续处理
                raise OperationalError(None, None, MySQLOperationalError(mysql_errno, "private driver detail"))
            # 等待 _borrow_connection 完成 chunks 此阶段的边界操作
            await _borrow_connection()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # The production aclosing wrappers must finish this cleanup on failure.
            closed.append(True)

    # 保留 result 的实际执行结果，供 pool_timeout_after_stream_start_keeps_error_event_and_cleanup 核对行为
    result = SimpleNamespace(iter_bytes=chunks, status_code=200)

    async def open_stream(**kwargs: Any) -> Any:
        """Represent an already opened upstream stream without contacting a provider."""
        # The network-marker hook itself is tested with the real state machine above.
        mark_upstream_started()
        # 将 result 交还调用方，作为 open_stream 的处理结果
        return result

    # 为 pool_timeout_after_stream_start_keeps_error_event_and_cleanup 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "GatewayOrchestrator", lambda runtime: SimpleNamespace(open_stream=open_stream))
    # 把资源使用限定在 pool_engine.connect(), httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with (
        pool_engine.connect(),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="https://test") as client,
    ):
        # 保留 response 的实际执行结果，供 pool_timeout_after_stream_start_keeps_error_event_and_cleanup 核对行为
        response = await client.post(path, **request_options(protocol, stream=True))

    # Keep HTTP 200 after headers, followed by the existing protocol error and the same trace ID.
    assert response.status_code == 200 and "retry-after" not in response.headers
    # 核对 closed、response.text 满足 pool_timeout_after_stream_start_keeps_error_event_and_cleanup 的预期契约
    assert closed == [True] and "hello" in response.text
    # 核对 response.text 满足 pool_timeout_after_stream_start_keeps_error_event_and_cleanup 的预期契约
    assert "gateway_stream_failed" in response.text
    # 核对 response.text 满足 pool_timeout_after_stream_start_keeps_error_event_and_cleanup 的预期契约
    assert "DATABASE_POOL_BUSY" not in response.text and "DATABASE_CONNECTION_BUSY" not in response.text
    # 核对 response.text 满足 pool_timeout_after_stream_start_keeps_error_event_and_cleanup 的预期契约
    assert "[DONE]" not in response.text and "private" not in response.text
    # 按此处筛选与映射规则准备 events，限定后续处理的数据范围
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    # 核对 response.headers、events 满足 pool_timeout_after_stream_start_keeps_error_event_and_cleanup 的预期契约
    assert events[-1]["trace_id"] == response.headers["x-trace-id"]
    # 为 pool_timeout_after_stream_start_keeps_error_event_and_cleanup 准备 failure 场景数据
    failure = events[-1] if protocol == "openai_responses" else events[-1]["error"]
    # 核对 failure 满足 pool_timeout_after_stream_start_keeps_error_event_and_cleanup 的预期契约
    assert failure["code"] == "gateway_stream_failed"
    # 核对 pool_engine.pool.checkedout 满足 pool_timeout_after_stream_start_keeps_error_event_and_cleanup 的预期契约
    assert pool_engine.pool.checkedout() == 0


@pytest.mark.parametrize(
    "failure",
    [
        TimeoutError("unrelated socket timeout"),
        SQLAlchemyTimeoutError("unrelated timeout"),
        SQLAlchemyTimeoutError("other pool timeout", code="other"),
        OperationalError("select secret", {}, RuntimeError("lock wait timeout")),
    ],
)
async def test_unrelated_timeouts_keep_original_http_classification(
    application: FastAPI, monkeypatch: pytest.MonkeyPatch, failure: Exception
) -> None:
    """No message-text or broad timeout match may mislabel database or network failures."""
    # Throw from the same pre-upstream location used by recognized checkout errors.
    monkeypatch.setattr(proxy_api, "build_runtime", AsyncMock(side_effect=failure))
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=application, raise_app_exceptions=False), base_url="https://test"
    ) as client:
        # 保留 response 的实际执行结果，供 unrelated_timeouts_keep_original_http_classification 核对行为
        response = await client.post("/v1/chat/completions", **request_options("openai_chat"))
    # 核对 response.status_code、response.headers 满足 unrelated_timeouts_keep_original_http_classification 的预期契约
    assert response.status_code == 500 and "retry-after" not in response.headers
    # 核对 response.text 满足 unrelated_timeouts_keep_original_http_classification 的预期契约
    assert "DATABASE_POOL_BUSY" not in response.text and "secret" not in response.text


async def test_dispatch_context_isolated_between_requests_and_nested_tasks() -> None:
    """A child dispatch is visible to its own handler, but not to another request."""
    # Interleave two request scopes instead of assuming ContextVar isolation from a sequential test.
    started = asyncio.Event()
    # 为 dispatch_context_isolated_between_requests_and_nested_tasks 准备 release 场景数据
    release = asyncio.Event()

    async def first_request() -> bool:
        """Start an upstream call inside a spawned task and retain its parent's mutable state."""
        # 把资源使用限定在 gateway_dispatch_scope() 内，退出时交还上下文管理器收尾
        with gateway_dispatch_scope() as state:

            async def upstream_child() -> None:
                """Mark at the same child-task boundary used by the heartbeat wrapper."""
                # Mutating the scoped object must propagate even though setting a ContextVar would not.
                mark_upstream_started()
                # 调用 started.set 完成 upstream_child 此阶段的边界操作
                started.set()
                # 等待 release.wait 完成 upstream_child 此阶段的边界操作
                await release.wait()

            # 为 first_request 准备 task 场景数据
            task = asyncio.create_task(upstream_child())
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 等待 started.wait 完成 first_request 此阶段的边界操作
                await started.wait()
                # 核对 state.upstream_started 满足 first_request 的预期契约
                assert state.upstream_started
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 调用 release.set 完成 first_request 此阶段的边界操作
                release.set()
                # 求值 await task
                await task
            # 将 state.upstream_started 交还调用方，作为 first_request 的处理结果
            return state.upstream_started

    async def second_request() -> bool:
        """Remain before upstream while another request has already begun."""
        # 把资源使用限定在 gateway_dispatch_scope() 内，退出时交还上下文管理器收尾
        with gateway_dispatch_scope() as state:
            # 等待 started.wait 完成 second_request 此阶段的边界操作
            await started.wait()
            # 将 state.upstream_started 交还调用方，作为 second_request 的处理结果
            return state.upstream_started

    # 核对 asyncio.gather、first_request、second_request 满足 dispatch_context_isolated_between_requests_and_nested_tasks 的预期…
    assert await asyncio.gather(first_request(), second_request()) == [True, False]
    # Reset on exit, including nested scopes, prevents prior requests from contaminating later ones.
    with gateway_dispatch_scope() as outer:
        # 把资源使用限定在 gateway_dispatch_scope() 内，退出时交还上下文管理器收尾
        with gateway_dispatch_scope() as inner:
            # 调用 mark_upstream_started 完成 test_dispatch_context_isolated_between_requests_and_nested_tasks 此阶段的边界操作
            mark_upstream_started()
            # 核对 inner.upstream_started、outer.upstream_started 满足 dispatch_context_isolated_between_requests_and_nested…
            assert inner.upstream_started and not outer.upstream_started
        # 调用 mark_upstream_started 完成 test_dispatch_context_isolated_between_requests_and_nested_tasks 此阶段的边界操作
        mark_upstream_started()
        # 核对 outer.upstream_started 满足 dispatch_context_isolated_between_requests_and_nested_tasks 的预期契约
        assert outer.upstream_started
    # 把资源使用限定在 gateway_dispatch_scope() 内，退出时交还上下文管理器收尾
    with gateway_dispatch_scope() as fresh:
        # 核对 fresh.upstream_started 满足 dispatch_context_isolated_between_requests_and_nested_tasks 的预期契约
        assert not fresh.upstream_started
