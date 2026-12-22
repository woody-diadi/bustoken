"""Completed reads avoid aggregate allocation while active reads retain supervised cleanup."""

# Deterministic events and completed futures cover races without external I/O or timing benchmarks.
import asyncio

# 装配 AsyncGenerator 依赖，使 test_gateway_heartbeat_wait 使用标准接口完成其职责
from collections.abc import AsyncGenerator

# 装配 Literal 依赖，使 test_gateway_heartbeat_wait 使用标准接口完成其职责
from typing import Literal

# 装配 Mock 依赖，使 test_gateway_heartbeat_wait 使用标准接口完成其职责
from unittest.mock import Mock

# 装配 pytest 依赖，使 test_gateway_heartbeat_wait 使用标准接口完成其职责
import pytest

# Exercise the real shared owner used by streaming and non-streaming gateway operations.
from app.domains.accounting.gateway_heartbeat import PeriodicHeartbeat


# Every case owns and joins its heartbeat within the test's event loop.
pytestmark = pytest.mark.asyncio


async def no_renewal() -> None:
    """Keep the long-interval heartbeat idle while deterministic reads are exercised."""
    # No lease or database work is needed to verify the read owner's cleanup contract.
    return None


@pytest.mark.parametrize("cooperative", [False, True])
async def test_completed_stream_reads_do_not_create_aggregate_futures(
    monkeypatch: pytest.MonkeyPatch, cooperative: bool
) -> None:
    """A finite stream keeps its exact bytes and EOF without one aggregate per completed read."""
    # A synchronous spy preserves gather's real Future and scheduling behavior.
    aggregate = Mock(wraps=asyncio.gather)
    # 为 completed_stream_reads_do_not_create_aggregate_futures 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(asyncio, "gather", aggregate)
    # 为 completed_stream_reads_do_not_create_aggregate_futures 准备 owner 场景数据
    owner = PeriodicHeartbeat(no_renewal, interval=3600)
    # 按此处筛选与映射规则准备 expected，限定后续处理的数据范围
    expected = [bytes([index]) * 64 for index in range(32)]

    async def stream() -> AsyncGenerator[bytes, None]:
        """Produce the finite fixture, optionally suspending once before each fragment."""
        # Both read shapes must keep the same cleanup allocation bound.
        for chunk in expected:
            # 依据 cooperative 区分处理路径，保证 stream 只执行适用分支
            if cooperative:
                # 等待 asyncio.sleep 完成 stream 此阶段的边界操作
                await asyncio.sleep(0)
            # 向调用方逐项交付 chunk
            yield chunk

    # 为 completed_stream_reads_do_not_create_aggregate_futures 准备 iterator 场景数据
    iterator = stream()
    # 保留 output 的实际执行结果，供 completed_stream_reads_do_not_create_aggregate_futures 核对行为
    output: list[bytes] = []
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Match the production relay's separate read operations and terminal EOF.
        for _ in expected:
            # 通过 output.append 维护 test_completed_stream_reads_do_not_create_aggregate_futures 的阶段集合，使后续成员处理基于最新状态
            output.append(await owner.wait(anext(iterator)))
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 completed_stream_reads_do_not_create_aggregate_futures 通过
        with pytest.raises(StopAsyncIteration):
            # 等待 owner.wait 完成 test_completed_stream_reads_do_not_create_aggregate_futures 此阶段的边界操作
            await owner.wait(anext(iterator))
        # 核对 output、expected 满足 completed_stream_reads_do_not_create_aggregate_futures 的预期契约
        assert output == expected
        # 核对 aggregate.call_count 满足 completed_stream_reads_do_not_create_aggregate_futures 的预期契约
        assert aggregate.call_count == 0
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # The fixture owns both resources even if a work-count assertion fails on the old implementation.
        await iterator.aclose()
        # 完成 owner.stop 的资源收尾，避免 test_completed_stream_reads_do_not_create_aggregate_futures 结束后继续占用该资源
        await owner.stop()
    # 调用 owner.check 完成 test_completed_stream_reads_do_not_create_aggregate_futures 此阶段的边界操作
    owner.check()


@pytest.mark.parametrize("ending", ["success", "error", "cancel", "eof"])
async def test_already_finished_future_preserves_result_or_exception(
    monkeypatch: pytest.MonkeyPatch, ending: Literal["success", "error", "cancel", "eof"]
) -> None:
    """Already-finished Awaitables preserve values, cancellation messages, errors and EOF."""
    # wait also accepts existing Futures; the fast cleanup must not assume it always created a Task.
    operation: asyncio.Future[bytes] = asyncio.get_running_loop().create_future()
    # 为 already_finished_future_preserves_result_or_exception 准备 aggregate 场景数据
    aggregate = Mock(wraps=asyncio.gather)
    # 为 already_finished_future_preserves_result_or_exception 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(asyncio, "gather", aggregate)
    # 为 already_finished_future_preserves_result_or_exception 准备 owner 场景数据
    owner = PeriodicHeartbeat(no_renewal, interval=3600)
    # 依据 ending 区分处理路径，保证 test_already_finished_future_preserves_result_or_exception 只执行适用分支
    if ending == "success":
        # 调用 operation.set_result 完成 test_already_finished_future_preserves_result_or_exception 此阶段的边界操作
        operation.set_result(b"original bytes")
    # 依据 ending 区分处理路径，保证 test_already_finished_future_preserves_result_or_exception 只执行适用分支
    elif ending == "error":
        # 调用 operation.set_exception 完成 test_already_finished_future_preserves_result_or_exception 此阶段的边界操作
        operation.set_exception(ValueError("read failed"))
    # 依据 ending 区分处理路径，保证 test_already_finished_future_preserves_result_or_exception 只执行适用分支
    elif ending == "cancel":
        # 调用 operation.cancel 完成 test_already_finished_future_preserves_result_or_exception 此阶段的边界操作
        operation.cancel("read cancelled")
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 调用 operation.set_exception 完成 test_already_finished_future_preserves_result_or_exception 此阶段的边界操作
        operation.set_exception(StopAsyncIteration())
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # The original body still owns propagation; cleanup must not mask its terminal result.
        if ending == "success":
            # 核对 owner.wait、operation 满足 already_finished_future_preserves_result_or_exception 的预期契约
            assert await owner.wait(operation) == b"original bytes"
        # 依据 ending 区分处理路径，保证 test_already_finished_future_preserves_result_or_exception 只执行适用分支
        elif ending == "error":
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 already_finished_future_preserves_result_or_exception 通过
            with pytest.raises(ValueError, match="read failed"):
                # 等待 owner.wait 完成 test_already_finished_future_preserves_result_or_exception 此阶段的边界操作
                await owner.wait(operation)
        # 依据 ending 区分处理路径，保证 test_already_finished_future_preserves_result_or_exception 只执行适用分支
        elif ending == "cancel":
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 already_finished_future_preserves_result_or_exception 通过
            with pytest.raises(asyncio.CancelledError, match="read cancelled"):
                # 等待 owner.wait 完成 test_already_finished_future_preserves_result_or_exception 此阶段的边界操作
                await owner.wait(operation)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 already_finished_future_preserves_result_or_exception 通过
            with pytest.raises(StopAsyncIteration):
                # 等待 owner.wait 完成 test_already_finished_future_preserves_result_or_exception 此阶段的边界操作
                await owner.wait(operation)
        # 核对 aggregate.call_count 满足 already_finished_future_preserves_result_or_exception 的预期契约
        assert aggregate.call_count == 0
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # A read failure cannot leave the idle renewal owner alive after this case.
        await owner.stop()
    # 调用 owner.check 完成 test_already_finished_future_preserves_result_or_exception 此阶段的边界操作
    owner.check()


@pytest.mark.parametrize("read_fails", [False, True])
async def test_completion_and_client_cancel_retrieve_finished_read_exception(
    monkeypatch: pytest.MonkeyPatch, read_fails: bool
) -> None:
    """A cancelled waiter observes a concurrently completed read without replacing cancellation."""
    # Complete and cancel in one callback so the finally block sees a done operation deterministically.
    loop = asyncio.get_running_loop()
    # 为 completion_and_client_cancel_retrieve_finished_read_exception 准备 operation 场景数据
    operation: asyncio.Future[bytes] = loop.create_future()
    # 为 completion_and_client_cancel_retrieve_finished_read_exception 准备 aggregate 场景数据
    aggregate = Mock(wraps=asyncio.gather)
    # 为 completion_and_client_cancel_retrieve_finished_read_exception 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(asyncio, "gather", aggregate)
    # 为 completion_and_client_cancel_retrieve_finished_read_exception 准备 owner 场景数据
    owner = PeriodicHeartbeat(no_renewal, interval=3600)
    # 为 completion_and_client_cancel_retrieve_finished_read_exception 准备 waiter 场景数据
    waiter = asyncio.create_task(owner.wait(operation))
    # 等待 asyncio.sleep 完成 test_completion_and_client_cancel_retrieve_finished_read_exception 此阶段的边界操作
    await asyncio.sleep(0)

    def complete_and_cancel() -> None:
        """Finish the read before delivering the same-turn client cancellation."""
        # A stored read error must be retrieved even though pending.result never runs.
        if read_fails:
            # 调用 operation.set_exception 完成 complete_and_cancel 此阶段的边界操作
            operation.set_exception(ValueError("late read failure"))
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 调用 operation.set_result 完成 complete_and_cancel 此阶段的边界操作
            operation.set_result(b"original bytes")
        # 调用 waiter.cancel 完成 complete_and_cancel 此阶段的边界操作
        waiter.cancel("client disconnected")

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # The externally visible cancellation message and warning state are part of the regression contract.
        loop.call_soon(complete_and_cancel)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 completion_and_client_cancel_retrieve_finished_read_exception 通过
        with pytest.raises(asyncio.CancelledError, match="client disconnected"):
            # 求值 await waiter
            await waiter
        # 核对 operation.done、getattr 满足 completion_and_client_cancel_retrieve_finished_read_exception 的预期契约
        assert operation.done() and getattr(operation, "_log_traceback", None) is False
        # 核对 aggregate.call_count 满足 completion_and_client_cancel_retrieve_finished_read_exception 的预期契约
        assert aggregate.call_count == 0
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # No read is active at this boundary, and the heartbeat is still explicitly joined.
        await owner.stop()
    # 调用 owner.check 完成 test_completion_and_client_cancel_retrieve_finished_read_exception 此阶段的边界操作
    owner.check()


@pytest.mark.parametrize("trigger", ["client_cancel", "lease_failure"])
@pytest.mark.parametrize("cleanup_fails", [False, True])
async def test_active_read_still_joins_cleanup_and_preserves_original_failure(
    monkeypatch: pytest.MonkeyPatch,
    trigger: Literal["client_cancel", "lease_failure"],
    cleanup_fails: bool,
) -> None:
    """Active reads retain asynchronous joining and cannot replace the triggering failure."""
    # Events keep cleanup suspended until the test confirms the outer wait has not returned early.
    started, cleanup_started, cleanup_gate, fail_renewal = (
        asyncio.Event(),
        asyncio.Event(),
        asyncio.Event(),
        asyncio.Event(),
    )
    # 为 active_read_still_joins_cleanup_and_preserves_original_failure 准备 cleaned 场景数据
    cleaned = False

    async def renewal() -> None:
        """Fail only at the explicitly selected heartbeat boundary."""
        # A real Task supplies heartbeat failure independently of the read's cleanup.
        await fail_renewal.wait()
        # 终止 renewal 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("lease lost")

    async def read() -> bytes:
        """Keep one read active and make its cancellation cleanup observable."""
        # 复用并允许修改外层函数的状态 cleaned
        nonlocal cleaned
        # The cancelled child owns cleanup; its optional secondary failure must be suppressed by joining.
        try:
            # 调用 started.set 完成 read 此阶段的边界操作
            started.set()
            # 等待 asyncio.Event(…).wait 完成 read 此阶段的边界操作
            await asyncio.Event().wait()
            # 将 此分支约定的值 交还调用方，作为 read 的处理结果
            return b"unreachable"
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 调用 cleanup_started.set 完成 read 此阶段的边界操作
            cleanup_started.set()
            # 等待 cleanup_gate.wait 完成 read 此阶段的边界操作
            await cleanup_gate.wait()
            # 为 read 准备 cleaned 场景数据
            cleaned = True
            # 用 cleanup_fails 守住此处前置约束，不满足合法路径时立即拒绝继续
            if cleanup_fails:
                # 终止 read 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("secondary cleanup failure")

    # 为 active_read_still_joins_cleanup_and_preserves_original_failure 准备 owner 场景数据
    owner = PeriodicHeartbeat(no_renewal, interval=3600)
    # 为 active_read_still_joins_cleanup_and_preserves_original_failure 准备 aggregate 场景数据
    aggregate = Mock(wraps=asyncio.gather)
    # 为 active_read_still_joins_cleanup_and_preserves_original_failure 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(asyncio, "gather", aggregate)
    # The injected Task removes timer dependence while preserving the owner's real wait/check/stop methods.
    renewal_task = asyncio.create_task(renewal())
    # 为 active_read_still_joins_cleanup_and_preserves_original_failure 准备 owner._task 场景数据
    owner._task = renewal_task
    # 为 active_read_still_joins_cleanup_and_preserves_original_failure 准备 waiter 场景数据
    waiter = asyncio.create_task(owner.wait(read()))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Cancellation and renewal failure must both enter the original active-operation join.
        await started.wait()
        # 依据 trigger 区分处理路径，保证 test_active_read_still_joins_cleanup_and_preserves_original_failure 只执行适用分支
        if trigger == "client_cancel":
            # 调用 waiter.cancel 完成 test_active_read_still_joins_cleanup_and_preserves_original_failure 此阶段的边界操作
            waiter.cancel("client disconnected")
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 调用 fail_renewal.set 完成 test_active_read_still_joins_cleanup_and_preserves_original_failure 此阶段的边界操作
            fail_renewal.set()
        # 等待 cleanup_started.wait 完成 test_active_read_still_joins_cleanup_and_preserves_original_failure 此阶段的边界操作
        await cleanup_started.wait()
        # 核对 cleaned、waiter.done 满足 active_read_still_joins_cleanup_and_preserves_original_failure 的预期契约
        assert not waiter.done() and not cleaned
        # 核对 aggregate.call_count 满足 active_read_still_joins_cleanup_and_preserves_original_failure 的预期契约
        assert aggregate.call_count == 1
        # 调用 cleanup_gate.set 完成 test_active_read_still_joins_cleanup_and_preserves_original_failure 此阶段的边界操作
        cleanup_gate.set()
        # Keep the primary failure even if the cancelled read raises during its own cleanup.
        if trigger == "client_cancel":
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 active_read_still_joins_cleanup_and_preserves_original_failure 通过
            with pytest.raises(asyncio.CancelledError, match="client disconnected"):
                # 求值 await waiter
                await waiter
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 active_read_still_joins_cleanup_and_preserves_original_failure 通过
            with pytest.raises(RuntimeError, match="lease lost"):
                # 求值 await waiter
                await waiter
        # 核对 cleaned 满足 active_read_still_joins_cleanup_and_preserves_original_failure 的预期契约
        assert cleaned
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Release controlled resources even if an assertion fails, without changing production stop semantics.
        cleanup_gate.set()
        # 调用 fail_renewal.set 完成 test_active_read_still_joins_cleanup_and_preserves_original_failure 此阶段的边界操作
        fail_renewal.set()
        # 完成 owner.stop 的资源收尾，避免 test_active_read_still_joins_cleanup_and_preserves_original_failure 结束后继续占用该资源
        await owner.stop()


@pytest.mark.parametrize("eof", [False, True])
async def test_simultaneous_read_and_heartbeat_failure_keeps_handle_handoff(
    monkeypatch: pytest.MonkeyPatch, eof: bool
) -> None:
    """Read completion stays observable before callers check a simultaneously failed heartbeat."""
    # The production opener needs its returned handle to close it; EOF callers also recheck before settlement.
    owner = PeriodicHeartbeat(no_renewal, interval=3600)
    # 为 simultaneous_read_and_heartbeat_failure_keeps_handle_handoff 准备 operation 场景数据
    operation: asyncio.Future[bytes] = asyncio.get_running_loop().create_future()

    async def renewal() -> None:
        """Supply a completed failed heartbeat without a timer race."""
        # wait must retain its documented preference for a simultaneously completed operation.
        raise RuntimeError("lease lost")

    # 为 simultaneous_read_and_heartbeat_failure_keeps_handle_handoff 准备 owner._task 场景数据
    owner._task = asyncio.create_task(renewal())
    # 等待 asyncio.sleep 完成 test_simultaneous_read_and_heartbeat_failure_keeps_handle_handoff 此阶段的边界操作
    await asyncio.sleep(0)
    # 依据 eof 区分处理路径，保证 test_simultaneous_read_and_heartbeat_failure_keeps_handle_handoff 只执行适用分支
    if eof:
        # 调用 operation.set_exception 完成 test_simultaneous_read_and_heartbeat_failure_keeps_handle_handoff 此阶段的边界操作
        operation.set_exception(StopAsyncIteration())
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 调用 operation.set_result 完成 test_simultaneous_read_and_heartbeat_failure_keeps_handle_handoff 此阶段的边界操作
        operation.set_result(b"upstream handle")
    # 为 simultaneous_read_and_heartbeat_failure_keeps_handle_handoff 准备 aggregate 场景数据
    aggregate = Mock(wraps=asyncio.gather)
    # 为 simultaneous_read_and_heartbeat_failure_keeps_handle_handoff 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(asyncio, "gather", aggregate)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Both exits retain the caller's obligation to check the heartbeat before success finalization.
        if eof:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 simultaneous_read_and_heartbeat_failure_keeps_handle_handoff 通过
            with pytest.raises(StopAsyncIteration):
                # 等待 owner.wait 完成 test_simultaneous_read_and_heartbeat_failure_keeps_handle_handoff 此阶段的边界操作
                await owner.wait(operation)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对 owner.wait、operation 满足 simultaneous_read_and_heartbeat_failure_keeps_handle_handoff 的预期契约
            assert await owner.wait(operation) == b"upstream handle"
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 simultaneous_read_and_heartbeat_failure_keeps_handle_handoff 通过
        with pytest.raises(RuntimeError, match="lease lost"):
            # 调用 owner.check 完成 test_simultaneous_read_and_heartbeat_failure_keeps_handle_handoff 此阶段的边界操作
            owner.check()
        # 核对 aggregate.call_count 满足 simultaneous_read_and_heartbeat_failure_keeps_handle_handoff 的预期契约
        assert aggregate.call_count == 0
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Observing the heartbeat failure and stopping it cannot replace the read result above.
        await owner.stop()
