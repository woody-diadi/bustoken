"""Protocol-owned cache and reasoning inclusion semantics.

按协议规范化用量中的缓存命中与推理 token 归属。
"""

# 模块说明：实现 cache_semantics 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 dataclass 依赖，使 cache_semantics 使用标准接口完成其职责
from dataclasses import dataclass


# 业务意图：某一协议对缓存读写与推理 token 是否已计入原始用量。
@dataclass(frozen=True)
class UsageSemantics:
    """某一协议对缓存读写与推理 token 是否已计入原始用量。"""

    # 准备 input_includes_cache_read，作为当前流程的中间状态或输出数据。
    input_includes_cache_read: bool
    # 准备 input_includes_cache_creation，作为当前流程的中间状态或输出数据。
    input_includes_cache_creation: bool
    # 准备 output_includes_reasoning，作为当前流程的中间状态或输出数据。
    output_includes_reasoning: bool


# 准备 PROTOCOL_USAGE_SEMANTICS，作为当前流程的中间状态或输出数据。
PROTOCOL_USAGE_SEMANTICS = {
    "openai_chat": UsageSemantics(True, True, True),
    "openai_responses": UsageSemantics(True, True, True),
    "anthropic_messages": UsageSemantics(False, False, True),
}


# 业务意图：返回指定协议的用量语义。
def semantics_for_protocol(protocol: str) -> UsageSemantics:
    """返回指定协议的用量语义。

    Args:
        protocol: 协议标识，如 openai_chat。

    Returns:
        对应的 UsageSemantics。

    Raises:
        ValueError: 协议不受支持。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return PROTOCOL_USAGE_SEMANTICS[protocol]
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except KeyError:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"unsupported usage protocol: {protocol}") from None


# 业务意图：把协议原始 input tokens 归一为不含缓存的计费基数。
def normalize_input_tokens(
    raw_input_tokens: int,
    cache_read_tokens: int,
    cache_creation_tokens: int,
    *,
    semantics: UsageSemantics,
) -> int:
    """把协议原始 input tokens 归一为不含缓存的计费基数。

    若协议已把 cache_read/cache_creation 算进 raw_input，这里要扣掉，避免重复计费。

    Args:
        raw_input_tokens: 协议返回的原始输入 token 数。
        cache_read_tokens: 缓存命中 token。
        cache_creation_tokens: 缓存写入 token。
        semantics: 协议用量语义。

    Returns:
        扣除缓存后的输入 token。

    Raises:
        ValueError: 缓存数量超过原始输入。
    """
    # 准备 deduction，作为当前流程的中间状态或输出数据。
    deduction = 0
    # 根据 semantics.input_includes_cache_read 选择对应业务分支。
    if semantics.input_includes_cache_read:
        # 这些协议把缓存读写算进 input，计费前必须扣回。
        deduction += cache_read_tokens
    # 根据 semantics.input_includes_cache_creation 选择对应业务分支。
    if semantics.input_includes_cache_creation:
        # 准备 deduction，作为当前流程的中间状态或输出数据。
        deduction += cache_creation_tokens
    # 根据 deduction > raw_input_tokens 选择对应业务分支。
    if deduction > raw_input_tokens:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("cache quantities exceed inclusive raw input tokens")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return raw_input_tokens - deduction


# 业务意图：把协议原始 output tokens 归一为不含推理过程的输出基数。
def normalize_output_tokens(
    raw_output_tokens: int,
    reasoning_tokens: int,
    *,
    semantics: UsageSemantics,
) -> int:
    """把协议原始 output tokens 归一为不含推理过程的输出基数。

    Args:
        raw_output_tokens: 协议返回的原始输出 token 数。
        reasoning_tokens: 推理过程 token。
        semantics: 协议用量语义。

    Returns:
        按语义扣除推理 token 后的输出。

    Raises:
        ValueError: 推理 token 超过原始输出。
    """
    # 根据 not semantics.output_includes_reasoning 选择对应业务分支。
    if not semantics.output_includes_reasoning:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return raw_output_tokens
    # 根据 reasoning_tokens > raw_output_tokens 选择对应业务分支。
    if reasoning_tokens > raw_output_tokens:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("reasoning quantity exceeds inclusive raw output tokens")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return raw_output_tokens - reasoning_tokens


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "PROTOCOL_USAGE_SEMANTICS",
    "UsageSemantics",
    "normalize_input_tokens",
    "normalize_output_tokens",
    "semantics_for_protocol",
]
