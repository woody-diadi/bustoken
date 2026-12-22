"""Exercise actual ASGI input framing, ownership and protocol rejection paths."""

# All input is synthetic; no provider, account or external service is contacted.
import asyncio

# 装配 deque 依赖，使 test_request_body_limits 使用标准接口完成其职责
from collections import deque

# 装配 io 依赖，使 test_request_body_limits 使用标准接口完成其职责
import io

# 装配 json 依赖，使 test_request_body_limits 使用标准接口完成其职责
import json

# 装配 SpooledTemporaryFile 依赖，使 test_request_body_limits 使用标准接口完成其职责
from tempfile import SpooledTemporaryFile

# 装配 Any 依赖，使 test_request_body_limits 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_request_body_limits 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 anyio 依赖，使 test_request_body_limits 使用标准接口完成其职责
import anyio

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, FastAPI, File, Form, Request, UploadFile

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_request_body_limits 使用标准接口完成其职责
import pytest

# 装配 formparsers 依赖，使 test_request_body_limits 使用标准接口完成其职责
from starlette import formparsers

# 装配 JSONResponse 依赖，使 test_request_body_limits 使用标准接口完成其职责
from starlette.responses import JSONResponse

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import request_body as boundary

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import OperationCommentMiddleware

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import proxy_api

# 复用真实实现 app.utils，避免在本模块复制其规则
from app.utils import uploads


def scope(path: str = "/api/v1/example", headers: Any = (), method: str = "POST") -> Any:
    """Build an HTTP/1.1 scope with raw headers for ambiguous-framing tests."""
    # Raw ASGI permits testing cases an HTTP client library would normalize away.
    return {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1",
        "scheme": "http",
        "method": method,
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": list(headers),
        "client": ("127.0.0.1", 3210),
        "server": ("test", 80),
    }


async def invoke(
    app: Any, *, chunks: Any = (b"",), headers: Any = (), path: str = "/api/v1/example", method: str = "POST"
) -> Any:
    """Send exact body frames and retain how far the application consumed input."""
    # No automatic Content-Length, compression, fragmentation or premature disconnect.
    events = deque(
        {"type": "http.request", "body": chunk, "more_body": i < len(chunks) - 1} for i, chunk in enumerate(chunks)
    )
    # 为 invoke 准备 (received, sent) 场景数据
    received, sent = [], []

    async def receive() -> Any:
        """Keep the connection open after the body until the app finishes."""
        # 依据 events 区分处理路径，保证 receive 只执行适用分支
        if events:
            # 为 receive 准备 event 场景数据
            event = events.popleft()
            # 通过 received.append 维护 receive 的阶段集合，使后续成员处理基于最新状态
            received.append(event)
            # 将 event 交还调用方，作为 receive 的处理结果
            return event
        # 等待 anyio.sleep_forever 完成 receive 此阶段的边界操作
        await anyio.sleep_forever()

    async def send(event: Any) -> None:
        """Record complete protocol responses without buffering in a client library."""
        # 通过 sent.append 维护 send 的阶段集合，使后续成员处理基于最新状态
        sent.append(event)

    # A stuck receive/send lifecycle fails instead of hanging the test suite.
    with anyio.fail_after(3):
        # 等待 app 完成 invoke 此阶段的边界操作
        await app(scope(path, headers, method), receive, send)
    # 为 invoke 准备 status 场景数据
    status = next((event["status"] for event in sent if event["type"] == "http.response.start"), None)
    # 为 invoke 准备 data 场景数据
    data = b"".join(event.get("body", b"") for event in sent if event["type"] == "http.response.body")
    # 将 status、received、sent、data、json.loads 交还调用方，作为 invoke 的处理结果
    return status, json.loads(data) if data else None, received, sent


async def echo(scope: Any, receive: Any, send: Any) -> None:
    """Use the framework JSON reader, proving protection precedes framework parsing."""
    # This consumer intentionally has no domain-specific limit of its own.
    raw = await Request(scope, receive).body()
    # 等待 JSONResponse(…) 完成 echo 此阶段的边界操作
    await JSONResponse({"bytes": len(raw)})(scope, receive, send)


@pytest.fixture
def limits(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use tiny limits so edge conditions do not need expensive test payloads."""
    # 逐轮处理 此处限定的输入，使 limits 按声明的范围推进
    for name in (
        "REQUEST_BODY_MAX_BYTES",
        "REQUEST_MODEL_MAX_BYTES",
        "REQUEST_BRANDING_MAX_BYTES",
        "REQUEST_PREVIEW_MAX_BYTES",
    ):
        # 为 limits 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(settings, name, 1024)
    # 为 limits 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "REQUEST_BODY_TIMEOUT_SECONDS", 0.3)
    # 为 limits 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "REQUEST_BODY_MAX_CONCURRENT", 2)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("headers", "chunks", "expected", "consumed"),
    [
        ([], [b"x" * 1024], 200, 1),
        ([], [b"x" * 1025], 413, 1),
        ([], [b"x" * 512, b"x" * 512], 200, 2),
        ([], [b"x" * 512, b"x" * 513, b"never"], 413, 2),
        ([(b"content-length", b"1025")], [b"never"], 413, 0),
        ([(b"content-length", b"1024")], [b"x" * 1024], 200, 1),
        ([(b"content-length", b"1")], [b"xx"], 400, 1),
        ([(b"content-length", b"3")], [b"xx"], 400, 1),
        ([(b"content-length", b"0")], [b"x" * 1025], 413, 1),
        ([(b"content-length", b"-1")], [b"never"], 400, 0),
        ([(b"content-length", b"1,1")], [b"never"], 400, 0),
        ([(b"content-length", b"1"), (b"content-length", b"1")], [b"never"], 400, 0),
        ([(b"content-length", b"9" * 100)], [b"never"], 400, 0),
        ([(b"transfer-encoding", b"chunked")], [b"x" * 1024], 200, 1),
        ([(b"transfer-encoding", b"chunked"), (b"content-length", b"1")], [b"never"], 400, 0),
        ([(b"content-encoding", b"gzip")], [b"never"], 415, 0),
        ([(b"content-encoding", b"br")], [b"never"], 415, 0),
        ([(b"content-encoding", b"deflate")], [b"never"], 415, 0),
        ([(b"content-encoding", b"identity")], [b"x"], 200, 1),
    ],
)
async def test_actual_bytes_and_framing(limits: Any, headers: Any, chunks: Any, expected: int, consumed: int) -> None:
    """Reject before forwarding any oversized, ambiguous or unsupported input."""
    # 为 actual_bytes_and_framing 准备 called 场景数据
    called = AsyncMock(side_effect=echo)
    # 保留 result 的实际执行结果，供 actual_bytes_and_framing 核对行为
    result = await invoke(boundary.RequestBodyLimitMiddleware(called), chunks=chunks, headers=headers)
    # 核对 expected、result 满足 actual_bytes_and_framing 的预期契约
    assert result[0] == expected
    # 核对 consumed、len、result 满足 actual_bytes_and_framing 的预期契约
    assert len(result[2]) == consumed
    # 核对 called.await_count、int、expected 满足 actual_bytes_and_framing 的预期契约
    assert called.await_count == int(expected == 200)
    # 依据 expected 区分处理路径，保证 test_actual_bytes_and_framing 只执行适用分支
    if expected != 200:
        # 核对 result[索引][索引][索引].startswith、result 满足 actual_bytes_and_framing 的预期契约
        assert result[1]["data"]["error_code"].startswith("REQUEST_")
        # 核对 result 满足 actual_bytes_and_framing 的预期契约
        assert (b"connection", b"close") in result[3][0]["headers"]


@pytest.mark.asyncio
@pytest.mark.parametrize("path", list(boundary.GATEWAY_PROTOCOLS))
async def test_real_model_routes_reject_before_runtime(limits: Any, monkeypatch: pytest.MonkeyPatch, path: str) -> None:
    """An input rejection cannot create a gateway, reserve quota or dispatch upstream."""
    # Mount the actual endpoints and tripwire the only runtime construction path.
    runtime = AsyncMock(side_effect=AssertionError("must not construct accounting runtime"))
    # 为 real_model_routes_reject_before_runtime 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "build_runtime", runtime)
    # 为 real_model_routes_reject_before_runtime 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 test_real_model_routes_reject_before_runtime 此阶段的边界操作
    app.include_router(proxy_api.router)
    # 调用 app.add_middleware 完成 test_real_model_routes_reject_before_runtime 此阶段的边界操作
    app.add_middleware(boundary.RequestBodyLimitMiddleware)
    # 保留 result 的实际执行结果，供 real_model_routes_reject_before_runtime 核对行为
    result = await invoke(
        app,
        path=path,
        chunks=[b"x" * 1025],
        headers=[(b"authorization", b"Bearer invalid"), (b"accept-language", b"en")],
    )
    # 核对 result 满足 real_model_routes_reject_before_runtime 的预期契约
    assert result[0] == 413
    # 核对 result 满足 real_model_routes_reject_before_runtime 的预期契约
    assert result[1]["error"]["code"] == "REQUEST_BODY_TOO_LARGE"
    # 核对 result 满足 real_model_routes_reject_before_runtime 的预期契约
    assert "1024 byte" in result[1]["error"]["message"]
    # 依据 path 区分处理路径，保证 test_real_model_routes_reject_before_runtime 只执行适用分支
    if path == "/v1/messages":
        # 核对 result 满足 real_model_routes_reject_before_runtime 的预期契约
        assert result[1]["type"] == "error"
    # 核对 real_model_routes_reject_before_runtime 的调用或失败契约，防止仅返回成功而漏验副作用
    runtime.assert_not_awaited()


@pytest.mark.asyncio
async def test_operation_comment_and_pydantic_are_inside_guard(limits: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Missing operation headers cannot make comment parsing swallow a 413."""
    # 为 operation_comment_and_pydantic_are_inside_guard 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "OPERATION_COMMENT_REQUIRED", True)
    # 为 operation_comment_and_pydantic_are_inside_guard 准备 app 场景数据
    app = FastAPI()
    # 调用 app.add_middleware 完成 test_operation_comment_and_pydantic_are_inside_guard 此阶段的边界操作
    app.add_middleware(OperationCommentMiddleware)
    # 调用 app.add_middleware 完成 test_operation_comment_and_pydantic_are_inside_guard 此阶段的边界操作
    app.add_middleware(boundary.RequestBodyLimitMiddleware)

    @app.post("/api/v1/example")
    async def endpoint(body: dict) -> Any:
        """Normal typed endpoints still receive exactly the original JSON."""
        # 将 body 交还调用方，作为 endpoint 的处理结果
        return body

    # Verify the actual middleware chain, both early failure and successful body replay.
    result = await invoke(app, chunks=[b"x" * 1025])
    # 核对 result 满足 operation_comment_and_pydantic_are_inside_guard 的预期契约
    assert result[0] == 413
    # 核对 result 满足 operation_comment_and_pydantic_are_inside_guard 的预期契约
    assert result[1]["data"]["error_code"] == "REQUEST_BODY_TOO_LARGE"
    # 为 operation_comment_and_pydantic_are_inside_guard 准备 payload 场景数据
    payload = {"comment": "操作", "value": "原文"}
    # 保留 result 的实际执行结果，供 operation_comment_and_pydantic_are_inside_guard 核对行为
    result = await invoke(
        app, chunks=[json.dumps(payload, ensure_ascii=False).encode()], headers=[(b"content-type", b"application/json")]
    )
    # 核对 result、payload 满足 operation_comment_and_pydantic_are_inside_guard 的预期契约
    assert result[0:2] == (200, payload)


@pytest.mark.asyncio
async def test_reader_reuses_raw_bytes_for_signature(limits: Any) -> None:
    """Whitespace and Unicode bytes survive HMAC followed by JSON decoding."""
    # 为 reader_reuses_raw_bytes_for_signature 准备 raw 场景数据
    raw = b' { "value" : "\\u4e2d" }\n'
    # 为 reader_reuses_raw_bytes_for_signature 准备 receive 场景数据
    receive = AsyncMock(return_value={"type": "http.request", "body": raw, "more_body": False})
    # 为 reader_reuses_raw_bytes_for_signature 准备 request 场景数据
    request = Request(scope(headers=[(b"content-length", str(len(raw)).encode())]), receive)
    # 核对 raw、boundary.read_request_bytes、request 满足 reader_reuses_raw_bytes_for_signature 的预期契约
    assert await boundary.read_request_bytes(request) == raw
    # 核对 boundary.read_request_json、request 满足 reader_reuses_raw_bytes_for_signature 的预期契约
    assert await boundary.read_request_json(request) == {"value": "中"}
    # 核对 request._body、boundary.read_request_bytes 满足 reader_reuses_raw_bytes_for_signature 的预期契约
    assert await boundary.read_request_bytes(request) is request._body
    # 核对 receive.await_count 满足 reader_reuses_raw_bytes_for_signature 的预期契约
    assert receive.await_count == 1
    # A later stricter reader must still reject an existing body cache.
    with pytest.raises(boundary.InputBoundaryError) as caught:
        # 等待 boundary.read_request_bytes 完成 test_reader_reuses_raw_bytes_for_signature 此阶段的边界操作
        await boundary.read_request_bytes(request, max_bytes=2)
    # 核对 caught.value.status_code 满足 reader_reuses_raw_bytes_for_signature 的预期契约
    assert caught.value.status_code == 413


@pytest.mark.asyncio
@pytest.mark.parametrize("ending", ["disconnect", "cancel", "timeout"])
async def test_receive_cleanup(limits: Any, monkeypatch: pytest.MonkeyPatch, ending: str) -> None:
    """Every incomplete-input exit closes the owned spool and returns admission."""
    # 为 receive_cleanup 准备 (files, sent) 场景数据
    files, sent = [], []
    # 为 receive_cleanup 准备 ready 场景数据
    ready = asyncio.Event()

    def temporary(*args: Any, **kwargs: Any) -> Any:
        """Retain only file handles to assert deterministic closure."""
        # 为 temporary 准备 file 场景数据
        file = SpooledTemporaryFile(*args, **kwargs)  # noqa: SIM115 -- test observes production ownership
        # 通过 files.append 维护 temporary 的阶段集合，使后续成员处理基于最新状态
        files.append(file)
        # 将 file 交还调用方，作为 temporary 的处理结果
        return file

    async def receive() -> Any:
        """Simulate losing a connection while the body is still in flight."""
        # 调用 ready.set 完成 receive 此阶段的边界操作
        ready.set()
        # 根据 ending 识别可提前完成的路径，避免继续执行后续步骤
        if ending == "disconnect":
            # 将 此分支约定的值 交还调用方，作为 receive 的处理结果
            return {"type": "http.disconnect"}
        # 等待 anyio.sleep_forever 完成 receive 此阶段的边界操作
        await anyio.sleep_forever()

    async def send(message: Any) -> None:
        """A timeout may send 408; disconnect and cancellation send nothing."""
        # 通过 sent.append 维护 send 的阶段集合，使后续成员处理基于最新状态
        sent.append(message)

    # 为 receive_cleanup 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(boundary, "SpooledTemporaryFile", temporary)
    # 为 receive_cleanup 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "REQUEST_BODY_MAX_CONCURRENT", 1)
    # 为 receive_cleanup 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "REQUEST_BODY_TIMEOUT_SECONDS", 0.03)
    # 为 receive_cleanup 准备 app 场景数据
    app = boundary.RequestBodyLimitMiddleware(AsyncMock(side_effect=AssertionError("no business call")))
    # 为 receive_cleanup 准备 task 场景数据
    task = asyncio.create_task(app(scope(), receive, send))
    # 等待 ready.wait 完成 test_receive_cleanup 此阶段的边界操作
    await ready.wait()
    # 依据 ending 区分处理路径，保证 test_receive_cleanup 只执行适用分支
    if ending == "cancel":
        # 调用 task.cancel 完成 test_receive_cleanup 此阶段的边界操作
        task.cancel()
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 receive_cleanup 通过
        with pytest.raises(asyncio.CancelledError):
            # 求值 await task
            await task
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 求值 await task
        await task
    # 核对 files、all、file.closed 满足 receive_cleanup 的预期契约
    assert files and all(file.closed for file in files)
    # 核对 event、sent、ending 满足 receive_cleanup 的预期契约
    assert [event["status"] for event in sent if event["type"] == "http.response.start"] == (
        [408] if ending == "timeout" else []
    )
    # A subsequent request proves the shared slot was actually returned.
    assert (await invoke(boundary.RequestBodyLimitMiddleware(echo), chunks=[b"ok"]))[0] == 200


@pytest.mark.asyncio
async def test_concurrency_then_sse_releases_at_headers(limits: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Slow input is rejected without queuing, but a started stream frees its slot."""
    # 为 concurrency_then_sse_releases_at_headers 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "REQUEST_BODY_MAX_CONCURRENT", 1)
    # 按此处筛选与映射规则准备 (ready, permit, headers_sent, finish)，限定后续处理的数据范围
    ready, permit, headers_sent, finish = (asyncio.Event() for _ in range(4))

    async def receive() -> Any:
        """Hold reception so a second request sees the occupied process slot."""
        # 调用 ready.set 完成 receive 此阶段的边界操作
        ready.set()
        # 等待 permit.wait 完成 receive 此阶段的边界操作
        await permit.wait()
        # 将 此分支约定的值 交还调用方，作为 receive 的处理结果
        return {"type": "http.request", "body": b"one", "more_body": False}

    async def streaming(scope: Any, receive: Any, send: Any) -> None:
        """Keep output running well beyond the receive deadline."""
        # 等待 Request(…).body 完成 streaming 此阶段的边界操作
        await Request(scope, receive).body()
        # 等待 send 完成 streaming 此阶段的边界操作
        await send({"type": "http.response.start", "status": 200, "headers": []})
        # 调用 headers_sent.set 完成 streaming 此阶段的边界操作
        headers_sent.set()
        # 等待 finish.wait 完成 streaming 此阶段的边界操作
        await finish.wait()
        # 等待 send 完成 streaming 此阶段的边界操作
        await send({"type": "http.response.body", "body": b"done"})

    # 为 concurrency_then_sse_releases_at_headers 准备 app 场景数据
    app = boundary.RequestBodyLimitMiddleware(streaming)
    # 为 concurrency_then_sse_releases_at_headers 准备 task 场景数据
    task = asyncio.create_task(app(scope(), receive, AsyncMock()))
    # 等待 ready.wait 完成 test_concurrency_then_sse_releases_at_headers 此阶段的边界操作
    await ready.wait()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 concurrency_then_sse_releases_at_headers 准备 second 场景数据
        second = await invoke(boundary.RequestBodyLimitMiddleware(echo), chunks=[b"two"])
        # 核对 second 满足 concurrency_then_sse_releases_at_headers 的预期契约
        assert second[0] == 429 and not second[2]
        # Saturated uploads must not turn a bodyless health read into a failure.
        assert (await invoke(boundary.RequestBodyLimitMiddleware(echo), method="GET"))[0] == 200
        # 调用 permit.set 完成 test_concurrency_then_sse_releases_at_headers 此阶段的边界操作
        permit.set()
        # 等待 headers_sent.wait 完成 test_concurrency_then_sse_releases_at_headers 此阶段的边界操作
        await headers_sent.wait()
        # 为 concurrency_then_sse_releases_at_headers 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(settings, "REQUEST_BODY_TIMEOUT_SECONDS", 0.01)
        # 等待 asyncio.sleep 完成 test_concurrency_then_sse_releases_at_headers 此阶段的边界操作
        await asyncio.sleep(0.03)
        # 核对 task.done 满足 concurrency_then_sse_releases_at_headers 的预期契约
        assert not task.done()
        # 核对 invoke、boundary.RequestBodyLimitMiddleware、echo 满足 concurrency_then_sse_releases_at_headers 的预期契约
        assert (await invoke(boundary.RequestBodyLimitMiddleware(echo), chunks=[b"three"]))[0] == 200
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 permit.set 完成 test_concurrency_then_sse_releases_at_headers 此阶段的边界操作
        permit.set()
        # 调用 finish.set 完成 test_concurrency_then_sse_releases_at_headers 此阶段的边界操作
        finish.set()
        # 求值 await task
        await task


@pytest.mark.asyncio
async def test_spooled_body_and_downstream_failure_cleanup(monkeypatch: pytest.MonkeyPatch) -> None:
    """Large admitted input spills to disk and downstream timeouts stay downstream."""
    # 为 spooled_body_and_downstream_failure_cleanup 准备 files 场景数据
    files = []

    def temporary(*args: Any, **kwargs: Any) -> Any:
        """Track real temporary files without replacing their I/O behavior."""
        # 为 temporary 准备 file 场景数据
        file = SpooledTemporaryFile(*args, **kwargs)  # noqa: SIM115 -- test observes production ownership
        # 通过 files.append 维护 temporary 的阶段集合，使后续成员处理基于最新状态
        files.append(file)
        # 将 file 交还调用方，作为 temporary 的处理结果
        return file

    async def failing(scope: Any, receive: Any, send: Any) -> None:
        """The input middleware must not mislabel a business timeout as reception."""
        # 核对 files[索引]._rolled、files 满足 failing 的预期契约
        assert files[0]._rolled
        # 核对 len、Request(…).body、Request、scope、receive 满足 failing 的预期契约
        assert len(await Request(scope, receive).body()) == 128 * 1024
        # 终止 failing 此条失败路径，将异常交给调用方决定后续处理
        raise TimeoutError("downstream operation")

    # 为 spooled_body_and_downstream_failure_cleanup 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(boundary, "SpooledTemporaryFile", temporary)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 spooled_body_and_downstream_failure_cleanup 通过
    with pytest.raises(TimeoutError, match="downstream operation"):
        # 等待 invoke 完成 test_spooled_body_and_downstream_failure_cleanup 此阶段的边界操作
        await invoke(boundary.RequestBodyLimitMiddleware(failing), chunks=[b"x" * (128 * 1024)])
    # 核对 all、file.closed、files 满足 spooled_body_and_downstream_failure_cleanup 的预期契约
    assert all(file.closed for file in files)


def upload_app(called: Any) -> Any:
    """Use real FastAPI File/Form parsing with the shared ownership route."""
    # 为 upload_app 准备 router 场景数据
    router = APIRouter(route_class=uploads.BoundedUploadRoute)

    async def allowed() -> None:
        """Record whether input reached dependency resolution."""
        # 通过 called.append 维护 allowed 的阶段集合，使后续成员处理基于最新状态
        called.append("dependency")

    @router.post("/api/v1/platform/branding/assets", dependencies=[Depends(allowed)])
    async def upload(file: UploadFile = File(...), asset_type: str = Form(...)) -> Any:
        """Use the shared reader and a deliberately small per-file business limit."""
        # 通过 called.append 维护 upload 的阶段集合，使后续成员处理基于最新状态
        called.append("endpoint")
        # 为 upload 准备 payload 场景数据
        payload = await uploads.read_upload_bytes(file, 512)
        # 将 asset_type、len、payload 交还调用方，作为 upload 的处理结果
        return {"bytes": len(payload), "asset_type": asset_type}

    # 为 upload_app 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 upload_app 此阶段的边界操作
    app.include_router(router)
    # 调用 app.add_middleware 完成 upload_app 此阶段的边界操作
    app.add_middleware(boundary.RequestBodyLimitMiddleware)
    # 将 app 交还调用方，作为 upload_app 的处理结果
    return app


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("size", "status", "expected_calls"),
    [
        (512, 200, ["dependency", "endpoint"]),
        (513, 413, ["dependency", "endpoint"]),
        (2048, 413, []),
    ],
)
async def test_total_and_file_limits_close_uploads(
    limits: Any, monkeypatch: pytest.MonkeyPatch, size: int, status: int, expected_calls: Any
) -> None:
    """Total overflow never starts multipart parsing; file overflow closes its spool."""
    # 为 total_and_file_limits_close_uploads 准备 (files, called) 场景数据
    files, called = [], []

    def temporary(*args: Any, **kwargs: Any) -> Any:
        """Track the framework's upload temporary, distinct from our input spool."""
        # 为 temporary 准备 file 场景数据
        file = SpooledTemporaryFile(*args, **kwargs)  # noqa: SIM115 -- test observes production ownership
        # 通过 files.append 维护 temporary 的阶段集合，使后续成员处理基于最新状态
        files.append(file)
        # 将 file 交还调用方，作为 temporary 的处理结果
        return file

    # 为 total_and_file_limits_close_uploads 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(formparsers, "SpooledTemporaryFile", temporary)
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=upload_ap… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=upload_app(called)), base_url="http://test") as client:
        # 保留 response 的实际执行结果，供 total_and_file_limits_close_uploads 核对行为
        response = await client.post(
            "/api/v1/platform/branding/assets",
            data={"asset_type": "logo"},
            files={"file": ("logo.png", b"x" * size, "image/png")},
        )
    # 核对 response.status_code、status 满足 total_and_file_limits_close_uploads 的预期契约
    assert response.status_code == status
    # 核对 called、expected_calls 满足 total_and_file_limits_close_uploads 的预期契约
    assert called == expected_calls
    # 核对 all、file.closed、files 满足 total_and_file_limits_close_uploads 的预期契约
    assert all(file.closed for file in files)
    # 核对 bool、files、size 满足 total_and_file_limits_close_uploads 的预期契约
    assert bool(files) == (size < 2048)


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["two_files", "fields", "wide_field", "truncated", "syntax", "cancel"])
async def test_multipart_failure_owns_all_files(monkeypatch: pytest.MonkeyPatch, case: str) -> None:
    """Malformed input or cancellation releases every framework-created temporary."""
    # 为 multipart_failure_owns_all_files 准备 (files, called) 场景数据
    files, called = [], []

    def temporary(*args: Any, **kwargs: Any) -> Any:
        """Keep handles for deterministic close assertions on parser errors."""
        # 为 temporary 准备 file 场景数据
        file = SpooledTemporaryFile(*args, **kwargs)  # noqa: SIM115 -- test observes production ownership
        # 通过 files.append 维护 temporary 的阶段集合，使后续成员处理基于最新状态
        files.append(file)
        # 将 file 交还调用方，作为 temporary 的处理结果
        return file

    # 为 multipart_failure_owns_all_files 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(formparsers, "SpooledTemporaryFile", temporary)
    # 为 multipart_failure_owns_all_files 准备 parts 场景数据
    parts = [("file", ("logo.png", b"x", "image/png"))]
    # 依据 case 区分处理路径，保证 test_multipart_failure_owns_all_files 只执行适用分支
    if case == "two_files":
        # 通过 parts.append 维护 test_multipart_failure_owns_all_files 的阶段集合，使后续成员处理基于最新状态
        parts.append(("extra", ("extra.png", b"y", "image/png")))
    # 通过 parts.append 维护 test_multipart_failure_owns_all_files 的阶段集合，使后续成员处理基于最新状态
    parts.append(("asset_type", (None, "logo")))
    # 依据 case 区分处理路径，保证 test_multipart_failure_owns_all_files 只执行适用分支
    if case == "fields":
        # 通过 parts.extend 维护 test_multipart_failure_owns_all_files 的阶段集合，使后续成员处理基于最新状态
        parts.extend((f"field{i}", (None, "x")) for i in range(17))
    # 依据 case 区分处理路径，保证 test_multipart_failure_owns_all_files 只执行适用分支
    if case == "wide_field":
        # 通过 parts.append 维护 test_multipart_failure_owns_all_files 的阶段集合，使后续成员处理基于最新状态
        parts.append(("comment", (None, "x" * (64 * 1024 + 1))))

    # Encode with httpx, then send the exact raw bytes through the ASGI boundary.
    from httpx import Request as HTTPRequest

    # 为 multipart_failure_owns_all_files 准备 encoded 场景数据
    encoded = HTTPRequest("POST", "http://test", files=parts)
    # 保存 body 的本次读取快照，后续校验以同一份输入为准
    body = encoded.read()
    # 依据 case 区分处理路径，保证 test_multipart_failure_owns_all_files 只执行适用分支
    if case == "syntax":
        # 为 multipart_failure_owns_all_files 准备 index 场景数据
        index = body.find(b"Content-Disposition:", body.find(b"Content-Disposition:") + 1)
        # 为 multipart_failure_owns_all_files 准备 body 场景数据
        body = body[:index] + body[index:].replace(b"Content-Disposition:", b"Invalid Header:", 1)
    # 依据 case 区分处理路径，保证 test_multipart_failure_owns_all_files 只执行适用分支
    if case == "truncated":
        # 为 multipart_failure_owns_all_files 准备 body 场景数据
        body = body[: body.rfind(b"--") - 10]
    # 依据 case 区分处理路径，保证 test_multipart_failure_owns_all_files 只执行适用分支
    if case == "cancel":
        # 为 multipart_failure_owns_all_files 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(formparsers.UploadFile, "write", AsyncMock(side_effect=asyncio.CancelledError()))
    # 为 multipart_failure_owns_all_files 准备 kwargs 场景数据
    kwargs = {
        "path": "/api/v1/platform/branding/assets",
        "chunks": [body],
        "headers": [(b"content-type", encoded.headers["content-type"].encode())],
    }
    # 依据 case 区分处理路径，保证 test_multipart_failure_owns_all_files 只执行适用分支
    if case == "cancel":
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 multipart_failure_owns_all_files 通过
        with pytest.raises(asyncio.CancelledError):
            # 等待 invoke 完成 test_multipart_failure_owns_all_files 此阶段的边界操作
            await invoke(upload_app(called), **kwargs)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 保留 result 的实际执行结果，供 multipart_failure_owns_all_files 核对行为
        result = await invoke(upload_app(called), **kwargs)
        # 核对 result 满足 multipart_failure_owns_all_files 的预期契约
        assert result[0] == 400
        # 核对 result 满足 multipart_failure_owns_all_files 的预期契约
        assert result[1]["data"]["error_code"] == "REQUEST_MULTIPART_INVALID"
    # 核对 called 满足 multipart_failure_owns_all_files 的预期契约
    assert not called
    # 核对 files、all、file.closed 满足 multipart_failure_owns_all_files 的预期契约
    assert files and all(file.closed for file in files)


@pytest.mark.asyncio
@pytest.mark.parametrize("declared", [None, 0, 513])
async def test_file_size_hint_cannot_bypass_read_limit(declared: int | None) -> None:
    """Missing or incorrect upload size metadata never permits an oversized read."""
    # 为 file_size_hint_cannot_bypass_read_limit 准备 file 场景数据
    file = formparsers.UploadFile(io.BytesIO(b"x" * 513), size=declared)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 file_size_hint_cannot_bypass_read_limit 通过
    with pytest.raises(boundary.InputBoundaryError) as caught:
        # 等待 uploads.read_upload_bytes 完成 test_file_size_hint_cannot_bypass_read_limit 此阶段的边界操作
        await uploads.read_upload_bytes(file, 512)
    # 核对 caught.value.status_code 满足 file_size_hint_cannot_bypass_read_limit 的预期契约
    assert caught.value.status_code == 413
    # 核对 file.file.closed 满足 file_size_hint_cannot_bypass_read_limit 的预期契约
    assert file.file.closed
