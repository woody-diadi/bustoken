"""Calendar-based export scheduling with a persisted wall-clock anchor."""

# ExportSchedule already has JSON metadata, so no historical row rewrite is required.
from datetime import datetime, timedelta

# 装配 ZoneInfo 依赖，使 schedule_calendar 使用标准接口完成其职责
from zoneinfo import ZoneInfo

# 复用共享边界 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import ExportSchedule

# 复用共享边界 app.utils.business_calendar，避免在本模块复制其规则
from app.utils.business_calendar import local_boundary, shift_month, timezone_name

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import as_utc, db_datetime


def _anchor(schedule: ExportSchedule, now: datetime) -> datetime:
    """Capture the original local anchor once, including a month-end day such as 31."""
    # Never derive a new monthly anchor from February's clamped next_run_at.
    zone = ZoneInfo(timezone_name(schedule.timezone))
    # 经 dict 取得 spec，供 _anchor 后续步骤使用
    spec = dict(schedule.schedule_spec or {})
    # 经 spec.get 取得 stored，供 _anchor 后续步骤使用
    stored = spec.get("calendar_anchor_v1")
    # 依据 stored 区分处理路径，保证 _anchor 只执行适用分支
    if stored is None:
        # 经 as_utc(…).astimezone(…).replace 取得 anchor，供 _anchor 后续步骤使用
        anchor = as_utc(schedule.next_run_at or now).astimezone(zone).replace(tzinfo=None)
        # 为 _anchor 固定 schedule.schedule_spec 的成员与顺序，后续处理以此集合为边界
        schedule.schedule_spec = {**spec, "calendar_anchor_v1": anchor.isoformat()}
        # 将 anchor 交还调用方，作为 _anchor 的处理结果
        return anchor
    # 将 datetime.fromisoformat(…).replace、datetime.fromisofor… 交还调用方，作为 _anchor 的处理结果
    return datetime.fromisoformat(stored).replace(tzinfo=None)


def _boundary(schedule: ExportSchedule, anchor: datetime, index: int) -> datetime:
    """Resolve a particular occurrence to naive UTC without accumulating DST drift."""
    # Hourly is an elapsed duration; natural day/week/month are wall-clock recurrences.
    zone = ZoneInfo(schedule.timezone)
    # 根据 schedule.frequency 识别可提前完成的路径，避免继续执行后续步骤
    if schedule.frequency == "hourly":
        # 将 db_datetime、local_boundary、anchor、zone、timedelta 交还调用方，作为 _boundary 的处理结果
        return db_datetime(local_boundary(anchor, zone) + timedelta(hours=index))
    # 依据 schedule.frequency 区分处理路径，保证 _boundary 只执行适用分支
    if schedule.frequency == "monthly":
        # 经 shift_month 取得 wall，供 _boundary 后续步骤使用
        wall = shift_month(anchor, index, anchor_day=anchor.day)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 保存 days 的阶段状态，供 _boundary 后续判断与输出复用
        days = {"daily": 1, "weekly": 7}[schedule.frequency]
        # 保存 wall 的阶段状态，供 _boundary 后续判断与输出复用
        wall = anchor + timedelta(days=days * index)
    # 将 db_datetime、local_boundary、wall、zone 交还调用方，作为 _boundary 的处理结果
    return db_datetime(local_boundary(wall, zone))


def _latest(schedule: ExportSchedule, now: datetime) -> tuple[datetime, int]:
    """Find the last due occurrence in bounded work even after a long outage."""
    # Estimate in the calendar's own wall time, then correct around DST boundaries.
    anchor = _anchor(schedule, now)
    # 经 as_utc(…).astimezone(…).replace 取得 local，供 _latest 后续步骤使用
    local = as_utc(now).astimezone(ZoneInfo(schedule.timezone)).replace(tzinfo=None)
    # 依据 schedule.frequency 区分处理路径，保证 _latest 只执行适用分支
    if schedule.frequency == "monthly":
        # 保存 index 的阶段状态，供 _latest 后续判断与输出复用
        index = (local.year - anchor.year) * 12 + local.month - anchor.month
    # 依据 schedule.frequency 区分处理路径，保证 _latest 只执行适用分支
    elif schedule.frequency == "hourly":
        # 经 int 取得 index，供 _latest 后续步骤使用
        index = int((db_datetime(now) - _boundary(schedule, anchor, 0)).total_seconds() // 3600)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 保存 index 的阶段状态，供 _latest 后续判断与输出复用
        index = (local - anchor).days // {"daily": 1, "weekly": 7}[schedule.frequency]
    # The correction also ensures retries resolve to the same logical period endpoint.
    while _boundary(schedule, anchor, index) > db_datetime(now):
        # 推进 index 的累计状态，让后续判定包含本轮处理结果
        index -= 1
    # 逐轮处理 _boundary、schedule、anchor、db_datetime、now，使 _latest 按声明的范围推进
    while _boundary(schedule, anchor, index + 1) <= db_datetime(now):
        # 推进 index 的累计状态，让后续判定包含本轮处理结果
        index += 1
    # 将 anchor、index 交还调用方，作为 _latest 的处理结果
    return anchor, index


def next_run(schedule: ExportSchedule, now: datetime) -> datetime:
    """Return the first scheduled occurrence strictly after now."""
    # Calendar occurrence identity is independent of poller execution delay.
    anchor, index = _latest(schedule, now)
    # 将 _boundary、schedule、anchor、index 交还调用方，作为 next_run 的处理结果
    return _boundary(schedule, anchor, index + 1)


def schedule_period(schedule: ExportSchedule, now: datetime) -> tuple[datetime, datetime]:
    """Cover the last success through the latest due boundary as a half-open UTC interval."""
    # One export catches up missed periods; no intervals are dropped between successful runs.
    anchor, index = _latest(schedule, now)
    # 经 _boundary 取得 end，供 schedule_period 后续步骤使用
    end = _boundary(schedule, anchor, index)
    # 保存 start 的阶段状态，供 schedule_period 后续判断与输出复用
    start = db_datetime(schedule.last_run_at) if schedule.last_run_at else _boundary(schedule, anchor, index - 1)
    # 将 start、end 交还调用方，作为 schedule_period 的处理结果
    return start, end
