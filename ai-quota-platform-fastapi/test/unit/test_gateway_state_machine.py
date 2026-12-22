"""BE-05 gateway network-boundary, retry, outbox, and recovery contracts."""

# 模块说明：实现 test_gateway_state_machine 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 test_gateway_state_machine 使用标准接口完成其职责
import asyncio

# 装配 UTC, datetime, timedelta 依赖，使 test_gateway_state_machine 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_gateway_state_machine 使用标准接口完成其职责
from decimal import Decimal

# 装配 Path 依赖，使 test_gateway_state_machine 使用标准接口完成其职责
from pathlib import Path

# 装配 pytest 依赖，使 test_gateway_state_machine 使用标准接口完成其职责
import pytest

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import (
    ModelCollectionIdentity,
    CollectionAliasIdentity,
    NormalizedQuantitySnapshot,
)

# 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import GatewayOrchestrator
from app.domains.accounting.gateway_admission import GatewayAdmissionResult

# 复用真实实现 app.domains.accounting.gateway_fakes，避免在本模块复制其规则
from app.domains.accounting.gateway_fakes import (
    FakeGatewayLifecycle,
    FakeOutboxDelivery,
    FakeUpstream,
)

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import (
    AdmissionCommand,
    AtLeastOnceOutboxDispatcher,
    AttemptLifecycleStatus,
    DispatchEvidence,
    # 状态机接收准入模型/用量契约，金额在路线确定后冻结。
    GatewayAdmissionPricing,
    GatewayRecoveryWorker,
    GatewayStateError,
    GatewayStateMachine,
    OutboxEnvelope,
    PrepareAttemptCommand,
    RecoveryDisposition,
    RecoveryEvidence,
    RequestIdentity,
    RequestLifecycleStatus,
    request_payload_hash,
)

# 复用真实实现 app.domains.accounting.gateway_sql，避免在本模块复制其规则
from app.domains.accounting.gateway_sql import SqlAlchemyProviderAttemptPort

# 复用真实实现 app.domains.accounting.normalization，避免在本模块复制其规则
from app.domains.accounting.normalization import normalize_provider_usage

# 复用真实实现 app.domains.supply.scheduler_runtime.attempts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.attempts import (
    AttemptStartCommand,
    SupplyAttemptBinding,
)


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 8, 6, 0, tzinfo=UTC)
# 准备 HASH_A，作为当前流程的中间状态或输出数据。
HASH_A = "a" * 64
# 准备 HASH_B，作为当前流程的中间状态或输出数据。
HASH_B = "b" * 64
# 准备 HASH_C，作为当前流程的中间状态或输出数据。
HASH_C = "c" * 64


# 业务意图：为测试场景构造 方法 _valuation 所需的输入、状态或替身。
def _valuation(*, estimated_input: int = 100) -> GatewayAdmissionPricing:
    """Admission carries model identity and quantities; routing freezes actual prices."""
    # The state-machine fixture exercises lifecycle semantics independently of the pricing service.
    model = ModelCollectionIdentity(101, "gpt-5", "gpt-5")
    # 为 _valuation 准备 alias 场景数据
    alias = CollectionAliasIdentity(401, "gpt-5", "gpt-5", None, "alias-v1", model)
    # 保持模型、档位和时间一致，避免生命周期单元测试隐式提供第二套价格来源。
    return GatewayAdmissionPricing("gpt-5", alias, "default", NormalizedQuantitySnapshot(estimated_input, 100), NOW)


# 业务意图：为测试场景构造 方法 _admission 所需的输入、状态或替身。
def _admission(
    *,
    key: str | None = "idem-1",
    body: dict | None = None,
) -> AdmissionCommand:
    """为测试场景构造 方法 _admission 所需的输入、状态或替身。"""
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = body or {"model": "gpt-5", "messages": [{"role": "user", "content": "hi"}]}
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return AdmissionCommand(
        RequestIdentity(1, 11, "openai_chat", key, request_payload_hash(payload)),
        "gpt-5",
        "openai_chat",
        False,
        _valuation(),
        NOW,
        {"body_fields": sorted(payload)},
    )


# 业务意图：为测试场景构造 方法 _usage 所需的输入、状态或替身。
def _admitted(command: AdmissionCommand, body: dict) -> GatewayAdmissionResult:
    """Supply the same authenticated result that the HTTP adapter hands to the orchestrator."""
    from types import SimpleNamespace

    return GatewayAdmissionResult(
        command=command,
        outbound_body=body,
        authenticated=SimpleNamespace(
            key=SimpleNamespace(enterprise_id=command.identity.enterprise_id, id=command.identity.access_key_id),
            user=SimpleNamespace(id=9),
        ),
        user_limit_lease=None,
    )


def _usage(input_tokens: int, output_tokens: int = 50):
    """为测试场景构造 方法 _usage 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return normalize_provider_usage(
        {
            "id": f"up-{input_tokens}-{output_tokens}",
            "model": "gpt-5-provider",
            "usage": {
                "prompt_tokens": input_tokens,
                "completion_tokens": output_tokens,
                "total_tokens": input_tokens + output_tokens,
            },
        },
        "openai_chat",
    )


# 业务意图：为测试场景构造 方法 _evidence 所需的输入、状态或替身。
def _evidence(input_tokens: int = 100, output_tokens: int = 50) -> DispatchEvidence:
    """为测试场景构造 方法 _evidence 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return DispatchEvidence(
        payload={"id": f"response-{input_tokens}"},
        normalization=_usage(input_tokens, output_tokens),
        first_byte_received=True,
        status_code=200,
        upstream_request_id=f"up-{input_tokens}",
    )


# 业务意图：验证 方法 test_client_idempotency_replays_same_payload_and_rejects_different_payload 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_client_idempotency_replays_same_payload_and_rejects_different_payload() -> None:
    """验证 方法 test_client_idempotency_replays_same_payload_and_rejects_different_payload 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeGatewayLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = FakeGatewayLifecycle()
    # 调用 GatewayStateMachine 获取 machine，供后续业务分支继续处理。
    machine = GatewayStateMachine(lifecycle, FakeUpstream())
    # 调用 admit 获取 (first, replayed)，供后续业务分支继续处理。
    first, replayed = await machine.admit(_admission())
    # 调用 admit 获取 (same, replayed_same)，供后续业务分支继续处理。
    same, replayed_same = await machine.admit(_admission())

    # 保证内部不变量成立，避免无效状态继续传播。
    assert same.request_id == first.request_id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not replayed and replayed_same
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="idempotency_payload_conflict"):
        # 调用 admit 完成当前阶段的外部交互或状态处理。
        await machine.admit(_admission(body={"model": "gpt-5", "messages": []}))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(lifecycle.requests) == 1


# 业务意图：验证 方法 test_proxy_orchestrator_replay_returns_saved_response_without_second_upstream_call 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_proxy_orchestrator_replay_returns_saved_response_without_second_upstream_call() -> None:
    """验证 方法 test_proxy_orchestrator_replay_returns_saved_response_without_second_upstream_call 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeGatewayLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = FakeGatewayLifecycle()
    # 调用 FakeUpstream 获取 upstream，供后续业务分支继续处理。
    upstream = FakeUpstream()
    # 调用 _evidence 获取 upstream.dispatch_result，供后续业务分支继续处理。
    upstream.dispatch_result = _evidence()
    # 调用 GatewayStateMachine 获取 machine，供后续业务分支继续处理。
    machine = GatewayStateMachine(lifecycle, upstream)

    # 业务意图：为测试场景构造 方法 admission_adapter 所需的输入、状态或替身。
    async def admission_adapter(**_kwargs):
        """为测试场景构造 方法 admission_adapter 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _admitted(_admission(), _kwargs["body"])

    # 调用 GatewayOrchestrator 获取 gateway，供后续业务分支继续处理。
    gateway = GatewayOrchestrator(
        {
            "gateway_admission": admission_adapter,
            "gateway_state_machine": machine,
        }
    )
    # 调用 handle_non_stream 获取 first，供后续业务分支继续处理。
    first = await gateway.handle_non_stream(
        raw_key="opaque",
        body={"model": "gpt-5"},
        protocol="openai_chat",
        idempotency_key="idem-1",
        client_ip="127.0.0.1",
    )
    # 调用 handle_non_stream 获取 replay，供后续业务分支继续处理。
    replay = await gateway.handle_non_stream(
        raw_key="opaque",
        body={"model": "gpt-5"},
        protocol="openai_chat",
        idempotency_key="idem-1",
        client_ip="127.0.0.1",
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert replay.data == first.data
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(upstream.dispatch_calls) == 1


# 业务意图：验证 方法 test_attempt_commits_fixed_lock_order_and_dispatch_fence_before_network 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_attempt_commits_fixed_lock_order_and_dispatch_fence_before_network() -> None:
    """验证 方法 test_attempt_commits_fixed_lock_order_and_dispatch_fence_before_network 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeGatewayLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = FakeGatewayLifecycle()
    # 调用 FakeUpstream 获取 upstream，供后续业务分支继续处理。
    upstream = FakeUpstream()
    # 调用 _evidence 获取 upstream.dispatch_result，供后续业务分支继续处理。
    upstream.dispatch_result = _evidence()
    # 调用 GatewayStateMachine 获取 machine，供后续业务分支继续处理。
    machine = GatewayStateMachine(lifecycle, upstream)
    # 调用 admit 获取 (request, _)，供后续业务分支继续处理。
    request, _ = await machine.admit(_admission())

    # 调用 dispatch_attempt 获取 result，供后续业务分支继续处理。
    result = await machine.dispatch_attempt(
        request,
        attempt_no=1,
        outbound_body={"model": "gpt-5"},
        protocol="openai_chat",
        final_attempt=True,
        now=NOW,
    )

    # 准备 lock_events，作为当前流程的中间状态或输出数据。
    lock_events = [event.split(":")[1] for event in lifecycle.events if event.startswith("lock:")]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert tuple(lock_events) == lifecycle.LOCK_ORDER
    # 保证内部不变量成立，避免无效状态继续传播。
    assert lifecycle.events.index("dispatching:req-00000001:1") < lifecycle.events.index("usage_fact:req-00000001:1")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.request.status is RequestLifecycleStatus.ACCOUNTED
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.attempt.may_have_consumed
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(upstream.dispatch_calls) == 1


# 业务意图：验证 方法 test_retry_must_obtain_increment_before_next_upstream_call 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_retry_must_obtain_increment_before_next_upstream_call() -> None:
    """验证 方法 test_retry_must_obtain_increment_before_next_upstream_call 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeGatewayLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = FakeGatewayLifecycle()
    # 准备 lifecycle.retry_authorization_limit，作为当前流程的中间状态或输出数据。
    lifecycle.retry_authorization_limit = 1
    # 调用 FakeUpstream 获取 upstream，供后续业务分支继续处理。
    upstream = FakeUpstream()
    # 调用 _evidence 获取 upstream.dispatch_result，供后续业务分支继续处理。
    upstream.dispatch_result = _evidence()
    # 调用 GatewayStateMachine 获取 machine，供后续业务分支继续处理。
    machine = GatewayStateMachine(lifecycle, upstream)
    # 调用 admit 获取 (request, _)，供后续业务分支继续处理。
    request, _ = await machine.admit(_admission())
    # 调用 dispatch_attempt 获取 first，供后续业务分支继续处理。
    first = await machine.dispatch_attempt(
        request,
        attempt_no=1,
        outbound_body={"model": "gpt-5"},
        protocol="openai_chat",
        final_attempt=False,
        now=NOW,
    )

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="quota_retry_insufficient"):
        # 调用 dispatch_attempt 完成当前阶段的外部交互或状态处理。
        await machine.dispatch_attempt(
            first.request,
            attempt_no=2,
            outbound_body={"model": "gpt-5"},
            protocol="openai_chat",
            final_attempt=True,
            now=NOW + timedelta(seconds=1),
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(upstream.dispatch_calls) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (first.request.request_id, 2) not in lifecycle.attempts


# 业务意图：验证 方法 test_concurrent_prepared_replay_never_obtains_a_second_network_send_right 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_concurrent_prepared_replay_never_obtains_a_second_network_send_right() -> None:
    """验证 方法 test_concurrent_prepared_replay_never_obtains_a_second_network_send_right 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeGatewayLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = FakeGatewayLifecycle()
    # 调用 FakeUpstream 获取 upstream，供后续业务分支继续处理。
    upstream = FakeUpstream()
    # 调用 _evidence 获取 upstream.dispatch_result，供后续业务分支继续处理。
    upstream.dispatch_result = _evidence()
    # 调用 GatewayStateMachine 获取 machine，供后续业务分支继续处理。
    machine = GatewayStateMachine(lifecycle, upstream)
    # 调用 admit 获取 (request, _)，供后续业务分支继续处理。
    request, _ = await machine.admit(_admission())
    # 调用 prepare_attempt 获取 (prepared, _)，供后续业务分支继续处理。
    prepared, _ = await lifecycle.prepare_attempt(PrepareAttemptCommand(request, 1, {"model": "gpt-5"}, NOW))

    # 调用 dispatch_attempt 获取 replay，供后续业务分支继续处理。
    replay = await machine.dispatch_attempt(
        request,
        attempt_no=1,
        outbound_body={"model": "gpt-5"},
        protocol="openai_chat",
        final_attempt=True,
        now=NOW,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert replay.replayed
    # 保证内部不变量成立，避免无效状态继续传播。
    assert upstream.dispatch_calls == []
    # 保证内部不变量成立，避免无效状态继续传播。
    assert replay.attempt.status is AttemptLifecycleStatus.PREPARED
    # 保证内部不变量成立，避免无效状态继续传播。
    assert replay.attempt.quota_reservation_id == prepared.quota_reservation_id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert lifecycle.next_reservation == 2


# 业务意图：验证 方法 test_accounting_failure_rolls_back_usage_quota_and_outbox_as_one_unit 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_accounting_failure_rolls_back_usage_quota_and_outbox_as_one_unit() -> None:
    """验证 方法 test_accounting_failure_rolls_back_usage_quota_and_outbox_as_one_unit 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeGatewayLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = FakeGatewayLifecycle()
    # 准备 lifecycle.fail_at，作为当前流程的中间状态或输出数据。
    lifecycle.fail_at = "outbox"
    # 调用 FakeUpstream 获取 upstream，供后续业务分支继续处理。
    upstream = FakeUpstream()
    # 调用 _evidence 获取 upstream.dispatch_result，供后续业务分支继续处理。
    upstream.dispatch_result = _evidence()
    # 调用 GatewayStateMachine 获取 machine，供后续业务分支继续处理。
    machine = GatewayStateMachine(lifecycle, upstream)
    # 调用 admit 获取 (request, _)，供后续业务分支继续处理。
    request, _ = await machine.admit(_admission())

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="injected_outbox"):
        # 调用 dispatch_attempt 完成当前阶段的外部交互或状态处理。
        await machine.dispatch_attempt(
            request,
            attempt_no=1,
            outbound_body={"model": "gpt-5"},
            protocol="openai_chat",
            final_attempt=True,
            now=NOW,
        )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert lifecycle.usage_amounts == {}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert lifecycle.outbox == {}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert lifecycle.requests[request.request_id].accumulated_quota_eq == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert lifecycle.requests[request.request_id].status is RequestLifecycleStatus.ACCOUNTING_PENDING
    # 保证内部不变量成立，避免无效状态继续传播。
    assert lifecycle.attempts[(request.request_id, 1)].status is AttemptLifecycleStatus.SUCCEEDED
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (request.request_id, 1) in lifecycle.evidence

    # 准备 lifecycle.fail_at，作为当前流程的中间状态或输出数据。
    lifecycle.fail_at = None
    # 调用 run_once 获取 counts，供后续业务分支继续处理。
    counts = await GatewayRecoveryWorker(lifecycle, upstream).run_once(
        stale_before=NOW + timedelta(seconds=1),
        now=NOW + timedelta(seconds=2),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert counts["accounted"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert lifecycle.requests[request.request_id].status is RequestLifecycleStatus.ACCOUNTED
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(lifecycle.outbox) == 1


# 业务意图：验证 方法 test_network_failure_becomes_unknown_and_retains_all_liability_except_lease 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize("unknown_seconds", [86400, 95])
async def test_network_failure_becomes_unknown_and_retains_all_liability_except_lease(
    monkeypatch: pytest.MonkeyPatch, unknown_seconds: int
) -> None:
    """验证 方法 test_network_failure_becomes_unknown_and_retains_all_liability_except_lease 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeGatewayLifecycle 获取 lifecycle，供后续业务分支继续处理。
    monkeypatch.setattr(settings, "GATEWAY_UNKNOWN_USAGE_TTL_SECONDS", unknown_seconds)
    # 为 network_failure_becomes_unknown_and_retains_all_liability_except_lease 准备 lifecycle 场景数据
    lifecycle = FakeGatewayLifecycle()
    # 调用 FakeUpstream 获取 upstream，供后续业务分支继续处理。
    upstream = FakeUpstream()
    # 调用 ConnectionResetError 获取 upstream.dispatch_result，供后续业务分支继续处理。
    upstream.dispatch_result = ConnectionResetError("lost after send")
    # 调用 GatewayStateMachine 获取 machine，供后续业务分支继续处理。
    machine = GatewayStateMachine(lifecycle, upstream)
    # 调用 admit 获取 (request, _)，供后续业务分支继续处理。
    request, _ = await machine.admit(_admission())
    # 调用 dispatch_attempt 获取 result，供后续业务分支继续处理。
    result = await machine.dispatch_attempt(
        request,
        attempt_no=1,
        outbound_body={"model": "gpt-5"},
        protocol="openai_chat",
        final_attempt=True,
        now=NOW,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.request.status is RequestLifecycleStatus.UNKNOWN_USAGE
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.attempt.status is AttemptLifecycleStatus.UNKNOWN_USAGE
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.attempt.reconciliation_required
    # 未知用量保留期限随配置生成，已派发请求仍不得直接释放额度。
    assert result.attempt.unknown_usage_deadline_at == NOW + timedelta(seconds=unknown_seconds)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "release:lease:req-00000001:1" in lifecycle.events
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "retain:liability:req-00000001:1" in lifecycle.events
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not any(event.startswith("release:quota") for event in lifecycle.events)


# 业务意图：验证 方法 test_prepared_crash_is_cancelled_without_network_or_usage 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_prepared_crash_is_cancelled_without_network_or_usage() -> None:
    """验证 方法 test_prepared_crash_is_cancelled_without_network_or_usage 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeGatewayLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = FakeGatewayLifecycle()
    # 调用 FakeUpstream 获取 upstream，供后续业务分支继续处理。
    upstream = FakeUpstream()
    # 调用 GatewayStateMachine 获取 machine，供后续业务分支继续处理。
    machine = GatewayStateMachine(lifecycle, upstream)
    # 调用 admit 获取 (request, _)，供后续业务分支继续处理。
    request, _ = await machine.admit(_admission())
    # 调用 prepare_attempt 获取 (_attempt, _)，供后续业务分支继续处理。
    _attempt, _ = await lifecycle.prepare_attempt(PrepareAttemptCommand(request, 1, {"model": "gpt-5"}, NOW))
    # 调用 GatewayRecoveryWorker 获取 worker，供后续业务分支继续处理。
    worker = GatewayRecoveryWorker(lifecycle, upstream)

    # 调用 run_once 获取 counts，供后续业务分支继续处理。
    counts = await worker.run_once(
        stale_before=NOW + timedelta(seconds=1),
        now=NOW + timedelta(seconds=2),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert counts["prepared_cancelled"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert lifecycle.attempts[(request.request_id, 1)].status is AttemptLifecycleStatus.CANCELLED
    # 保证内部不变量成立，避免无效状态继续传播。
    assert upstream.dispatch_calls == []
    # 保证内部不变量成立，避免无效状态继续传播。
    assert lifecycle.usage_amounts == {}


# 业务意图：验证 方法 test_dispatching_crash_without_upstream_evidence_is_never_blindly_retried 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize("unknown_seconds", [86400, 95])
async def test_dispatching_crash_without_upstream_evidence_is_never_blindly_retried(
    monkeypatch: pytest.MonkeyPatch, unknown_seconds: int
) -> None:
    """验证 方法 test_dispatching_crash_without_upstream_evidence_is_never_blindly_retried 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeGatewayLifecycle 获取 lifecycle，供后续业务分支继续处理。
    monkeypatch.setattr(settings, "GATEWAY_UNKNOWN_USAGE_TTL_SECONDS", unknown_seconds)
    # 为 dispatching_crash_without_upstream_evidence_is_never_blindly_retried 准备 lifecycle 场景数据
    lifecycle = FakeGatewayLifecycle()
    # 调用 FakeUpstream 获取 upstream，供后续业务分支继续处理。
    upstream = FakeUpstream()
    # 调用 GatewayStateMachine 获取 machine，供后续业务分支继续处理。
    machine = GatewayStateMachine(lifecycle, upstream)
    # 调用 admit 获取 (request, _)，供后续业务分支继续处理。
    request, _ = await machine.admit(_admission())
    # 调用 prepare_attempt 获取 (attempt, _)，供后续业务分支继续处理。
    attempt, _ = await lifecycle.prepare_attempt(PrepareAttemptCommand(request, 1, {"model": "gpt-5"}, NOW))
    # 调用 mark_dispatching 完成当前阶段的外部交互或状态处理。
    await lifecycle.mark_dispatching(attempt, at=NOW)

    # 调用 run_once 获取 counts，供后续业务分支继续处理。
    counts = await GatewayRecoveryWorker(lifecycle, upstream).run_once(
        stale_before=NOW + timedelta(seconds=1),
        now=NOW + timedelta(seconds=2),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert counts["unknown"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert lifecycle.attempts[(request.request_id, 1)].status is AttemptLifecycleStatus.UNKNOWN_USAGE
    # 保证内部不变量成立，避免无效状态继续传播。
    assert upstream.dispatch_calls == []
    # 核对 lifecycle.attempts[索引].unknown_usage_deadline_at、NOW、lifecycle.a… 满足 dispatching_crash_without_upstream_eviden…
    assert lifecycle.attempts[(request.request_id, 1)].unknown_usage_deadline_at == (
        NOW + timedelta(seconds=2 + unknown_seconds)
    )


# 业务意图：验证 方法 test_dispatching_crash_can_recover_by_upstream_idempotency_evidence 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_dispatching_crash_can_recover_by_upstream_idempotency_evidence() -> None:
    """验证 方法 test_dispatching_crash_can_recover_by_upstream_idempotency_evidence 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeGatewayLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = FakeGatewayLifecycle()
    # 调用 FakeUpstream 获取 upstream，供后续业务分支继续处理。
    upstream = FakeUpstream()
    # 调用 RecoveryEvidence 获取 upstream.recovery_result，供后续业务分支继续处理。
    upstream.recovery_result = RecoveryEvidence(RecoveryDisposition.USAGE_CONFIRMED, _evidence(150))
    # 调用 GatewayStateMachine 获取 machine，供后续业务分支继续处理。
    machine = GatewayStateMachine(lifecycle, upstream)
    # 调用 admit 获取 (request, _)，供后续业务分支继续处理。
    request, _ = await machine.admit(_admission())
    # 调用 prepare_attempt 获取 (attempt, _)，供后续业务分支继续处理。
    attempt, _ = await lifecycle.prepare_attempt(PrepareAttemptCommand(request, 1, {"model": "gpt-5"}, NOW))
    # 调用 mark_dispatching 完成当前阶段的外部交互或状态处理。
    await lifecycle.mark_dispatching(attempt, at=NOW)

    # 调用 run_once 获取 counts，供后续业务分支继续处理。
    counts = await GatewayRecoveryWorker(lifecycle, upstream).run_once(
        stale_before=NOW + timedelta(seconds=1),
        now=NOW + timedelta(seconds=2),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert counts["recovered"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert lifecycle.requests[request.request_id].status is RequestLifecycleStatus.ACCOUNTED
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(lifecycle.outbox) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert upstream.dispatch_calls == []


# 业务意图：验证 方法 test_multi_attempt_net_usage_settles_independent_attempt_reservations 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_multi_attempt_net_usage_settles_independent_attempt_reservations() -> None:
    """验证 方法 test_multi_attempt_net_usage_settles_independent_attempt_reservations 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeGatewayLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = FakeGatewayLifecycle()
    # 调用 FakeUpstream 获取 upstream，供后续业务分支继续处理。
    upstream = FakeUpstream()
    # 调用 GatewayStateMachine 获取 machine，供后续业务分支继续处理。
    machine = GatewayStateMachine(lifecycle, upstream)
    # 调用 admit 获取 (request, _)，供后续业务分支继续处理。
    request, _ = await machine.admit(_admission())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert request.quota_reservation_id is None

    # 调用 _evidence 获取 upstream.dispatch_result，供后续业务分支继续处理。
    upstream.dispatch_result = _evidence(100, 10)
    # 调用 dispatch_attempt 获取 first，供后续业务分支继续处理。
    first = await machine.dispatch_attempt(
        request,
        attempt_no=1,
        outbound_body={"model": "gpt-5", "try": 1},
        protocol="openai_chat",
        final_attempt=False,
        now=NOW,
    )
    # 调用 _evidence 获取 upstream.dispatch_result，供后续业务分支继续处理。
    upstream.dispatch_result = _evidence(200, 20)
    # 调用 dispatch_attempt 获取 second，供后续业务分支继续处理。
    second = await machine.dispatch_attempt(
        first.request,
        attempt_no=2,
        outbound_body={"model": "gpt-5", "try": 2},
        protocol="openai_chat",
        final_attempt=True,
        now=NOW + timedelta(seconds=1),
    )

    # 调用 tuple 获取 amounts，供后续业务分支继续处理。
    amounts = tuple(lifecycle.usage_amounts.values())
    # 准备 first_reservation_id，作为当前流程的中间状态或输出数据。
    first_reservation_id = lifecycle.attempts[(request.request_id, 1)].quota_reservation_id
    # 准备 second_reservation_id，作为当前流程的中间状态或输出数据。
    second_reservation_id = lifecycle.attempts[(request.request_id, 2)].quota_reservation_id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first_reservation_id is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert second_reservation_id is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert second_reservation_id != first_reservation_id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert second.request.accumulated_quota_eq == sum(amounts, Decimal("0"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert lifecycle.supply_settlements[(request.request_id, 1)] == amounts[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert lifecycle.supply_settlements[(request.request_id, 2)] == amounts[1]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(lifecycle.outbox) == 2


# 业务意图：验证 方法 test_duplicate_usage_callback_does_not_debit_or_publish_twice 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_duplicate_usage_callback_does_not_debit_or_publish_twice() -> None:
    """验证 方法 test_duplicate_usage_callback_does_not_debit_or_publish_twice 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeGatewayLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = FakeGatewayLifecycle()
    # 调用 FakeUpstream 获取 upstream，供后续业务分支继续处理。
    upstream = FakeUpstream()
    # 调用 _evidence 获取 evidence，供后续业务分支继续处理。
    evidence = _evidence(100, 10)
    # 准备 upstream.dispatch_result，作为当前流程的中间状态或输出数据。
    upstream.dispatch_result = evidence
    # 调用 GatewayStateMachine 获取 machine，供后续业务分支继续处理。
    machine = GatewayStateMachine(lifecycle, upstream)
    # 调用 admit 获取 (request, _)，供后续业务分支继续处理。
    request, _ = await machine.admit(_admission())

    # 调用 dispatch_attempt 获取 result，供后续业务分支继续处理。
    result = await machine.dispatch_attempt(
        request,
        attempt_no=1,
        outbound_body={"model": "gpt-5"},
        protocol="openai_chat",
        final_attempt=True,
        now=NOW,
    )
    # 准备 accumulated，作为当前流程的中间状态或输出数据。
    accumulated = result.request.accumulated_quota_eq
    # 调用 account_usage 获取 (replayed_request, _attempt, replayed_amount)，供后续业务分支继续处理。
    replayed_request, _attempt, replayed_amount = await lifecycle.account_usage(
        result.request,
        result.attempt,
        evidence,
        final_attempt=True,
        at=NOW,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert replayed_amount == accumulated
    # 保证内部不变量成立，避免无效状态继续传播。
    assert replayed_request.accumulated_quota_eq == accumulated
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(lifecycle.outbox) == 1


# 业务意图：验证 方法 test_long_request_heartbeats_all_liability_resources 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_long_request_heartbeats_all_liability_resources() -> None:
    """验证 方法 test_long_request_heartbeats_all_liability_resources 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeGatewayLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = FakeGatewayLifecycle()
    # 调用 GatewayStateMachine 获取 machine，供后续业务分支继续处理。
    machine = GatewayStateMachine(lifecycle, FakeUpstream())
    # 调用 admit 获取 (request, _)，供后续业务分支继续处理。
    request, _ = await machine.admit(_admission())
    # 调用 prepare_attempt 获取 (attempt, _)，供后续业务分支继续处理。
    attempt, _ = await lifecycle.prepare_attempt(PrepareAttemptCommand(request, 1, {"model": "gpt-5"}, NOW))
    # 调用 mark_dispatching 获取 attempt，供后续业务分支继续处理。
    attempt = await lifecycle.mark_dispatching(attempt, at=NOW)
    # 调用 heartbeat 完成当前阶段的外部交互或状态处理。
    await machine.heartbeat(attempt, now=NOW + timedelta(seconds=30))

    # 准备 heartbeat_resources，作为当前流程的中间状态或输出数据。
    heartbeat_resources = {event.split(":")[1] for event in lifecycle.events if event.startswith("heartbeat:")}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert heartbeat_resources == {"quota", "provider_cap", "window", "lease", "attempt"}


# 业务意图：验证 方法 test_outbox_delivery_is_at_least_once_and_retries_same_identity 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_outbox_delivery_is_at_least_once_and_retries_same_identity() -> None:
    """验证 方法 test_outbox_delivery_is_at_least_once_and_retries_same_identity 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 OutboxEnvelope 获取 event，供后续业务分支继续处理。
    event = OutboxEnvelope("a" * 64, "b" * 64, {"usage_record_id": 1})
    # 调用 FakeOutboxDelivery 获取 delivery，供后续业务分支继续处理。
    delivery = FakeOutboxDelivery((event,))
    # 调用 AtLeastOnceOutboxDispatcher 获取 dispatcher，供后续业务分支继续处理。
    dispatcher = AtLeastOnceOutboxDispatcher(delivery)
    # 准备 delivery.fail_publish，作为当前流程的中间状态或输出数据。
    delivery.fail_publish = True

    # 保证内部不变量成立，避免无效状态继续传播。
    assert await dispatcher.run_once() == {"delivered": 0, "failed": 1}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.event_id not in delivery.delivered
    # 准备 delivery.fail_publish，作为当前流程的中间状态或输出数据。
    delivery.fail_publish = False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await dispatcher.run_once() == {"delivered": 1, "failed": 0}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert delivery.delivered == {event.event_id: event.payload_hash}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await dispatcher.run_once() == {"delivered": 0, "failed": 0}


# 业务意图：验证 方法 test_same_outbox_event_id_with_different_payload_hash_is_conflict 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_same_outbox_event_id_with_different_payload_hash_is_conflict() -> None:
    """验证 方法 test_same_outbox_event_id_with_different_payload_hash_is_conflict 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeOutboxDelivery 获取 delivery，供后续业务分支继续处理。
    delivery = FakeOutboxDelivery(())
    # 调用 mark_delivered 完成当前阶段的外部交互或状态处理。
    await delivery.mark_delivered("a" * 64, "b" * 64)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="outbox_payload_conflict"):
        # 调用 mark_delivered 完成当前阶段的外部交互或状态处理。
        await delivery.mark_delivered("a" * 64, "c" * 64)


# 业务意图：验证 方法 test_client_cancel_after_dispatch_keeps_unknown_liability 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_client_cancel_after_dispatch_keeps_unknown_liability() -> None:
    """验证 方法 test_client_cancel_after_dispatch_keeps_unknown_liability 覆盖的业务场景、约束条件和异常边界。"""

    # 业务意图：封装测试场景使用的类型 CancellingUpstream 状态、数据或协议替身。
    class CancellingUpstream(FakeUpstream):
        """封装测试场景使用的类型 CancellingUpstream 状态、数据或协议替身。"""

        # 业务意图：为测试场景构造 方法 dispatch 所需的输入、状态或替身。
        async def dispatch(self, command):
            """为测试场景构造 方法 dispatch 所需的输入、状态或替身。"""
            # 调用 append 完成当前阶段的外部交互或状态处理。
            self.dispatch_calls.append(
                (
                    command.outbound_body,
                    command.protocol,
                    command.upstream_idempotency_key,
                )
            )
            # 显式终止当前流程并向上层传递可识别的错误。
            raise asyncio.CancelledError

    # 调用 FakeGatewayLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = FakeGatewayLifecycle()
    # 调用 CancellingUpstream 获取 upstream，供后续业务分支继续处理。
    upstream = CancellingUpstream()
    # 调用 GatewayStateMachine 获取 machine，供后续业务分支继续处理。
    machine = GatewayStateMachine(lifecycle, upstream)
    # 调用 admit 获取 (request, _)，供后续业务分支继续处理。
    request, _ = await machine.admit(_admission())

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(asyncio.CancelledError):
        # 调用 dispatch_attempt 完成当前阶段的外部交互或状态处理。
        await machine.dispatch_attempt(
            request,
            attempt_no=1,
            outbound_body={"model": "gpt-5"},
            protocol="openai_chat",
            final_attempt=True,
            now=NOW,
        )
    # 准备 attempt，作为当前流程的中间状态或输出数据。
    attempt = lifecycle.attempts[(request.request_id, 1)]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert attempt.status is AttemptLifecycleStatus.UNKNOWN_USAGE
    # 保证内部不变量成立，避免无效状态继续传播。
    assert attempt.may_have_consumed
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "retain:liability:req-00000001:1" in lifecycle.events


# 业务意图：验证 方法 test_gateway_runtime_has_no_legacy_budget_grant_or_entitlement_path 覆盖的业务场景、约束条件和异常边界。
def test_gateway_runtime_has_no_legacy_budget_grant_or_entitlement_path() -> None:
    """验证 方法 test_gateway_runtime_has_no_legacy_budget_grant_or_entitlement_path 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 read_text 获取 source，供后续业务分支继续处理。
    source = Path("app/domains/runtime.py").read_text(encoding="utf-8")
    # 准备 forbidden，作为当前流程的中间状态或输出数据。
    forbidden = (
        "BudgetPolicy",
        "BudgetResolver",
        "QuotaGrant",
        "QuotaPool",
        "AccountEntitlement",
        "EntitlementService",
        "RateVersion",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not any(symbol in source for symbol in forbidden)


# 业务意图：验证 方法 test_proxy_router_imports_with_all_three_protocol_entries 覆盖的业务场景、约束条件和异常边界。
def test_proxy_router_imports_with_all_three_protocol_entries() -> None:
    """验证 方法 test_proxy_router_imports_with_all_three_protocol_entries 覆盖的业务场景、约束条件和异常边界。"""

    # 复用真实实现 app.domains.accounting.proxy_api，避免在本模块复制其规则
    from app.domains.accounting.proxy_api import router

    # 保证内部不变量成立，避免无效状态继续传播。
    assert {route.path for route in router.routes} == {
        "/v1/chat/completions",
        "/v1/messages",
        "/v1/responses",
    }


# 业务意图：验证 方法 test_sql_attempt_adapter_fails_closed_without_frozen_dispatch_identity 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_sql_attempt_adapter_fails_closed_without_frozen_dispatch_identity() -> None:
    """验证 方法 test_sql_attempt_adapter_fails_closed_without_frozen_dispatch_identity 覆盖的业务场景、约束条件和异常边界。"""

    # 业务意图：封装测试场景使用的类型 SessionFactoryMustNotRun 状态、数据或协议替身。
    class SessionFactoryMustNotRun:
        """封装测试场景使用的类型 SessionFactoryMustNotRun 状态、数据或协议替身。"""

        # 业务意图：为测试场景构造 方法 __call__ 所需的输入、状态或替身。
        def __call__(self):
            """为测试场景构造 方法 __call__ 所需的输入、状态或替身。"""
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AssertionError("validation must precede database work")

    # 调用 SqlAlchemyProviderAttemptPort 获取 port，供后续业务分支继续处理。
    port = SqlAlchemyProviderAttemptPort(SessionFactoryMustNotRun())
    # 调用 AttemptStartCommand 获取 command，供后续业务分支继续处理。
    command = AttemptStartCommand(
        enterprise_id=1,
        request_id="request-1",
        attempt_no=1,
        binding=SupplyAttemptBinding(2, 3, "enterprise:1", "lease-1", "payg", (), 4),
        requested_model="gpt-5",
        served_model="gpt-5",
        started_at=NOW,
    )

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="attempt_model_identity_incomplete"):
        # 调用 start_attempt 完成当前阶段的外部交互或状态处理。
        await port.start_attempt(command)
