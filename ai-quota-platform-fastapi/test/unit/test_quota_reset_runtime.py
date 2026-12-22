"""Quota-cycle worker contracts after removal of the legacy reset model."""

# 模块说明：实现 test_quota_reset_runtime 的职责、边界和可观察行为。

# 装配 UTC, datetime 依赖，使 test_quota_reset_runtime 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 test_quota_reset_runtime 使用标准接口完成其职责
from decimal import Decimal

# 装配 signature 依赖，使 test_quota_reset_runtime 使用标准接口完成其职责
from inspect import signature

# 装配 SimpleNamespace 依赖，使 test_quota_reset_runtime 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_quota_reset_runtime 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.governance，避免在本模块复制其规则
from app.domains.governance import reset_runtime

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import GovernanceError


# 业务意图：为测试场景构造 方法 _policy 所需的输入、状态或替身。
def _policy(period_type: str, **values):
    """为测试场景构造 方法 _policy 所需的输入、状态或替身。"""
    # 准备 defaults，作为当前流程的中间状态或输出数据。
    defaults = {
        "timezone": "UTC",
        "anchor_hour": 0,
        "anchor_minute": 0,
        "period_type": period_type,
        "anchor_day": 1,
        "anchor_weekday": 0,
        "anchor_month": 1,
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    defaults.update(values)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(**defaults)


# 业务意图：验证 方法 test_cycle_bounds_are_half_open_calendar_intervals 覆盖的业务场景、约束条件和异常边界。
def test_cycle_bounds_are_half_open_calendar_intervals() -> None:
    """验证 方法 test_cycle_bounds_are_half_open_calendar_intervals 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 cycle_bounds 获取 daily，供后续业务分支继续处理。
    daily = reset_runtime.cycle_bounds(_policy("daily"), datetime(2026, 8, 7, 12, tzinfo=UTC))
    # 调用 cycle_bounds 获取 weekly，供后续业务分支继续处理。
    weekly = reset_runtime.cycle_bounds(
        _policy("weekly", anchor_weekday=0),
        datetime(2026, 8, 7, 12, tzinfo=UTC),
    )
    # 调用 cycle_bounds 获取 yearly，供后续业务分支继续处理。
    yearly = reset_runtime.cycle_bounds(
        _policy("yearly", anchor_month=4, anchor_day=1),
        datetime(2026, 8, 7, 12, tzinfo=UTC),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert daily == (
        datetime(2026, 8, 7, tzinfo=UTC),
        datetime(2026, 8, 8, tzinfo=UTC),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert weekly == (
        datetime(2026, 8, 3, tzinfo=UTC),
        datetime(2026, 8, 10, tzinfo=UTC),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert yearly == (
        datetime(2026, 4, 1, tzinfo=UTC),
        datetime(2027, 4, 1, tzinfo=UTC),
    )


# 业务意图：验证 方法 test_custom_rrule_uses_calendar_month_boundaries 覆盖的业务场景、约束条件和异常边界。
def test_custom_rrule_uses_calendar_month_boundaries() -> None:
    """验证 方法 test_custom_rrule_uses_calendar_month_boundaries 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _policy 获取 policy，供后续业务分支继续处理。
    policy = _policy(
        "custom",
        custom_rrule="RRULE:FREQ=MONTHLY;BYMONTHDAY=31",
        anchor_day=1,
        anchor_weekday=None,
        anchor_month=None,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert reset_runtime.cycle_bounds(
        policy,
        datetime(2026, 2, 15, tzinfo=UTC),
    ) == (
        datetime(2026, 1, 31, tzinfo=UTC),
        datetime(2026, 2, 28, tzinfo=UTC),
    )


# 业务意图：验证 方法 test_dst_gap_uses_first_valid_local_boundary 覆盖的业务场景、约束条件和异常边界。
def test_dst_gap_uses_first_valid_local_boundary() -> None:
    """验证 方法 test_dst_gap_uses_first_valid_local_boundary 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _policy 获取 policy，供后续业务分支继续处理。
    policy = _policy(
        "daily",
        timezone="America/New_York",
        anchor_hour=2,
        anchor_minute=30,
        anchor_day=None,
        anchor_weekday=None,
        anchor_month=None,
    )

    # 调用 cycle_bounds 获取 (start, end)，供后续业务分支继续处理。
    start, end = reset_runtime.cycle_bounds(
        policy,
        datetime(2026, 3, 8, 12, tzinfo=UTC),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert start == datetime(2026, 3, 8, 7, tzinfo=UTC)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert end == datetime(2026, 3, 9, 7, tzinfo=UTC)


# 业务意图：验证 方法 test_custom_rrule_rejects_unconstrained_tokens 覆盖的业务场景、约束条件和异常边界。
def test_custom_rrule_rejects_unconstrained_tokens() -> None:
    """验证 方法 test_custom_rrule_rejects_unconstrained_tokens 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _policy 获取 policy，供后续业务分支继续处理。
    policy = _policy("custom", custom_rrule="FREQ=DAILY;BYHOUR=2")

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as error:
        # 调用 cycle_bounds 完成当前阶段的外部交互或状态处理。
        reset_runtime.cycle_bounds(policy, datetime(2026, 8, 7, tzinfo=UTC))

    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.code == "custom_rrule_invalid"


# 业务意图：验证 方法 test_custom_rrule_supported_frequencies_are_deterministic 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize(
    ("rrule", "at", "expected"),
    (
        (
            "FREQ=DAILY;INTERVAL=2",
            datetime(2026, 8, 8, 12, tzinfo=UTC),
            (datetime(2026, 8, 7, tzinfo=UTC), datetime(2026, 8, 9, tzinfo=UTC)),
        ),
        (
            "FREQ=WEEKLY;BYDAY=WE",
            datetime(2026, 8, 8, 12, tzinfo=UTC),
            (datetime(2026, 8, 5, tzinfo=UTC), datetime(2026, 8, 12, tzinfo=UTC)),
        ),
        (
            "FREQ=YEARLY;BYMONTH=4;BYMONTHDAY=15",
            datetime(2026, 8, 8, 12, tzinfo=UTC),
            (datetime(2026, 4, 15, tzinfo=UTC), datetime(2027, 4, 15, tzinfo=UTC)),
        ),
    ),
)
def test_custom_rrule_supported_frequencies_are_deterministic(rrule, at, expected) -> None:
    """验证 方法 test_custom_rrule_supported_frequencies_are_deterministic 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _policy 获取 policy，供后续业务分支继续处理。
    policy = _policy(
        "custom",
        custom_rrule=rrule,
        anchor_day=None,
        anchor_weekday=None,
        anchor_month=None,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert reset_runtime.cycle_bounds(policy, at) == expected


# 业务意图：验证 方法 test_custom_rrule_rejects_ambiguous_or_unbounded_shapes 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize(
    "rrule",
    (
        None,
        "FREQ=HOURLY",
        "FREQ=DAILY;INTERVAL=0",
        "FREQ=DAILY;BYDAY=MO",
        "FREQ=WEEKLY;BYDAY=XX",
        "FREQ=MONTHLY;BYMONTH=2",
        "FREQ=YEARLY;BYMONTH=13",
        "FREQ=MONTHLY;BYMONTHDAY=0",
    ),
)
def test_custom_rrule_rejects_ambiguous_or_unbounded_shapes(rrule) -> None:
    """验证 方法 test_custom_rrule_rejects_ambiguous_or_unbounded_shapes 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _policy 获取 policy，供后续业务分支继续处理。
    policy = _policy(
        "custom",
        custom_rrule=rrule,
        anchor_day=None,
        anchor_weekday=None,
        anchor_month=None,
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as captured:
        # 调用 validate_cycle_policy 完成当前阶段的外部交互或状态处理。
        reset_runtime.validate_cycle_policy(policy)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured.value.code == "custom_rrule_invalid"


# 业务意图：验证 方法 test_cycle_policy_validation_fails_closed 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize(
    ("period_type", "overrides", "code"),
    (
        ("invalid", {}, "cycle_period_invalid"),
        ("daily", {"timezone": "No/Such_Zone"}, "cycle_timezone_invalid"),
        ("weekly", {"anchor_weekday": None}, "cycle_anchor_invalid"),
        ("monthly", {"anchor_day": None}, "cycle_anchor_invalid"),
        ("yearly", {"anchor_month": None}, "cycle_anchor_invalid"),
        ("monthly", {"anchor_day": 32}, "cycle_anchor_invalid"),
        ("yearly", {"anchor_month": 13}, "cycle_anchor_invalid"),
    ),
)
def test_cycle_policy_validation_fails_closed(period_type, overrides, code) -> None:
    """验证 方法 test_cycle_policy_validation_fails_closed 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {"custom_rrule": None, **overrides}
    # 调用 _policy 获取 policy，供后续业务分支继续处理。
    policy = _policy(period_type, **values)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as captured:
        # 调用 validate_cycle_policy 完成当前阶段的外部交互或状态处理。
        reset_runtime.validate_cycle_policy(policy)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured.value.code == code


# 业务意图：验证 方法 test_monthly_and_quarterly_bounds_clamp_short_months 覆盖的业务场景、约束条件和异常边界。
def test_monthly_and_quarterly_bounds_clamp_short_months() -> None:
    """验证 方法 test_monthly_and_quarterly_bounds_clamp_short_months 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 cycle_bounds 获取 monthly，供后续业务分支继续处理。
    monthly = reset_runtime.cycle_bounds(
        _policy("monthly", anchor_day=31),
        datetime(2026, 2, 15, tzinfo=UTC),
    )
    # 调用 cycle_bounds 获取 quarterly，供后续业务分支继续处理。
    quarterly = reset_runtime.cycle_bounds(
        _policy("quarterly", anchor_day=31),
        datetime(2026, 5, 15, tzinfo=UTC),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert monthly == (
        datetime(2026, 1, 31, tzinfo=UTC),
        datetime(2026, 2, 28, tzinfo=UTC),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert quarterly[0] < datetime(2026, 5, 15, tzinfo=UTC) < quarterly[1]


# 业务意图：验证 方法 test_funding_blocked_never_expires_or_partially_credits_old_cycle 覆盖的业务场景、约束条件和异常边界。
def test_funding_blocked_never_expires_or_partially_credits_old_cycle() -> None:
    """验证 方法 test_funding_blocked_never_expires_or_partially_credits_old_cycle 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 plan_cycle_transition 获取 plan，供后续业务分支继续处理。
    plan = reset_runtime.plan_cycle_transition(
        available_quota_eq=Decimal("40"),
        reservation_liability_quota_eq=Decimal("5"),
        allocation_quota_eq=Decimal("100"),
        funding_available_quota_eq=Decimal("99"),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert plan["new_cycle_status"] == "funding_blocked"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert plan["old_cycle_status"] == "active"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert plan["expired_quota_eq"] == Decimal("0")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert plan["credited_quota_eq"] == Decimal("0")


# 业务意图：验证 方法 test_cycle_transition_always_expires_old_available 覆盖的业务场景、约束条件和异常边界。
def test_cycle_transition_always_expires_old_available() -> None:
    """验证 方法 test_cycle_transition_always_expires_old_available 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 plan_cycle_transition 获取 transition，供后续业务分支继续处理。
    transition = reset_runtime.plan_cycle_transition(
        available_quota_eq=Decimal("40"),
        reservation_liability_quota_eq=Decimal("0"),
        allocation_quota_eq=Decimal("100"),
        funding_available_quota_eq=Decimal("100"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert transition["expired_quota_eq"] == Decimal("40.000000000000")


# 业务意图：验证 方法 test_worker_and_gate_entrypoints_use_cycle_semantics 覆盖的业务场景、约束条件和异常边界。
def test_worker_and_gate_entrypoints_use_cycle_semantics() -> None:
    """验证 方法 test_worker_and_gate_entrypoints_use_cycle_semantics 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert reset_runtime.quota_reset_loop is reset_runtime.quota_cycle_loop
    # 保证内部不变量成立，避免无效状态继续传播。
    assert reset_runtime.QuotaResetGate is reset_runtime.QuotaCycleGate
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "estimated_fact_factory" in signature(reset_runtime.process_unknown_usage_deadlines).parameters


# 业务意图：验证 方法 test_legacy_reset_and_source_lot_symbols_are_absent 覆盖的业务场景、约束条件和异常边界。
def test_legacy_reset_and_source_lot_symbols_are_absent() -> None:
    """验证 方法 test_legacy_reset_and_source_lot_symbols_are_absent 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 getsource 获取 source，供后续业务分支继续处理。
    source = __import__("inspect").getsource(reset_runtime)
    # 遍历 {'BudgetAccount', 'QuotaGrant', 'QuotaPool', 'QuotaResetPolicy', 'Quota…，逐项执行当前集合的处理逻辑。
    for symbol in {
        "BudgetAccount",
        "QuotaGrant",
        "QuotaPool",
        "QuotaResetPolicy",
        "QuotaResetRun",
        "QuotaResetWaitingRequest",
        "QuotaSourceLot",
    }:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert symbol not in source
