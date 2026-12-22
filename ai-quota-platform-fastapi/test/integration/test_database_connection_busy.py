"""MySQL connection-limit refusals share overload responses without replaying model work."""

# Use production middleware and SQLAlchemy's MySQL dialect while replacing only the network connector.
from collections.abc import AsyncIterator

# 装配 Any 依赖，使 test_database_connection_busy 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock, Mock 依赖，使 test_database_connection_busy 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Depends, FastAPI, Request

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 MySQLOperationalError 依赖，使 test_database_connection_busy 使用标准接口完成其职责
from pymysql.err import OperationalError as MySQLOperationalError

# 装配 pytest 依赖，使 test_database_connection_busy 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import OperationalError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

# Existing pool tests supply the isolated HTTP stack and keep Redis, audit storage and model I/O local.
from app.core import database

# 复用真实实现 app.core.exceptions，避免在本模块复制其规则
from app.core.exceptions import database_overload_handler

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import proxy_api

# 复用真实实现 app.i18n，避免在本模块复制其规则
from app.i18n import get_message

# 复用真实实现 test.integration.test_database_pool_busy，避免在本模块复制其规则
from test.integration.test_database_pool_busy import application as application

# 复用真实实现 test.integration.test_database_pool_busy，避免在本模块复制其规则
from test.integration.test_database_pool_busy import pool_engine as pool_engine

# 复用真实实现 test.integration.test_gateway_trace_id，避免在本模块复制其规则
from test.integration.test_gateway_trace_id import PROTOCOLS, assert_trace, request_options


# These are bounded functional checks; no actual MySQL server is contacted.
pytestmark = pytest.mark.integration


@pytest.fixture(params=[1040, 1203], ids=["server-limit", "account-limit"])
async def refused_mysql(
    application: FastAPI, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> AsyncIterator[tuple[AsyncEngine, AsyncMock, int]]:
    """Make the real MySQL dialect wrap a controlled driver refusal on checkout."""
    # Even accidental network fallback points to a closed loopback endpoint; the creator never connects.
    number = int(request.param)
    # 为 refused_mysql 准备 connector 场景数据
    connector = AsyncMock(side_effect=MySQLOperationalError(number, "private driver detail"))
    # 为 refused_mysql 准备 engine 场景数据
    engine = create_async_engine(
        "mysql+aiomysql://unused@127.0.0.1:1/unused",
        async_creator=connector,
        pool_size=1,
        max_overflow=0,
        hide_parameters=True,
    )
    # 为 refused_mysql 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(database, "engine", engine)
    # 为 refused_mysql 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(database, "async_session", async_sessionmaker(engine, expire_on_commit=False))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 (engine, connector, number)
        yield engine, connector, number
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Dispose only this fixture-owned pool after all request cleanup has completed.
        await engine.dispose()


@pytest.mark.parametrize("language", ["zh-CN", "en"])
async def test_management_connection_refusal_returns_busy(
    application: FastAPI,
    refused_mysql: tuple[AsyncEngine, AsyncMock, int],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    language: str,
) -> None:
    """A get_db checkout refusal returns localized overload metadata and releases the session."""
    # Observe pool resets while leaving the actual session and driver wrapping intact.
    engine, connector, number = refused_mysql
    # 为 management_connection_refusal_returns_busy 准备 original_pool 场景数据
    original_pool = engine.pool
    # 为 management_connection_refusal_returns_busy 准备 dispose 场景数据
    dispose = Mock(wraps=original_pool.dispose)
    # 为 management_connection_refusal_returns_busy 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(original_pool, "dispose", dispose)

    @application.get("/test/mysql-connection-limit")
    async def query(session: AsyncSession = Depends(database.get_db)) -> dict[str, int]:
        """Borrow through the production dependency; the connector refuses before SQL can run."""
        # The statement exercises normal connection checkout without contacting a real database.
        return {"value": int(await session.scalar(text("select 1")) or 0)}

    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=application, raise_app_exceptions=False), base_url="https://test"
    ) as client:
        # 保留 response 的实际执行结果，供 management_connection_refusal_returns_busy 核对行为
        response = await client.get("/test/mysql-connection-limit", headers={"Accept-Language": language})

    # Preserve language, trace and retry metadata without exposing driver details or retrying internally.
    assert response.status_code == 503
    # 核对 response.json 满足 management_connection_refusal_returns_busy 的预期契约
    assert response.json()["data"]["error_code"] == "DATABASE_CONNECTION_BUSY"
    # 核对 get_message、response.json、language 满足 management_connection_refusal_returns_busy 的预期契约
    assert response.json()["message"] == get_message("DATABASE_CONNECTION_BUSY", lang=language)
    # 核对 response.headers 满足 management_connection_refusal_returns_busy 的预期契约
    assert response.headers["retry-after"] == "1" and response.headers["cache-control"] == "no-store"
    # 为 management_connection_refusal_returns_busy 准备 trace_id 场景数据
    trace_id = assert_trace(response)
    # 核对 response.text 满足 management_connection_refusal_returns_busy 的预期契约
    assert "private" not in response.text
    # 核对 management_connection_refusal_returns_busy 的调用或失败契约，防止仅返回成功而漏验副作用
    connector.assert_awaited_once()
    # 核对 engine.pool、original_pool、original_pool.checkedout 满足 management_connection_refusal_returns_busy 的预期契约
    assert engine.pool is original_pool and original_pool.checkedout() == 0
    # 核对 management_connection_refusal_returns_busy 的调用或失败契约，防止仅返回成功而漏验副作用
    dispose.assert_not_called()
    # Capacity diagnostics come from in-memory counters, never another connection or exception text.
    messages = [
        record.getMessage() for record in caplog.records if "database_connection_limit pid=" in record.getMessage()
    ]
    # 核对 len、messages 满足 management_connection_refusal_returns_busy 的预期契约
    assert len(messages) == 1
    # 核对 all、value、messages、trace_id、number 满足 management_connection_refusal_returns_busy 的预期契约
    assert all(value in messages[0] for value in (trace_id, "phase=request", f"mysql_errno={number}", "pool="))
    # 核对 messages 满足 management_connection_refusal_returns_busy 的预期契约
    assert "private" not in messages[0] and "mysql+aiomysql" not in messages[0]


@pytest.mark.parametrize(("path", "protocol"), PROTOCOLS)
@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("language", ["zh-CN", "en"])
async def test_gateway_connection_refusal_before_upstream_returns_busy(
    application: FastAPI,
    refused_mysql: tuple[AsyncEngine, AsyncMock, int],
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    protocol: str,
    stream: bool,
    language: str,
) -> None:
    """Both gateway modes fail safely during their own database checkout before model dispatch."""
    # Runtime construction owns a session here, covering paths outside the get_db dependency.
    engine, connector, _ = refused_mysql

    async def runtime() -> dict[str, Any]:
        """Use a real AsyncSession and let SQLAlchemy wrap the controlled MySQL refusal."""
        # No orchestrator can be constructed until this database step succeeds.
        async with database.async_session() as session:
            # 等待 session.execute 完成 runtime 此阶段的边界操作
            await session.execute(text("select 1"))
        # 将 此分支约定的值 交还调用方，作为 runtime 的处理结果
        return {}

    # 为 gateway_connection_refusal_before_upstream_returns_busy 准备 orchestrator 场景数据
    orchestrator = Mock(side_effect=AssertionError("upstream must not start"))
    # 为 gateway_connection_refusal_before_upstream_returns_busy 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "build_runtime", runtime)
    # 为 gateway_connection_refusal_before_upstream_returns_busy 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "GatewayOrchestrator", orchestrator)
    # 为 gateway_connection_refusal_before_upstream_returns_busy 准备 options 场景数据
    options = request_options(protocol, stream=stream)
    # 为 gateway_connection_refusal_before_upstream_returns_busy 准备 options['headers']['Accept-Language'] 场景数据
    options["headers"]["Accept-Language"] = language
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=application, raise_app_exceptions=False), base_url="https://test"
    ) as client:
        # 保留 response 的实际执行结果，供 gateway_connection_refusal_before_upstream_returns_busy 核对行为
        response = await client.post(path, **options)

    # A requested stream can receive JSON before SSE starts, with the original protocol envelope.
    assert response.status_code == 503
    # 核对 response.headers 满足 gateway_connection_refusal_before_upstream_returns_busy 的预期契约
    assert response.headers["retry-after"] == "1" and response.headers["cache-control"] == "no-store"
    # 为 gateway_connection_refusal_before_upstream_returns_busy 准备 failure 场景数据
    failure = response.json()["error"]
    # 核对 failure 满足 gateway_connection_refusal_before_upstream_returns_busy 的预期契约
    assert failure["code"] == "DATABASE_CONNECTION_BUSY"
    # 核对 failure、get_message、language 满足 gateway_connection_refusal_before_upstream_returns_busy 的预期契约
    assert failure["message"] == get_message("DATABASE_CONNECTION_BUSY", lang=language)
    # 核对 failure、protocol 满足 gateway_connection_refusal_before_upstream_returns_busy 的预期契约
    assert failure["type"] == ("api_error" if protocol == "anthropic_messages" else "gateway_error")
    # 依据 protocol 区分处理路径，保证 test_gateway_connection_refusal_before_upstream_returns_busy 只执行适用分支
    if protocol == "anthropic_messages":
        # 核对 response.json 满足 gateway_connection_refusal_before_upstream_returns_busy 的预期契约
        assert response.json()["type"] == "error"
    # 核对 gateway_connection_refusal_before_upstream_returns_busy 的调用或失败契约，防止仅返回成功而漏验副作用
    assert_trace(response)
    # 核对 response.text 满足 gateway_connection_refusal_before_upstream_returns_busy 的预期契约
    assert "private" not in response.text
    # 核对 gateway_connection_refusal_before_upstream_returns_busy 的调用或失败契约，防止仅返回成功而漏验副作用
    connector.assert_awaited_once()
    # 核对 gateway_connection_refusal_before_upstream_returns_busy 的调用或失败契约，防止仅返回成功而漏验副作用
    orchestrator.assert_not_called()
    # 核对 engine.pool.checkedout 满足 gateway_connection_refusal_before_upstream_returns_busy 的预期契约
    assert engine.pool.checkedout() == 0


# Similar text or numbers from unrelated drivers must not widen the approved classification.
@pytest.mark.parametrize(
    "failure",
    [
        *[
            OperationalError(None, None, MySQLOperationalError(number, "private driver detail"))
            for number in (1045, 1205, 1213, 2003, 2013)
        ],
        OperationalError(None, None, MySQLOperationalError("1040", "private driver detail")),
        OperationalError(None, None, MySQLOperationalError()),
        OperationalError(None, None, RuntimeError(1040, "private driver detail")),
        OperationalError(None, None, MySQLOperationalError(9999, "Too many connections")),
    ],
)
async def test_other_driver_failures_keep_server_error(
    application: FastAPI, monkeypatch: pytest.MonkeyPatch, failure: Exception
) -> None:
    """Authentication, lock, network and unrecognized driver errors retain the original response."""
    # Throw at the same pre-upstream boundary so only classification explains the different status.
    monkeypatch.setattr(proxy_api, "build_runtime", AsyncMock(side_effect=failure))
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=application, raise_app_exceptions=False), base_url="https://test"
    ) as client:
        # 保留 response 的实际执行结果，供 other_driver_failures_keep_server_error 核对行为
        response = await client.post("/v1/chat/completions", **request_options("openai_chat"))
    # 核对 response.status_code、response.headers 满足 other_driver_failures_keep_server_error 的预期契约
    assert response.status_code == 500 and "retry-after" not in response.headers
    # 核对 response.text 满足 other_driver_failures_keep_server_error 的预期契约
    assert "DATABASE_CONNECTION_BUSY" not in response.text and "private" not in response.text


async def test_unknown_gateway_stage_does_not_advertise_retry(
    refused_mysql: tuple[AsyncEngine, AsyncMock, int], caplog: pytest.LogCaptureFixture
) -> None:
    """A recognized refusal without a dispatch context remains conservatively non-retryable."""
    # The handler must not assume that a missing request-local marker means upstream has not started.
    _, connector, number = refused_mysql
    # 为 unknown_gateway_stage_does_not_advertise_retry 准备 request 场景数据
    request = Request({"type": "http", "method": "POST", "path": "/v1/chat/completions", "headers": []})
    # 为 unknown_gateway_stage_does_not_advertise_retry 准备 failure 场景数据
    failure = OperationalError(None, None, MySQLOperationalError(number, "private driver detail"))
    # 保留 response 的实际执行结果，供 unknown_gateway_stage_does_not_advertise_retry 核对行为
    response = await database_overload_handler(request, failure)
    # 核对 response.status_code、response.headers 满足 unknown_gateway_stage_does_not_advertise_retry 的预期契约
    assert response.status_code == 500 and "retry-after" not in response.headers
    # 核对 unknown_gateway_stage_does_not_advertise_retry 的调用或失败契约，防止仅返回成功而漏验副作用
    connector.assert_not_awaited()
    # 核对 any、record、caplog.records、record.getMessage 满足 unknown_gateway_stage_does_not_advertise_retry 的预期契约
    assert any("phase=after_upstream_or_unknown" in record.getMessage() for record in caplog.records)
