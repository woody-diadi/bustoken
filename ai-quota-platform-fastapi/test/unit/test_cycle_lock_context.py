"""Real SQL checks for cycle discovery, current binding guards, and atomic creation."""

# Isolated SQLite verifies state semantics; the var MySQL barrier runner verifies actual row locks.
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 test_cycle_lock_context 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any 依赖，使 test_cycle_lock_context 使用标准接口完成其职责
from typing import Any

# 装配 pytest 依赖，使 test_cycle_lock_context 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Integer, MetaData, delete, event, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# 复用真实实现 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import GovernanceError

# 复用真实实现 app.domains.governance.cycle_locks，避免在本模块复制其规则
from app.domains.governance.cycle_locks import discover_cycle, lock_cycle_accounts, lock_cycle_rows

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaAccount, QuotaBalanceProjection, QuotaCycle, QuotaCyclePolicy

# 复用真实实现 app.domains.governance.reset_runtime，避免在本模块复制其规则
from app.domains.governance.reset_runtime import QuotaCycleGate, create_cycle, process_cycle

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise


@pytest.fixture
async def cycles(tmp_path, monkeypatch):
    from unittest.mock import AsyncMock

    from app.domains.governance.repository import SqlAlchemyGovernanceRepository

    monkeypatch.setattr(SqlAlchemyGovernanceRepository, "database_time", AsyncMock(return_value=datetime(2026, 9, 1)))
    """Use separate connections so discovery and concurrent writes cannot share identity maps."""
    # Clone only test metadata; integer IDs enable SQLite's equivalent auto-increment behavior.
    metadata = MetaData()
    # 逐轮处理 Base.metadata.tables.values，使 cycles 按声明的范围推进
    for table in Base.metadata.tables.values():
        # 调用 table.to_metadata 完成 cycles 此阶段的边界操作
        table.to_metadata(metadata)
    # 为 cycles 准备 names 场景数据
    names = (
        "enterprises",
        "quota_accounts",
        "quota_balance_projections",
        "quota_cycle_policies",
        "quota_cycles",
        "gateway_requests",
        "quota_cycle_waiting_requests",
    )
    # 逐轮处理 names，使 cycles 按声明的范围推进
    for name in names:
        # 为 cycles 准备 metadata.tables[name].c.id.type 场景数据
        metadata.tables[name].c.id.type = Integer()
    # 为 cycles 准备 engine 场景数据
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'cycles.db'}")

    @event.listens_for(engine.sync_engine, "connect")
    def functions(connection, _record):
        """Provide the check-constraint arithmetic used by production metadata."""
        # SQLite does not supply the MySQL scalar GREATEST function.
        connection.create_function("GREATEST", -1, max)
        # 调用 connection.create_function 完成 functions 此阶段的边界操作
        connection.create_function("CHAR_LENGTH", 1, len)

    # 为 cycles 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        async with engine.begin() as connection:
            # 逐轮处理 names，使 cycles 按声明的范围推进
            for name in names:
                # 等待 connection.run_sync 完成 cycles 此阶段的边界操作
                await connection.run_sync(metadata.tables[name].create)
        # A lower-ID funding account tests the same ordering used by the real ledger.
        async with sessions() as db, db.begin():
            # 调用 db.add_all 完成 cycles 此阶段的边界操作
            db.add_all(
                [
                    Enterprise(id=7, name="Cycle fixture", code="cycle-fixture", is_active=True),
                    QuotaAccount(
                        id=2,
                        enterprise_id=7,
                        code="root",
                        name="Root",
                        scope_type="enterprise",
                        subject_key="enterprise:7",
                    ),
                    QuotaAccount(
                        id=3,
                        enterprise_id=7,
                        code="dept",
                        name="Dept",
                        scope_type="department",
                        subject_key="department:3",
                        department_id=3,
                        parent_quota_account_id=2,
                    ),
                    QuotaBalanceProjection(id=2, enterprise_id=7, quota_account_id=2),
                    QuotaBalanceProjection(id=3, enterprise_id=7, quota_account_id=3),
                    QuotaCyclePolicy(
                        id=4,
                        enterprise_id=7,
                        quota_account_id=3,
                        funding_quota_account_id=2,
                        period_type="daily",
                        timezone="UTC",
                        calendar_rule_version="v1",
                        allocation_quota_eq=Decimal(0),
                    ),
                ]
            )
        # 向调用方逐项交付 sessions
        yield sessions
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Dispose after all sessions finish; the owned temporary path is cleaned by pytest.
        await engine.dispose()


@pytest.mark.asyncio
async def test_create_process_share_one_atomic_transaction(cycles):
    """A rollback removes the newly-created cycle together with its state transition."""
    # End discovery before acquiring either target or funding locks.
    async with cycles() as db:
        # 为 create_process_share_one_atomic_transaction 准备 location 场景数据
        location = await discover_cycle(db, enterprise_id=7, policy_id=4)
        # 回滚事务，撤销尚未提交的数据库变更
        await db.rollback()
        # 为 create_process_share_one_atomic_transaction 准备 locked 场景数据
        locked = await lock_cycle_accounts(db, location)
        # 核对 list、locked.accounts 满足 create_process_share_one_atomic_transaction 的预期契约
        assert list(locked.accounts) == [2, 3]
        # 为 create_process_share_one_atomic_transaction 准备 cycle 场景数据
        cycle = await create_cycle(db, enterprise_id=7, policy_id=4, locked=locked, at=datetime(2026, 9, 1, tzinfo=UTC))
        # 核对 process_cycle、db、cycle.id、locked 满足 create_process_share_one_atomic_transaction 的预期契约
        assert await process_cycle(db, cycle.id, locked=locked)
        # 核对 cycle.status 满足 create_process_share_one_atomic_transaction 的预期契约
        assert cycle.status == "active"
        # 回滚事务，撤销尚未提交的数据库变更
        await db.rollback()
    # No intermediate create commit may survive a failed financial operation.
    async with cycles() as db:
        # 核对 Await.all、db.scalars、select、QuotaCycle 满足 create_process_share_one_atomic_transaction 的预期契约
        assert (await db.scalars(select(QuotaCycle))).all() == []


@pytest.mark.asyncio
@pytest.mark.parametrize("field,value", [("quota_account_id", 2), ("funding_quota_account_id", None)])
async def test_binding_drift_never_chases_another_account(cycles, field, value):
    """A changed policy binding aborts instead of obtaining an additional out-of-order lock."""
    # Simulate a committed change between scalar discovery and the new write transaction.
    async with cycles() as db:
        # 为 binding_drift_never_chases_another_account 准备 location 场景数据
        location = await discover_cycle(db, enterprise_id=7, policy_id=4)
    # 将数据库操作限定在 cycles(), writer.begin() 的生命周期内，由上下文完成退出处理
    async with cycles() as writer, writer.begin():
        # 等待 writer.execute 完成 test_binding_drift_never_chases_another_account 此阶段的边界操作
        await writer.execute(update(QuotaCyclePolicy).where(QuotaCyclePolicy.id == 4).values({field: value}))
    # 把资源使用限定在 cycles() 内，退出时交还上下文管理器收尾
    async with cycles() as db:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 binding_drift_never_chases_another_account 通过
        with pytest.raises(GovernanceError) as error:
            # 等待 lock_cycle_accounts 完成 test_binding_drift_never_chases_another_account 此阶段的边界操作
            await lock_cycle_accounts(db, location)
        # 核对 error.value.code 满足 binding_drift_never_chases_another_account 的预期契约
        assert error.value.code == "quota_cycle_closing"
        # 回滚事务，撤销尚未提交的数据库变更
        await db.rollback()


@pytest.mark.asyncio
async def test_current_policy_rule_and_cycle_identity_are_rechecked(cycles):
    """Calendar rule changes are current; a foreign tenant cannot discover the cycle."""
    # Discovery carries IDs only, so changing anchor_hour does not retain a stale policy object.
    async with cycles() as db:
        # 为 current_policy_rule_and_cycle_identity_are_rechecked 准备 location 场景数据
        location = await discover_cycle(db, enterprise_id=7, policy_id=4)
    # 将数据库操作限定在 cycles(), writer.begin() 的生命周期内，由上下文完成退出处理
    async with cycles() as writer, writer.begin():
        # 等待 writer.execute 完成 test_current_policy_rule_and_cycle_identity_are_rechecked 此阶段的边界操作
        await writer.execute(update(QuotaCyclePolicy).where(QuotaCyclePolicy.id == 4).values(anchor_hour=5))
    # 把资源使用限定在 cycles() 内，退出时交还上下文管理器收尾
    async with cycles() as db:
        # 为 current_policy_rule_and_cycle_identity_are_rechecked 准备 locked 场景数据
        locked = await lock_cycle_accounts(db, location)
        # 为 current_policy_rule_and_cycle_identity_are_rechecked 准备 cycle 场景数据
        cycle = await create_cycle(
            db, enterprise_id=7, policy_id=4, locked=locked, at=datetime(2026, 9, 1, 8, tzinfo=UTC)
        )
        # 核对 cycle.period_start.hour 满足 current_policy_rule_and_cycle_identity_are_rechecked 的预期契约
        assert cycle.period_start.hour == 5
        # 为 current_policy_rule_and_cycle_identity_are_rechecked 准备 cycle_id 场景数据
        cycle_id = cycle.id
        # 提交事务，使本次数据库变更生效
        await db.commit()
    # A fresh processor resolves the committed row and verifies the tenant boundary again.
    async with cycles() as db:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 current_policy_rule_and_cycle_identity_are_rechecked 通过
        with pytest.raises(GovernanceError):
            # 等待 discover_cycle 完成 test_current_policy_rule_and_cycle_identity_are_rechecked 此阶段的边界操作
            await discover_cycle(db, enterprise_id=8, cycle_id=cycle_id)
        # 回滚事务，撤销尚未提交的数据库变更
        await db.rollback()
        # 为 current_policy_rule_and_cycle_identity_are_rechecked 准备 location 场景数据
        location = await discover_cycle(db, enterprise_id=7, cycle_id=cycle_id)
        # 回滚事务，撤销尚未提交的数据库变更
        await db.rollback()
        # 为 current_policy_rule_and_cycle_identity_are_rechecked 准备 locked 场景数据
        locked = await lock_cycle_accounts(db, location)
        # 等待 lock_cycle_rows 完成 test_current_policy_rule_and_cycle_identity_are_rechecked 此阶段的边界操作
        await lock_cycle_rows(db, locked)
        # 核对 locked.cycles[索引].policy_id、locked.cycles、cycle_id 满足 current_policy_rule_and_cycle_identity_are_rechecked…
        assert locked.cycles[cycle_id].policy_id == 4


@pytest.mark.asyncio
async def test_missing_dependencies_preserve_public_errors(cycles):
    """Missing discovery objects and a deleted locked dependency keep distinct errors."""
    # A missing cycle/policy is a 404 before acquiring any financial locks.
    async with cycles() as db:
        # 逐轮处理 此处限定的输入，使 test_missing_dependencies_preserve_public_errors 按声明的范围推进
        for identity, expected in (
            ({"cycle_id": 99}, "quota_cycle_not_found"),
            ({"policy_id": 99}, "quota_cycle_policy_not_found"),
        ):
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 missing_dependencies_preserve_public_errors 通过
            with pytest.raises(GovernanceError) as error:
                # 等待 discover_cycle 完成 test_missing_dependencies_preserve_public_errors 此阶段的边界操作
                await discover_cycle(db, enterprise_id=7, **identity)
            # 核对 error.value.code、expected 满足 missing_dependencies_preserve_public_errors 的预期契约
            assert error.value.code == expected
        # 为 missing_dependencies_preserve_public_errors 准备 location 场景数据
        location = await discover_cycle(db, enterprise_id=7, policy_id=4)
    # Corrupt/missing target dependencies are rejected at current read, not treated as missing funding.
    async with cycles() as writer, writer.begin():
        # 等待 writer.execute 完成 test_missing_dependencies_preserve_public_errors 此阶段的边界操作
        await writer.execute(delete(QuotaAccount).where(QuotaAccount.id == 3))
    # 把资源使用限定在 cycles() 内，退出时交还上下文管理器收尾
    async with cycles() as db:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 missing_dependencies_preserve_public_errors 通过
        with pytest.raises(GovernanceError) as error:
            # 等待 lock_cycle_accounts 完成 test_missing_dependencies_preserve_public_errors 此阶段的边界操作
            await lock_cycle_accounts(db, location)
        # 核对 error.value.code 满足 missing_dependencies_preserve_public_errors 的预期契约
        assert error.value.code == "quota_cycle_dependency_missing"


@pytest.mark.asyncio
async def test_worker_commits_each_policy_but_never_splits_create_from_process(cycles, monkeypatch):
    """Failure in a later policy rolls back its creation without undoing the earlier policy."""

    # 复用真实实现 app.domains.governance，避免在本模块复制其规则
    from app.domains.governance import reset_runtime

    # Two different accounts are due together; they must not accumulate locks in one batch transaction.
    now = datetime(2026, 9, 1, tzinfo=UTC)
    # 将数据库操作限定在 cycles(), db.begin() 的生命周期内，由上下文完成退出处理
    async with cycles() as db, db.begin():
        # 等待 db.execute 完成 test_worker_commits_each_policy_but_never_splits_create_from_process 此阶段的边界操作
        await db.execute(
            update(QuotaCyclePolicy).where(QuotaCyclePolicy.id == 4).values(next_cycle_at=now.replace(tzinfo=None))
        )
        # 通过 db.add 维护 test_worker_commits_each_policy_but_never_splits_create_from_process 的阶段集合，使后续成员处理基于最新状态
        db.add(
            QuotaCyclePolicy(
                id=5,
                enterprise_id=7,
                quota_account_id=2,
                funding_quota_account_id=None,
                period_type="daily",
                timezone="UTC",
                calendar_rule_version="v1",
                allocation_quota_eq=Decimal(0),
                next_cycle_at=now.replace(tzinfo=None),
            )
        )
    # 为 worker_commits_each_policy_but_never_splits_create_from_process 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(reset_runtime, "_now", lambda: now)

    async def process_then_fail(db, cycle_id, *, locked):
        """Fail after the second state transition to test its entire transaction rollback."""
        # Preserve real SQL and financial state-machine execution before the injected failure.
        result = await process_cycle(db, cycle_id, locked=locked)
        # 用 locked.policy.id 守住此处前置约束，不满足合法路径时立即拒绝继续
        if locked.policy.id == 5:
            # 终止 process_then_fail 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("second policy failure")
        # 将 result 交还调用方，作为 process_then_fail 的处理结果
        return result

    # 为 worker_commits_each_policy_but_never_splits_create_from_process 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(reset_runtime, "process_cycle", process_then_fail)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 worker_commits_each_policy_but_never_splits_create_from_process 通过
    with pytest.raises(RuntimeError, match="second policy failure"):
        # 等待 reset_runtime.run_quota_cycle_pass 完成 test_worker_commits_each_policy_but_never_splits_create_from_process…
        await reset_runtime.run_quota_cycle_pass(cycles)
    # Earlier policy completion is durable; the failed policy has neither a cycle nor an updated schedule.
    async with cycles() as db:
        # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
        rows = (await db.scalars(select(QuotaCycle))).all()
        # 核对 row.policy_id、row.status、rows 满足 worker_commits_each_policy_but_never_splits_create_from_process 的预期契约
        assert [(row.policy_id, row.status) for row in rows] == [(4, "active")]
        # 为 worker_commits_each_policy_but_never_splits_create_from_process 准备 policy 场景数据
        policy = await db.get(QuotaCyclePolicy, 5)
        # 核对 policy、policy.last_cycle_at 满足 worker_commits_each_policy_but_never_splits_create_from_process 的预期契约
        assert policy is not None and policy.last_cycle_at is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status,missing_policy", [("active", False), ("active", True), ("closing", False), ("closing", True)]
)
async def test_admission_gate_preserves_active_and_closed_policy_errors(cycles, status, missing_policy):
    """Exact Policy-before-Cycle reads retain the active bypass and closed-policy errors."""
    # Persist a real cycle, optionally corrupting its policy reference to check refusal precedence.
    async with cycles() as db:
        # 为 admission_gate_preserves_active_and_closed_policy_errors 准备 location 场景数据
        location = await discover_cycle(db, enterprise_id=7, policy_id=4)
        # 回滚事务，撤销尚未提交的数据库变更
        await db.rollback()
        # 为 admission_gate_preserves_active_and_closed_policy_errors 准备 locked 场景数据
        locked = await lock_cycle_accounts(db, location)
        # 为 admission_gate_preserves_active_and_closed_policy_errors 准备 cycle 场景数据
        cycle = await create_cycle(db, enterprise_id=7, policy_id=4, locked=locked, at=datetime(2026, 9, 1, tzinfo=UTC))
        # 为 admission_gate_preserves_active_and_closed_policy_errors 准备 cycle.status 场景数据
        cycle.status = status
        # 提交事务，使本次数据库变更生效
        await db.commit()
    # 依据 missing_policy 区分处理路径，保证 test_admission_gate_preserves_active_and_closed_policy_errors 只执行适用分支
    if missing_policy:
        # 将数据库操作限定在 cycles(), db.begin() 的生命周期内，由上下文完成退出处理
        async with cycles() as db, db.begin():
            # 等待 db.execute 完成 test_admission_gate_preserves_active_and_closed_policy_errors 此阶段的边界操作
            await db.execute(delete(QuotaCyclePolicy).where(QuotaCyclePolicy.id == 4))
    # The production admission caller has already acquired Account before invoking the gate.
    async with cycles() as db:
        # 等待 db.scalar 完成 test_admission_gate_preserves_active_and_closed_policy_errors 此阶段的边界操作
        await db.scalar(select(QuotaAccount).where(QuotaAccount.id == 3).with_for_update())
        # 为 admission_gate_preserves_active_and_closed_policy_errors 准备 values 场景数据
        values: dict[str, Any] = dict(
            enterprise_id=7,
            quota_account_id=3,
            access_key_id=11,
            request_id="gate",
            quota_account_version=1,
            request_metadata={},
            request_payload_hash="test",
            deadline_at=datetime(2026, 9, 2, tzinfo=UTC),
        )
        # 依据 status 区分处理路径，保证 test_admission_gate_preserves_active_and_closed_policy_errors 只执行适用分支
        if status == "active":
            # 保留 result 的实际执行结果，供 admission_gate_preserves_active_and_closed_policy_errors 核对行为
            result = await QuotaCycleGate(cycles).ensure_open(db, **values)
            # 核对 isinstance、result、QuotaCycle、result.status 满足 admission_gate_preserves_active_and_closed_policy_errors…
            assert isinstance(result, QuotaCycle) and result.status == "active"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 admission_gate_preserves_active_and_closed_policy_errors 通过
            with pytest.raises(GovernanceError) as error:
                # 等待 QuotaCycleGate(…).ensure_open 完成 test_admission_gate_preserves_active_and_closed_policy_errors 此阶段…
                await QuotaCycleGate(cycles).ensure_open(db, **values)
            # 核对 error.value.code、missing_policy 满足 admission_gate_preserves_active_and_closed_policy_errors 的预期契约
            assert error.value.code == ("quota_cycle_policy_missing" if missing_policy else "quota_cycle_closing")
