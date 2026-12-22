"""Online completion returns after durable evidence without invoking full settlement."""

# 装配 timedelta 依赖，使 test_gateway_async_settlement 使用标准接口完成其职责
from datetime import timedelta

# 装配 SimpleNamespace 依赖，使 test_gateway_async_settlement 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_gateway_async_settlement 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting.gateway_fakes，避免在本模块复制其规则
from app.domains.accounting.gateway_fakes import FakeGatewayLifecycle, FakeUpstream

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import GatewayStateMachine, RequestLifecycleStatus

# 复用真实实现 app.domains.accounting.gateway_settlement，避免在本模块复制其规则
from app.domains.accounting.gateway_settlement import due

# 复用真实实现 test.unit.test_gateway_state_machine，避免在本模块复制其规则
from test.unit.test_gateway_state_machine import NOW, _admission, _evidence


# 验证 online_async_completion_retains_pending_without_accounting_or_supply_settlement 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_online_async_completion_retains_pending_without_accounting_or_supply_settlement():
    # 为 online_async_completion_retains_pending_without_accounting_or_supply_settlement 准备 lifecycle 场景数据
    lifecycle = FakeGatewayLifecycle()
    # 为 online_async_completion_retains_pending_without_accounting_or_supply_settlement 准备 lifecycle.defer_settlement 场…
    lifecycle.defer_settlement = True
    # 为 online_async_completion_retains_pending_without_accounting_or_supply_settlement 准备 upstream 场景数据
    upstream = FakeUpstream()
    # 保留 upstream.dispatch_result 的实际执行结果，供 online_async_completion_retains_pending_without_accounting_or_supply_settle…
    upstream.dispatch_result = _evidence()
    # 为 online_async_completion_retains_pending_without_accounting_or_supply_settlement 准备 machine 场景数据
    machine = GatewayStateMachine(lifecycle, upstream)
    # 为 online_async_completion_retains_pending_without_accounting_or_supply_settlement 准备 (request, _) 场景数据
    request, _ = await machine.admit(_admission())
    # 保留 result 的实际执行结果，供 online_async_completion_retains_pending_without_accounting_or_supply_settlement 核对行为
    result = await machine.dispatch_attempt(
        request, attempt_no=1, outbound_body={}, protocol="openai_chat", final_attempt=True
    )
    # 核对 result.request.status、RequestLifecycleStatus.ACCOUNTING_PENDING 满足 online_async_completion_retains_pending_wit…
    assert result.request.status is RequestLifecycleStatus.ACCOUNTING_PENDING
    # 核对 result.evidence、upstream.dispatch_result 满足 online_async_completion_retains_pending_without_accounting_or_supp…
    assert result.evidence == upstream.dispatch_result
    # 核对 lifecycle.usage_amounts、lifecycle.supply_settlements 满足 online_async_completion_retains_pending_without_accoun…
    assert not lifecycle.usage_amounts and not lifecycle.supply_settlements
    # 核对 lifecycle.evidence[索引].normalization、lifecycle.evidence、request.… 满足 online_async_completion_retains_pending_w…
    assert lifecycle.evidence[(request.request_id, 1)].normalization is not None


# 验证 ready_queue_distinguishes_retry_lease_and_permanent_responsibility 场景，使用独立测试输入和断言
def test_ready_queue_distinguishes_retry_lease_and_permanent_responsibility():
    # 为 ready_queue_distinguishes_retry_lease_and_permanent_responsibility 准备 row 场景数据
    row = SimpleNamespace(settlement_status="pending", settlement_next_attempt_at=NOW, settlement_lease_until=None)
    # 核对 due、row、NOW 满足 ready_queue_distinguishes_retry_lease_and_permanent_responsibility 的预期契约
    assert due(row, NOW)
    # 为 ready_queue_distinguishes_retry_lease_and_permanent_responsibility 准备 row.settlement_status 场景数据
    row.settlement_status = "processing"
    # 为 ready_queue_distinguishes_retry_lease_and_permanent_responsibility 准备 row.settlement_lease_until 场景数据
    row.settlement_lease_until = NOW + timedelta(seconds=60)
    # 核对 due、row、NOW 满足 ready_queue_distinguishes_retry_lease_and_permanent_responsibility 的预期契约
    assert not due(row, NOW)
    # 核对 due、row、NOW、timedelta 满足 ready_queue_distinguishes_retry_lease_and_permanent_responsibility 的预期契约
    assert due(row, NOW + timedelta(seconds=60))
    # 为 ready_queue_distinguishes_retry_lease_and_permanent_responsibility 准备 row.settlement_status 场景数据
    row.settlement_status = "retry"
    # 为 ready_queue_distinguishes_retry_lease_and_permanent_responsibility 准备 row.settlement_next_attempt_at 场景数据
    row.settlement_next_attempt_at = NOW + timedelta(seconds=2)
    # 核对 due、row、NOW 满足 ready_queue_distinguishes_retry_lease_and_permanent_responsibility 的预期契约
    assert not due(row, NOW)
    # 为 ready_queue_distinguishes_retry_lease_and_permanent_responsibility 准备 row.settlement_status 场景数据
    row.settlement_status = "permanent"
    # 核对 due、row、NOW、timedelta 满足 ready_queue_distinguishes_retry_lease_and_permanent_responsibility 的预期契约
    assert not due(row, NOW + timedelta(days=100))
    # 为 ready_queue_distinguishes_retry_lease_and_permanent_responsibility 准备 row.settlement_status 场景数据
    row.settlement_status = None
    assert not due(row, NOW)


# 验证 poller_result_scope_keeps_financial_amount_out_of_integer_counters 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_poller_result_scope_keeps_financial_amount_out_of_integer_counters(monkeypatch):

    # 装配 AsyncMock 依赖，使 test_poller_result_scope_keeps_financial_amount_out_of_integer_counters 使用标准接口完成其职责
    from unittest.mock import AsyncMock

    # 复用真实实现 app.background.results，避免在本模块复制其规则
    from app.background.results import collect_pass_counts

    # 复用真实实现 app.domains.accounting，避免在本模块复制其规则
    from app.domains.accounting import gateway_settlement, gateway_workers

    # 为 poller_result_scope_keeps_financial_amount_out_of_integer_counters 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway_workers, "get_redis", AsyncMock(return_value=None))
    # 保留 result 的实际执行结果，供 poller_result_scope_keeps_financial_amount_out_of_integer_counters 核对行为
    result = {"claimed": 1, "succeeded": 0, "retry": 1, "permanent": 0, "lost": 0}
    # 为 poller_result_scope_keeps_financial_amount_out_of_integer_counters 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway_settlement.GatewaySettlementWorker, "run_once", AsyncMock(return_value=result))
    # 为 poller_result_scope_keeps_financial_amount_out_of_integer_counters 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        gateway_settlement.GatewaySettlementWorker,
        "backlog",
        AsyncMock(
            return_value={
                "pending_tasks": 2,
                "permanent_tasks": 1,
                "oldest_pending_seconds": 30,
                "pending_quota_eq": "1.234567",
            }
        ),
    )
    # 把资源使用限定在 collect_pass_counts() 内，退出时交还上下文管理器收尾
    with collect_pass_counts() as counts:
        # 核对 result、gateway_workers.run_gateway_settlement_pass 满足 poller_result_scope_keeps_financial_amount_out_of_in…
        assert await gateway_workers.run_gateway_settlement_pass() == result
        # 核对 counts.failed、counts.pending 满足 poller_result_scope_keeps_financial_amount_out_of_integer_counters 的预期契约
        assert counts.failed == 1 and counts.pending == 2
        # 核对 counts.details 满足 poller_result_scope_keeps_financial_amount_out_of_integer_counters 的预期契约
        assert counts.details["permanent_tasks"] == 1


# 验证 consumer_restores_each_original_trace_and_clears_missing_history 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_consumer_restores_each_original_trace_and_clears_missing_history(monkeypatch):

    # 装配 AsyncMock 依赖，使 test_consumer_restores_each_original_trace_and_clears_missing_history 使用标准接口完成其职责
    from unittest.mock import AsyncMock

    # 复用真实实现 app.core.log_context，避免在本模块复制其规则
    from app.core.log_context import get_trace_id, trace_id_context

    # 复用真实实现 app.domains.accounting.gateway_settlement，避免在本模块复制其规则
    from app.domains.accounting.gateway_settlement import GatewaySettlementWorker, SettlementClaim

    # 为 consumer_restores_each_original_trace_and_clears_missing_history 准备 traces 场景数据
    traces = []

    # 定义异步函数 resume，封装此处处理步骤
    async def resume(*args, **kwargs):
        # 通过 traces.append 维护 resume 的阶段集合，使后续成员处理基于最新状态
        traces.append(get_trace_id())

    # 为 consumer_restores_each_original_trace_and_clears_missing_history 准备 lifecycle 场景数据
    lifecycle = SimpleNamespace(_session_factory=None, resume_accounting=resume)
    # 为 consumer_restores_each_original_trace_and_clears_missing_history 准备 worker 场景数据
    worker = GatewaySettlementWorker(lifecycle)
    # 按此处筛选与映射规则准备 claims，限定后续处理的数据范围
    claims = [
        SettlementClaim(SimpleNamespace(request_id=f"request-{index}"), SimpleNamespace(attempt_no=1), 1, trace)
        for index, trace in enumerate(("original-a", "original-b", ""))
    ]
    # 为 consumer_restores_each_original_trace_and_clears_missing_history 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(worker, "claim", AsyncMock(side_effect=[[claim] for claim in claims] + [[]]))
    # 把资源使用限定在 trace_id_context('poller-parent') 内，退出时交还上下文管理器收尾
    with trace_id_context("poller-parent"):
        # 核对 worker.run_once、NOW 满足 consumer_restores_each_original_trace_and_clears_missing_history 的预期契约
        assert (await worker.run_once(now=NOW))["succeeded"] == 3
        # 核对 get_trace_id 满足 consumer_restores_each_original_trace_and_clears_missing_history 的预期契约
        assert get_trace_id() == "poller-parent"
    # 核对 traces 满足 consumer_restores_each_original_trace_and_clears_missing_history 的预期契约
    assert traces == ["original-a", "original-b", ""]


# 验证 audit_handoff_marker_follows_successful_terminal_commit 场景，使用独立测试输入和断言
@pytest.mark.parametrize("persist_fails", [False, True])
async def test_audit_handoff_marker_follows_successful_terminal_commit(monkeypatch, persist_fails):

    # 复用真实实现 app.domains.integrations，避免在本模块复制其规则
    from app.domains.integrations import request_audit

    # 为 audit_handoff_marker_follows_successful_terminal_commit 准备 lifecycle 场景数据
    lifecycle = FakeGatewayLifecycle()
    # 为 audit_handoff_marker_follows_successful_terminal_commit 准备 lifecycle.defer_settlement 场景数据
    lifecycle.defer_settlement = True
    # 为 audit_handoff_marker_follows_successful_terminal_commit 准备 upstream 场景数据
    upstream = FakeUpstream()
    # 保留 upstream.dispatch_result 的实际执行结果，供 audit_handoff_marker_follows_successful_terminal_commit 核对行为
    upstream.dispatch_result = _evidence()
    # 为 audit_handoff_marker_follows_successful_terminal_commit 准备 machine 场景数据
    machine = GatewayStateMachine(lifecycle, upstream)
    # 为 audit_handoff_marker_follows_successful_terminal_commit 准备 (request, _) 场景数据
    request, _ = await machine.admit(_admission())
    # 为 audit_handoff_marker_follows_successful_terminal_commit 准备 marked 场景数据
    marked = []
    # 为 audit_handoff_marker_follows_successful_terminal_commit 准备 persist 场景数据
    persist = lifecycle.persist_attempt_evidence

    # 定义异步函数 persist_evidence，封装此处处理步骤
    async def persist_evidence(*args, **kwargs):
        # 用 persist_fails 守住此处前置约束，不满足合法路径时立即拒绝继续
        if persist_fails:
            # 终止 persist_evidence 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("terminal evidence commit failed")
        # 将 persist、args、kwargs 交还调用方，作为 persist_evidence 的处理结果
        return await persist(*args, **kwargs)

    # 定义函数 mark，接收 request_id, attempt_no
    def mark(*, request_id, attempt_no):
        # 核对 lifecycle.evidence[索引].normalization、lifecycle.evidence、request_… 满足 mark 的预期契约
        assert lifecycle.evidence[(request_id, attempt_no)].normalization is not None
        # 通过 marked.append 维护 mark 的阶段集合，使后续成员处理基于最新状态
        marked.append((request_id, attempt_no))

    # 为 audit_handoff_marker_follows_successful_terminal_commit 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(lifecycle, "persist_attempt_evidence", persist_evidence)
    # 为 audit_handoff_marker_follows_successful_terminal_commit 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(request_audit, "mark_settlement_handoff", mark)
    # 为 audit_handoff_marker_follows_successful_terminal_commit 准备 call 场景数据
    call = machine.dispatch_attempt(request, attempt_no=1, outbound_body={}, protocol="openai_chat", final_attempt=True)
    # 依据 persist_fails 区分处理路径，保证 test_audit_handoff_marker_follows_successful_terminal_commit 只执行适用分支
    if persist_fails:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 audit_handoff_marker_follows_successful_terminal_commit 通过
        with pytest.raises(RuntimeError, match="terminal evidence commit failed"):
            # 求值 await call
            await call
        # 核对 marked 满足 audit_handoff_marker_follows_successful_terminal_commit 的预期契约
        assert not marked
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 求值 await call
        await call
        # 核对 marked、request.request_id 满足 audit_handoff_marker_follows_successful_terminal_commit 的预期契约
        assert marked == [(request.request_id, 1)]
