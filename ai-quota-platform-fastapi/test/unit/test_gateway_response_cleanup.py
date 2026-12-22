"""Own stream cleanup across ASGI send failures and repeated cancellation."""

# Events expose ownership boundaries without a load generator or timing benchmark.
import asyncio

# 装配 Any 依赖，使 test_gateway_response_cleanup 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_gateway_response_cleanup 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 anyio 依赖，使 test_gateway_response_cleanup 使用标准接口完成其职责
import anyio

# 装配 pytest 依赖，使 test_gateway_response_cleanup 使用标准接口完成其职责
import pytest

# 装配 BackgroundTask 依赖，使 test_gateway_response_cleanup 使用标准接口完成其职责
from starlette.background import BackgroundTask

# 装配 StreamingResponse 依赖，使 test_gateway_response_cleanup 使用标准接口完成其职责
from starlette.responses import StreamingResponse

# 复用真实实现 app.core.capacity，避免在本模块复制其规则
from app.core.capacity import RequestCapacity, RequestCapacityMiddleware

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import gateway_streaming, proxy_api

# 复用真实实现 app.domains.accounting.gateway_heartbeat，避免在本模块复制其规则
from app.domains.accounting.gateway_heartbeat import PeriodicHeartbeat

# 复用真实实现 test.unit.test_be08_live_gateway_stream，避免在本模块复制其规则
from test.unit.test_be08_live_gateway_stream import _live, _Upstream

# 复用真实实现 test.unit.test_request_body_limits，避免在本模块复制其规则
from test.unit.test_request_body_limits import scope


@pytest.mark.parametrize("trigger", ["cancel", "heartbeat"])
async def test_repeated_cancel_cannot_interrupt_read_cleanup(trigger: str) -> None:
    """The waiter joins a cancelled read exactly once before returning its primary failure."""
    # Keep the read's finally suspended so a second cancellation reaches the parent's join.
    started, cleaning, finish, failed = (asyncio.Event() for _ in range(4))
    # 为 repeated_cancel_cannot_interrupt_read_cleanup 准备 cleaned 场景数据
    cleaned = False

    async def read() -> bytes:
        """Model a transport that must finish asynchronous connection release."""
        # 复用并允许修改外层函数的状态 cleaned
        nonlocal cleaned
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 调用 started.set 完成 read 此阶段的边界操作
            started.set()
            # 等待 asyncio.Event(…).wait 完成 read 此阶段的边界操作
            await asyncio.Event().wait()
            # 将 此分支约定的值 交还调用方，作为 read 的处理结果
            return b"unreachable"
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # An interrupted finally represents the real lost transport cleanup.
            cleaning.set()
            # 等待 finish.wait 完成 read 此阶段的边界操作
            await finish.wait()
            # 为 read 准备 cleaned 场景数据
            cleaned = True

    async def renew() -> None:
        """Let the fixture select heartbeat failure independently from the read."""
        # 等待 failed.wait 完成 renew 此阶段的边界操作
        await failed.wait()
        # 终止 renew 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("lease failed")

    # Inject a controlled heartbeat rather than waiting for an interval.
    owner = PeriodicHeartbeat(renew, interval=60)
    # 为 repeated_cancel_cannot_interrupt_read_cleanup 准备 owner._task 场景数据
    owner._task = asyncio.create_task(renew())
    # 为 repeated_cancel_cannot_interrupt_read_cleanup 准备 waiter 场景数据
    waiter = asyncio.create_task(owner.wait(read()))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 asyncio.wait_for 完成 test_repeated_cancel_cannot_interrupt_read_cleanup 此阶段的边界操作
        await asyncio.wait_for(started.wait(), 1)
        # 依据 trigger 区分处理路径，保证 test_repeated_cancel_cannot_interrupt_read_cleanup 只执行适用分支
        if trigger == "cancel":
            # 调用 waiter.cancel 完成 test_repeated_cancel_cannot_interrupt_read_cleanup 此阶段的边界操作
            waiter.cancel("original cancellation")
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 调用 failed.set 完成 test_repeated_cancel_cannot_interrupt_read_cleanup 此阶段的边界操作
            failed.set()
        # 等待 asyncio.wait_for 完成 test_repeated_cancel_cannot_interrupt_read_cleanup 此阶段的边界操作
        await asyncio.wait_for(cleaning.wait(), 1)
        # 调用 waiter.cancel 完成 test_repeated_cancel_cannot_interrupt_read_cleanup 此阶段的边界操作
        waiter.cancel("second cancellation")
        # 等待 asyncio.sleep 完成 test_repeated_cancel_cannot_interrupt_read_cleanup 此阶段的边界操作
        await asyncio.sleep(0)
        # 等待 asyncio.sleep 完成 test_repeated_cancel_cannot_interrupt_read_cleanup 此阶段的边界操作
        await asyncio.sleep(0)
        # 核对 waiter.done 满足 repeated_cancel_cannot_interrupt_read_cleanup 的预期契约
        assert not waiter.done(), "the owner returned before transport cleanup"
        # 调用 finish.set 完成 test_repeated_cancel_cannot_interrupt_read_cleanup 此阶段的边界操作
        finish.set()
        # 为 repeated_cancel_cannot_interrupt_read_cleanup 准备 expected 场景数据
        expected = asyncio.CancelledError if trigger == "cancel" else RuntimeError
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 repeated_cancel_cannot_interrupt_read_cleanup 通过
        with pytest.raises(expected, match=r"original cancellation|lease failed"):
            # 求值 await waiter
            await waiter
        # 核对 cleaned 满足 repeated_cancel_cannot_interrupt_read_cleanup 的预期契约
        assert cleaned
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Even a failing baseline test must reap both child tasks without leaking into pytest.
        finish.set()
        # 调用 failed.set 完成 test_repeated_cancel_cannot_interrupt_read_cleanup 此阶段的边界操作
        failed.set()
        # 等待 asyncio.gather 完成 test_repeated_cancel_cannot_interrupt_read_cleanup 此阶段的边界操作
        await asyncio.gather(waiter, return_exceptions=True)
        # 完成 owner.stop 的资源收尾，避免 test_repeated_cancel_cannot_interrupt_read_cleanup 结束后继续占用该资源
        await owner.stop()


@pytest.mark.parametrize("spec", ["2.3", "2.4"])
@pytest.mark.parametrize("failure", ["headers", "body", "cancel", "disconnect"])
async def test_response_closes_live_stream_before_returning_capacity(
    monkeypatch: pytest.MonkeyPatch, spec: str, failure: str
) -> None:
    """Real ASGI response handling closes even a never-started or yield-suspended stream."""
    # The gateway stream and middleware remain real; only provider and accounting ports are inert.
    monkeypatch.setattr(gateway_streaming, "stream_output_validation_enabled", AsyncMock(return_value=False))
    # 为 response_closes_live_stream_before_returning_capacity 准备 upstream 场景数据
    upstream = _Upstream([b"data: one\n\n", b"data: two\n\n"])
    # 为 response_closes_live_stream_before_returning_capacity 准备 (live, machine, limiter) 场景数据
    live, machine, limiter = _live(upstream)
    # 调用 live._keepalive.start 完成 test_response_closes_live_stream_before_returning_capacity 此阶段的边界操作
    live._keepalive.start()
    # 为 response_closes_live_stream_before_returning_capacity 准备 (started, disconnect) 场景数据
    started, disconnect = asyncio.Event(), asyncio.Event()
    # 保留 response_type 的实际执行结果，供 response_closes_live_stream_before_returning_capacity 核对行为
    response_type = getattr(proxy_api, "GatewayStreamingResponse", None)
    # 保留 response 的实际执行结果，供 response_closes_live_stream_before_returning_capacity 核对行为
    response = (
        response_type(live, "openai_chat")
        if response_type is not None
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else StreamingResponse(proxy_api._stream_bytes_with_errors(live, "openai_chat"))
    )
    # 为 response_closes_live_stream_before_returning_capacity 准备 budget 场景数据
    budget = RequestCapacity()
    # 为 response_closes_live_stream_before_returning_capacity 准备 wrapped 场景数据
    wrapped = RequestCapacityMiddleware(response, budget)
    # 为 response_closes_live_stream_before_returning_capacity 准备 request_scope 场景数据
    request_scope = scope()
    # 为 response_closes_live_stream_before_returning_capacity 准备 request_scope['asgi']['spec_version'] 场景数据
    request_scope["asgi"]["spec_version"] = spec

    async def receive() -> dict[str, str]:
        """Deliver an explicit disconnect while the sender is under backpressure."""
        # 等待 disconnect.wait 完成 receive 此阶段的边界操作
        await disconnect.wait()
        # 将 此分支约定的值 交还调用方，作为 receive 的处理结果
        return {"type": "http.disconnect"}

    async def send(message: dict[str, Any]) -> None:
        """Fail before first iteration or suspend after a yielded chunk."""
        # 用 failure、message 守住此处前置约束，不满足合法路径时立即拒绝继续
        if message["type"] == "http.response.start" and failure == "headers":
            # 终止 send 此条失败路径，将异常交给调用方决定后续处理
            raise OSError("headers failed")
        # 依据 message.get 区分处理路径，保证 send 只执行适用分支
        if message["type"] == "http.response.body" and message.get("body"):
            # 调用 started.set 完成 send 此阶段的边界操作
            started.set()
            # 用 failure 守住此处前置约束，不满足合法路径时立即拒绝继续
            if failure == "body":
                # 终止 send 此条失败路径，将异常交给调用方决定后续处理
                raise OSError("body failed")
            # 等待 asyncio.Event(…).wait 完成 send 此阶段的边界操作
            await asyncio.Event().wait()

    # 为 response_closes_live_stream_before_returning_capacity 准备 task 场景数据
    task = asyncio.create_task(wrapped(request_scope, receive, send))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Disconnect support must hold on both ASGI specifications, without depending on GC.
        if failure in {"cancel", "disconnect"}:
            # 等待 asyncio.wait_for 完成 test_response_closes_live_stream_before_returning_capacity 此阶段的边界操作
            await asyncio.wait_for(started.wait(), 1)
            # 依据 failure 区分处理路径，保证 test_response_closes_live_stream_before_returning_capacity 只执行适用分支
            if failure == "cancel":
                # 调用 task.cancel 完成 test_response_closes_live_stream_before_returning_capacity 此阶段的边界操作
                task.cancel("client gone")
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 调用 disconnect.set 完成 test_response_closes_live_stream_before_returning_capacity 此阶段的边界操作
                disconnect.set()
        # 为 response_closes_live_stream_before_returning_capacity 准备 (done, _) 场景数据
        done, _ = await asyncio.wait({task}, timeout=0.5)
        # 核对 done 满足 response_closes_live_stream_before_returning_capacity 的预期契约
        assert done, "the disconnected response remained blocked in send"
        # 等待 asyncio.gather 完成 test_response_closes_live_stream_before_returning_capacity 此阶段的边界操作
        await asyncio.gather(task, return_exceptions=True)
        # 核对 upstream.closed 满足 response_closes_live_stream_before_returning_capacity 的预期契约
        assert upstream.closed
        # 核对 response_closes_live_stream_before_returning_capacity 的调用或失败契约，防止仅返回成功而漏验副作用
        machine.disconnect_stream_attempt.assert_awaited_once()
        # 核对 response_closes_live_stream_before_returning_capacity 的调用或失败契约，防止仅返回成功而漏验副作用
        machine.complete_stream_attempt.assert_not_awaited()
        # 核对 response_closes_live_stream_before_returning_capacity 的调用或失败契约，防止仅返回成功而漏验副作用
        limiter.release.assert_awaited_once()
        # 核对 live._keepalive._task.done 满足 response_closes_live_stream_before_returning_capacity 的预期契约
        assert live._keepalive._task.done()
        # 核对 budget.snapshot 满足 response_closes_live_stream_before_returning_capacity 的预期契约
        assert budget.snapshot(32)["active"] == budget.snapshot(32)["sse_active"] == 0
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Baseline failures deliberately leave a live iterator; reclaim it only after assertions.
        task.cancel()
        # 等待 asyncio.gather 完成 test_response_closes_live_stream_before_returning_capacity 此阶段的边界操作
        await asyncio.gather(task, return_exceptions=True)
        # 把资源使用限定在 anyio.CancelScope(shield=True) 内，退出时交还上下文管理器收尾
        with anyio.CancelScope(shield=True):
            # 完成 response.body_iterator.aclose 的资源收尾，避免 test_response_closes_live_stream_before_returning_capacity 结束后继…
            await response.body_iterator.aclose()
            # 等待 live._disconnect 完成 test_response_closes_live_stream_before_returning_capacity 此阶段的边界操作
            await live._disconnect()
            # 等待 live.release 完成 test_response_closes_live_stream_before_returning_capacity 此阶段的边界操作
            await live.release()


@pytest.mark.parametrize("phase", ["headers", "body", "final"])
async def test_stalled_send_has_deadline_and_finishes_cleanup(monkeypatch: pytest.MonkeyPatch, phase: str) -> None:
    """A client that never reads cannot retain upstream/heartbeat/capacity indefinitely."""
    # A short injected send deadline is a deterministic boundary check, not a latency benchmark.
    monkeypatch.setattr(proxy_api.settings, "GATEWAY_SEND_TIMEOUT_SECONDS", 0.02)
    # 为 stalled_send_has_deadline_and_finishes_cleanup 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway_streaming, "stream_output_validation_enabled", AsyncMock(return_value=False))
    # 为 stalled_send_has_deadline_and_finishes_cleanup 准备 (live, machine, limiter) 场景数据
    live, machine, limiter = _live(_Upstream([b"data: one\n\n"]))
    # The production adapter starts renewal while opening upstream, before sending any response headers.
    live._keepalive.start()
    # 保留 response 的实际执行结果，供 stalled_send_has_deadline_and_finishes_cleanup 核对行为
    response = proxy_api.GatewayStreamingResponse(live, "openai_chat")
    # 为 stalled_send_has_deadline_and_finishes_cleanup 准备 budget 场景数据
    budget = RequestCapacity()

    async def receive() -> Any:
        """Keep the connection present; only send backpressure should terminate this case."""
        # 等待 asyncio.Event(…).wait 完成 receive 此阶段的边界操作
        await asyncio.Event().wait()

    async def send(message: dict[str, Any]) -> None:
        """Block at exactly one of the three ASGI sending boundaries."""
        # 为 send 准备 selected 场景数据
        selected = "headers" if message["type"] == "http.response.start" else "body" if message.get("body") else "final"
        # 依据 phase、selected 区分处理路径，保证 send 只执行适用分支
        if phase == selected:
            # 等待 asyncio.Event(…).wait 完成 send 此阶段的边界操作
            await asyncio.Event().wait()

    # The original stream is settled before the final empty frame, but earlier stalls retain unknown responsibility.
    result = await asyncio.wait_for(
        asyncio.gather(RequestCapacityMiddleware(response, budget)(scope(), receive, send), return_exceptions=True), 1
    )
    # 核对 isinstance、Exception、result 满足 stalled_send_has_deadline_and_finishes_cleanup 的预期契约
    assert isinstance(result[0], Exception)
    # 核对 live._upstream.closed、live._keepalive._task.done 满足 stalled_send_has_deadline_and_finishes_cleanup 的预期契约
    assert live._upstream.closed and live._keepalive._task.done()
    # 核对 stalled_send_has_deadline_and_finishes_cleanup 的调用或失败契约，防止仅返回成功而漏验副作用
    limiter.release.assert_awaited_once()
    # 核对 machine.complete_stream_attempt.await_count、int、phase 满足 stalled_send_has_deadline_and_finishes_cleanup 的预期契约
    assert machine.complete_stream_attempt.await_count == int(phase == "final")
    # 核对 machine.disconnect_stream_attempt.await_count、int、phase 满足 stalled_send_has_deadline_and_finishes_cleanup 的预期契约
    assert machine.disconnect_stream_attempt.await_count == int(phase != "final")
    # 核对 budget.snapshot 满足 stalled_send_has_deadline_and_finishes_cleanup 的预期契约
    assert budget.snapshot(32)["active"] == 0


@pytest.mark.parametrize("spec", ["2.3", "2.4"])
async def test_second_cancel_during_terminal_recovery_keeps_request_slot(
    monkeypatch: pytest.MonkeyPatch, spec: str
) -> None:
    """A repeated client cancel cannot strand recovery or release the full-request slot early."""
    # Suspend the terminal port, so the test observes the interval that previously lost cleanup ownership.
    monkeypatch.setattr(gateway_streaming, "stream_output_validation_enabled", AsyncMock(return_value=False))
    # 为 second_cancel_during_terminal_recovery_keeps_request_slot 准备 (recovering, finish) 场景数据
    recovering, finish = asyncio.Event(), asyncio.Event()
    # 为 second_cancel_during_terminal_recovery_keeps_request_slot 准备 (live, machine, limiter) 场景数据
    live, machine, limiter = _live(_Upstream([b"data: one\n\n"]))

    async def recover(*_args: Any) -> None:
        """Stand in for one awaited, bounded durable terminal operation."""
        # 调用 recovering.set 完成 recover 此阶段的边界操作
        recovering.set()
        # 等待 finish.wait 完成 recover 此阶段的边界操作
        await finish.wait()

    # 为 second_cancel_during_terminal_recovery_keeps_request_slot 准备 machine.disconnect_stream_attempt.side_effect 场景数据
    machine.disconnect_stream_attempt.side_effect = recover
    # 保留 response 的实际执行结果，供 second_cancel_during_terminal_recovery_keeps_request_slot 核对行为
    response = proxy_api.GatewayStreamingResponse(live, "openai_chat")
    # 为 second_cancel_during_terminal_recovery_keeps_request_slot 准备 budget 场景数据
    budget = RequestCapacity()
    # 为 second_cancel_during_terminal_recovery_keeps_request_slot 准备 request_scope 场景数据
    request_scope = scope()
    # 为 second_cancel_during_terminal_recovery_keeps_request_slot 准备 request_scope['asgi']['spec_version'] 场景数据
    request_scope["asgi"]["spec_version"] = spec

    async def receive() -> Any:
        """Do not introduce a second independent disconnect source."""
        # 等待 asyncio.Event(…).wait 完成 receive 此阶段的边界操作
        await asyncio.Event().wait()

    async def send(message: dict[str, Any]) -> None:
        """Fail before the first iteration, exercising explicit unopened-stream cleanup."""
        # 终止 send 此条失败路径，将异常交给调用方决定后续处理
        raise OSError("transport closed")

    # 为 second_cancel_during_terminal_recovery_keeps_request_slot 准备 task 场景数据
    task = asyncio.create_task(RequestCapacityMiddleware(response, budget)(request_scope, receive, send))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 asyncio.wait_for 完成 test_second_cancel_during_terminal_recovery_keeps_request_slot 此阶段的边界操作
        await asyncio.wait_for(recovering.wait(), 1)
        # 调用 task.cancel 完成 test_second_cancel_during_terminal_recovery_keeps_request_slot 此阶段的边界操作
        task.cancel("first repeated cancel")
        # 等待 asyncio.sleep 完成 test_second_cancel_during_terminal_recovery_keeps_request_slot 此阶段的边界操作
        await asyncio.sleep(0)
        # 调用 task.cancel 完成 test_second_cancel_during_terminal_recovery_keeps_request_slot 此阶段的边界操作
        task.cancel("second repeated cancel")
        # 等待 asyncio.sleep 完成 test_second_cancel_during_terminal_recovery_keeps_request_slot 此阶段的边界操作
        await asyncio.sleep(0)
        # 核对 task.done、budget.snapshot 满足 second_cancel_during_terminal_recovery_keeps_request_slot 的预期契约
        assert not task.done() and budget.snapshot(32)["active"] == 1
        # 核对 second_cancel_during_terminal_recovery_keeps_request_slot 的调用或失败契约，防止仅返回成功而漏验副作用
        limiter.release.assert_not_awaited()
        # 调用 finish.set 完成 test_second_cancel_during_terminal_recovery_keeps_request_slot 此阶段的边界操作
        finish.set()
        # 等待 asyncio.gather 完成 test_second_cancel_during_terminal_recovery_keeps_request_slot 此阶段的边界操作
        await asyncio.gather(task, return_exceptions=True)
        # 核对 live._close_task.done、live._disconnect_task.done 满足 second_cancel_during_terminal_recovery_keeps_request_s…
        assert live._close_task.done() and live._disconnect_task.done()
        # 核对 live._upstream.closed、budget.snapshot 满足 second_cancel_during_terminal_recovery_keeps_request_slot 的预期契约
        assert live._upstream.closed and budget.snapshot(32)["active"] == 0
        # 核对 second_cancel_during_terminal_recovery_keeps_request_slot 的调用或失败契约，防止仅返回成功而漏验副作用
        machine.disconnect_stream_attempt.assert_awaited_once()
        # 核对 second_cancel_during_terminal_recovery_keeps_request_slot 的调用或失败契约，防止仅返回成功而漏验副作用
        limiter.release.assert_awaited_once()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Failure diagnostics must never leave the controlled recovery task blocked.
        finish.set()
        # 等待 asyncio.gather 完成 test_second_cancel_during_terminal_recovery_keeps_request_slot 此阶段的边界操作
        await asyncio.gather(task, return_exceptions=True)


@pytest.mark.parametrize("protocol", ["openai_chat", "openai_responses", "anthropic_messages"])
async def test_success_keeps_exact_sse_and_background_work(monkeypatch: pytest.MonkeyPatch, protocol: str) -> None:
    """Normal completion retains bytes, one settlement and post-response background behavior."""
    # Include an unfinished final event to exercise the real SSE decoration wrapper.
    monkeypatch.setattr(gateway_streaming, "stream_output_validation_enabled", AsyncMock(return_value=False))
    # 为 success_keeps_exact_sse_and_background_work 准备 original 场景数据
    original = [b"data: one\n\n", b"data: two"]
    # 为 success_keeps_exact_sse_and_background_work 准备 (live, machine, limiter) 场景数据
    live, machine, limiter = _live(_Upstream(original))
    # 保留 response 的实际执行结果，供 success_keeps_exact_sse_and_background_work 核对行为
    response = proxy_api.GatewayStreamingResponse(live, protocol)
    # 为 success_keeps_exact_sse_and_background_work 准备 background 场景数据
    background = AsyncMock()
    # 保留 response.background 的实际执行结果，供 success_keeps_exact_sse_and_background_work 核对行为
    response.background = BackgroundTask(background)
    # 为 success_keeps_exact_sse_and_background_work 准备 sent 场景数据
    sent: list[dict[str, Any]] = []

    async def receive() -> Any:
        """Keep the response connected until normal EOF cancels the listener."""
        # 等待 asyncio.Event(…).wait 完成 receive 此阶段的边界操作
        await asyncio.Event().wait()

    async def send(message: dict[str, Any]) -> None:
        """Preserve ASGI frames for comparison without a network coalescing layer."""
        # 通过 sent.append 维护 send 的阶段集合，使后续成员处理基于最新状态
        sent.append(message)

    # 等待 response 完成 test_success_keeps_exact_sse_and_background_work 此阶段的边界操作
    await response(scope(), receive, send)
    # 核对 Constant.join、original、message.get、sent 满足 success_keeps_exact_sse_and_background_work 的预期契约
    assert b"".join(message.get("body", b"") for message in sent) == b"".join(original)
    # 核对 sent 满足 success_keeps_exact_sse_and_background_work 的预期契约
    assert sent[-1] == {"type": "http.response.body", "body": b"", "more_body": False}
    # 核对 success_keeps_exact_sse_and_background_work 的调用或失败契约，防止仅返回成功而漏验副作用
    machine.complete_stream_attempt.assert_awaited_once()
    # 核对 success_keeps_exact_sse_and_background_work 的调用或失败契约，防止仅返回成功而漏验副作用
    machine.disconnect_stream_attempt.assert_not_awaited()
    # 核对 success_keeps_exact_sse_and_background_work 的调用或失败契约，防止仅返回成功而漏验副作用
    limiter.release.assert_awaited_once()
    # 核对 success_keeps_exact_sse_and_background_work 的调用或失败契约，防止仅返回成功而漏验副作用
    background.assert_awaited_once()


async def test_open_result_returning_with_cancel_still_has_a_resource_owner() -> None:
    """A successful upstream open racing client cancellation cannot discard its response handle."""
    # Queue cancellation just before the open Task returns its handle to the waiting parent.
    upstream = _Upstream([b"data: one\n\n"])
    # 为 open_result_returning_with_cancel_still_has_a_resource_owner 准备 (live, machine, limiter) 场景数据
    live, machine, limiter = _live(None)
    # 固定 parent 的字段类型边界，供构造与后续校验保持一致
    parent: asyncio.Task[None]

    async def open_upstream(_command: Any) -> Any:
        """Return a resource successfully while its parent is scheduled to be cancelled."""
        # 调用 asyncio.get_running_loop(…).call_soon 完成 open_upstream 此阶段的边界操作
        asyncio.get_running_loop().call_soon(parent.cancel, "open raced cancellation")
        # 将 upstream 交还调用方，作为 open_upstream 的处理结果
        return upstream

    # 为 open_result_returning_with_cancel_still_has_a_resource_owner 准备 machine.open_upstream_stream 场景数据
    machine.open_upstream_stream = AsyncMock(side_effect=open_upstream)

    async def request() -> None:
        """Use the same open-failure responsibilities as the production stream adapter."""
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 live.open 完成 request 此阶段的边界操作
            await live.open(object())
        # 捕获此处列出的异常，按该分支的规则处理失败
        except BaseException:
            # 等待 live._disconnect 完成 request 此阶段的边界操作
            await live._disconnect()
            # 终止 request 此条失败路径，将异常交给调用方决定后续处理
            raise
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 等待 live.release 完成 request 此阶段的边界操作
            await live.release()

    # 为 open_result_returning_with_cancel_still_has_a_resource_owner 准备 parent 场景数据
    parent = asyncio.create_task(request())
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 open_result_returning_with_cancel_still_has_a_resource_owner 通过
    with pytest.raises(asyncio.CancelledError, match="open raced cancellation"):
        # 求值 await parent
        await parent
    # 核对 upstream.closed 满足 open_result_returning_with_cancel_still_has_a_resource_owner 的预期契约
    assert upstream.closed, "a completed open lost its handle before the parent assignment"
    # 核对 open_result_returning_with_cancel_still_has_a_resource_owner 的调用或失败契约，防止仅返回成功而漏验副作用
    machine.disconnect_stream_attempt.assert_awaited_once()
    # 核对 open_result_returning_with_cancel_still_has_a_resource_owner 的调用或失败契约，防止仅返回成功而漏验副作用
    limiter.release.assert_awaited_once()
