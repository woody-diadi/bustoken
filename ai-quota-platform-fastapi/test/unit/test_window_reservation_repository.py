"""Exercise window-policy reads and reservations through real SQLAlchemy results."""

# 固定 UTC 时间和金额，使数据库读回及版本变化的断言可重复。
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_window_reservation_repository 使用标准接口完成其职责
from decimal import Decimal

# 使用真实异步数据库会话，禁止以结果对象替身掩盖 scalars() 类型错误。
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 保留生产模型、命令、仓储和预留服务的完整窗口调用链。
from app.domains.supply.models import AccountWindowGuardrailPolicy, AccountWindowReservation

# 复用真实实现 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.contracts import (
    ReserveWindowsCommand,
    WindowPolicy,
    WindowPolicyFenceError,
    WindowType,
)

# 复用真实实现 app.domains.supply.scheduler_runtime.repository，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.repository import SqlAlchemyWindowReservationRepository

# 复用真实实现 app.domains.supply.scheduler_runtime.reservations，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.reservations import WindowReservationService


# ORM 按 naive UTC 持久化，领域对象按 aware UTC 返回。
NOW = datetime(2026, 9, 18, 0, tzinfo=UTC)


def _policy(
    policy_id: int,
    window_type: WindowType = WindowType.FIVE_HOUR,
    *,
    enterprise_id: int = 7,
    account_id: int = 3,
    enabled: bool = True,
    reserve_mode: str = "observed_only",
) -> AccountWindowGuardrailPolicy:
    """创建符合生产窗口唯一键及范围约束的策略。"""
    # 显式使用生产字段类型，覆盖 Decimal、可空余额字段、布尔值和 UTC 时间转换。
    return AccountWindowGuardrailPolicy(
        id=policy_id,
        enterprise_id=enterprise_id,
        scope="enterprise",
        scope_key=f"enterprise:{enterprise_id}",
        account_id=account_id,
        window_type=window_type.value,
        enabled=enabled,
        reserve_mode=reserve_mode,
        safety_ratio=Decimal("0.8"),
        native_balance_floor=Decimal("10") if reserve_mode == "native_balance_only" else None,
        native_balance_unit="credit" if reserve_mode == "native_balance_only" else None,
        fallback_only=True,
        configured_at=NOW.replace(tzinfo=None),
        version=1,
    )


def _command(*, version: int = 1, window_type: WindowType = WindowType.FIVE_HOUR) -> ReserveWindowsCommand:
    """为同一请求尝试提供固定估算及预期策略版本。"""
    # 重复构造相同请求标识，便于验证提交后重放不会重复创建预留。
    return ReserveWindowsCommand(
        enterprise_id=7,
        scope_key="enterprise:7",
        account_id=3,
        request_id="cr01-window-request",
        attempt_no=1,
        estimated_quota_eq={window_type: Decimal("2")},
        expected_policy_versions={window_type: version},
        now=NOW,
        expires_at=NOW + timedelta(minutes=2),
    )


@pytest.mark.parametrize("policy_count", [0, 1, 2], ids=["empty", "single", "multiple-windows"])
async def test_policy_history_reads_real_orm_results_and_isolates_accounts(
    window_db: AsyncSession, policy_count: int
) -> None:
    """空结果和多行结果均正常转换，且不混入其他账号或企业的策略。"""
    # 同一账号每类窗口只有一条策略，使用不同窗口覆盖真实多行查询。
    window_types = (WindowType.FIVE_HOUR, WindowType.WEEKLY)[:policy_count]
    # 调用 window_db.add_all 完成 test_policy_history_reads_real_orm_results_and_isolates_accounts 此阶段的边界操作
    window_db.add_all([_policy(index, kind) for index, kind in enumerate(window_types, start=1)])
    # 分别只改变账号和企业范围，确保查询同时应用两个隔离条件。
    window_db.add_all([_policy(10, account_id=4), _policy(11, enterprise_id=8)])
    # 提交事务，使本次数据库变更生效
    await window_db.commit()
    # 调用 window_db.expunge_all 完成 test_policy_history_reads_real_orm_results_and_isolates_accounts 此阶段的边界操作
    window_db.expunge_all()

    # 从真实 Result 加载实体，旧实现连空结果也会在 list.scalars() 处失败。
    history = await SqlAlchemyWindowReservationRepository(window_db).lock_policy_history(
        scope_key="enterprise:7", account_id=3
    )
    # 比较完整领域值，防止修复仅绕过异常但返回 Row 或丢失字段。
    assert set(history) == {
        WindowPolicy(
            id=index,
            enterprise_id=7,
            scope_key="enterprise:7",
            account_id=3,
            window_type=kind,
            enabled=True,
            reserve_mode="observed_only",
            safety_ratio=Decimal("0.8"),
            native_balance_floor=None,
            native_balance_unit=None,
            fallback_only=True,
            configured_at=NOW,
            version=1,
        )
        for index, kind in enumerate(window_types, start=1)
    }
    # 核对 isinstance、history、tuple 满足 policy_history_reads_real_orm_results_and_isolates_accounts 的预期契约
    assert isinstance(history, tuple)


async def test_reservation_replay_after_commit_keeps_one_persisted_row(window_db: AsyncSession) -> None:
    """真实策略读取接入预留服务后，提交并重放仍只占用一次。"""
    # 先提交启用策略，使预留服务必须自行查询数据库。
    window_db.add(_policy(1))
    # 提交事务，使本次数据库变更生效
    await window_db.commit()
    # 为 reservation_replay_after_commit_keeps_one_persisted_row 准备 service 场景数据
    service = WindowReservationService(SqlAlchemyWindowReservationRepository(window_db))
    # 首次预留落库后清空身份映射，第二次调用只能从数据库复用已有记录。
    first = await service.reserve(_command())
    # 提交事务，使本次数据库变更生效
    await window_db.commit()
    # 调用 window_db.expunge_all 完成 test_reservation_replay_after_commit_keeps_one_persisted_row 此阶段的边界操作
    window_db.expunge_all()
    # 为 reservation_replay_after_commit_keeps_one_persisted_row 准备 replay 场景数据
    replay = await service.reserve(_command())
    # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
    rows = (await window_db.execute(select(AccountWindowReservation))).scalars().all()
    # 金额、策略版本和幂等标记共同证明预留成功且没有重复占用。
    assert first.replayed is False
    # 核对 replay.replayed 满足 reservation_replay_after_commit_keeps_one_persisted_row 的预期契约
    assert replay.replayed is True
    # 核对 replay.reservations、first.reservations 满足 reservation_replay_after_commit_keeps_one_persisted_row 的预期契约
    assert replay.reservations == first.reservations
    # 核对 len、rows 满足 reservation_replay_after_commit_keeps_one_persisted_row 的预期契约
    assert len(rows) == 1
    # 核对 rows[索引].policy_id、rows[索引].policy_version、rows[索引].status、rows[… 满足 reservation_replay_after_commit_keeps_one…
    assert (rows[0].policy_id, rows[0].policy_version, rows[0].status, rows[0].estimated_quota_eq) == (
        1,
        1,
        "reserved",
        Decimal("2"),
    )


async def test_updated_policy_rejects_stale_version_before_reserving(window_db: AsyncSession) -> None:
    """策略原地更新后，旧版本请求被拒绝，新版本请求绑定最新策略。"""
    # 生产唯一键不允许同账号同窗口并存多个版本，因此模拟真实原地更新。
    policy = _policy(1)
    # 通过 window_db.add 维护 test_updated_policy_rejects_stale_version_before_reserving 的阶段集合，使后续成员处理基于最新状态
    window_db.add(policy)
    # 提交事务，使本次数据库变更生效
    await window_db.commit()
    # 为 updated_policy_rejects_stale_version_before_reserving 准备 policy.version 场景数据
    policy.version = 2
    # 为 updated_policy_rejects_stale_version_before_reserving 准备 policy.configured_at 场景数据
    policy.configured_at = (NOW + timedelta(seconds=1)).replace(tzinfo=None)
    # 提交事务，使本次数据库变更生效
    await window_db.commit()
    # 调用 window_db.expunge_all 完成 test_updated_policy_rejects_stale_version_before_reserving 此阶段的边界操作
    window_db.expunge_all()
    # 为 updated_policy_rejects_stale_version_before_reserving 准备 service 场景数据
    service = WindowReservationService(SqlAlchemyWindowReservationRepository(window_db))
    # 过期版本必须以领域冲突结束，不能出现类型异常或留下错误预留。
    with pytest.raises(WindowPolicyFenceError):
        # 等待 service.reserve 完成 test_updated_policy_rejects_stale_version_before_reserving 此阶段的边界操作
        await service.reserve(_command(version=1))
    # 核对 Await.scalars(…).all、Await.scalars、window_db.execute、select、Acco… 满足 updated_policy_rejects_stale_version_befo…
    assert (await window_db.execute(select(AccountWindowReservation))).scalars().all() == []
    # 回滚事务，撤销尚未提交的数据库变更
    await window_db.rollback()
    # 使用最新版本后能够完成预留，并将该版本固化到责任记录。
    bundle = await service.reserve(_command(version=2))
    # 核对 len、bundle.reservations 满足 updated_policy_rejects_stale_version_before_reserving 的预期契约
    assert len(bundle.reservations) == 1
    # 核对 bundle.reservations[索引].policy_version、bundle.reservations 满足 updated_policy_rejects_stale_version_before_rese…
    assert bundle.reservations[0].policy_version == 2


@pytest.mark.parametrize(
    "enabled,reserve_mode",
    [(False, "observed_only"), (True, "native_balance_only")],
    ids=["disabled", "native-balance"],
)
async def test_skipped_policy_does_not_create_window_reservation(
    window_db: AsyncSession, enabled: bool, reserve_mode: str
) -> None:
    """修复结果读取后仍保留禁用策略及原生余额模式的跳过语义。"""
    # 保留非空策略结果，避免只验证没有任何策略的简单分支。
    window_type = WindowType.BALANCE if reserve_mode == "native_balance_only" else WindowType.FIVE_HOUR
    # 通过 window_db.add 维护 test_skipped_policy_does_not_create_window_reservation 的阶段集合，使后续成员处理基于最新状态
    window_db.add(_policy(1, window_type, enabled=enabled, reserve_mode=reserve_mode))
    # 提交事务，使本次数据库变更生效
    await window_db.commit()
    # 完整执行真实仓储和预留服务，确认跳过发生在读取策略之后。
    bundle = await WindowReservationService(SqlAlchemyWindowReservationRepository(window_db)).reserve(
        _command(window_type=window_type)
    )
    # 核对 bundle.reservations 满足 skipped_policy_does_not_create_window_reservation 的预期契约
    assert bundle.reservations == ()
    # 核对 Await.scalars(…).all、Await.scalars、window_db.execute、select、Acco… 满足 skipped_policy_does_not_create_window_res…
    assert (await window_db.execute(select(AccountWindowReservation))).scalars().all() == []
