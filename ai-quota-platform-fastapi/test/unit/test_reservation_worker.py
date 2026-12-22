"""Contracts for reservation expiry recovery."""

# 模块说明：实现 test_reservation_worker 的职责、边界和可观察行为。

# 装配 datetime, timedelta 依赖，使 test_reservation_worker 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 Path 依赖，使 test_reservation_worker 使用标准接口完成其职责
from pathlib import Path

# 装配 SimpleNamespace 依赖，使 test_reservation_worker 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_reservation_worker 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_reservation_worker 使用标准接口完成其职责
import pytest

# 复用真实实现 app.background.registry，避免在本模块复制其规则
from app.background.registry import get_jobs

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import reservation_worker

# 复用真实实现 app.domains.reservation_worker，避免在本模块复制其规则
from app.domains.reservation_worker import (
    _UNRESOLVED_ATTEMPT_STATUSES,
    _Candidate,
    _expire_one_reservation,
    _transition_stale_attempt,
)


# 业务意图：验证 方法 test_reservation_worker_is_scheduled_outside_application_lifespan 覆盖的业务场景、约束条件和异常边界。
def test_reservation_worker_is_scheduled_outside_application_lifespan() -> None:
    """验证 方法 test_reservation_worker_is_scheduled_outside_application_lifespan 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 read_text 获取 source，供后续业务分支继续处理。
    source = Path("app/main.py").read_text(encoding="utf-8")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "reservation_expiry_loop" not in source
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "reservation-expiry" in {schedule.name for schedule in get_jobs(settings)}


# 业务意图：封装测试场景使用的类型 _Result 状态、数据或协议替身。
class _Result:
    """封装测试场景使用的类型 _Result 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, rows=None):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.rows，作为当前流程的中间状态或输出数据。
        self.rows = rows or []

    # 业务意图：为测试场景构造 方法 scalars 所需的输入、状态或替身。
    def scalars(self):
        """为测试场景构造 方法 scalars 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 all 所需的输入、状态或替身。
    def all(self):
        """为测试场景构造 方法 all 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.rows

    # 业务意图：为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。
    def scalar_one_or_none(self):
        """为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.rows[0] if self.rows else None


# 业务意图：封装测试场景使用的类型 _Session 状态、数据或协议替身。
class _Session:
    """封装测试场景使用的类型 _Session 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, results):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 iter 获取 self.results，供后续业务分支继续处理。
        self.results = iter(results)

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return next(self.results)


# 业务意图：封装测试场景使用的类型 _Ledger 状态、数据或协议替身。
class _Ledger:
    """封装测试场景使用的类型 _Ledger 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.releases，作为当前流程的中间状态或输出数据。
        self.releases = []

    # 业务意图：为测试场景构造 方法 release_reservation 所需的输入、状态或替身。
    async def release_reservation(self, **values):
        """为测试场景构造 方法 release_reservation 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.releases.append(values)


# 业务意图：验证 方法 test_quota_expiry_skips_unknown_liability_and_uses_ledger 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_quota_expiry_skips_unknown_liability_and_uses_ledger(monkeypatch) -> None:
    """验证 方法 test_quota_expiry_skips_unknown_liability_and_uses_ledger 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 datetime 获取 now，供后续业务分支继续处理。
    now = datetime(2026, 8, 7, 12, 0)
    # 调用 SimpleNamespace 获取 unknown，供后续业务分支继续处理。
    unknown = SimpleNamespace(id=1, enterprise_id=3, request_id="unknown")
    # 调用 SimpleNamespace 获取 safe，供后续业务分支继续处理。
    safe = SimpleNamespace(
        id=2, enterprise_id=3, request_id="safe", status="active", expires_at=now, quota_account_id=4005
    )
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session([_Result([safe])])
    # The guarded liability outcomes are independently covered by real MySQL current-read tests.
    monkeypatch.setattr(reservation_worker, "_has_unresolved_quota_liability", AsyncMock(side_effect=[True, False]))
    # 为 quota_expiry_skips_unknown_liability_and_uses_ledger 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        reservation_worker,
        "SqlAlchemyGovernanceRepository",
        lambda _session: SimpleNamespace(account=AsyncMock(return_value=SimpleNamespace())),
    )
    # 调用 _Ledger 获取 ledger，供后续业务分支继续处理。
    ledger = _Ledger()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(reservation_worker, "QuotaLedgerService", lambda _repository: ledger)

    # 调用 _expire_quota_reservations 获取 changed，供后续业务分支继续处理。
    # Request ownership is independent of the liability and release decisions tested here.
    monkeypatch.setattr(
        reservation_worker, "request_row", AsyncMock(return_value=SimpleNamespace(status="upstream_running"))
    )
    # 为 quota_expiry_skips_unknown_liability_and_uses_ledger 准备 changed 场景数据
    changed = 0
    # 逐轮处理 unknown、safe，使 test_quota_expiry_skips_unknown_liability_and_uses_ledger 按声明的范围推进
    for row in (unknown, safe):
        # 推进 changed 的累计状态，让后续判定包含本轮处理结果
        changed += await _expire_one_reservation(
            session,
            reservation_worker.QuotaReservation,
            _Candidate(row.id, row.enterprise_id, row.request_id, quota_account_id=4005),
            now=now,
        )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert changed == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"dispatching", "unknown_usage"} == _UNRESOLVED_ATTEMPT_STATUSES
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ledger.releases == [
        {
            "enterprise_id": 3,
            "reservation_id": 2,
            "reason": "reservation_expired",
            "expired": True,
            "occurred_at": now,
        }
    ]


# 业务意图：验证 方法 test_window_expiry_reaches_terminal_state 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_window_expiry_reaches_terminal_state(monkeypatch) -> None:
    """验证 方法 test_window_expiry_reaches_terminal_state 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 datetime 获取 now，供后续业务分支继续处理。
    now = datetime(2026, 8, 7, 12, 0)
    # 调用 SimpleNamespace 获取 window，供后续业务分支继续处理。
    window = SimpleNamespace(
        id=10,
        enterprise_id=3,
        request_id="safe-window",
        attempt_no=1,
        status="reserved",
        released_at=None,
        expires_at=now,
        version=2,
        updated_at=None,
    )
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session([_Result([window])])
    # Missing attempts retain the old safe-release semantics under an existing parent request.
    monkeypatch.setattr(
        reservation_worker, "request_row", AsyncMock(return_value=SimpleNamespace(status="upstream_running"))
    )
    # 为 window_expiry_reaches_terminal_state 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(reservation_worker, "attempt_row", AsyncMock(return_value=None))

    # 保证内部不变量成立，避免无效状态继续传播。
    assert await _expire_one_reservation(
        session, reservation_worker.AccountWindowReservation, _Candidate(10, 3, "safe-window", 1), now=now
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert window.status == "expired"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert window.released_at == now


# 业务意图：验证 方法 test_legacy_entitlement_sweeper_is_removed 覆盖的业务场景、约束条件和异常边界。
def test_legacy_entitlement_sweeper_is_removed() -> None:
    """验证 方法 test_legacy_entitlement_sweeper_is_removed 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not hasattr(reservation_worker, "_expire_entitlement_reservations")
    # 调用 read_text 获取 source，供后续业务分支继续处理。
    source = Path("app/domains/reservation_worker.py").read_text(encoding="utf-8")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "AccountEntitlementReservation" not in source
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "budget_account_id" not in source


# 业务意图：验证 方法 test_prepared_crash_is_cancelled_before_network_and_request_fails 覆盖的业务场景、约束条件和异常边界。
def test_prepared_crash_is_cancelled_before_network_and_request_fails() -> None:
    """验证 方法 test_prepared_crash_is_cancelled_before_network_and_request_fails 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 datetime 获取 now，供后续业务分支继续处理。
    now = datetime(2026, 8, 8, 12, 0)
    # 调用 SimpleNamespace 获取 attempt，供后续业务分支继续处理。
    attempt = SimpleNamespace(
        status="prepared",
        may_have_consumed=False,
        error_code=None,
        error_summary=None,
        terminal_at=None,
    )
    # 调用 SimpleNamespace 获取 request，供后续业务分支继续处理。
    request = SimpleNamespace(
        status="reserved",
        failure_code=None,
        completed_at=None,
    )

    # 调用 _transition_stale_attempt 获取 disposition，供后续业务分支继续处理。
    disposition = _transition_stale_attempt(
        attempt,
        request,
        now=now,
        unknown_usage_sla_seconds=3600,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert disposition == "prepared_cancelled"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert attempt.status == "cancelled"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not attempt.may_have_consumed
    # 保证内部不变量成立，避免无效状态继续传播。
    assert request.status == "failed"


# 业务意图：验证 方法 test_dispatch_crash_becomes_unknown_with_durable_deadline 覆盖的业务场景、约束条件和异常边界。
def test_dispatch_crash_becomes_unknown_with_durable_deadline() -> None:
    """验证 方法 test_dispatch_crash_becomes_unknown_with_durable_deadline 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 datetime 获取 now，供后续业务分支继续处理。
    now = datetime(2026, 8, 8, 12, 0)
    # 调用 SimpleNamespace 获取 attempt，供后续业务分支继续处理。
    attempt = SimpleNamespace(
        status="dispatching",
        may_have_consumed=True,
        reconciliation_required=False,
        error_code=None,
        error_summary=None,
        unknown_usage_deadline_at=None,
        terminal_at=None,
    )
    # 调用 SimpleNamespace 获取 request，供后续业务分支继续处理。
    request = SimpleNamespace(status="upstream_running", failure_code=None)

    # 调用 _transition_stale_attempt 获取 disposition，供后续业务分支继续处理。
    disposition = _transition_stale_attempt(
        attempt,
        request,
        now=now,
        unknown_usage_sla_seconds=1800,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert disposition == "dispatch_unknown"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert attempt.status == "unknown_usage"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert attempt.reconciliation_required
    # 保证内部不变量成立，避免无效状态继续传播。
    assert attempt.unknown_usage_deadline_at == now + timedelta(minutes=30)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert request.status == "unknown_usage"


@pytest.mark.asyncio
async def test_quota_enumerated_attempt_busy_is_indeterminate(monkeypatch) -> None:
    """A skipped known attempt cannot be mistaken for an empty liability set."""
    # Only the key enumeration is ordinary; current locking failure must stop the entire item.
    session = _Session([_Result([1])])
    # 为 quota_enumerated_attempt_busy_is_indeterminate 准备 current 场景数据
    current = AsyncMock(return_value=None)
    # 为 quota_enumerated_attempt_busy_is_indeterminate 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(reservation_worker, "attempt_row", current)
    # 核对 reservation_worker._has_unresolved_quota_liability、session、_Cand… 满足 quota_enumerated_attempt_busy_is_indeterm…
    assert (
        await reservation_worker._has_unresolved_quota_liability(
            session, _Candidate(1, 3, "busy", quota_account_id=4005)
        )
        is None
    )
    # 核对 current.call_args.kwargs 满足 quota_enumerated_attempt_busy_is_indeterminate 的预期契约
    assert current.call_args.kwargs["skip_locked"] is True


@pytest.mark.asyncio
async def test_quota_changed_account_hint_never_locks_a_second_account(monkeypatch) -> None:
    """A changed reservation binding ends this item without any ledger mutation."""
    # The frozen hint guards only its own account; following a new account could reverse lock order.
    now = datetime(2026, 8, 7, 12)
    # 为 quota_changed_account_hint_never_locks_a_second_account 准备 row 场景数据
    row = SimpleNamespace(
        id=1, enterprise_id=3, request_id="moved", quota_account_id=4006, expires_at=now, status="active"
    )
    # 为 quota_changed_account_hint_never_locks_a_second_account 准备 session 场景数据
    session = _Session([_Result([row])])
    # 为 quota_changed_account_hint_never_locks_a_second_account 准备 account 场景数据
    account = AsyncMock(return_value=SimpleNamespace())
    # 为 quota_changed_account_hint_never_locks_a_second_account 准备 ledger 场景数据
    ledger = _Ledger()
    # 为 quota_changed_account_hint_never_locks_a_second_account 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        reservation_worker, "request_row", AsyncMock(return_value=SimpleNamespace(status="upstream_running"))
    )
    # 为 quota_changed_account_hint_never_locks_a_second_account 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        reservation_worker, "SqlAlchemyGovernanceRepository", lambda _session: SimpleNamespace(account=account)
    )
    # 为 quota_changed_account_hint_never_locks_a_second_account 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(reservation_worker, "_has_unresolved_quota_liability", AsyncMock(return_value=False))
    # 为 quota_changed_account_hint_never_locks_a_second_account 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(reservation_worker, "QuotaLedgerService", lambda _repository: ledger)
    # 核对 _expire_one_reservation、session、reservation_worker.QuotaReservat… 满足 quota_changed_account_hint_never_locks_a_…
    assert not await _expire_one_reservation(
        session, reservation_worker.QuotaReservation, _Candidate(1, 3, "moved", quota_account_id=4005), now=now
    )
    # 核对 account.await_count、account.call_args.args 满足 quota_changed_account_hint_never_locks_a_second_account 的预期契约
    assert account.await_count == 1 and account.call_args.args == (3, 4005)
    # 核对 ledger.releases 满足 quota_changed_account_hint_never_locks_a_second_account 的预期契约
    assert ledger.releases == []


@pytest.mark.asyncio
async def test_prepared_empty_resource_set_issues_no_update() -> None:
    """An empty current request resource set cannot take a missing-range UPDATE lock."""
    # A second execute would exhaust this result queue and fail the test.
    session = _Session([_Result([])])
    # 等待 reservation_worker._expire_prepared_resource_rows 完成 test_prepared_empty_resource_set_issues_no_update 此阶段的边界操作
    await reservation_worker._expire_prepared_resource_rows(
        session,
        reservation_worker.QuotaReservation,
        filters=(reservation_worker.QuotaReservation.request_id == "empty",),
        values={"expires_at": datetime(2026, 8, 7, 12)},
    )


# 验证 accounting_pending_never_releases_financial_responsibility 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "model",
    [
        reservation_worker.QuotaReservation,
        reservation_worker.ProviderUsageCapReservation,
        reservation_worker.AccountWindowReservation,
    ],
)
async def test_accounting_pending_never_releases_financial_responsibility(model, monkeypatch):
    # 为 accounting_pending_never_releases_financial_responsibility 准备 request 场景数据
    request = SimpleNamespace(status="accounting_pending")
    # 为 accounting_pending_never_releases_financial_responsibility 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(reservation_worker, "request_row", AsyncMock(return_value=request))
    # 为 accounting_pending_never_releases_financial_responsibility 准备 db 场景数据
    db = SimpleNamespace(execute=AsyncMock(side_effect=AssertionError("must not lock or release pending reservation")))
    # 核对 _expire_one_reservation、db、model、_Candidate、datetime.now 满足 accounting_pending_never_releases_financial_respon…
    assert not await _expire_one_reservation(
        db, model, _Candidate(1, 7, "pending", attempt_no=1, quota_account_id=3), now=datetime.now()
    )
    # 核对 accounting_pending_never_releases_financial_responsibility 的调用或失败契约，防止仅返回成功而漏验副作用
    db.execute.assert_not_awaited()
