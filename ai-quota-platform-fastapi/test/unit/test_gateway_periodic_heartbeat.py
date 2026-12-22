"""CR-02: active upstream work must retain leases independently of byte arrival."""

# 标准库异步协调与冻结 UTC 时钟让长请求回归不必真实等待两分钟。
from __future__ import annotations

# 装配 asyncio 依赖，使 test_gateway_periodic_heartbeat 使用标准接口完成其职责
import asyncio

# 装配 AsyncIterator 依赖，使 test_gateway_periodic_heartbeat 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 datetime, timedelta, tzinfo 依赖，使 test_gateway_periodic_heartbeat 使用标准接口完成其职责
from datetime import datetime, timedelta, tzinfo

# 装配 SimpleNamespace 依赖，使 test_gateway_periodic_heartbeat 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any, cast 依赖，使 test_gateway_periodic_heartbeat 使用标准接口完成其职责
from typing import Any, cast

# 装配 AsyncMock 依赖，使 test_gateway_periodic_heartbeat 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 使用真实状态机、恢复 worker 和流式适配器，隔离网络与存储。
import pytest

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import gateway_runtime, gateway_streaming

# 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import GatewayError, GatewayOrchestrator

# 复用真实实现 app.domains.accounting.gateway_admission，避免在本模块复制其规则
from app.domains.accounting.gateway_admission import GatewayAdmissionResult

# 复用真实实现 app.domains.accounting.gateway_fakes，避免在本模块复制其规则
from app.domains.accounting.gateway_fakes import FakeGatewayLifecycle, FakeUpstream

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import (
    ConsumptionDisposition,
    DispatchEvidence,
    GatewayAttemptState,
    GatewayRecoveryWorker,
    GatewayStateError,
    GatewayStateMachine,
    RequestLifecycleStatus,
    UpstreamDispatchCommand,
    UpstreamDispatchError,
)

# 复用真实实现 app.domains.accounting.gateway_sql，避免在本模块复制其规则
from app.domains.accounting.gateway_sql import SqlAlchemyProviderAttemptPort

# 租约管理器保留真实版本围栏，只有存储和跨进程槽位端口使用内存替身。
from app.domains.supply.scheduler_runtime.contracts import AccountLeaseCapacityError, AcquireAccountLeaseCommand

# 复用真实实现 app.domains.supply.scheduler_runtime.fakes，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.fakes import FakeAtomicAccountSlotBackend, InMemoryAccountLeaseRepository

# 复用真实实现 app.domains.supply.scheduler_runtime.leases，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.leases import AccountLeaseManager

# 复用真实实现 test.unit.test_be08_gateway_sql_port，避免在本模块复制其规则
from test.unit.test_be08_gateway_sql_port import (
    NOW as SQL_NOW,
)

# 复用真实实现 test.unit.test_be08_gateway_sql_port，避免在本模块复制其规则
from test.unit.test_be08_gateway_sql_port import (
    _Factory,
    _liabilities,
    _request,
    _Result,
    _Session,
)

# 复用真实实现 test.unit.test_be08_live_gateway_stream，避免在本模块复制其规则
from test.unit.test_be08_live_gateway_stream import (
    _admission as _stream_admission,
)

# 复用真实实现 test.unit.test_be08_live_gateway_stream，避免在本模块复制其规则
from test.unit.test_be08_live_gateway_stream import (
    _Limiter,
    _live,
    _Upstream,
)

# 复用真实实现 test.unit.test_be08_live_gateway_stream，避免在本模块复制其规则
from test.unit.test_be08_live_gateway_stream import (
    _Session as _StreamSession,
)

# 复用真实实现 test.unit.test_gateway_state_machine，避免在本模块复制其规则
from test.unit.test_gateway_state_machine import NOW, _admission, _evidence


# 高频供给始终快于旧版读取超时，专门复现“有数据就不心跳”。
class _ContinuousStream(_Upstream):
    """持续提供数据，在多个心跳周期内不制造读取停顿。"""

    async def iter_bytes(self) -> AsyncIterator[bytes]:
        """保持单次读取立即完成，让心跳不能依赖无数据超时。"""
        # 由消费者让出事件循环，模拟连续输出而不是堵塞事件循环。
        for _ in range(40):
            # 向调用方逐项交付 b'data: token\n\n'
            yield b"data: token\n\n"


@pytest.mark.asyncio
async def test_continuous_output_keeps_attempt_and_user_lease_alive(monkeypatch: pytest.MonkeyPatch) -> None:
    """连续快速输出也必须按经过时间续租，终态后不再有心跳。"""
    # 禁用输出缓冲，直接覆盖生产实时中继路径。
    stream, machine, limiter = _live(_ContinuousStream())
    # 为 continuous_output_keeps_attempt_and_user_lease_alive 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway_streaming, "stream_output_validation_enabled", AsyncMock(return_value=False))

    # 每个 chunk 都立即可读，但整个输出跨越多个心跳周期。
    chunks = []
    # 逐轮处理 stream.iter_bytes，使 test_continuous_output_keeps_attempt_and_user_lease_alive 按声明的范围推进
    async for chunk in stream.iter_bytes():
        # 通过 chunks.append 维护 test_continuous_output_keeps_attempt_and_user_lease_alive 的阶段集合，使后续成员处理基于最新状态
        chunks.append(chunk)
        # 等待 asyncio.sleep 完成 test_continuous_output_keeps_attempt_and_user_lease_alive 此阶段的边界操作
        await asyncio.sleep(0.002)

    # 正常输出必须持续续租两类资源，且字节边界保持不变。
    assert chunks == [b"data: token\n\n"] * 40
    # 核对 machine.heartbeat.await_count 满足 continuous_output_keeps_attempt_and_user_lease_alive 的预期契约
    assert machine.heartbeat.await_count >= 2
    # 核对 limiter.renew.await_count、machine.heartbeat.await_count 满足 continuous_output_keeps_attempt_and_user_lease_aliv…
    assert limiter.renew.await_count == machine.heartbeat.await_count
    # 核对 continuous_output_keeps_attempt_and_user_lease_alive 的调用或失败契约，防止仅返回成功而漏验副作用
    machine.complete_stream_attempt.assert_awaited_once()
    # 为 continuous_output_keeps_attempt_and_user_lease_alive 准备 count 场景数据
    count = machine.heartbeat.await_count
    # 等待 asyncio.sleep 完成 test_continuous_output_keeps_attempt_and_user_lease_alive 此阶段的边界操作
    await asyncio.sleep(0.03)
    # 核对 machine.heartbeat.await_count、count 满足 continuous_output_keeps_attempt_and_user_lease_alive 的预期契约
    assert machine.heartbeat.await_count == count


# 上游通过事件保持待返回，测试可以推进时间并同时运行真实恢复状态机。
class _WaitingUpstream(FakeUpstream):
    """隔离真实网络、保留取消可观察性的长请求上游。"""

    def __init__(self) -> None:
        """初始化网络进入、结束和取消通知。"""
        # 事件让测试精确观察派发是否仍在运行。
        super().__init__()
        # 为 __init__ 准备 self.started 场景数据
        self.started = asyncio.Event()
        # 为 __init__ 准备 self.finish 场景数据
        self.finish = asyncio.Event()
        # 为 __init__ 准备 self.cancelled 场景数据
        self.cancelled = asyncio.Event()

    async def dispatch(self, command: UpstreamDispatchCommand) -> DispatchEvidence:
        """等待测试许可后返回正常证据，取消时记录网络已停止。"""
        # 真实状态机负责启动/停止本协程，不能手工调用心跳代替待测逻辑。
        self.started.set()
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 self.finish.wait 完成 dispatch 此阶段的边界操作
            await self.finish.wait()
        # 捕获此处列出的异常，按该分支的规则处理失败
        except asyncio.CancelledError:
            # 调用 self.cancelled.set 完成 dispatch 此阶段的边界操作
            self.cancelled.set()
            # 终止 dispatch 此条失败路径，将异常交给调用方决定后续处理
            raise
        # 将 cast、DispatchEvidence、super(…).dispatch、command、super 交还调用方，作为 dispatch 的处理结果
        return cast(DispatchEvidence, await super().dispatch(command))


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["non_stream", "continuous_stream", "silent_stream", "slow_consumer"])
async def test_active_requests_keep_recovery_and_capacity_leases_after_two_minutes(
    monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """各类长请求跨过两分钟仍保持活跃，worker 和新请求均不能抢占它。"""
    # 仅替换状态机 UTC 来源，调度仍使用事件循环自身的单调时钟。
    clock: dict[str, datetime] = {"now": NOW}

    class Clock:
        """提供可推进的 UTC 时间，不改变 asyncio 调度时钟。"""

        @classmethod
        def now(cls, tz: tzinfo | None = None) -> datetime:
            """返回本测试当前模拟的 UTC 时间。"""
            # fake 生命周期和恢复 worker 使用同一时间轴。
            return clock["now"]

    # 为 active_requests_keep_recovery_and_capacity_leases_after_two_minutes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway_runtime, "datetime", Clock)
    # 为 active_requests_keep_recovery_and_capacity_leases_after_two_minutes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway_streaming, "stream_output_validation_enabled", AsyncMock(return_value=False))
    # 为 active_requests_keep_recovery_and_capacity_leases_after_two_minutes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway_runtime.settings, "GATEWAY_HEARTBEAT_INTERVAL_SECONDS", 0.01)
    # 为 active_requests_keep_recovery_and_capacity_leases_after_two_minutes 准备 lifecycle 场景数据
    lifecycle = FakeGatewayLifecycle()
    # 为 active_requests_keep_recovery_and_capacity_leases_after_two_minutes 准备 upstream 场景数据
    upstream = _WaitingUpstream()
    # 保留 upstream.dispatch_result 的实际执行结果，供 active_requests_keep_recovery_and_capacity_leases_after_two_minutes 核对行为
    upstream.dispatch_result = _evidence()
    # 为 active_requests_keep_recovery_and_capacity_leases_after_two_minutes 准备 machine 场景数据
    machine = GatewayStateMachine(lifecycle, upstream)
    # 为 active_requests_keep_recovery_and_capacity_leases_after_two_minutes 准备 (request, _) 场景数据
    request, _ = await machine.admit(_admission())
    # 将真实租约管理器接入内存生命周期，验证槽位 TTL 和版本也确实推进。
    slot_backend = FakeAtomicAccountSlotBackend()
    # 为 active_requests_keep_recovery_and_capacity_leases_after_two_minutes 准备 lease_manager 场景数据
    lease_manager = AccountLeaseManager(InMemoryAccountLeaseRepository(), slot_backend=slot_backend)
    # 为 active_requests_keep_recovery_and_capacity_leases_after_two_minutes 准备 grant 场景数据
    grant = await lease_manager.acquire(
        AcquireAccountLeaseCommand(
            enterprise_id=1,
            scope_key="enterprise:1",
            account_id=42,
            request_id=request.request_id,
            attempt_no=1,
            lease_id="lease-long",
            max_concurrency=1,
            now=NOW,
            expires_at=NOW + timedelta(minutes=2),
        )
    )
    # 为 active_requests_keep_recovery_and_capacity_leases_after_two_minutes 准备 lifecycle_heartbeat 场景数据
    lifecycle_heartbeat = lifecycle.heartbeat

    async def renew(attempt: GatewayAttemptState, *, at: datetime) -> GatewayAttemptState:
        """同步刷新真实槽位管理器和 worker 观察的 attempt 心跳。"""
        # 每次必须携带上次返回的新版本，旧版本不能继续延长账户占用。
        nonlocal grant
        # 为 renew 准备 grant 场景数据
        grant = await lease_manager.heartbeat(grant, now=at, expires_at=at + timedelta(minutes=2))
        # 将 cast、GatewayAttemptState、lifecycle_heartbeat、attempt、… 交还调用方，作为 renew 的处理结果
        return cast(GatewayAttemptState, await lifecycle_heartbeat(attempt, at=at))

    # 为 active_requests_keep_recovery_and_capacity_leases_after_two_minutes 准备 lifecycle.heartbeat 场景数据
    lifecycle.heartbeat = renew
    # 固定 task 的字段类型边界，供构造与后续校验保持一致
    task: asyncio.Task[Any]
    # 依据 mode 区分处理路径，保证 test_active_requests_keep_recovery_and_capacity_leases_after_two_minutes 只执行适用分支
    if mode == "non_stream":
        # 为 active_requests_keep_recovery_and_capacity_leases_after_two_minutes 准备 task 场景数据
        task = asyncio.create_task(
            machine.dispatch_attempt(
                request, attempt_no=1, outbound_body={}, protocol="openai_chat", final_attempt=True
            )
        )
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 流式同样使用真实状态机建立 attempt，输出/静默/背压只改变 I/O 时序。
        attempt, _, _ = await machine.prepare_stream_attempt(
            request, attempt_no=1, outbound_body={}, protocol="openai_chat"
        )

        class LongStream(_Upstream):
            """把同一上游结果以连续流或静默流的形式返回。"""

            async def iter_bytes(self) -> AsyncIterator[bytes]:
                """保持流打开，直到测试允许上游结束。"""
                # 调用 upstream.started.set 完成 iter_bytes 此阶段的边界操作
                upstream.started.set()
                # 依据 mode 区分处理路径，保证 iter_bytes 只执行适用分支
                if mode == "silent_stream":
                    # 等待 upstream.finish.wait 完成 iter_bytes 此阶段的边界操作
                    await upstream.finish.wait()
                # 逐轮处理 upstream.finish.is_set，使 iter_bytes 按声明的范围推进
                while not upstream.finish.is_set():
                    # 向调用方逐项交付 b'token'
                    yield b"token"
                    # 等待 asyncio.sleep 完成 iter_bytes 此阶段的边界操作
                    await asyncio.sleep(0)

            def evidence(self) -> DispatchEvidence:
                """提供与非流式相同的真实归一化使用量证据。"""
                # 将 cast、DispatchEvidence、_evidence 交还调用方，作为 evidence 的处理结果
                return cast(DispatchEvidence, _evidence())

        # 为 active_requests_keep_recovery_and_capacity_leases_after_two_minutes 准备 live 场景数据
        live = gateway_streaming.LiveGatewayStream(
            session_factory=lambda: _StreamSession(),
            machine=machine,
            upstream_stream=LongStream(),
            request=request,
            attempt=attempt,
            admission=_stream_admission(),
            protocol="openai_chat",
            limiter=_Limiter(),
        )

        async def consume() -> None:
            """连续读取或在首块后模拟客户端长时间背压。"""
            # 逐轮处理 live.iter_bytes，使 consume 按声明的范围推进
            async for _chunk in live.iter_bytes():
                # 依据 mode 区分处理路径，保证 consume 只执行适用分支
                if mode == "slow_consumer":
                    # 等待 upstream.finish.wait 完成 consume 此阶段的边界操作
                    await upstream.finish.wait()
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 等待 asyncio.sleep 完成 consume 此阶段的边界操作
                    await asyncio.sleep(0.001)

        # 为 active_requests_keep_recovery_and_capacity_leases_after_two_minutes 准备 task 场景数据
        task = asyncio.create_task(consume())

    # 每次推进不超过原租约 TTL，并给生产心跳任务独立运行的机会。
    try:
        # 等待 asyncio.wait_for 完成 test_active_requests_keep_recovery_and_capacity_leases_after_two_minutes 此阶段的边界操作
        await asyncio.wait_for(upstream.started.wait(), timeout=1)
        # 逐轮处理 此处限定的输入，使 test_active_requests_keep_recovery_and_capacity_leases_after_two_minutes 按声明的范围推进
        for seconds in (30, 60, 90, 121, 180):
            # 为 active_requests_keep_recovery_and_capacity_leases_after_two_minutes 准备 clock['now'] 场景数据
            clock["now"] = NOW + timedelta(seconds=seconds)
            # 等待 asyncio.sleep 完成 test_active_requests_keep_recovery_and_capacity_leases_after_two_minutes 此阶段的边界操作
            await asyncio.sleep(0.03)
        # 为 active_requests_keep_recovery_and_capacity_leases_after_two_minutes 准备 worker 场景数据
        worker = GatewayRecoveryWorker(lifecycle, upstream)
        # 为 active_requests_keep_recovery_and_capacity_leases_after_two_minutes 准备 recovered 场景数据
        recovered = await worker.run_once(now=clock["now"], stale_before=clock["now"] - timedelta(minutes=2))

        # 原版在此 unknown=1；修复后活跃请求不进入恢复候选。
        assert recovered["unknown"] == 0
        # 核对 any、event.startswith、lifecycle.events 满足 active_requests_keep_recovery_and_capacity_leases_after_two_minut…
        assert any(event.startswith("heartbeat:attempt:") for event in lifecycle.events)
        # 核对 task.done 满足 active_requests_keep_recovery_and_capacity_leases_after_two_minutes 的预期契约
        assert not task.done()
        # 原租约已跨越最初的两分钟期限，DB/槽位版本及容量必须同步保持有效。
        assert grant.record.expires_at > clock["now"]
        # 核对 grant.slot_claim.expires_at、clock 满足 active_requests_keep_recovery_and_capacity_leases_after_two_minutes 的…
        assert grant.slot_claim.expires_at > clock["now"]
        # 核对 grant.record.version、grant.slot_claim.version 满足 active_requests_keep_recovery_and_capacity_leases_after_t…
        assert grant.record.version == grant.slot_claim.version > 1
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 active_requests_keep_recovery_and_capacity_leases_after_two_minutes 通过
        with pytest.raises(AccountLeaseCapacityError):
            # 等待 lease_manager.acquire 完成 test_active_requests_keep_recovery_and_capacity_leases_after_two_minutes 此阶段的…
            await lease_manager.acquire(
                AcquireAccountLeaseCommand(
                    enterprise_id=1,
                    scope_key="enterprise:1",
                    account_id=42,
                    request_id="competing-request",
                    attempt_no=1,
                    lease_id="lease-competing",
                    max_concurrency=1,
                    now=clock["now"],
                    expires_at=clock["now"] + timedelta(minutes=2),
                )
            )
        # 调用 upstream.finish.set 完成 test_active_requests_keep_recovery_and_capacity_leases_after_two_minutes 此阶段的边界操作
        upstream.finish.set()
        # 求值 await task
        await task
        # 核对 lifecycle.requests[索引].status、RequestLifecycleStatus.ACCOUNTED、l… 满足 active_requests_keep_recovery_and_cap…
        assert lifecycle.requests[request.request_id].status is RequestLifecycleStatus.ACCOUNTED
        # 核对 _heartbeat_tasks 满足 active_requests_keep_recovery_and_capacity_leases_after_two_minutes 的预期契约
        assert not _heartbeat_tasks()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 即使断言失败也收回派发协程，避免测试间遗留后台任务。
        if not task.done():
            # 调用 task.cancel 完成 test_active_requests_keep_recovery_and_capacity_leases_after_two_minutes 此阶段的边界操作
            task.cancel()
        # 等待 asyncio.gather 完成 test_active_requests_keep_recovery_and_capacity_leases_after_two_minutes 此阶段的边界操作
        await asyncio.gather(task, return_exceptions=True)


@pytest.mark.asyncio
@pytest.mark.parametrize("expiry_offset", [0, -1])
async def test_sql_heartbeat_rejects_expired_account_lease(expiry_offset: int) -> None:
    """过期边界及已经过期的账户租约都不能被 SQL 心跳复活。"""
    # 使用真实 SQL port 和过期持久化快照；会话只隔离外部数据库。
    quota, cap, window, lease, attempt = _liabilities(attempt_status="dispatching")
    # 为 sql_heartbeat_rejects_expired_account_lease 准备 lease.expires_at 场景数据
    lease.expires_at = (SQL_NOW + timedelta(seconds=expiry_offset)).replace(tzinfo=None)
    # 为 sql_heartbeat_rejects_expired_account_lease 准备 original_expiry 场景数据
    original_expiry = lease.expires_at
    # 为 sql_heartbeat_rejects_expired_account_lease 准备 session 场景数据
    session = _Session(
        [
            _Result(value=_request(status="upstream_running")),
            _Result(value=quota),
            _Result(values=[cap]),
            _Result(value=object()),
            _Result(values=[window]),
            _Result(value=lease),
            _Result(value=attempt),
        ]
    )

    # 拒绝时账户租约版本和有效期必须保持原值。
    with pytest.raises(GatewayStateError, match="account_lease_inactive"):
        # 等待 SqlAlchemyProviderAttemptPort(…).heartbeat 完成 test_sql_heartbeat_rejects_expired_account_lease 此阶段的边界操作
        await SqlAlchemyProviderAttemptPort(_Factory(session)).heartbeat(
            enterprise_id=7, request_id="req-1", attempt_no=1, at=SQL_NOW
        )
    # 核对 lease.version 满足 sql_heartbeat_rejects_expired_account_lease 的预期契约
    assert lease.version == 1
    # 核对 lease.expires_at、original_expiry 满足 sql_heartbeat_rejects_expired_account_lease 的预期契约
    assert lease.expires_at == original_expiry


# 统一端口替身只隔离网络和存储，所有续租调度仍经过生产代码。
def _heartbeat_tasks() -> list[asyncio.Task]:
    """返回仍运行的心跳，用于验证作用域结束后没有遗留任务。"""
    # 后台任务不得比持有它的请求活得更久。
    return [task for task in asyncio.all_tasks() if task.get_name() == "gateway-heartbeat" and not task.done()]


@pytest.mark.asyncio
@pytest.mark.parametrize("fail_heartbeat", [False, True])
async def test_slow_consumer_renews_and_stops_upstream_on_lease_loss(
    monkeypatch: pytest.MonkeyPatch, fail_heartbeat: bool
) -> None:
    """消费者停在 yield 时仍续租，失效时立即关闭上游且不发送下一块。"""
    # 消费一块后暂停，覆盖下游背压而非上游无数据的等待。
    upstream = _Upstream([b"first", b"second"])
    # 为 slow_consumer_renews_and_stops_upstream_on_lease_loss 准备 (stream, machine, limiter) 场景数据
    stream, machine, limiter = _live(upstream)
    # 为 slow_consumer_renews_and_stops_upstream_on_lease_loss 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway_streaming, "stream_output_validation_enabled", AsyncMock(return_value=False))
    # 依据 fail_heartbeat 区分处理路径，保证 test_slow_consumer_renews_and_stops_upstream_on_lease_loss 只执行适用分支
    if fail_heartbeat:
        # 为 slow_consumer_renews_and_stops_upstream_on_lease_loss 准备 machine.heartbeat.side_effect 场景数据
        machine.heartbeat.side_effect = GatewayStateError("account_lease_inactive")
    # 为 slow_consumer_renews_and_stops_upstream_on_lease_loss 准备 iterator 场景数据
    iterator = stream.iter_bytes()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 核对 anext、iterator 满足 slow_consumer_renews_and_stops_upstream_on_lease_loss 的预期契约
        assert await anext(iterator) == b"first"
        # 等待 asyncio.sleep 完成 test_slow_consumer_renews_and_stops_upstream_on_lease_loss 此阶段的边界操作
        await asyncio.sleep(0.04)
        # 核对 machine.heartbeat.await_count 满足 slow_consumer_renews_and_stops_upstream_on_lease_loss 的预期契约
        assert machine.heartbeat.await_count >= 1
        # 依据 fail_heartbeat 区分处理路径，保证 test_slow_consumer_renews_and_stops_upstream_on_lease_loss 只执行适用分支
        if fail_heartbeat:
            # 即使调用方尚未继续读取，失效任务也已停止供应商输出。
            assert upstream.closed
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 slow_consumer_renews_and_stops_upstream_on_lease_loss 通过
            with pytest.raises(GatewayStateError, match="account_lease_inactive"):
                # 等待 anext 完成 test_slow_consumer_renews_and_stops_upstream_on_lease_loss 此阶段的边界操作
                await anext(iterator)
            # 核对 slow_consumer_renews_and_stops_upstream_on_lease_loss 的调用或失败契约，防止仅返回成功而漏验副作用
            machine.disconnect_stream_attempt.assert_awaited_once()
            # 核对 slow_consumer_renews_and_stops_upstream_on_lease_loss 的调用或失败契约，防止仅返回成功而漏验副作用
            machine.complete_stream_attempt.assert_not_awaited()
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 正常续租保留流，后续字节和成功结算照常进行。
            assert not upstream.closed
            # 核对 chunk、iterator 满足 slow_consumer_renews_and_stops_upstream_on_lease_loss 的预期契约
            assert [chunk async for chunk in iterator] == [b"second"]
            # 核对 slow_consumer_renews_and_stops_upstream_on_lease_loss 的调用或失败契约，防止仅返回成功而漏验副作用
            machine.complete_stream_attempt.assert_awaited_once()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 断言失败也必须回收生成器与心跳。
        await iterator.aclose()
    # 核对 slow_consumer_renews_and_stops_upstream_on_lease_loss 的调用或失败契约，防止仅返回成功而漏验副作用
    limiter.release.assert_awaited_once_with("lease-1")
    # 核对 _heartbeat_tasks 满足 slow_consumer_renews_and_stops_upstream_on_lease_loss 的预期契约
    assert not _heartbeat_tasks()


@pytest.mark.asyncio
@pytest.mark.parametrize("ending", ["success", "upstream_error", "cancel", "heartbeat_error", "heartbeat_timeout"])
async def test_non_stream_stops_heartbeat_before_finalization(ending: str) -> None:
    """各终态路径都先停止网络与心跳，不能在释放后再次续租。"""
    # 真实状态机负责分类与记账，事件只控制上游何时返回。
    lifecycle = FakeGatewayLifecycle()
    # 为 non_stream_stops_heartbeat_before_finalization 准备 original_heartbeat 场景数据
    original_heartbeat = lifecycle.heartbeat
    # 为 non_stream_stops_heartbeat_before_finalization 准备 (entered, exited) 场景数据
    entered, exited = asyncio.Event(), asyncio.Event()

    async def renew(attempt: GatewayAttemptState, *, at: datetime) -> GatewayAttemptState:
        """观察心跳退出时序，并注入失效或后端阻塞。"""
        # 调用 entered.set 完成 renew 此阶段的边界操作
        entered.set()
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 失效和超时都不能误认为供应商未消费。
            if ending == "heartbeat_error":
                # 终止 renew 此条失败路径，将异常交给调用方决定后续处理
                raise GatewayStateError("account_lease_inactive")
            # 依据 ending 区分处理路径，保证 renew 只执行适用分支
            if ending == "heartbeat_timeout":
                # 等待 asyncio.Event(…).wait 完成 renew 此阶段的边界操作
                await asyncio.Event().wait()
            # 将 cast、GatewayAttemptState、original_heartbeat、attempt、at 交还调用方，作为 renew 的处理结果
            return cast(GatewayAttemptState, await original_heartbeat(attempt, at=at))
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 调用 exited.set 完成 renew 此阶段的边界操作
            exited.set()

    # 为 non_stream_stops_heartbeat_before_finalization 准备 lifecycle.heartbeat 场景数据
    lifecycle.heartbeat = renew
    # 为 non_stream_stops_heartbeat_before_finalization 准备 upstream 场景数据
    upstream = _WaitingUpstream()
    # 保留 upstream.dispatch_result 的实际执行结果，供 non_stream_stops_heartbeat_before_finalization 核对行为
    upstream.dispatch_result = _evidence()
    # 依据 ending 区分处理路径，保证 test_non_stream_stops_heartbeat_before_finalization 只执行适用分支
    if ending == "upstream_error":
        # 保留 upstream.dispatch_result 的实际执行结果，供 non_stream_stops_heartbeat_before_finalization 核对行为
        upstream.dispatch_result = UpstreamDispatchError(
            "upstream_connect_failed", disposition=ConsumptionDisposition.CONFIRMED_NO_USAGE, retryable=False
        )
    # 为 non_stream_stops_heartbeat_before_finalization 准备 machine 场景数据
    machine = GatewayStateMachine(lifecycle, upstream, heartbeat_seconds=0.01)
    # 为 non_stream_stops_heartbeat_before_finalization 准备 (request, _) 场景数据
    request, _ = await machine.admit(_admission())
    # 为 non_stream_stops_heartbeat_before_finalization 准备 task 场景数据
    task = asyncio.create_task(
        machine.dispatch_attempt(request, attempt_no=1, outbound_body={}, protocol="openai_chat", final_attempt=True)
    )
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 所有分支先进入真实定时心跳，再由上游结果或取消触发收尾。
        await asyncio.wait_for(entered.wait(), timeout=1)
        # 依据 ending 区分处理路径，保证 test_non_stream_stops_heartbeat_before_finalization 只执行适用分支
        if ending == "cancel":
            # 调用 task.cancel 完成 test_non_stream_stops_heartbeat_before_finalization 此阶段的边界操作
            task.cancel()
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 non_stream_stops_heartbeat_before_finalization 通过
            with pytest.raises(asyncio.CancelledError):
                # 求值 await task
                await task
            # 核对 upstream.cancelled.is_set 满足 non_stream_stops_heartbeat_before_finalization 的预期契约
            assert upstream.cancelled.is_set()
        # 依据 ending.startswith 区分处理路径，保证 test_non_stream_stops_heartbeat_before_finalization 只执行适用分支
        elif ending.startswith("heartbeat_"):
            # 保留 result 的实际执行结果，供 non_stream_stops_heartbeat_before_finalization 核对行为
            result = await asyncio.wait_for(task, timeout=1)
            # 核对 upstream.cancelled.is_set 满足 non_stream_stops_heartbeat_before_finalization 的预期契约
            assert upstream.cancelled.is_set()
            # 核对 result.request.status、RequestLifecycleStatus.UNKNOWN_USAGE 满足 non_stream_stops_heartbeat_before_finali…
            assert result.request.status is RequestLifecycleStatus.UNKNOWN_USAGE
            # 核对 lifecycle.usage_amounts 满足 non_stream_stops_heartbeat_before_finalization 的预期契约
            assert not lifecycle.usage_amounts
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 调用 upstream.finish.set 完成 test_non_stream_stops_heartbeat_before_finalization 此阶段的边界操作
            upstream.finish.set()
            # 保留 result 的实际执行结果，供 non_stream_stops_heartbeat_before_finalization 核对行为
            result = await task
            # 为 non_stream_stops_heartbeat_before_finalization 准备 expected 场景数据
            expected = RequestLifecycleStatus.ACCOUNTED if ending == "success" else RequestLifecycleStatus.RELEASED
            # 核对 result.request.status、expected 满足 non_stream_stops_heartbeat_before_finalization 的预期契约
            assert result.request.status is expected
        # 返回前任务必须已退出，终态后的心跳不能再更新生命周期。
        assert exited.is_set()
        # 核对 _heartbeat_tasks 满足 non_stream_stops_heartbeat_before_finalization 的预期契约
        assert not _heartbeat_tasks()
        # 为 non_stream_stops_heartbeat_before_finalization 准备 events 场景数据
        events = list(lifecycle.events)
        # 等待 asyncio.sleep 完成 test_non_stream_stops_heartbeat_before_finalization 此阶段的边界操作
        await asyncio.sleep(0.03)
        # 核对 lifecycle.events、events 满足 non_stream_stops_heartbeat_before_finalization 的预期契约
        assert lifecycle.events == events
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 依据 task.done 区分处理路径，保证 test_non_stream_stops_heartbeat_before_finalization 只执行适用分支
        if not task.done():
            # 调用 task.cancel 完成 test_non_stream_stops_heartbeat_before_finalization 此阶段的边界操作
            task.cancel()
        # 等待 asyncio.gather 完成 test_non_stream_stops_heartbeat_before_finalization 此阶段的边界操作
        await asyncio.gather(task, return_exceptions=True)


@pytest.mark.asyncio
async def test_stream_cancellation_joins_inflight_renewal(monkeypatch: pytest.MonkeyPatch) -> None:
    """客户端取消必须等待进行中的续租退出，再处理断连与释放。"""
    # 让续租停在可取消的 I/O 中，直接验证终态和心跳的先后关系。
    stream, machine, limiter = _live(_Upstream(gate=asyncio.Event()))
    # 为 stream_cancellation_joins_inflight_renewal 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway_streaming, "stream_output_validation_enabled", AsyncMock(return_value=False))
    # 为 stream_cancellation_joins_inflight_renewal 准备 entered 场景数据
    entered = asyncio.Event()
    # 为 stream_cancellation_joins_inflight_renewal 准备 order 场景数据
    order: list[str] = []

    async def heartbeat(_attempt: object) -> None:
        """模拟尚未返回的续租后端，并记录退出时刻。"""
        # 调用 entered.set 完成 heartbeat 此阶段的边界操作
        entered.set()
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 asyncio.Event(…).wait 完成 heartbeat 此阶段的边界操作
            await asyncio.Event().wait()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 通过 order.append 维护 heartbeat 的阶段集合，使后续成员处理基于最新状态
            order.append("heartbeat_stopped")

    async def disconnect(*_args: object) -> None:
        """断连必须发生在心跳已停止之后。"""
        # 核对 order 满足 disconnect 的预期契约
        assert order == ["heartbeat_stopped"]
        # 通过 order.append 维护 disconnect 的阶段集合，使后续成员处理基于最新状态
        order.append("disconnected")

    # 为 stream_cancellation_joins_inflight_renewal 准备 machine.heartbeat.side_effect 场景数据
    machine.heartbeat.side_effect = heartbeat
    # 为 stream_cancellation_joins_inflight_renewal 准备 machine.disconnect_stream_attempt.side_effect 场景数据
    machine.disconnect_stream_attempt.side_effect = disconnect

    async def consume() -> list[bytes]:
        """等待字节时由测试模拟客户端断开。"""
        # 将 chunk、stream.iter_bytes 交还调用方，作为 consume 的处理结果
        return [chunk async for chunk in stream.iter_bytes()]

    # 为 stream_cancellation_joins_inflight_renewal 准备 task 场景数据
    task = asyncio.create_task(consume())
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 asyncio.wait_for 完成 test_stream_cancellation_joins_inflight_renewal 此阶段的边界操作
        await asyncio.wait_for(entered.wait(), timeout=1)
        # 调用 task.cancel 完成 test_stream_cancellation_joins_inflight_renewal 此阶段的边界操作
        task.cancel()
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 stream_cancellation_joins_inflight_renewal 通过
        with pytest.raises(asyncio.CancelledError):
            # 求值 await task
            await task
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 取消和失败测试同样不能把后台协程遗留到后续测试。
        if not task.done():
            # 调用 task.cancel 完成 test_stream_cancellation_joins_inflight_renewal 此阶段的边界操作
            task.cancel()
        # 等待 asyncio.gather 完成 test_stream_cancellation_joins_inflight_renewal 此阶段的边界操作
        await asyncio.gather(task, return_exceptions=True)
    # 核对 order 满足 stream_cancellation_joins_inflight_renewal 的预期契约
    assert order == ["heartbeat_stopped", "disconnected"]
    # 核对 stream_cancellation_joins_inflight_renewal 的调用或失败契约，防止仅返回成功而漏验副作用
    machine.complete_stream_attempt.assert_not_awaited()
    # 核对 stream_cancellation_joins_inflight_renewal 的调用或失败契约，防止仅返回成功而漏验副作用
    limiter.release.assert_awaited_once_with("lease-1")
    # 核对 _heartbeat_tasks 满足 stream_cancellation_joins_inflight_renewal 的预期契约
    assert not _heartbeat_tasks()


@pytest.mark.asyncio
@pytest.mark.parametrize("ending", ["success", "cancel", "heartbeat_error", "retry"])
async def test_stream_open_renews_and_retry_stops_old_attempt(monkeypatch: pytest.MonkeyPatch, ending: str) -> None:
    """开流等待及首次消费前都持续续租，重试不遗留旧 attempt 心跳。"""
    # 通过真实生产适配器完成开流，替身只控制外部端口。
    admission = _stream_admission()
    # 为 stream_open_renews_and_retry_stops_old_attempt 准备 (admission.command, admission.replay_request) 场景数据
    admission.command, admission.replay_request = SimpleNamespace(), None
    # 为 stream_open_renews_and_retry_stops_old_attempt 准备 request 场景数据
    request = SimpleNamespace(
        request_id="request-open",
        status=RequestLifecycleStatus.RESERVED,
        admission_context=SimpleNamespace(
            max_billable_attempts=2 if ending == "retry" else 1,
            routing_candidate_snapshot={"candidates": [{"provider_account_id": i} for i in (1, 2)]},
        ),
        billable_attempt_count=0,
    )
    # 为 stream_open_renews_and_retry_stops_old_attempt 准备 upstream 场景数据
    upstream = _Upstream([b"done"])
    # 为 stream_open_renews_and_retry_stops_old_attempt 准备 (entered, allow_open) 场景数据
    entered, allow_open = asyncio.Event(), asyncio.Event()
    # 为 stream_open_renews_and_retry_stops_old_attempt 准备 renewed 场景数据
    renewed: list[int] = []

    async def heartbeat(attempt: SimpleNamespace) -> SimpleNamespace:
        """保留被续租的 attempt 标识，识别重试后旧任务是否仍运行。"""
        # 通过 renewed.append 维护 heartbeat 的阶段集合，使后续成员处理基于最新状态
        renewed.append(attempt.attempt_no)
        # 用 ending 守住此处前置约束，不满足合法路径时立即拒绝继续
        if ending == "heartbeat_error":
            # 终止 heartbeat 此条失败路径，将异常交给调用方决定后续处理
            raise GatewayStateError("account_lease_inactive")
        # 将 attempt 交还调用方，作为 heartbeat 的处理结果
        return attempt

    async def open_upstream(command: int) -> _Upstream:
        """首轮等候响应头，重试分支返回明确未消费错误。"""
        # 依据 command 区分处理路径，保证 open_upstream 只执行适用分支
        if command == 1:
            # 调用 entered.set 完成 open_upstream 此阶段的边界操作
            entered.set()
            # 等待 allow_open.wait 完成 open_upstream 此阶段的边界操作
            await allow_open.wait()
            # 用 ending 守住此处前置约束，不满足合法路径时立即拒绝继续
            if ending == "retry":
                # 终止 open_upstream 此条失败路径，将异常交给调用方决定后续处理
                raise UpstreamDispatchError(
                    "upstream_connect_failed",
                    disposition=ConsumptionDisposition.CONFIRMED_NO_USAGE,
                    retryable=True,
                )
        # 将 upstream 交还调用方，作为 open_upstream 的处理结果
        return upstream

    async def fail_attempt(
        current: SimpleNamespace, attempt: SimpleNamespace, error: UpstreamDispatchError, *, final_attempt: bool
    ) -> SimpleNamespace:
        """Model the committed no-usage lifecycle result before a safe retry."""
        # 核对 current、request、current.status、RequestLifecycleStatus.RESERVED 满足 fail_attempt 的预期契约
        assert current is request and current.status is RequestLifecycleStatus.RESERVED
        # 核对 attempt、final_attempt 满足 fail_attempt 的预期契约
        assert attempt.attempt_no == 1 and not final_attempt
        # 核对 error.retryable、error.disposition、ConsumptionDisposition.CONFIRM… 满足 fail_attempt 的预期契约
        assert error.disposition is ConsumptionDisposition.CONFIRMED_NO_USAGE and error.retryable
        # 将 SimpleNamespace、RequestLifecycleStatus.ADMITTED、vars、… 交还调用方，作为 fail_attempt 的处理结果
        return SimpleNamespace(request=SimpleNamespace(**{**vars(current), "status": RequestLifecycleStatus.ADMITTED}))

    # 为 stream_open_renews_and_retry_stops_old_attempt 准备 machine 场景数据
    machine = SimpleNamespace(
        admit=AsyncMock(return_value=(request, False)),
        prepare_stream_attempt=AsyncMock(
            side_effect=[(SimpleNamespace(attempt_no=n, timing=None), n, False) for n in (1, 2)]
        ),
        open_upstream_stream=AsyncMock(side_effect=open_upstream),
        heartbeat=AsyncMock(side_effect=heartbeat),
        fail_stream_attempt=AsyncMock(side_effect=fail_attempt),
        complete_stream_attempt=AsyncMock(),
        disconnect_stream_attempt=AsyncMock(),
    )
    # 为 stream_open_renews_and_retry_stops_old_attempt 准备 limiter 场景数据
    limiter = _Limiter()
    # 为 stream_open_renews_and_retry_stops_old_attempt 准备 adapter 场景数据
    adapter = gateway_streaming.ProductionGatewayStreamAdapter(
        session_factory=lambda: _StreamSession(),
        admission=AsyncMock(return_value=admission),
        machine=cast(GatewayStateMachine, machine),
        user_request_limiter=limiter,
        heartbeat_seconds=0.01,
    )
    # 为 stream_open_renews_and_retry_stops_old_attempt 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway_streaming, "stream_output_validation_enabled", AsyncMock(return_value=False))
    # 为 stream_open_renews_and_retry_stops_old_attempt 准备 task 场景数据
    task = asyncio.create_task(
        adapter(raw_key="key", body={}, protocol="openai_chat", idempotency_key="open", client_ip=None)
    )
    # 为 stream_open_renews_and_retry_stops_old_attempt 准备 stream 场景数据
    stream = None
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 asyncio.wait_for 完成 test_stream_open_renews_and_retry_stops_old_attempt 此阶段的边界操作
        await asyncio.wait_for(entered.wait(), timeout=1)
        # 等待 asyncio.sleep 完成 test_stream_open_renews_and_retry_stops_old_attempt 此阶段的边界操作
        await asyncio.sleep(0.04)
        # 核对 renewed 满足 stream_open_renews_and_retry_stops_old_attempt 的预期契约
        assert renewed
        # 依据 ending 区分处理路径，保证 test_stream_open_renews_and_retry_stops_old_attempt 只执行适用分支
        if ending == "cancel":
            # 调用 task.cancel 完成 test_stream_open_renews_and_retry_stops_old_attempt 此阶段的边界操作
            task.cancel()
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 stream_open_renews_and_retry_stops_old_attempt 通过
            with pytest.raises(asyncio.CancelledError):
                # 求值 await task
                await task
            # 核对 stream_open_renews_and_retry_stops_old_attempt 的调用或失败契约，防止仅返回成功而漏验副作用
            machine.disconnect_stream_attempt.assert_awaited_once()
        # 依据 ending 区分处理路径，保证 test_stream_open_renews_and_retry_stops_old_attempt 只执行适用分支
        elif ending == "heartbeat_error":
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 stream_open_renews_and_retry_stops_old_attempt 通过
            with pytest.raises(GatewayError, match="account_lease_inactive"):
                # 求值 await task
                await task
            # 核对 stream_open_renews_and_retry_stops_old_attempt 的调用或失败契约，防止仅返回成功而漏验副作用
            machine.disconnect_stream_attempt.assert_awaited_once()
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 调用 allow_open.set 完成 test_stream_open_renews_and_retry_stops_old_attempt 此阶段的边界操作
            allow_open.set()
            # 为 stream_open_renews_and_retry_stops_old_attempt 准备 stream 场景数据
            stream = await task
            # 为 stream_open_renews_and_retry_stops_old_attempt 准备 first_count 场景数据
            first_count = renewed.count(1)
            # 模拟响应已打开但客户端尚未开始消费。
            await asyncio.sleep(0.04)
            # 核对 limiter.renew.await_count 满足 stream_open_renews_and_retry_stops_old_attempt 的预期契约
            assert limiter.renew.await_count >= 2
            # 依据 ending 区分处理路径，保证 test_stream_open_renews_and_retry_stops_old_attempt 只执行适用分支
            if ending == "retry":
                # 核对 first_count、renewed.count 满足 stream_open_renews_and_retry_stops_old_attempt 的预期契约
                assert renewed.count(1) == first_count
                # 核对 renewed 满足 stream_open_renews_and_retry_stops_old_attempt 的预期契约
                assert 2 in renewed
                # 核对 stream_open_renews_and_retry_stops_old_attempt 的调用或失败契约，防止仅返回成功而漏验副作用
                machine.fail_stream_attempt.assert_awaited_once()
            # 核对 chunk、stream.iter_bytes 满足 stream_open_renews_and_retry_stops_old_attempt 的预期契约
            assert [chunk async for chunk in stream.iter_bytes()] == [b"done"]
            # 核对 stream_open_renews_and_retry_stops_old_attempt 的调用或失败契约，防止仅返回成功而漏验副作用
            machine.complete_stream_attempt.assert_awaited_once()
        # 核对 stream_open_renews_and_retry_stops_old_attempt 的调用或失败契约，防止仅返回成功而漏验副作用
        limiter.release.assert_awaited_once_with("lease-1")
        # 核对 _heartbeat_tasks 满足 stream_open_renews_and_retry_stops_old_attempt 的预期契约
        assert not _heartbeat_tasks()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 依据 task.done 区分处理路径，保证 test_stream_open_renews_and_retry_stops_old_attempt 只执行适用分支
        if not task.done():
            # 调用 task.cancel 完成 test_stream_open_renews_and_retry_stops_old_attempt 此阶段的边界操作
            task.cancel()
        # 等待 asyncio.gather 完成 test_stream_open_renews_and_retry_stops_old_attempt 此阶段的边界操作
        await asyncio.gather(task, return_exceptions=True)
        # 依据 stream 区分处理路径，保证 test_stream_open_renews_and_retry_stops_old_attempt 只执行适用分支
        if stream is not None:
            # 等待 stream.release 完成 test_stream_open_renews_and_retry_stops_old_attempt 此阶段的边界操作
            await stream.release()


@pytest.mark.asyncio
async def test_non_stream_orchestrator_renews_then_releases_user_lease(monkeypatch: pytest.MonkeyPatch) -> None:
    """真实编排器把用户准入租约接到周期心跳，最后只释放一次。"""
    # 使用实际准入结果类型，避免测试跳过生产限流字段的传递。
    lifecycle, upstream = FakeGatewayLifecycle(), _WaitingUpstream()
    # 保留 upstream.dispatch_result 的实际执行结果，供 non_stream_orchestrator_renews_then_releases_user_lease 核对行为
    upstream.dispatch_result = _evidence()
    # 为 non_stream_orchestrator_renews_then_releases_user_lease 准备 machine 场景数据
    machine = GatewayStateMachine(lifecycle, upstream, heartbeat_seconds=0.01)
    # 为 non_stream_orchestrator_renews_then_releases_user_lease 准备 limiter 场景数据
    limiter = _Limiter()
    # 为 non_stream_orchestrator_renews_then_releases_user_lease 准备 admission 场景数据
    admission = GatewayAdmissionResult(_admission(), {}, _stream_admission().authenticated, "lease-1")
    # 为 non_stream_orchestrator_renews_then_releases_user_lease 准备 orchestrator 场景数据
    orchestrator = GatewayOrchestrator(
        runtime={
            "gateway_admission": AsyncMock(return_value=admission),
            "gateway_state_machine": machine,
            "user_request_limiter": limiter,
        }
    )
    # 为 non_stream_orchestrator_renews_then_releases_user_lease 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(orchestrator, "_validate_output", AsyncMock(return_value={"ok": True}))
    # 为 non_stream_orchestrator_renews_then_releases_user_lease 准备 task 场景数据
    task = asyncio.create_task(
        orchestrator.handle_non_stream(
            raw_key="key", body={}, protocol="openai_chat", idempotency_key="non-stream", client_ip=None
        )
    )
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 asyncio.wait_for 完成 test_non_stream_orchestrator_renews_then_releases_user_lease 此阶段的边界操作
        await asyncio.wait_for(upstream.started.wait(), timeout=1)
        # 等待 asyncio.sleep 完成 test_non_stream_orchestrator_renews_then_releases_user_lease 此阶段的边界操作
        await asyncio.sleep(0.04)
        # 核对 non_stream_orchestrator_renews_then_releases_user_lease 的调用或失败契约，防止仅返回成功而漏验副作用
        limiter.renew.assert_awaited_with("lease-1")
        # 核对 non_stream_orchestrator_renews_then_releases_user_lease 的调用或失败契约，防止仅返回成功而漏验副作用
        limiter.release.assert_not_awaited()
        # 调用 upstream.finish.set 完成 test_non_stream_orchestrator_renews_then_releases_user_lease 此阶段的边界操作
        upstream.finish.set()
        # 求值 await task
        await task
        # 释放以后心跳已停止，不能再次延长用户占用。
        limiter.release.assert_awaited_once_with("lease-1")
        # 核对 _heartbeat_tasks 满足 non_stream_orchestrator_renews_then_releases_user_lease 的预期契约
        assert not _heartbeat_tasks()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 依据 task.done 区分处理路径，保证 test_non_stream_orchestrator_renews_then_releases_user_lease 只执行适用分支
        if not task.done():
            # 调用 task.cancel 完成 test_non_stream_orchestrator_renews_then_releases_user_lease 此阶段的边界操作
            task.cancel()
        # 等待 asyncio.gather 完成 test_non_stream_orchestrator_renews_then_releases_user_lease 此阶段的边界操作
        await asyncio.gather(task, return_exceptions=True)


async def test_shared_user_lease_loss_stops_stream_and_retains_unknown_usage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A real limiter failure must enter the same durable disconnect path."""

    # 复用真实实现 app.domains.platform.services.user_request_limiter，避免在本模块复制其规则
    from app.domains.platform.services.user_request_limiter import (
        UserLimitBackendUnavailableError,
        UserRequestLease,
        UserRequestLimiter,
    )

    # 使用真实限流器的 renew，把底层断连转换为生命周期错误。
    upstream = _Upstream([b"first", b"second"])
    # 为 shared_user_lease_loss_stops_stream_and_retains_unknown_usage 准备 (stream, machine, limiter) 场景数据
    stream, machine, limiter = _live(upstream)
    # 为 shared_user_lease_loss_stops_stream_and_retains_unknown_usage 准备 real 场景数据
    real = UserRequestLimiter(SimpleNamespace(eval=AsyncMock(side_effect=ConnectionError())))
    # 为 test_shared_user_lease_loss_stops_stream_and_retains_unknown_usage 绑定 limiter.renew.side_effect 回调，使后续调用复用同一处理规则
    limiter.renew.side_effect = lambda _lease: None

    # 定义异步函数 fail_renew，接收 _lease
    async def fail_renew(_lease: object) -> None:
        # 不能用普通限额耗尽代替后端续租失败。
        await real.renew(UserRequestLease(7, "lease", "redis"))

    # 为 shared_user_lease_loss_stops_stream_and_retains_unknown_usage 准备 limiter.renew.side_effect 场景数据
    limiter.renew.side_effect = fail_renew
    # 为 shared_user_lease_loss_stops_stream_and_retains_unknown_usage 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway_streaming, "stream_output_validation_enabled", AsyncMock(return_value=False))
    # 为 shared_user_lease_loss_stops_stream_and_retains_unknown_usage 准备 iterator 场景数据
    iterator = stream.iter_bytes()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 核对 anext、iterator 满足 shared_user_lease_loss_stops_stream_and_retains_unknown_usage 的预期契约
        assert await anext(iterator) == b"first"
        # 等待 asyncio.sleep 完成 test_shared_user_lease_loss_stops_stream_and_retains_unknown_usage 此阶段的边界操作
        await asyncio.sleep(0.04)
        # 核对 upstream.closed 满足 shared_user_lease_loss_stops_stream_and_retains_unknown_usage 的预期契约
        assert upstream.closed
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 shared_user_lease_loss_stops_stream_and_retains_unknown_usage 通过
        with pytest.raises(UserLimitBackendUnavailableError):
            # 等待 anext 完成 test_shared_user_lease_loss_stops_stream_and_retains_unknown_usage 此阶段的边界操作
            await anext(iterator)
        # 核对 shared_user_lease_loss_stops_stream_and_retains_unknown_usage 的调用或失败契约，防止仅返回成功而漏验副作用
        machine.disconnect_stream_attempt.assert_awaited_once()
        # 核对 shared_user_lease_loss_stops_stream_and_retains_unknown_usage 的调用或失败契约，防止仅返回成功而漏验副作用
        machine.complete_stream_attempt.assert_not_awaited()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 iterator.aclose 的资源收尾，避免 test_shared_user_lease_loss_stops_stream_and_retains_unknown_usage 结束后继续占用该资源
        await iterator.aclose()
    # 核对 shared_user_lease_loss_stops_stream_and_retains_unknown_usage 的调用或失败契约，防止仅返回成功而漏验副作用
    limiter.release.assert_awaited_once()
    # 核对 _heartbeat_tasks 满足 shared_user_lease_loss_stops_stream_and_retains_unknown_usage 的预期契约
    assert not _heartbeat_tasks()
