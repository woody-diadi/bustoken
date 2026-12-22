"""覆盖测试模块 test be08 live gateway stream 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_live_gateway_stream 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 asyncio 依赖，使 test_be08_live_gateway_stream 使用标准接口完成其职责
import asyncio

# 装配 SimpleNamespace 依赖，使 test_be08_live_gateway_stream 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock, Mock 依赖，使 test_be08_live_gateway_stream 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 装配 pytest 依赖，使 test_be08_live_gateway_stream 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import gateway_streaming

# 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import GatewayError

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import (
    ConsumptionDisposition,
    DispatchEvidence,
    RequestLifecycleStatus,
    UpstreamDispatchError,
)


# 业务意图：封装测试场景使用的类型 _Session 状态、数据或协议替身。
class _Session:
    """封装测试场景使用的类型 _Session 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 AsyncMock 获取 self.commit，供后续业务分支继续处理。
        self.commit = AsyncMock()
        # 调用 AsyncMock 获取 self.scalar，供后续业务分支继续处理。
        self.scalar = AsyncMock(return_value=SimpleNamespace(enabled=True, output_validation_enabled=True))
        # 调用 Mock 获取 self.add，供后续业务分支继续处理。
        self.add = Mock()
        # 调用 AsyncMock 获取 self.flush，供后续业务分支继续处理。
        self.flush = AsyncMock()

    # 业务意图：为测试场景构造 方法 __aenter__ 所需的输入、状态或替身。
    async def __aenter__(self):
        """为测试场景构造 方法 __aenter__ 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 __aexit__ 所需的输入、状态或替身。
    async def __aexit__(self, *_args):
        """为测试场景构造 方法 __aexit__ 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None


# 业务意图：封装测试场景使用的类型 _Limiter 状态、数据或协议替身。
class _Limiter:
    """封装测试场景使用的类型 _Limiter 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 AsyncMock 获取 self.renew，供后续业务分支继续处理。
        self.renew = AsyncMock()
        # 调用 AsyncMock 获取 self.release，供后续业务分支继续处理。
        self.release = AsyncMock()


# 业务意图：封装测试场景使用的类型 _Upstream 状态、数据或协议替身。
class _Upstream:
    """封装测试场景使用的类型 _Upstream 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, chunks=(), *, gate: asyncio.Event | None = None):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.chunks，供后续业务分支继续处理。
        self.chunks = list(chunks)
        # 准备 self.gate，作为当前流程的中间状态或输出数据。
        self.gate = gate
        # 准备 self.closed，作为当前流程的中间状态或输出数据。
        self.closed = False

    # 业务意图：为测试场景构造 方法 iter_bytes 所需的输入、状态或替身。
    async def iter_bytes(self):
        """为测试场景构造 方法 iter_bytes 所需的输入、状态或替身。"""
        # 根据 self.gate is not None 选择对应业务分支。
        if self.gate is not None:
            # 调用 wait 完成当前阶段的外部交互或状态处理。
            await self.gate.wait()
        # 遍历 self.chunks，逐项执行当前集合的处理逻辑。
        for chunk in self.chunks:
            # 执行当前表达式，保持其副作用和初始化时序。
            yield chunk

    # 业务意图：为测试场景构造 方法 evidence 所需的输入、状态或替身。
    def evidence(self):
        """为测试场景构造 方法 evidence 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return DispatchEvidence(
            payload=None,
            normalization=None,
            first_byte_received=bool(self.chunks),
            disposition=ConsumptionDisposition.POSSIBLY_CONSUMED,
            retryable=False,
        )

    # 业务意图：为测试场景构造 方法 aclose 所需的输入、状态或替身。
    async def aclose(self):
        """为测试场景构造 方法 aclose 所需的输入、状态或替身。"""
        # 准备 self.closed，作为当前流程的中间状态或输出数据。
        self.closed = True


# 业务意图：为测试场景构造 方法 _admission 所需的输入、状态或替身。
def _admission():
    """为测试场景构造 方法 _admission 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(
        authenticated=SimpleNamespace(
            key=SimpleNamespace(enterprise_id=7, id=11),
            user=SimpleNamespace(id=9),
        ),
        outbound_body={"model": "gpt-5"},
        user_limit_lease="lease-1",
    )


# 业务意图：为测试场景构造 方法 _live 所需的输入、状态或替身。
def _live(upstream, machine=None, limiter=None):
    """为测试场景构造 方法 _live 所需的输入、状态或替身。"""
    # 准备 machine，作为当前流程的中间状态或输出数据。
    machine = machine or SimpleNamespace(
        heartbeat=AsyncMock(return_value=SimpleNamespace(timing=None)),
        complete_stream_attempt=AsyncMock(),
        fail_stream_attempt=AsyncMock(),
        disconnect_stream_attempt=AsyncMock(),
    )
    # 准备 limiter，作为当前流程的中间状态或输出数据。
    limiter = limiter or _Limiter()
    # 调用 LiveGatewayStream 获取 stream，供后续业务分支继续处理。
    stream = gateway_streaming.LiveGatewayStream(
        session_factory=lambda: _Session(),
        machine=machine,
        upstream_stream=upstream,
        request=SimpleNamespace(request_id="req-1"),
        attempt=SimpleNamespace(timing=None),
        admission=_admission(),
        protocol="openai_chat",
        limiter=limiter,
        heartbeat_seconds=0.01,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return stream, machine, limiter


# 业务意图：验证 方法 test_live_stream_relays_exact_boundaries_and_settles 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_live_stream_relays_exact_boundaries_and_settles(monkeypatch) -> None:
    """验证 方法 test_live_stream_relays_exact_boundaries_and_settles 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 chunks，作为当前流程的中间状态或输出数据。
    chunks = [b"data: one\n\n", b"data: two\n\n", b"data: [DONE]\n\n"]
    # 调用 _Upstream 获取 upstream，供后续业务分支继续处理。
    upstream = _Upstream(chunks)
    # 调用 _live 获取 (stream, machine, limiter)，供后续业务分支继续处理。
    stream, machine, limiter = _live(upstream)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(gateway_streaming, "stream_output_validation_enabled", AsyncMock(return_value=False))

    # 保证内部不变量成立，避免无效状态继续传播。
    assert [chunk async for chunk in stream.iter_bytes()] == chunks
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    machine.complete_stream_attempt.assert_awaited_once()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    machine.disconnect_stream_attempt.assert_not_awaited()
    # 调用 assert_awaited_once_with 完成当前阶段的外部交互或状态处理。
    limiter.release.assert_awaited_once_with("lease-1")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert upstream.closed is True


# 业务意图：验证 方法 test_live_stream_renews_attempt_and_user_lease_during_stall 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_live_stream_renews_attempt_and_user_lease_during_stall(monkeypatch) -> None:
    """验证 方法 test_live_stream_renews_attempt_and_user_lease_during_stall 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 Event 获取 gate，供后续业务分支继续处理。
    gate = asyncio.Event()
    # 调用 _Upstream 获取 upstream，供后续业务分支继续处理。
    upstream = _Upstream([b"data: [DONE]\n\n"], gate=gate)
    # 调用 _live 获取 (stream, machine, limiter)，供后续业务分支继续处理。
    stream, machine, limiter = _live(upstream)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(gateway_streaming, "stream_output_validation_enabled", AsyncMock(return_value=False))

    # 业务意图：为测试场景构造 方法 release_gate 所需的输入、状态或替身。
    async def release_gate():
        """为测试场景构造 方法 release_gate 所需的输入、状态或替身。"""
        # 调用 sleep 完成当前阶段的外部交互或状态处理。
        await asyncio.sleep(0.025)
        # 调用 set 完成当前阶段的外部交互或状态处理。
        gate.set()

    # 调用 create_task 获取 release_task，供后续业务分支继续处理。
    release_task = asyncio.create_task(release_gate())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [chunk async for chunk in stream.iter_bytes()] == [b"data: [DONE]\n\n"]
    # 调用 release_task 完成当前阶段的外部交互或状态处理。
    await release_task
    # 保证内部不变量成立，避免无效状态继续传播。
    assert machine.heartbeat.await_count >= 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert limiter.renew.await_count >= 1


# 业务意图：验证 方法 test_live_stream_disconnect_retains_liability_and_releases 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_live_stream_disconnect_retains_liability_and_releases(monkeypatch) -> None:
    """验证 方法 test_live_stream_disconnect_retains_liability_and_releases 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 Event 获取 gate，供后续业务分支继续处理。
    gate = asyncio.Event()
    # 调用 _Upstream 获取 upstream，供后续业务分支继续处理。
    upstream = _Upstream([b"never"], gate=gate)
    # 调用 _live 获取 (stream, machine, limiter)，供后续业务分支继续处理。
    stream, machine, limiter = _live(upstream)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(gateway_streaming, "stream_output_validation_enabled", AsyncMock(return_value=False))

    # 业务意图：为测试场景构造 方法 consume 所需的输入、状态或替身。
    async def consume():
        """为测试场景构造 方法 consume 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [chunk async for chunk in stream.iter_bytes()]

    # 调用 create_task 获取 task，供后续业务分支继续处理。
    task = asyncio.create_task(consume())
    # 调用 sleep 完成当前阶段的外部交互或状态处理。
    await asyncio.sleep(0.02)
    # 调用 cancel 完成当前阶段的外部交互或状态处理。
    task.cancel()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(asyncio.CancelledError):
        # 调用 task 完成当前阶段的外部交互或状态处理。
        await task
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    machine.disconnect_stream_attempt.assert_awaited_once()
    # 调用 assert_awaited_once_with 完成当前阶段的外部交互或状态处理。
    limiter.release.assert_awaited_once_with("lease-1")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert upstream.closed is True


# 业务意图：验证 方法 test_validated_stream_settles_usage_before_policy_error 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_validated_stream_settles_usage_before_policy_error(monkeypatch) -> None:
    """验证 方法 test_validated_stream_settles_usage_before_policy_error 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _Upstream 获取 upstream，供后续业务分支继续处理。
    upstream = _Upstream([b"data: unsafe\n\n", b"data: [DONE]\n\n"])
    # 调用 _live 获取 (stream, machine, _limiter)，供后续业务分支继续处理。
    stream, machine, _limiter = _live(upstream)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(gateway_streaming, "stream_output_validation_enabled", AsyncMock(return_value=True))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        gateway_streaming,
        "validate_content",
        AsyncMock(side_effect=gateway_streaming.ContentSafetyRejectedError("blocked_output")),
    )

    # 准备 chunks，作为当前流程的中间状态或输出数据。
    chunks = [chunk async for chunk in stream.iter_bytes()]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert chunks[0].endswith(b"data: [DONE]\n\n")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert b"blocked_output" in chunks[0]
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    machine.complete_stream_attempt.assert_awaited_once()


# 业务意图：验证 方法 test_validated_stream_accepts_exact_chunks_and_rejects_oversize 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_validated_stream_accepts_exact_chunks_and_rejects_oversize(monkeypatch) -> None:
    """验证 方法 test_validated_stream_accepts_exact_chunks_and_rejects_oversize 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 chunks，作为当前流程的中间状态或输出数据。
    chunks = [b"data: safe\n\n", b"data: [DONE]\n\n"]
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(gateway_streaming, "stream_output_validation_enabled", AsyncMock(return_value=True))
    # 调用 AsyncMock 获取 validate，供后续业务分支继续处理。
    validate = AsyncMock(return_value="safe")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(gateway_streaming, "validate_content", validate)
    # 调用 _live 获取 (stream, machine, _limiter)，供后续业务分支继续处理。
    stream, machine, _limiter = _live(_Upstream(chunks))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [chunk async for chunk in stream.iter_bytes()] == chunks
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    validate.assert_awaited_once()
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    machine.complete_stream_attempt.assert_awaited_once()

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(gateway_streaming.settings, "CONTENT_SAFETY_STREAM_MAX_BYTES", 1)
    # 调用 reset_mock 完成当前阶段的外部交互或状态处理。
    validate.reset_mock()
    # 调用 _live 获取 (stream, machine, _limiter)，供后续业务分支继续处理。
    stream, machine, _limiter = _live(_Upstream(chunks))
    # 准备 output，作为当前流程的中间状态或输出数据。
    output = [chunk async for chunk in stream.iter_bytes()]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert b"content_stream_too_large" in output[0]
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    validate.assert_not_awaited()
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    machine.complete_stream_attempt.assert_awaited_once()


# 业务意图：验证 方法 test_live_stream_classifies_transport_failure_without_disconnect 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_live_stream_classifies_transport_failure_without_disconnect(monkeypatch) -> None:
    """验证 方法 test_live_stream_classifies_transport_failure_without_disconnect 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 UpstreamDispatchError 获取 error，供后续业务分支继续处理。
    error = UpstreamDispatchError(
        "upstream_response_lost",
        disposition=ConsumptionDisposition.POSSIBLY_CONSUMED,
        retryable=False,
    )

    # 业务意图：封装测试场景使用的类型 FailedUpstream 状态、数据或协议替身。
    class FailedUpstream(_Upstream):
        """封装测试场景使用的类型 FailedUpstream 状态、数据或协议替身。"""

        # 业务意图：为测试场景构造 方法 iter_bytes 所需的输入、状态或替身。
        async def iter_bytes(self):
            """为测试场景构造 方法 iter_bytes 所需的输入、状态或替身。"""
            # 根据 False 选择对应业务分支。
            if False:
                # 执行当前表达式，保持其副作用和初始化时序。
                yield b""
            # 显式终止当前流程并向上层传递可识别的错误。
            raise error

    # 调用 _live 获取 (stream, machine, limiter)，供后续业务分支继续处理。
    stream, machine, limiter = _live(FailedUpstream())
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(gateway_streaming, "stream_output_validation_enabled", AsyncMock(return_value=False))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(UpstreamDispatchError, match="response_lost"):
        # 准备 _，作为当前流程的中间状态或输出数据。
        _ = [chunk async for chunk in stream.iter_bytes()]
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    machine.fail_stream_attempt.assert_awaited_once()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    machine.disconnect_stream_attempt.assert_not_awaited()
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    limiter.release.assert_awaited_once()


# 业务意图：验证 方法 test_production_stream_adapter_admits_fences_and_transfers_lease 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_production_stream_adapter_admits_fences_and_transfers_lease() -> None:
    """验证 方法 test_production_stream_adapter_admits_fences_and_transfers_lease 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _admission 获取 admission_result，供后续业务分支继续处理。
    admission_result = _admission()
    # 准备 admission_result.replay_request，作为当前流程的中间状态或输出数据。
    admission_result.replay_request = None
    # 调用 SimpleNamespace 获取 admission_result.command，供后续业务分支继续处理。
    admission_result.command = SimpleNamespace()
    # 调用 SimpleNamespace 获取 request_state，供后续业务分支继续处理。
    request_state = SimpleNamespace(
        request_id="req-stream-1",
        status=RequestLifecycleStatus.RESERVED,
        admission_context=SimpleNamespace(
            max_billable_attempts=1, routing_candidate_snapshot={"candidates": [{"provider_account_id": 1}]}
        ),
        billable_attempt_count=0,
    )
    # 调用 SimpleNamespace 获取 attempt，供后续业务分支继续处理。
    attempt = SimpleNamespace(timing=None)
    # 调用 SimpleNamespace 获取 command，供后续业务分支继续处理。
    command = SimpleNamespace()
    # 调用 _Upstream 获取 upstream，供后续业务分支继续处理。
    upstream = _Upstream([b"data: [DONE]\n\n"])
    # 调用 SimpleNamespace 获取 machine，供后续业务分支继续处理。
    machine = SimpleNamespace(
        admit=AsyncMock(return_value=(request_state, False)),
        prepare_stream_attempt=AsyncMock(return_value=(attempt, command, False)),
        open_upstream_stream=AsyncMock(return_value=upstream),
    )
    # 调用 _Limiter 获取 limiter，供后续业务分支继续处理。
    limiter = _Limiter()
    # 调用 ProductionGatewayStreamAdapter 获取 adapter，供后续业务分支继续处理。
    adapter = gateway_streaming.ProductionGatewayStreamAdapter(
        session_factory=lambda: _Session(),
        admission=AsyncMock(return_value=admission_result),
        machine=machine,
        user_request_limiter=limiter,
    )
    # 调用 adapter 获取 stream，供后续业务分支继续处理。
    stream = await adapter(
        raw_key="key",
        body={"model": "gpt-5"},
        protocol="openai_chat",
        idempotency_key="idem",
        client_ip="127.0.0.1",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert isinstance(stream, gateway_streaming.LiveGatewayStream)
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    machine.admit.assert_awaited_once()
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    machine.prepare_stream_attempt.assert_awaited_once()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    limiter.release.assert_not_awaited()
    # 已取得流所有权，测试结束前也要停止适配器移交的心跳。
    await stream.release()


# 业务意图：验证 方法 test_production_stream_adapter_rejects_replay_and_closing_cycle 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_production_stream_adapter_rejects_replay_and_closing_cycle() -> None:
    """验证 方法 test_production_stream_adapter_rejects_replay_and_closing_cycle 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _Limiter 获取 limiter，供后续业务分支继续处理。
    limiter = _Limiter()
    # 调用 _admission 获取 replay，供后续业务分支继续处理。
    replay = _admission()
    # 调用 SimpleNamespace 获取 replay.replay_request，供后续业务分支继续处理。
    replay.replay_request = SimpleNamespace(
        request_id="req-stream-1", status=RequestLifecycleStatus.RESERVED, failure_code=None
    )
    # 准备 replay.command，作为当前流程的中间状态或输出数据。
    replay.command = None
    # 调用 ProductionGatewayStreamAdapter 获取 adapter，供后续业务分支继续处理。
    adapter = gateway_streaming.ProductionGatewayStreamAdapter(
        session_factory=lambda: _Session(),
        admission=AsyncMock(return_value=replay),
        machine=SimpleNamespace(),
        user_request_limiter=limiter,
    )
    # 调用 dict 获取 kwargs，供后续业务分支继续处理。
    kwargs = dict(
        raw_key="key",
        body={"model": "gpt-5"},
        protocol="openai_chat",
        idempotency_key="idem",
        client_ip="127.0.0.1",
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayError, match="in_progress"):
        # 调用 adapter 完成当前阶段的外部交互或状态处理。
        await adapter(**kwargs)
    # 调用 assert_awaited_once_with 完成当前阶段的外部交互或状态处理。
    limiter.release.assert_awaited_once_with("lease-1")

    # 调用 _admission 获取 closing，供后续业务分支继续处理。
    closing = _admission()
    # 准备 closing.replay_request，作为当前流程的中间状态或输出数据。
    closing.replay_request = None
    # 调用 SimpleNamespace 获取 closing.command，供后续业务分支继续处理。
    closing.command = SimpleNamespace()
    # 调用 SimpleNamespace 获取 machine，供后续业务分支继续处理。
    machine = SimpleNamespace(
        admit=AsyncMock(
            return_value=(
                SimpleNamespace(request_id="req-stream-1", status=RequestLifecycleStatus.WAITING_QUOTA_CYCLE),
                False,
            )
        )
    )
    # 调用 ProductionGatewayStreamAdapter 获取 adapter，供后续业务分支继续处理。
    adapter = gateway_streaming.ProductionGatewayStreamAdapter(
        session_factory=lambda: _Session(),
        admission=AsyncMock(return_value=closing),
        machine=machine,
        user_request_limiter=_Limiter(),
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayError, match="quota_cycle_closing"):
        # 调用 adapter 完成当前阶段的外部交互或状态处理。
        await adapter(**kwargs)


# 业务意图：验证 方法 test_production_stream_adapter_retries_confirmed_preconnect_failure 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_production_stream_adapter_retries_confirmed_preconnect_failure() -> None:
    """验证 方法 test_production_stream_adapter_retries_confirmed_preconnect_failure 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _admission 获取 admission，供后续业务分支继续处理。
    admission = _admission()
    # 准备 admission.replay_request，作为当前流程的中间状态或输出数据。
    admission.replay_request = None
    # 调用 SimpleNamespace 获取 admission.command，供后续业务分支继续处理。
    admission.command = SimpleNamespace()
    # 调用 SimpleNamespace 获取 request_state，供后续业务分支继续处理。
    request_state = SimpleNamespace(
        request_id="req-stream-1",
        status=RequestLifecycleStatus.RESERVED,
        admission_context=SimpleNamespace(
            max_billable_attempts=2,
            routing_candidate_snapshot={"candidates": [{"provider_account_id": 1}, {"provider_account_id": 2}]},
        ),
        billable_attempt_count=0,
    )
    # 准备 attempts，作为当前流程的中间状态或输出数据。
    attempts = [SimpleNamespace(timing=None), SimpleNamespace(timing=None)]
    # 准备 commands，作为当前流程的中间状态或输出数据。
    commands = [SimpleNamespace(), SimpleNamespace()]
    # 调用 _Upstream 获取 upstream，供后续业务分支继续处理。
    upstream = _Upstream([b"data: [DONE]\n\n"])
    # 调用 UpstreamDispatchError 获取 preconnect，供后续业务分支继续处理。
    preconnect = UpstreamDispatchError(
        "upstream_connect_failed",
        disposition=ConsumptionDisposition.CONFIRMED_NO_USAGE,
        retryable=True,
    )
    # 调用 SimpleNamespace 获取 machine，供后续业务分支继续处理。
    machine = SimpleNamespace(
        admit=AsyncMock(return_value=(request_state, False)),
        prepare_stream_attempt=AsyncMock(
            side_effect=[
                (attempts[0], commands[0], False),
                (attempts[1], commands[1], False),
            ]
        ),
        open_upstream_stream=AsyncMock(side_effect=[preconnect, upstream]),
        # The real lifecycle releases this attempt and returns ADMITTED for a safe retry.
        fail_stream_attempt=AsyncMock(
            return_value=SimpleNamespace(
                request=SimpleNamespace(**{**vars(request_state), "status": RequestLifecycleStatus.ADMITTED})
            )
        ),
    )
    # 调用 ProductionGatewayStreamAdapter 获取 adapter，供后续业务分支继续处理。
    adapter = gateway_streaming.ProductionGatewayStreamAdapter(
        session_factory=lambda: _Session(),
        admission=AsyncMock(return_value=admission),
        machine=machine,
        user_request_limiter=_Limiter(),
    )
    # 调用 adapter 获取 stream，供后续业务分支继续处理。
    stream = await adapter(
        raw_key="key",
        body={"model": "gpt-5"},
        protocol="openai_chat",
        idempotency_key="idem",
        client_ip="127.0.0.1",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert isinstance(stream, gateway_streaming.LiveGatewayStream)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert machine.open_upstream_stream.await_count == 2
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    machine.fail_stream_attempt.assert_awaited_once()
    # 重试后的流在此结束使用，显式收回心跳。
    await stream.release()
