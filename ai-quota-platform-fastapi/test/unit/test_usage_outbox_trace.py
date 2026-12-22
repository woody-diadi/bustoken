"""Durable trace identity survives worker retries and never contaminates another item."""

# 装配 replace 依赖，使 test_usage_outbox_trace 使用标准接口完成其职责
from dataclasses import replace

# 装配 SimpleNamespace 依赖，使 test_usage_outbox_trace 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_usage_outbox_trace 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_usage_outbox_trace 使用标准接口完成其职责
import pytest

# 复用真实实现 app.core.event_context，避免在本模块复制其规则
from app.core.event_context import event_context, event_identity

# 复用真实实现 app.core.log_context，避免在本模块复制其规则
from app.core.log_context import get_trace_id, trace_id_context

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import background_runtime

# 复用真实实现 app.domains.accounting.application，避免在本模块复制其规则
from app.domains.accounting.application import build_usage_outbox, ensure_usage_outbox
from app.domains.accounting.contracts import FactConflictError, canonical_digest

# 复用真实实现 test.unit.test_accounting_runtime，避免在本模块复制其规则
from test.unit.test_accounting_runtime import _recorded_fact


@pytest.mark.asyncio
async def test_replayed_fact_uses_only_its_durable_trace():
    """Both traced and untraced events use the current payload schema."""
    _store, _service, result, _pricing = await _recorded_fact()
    original = result.fact
    for snapshot, expected in (({}, ""), ({"trace_id": "original-call"}, "original-call")):
        fact = replace(original, context=replace(original.context, routing_snapshot=snapshot))
        with trace_id_context("worker-a"):
            first = build_usage_outbox(fact)
        with trace_id_context("worker-b"):
            replay = build_usage_outbox(fact)
        assert first.payload_version == 2
        assert first.payload["trace_id"] == expected
        assert first == replay


@pytest.mark.asyncio
async def test_outbox_replay_preserves_receipt_and_rejects_conflicting_payload():
    """A replay never creates a second receipt or silently changes a persisted event."""
    _store, _service, result, _pricing = await _recorded_fact()
    repository = AsyncMock()
    receipt = replace(result.outbox, event_id="b" * 64)
    repository.get_usage_outbox.return_value = receipt
    assert await ensure_usage_outbox(repository, result.fact, replayed=True) == receipt
    repository.get_usage_outbox.assert_awaited_once_with(result.fact.context.enterprise_id, result.fact.id)
    changed = {**result.outbox.payload, "request_id": "different"}
    for invalid in (
        replace(receipt, payload_hash="a" * 64),
        replace(result.outbox, payload=changed, payload_hash=canonical_digest(changed)),
    ):
        repository.get_usage_outbox.return_value = invalid
        with pytest.raises(FactConflictError, match="outbox_payload_conflict"):
            await ensure_usage_outbox(repository, result.fact, replayed=True)
    repository.append_outbox.assert_not_awaited()


def test_event_does_not_inherit_ambient_trace():
    """Missing tracing data stays missing, without an independent database read."""
    event = SimpleNamespace(event_id="stable", enterprise_id=2, payload={"request_id": "req-1", "trace_id": ""})
    identity = background_runtime._outbox_identity(event)
    assert identity["trace_id"] == ""
    with trace_id_context("outer-job"):
        for original_trace in ["one", "two", ""]:
            with event_context({**identity, "trace_id": original_trace}):
                assert get_trace_id() == original_trace
                assert event_identity()["trace_missing"] == (not original_trace)
            assert get_trace_id() == "outer-job"
        assert event_identity() == {}


@pytest.mark.asyncio
async def test_batch_consumers_restore_each_trace_and_clear_before_aggregate(monkeypatch):
    """The actual batch driver does not process several requests under the first event's context."""
    # 按此处筛选与映射规则准备 events，限定后续处理的数据范围
    events = [SimpleNamespace(event_type="usage_valued", event_id=str(i), payload_hash=str(i),
                             payload={"trace_id": f"trace-{i}"}, publish_attempts=0) for i in range(3)]
    # 为 batch_consumers_restore_each_trace_and_clear_before_aggregate 准备 session 场景数据
    session = AsyncMock()
    # 为 batch_consumers_restore_each_trace_and_clear_before_aggregate 准备 session.__aenter__.return_value 场景数据
    session.__aenter__.return_value = session
    # 为 batch_consumers_restore_each_trace_and_clear_before_aggregate 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(background_runtime, "async_session", lambda: session)
    # 为 batch_consumers_restore_each_trace_and_clear_before_aggregate 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(background_runtime, "_outbox_candidate_ids", AsyncMock(return_value=[1, 2, 3]))
    # 为 batch_consumers_restore_each_trace_and_clear_before_aggregate 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(background_runtime, "_claim_outbox_events", AsyncMock(return_value=events))
    # 为 batch_consumers_restore_each_trace_and_clear_before_aggregate 准备 seen 场景数据
    seen = []

    # 定义异步函数 consume，封装此处处理步骤
    async def consume(**kwargs):
        # 通过 seen.append 维护 consume 的阶段集合，使后续成员处理基于最新状态
        seen.append(("cost", get_trace_id()))
        # 核对 get_trace_id、kwargs 满足 consume 的预期契约
        assert get_trace_id() == kwargs["payload"]["trace_id"]

    # 定义异步函数 project，接收 _session, event
    async def project(_session, event, **kwargs):
        # 通过 seen.append 维护 project 的阶段集合，使后续成员处理基于最新状态
        seen.append(("projection", get_trace_id()))
        # 核对 get_trace_id、event.payload 满足 project 的预期契约
        assert get_trace_id() == event.payload["trace_id"]

    # 定义异步函数 aggregate，封装此处处理步骤
    async def aggregate(*args, **kwargs):
        # 核对 get_trace_id、event_identity 满足 aggregate 的预期契约
        assert get_trace_id() == "job" and event_identity() == {}

    # 为 batch_consumers_restore_each_trace_and_clear_before_aggregate 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(background_runtime, "UsageValuedCostingConsumer", lambda _: SimpleNamespace(consume=consume))
    # 为 batch_consumers_restore_each_trace_and_clear_before_aggregate 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(background_runtime, "_process_outbox_event", project)
    # 为 batch_consumers_restore_each_trace_and_clear_before_aggregate 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(background_runtime, "rebuild_usage_buckets", aggregate)
    # 把资源使用限定在 trace_id_context('job') 内，退出时交还上下文管理器收尾
    with trace_id_context("job"):
        # 核对 background_runtime.run_outbox_dispatch_pass 满足 batch_consumers_restore_each_trace_and_clear_before_aggrega…
        assert await background_runtime.run_outbox_dispatch_pass() == 3
        # 核对 get_trace_id 满足 batch_consumers_restore_each_trace_and_clear_before_aggregate 的预期契约
        assert get_trace_id() == "job"
    # 核对 len、seen 满足 batch_consumers_restore_each_trace_and_clear_before_aggregate 的预期契约
    assert len(seen) == 6
