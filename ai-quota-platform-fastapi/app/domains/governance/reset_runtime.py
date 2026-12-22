"""Quota-cycle boundary processing and unknown-usage liability gates."""

# 模块说明：实现 reset_runtime 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 reset_runtime 使用标准接口完成其职责
import asyncio

# 装配 monthrange 依赖，使 reset_runtime 使用标准接口完成其职责
from calendar import monthrange

# 装配 Awaitable, Callable, Mapping 依赖，使 reset_runtime 使用标准接口完成其职责
from collections.abc import Awaitable, Callable, Mapping

# 装配 datetime, timedelta 依赖，使 reset_runtime 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 Decimal 依赖，使 reset_runtime 使用标准接口完成其职责
from decimal import Decimal

# 装配 logging 依赖，使 reset_runtime 使用标准接口完成其职责
import logging

# 装配 ZoneInfo 依赖，使 reset_runtime 使用标准接口完成其职责
from zoneinfo import ZoneInfo

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用共享边界 app.background.item_logging，避免在本模块复制其规则
from app.background.item_logging import item_scope, log_item_result

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt

# 复用共享边界 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import (
    ZERO,
    GovernanceError,
    QuotaTransactionActorType,
    QuotaTransactionEventCode,
    SettlementInstruction,
    as_utc,
    cycle_is_open,
    db_time,
    quantize_quota_eq,
    utc_now,
)

# Cycle entry points share one caller-owned account-first transaction.
from app.domains.governance.cycle_locks import CycleLocks, discover_cycle, lock_cycle_accounts, lock_cycle_rows

# 复用共享边界 app.domains.governance.ledger，避免在本模块复制其规则
from app.domains.governance.ledger import QuotaLedgerService

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import (
    QuotaAccount,
    QuotaBalanceProjection,
    QuotaCycle,
    QuotaCyclePolicy,
    QuotaCycleWaitingRequest,
    QuotaReservation,
)

# 复用共享边界 app.domains.governance.repository，避免在本模块复制其规则
from app.domains.governance.repository import SqlAlchemyGovernanceRepository

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# Quota resets, reporting and exports resolve DST through the same calendar primitive.
from app.utils.business_calendar import local_boundary, shift_month


# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger(__name__)


# 业务意图：返回周期 worker 使用的当前 UTC 时间。
def _now() -> datetime:
    """返回周期 worker 使用的当前 UTC 时间。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return utc_now()


# 准备 _CUSTOM_WEEKDAYS，作为当前流程的中间状态或输出数据。
_CUSTOM_WEEKDAYS = {
    "MO": 0,
    "TU": 1,
    "WE": 2,
    "TH": 3,
    "FR": 4,
    "SA": 5,
    "SU": 6,
}
# 准备 _CUSTOM_KEYS，作为当前流程的中间状态或输出数据。
_CUSTOM_KEYS = {"FREQ", "INTERVAL", "BYDAY", "BYMONTHDAY", "BYMONTH"}


# 业务意图：解析受限的自定义周期规则，并拒绝未支持的字段和取值。
def _parse_custom_rrule(policy: QuotaCyclePolicy) -> dict[str, int | str]:
    """解析受限的自定义周期规则，并拒绝未支持的字段和取值。"""
    # 调用 upper 获取 raw，供后续业务分支继续处理。
    raw = str(policy.custom_rrule or "").strip().upper()
    # 同时接受完整 RRULE 前缀和配置文件中的裸规则，内部统一按裸规则解析。
    if raw.startswith("RRULE:"):
        # 准备 raw，作为当前流程的中间状态或输出数据。
        raw = raw[6:]
    # 根据 not raw 选择对应业务分支。
    if not raw:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("custom_rrule_invalid", "custom cycle RRULE is required", status_code=400)
    # 准备 values，作为当前流程的中间状态或输出数据。
    values: dict[str, str] = {}
    # 遍历 raw.split(';')，逐项执行当前集合的处理逻辑。
    for item in raw.split(";"):
        # 调用 partition 获取 (key, separator, value)，供后续业务分支继续处理。
        key, separator, value = item.partition("=")
        # 只允许白名单字段且每个字段出现一次，避免宽松解析产生不同周期含义。
        if not separator or key in values or key not in _CUSTOM_KEYS or not value:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError("custom_rrule_invalid", "custom cycle RRULE is not allowed", status_code=400)
        # 准备 values[key]，作为当前流程的中间状态或输出数据。
        values[key] = value
    # 调用 get 获取 frequency，供后续业务分支继续处理。
    frequency = values.get("FREQ")
    # 根据 frequency not in {'DAILY', 'WEEKLY', 'MONTHLY', 'YEARLY'} 选择对应业务分支。
    if frequency not in {"DAILY", "WEEKLY", "MONTHLY", "YEARLY"}:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("custom_rrule_invalid", "custom RRULE frequency is not allowed", status_code=400)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 int 获取 interval，供后续业务分支继续处理。
        interval = int(values.get("INTERVAL", "1"))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("custom_rrule_invalid", "custom RRULE interval is invalid", status_code=400) from exc
    # 根据 interval <= 0 选择对应业务分支。
    if interval <= 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("custom_rrule_invalid", "custom RRULE interval must be positive", status_code=400)

    # 业务意图：处理 方法 _single_int 对应的领域操作、校验或转换。
    def _single_int(key: str) -> int | None:
        # 可选数值字段保持 None，让调用方回退到策略的 anchor 配置。
        """处理 方法 _single_int 对应的领域操作、校验或转换。"""
        # 根据 key not in values 选择对应业务分支。
        if key not in values:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 根据 ',' in values[key] 选择对应业务分支。
        if "," in values[key]:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError("custom_rrule_invalid", f"custom RRULE {key} must have one value", status_code=400)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return int(values[key])
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except ValueError as exc:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError("custom_rrule_invalid", f"custom RRULE {key} is invalid", status_code=400) from exc

    # 调用 get 获取 byday，供后续业务分支继续处理。
    byday = values.get("BYDAY")
    # 准备 weekday，作为当前流程的中间状态或输出数据。
    weekday = None
    # 根据 byday is not None 选择对应业务分支。
    if byday is not None:
        # 自定义周规则只接受单个两字母星期缩写。
        if "," in byday or byday not in _CUSTOM_WEEKDAYS:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError("custom_rrule_invalid", "custom RRULE BYDAY is invalid", status_code=400)
        # 准备 weekday，作为当前流程的中间状态或输出数据。
        weekday = _CUSTOM_WEEKDAYS[byday]
    # 调用 _single_int 获取 monthday，供后续业务分支继续处理。
    monthday = _single_int("BYMONTHDAY")
    # 调用 _single_int 获取 month，供后续业务分支继续处理。
    month = _single_int("BYMONTH")
    # 根据 monthday is not None and (not 1 <= monthday <= 31) 选择对应业务分支。
    if monthday is not None and not 1 <= monthday <= 31:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("custom_rrule_invalid", "custom RRULE BYMONTHDAY is invalid", status_code=400)
    # 根据 month is not None and (not 1 <= month <= 12) 选择对应业务分支。
    if month is not None and not 1 <= month <= 12:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("custom_rrule_invalid", "custom RRULE BYMONTH is invalid", status_code=400)
    # 根据 frequency != 'WEEKLY' and weekday is not None 选择对应业务分支。
    if frequency != "WEEKLY" and weekday is not None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("custom_rrule_invalid", "custom RRULE BYDAY is only supported weekly", status_code=400)
    # 根据 frequency not in {'MONTHLY', 'YEARLY'} and monthday is not None 选择对应业务分支。
    if frequency not in {"MONTHLY", "YEARLY"} and monthday is not None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError(
            "custom_rrule_invalid", "custom RRULE BYMONTHDAY is not supported for this frequency", status_code=400
        )
    # 根据 frequency != 'YEARLY' and month is not None 选择对应业务分支。
    if frequency != "YEARLY" and month is not None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("custom_rrule_invalid", "custom RRULE BYMONTH is only supported yearly", status_code=400)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "frequency": frequency,
        "interval": interval,
        "weekday": weekday if weekday is not None else int(policy.anchor_weekday or 0),
        "monthday": monthday if monthday is not None else int(policy.anchor_day or 1),
        "month": month if month is not None else int(policy.anchor_month or 1),
    }


# 业务意图：把本地墙上时间解析为可往返的时区边界，绕过夏令时空洞。
def _resolve_local_boundary(zone: ZoneInfo, value: datetime) -> datetime:
    """把本地墙上时间解析为可往返的时区边界，绕过夏令时空洞。"""
    # Preserve minute precision and the existing local-aware return contract.
    try:
        # 将 local_boundary(…).astimezone、zone、local_boundary、valu… 交还调用方，作为 _resolve_local_boundary 的处理结果
        return local_boundary(value.replace(second=0, microsecond=0), zone).astimezone(zone)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except ValueError as exc:
        # 终止 _resolve_local_boundary 此条失败路径，将异常交给调用方决定后续处理
        raise GovernanceError(
            "cycle_boundary_invalid", "cycle boundary could not be resolved in its timezone", status_code=400
        ) from exc


# 业务意图：按月移动日期并将月末日裁剪到目标月份的有效范围。
def _shift_months(value: datetime, months: int, *, day: int | None = None) -> datetime:
    """按月移动日期并将月末日裁剪到目标月份的有效范围。"""
    # Preserve the policy's original month-day while clipping only the target month.
    return shift_month(value, months, anchor_day=day)


# 业务意图：根据年度规则构造指定年份的本地周期边界。
def _yearly_boundary(year: int, rule: Mapping[str, int | str], hour: int, minute: int) -> datetime:
    """根据年度规则构造指定年份的本地周期边界。"""
    # 调用 int 获取 month，供后续业务分支继续处理。
    month = int(rule["month"])
    # 调用 min 获取 day，供后续业务分支继续处理。
    day = min(int(rule["monthday"]), monthrange(year, month)[1])
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return datetime(year, month, day, hour, minute)


# 业务意图：计算自定义 RRULE 在给定时刻之前最近的周期起点。
def _custom_previous_boundary(policy: QuotaCyclePolicy, at: datetime) -> datetime:
    """计算自定义 RRULE 在给定时刻之前最近的周期起点。"""
    # 调用 _parse_custom_rrule 获取 rule，供后续业务分支继续处理。
    rule = _parse_custom_rrule(policy)
    # 调用 ZoneInfo 获取 zone，供后续业务分支继续处理。
    zone = ZoneInfo(policy.timezone)
    # 调用 astimezone 获取 local，供后续业务分支继续处理。
    local = as_utc(at).astimezone(zone)
    # 调用 replace 获取 wall，供后续业务分支继续处理。
    wall = local.replace(tzinfo=None, second=0, microsecond=0)
    # 调用 int 获取 hour，供后续业务分支继续处理。
    hour = int(policy.anchor_hour or 0)
    # 调用 int 获取 minute，供后续业务分支继续处理。
    minute = int(policy.anchor_minute or 0)
    # 准备 frequency，作为当前流程的中间状态或输出数据。
    frequency = rule["frequency"]
    # 调用 int 获取 interval，供后续业务分支继续处理。
    interval = int(rule["interval"])
    # 各频率先用整数步数定位候选起点，再向前修正到不晚于目标时刻。
    if frequency == "DAILY":
        # 调用 datetime 获取 epoch，供后续业务分支继续处理。
        epoch = datetime(1970, 1, 1, hour, minute)
        # 准备 steps，作为当前流程的中间状态或输出数据。
        steps = (wall.date() - epoch.date()).days // interval
        # 准备 candidate，作为当前流程的中间状态或输出数据。
        candidate = epoch + timedelta(days=steps * interval)
    # 根据 frequency == 'WEEKLY' 选择对应业务分支。
    elif frequency == "WEEKLY":
        # 调用 datetime 获取 epoch，供后续业务分支继续处理。
        epoch = datetime(1970, 1, 5 + int(rule["weekday"]), hour, minute)
        # 准备 steps，作为当前流程的中间状态或输出数据。
        steps = (wall.date() - epoch.date()).days // (7 * interval)
        # 准备 candidate，作为当前流程的中间状态或输出数据。
        candidate = epoch + timedelta(days=steps * 7 * interval)
    # 根据 frequency == 'MONTHLY' 选择对应业务分支。
    elif frequency == "MONTHLY":
        # 调用 datetime 获取 epoch，供后续业务分支继续处理。
        epoch = datetime(1970, 1, int(rule["monthday"]), hour, minute)
        # 准备 month_steps，作为当前流程的中间状态或输出数据。
        month_steps = (wall.year - epoch.year) * 12 + wall.month - epoch.month
        # 调用 _shift_months 获取 candidate，供后续业务分支继续处理。
        candidate = _shift_months(epoch, (month_steps // interval) * interval, day=int(rule["monthday"]))
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 准备 year_steps，作为当前流程的中间状态或输出数据。
        year_steps = wall.year - 1970
        # 调用 _yearly_boundary 获取 candidate，供后续业务分支继续处理。
        candidate = _yearly_boundary(1970 + (year_steps // interval) * interval, rule, hour, minute)
    # 持续处理当前状态，直到业务退出条件成立。
    while candidate > wall:
        # 月/年边界不能用固定天数推进，必须按日历单位回退。
        if frequency == "DAILY":
            # 调用 timedelta 获取 candidate，供后续业务分支继续处理。
            candidate -= timedelta(days=interval)
        # 根据 frequency == 'WEEKLY' 选择对应业务分支。
        elif frequency == "WEEKLY":
            # 调用 timedelta 获取 candidate，供后续业务分支继续处理。
            candidate -= timedelta(days=7 * interval)
        # 根据 frequency == 'MONTHLY' 选择对应业务分支。
        elif frequency == "MONTHLY":
            # 调用 _shift_months 获取 candidate，供后续业务分支继续处理。
            candidate = _shift_months(candidate, -interval, day=int(rule["monthday"]))
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 _yearly_boundary 获取 candidate，供后续业务分支继续处理。
            candidate = _yearly_boundary(candidate.year - interval, rule, hour, minute)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _resolve_local_boundary(zone, candidate)


# 业务意图：根据自定义规则计算当前周期起点之后的下一个边界。
def _custom_next_boundary(policy: QuotaCyclePolicy, start: datetime) -> datetime:
    """根据自定义规则计算当前周期起点之后的下一个边界。"""
    # 调用 _parse_custom_rrule 获取 rule，供后续业务分支继续处理。
    rule = _parse_custom_rrule(policy)
    # 准备 frequency，作为当前流程的中间状态或输出数据。
    frequency = rule["frequency"]
    # 调用 int 获取 interval，供后续业务分支继续处理。
    interval = int(rule["interval"])
    # 调用 replace 获取 wall，供后续业务分支继续处理。
    wall = start.astimezone(ZoneInfo(policy.timezone)).replace(tzinfo=None)
    # next boundary 沿用同一频率的日历步进，避免月末裁剪漂移。
    if frequency == "DAILY":
        # 准备 next_wall，作为当前流程的中间状态或输出数据。
        next_wall = wall + timedelta(days=interval)
    # 根据 frequency == 'WEEKLY' 选择对应业务分支。
    elif frequency == "WEEKLY":
        # 准备 next_wall，作为当前流程的中间状态或输出数据。
        next_wall = wall + timedelta(days=7 * interval)
    # 根据 frequency == 'MONTHLY' 选择对应业务分支。
    elif frequency == "MONTHLY":
        # 调用 _shift_months 获取 next_wall，供后续业务分支继续处理。
        next_wall = _shift_months(wall, interval, day=int(rule["monthday"]))
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 _yearly_boundary 获取 next_wall，供后续业务分支继续处理。
        next_wall = _yearly_boundary(
            wall.year + interval,
            rule,
            wall.hour,
            wall.minute,
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _resolve_local_boundary(ZoneInfo(policy.timezone), next_wall)


# 业务意图：返回自定义周期对应的 UTC 半开区间。
def _custom_cycle_bounds(policy: QuotaCyclePolicy, at: datetime) -> tuple[datetime, datetime]:
    """返回自定义周期对应的 UTC 半开区间。"""
    # 调用 _custom_previous_boundary 获取 start，供后续业务分支继续处理。
    start = _custom_previous_boundary(policy, at)
    # 调用 _custom_next_boundary 获取 end，供后续业务分支继续处理。
    end = _custom_next_boundary(policy, start)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return as_utc(start), as_utc(end)


# 业务意图：校验周期类型、时区、锚点、RRULE 和分配金额。
def validate_cycle_policy(policy: QuotaCyclePolicy) -> None:
    """校验周期类型、时区、锚点、RRULE 和分配金额。"""
    # 先验证通用周期和时区，再验证只适用于特定频率的 anchor 字段。
    if not isinstance(policy.period_type, str) or policy.period_type not in {
        "daily",
        "weekly",
        "monthly",
        "quarterly",
        "yearly",
        "custom",
    }:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("cycle_period_invalid", "cycle period type is invalid", status_code=400)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 ZoneInfo 完成当前阶段的外部交互或状态处理。
        ZoneInfo(policy.timezone)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("cycle_timezone_invalid", "cycle timezone is invalid", status_code=400) from exc
    # 根据 not 0 <= int(policy.anchor_hour) <= 23 or not 0 <= int(policy.anchor_minute) <= 59 选择对应业务分支。
    for field in ("anchor_day", "anchor_month", "anchor_weekday", "anchor_hour", "anchor_minute"):
        value = getattr(policy, field)
        if value is None and field not in {"anchor_hour", "anchor_minute"}:
            continue
        if type(value) is not int:
            raise GovernanceError("cycle_anchor_invalid", "cycle anchors must be integers", status_code=400)
    if policy.custom_rrule is not None and (
        not isinstance(policy.custom_rrule, str) or len(policy.custom_rrule) > 1024
    ):
        raise GovernanceError("custom_rrule_invalid", "invalid custom schedule", status_code=400)
    if not 0 <= int(policy.anchor_hour) <= 23 or not 0 <= int(policy.anchor_minute) <= 59:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("cycle_anchor_invalid", "cycle anchor time is invalid", status_code=400)
    # 根据 policy.period_type == 'custom' 选择对应业务分支。
    if policy.period_type == "custom":
        # custom 必须通过受限解析器；普通周期禁止携带自定义 RRULE。
        _parse_custom_rrule(policy)
    # 根据 policy.custom_rrule is not None 选择对应业务分支。
    elif policy.custom_rrule is not None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("custom_rrule_invalid", "custom RRULE is only valid for custom cycles", status_code=400)
    # 根据 policy.period_type == 'weekly' and policy.anchor_weekday is None 选择对应业务分支。
    if policy.period_type == "weekly" and policy.anchor_weekday is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("cycle_anchor_invalid", "weekly cycles require anchor_weekday", status_code=400)
    # 根据 policy.period_type in {'monthly', 'quarterly', 'yearly'} and policy.anchor_day is… 选择对应业务分支。
    if policy.period_type in {"monthly", "quarterly", "yearly"} and policy.anchor_day is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("cycle_anchor_invalid", "calendar cycles require anchor_day", status_code=400)
    # 根据 policy.period_type == 'yearly' and policy.anchor_month is None 选择对应业务分支。
    if policy.period_type == "yearly" and policy.anchor_month is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("cycle_anchor_invalid", "yearly cycles require anchor_month", status_code=400)
    # 根据 policy.anchor_day is not None and (not 1 <= int(policy.anchor_day) <= 31) 选择对应业务分支。
    if policy.anchor_day is not None and not 1 <= int(policy.anchor_day) <= 31:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("cycle_anchor_invalid", "anchor_day is invalid", status_code=400)
    # 根据 policy.anchor_month is not None and (not 1 <= int(policy.anchor_month) <= 12) 选择对应业务分支。
    if policy.anchor_month is not None and not 1 <= int(policy.anchor_month) <= 12:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("cycle_anchor_invalid", "anchor_month is invalid", status_code=400)
    # 根据 policy.anchor_weekday is not None and (not 0 <= int(policy.anchor_weekday) <= 6) 选择对应业务分支。
    if policy.anchor_weekday is not None and not 0 <= int(policy.anchor_weekday) <= 6:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("cycle_anchor_invalid", "anchor_weekday is invalid", status_code=400)
    # 调用 quantize_quota_eq 完成当前阶段的外部交互或状态处理。
    try:
        quantize_quota_eq(policy.allocation_quota_eq)
    except ValueError as exc:
        raise GovernanceError("cycle_allocation_invalid", str(exc), status_code=400) from exc


# 业务意图：按日、周、月、季或年策略计算本地日历边界。
def _local_boundary(policy: QuotaCyclePolicy, value: datetime) -> datetime:
    """按日、周、月、季或年策略计算本地日历边界。"""
    # 调用 replace 获取 local，供后续业务分支继续处理。
    local = (
        as_utc(value)
        .astimezone(ZoneInfo(policy.timezone))
        .replace(
            hour=policy.anchor_hour,
            minute=policy.anchor_minute,
            second=0,
            microsecond=0,
        )
    )
    # 各日历频率只负责构造本地候选点，最终统一经 DST 往返解析。
    if policy.period_type == "daily":
        # 准备 boundary，作为当前流程的中间状态或输出数据。
        boundary = local
    # 根据 policy.period_type == 'weekly' 选择对应业务分支。
    elif policy.period_type == "weekly":
        # 准备 weekday，作为当前流程的中间状态或输出数据。
        weekday = policy.anchor_weekday if policy.anchor_weekday is not None else 0
        # 准备 boundary，作为当前流程的中间状态或输出数据。
        boundary = local - timedelta(days=(local.weekday() - weekday) % 7)
    # 根据 policy.period_type == 'monthly' 选择对应业务分支。
    elif policy.period_type == "monthly":
        # 调用 min 获取 day，供后续业务分支继续处理。
        day = min(policy.anchor_day or 1, monthrange(local.year, local.month)[1])
        # 调用 replace 获取 boundary，供后续业务分支继续处理。
        boundary = local.replace(day=day)
    # 根据 policy.period_type == 'quarterly' 选择对应业务分支。
    elif policy.period_type == "quarterly":
        # 准备 month，作为当前流程的中间状态或输出数据。
        month = ((local.month - 1) // 3) * 3 + 1
        # 调用 min 获取 day，供后续业务分支继续处理。
        day = min(policy.anchor_day or 1, monthrange(local.year, month)[1])
        # 调用 replace 获取 boundary，供后续业务分支继续处理。
        boundary = local.replace(month=month, day=day)
    # 根据 policy.period_type == 'yearly' 选择对应业务分支。
    elif policy.period_type == "yearly":
        # 准备 month，作为当前流程的中间状态或输出数据。
        month = policy.anchor_month or 1
        # 调用 min 获取 day，供后续业务分支继续处理。
        day = min(policy.anchor_day or 1, monthrange(local.year, month)[1])
        # 调用 replace 获取 boundary，供后续业务分支继续处理。
        boundary = local.replace(month=month, day=day)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError(
            "custom_cycle_boundary_unsupported", "custom cycles require a constrained RRULE parser", status_code=400
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _resolve_local_boundary(ZoneInfo(policy.timezone), boundary)


# 业务意图：按策略返回给定时刻所在的连续 UTC 半开周期区间。
def cycle_bounds(policy: QuotaCyclePolicy, at: datetime) -> tuple[datetime, datetime]:
    """按策略返回给定时刻所在的连续 UTC 半开周期区间。"""

    # 月度和季度边界按策略时区解析，再转换为 UTC；区间采用 [start, end)，不重叠也不丢失边界请求。
    if policy.period_type == "custom":
        # custom 的前后边界由 RRULE 专用实现计算。
        return _custom_cycle_bounds(policy, at)

    # 调用 astimezone 获取 local，供后续业务分支继续处理。
    local = as_utc(at).astimezone(ZoneInfo(policy.timezone))
    # 调用 _local_boundary 获取 start，供后续业务分支继续处理。
    start = _local_boundary(policy, local)
    # 根据 start > local 选择对应业务分支。
    if start > local:
        # 当前时刻早于本周期 anchor 时，回退一个对应的日历周期。
        if policy.period_type == "daily":
            # 调用 timedelta 获取 start，供后续业务分支继续处理。
            start -= timedelta(days=1)
        # 根据 policy.period_type == 'weekly' 选择对应业务分支。
        elif policy.period_type == "weekly":
            # 调用 timedelta 获取 start，供后续业务分支继续处理。
            start -= timedelta(days=7)
        # 根据 policy.period_type == 'monthly' 选择对应业务分支。
        elif policy.period_type == "monthly":
            # 准备 month，作为当前流程的中间状态或输出数据。
            month = start.month - 1
            # 准备 year，作为当前流程的中间状态或输出数据。
            year = start.year - (1 if month == 0 else 0)
            # 准备 month，作为当前流程的中间状态或输出数据。
            month = 12 if month == 0 else month
            # 调用 replace 获取 start，供后续业务分支继续处理。
            start = start.replace(
                year=year,
                month=month,
                day=min(policy.anchor_day or 1, monthrange(year, month)[1]),
            )
        # 根据 policy.period_type == 'quarterly' 选择对应业务分支。
        elif policy.period_type == "quarterly":
            # 准备 month，作为当前流程的中间状态或输出数据。
            month = start.month - 3
            # 准备 year，作为当前流程的中间状态或输出数据。
            year = start.year - (1 if month <= 0 else 0)
            # 准备 month，作为当前流程的中间状态或输出数据。
            month = month + 12 if month <= 0 else month
            # 调用 replace 获取 start，供后续业务分支继续处理。
            start = start.replace(
                year=year,
                month=month,
                day=min(policy.anchor_day or 1, monthrange(year, month)[1]),
            )
        # 根据 policy.period_type == 'yearly' 选择对应业务分支。
        elif policy.period_type == "yearly":
            # 调用 replace 获取 start，供后续业务分支继续处理。
            start = start.replace(year=start.year - 1)
    # 根据 policy.period_type == 'daily' 选择对应业务分支。
    if policy.period_type == "daily":
        # end 始终是下一个同类型边界，返回 UTC 半开区间。
        end = start + timedelta(days=1)
    # 根据 policy.period_type == 'weekly' 选择对应业务分支。
    elif policy.period_type == "weekly":
        # 准备 end，作为当前流程的中间状态或输出数据。
        end = start + timedelta(days=7)
    # 根据 policy.period_type == 'monthly' 选择对应业务分支。
    elif policy.period_type == "monthly":
        # 准备 month，作为当前流程的中间状态或输出数据。
        month = start.month + 1
        # 准备 year，作为当前流程的中间状态或输出数据。
        year = start.year + (1 if month == 13 else 0)
        # 准备 month，作为当前流程的中间状态或输出数据。
        month = 1 if month == 13 else month
        # 调用 min 获取 day，供后续业务分支继续处理。
        day = min(policy.anchor_day or 1, monthrange(year, month)[1])
        # 调用 replace 获取 end，供后续业务分支继续处理。
        end = start.replace(year=year, month=month, day=day)
    # 根据 policy.period_type == 'quarterly' 选择对应业务分支。
    elif policy.period_type == "quarterly":
        # 准备 month，作为当前流程的中间状态或输出数据。
        month = start.month + 3
        # 准备 year，作为当前流程的中间状态或输出数据。
        year = start.year + (month - 1) // 12
        # 准备 month，作为当前流程的中间状态或输出数据。
        month = (month - 1) % 12 + 1
        # 调用 min 获取 day，供后续业务分支继续处理。
        day = min(policy.anchor_day or 1, monthrange(year, month)[1])
        # 调用 replace 获取 end，供后续业务分支继续处理。
        end = start.replace(year=year, month=month, day=day)
    # 根据 policy.period_type == 'yearly' 选择对应业务分支。
    elif policy.period_type == "yearly":
        # 调用 replace 获取 end，供后续业务分支继续处理。
        end = start.replace(year=start.year + 1)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError(
            "custom_cycle_boundary_unsupported", "custom cycles require a constrained RRULE parser", status_code=400
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return as_utc(start), as_utc(end)


# 业务意图：根据策略和 UTC 起止时间生成周期幂等键。
def _cycle_key(policy_id: int, start: datetime, end: datetime) -> str:
    """根据策略和 UTC 起止时间生成周期幂等键。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return f"cycle:{policy_id}:{start.isoformat()}:{end.isoformat()}"


# 业务意图：在资金充足和历史责任约束下规划周期状态与金额变化。
def plan_cycle_transition(
    *,
    available_quota_eq: Decimal,
    reservation_liability_quota_eq: Decimal,
    allocation_quota_eq: Decimal,
    funding_available_quota_eq: Decimal | None,
) -> dict[str, Decimal | str]:
    """在资金充足和历史责任约束下规划周期状态与金额变化。"""
    # 调用 quantize_quota_eq 获取 available，供后续业务分支继续处理。
    available = quantize_quota_eq(max(available_quota_eq, ZERO))
    # 调用 quantize_quota_eq 获取 liability，供后续业务分支继续处理。
    liability = quantize_quota_eq(max(reservation_liability_quota_eq, ZERO))
    # 调用 quantize_quota_eq 获取 allocation，供后续业务分支继续处理。
    allocation = quantize_quota_eq(max(allocation_quota_eq, ZERO))
    # 父账户供资不足时只阻断新周期，不抹掉旧周期可用额或冻结责任。
    if funding_available_quota_eq is not None and quantize_quota_eq(max(funding_available_quota_eq, ZERO)) < allocation:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "new_cycle_status": "funding_blocked",
            "old_cycle_status": "active",
            "expired_quota_eq": ZERO,
            "credited_quota_eq": ZERO,
        }
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "new_cycle_status": "active",
        "old_cycle_status": "closed_with_pending_liability" if liability > ZERO else "closed",
        "expired_quota_eq": available,
        "credited_quota_eq": allocation,
    }


# 业务意图：按策略日历幂等创建周期记录，保留历史周期而不覆盖旧事实。
async def create_cycle(
    db: AsyncSession,
    *,
    enterprise_id: int,
    policy_id: int,
    locked: CycleLocks,
    at: datetime | None = None,
    cycle_key: str | None = None,
) -> QuotaCycle:
    """按策略日历幂等创建周期记录，保留历史周期而不覆盖旧事实。"""
    # 调用 SqlAlchemyGovernanceRepository 获取 repository，供后续业务分支继续处理。
    repository = SqlAlchemyGovernanceRepository(db)
    # The caller acquires accounts/projections before policy; create and process share these locks.
    policy = locked.policy
    # 用 policy.enterprise_id、policy.id、enterprise_id、policy_id 守住此处前置约束，不满足合法路径时立即拒绝继续
    if (policy.enterprise_id, policy.id) != (enterprise_id, policy_id):
        # 终止 create_cycle 此条失败路径，将异常交给调用方决定后续处理
        raise GovernanceError("quota_cycle_dependency_missing", "quota cycle dependency is missing")
    # 调用 cycle_bounds 获取 (start, end)，供后续业务分支继续处理。
    start, end = cycle_bounds(policy, at or _now())
    # 准备 key，作为当前流程的中间状态或输出数据。
    key = cycle_key or _cycle_key(policy.id, start, end)
    # Lock existing predecessor/current cycles in PK order before inserting a new cycle.
    await lock_cycle_rows(db, locked, cycle_key=key)
    # 经 next 取得 existing，供 create_cycle 后续步骤使用
    existing = next(
        (row for row in locked.cycles.values() if row.policy_id == policy.id and row.cycle_key == key), None
    )
    # 根据 existing is not None 选择对应业务分支。
    if existing is not None:
        # 同一策略和时间窗口只允许一条周期记录，重试直接复用。
        return existing
    # 调用 QuotaCycle 获取 cycle，供后续业务分支继续处理。
    cycle = QuotaCycle(
        enterprise_id=enterprise_id,
        policy_id=policy.id,
        quota_account_id=policy.quota_account_id,
        cycle_key=key,
        period_start=db_time(start),
        period_end=db_time(end),
        credited_quota_eq=ZERO,
        expired_quota_eq=ZERO,
        status="scheduled",
        reservation_liability_quota_eq=ZERO,
        released_after_close_quota_eq=ZERO,
        late_settled_quota_eq=ZERO,
    )
    # 调用 add 完成当前阶段的外部交互或状态处理。
    repository.add(cycle)
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await repository.flush()
    # The uncommitted cycle stays in this transaction's context for atomic processing.
    locked.cycles[cycle.id] = cycle
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return cycle


# 业务意图：对不允许结转的旧周期可用余额追加过期借记事实。
async def _expire_old_available(
    db: AsyncSession,
    *,
    cycle: QuotaCycle,
    account: QuotaAccount,
    projection: QuotaBalanceProjection,
    amount: Decimal,
) -> None:
    """对不允许结转的旧周期可用余额追加过期借记事实。"""
    # 调用 quantize_quota_eq 获取 amount，供后续业务分支继续处理。
    amount = quantize_quota_eq(amount)
    # 根据 amount <= ZERO 选择对应业务分支。
    if amount <= ZERO:
        # 没有可用余额时不追加 expiry 事实，避免制造零金额台账。
        return
    # 调用 post_transaction 获取 transaction，供后续业务分支继续处理。
    transaction = await QuotaLedgerService(SqlAlchemyGovernanceRepository(db)).post_transaction(
        enterprise_id=cycle.enterprise_id,
        transaction_type="expiry",
        event_code=QuotaTransactionEventCode.CYCLE_EXPIRY,
        quota_eq_amount=amount,
        idempotency_key=f"cycle-expiry:{cycle.id}",
        source_quota_account_id=account.id,
        quota_cycle_id=cycle.id,
        actor_type=QuotaTransactionActorType.WORKER,
    )
    # 清理不再需要的状态或资源，避免残留影响后续流程。
    del transaction
    # 调用 quantize_quota_eq 获取 cycle.expired_quota_eq，供后续业务分支继续处理。
    cycle.expired_quota_eq = quantize_quota_eq(cycle.expired_quota_eq + amount)


async def close_cycle(db: AsyncSession, cycle_id: int, *, locked: CycleLocks) -> bool:
    """Close one locked cycle atomically without entering its funding or credit path."""
    # Reuse Account → Projection → Policy → Cycle locks; never discover another financial account here.
    cycle = locked.cycles.get(cycle_id)
    # 用 cycle 守住此处前置约束，不满足合法路径时立即拒绝继续
    if cycle is None:
        # 终止 close_cycle 此条失败路径，将异常交给调用方决定后续处理
        raise GovernanceError("quota_cycle_not_found", "quota cycle was not found", status_code=404)
    # 经 locked.accounts.get 取得 account，供 close_cycle 后续步骤使用
    account = locked.accounts.get(cycle.quota_account_id)
    # 用 cycle.policy_id、locked.policy.id、account 守住此处前置约束，不满足合法路径时立即拒绝继续
    if cycle.policy_id != locked.policy.id or account is None:
        # 终止 close_cycle 此条失败路径，将异常交给调用方决定后续处理
        raise GovernanceError("quota_cycle_dependency_missing", "quota cycle dependency is missing")
    # Repeated close must not expire a later period's balance or add another credit/expiry counter.
    if cycle.status in {"closed", "closed_with_pending_liability"}:
        # 将 此分支约定的值 交还调用方，作为 close_cycle 的处理结果
        return True
    # 保存 expire_available 的阶段状态，供 close_cycle 后续判断与输出复用
    expire_available = cycle.status in {"active", "closing"}
    # 用 expire_available、any、row、row.id、cycle.id 守住此处前置约束，不满足合法路径时立即拒绝继续
    if expire_available and any(
        row.id != cycle.id and row.status == "active" and row.period_start >= cycle.period_start
        for row in locked.cycles.values()
    ):
        # 终止 close_cycle 此条失败路径，将异常交给调用方决定后续处理
        raise GovernanceError(
            "quota_cycle_closing", "a newer active cycle owns the account balance", status_code=409, retryable=True
        )
    # Unopened/failed cycles can be closed, but have no authority to expire another cycle's available balance.
    cycle.status = "closing"
    # 经 SqlAlchemyGovernanceRepository 取得 repository，供 close_cycle 后续步骤使用
    repository = SqlAlchemyGovernanceRepository(db)
    # 异步调用完成后保留 liability，供 close_cycle 后续步骤使用
    liability = await repository.cycle_liability(cycle.enterprise_id, cycle.id)
    # 为 cycle.reservation_liability_quota_eq 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
    cycle.reservation_liability_quota_eq = quantize_quota_eq(liability)
    # 依据 expire_available 区分处理路径，保证 close_cycle 只执行适用分支
    if expire_available:
        # 保存 projection 的阶段状态，供 close_cycle 后续判断与输出复用
        projection = locked.projections[account.id]
        # 等待 _expire_old_available 完成 close_cycle 此阶段的边界操作
        await _expire_old_available(
            db, cycle=cycle, account=account, projection=projection, amount=max(projection.available_quota_eq, ZERO)
        )
    # Frozen/unknown responsibility survives closure; late settlement/release uses the existing ledger path.
    cycle.status = "closed_with_pending_liability" if cycle.reservation_liability_quota_eq > ZERO else "closed"
    # 经 db_time 取得 cycle.completed_at，供 close_cycle 后续步骤使用
    cycle.completed_at = db_time(_now())
    # 将 此分支约定的值 交还调用方，作为 close_cycle 的处理结果
    return True


# 业务意图：锁定并推进周期，结算父账户供资、历史责任、结转和等待队列。
async def process_cycle(db: AsyncSession, cycle_id: int, *, locked: CycleLocks) -> bool:
    """锁定并推进周期，结算父账户供资、历史责任、结转和等待队列。"""
    # 调用 SqlAlchemyGovernanceRepository 获取 repository，供后续业务分支继续处理。
    repository = SqlAlchemyGovernanceRepository(db)
    # All current rows were acquired Account → Projection → Policy → Cycle by the caller.
    cycle = locked.cycles.get(cycle_id)
    # 用 cycle 守住此处前置约束，不满足合法路径时立即拒绝继续
    if cycle is None:
        # 终止 process_cycle 此条失败路径，将异常交给调用方决定后续处理
        raise GovernanceError("quota_cycle_not_found", "quota cycle was not found", status_code=404)
    # 保存 policy 的阶段状态，供 process_cycle 后续判断与输出复用
    policy = locked.policy
    # 经 locked.accounts.get 取得 account，供 process_cycle 后续步骤使用
    account = locked.accounts.get(cycle.quota_account_id)
    # 用 policy.id、cycle.policy_id、account 守住此处前置约束，不满足合法路径时立即拒绝继续
    if policy.id != cycle.policy_id or account is None:
        # 终止 process_cycle 此条失败路径，将异常交给调用方决定后续处理
        raise GovernanceError("quota_cycle_dependency_missing", "quota cycle dependency is missing")
    # 保存 target_projection 的阶段状态，供 process_cycle 后续判断与输出复用
    target_projection = locked.projections[account.id]
    # 根据 cycle.status in {'active', 'closed', 'closed_with_pending_liability'} 选择对应业务分支。
    if cycle.status in {"active", "closed", "closed_with_pending_liability"}:
        # 已成功打开或关闭的周期按幂等处理，不重复发放或过期。
        return True
    # A resumed closing state only finalizes old responsibility; it can never transition back to opening.
    if cycle.status == "closing":
        # 将 close_cycle、db、cycle_id、locked 交还调用方，作为 process_cycle 的处理结果
        return await close_cycle(db, cycle_id, locked=locked)
    # 准备 was_funding_blocked，作为当前流程的中间状态或输出数据。
    was_funding_blocked = cycle.status == "funding_blocked"
    # 准备 cycle.status，作为当前流程的中间状态或输出数据。
    cycle.status = "opening"
    # 准备 cycle.started_at，作为当前流程的中间状态或输出数据。
    cycle.started_at = cycle.started_at or db_time(_now())
    # Funding was acquired with the target in the ledger's sorted account set.
    funding = locked.accounts.get(policy.funding_quota_account_id) if policy.funding_quota_account_id else None
    # 非企业根账户必须使用其冻结父账户供资；根账户可直接周期入账。
    if account.status != "active" or (funding is not None and funding.status != "active"):
        policy.enabled = False
        cycle.status, cycle.error_code = "failed", "quota_account_inactive"
        return False
    if funding is None and account.scope_type != "enterprise":
        # 准备 cycle.status，作为当前流程的中间状态或输出数据。
        cycle.status = "failed"
        # 准备 cycle.error_code，作为当前流程的中间状态或输出数据。
        cycle.error_code = "funding_account_required"
        # 准备 cycle.error_message，作为当前流程的中间状态或输出数据。
        cycle.error_message = "non-enterprise cycle accounts require their frozen parent funding account"
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False
    # 根据 funding is not None and (funding.status != 'active' or account.parent_quota_accou… 选择对应业务分支。
    if funding is not None and (funding.status != "active" or account.parent_quota_account_id != funding.id):
        # 准备 cycle.status，作为当前流程的中间状态或输出数据。
        cycle.status = "failed"
        # 准备 cycle.error_code，作为当前流程的中间状态或输出数据。
        cycle.error_code = "funding_parent_invalid"
        # 准备 cycle.error_message，作为当前流程的中间状态或输出数据。
        cycle.error_message = "cycle funding account is not the target account's frozen parent"
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False
    # Reuse the locked projection; never acquire a lower funding account after the target.
    funding_projection = locked.projections.get(funding.id) if funding is not None else None
    # 调用 quantize_quota_eq 获取 allocation_amount，供后续业务分支继续处理。
    allocation_amount = quantize_quota_eq(policy.allocation_quota_eq)
    # 根据 funding is not None and funding_projection is not None and (funding_projection.av… 选择对应业务分支。
    if (
        funding is not None
        and funding_projection is not None
        and funding_projection.available_quota_eq < allocation_amount
    ):
        # 供资账户余额不足时保留 funding_blocked，等待后续 pass 重试。
        cycle.status = "funding_blocked"
        # 准备 cycle.error_code，作为当前流程的中间状态或输出数据。
        cycle.error_code = "funding_insufficient"
        # 准备 cycle.error_message，作为当前流程的中间状态或输出数据。
        cycle.error_message = "funding account has insufficient available QUOTA-EQ"
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False

    # Predecessors were locked before any new Cycle insert, using current values and the original selection order.
    # A key starts with a one-off budget. On the first explicit periodic allocation,
    # keep the unused balance as the new cap base without a second ledger credit.
    initial = next(
        (
            row
            for row in locked.cycles.values()
            if row.id != cycle.id and row.status == "active" and row.cycle_key.startswith("issuance:")
        ),
        None,
    )
    if initial is not None:
        transition_at = await repository.database_time()
        if target_projection.reserved_quota_eq > ZERO:
            cycle.status, cycle.error_code = "scheduled", "issuance_reservations_pending"
            return False
        if transition_at >= initial.period_end or transition_at <= initial.period_start:
            cycle.status, cycle.error_code = "failed", "issuance_outside_period"
            return False
        initial.period_end = transition_at
        initial.completed_at = transition_at
        initial.status = "closed"
        cycle.credited_quota_eq = quantize_quota_eq(max(target_projection.available_quota_eq, ZERO))
        cycle.error_code = cycle.error_message = None
    previous = max(
        (
            row
            for row in locked.cycles.values()
            if row.id != cycle.id
            and row.status in {"active", "closing", "closed_with_pending_liability"}
            and row.period_end <= cycle.period_start
        ),
        key=lambda row: (row.period_end, row.id),
        default=None,
    )
    # 根据 previous is not None 选择对应业务分支。
    if previous is not None:
        # 旧周期先计算剩余冻结责任；有责任时保留 closed_with_pending_liability，不提前抹去历史。
        previous.status = "closing"
        # 调用 scalar 获取 liability，供后续业务分支继续处理。
        liability = await db.scalar(
            select(func.coalesce(func.sum(QuotaReservation.remaining_reserved_quota_eq), 0)).where(
                QuotaReservation.enterprise_id == cycle.enterprise_id,
                QuotaReservation.quota_cycle_id == previous.id,
                QuotaReservation.status.in_({"active", "partially_settled"}),
            )
        )
        # 调用 quantize_quota_eq 获取 previous.reservation_liability_quota_eq，供后续业务分支继续处理。
        previous.reservation_liability_quota_eq = quantize_quota_eq(liability or ZERO)
        # 准备 previous.status，作为当前流程的中间状态或输出数据。
        previous.status = (
            "closed_with_pending_liability" if previous.reservation_liability_quota_eq > ZERO else "closed"
        )
        # 周期边界只保留旧周期责任；剩余可用额一律过期，不进入新周期。
        await _expire_old_available(
            db,
            cycle=previous,
            account=account,
            projection=target_projection,
            amount=max(target_projection.available_quota_eq, ZERO),
        )
    # 根据 allocation_amount > ZERO 选择对应业务分支。
    if allocation_amount > ZERO:
        # 新周期额度按策略金额重新计入；有父账户时走 allocation，无父账户的企业根账户走 period_credit。
        ledger = QuotaLedgerService(repository)
        # 根据 funding is None 选择对应业务分支。
        if funding is None:
            # 企业根账户无父级，周期额度直接作为 period_credit 计入。
            await ledger.post_transaction(
                enterprise_id=cycle.enterprise_id,
                transaction_type="period_credit",
                event_code=QuotaTransactionEventCode.QUOTA_CYCLE_CREDIT,
                quota_eq_amount=allocation_amount,
                idempotency_key=f"cycle-credit:{cycle.id}",
                target_quota_account_id=account.id,
                quota_cycle_id=cycle.id,
                actor_type=QuotaTransactionActorType.WORKER,
            )
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 有父级供资时走 allocation，保留跨账户资金流向和审计链。
            await ledger.post_transaction(
                enterprise_id=cycle.enterprise_id,
                transaction_type="allocation",
                event_code=QuotaTransactionEventCode.QUOTA_CYCLE_ALLOCATION,
                quota_eq_amount=allocation_amount,
                idempotency_key=f"cycle-allocation:{cycle.id}",
                source_quota_account_id=funding.id,
                target_quota_account_id=account.id,
                quota_cycle_id=cycle.id,
                actor_type=QuotaTransactionActorType.WORKER,
            )
        # 调用 quantize_quota_eq 获取 cycle.credited_quota_eq，供后续业务分支继续处理。
        cycle.credited_quota_eq = quantize_quota_eq(cycle.credited_quota_eq + allocation_amount)
    # 准备 cycle.status，作为当前流程的中间状态或输出数据。
    cycle.status = "active"
    # 调用 db_time 获取 cycle.completed_at，供后续业务分支继续处理。
    cycle.completed_at = db_time(_now())
    # 调用 db_time 获取 policy.last_cycle_at，供后续业务分支继续处理。
    policy.last_cycle_at = db_time(cycle.period_start)
    # 调用 db_time 获取 policy.next_cycle_at，供后续业务分支继续处理。
    policy.next_cycle_at = db_time(cycle.period_end)
    # 准备 waiting，作为当前流程的中间状态或输出数据。
    waiting = []
    # 准备 waiting_cycle_ids，作为当前流程的中间状态或输出数据。
    waiting_cycle_ids = {previous.id} if previous is not None else set()
    # 根据 was_funding_blocked 选择对应业务分支。
    if was_funding_blocked:
        # 调用 add 完成当前阶段的外部交互或状态处理。
        waiting_cycle_ids.add(cycle.id)
    # 根据 waiting_cycle_ids 选择对应业务分支。
    if waiting_cycle_ids:
        # funding_blocked 或旧周期收尾释放后，统一领取相关周期的等待票据。
        waiting = list(
            (
                await db.execute(
                    select(QuotaCycleWaitingRequest)
                    .where(
                        QuotaCycleWaitingRequest.enterprise_id == cycle.enterprise_id,
                        QuotaCycleWaitingRequest.quota_cycle_id.in_(waiting_cycle_ids),
                        QuotaCycleWaitingRequest.state == "waiting",
                    )
                    .with_for_update()
                )
            )
            .scalars()
            .all()
        )
    # 遍历 waiting，逐项执行当前集合的处理逻辑。
    for ticket in waiting:
        # 周期成功打开后按原 sequence_no 释放等待票据，保留请求原始载荷和历史周期关联。
        ticket.state = "released"
        # 准备 ticket.released_to_quota_cycle_id，作为当前流程的中间状态或输出数据。
        ticket.released_to_quota_cycle_id = cycle.id
        # 调用 db_time 获取 ticket.released_at，供后续业务分支继续处理。
        ticket.released_at = db_time(_now())
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return True


# 业务意图：在周期边界期间按请求载荷哈希幂等创建 FIFO 等待票据。
def finish_wait_if_expired(request: GatewayRequest, ticket: QuotaCycleWaitingRequest, now: datetime) -> bool:
    """Finish both sides of an abandoned wait while holding request then ticket locks."""
    if request.status != "waiting_quota_cycle":
        return False
    if ticket.state in {"waiting", "released"} and db_time(ticket.deadline_at) > db_time(now):
        return False
    if ticket.state in {"waiting", "released"}:
        ticket.state = "timed_out"
    code = "quota_cycle_wait_timed_out" if ticket.state == "timed_out" else "quota_cycle_wait_cancelled"
    ticket.failure_code = request.failure_code = code
    ticket.version += 1
    # Closing the gate is the final admission decision. No attempt was dispatched.
    request.status = "failed"
    request.admitted_at = request.completed_at = max(db_time(now), db_time(request.received_at))
    request.version += 1
    return True


async def finish_overdue_waits(session_factory: async_sessionmaker[AsyncSession], *, limit: int = 100) -> int:
    """Expire tickets even if a client never retries and no policy is due."""
    from app.domains.accounting.request_locks import request_row

    ticket = QuotaCycleWaitingRequest
    async with session_factory() as db:
        now = await SqlAlchemyGovernanceRepository(db).database_time()
        candidates = (
            await db.execute(
                select(ticket.enterprise_id, ticket.request_id, ticket.id)
                .join(
                    GatewayRequest,
                    (GatewayRequest.enterprise_id == ticket.enterprise_id)
                    & (GatewayRequest.request_id == ticket.request_id),
                )
                .where(
                    GatewayRequest.status == "waiting_quota_cycle",
                    (ticket.deadline_at <= now)
                    | ticket.state.in_(("cancelled", "failed", "timed_out", "retry_required")),
                )
                .order_by(ticket.deadline_at, ticket.id)
                .limit(limit)
            )
        ).all()
    finished = 0
    for enterprise_id, request_id, ticket_id in candidates:
        async with session_factory() as db, db.begin():
            request = await request_row(db, enterprise_id=enterprise_id, request_id=request_id, skip_locked=True)
            if request is None or request.status != "waiting_quota_cycle":
                continue
            row = await db.scalar(
                select(ticket)
                .where(
                    ticket.enterprise_id == enterprise_id,
                    ticket.request_id == request_id,
                    ticket.id == ticket_id,
                )
                .with_for_update()
            )
            if row is not None and finish_wait_if_expired(request, row, now):
                finished += 1
    return finished


async def create_waiting_request(
    db: AsyncSession,
    *,
    enterprise_id: int,
    quota_cycle_id: int,
    request_id: str,
    access_key_id: int,
    quota_account_id: int,
    quota_account_version: int,
    request_metadata: Mapping,
    request_payload_hash: str,
    deadline_at: datetime,
) -> QuotaCycleWaitingRequest:
    """在周期边界期间按请求载荷哈希幂等创建 FIFO 等待票据。"""
    # 调用 SqlAlchemyGovernanceRepository 获取 repository，供后续业务分支继续处理。
    repository = SqlAlchemyGovernanceRepository(db)
    # 调用 waiting_ticket 获取 existing，供后续业务分支继续处理。
    existing = await repository.waiting_ticket(enterprise_id, quota_cycle_id, request_id, lock=True)
    # 根据 existing is not None 选择对应业务分支。
    if existing is not None:
        # 等待票据的幂等键是 enterprise_id + quota_cycle_id + request_id；载荷变化不能复用旧票据。
        if existing.request_payload_hash != request_payload_hash:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError("idempotency_conflict", "waiting request payload changed")
        # 相同请求复用原序号，保证 FIFO 顺序不会因重试改变。
        return existing
    # 调用 next_wait_sequence 获取 sequence，供后续业务分支继续处理。
    sequence = await repository.next_wait_sequence(enterprise_id, quota_cycle_id)
    # 调用 QuotaCycleWaitingRequest 获取 ticket，供后续业务分支继续处理。
    ticket = QuotaCycleWaitingRequest(
        enterprise_id=enterprise_id,
        quota_cycle_id=quota_cycle_id,
        released_to_quota_cycle_id=None,
        request_id=request_id,
        access_key_id=access_key_id,
        quota_account_id=quota_account_id,
        quota_account_version=quota_account_version,
        sequence_no=sequence,
        state="waiting",
        request_metadata=dict(request_metadata),
        request_payload_hash=request_payload_hash,
        deadline_at=db_time(deadline_at),
    )
    # 调用 add 完成当前阶段的外部交互或状态处理。
    repository.add(ticket)
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await repository.flush()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return ticket


# 业务意图：Admission gate for short quota-cycle boundaries.
class QuotaCycleGate:
    """Admission gate for short quota-cycle boundaries."""

    # 业务意图：保存会话工厂，用于周期关闭状态的独立查询。
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        """保存会话工厂，用于周期关闭状态的独立查询。"""
        # 准备 self.session_factory，作为当前流程的中间状态或输出数据。
        self.session_factory = session_factory

    # 业务意图：判断账户周期是否可接纳请求；关闭期间按策略拒绝或创建等待票据。
    async def ensure_open(
        self,
        db: AsyncSession,
        *,
        enterprise_id: int,
        quota_account_id: int,
        access_key_id: int,
        request_id: str,
        quota_account_version: int,
        request_metadata: Mapping,
        request_payload_hash: str,
        deadline_at: datetime,
    ) -> QuotaCycle | QuotaCycleWaitingRequest | None:
        """判断账户周期是否可接纳请求；关闭期间按策略拒绝或创建等待票据。"""
        # 调用 SqlAlchemyGovernanceRepository 获取 repository，供后续业务分支继续处理。
        repository = SqlAlchemyGovernanceRepository(db)
        # Admission has already locked Account and made no consistent read before that guard.
        candidate = await repository.active_cycle(enterprise_id, quota_account_id)
        # 根据 candidate 识别可提前完成的路径，避免继续执行后续步骤
        if candidate is None:
            # 将 此分支约定的值 交还调用方，作为 ensure_open 的处理结果
            return None
        # Freeze identity before populate_existing can update the discovered ORM instance.
        candidate_id, candidate_policy_id = candidate.id, candidate.policy_id
        # Lock the exact policy before the exact cycle; no Policy/Cycle range lock is retained.
        policy = await db.scalar(
            select(QuotaCyclePolicy)
            .where(QuotaCyclePolicy.enterprise_id == enterprise_id, QuotaCyclePolicy.id == candidate_policy_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        # 异步调用完成后保留 cycle，供 ensure_open 后续步骤使用
        cycle = await db.scalar(
            select(QuotaCycle)
            .where(QuotaCycle.enterprise_id == enterprise_id, QuotaCycle.id == candidate_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        # Detect unsupported binding changes instead of following another account while locked.
        if cycle is None or cycle.quota_account_id != quota_account_id or cycle.policy_id != candidate_policy_id:
            # 终止 ensure_open 此条失败路径，将异常交给调用方决定后续处理
            raise GovernanceError(
                "quota_cycle_closing", "quota cycle bindings changed", status_code=409, retryable=True
            )
        # 根据 cycle.status 识别可提前完成的路径，避免继续执行后续步骤
        now = await repository.database_time()
        if cycle_is_open(cycle, now):
            return cycle
        if cycle.status == "active":
            logger.warning("quota_cycle_outside_period enterprise_id=%s cycle_id=%s", enterprise_id, cycle.id)

        # 根据 policy is None 选择对应业务分支。
        if policy is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError("quota_cycle_policy_missing", "quota cycle policy is missing")
        # 根据 not policy.queue_enabled 选择对应业务分支。
        if not policy.queue_enabled:
            # 关闭队列的策略采用快速失败，避免把请求留在无法释放的票据表中。
            raise GovernanceError("quota_cycle_closing", "quota cycle is closing", status_code=409, retryable=True)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await create_waiting_request(
            db,
            enterprise_id=enterprise_id,
            quota_cycle_id=cycle.id,
            request_id=request_id,
            access_key_id=access_key_id,
            quota_account_id=quota_account_id,
            quota_account_version=quota_account_version,
            request_metadata=request_metadata,
            request_payload_hash=request_payload_hash,
            deadline_at=deadline_at,
        )

    # 业务意图：查询账户是否存在非 active 的当前周期。
    async def is_closing(self, enterprise_id: int, quota_account_id: int) -> bool:
        """查询账户是否存在非 active 的当前周期。"""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self.session_factory() as session:
            # 调用 active_cycle 获取 cycle，供后续业务分支继续处理。
            cycle = await SqlAlchemyGovernanceRepository(session).active_cycle(enterprise_id, quota_account_id)
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return cycle is not None and not cycle_is_open(
                cycle, await SqlAlchemyGovernanceRepository(session).database_time()
            )


# 业务意图：为超过未知用量期限的尝试写入估算结算，并保留对账标记。
async def process_unknown_usage_deadlines(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    estimated_fact_factory: Callable[
        [AsyncSession, ProviderAttempt, GatewayRequest, QuotaReservation], Awaitable[tuple[int, Decimal]]
    ],
    now: datetime | None = None,
    limit: int = 100,
) -> int:
    """为超过未知用量期限的尝试写入估算结算，并保留对账标记。"""
    # Close discovery before claiming rows so the first ordinary ledger snapshot follows its account guard.
    at = db_time(now or _now())
    # 将数据库操作限定在 session_factory() 的生命周期内，由上下文完成退出处理
    async with session_factory() as discovery:
        # 异步调用完成后保留 candidates，供 process_unknown_usage_deadlines 后续步骤使用
        candidates = await SqlAlchemyGovernanceRepository(discovery).pending_unknown_attempts(at, limit=limit)
    # 保存 count 的阶段状态，供 process_unknown_usage_deadlines 后续判断与输出复用
    count = 0
    # One request's fact, outbox, settlement and state transitions remain atomic without a batch-wide lock set.
    for enterprise_id, request_id, attempt_no, reservation_id in candidates:
        # 把资源使用限定在 item_scope('gateway_attempt', {'enterprise_id': e… 内，退出时交还上下文管理器收尾
        with item_scope(
            "gateway_attempt",
            {
                "enterprise_id": enterprise_id,
                "request_id": request_id,
                "attempt_no": attempt_no,
            },
        ):
            # 将数据库操作限定在 session_factory(), db.begin() 的生命周期内，由上下文完成退出处理
            async with session_factory() as db, db.begin():
                # 经 SqlAlchemyGovernanceRepository 取得 repository，供 process_unknown_usage_deadlines 后续步骤使用
                repository = SqlAlchemyGovernanceRepository(db)
                # 异步调用完成后保留 claimed，供 process_unknown_usage_deadlines 后续步骤使用
                claimed = await repository.claim_unknown_attempt(
                    at,
                    enterprise_id=enterprise_id,
                    request_id=request_id,
                    attempt_no=attempt_no,
                    reservation_id=reservation_id,
                )
                # 依据 claimed 区分处理路径，保证 process_unknown_usage_deadlines 只执行适用分支
                if claimed is None:
                    # Changed or contended work is not a successful estimate and receives no mutation.
                    continue
                # 保存 (attempt, request, reservation) 的阶段状态，供 process_unknown_usage_deadlines 后续判断与输出复用
                attempt, request, reservation = claimed
                # 异步调用完成后保留 (usage_record_id, amount)，供 process_unknown_usage_deadlines 后续步骤使用
                usage_record_id, amount = await estimated_fact_factory(db, attempt, request, reservation)
                # 等待 QuotaLedgerService(…).settle 完成 process_unknown_usage_deadlines 此阶段的边界操作
                await QuotaLedgerService(repository).settle(
                    reservation.enterprise_id,
                    SettlementInstruction(
                        reservation_id=reservation.id,
                        usage_record_id=usage_record_id,
                        quota_eq_amount=amount,
                        final_attempt=True,
                        occurred_at=at,
                    ),
                )
                # Preserve the estimated/reconciliation semantics and invalidate every earlier recovery fence.
                from app.domains.accounting.gateway_production import SqlAlchemyGatewayLifecycle

                await SqlAlchemyGatewayLifecycle.settle_attempt_limits(
                    db,
                    attempt,
                    confirmed_quota_eq=amount,
                    at=as_utc(at),
                    quality="estimated",
                )
                attempt.settlement_status = "completed"
                attempt.settlement_next_attempt_at = None
                attempt.settlement_lease_until = None
                attempt.settlement_last_error = None
                attempt.usage_quality = "estimated"
                # 保存 attempt.status 的阶段状态，供 process_unknown_usage_deadlines 后续判断与输出复用
                attempt.status = "partial"
                # 推进 attempt.version 的累计状态，让后续判定包含本轮处理结果
                attempt.version += 1
                # 保存 attempt.reconciliation_required 的阶段状态，供 process_unknown_usage_deadlines 后续判断与输出复用
                attempt.reconciliation_required = True
                # 保存 request.accumulated_quota_eq 的阶段状态，供 process_unknown_usage_deadlines 后续判断与输出复用
                request.accumulated_quota_eq = Decimal(request.accumulated_quota_eq) + amount
                # 保存 request.status 的阶段状态，供 process_unknown_usage_deadlines 后续判断与输出复用
                request.status = "accounted"
                # 推进 request.version 的累计状态，让后续判定包含本轮处理结果
                request.version += 1
                # 保存 request.accounted_at 的阶段状态，供 process_unknown_usage_deadlines 后续判断与输出复用
                request.accounted_at = at
                # 保存 request.completed_at 的阶段状态，供 process_unknown_usage_deadlines 后续判断与输出复用
                request.completed_at = at
            # Report success only after the item transaction commits; a later failure leaves earlier items durable.
            count += 1
            # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
            log_item_result(
                "partial",
                entity="gateway_attempt",
                identifiers={
                    "enterprise_id": enterprise_id,
                    "request_id": request_id,
                    "attempt_no": attempt_no,
                    "usage_record_id": usage_record_id,
                },
                reason_code="unknown_usage_deadline_estimated",
            )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return count


# 业务意图：查询到期的周期策略；停用企业的策略不参与结算。
async def _due_cycle_policies(session: AsyncSession, now: datetime) -> list[QuotaCyclePolicy]:
    """查询到期的周期策略；停用企业的策略不参与结算。"""
    # Only discover due policies here; each policy gets its own account-first write transaction.
    return list(
        (
            await session.execute(
                select(QuotaCyclePolicy)
                .join(Enterprise, Enterprise.id == QuotaCyclePolicy.enterprise_id)
                .where(
                    QuotaCyclePolicy.enabled.is_(True),
                    QuotaCyclePolicy.next_cycle_at.is_not(None),
                    QuotaCyclePolicy.next_cycle_at <= db_time(now),
                    Enterprise.is_active.is_(True),
                )
                .order_by(QuotaCyclePolicy.id)
                .limit(100)
            )
        )
        .scalars()
        .all()
    )


# 业务意图：Atomically claim and process due policies using database row locks.
async def run_quota_cycle_pass(
    session_factory: async_sessionmaker[AsyncSession] | None = None,
) -> int:
    """Atomically claim and process due policies using database row locks."""

    # 复用共享边界 app.background.results，避免在本模块复制其规则
    from app.background.results import record_pass_counts

    # 根据 session_factory is None 选择对应业务分支。
    if session_factory is None:
        # 生产入口使用应用默认会话工厂，测试和嵌入式 worker 可显式注入工厂。
        from app.core.database import async_session

        # 准备 session_factory，作为当前流程的中间状态或输出数据。
        session_factory = async_session
    # Freeze scalar bindings, then close discovery before any account wait can establish an old RR view.
    await finish_overdue_waits(session_factory)
    async with session_factory() as session:
        now = as_utc(await SqlAlchemyGovernanceRepository(session).database_time())
        policies = await _due_cycle_policies(session, now)
        # 按此处筛选与映射规则准备 locations，限定后续处理的数据范围
        locations = [await discover_cycle(session, enterprise_id=p.enterprise_id, policy_id=p.id) for p in policies]
    # 保存 changed 的阶段状态，供 run_quota_cycle_pass 后续判断与输出复用
    changed = 0
    # Different policies must not accumulate account/policy locks in a batch transaction.
    for location in locations:
        # 把资源使用限定在 item_scope('quota_cycle_policy', {'enterprise_id'… 内，退出时交还上下文管理器收尾
        with item_scope(
            "quota_cycle_policy", {"enterprise_id": location.enterprise_id, "policy_id": location.policy_id}
        ):
            # 将数据库操作限定在 session_factory() 的生命周期内，由上下文完成退出处理
            async with session_factory() as session:
                # 异步调用完成后保留 locked，供 run_quota_cycle_pass 后续步骤使用
                locked = await lock_cycle_accounts(session, location)
                # 保存 policy 的阶段状态，供 run_quota_cycle_pass 后续判断与输出复用
                policy = locked.policy
                # Candidates can change while waiting; current policy/enterprise eligibility decides the claim.
                enterprise_active = await session.scalar(
                    select(Enterprise.is_active).where(Enterprise.id == location.enterprise_id)
                )
                # 依据 policy.enabled、policy.next_cycle_at、enterprise_active、db_time、now 区分处理路径，保证 run_quota_cycle_pass 只…
                if (
                    not policy.enabled
                    or policy.next_cycle_at is None
                    or policy.next_cycle_at > db_time(now)
                    or not enterprise_active
                ):
                    # 回滚事务，撤销尚未提交的数据库变更
                    await session.rollback()
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
                # 异步调用完成后保留 cycle，供 run_quota_cycle_pass 后续步骤使用
                cycle = await create_cycle(
                    session, enterprise_id=location.enterprise_id, policy_id=location.policy_id, at=now, locked=locked
                )
                # 经 bool 取得 advanced，供 run_quota_cycle_pass 后续步骤使用
                advanced = bool(await process_cycle(session, cycle.id, locked=locked))
                # Keep creation, expiry, funding, credit and waiting-ticket release atomic for this policy.
                await session.commit()
                # 推进 changed 的累计状态，让后续判定包含本轮处理结果
                changed += int(advanced)
                # 依据 advanced 区分处理路径，保证 run_quota_cycle_pass 只执行适用分支
                if not advanced:
                    # 调用 log_item_result 完成 run_quota_cycle_pass 此阶段的边界操作
                    log_item_result(
                        "skipped",
                        entity="quota_cycle",
                        identifiers={
                            "enterprise_id": location.enterprise_id,
                            "policy_id": location.policy_id,
                            "cycle_id": cycle.id,
                        },
                        reason_code="cycle_not_advanced",
                        routine=True,
                    )
    # Counts retain candidate semantics while successful policies commit independently.
    record_pass_counts(claimed=len(locations), succeeded=changed, skipped=len(locations) - changed)
    # 将 len、locations 交还调用方，作为 run_quota_cycle_pass 的处理结果
    return len(locations)


# 业务意图：持续处理到期周期策略，作为周期 worker 的入口并保留历史周期记录。
async def quota_cycle_loop(session_factory: async_sessionmaker[AsyncSession], *, interval_seconds: int = 30) -> None:
    """持续处理到期周期策略，作为周期 worker 的入口并保留历史周期记录。"""

    # 持续处理当前状态，直到业务退出条件成立。
    while True:
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 run_quota_cycle_pass 完成当前阶段的外部交互或状态处理。
            await run_quota_cycle_pass(session_factory)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except asyncio.CancelledError:
            # 取消是应用停机信号，必须向上传播而不是被 worker 日志吞掉。
            raise
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception:
            # 单次批次失败不终止常驻循环，下一轮继续尝试并保留堆栈日志。
            logger.exception("quota cycle worker pass failed")
        # 无论成功或失败都按固定间隔让出控制权，避免忙循环占满 worker。
        await asyncio.sleep(interval_seconds)


# main.py owns the worker lifecycle and still imports this function name.
quota_reset_loop = quota_cycle_loop
# 准备 QuotaResetGate，作为当前流程的中间状态或输出数据。
QuotaResetGate = QuotaCycleGate


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "QuotaCycleGate",
    "QuotaResetGate",
    "close_cycle",
    "create_cycle",
    "create_waiting_request",
    "cycle_bounds",
    "plan_cycle_transition",
    "process_cycle",
    "process_unknown_usage_deadlines",
    "quota_cycle_loop",
    "quota_reset_loop",
    "run_quota_cycle_pass",
    "validate_cycle_policy",
]
