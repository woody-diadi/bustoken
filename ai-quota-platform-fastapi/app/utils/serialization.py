"""Shared recursive JSON conversion with explicit domain wire formats."""

# 模块说明：实现 serialization 的职责、边界和可观察行为。

# 引入当前逻辑所需依赖，保持模块边界清晰。
from collections.abc import Iterable

# 装配 date, datetime, time 依赖，使 serialization 使用标准接口完成其职责
from datetime import date, datetime, time

# 装配 Decimal 依赖，使 serialization 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any 依赖，使 serialization 使用标准接口完成其职责
from typing import Any

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import as_utc


# 仅默认容器配置允许原始标量提前返回；自定义类型判断继续走原路径。
_DEFAULT_SEQUENCE_TYPES: tuple[type[Iterable[Any]], ...] = (list, tuple, set, frozenset)
# 为 serialization 固定 _UNCHANGED_SCALAR_TYPES 的成员与顺序，后续处理以此集合为边界
_UNCHANGED_SCALAR_TYPES = (str, int, float, bool, type(None))


# 业务意图：Convert nested values without changing each caller's precision or supported types.
def json_value(
    value: Any,
    *,
    decimal_format: str | None = "f",
    datetime_format: str | None = None,
    bytes_hex: bool = True,
    time_iso: bool = True,
    sequence_types: tuple[type[Iterable[Any]], ...] = _DEFAULT_SEQUENCE_TYPES,
) -> Any:
    """Convert nested values without changing each caller's precision or supported types.

    A None decimal format preserves Decimal's exponent notation; a None datetime
    format emits ISO UTC. Unsupported values remain for the caller's encoder.
    """

    # 精确内置类型无需递归闭包；子类、嵌套对象及显式容器配置保持原类型/错误顺序。
    if sequence_types is _DEFAULT_SEQUENCE_TYPES and type(value) in _UNCHANGED_SCALAR_TYPES:
        # 将 value 交还调用方，作为 json_value 的处理结果
        return value

    # 业务意图：Apply the same wire format at every depth of the payload.
    def convert(item: Any) -> Any:
        """Apply the same wire format at every depth of the payload."""
        # 根据 isinstance(item, Decimal) 选择对应业务分支。
        if isinstance(item, Decimal):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return str(item) if decimal_format is None else format(item, decimal_format)
        # 根据 isinstance(item, datetime) 选择对应业务分支。
        if isinstance(item, datetime):
            # 调用 as_utc 获取 normalized，供后续业务分支继续处理。
            normalized = as_utc(item)
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return normalized.strftime(datetime_format) if datetime_format else normalized.isoformat()
        # DATE 聚合桶只有日历日期；放在 datetime 之后，保留时间戳的时区和格式约定。
        if isinstance(item, date):
            # 将 item.isoformat 交还调用方，作为 convert 的处理结果
            return item.isoformat()
        # 根据 time_iso and isinstance(item, time) 选择对应业务分支。
        if time_iso and isinstance(item, time):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return item.isoformat()
        # 根据 bytes_hex and isinstance(item, bytes) 选择对应业务分支。
        if bytes_hex and isinstance(item, bytes):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return item.hex()
        # 根据 isinstance(item, dict) 选择对应业务分支。
        if isinstance(item, dict):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return {str(key): convert(entry) for key, entry in item.items()}
        # 根据 isinstance(item, sequence_types) 选择对应业务分支。
        if isinstance(item, sequence_types):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return [convert(entry) for entry in item]
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return item

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return convert(value)
