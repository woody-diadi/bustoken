"""Calendar SQL buckets without depending on MySQL's optional timezone tables."""

# Resolve boundaries with the same IANA database used by schedulers; filter UTC columns directly.
from datetime import UTC, datetime, timedelta

# 装配 lru_cache 依赖，使 time_buckets 使用标准接口完成其职责
from functools import lru_cache

# 装配 pairwise 依赖，使 time_buckets 使用标准接口完成其职责
from itertools import pairwise

# 装配 Any 依赖，使 time_buckets 使用标准接口完成其职责
from typing import Any

# 装配 ZoneInfo 依赖，使 time_buckets 使用标准接口完成其职责
from zoneinfo import ZoneInfo

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import and_, case

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError

# 复用共享边界 app.utils.business_calendar，避免在本模块复制其规则
from app.utils.business_calendar import business_period, local_boundary

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import as_utc, db_datetime


@lru_cache(maxsize=64)
def calendar_buckets(
    start: datetime, end: datetime, timezone: str, granularity: str
) -> list[tuple[datetime, datetime, str]]:
    """Return precise UTC bucket bounds with stable day labels or distinct hourly instants."""
    # Bounded requests keep SQL size predictable and reject accidentally reversed ranges.
    start, end = as_utc(start), as_utc(end)
    # 用 end、start、timedelta 守住此处前置约束，不满足合法路径时立即拒绝继续
    if end <= start or end - start > timedelta(days=366):
        # 终止 calendar_buckets 此条失败路径，将异常交给调用方决定后续处理
        raise ApiBoundaryError("analytics_range_invalid")
    # 经 ZoneInfo 取得 zone，供 calendar_buckets 后续步骤使用
    zone = ZoneInfo(timezone)
    # 经 start.astimezone(…).replace 取得 wall，供 calendar_buckets 后续步骤使用
    wall = start.astimezone(zone).replace(tzinfo=None, hour=0, minute=0, second=0, microsecond=0)
    # 保存 stop 的阶段状态，供 calendar_buckets 后续判断与输出复用
    stop = end.astimezone(zone).replace(tzinfo=None) + timedelta(days=1)
    # 为 calendar_buckets 固定 boundaries 的成员与顺序，后续处理以此集合为边界
    boundaries: dict[datetime, str] = {}
    # Each ambiguous hour has two UTC identities; nonexistent hours contribute no bucket.
    while wall <= stop:
        # 依据 granularity 区分处理路径，保证 calendar_buckets 只执行适用分支
        if granularity == "day":
            # 经 wall.date(…).isoformat 取得 boundaries[local_boundary(wall, zone)]，供 calendar_buckets 后续步骤使用
            boundaries[local_boundary(wall, zone)] = wall.date().isoformat()
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 逐轮处理 此处限定的输入，使 calendar_buckets 按声明的范围推进
            for fold in (0, 1):
                # 经 as_utc 取得 instant，供 calendar_buckets 后续步骤使用
                instant = as_utc(wall.replace(tzinfo=zone, fold=fold))
                # 依据 wall、instant.astimezone(…).replace、instant.astimezone、zone 区分处理路径，保证 calendar_buckets 只执行适用分支
                if instant.astimezone(zone).replace(tzinfo=None) == wall:
                    # 经 instant.isoformat 取得 boundaries[instant]，供 calendar_buckets 后续步骤使用
                    boundaries[instant] = instant.isoformat()
        # 推进 wall 的累计状态，让后续判定包含本轮处理结果
        wall += timedelta(days=1) if granularity == "day" else timedelta(hours=1)
    # Some DST changes occur inside an hour (Lord Howe changes by 30 minutes).
    # Split at the exact transition so the repeated/partial hour keeps a distinct UTC identity.
    if granularity == "hour":
        # 逐轮处理 pairwise、sorted、boundaries，使 calendar_buckets 按声明的范围推进
        for left, right in pairwise(sorted(boundaries)):
            # 为 calendar_buckets 固定 (low, high) 的成员与顺序，后续处理以此集合为边界
            low, high = int(left.timestamp()), int(right.timestamp()) - 1
            # 经 left.astimezone(…).utcoffset 取得 offset，供 calendar_buckets 后续步骤使用
            offset = left.astimezone(zone).utcoffset()
            # 依据 offset、datetime.fromtimestamp(…).astimezone(…).utcoffset、datetim… 区分处理路径，保证 calendar_buckets 只执行适用分支
            if datetime.fromtimestamp(high, UTC).astimezone(zone).utcoffset() == offset:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 逐轮处理 high、low，使 calendar_buckets 按声明的范围推进
            while high - low > 1:
                # 保存 middle 的阶段状态，供 calendar_buckets 后续判断与输出复用
                middle = (low + high) // 2
                # 依据 offset、datetime.fromtimestamp(…).astimezone(…).utcoffset、datetim… 区分处理路径，保证 calendar_buckets 只执行适用…
                if datetime.fromtimestamp(middle, UTC).astimezone(zone).utcoffset() == offset:
                    # 保存 low 的阶段状态，供 calendar_buckets 后续判断与输出复用
                    low = middle
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 保存 high 的阶段状态，供 calendar_buckets 后续判断与输出复用
                    high = middle
            # 经 datetime.fromtimestamp 取得 instant，供 calendar_buckets 后续步骤使用
            instant = datetime.fromtimestamp(high, UTC)
            # 经 instant.isoformat 取得 boundaries[instant]，供 calendar_buckets 后续步骤使用
            boundaries[instant] = instant.isoformat()
    # The WHERE clause trims partial boundary buckets while preserving use of timestamp indexes.
    ordered = sorted(boundaries)
    # 将 db_datetime、left、right、boundaries、pairwise 交还调用方，作为 calendar_buckets 的处理结果
    return [
        (db_datetime(left), db_datetime(right), boundaries[left])
        for left, right in pairwise(ordered)
        if left < end and right > start
    ]


def bucket_expression(column: Any, start: datetime, end: datetime, timezone: str, granularity: str) -> Any:
    """Build bound-parameter SQL CASE buckets with no timezone function on indexed filters."""
    # Labels are computed server-side, so DB timezone-table installation cannot affect reporting.
    buckets = calendar_buckets(start, end, timezone, granularity)
    # 将 case、label、buckets、and_、left 交还调用方，作为 bucket_expression 的处理结果
    return case(*[(and_(column >= left, column < right), label) for left, right, label in buckets])


def report_window(
    start: datetime | None, end: datetime | None, now: datetime, timezone: str
) -> tuple[datetime, datetime]:
    """Fill missing report bounds from the owner's natural day and validate the interval."""
    # Explicit custom instants remain authoritative; defaults only apply to omitted boundaries.
    default_start, default_end = business_period(now, timezone)
    # 为 report_window 固定 (resolved_start, resolved_end) 的成员与顺序，后续处理以此集合为边界
    resolved_start, resolved_end = as_utc(start or default_start), as_utc(end or default_end)
    # 用 resolved_end、resolved_start、timedelta 守住此处前置约束，不满足合法路径时立即拒绝继续
    if resolved_end <= resolved_start or resolved_end - resolved_start > timedelta(days=366):
        # 终止 report_window 此条失败路径，将异常交给调用方决定后续处理
        raise ApiBoundaryError("analytics_range_invalid")
    # 将 resolved_start、resolved_end 交还调用方，作为 report_window 的处理结果
    return resolved_start, resolved_end


def previous_window(start: datetime, end: datetime, timezone: str) -> tuple[datetime, datetime]:
    """Compare full calendar periods to the preceding calendar period; custom ranges keep duration."""
    # A DST day compares to the whole previous day, not an arbitrary 23/25-hour slice.
    for period in ("today", "week", "month"):
        # 根据 business_period、start、timezone、period、end 识别可提前完成的路径，避免继续执行后续步骤
        if business_period(start, timezone, period) == (start, end):
            # 将 business_period、timezone、period、start、timedelta 交还调用方，作为 previous_window 的处理结果
            return business_period(start - timedelta(microseconds=1), timezone, period)
    # 将 start、end 交还调用方，作为 previous_window 的处理结果
    return start - (end - start), start
