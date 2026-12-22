"""CR-07: real runtime timing, terminal persistence, replay and SLA consumption."""

# Controlled clocks and isolated SQLite make elapsed-time assertions deterministic and side-effect free.
from __future__ import annotations

# 装配 asyncio 依赖，使 test_gateway_attempt_timing 使用标准接口完成其职责
import asyncio

# 装配 AsyncIterator 依赖，使 test_gateway_attempt_timing 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 csv 依赖，使 test_gateway_attempt_timing 使用标准接口完成其职责
import csv

# 装配 replace 依赖，使 test_gateway_attempt_timing 使用标准接口完成其职责
from dataclasses import replace

# 装配 datetime, timedelta 依赖，使 test_gateway_attempt_timing 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 Decimal 依赖，使 test_gateway_attempt_timing 使用标准接口完成其职责
from decimal import Decimal

# 装配 json 依赖，使 test_gateway_attempt_timing 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_gateway_attempt_timing 使用标准接口完成其职责
from pathlib import Path

# 装配 SimpleNamespace 依赖，使 test_gateway_attempt_timing 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any, cast 依赖，使 test_gateway_attempt_timing 使用标准接口完成其职责
from typing import Any, cast

# 装配 AsyncMock 依赖，使 test_gateway_attempt_timing 使用标准接口完成其职责
from unittest.mock import AsyncMock

# Keep production state transitions, ORM writers and analytics queries in the exercised path.
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Table, event, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Session

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import gateway_production, gateway_runtime, gateway_streaming

# 复用真实实现 app.domains.accounting.gateway_fakes，避免在本模块复制其规则
from app.domains.accounting.gateway_fakes import FakeGatewayLifecycle, FakeUpstream

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import (
    AttemptLifecycleStatus,
    ConsumptionDisposition,
    DispatchEvidence,
    GatewayAttemptState,
    GatewayRequestState,
    GatewayStateMachine,
    RecoveryDisposition,
    RecoveryEvidence,
    UpstreamDispatchCommand,
    UpstreamDispatchError,
)

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt

# 复用真实实现 app.domains.analytics，避免在本模块复制其规则
from app.domains.analytics import sla_service

# 复用真实实现 app.domains.analytics.models，避免在本模块复制其规则
from app.domains.analytics.models import AccountHealthHourly, SlaOperationJob

# 复用真实实现 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaReservation

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountPool, AccountPoolMembership, Provider, ProviderAccount

# Calendar-dependent queries use a real owner row in the isolated database.
from test.business_time_support import add_calendar_enterprise

# 复用真实实现 test.unit.test_be08_live_gateway_stream，避免在本模块复制其规则
from test.unit.test_be08_live_gateway_stream import _live

# 复用真实实现 test.unit.test_gateway_state_machine，避免在本模块复制其规则
from test.unit.test_gateway_state_machine import NOW, _admission, _evidence


class Clock:
    """Move wall and monotonic clocks independently without real sleeps."""

    # 定义函数 __init__，接收 self
    def __init__(self) -> None:
        # A nonzero origin also catches implementations that accidentally persist absolute monotonic time.
        self.wall = NOW
        # 为 __init__ 准备 self.ns 场景数据
        self.ns = 900_000_000_000

    def advance(self, milliseconds: int, *, wall_ms: int | None = None) -> None:
        """Advance duration while optionally simulating a wall-clock correction."""
        # Milliseconds remain exact integer nanoseconds throughout the measurement.
        self.ns += milliseconds * 1_000_000
        # 推进 self.wall 的累计状态，让后续判定包含本轮处理结果
        self.wall += timedelta(milliseconds=milliseconds if wall_ms is None else wall_ms)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    """Replace only the runtime's time sources, leaving event-loop scheduling real."""
    # Do not patch asyncio's own clock; cancellation and heartbeat coordination remain realistic.
    value = Clock()
    # 为 clock 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway_runtime, "monotonic_ns", lambda: value.ns)
    # 为 clock 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway_runtime, "datetime", SimpleNamespace(now=lambda _zone: value.wall))
    # 将 value 交还调用方，作为 clock 的处理结果
    return value


class TimedUpstream(FakeUpstream):
    """Return or fail after a deterministic upstream interval, with deliberately slower cancellation."""

    # 定义函数 __init__，接收 self, clock, milliseconds, outcome
    def __init__(self, clock: Clock, *, milliseconds: int = 5000, outcome: str = "success") -> None:
        # Reuse the established network-free upstream contract and only control its observation boundary.
        super().__init__()
        # 为 __init__ 准备 self.clock 场景数据
        self.clock = clock
        # 为 __init__ 准备 self.milliseconds 场景数据
        self.milliseconds = milliseconds
        # 为 __init__ 准备 self.outcome 场景数据
        self.outcome = outcome

    async def dispatch(self, command: UpstreamDispatchCommand) -> DispatchEvidence:
        """Produce success, no-usage rejection, uncertain usage, timeout or cancellation."""
        # Record each actual send so replay and retry assertions cover network call count too.
        self.dispatch_calls.append((command.outbound_body, command.upstream_idempotency_key, command.protocol))
        # 调用 self.clock.advance 完成 dispatch 此阶段的边界操作
        self.clock.advance(self.milliseconds)
        # 用 self.outcome 守住此处前置约束，不满足合法路径时立即拒绝继续
        if self.outcome in {"rejected", "unknown"}:
            # 终止 dispatch 此条失败路径，将异常交给调用方决定后续处理
            raise UpstreamDispatchError(
                "upstream_failed",
                disposition=(
                    ConsumptionDisposition.CONFIRMED_NO_USAGE
                    if self.outcome == "rejected"
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else ConsumptionDisposition.POSSIBLY_CONSUMED
                ),
                retryable=self.outcome == "rejected",
            )
        # Exercise the runtime's generic exception and cancellation branches separately.
        if self.outcome == "timeout":
            # 终止 dispatch 此条失败路径，将异常交给调用方决定后续处理
            raise TimeoutError("upstream timed out")
        # 用 self.outcome 守住此处前置约束，不满足合法路径时立即拒绝继续
        if self.outcome == "cancelled":
            # 终止 dispatch 此条失败路径，将异常交给调用方决定后续处理
            raise asyncio.CancelledError
        # 根据 self.outcome 识别可提前完成的路径，避免继续执行后续步骤
        if self.outcome == "no_evidence":
            # 将 DispatchEvidence 交还调用方，作为 dispatch 的处理结果
            return DispatchEvidence(None, None, True)
        # 将 _evidence 交还调用方，作为 dispatch 的处理结果
        return _evidence()

    async def cancel(self, attempt: GatewayAttemptState) -> RecoveryEvidence:
        """Make cleanup visibly slower than the original upstream call."""
        # This extra interval must never inflate the original observed duration.
        self.clock.advance(20_000)
        # 将 RecoveryEvidence、RecoveryDisposition.UNKNOWN 交还调用方，作为 cancel 的处理结果
        return RecoveryEvidence(RecoveryDisposition.UNKNOWN)


@pytest.mark.asyncio
@pytest.mark.parametrize("outcome", ["success", "rejected", "unknown", "timeout", "cancelled", "no_evidence"])
async def test_nonstream_terminal_paths_measure_upstream_interval(clock: Clock, outcome: str) -> None:
    """Normal and exceptional exits all measure elapsed time and use a fresh terminal timestamp."""
    # Run actual state-machine branches instead of supplying pre-filled latency fields to a statistics stub.
    lifecycle = FakeGatewayLifecycle()
    # 为 nonstream_terminal_paths_measure_upstream_interval 准备 upstream 场景数据
    upstream = TimedUpstream(clock, outcome=outcome)
    # 为 nonstream_terminal_paths_measure_upstream_interval 准备 machine 场景数据
    machine = GatewayStateMachine(lifecycle, upstream)
    # 为 nonstream_terminal_paths_measure_upstream_interval 准备 (request, _) 场景数据
    request, _ = await machine.admit(_admission())
    # 为 nonstream_terminal_paths_measure_upstream_interval 准备 operation 场景数据
    operation = machine.dispatch_attempt(
        request, attempt_no=1, outbound_body={"model": "gpt-5"}, protocol="openai_chat", final_attempt=True
    )
    # 依据 outcome 区分处理路径，保证 test_nonstream_terminal_paths_measure_upstream_interval 只执行适用分支
    if outcome == "cancelled":
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 nonstream_terminal_paths_measure_upstream_interval 通过
        with pytest.raises(asyncio.CancelledError):
            # 求值 await operation
            await operation
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 求值 await operation
        await operation
    # Cancellation's extra 20 seconds and any settlement work are outside the frozen sample.
    attempt = lifecycle.attempts[(request.request_id, 1)]
    # 核对 attempt.latency_ms 满足 nonstream_terminal_paths_measure_upstream_interval 的预期契约
    assert attempt.latency_ms == 5000
    # 核对 attempt.terminal_at、NOW、timedelta 满足 nonstream_terminal_paths_measure_upstream_interval 的预期契约
    assert attempt.terminal_at == NOW + timedelta(seconds=5)
    # 依据 attempt.status、AttemptLifecycleStatus.UNKNOWN_USAGE 区分处理路径，保证 test_nonstream_terminal_paths_measure_upstream_i…
    if attempt.status is AttemptLifecycleStatus.UNKNOWN_USAGE:
        # 核对 attempt.unknown_usage_deadline_at、NOW、timedelta 满足 nonstream_terminal_paths_measure_upstream_interval 的预期契约
        assert attempt.unknown_usage_deadline_at == NOW + timedelta(days=1, seconds=5)


@pytest.mark.asyncio
async def test_retry_and_replay_keep_independent_samples(clock: Clock) -> None:
    """A retry starts its own timer and replay neither sends again nor changes timing."""
    # First reject without consumption, then retry the same logical request successfully.
    lifecycle = FakeGatewayLifecycle()
    # 为 retry_and_replay_keep_independent_samples 准备 upstream 场景数据
    upstream = TimedUpstream(clock, milliseconds=1200, outcome="rejected")
    # 为 retry_and_replay_keep_independent_samples 准备 machine 场景数据
    machine = GatewayStateMachine(lifecycle, upstream)
    # 为 retry_and_replay_keep_independent_samples 准备 (request, _) 场景数据
    request, _ = await machine.admit(_admission())
    # 为 retry_and_replay_keep_independent_samples 准备 first 场景数据
    first = await machine.dispatch_attempt(
        request, attempt_no=1, outbound_body={}, protocol="openai_chat", final_attempt=False
    )
    # 为 retry_and_replay_keep_independent_samples 准备 (upstream.outcome, upstream.milliseconds) 场景数据
    upstream.outcome, upstream.milliseconds = "success", 3500
    # 为 retry_and_replay_keep_independent_samples 准备 second 场景数据
    second = await machine.dispatch_attempt(
        first.request, attempt_no=2, outbound_body={}, protocol="openai_chat", final_attempt=True
    )
    # An hour-later replay must not become a new latency sample or an upstream send.
    clock.advance(3_600_000)
    # 为 retry_and_replay_keep_independent_samples 准备 replay 场景数据
    replay = await machine.dispatch_attempt(
        second.request, attempt_no=2, outbound_body={}, protocol="openai_chat", final_attempt=True
    )
    # 核对 first.attempt.latency_ms、second.attempt.latency_ms 满足 retry_and_replay_keep_independent_samples 的预期契约
    assert [first.attempt.latency_ms, second.attempt.latency_ms] == [1200, 3500]
    # 核对 second.attempt.terminal_at、NOW、timedelta 满足 retry_and_replay_keep_independent_samples 的预期契约
    assert second.attempt.terminal_at == NOW + timedelta(milliseconds=4700)
    # 核对 replay.replayed、replay.attempt.latency_ms 满足 retry_and_replay_keep_independent_samples 的预期契约
    assert replay.replayed and replay.attempt.latency_ms == 3500
    # 核对 replay.attempt.terminal_at、second.attempt.terminal_at 满足 retry_and_replay_keep_independent_samples 的预期契约
    assert replay.attempt.terminal_at == second.attempt.terminal_at
    # 核对 len、upstream.dispatch_calls 满足 retry_and_replay_keep_independent_samples 的预期契约
    assert len(upstream.dispatch_calls) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("wall_ms", [-5000, 3_600_000])
async def test_wall_clock_adjustments_do_not_distort_duration(clock: Clock, wall_ms: int) -> None:
    """Wall time may jump without changing a measured five-second stream interval."""
    # Prepare a real stream attempt, then adjust only the wall-clock component differently.
    lifecycle = FakeGatewayLifecycle()
    # 为 wall_clock_adjustments_do_not_distort_duration 准备 machine 场景数据
    machine = GatewayStateMachine(lifecycle, FakeUpstream())
    # 为 wall_clock_adjustments_do_not_distort_duration 准备 (request, _) 场景数据
    request, _ = await machine.admit(_admission())
    # 为 wall_clock_adjustments_do_not_distort_duration 准备 (attempt, _, _) 场景数据
    attempt, _, _ = await machine.prepare_stream_attempt(
        request, attempt_no=1, outbound_body={}, protocol="openai_chat"
    )
    # 调用 clock.advance 完成 test_wall_clock_adjustments_do_not_distort_duration 此阶段的边界操作
    clock.advance(5000, wall_ms=wall_ms)
    # 保留 result 的实际执行结果，供 wall_clock_adjustments_do_not_distort_duration 核对行为
    result = await machine.complete_stream_attempt(request, attempt, _evidence())
    # A backwards wall clock is clamped to the dispatch fence to preserve database time ordering.
    assert result.attempt.latency_ms == 5000
    # 核对 result.attempt.terminal_at、max、NOW、timedelta、wall_ms 满足 wall_clock_adjustments_do_not_distort_duration 的预期契约
    assert result.attempt.terminal_at == max(NOW, NOW + timedelta(milliseconds=wall_ms))


@pytest.mark.asyncio
async def test_preparation_time_is_not_provider_latency(clock: Clock, monkeypatch: pytest.MonkeyPatch) -> None:
    """Slow reservation/dispatch transactions move UTC timestamps but do not inflate network latency."""
    # Delay both pre-network transactions independently of the measured five-second upstream call.
    lifecycle = FakeGatewayLifecycle()
    # 为 preparation_time_is_not_provider_latency 准备 (prepare, fence) 场景数据
    prepare, fence = lifecycle.prepare_attempt, lifecycle.mark_dispatching

    async def delayed_prepare(command: gateway_runtime.PrepareAttemptCommand) -> tuple[GatewayAttemptState, bool]:
        """Simulate reservation work before the network fence."""
        # Preparation time belongs to local admission, not to a provider sample.
        clock.advance(10_000)
        # 将 prepare、command 交还调用方，作为 delayed_prepare 的处理结果
        return await prepare(command)

    async def delayed_fence(attempt: GatewayAttemptState, *, at: datetime) -> GatewayAttemptState:
        """Simulate committing the dispatch boundary."""
        # The timer starts only after this transaction returns successfully.
        clock.advance(20_000)
        # 将 fence、attempt、at 交还调用方，作为 delayed_fence 的处理结果
        return await fence(attempt, at=at)

    # 为 preparation_time_is_not_provider_latency 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(lifecycle, "prepare_attempt", delayed_prepare)
    # 为 preparation_time_is_not_provider_latency 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(lifecycle, "mark_dispatching", delayed_fence)
    # 为 preparation_time_is_not_provider_latency 准备 machine 场景数据
    machine = GatewayStateMachine(lifecycle, TimedUpstream(clock))
    # 为 preparation_time_is_not_provider_latency 准备 (request, _) 场景数据
    request, _ = await machine.admit(_admission())
    # 保留 result 的实际执行结果，供 preparation_time_is_not_provider_latency 核对行为
    result = await machine.dispatch_attempt(
        request, attempt_no=1, outbound_body={}, protocol="openai_chat", final_attempt=True
    )
    # 核对 result.attempt.latency_ms 满足 preparation_time_is_not_provider_latency 的预期契约
    assert result.attempt.latency_ms == 5000
    # 核对 result.attempt.dispatch_started_at、NOW、timedelta 满足 preparation_time_is_not_provider_latency 的预期契约
    assert result.attempt.dispatch_started_at == NOW + timedelta(seconds=10)
    # 核对 result.attempt.terminal_at、NOW、timedelta 满足 preparation_time_is_not_provider_latency 的预期契约
    assert result.attempt.terminal_at == NOW + timedelta(seconds=35)


@pytest.mark.asyncio
async def test_stream_open_failure_freezes_before_cleanup(clock: Clock, monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed response-header wait is still a timed attempt and remains safe to retry."""
    # Exercise the real live open path and the production state-machine failure branch together.
    lifecycle = FakeGatewayLifecycle()
    # 为 stream_open_failure_freezes_before_cleanup 准备 machine 场景数据
    machine = GatewayStateMachine(lifecycle, FakeUpstream())
    # 为 stream_open_failure_freezes_before_cleanup 准备 (request, _) 场景数据
    request, _ = await machine.admit(_admission())
    # 为 stream_open_failure_freezes_before_cleanup 准备 (attempt, command, _) 场景数据
    attempt, command, _ = await machine.prepare_stream_attempt(
        request, attempt_no=1, outbound_body={}, protocol="openai_chat"
    )
    # 核对 command 满足 stream_open_failure_freezes_before_cleanup 的预期契约
    assert command is not None
    # 为 stream_open_failure_freezes_before_cleanup 准备 (stream, _, _) 场景数据
    stream, _, _ = _live(None, machine)
    # 为 stream_open_failure_freezes_before_cleanup 准备 (stream._request, stream._attempt) 场景数据
    stream._request, stream._attempt = request, attempt

    async def failed_open(_command: UpstreamDispatchCommand) -> None:
        """Fail after the measured connection/header interval."""
        # No usage is confirmed so the original retry behavior must remain available.
        clock.advance(1700)
        # 终止 failed_open 此条失败路径，将异常交给调用方决定后续处理
        raise UpstreamDispatchError(
            "connect_failed", disposition=ConsumptionDisposition.CONFIRMED_NO_USAGE, retryable=True
        )

    # 为 stream_open_failure_freezes_before_cleanup 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(machine, "open_upstream_stream", failed_open)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 stream_open_failure_freezes_before_cleanup 通过
    with pytest.raises(UpstreamDispatchError) as captured:
        # 等待 stream.open 完成 test_stream_open_failure_freezes_before_cleanup 此阶段的边界操作
        await stream.open(command)
    # 调用 clock.advance 完成 test_stream_open_failure_freezes_before_cleanup 此阶段的边界操作
    clock.advance(10_000)
    # 保留 result 的实际执行结果，供 stream_open_failure_freezes_before_cleanup 核对行为
    result = await machine.fail_stream_attempt(request, stream._attempt, captured.value, final_attempt=False)
    # 核对 result.attempt.latency_ms 满足 stream_open_failure_freezes_before_cleanup 的预期契约
    assert result.attempt.latency_ms == 1700
    # 核对 result.attempt.terminal_at、NOW、timedelta 满足 stream_open_failure_freezes_before_cleanup 的预期契约
    assert result.attempt.terminal_at == NOW + timedelta(milliseconds=1700)
    # 核对 result.evidence.retryable 满足 stream_open_failure_freezes_before_cleanup 的预期契约
    assert result.evidence is not None and result.evidence.retryable


@pytest.mark.asyncio
async def test_late_heartbeat_reload_preserves_frozen_timing(clock: Clock, monkeypatch: pytest.MonkeyPatch) -> None:
    """An ORM-like refresh finishing after the stream ends cannot discard its timer."""
    # A separate task models an in-flight SQL heartbeat that returns a fresh state projection.
    lifecycle = FakeGatewayLifecycle()
    # 为 late_heartbeat_reload_preserves_frozen_timing 准备 machine 场景数据
    machine = GatewayStateMachine(lifecycle, FakeUpstream())
    # 为 late_heartbeat_reload_preserves_frozen_timing 准备 (request, _) 场景数据
    request, _ = await machine.admit(_admission())
    # 为 late_heartbeat_reload_preserves_frozen_timing 准备 (attempt, _, _) 场景数据
    attempt, _, _ = await machine.prepare_stream_attempt(
        request, attempt_no=1, outbound_body={}, protocol="openai_chat"
    )
    # 为 late_heartbeat_reload_preserves_frozen_timing 准备 (entered, release) 场景数据
    entered, release = asyncio.Event(), asyncio.Event()

    async def reload(value: GatewayAttemptState, *, at: datetime) -> GatewayAttemptState:
        """Simulate a row reload that cannot carry process-local timing by itself."""
        # Deliberately drop the transient timer exactly as a real ORM mapper would.
        entered.set()
        # 等待 release.wait 完成 reload 此阶段的边界操作
        await release.wait()
        # 将 replace、value、at 交还调用方，作为 reload 的处理结果
        return replace(value, heartbeat_at=at, timing=None)

    # 为 late_heartbeat_reload_preserves_frozen_timing 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(lifecycle, "heartbeat", reload)
    # 为 late_heartbeat_reload_preserves_frozen_timing 准备 heartbeat 场景数据
    heartbeat = asyncio.create_task(machine.heartbeat(attempt))
    # 等待 entered.wait 完成 test_late_heartbeat_reload_preserves_frozen_timing 此阶段的边界操作
    await entered.wait()
    # 调用 clock.advance 完成 test_late_heartbeat_reload_preserves_frozen_timing 此阶段的边界操作
    clock.advance(5000)
    # 调用 gateway_runtime.finish_attempt_timing 完成 test_late_heartbeat_reload_preserves_frozen_timing 此阶段的边界操作
    gateway_runtime.finish_attempt_timing(attempt)
    # 调用 clock.advance 完成 test_late_heartbeat_reload_preserves_frozen_timing 此阶段的边界操作
    clock.advance(20_000)
    # 调用 release.set 完成 test_late_heartbeat_reload_preserves_frozen_timing 此阶段的边界操作
    release.set()
    # 为 late_heartbeat_reload_preserves_frozen_timing 准备 refreshed 场景数据
    refreshed = await heartbeat
    # Completion must recover the shared first sample after that stale refresh returns.
    result = await machine.complete_stream_attempt(request, refreshed, _evidence())
    # 核对 result.attempt.latency_ms 满足 late_heartbeat_reload_preserves_frozen_timing 的预期契约
    assert result.attempt.latency_ms == 5000
    # 核对 result.attempt.terminal_at、NOW、timedelta 满足 late_heartbeat_reload_preserves_frozen_timing 的预期契约
    assert result.attempt.terminal_at == NOW + timedelta(seconds=5)


@pytest.mark.asyncio
@pytest.mark.parametrize("outcome", ["success", "rejected", "cancelled"])
async def test_live_stream_excludes_validation_and_close_time(
    clock: Clock, monkeypatch: pytest.MonkeyPatch, outcome: str
) -> None:
    """Actual byte relay freezes timing before slow validation, close and cancellation helpers."""
    # Keep the real stream/state machine and substitute only the upstream bytes and local content service.
    lifecycle = FakeGatewayLifecycle()
    # 为 live_stream_excludes_validation_and_close_time 准备 machine 场景数据
    machine = GatewayStateMachine(lifecycle, TimedUpstream(clock))
    # 为 live_stream_excludes_validation_and_close_time 准备 (request, _) 场景数据
    request, _ = await machine.admit(_admission())
    # 为 live_stream_excludes_validation_and_close_time 准备 (attempt, _, _) 场景数据
    attempt, _, _ = await machine.prepare_stream_attempt(
        request, attempt_no=1, outbound_body={}, protocol="openai_chat"
    )

    class Stream:
        """Yield a partial response before ending, failing or being closed by the client."""

        async def iter_bytes(self) -> AsyncIterator[bytes]:
            """Advance the controlled clock at actual byte-read boundaries."""
            # Final generator cleanup deliberately takes longer than the completed upstream interval.
            try:
                # 调用 clock.advance 完成 iter_bytes 此阶段的边界操作
                clock.advance(2000)
                # 向调用方逐项交付 b'data: first\n\n'
                yield b"data: first\n\n"
                # 调用 clock.advance 完成 iter_bytes 此阶段的边界操作
                clock.advance(3000)
                # 用 outcome 守住此处前置约束，不满足合法路径时立即拒绝继续
                if outcome == "rejected":
                    # 终止 iter_bytes 此条失败路径，将异常交给调用方决定后续处理
                    raise UpstreamDispatchError(
                        "read_failed", disposition=ConsumptionDisposition.POSSIBLY_CONSUMED, retryable=False
                    )
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 调用 clock.advance 完成 iter_bytes 此阶段的边界操作
                clock.advance(7000)

        def evidence(self) -> DispatchEvidence:
            """Return actual normalized terminal usage for the production completion path."""
            # The same evidence contract is used for buffered and ordinary upstream responses.
            return _evidence()

        async def aclose(self) -> None:
            """Make closing the network handle visibly expensive."""
            # Handle cleanup follows observation, and therefore cannot create a longer latency sample.
            clock.advance(11_000)

    async def validate(*_args: Any, **_kwargs: Any) -> None:
        """Simulate slow local output policy evaluation after upstream exhaustion."""
        # Content inspection is local work, not provider latency.
        clock.advance(13_000)

    # 为 live_stream_excludes_validation_and_close_time 准备 (stream, _, _) 场景数据
    stream, _, _ = _live(Stream(), machine)
    # 为 live_stream_excludes_validation_and_close_time 准备 (stream._request, stream._attempt) 场景数据
    stream._request, stream._attempt = request, attempt
    # 为 live_stream_excludes_validation_and_close_time 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(stream, "_validation_enabled", AsyncMock(return_value=outcome == "success"))
    # 为 live_stream_excludes_validation_and_close_time 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway_streaming, "validate_content", validate)
    # 依据 outcome 区分处理路径，保证 test_live_stream_excludes_validation_and_close_time 只执行适用分支
    if outcome == "success":
        # 核对 chunk、stream.iter_bytes 满足 live_stream_excludes_validation_and_close_time 的预期契约
        assert [chunk async for chunk in stream.iter_bytes()] == [b"data: first\n\n"]
    # 依据 outcome 区分处理路径，保证 test_live_stream_excludes_validation_and_close_time 只执行适用分支
    elif outcome == "rejected":
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 live_stream_excludes_validation_and_close_time 通过
        with pytest.raises(UpstreamDispatchError):
            # 按此处筛选与映射规则准备 _，限定后续处理的数据范围
            _ = [chunk async for chunk in stream.iter_bytes()]
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # Close while the byte relay is suspended at yield to model a client disconnect.
        iterator = stream.iter_bytes()
        # 等待 anext 完成 test_live_stream_excludes_validation_and_close_time 此阶段的边界操作
        await anext(iterator)
        # 完成 iterator.aclose 的资源收尾，避免 test_live_stream_excludes_validation_and_close_time 结束后继续占用该资源
        await iterator.aclose()
    # 为 live_stream_excludes_validation_and_close_time 准备 recorded 场景数据
    recorded = lifecycle.attempts[(request.request_id, 1)]
    # Iterator-finally work happens before its terminal read returns; later validation/handle close do not.
    expected = 2000 if outcome == "cancelled" else 12_000
    # 核对 recorded.latency_ms、expected 满足 live_stream_excludes_validation_and_close_time 的预期契约
    assert recorded.latency_ms == expected
    # 核对 recorded.terminal_at、NOW、timedelta、expected 满足 live_stream_excludes_validation_and_close_time 的预期契约
    assert recorded.terminal_at == NOW + timedelta(milliseconds=expected)


@pytest.fixture
async def timing_db(tmp_path: Path) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Provide actual ORM tables and commits without connecting to configured business databases."""
    # Keep CHECK constraints; SQLite does not validate the unrelated MySQL row-lock/FK behavior here.
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'attempt-timing.sqlite'}")
    # 为 timing_db 准备 factory 场景数据
    factory = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        async with engine.begin() as connection:
            # 等待 add_calendar_enterprise 完成 timing_db 此阶段的边界操作
            await add_calendar_enterprise(connection, "UTC")
            # 等待 connection.run_sync 完成 timing_db 此阶段的边界操作
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(
                    sync,
                    tables=[
                        cast(Table, model.__table__)
                        for model in (
                            GatewayRequest,
                            ProviderAttempt,
                            Provider,
                            ProviderAccount,
                            AccountPool,
                            AccountPoolMembership,
                            AccountHealthHourly,
                        )
                    ],
                )
            )
        # 向调用方逐项交付 factory
        yield factory
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Closing all sessions/handles allows pytest to remove its temporary database safely.
        await engine.dispose()


async def database_machine(
    factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
    clock: Clock,
    *,
    number: int = 1,
    enterprise_id: int = 7,
    milliseconds: int = 5000,
    outcome: str = "success",
) -> tuple[GatewayStateMachine, GatewayRequestState, gateway_production.SqlAlchemyGatewayLifecycle]:
    """Seed a dispatch fence and retain the real terminal writers and ORM state mappers."""
    # Admission/routing/reservation are outside CR-07; their already committed state is supplied explicitly.
    request = GatewayRequest(
        id=number,
        request_id=f"timing-{number}",
        enterprise_id=enterprise_id,
        request_payload_hash="a" * 64,
        user_id=1,
        user_primary_department_id=1,
        access_key_id=1,
        accounting_scope="department",
        department_id=1,
        scope_snapshot={},
        client_type="openai_chat",
        requested_model_raw="gpt-5",
        received_at=clock.wall,
        admitted_at=clock.wall,
        requested_collection_id=1,
        collection_alias_id=1,
        normalized_service_tier="default",
        estimate_snapshot={},
        quota_account_id=1,
        routing_policy_id=1,
        routing_policy_version=1,
        routing_candidate_snapshot={},
        status="upstream_running",
    )
    # 为 database_machine 准备 attempt 场景数据
    attempt = ProviderAttempt(
        id=number,
        enterprise_id=enterprise_id,
        request_id=request.request_id,
        attempt_no=1,
        provider_id=1,
        provider_scope_key="system",
        account_id=1,
        account_scope_key="system",
        provider_model_id=1,
        target_pool_id=1, route_target_id="1", collection_version=1,
        account_model_binding_id=1, collection_source_id=1, remote_model_id="remote-model",
        served_collection_id=1,
        valuation_model_id=1,
        outbound_payload_hash="a" * 64,
        upstream_idempotency_key=f"timing-upstream-{number}",
        prepared_at=clock.wall,
        dispatch_started_at=clock.wall,
        heartbeat_at=clock.wall,
        status="dispatching",
        may_have_consumed=True,
    )
    # 将数据库操作限定在 factory(), session.begin() 的生命周期内，由上下文完成退出处理
    async with factory() as session, session.begin():
        # 调用 session.add_all 完成 database_machine 此阶段的边界操作
        session.add_all([request, attempt])
    # Reloaded production projections carry nullable timing exactly as the real lifecycle does.
    request_state = gateway_production.request_state_from_model(request, None)
    # 为 database_machine 准备 attempt_state 场景数据
    attempt_state = gateway_production.attempt_state_from_model(attempt, protocol="openai_chat")
    # 为 database_machine 准备 lifecycle 场景数据
    lifecycle = gateway_production.SqlAlchemyGatewayLifecycle(factory, redis=SimpleNamespace())
    # 为 database_machine 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(lifecycle, "prepare_attempt", AsyncMock(return_value=(attempt_state, False)))
    # 为 database_machine 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(lifecycle, "mark_dispatching", AsyncMock(return_value=attempt_state))
    # Isolate financial/resource side effects while keeping all terminal DB reads, writes and commits real.
    reservation = QuotaReservation(id=1)
    # 为 database_machine 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(lifecycle, "_locked_quota", AsyncMock(return_value=reservation))
    # 为 database_machine 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(lifecycle, "_quota_by_request", AsyncMock(return_value=reservation))
    # 为 database_machine 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(lifecycle, "_release_supply_rows", AsyncMock())
    # 为 database_machine 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(lifecycle, "_release_lease", AsyncMock())
    # 为 database_machine 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(lifecycle, "_handoff_terminal", AsyncMock())
    # 为 database_machine 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        gateway_production, "QuotaLedgerService", lambda _repo: SimpleNamespace(release_reservation=AsyncMock())
    )

    async def accounting(
        request: GatewayRequestState,
        attempt: GatewayAttemptState,
        evidence: DispatchEvidence,
        *,
        final_attempt: bool,
        at: datetime,
    ) -> tuple[GatewayRequestState, GatewayAttemptState, Decimal]:
        """Deliberately delay unrelated monetary settlement after timing has been persisted."""
        # Reusing actual terminal projections verifies the SQL port -> lifecycle conversion too.
        clock.advance(9000)
        # 将 request、attempt、Decimal 交还调用方，作为 accounting 的处理结果
        return request, attempt, Decimal("0")

    # 为 database_machine 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(lifecycle, "account_usage", accounting)
    # 为 database_machine 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(lifecycle, "settle_supply", AsyncMock())
    # 为 database_machine 准备 machine 场景数据
    machine = GatewayStateMachine(lifecycle, TimedUpstream(clock, milliseconds=milliseconds, outcome=outcome))
    # 将 machine、request_state、lifecycle 交还调用方，作为 database_machine 的处理结果
    return machine, request_state, lifecycle


@pytest.mark.asyncio
@pytest.mark.parametrize("outcome", ["success", "rejected", "unknown", "timeout", "cancelled"])
async def test_runtime_timing_reaches_real_terminal_transactions(
    timing_db: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch, clock: Clock, outcome: str
) -> None:
    """Read timing back in a fresh session after each production terminal transaction and replay."""
    # The timer's value must cross the actual production lifecycle and SQL port, not a pre-populated row.
    machine, request, lifecycle = await database_machine(timing_db, monkeypatch, clock, outcome=outcome)
    # 为 runtime_timing_reaches_real_terminal_transactions 准备 operation 场景数据
    operation = machine.dispatch_attempt(
        request, attempt_no=1, outbound_body={}, protocol="openai_chat", final_attempt=True
    )
    # 依据 outcome 区分处理路径，保证 test_runtime_timing_reaches_real_terminal_transactions 只执行适用分支
    if outcome == "cancelled":
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 runtime_timing_reaches_real_terminal_transactions 通过
        with pytest.raises(asyncio.CancelledError):
            # 求值 await operation
            await operation
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 求值 await operation
        await operation
    # 把资源使用限定在 timing_db() 内，退出时交还上下文管理器收尾
    async with timing_db() as session:
        # 为 runtime_timing_reaches_real_terminal_transactions 准备 row 场景数据
        row = (await session.scalars(select(ProviderAttempt))).one()
        # 核对 row.latency_ms 满足 runtime_timing_reaches_real_terminal_transactions 的预期契约
        assert row.latency_ms == 5000
        # 核对 row.terminal_at、BinOp.replace、NOW、timedelta 满足 runtime_timing_reaches_real_terminal_transactions 的预期契约
        assert row.terminal_at == (NOW + timedelta(seconds=5)).replace(tzinfo=None)
        # 为 runtime_timing_reaches_real_terminal_transactions 准备 state 场景数据
        state = gateway_production.attempt_state_from_model(row, protocol="openai_chat")
    # Recovery/replay occurs without a live timer, and must not substitute its own much later time.
    assert state.timing is None and state.latency_ms == 5000
    # 调用 clock.advance 完成 test_runtime_timing_reaches_real_terminal_transactions 此阶段的边界操作
    clock.advance(60_000)
    # 依据 outcome 区分处理路径，保证 test_runtime_timing_reaches_real_terminal_transactions 只执行适用分支
    if outcome == "success":
        # 等待 lifecycle.persist_attempt_evidence 完成 test_runtime_timing_reaches_real_terminal_transactions 此阶段的边界操作
        await lifecycle.persist_attempt_evidence(
            request, replace(state, latency_ms=999_000), _evidence(), at=clock.wall
        )
    # 依据 outcome 区分处理路径，保证 test_runtime_timing_reaches_real_terminal_transactions 只执行适用分支
    elif outcome == "rejected":
        # 等待 lifecycle.finish_without_usage 完成 test_runtime_timing_reaches_real_terminal_transactions 此阶段的边界操作
        await lifecycle.finish_without_usage(
            request, replace(state, latency_ms=999_000), final_attempt=True, at=clock.wall
        )
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 等待 lifecycle.mark_unknown 完成 test_runtime_timing_reaches_real_terminal_transactions 此阶段的边界操作
        await lifecycle.mark_unknown(
            request, replace(state, latency_ms=999_000), deadline_at=clock.wall + timedelta(days=1), at=clock.wall
        )
    # 把资源使用限定在 timing_db() 内，退出时交还上下文管理器收尾
    async with timing_db() as session:
        # 为 runtime_timing_reaches_real_terminal_transactions 准备 after 场景数据
        after = (await session.scalars(select(ProviderAttempt))).one()
        # 核对 after.latency_ms 满足 runtime_timing_reaches_real_terminal_transactions 的预期契约
        assert after.latency_ms == 5000
        # 核对 after.terminal_at、BinOp.replace、NOW、timedelta 满足 runtime_timing_reaches_real_terminal_transactions 的预期契约
        assert after.terminal_at == (NOW + timedelta(seconds=5)).replace(tzinfo=None)


# 此场景隔离 SLA 授权，只验证既有窗口或网关事实计算。
@pytest.mark.usefixtures("licensed_sla_content")
@pytest.mark.asyncio
async def test_persisted_samples_feed_sla_summary_trend_and_exports(
    timing_db: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch, clock: Clock, tmp_path: Path
) -> None:
    """Production terminal rows drive the actual SLA queries and generated CSV/JSON fields."""
    # Three measured samples plus another tenant verify quantiles and enterprise isolation together.
    for number, duration, enterprise in [(1, 100, 7), (2, 200, 7), (3, 5000, 7), (4, 99_000, 8)]:
        # 为 persisted_samples_feed_sla_summary_trend_and_exports 准备 (machine, request, _) 场景数据
        machine, request, _ = await database_machine(
            timing_db, monkeypatch, clock, number=number, enterprise_id=enterprise, milliseconds=duration
        )
        # 等待 machine.dispatch_attempt 完成 test_persisted_samples_feed_sla_summary_trend_and_exports 此阶段的边界操作
        await machine.dispatch_attempt(
            request, attempt_no=1, outbound_body={}, protocol="openai_chat", final_attempt=True
        )
    # Do not mock analytics data loaders: they must query fresh persisted ProviderAttempt records.
    filters = {
        "enterprise_id": 7,
        "start_at": NOW.replace(tzinfo=None),
        "end_at": (NOW + timedelta(hours=1)).replace(tzinfo=None),
    }
    # 为 persisted_samples_feed_sla_summary_trend_and_exports 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "EXPORT_OUTPUT_DIRECTORY", str(tmp_path / "exports"))
    # 把资源使用限定在 timing_db() 内，退出时交还上下文管理器收尾
    async with timing_db() as session:
        # 为 persisted_samples_feed_sla_summary_trend_and_exports 准备 preview 场景数据
        preview = await sla_service.report_preview(session, filters)
        # 逐轮处理 preview，使 test_persisted_samples_feed_sla_summary_trend_and_exports 按声明的范围推进
        for values in [preview["summary"], *preview["trends"]]:
            # 核对 values、p 满足 persisted_samples_feed_sla_summary_trend_and_exports 的预期契约
            assert [values[f"p{p}_latency_ms"] for p in (50, 95, 99)] == [200, 5000, 5000]
        # Verify actual exported contents, not just the in-memory report preview.
        for number, output_format in [(1, "json"), (2, "csv")]:
            # 为 persisted_samples_feed_sla_summary_trend_and_exports 准备 job 场景数据
            job = SlaOperationJob(id=f"timing-{number}", filter_snapshot=filters, output_format=output_format)
            # 等待 sla_service._write_report_job 完成 test_persisted_samples_feed_sla_summary_trend_and_exports 此阶段的边界操作
            await sla_service._write_report_job(session, job)
            # 为 persisted_samples_feed_sla_summary_trend_and_exports 准备 path 场景数据
            path = sla_service.report_path(job)
            # 依据 output_format 区分处理路径，保证 test_persisted_samples_feed_sla_summary_trend_and_exports 只执行适用分支
            if output_format == "json":
                # 为 persisted_samples_feed_sla_summary_trend_and_exports 准备 exported 场景数据
                exported = json.loads(path.read_text(encoding="utf-8"))["summary"]
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 把资源使用限定在 path.open(encoding='utf-8-sig', newline='') 内，退出时交还上下文管理器收尾
                with path.open(encoding="utf-8-sig", newline="") as handle:
                    # 为 persisted_samples_feed_sla_summary_trend_and_exports 准备 exported 场景数据
                    exported = next(csv.DictReader(handle))
            # 核对 int、p、exported 满足 persisted_samples_feed_sla_summary_trend_and_exports 的预期契约
            assert [int(exported[f"p{p}_latency_ms"]) for p in (50, 95, 99)] == [200, 5000, 5000]


@pytest.mark.asyncio
@pytest.mark.parametrize("prepared", [True, False])
async def test_unsent_and_recovered_attempts_keep_missing_duration(
    timing_db: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch, clock: Clock, prepared: bool
) -> None:
    """Neither unsent cancellation nor recovery with no process clock invents a latency sample."""
    # Seed a persisted row whose duration was never observed by this process.
    _, request, lifecycle = await database_machine(timing_db, monkeypatch, clock)
    # 将数据库操作限定在 timing_db(), session.begin() 的生命周期内，由上下文完成退出处理
    async with timing_db() as session, session.begin():
        # 为 unsent_and_recovered_attempts_keep_missing_duration 准备 row 场景数据
        row = (await session.scalars(select(ProviderAttempt))).one()
        # 依据 prepared 区分处理路径，保证 test_unsent_and_recovered_attempts_keep_missing_duration 只执行适用分支
        if prepared:
            # 为 unsent_and_recovered_attempts_keep_missing_duration 准备 (row.status, row.may_have_consumed, row.dispatch…
            row.status, row.may_have_consumed, row.dispatch_started_at = "prepared", False, None
        # 为 unsent_and_recovered_attempts_keep_missing_duration 准备 state 场景数据
        state = gateway_production.attempt_state_from_model(row, protocol="openai_chat")
    # 调用 clock.advance 完成 test_unsent_and_recovered_attempts_keep_missing_duration 此阶段的边界操作
    clock.advance(60_000)
    # 依据 prepared 区分处理路径，保证 test_unsent_and_recovered_attempts_keep_missing_duration 只执行适用分支
    if prepared:
        # 等待 lifecycle.finish_without_usage 完成 test_unsent_and_recovered_attempts_keep_missing_duration 此阶段的边界操作
        await lifecycle.finish_without_usage(request, state, final_attempt=True, at=clock.wall)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 等待 lifecycle.mark_unknown 完成 test_unsent_and_recovered_attempts_keep_missing_duration 此阶段的边界操作
        await lifecycle.mark_unknown(request, state, deadline_at=clock.wall + timedelta(days=1), at=clock.wall)
    # A later caller cannot backfill an old missing sample using its new processing interval.
    if prepared:
        # 等待 lifecycle.finish_without_usage 完成 test_unsent_and_recovered_attempts_keep_missing_duration 此阶段的边界操作
        await lifecycle.finish_without_usage(
            request, replace(state, latency_ms=999_000), final_attempt=True, at=clock.wall + timedelta(hours=1)
        )
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 等待 lifecycle.mark_unknown 完成 test_unsent_and_recovered_attempts_keep_missing_duration 此阶段的边界操作
        await lifecycle.mark_unknown(
            request,
            replace(state, latency_ms=999_000),
            deadline_at=clock.wall + timedelta(days=1),
            at=clock.wall + timedelta(hours=1),
        )
    # 把资源使用限定在 timing_db() 内，退出时交还上下文管理器收尾
    async with timing_db() as session:
        # 为 unsent_and_recovered_attempts_keep_missing_duration 准备 after 场景数据
        after = (await session.scalars(select(ProviderAttempt))).one()
        # 核对 after.latency_ms 满足 unsent_and_recovered_attempts_keep_missing_duration 的预期契约
        assert after.latency_ms is None
        # 核对 after.terminal_at、BinOp.replace、NOW、timedelta 满足 unsent_and_recovered_attempts_keep_missing_duration 的预期契约
        assert after.terminal_at == (NOW + timedelta(minutes=1)).replace(tzinfo=None)


@pytest.mark.asyncio
async def test_timing_and_usage_evidence_roll_back_together(
    timing_db: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch, clock: Clock
) -> None:
    """A failure after SQL flush rolls back timing and usage evidence as one transaction."""
    # Inject failure only after the real SQL writes have executed; reservation/accounting remain isolated.
    machine, request, lifecycle = await database_machine(timing_db, monkeypatch, clock)

    def fail_after_flush(_session: Session, _context: Any) -> None:
        """Reject the transaction after SQL updates but before its commit."""
        # This models a transaction failure rather than merely checking unflushed Python objects.
        raise RuntimeError("timing commit failed")

    # 调用 event.listen 完成 test_timing_and_usage_evidence_roll_back_together 此阶段的边界操作
    event.listen(Session, "after_flush_postexec", fail_after_flush)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 timing_and_usage_evidence_roll_back_together 通过
        with pytest.raises(RuntimeError, match="timing commit failed"):
            # 等待 machine.dispatch_attempt 完成 test_timing_and_usage_evidence_roll_back_together 此阶段的边界操作
            await machine.dispatch_attempt(
                request, attempt_no=1, outbound_body={}, protocol="openai_chat", final_attempt=True
            )
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Remove the global listener before inspecting or retrying this isolated database.
        event.remove(Session, "after_flush_postexec", fail_after_flush)
    # 把资源使用限定在 timing_db() 内，退出时交还上下文管理器收尾
    async with timing_db() as session:
        # 为 timing_and_usage_evidence_roll_back_together 准备 row 场景数据
        row = (await session.scalars(select(ProviderAttempt))).one()
        # 核对 row.status、row.raw_usage_snapshot 满足 timing_and_usage_evidence_roll_back_together 的预期契约
        assert row.status == "dispatching" and row.raw_usage_snapshot is None
        # 核对 row.latency_ms、row.terminal_at 满足 timing_and_usage_evidence_roll_back_together 的预期契约
        assert row.latency_ms is None and row.terminal_at is None
        # 为 timing_and_usage_evidence_roll_back_together 准备 state 场景数据
        state = gateway_production.attempt_state_from_model(row, protocol="openai_chat")
    # Reapplying already captured evidence commits both fields without pretending to redispatch upstream.
    await lifecycle.persist_attempt_evidence(request, replace(state, latency_ms=5000), _evidence(), at=clock.wall)
    # 把资源使用限定在 timing_db() 内，退出时交还上下文管理器收尾
    async with timing_db() as session:
        # 为 timing_and_usage_evidence_roll_back_together 准备 row 场景数据
        row = (await session.scalars(select(ProviderAttempt))).one()
        # 核对 row.status、row.raw_usage_snapshot 满足 timing_and_usage_evidence_roll_back_together 的预期契约
        assert row.status == "succeeded" and row.raw_usage_snapshot is not None
        # 核对 row.latency_ms、row.terminal_at、clock.wall.replace 满足 timing_and_usage_evidence_roll_back_together 的预期契约
        assert row.latency_ms == 5000 and row.terminal_at == clock.wall.replace(tzinfo=None)
