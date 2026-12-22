"""
============================================
时间日期工具模块
============================================

本模块提供常用的时间日期处理工具函数，包括：
    - 获取当前 UTC 时间
    - 确保时间为 UTC 时区（无时区信息时附加）
    - 将 datetime 转换为 UTC 时间戳（整数秒）

所有时间操作统一使用 UTC 时区，避免因时区不一致导致的数据混乱，
符合后端服务的最佳实践。

使用方式：
    from app.utils.time_utils import utc_now, ensure_utc, to_utc_timestamp
    now = utc_now()
    ts = to_utc_timestamp(now)
"""

# 模块说明：实现 time_utils 的职责、边界和可观察行为。

# 装配 UTC, datetime 依赖，使 time_utils 使用标准接口完成其职责
from datetime import UTC, datetime


# 业务意图：获取当前 UTC 时间。
def utc_now() -> datetime:
    """
    获取当前 UTC 时间。

    返回当前时刻的 UTC 时区时间（timezone-aware），
    用于记录时间戳、计算时间差等场景。

    参数说明：
        无

    返回值：
        datetime: 当前 UTC 时间，包含 timezone.utc 时区信息
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return datetime.now(UTC)


# 业务意图：Return current UTC without tzinfo for database defaults and comparisons.
def utc_naive_now() -> datetime:
    """Return current UTC without tzinfo for database defaults and comparisons."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return utc_now().replace(tzinfo=None)


# 业务意图：Normalize an instant to UTC; interpret naive input as UTC.
def as_utc(value: datetime) -> datetime:
    """Normalize an instant to UTC; interpret naive input as UTC."""
    # 根据 value.tzinfo is None 选择对应业务分支。
    if value.tzinfo is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value.replace(tzinfo=UTC)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.astimezone(UTC)


# 业务意图：Normalize to the database's naive UTC representation.
def db_datetime(value: datetime) -> datetime:
    """Normalize to the database's naive UTC representation."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return as_utc(value).replace(tzinfo=None)


# 业务意图：Require an aware datetime at strict accounting and scheduler boundaries.
def utc_datetime(value: datetime, field_name: str) -> datetime:
    """Require an aware datetime at strict accounting and scheduler boundaries."""
    # 根据 not isinstance(value, datetime) or value.tzinfo is None 选择对应业务分支。
    if not isinstance(value, datetime) or value.tzinfo is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be timezone-aware")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.astimezone(UTC)


# 业务意图：确保指定的 datetime 对象携带 UTC 时区信息。
def ensure_utc(dt: datetime) -> datetime:
    """
    确保指定的 datetime 对象携带 UTC 时区信息。

    如果传入的时间对象不包含时区信息（tzinfo 为 None），
    则为其附加 UTC 时区；如果已含时区信息则直接返回。

    参数说明：
        dt: 待处理的 datetime 对象，可能含或不含时区信息

    返回值：
        datetime: 确保包含 timezone.utc 时区信息的 datetime 对象

    使用场景：
        将从数据库或外部系统读取的不含时区的时间转换为 UTC aware 时间
    """
    # 根据 dt.tzinfo is None 选择对应业务分支。
    if dt.tzinfo is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return dt.replace(tzinfo=UTC)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return dt


# 业务意图：将 datetime 对象转换为 UTC 时间戳（整数秒）。
def to_utc_timestamp(dt: datetime) -> int:
    """
    将 datetime 对象转换为 UTC 时间戳（整数秒）。

    先将输入时间统一为 UTC aware 时间（如需），
    再转换为 Unix 时间戳（从 1970-01-01 UTC 开始的秒数）。

    参数说明：
        dt: 待转换的 datetime 对象

    返回值:
        int: Unix 时间戳（整数秒），表示从 epoch 到输入时间的秒数

    使用场景：
        - 生成 JWT 的 iat/exp 声明
        - 与 Redis TTL 配合使用
        - 与前端时间戳对接
    """
    # 根据 dt.tzinfo is None 选择对应业务分支。
    if dt.tzinfo is None:
        # 调用 replace 获取 dt，供后续业务分支继续处理。
        dt = dt.replace(tzinfo=UTC)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return int(dt.timestamp())


def parse_api_datetime(value: str, field_name: str = "datetime") -> datetime:
    """Parse an HTTP instant with an explicit offset and normalize it to aware UTC."""
    # A bare wall time cannot identify an instant; do not guess the browser or server timezone.
    parsed = datetime.fromisoformat(value)
    # 将 utc_datetime、parsed、field_name 交还调用方，作为 parse_api_datetime 的处理结果
    return utc_datetime(parsed, field_name)
