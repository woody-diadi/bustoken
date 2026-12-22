"""Cloud pool functional checks using synthetic identities and a few loopback requests."""

# Controlled synchronization tests resource cleanup, never throughput or production capacity.
import asyncio

# 装配 AsyncIterator 依赖，使 test_content_safety_http_pool 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 asynccontextmanager, suppress 依赖，使 test_content_safety_http_pool 使用标准接口完成其职责
from contextlib import asynccontextmanager, suppress

# 装配 json 依赖，使 test_content_safety_http_pool 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_content_safety_http_pool 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_content_safety_http_pool 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_content_safety_http_pool 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import ValidationError

# 装配 pytest 依赖，使 test_content_safety_http_pool 使用标准接口完成其职责
import pytest

# Exercise the real provider decision and worker resource owner, with no database access.
from app.core.config import Settings, settings

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety as safety

# 复用真实实现 app.domains.integrations.content_safety_evidence，避免在本模块复制其规则
from app.domains.integrations.content_safety_evidence import DetectionEvidence

# 复用真实实现 app.utils，避免在本模块复制其规则
from app.utils import content_safety_client as pool

# 复用真实实现 test.unit.test_be08_content_safety_workflows，避免在本模块复制其规则
from test.unit.test_be08_content_safety_workflows import policy

# 复用真实实现 test.unit.test_content_safety_provider_evidence，避免在本模块复制其规则
from test.unit.test_content_safety_provider_evidence import cloud_config


@pytest.mark.parametrize(
    "values",
    [
        {"CONTENT_SAFETY_HTTP_MAX_CONNECTIONS": 0},
        {"CONTENT_SAFETY_HTTP_MAX_KEEPALIVE_CONNECTIONS": -1},
        {"CONTENT_SAFETY_HTTP_MAX_CONNECTIONS": 1, "CONTENT_SAFETY_HTTP_MAX_KEEPALIVE_CONNECTIONS": 2},
        {"CONTENT_SAFETY_HTTP_KEEPALIVE_EXPIRY": 0},
        {"CONTENT_SAFETY_HTTP_KEEPALIVE_EXPIRY": float("inf")},
        {"CONTENT_SAFETY_HTTP_KEEPALIVE_EXPIRY": float("nan")},
    ],
)
def test_reject_invalid_pool_configuration(values: dict[str, float]) -> None:
    """Reject unbounded or inconsistent resource settings before worker startup."""
    # Field and cross-field constraints must both participate in Settings validation.
    with pytest.raises(ValidationError):
        # 调用 Settings 完成 test_reject_invalid_pool_configuration 此阶段的边界操作
        Settings(_env_file=None, **values)


def test_pool_configuration_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Allow independent cloud pool tuning, including disabling idle retention."""
    # Non-default values expose accidental reuse of model/SSE pool settings.
    values = {
        "CONTENT_SAFETY_HTTP_MAX_CONNECTIONS": "3",
        "CONTENT_SAFETY_HTTP_MAX_KEEPALIVE_CONNECTIONS": "0",
        "CONTENT_SAFETY_HTTP_KEEPALIVE_EXPIRY": "12.5",
    }
    # 逐轮处理 values.items，使 test_pool_configuration_from_environment 按声明的范围推进
    for key, value in values.items():
        # 为 pool_configuration_from_environment 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setenv(key, value)
    # 为 pool_configuration_from_environment 准备 configured 场景数据
    configured = Settings(_env_file=None)
    # 核对 all、getattr、configured、key、float 满足 pool_configuration_from_environment 的预期契约
    assert all(getattr(configured, key) == float(value) for key, value in values.items())


async def test_lifespan_failure_restart_and_exclusive_owner(monkeypatch: pytest.MonkeyPatch) -> None:
    """Failed worker scopes close their client and cannot leak it into a later startup."""
    # Track real clients while avoiding sockets; construction still uses production settings.
    original = pool.create_content_safety_client
    # 为 lifespan_failure_restart_and_exclusive_owner 准备 clients 场景数据
    clients: list[httpx.AsyncClient] = []

    def create() -> httpx.AsyncClient:
        """Keep references to verify closure after the owner exits."""
        # Each worker scope must create a different client with independent identity state.
        client = original(transport=httpx.MockTransport(lambda _: httpx.Response(200)))
        # 通过 clients.append 维护 create 的阶段集合，使后续成员处理基于最新状态
        clients.append(client)
        # 将 client 交还调用方，作为 create 的处理结果
        return client

    # A borrower outside the owner must fail instead of recreating per-request pools.
    monkeypatch.setattr(pool, "create_content_safety_client", create)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 lifespan_failure_restart_and_exclusive_owner 通过
    with pytest.raises(RuntimeError, match="outside"):
        # 调用 pool.get_content_safety_client 完成 test_lifespan_failure_restart_and_exclusive_owner 此阶段的边界操作
        pool.get_content_safety_client()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 lifespan_failure_restart_and_exclusive_owner 通过
    with pytest.raises(RuntimeError, match="startup failure"):
        # 把资源使用限定在 pool.content_safety_http_lifespan() 内，退出时交还上下文管理器收尾
        async with pool.content_safety_http_lifespan() as client:
            # 核对 client、pool.get_content_safety_client 满足 lifespan_failure_restart_and_exclusive_owner 的预期契约
            assert pool.get_content_safety_client() is client
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 lifespan_failure_restart_and_exclusive_owner 通过
            with pytest.raises(RuntimeError, match="already initialized"):
                # 把资源使用限定在 pool.content_safety_http_lifespan() 内，退出时交还上下文管理器收尾
                async with pool.content_safety_http_lifespan():
                    # 核对 lifespan_failure_restart_and_exclusive_owner 的调用或失败契约，防止仅返回成功而漏验副作用
                    pytest.fail("duplicate owner accepted")
            # 终止 test_lifespan_failure_restart_and_exclusive_owner 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("startup failure")
    # 核对 clients[索引].is_closed、clients 满足 lifespan_failure_restart_and_exclusive_owner 的预期契约
    assert clients[0].is_closed
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 lifespan_failure_restart_and_exclusive_owner 通过
    with pytest.raises(RuntimeError, match="outside"):
        # 调用 pool.get_content_safety_client 完成 test_lifespan_failure_restart_and_exclusive_owner 此阶段的边界操作
        pool.get_content_safety_client()
    # A subsequent worker lifespan must be usable and independently closed.
    async with pool.content_safety_http_lifespan() as client:
        # 核对 client、clients 满足 lifespan_failure_restart_and_exclusive_owner 的预期契约
        assert client is clients[1] and client is not clients[0]
    # 核对 client.is_closed 满足 lifespan_failure_restart_and_exclusive_owner 的预期契约
    assert client.is_closed


async def decide(text: str = "ordinary", **overrides: Any) -> dict[str, Any]:
    """Call the actual cloud decision using synthetic, replaceable request inputs."""
    # No database methods are needed when a configuration has no saved credential reference.
    config = cloud_config()
    # 为 decide 准备 config.credential_id 场景数据
    config.credential_id = None
    # 为 decide 准备 parameters 场景数据
    parameters: dict[str, Any] = dict(
        config=config,
        policy=policy(cloud_enabled=True, cloud_failure_mode="block"),
        enterprise_id=7,
        stage="input",
        text=text,
        model="synthetic-model",
        protocol="openai_chat",
    )
    # 通过 parameters.update 维护 decide 的阶段集合，使后续成员处理基于最新状态
    parameters.update(overrides)
    # 将 safety._provider_decision、parameters 交还调用方，作为 decide 的处理结果
    return await safety._provider_decision(None, **parameters)


async def test_identity_timeout_cookie_and_credential_rotation(monkeypatch: pytest.MonkeyPatch) -> None:
    """Concurrent callers cannot overwrite each other's authentication, payload or timeouts."""
    # Two interleaved requests expose mutable shared defaults; later calls expose persisted cookies.
    seen: list[httpx.Request] = []
    # 为 identity_timeout_cookie_and_credential_rotation 准备 both_entered 场景数据
    both_entered = asyncio.Event()

    async def reply(request: httpx.Request) -> httpx.Response:
        """Synchronize the first pair without introducing real network access."""
        # Both requests must be prepared before either receives its response cookies.
        seen.append(request)
        # 依据 len、seen 区分处理路径，保证 reply 只执行适用分支
        if len(seen) == 2:
            # 调用 both_entered.set 完成 reply 此阶段的边界操作
            both_entered.set()
        # 等待 asyncio.wait_for 完成 reply 此阶段的边界操作
        await asyncio.wait_for(both_entered.wait(), 2)
        # 将 httpx.Response 交还调用方，作为 reply 的处理结果
        return httpx.Response(200, json={"decision": "allow"}, headers={"set-cookie": "tenant=private; Path=/"})

    # Keep address checking separate from this identity test and stub only secret storage.
    monkeypatch.setattr(safety, "_validate_provider_endpoint", lambda value: value)
    # 为 identity_timeout_cookie_and_credential_rotation 准备 secrets 场景数据
    secrets = AsyncMock(side_effect=["synthetic-A", "synthetic-B", "synthetic-rotated"])
    # 为 identity_timeout_cookie_and_credential_rotation 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(safety, "read_configuration_secret", secrets)
    # 把资源使用限定在 pool.create_content_safety_client(transport=httpx… 内，退出时交还上下文管理器收尾
    async with pool.create_content_safety_client(transport=httpx.MockTransport(reply)) as client:
        # 为 identity_timeout_cookie_and_credential_rotation 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(safety, "get_content_safety_client", lambda: client)
        # 为 identity_timeout_cookie_and_credential_rotation 准备 (first, second) 场景数据
        first, second = cloud_config(1), cloud_config(2)
        # 为 identity_timeout_cookie_and_credential_rotation 准备 (first.public_config['timeout_ms'], second.public_conf… …
        first.public_config["timeout_ms"], second.public_config["timeout_ms"] = 250, 1700
        # 等待 asyncio.gather 完成 test_identity_timeout_cookie_and_credential_rotation 此阶段的边界操作
        await asyncio.gather(
            decide("first", config=first, enterprise_id=1),
            decide("second", config=second, enterprise_id=2),
        )
        # Anonymous requests must not inherit Authorization; rotation is read on the next call.
        assert await decide("anonymous") == {"decision": "allow"}
        # 核对 decide、first 满足 identity_timeout_cookie_and_credential_rotation 的预期契约
        assert await decide("rotated", config=first, enterprise_id=1) == {"decision": "allow"}
        # 核对 r.headers.get、seen 满足 identity_timeout_cookie_and_credential_rotation 的预期契约
        assert [r.headers.get("authorization") for r in seen] == [
            "Bearer synthetic-A",
            "Bearer synthetic-B",
            None,
            "Bearer synthetic-rotated",
        ]
        # 核对 r、seen、json.loads、r.content 满足 identity_timeout_cookie_and_credential_rotation 的预期契约
        assert [json.loads(r.content)["content"] for r in seen] == ["first", "second", "anonymous", "rotated"]
        # 核对 all、r.headers、seen 满足 identity_timeout_cookie_and_credential_rotation 的预期契约
        assert all("cookie" not in r.headers for r in seen)
        # 核对 r.extensions、dict.fromkeys、seen 满足 identity_timeout_cookie_and_credential_rotation 的预期契约
        assert [r.extensions["timeout"] for r in seen[:2]] == [
            dict.fromkeys(("connect", "read", "write", "pool"), 0.25),
            dict.fromkeys(("connect", "read", "write", "pool"), 1.7),
        ]
        # 核对 client.headers、client.is_closed、len、client.cookies 满足 identity_timeout_cookie_and_credential_rotation 的预期契约
        assert len(client.cookies) == 0 and "authorization" not in client.headers and not client.is_closed
        # 核对 call.kwargs、secrets.await_args_list 满足 identity_timeout_cookie_and_credential_rotation 的预期契约
        assert [call.kwargs["enterprise_id"] for call in secrets.await_args_list] == [1, 2, 1]


@pytest.mark.parametrize("status,body", [(302, "redirect"), (503, "unavailable"), (200, "not-json")])
async def test_failed_response_preserves_evidence_and_next_call(
    monkeypatch: pytest.MonkeyPatch, status: int, body: str
) -> None:
    """Redirects stay forbidden; HTTP and JSON errors retain policy/evidence without closing the pool."""
    # A redirect points outside the allowlist; any accidental follow would consume the recovery response.
    replies = [
        httpx.Response(status, text=body, headers={"location": "https://forbidden.example.test/"}),
        httpx.Response(200, json={"decision": "allow"}),
    ]
    # 为 failed_response_preserves_evidence_and_next_call 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(safety, "_validate_provider_endpoint", lambda value: value)
    # 把资源使用限定在 pool.create_content_safety_client(transport=httpx… 内，退出时交还上下文管理器收尾
    async with pool.create_content_safety_client(transport=httpx.MockTransport(lambda _: replies.pop(0))) as client:
        # 为 failed_response_preserves_evidence_and_next_call 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(safety, "get_content_safety_client", lambda: client)
        # 为 failed_response_preserves_evidence_and_next_call 准备 evidence 场景数据
        evidence = DetectionEvidence()
        # 保留 result 的实际执行结果，供 failed_response_preserves_evidence_and_next_call 核对行为
        result = await decide(evidence=evidence)
        # 核对 result 满足 failed_response_preserves_evidence_and_next_call 的预期契约
        assert result == {"decision": "error", "error_code": "content_provider_unavailable", "failure_mode": "block"}
        # 核对 status、len、replies、evidence.attempts 满足 failed_response_preserves_evidence_and_next_call 的预期契约
        assert len(replies) == 1 and evidence.attempts[0]["http_status"] == status
        # 核对 decide 满足 failed_response_preserves_evidence_and_next_call 的预期契约
        assert await decide() == {"decision": "allow"}
        # 核对 client.is_closed 满足 failed_response_preserves_evidence_and_next_call 的预期契约
        assert not client.is_closed


async def test_endpoint_validation_runs_before_every_borrow(monkeypatch: pytest.MonkeyPatch) -> None:
    """An existing connection cannot bypass a changed host allowlist."""
    # Supply a public DNS answer locally; the production HTTPS and allowlist checks still run.
    monkeypatch.setattr(safety.socket, "getaddrinfo", lambda *a, **kw: [(0, 0, 0, "", ("8.8.8.8", 443))])
    # 为 endpoint_validation_runs_before_every_borrow 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "CONTENT_SAFETY_ALLOWED_HOSTS", "safety.example.test")
    # 为 endpoint_validation_runs_before_every_borrow 准备 calls 场景数据
    calls: list[httpx.Request] = []

    def reply(request: httpx.Request) -> httpx.Response:
        """Record dispatches separately from address validation failures."""
        # An invalidated host must never reach the transport again.
        calls.append(request)
        # 将 httpx.Response 交还调用方，作为 reply 的处理结果
        return httpx.Response(200, json={"decision": "allow"})

    # 把资源使用限定在 pool.create_content_safety_client(transport=httpx… 内，退出时交还上下文管理器收尾
    async with pool.create_content_safety_client(transport=httpx.MockTransport(reply)) as client:
        # 为 endpoint_validation_runs_before_every_borrow 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(safety, "get_content_safety_client", lambda: client)
        # 核对 decide 满足 endpoint_validation_runs_before_every_borrow 的预期契约
        assert await decide() == {"decision": "allow"}
        # 为 endpoint_validation_runs_before_every_borrow 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(settings, "CONTENT_SAFETY_ALLOWED_HOSTS", "")
        # 核对 decide 满足 endpoint_validation_runs_before_every_borrow 的预期契约
        assert (await decide())["failure_mode"] == "block"
        # 核对 len、calls 满足 endpoint_validation_runs_before_every_borrow 的预期契约
        assert len(calls) == 1


@asynccontextmanager
async def local_cloud() -> AsyncIterator[SimpleNamespace]:
    """Serve a handful of HTTP/1.1 requests on loopback, counting accepted TCP connections."""
    # Events isolate one occupied slot and one waiter; no arrival-rate or throughput loop is used.
    state = SimpleNamespace(connections=0, texts=[], entered=asyncio.Event(), release=asyncio.Event(), url="")
    # 为 local_cloud 准备 tasks 场景数据
    tasks: set[asyncio.Task[Any]] = set()

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """Reuse each accepted connection unless the test explicitly closes or interrupts it."""
        # Count accept rather than HTTP requests so reuse is observable independently of timings.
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
                # 为 serve 准备 headers 场景数据
                headers = await reader.readuntil(b"\r\n\r\n")
                # 为 serve 准备 length 场景数据
                length = next(
                    int(line.split(b":", 1)[1])
                    for line in headers.splitlines()
                    if line.lower().startswith(b"content-length:")
                )
                # 为 serve 准备 text 场景数据
                text = json.loads(await reader.readexactly(length))["content"]
                # 通过 state.texts.append 维护 serve 的阶段集合，使后续成员处理基于最新状态
                state.texts.append(text)
                # The hold response occupies a real HTTPX pool slot until released or cancelled.
                if text == "hold":
                    # 调用 state.entered.set 完成 serve 此阶段的边界操作
                    state.entered.set()
                    # 等待 state.release.wait 完成 serve 此阶段的边界操作
                    await state.release.wait()
                # 依据 text 区分处理路径，保证 serve 只执行适用分支
                if text == "drop":
                    # 结束当前循环，继续执行循环后的步骤
                    break
                # 为 serve 准备 payload 场景数据
                payload = b'{"decision":"allow"}'
                # 为 serve 准备 close 场景数据
                close = b"Connection: close\r\n" if text == "close" else b""
                # 通过 writer.write 交付 serve 的输出，使调用方或后续步骤取得结果
                writer.write(
                    b"HTTP/1.1 200 OK\r\n" + close + f"Content-Length: {len(payload)}\r\n\r\n".encode() + payload
                )
                # 等待 writer.drain 完成 serve 此阶段的边界操作
                await writer.drain()
                # 依据 close 区分处理路径，保证 serve 只执行适用分支
                if close:
                    # 结束当前循环，继续执行循环后的步骤
                    break
        # 捕获此处列出的异常，按该分支的规则处理失败
        except (asyncio.IncompleteReadError, ConnectionError):
            # Cancelled clients may close before the server sees the next complete request.
            pass
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Close every accepted socket even when a test fails midway through a held response.
            writer.close()
            # 把资源使用限定在 suppress(ConnectionError) 内，退出时交还上下文管理器收尾
            with suppress(ConnectionError):
                # 等待 writer.wait_closed 完成 serve 此阶段的边界操作
                await writer.wait_closed()
            # 通过 tasks.discard 维护 serve 的阶段集合，使后续成员处理基于最新状态
            tasks.discard(task)

    # An ephemeral loopback port is the only network destination used in this fixture.
    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    # 为 local_cloud 准备 state.url 场景数据
    state.url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 state
        yield state
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Stop accepts before cancelling pending handlers so no sockets escape the test scope.
        server.close()
        # 等待 server.wait_closed 完成 local_cloud 此阶段的边界操作
        await server.wait_closed()
        # 逐轮处理 tuple、tasks，使 local_cloud 按声明的范围推进
        for task in tuple(tasks):
            # 调用 task.cancel 完成 local_cloud 此阶段的边界操作
            task.cancel()
        # 等待 asyncio.gather 完成 local_cloud 此阶段的边界操作
        await asyncio.gather(*tuple(tasks), return_exceptions=True)


async def test_real_connection_reuse_vs_previous_lifecycle(monkeypatch: pytest.MonkeyPatch) -> None:
    """Two sequential calls need two accepts with the former lifecycle and one with the worker pool."""
    # Only the endpoint is redirected to loopback; all provider request/response code remains real.
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    # 为 real_connection_reuse_vs_previous_lifecycle 准备 borrower 场景数据
    borrower = safety.get_content_safety_client
    # 把资源使用限定在 local_cloud() 内，退出时交还上下文管理器收尾
    async with local_cloud() as server:
        # 为 real_connection_reuse_vs_previous_lifecycle 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(safety, "_validate_provider_endpoint", lambda _: server.url)
        # Reproduce the old one-client-per-call ownership without maintaining a second evaluator.
        for _ in range(2):
            # 把资源使用限定在 pool.create_content_safety_client() 内，退出时交还上下文管理器收尾
            async with pool.create_content_safety_client() as client:
                # 为 real_connection_reuse_vs_previous_lifecycle 替换此处依赖，使测试输入和外部副作用可控
                monkeypatch.setattr(safety, "get_content_safety_client", lambda: client)
                # 核对 decide 满足 real_connection_reuse_vs_previous_lifecycle 的预期契约
                assert await decide() == {"decision": "allow"}
        # 核对 server.connections 满足 real_connection_reuse_vs_previous_lifecycle 的预期契约
        assert server.connections == 2
        # The production borrower must reuse one additional connection across both new calls.
        monkeypatch.setattr(safety, "get_content_safety_client", borrower)
        # 把资源使用限定在 pool.content_safety_http_lifespan() 内，退出时交还上下文管理器收尾
        async with pool.content_safety_http_lifespan() as client:
            # 逐轮处理 range，使 test_real_connection_reuse_vs_previous_lifecycle 按声明的范围推进
            for _ in range(2):
                # 核对 decide 满足 real_connection_reuse_vs_previous_lifecycle 的预期契约
                assert await decide() == {"decision": "allow"}
            # 核对 server.connections、len、server.texts 满足 real_connection_reuse_vs_previous_lifecycle 的预期契约
            assert server.connections == 3 and len(server.texts) == 4
            # 核对 client.is_closed 满足 real_connection_reuse_vs_previous_lifecycle 的预期契约
            assert not client.is_closed
        # 核对 client.is_closed 满足 real_connection_reuse_vs_previous_lifecycle 的预期契约
        assert client.is_closed


@pytest.mark.parametrize("first", ["close", "drop", "expired"])
async def test_real_closed_or_expired_connection_recovers(monkeypatch: pytest.MonkeyPatch, first: str) -> None:
    """Server closure, mid-response disconnect and expired idle connections permit a later call."""
    # Tiny expiry is used only for this functional boundary, never to measure performance.
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    # 为 real_closed_or_expired_connection_recovers 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "CONTENT_SAFETY_HTTP_KEEPALIVE_EXPIRY", 0.001)
    # 把资源使用限定在 local_cloud(), pool.content_safety_http_lifespan() 内，退出时交还上下文管理器收尾
    async with local_cloud() as server, pool.content_safety_http_lifespan():
        # 为 real_closed_or_expired_connection_recovers 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(safety, "_validate_provider_endpoint", lambda _: server.url)
        # 保留 result 的实际执行结果，供 real_closed_or_expired_connection_recovers 核对行为
        result = await decide(first)
        # 核对 result、first 满足 real_closed_or_expired_connection_recovers 的预期契约
        assert result["decision"] == ("error" if first == "drop" else "allow")
        # 依据 first 区分处理路径，保证 test_real_closed_or_expired_connection_recovers 只执行适用分支
        if first == "expired":
            # 等待 asyncio.sleep 完成 test_real_closed_or_expired_connection_recovers 此阶段的边界操作
            await asyncio.sleep(0.02)
        # 核对 decide 满足 real_closed_or_expired_connection_recovers 的预期契约
        assert await decide() == {"decision": "allow"}
        # 核对 server.connections、len、server.texts 满足 real_closed_or_expired_connection_recovers 的预期契约
        assert server.connections == 2 and len(server.texts) == 2


@pytest.mark.parametrize("outcome", ["pool_timeout", "cancel_waiter", "cancel_request", "read_timeout"])
async def test_real_pool_recovers_after_timeout_or_cancellation(monkeypatch: pytest.MonkeyPatch, outcome: str) -> None:
    """One occupied connection and one waiter suffice to verify bounded failure and resource return."""
    # Keep a single slot so any leaked reservation prevents the final recovery request.
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    # 为 real_pool_recovers_after_timeout_or_cancellation 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "CONTENT_SAFETY_HTTP_MAX_CONNECTIONS", 1)
    # 为 real_pool_recovers_after_timeout_or_cancellation 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "CONTENT_SAFETY_HTTP_MAX_KEEPALIVE_CONNECTIONS", 1)
    # 把资源使用限定在 local_cloud(), pool.content_safety_http_lifespan() 内，退出时交还上下文管理器收尾
    async with local_cloud() as server, pool.content_safety_http_lifespan() as client:
        # 为 real_pool_recovers_after_timeout_or_cancellation 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(safety, "_validate_provider_endpoint", lambda _: server.url)
        # 为 real_pool_recovers_after_timeout_or_cancellation 准备 held 场景数据
        held = asyncio.create_task(
            decide("hold", policy=policy(llm_timeout_ms=100 if outcome == "read_timeout" else 5000))
        )
        # 为 real_pool_recovers_after_timeout_or_cancellation 准备 waiter 场景数据
        waiter: asyncio.Task[dict[str, Any]] | None = None
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 asyncio.wait_for 完成 test_real_pool_recovers_after_timeout_or_cancellation 此阶段的边界操作
            await asyncio.wait_for(server.entered.wait(), 2)
            # 依据 outcome 区分处理路径，保证 test_real_pool_recovers_after_timeout_or_cancellation 只执行适用分支
            if outcome == "read_timeout":
                # 核对 asyncio.wait_for、held 满足 real_pool_recovers_after_timeout_or_cancellation 的预期契约
                assert (await asyncio.wait_for(held, 2))["decision"] == "error"
            # 依据 outcome 区分处理路径，保证 test_real_pool_recovers_after_timeout_or_cancellation 只执行适用分支
            elif outcome == "cancel_request":
                # 调用 held.cancel 完成 test_real_pool_recovers_after_timeout_or_cancellation 此阶段的边界操作
                held.cancel()
                # 核对此路径按约定抛出异常，避免把无错误返回误判为 real_pool_recovers_after_timeout_or_cancellation 通过
                with pytest.raises(asyncio.CancelledError):
                    # 求值 await held
                    await held
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # The waiting call must never reach the server if timed out or cancelled.
                waiter = asyncio.create_task(
                    decide("waiter", policy=policy(llm_timeout_ms=100 if outcome == "pool_timeout" else 5000))
                )
                # 依据 outcome 区分处理路径，保证 test_real_pool_recovers_after_timeout_or_cancellation 只执行适用分支
                if outcome == "pool_timeout":
                    # 核对 asyncio.wait_for、waiter 满足 real_pool_recovers_after_timeout_or_cancellation 的预期契约
                    assert (await asyncio.wait_for(waiter, 2))["decision"] == "error"
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 等待 asyncio.sleep 完成 test_real_pool_recovers_after_timeout_or_cancellation 此阶段的边界操作
                    await asyncio.sleep(0.02)
                    # 核对 waiter.done 满足 real_pool_recovers_after_timeout_or_cancellation 的预期契约
                    assert not waiter.done()
                    # 调用 waiter.cancel 完成 test_real_pool_recovers_after_timeout_or_cancellation 此阶段的边界操作
                    waiter.cancel()
                    # 核对此路径按约定抛出异常，避免把无错误返回误判为 real_pool_recovers_after_timeout_or_cancellation 通过
                    with pytest.raises(asyncio.CancelledError):
                        # 求值 await waiter
                        await waiter
                # 核对 server.texts、server.connections 满足 real_pool_recovers_after_timeout_or_cancellation 的预期契约
                assert server.texts == ["hold"] and server.connections == 1
            # A cancelled in-flight response closes only its connection, never the shared client.
            server.release.set()
            # 依据 held.done 区分处理路径，保证 test_real_pool_recovers_after_timeout_or_cancellation 只执行适用分支
            if not held.done():
                # 核对 asyncio.wait_for、held 满足 real_pool_recovers_after_timeout_or_cancellation 的预期契约
                assert (await asyncio.wait_for(held, 2))["decision"] == "allow"
            # 核对 asyncio.wait_for、decide 满足 real_pool_recovers_after_timeout_or_cancellation 的预期契约
            assert await asyncio.wait_for(decide("recovered"), 2) == {"decision": "allow"}
            # 核对 server.texts、client.is_closed 满足 real_pool_recovers_after_timeout_or_cancellation 的预期契约
            assert server.texts == ["hold", "recovered"] and not client.is_closed
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Failure paths must not leave tasks using the fixture after its sockets are closed.
            for task in (held, waiter):
                # 依据 task、task.done 区分处理路径，保证 test_real_pool_recovers_after_timeout_or_cancellation 只执行适用分支
                if task is not None and not task.done():
                    # 调用 task.cancel 完成 test_real_pool_recovers_after_timeout_or_cancellation 此阶段的边界操作
                    task.cancel()
            # 等待 asyncio.gather 完成 test_real_pool_recovers_after_timeout_or_cancellation 此阶段的边界操作
            await asyncio.gather(*(t for t in (held, waiter) if t is not None), return_exceptions=True)
