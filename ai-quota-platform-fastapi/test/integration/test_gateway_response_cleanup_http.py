"""Real TCP disconnects return gateway-owned HTTP connections over repeated requests."""

# Both provider and gateway endpoints are inert routes on one owned loopback listener.
import asyncio

# 装配 AsyncIterator 依赖，使 test_gateway_response_cleanup_http 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 socket 依赖，使 test_gateway_response_cleanup_http 使用标准接口完成其职责
import socket

# 装配 Any 依赖，使 test_gateway_response_cleanup_http 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_gateway_response_cleanup_http 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import StreamingResponse

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_gateway_response_cleanup_http 使用标准接口完成其职责
import pytest

# 装配 uvicorn 依赖，使 test_gateway_response_cleanup_http 使用标准接口完成其职责
import uvicorn

# 复用真实实现 app.core.capacity，避免在本模块复制其规则
from app.core.capacity import RequestCapacity, RequestCapacityMiddleware

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import gateway_streaming, proxy_api

# 复用真实实现 app.domains.accounting.upstream_http，避免在本模块复制其规则
from app.domains.accounting.upstream_http import ProductionHttpByteStream

# 复用真实实现 test.unit.test_be08_live_gateway_stream，避免在本模块复制其规则
from test.unit.test_be08_live_gateway_stream import _live


@pytest.mark.parametrize("first_chunk", [False, True])
async def test_real_tcp_disconnect_returns_upstream_pool_three_times(
    monkeypatch: pytest.MonkeyPatch, first_chunk: bool
) -> None:
    """Disconnect before/during output, without GC or server restart, and reclaim the real upstream socket."""
    # 为 real_tcp_disconnect_returns_upstream_pool_three_times 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway_streaming, "stream_output_validation_enabled", AsyncMock(return_value=False))
    # 为 real_tcp_disconnect_returns_upstream_pool_three_times 准备 provider_closed 场景数据
    provider_closed = 0
    # 为 real_tcp_disconnect_returns_upstream_pool_three_times 准备 streams 场景数据
    streams: list[tuple[Any, Any, Any]] = []
    # 为 real_tcp_disconnect_returns_upstream_pool_three_times 准备 budget 场景数据
    budget = RequestCapacity()
    # 为 real_tcp_disconnect_returns_upstream_pool_three_times 准备 app 场景数据
    app = FastAPI()

    async def provider_bytes() -> AsyncIterator[bytes]:
        """Send one optional event, then wait indefinitely for the gateway to close the TCP stream."""
        # 复用并允许修改外层函数的状态 provider_closed
        nonlocal provider_closed
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 依据 first_chunk 区分处理路径，保证 provider_bytes 只执行适用分支
            if first_chunk:
                # 向调用方逐项交付 b'data: {"choices":[]}\n\n'
                yield b'data: {"choices":[]}\n\n'
            # 等待 asyncio.Event(…).wait 完成 provider_bytes 此阶段的边界操作
            await asyncio.Event().wait()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 推进 provider_closed 的累计状态，让后续判定包含本轮处理结果
            provider_closed += 1

    @app.get("/provider")
    async def provider() -> StreamingResponse:
        """Keep the external upstream dependency inside the owned test server."""
        # 将 StreamingResponse、provider_bytes 交还调用方，作为 provider 的处理结果
        return StreamingResponse(provider_bytes(), media_type="text/event-stream")

    # Bind port zero ourselves, so Uvicorn cannot race another process for a selected port.
    listener = socket.socket()
    # 调用 listener.bind 完成 test_real_tcp_disconnect_returns_upstream_pool_three_times 此阶段的边界操作
    listener.bind(("127.0.0.1", 0))
    # 调用 listener.listen 完成 test_real_tcp_disconnect_returns_upstream_pool_three_times 此阶段的边界操作
    listener.listen()
    # 为 real_tcp_disconnect_returns_upstream_pool_three_times 准备 base_url 场景数据
    base_url = f"http://127.0.0.1:{listener.getsockname()[1]}"
    # 把资源使用限定在 httpx.AsyncClient(base_url=base_url, timeout=2) 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(base_url=base_url, timeout=2) as upstream_client:

        @app.get("/gateway")
        async def gateway() -> proxy_api.GatewayStreamingResponse:
            """Use the production HTTP stream, gateway relay and ASGI response together."""
            # 为 gateway 准备 raw 场景数据
            raw = await upstream_client.send(upstream_client.build_request("GET", "/provider"), stream=True)
            # 为 gateway 准备 upstream 场景数据
            upstream = ProductionHttpByteStream(response=raw, protocol="openai_chat", max_response_bytes=1024)
            # 为 gateway 准备 (live, machine, limiter) 场景数据
            live, machine, limiter = _live(upstream)
            # 调用 live._keepalive.start 完成 gateway 此阶段的边界操作
            live._keepalive.start()
            # 通过 streams.append 维护 gateway 的阶段集合，使后续成员处理基于最新状态
            streams.append((live, machine, limiter))
            # 将 proxy_api.GatewayStreamingResponse、live 交还调用方，作为 gateway 的处理结果
            return proxy_api.GatewayStreamingResponse(live, "openai_chat")

        # Only gateway requests use this isolated counter; the provider socket is measured by HTTPX's real pool.
        async def served(scope: Any, receive: Any, send: Any) -> None:
            """Keep the two traffic roles separate while retaining real ASGI/server behavior."""
            # 依据 scope.get 区分处理路径，保证 served 只执行适用分支
            if scope.get("path") == "/gateway":
                # 等待 RequestCapacityMiddleware(…) 完成 served 此阶段的边界操作
                await RequestCapacityMiddleware(app, budget)(scope, receive, send)
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 等待 app 完成 served 此阶段的边界操作
                await app(scope, receive, send)

        # 为 real_tcp_disconnect_returns_upstream_pool_three_times 准备 server 场景数据
        server = uvicorn.Server(
            uvicorn.Config(served, log_level="critical", lifespan="off", timeout_graceful_shutdown=2)
        )
        # 为 real_tcp_disconnect_returns_upstream_pool_three_times 准备 task 场景数据
        task = asyncio.create_task(server.serve(sockets=[listener]))
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # Startup and recovery have finite assertions; neither loop generates a performance workload.
            async with asyncio.timeout(5):
                # 逐轮处理 server.started，使 test_real_tcp_disconnect_returns_upstream_pool_three_times 按声明的范围推进
                while not server.started:
                    # 核对 task.done 满足 real_tcp_disconnect_returns_upstream_pool_three_times 的预期契约
                    assert not task.done()
                    # 等待 asyncio.sleep 完成 test_real_tcp_disconnect_returns_upstream_pool_three_times 此阶段的边界操作
                    await asyncio.sleep(0.01)
            # 把资源使用限定在 httpx.AsyncClient(base_url=base_url, timeout=2) 内，退出时交还上下文管理器收尾
            async with httpx.AsyncClient(base_url=base_url, timeout=2) as client:
                # 逐轮处理 range，使 test_real_tcp_disconnect_returns_upstream_pool_three_times 按声明的范围推进
                for round_no in range(3):
                    # 把资源使用限定在 client.stream('GET', '/gateway') 内，退出时交还上下文管理器收尾
                    async with client.stream("GET", "/gateway") as response:
                        # 核对 response.status_code 满足 real_tcp_disconnect_returns_upstream_pool_three_times 的预期契约
                        assert response.status_code == 200
                        # 依据 first_chunk 区分处理路径，保证 test_real_tcp_disconnect_returns_upstream_pool_three_times 只执行适用分支
                        if first_chunk:
                            # 核对 anext、response.aiter_bytes 满足 real_tcp_disconnect_returns_upstream_pool_three_times 的预…
                            assert await anext(response.aiter_bytes()) == b'data: {"choices":[]}\n\n'
                    # A real client TCP close must release the provider socket and request slot without GC.
                    async with asyncio.timeout(3):
                        # 逐轮处理 provider_closed、round_no、budget.snapshot，使 test_real_tcp_disconnect_returns_upstream_poo…
                        while provider_closed != round_no + 1 or budget.snapshot(32)["active"]:
                            # 等待 asyncio.sleep 完成 test_real_tcp_disconnect_returns_upstream_pool_three_times 此阶段的边界操作
                            await asyncio.sleep(0.01)
                    # 为 real_tcp_disconnect_returns_upstream_pool_three_times 准备 (live, machine, limiter) 场景数据
                    live, machine, limiter = streams[-1]
                    # 核对 live._upstream._response.is_closed 满足 real_tcp_disconnect_returns_upstream_pool_three_times 的预…
                    assert live._upstream._response.is_closed
                    # 核对 live._close_task.done、live._keepalive._task.done 满足 real_tcp_disconnect_returns_upstream_pool_…
                    assert live._close_task.done() and live._keepalive._task.done()
                    # 核对 real_tcp_disconnect_returns_upstream_pool_three_times 的调用或失败契约，防止仅返回成功而漏验副作用
                    machine.disconnect_stream_attempt.assert_awaited_once()
                    # 核对 real_tcp_disconnect_returns_upstream_pool_three_times 的调用或失败契约，防止仅返回成功而漏验副作用
                    machine.complete_stream_attempt.assert_not_awaited()
                    # 核对 real_tcp_disconnect_returns_upstream_pool_three_times 的调用或失败契约，防止仅返回成功而漏验副作用
                    limiter.release.assert_awaited_once()
                    # 核对 upstream_client._transport._pool.connections 满足 real_tcp_disconnect_returns_upstream_pool_thre…
                    assert not upstream_client._transport._pool.connections
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Close only our listener and server, including an assertion failure during a live stream.
            server.should_exit = True
            # 等待 asyncio.wait_for 完成 test_real_tcp_disconnect_returns_upstream_pool_three_times 此阶段的边界操作
            await asyncio.wait_for(task, 5)
            # 完成 listener.close 的资源收尾，避免 test_real_tcp_disconnect_returns_upstream_pool_three_times 结束后继续占用该资源
            listener.close()
