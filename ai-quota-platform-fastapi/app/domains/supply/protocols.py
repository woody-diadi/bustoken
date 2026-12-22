"""供应配置与路由共享的客户端线协议能力与别名归一化工具。"""

# 模块说明：实现 protocols 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Iterable, Mapping 依赖，使 protocols 使用标准接口完成其职责
from collections.abc import Iterable, Mapping

# 装配 Any 依赖，使 protocols 使用标准接口完成其职责
from typing import Any


# 调用 frozenset 获取 CLIENT_PROTOCOLS，供后续业务分支继续处理。
CLIENT_PROTOCOLS = frozenset(
    {
        "openai_chat",
        "openai_responses",
        "anthropic_messages",
    }
)

# 准备 _PROTOCOL_ALIASES，作为当前流程的中间状态或输出数据。
_PROTOCOL_ALIASES = {
    "openai_chat": "openai_chat",
    "chat_completions": "openai_chat",
    "chat/completions": "openai_chat",
    "openai_responses": "openai_responses",
    "responses": "openai_responses",
    "anthropic_messages": "anthropic_messages",
    "messages": "anthropic_messages",
}

# 准备 _ADAPTER_PROTOCOL_NAMES，作为当前流程的中间状态或输出数据。
_ADAPTER_PROTOCOL_NAMES = {
    "openai_chat": "chat_completions",
    "openai_responses": "responses",
    "anthropic_messages": "messages",
}

# 准备 _PROVIDER_DEFAULTS，作为当前流程的中间状态或输出数据。
_PROVIDER_DEFAULTS = {
    "ollama": frozenset({"openai_chat"}),
    "vllm_openai": frozenset({"openai_chat"}),
    "localai_openai": frozenset({"openai_chat"}),
    "openai_compatible_local": frozenset({"openai_chat"}),
    "openai_api": frozenset({"openai_chat", "openai_responses"}),
    # ``openai`` 是历史持久化 provider_type；显式保留其线协议含义，内置注册表则使用
    # 语义更精确的 ``openai_api``。
    "openai": frozenset({"openai_chat", "openai_responses"}),
    "openai_compatible": frozenset({"openai_chat", "openai_responses"}),
    "anthropic": frozenset({"anthropic_messages"}),
    "anthropic_api": frozenset({"anthropic_messages"}),
    "opencode_go": frozenset({"openai_chat", "openai_responses", "anthropic_messages"}),
}


# 业务意图：将 API/adapter 协议名称归一化为网关客户端协议集合。
def normalize_client_protocols(values: Any) -> frozenset[str]:
    """将 API/adapter 协议名称归一化为网关客户端协议集合。

    输入必须是可迭代的协议列表而不是单个字符串；每个值都必须存在于别名表，
    且至少保留一个有效协议。
    """

    # 字符串虽然可迭代，但在这里代表单值误传；其他非 Iterable 也不能作为协议列表。
    if isinstance(values, str) or not isinstance(values, Iterable):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("supported_client_types must be an array")
    # 调用 set 获取 normalized，供后续业务分支继续处理。
    normalized: set[str] = set()
    # 逐项校验并映射别名；集合自动合并同一规范协议的多个输入别名。
    for value in values:
        # 非字符串或未登记别名都不能推断其网关语义，立即报告输入错误。
        if not isinstance(value, str) or value not in _PROTOCOL_ALIASES:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("supported_client_types contains an unsupported protocol")
        # 调用 add 完成当前阶段的外部交互或状态处理。
        normalized.add(_PROTOCOL_ALIASES[value])
    # 空列表或全为空的可迭代对象无法支持任何客户端协议，禁止保存空能力声明。
    if not normalized:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("supported_client_types must contain at least one protocol")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return frozenset(normalized)


# 业务意图：返回已登记供应商类型的安全默认协议；未知类型返回空集合。
def default_client_protocols(provider_type: str) -> frozenset[str]:
    """返回已登记供应商类型的安全默认协议；未知类型返回空集合。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _PROVIDER_DEFAULTS.get(provider_type, frozenset())


# 业务意图：解析供应商声明的线协议，不为未知类型猜测能力。
def supported_client_protocols(
    provider_type: str,
    adapter_config: Mapping[str, Any] | None,
) -> frozenset[str]:
    """解析供应商声明的线协议，不为未知类型猜测能力。

    存在显式 protocols 配置时优先校验配置，
    配置非法则返回空集合；没有显式配置时才回退到供应商类型默认值。
    """

    # 只有映射且明确包含 protocols 键时才尝试使用显式配置。
    if isinstance(adapter_config, Mapping) and "protocols" in adapter_config:
        # 显式配置非法时按空能力处理，避免用默认值掩盖调用方已经提供的错误声明。
        try:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return normalize_client_protocols(adapter_config["protocols"])
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except ValueError:
            # 归一化错误表示该 provider 当前没有可安全使用的客户端协议。
            return frozenset()
    # 没有显式协议配置时，使用已知 provider_type 的登记默认值，未知类型仍返回空集合。
    return default_client_protocols(provider_type)


# 业务意图：使用现有 adapter 词汇保存规范化后的客户端协议配置。
def configure_client_protocols(
    adapter_config: Mapping[str, Any] | None,
    client_protocols: Any,
) -> dict[str, Any]:
    """使用现有 adapter 词汇保存规范化后的客户端协议配置。"""

    # 调用 normalize_client_protocols 获取 normalized，供后续业务分支继续处理。
    normalized = normalize_client_protocols(client_protocols)
    # 复制已有映射避免修改调用方对象；非 Mapping 配置从空字典开始。
    configured = dict(adapter_config) if isinstance(adapter_config, Mapping) else {}
    # 按稳定顺序把规范协议映射回 adapter 使用的名称，便于持久化和比较。
    configured["protocols"] = [_ADAPTER_PROTOCOL_NAMES[value] for value in sorted(normalized)]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return configured


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "CLIENT_PROTOCOLS",
    "configure_client_protocols",
    "default_client_protocols",
    "normalize_client_protocols",
    "supported_client_protocols",
]
