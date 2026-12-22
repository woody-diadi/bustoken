"""Redis scalar parsing and duration conversion, independent of Lua state protocols."""

# 模块说明：实现 redis_protocol 的职责、边界和可观察行为。

# 引入当前逻辑所需依赖，保持模块边界清晰。
from datetime import timedelta

# 装配 math 依赖，使 redis_protocol 使用标准接口完成其职责
import math


# 业务意图：Decode nonempty Redis text and translate malformed input to the backend's error.
def reply_text(value: object, field_name: str, *, error_type: type[Exception], source: str) -> str:
    """Decode nonempty Redis text and translate malformed input to the backend's error."""
    # 根据 isinstance(value, bytes) 选择对应业务分支。
    if isinstance(value, bytes):
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 decode 获取 value，供后续业务分支继续处理。
            value = value.decode("utf-8")
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except UnicodeDecodeError as exc:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise error_type(f"{source} returned invalid {field_name}") from exc
    # 根据 not isinstance(value, str) or not value 选择对应业务分支。
    if not isinstance(value, str) or not value:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise error_type(f"{source} returned invalid {field_name}")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：Parse a nonnegative integer from Redis text; numeric objects are not accepted.
def reply_int(value: object, field_name: str, *, error_type: type[Exception], source: str) -> int:
    """Parse a nonnegative integer from Redis text; numeric objects are not accepted."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 int 获取 result，供后续业务分支继续处理。
        result = int(reply_text(value, field_name, error_type=error_type, source=source))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (TypeError, ValueError) as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise error_type(f"{source} returned invalid {field_name}") from exc
    # 根据 result < 0 选择对应业务分支。
    if result < 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise error_type(f"{source} returned invalid {field_name}")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result


# 业务意图：Require a finite positive timedelta for queue and snapshot lifetimes.
def duration_seconds(value: timedelta, field_name: str) -> float:
    """Require a finite positive timedelta for queue and snapshot lifetimes."""
    # 根据 not isinstance(value, timedelta) 选择对应业务分支。
    if not isinstance(value, timedelta):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be a timedelta")
    # 调用 total_seconds 获取 seconds，供后续业务分支继续处理。
    seconds = value.total_seconds()
    # 根据 not math.isfinite(seconds) or seconds <= 0 选择对应业务分支。
    if not math.isfinite(seconds) or seconds <= 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be positive")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return seconds


# 业务意图：Round a positive duration upward so Redis cannot expire it prematurely.
def positive_milliseconds(seconds: float, field_name: str) -> int:
    """Round a positive duration upward so Redis cannot expire it prematurely."""
    # 调用 ceil 获取 milliseconds，供后续业务分支继续处理。
    milliseconds = math.ceil(seconds * 1000)
    # 根据 milliseconds <= 0 选择对应业务分支。
    if milliseconds <= 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be positive")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return milliseconds


# 业务意图：Convert a validated duration to a positive Redis millisecond TTL.
def duration_ms(value: timedelta, field_name: str) -> int:
    """Convert a validated duration to a positive Redis millisecond TTL."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return positive_milliseconds(duration_seconds(value, field_name), field_name)
