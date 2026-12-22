"""本地审核、控制面与网络传输共用的显式推理参数校验。"""

# 模块说明：实现 inference_parameters 的职责、边界和可观察行为。

# 装配 Any 依赖，使 inference_parameters 使用标准接口完成其职责
from typing import Any


# 业务意图：超时必须为 100–120000 毫秒的整数，不进行隐式转换或截断。
def validate_inference_timeout(timeout_ms: Any) -> None:
    """超时必须为 100–120000 毫秒的整数，不进行隐式转换或截断。"""
    # 根据 type(timeout_ms) is not int or not 100 <= timeout_ms <= 120000 选择对应业务分支。
    if type(timeout_ms) is not int or not 100 <= timeout_ms <= 120000:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("LOCAL_INFERENCE_TIMEOUT_INVALID")


# 业务意图：拒绝非法参数；输出上限采用数据库有符号整数范围，模型限制由上游明确返回。
def validate_inference_parameters(*, timeout_ms: Any, temperature: Any, max_output_tokens: Any) -> None:
    """拒绝非法参数；输出上限采用数据库有符号整数范围，模型限制由上游明确返回。"""
    # 调用 validate_inference_timeout 完成当前阶段的外部交互或状态处理。
    validate_inference_timeout(timeout_ms)
    # 根据 type(temperature) not in (int, float) or not 0 <= temperature <= 2 选择对应业务分支。
    if type(temperature) not in (int, float) or not 0 <= temperature <= 2:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("LOCAL_INFERENCE_TEMPERATURE_INVALID")
    # 根据 type(max_output_tokens) is not int or not 1 <= max_output_tokens <= 2 ** 31 - 1 选择对应业务分支。
    if type(max_output_tokens) is not int or not 1 <= max_output_tokens <= 2**31 - 1:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("LOCAL_INFERENCE_MAX_TOKENS_INVALID")
