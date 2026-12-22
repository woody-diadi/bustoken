"""覆盖测试模块 test be08 cycle persistence matrix 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_cycle_persistence_matrix 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 UTC, datetime, timedelta 依赖，使 test_be08_cycle_persistence_matrix 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_be08_cycle_persistence_matrix 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_be08_cycle_persistence_matrix 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_be08_cycle_persistence_matrix 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_be08_cycle_persistence_matrix 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.governance，避免在本模块复制其规则
from app.domains.governance import reset_runtime

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import GovernanceError

# Financial branch tests receive an already-acquired lock context; real SQL tests cover discovery/locking.
from app.domains.governance.cycle_locks import CycleLocation, CycleLocks

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 8, tzinfo=UTC)


# 业务意图：封装测试场景使用的类型 _Session 状态、数据或协议替身。
class _Session:
    """封装测试场景使用的类型 _Session 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, *, scalars=(), rows=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.scalars，供后续业务分支继续处理。
        self.scalars = list(scalars)
        # 调用 list 获取 self.rows，供后续业务分支继续处理。
        self.rows = list(rows)

    # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
    async def scalar(self, _statement):
        """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.scalars.pop(0) if self.scalars else None

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Result(self.rows.pop(0) if self.rows else [])


# 业务意图：为测试场景构造 方法 _repository 所需的输入、状态或替身。
def _repository(**values):
    """为测试场景构造 方法 _repository 所需的输入、状态或替身。"""
    # 准备 defaults，作为当前流程的中间状态或输出数据。
    defaults = {
        "policy": AsyncMock(),
        "account": AsyncMock(),
        "projection": AsyncMock(),
        "waiting_ticket": AsyncMock(),
        "next_wait_sequence": AsyncMock(return_value=1),
        "pending_unknown_attempts": AsyncMock(return_value=[]),
        "add": lambda value: None,
        "flush": AsyncMock(),
        "active_cycle": AsyncMock(),
        "database_time": AsyncMock(return_value=NOW.replace(tzinfo=None)),
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    defaults.update(values)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(**defaults)


# 业务意图：为测试场景构造 方法 _policy 所需的输入、状态或替身。
def _policy(**values):
    """为测试场景构造 方法 _policy 所需的输入、状态或替身。"""
    # 准备 defaults，作为当前流程的中间状态或输出数据。
    defaults = {
        "id": 4,
        "enterprise_id": 7,
        "quota_account_id": 3,
        "funding_quota_account_id": None,
        "period_type": "daily",
        "timezone": "UTC",
        "anchor_hour": 0,
        "anchor_minute": 0,
        "anchor_day": None,
        "anchor_weekday": None,
        "anchor_month": None,
        "custom_rrule": None,
        "allocation_quota_eq": Decimal("10"),
        "queue_enabled": True,
        "last_cycle_at": None,
        "next_cycle_at": None,
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    defaults.update(values)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(**defaults)


# 业务意图：为测试场景构造 方法 _cycle 所需的输入、状态或替身。
def _cycle(**values):
    """为测试场景构造 方法 _cycle 所需的输入、状态或替身。"""
    # 准备 defaults，作为当前流程的中间状态或输出数据。
    defaults = {
        "id": 8,
        "enterprise_id": 7,
        "policy_id": 4,
        "quota_account_id": 3,
        "status": "scheduled",
        "cycle_key": "daily-8",
        "started_at": None,
        "completed_at": None,
        "period_start": datetime(2026, 8, 8),
        "period_end": datetime(2026, 8, 9),
        "credited_quota_eq": Decimal("0"),
        "expired_quota_eq": Decimal("0"),
        "reservation_liability_quota_eq": Decimal("0"),
        "released_after_close_quota_eq": Decimal("0"),
        "late_settled_quota_eq": Decimal("0"),
        "error_code": None,
        "error_message": None,
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    defaults.update(values)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(**defaults)


async def _process_cycle(db, cycle_id):
    """Build the acquired current rows expected by the financial state-machine tests."""
    # These test doubles describe finance branches, not actual database lock acquisition.
    repo = reset_runtime.SqlAlchemyGovernanceRepository(db)
    # 为 _process_cycle 准备 cycle 场景数据
    cycle = await db.scalar(None)
    # 核对 cycle 满足 _process_cycle 的预期契约
    assert cycle is not None
    # 为 _process_cycle 准备 policy 场景数据
    policy = await repo.policy(cycle.enterprise_id, cycle.policy_id, lock=True)
    # 为 _process_cycle 准备 account 场景数据
    account = await repo.account(cycle.enterprise_id, cycle.quota_account_id, lock=True)
    # 核对 policy、account 满足 _process_cycle 的预期契约
    assert policy is not None and account is not None
    # 为 _process_cycle 准备 accounts 场景数据
    accounts = {account.id: account}
    # 为 _process_cycle 准备 projections 场景数据
    projections = {account.id: await repo.projection(cycle.enterprise_id, account.id, lock=True, create=True)}
    # 依据 policy.funding_quota_account_id、cycle.status 区分处理路径，保证 _process_cycle 只执行适用分支
    if policy.funding_quota_account_id and cycle.status not in {"active", "closed", "closed_with_pending_liability"}:
        # 为 _process_cycle 准备 funding 场景数据
        funding = await repo.account(cycle.enterprise_id, policy.funding_quota_account_id, lock=True)
        # 依据 funding 区分处理路径，保证 _process_cycle 只执行适用分支
        if funding is not None:
            # 为 _process_cycle 准备 accounts[funding.id] 场景数据
            accounts[funding.id] = funding
            # 为 _process_cycle 准备 projections[funding.id] 场景数据
            projections[funding.id] = await repo.projection(cycle.enterprise_id, funding.id, lock=True, create=True)
    # Existing scalar fixtures list predecessor then liability; only liability remains a SUM query.
    cycles = {cycle.id: cycle}
    # 依据 db.scalars、hasattr 区分处理路径，保证 _process_cycle 只执行适用分支
    if db.scalars and (db.scalars[0] is None or hasattr(db.scalars[0], "period_end")):
        # 为 _process_cycle 准备 previous 场景数据
        previous = db.scalars.pop(0)
        # 依据 previous 区分处理路径，保证 _process_cycle 只执行适用分支
        if previous is not None:
            # 为 _process_cycle 准备 cycles[previous.id] 场景数据
            cycles[previous.id] = previous
    # 为 _process_cycle 准备 locked 场景数据
    locked = CycleLocks(
        CycleLocation(cycle.enterprise_id, policy.id, account.id, policy.funding_quota_account_id),
        policy,
        accounts,
        projections,
        cycles,
    )
    # 将 reset_runtime.process_cycle、db、cycle_id、locked 交还调用方，作为 _process_cycle 的处理结果
    return await reset_runtime.process_cycle(db, cycle_id, locked=locked)


async def _create_cycle(db, *, enterprise_id, policy_id, at=None):
    """Supply the policy row while keeping create/idempotency assertions focused."""
    # Lock acquisition errors are separately covered by real SQL context tests.
    repo = reset_runtime.SqlAlchemyGovernanceRepository(db)
    # 为 _create_cycle 准备 policy 场景数据
    policy = await repo.policy(enterprise_id, policy_id, lock=True)
    # 核对 policy 满足 _create_cycle 的预期契约
    assert policy is not None
    # 为 _create_cycle 准备 locked 场景数据
    locked = CycleLocks(
        CycleLocation(enterprise_id, policy_id, policy.quota_account_id, policy.funding_quota_account_id),
        policy,
        {},
        {},
    )
    # 为 _create_cycle 准备 existing 场景数据
    existing = await db.scalar(None)
    # 依据 existing 区分处理路径，保证 _create_cycle 只执行适用分支
    if existing is not None:
        # 为 _create_cycle 准备 existing.cycle_key 场景数据
        existing.cycle_key = reset_runtime._cycle_key(policy.id, *reset_runtime.cycle_bounds(policy, at))
        # 为 _create_cycle 准备 locked.cycles[existing.id] 场景数据
        locked.cycles[existing.id] = existing
    # 将 reset_runtime.create_cycle、db、enterprise_id、policy_id… 交还调用方，作为 _create_cycle 的处理结果
    return await reset_runtime.create_cycle(db, enterprise_id=enterprise_id, policy_id=policy_id, at=at, locked=locked)


@pytest.fixture(autouse=True)
def cycle_rows_are_already_locked(monkeypatch):
    """Keep this old matrix focused on financial branches after explicit lock acquisition."""
    # Dedicated SQL tests validate the actual helper; here existing rows are supplied above.
    monkeypatch.setattr(reset_runtime, "lock_cycle_rows", AsyncMock())


# 业务意图：验证 方法 test_create_cycle_is_idempotent_and_persists_schedule 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_create_cycle_is_idempotent_and_persists_schedule(monkeypatch) -> None:
    """验证 方法 test_create_cycle_is_idempotent_and_persists_schedule 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _policy 获取 policy，供后续业务分支继续处理。
    policy = _policy()
    # 准备 added，作为当前流程的中间状态或输出数据。
    added = []
    # 调用 _repository 获取 repository，供后续业务分支继续处理。
    repository = _repository(
        policy=AsyncMock(return_value=policy),
        add=added.append,
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(reset_runtime, "SqlAlchemyGovernanceRepository", lambda _db: repository)
    # 调用 create_cycle 获取 created，供后续业务分支继续处理。
    created = await _create_cycle(_Session(), enterprise_id=7, policy_id=4, at=NOW)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert created.status == "scheduled"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert created.period_start == datetime(2026, 8, 8)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert added == [created]
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    repository.flush.assert_awaited_once()

    # 调用 _cycle 获取 existing，供后续业务分支继续处理。
    existing = _cycle()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await _create_cycle(_Session(scalars=[existing]), enterprise_id=7, policy_id=4, at=NOW) is existing


# 业务意图：验证 方法 test_process_cycle_dependency_and_funding_guards 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_process_cycle_dependency_and_funding_guards(monkeypatch) -> None:
    """验证 方法 test_process_cycle_dependency_and_funding_guards 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _cycle 获取 cycle，供后续业务分支继续处理。
    cycle = _cycle()
    # Discovery/dependency failures moved to real SQL lock-context tests; this matrix covers funding decisions.
    repository = _repository()
    # 为 process_cycle_dependency_and_funding_guards 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(reset_runtime, "SqlAlchemyGovernanceRepository", lambda _db: repository)
    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(id=3, status="active", scope_type="department", parent_quota_account_id=None)
    # 调用 AsyncMock 获取 repository.policy，供后续业务分支继续处理。
    repository.policy = AsyncMock(return_value=_policy())
    # 调用 AsyncMock 获取 repository.account，供后续业务分支继续处理。
    repository.account = AsyncMock(return_value=account)
    # 调用 AsyncMock 获取 repository.projection，供后续业务分支继续处理。
    repository.projection = AsyncMock(return_value=SimpleNamespace(available_quota_eq=Decimal("1")))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await _process_cycle(_Session(scalars=[cycle]), cycle.id) is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cycle.error_code == "funding_account_required"

    # 调用 SimpleNamespace 获取 funding，供后续业务分支继续处理。
    funding = SimpleNamespace(id=2, status="disabled")
    # 调用 _policy 获取 policy，供后续业务分支继续处理。
    policy = _policy(funding_quota_account_id=2)
    # 调用 AsyncMock 获取 repository.policy，供后续业务分支继续处理。
    repository.policy = AsyncMock(return_value=policy)
    # 调用 AsyncMock 获取 repository.account，供后续业务分支继续处理。
    repository.account = AsyncMock(side_effect=[account, funding])
    # 准备 cycle.status，作为当前流程的中间状态或输出数据。
    cycle.status = "scheduled"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await _process_cycle(_Session(scalars=[cycle]), cycle.id) is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cycle.error_code == "quota_account_inactive"
    assert not policy.enabled
    funding.status, policy.enabled, cycle.status = "active", True, "scheduled"
    repository.account = AsyncMock(side_effect=[account, funding])
    assert await _process_cycle(_Session(scalars=[cycle]), cycle.id) is False
    assert cycle.error_code == "funding_parent_invalid"


# 业务意图：验证 方法 test_process_cycle_closes_previous_settles_and_releases_waiters 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_process_cycle_closes_previous_settles_and_releases_waiters(monkeypatch) -> None:
    """验证 方法 test_process_cycle_closes_previous_settles_and_releases_waiters 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _cycle 获取 cycle，供后续业务分支继续处理。
    cycle = _cycle(status="funding_blocked")
    # 调用 _cycle 获取 previous，供后续业务分支继续处理。
    previous = _cycle(id=7, status="active", period_start=datetime(2026, 8, 7), period_end=datetime(2026, 8, 8))
    # 调用 _policy 获取 policy，供后续业务分支继续处理。
    policy = _policy(funding_quota_account_id=2)
    # 调用 SimpleNamespace 获取 funding，供后续业务分支继续处理。
    funding = SimpleNamespace(id=2, status="active")
    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(id=3, status="active", scope_type="department", parent_quota_account_id=2)
    # 调用 SimpleNamespace 获取 target_projection，供后续业务分支继续处理。
    target_projection = SimpleNamespace(available_quota_eq=Decimal("4"))
    # 调用 SimpleNamespace 获取 funding_projection，供后续业务分支继续处理。
    funding_projection = SimpleNamespace(available_quota_eq=Decimal("100"))
    # 调用 _repository 获取 repository，供后续业务分支继续处理。
    repository = _repository(
        policy=AsyncMock(return_value=policy),
        account=AsyncMock(side_effect=[account, funding]),
        projection=AsyncMock(side_effect=[target_projection, funding_projection]),
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(reset_runtime, "SqlAlchemyGovernanceRepository", lambda _db: repository)
    # 调用 AsyncMock 获取 expire，供后续业务分支继续处理。
    expire = AsyncMock()
    # 调用 AsyncMock 获取 post，供后续业务分支继续处理。
    post = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(reset_runtime, "_expire_old_available", expire)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        reset_runtime,
        "QuotaLedgerService",
        lambda _repository: SimpleNamespace(post_transaction=post),
    )
    # 准备 waiting，作为当前流程的中间状态或输出数据。
    waiting = [SimpleNamespace(state="waiting", released_to_quota_cycle_id=None, released_at=None)]
    # 调用 process_cycle 获取 result，供后续业务分支继续处理。
    result = await _process_cycle(_Session(scalars=[cycle, previous, Decimal("2")], rows=[waiting]), cycle.id)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert previous.status == "closed_with_pending_liability"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cycle.status == "active"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cycle.credited_quota_eq == Decimal("10.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert waiting[0].state == "released"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert waiting[0].released_to_quota_cycle_id == cycle.id
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    expire.assert_awaited_once()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert post.await_args.kwargs["transaction_type"] == "allocation"


# 业务意图：验证 方法 test_waiting_request_idempotency_and_cycle_gate 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_waiting_request_idempotency_and_cycle_gate(monkeypatch) -> None:
    """验证 方法 test_waiting_request_idempotency_and_cycle_gate 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 existing，供后续业务分支继续处理。
    existing = SimpleNamespace(request_payload_hash="same")
    # 调用 _repository 获取 repository，供后续业务分支继续处理。
    repository = _repository(waiting_ticket=AsyncMock(return_value=existing))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(reset_runtime, "SqlAlchemyGovernanceRepository", lambda _db: repository)
    # 调用 dict 获取 values，供后续业务分支继续处理。
    values = dict(
        enterprise_id=7,
        quota_cycle_id=8,
        request_id="req-1",
        access_key_id=11,
        quota_account_id=3,
        quota_account_version=2,
        request_metadata={"protocol": "openai_chat"},
        request_payload_hash="same",
        deadline_at=NOW + timedelta(minutes=1),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await reset_runtime.create_waiting_request(_Session(), **values) is existing
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError, match="payload changed"):
        # 调用 create_waiting_request 完成当前阶段的外部交互或状态处理。
        await reset_runtime.create_waiting_request(_Session(), **{**values, "request_payload_hash": "changed"})

    # 准备 added，作为当前流程的中间状态或输出数据。
    added = []
    # 调用 AsyncMock 获取 repository.waiting_ticket，供后续业务分支继续处理。
    repository.waiting_ticket = AsyncMock(return_value=None)
    # 准备 repository.add，作为当前流程的中间状态或输出数据。
    repository.add = added.append
    # 调用 create_waiting_request 获取 ticket，供后续业务分支继续处理。
    ticket = await reset_runtime.create_waiting_request(_Session(), **values)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ticket.sequence_no == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert added == [ticket]

    # 调用 SimpleNamespace 获取 closing，供后续业务分支继续处理。
    closing = SimpleNamespace(id=8, policy_id=4, quota_account_id=3, status="closing")
    # 调用 AsyncMock 获取 repository.active_cycle，供后续业务分支继续处理。
    repository.active_cycle = AsyncMock(return_value=closing)
    # 调用 AsyncMock 获取 repository.policy，供后续业务分支继续处理。
    repository.policy = AsyncMock(return_value=_policy(queue_enabled=False))
    # 调用 QuotaCycleGate 获取 gate，供后续业务分支继续处理。
    gate = reset_runtime.QuotaCycleGate(SimpleNamespace())
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError, match="closing"):
        # 调用 ensure_open 完成当前阶段的外部交互或状态处理。
        await gate.ensure_open(
            _Session(scalars=[_policy(queue_enabled=False), closing]),
            **{key: values[key] for key in values if key != "quota_cycle_id"},
        )


# 业务意图：验证 方法 test_unknown_usage_deadline_creates_estimate_and_accounts 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_unknown_usage_deadline_creates_estimate_and_accounts(monkeypatch) -> None:
    """验证 方法 test_unknown_usage_deadline_creates_estimate_and_accounts 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 attempt，供后续业务分支继续处理。
    attempt = SimpleNamespace(
        enterprise_id=7,
        request_id="request-unknown",
        attempt_no=1,
        usage_quality=None,
        status=None,
        reconciliation_required=False,
        # 截止估算也推进真实模型版本，旧恢复领取随后必须失效。
        version=3,
    )
    # 调用 SimpleNamespace 获取 request_row，供后续业务分支继续处理。
    request_row = SimpleNamespace(
        accumulated_quota_eq=Decimal("1"), status=None, accounted_at=None, completed_at=None, version=2
    )
    # 调用 SimpleNamespace 获取 reservation，供后续业务分支继续处理。
    reservation = SimpleNamespace(enterprise_id=7, id=5)
    # 调用 _repository 获取 repository，供后续业务分支继续处理。
    # Discovery returns scalar hints; a current claim supplies the models used by the business assertions.
    repository = _repository(
        pending_unknown_attempts=AsyncMock(return_value=[(7, "request-unknown", 1, 5)]),
        claim_unknown_attempt=AsyncMock(return_value=(attempt, request_row, reservation)),
    )
    # 调用 AsyncMock 获取 settle，供后续业务分支继续处理。
    settle = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(reset_runtime, "SqlAlchemyGovernanceRepository", lambda _db: repository)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        reset_runtime,
        "QuotaLedgerService",
        lambda _repository: SimpleNamespace(settle=settle),
    )
    # 调用 process_unknown_usage_deadlines 获取 count，供后续业务分支继续处理。
    # This branch test stubs transaction mechanics; real SQL regressions cover commit/rollback ownership.
    db = AsyncMock()
    # 为 unknown_usage_deadline_creates_estimate_and_accounts 准备 db.__aenter__.return_value 场景数据
    db.__aenter__.return_value = db
    # 为 test_unknown_usage_deadline_creates_estimate_and_accounts 绑定 db.begin 回调，使后续调用复用同一处理规则
    db.begin = lambda: db
    # 为 unknown_usage_deadline_creates_estimate_and_accounts 准备 count 场景数据
    from app.domains.accounting.gateway_production import SqlAlchemyGatewayLifecycle

    limits = AsyncMock()
    monkeypatch.setattr(SqlAlchemyGatewayLifecycle, "settle_attempt_limits", limits)
    count = await reset_runtime.process_unknown_usage_deadlines(
        lambda: db, estimated_fact_factory=AsyncMock(return_value=(6, Decimal("2"))), now=NOW
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert count == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert attempt.usage_quality == "estimated"
    assert attempt.settlement_status == "completed"
    limits.assert_awaited_once_with(db, attempt, confirmed_quota_eq=Decimal("2"), at=NOW, quality="estimated")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert request_row.accumulated_quota_eq == Decimal("3")
    # 估算写入不能沿用原领取版本。
    assert attempt.version == 4 and request_row.version == 3
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    settle.assert_awaited_once()


# 业务意图：验证 方法 test_additional_custom_cycle_validation_is_fail_closed 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize(
    "rrule",
    [
        "FREQ=DAILY;INTERVAL=not-a-number",
        "FREQ=MONTHLY;BYMONTHDAY=1,2",
        "FREQ=MONTHLY;BYMONTHDAY=not-a-number",
        "FREQ=DAILY;BYMONTHDAY=1",
    ],
)
def test_additional_custom_cycle_validation_is_fail_closed(rrule) -> None:
    """验证 方法 test_additional_custom_cycle_validation_is_fail_closed 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError):
        # 调用 validate_cycle_policy 完成当前阶段的外部交互或状态处理。
        reset_runtime.validate_cycle_policy(
            _policy(
                period_type="custom",
                custom_rrule=rrule,
            )
        )


# 业务意图：验证 方法 test_additional_standard_cycle_validation_is_fail_closed 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize(
    "values",
    [
        {"anchor_hour": 24},
        {"anchor_minute": 60},
        {"anchor_weekday": 7},
        {"custom_rrule": "FREQ=DAILY"},
    ],
)
def test_additional_standard_cycle_validation_is_fail_closed(values) -> None:
    """验证 方法 test_additional_standard_cycle_validation_is_fail_closed 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError):
        # 调用 validate_cycle_policy 完成当前阶段的外部交互或状态处理。
        reset_runtime.validate_cycle_policy(_policy(period_type="weekly", **values))


# 业务意图：验证 方法 test_cycle_active_funding_blocked_and_queue_gate_edges 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_cycle_active_funding_blocked_and_queue_gate_edges(monkeypatch) -> None:
    """验证 方法 test_cycle_active_funding_blocked_and_queue_gate_edges 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(id=3, status="active", scope_type="department", parent_quota_account_id=2)
    # 调用 SimpleNamespace 获取 funding，供后续业务分支继续处理。
    funding = SimpleNamespace(id=2, status="active")
    # 调用 _policy 获取 policy，供后续业务分支继续处理。
    policy = _policy(funding_quota_account_id=2)
    # 调用 _repository 获取 repository，供后续业务分支继续处理。
    repository = _repository(
        policy=AsyncMock(return_value=policy),
        account=AsyncMock(side_effect=[account, funding]),
        projection=AsyncMock(
            side_effect=[
                SimpleNamespace(available_quota_eq=Decimal("0")),
                SimpleNamespace(available_quota_eq=Decimal("9")),
            ]
        ),
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(reset_runtime, "SqlAlchemyGovernanceRepository", lambda _db: repository)
    # 调用 _cycle 获取 blocked，供后续业务分支继续处理。
    blocked = _cycle()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await _process_cycle(_Session(scalars=[blocked]), blocked.id) is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert blocked.status == "funding_blocked"

    # 调用 AsyncMock 获取 repository.account，供后续业务分支继续处理。
    repository.account = AsyncMock(return_value=SimpleNamespace(id=3, status="active", scope_type="enterprise"))
    # 调用 AsyncMock 获取 repository.projection，供后续业务分支继续处理。
    repository.projection = AsyncMock(return_value=SimpleNamespace(available_quota_eq=Decimal("0")))
    # 调用 _cycle 获取 active，供后续业务分支继续处理。
    active = _cycle(status="active")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await _process_cycle(_Session(scalars=[active]), active.id) is True

    # 调用 SimpleNamespace 获取 cycle，供后续业务分支继续处理。
    cycle = SimpleNamespace(id=8, policy_id=4, quota_account_id=3, status="closing")
    # 调用 AsyncMock 获取 repository.active_cycle，供后续业务分支继续处理。
    repository.active_cycle = AsyncMock(return_value=cycle)
    # 调用 AsyncMock 获取 repository.policy，供后续业务分支继续处理。
    repository.policy = AsyncMock(return_value=None)
    # 调用 QuotaCycleGate 获取 gate，供后续业务分支继续处理。
    gate = reset_runtime.QuotaCycleGate(SimpleNamespace())
    # 调用 dict 获取 gate_values，供后续业务分支继续处理。
    gate_values = dict(
        enterprise_id=7,
        quota_account_id=3,
        access_key_id=11,
        request_id="req-1",
        quota_account_version=2,
        request_metadata={},
        request_payload_hash="hash",
        deadline_at=NOW + timedelta(minutes=1),
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError, match="policy is missing"):
        # 调用 ensure_open 完成当前阶段的外部交互或状态处理。
        await gate.ensure_open(_Session(scalars=[repository.policy.return_value, cycle]), **gate_values)

    # 调用 AsyncMock 获取 repository.policy，供后续业务分支继续处理。
    repository.policy = AsyncMock(return_value=_policy(queue_enabled=True))
    # 调用 SimpleNamespace 获取 ticket，供后续业务分支继续处理。
    ticket = SimpleNamespace(id=10)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(reset_runtime, "create_waiting_request", AsyncMock(return_value=ticket))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await gate.ensure_open(_Session(scalars=[repository.policy.return_value, cycle]), **gate_values) is ticket


# 业务意图：验证 方法 test_enterprise_cycle_credit_expiry_and_gate_query 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_enterprise_cycle_credit_expiry_and_gate_query(monkeypatch) -> None:
    """验证 方法 test_enterprise_cycle_credit_expiry_and_gate_query 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _cycle 获取 cycle，供后续业务分支继续处理。
    cycle = _cycle()
    # 调用 _policy 获取 policy，供后续业务分支继续处理。
    policy = _policy(funding_quota_account_id=None)
    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(id=3, status="active", scope_type="enterprise", parent_quota_account_id=None)
    # 调用 SimpleNamespace 获取 projection，供后续业务分支继续处理。
    projection = SimpleNamespace(available_quota_eq=Decimal("0"))
    # 调用 _repository 获取 repository，供后续业务分支继续处理。
    repository = _repository(
        policy=AsyncMock(return_value=policy),
        account=AsyncMock(return_value=account),
        projection=AsyncMock(return_value=projection),
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(reset_runtime, "SqlAlchemyGovernanceRepository", lambda _db: repository)
    # 调用 AsyncMock 获取 post，供后续业务分支继续处理。
    post = AsyncMock(return_value=SimpleNamespace(id=1))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        reset_runtime,
        "QuotaLedgerService",
        lambda _repository: SimpleNamespace(post_transaction=post),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await _process_cycle(_Session(scalars=[cycle, None]), cycle.id) is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert post.await_args.kwargs["transaction_type"] == "period_credit"

    # 调用 _cycle 获取 previous，供后续业务分支继续处理。
    previous = _cycle(id=7)
    # 调用 Decimal 获取 previous.expired_quota_eq，供后续业务分支继续处理。
    previous.expired_quota_eq = Decimal("0")
    # 调用 _expire_old_available 完成当前阶段的外部交互或状态处理。
    await reset_runtime._expire_old_available(
        _Session(),
        cycle=previous,
        account=account,
        projection=projection,
        amount=Decimal("3"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert previous.expired_quota_eq == Decimal("3.000000000000")

    # 业务意图：封装测试场景使用的类型 _ContextSession 状态、数据或协议替身。
    class _ContextSession(_Session):
        """封装测试场景使用的类型 _ContextSession 状态、数据或协议替身。"""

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

    # 调用 AsyncMock 获取 repository.active_cycle，供后续业务分支继续处理。
    repository.active_cycle = AsyncMock(return_value=SimpleNamespace(status="closing"))
    # 调用 QuotaCycleGate 获取 gate，供后续业务分支继续处理。
    gate = reset_runtime.QuotaCycleGate(lambda: _ContextSession())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await gate.is_closing(7, 3) is True
