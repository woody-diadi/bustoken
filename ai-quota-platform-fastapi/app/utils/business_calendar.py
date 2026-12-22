"""Business calendar boundaries resolved once on the server, independent of browsers."""

# Calendar arithmetic uses IANA rules; storage conversion remains in time_utils.
from calendar import monthrange

# 装配 datetime, timedelta 依赖，使 business_calendar 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 ZoneInfo, ZoneInfoNotFoundError 依赖，使 business_calendar 使用标准接口完成其职责
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import as_utc


def timezone_name(value: str) -> str:
    """Validate a persisted IANA name without substituting the machine timezone."""
    # Invalid configuration must fail explicitly rather than silently changing billing days.
    try:
        # 调用 ZoneInfo 完成 timezone_name 此阶段的边界操作
        ZoneInfo(value)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (ValueError, TypeError, ZoneInfoNotFoundError) as exc:
        # 终止 timezone_name 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("business_timezone_invalid") from exc
    # 将 value 交还调用方，作为 timezone_name 的处理结果
    return value


def local_boundary(value: datetime, zone: ZoneInfo) -> datetime:
    """Resolve a wall clock: first overlap occurrence, first valid minute after a gap."""
    # Searching a full skipped date also covers historical date-line changes.
    wall = value.replace(tzinfo=None)
    # 逐轮处理 range，使 local_boundary 按声明的范围推进
    for minutes in range(24 * 60 + 1):
        # 经 BinOp.replace 取得 candidate，供 local_boundary 后续步骤使用
        candidate = (wall + timedelta(minutes=minutes)).replace(tzinfo=zone, fold=0)
        # 根据 as_utc(…).astimezone(…).replace、candidate.replace、as_utc(…).asti… 识别可提前完成的路径，避免继续执行后续步骤
        if as_utc(candidate).astimezone(zone).replace(tzinfo=None) == candidate.replace(tzinfo=None):
            # 将 as_utc、candidate 交还调用方，作为 local_boundary 的处理结果
            return as_utc(candidate)
    # 终止 local_boundary 此条失败路径，将异常交给调用方决定后续处理
    raise ValueError("business_calendar_boundary_invalid")


def shift_month(value: datetime, months: int, *, anchor_day: int | None = None) -> datetime:
    """Move by calendar months while retaining the intended day across short months."""
    # January 31 -> February end -> March 31 requires the original day as a separate anchor.
    index = value.year * 12 + value.month - 1 + months
    # 经 divmod 取得 (year, month)，供 shift_month 后续步骤使用
    year, month = divmod(index, 12)
    # 将 value.replace、year、month、min、anchor_day 交还调用方，作为 shift_month 的处理结果
    return value.replace(year=year, month=month + 1, day=min(anchor_day or value.day, monthrange(year, month + 1)[1]))


def business_period(now: datetime, zone_name: str, period: str = "today") -> tuple[datetime, datetime]:
    """Return a natural day, Monday week or month as a half-open aware UTC interval."""
    # Both endpoints are resolved independently so DST days can contain 23 or 25 hours.
    zone = ZoneInfo(timezone_name(zone_name))
    # 经 as_utc(…).astimezone(…).replace 取得 start，供 business_period 后续步骤使用
    start = as_utc(now).astimezone(zone).replace(tzinfo=None, hour=0, minute=0, second=0, microsecond=0)
    # 依据 period 区分处理路径，保证 business_period 只执行适用分支
    if period == "today":
        # 保存 end 的阶段状态，供 business_period 后续判断与输出复用
        end = start + timedelta(days=1)
    # 依据 period 区分处理路径，保证 business_period 只执行适用分支
    elif period == "week":
        # 推进 start 的累计状态，让后续判定包含本轮处理结果
        start -= timedelta(days=start.weekday())
        # 保存 end 的阶段状态，供 business_period 后续判断与输出复用
        end = start + timedelta(days=7)
    # 依据 period 区分处理路径，保证 business_period 只执行适用分支
    elif period == "month":
        # 经 start.replace 取得 start，供 business_period 后续步骤使用
        start = start.replace(day=1)
        # 经 shift_month 取得 end，供 business_period 后续步骤使用
        end = shift_month(start, 1)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 终止 business_period 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("business_period_invalid")
    # 将 local_boundary、start、zone、end 交还调用方，作为 business_period 的处理结果
    return local_boundary(start, zone), local_boundary(end, zone)
