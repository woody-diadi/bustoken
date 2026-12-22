"""覆盖测试模块 test account wait queue runtime 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_account_wait_queue_runtime 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 asyncio 依赖，使 test_account_wait_queue_runtime 使用标准接口完成其职责
import asyncio

# 装配 dataclass 依赖，使 test_account_wait_queue_runtime 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 UTC, datetime, timedelta 依赖，使 test_account_wait_queue_runtime 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 hashlib 依赖，使 test_account_wait_queue_runtime 使用标准接口完成其职责
import hashlib

# 装配 pytest 依赖，使 test_account_wait_queue_runtime 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.supply.scheduler_runtime，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime import (
    AccountSlotWaiter,
    AccountWaitCancelledError,
    AccountWaitingTicket,
    AccountWaitQueueBackendUnavailableError,
    AccountWaitQueueFenceError,
    AccountWaitQueueFullError,
    AccountWaitTimeoutError,
    RedisAccountWaitQueueBackend,
)


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 7, 21, 5, 0, tzinfo=UTC)
# 调用 int 获取 SERVER_NOW_MS，供后续业务分支继续处理。
SERVER_NOW_MS = int(NOW.timestamp() * 1000)


# 业务意图：封装测试场景使用的类型 EvalCall 状态、数据或协议替身。
@dataclass(frozen=True)
class EvalCall:
    """封装测试场景使用的类型 EvalCall 状态、数据或协议替身。"""

    # 准备 script，作为当前流程的中间状态或输出数据。
    script: str
    # 准备 numkeys，作为当前流程的中间状态或输出数据。
    numkeys: int
    # 准备 keys_and_args，作为当前流程的中间状态或输出数据。
    keys_and_args: tuple[object, ...]


# 业务意图：封装测试场景使用的类型 ScriptedRedis 状态、数据或协议替身。
class ScriptedRedis:
    """封装测试场景使用的类型 ScriptedRedis 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, *responses: object) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.responses，供后续业务分支继续处理。
        self.responses = list(responses)
        # 准备 self.calls，作为当前流程的中间状态或输出数据。
        self.calls: list[EvalCall] = []

    # 业务意图：为测试场景构造 方法 eval 所需的输入、状态或替身。
    async def eval(
        self,
        script: str,
        numkeys: int,
        *keys_and_args: object,
    ) -> object:
        """为测试场景构造 方法 eval 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.calls.append(EvalCall(script, numkeys, keys_and_args))
        # 根据 not self.responses 选择对应业务分支。
        if not self.responses:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AssertionError("unexpected Redis eval")
        # 调用 pop 获取 response，供后续业务分支继续处理。
        response = self.responses.pop(0)
        # 根据 isinstance(response, BaseException) 选择对应业务分支。
        if isinstance(response, BaseException):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise response
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response


# 业务意图：为测试场景构造 方法 _ticket 所需的输入、状态或替身。
def _ticket(
    *,
    version: int = 11,
    waiting_count: int = 2,
    expires_at: datetime = NOW + timedelta(seconds=30),
) -> AccountWaitingTicket:
    """为测试场景构造 方法 _ticket 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return AccountWaitingTicket(
        ticket_id="wait:ticket-1",
        owner_id="owner:worker-1",
        scope_key="enterprise:7",
        account_id=101,
        expires_at=expires_at,
        version=version,
        waiting_count=waiting_count,
    )


# 业务意图：为测试场景构造 方法 _assert_queue_script 所需的输入、状态或替身。
def _assert_queue_script(call: EvalCall) -> None:
    """为测试场景构造 方法 _assert_queue_script 所需的输入、状态或替身。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert call.numkeys == 3
    # 调用 hexdigest 获取 scope_digest，供后续业务分支继续处理。
    scope_digest = hashlib.sha256(b"enterprise:7").hexdigest()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert call.keys_and_args[:3] == (
        f"bustoken:supply:wait:{{{scope_digest}:101}}:tickets",
        f"bustoken:supply:wait:{{{scope_digest}:101}}:owners",
        f"bustoken:supply:wait:{{{scope_digest}:101}}:fence",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "enterprise:7" not in str(call.keys_and_args[:3])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert 'redis.call("TIME")' in call.script
    # 保证内部不变量成立，避免无效状态继续传播。
    assert 'redis.call("ZRANGEBYSCORE"' in call.script
    # 保证内部不变量成立，避免无效状态继续传播。
    assert 'redis.call("ZREMRANGEBYSCORE"' in call.script
    # 保证内部不变量成立，避免无效状态继续传播。
    assert 'redis.call("PEXPIREAT"' in call.script


# 业务意图：验证 方法 test_join_is_atomic_bounded_and_ticket_idempotent 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize("status", [b"JOINED", b"REPLAYED"])
async def test_join_is_atomic_bounded_and_ticket_idempotent(status: bytes) -> None:
    """验证 方法 test_join_is_atomic_bounded_and_ticket_idempotent 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 expires_ms，作为当前流程的中间状态或输出数据。
    expires_ms = SERVER_NOW_MS + 30_000
    # 调用 ScriptedRedis 获取 redis，供后续业务分支继续处理。
    redis = ScriptedRedis(
        [
            status,
            b"wait:ticket-1",
            b"owner:worker-1",
            b"11",
            str(expires_ms).encode(),
            b"2",
        ]
    )
    # 调用 RedisAccountWaitQueueBackend 获取 backend，供后续业务分支继续处理。
    backend = RedisAccountWaitQueueBackend(redis)

    # 调用 join 获取 ticket，供后续业务分支继续处理。
    ticket = await backend.join(
        scope_key="enterprise:7",
        account_id=101,
        ticket_id="wait:ticket-1",
        owner_id="owner:worker-1",
        max_waiters=5,
        ticket_ttl=timedelta(seconds=30),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert ticket == _ticket()
    # 准备 call，作为当前流程的中间状态或输出数据。
    call = redis.calls[0]
    # 调用 _assert_queue_script 完成当前阶段的外部交互或状态处理。
    _assert_queue_script(call)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert 'redis.call("ZCARD"' in call.script
    # 保证内部不变量成立，避免无效状态继续传播。
    assert 'redis.call("INCR"' in call.script
    # 保证内部不变量成立，避免无效状态继续传播。
    assert 'redis.call("ZADD"' in call.script
    # 保证内部不变量成立，避免无效状态继续传播。
    assert 'redis.call("HSET"' in call.script
    # 保证内部不变量成立，避免无效状态继续传播。
    assert call.keys_and_args[3:] == (
        "wait:ticket-1",
        "owner:worker-1",
        5,
        30_000,
        300_000,
    )


# 业务意图：验证 方法 test_join_full_returns_earliest_expiry_and_count 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_join_full_returns_earliest_expiry_and_count() -> None:
    """验证 方法 test_join_full_returns_earliest_expiry_and_count 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 retry_ms，作为当前流程的中间状态或输出数据。
    retry_ms = SERVER_NOW_MS + 4_000
    # 调用 RedisAccountWaitQueueBackend 获取 backend，供后续业务分支继续处理。
    backend = RedisAccountWaitQueueBackend(ScriptedRedis(["FULL", str(retry_ms), "5"]))

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountWaitQueueFullError) as caught:
        # 调用 join 完成当前阶段的外部交互或状态处理。
        await backend.join(
            scope_key="enterprise:7",
            account_id=101,
            ticket_id="wait:ticket-1",
            owner_id="owner:worker-1",
            max_waiters=5,
            ticket_ttl=timedelta(seconds=30),
        )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert caught.value.retry_at == NOW + timedelta(seconds=4)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert caught.value.waiting_count == 5


# 业务意图：验证 方法 test_cancel_is_owner_and_version_fenced 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_cancel_is_owner_and_version_fenced() -> None:
    """验证 方法 test_cancel_is_owner_and_version_fenced 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 ScriptedRedis 获取 redis，供后续业务分支继续处理。
    redis = ScriptedRedis(["CANCELLED", "1"], ["FENCE"])
    # 调用 RedisAccountWaitQueueBackend 获取 backend，供后续业务分支继续处理。
    backend = RedisAccountWaitQueueBackend(redis)

    # 调用 cancel 获取 remaining，供后续业务分支继续处理。
    remaining = await backend.cancel(ticket=_ticket(), expected_version=11)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert remaining == 1
    # 准备 call，作为当前流程的中间状态或输出数据。
    call = redis.calls[0]
    # 调用 _assert_queue_script 完成当前阶段的外部交互或状态处理。
    _assert_queue_script(call)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert 'redis.call("ZREM"' in call.script
    # 保证内部不变量成立，避免无效状态继续传播。
    assert call.keys_and_args[3:] == (
        "wait:ticket-1",
        "owner:worker-1",
        11,
        300_000,
    )

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountWaitQueueFenceError):
        # 调用 cancel 完成当前阶段的外部交互或状态处理。
        await backend.cancel(ticket=_ticket(), expected_version=10)


# 业务意图：验证 方法 test_redis_and_protocol_errors_fail_closed 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("response", "operation"),
    [
        (ConnectionError("redis down"), "join"),
        (["CORRUPT"], "join"),
        (None, "cancel"),
    ],
)
async def test_redis_and_protocol_errors_fail_closed(
    response: object,
    operation: str,
) -> None:
    """验证 方法 test_redis_and_protocol_errors_fail_closed 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 RedisAccountWaitQueueBackend 获取 backend，供后续业务分支继续处理。
    backend = RedisAccountWaitQueueBackend(ScriptedRedis(response))

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountWaitQueueBackendUnavailableError):
        # 根据 operation == 'join' 选择对应业务分支。
        if operation == "join":
            # 调用 join 完成当前阶段的外部交互或状态处理。
            await backend.join(
                scope_key="enterprise:7",
                account_id=101,
                ticket_id="wait:ticket-1",
                owner_id="owner:worker-1",
                max_waiters=5,
                ticket_ttl=timedelta(seconds=30),
            )
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 cancel 完成当前阶段的外部交互或状态处理。
            await backend.cancel(ticket=_ticket(), expected_version=11)


# 业务意图：验证 方法 test_unconfigured_redis_fails_closed 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_unconfigured_redis_fails_closed() -> None:
    """验证 方法 test_unconfigured_redis_fails_closed 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 RedisAccountWaitQueueBackend 获取 backend，供后续业务分支继续处理。
    backend = RedisAccountWaitQueueBackend(None)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountWaitQueueBackendUnavailableError):
        # 调用 join 完成当前阶段的外部交互或状态处理。
        await backend.join(
            scope_key="enterprise:7",
            account_id=101,
            ticket_id="wait:ticket-1",
            owner_id="owner:worker-1",
            max_waiters=5,
            ticket_ttl=timedelta(seconds=30),
        )


# 业务意图：封装测试场景使用的类型 RecordingTicketBackend 状态、数据或协议替身。
class RecordingTicketBackend:
    """封装测试场景使用的类型 RecordingTicketBackend 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.joined，作为当前流程的中间状态或输出数据。
        self.joined: list[dict[str, object]] = []
        # 准备 self.cancelled，作为当前流程的中间状态或输出数据。
        self.cancelled: list[AccountWaitingTicket] = []
        # 调用 Event 获取 self.joined_event，供后续业务分支继续处理。
        self.joined_event = asyncio.Event()

    # 业务意图：为测试场景构造 方法 join 所需的输入、状态或替身。
    async def join(self, **values: object) -> AccountWaitingTicket:
        """为测试场景构造 方法 join 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.joined.append(values)
        # 调用 set 完成当前阶段的外部交互或状态处理。
        self.joined_event.set()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _ticket(waiting_count=1)

    # 业务意图：为测试场景构造 方法 cancel 所需的输入、状态或替身。
    async def cancel(
        self,
        *,
        ticket: AccountWaitingTicket,
        expected_version: int,
    ) -> int:
        """为测试场景构造 方法 cancel 所需的输入、状态或替身。"""
        # 保证内部不变量成立，避免无效状态继续传播。
        assert expected_version == ticket.version
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.cancelled.append(ticket)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return 0


# 业务意图：封装测试场景使用的类型 FakeMonotonic 状态、数据或协议替身。
class FakeMonotonic:
    """封装测试场景使用的类型 FakeMonotonic 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.value，作为当前流程的中间状态或输出数据。
        self.value = 0.0
        # 准备 self.sleeps，作为当前流程的中间状态或输出数据。
        self.sleeps: list[float] = []

    # 业务意图：为测试场景构造 方法 __call__ 所需的输入、状态或替身。
    def __call__(self) -> float:
        """为测试场景构造 方法 __call__ 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.value

    # 业务意图：为测试场景构造 方法 sleep 所需的输入、状态或替身。
    async def sleep(self, delay: float) -> None:
        """为测试场景构造 方法 sleep 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.sleeps.append(delay)
        # 准备 self.value，作为当前流程的中间状态或输出数据。
        self.value += delay


# 业务意图：验证 方法 test_waiter_returns_immediate_acquire_without_joining_queue 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_waiter_returns_immediate_acquire_without_joining_queue() -> None:
    """验证 方法 test_waiter_returns_immediate_acquire_without_joining_queue 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 RecordingTicketBackend 获取 tickets，供后续业务分支继续处理。
    tickets = RecordingTicketBackend()
    # 调用 外部操作 获取 waiter，供后续业务分支继续处理。
    waiter = AccountSlotWaiter[str](tickets)

    # 调用 wait_for_acquire 获取 result，供后续业务分支继续处理。
    result = await waiter.wait_for_acquire(
        scope_key="enterprise:7",
        account_id=101,
        max_waiters=5,
        total_timeout=timedelta(seconds=5),
        acquire=lambda: _async_value("grant"),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert result == "grant"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert tickets.joined == []
    # 保证内部不变量成立，避免无效状态继续传播。
    assert tickets.cancelled == []


# 业务意图：验证 方法 test_waiter_retries_with_100ms_1_5x_backoff_and_injected_jitter 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_waiter_retries_with_100ms_1_5x_backoff_and_injected_jitter() -> None:
    """验证 方法 test_waiter_retries_with_100ms_1_5x_backoff_and_injected_jitter 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 RecordingTicketBackend 获取 tickets，供后续业务分支继续处理。
    tickets = RecordingTicketBackend()
    # 调用 FakeMonotonic 获取 clock，供后续业务分支继续处理。
    clock = FakeMonotonic()
    # 调用 iter 获取 attempts，供后续业务分支继续处理。
    attempts = iter((None, None, None, "grant"))
    # 调用 外部操作 获取 waiter，供后续业务分支继续处理。
    waiter = AccountSlotWaiter[str](
        tickets,
        jitter=lambda delay: delay,
        monotonic=clock,
        sleep=clock.sleep,
        ticket_id_factory=lambda: "wait:ticket-1",
        owner_id_factory=lambda: "owner:worker-1",
    )

    # 业务意图：为测试场景构造 方法 acquire 所需的输入、状态或替身。
    async def acquire() -> str | None:
        """为测试场景构造 方法 acquire 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return next(attempts)

    # 调用 wait_for_acquire 获取 result，供后续业务分支继续处理。
    result = await waiter.wait_for_acquire(
        scope_key="enterprise:7",
        account_id=101,
        max_waiters=5,
        total_timeout=timedelta(seconds=5),
        acquire=acquire,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert result == "grant"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert clock.sleeps == pytest.approx([0.1, 0.15, 0.225])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(tickets.joined) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert tickets.cancelled == [_ticket(waiting_count=1)]


# 业务意图：验证 方法 test_waiter_caps_backoff_at_two_seconds 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_waiter_caps_backoff_at_two_seconds() -> None:
    """验证 方法 test_waiter_caps_backoff_at_two_seconds 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 RecordingTicketBackend 获取 tickets，供后续业务分支继续处理。
    tickets = RecordingTicketBackend()
    # 调用 FakeMonotonic 获取 clock，供后续业务分支继续处理。
    clock = FakeMonotonic()
    # 准备 remaining_failures，作为当前流程的中间状态或输出数据。
    remaining_failures = 10

    # 业务意图：为测试场景构造 方法 acquire 所需的输入、状态或替身。
    async def acquire() -> str | None:
        """为测试场景构造 方法 acquire 所需的输入、状态或替身。"""
        # 明确当前作用域对外部状态的读写边界。
        nonlocal remaining_failures
        # 根据 remaining_failures > 0 选择对应业务分支。
        if remaining_failures > 0:
            # 准备 remaining_failures，作为当前流程的中间状态或输出数据。
            remaining_failures -= 1
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "grant"

    # 调用 外部操作 获取 waiter，供后续业务分支继续处理。
    waiter = AccountSlotWaiter[str](
        tickets,
        jitter=lambda delay: delay,
        monotonic=clock,
        sleep=clock.sleep,
    )
    # 调用 wait_for_acquire 获取 result，供后续业务分支继续处理。
    result = await waiter.wait_for_acquire(
        scope_key="enterprise:7",
        account_id=101,
        max_waiters=5,
        total_timeout=timedelta(seconds=20),
        acquire=acquire,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert result == "grant"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert max(clock.sleeps) == 2.0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert clock.sleeps[-1] == 2.0


# 业务意图：验证 方法 test_waiter_total_timeout_cancels_ticket 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_waiter_total_timeout_cancels_ticket() -> None:
    """验证 方法 test_waiter_total_timeout_cancels_ticket 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 RecordingTicketBackend 获取 tickets，供后续业务分支继续处理。
    tickets = RecordingTicketBackend()
    # 调用 FakeMonotonic 获取 clock，供后续业务分支继续处理。
    clock = FakeMonotonic()
    # 调用 外部操作 获取 waiter，供后续业务分支继续处理。
    waiter = AccountSlotWaiter[str](
        tickets,
        jitter=lambda delay: delay,
        monotonic=clock,
        sleep=clock.sleep,
    )

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountWaitTimeoutError):
        # 调用 wait_for_acquire 完成当前阶段的外部交互或状态处理。
        await waiter.wait_for_acquire(
            scope_key="enterprise:7",
            account_id=101,
            max_waiters=5,
            total_timeout=timedelta(milliseconds=250),
            acquire=lambda: _async_value(None),
        )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert clock.sleeps == pytest.approx([0.1, 0.15])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(tickets.cancelled) == 1


# 业务意图：验证 方法 test_waiter_total_timeout_bounds_an_inflight_acquire_callback 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_waiter_total_timeout_bounds_an_inflight_acquire_callback() -> None:
    """验证 方法 test_waiter_total_timeout_bounds_an_inflight_acquire_callback 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 RecordingTicketBackend 获取 tickets，供后续业务分支继续处理。
    tickets = RecordingTicketBackend()
    # 调用 外部操作 获取 waiter，供后续业务分支继续处理。
    waiter = AccountSlotWaiter[str](tickets)

    # 业务意图：为测试场景构造 方法 slow_acquire 所需的输入、状态或替身。
    async def slow_acquire() -> str | None:
        """为测试场景构造 方法 slow_acquire 所需的输入、状态或替身。"""
        # 调用 sleep 完成当前阶段的外部交互或状态处理。
        await asyncio.sleep(1)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountWaitTimeoutError):
        # 调用 wait_for_acquire 完成当前阶段的外部交互或状态处理。
        await waiter.wait_for_acquire(
            scope_key="enterprise:7",
            account_id=101,
            max_waiters=5,
            total_timeout=timedelta(milliseconds=20),
            acquire=slow_acquire,
        )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert tickets.joined == []
    # 保证内部不变量成立，避免无效状态继续传播。
    assert tickets.cancelled == []


# 业务意图：验证 方法 test_waiter_task_cancellation_immediately_cancels_ticket 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_waiter_task_cancellation_immediately_cancels_ticket() -> None:
    """验证 方法 test_waiter_task_cancellation_immediately_cancels_ticket 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 RecordingTicketBackend 获取 tickets，供后续业务分支继续处理。
    tickets = RecordingTicketBackend()
    # 调用 外部操作 获取 waiter，供后续业务分支继续处理。
    waiter = AccountSlotWaiter[str](tickets, jitter=lambda delay: delay)
    # 调用 create_task 获取 task，供后续业务分支继续处理。
    task = asyncio.create_task(
        waiter.wait_for_acquire(
            scope_key="enterprise:7",
            account_id=101,
            max_waiters=5,
            total_timeout=timedelta(seconds=5),
            acquire=lambda: _async_value(None),
        )
    )
    # 调用 wait 完成当前阶段的外部交互或状态处理。
    await tickets.joined_event.wait()

    # 调用 cancel 完成当前阶段的外部交互或状态处理。
    task.cancel()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(asyncio.CancelledError):
        # 调用 task 完成当前阶段的外部交互或状态处理。
        await task

    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(tickets.cancelled) == 1


# 业务意图：验证 方法 test_waiter_external_cancel_event_interrupts_sleep_and_cancels_ticket 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_waiter_external_cancel_event_interrupts_sleep_and_cancels_ticket() -> None:
    """验证 方法 test_waiter_external_cancel_event_interrupts_sleep_and_cancels_ticket 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 RecordingTicketBackend 获取 tickets，供后续业务分支继续处理。
    tickets = RecordingTicketBackend()
    # 调用 Event 获取 cancel_event，供后续业务分支继续处理。
    cancel_event = asyncio.Event()
    # 调用 外部操作 获取 waiter，供后续业务分支继续处理。
    waiter = AccountSlotWaiter[str](tickets, jitter=lambda delay: delay)
    # 调用 create_task 获取 task，供后续业务分支继续处理。
    task = asyncio.create_task(
        waiter.wait_for_acquire(
            scope_key="enterprise:7",
            account_id=101,
            max_waiters=5,
            total_timeout=timedelta(seconds=5),
            acquire=lambda: _async_value(None),
            cancel_event=cancel_event,
        )
    )
    # 调用 wait 完成当前阶段的外部交互或状态处理。
    await tickets.joined_event.wait()
    # 调用 set 完成当前阶段的外部交互或状态处理。
    cancel_event.set()

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountWaitCancelledError):
        # 调用 task 完成当前阶段的外部交互或状态处理。
        await task

    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(tickets.cancelled) == 1


# 业务意图：为测试场景构造 方法 _async_value 所需的输入、状态或替身。
async def _async_value(value: str | None) -> str | None:
    """为测试场景构造 方法 _async_value 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value
