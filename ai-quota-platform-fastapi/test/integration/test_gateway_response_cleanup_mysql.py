"""Real MySQL transaction ownership during repeatedly cancelled stream recovery."""

# Only an explicitly supplied loopback test endpoint is accepted; deployment settings are never a fallback.
import asyncio

# 装配 AsyncIterator 依赖，使 test_gateway_response_cleanup_mysql 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 os 依赖，使 test_gateway_response_cleanup_mysql 使用标准接口完成其职责
import os

# 装配 Any 依赖，使 test_gateway_response_cleanup_mysql 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_gateway_response_cleanup_mysql 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 uuid 依赖，使 test_gateway_response_cleanup_mysql 使用标准接口完成其职责
import uuid

# 装配 pytest 依赖，使 test_gateway_response_cleanup_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import make_url

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

# 复用真实实现 app.core.capacity，避免在本模块复制其规则
from app.core.capacity import RequestCapacity, RequestCapacityMiddleware

# 复用真实实现 app.core.database_cleanup，避免在本模块复制其规则
from app.core.database_cleanup import install_database_cancellation_cleanup

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import gateway_streaming, proxy_api

# 复用真实实现 app.domains.accounting.gateway_fakes，避免在本模块复制其规则
from app.domains.accounting.gateway_fakes import FakeGatewayLifecycle, FakeUpstream

# 复用真实实现 app.domains.accounting.gateway_heartbeat，避免在本模块复制其规则
from app.domains.accounting.gateway_heartbeat import PeriodicHeartbeat

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import AttemptLifecycleStatus, GatewayStateMachine

# 复用真实实现 test.unit.test_be08_live_gateway_stream，避免在本模块复制其规则
from test.unit.test_be08_live_gateway_stream import _live, _Upstream

# 复用真实实现 test.unit.test_gateway_state_machine，避免在本模块复制其规则
from test.unit.test_gateway_state_machine import _admission

# 复用真实实现 test.unit.test_request_body_limits，避免在本模块复制其规则
from test.unit.test_request_body_limits import scope


@pytest.fixture
async def cleanup_db() -> AsyncIterator[AsyncEngine]:
    """Own a random schema and a production-configured cancellation boundary."""
    # 读取 raw 的环境覆盖值，使部署或测试参数由调用环境明确选择
    raw = os.environ.get("PY0204_MYSQL_URL")
    # 依据 raw 区分处理路径，保证 cleanup_db 只执行适用分支
    if not raw:
        # 调用 pytest.skip 完成 cleanup_db 此阶段的边界操作
        pytest.skip("PY0204_MYSQL_URL is required for an isolated MySQL regression")
    # 为 cleanup_db 准备 url 场景数据
    url = make_url(raw)
    # 用 url.host、url.get_backend_name 守住此处前置约束，不满足合法路径时立即拒绝继续
    if url.get_backend_name() != "mysql" or url.host != "127.0.0.1":
        # 终止 cleanup_db 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("Cleanup checks require an explicit IPv4 loopback MySQL URL")
    # 为 cleanup_db 准备 schema 场景数据
    schema = "py0204_" + uuid.uuid4().hex
    # 为 cleanup_db 准备 admin 场景数据
    admin = create_async_engine(url.set(database=None), hide_parameters=True)
    # 为 cleanup_db 准备 engine 场景数据
    engine: AsyncEngine | None = None
    # 为 cleanup_db 准备 owned 场景数据
    owned = False
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # No existing schema is reused; cleanup is allowed only after our CREATE succeeds.
        async with admin.begin() as connection:
            # 等待 connection.execute 完成 cleanup_db 此阶段的边界操作
            await connection.execute(text(f"CREATE DATABASE `{schema}`"))
        # 为 cleanup_db 准备 owned 场景数据
        owned = True
        # 为 cleanup_db 准备 engine 场景数据
        engine = create_async_engine(url.set(database=schema), hide_parameters=True, pool_size=2, max_overflow=0)
        # 调用 install_database_cancellation_cleanup 完成 cleanup_db 此阶段的边界操作
        install_database_cancellation_cleanup(engine)
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        async with engine.begin() as connection:
            # This synthetic transaction marker verifies cleanup ownership, not the accounting SQL schema.
            await connection.execute(
                text("CREATE TABLE terminal_marker (id INT PRIMARY KEY, transitions INT NOT NULL)")
            )
            # 等待 connection.execute 完成 cleanup_db 此阶段的边界操作
            await connection.execute(text("INSERT INTO terminal_marker VALUES (1, 0)"))
        # 向调用方逐项交付 engine
        yield engine
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Dispose our connections before dropping only the schema created by this fixture.
        if engine is not None:
            # 完成 engine.dispose 的资源收尾，避免 cleanup_db 结束后继续占用该资源
            await engine.dispose()
        # 依据 owned 区分处理路径，保证 cleanup_db 只执行适用分支
        if owned:
            # 将数据库操作限定在 admin.begin() 的生命周期内，由上下文完成退出处理
            async with admin.begin() as connection:
                # 等待 connection.execute 完成 cleanup_db 此阶段的边界操作
                await connection.execute(text(f"DROP DATABASE `{schema}`"))
        # 完成 admin.dispose 的资源收尾，避免 cleanup_db 结束后继续占用该资源
        await admin.dispose()


@pytest.mark.parametrize("spec", ["2.3", "2.4"])
async def test_three_rounds_keep_unknown_and_return_real_connection(
    cleanup_db: AsyncEngine, monkeypatch: pytest.MonkeyPatch, spec: str
) -> None:
    """Join a real terminal transaction, preserve unknown responsibility and reuse the same pool."""
    # 为 three_rounds_keep_unknown_and_return_real_connection 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway_streaming, "stream_output_validation_enabled", AsyncMock(return_value=False))
    # 为 three_rounds_keep_unknown_and_return_real_connection 准备 sessions 场景数据
    sessions = async_sessionmaker(cleanup_db)
    # 逐轮处理 range，使 test_three_rounds_keep_unknown_and_return_real_connection 按声明的范围推进
    for round_no in range(3):
        # The real state machine interprets cancellation evidence; its lifecycle store is a controlled fake.
        lifecycle, port = FakeGatewayLifecycle(), FakeUpstream()
        # 为 three_rounds_keep_unknown_and_return_real_connection 准备 machine 场景数据
        machine = GatewayStateMachine(lifecycle, port)
        # 为 three_rounds_keep_unknown_and_return_real_connection 准备 (request, _) 场景数据
        request, _ = await machine.admit(_admission(key=f"cleanup-{round_no}"))
        # 为 three_rounds_keep_unknown_and_return_real_connection 准备 (attempt, _, _) 场景数据
        attempt, _, _ = await machine.prepare_stream_attempt(
            request, attempt_no=1, outbound_body={"model": "gpt-5"}, protocol="openai_chat"
        )
        # 为 three_rounds_keep_unknown_and_return_real_connection 准备 (entered, finish) 场景数据
        entered, finish = asyncio.Event(), asyncio.Event()
        # 为 three_rounds_keep_unknown_and_return_real_connection 准备 original 场景数据
        original = lifecycle.mark_unknown

        async def persist_unknown(
            *args: Any,
            entered: asyncio.Event = entered,
            finish: asyncio.Event = finish,
            original: Any = original,
            **kwargs: Any,
        ) -> Any:
            """Pause after actual SQL, before COMMIT and the in-memory lifecycle transition."""
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 等待 db.execute 完成 persist_unknown 此阶段的边界操作
                await db.execute(text("UPDATE terminal_marker SET transitions=transitions+1 WHERE id=1"))
                # 调用 entered.set 完成 persist_unknown 此阶段的边界操作
                entered.set()
                # 等待 finish.wait 完成 persist_unknown 此阶段的边界操作
                await finish.wait()
            # 将 original、args、kwargs 交还调用方，作为 persist_unknown 的处理结果
            return await original(*args, **kwargs)

        # 为 three_rounds_keep_unknown_and_return_real_connection 准备 lifecycle.mark_unknown 场景数据
        lifecycle.mark_unknown = persist_unknown
        # 为 three_rounds_keep_unknown_and_return_real_connection 准备 (live, _, limiter) 场景数据
        live, _, limiter = _live(_Upstream([b"data: one\n\n"]), machine=machine)
        # 为 three_rounds_keep_unknown_and_return_real_connection 准备 (live._request, live._attempt) 场景数据
        live._request, live._attempt = request, attempt
        # 为 three_rounds_keep_unknown_and_return_real_connection 准备 live._keepalive 场景数据
        live._keepalive = PeriodicHeartbeat(live._heartbeat, interval=3600)
        # 调用 live._keepalive.start 完成 test_three_rounds_keep_unknown_and_return_real_connection 此阶段的边界操作
        live._keepalive.start()
        # 为 three_rounds_keep_unknown_and_return_real_connection 准备 budget 场景数据
        budget = RequestCapacity()
        # 为 three_rounds_keep_unknown_and_return_real_connection 准备 request_scope 场景数据
        request_scope = scope()
        # 为 three_rounds_keep_unknown_and_return_real_connection 准备 request_scope['asgi']['spec_version'] 场景数据
        request_scope["asgi"]["spec_version"] = spec

        async def receive() -> Any:
            """Keep the listener idle while the failed send selects recovery."""
            # 等待 asyncio.Event(…).wait 完成 receive 此阶段的边界操作
            await asyncio.Event().wait()

        async def send(_message: Any) -> None:
            """Fail before iteration so the response owns unopened-stream cleanup."""
            # 终止 send 此条失败路径，将异常交给调用方决定后续处理
            raise OSError("client disconnected")

        # 为 three_rounds_keep_unknown_and_return_real_connection 准备 task 场景数据
        task = asyncio.create_task(
            RequestCapacityMiddleware(proxy_api.GatewayStreamingResponse(live, "openai_chat"), budget)(
                request_scope, receive, send
            )
        )
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # Both cancellations occur with a real checked-out transaction and an active request slot.
            await asyncio.wait_for(entered.wait(), 5)
            # 调用 task.cancel 完成 test_three_rounds_keep_unknown_and_return_real_connection 此阶段的边界操作
            task.cancel("cancel one")
            # 等待 asyncio.sleep 完成 test_three_rounds_keep_unknown_and_return_real_connection 此阶段的边界操作
            await asyncio.sleep(0)
            # 调用 task.cancel 完成 test_three_rounds_keep_unknown_and_return_real_connection 此阶段的边界操作
            task.cancel("cancel two")
            # 等待 asyncio.sleep 完成 test_three_rounds_keep_unknown_and_return_real_connection 此阶段的边界操作
            await asyncio.sleep(0)
            # 核对 cleanup_db.pool.checkedout、budget.snapshot 满足 three_rounds_keep_unknown_and_return_real_connection 的预期…
            assert cleanup_db.pool.checkedout() == 1 and budget.snapshot(32)["active"] == 1
            # 调用 finish.set 完成 test_three_rounds_keep_unknown_and_return_real_connection 此阶段的边界操作
            finish.set()
            # 等待 asyncio.wait_for 完成 test_three_rounds_keep_unknown_and_return_real_connection 此阶段的边界操作
            await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), 5)
            # 核对 cleanup_db.pool.checkedout、budget.snapshot 满足 three_rounds_keep_unknown_and_return_real_connection 的预期…
            assert cleanup_db.pool.checkedout() == 0 and budget.snapshot(32)["active"] == 0
            # 核对 lifecycle.attempts[索引].status、AttemptLifecycleStatus.UNKNOWN_USA… 满足 three_rounds_keep_unknown_and_ret…
            assert lifecycle.attempts[(request.request_id, 1)].status is AttemptLifecycleStatus.UNKNOWN_USAGE
            # 核对 lifecycle.events、request.request_id 满足 three_rounds_keep_unknown_and_return_real_connection 的预期契约
            assert f"retain:liability:{request.request_id}:1" in lifecycle.events
            # 核对 three_rounds_keep_unknown_and_return_real_connection 的调用或失败契约，防止仅返回成功而漏验副作用
            limiter.release.assert_awaited_once()
            # 核对 live._upstream.closed、live._keepalive._task.done 满足 three_rounds_keep_unknown_and_return_real_connecti…
            assert live._upstream.closed and live._keepalive._task.done()
            # Repeated closure must not repeat a committed terminal operation.
            await live.aclose()
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 核对 round_no、db.scalar、text 满足 three_rounds_keep_unknown_and_return_real_connection 的预期契约
                assert await db.scalar(text("SELECT transitions FROM terminal_marker WHERE id=1")) == round_no + 1
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 调用 finish.set 完成 test_three_rounds_keep_unknown_and_return_real_connection 此阶段的边界操作
            finish.set()
            # 等待 asyncio.gather 完成 test_three_rounds_keep_unknown_and_return_real_connection 此阶段的边界操作
            await asyncio.gather(task, return_exceptions=True)
