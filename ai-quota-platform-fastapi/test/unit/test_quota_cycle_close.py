"""Closing must never issue another period credit or discard frozen responsibility."""

# Domain tests exercise the real state machine with explicit current lock rows and observable ledger writes.
from datetime import datetime

# 装配 Decimal 依赖，使 test_quota_cycle_close 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_quota_cycle_close 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_quota_cycle_close 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_quota_cycle_close 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_quota_cycle_close 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.governance，避免在本模块复制其规则
from app.domains.governance import reset_runtime

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import GovernanceError

# 复用真实实现 app.domains.governance.cycle_locks，避免在本模块复制其规则
from app.domains.governance.cycle_locks import CycleLocation, CycleLocks


@pytest.fixture
def closing(monkeypatch: pytest.MonkeyPatch) -> tuple[Any, CycleLocks, AsyncMock, AsyncMock]:
    """An already funded account contains both spendable and reserved quota."""
    # Repeated calls reuse these rows just as a current read does after the previous close committed.
    cycle = SimpleNamespace(
        id=8,
        enterprise_id=7,
        policy_id=4,
        quota_account_id=3,
        status="active",
        period_start=datetime(2026, 8, 8),
        period_end=datetime(2026, 8, 9),
        credited_quota_eq=Decimal("10"),
        expired_quota_eq=Decimal("0"),
        reservation_liability_quota_eq=Decimal("0"),
        completed_at=None,
    )
    # 为 closing 准备 account 场景数据
    account = SimpleNamespace(id=3)
    # 为 closing 准备 projection 场景数据
    projection = SimpleNamespace(available_quota_eq=Decimal("7"), reserved_quota_eq=Decimal("3"))
    # 为 closing 准备 policy 场景数据
    policy = SimpleNamespace(id=4, allocation_quota_eq=Decimal("10"), next_cycle_at=datetime(2026, 8, 9))
    # 为 closing 准备 locked 场景数据
    locked = CycleLocks(CycleLocation(7, 4, 3, None, 8), policy, {3: account}, {3: projection}, {8: cycle})
    # 为 closing 准备 liability 场景数据
    liability = AsyncMock(return_value=Decimal("3"))
    # 为 closing 准备 ledger 场景数据
    ledger = AsyncMock()
    # 为 closing 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        reset_runtime, "SqlAlchemyGovernanceRepository", lambda _db: SimpleNamespace(cycle_liability=liability)
    )

    async def post(**values: Any) -> None:
        """Apply expiry to the fixture projection while rejecting any attempt to re-credit the cycle."""
        # Only the existing expiry fact is allowed during closure; reservations remain untouched.
        assert values["transaction_type"] == "expiry"
        # 推进 projection.available_quota_eq 的累计状态，让后续判定包含本轮处理结果
        projection.available_quota_eq -= values["quota_eq_amount"]

    # 为 closing 准备 ledger.side_effect 场景数据
    ledger.side_effect = post
    # 为 closing 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        reset_runtime, "QuotaLedgerService", lambda _repository: SimpleNamespace(post_transaction=ledger)
    )
    # 将 cycle、locked、liability、ledger 交还调用方，作为 closing 的处理结果
    return cycle, locked, liability, ledger


@pytest.mark.parametrize("remaining", [Decimal("0"), Decimal("3")])
async def test_close_is_idempotent_and_preserves_liability(closing: tuple[Any, ...], remaining: Decimal) -> None:
    """Two close calls and a worker retry produce one expiry, no credit and the correct terminal state."""
    # Exercise both explicit close and the normal worker entry after the first commit's terminal state.
    cycle, locked, liability, ledger = closing
    # 为 close_is_idempotent_and_preserves_liability 准备 liability.return_value 场景数据
    liability.return_value = remaining
    # 逐轮处理 reset_runtime.close_cycle、reset_runtime.process_cycle，使 test_close_is_idempotent_and_preserves_liability 按声明…
    for operation in (reset_runtime.close_cycle, reset_runtime.close_cycle, reset_runtime.process_cycle):
        # 核对 operation、cycle.id、object、locked 满足 close_is_idempotent_and_preserves_liability 的预期契约
        assert await operation(object(), cycle.id, locked=locked)
    # 核对 cycle.status、remaining 满足 close_is_idempotent_and_preserves_liability 的预期契约
    assert cycle.status == ("closed_with_pending_liability" if remaining else "closed")
    # 核对 cycle.credited_quota_eq、Decimal 满足 close_is_idempotent_and_preserves_liability 的预期契约
    assert cycle.credited_quota_eq == Decimal("10")
    # 核对 cycle.expired_quota_eq、Decimal 满足 close_is_idempotent_and_preserves_liability 的预期契约
    assert cycle.expired_quota_eq == Decimal("7")
    # 核对 cycle.reservation_liability_quota_eq、remaining 满足 close_is_idempotent_and_preserves_liability 的预期契约
    assert cycle.reservation_liability_quota_eq == remaining
    # 核对 locked.projections[索引].reserved_quota_eq、Decimal、locked.projecti… 满足 close_is_idempotent_and_preserves_liabili…
    assert locked.projections[3].reserved_quota_eq == Decimal("3")
    # 核对 locked.projections[索引].available_quota_eq、locked.projections 满足 close_is_idempotent_and_preserves_liability 的预…
    assert locked.projections[3].available_quota_eq == 0
    # 核对 locked.policy.next_cycle_at、datetime 满足 close_is_idempotent_and_preserves_liability 的预期契约
    assert locked.policy.next_cycle_at == datetime(2026, 8, 9)
    # 核对 close_is_idempotent_and_preserves_liability 的调用或失败契约，防止仅返回成功而漏验副作用
    ledger.assert_awaited_once()
    # 核对 ledger.await_args.kwargs 满足 close_is_idempotent_and_preserves_liability 的预期契约
    assert ledger.await_args.kwargs["idempotency_key"] == "cycle-expiry:8"
    # 核对 close_is_idempotent_and_preserves_liability 的调用或失败契约，防止仅返回成功而漏验副作用
    liability.assert_awaited_once_with(7, 8)


async def test_worker_resumes_closing_without_credit(closing: tuple[Any, ...]) -> None:
    """A persisted closing state is a close retry, not another opening request."""
    # This is the original defect trigger: closing previously fell through into opening and credit.
    cycle, locked, _liability, ledger = closing
    # 为 worker_resumes_closing_without_credit 准备 cycle.status 场景数据
    cycle.status = "closing"
    # 核对 reset_runtime.process_cycle、cycle.id、object、locked 满足 worker_resumes_closing_without_credit 的预期契约
    assert await reset_runtime.process_cycle(object(), cycle.id, locked=locked)
    # 核对 cycle.status 满足 worker_resumes_closing_without_credit 的预期契约
    assert cycle.status == "closed_with_pending_liability"
    # 核对 cycle.credited_quota_eq、Decimal 满足 worker_resumes_closing_without_credit 的预期契约
    assert cycle.credited_quota_eq == Decimal("10")
    # 核对 ledger.await_args.kwargs 满足 worker_resumes_closing_without_credit 的预期契约
    assert ledger.await_args.kwargs["transaction_type"] == "expiry"


@pytest.mark.parametrize("state", ["scheduled", "funding_blocked", "failed", "opening"])
async def test_close_unopened_cycle_does_not_expire_account_balance(closing: tuple[Any, ...], state: str) -> None:
    """Cancelling an unfunded cycle cannot expire another period's balance or initiate funding."""
    # A scheduled period shares the account projection, but does not own its current spendable balance.
    cycle, locked, liability, ledger = closing
    # 为 close_unopened_cycle_does_not_expire_account_balance 准备 cycle.status 场景数据
    cycle.status = state
    # 为 cycle.credited_quota_eq 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
    cycle.credited_quota_eq = Decimal("0")
    # 为 liability.return_value 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
    liability.return_value = Decimal("0")
    # 核对 reset_runtime.close_cycle、cycle.id、object、locked 满足 close_unopened_cycle_does_not_expire_account_balance 的预期契约
    assert await reset_runtime.close_cycle(object(), cycle.id, locked=locked)
    # 核对 cycle.status 满足 close_unopened_cycle_does_not_expire_account_balance 的预期契约
    assert cycle.status == "closed"
    # 核对 cycle.credited_quota_eq 满足 close_unopened_cycle_does_not_expire_account_balance 的预期契约
    assert cycle.credited_quota_eq == 0
    # 核对 locked.projections[索引].available_quota_eq、Decimal、locked.project… 满足 close_unopened_cycle_does_not_expire_acco…
    assert locked.projections[3].available_quota_eq == Decimal("7")
    # 核对 close_unopened_cycle_does_not_expire_account_balance 的调用或失败契约，防止仅返回成功而漏验副作用
    ledger.assert_not_awaited()


async def test_old_active_cycle_cannot_expire_newer_balance(closing: tuple[Any, ...]) -> None:
    """Inconsistent overlapping active periods fail closed before any monetary write."""
    # All candidates were locked in account order; discovery must not silently follow another period.
    cycle, locked, liability, ledger = closing
    # 为 old_active_cycle_cannot_expire_newer_balance 准备 locked.cycles[9] 场景数据
    locked.cycles[9] = SimpleNamespace(id=9, status="active", period_start=datetime(2026, 8, 9))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 old_active_cycle_cannot_expire_newer_balance 通过
    with pytest.raises(GovernanceError, match="newer active"):
        # 等待 reset_runtime.close_cycle 完成 test_old_active_cycle_cannot_expire_newer_balance 此阶段的边界操作
        await reset_runtime.close_cycle(object(), cycle.id, locked=locked)
    # 核对 cycle.status 满足 old_active_cycle_cannot_expire_newer_balance 的预期契约
    assert cycle.status == "active"
    # 核对 old_active_cycle_cannot_expire_newer_balance 的调用或失败契约，防止仅返回成功而漏验副作用
    liability.assert_not_awaited()
    # 核对 old_active_cycle_cannot_expire_newer_balance 的调用或失败契约，防止仅返回成功而漏验副作用
    ledger.assert_not_awaited()


async def test_expiry_failure_cannot_mark_cycle_closed(closing: tuple[Any, ...]) -> None:
    """An unsuccessful ledger write propagates to the caller-owned rollback."""
    # Never mark a close complete or continue into credit when expiry persistence fails.
    cycle, locked, _liability, ledger = closing
    # 为 expiry_failure_cannot_mark_cycle_closed 准备 ledger.side_effect 场景数据
    ledger.side_effect = RuntimeError("expiry failed")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 expiry_failure_cannot_mark_cycle_closed 通过
    with pytest.raises(RuntimeError, match="expiry failed"):
        # 等待 reset_runtime.close_cycle 完成 test_expiry_failure_cannot_mark_cycle_closed 此阶段的边界操作
        await reset_runtime.close_cycle(object(), cycle.id, locked=locked)
    # 核对 cycle.status 满足 expiry_failure_cannot_mark_cycle_closed 的预期契约
    assert cycle.status == "closing"
    # 核对 cycle.credited_quota_eq、Decimal 满足 expiry_failure_cannot_mark_cycle_closed 的预期契约
    assert cycle.credited_quota_eq == Decimal("10")
    # 核对 cycle.expired_quota_eq 满足 expiry_failure_cannot_mark_cycle_closed 的预期契约
    assert cycle.expired_quota_eq == 0
    # 核对 cycle.completed_at 满足 expiry_failure_cannot_mark_cycle_closed 的预期契约
    assert cycle.completed_at is None
