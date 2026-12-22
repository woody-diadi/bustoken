"""Verify bounded input ownership and removed work without timing benchmarks."""

# Real spools and ASGI events expose copies, writes and cleanup at the input boundary.
import asyncio

# 装配 Iterator 依赖，使 test_request_body_buffer_work 使用标准接口完成其职责
from collections.abc import Iterator

# 装配 dataclass, field 依赖，使 test_request_body_buffer_work 使用标准接口完成其职责
from dataclasses import dataclass, field

# 装配 SpooledTemporaryFile 依赖，使 test_request_body_buffer_work 使用标准接口完成其职责
from tempfile import SpooledTemporaryFile

# 装配 Event 依赖，使 test_request_body_buffer_work 使用标准接口完成其职责
from threading import Event

# 装配 Any 依赖，使 test_request_body_buffer_work 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_request_body_buffer_work 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 anyio 依赖，使 test_request_body_buffer_work 使用标准接口完成其职责
import anyio

# 装配 pytest 依赖，使 test_request_body_buffer_work 使用标准接口完成其职责
import pytest

# 装配 Request 依赖，使 test_request_body_buffer_work 使用标准接口完成其职责
from starlette.requests import Request

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import request_body as boundary

# 复用真实实现 test.unit.test_request_body_limits，避免在本模块复制其规则
from test.unit.test_request_body_limits import echo, invoke, scope


@dataclass
class SpoolWork:
    """Keep only lengths and identities, never extra references to request bodies."""

    # Real file ownership remains in the middleware; the test observes its lifecycle.
    file: Any
    # 为 request_body_buffer_work 准备 writes 场景数据
    writes: list[tuple[int, int]] = field(default_factory=list)
    # 为 request_body_buffer_work 准备 rollover_sizes 场景数据
    rollover_sizes: list[int] = field(default_factory=list)
    # 为 request_body_buffer_work 准备 closes 场景数据
    closes: int = 0


@pytest.fixture
def spool_work(monkeypatch: pytest.MonkeyPatch) -> list[SpoolWork]:
    """Instrument actual synchronous file methods, including automatic rollover."""
    # Each middleware invocation owns a separate observation and real temporary file.
    observations: list[SpoolWork] = []

    def temporary(*args: Any, **kwargs: Any) -> Any:
        """Retain real file behavior while counting the operations being removed."""
        # Production remains responsible for closing every file, including failures.
        file = SpooledTemporaryFile(*args, **kwargs)  # noqa: SIM115 -- middleware owns close
        # 为 temporary 准备 work 场景数据
        work = SpoolWork(file)
        # 通过 observations.append 维护 temporary 的阶段集合，使后续成员处理基于最新状态
        observations.append(work)
        # 为 temporary 准备 (original_write, original_rollover, original_close) 场景数据
        original_write, original_rollover, original_close = file.write, file.rollover, file.close

        def write(chunk: bytes) -> int:
            """Identify whether a received immutable chunk was copied before writing."""
            # Saving identity rather than bytes prevents instrumentation retaining input.
            work.writes.append((len(chunk), id(chunk)))
            # 将 int、original_write、chunk 交还调用方，作为 write 的处理结果
            return int(original_write(chunk))

        def rollover() -> None:
            """Measure in-memory bytes at the point the file switches to disk."""
            # Automatic rollover in the baseline and explicit rollover use this method.
            work.rollover_sizes.append(file.tell())
            # 调用 original_rollover 完成 rollover 此阶段的边界操作
            original_rollover()

        def close() -> None:
            """Count actual closes, even if the underlying file is already closed."""
            # Idempotent file close is safe but still creates a worker call when wrapped.
            work.closes += 1
            # 调用 original_close 完成 close 此阶段的边界操作
            original_close()

        # Instrument public methods without replacing the spool's storage or lifetime.
        monkeypatch.setattr(file, "write", write)
        # 为 temporary 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(file, "rollover", rollover)
        # 为 temporary 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(file, "close", close)
        # 将 file 交还调用方，作为 temporary 的处理结果
        return file

    # Both old and new implementations construct this same standard library spool.
    monkeypatch.setattr(boundary, "SpooledTemporaryFile", temporary)
    # 将 observations 交还调用方，作为 spool_work 的处理结果
    return observations


@pytest.mark.asyncio
@pytest.mark.parametrize("sizes", [(2 * 1024 * 1024,), (17, 131_072, 7), (65_536, 1), (0, 65_536, 0)])
async def test_spool_writes_original_events_once(spool_work: list[SpoolWork], sizes: tuple[int, ...]) -> None:
    """Large network frames require one write without a temporary full-size RAM spool."""
    # Synthetic bytes are below the configured model-input limit and never dispatched.
    chunks = [bytes([index + 1]) * size for index, size in enumerate(sizes)]

    async def exact_body(scope: Any, receive: Any, send: Any) -> None:
        """Check original bytes and replay framing without altering file ownership."""
        # Replay still yields bounded 64 KiB pieces, regardless of network-frame size.
        replayed = []
        # 逐轮处理 此处限定的输入，使 exact_body 按声明的范围推进
        while True:
            # 为 exact_body 准备 event 场景数据
            event = await receive()
            # 核对 boundary._CHUNK_BYTES、event、len 满足 exact_body 的预期契约
            assert event["type"] == "http.request" and len(event["body"]) <= boundary._CHUNK_BYTES
            # 通过 replayed.append 维护 exact_body 的阶段集合，使后续成员处理基于最新状态
            replayed.append(event["body"])
            # 依据 event 区分处理路径，保证 exact_body 只执行适用分支
            if not event["more_body"]:
                # 结束当前循环，继续执行循环后的步骤
                break
        # 核对 Constant.join、replayed、chunks 满足 exact_body 的预期契约
        assert b"".join(replayed) == b"".join(chunks)
        # 等待 send 完成 exact_body 此阶段的边界操作
        await send({"type": "http.response.start", "status": 200, "headers": []})
        # 等待 send 完成 exact_body 此阶段的边界操作
        await send({"type": "http.response.body", "body": b"{}"})

    # Exercise actual replay, including empty bodies and threshold-crossing fragments.
    result = await invoke(boundary.RequestBodyLimitMiddleware(exact_body), path="/v1/responses", chunks=chunks)
    # 为 spool_writes_original_events_once 准备 work 场景数据
    work = spool_work[0]
    # The consumer receives exact bytes; writes reuse each original nonempty event.
    assert result[:2] == (200, {})
    # 核对 work.writes、chunk、chunks、len、id 满足 spool_writes_original_events_once 的预期契约
    assert work.writes == [(len(chunk), id(chunk)) for chunk in chunks if chunk]
    # 核对 len、work.rollover_sizes、int、boundary._CHUNK_BYTES、sum 满足 spool_writes_original_events_once 的预期契约
    assert len(work.rollover_sizes) == int(sum(sizes) > boundary._CHUNK_BYTES)
    # 核对 all、size、boundary._CHUNK_BYTES、work.rollover_sizes 满足 spool_writes_original_events_once 的预期契约
    assert all(size <= boundary._CHUNK_BYTES for size in work.rollover_sizes)
    # 核对 work.file.closed 满足 spool_writes_original_events_once 的预期契约
    assert work.file.closed


@pytest.mark.asyncio
@pytest.mark.parametrize("read_body", [False, True])
@pytest.mark.parametrize("size", [0, 65_536, 65_537])
async def test_spool_closes_once_before_long_response(spool_work: list[SpoolWork], read_body: bool, size: int) -> None:
    """Read or unread spools are closed at headers, without repeated worker closes."""

    # The response holds no spool even if application code never reads the body.
    async def streaming(scope: Any, receive: Any, send: Any) -> None:
        """Check lifetime at the same boundary used by long-lived SSE responses."""
        # 依据 read_body 区分处理路径，保证 streaming 只执行适用分支
        if read_body:
            # 核对 size、len、Request(…).body、Request、scope 满足 streaming 的预期契约
            assert len(await Request(scope, receive).body()) == size
        # 等待 send 完成 streaming 此阶段的边界操作
        await send({"type": "http.response.start", "status": 200, "headers": []})
        # 核对 spool_work[索引].file.closed、spool_work[索引].closes、spool_work 满足 streaming 的预期契约
        assert spool_work[0].file.closed and spool_work[0].closes == 1
        # 等待 send 完成 streaming 此阶段的边界操作
        await send({"type": "http.response.body", "body": b"{}"})

    # Cleanup on return must leave the successful early close untouched.
    await invoke(boundary.RequestBodyLimitMiddleware(streaming), chunks=[b"x" * size])
    # 核对 spool_work[索引].closes、spool_work 满足 spool_closes_once_before_long_response 的预期契约
    assert spool_work[0].closes == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("size", [1, 65_536, 131_072])
async def test_single_chunk_reader_reuses_immutable_bytes(size: int) -> None:
    """A standalone reader can cache a single admitted chunk without copying it."""
    # Empty ASGI framing and Starlette's terminal empty chunk cannot force a copy.
    raw = b"x" * size
    # 为 single_chunk_reader_reuses_immutable_bytes 准备 events 场景数据
    events = iter(
        [
            {"type": "http.request", "body": b"", "more_body": True},
            {"type": "http.request", "body": raw, "more_body": True},
            {"type": "http.request", "body": b"", "more_body": False},
        ]
    )
    # 为 single_chunk_reader_reuses_immutable_bytes 准备 request 场景数据
    request = Request(scope(), AsyncMock(side_effect=lambda: next(events)))
    # Identity verifies copy elimination; the existing cache remains the public result.
    assert await boundary.read_request_bytes(request) is raw
    # 核对 request._body、boundary.read_request_bytes 满足 single_chunk_reader_reuses_immutable_bytes 的预期契约
    assert await boundary.read_request_bytes(request) is request._body


@pytest.mark.asyncio
@pytest.mark.parametrize("ending", ["overflow", "length_mismatch", "disconnect", "application_error"])
async def test_spool_cleanup_on_failed_paths(
    spool_work: list[SpoolWork], monkeypatch: pytest.MonkeyPatch, ending: str
) -> None:
    """Early rejection, disconnect and downstream errors still release one spool."""
    # Failure happens only after a real spool exists, exercising the shielded cleanup.
    monkeypatch.setattr(boundary.settings, "REQUEST_BODY_MAX_BYTES", 65_536)
    # 为 spool_cleanup_on_failed_paths 准备 app 场景数据
    app = AsyncMock(side_effect=RuntimeError("downstream")) if ending == "application_error" else echo
    # 为 spool_cleanup_on_failed_paths 准备 middleware 场景数据
    middleware = boundary.RequestBodyLimitMiddleware(app)
    # 依据 ending 区分处理路径，保证 test_spool_cleanup_on_failed_paths 只执行适用分支
    if ending == "disconnect":
        # 等待 middleware 完成 test_spool_cleanup_on_failed_paths 此阶段的边界操作
        await middleware(scope(), AsyncMock(return_value={"type": "http.disconnect"}), AsyncMock())
    # 依据 ending 区分处理路径，保证 test_spool_cleanup_on_failed_paths 只执行适用分支
    elif ending == "application_error":
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 spool_cleanup_on_failed_paths 通过
        with pytest.raises(RuntimeError, match="downstream"):
            # 等待 invoke 完成 test_spool_cleanup_on_failed_paths 此阶段的边界操作
            await invoke(middleware, chunks=[b"x"])
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 spool_cleanup_on_failed_paths 准备 headers 场景数据
        headers = [(b"content-length", b"2")] if ending == "length_mismatch" else []
        # 保留 result 的实际执行结果，供 spool_cleanup_on_failed_paths 核对行为
        result = await invoke(middleware, chunks=[b"x" * (65_537 if ending == "overflow" else 1)], headers=headers)
        # 核对 result、ending 满足 spool_cleanup_on_failed_paths 的预期契约
        assert result[0] == (413 if ending == "overflow" else 400)
    # No extra close job is needed once the early-error cleanup already succeeded.
    assert spool_work[0].file.closed and spool_work[0].closes == 1
    # 核对 boundary._active_inputs 满足 spool_cleanup_on_failed_paths 的预期契约
    assert boundary._active_inputs == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("chunks", [(b"a", b"", b"b"), (b"",), (b"a", b"b", b"c")])
async def test_reader_preserves_fragmented_bytes_and_limits(chunks: tuple[bytes, ...]) -> None:
    """Multi-chunk bodies still use a bounded accumulator and stricter cache checks."""
    # Preserve empty framing and exact concatenation across the promotion to bytearray.
    events: Iterator[dict[str, Any]] = iter(
        {"type": "http.request", "body": chunk, "more_body": index < len(chunks) - 1}
        for index, chunk in enumerate(chunks)
    )
    # 为 reader_preserves_fragmented_bytes_and_limits 准备 request 场景数据
    request = Request(scope(), AsyncMock(side_effect=lambda: next(events)))
    # 为 reader_preserves_fragmented_bytes_and_limits 准备 raw 场景数据
    raw = await boundary.read_request_bytes(request, max_bytes=3)
    # 核对 bytes、raw、type、Constant.join、chunks 满足 reader_preserves_fragmented_bytes_and_limits 的预期契约
    assert type(raw) is bytes and raw == b"".join(chunks)
    # Caching cannot bypass a subsequent reader with a smaller accepted-body budget.
    if raw:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 reader_preserves_fragmented_bytes_and_limits 通过
        with pytest.raises(boundary.InputBoundaryError) as caught:
            # 等待 boundary.read_request_bytes 完成 test_reader_preserves_fragmented_bytes_and_limits 此阶段的边界操作
            await boundary.read_request_bytes(request, max_bytes=0)
        # 核对 caught.value.status_code 满足 reader_preserves_fragmented_bytes_and_limits 的预期契约
        assert caught.value.status_code == 413


@pytest.mark.asyncio
async def test_reader_does_not_cache_partial_cancelled_input() -> None:
    """The single-chunk fast path remains provisional until framing completes."""
    # Cancellation after one chunk must not publish that prefix as a complete body.
    receive = AsyncMock(
        side_effect=[{"type": "http.request", "body": b"first", "more_body": True}, asyncio.CancelledError()]
    )
    # 为 reader_does_not_cache_partial_cancelled_input 准备 request 场景数据
    request = Request(scope(), receive)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 reader_does_not_cache_partial_cancelled_input 通过
    with pytest.raises(asyncio.CancelledError):
        # 等待 boundary.read_request_bytes 完成 test_reader_does_not_cache_partial_cancelled_input 此阶段的边界操作
        await boundary.read_request_bytes(request)
    # 核对 hasattr、request 满足 reader_does_not_cache_partial_cancelled_input 的预期契约
    assert not hasattr(request, "_body")


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["rollover", "write", "close"])
async def test_failed_file_operation_keeps_cleanup_ownership(
    spool_work: list[SpoolWork], monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    """Failed disk operations cannot enter business code or strand the spool."""
    # Inject a single failure; close must be retried if its first attempt leaves the file open.
    temporary = boundary.SpooledTemporaryFile
    # 为 failed_file_operation_keeps_cleanup_ownership 准备 attempts 场景数据
    attempts = 0

    def failing_temporary(*args: Any, **kwargs: Any) -> Any:
        """Fail at the selected I/O boundary on the real wrapped file."""
        # 为 failing_temporary 准备 file 场景数据
        file = temporary(*args, **kwargs)
        # 为 failing_temporary 准备 original 场景数据
        original = getattr(file, operation)

        def fail_once(*values: Any) -> Any:
            """Keep the initial error observable and allow final cleanup to succeed."""
            # 复用并允许修改外层函数的状态 attempts
            nonlocal attempts
            # 推进 attempts 的累计状态，让后续判定包含本轮处理结果
            attempts += 1
            # 用 attempts 守住此处前置约束，不满足合法路径时立即拒绝继续
            if attempts == 1:
                # 终止 fail_once 此条失败路径，将异常交给调用方决定后续处理
                raise OSError("synthetic I/O failure")
            # 将 original、values 交还调用方，作为 fail_once 的处理结果
            return original(*values)

        # The outer finally must still own this file if rollover or write fails.
        monkeypatch.setattr(file, operation, fail_once)
        # 将 file 交还调用方，作为 failing_temporary 的处理结果
        return file

    # 为 failed_file_operation_keeps_cleanup_ownership 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(boundary, "SpooledTemporaryFile", failing_temporary)
    # 为 failed_file_operation_keeps_cleanup_ownership 准备 called 场景数据
    called = AsyncMock(side_effect=echo)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 failed_file_operation_keeps_cleanup_ownership 通过
    with pytest.raises(OSError, match="synthetic I/O failure"):
        # 等待 invoke 完成 test_failed_file_operation_keeps_cleanup_ownership 此阶段的边界操作
        await invoke(boundary.RequestBodyLimitMiddleware(called), chunks=[b"x" * 131_072])
    # Close fails inside the consumer's replay; earlier I/O failures never enter it.
    assert called.await_count == int(operation == "close")
    # 核对 attempts、operation 满足 failed_file_operation_keeps_cleanup_ownership 的预期契约
    assert attempts == (2 if operation == "close" else 1)
    # 核对 spool_work[索引].file.closed、boundary._active_inputs、spool_work 满足 failed_file_operation_keeps_cleanup_ownership…
    assert spool_work[0].file.closed and boundary._active_inputs == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["rollover", "write"])
async def test_cancel_during_worker_io_closes_spool(
    spool_work: list[SpoolWork], monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    """Cancellation drains owned worker I/O before shielded cleanup closes the file."""
    # Coordinate by events instead of sleeps or timing-based assertions.
    ready, finish_io = asyncio.Event(), Event()
    # 为 cancel_during_worker_io_closes_spool 准备 loop 场景数据
    loop = asyncio.get_running_loop()
    # 为 cancel_during_worker_io_closes_spool 准备 temporary 场景数据
    temporary = boundary.SpooledTemporaryFile
    # 为 cancel_during_worker_io_closes_spool 准备 scopes 场景数据
    scopes: list[anyio.CancelScope] = []

    def blocked_temporary(*args: Any, **kwargs: Any) -> Any:
        """Pause one real file operation in its worker until cancellation is requested."""
        # 为 blocked_temporary 准备 file 场景数据
        file = temporary(*args, **kwargs)
        # 为 blocked_temporary 准备 original 场景数据
        original = getattr(file, operation)

        def blocked(*values: Any) -> Any:
            """Publish the boundary to the event loop without abandoning the worker."""
            # 调用 loop.call_soon_threadsafe 完成 blocked 此阶段的边界操作
            loop.call_soon_threadsafe(ready.set)
            # 用 finish_io.wait 守住此处前置约束，不满足合法路径时立即拒绝继续
            if not finish_io.wait(3):
                # 终止 blocked 此条失败路径，将异常交给调用方决定后续处理
                raise TimeoutError("test did not release worker")
            # 将 original、values 交还调用方，作为 blocked 的处理结果
            return original(*values)

        # Rollover and writes remain off the event loop after batching.
        monkeypatch.setattr(file, operation, blocked)
        # 将 file 交还调用方，作为 blocked_temporary 的处理结果
        return file

    async def run() -> None:
        """Use the same cancellation scopes that enforce the input deadline."""
        # 把资源使用限定在 anyio.CancelScope() 内，退出时交还上下文管理器收尾
        with anyio.CancelScope() as cancel_scope:
            # 通过 scopes.append 维护 run 的阶段集合，使后续成员处理基于最新状态
            scopes.append(cancel_scope)
            # 等待 invoke 完成 run 此阶段的边界操作
            await invoke(boundary.RequestBodyLimitMiddleware(called), chunks=[b"x" * 131_072])

    # 为 cancel_during_worker_io_closes_spool 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(boundary, "SpooledTemporaryFile", blocked_temporary)
    # 为 cancel_during_worker_io_closes_spool 准备 called 场景数据
    called = AsyncMock(side_effect=echo)
    # 为 cancel_during_worker_io_closes_spool 准备 task 场景数据
    task = asyncio.create_task(run())
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # A pending cancel must prevent subsequent reads or downstream dispatch.
        await asyncio.wait_for(ready.wait(), 3)
        # 调用 scopes[索引].cancel 完成 test_cancel_during_worker_io_closes_spool 此阶段的边界操作
        scopes[0].cancel()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Always release the real worker, including when an assertion fails.
        finish_io.set()
        # 等待 asyncio.wait_for 完成 test_cancel_during_worker_io_closes_spool 此阶段的边界操作
        await asyncio.wait_for(task, 3)
    # 核对 cancel_during_worker_io_closes_spool 的调用或失败契约，防止仅返回成功而漏验副作用
    called.assert_not_awaited()
    # 核对 spool_work[索引].file.closed、spool_work[索引].closes、spool_work 满足 cancel_during_worker_io_closes_spool 的预期契约
    assert spool_work[0].file.closed and spool_work[0].closes == 1
    # 核对 boundary._active_inputs 满足 cancel_during_worker_io_closes_spool 的预期契约
    assert boundary._active_inputs == 0
