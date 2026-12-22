"""Bound aggregate body responsibility independently from pre-header request counts."""

# Small synthetic inputs exercise byte budgets without memory pressure or external services.
import asyncio

# 装配 Any 依赖，使 test_request_body_budget 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_request_body_budget 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 anyio 依赖，使 test_request_body_budget 使用标准接口完成其职责
import anyio

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Request

# 装配 pytest 依赖，使 test_request_body_budget 使用标准接口完成其职责
import pytest

# 装配 JSONResponse 依赖，使 test_request_body_budget 使用标准接口完成其职责
from starlette.responses import JSONResponse

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import request_body as boundary

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import Settings

# 复用真实实现 app.i18n，避免在本模块复制其规则
from app.i18n import get_message

# 复用真实实现 test.unit.test_request_body_limits，避免在本模块复制其规则
from test.unit.test_request_body_limits import echo, invoke, scope


@pytest.mark.parametrize("ending", ["success", "cancel", "send_error"])
async def test_stage_handoff_shares_total_budget_and_cleans_up(monkeypatch: pytest.MonkeyPatch, ending: str) -> None:
    """Receiving plus preparing never exceed the original budget, including mixed-stage overload."""
    # One slow receiver and one prepared request consume exactly two existing slots.
    monkeypatch.setattr(boundary.settings, "REQUEST_BODY_MAX_CONCURRENT", 2)
    # 为 stage_handoff_shares_total_budget_and_cleans_up 准备 (prepared, finish, receiving) 场景数据
    prepared, finish, receiving = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def app(request_scope: Any, receive: Any, send: Any) -> None:
        """Hold a fully read request in application work before headers."""
        # 等待 Request(…).body 完成 app 此阶段的边界操作
        await Request(request_scope, receive).body()
        # 调用 prepared.set 完成 app 此阶段的边界操作
        prepared.set()
        # 等待 finish.wait 完成 app 此阶段的边界操作
        await finish.wait()
        # 等待 send 完成 app 此阶段的边界操作
        await send({"type": "http.response.start", "status": 200, "headers": []})
        # Headers free the slot while the response still owns its retained input bytes.
        assert boundary.input_snapshot(2, 1024)["reserved_bytes"] == 1

    async def slow_receive() -> Any:
        """Leave another admitted request in its network-receive phase."""
        # 调用 receiving.set 完成 slow_receive 此阶段的边界操作
        receiving.set()
        # 等待 asyncio.Event(…).wait 完成 slow_receive 此阶段的边界操作
        await asyncio.Event().wait()

    # An explicit send failure tests cleanup after the permit was already released at headers.
    send = AsyncMock(side_effect=OSError("send failed") if ending == "send_error" else None)
    # 为 stage_handoff_shares_total_budget_and_cleans_up 准备 first 场景数据
    first = asyncio.create_task(
        boundary.RequestBodyLimitMiddleware(app)(
            scope(), AsyncMock(return_value={"type": "http.request", "body": b"x", "more_body": False}), send
        )
    )
    # 等待 prepared.wait 完成 test_stage_handoff_shares_total_budget_and_cleans_up 此阶段的边界操作
    await prepared.wait()
    # 为 stage_handoff_shares_total_budget_and_cleans_up 准备 second 场景数据
    second = asyncio.create_task(boundary.RequestBodyLimitMiddleware(echo)(scope(), slow_receive, AsyncMock()))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 receiving.wait 完成 test_stage_handoff_shares_total_budget_and_cleans_up 此阶段的边界操作
        await receiving.wait()
        # 为 stage_handoff_shares_total_budget_and_cleans_up 准备 snapshot 场景数据
        snapshot = boundary.input_snapshot(2, 1024)
        # 核对 snapshot 满足 stage_handoff_shares_total_budget_and_cleans_up 的预期契约
        assert (snapshot["active"], snapshot["receiving"], snapshot["preparing"]) == (2, 1, 1)
        # 保留 result 的实际执行结果，供 stage_handoff_shares_total_budget_and_cleans_up 核对行为
        result = await invoke(boundary.RequestBodyLimitMiddleware(echo), chunks=[b"never"])
        # 核对 result 满足 stage_handoff_shares_total_budget_and_cleans_up 的预期契约
        assert result[0] == 429 and not result[2]
        # Empty health/read requests still work while model/body admission is saturated.
        assert (await invoke(boundary.RequestBodyLimitMiddleware(echo), method="GET"))[0] == 200
        # 调用 second.cancel 完成 test_stage_handoff_shares_total_budget_and_cleans_up 此阶段的边界操作
        second.cancel()
        # 等待 asyncio.gather 完成 test_stage_handoff_shares_total_budget_and_cleans_up 此阶段的边界操作
        await asyncio.gather(second, return_exceptions=True)
        # 依据 ending 区分处理路径，保证 test_stage_handoff_shares_total_budget_and_cleans_up 只执行适用分支
        if ending == "cancel":
            # 调用 first.cancel 完成 test_stage_handoff_shares_total_budget_and_cleans_up 此阶段的边界操作
            first.cancel()
        # 调用 finish.set 完成 test_stage_handoff_shares_total_budget_and_cleans_up 此阶段的边界操作
        finish.set()
        # 保留 results 的实际执行结果，供 stage_handoff_shares_total_budget_and_cleans_up 核对行为
        results = await asyncio.gather(first, return_exceptions=True)
        # 核对 ending、isinstance、results、asyncio.CancelledError、OSError 满足 stage_handoff_shares_total_budget_and_cleans_u…
        assert (
            (results[0] is None) if ending == "success" else isinstance(results[0], (asyncio.CancelledError, OSError))
        )
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # No assertion is allowed to leak a permit into later ASGI cases.
        finish.set()
        # 调用 first.cancel 完成 test_stage_handoff_shares_total_budget_and_cleans_up 此阶段的边界操作
        first.cancel()
        # 调用 second.cancel 完成 test_stage_handoff_shares_total_budget_and_cleans_up 此阶段的边界操作
        second.cancel()
        # 等待 asyncio.gather 完成 test_stage_handoff_shares_total_budget_and_cleans_up 此阶段的边界操作
        await asyncio.gather(first, second, return_exceptions=True)
    # 为 stage_handoff_shares_total_budget_and_cleans_up 准备 snapshot 场景数据
    snapshot = boundary.input_snapshot(2, 1024)
    # 核对 snapshot 满足 stage_handoff_shares_total_budget_and_cleans_up 的预期契约
    assert snapshot["active"] == snapshot["receiving"] == snapshot["preparing"] == snapshot["reserved_bytes"] == 0


@pytest.fixture
def byte_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use a process budget smaller than either allowed individual request size."""
    # setattr also works on the pre-change Settings baseline, exposing the missing policy in tests.
    monkeypatch.setitem(boundary.settings.__dict__, "REQUEST_BODY_MAX_BUFFERED_BYTES", 1024)
    # 为 byte_budget 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(boundary.settings, "REQUEST_BODY_MAX_CONCURRENT", 8)


@pytest.mark.parametrize("declared", [False, True])
async def test_byte_budget_rejects_aggregate_before_parser(byte_budget: None, declared: bool) -> None:
    """A long response retains its input bytes after returning the pre-header slot."""
    # One request occupies 768 bytes while a second 512-byte request is individually legal.
    headers_sent, finish = asyncio.Event(), asyncio.Event()
    # 为 byte_budget_rejects_aggregate_before_parser 准备 calls 场景数据
    calls = 0

    async def app(request_scope: Any, receive: Any, send: Any) -> None:
        """Hold the parsed request through a synthetic long response."""
        # 复用并允许修改外层函数的状态 calls
        nonlocal calls
        # 推进 calls 的累计状态，让后续判定包含本轮处理结果
        calls += 1
        # 为 app 准备 raw 场景数据
        raw = await Request(request_scope, receive).body()
        # 核对 len、raw 满足 app 的预期契约
        assert len(raw) == 768
        # 等待 send 完成 app 此阶段的边界操作
        await send({"type": "http.response.start", "status": 200, "headers": []})
        # 调用 headers_sent.set 完成 app 此阶段的边界操作
        headers_sent.set()
        # 等待 finish.wait 完成 app 此阶段的边界操作
        await finish.wait()
        # 等待 send 完成 app 此阶段的边界操作
        await send({"type": "http.response.body", "body": b"{}"})

    # 为 byte_budget_rejects_aggregate_before_parser 准备 first 场景数据
    first = asyncio.create_task(invoke(boundary.RequestBodyLimitMiddleware(app), chunks=[b"a" * 768]))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 asyncio.wait_for 完成 test_byte_budget_rejects_aggregate_before_parser 此阶段的边界操作
        await asyncio.wait_for(headers_sent.wait(), 1)
        # 核对 boundary._active_inputs 满足 byte_budget_rejects_aggregate_before_parser 的预期契约
        assert boundary._active_inputs == 0
        # 为 byte_budget_rejects_aggregate_before_parser 准备 headers 场景数据
        headers = [(b"content-length", b"512")] if declared else []
        # 为 byte_budget_rejects_aggregate_before_parser 准备 (status, body, consumed, _) 场景数据
        status, body, consumed, _ = await invoke(
            boundary.RequestBodyLimitMiddleware(echo), chunks=[b"b" * 512], headers=headers
        )
        # 核对 status 满足 byte_budget_rejects_aggregate_before_parser 的预期契约
        assert status == 429
        # 核对 body 满足 byte_budget_rejects_aggregate_before_parser 的预期契约
        assert body["data"]["error_code"] == "REQUEST_BODY_BUDGET_EXCEEDED"
        # 核对 len、consumed、declared 满足 byte_budget_rejects_aggregate_before_parser 的预期契约
        assert len(consumed) == (0 if declared else 1)
        # 核对 calls 满足 byte_budget_rejects_aggregate_before_parser 的预期契约
        assert calls == 1
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Complete before checking a follow-up request, so no process-global budget survives this test.
        finish.set()
        # 求值 await first
        await first
    # 核对 invoke、boundary.RequestBodyLimitMiddleware、echo 满足 byte_budget_rejects_aggregate_before_parser 的预期契约
    assert (await invoke(boundary.RequestBodyLimitMiddleware(echo), chunks=[b"b" * 1024]))[0] == 200


async def test_receive_and_replay_share_one_input_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    """Already-used receiving time cannot be renewed when the route reads its buffered body."""
    # The delayed route performs no DB or provider work; only the shared input deadline is under test.
    monkeypatch.setattr(boundary.settings, "REQUEST_BODY_TIMEOUT_SECONDS", 0.02)

    async def delayed_reader(request_scope: Any, receive: Any, send: Any) -> None:
        """Attempt the first replay only after the original input deadline has passed."""
        # 等待 anyio.sleep 完成 delayed_reader 此阶段的边界操作
        await anyio.sleep(0.04)
        # 为 delayed_reader 准备 raw 场景数据
        raw = await boundary.read_request_bytes(Request(request_scope, receive))
        # 等待 JSONResponse(…) 完成 delayed_reader 此阶段的边界操作
        await JSONResponse({"bytes": len(raw)})(request_scope, receive, send)

    # 保留 result 的实际执行结果，供 receive_and_replay_share_one_input_deadline 核对行为
    result = await invoke(boundary.RequestBodyLimitMiddleware(delayed_reader), chunks=[b"ok"])
    # 核对 result 满足 receive_and_replay_share_one_input_deadline 的预期契约
    assert result[0] == 408
    # 核对 result 满足 receive_and_replay_share_one_input_deadline 的预期契约
    assert result[1]["data"]["error_code"] == "REQUEST_BODY_TIMEOUT"


@pytest.mark.parametrize("ending", ["normal", "cancel", "error", "disconnect"])
async def test_byte_reservations_recover_over_three_rounds(byte_budget: None, ending: str) -> None:
    """No exit path accumulates input reservations across successive requests."""
    # Each round reserves a declared body before any parsing; cancellation covers the owner finally.
    for _ in range(3):
        # 为 byte_reservations_recover_over_three_rounds 准备 (entered, finish) 场景数据
        entered, finish = asyncio.Event(), asyncio.Event()

        async def receive(entered: asyncio.Event = entered, finish: asyncio.Event = finish) -> dict[str, Any]:
            """Hold reservation before the first chunk or report a client disconnect."""
            # 调用 entered.set 完成 receive 此阶段的边界操作
            entered.set()
            # 等待 finish.wait 完成 receive 此阶段的边界操作
            await finish.wait()
            # 根据 ending 识别可提前完成的路径，避免继续执行后续步骤
            if ending == "disconnect":
                # 将 此分支约定的值 交还调用方，作为 receive 的处理结果
                return {"type": "http.disconnect"}
            # 用 ending 守住此处前置约束，不满足合法路径时立即拒绝继续
            if ending == "error":
                # 终止 receive 此条失败路径，将异常交给调用方决定后续处理
                raise OSError("transport failed")
            # 将 此分支约定的值 交还调用方，作为 receive 的处理结果
            return {"type": "http.request", "body": b"x" * 1024, "more_body": False}

        async def send(message: Any) -> None:
            """Consume the small response without retaining another body representation."""
            # 将 此分支约定的值 交还调用方，作为 send 的处理结果
            return None

        # 为 byte_reservations_recover_over_three_rounds 准备 wrapped 场景数据
        wrapped = boundary.RequestBodyLimitMiddleware(echo)
        # 为 byte_reservations_recover_over_three_rounds 准备 task 场景数据
        task = asyncio.create_task(wrapped(scope(headers=[(b"content-length", b"1024")]), receive, send))
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 asyncio.wait_for 完成 test_byte_reservations_recover_over_three_rounds 此阶段的边界操作
            await asyncio.wait_for(entered.wait(), 1)
            # 核对 boundary.input_snapshot 满足 byte_reservations_recover_over_three_rounds 的预期契约
            assert boundary.input_snapshot(8, 1024)["reserved_bytes"] == 1024
            # 依据 ending 区分处理路径，保证 test_byte_reservations_recover_over_three_rounds 只执行适用分支
            if ending == "cancel":
                # 调用 task.cancel 完成 test_byte_reservations_recover_over_three_rounds 此阶段的边界操作
                task.cancel("client gone")
            # 调用 finish.set 完成 test_byte_reservations_recover_over_three_rounds 此阶段的边界操作
            finish.set()
            # 保留 result 的实际执行结果，供 byte_reservations_recover_over_three_rounds 核对行为
            result = (await asyncio.gather(task, return_exceptions=True))[0]
            # 核对 ending、isinstance、result、OSError、asyncio.CancelledError 满足 byte_reservations_recover_over_three_rounds…
            assert (
                isinstance(result, (OSError, asyncio.CancelledError))
                if ending in {"cancel", "error"}
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else result is None
            )
            # 为 byte_reservations_recover_over_three_rounds 准备 snapshot 场景数据
            snapshot = boundary.input_snapshot(8, 1024)
            # 核对 snapshot 满足 byte_reservations_recover_over_three_rounds 的预期契约
            assert snapshot["reserved_bytes"] == snapshot["active"] == 0
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Make a failed assertion safe for the following round or test.
            finish.set()
            # 调用 task.cancel 完成 test_byte_reservations_recover_over_three_rounds 此阶段的边界操作
            task.cancel()
            # 等待 asyncio.gather 完成 test_byte_reservations_recover_over_three_rounds 此阶段的边界操作
            await asyncio.gather(task, return_exceptions=True)


@pytest.mark.parametrize("language", ["en", "zh-CN"])
@pytest.mark.parametrize("path", list(boundary.GATEWAY_PROTOCOLS))
async def test_budget_rejection_keeps_protocol_locale_and_retry_headers(
    byte_budget: None, language: str, path: str
) -> None:
    """Early overload is distinguishable and localized without invoking the model route."""
    # A declared body exceeds the aggregate cap but remains below every per-request route cap.
    called = False

    async def forbidden(*_args: Any) -> None:
        """Any route invocation would mean the budget was applied after business work."""
        # 复用并允许修改外层函数的状态 called
        nonlocal called
        # 为 forbidden 准备 called 场景数据
        called = True

    # 为 budget_rejection_keeps_protocol_locale_and_retry_headers 准备 (status, payload, consumed, sent) 场景数据
    status, payload, consumed, sent = await invoke(
        boundary.RequestBodyLimitMiddleware(forbidden),
        path=path,
        chunks=[b"x" * 1025],
        headers=[(b"content-length", b"1025"), (b"accept-language", language.encode())],
    )
    # 核对 status、called、consumed 满足 budget_rejection_keeps_protocol_locale_and_retry_headers 的预期契约
    assert status == 429 and not called and not consumed
    # 核对 payload 满足 budget_rejection_keeps_protocol_locale_and_retry_headers 的预期契约
    assert payload["error"]["code"] == "REQUEST_BODY_BUDGET_EXCEEDED"
    # 核对 get_message、payload、language 满足 budget_rejection_keeps_protocol_locale_and_retry_headers 的预期契约
    assert payload["error"]["message"] == get_message("REQUEST_BODY_BUDGET_EXCEEDED", lang=language)
    # 为 budget_rejection_keeps_protocol_locale_and_retry_headers 准备 headers 场景数据
    headers = dict(sent[0]["headers"])
    # 核对 headers 满足 budget_rejection_keeps_protocol_locale_and_retry_headers 的预期契约
    assert headers[b"retry-after"] == b"1" and headers[b"connection"] == b"close"
    # 核对 headers 满足 budget_rejection_keeps_protocol_locale_and_retry_headers 的预期契约
    assert headers[b"x-bustoken-accounting-version"] == b"1"
    # 核对 boundary.input_snapshot 满足 budget_rejection_keeps_protocol_locale_and_retry_headers 的预期契约
    assert boundary.input_snapshot(8, 1024)["reserved_bytes"] == 0


async def test_small_body_and_bodyless_get_remain_usable_at_byte_budget(byte_budget: None) -> None:
    """The byte cap does not replace count admission or block a bodyless health-style request."""
    # Reserve directly to isolate simultaneous small/empty inputs from response timing.
    lease = boundary._InputLease()
    # 调用 lease.reserve 完成 test_small_body_and_bodyless_get_remain_usable_at_byte_budget 此阶段的边界操作
    lease.reserve(768)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 保留 result 的实际执行结果，供 small_body_and_bodyless_get_remain_usable_at_byte_budget 核对行为
        result = await invoke(boundary.RequestBodyLimitMiddleware(echo), chunks=[b"x" * 256])
        # 核对 result 满足 small_body_and_bodyless_get_remain_usable_at_byte_budget 的预期契约
        assert result[0] == 200
        # 调用 lease.reserve 完成 test_small_body_and_bodyless_get_remain_usable_at_byte_budget 此阶段的边界操作
        lease.reserve(1024)
        # 保留 result 的实际执行结果，供 small_body_and_bodyless_get_remain_usable_at_byte_budget 核对行为
        result = await invoke(boundary.RequestBodyLimitMiddleware(echo), chunks=[b""], method="GET")
        # 核对 result 满足 small_body_and_bodyless_get_remain_usable_at_byte_budget 的预期契约
        assert result[0] == 200
        # 核对 boundary.input_snapshot 满足 small_body_and_bodyless_get_remain_usable_at_byte_budget 的预期契约
        assert boundary.input_snapshot(8, 1024)["reserved_bytes"] == 1024
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 lease.release 完成 test_small_body_and_bodyless_get_remain_usable_at_byte_budget 此阶段的边界操作
        lease.release()


@pytest.mark.parametrize("reader", ["framework", "explicit"])
async def test_deadline_applies_to_framework_replay_but_not_cached_bytes(
    reader: str,
) -> None:
    """Multipart/framework consumers cannot reset the deadline; already-read bytes need no new I/O."""

    # An expired scope is deterministic and does not require waiting for scheduler timing.
    async def app(request_scope: Any, receive: Any, send: Any) -> None:
        """Select a fresh read or an already-cached explicit body lookup."""
        # 为 app 准备 request 场景数据
        request = Request(request_scope, receive)
        # 依据 reader 区分处理路径，保证 app 只执行适用分支
        if reader == "explicit":
            # 核对 boundary.read_request_bytes、request 满足 app 的预期契约
            assert await boundary.read_request_bytes(request) == b"ok"
        # 为 app 准备 request_scope[boundary._INPUT_DEADLINE] 场景数据
        request_scope[boundary._INPUT_DEADLINE] = anyio.current_time() - 1
        # 为 app 准备 raw 场景数据
        raw = await request.body() if reader == "framework" else await boundary.read_request_bytes(request)
        # 等待 JSONResponse(…) 完成 app 此阶段的边界操作
        await JSONResponse({"bytes": len(raw)})(request_scope, receive, send)

    # 保留 result 的实际执行结果，供 deadline_applies_to_framework_replay_but_not_cached_bytes 核对行为
    result = await invoke(boundary.RequestBodyLimitMiddleware(app), chunks=[b"ok"])
    # 核对 result、reader 满足 deadline_applies_to_framework_replay_but_not_cached_bytes 的预期契约
    assert result[0] == (408 if reader == "framework" else 200)


@pytest.mark.parametrize("field", ["REQUEST_BODY_TIMEOUT_SECONDS", "GATEWAY_SEND_TIMEOUT_SECONDS"])
@pytest.mark.parametrize("value", [0, -1, float("nan"), float("inf"), 301])
def test_deadlines_reject_unbounded_configuration(field: str, value: float) -> None:
    """Invalid deadlines fail validation rather than disabling overload protection."""
    # Loading no env file keeps the assertion independent of deployment credentials/configuration.
    with pytest.raises(ValueError):
        # 调用 Settings 完成 test_deadlines_reject_unbounded_configuration 此阶段的边界操作
        Settings(_env_file=None, DEBUG=True, **{field: value})
