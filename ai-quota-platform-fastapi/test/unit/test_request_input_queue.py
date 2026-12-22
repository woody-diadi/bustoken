"""Bounded FIFO admission must preserve resource ownership and first-content evidence."""

# Synthetic ASGI calls expose queue ownership without touching an upstream or application database.
import asyncio

# 装配 Any 依赖，使 test_request_input_queue 使用标准接口完成其职责
from typing import Any

# 装配 pytest 依赖，使 test_request_input_queue 使用标准接口完成其职责
import pytest

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import request_body as boundary

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 test.unit.test_request_body_limits，避免在本模块复制其规则
from test.unit.test_request_body_limits import echo, invoke, scope

# 复用真实实现 tools.performance_baseline，避免在本模块复制其规则
from tools.performance_baseline import queued_latency_issues


@pytest.fixture
def queue_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep one real slot and two tiny waiters so saturation and release are deterministic."""
    # Existing byte limits remain intact; only ownership counts and timeout are reduced for the test.
    monkeypatch.setattr(settings, "REQUEST_BODY_MAX_CONCURRENT", 1)
    # 为 queue_limits 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "REQUEST_BODY_MAX_QUEUED", 2)
    # 为 queue_limits 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "REQUEST_BODY_QUEUE_TIMEOUT_SECONDS", 0.1)


async def wait_for_queue(size: int) -> None:
    """Wait for a specific queue state instead of assuming the scheduler's task order."""
    # Bound the assertion so an implementation regression cannot hang the test suite.
    async with asyncio.timeout(1):
        # 逐轮处理 size、len、boundary._input_waiters，使 wait_for_queue 按声明的范围推进
        while len(boundary._input_waiters) != size:
            # 等待 asyncio.sleep 完成 wait_for_queue 此阶段的边界操作
            await asyncio.sleep(0)


async def test_queue_is_fifo_and_never_adds_active_capacity(queue_limits: None) -> None:
    """Successive handoffs cannot oversubscribe input slots or allow new arrivals to steal them."""
    # Hold the sole active slot while two independent requests join the FIFO.
    first, second, third = (boundary._InputLease() for _ in range(3))
    # 调用 first.acquire 完成 test_queue_is_fifo_and_never_adds_active_capacity 此阶段的边界操作
    first.acquire()
    # 为 queue_is_fifo_and_never_adds_active_capacity 准备 tasks 场景数据
    tasks = []
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 通过 tasks.append 维护 test_queue_is_fifo_and_never_adds_active_capacity 的阶段集合，使后续成员处理基于最新状态
        tasks.append(asyncio.create_task(second.acquire_or_wait(scope())))
        # 等待 wait_for_queue 完成 test_queue_is_fifo_and_never_adds_active_capacity 此阶段的边界操作
        await wait_for_queue(1)
        # 通过 tasks.append 维护 test_queue_is_fifo_and_never_adds_active_capacity 的阶段集合，使后续成员处理基于最新状态
        tasks.append(asyncio.create_task(third.acquire_or_wait(scope())))
        # 等待 wait_for_queue 完成 test_queue_is_fifo_and_never_adds_active_capacity 此阶段的边界操作
        await wait_for_queue(2)
        # 核对 boundary.input_snapshot 满足 queue_is_fifo_and_never_adds_active_capacity 的预期契约
        assert boundary.input_snapshot(1, 1024)["active"] == 1
        # 调用 first.release 完成 test_queue_is_fifo_and_never_adds_active_capacity 此阶段的边界操作
        first.release()
        # 求值 await tasks[0]
        await tasks[0]
        # 核对 second.held、third.held、tasks[索引].done、tasks 满足 queue_is_fifo_and_never_adds_active_capacity 的预期契约
        assert second.held and not third.held and not tasks[1].done()
        # 调用 second.release 完成 test_queue_is_fifo_and_never_adds_active_capacity 此阶段的边界操作
        second.release()
        # 求值 await tasks[1]
        await tasks[1]
        # 核对 third.held、boundary.input_snapshot 满足 queue_is_fifo_and_never_adds_active_capacity 的预期契约
        assert third.held and boundary.input_snapshot(1, 1024)["active"] == 1
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Cancel before releasing ownership so cleanup also covers a failed ordering assertion.
        for task in tasks:
            # 调用 task.cancel 完成 test_queue_is_fifo_and_never_adds_active_capacity 此阶段的边界操作
            task.cancel()
        # 等待 asyncio.gather 完成 test_queue_is_fifo_and_never_adds_active_capacity 此阶段的边界操作
        await asyncio.gather(*tasks, return_exceptions=True)
        # 逐轮处理 first、second、third，使 test_queue_is_fifo_and_never_adds_active_capacity 按声明的范围推进
        for lease in (first, second, third):
            # 调用 lease.release 完成 test_queue_is_fifo_and_never_adds_active_capacity 此阶段的边界操作
            lease.release()
    # 核对 boundary._input_waiters、boundary.input_snapshot 满足 queue_is_fifo_and_never_adds_active_capacity 的预期契约
    assert not boundary._input_waiters and boundary.input_snapshot(1, 1024)["active"] == 0


@pytest.mark.parametrize("ending", ["cancel", "timeout", "handoff_cancel"])
async def test_abandoned_waiter_never_leaks_or_resurrects_a_slot(queue_limits: None, ending: str) -> None:
    """Timeout and cancellation racing with permit handoff release exactly the owned responsibility."""
    # Grant and cancel in the same loop turn to exercise the otherwise rare wakeup race.
    owner, waiter = boundary._InputLease(), boundary._InputLease()
    # 调用 owner.acquire 完成 test_abandoned_waiter_never_leaks_or_resurrects_a_slot 此阶段的边界操作
    owner.acquire()
    # 为 abandoned_waiter_never_leaks_or_resurrects_a_slot 准备 task 场景数据
    task = asyncio.create_task(waiter.acquire_or_wait(scope()))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 wait_for_queue 完成 test_abandoned_waiter_never_leaks_or_resurrects_a_slot 此阶段的边界操作
        await wait_for_queue(1)
        # 依据 ending 区分处理路径，保证 test_abandoned_waiter_never_leaks_or_resurrects_a_slot 只执行适用分支
        if ending == "handoff_cancel":
            # 调用 owner.release 完成 test_abandoned_waiter_never_leaks_or_resurrects_a_slot 此阶段的边界操作
            owner.release()
        # 依据 ending 区分处理路径，保证 test_abandoned_waiter_never_leaks_or_resurrects_a_slot 只执行适用分支
        if ending != "timeout":
            # 调用 task.cancel 完成 test_abandoned_waiter_never_leaks_or_resurrects_a_slot 此阶段的边界操作
            task.cancel()
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 abandoned_waiter_never_leaks_or_resurrects_a_slot 通过
            with pytest.raises(asyncio.CancelledError):
                # 求值 await task
                await task
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 abandoned_waiter_never_leaks_or_resurrects_a_slot 通过
            with pytest.raises(boundary.InputBoundaryError, match="REQUEST_INPUT_QUEUE_TIMEOUT"):
                # 求值 await task
                await task
        # 核对 waiter.held、boundary._input_waiters 满足 abandoned_waiter_never_leaks_or_resurrects_a_slot 的预期契约
        assert not waiter.held and not boundary._input_waiters
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 owner.release 完成 test_abandoned_waiter_never_leaks_or_resurrects_a_slot 此阶段的边界操作
        owner.release()
        # 调用 waiter.release 完成 test_abandoned_waiter_never_leaks_or_resurrects_a_slot 此阶段的边界操作
        waiter.release()
    # 核对 boundary.input_snapshot 满足 abandoned_waiter_never_leaks_or_resurrects_a_slot 的预期契约
    assert boundary.input_snapshot(1, 1024)["active"] == 0


async def test_model_waits_without_receiving_or_spooling_and_exposes_queue_evidence(
    queue_limits: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A model request consumes no body/file while queued, then returns genuine queue metadata."""
    # Observe allocations instead of relying on response latency alone to prove bounded waiting.
    owner = boundary._InputLease()
    # 调用 owner.acquire 完成 test_model_waits_without_receiving_or_spooling_and_exposes_queue_evidence 此阶段的边界操作
    owner.acquire()
    # 为 model_waits_without_receiving_or_spooling_and_exposes_queue_evidence 准备 allocations 场景数据
    allocations = []
    # 为 model_waits_without_receiving_or_spooling_and_exposes_queue_evidence 准备 original 场景数据
    original = boundary.SpooledTemporaryFile

    def spool(*args: Any, **kwargs: Any) -> Any:
        """Retain only allocation count; the middleware owns and closes every resulting file."""
        # 通过 allocations.append 维护 spool 的阶段集合，使后续成员处理基于最新状态
        allocations.append(True)
        # 将 original、args、kwargs 交还调用方，作为 spool 的处理结果
        return original(*args, **kwargs)

    # 为 model_waits_without_receiving_or_spooling_and_exposes_queue_evidence 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(boundary, "SpooledTemporaryFile", spool)
    # 为 model_waits_without_receiving_or_spooling_and_exposes_queue_evidence 准备 task 场景数据
    task = asyncio.create_task(
        invoke(boundary.RequestBodyLimitMiddleware(echo), path="/v1/chat/completions", chunks=[b"ok"])
    )
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 wait_for_queue 完成 test_model_waits_without_receiving_or_spooling_and_exposes_queue_evidence 此阶段的边界操作
        await wait_for_queue(1)
        # 核对 allocations、task.done 满足 model_waits_without_receiving_or_spooling_and_exposes_queue_evidence 的预期契约
        assert not allocations and not task.done()
        # 调用 owner.release 完成 test_model_waits_without_receiving_or_spooling_and_exposes_queue_evidence 此阶段的边界操作
        owner.release()
        # 为 model_waits_without_receiving_or_spooling_and_exposes_queue_evidence 准备 (status, _, consumed, messages) 场景数据
        status, _, consumed, messages = await task
        # 核对 status、len、consumed 满足 model_waits_without_receiving_or_spooling_and_exposes_queue_evidence 的预期契约
        assert status == 200 and len(consumed) == 1
        # 为 model_waits_without_receiving_or_spooling_and_exposes_queue_evidence 准备 headers 场景数据
        headers = dict(messages[0]["headers"])
        # 核对 headers 满足 model_waits_without_receiving_or_spooling_and_exposes_queue_evidence 的预期契约
        assert headers[b"x-bustoken-input-queued"] == b"1"
        # 核对 float、headers 满足 model_waits_without_receiving_or_spooling_and_exposes_queue_evidence 的预期契约
        assert float(headers[b"x-bustoken-queue-wait-seconds"]) >= 0
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 owner.release 完成 test_model_waits_without_receiving_or_spooling_and_exposes_queue_evidence 此阶段的边界操作
        owner.release()
        # 调用 task.cancel 完成 test_model_waits_without_receiving_or_spooling_and_exposes_queue_evidence 此阶段的边界操作
        task.cancel()
        # 等待 asyncio.gather 完成 test_model_waits_without_receiving_or_spooling_and_exposes_queue_evidence 此阶段的边界操作
        await asyncio.gather(task, return_exceptions=True)


async def test_full_queue_rejects_before_body_or_business_work(
    queue_limits: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A bounded queue keeps explicit backpressure when no waiting capacity remains."""
    # Zero waiting capacity exercises the same full-queue branch without creating background waiters.
    monkeypatch.setattr(settings, "REQUEST_BODY_MAX_QUEUED", 0)
    # 为 full_queue_rejects_before_body_or_business_work 准备 owner 场景数据
    owner = boundary._InputLease()
    # 调用 owner.acquire 完成 test_full_queue_rejects_before_body_or_business_work 此阶段的边界操作
    owner.acquire()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 保留 result 的实际执行结果，供 full_queue_rejects_before_body_or_business_work 核对行为
        result = await invoke(boundary.RequestBodyLimitMiddleware(echo), path="/v1/messages", chunks=[b"never"])
        # 核对 result 满足 full_queue_rejects_before_body_or_business_work 的预期契约
        assert result[0] == 429 and result[1]["error"]["code"] == "REQUEST_INPUT_QUEUE_FULL"
        # 核对 result、dict 满足 full_queue_rejects_before_body_or_business_work 的预期契约
        assert not result[2] and b"x-bustoken-input-queued" not in dict(result[3][0]["headers"])
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 owner.release 完成 test_full_queue_rejects_before_body_or_business_work 此阶段的边界操作
        owner.release()


@pytest.mark.parametrize(
    ("queued", "latency", "wait", "expected"),
    [
        (True, 20, 12, []),
        (True, 20.01, 12, ["slo:queued_content_ttft_20_seconds"]),
        (False, 6, 0, ["slo:nonqueued_content_ttft_p99_seconds"]),
        (True, 3, 4, ["invalid:queue_wait_evidence"]),
        (True, 3, float("nan"), ["invalid:queue_wait_evidence"]),
    ],
)
def test_twenty_seconds_requires_real_queue_evidence(
    queued: bool, latency: float, wait: float, expected: list[str]
) -> None:
    """Neither queue-time subtraction nor a missing/false marker relaxes the first-content objective."""
    # End-to-end latency already includes queue residence; all durations remain measured client facts.
    row = {
        "disposition": "sent",
        "strict_success": True,
        "input_queued": queued,
        "content_ttft_seconds": latency,
        "queue_wait_seconds": wait,
    }
    # 核对 expected、queued_latency_issues、row 满足 twenty_seconds_requires_real_queue_evidence 的预期契约
    assert queued_latency_issues({"rows": [row], "strict_success": 1}) == expected
