"""CR-10/11 durable pending settlement and stale recovery write barriers."""

# Tests combine real terminal SQL transactions with deterministic upstream and unrelated preparation boundaries.
from dataclasses import replace

# 装配 timedelta 依赖，使 test_gateway_recovery_fencing 使用标准接口完成其职责
from datetime import timedelta

# 装配 Decimal 依赖，使 test_gateway_recovery_fencing 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_gateway_recovery_fencing 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any, cast 依赖，使 test_gateway_recovery_fencing 使用标准接口完成其职责
from typing import Any, cast

# 装配 AsyncMock 依赖，使 test_gateway_recovery_fencing 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_gateway_recovery_fencing 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Table, select

# 复用真实实现 app.domains.accounting.gateway_fakes，避免在本模块复制其规则
from app.domains.accounting.gateway_fakes import FakeGatewayLifecycle, FakeUpstream

# 复用真实实现 app.domains.accounting.gateway_production，避免在本模块复制其规则
from app.domains.accounting.gateway_production import SqlAlchemyGatewayLifecycle, attempt_state_from_model

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import (
    GatewayRecoveryWorker,
    GatewayStateError,
    GatewayStateMachine,
    RecoveryDisposition,
    RecoveryEvidence,
    RequestLifecycleStatus,
)

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt

# 复用真实实现 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderModel

# 复用真实实现 test.unit.test_gateway_attempt_timing，避免在本模块复制其规则
from test.unit.test_gateway_attempt_timing import Clock, database_machine

# 复用真实实现 test.unit.test_gateway_attempt_timing，避免在本模块复制其规则
from test.unit.test_gateway_attempt_timing import timing_db as timing_db

# 复用真实实现 test.unit.test_gateway_state_machine，避免在本模块复制其规则
from test.unit.test_gateway_state_machine import NOW, _admission, _evidence


@pytest.mark.asyncio
async def test_supply_failure_remains_recoverable_after_accounting_commit() -> None:
    """Crash specifically between financial and supply commits, then replay twice without double charging."""
    # 为 supply_failure_remains_recoverable_after_accounting_commit 准备 lifecycle 场景数据
    lifecycle = FakeGatewayLifecycle()
    # 为 supply_failure_remains_recoverable_after_accounting_commit 准备 (request, _) 场景数据
    request, _ = await lifecycle.admit(_admission())
    # 为 supply_failure_remains_recoverable_after_accounting_commit 准备 lifecycle.fail_at 场景数据
    lifecycle.fail_at = "supply_settlement"
    # 上游只提供确定 usage，失败注入位于其后的供应事务。
    upstream = FakeUpstream()
    # 保留 upstream.dispatch_result 的实际执行结果，供 supply_failure_remains_recoverable_after_accounting_commit 核对行为
    upstream.dispatch_result = _evidence()
    # 为 supply_failure_remains_recoverable_after_accounting_commit 准备 machine 场景数据
    machine = GatewayStateMachine(lifecycle, upstream)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 supply_failure_remains_recoverable_after_accounting_commit 通过
    with pytest.raises(GatewayStateError, match="injected_supply_settlement"):
        # 等待 machine.dispatch_attempt 完成 test_supply_failure_remains_recoverable_after_accounting_commit 此阶段的边界操作
        await machine.dispatch_attempt(
            request, attempt_no=1, outbound_body={}, protocol="openai_chat", final_attempt=True
        )
    # Financial facts survive, but completion cannot hide the outstanding supply settlement.
    pending = lifecycle.requests[request.request_id]
    # 核对 pending.status、RequestLifecycleStatus.ACCOUNTING_PENDING 满足 supply_failure_remains_recoverable_after_accountin…
    assert pending.status is RequestLifecycleStatus.ACCOUNTING_PENDING
    # 为 supply_failure_remains_recoverable_after_accounting_commit 准备 amount 场景数据
    amount = pending.accumulated_quota_eq
    # 核对 len、lifecycle.outbox、lifecycle.usage_amounts 满足 supply_failure_remains_recoverable_after_accounting_commit 的预期…
    assert len(lifecycle.outbox) == len(lifecycle.usage_amounts) == 1
    # 为 supply_failure_remains_recoverable_after_accounting_commit 准备 lifecycle.fail_at 场景数据
    lifecycle.fail_at = None
    # 为 supply_failure_remains_recoverable_after_accounting_commit 准备 worker 场景数据
    worker = GatewayRecoveryWorker(lifecycle, FakeUpstream())
    # 等待 worker.run_once 完成 test_supply_failure_remains_recoverable_after_accounting_commit 此阶段的边界操作
    await worker.run_once(stale_before=NOW + timedelta(days=365), now=NOW + timedelta(seconds=10))
    # 等待 worker.run_once 完成 test_supply_failure_remains_recoverable_after_accounting_commit 此阶段的边界操作
    await worker.run_once(stale_before=NOW + timedelta(days=365), now=NOW + timedelta(seconds=20))
    # 核对 lifecycle.requests[索引].status、RequestLifecycleStatus.ACCOUNTED、l… 满足 supply_failure_remains_recoverable_after_…
    assert lifecycle.requests[request.request_id].status is RequestLifecycleStatus.ACCOUNTED
    # 核对 lifecycle.requests[索引].accumulated_quota_eq、amount、lifecycle.req… 满足 supply_failure_remains_recoverable_after_…
    assert lifecycle.requests[request.request_id].accumulated_quota_eq == amount
    # 核对 len、lifecycle.outbox、lifecycle.supply_settlements 满足 supply_failure_remains_recoverable_after_accounting_commi…
    assert len(lifecycle.outbox) == len(lifecycle.supply_settlements) == 1


async def claimed_case(timing_db: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Seed an actual stale attempt and claim it through the production recovery selector."""
    # 为 claimed_case 准备 (_, request, lifecycle) 场景数据
    _, request, lifecycle = await database_machine(timing_db, monkeypatch, Clock())
    # Recovery resolves a model name in addition to the terminal tables supplied by the shared fixture.
    async with timing_db.kw["bind"].begin() as connection:
        # 等待 connection.run_sync 完成 claimed_case 此阶段的边界操作
        await connection.run_sync(
            lambda sync: Base.metadata.create_all(sync, tables=[cast(Table, ProviderModel.__table__)])
        )
    # 为 claimed_case 准备 candidates 场景数据
    candidates = await lifecycle.recovery_candidates(stale_before=NOW + timedelta(seconds=1), limit=10)
    # 核对 len、candidates 满足 claimed_case 的预期契约
    assert len(candidates) == 1
    # 为 claimed_case 准备 (request, claimed) 场景数据
    request, claimed = candidates[0]
    # 核对 claimed.recovery_version 满足 claimed_case 的预期契约
    assert claimed.recovery_version is not None
    # The claim's persisted heartbeat excludes it from another scan using the same cutoff.
    assert await lifecycle.recovery_candidates(stale_before=NOW + timedelta(seconds=1), limit=10) == ()
    # 将 request、claimed、lifecycle 交还调用方，作为 claimed_case 的处理结果
    return request, claimed, lifecycle


@pytest.mark.asyncio
@pytest.mark.parametrize("writer", ["unknown", "no_usage", "evidence", "accounting", "supply"])
async def test_stale_recovery_cannot_write_after_live_success(
    timing_db: Any, monkeypatch: pytest.MonkeyPatch, writer: str
) -> None:
    """Use a second actual SQL transaction to win, then attempt each stale recovery write."""
    # 为 stale_recovery_cannot_write_after_live_success 准备 (request, claimed, lifecycle) 场景数据
    request, claimed, lifecycle = await claimed_case(timing_db, monkeypatch)
    # 将数据库操作限定在 timing_db(), db.begin() 的生命周期内，由上下文完成退出处理
    async with timing_db() as db, db.begin():
        # 为 stale_recovery_cannot_write_after_live_success 准备 row 场景数据
        row = (await db.scalars(select(ProviderAttempt))).one()
        # 为 stale_recovery_cannot_write_after_live_success 准备 (row.status, row.version) 场景数据
        row.status, row.version = "succeeded", row.version + 1
        # 为 stale_recovery_cannot_write_after_live_success 准备 stored_request 场景数据
        stored_request = (await db.scalars(select(GatewayRequest))).one()
        # 为 stale_recovery_cannot_write_after_live_success 准备 stored_request.status 场景数据
        stored_request.status = "accounted"
    # Invoke real writers even where the shared timing fixture substitutes accounting/settlement.
    with pytest.raises(GatewayStateError, match="recovery_claim_lost"):
        # 依据 writer 区分处理路径，保证 test_stale_recovery_cannot_write_after_live_success 只执行适用分支
        if writer == "unknown":
            # 等待 lifecycle.mark_unknown 完成 test_stale_recovery_cannot_write_after_live_success 此阶段的边界操作
            await lifecycle.mark_unknown(request, claimed, deadline_at=NOW + timedelta(hours=1), at=NOW)
        # 依据 writer 区分处理路径，保证 test_stale_recovery_cannot_write_after_live_success 只执行适用分支
        elif writer == "no_usage":
            # 等待 lifecycle.finish_without_usage 完成 test_stale_recovery_cannot_write_after_live_success 此阶段的边界操作
            await lifecycle.finish_without_usage(request, claimed, final_attempt=True, at=NOW)
        # 依据 writer 区分处理路径，保证 test_stale_recovery_cannot_write_after_live_success 只执行适用分支
        elif writer == "evidence":
            # 等待 lifecycle.persist_attempt_evidence 完成 test_stale_recovery_cannot_write_after_live_success 此阶段的边界操作
            await lifecycle.persist_attempt_evidence(request, claimed, _evidence(), at=NOW)
        # 依据 writer 区分处理路径，保证 test_stale_recovery_cannot_write_after_live_success 只执行适用分支
        elif writer == "accounting":
            # 等待 SqlAlchemyGatewayLifecycle.account_usage 完成 test_stale_recovery_cannot_write_after_live_success 此阶段的边界…
            await SqlAlchemyGatewayLifecycle.account_usage(
                lifecycle, request, claimed, _evidence(), final_attempt=True, at=NOW
            )
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 等待 SqlAlchemyGatewayLifecycle.settle_supply 完成 test_stale_recovery_cannot_write_after_live_success 此阶段的边界…
            await SqlAlchemyGatewayLifecycle.settle_supply(lifecycle, claimed, confirmed_quota_eq=Decimal(1), at=NOW)
    # 把资源使用限定在 timing_db() 内，退出时交还上下文管理器收尾
    async with timing_db() as db:
        # 核对 Await.one(…).status、Await.one、db.scalars、select、ProviderAttempt 满足 stale_recovery_cannot_write_after_live_…
        assert (await db.scalars(select(ProviderAttempt))).one().status == "succeeded"
        # 核对 Await.one(…).status、Await.one、db.scalars、select、GatewayRequest 满足 stale_recovery_cannot_write_after_live_s…
        assert (await db.scalars(select(GatewayRequest))).one().status == "accounted"
    # 核对 stale_recovery_cannot_write_after_live_success 的调用或失败契约，防止仅返回成功而漏验副作用
    lifecycle._release_supply_rows.assert_not_awaited()
    # 核对 stale_recovery_cannot_write_after_live_success 的调用或失败契约，防止仅返回成功而漏验副作用
    lifecycle._release_lease.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("confirmed_usage", [False, True])
async def test_unknown_resolution_clears_deadline_without_violating_constraint(
    timing_db: Any, monkeypatch: pytest.MonkeyPatch, confirmed_usage: Any
) -> None:
    """Resolve an unknown attempt and retain its first observed terminal time."""
    # 为 unknown_resolution_clears_deadline_without_violating_constraint 准备 (request, claimed, lifecycle) 场景数据
    request, claimed, lifecycle = await claimed_case(timing_db, monkeypatch)
    # Start from persisted unknown state and obtain a fresh claim snapshot.
    async with timing_db() as db, db.begin():
        # 为 unknown_resolution_clears_deadline_without_violating_constraint 准备 row 场景数据
        row = (await db.scalars(select(ProviderAttempt))).one()
        # 为 unknown_resolution_clears_deadline_without_violating_constraint 准备 (row.status, row.reconciliation_required…
        row.status, row.reconciliation_required = "unknown_usage", True
        # 为 unknown_resolution_clears_deadline_without_violating_constraint 准备 row.unknown_usage_deadline_at 场景数据
        row.unknown_usage_deadline_at = (NOW + timedelta(hours=1)).replace(tzinfo=None)
        # 为 unknown_resolution_clears_deadline_without_violating_constraint 准备 row.terminal_at 场景数据
        row.terminal_at = NOW.replace(tzinfo=None)
        # 为 unknown_resolution_clears_deadline_without_violating_constraint 准备 claimed 场景数据
        claimed = replace(attempt_state_from_model(row, protocol="openai_chat"), recovery_version=row.version)
    # 依据 confirmed_usage 区分处理路径，保证 test_unknown_resolution_clears_deadline_without_violating_constraint 只执行适用分支
    if confirmed_usage:
        # 等待 lifecycle.persist_attempt_evidence 完成 test_unknown_resolution_clears_deadline_without_violating_constraint…
        await lifecycle.persist_attempt_evidence(request, claimed, _evidence(), at=NOW + timedelta(minutes=2))
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 等待 lifecycle.finish_without_usage 完成 test_unknown_resolution_clears_deadline_without_violating_constraint 此阶段…
        await lifecycle.finish_without_usage(request, claimed, final_attempt=True, at=NOW + timedelta(minutes=2))
    # 把资源使用限定在 timing_db() 内，退出时交还上下文管理器收尾
    async with timing_db() as db:
        # 为 unknown_resolution_clears_deadline_without_violating_constraint 准备 row 场景数据
        row = (await db.scalars(select(ProviderAttempt))).one()
        # 核对 row.unknown_usage_deadline_at、row.reconciliation_required 满足 unknown_resolution_clears_deadline_without_vi…
        assert row.unknown_usage_deadline_at is None and not row.reconciliation_required
        # 核对 row.terminal_at、NOW.replace 满足 unknown_resolution_clears_deadline_without_violating_constraint 的预期契约
        assert row.terminal_at == NOW.replace(tzinfo=None)
        # 核对 row.status、confirmed_usage 满足 unknown_resolution_clears_deadline_without_violating_constraint 的预期契约
        assert row.status == ("succeeded" if confirmed_usage else "failed_pre_first_byte")


@pytest.mark.asyncio
async def test_recovery_worker_discards_stale_outcome(timing_db: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A live completion while the upstream probe runs invalidates that probe's unknown result."""
    # 为 recovery_worker_discards_stale_outcome 准备 (request, claimed, lifecycle) 场景数据
    request, claimed, lifecycle = await claimed_case(timing_db, monkeypatch)
    # 为 recovery_worker_discards_stale_outcome 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(lifecycle, "recovery_candidates", AsyncMock(return_value=((request, claimed),)))

    # 定义异步函数 recover，接收 _attempt
    async def recover(_attempt: Any) -> Any:
        # Simulate the foreground writer committing between the recovery read and its write.
        async with timing_db() as db, db.begin():
            # 为 recover 准备 row 场景数据
            row = (await db.scalars(select(ProviderAttempt))).one()
            # 为 recover 准备 (row.status, row.version) 场景数据
            row.status, row.version = "succeeded", row.version + 1
        # 将 RecoveryEvidence、RecoveryDisposition.UNKNOWN 交还调用方，作为 recover 的处理结果
        return RecoveryEvidence(RecoveryDisposition.UNKNOWN)

    # 为 recovery_worker_discards_stale_outcome 准备 upstream 场景数据
    upstream = SimpleNamespace(recover=recover)
    # 保留 result 的实际执行结果，供 recovery_worker_discards_stale_outcome 核对行为
    result = await GatewayRecoveryWorker(lifecycle, upstream).run_once(stale_before=NOW, now=NOW)
    # 核对 all、value、result.values 满足 recovery_worker_discards_stale_outcome 的预期契约
    assert all(value == 0 for value in result.values())
    # 核对 recovery_worker_discards_stale_outcome 的调用或失败契约，防止仅返回成功而漏验副作用
    lifecycle._release_lease.assert_not_awaited()
