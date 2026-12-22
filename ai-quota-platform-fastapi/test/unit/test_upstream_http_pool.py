"""上游共享 HTTP 池的本地功能回归；仅使用内存替身和回环端口。"""

# 用可控的小规模并发验证资源所有权，不依赖数据库、Redis 或真实供应商。
import asyncio

# 装配 AsyncIterator 依赖，使 test_upstream_http_pool 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 asynccontextmanager, suppress 依赖，使 test_upstream_http_pool 使用标准接口完成其职责
from contextlib import asynccontextmanager, suppress

# 装配 replace 依赖，使 test_upstream_http_pool 使用标准接口完成其职责
from dataclasses import replace

# 装配 UTC, datetime, timedelta 依赖，使 test_upstream_http_pool 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 json 依赖，使 test_upstream_http_pool 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_upstream_http_pool 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_upstream_http_pool 使用标准接口完成其职责
from typing import Any

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import ValidationError

# 装配 pytest 依赖，使 test_upstream_http_pool 使用标准接口完成其职责
import pytest

# 复用生产客户端构造和已有绑定夹具，确保测试覆盖实际派发代码。
from app.core.config import Settings, settings

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import (
    ConsumptionDisposition,
    UpstreamDispatchCommand,
    UpstreamDispatchError,
)

# 复用真实实现 app.domains.accounting.upstream_http，避免在本模块复制其规则
from app.domains.accounting.upstream_http import ProductionHttpByteStream, ProductionHttpUpstream

# 复用真实实现 app.utils，避免在本模块复制其规则
from app.utils import upstream_client

# 复用真实实现 test.unit.test_be08_gateway_adapters，避免在本模块复制其规则
from test.unit.test_be08_gateway_adapters import command, upstream_with_transport


@pytest.mark.parametrize(
    "values",
    [
        {"UPSTREAM_HTTP_MAX_CONNECTIONS": 0},
        {"UPSTREAM_HTTP_MAX_KEEPALIVE_CONNECTIONS": -1},
        {"UPSTREAM_HTTP_MAX_CONNECTIONS": 1, "UPSTREAM_HTTP_MAX_KEEPALIVE_CONNECTIONS": 2},
        {"UPSTREAM_HTTP_KEEPALIVE_EXPIRY": 0},
        {"UPSTREAM_HTTP_KEEPALIVE_EXPIRY": float("inf")},
        {"UPSTREAM_HTTP_POOL_TIMEOUT": 0},
        {"UPSTREAM_HTTP_POOL_TIMEOUT": 301},
        {"UPSTREAM_HTTP_POOL_TIMEOUT": float("nan")},
    ],
)
def test_pool_rejects_invalid_settings(values: dict[str, float]) -> None:
    """错误容量和无限等待必须在配置加载时拒绝。"""
    # 不读取本机 .env 的敏感配置，直接验证字段与跨字段约束。
    with pytest.raises(ValidationError):
        # 调用 Settings 完成 test_pool_rejects_invalid_settings 此阶段的边界操作
        Settings(_env_file=None, **values)


def test_pool_reads_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """四项参数可以通过环境变量覆盖，0 个空闲连接是合法配置。"""
    # 使用不同于默认值的参数，防止仅检查声明而漏掉实际环境加载。
    values = {
        "UPSTREAM_HTTP_MAX_CONNECTIONS": "4",
        "UPSTREAM_HTTP_MAX_KEEPALIVE_CONNECTIONS": "0",
        "UPSTREAM_HTTP_KEEPALIVE_EXPIRY": "12.5",
        "UPSTREAM_HTTP_POOL_TIMEOUT": "2.5",
    }
    # 逐轮处理 values.items，使 test_pool_reads_environment 按声明的范围推进
    for key, value in values.items():
        # 为 pool_reads_environment 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setenv(key, value)
    # 为 pool_reads_environment 准备 configured 场景数据
    configured = Settings(_env_file=None)
    # 核对 all、getattr、configured、key、float 满足 pool_reads_environment 的预期契约
    assert all(getattr(configured, key) == float(value) for key, value in values.items())


async def test_worker_lifespan_owns_one_client(monkeypatch: pytest.MonkeyPatch) -> None:
    """跨请求复用；失败退出关闭，后续启动不能借用旧池。"""
    # 替换唯一的网络构造点，生命周期逻辑保持生产实现。
    original = upstream_client.create_upstream_client
    # 为 worker_lifespan_owns_one_client 准备 clients 场景数据
    clients: list[httpx.AsyncClient] = []

    def create() -> httpx.AsyncClient:
        """记录每次 worker 生命周期创建的客户端。"""
        # MockTransport 不建立任何套接字，关闭状态仍由真实 AsyncClient 管理。
        client = original(transport=httpx.MockTransport(lambda _: httpx.Response(200, json={})))
        # 通过 clients.append 维护 create 的阶段集合，使后续成员处理基于最新状态
        clients.append(client)
        # 将 client 交还调用方，作为 create 的处理结果
        return client

    # 为 worker_lifespan_owns_one_client 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(upstream_client, "create_upstream_client", create)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 worker_lifespan_owns_one_client 通过
    with pytest.raises(RuntimeError, match="outside"):
        # 调用 upstream_client.get_upstream_client 完成 test_worker_lifespan_owns_one_client 此阶段的边界操作
        upstream_client.get_upstream_client()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 worker_lifespan_owns_one_client 通过
    with pytest.raises(RuntimeError, match="startup failed"):
        # 把资源使用限定在 upstream_client.upstream_http_lifespan() 内，退出时交还上下文管理器收尾
        async with upstream_client.upstream_http_lifespan() as client:
            # 核对 client、upstream_client.get_upstream_client 满足 worker_lifespan_owns_one_client 的预期契约
            assert upstream_client.get_upstream_client() is client
            # 核对 client、upstream_client.get_upstream_client 满足 worker_lifespan_owns_one_client 的预期契约
            assert upstream_client.get_upstream_client() is client
            # 重复所有者被拒绝，不能替换仍在服务请求的客户端。
            with pytest.raises(RuntimeError, match="already initialized"):
                # 把资源使用限定在 upstream_client.upstream_http_lifespan() 内，退出时交还上下文管理器收尾
                async with upstream_client.upstream_http_lifespan():
                    # 核对 worker_lifespan_owns_one_client 的调用或失败契约，防止仅返回成功而漏验副作用
                    pytest.fail("duplicate owner was accepted")
            # 终止 test_worker_lifespan_owns_one_client 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("startup failed")
    # 核对 clients[索引].is_closed、clients 满足 worker_lifespan_owns_one_client 的预期契约
    assert clients[0].is_closed
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 worker_lifespan_owns_one_client 通过
    with pytest.raises(RuntimeError, match="outside"):
        # 调用 upstream_client.get_upstream_client 完成 test_worker_lifespan_owns_one_client 此阶段的边界操作
        upstream_client.get_upstream_client()
    # 把资源使用限定在 upstream_client.upstream_http_lifespan() 内，退出时交还上下文管理器收尾
    async with upstream_client.upstream_http_lifespan() as restarted:
        # 核对 restarted、clients 满足 worker_lifespan_owns_one_client 的预期契约
        assert restarted is not clients[0]
    # 核对 restarted.is_closed、len、clients 满足 worker_lifespan_owns_one_client 的预期契约
    assert len(clients) == 2 and restarted.is_closed


async def test_identity_cookie_and_timeout_are_per_request(monkeypatch: pytest.MonkeyPatch) -> None:
    """多租户账号并发和同会话续轮均不共享身份、Cookie 或超时设置。"""
    # 使用同一源站，使 Set-Cookie 若被错误保存就会污染下一轮账号请求。
    seen: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        """交错执行请求并返回模拟上游会话 Cookie。"""
        # 主动让出控制权，暴露误写 client.headers/client.timeout 带来的串用。
        await asyncio.sleep(0)
        # 通过 seen.append 维护 handler 的阶段集合，使后续成员处理基于最新状态
        seen.append(request)
        if request.headers["accept"] == "text/event-stream":
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream", "set-cookie": "upstream_session=private; Path=/"},
                content=b'data: {"usage":{"prompt_tokens":1,"completion_tokens":1}}\n\ndata: [DONE]\n\n',
            )
        return httpx.Response(
            200,
            json={"usage": {"prompt_tokens": 1, "completion_tokens": 1}},
            headers={"set-cookie": "upstream_session=private; Path=/"},
        )

    # 把资源使用限定在 upstream_client.create_upstream_client(transport=… 内，退出时交还上下文管理器收尾
    async with upstream_client.create_upstream_client(transport=httpx.MockTransport(handler)) as client:
        # 为 identity_cookie_and_timeout_are_per_request 准备 adapter 场景数据
        adapter = upstream_with_transport(monkeypatch, handler, client=client)

        async def binding(
            dispatch: UpstreamDispatchCommand,
        ) -> tuple[SimpleNamespace, SimpleNamespace, SimpleNamespace, SimpleNamespace]:
            """按已选定账号构造独立的凭据和供应商超时。"""
            # 不在共享客户端上保存任何企业、账号或会话属性。
            provider = SimpleNamespace(
                id=dispatch.provider_id,
                api_base_url="https://api.example.test",
                builtin_provider_code="opencode_go",
                request_timeout_ms=1000 * dispatch.provider_account_id,
                adapter_config={},
            )
            # 为 binding 准备 account 场景数据
            account = SimpleNamespace(
                id=dispatch.provider_account_id, enterprise_id=dispatch.enterprise_id,
                base_url=None, availability_mode=None, quota_source_id=None,
            )
            # 为 binding 准备 model 场景数据
            model = SimpleNamespace(model_name="provider-model")
            # 为 binding 准备 credential 场景数据
            credential = SimpleNamespace(
                headers={"authorization": f"Bearer account-{dispatch.provider_account_id}"},
                query={"key": str(dispatch.provider_account_id)},
            )
            # 将 provider、account、model、credential 交还调用方，作为 binding 的处理结果
            return provider, account, model, credential, None

        # 为 identity_cookie_and_timeout_are_per_request 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(adapter, "_load_binding", binding)
        # 按此处筛选与映射规则准备 commands，限定后续处理的数据范围
        commands = [
            replace(
                command(),
                enterprise_id=account,
                provider_account_id=account,
                request_id=f"round-{round_no}-{account}",
                upstream_idempotency_key=f"idem-{round_no}-{account}",
                coding_session=f"session-{account}",
            )
            for round_no in (1, 2)
            for account in (1, 2)
        ]

        async def send(dispatch: UpstreamDispatchCommand, streaming: bool) -> None:
            """两种派发模式共用客户端，各自释放响应。"""
            # 读完流后再关闭，验证正常清理不会关闭其他在途请求的客户端。
            if streaming:
                # 为 send 准备 stream 场景数据
                stream = await adapter.open_stream(dispatch)
                # 逐轮处理 stream.iter_bytes，使 send 按声明的范围推进
                async for _ in stream.iter_bytes():
                    # 此分支无需额外操作，保留合法的空语句体
                    pass
                # 完成 stream.aclose 的资源收尾，避免 send 结束后继续占用该资源
                await stream.aclose()
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 等待 adapter.dispatch 完成 send 此阶段的边界操作
                await adapter.dispatch(dispatch)

        # 第二轮在收到第一轮 Set-Cookie 后启动，覆盖跨请求残留而不仅是并发竞争。
        for offset in (0, 2):
            # 等待 asyncio.gather 完成 test_identity_cookie_and_timeout_are_per_request 此阶段的边界操作
            await asyncio.gather(send(commands[offset], False), send(commands[offset + 1], True))
        # 核对 len、seen 满足 identity_cookie_and_timeout_are_per_request 的预期契约
        assert len(seen) == 4
        # 逐轮处理 seen，使 test_identity_cookie_and_timeout_are_per_request 按声明的范围推进
        for request in seen:
            # 为 identity_cookie_and_timeout_are_per_request 准备 account 场景数据
            account = int(request.url.params["key"])
            # 核对 request.headers、account 满足 identity_cookie_and_timeout_are_per_request 的预期契约
            assert request.headers["authorization"] == f"Bearer account-{account}"
            # 核对 request.headers、account 满足 identity_cookie_and_timeout_are_per_request 的预期契约
            assert request.headers["x-opencode-session"] == f"session-{account}"
            # 核对 request.headers 满足 identity_cookie_and_timeout_are_per_request 的预期契约
            assert "cookie" not in request.headers
            # 核对 account、request.extensions 满足 identity_cookie_and_timeout_are_per_request 的预期契约
            assert request.extensions["timeout"]["read"] == account
            # 核对 min、settings.UPSTREAM_HTTP_POOL_TIMEOUT、account、request.extensio… 满足 identity_cookie_and_timeout_are_p…
            assert request.extensions["timeout"]["pool"] == min(settings.UPSTREAM_HTTP_POOL_TIMEOUT, account)
        # 核对 client.is_closed、len、client.cookies 满足 identity_cookie_and_timeout_are_per_request 的预期契约
        assert len(client.cookies) == 0 and not client.is_closed
        # 核对 client.headers 满足 identity_cookie_and_timeout_are_per_request 的预期契约
        assert "authorization" not in client.headers and "x-opencode-session" not in client.headers


@pytest.mark.parametrize("streaming", [False, True])
async def test_pool_wait_respects_remaining_deadline(monkeypatch: pytest.MonkeyPatch, streaming: bool) -> None:
    """5 秒池等待不能越过更短的请求剩余预算。"""
    # 请求已接近 deadline，但不实际睡眠，只检查传入 HTTPX 的独立超时。
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        """捕获生产派发实际传入的 timeout 扩展。"""
        # 返回空响应即可；本例只验证发出请求前的预算收敛。
        seen.append(request.extensions["timeout"])
        # 将 httpx.Response 交还调用方，作为 handler 的处理结果
        if streaming:
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=b"data: [DONE]\n\n")
        return httpx.Response(200, json={})

    # 把资源使用限定在 upstream_client.create_upstream_client(transport=… 内，退出时交还上下文管理器收尾
    async with upstream_client.create_upstream_client(transport=httpx.MockTransport(handler)) as client:
        # 为 pool_wait_respects_remaining_deadline 准备 adapter 场景数据
        adapter = upstream_with_transport(monkeypatch, handler, client=client)
        # 为 pool_wait_respects_remaining_deadline 准备 dispatch 场景数据
        dispatch = replace(command(), deadline=datetime.now(UTC) + timedelta(seconds=0.5))
        # 依据 streaming 区分处理路径，保证 test_pool_wait_respects_remaining_deadline 只执行适用分支
        if streaming:
            # 为 pool_wait_respects_remaining_deadline 准备 stream 场景数据
            stream = await adapter.open_stream(dispatch)
            # 完成 stream.aclose 的资源收尾，避免 test_pool_wait_respects_remaining_deadline 结束后继续占用该资源
            await stream.aclose()
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 等待 adapter.dispatch 完成 test_pool_wait_respects_remaining_deadline 此阶段的边界操作
            await adapter.dispatch(dispatch)
    # 核对 seen 满足 pool_wait_respects_remaining_deadline 的预期契约
    assert 0 < seen[0]["pool"] <= 0.5
    # 核对 seen 满足 pool_wait_respects_remaining_deadline 的预期契约
    assert seen[0]["pool"] <= seen[0]["read"]


class TrackedBytes(httpx.AsyncByteStream):
    """暴露关闭次数，验证失败及取消路径归还的是本条响应。"""

    def __init__(self) -> None:
        """为每条响应建立独立的关闭计数。"""
        # 不使用共享计数，否则一条响应的泄漏可能被另一条关闭掩盖。
        self.closes = 0

    async def __aiter__(self) -> AsyncIterator[bytes]:
        """返回足够触发错误读体的有限字节。"""
        # 未读完时关闭也应回调 aclose。
        yield b'{"error":"upstream rejected"}'

    async def aclose(self) -> None:
        """记录底层响应资源被释放。"""
        # HTTPX Response 负责防止重复关闭其 stream。
        self.closes += 1


@pytest.mark.parametrize("failure", ["http", "read", "cancel", "oversized"])
async def test_open_stream_failure_closes_only_response(monkeypatch: pytest.MonkeyPatch, failure: str) -> None:
    """开流已获得响应后的各种退出都释放响应，仍允许后续请求使用同一池。"""
    # 跟踪底层流，不依赖 AsyncClient 是否碰巧在销毁时执行清理。
    body = TrackedBytes()
    # 保留 observed 的实际执行结果，供 open_stream_failure_closes_only_response 核对行为
    observed = asyncio.Event()

    def handler(_: httpx.Request) -> httpx.Response:
        """构造可能尚未消费完毕的上游响应。"""
        # oversized 走非成功读体的大小保护；其他失败发生在响应读体阶段。
        return httpx.Response(400, stream=body)

    # 把资源使用限定在 upstream_client.create_upstream_client(transport=… 内，退出时交还上下文管理器收尾
    async with upstream_client.create_upstream_client(transport=httpx.MockTransport(handler)) as client:
        # 为 open_stream_failure_closes_only_response 准备 adapter 场景数据
        adapter = upstream_with_transport(
            monkeypatch, handler, client=client, max_bytes=1 if failure == "oversized" else 1024
        )

        # 为 open_stream_failure_closes_only_response 准备 bounded_read 场景数据
        bounded_read = adapter._bounded_read

        async def read(response: httpx.Response) -> bytes:
            """在响应交给调用方之前制造可控失败或取消窗口。"""
            # 响应已经拿到，必须由 open_stream 的 finally 回收。
            observed.set()
            # 用 failure 守住此处前置约束，不满足合法路径时立即拒绝继续
            if failure == "read":
                # 终止 read 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError("response read failed")
            # 依据 failure 区分处理路径，保证 read 只执行适用分支
            if failure == "cancel":
                # 等待 asyncio.Event(…).wait 完成 read 此阶段的边界操作
                await asyncio.Event().wait()
            # 将 bounded_read、response 交还调用方，作为 read 的处理结果
            return await bounded_read(response)

        # 为 open_stream_failure_closes_only_response 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(adapter, "_bounded_read", read)
        # 依据 failure 区分处理路径，保证 test_open_stream_failure_closes_only_response 只执行适用分支
        if failure == "cancel":
            # 为 open_stream_failure_closes_only_response 准备 task 场景数据
            task = asyncio.create_task(adapter.open_stream(command()))
            # 等待 asyncio.wait_for 完成 test_open_stream_failure_closes_only_response 此阶段的边界操作
            await asyncio.wait_for(observed.wait(), 2)
            # 调用 task.cancel 完成 test_open_stream_failure_closes_only_response 此阶段的边界操作
            task.cancel()
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 open_stream_failure_closes_only_response 通过
            with pytest.raises(asyncio.CancelledError):
                # 求值 await task
                await task
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 open_stream_failure_closes_only_response 通过
            with pytest.raises(RuntimeError if failure == "read" else UpstreamDispatchError):
                # 等待 adapter.open_stream 完成 test_open_stream_failure_closes_only_response 此阶段的边界操作
                await adapter.open_stream(command())
        # 核对 body.closes 满足 open_stream_failure_closes_only_response 的预期契约
        assert body.closes == 1
        # 核对 client.is_closed 满足 open_stream_failure_closes_only_response 的预期契约
        assert not client.is_closed


@asynccontextmanager
async def local_upstream() -> AsyncIterator[SimpleNamespace]:
    """提供最多几个请求的本地 HTTP/1.1 服务，验证真实连接复用与池等待。"""
    # 记录服务端连接和请求，以区分 MockTransport 无法覆盖的实际池行为。
    state = SimpleNamespace(connections=0, requests=[], release=asyncio.Event(), url="")
    # 为 local_upstream 准备 tasks 场景数据
    tasks: set[asyncio.Task[Any]] = set()

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """在一条连接上处理顺序请求，按需阻塞一条流。"""
        # 每次 accept 才增加计数；顺序请求应在同一个处理协程内复用连接。
        task = asyncio.current_task()
        # 核对 task 满足 serve 的预期契约
        assert task is not None
        # 通过 tasks.add 维护 serve 的阶段集合，使后续成员处理基于最新状态
        tasks.add(task)
        # 推进 state.connections 的累计状态，让后续判定包含本轮处理结果
        state.connections += 1
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 逐轮处理 此处限定的输入，使 serve 按声明的范围推进
            while True:
                # 为 serve 准备 raw_headers 场景数据
                raw_headers = await reader.readuntil(b"\r\n\r\n")
                # 为 serve 准备 headers 场景数据
                headers = dict(line.split(b":", 1) for line in raw_headers.split(b"\r\n")[1:] if b":" in line)
                # 为 serve 准备 length 场景数据
                length = next(int(v) for k, v in headers.items() if k.lower() == b"content-length")
                # 恢复 body 的结构化输入，后续逻辑只处理解析后的数据形状
                body = json.loads(await reader.readexactly(length))
                # 通过 state.requests.append 维护 serve 的阶段集合，使后续成员处理基于最新状态
                state.requests.append(body)
                # 依据 body.get 区分处理路径，保证 serve 只执行适用分支
                if body.get("case") == "hold":
                    # 响应头已经返回，但响应体尚未结束，因此真实 HTTPX 池仍占有此连接。
                    writer.write(
                        b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nTransfer-Encoding: chunked\r\n\r\n"
                    )
                    # 等待 writer.drain 完成 serve 此阶段的边界操作
                    await writer.drain()
                    # 等待 state.release.wait 完成 serve 此阶段的边界操作
                    await state.release.wait()
                    # 通过 writer.write 交付 serve 的输出，使调用方或后续步骤取得结果
                    writer.write(b"0\r\n\r\n")
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    payload = b'{"usage":{"prompt_tokens":1,"completion_tokens":1}}'
                    mime = "application/json"
                    if body.get("stream"):
                        mime = "text/event-stream"
                        payload = b"data: " + payload + b"\n\ndata: [DONE]\n\n"
                    writer.write(
                        f"HTTP/1.1 200 OK\r\nContent-Type: {mime}\r\nContent-Length: {len(payload)}\r\n\r\n".encode()
                        + payload
                    )
                await writer.drain()
        # 捕获此处列出的异常，按该分支的规则处理失败
        except (asyncio.IncompleteReadError, ConnectionError):
            # 客户端提前关闭流时连接不可复用，但池名额必须立即归还。
            pass
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 测试异常也回收服务器协程与套接字，不向下一例遗留任务。
            writer.close()
            # 把资源使用限定在 suppress(ConnectionError) 内，退出时交还上下文管理器收尾
            with suppress(ConnectionError):
                # 等待 writer.wait_closed 完成 serve 此阶段的边界操作
                await writer.wait_closed()
            # 通过 tasks.discard 维护 serve 的阶段集合，使后续成员处理基于最新状态
            tasks.discard(task)

    # 为 local_upstream 准备 server 场景数据
    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    # 为 local_upstream 准备 state.url 场景数据
    state.url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 state
        yield state
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 先停止接流再回收已有连接；不等待被故意挂起的测试响应自然结束。
        server.close()
        # Python 3.13 waits for active connections too. Release held responses before waiting.
        state.release.set()
        active = tuple(tasks)
        for task in active:
            task.cancel()
        await asyncio.gather(*active, return_exceptions=True)
        await server.wait_closed()


def local_adapter(monkeypatch: pytest.MonkeyPatch, client: httpx.AsyncClient, url: str) -> ProductionHttpUpstream:
    """使用真实生产适配器，只把凭据/绑定读取换成隔离替身。"""
    # 指向本机回环端口，避免测试访问任意实际供应商。
    adapter = upstream_with_transport(monkeypatch, None, client=client)
    # 为 local_adapter 准备 original 场景数据
    original = adapter._load_binding

    async def binding(dispatch: UpstreamDispatchCommand) -> tuple[Any, Any, Any, Any, Any]:
        """把已冻结的账号地址映射到本机服务。"""
        # 不改变路由选择或会话键，只替换网络目标。
        provider, account, model, credential, policy = await original(dispatch)
        # 为 binding 准备 account.base_url 场景数据
        account.base_url = url
        # 将 provider、account、model、credential、policy 交还调用方，作为 binding 的处理结果
        return provider, account, model, credential, policy

    # 为 local_adapter 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(adapter, "_load_binding", binding)
    # 将 adapter 交还调用方，作为 local_adapter 的处理结果
    return adapter


async def test_real_connection_reused_across_request_adapters(monkeypatch: pytest.MonkeyPatch) -> None:
    """不同请求创建的新适配器通过 worker 池复用同一条 TCP 连接。"""
    # 绕过外部代理仅用于本机回环服务；生产 trust_env 行为不变。
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    # 把资源使用限定在 local_upstream(), upstream_client.upstream_http_lifespan() 内，退出时交还上下文管理器收尾
    async with local_upstream() as server, upstream_client.upstream_http_lifespan() as client:
        # 逐轮处理 range，使 test_real_connection_reused_across_request_adapters 按声明的范围推进
        for _ in range(2):
            # 为 real_connection_reused_across_request_adapters 准备 adapter 场景数据
            adapter = local_adapter(monkeypatch, client, server.url)
            # 生产路径没有注入客户端，必须从当前 worker 生命周期获取同一资源。
            adapter._client = None
            # 等待 adapter.dispatch 完成 test_real_connection_reused_across_request_adapters 此阶段的边界操作
            await adapter.dispatch(command())
        # 为 real_connection_reused_across_request_adapters 准备 stream 场景数据
        stream = await adapter.open_stream(command())
        # 核对 chunk、stream.iter_bytes 满足 real_connection_reused_across_request_adapters 的预期契约
        assert [chunk async for chunk in stream.iter_bytes()]
        # 完成 stream.aclose 的资源收尾，避免 test_real_connection_reused_across_request_adapters 结束后继续占用该资源
        await stream.aclose()
        # 核对 server.connections、len、server.requests 满足 real_connection_reused_across_request_adapters 的预期契约
        assert server.connections == 1 and len(server.requests) == 3
        # 核对 client.is_closed 满足 real_connection_reused_across_request_adapters 的预期契约
        assert not client.is_closed
    # 核对 client.is_closed 满足 real_connection_reused_across_request_adapters 的预期契约
    assert client.is_closed


@pytest.mark.parametrize("streaming", [False, True])
@pytest.mark.parametrize("outcome", ["timeout", "cancel", "resume"])
async def test_saturated_real_pool_recovers(monkeypatch: pytest.MonkeyPatch, streaming: bool, outcome: str) -> None:
    """真实单连接池覆盖满池、排队取消和归还连接后继续请求。"""
    # 仅一条占用流和一条等待请求，验证行为，不测吞吐或容量。
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    # 为 saturated_real_pool_recovers 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "UPSTREAM_HTTP_MAX_CONNECTIONS", 1)
    # 为 saturated_real_pool_recovers 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "UPSTREAM_HTTP_MAX_KEEPALIVE_CONNECTIONS", 1)
    # 为 saturated_real_pool_recovers 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "UPSTREAM_HTTP_POOL_TIMEOUT", 0.02 if outcome == "timeout" else 5.0)
    # 把资源使用限定在 local_upstream(), upstream_client.create_upstream_client() 内，退出时交还上下文管理器收尾
    async with local_upstream() as server, upstream_client.create_upstream_client() as client:
        # 为 saturated_real_pool_recovers 准备 adapter 场景数据
        adapter = local_adapter(monkeypatch, client, server.url)
        # 为 saturated_real_pool_recovers 准备 held 场景数据
        held = await adapter.open_stream(replace(command(), outbound_body={"case": "hold"}))
        # 为 saturated_real_pool_recovers 准备 operation 场景数据
        operation = adapter.open_stream if streaming else adapter.dispatch
        # 为 saturated_real_pool_recovers 准备 waiter 场景数据
        waiter = asyncio.create_task(operation(command()))
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 依据 outcome 区分处理路径，保证 test_saturated_real_pool_recovers 只执行适用分支
            if outcome == "timeout":
                # 核对此路径按约定抛出异常，避免把无错误返回误判为 saturated_real_pool_recovers 通过
                with pytest.raises(UpstreamDispatchError) as caught:
                    # 等待 asyncio.wait_for 完成 test_saturated_real_pool_recovers 此阶段的边界操作
                    await asyncio.wait_for(waiter, 2)
                # 核对 caught.value.code 满足 saturated_real_pool_recovers 的预期契约
                assert caught.value.code == "upstream_pool_busy"
                # 核对 caught.value.disposition、ConsumptionDisposition.CONFIRMED_NO_USA… 满足 saturated_real_pool_recovers …
                assert caught.value.disposition is ConsumptionDisposition.CONFIRMED_NO_USAGE
                # 核对 caught.value.retryable 满足 saturated_real_pool_recovers 的预期契约
                assert not caught.value.retryable
                # 核对 caught.value.upstream_status_code 满足 saturated_real_pool_recovers 的预期契约
                assert caught.value.upstream_status_code is None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 等待请求不得新建第二条连接，也不能打断已经打开的流。
                await asyncio.sleep(0.02)
                # 核对 waiter.done 满足 saturated_real_pool_recovers 的预期契约
                assert not waiter.done()
                # 依据 outcome 区分处理路径，保证 test_saturated_real_pool_recovers 只执行适用分支
                if outcome == "cancel":
                    # 调用 waiter.cancel 完成 test_saturated_real_pool_recovers 此阶段的边界操作
                    waiter.cancel()
                    # 核对此路径按约定抛出异常，避免把无错误返回误判为 saturated_real_pool_recovers 通过
                    with pytest.raises(asyncio.CancelledError):
                        # 求值 await waiter
                        await waiter
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 调用 server.release.set 完成 test_saturated_real_pool_recovers 此阶段的边界操作
                    server.release.set()
                    # 核对 chunk、held.iter_bytes 满足 saturated_real_pool_recovers 的预期契约
                    assert [chunk async for chunk in held.iter_bytes()] == []
                    # 完成 held.aclose 的资源收尾，避免 test_saturated_real_pool_recovers 结束后继续占用该资源
                    await held.aclose()
                    # 保留 result 的实际执行结果，供 saturated_real_pool_recovers 核对行为
                    result = await asyncio.wait_for(waiter, 2)
                    # 依据 streaming 区分处理路径，保证 test_saturated_real_pool_recovers 只执行适用分支
                    if streaming:
                        # 明确验证流式分支返回响应句柄，避免把非流式证据误当成可关闭资源。
                        assert isinstance(result, ProductionHttpByteStream)
                        # 完成 result.aclose 的资源收尾，避免 test_saturated_real_pool_recovers 结束后继续占用该资源
                        await result.aclose()
            # 超时和取消时第二条请求从未出现在服务端。
            if outcome != "resume":
                # 核对 server.connections、len、server.requests 满足 saturated_real_pool_recovers 的预期契约
                assert len(server.requests) == 1 and server.connections == 1
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 关闭占用流后第三条请求必须可用，取消过的排队请求不得随后偷偷发出。
            await held.aclose()
            # 调用 server.release.set 完成 test_saturated_real_pool_recovers 此阶段的边界操作
            server.release.set()
            # 依据 waiter.done 区分处理路径，保证 test_saturated_real_pool_recovers 只执行适用分支
            if not waiter.done():
                # 调用 waiter.cancel 完成 test_saturated_real_pool_recovers 此阶段的边界操作
                waiter.cancel()
                # 等待 asyncio.gather 完成 test_saturated_real_pool_recovers 此阶段的边界操作
                await asyncio.gather(waiter, return_exceptions=True)
        # 等待 adapter.dispatch 完成 test_saturated_real_pool_recovers 此阶段的边界操作
        await adapter.dispatch(command())
        # 核对 client.is_closed 满足 saturated_real_pool_recovers 的预期契约
        assert not client.is_closed
        # 核对 len、server.requests、outcome 满足 saturated_real_pool_recovers 的预期契约
        assert len(server.requests) == (3 if outcome == "resume" else 2)
