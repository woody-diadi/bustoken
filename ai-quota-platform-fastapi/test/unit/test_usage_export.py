"""Exercise actual ASGI export lifetimes, including preflight and backpressure cancellation."""

# Tests drive the response directly so the client cannot hide buffering or incomplete streams.
import asyncio

# 装配 AsyncGenerator 依赖，使 test_usage_export 使用标准接口完成其职责
from collections.abc import AsyncGenerator

# 装配 json 依赖，使 test_usage_export 使用标准接口完成其职责
import json

# The runtime owns limits and cancellation; no database is needed for ASGI failure injection.
from fastapi import Request

# 装配 pytest 依赖，使 test_usage_export 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import usage_export as exports

# 复用真实实现 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError

# 复用真实实现 app.utils，避免在本模块复制其规则
from app.utils import bulk


def request() -> Request:
    """Create a request using the newer ASGI disconnect semantics too."""
    # Our watcher must work regardless of whether the server reports spec 2.4 or an older version.
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/api/v1/usage/export",
            "headers": [],
            "query_string": b"",
            "asgi": {"spec_version": "2.4"},
        }
    )


async def receive_forever() -> dict:
    """Keep a simulated client connected until response cancellation."""
    # No busy polling: a cancelled response unwinds this waiter.
    await asyncio.Event().wait()
    # 将 此分支约定的值 交还调用方，作为 receive_forever 的处理结果
    return {"type": "http.disconnect"}


@pytest.mark.asyncio
async def test_preflight_failure_returns_json_and_releases_slot() -> None:
    """A refused export never sends CSV headers and does not consume a slot."""

    # The generator fails at the same point as the real row-count preflight.
    async def chunks() -> AsyncGenerator[bytes, None]:
        """Model the export resource lifetime for the injected failure scenario."""
        # 终止 chunks 此条失败路径，将异常交给调用方决定后续处理
        raise ApiBoundaryError("USAGE_EXPORT_TOO_LARGE", status_code=413)
        # 向调用方逐项交付 b''
        yield b""  # pragma: no cover

    # Capture protocol frames rather than assuming a StreamingResponse type is safe.
    frames = []

    async def send(frame: dict) -> None:
        """Observe ASGI output at the required test boundary."""
        # 通过 frames.append 维护 send 的阶段集合，使后续成员处理基于最新状态
        frames.append(frame)

    # 保留 response 的实际执行结果，供 preflight_failure_returns_json_and_releases_slot 核对行为
    response = exports.UsageExportResponse(request(), chunks)
    # 等待 response 完成 test_preflight_failure_returns_json_and_releases_slot 此阶段的边界操作
    await response(response.request.scope, receive_forever, send)
    # 核对 frames 满足 preflight_failure_returns_json_and_releases_slot 的预期契约
    assert frames[0]["status"] == 413
    # 核对 json.loads、frames 满足 preflight_failure_returns_json_and_releases_slot 的预期契约
    assert json.loads(frames[1]["body"])["data"]["error_code"] == "USAGE_EXPORT_TOO_LARGE"
    # 核对 any、name、_、frames 满足 preflight_failure_returns_json_and_releases_slot 的预期契约
    assert not any(name == b"content-disposition" for name, _ in frames[0]["headers"])
    # 核对 bulk._active_exports 满足 preflight_failure_returns_json_and_releases_slot 的预期契约
    assert bulk._active_exports == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("phase", ["preflight", "sending"])
async def test_disconnect_closes_generator_and_stops_work(phase: str) -> None:
    """A disconnect interrupts both database preflight and a blocked network send."""
    # Events place the client disconnect precisely at either resource-consuming phase.
    entered = asyncio.Event()
    # 为 disconnect_closes_generator_and_stops_work 准备 disconnect 场景数据
    disconnect = asyncio.Event()
    # 为 disconnect_closes_generator_and_stops_work 准备 cleaned 场景数据
    cleaned = asyncio.Event()
    # 为 disconnect_closes_generator_and_stops_work 准备 frames 场景数据
    frames = []

    async def chunks() -> AsyncGenerator[bytes, None]:
        """Model the export resource lifetime for the injected failure scenario."""
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 依据 phase 区分处理路径，保证 chunks 只执行适用分支
            if phase == "preflight":
                # 调用 entered.set 完成 chunks 此阶段的边界操作
                entered.set()
                # 等待 asyncio.Event(…).wait 完成 chunks 此阶段的边界操作
                await asyncio.Event().wait()
            # 向调用方逐项交付 b'header\r\n'
            yield b"header\r\n"
            # 终止 chunks 此条失败路径，将异常交给调用方决定后续处理
            raise AssertionError("must not read another page after disconnect")
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Closing a real snapshot contains awaits, so exercise the shielding contract.
            with bulk.anyio.CancelScope(shield=True):
                # 等待 asyncio.sleep 完成 chunks 此阶段的边界操作
                await asyncio.sleep(0)
                # 调用 cleaned.set 完成 chunks 此阶段的边界操作
                cleaned.set()

    async def send(frame: dict) -> None:
        """Observe ASGI output at the required test boundary."""
        # 通过 frames.append 维护 send 的阶段集合，使后续成员处理基于最新状态
        frames.append(frame)
        # 依据 frame 区分处理路径，保证 send 只执行适用分支
        if frame["type"] == "http.response.body":
            # 调用 entered.set 完成 send 此阶段的边界操作
            entered.set()
            # 等待 asyncio.Event(…).wait 完成 send 此阶段的边界操作
            await asyncio.Event().wait()

    async def receive() -> dict:
        """Deliver the simulated disconnect only after the test releases it."""
        # 等待 disconnect.wait 完成 receive 此阶段的边界操作
        await disconnect.wait()
        # 将 此分支约定的值 交还调用方，作为 receive 的处理结果
        return {"type": "http.disconnect"}

    # 保留 response 的实际执行结果，供 disconnect_closes_generator_and_stops_work 核对行为
    response = exports.UsageExportResponse(request(), chunks)
    # 为 disconnect_closes_generator_and_stops_work 准备 task 场景数据
    task = asyncio.create_task(response(response.request.scope, receive, send))
    # 等待 asyncio.wait_for 完成 test_disconnect_closes_generator_and_stops_work 此阶段的边界操作
    await asyncio.wait_for(entered.wait(), 2)
    # 调用 disconnect.set 完成 test_disconnect_closes_generator_and_stops_work 此阶段的边界操作
    disconnect.set()
    # 等待 asyncio.wait_for 完成 test_disconnect_closes_generator_and_stops_work 此阶段的边界操作
    await asyncio.wait_for(task, 2)
    # 核对 cleaned.is_set 满足 disconnect_closes_generator_and_stops_work 的预期契约
    assert cleaned.is_set()
    # 核对 bulk._active_exports 满足 disconnect_closes_generator_and_stops_work 的预期契约
    assert bulk._active_exports == 0
    # 核对 any、frame、frames、frame.get 满足 disconnect_closes_generator_and_stops_work 的预期契约
    assert not any(frame.get("more_body") is False for frame in frames)


@pytest.mark.asyncio
@pytest.mark.parametrize("started", [False, True])
async def test_timeout_never_finishes_a_partial_csv(monkeypatch: pytest.MonkeyPatch, started: bool) -> None:
    """Preflight timeout is JSON 504; timeout after headers aborts the stream."""
    # A tiny test deadline makes blocked work fail deterministically.
    monkeypatch.setattr(bulk.settings, "BULK_TIMEOUT_SECONDS", 0.03)
    # 为 timeout_never_finishes_a_partial_csv 准备 cleaned 场景数据
    cleaned = False
    # 为 timeout_never_finishes_a_partial_csv 准备 frames 场景数据
    frames = []

    async def chunks() -> AsyncGenerator[bytes, None]:
        """Model the export resource lifetime for the injected failure scenario."""
        # 复用并允许修改外层函数的状态 cleaned
        nonlocal cleaned
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 依据 started 区分处理路径，保证 chunks 只执行适用分支
            if started:
                # 向调用方逐项交付 b'header\r\n'
                yield b"header\r\n"
            # 等待 asyncio.Event(…).wait 完成 chunks 此阶段的边界操作
            await asyncio.Event().wait()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 为 chunks 准备 cleaned 场景数据
            cleaned = True

    async def send(frame: dict) -> None:
        """Observe ASGI output at the required test boundary."""
        # 通过 frames.append 维护 send 的阶段集合，使后续成员处理基于最新状态
        frames.append(frame)

    # 保留 response 的实际执行结果，供 timeout_never_finishes_a_partial_csv 核对行为
    response = exports.UsageExportResponse(request(), chunks)
    # 依据 started 区分处理路径，保证 test_timeout_never_finishes_a_partial_csv 只执行适用分支
    if started:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 timeout_never_finishes_a_partial_csv 通过
        with pytest.raises(ExceptionGroup) as caught:
            # 等待 response 完成 test_timeout_never_finishes_a_partial_csv 此阶段的边界操作
            await response(response.request.scope, receive_forever, send)
        # 核对 any、exc、caught.value.exceptions、isinstance、ApiBoundaryError 满足 timeout_never_finishes_a_partial_csv 的预期契约
        assert any(isinstance(exc, ApiBoundaryError) and exc.code == "BULK_TIMEOUT" for exc in caught.value.exceptions)
        # 核对 any、frame、frames、frame.get 满足 timeout_never_finishes_a_partial_csv 的预期契约
        assert not any(frame.get("more_body") is False for frame in frames)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 等待 response 完成 test_timeout_never_finishes_a_partial_csv 此阶段的边界操作
        await response(response.request.scope, receive_forever, send)
        # 核对 frames 满足 timeout_never_finishes_a_partial_csv 的预期契约
        assert frames[0]["status"] == 504
    # 核对 cleaned 满足 timeout_never_finishes_a_partial_csv 的预期契约
    assert cleaned
    # 核对 bulk._active_exports 满足 timeout_never_finishes_a_partial_csv 的预期契约
    assert bulk._active_exports == 0


@pytest.mark.asyncio
async def test_process_concurrency_limit_rejects_without_starting_work(monkeypatch: pytest.MonkeyPatch) -> None:
    """Two active streams exhaust the process budget; the third never opens its generator."""
    # Keep two preflights active to ensure slots also cover work before the first CSV byte.
    monkeypatch.setattr(bulk.settings, "BULK_MAX_CONCURRENT", 2)
    # 为 process_concurrency_limit_rejects_without_starting_work 准备 entered 场景数据
    entered = asyncio.Queue()
    # 为 process_concurrency_limit_rejects_without_starting_work 准备 release 场景数据
    release = asyncio.Event()

    async def chunks() -> AsyncGenerator[bytes, None]:
        """Model the export resource lifetime for the injected failure scenario."""
        # 调用 entered.put_nowait 完成 chunks 此阶段的边界操作
        entered.put_nowait(True)
        # 等待 release.wait 完成 chunks 此阶段的边界操作
        await release.wait()
        # 向调用方逐项交付 b'header\r\n'
        yield b"header\r\n"

    async def discard(_frame: dict) -> None:
        """Consume a response without retaining its body."""
        # 将 此分支约定的值 交还调用方，作为 discard 的处理结果
        return None

    # 按此处筛选与映射规则准备 responses，限定后续处理的数据范围
    responses = [exports.UsageExportResponse(request(), chunks) for _ in range(2)]
    # 按此处筛选与映射规则准备 tasks，限定后续处理的数据范围
    tasks = [asyncio.create_task(r(r.request.scope, receive_forever, discard)) for r in responses]
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 asyncio.wait_for 完成 test_process_concurrency_limit_rejects_without_starting_work 此阶段的边界操作
        await asyncio.wait_for(entered.get(), 2)
        # 等待 asyncio.wait_for 完成 test_process_concurrency_limit_rejects_without_starting_work 此阶段的边界操作
        await asyncio.wait_for(entered.get(), 2)
        # 为 process_concurrency_limit_rejects_without_starting_work 准备 frames 场景数据
        frames = []

        async def send(frame: dict) -> None:
            """Observe ASGI output at the required test boundary."""
            # 通过 frames.append 维护 send 的阶段集合，使后续成员处理基于最新状态
            frames.append(frame)

        # 为 process_concurrency_limit_rejects_without_starting_work 准备 third 场景数据
        third = exports.UsageExportResponse(request(), chunks)
        # 等待 third 完成 test_process_concurrency_limit_rejects_without_starting_work 此阶段的边界操作
        await third(third.request.scope, receive_forever, send)
        # 核对 frames 满足 process_concurrency_limit_rejects_without_starting_work 的预期契约
        assert frames[0]["status"] == 429
        # 核对 entered.empty 满足 process_concurrency_limit_rejects_without_starting_work 的预期契约
        assert entered.empty()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Always stop both holders even if the assertion fails.
        release.set()
        # 等待 asyncio.gather 完成 test_process_concurrency_limit_rejects_without_starting_work 此阶段的边界操作
        await asyncio.gather(*tasks)
    # 核对 bulk._active_exports 满足 process_concurrency_limit_rejects_without_starting_work 的预期契约
    assert bulk._active_exports == 0


@pytest.mark.asyncio
async def test_generator_failure_aborts_without_success_frame() -> None:
    """An error after a page must never turn a partial CSV into a successful response."""
    # Inject failure after the header to emulate a database page read failing.
    cleaned = False
    # 为 generator_failure_aborts_without_success_frame 准备 frames 场景数据
    frames = []

    async def chunks() -> AsyncGenerator[bytes, None]:
        """Model the export resource lifetime for the injected failure scenario."""
        # 复用并允许修改外层函数的状态 cleaned
        nonlocal cleaned
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 向调用方逐项交付 b'header\r\n'
            yield b"header\r\n"
            # 终止 chunks 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("injected page failure")
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 为 chunks 准备 cleaned 场景数据
            cleaned = True

    async def send(frame: dict) -> None:
        """Observe ASGI output at the required test boundary."""
        # 通过 frames.append 维护 send 的阶段集合，使后续成员处理基于最新状态
        frames.append(frame)

    # 保留 response 的实际执行结果，供 generator_failure_aborts_without_success_frame 核对行为
    response = exports.UsageExportResponse(request(), chunks)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 generator_failure_aborts_without_success_frame 通过
    with pytest.raises(ExceptionGroup):
        # 等待 response 完成 test_generator_failure_aborts_without_success_frame 此阶段的边界操作
        await response(response.request.scope, receive_forever, send)
    # 核对 cleaned 满足 generator_failure_aborts_without_success_frame 的预期契约
    assert cleaned
    # 核对 any、frame、frames、frame.get 满足 generator_failure_aborts_without_success_frame 的预期契约
    assert not any(frame.get("more_body") is False for frame in frames)
    # 核对 bulk._active_exports 满足 generator_failure_aborts_without_success_frame 的预期契约
    assert bulk._active_exports == 0
