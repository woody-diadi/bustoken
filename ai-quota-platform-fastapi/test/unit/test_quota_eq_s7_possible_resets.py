"""QUOTA-EQ S7 周额度可能赠送重置计数测试。"""

# 模块说明：实现 test_quota_eq_s7_possible_resets 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime, timedelta 依赖，使 test_quota_eq_s7_possible_resets 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_quota_eq_s7_possible_resets 使用标准接口完成其职责
from decimal import Decimal

# 装配 Path 依赖，使 test_quota_eq_s7_possible_resets 使用标准接口完成其职责
# 装配 SimpleNamespace 依赖，使 test_quota_eq_s7_possible_resets 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_quota_eq_s7_possible_resets 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import CheckConstraint, ForeignKeyConstraint

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountQuotaWindow

# 复用真实实现 app.domains.supply.quota_runtime，避免在本模块复制其规则
from app.domains.supply.quota_runtime import (
    AccountQuotaProjectionService,
    InMemoryQuotaProjectionRepository,
    PersistQuotaObservationCommand,
    QuotaDataQuality,
    QuotaObservationResult,
    QuotaObservationSource,
    QuotaObservationStatus,
    QuotaResourceKey,
    QuotaWindowSnapshot,
    QuotaWindowStatus,
    QuotaWindowType,
)

# 复用真实实现 app.domains.supply.quota_runtime.possible_resets，避免在本模块复制其规则
from app.domains.supply.quota_runtime.possible_resets import (
    POSSIBLE_RESET_AVAILABLE_THRESHOLD,
    available_ratio,
    is_possible_official_gifted_reset,
)


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 31, 0, tzinfo=UTC)


# 业务意图：为测试场景构造 方法 _sample 所需的输入、状态或替身。
def _sample(
    *,
    limit: Decimal | None = None,
    used: Decimal | None = None,
    remaining: Decimal | None = None,
    utilization: Decimal | None = None,
    observed_at: datetime = NOW,
    reset_at: datetime | None = None,
):
    """为测试场景构造 方法 _sample 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(
        limit_value=limit,
        used_value=used,
        remaining_value=remaining,
        utilization=utilization,
        observed_at=observed_at,
        reset_at=reset_at,
    )


# 业务意图：为测试场景构造 方法 _weekly 所需的输入、状态或替身。
def _weekly(
    available: str,
    *,
    observed_at: datetime,
    reset_at: datetime,
) -> QuotaWindowSnapshot:
    """为测试场景构造 方法 _weekly 所需的输入、状态或替身。"""
    # 准备 remaining，作为当前流程的中间状态或输出数据。
    remaining = Decimal(available) * Decimal("100")
    # 准备 used，作为当前流程的中间状态或输出数据。
    used = Decimal("100") - remaining
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return QuotaWindowSnapshot(
        window_type=QuotaWindowType.WEEKLY,
        native_resource_code="weekly",
        status=QuotaWindowStatus.AVAILABLE,
        limit_value=Decimal("100"),
        used_value=used,
        remaining_value=remaining,
        utilization=used / Decimal("100"),
        unit="percent",
        reset_at=reset_at,
        observed_at=observed_at,
        stale_at=observed_at + timedelta(hours=1),
        source=QuotaObservationSource.ACTIVE_HTTP,
        quality=QuotaDataQuality.EXACT,
    )


# 业务意图：为测试场景构造 方法 _result 所需的输入、状态或替身。
def _result(resource: QuotaWindowSnapshot) -> QuotaObservationResult:
    """为测试场景构造 方法 _result 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return QuotaObservationResult(
        account_id=42,
        source_code="openai_codex",
        source_version="v1",
        status=QuotaObservationStatus.SUCCEEDED,
        resources=(resource,),
        observed_at=resource.observed_at,
        completed_at=resource.observed_at + timedelta(milliseconds=25),
        payload_hash=None,
    )


# 业务意图：为测试场景构造 方法 _command 所需的输入、状态或替身。
def _command(resource: QuotaWindowSnapshot) -> PersistQuotaObservationCommand:
    """为测试场景构造 方法 _command 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return PersistQuotaObservationCommand(
        enterprise_id=7,
        scope_key="enterprise:7",
        source=QuotaObservationSource.ACTIVE_HTTP,
        result=_result(resource),
    )


# 业务意图：为测试场景构造 方法 _projection 所需的输入、状态或替身。
def _projection(repository: InMemoryQuotaProjectionRepository):
    """为测试场景构造 方法 _projection 所需的输入、状态或替身。"""
    # 调用 QuotaResourceKey 获取 key，供后续业务分支继续处理。
    key = QuotaResourceKey(QuotaWindowType.WEEKLY, "weekly")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return repository.resources[("enterprise:7", 42, key)]


# 业务意图：验证 方法 test_available_ratio_follows_remaining_utilization_used_priority 覆盖的业务场景、约束条件和异常边界。
def test_available_ratio_follows_remaining_utilization_used_priority() -> None:
    """验证 方法 test_available_ratio_follows_remaining_utilization_used_priority 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert Decimal("0.95") == POSSIBLE_RESET_AVAILABLE_THRESHOLD
    # 保证内部不变量成立，避免无效状态继续传播。
    assert available_ratio(
        _sample(
            limit=Decimal("100"),
            used=Decimal("80"),
            remaining=Decimal("96"),
            utilization=Decimal("0.80"),
        )
    ) == Decimal("0.96")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert available_ratio(_sample(utilization=Decimal("0.04"))) == Decimal("0.96")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert available_ratio(_sample(limit=Decimal("100"), used=Decimal("4"))) == Decimal("0.96")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert available_ratio(_sample(limit=Decimal("0"), remaining=Decimal("0"))) is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert available_ratio(_sample(utilization=Decimal("1.1"))) is None


# 业务意图：验证 方法 test_possible_reset_requires_95_percent_before_previous_official_deadline 覆盖的业务场景、约束条件和异常边界。
def test_possible_reset_requires_95_percent_before_previous_official_deadline() -> None:
    """验证 方法 test_possible_reset_requires_95_percent_before_previous_official_deadline 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 deadline，作为当前流程的中间状态或输出数据。
    deadline = NOW + timedelta(days=7)
    # 调用 _sample 获取 previous，供后续业务分支继续处理。
    previous = _sample(
        limit=Decimal("100"),
        remaining=Decimal("70"),
        observed_at=NOW,
        reset_at=deadline,
    )
    # 调用 _sample 获取 current，供后续业务分支继续处理。
    current = _sample(
        utilization=Decimal("0.05"),
        observed_at=NOW + timedelta(hours=1),
        reset_at=deadline,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert is_possible_official_gifted_reset(previous, current)
    # 准备 current.observed_at，作为当前流程的中间状态或输出数据。
    current.observed_at = deadline
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not is_possible_official_gifted_reset(previous, current)
    # 准备 current.observed_at，作为当前流程的中间状态或输出数据。
    current.observed_at = NOW + timedelta(hours=1)
    # 调用 Decimal 获取 current.utilization，供后续业务分支继续处理。
    current.utilization = Decimal("0.051")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not is_possible_official_gifted_reset(previous, current)
    # 调用 Decimal 获取 previous.remaining_value，供后续业务分支继续处理。
    previous.remaining_value = Decimal("95")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not is_possible_official_gifted_reset(previous, current)


# 业务意图：验证 方法 test_projection_counts_each_early_recovery_once 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_projection_counts_each_early_recovery_once() -> None:
    """验证 方法 test_projection_counts_each_early_recovery_once 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 deadline，作为当前流程的中间状态或输出数据。
    deadline = NOW + timedelta(days=7)
    # 调用 InMemoryQuotaProjectionRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemoryQuotaProjectionRepository(reset_count_cycle_id=7001)
    # 调用 AccountQuotaProjectionService 获取 service，供后续业务分支继续处理。
    service = AccountQuotaProjectionService(repository)

    # 调用 _command 获取 baseline，供后续业务分支继续处理。
    baseline = _command(_weekly("0.70", observed_at=NOW, reset_at=deadline))
    # 调用 persist 完成当前阶段的外部交互或状态处理。
    await service.persist(baseline)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _projection(repository).current_cycle_reset_count == 0

    # 调用 _command 获取 recovery，供后续业务分支继续处理。
    recovery = _command(_weekly("0.95", observed_at=NOW + timedelta(hours=1), reset_at=deadline))
    # 调用 persist 完成当前阶段的外部交互或状态处理。
    await service.persist(recovery)
    # 调用 _projection 获取 projection，供后续业务分支继续处理。
    projection = _projection(repository)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.current_cycle_reset_count == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.last_reset_marker.startswith("weekly-available-95:")

    # 调用 persist 完成当前阶段的外部交互或状态处理。
    await service.persist(recovery)
    # 调用 persist 完成当前阶段的外部交互或状态处理。
    await service.persist(_command(_weekly("0.99", observed_at=NOW + timedelta(hours=2), reset_at=deadline)))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _projection(repository).current_cycle_reset_count == 1

    # 调用 persist 完成当前阶段的外部交互或状态处理。
    await service.persist(_command(_weekly("0.50", observed_at=NOW + timedelta(hours=3), reset_at=deadline)))
    # 调用 persist 完成当前阶段的外部交互或状态处理。
    await service.persist(_command(_weekly("1.00", observed_at=NOW + timedelta(hours=4), reset_at=deadline)))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _projection(repository).current_cycle_reset_count == 2


# 业务意图：验证 方法 test_cycle_switch_zeros_then_counts_same_recovery_and_no_cycle_is_unavailable 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_cycle_switch_zeros_then_counts_same_recovery_and_no_cycle_is_unavailable() -> None:
    """验证 方法 test_cycle_switch_zeros_then_counts_same_recovery_and_no_cycle_is_unavailable 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 deadline，作为当前流程的中间状态或输出数据。
    deadline = NOW + timedelta(days=7)
    # 调用 InMemoryQuotaProjectionRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemoryQuotaProjectionRepository(reset_count_cycle_id=7001)
    # 调用 AccountQuotaProjectionService 获取 service，供后续业务分支继续处理。
    service = AccountQuotaProjectionService(repository)
    # 调用 persist 完成当前阶段的外部交互或状态处理。
    await service.persist(_command(_weekly("0.40", observed_at=NOW, reset_at=deadline)))

    # 准备 repository.reset_count_cycle_id，作为当前流程的中间状态或输出数据。
    repository.reset_count_cycle_id = 7002
    # 调用 persist 完成当前阶段的外部交互或状态处理。
    await service.persist(_command(_weekly("1.00", observed_at=NOW + timedelta(hours=1), reset_at=deadline)))
    # 调用 _projection 获取 projection，供后续业务分支继续处理。
    projection = _projection(repository)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.reset_count_cycle_id == 7002
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.current_cycle_reset_count == 1

    # 准备 repository.reset_count_cycle_id，作为当前流程的中间状态或输出数据。
    repository.reset_count_cycle_id = None
    # 调用 persist 完成当前阶段的外部交互或状态处理。
    await service.persist(_command(_weekly("0.30", observed_at=NOW + timedelta(hours=2), reset_at=deadline)))
    # 调用 _projection 获取 projection，供后续业务分支继续处理。
    projection = _projection(repository)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.reset_count_cycle_id is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.current_cycle_reset_count is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.last_reset_marker is None


# 业务意图：验证 方法 test_natural_deadline_recovery_is_not_counted 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_natural_deadline_recovery_is_not_counted() -> None:
    """验证 方法 test_natural_deadline_recovery_is_not_counted 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 deadline，作为当前流程的中间状态或输出数据。
    deadline = NOW + timedelta(hours=1)
    # 调用 InMemoryQuotaProjectionRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemoryQuotaProjectionRepository(reset_count_cycle_id=7001)
    # 调用 AccountQuotaProjectionService 获取 service，供后续业务分支继续处理。
    service = AccountQuotaProjectionService(repository)
    # 调用 persist 完成当前阶段的外部交互或状态处理。
    await service.persist(_command(_weekly("0.30", observed_at=NOW, reset_at=deadline)))
    # 调用 persist 完成当前阶段的外部交互或状态处理。
    await service.persist(_command(_weekly("1.00", observed_at=deadline, reset_at=deadline)))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _projection(repository).current_cycle_reset_count == 0


# 业务意图：验证 方法 test_possible_reset_model_contract 覆盖的业务场景、约束条件和异常边界。
def test_possible_reset_model_contract() -> None:
    """验证 方法 test_possible_reset_model_contract 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 set 获取 columns，供后续业务分支继续处理。
    columns = set(AccountQuotaWindow.__table__.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "reset_count_cycle_id",
        "current_cycle_reset_count",
        "last_reset_marker",
    } <= columns
    # 准备 checks，作为当前流程的中间状态或输出数据。
    checks = {
        str(constraint.sqltext)
        for constraint in AccountQuotaWindow.__table__.constraints
        if isinstance(constraint, CheckConstraint)
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert any("current_cycle_reset_count >= 0" in check for check in checks)
    # 准备 foreign_keys，作为当前流程的中间状态或输出数据。
    foreign_keys = {
        tuple(constraint.column_keys)
        for constraint in AccountQuotaWindow.__table__.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("enterprise_id", "reset_count_cycle_id") in foreign_keys
