"""周额度提前恢复对应的可能官方赠送重置推断。

上游窗口继续保留已用比例语义；本模块只为 S7 计数临时归一化可用比例，
不覆盖 ``AccountQuotaWindow`` 的任何原始额度字段。
"""

# 模块说明：实现 possible_resets 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 dataclass 依赖，使 possible_resets 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 UTC, datetime 依赖，使 possible_resets 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 possible_resets 使用标准接口完成其职责
from decimal import Decimal

# 装配 Protocol 依赖，使 possible_resets 使用标准接口完成其职责
from typing import Protocol


# 调用 Decimal 获取 POSSIBLE_RESET_AVAILABLE_THRESHOLD，供后续业务分支继续处理。
POSSIBLE_RESET_AVAILABLE_THRESHOLD = Decimal("0.95")


# 业务意图：可用于归一化可用比例的最小窗口字段。
class AvailabilitySample(Protocol):
    """可用于归一化可用比例的最小窗口字段。"""

    # 准备 limit_value，作为当前流程的中间状态或输出数据。
    @property
    def limit_value(self) -> Decimal | None: ...
    # 准备 used_value，作为当前流程的中间状态或输出数据。
    @property
    def used_value(self) -> Decimal | None: ...
    # 准备 remaining_value，作为当前流程的中间状态或输出数据。
    @property
    def remaining_value(self) -> Decimal | None: ...
    # 准备 utilization，作为当前流程的中间状态或输出数据。
    @property
    def utilization(self) -> Decimal | None: ...
    # 准备 reset_at，作为当前流程的中间状态或输出数据。
    @property
    def reset_at(self) -> datetime | None: ...
    # 准备 observed_at，作为当前流程的中间状态或输出数据。
    @property
    def observed_at(self) -> datetime: ...


# 业务意图：一个周窗口在当前订阅周期内的可能重置计数状态。
@dataclass(frozen=True)
class PossibleResetCounterState:
    """一个周窗口在当前订阅周期内的可能重置计数状态。"""

    # 准备 cycle_id，作为当前流程的中间状态或输出数据。
    cycle_id: int | None
    # 准备 count，作为当前流程的中间状态或输出数据。
    count: int | None
    # 准备 last_marker，作为当前流程的中间状态或输出数据。
    last_marker: str | None


# 业务意图：只接受真实的 0~1 比例，不对异常上游数据静默截断。
def _valid_ratio(value: Decimal) -> Decimal | None:
    """只接受真实的 0~1 比例，不对异常上游数据静默截断。"""
    # 只有闭区间内的比例才可用于“可用额度”阈值判断，越界值返回 None 交由调用方降级。
    return value if Decimal("0") <= value <= Decimal("1") else None


# 业务意图：按 remaining、utilization、used 的优先级归一化可用比例。
def available_ratio(sample: AvailabilitySample) -> Decimal | None:
    """按 remaining、utilization、used 的优先级归一化可用比例。

    ``utilization`` 在当前额度契约中表示已用比例，因此需要用 ``1 - utilization``。
    """
    # 准备 limit，作为当前流程的中间状态或输出数据。
    limit = sample.limit_value
    # 优先使用 remaining/limit，前提是 limit 为正且 remaining 已由上游提供。
    if limit is not None and limit > 0 and sample.remaining_value is not None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _valid_ratio(sample.remaining_value / limit)
    # 没有 remaining 时使用契约定义的 utilization=已用比例，转换为 1-utilization。
    if sample.utilization is not None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _valid_ratio(Decimal("1") - sample.utilization)
    # 最后才从 used/limit 反推可用比例；limit 非正或 used 缺失时不能可靠计算。
    if limit is not None and limit > 0 and sample.used_value is not None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _valid_ratio(Decimal("1") - (sample.used_value / limit))
    # 三种可确认来源都缺失或越界时不猜测可用比例。
    return None


# 业务意图：将库内 naive UTC 或带时区时间统一为 aware UTC。
def _utc(value: datetime) -> datetime:
    """将库内 naive UTC 或带时区时间统一为 aware UTC。"""
    # persistence 可能返回 naive UTC；带时区值则换算到同一 UTC 轴。
    if value.tzinfo is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value.replace(tzinfo=UTC)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.astimezone(UTC)


# 业务意图：判断周额度是否在旧官方截止时间前恢复到至少 95%。
def is_possible_official_gifted_reset(
    previous: AvailabilitySample,
    current: AvailabilitySample,
) -> bool:
    """判断周额度是否在旧官方截止时间前恢复到至少 95%。"""
    # 没有旧 reset 或当前观测已经到达旧 reset 后，就不能认定是提前恢复。
    if previous.reset_at is None or _utc(current.observed_at) >= _utc(previous.reset_at):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False
    # 调用 available_ratio 获取 previous_available，供后续业务分支继续处理。
    previous_available = available_ratio(previous)
    # 调用 available_ratio 获取 current_available，供后续业务分支继续处理。
    current_available = available_ratio(current)
    # 只有旧值低于阈值、当前值达到阈值且两次比例都可确认，才构成可能赠送重置。
    return (
        previous_available is not None
        and current_available is not None
        and previous_available < POSSIBLE_RESET_AVAILABLE_THRESHOLD
        and current_available >= POSSIBLE_RESET_AVAILABLE_THRESHOLD
    )


# 业务意图：生成同一观测稳定的最近推断标记。
def _marker(observed_at: datetime) -> str:
    """生成同一观测稳定的最近推断标记。"""
    # 调用 replace 获取 timestamp，供后续业务分支继续处理。
    timestamp = _utc(observed_at).isoformat().replace("+00:00", "Z")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return f"weekly-available-95:{timestamp}"


# 业务意图：计算 LWW 更新后的可能重置计数；首次观测只建立基线。
def next_possible_reset_counter(
    *,
    is_weekly: bool,
    previous: AvailabilitySample | None,
    current: AvailabilitySample,
    previous_state: PossibleResetCounterState | None,
    current_cycle_id: int | None,
) -> PossibleResetCounterState:
    """计算 LWW 更新后的可能重置计数；首次观测只建立基线。

    非 weekly 或没有当前周期时返回空状态；周期变化会清零旧计数；同一周期只有
    检测到提前恢复才递增，并用当前观测时间生成幂等 marker。
    """
    # 只有周窗口且有周期 ID 才能跨观测累计；其他窗口/无周期不建立计数。
    # 通用查询直接展示上游事实，不再为它推断赠送重置次数。
    attributes = getattr(current, "attributes", {}) or {}
    # 根据 is_weekly、current_cycle_id、attributes.get 识别可提前完成的路径，避免继续执行后续步骤
    if attributes.get("data_origin") == "upstream" or not is_weekly or current_cycle_id is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return PossibleResetCounterState(None, None, None)
    # 有周期 ID 时必须是正整数，否则无法建立稳定的计数归属。
    if current_cycle_id <= 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("current_cycle_id must be positive")
    # 没有上一条窗口观测时只初始化当前周期计数，不把首次读数误判为重置。
    if previous is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return PossibleResetCounterState(current_cycle_id, 0, None)

    # previous_state 缺失或属于其他周期时开启新计数；同周期则继承已有 count/marker。
    cycle_changed = previous_state is None or previous_state.cycle_id != current_cycle_id
    # 准备 count，作为当前流程的中间状态或输出数据。
    count = 0 if cycle_changed or previous_state is None or previous_state.count is None else previous_state.count
    # 准备 marker，作为当前流程的中间状态或输出数据。
    marker = None if cycle_changed or previous_state is None else previous_state.last_marker
    # 只有满足官方 reset 尚未到期且可用比例跨过 95% 阈值时才累计一次可能重置。
    if is_possible_official_gifted_reset(previous, current):
        # 准备 count，作为当前流程的中间状态或输出数据。
        count += 1
        # 调用 _marker 获取 marker，供后续业务分支继续处理。
        marker = _marker(current.observed_at)
    # 返回当前周期的最新计数和 marker，供持久化层按 LWW 规则保存。
    return PossibleResetCounterState(current_cycle_id, count, marker)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "POSSIBLE_RESET_AVAILABLE_THRESHOLD",
    "PossibleResetCounterState",
    "available_ratio",
    "is_possible_official_gifted_reset",
    "next_possible_reset_counter",
]
