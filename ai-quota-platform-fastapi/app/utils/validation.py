"""Primitive input validation; domains retain their own errors and Decimal rules."""

# 模块说明：实现 validation 的职责、边界和可观察行为。

# 装配 Any 依赖，使 validation 使用标准接口完成其职责
from typing import Any


# 业务意图：Accept positive integers and reject bool, numeric strings and fractions.
def positive_int(value: object, field_name: str) -> int:
    """Accept positive integers and reject bool, numeric strings and fractions."""
    # 根据 isinstance(value, bool) or not isinstance(value, int) or value <= 0 选择对应业务分支。
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be a positive integer")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：Validate counts while preserving the caller's existing error spelling.
def nonnegative_int(value: object, field_name: str, *, label: str = "nonnegative") -> int:
    """Validate counts while preserving the caller's existing error spelling."""
    # 根据 isinstance(value, bool) or not isinstance(value, int) or value < 0 选择对应业务分支。
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be a {label} integer")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：Strip text and enforce its bound; only an optional None bypasses validation.
def text_value(value: Any, field: str, *, required: bool = True, maximum: int = 255) -> str | None:
    """Strip text and enforce its bound; only an optional None bypasses validation."""
    # 根据 value is None and (not required) 选择对应业务分支。
    if value is None and not required:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 根据 not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum 选择对应业务分支。
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field} is invalid")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.strip()
