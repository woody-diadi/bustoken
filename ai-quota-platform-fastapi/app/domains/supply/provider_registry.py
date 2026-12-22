"""内置供应商注册表与可选能力契约。

注册表只保存可公开的供应商元数据、协议和能力声明；认证默认值不包含密钥。
业务层通过能力声明选择模型发现、余额/配额查询、订阅预设和插件实现，未知的
自定义供应商则由调用方提供默认能力策略。
"""

# 模块说明：实现 provider_registry 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 dataclass, field 依赖，使 provider_registry 使用标准接口完成其职责
from dataclasses import dataclass, field

# 装配 Enum, StrEnum 依赖，使 provider_registry 使用标准接口完成其职责
from enum import Enum, StrEnum

# 装配 MappingProxyType 依赖，使 provider_registry 使用标准接口完成其职责
from types import MappingProxyType

# 装配 Any, Protocol 依赖，使 provider_registry 使用标准接口完成其职责
from typing import Any, Protocol


# 业务意图：内置供应商可以独立声明的可选能力。
class ProviderCapability(StrEnum):
    """内置供应商可以独立声明的可选能力。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 provider_registry 后续判断与输出复用
    __format__ = Enum.__format__

    # 准备 API_KEY_AUTH，作为当前流程的中间状态或输出数据。
    API_KEY_AUTH = "api_key_auth"
    # 准备 INFERENCE，作为当前流程的中间状态或输出数据。
    INFERENCE = "inference"
    # 准备 MODEL_DISCOVERY，作为当前流程的中间状态或输出数据。
    MODEL_DISCOVERY = "model_discovery"
    # 准备 BALANCE_QUERY，作为当前流程的中间状态或输出数据。
    BALANCE_QUERY = "balance_query"
    # 准备 QUOTA_QUERY，作为当前流程的中间状态或输出数据。
    QUOTA_QUERY = "quota_query"
    # 准备 SUBSCRIPTION_PRESET，作为当前流程的中间状态或输出数据。
    SUBSCRIPTION_PRESET = "subscription_preset"


# 业务意图：供应商 API Key 的默认非敏感放置方式，不保存实际密钥。
@dataclass(frozen=True, slots=True)
class ProviderAuthentication:
    """供应商 API Key 的默认非敏感放置方式，不保存实际密钥。"""

    # 准备 scheme，作为当前流程的中间状态或输出数据。
    scheme: str = "api_key"
    # 准备 placement，作为当前流程的中间状态或输出数据。
    placement: str = "header"
    # 准备 parameter_name，作为当前流程的中间状态或输出数据。
    parameter_name: str = "Authorization"
    # 准备 value_prefix，作为当前流程的中间状态或输出数据。
    value_prefix: str = "Bearer "


# 业务意图：创建供应商时可物化的订阅商品条款预设。
@dataclass(frozen=True, slots=True)
class SubscriptionProductPreset:
    """创建供应商时可物化的订阅商品条款预设。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code: str
    # 准备 name，作为当前流程的中间状态或输出数据。
    name: str
    # 准备 subscription_amount，作为当前流程的中间状态或输出数据。
    subscription_amount: str
    # 准备 payment_currency，作为当前流程的中间状态或输出数据。
    payment_currency: str
    # 准备 billing_interval，作为当前流程的中间状态或输出数据。
    billing_interval: str
    # 准备 billing_interval_count，作为当前流程的中间状态或输出数据。
    billing_interval_count: int = 1


# 业务意图：供应商元数据及其明确支持的可选能力集合。
@dataclass(frozen=True, slots=True)
class BuiltinProviderDescriptor:
    """供应商元数据及其明确支持的可选能力集合。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code: str
    # 准备 provider_code，作为当前流程的中间状态或输出数据。
    provider_code: str
    # 准备 name，作为当前流程的中间状态或输出数据。
    name: str
    # 准备 api_base_url，作为当前流程的中间状态或输出数据。
    api_base_url: str
    # 准备 provider_type，作为当前流程的中间状态或输出数据。
    provider_type: str
    # 准备 protocols，作为当前流程的中间状态或输出数据。
    protocols: tuple[str, ...]
    # 准备 capabilities，作为当前流程的中间状态或输出数据。
    capabilities: frozenset[ProviderCapability]
    # 调用 field 获取 authentication，供后续业务分支继续处理。
    authentication: ProviderAuthentication = field(default_factory=ProviderAuthentication)
    # 准备 quota_source_preset_code，作为当前流程的中间状态或输出数据。
    quota_source_preset_code: str | None = None
    # 准备 subscription_presets，作为当前流程的中间状态或输出数据。
    subscription_presets: tuple[SubscriptionProductPreset, ...] = ()

    # 业务意图：判断 descriptor 是否声明了指定能力。
    def supports(self, capability: ProviderCapability) -> bool:
        """判断 descriptor 是否声明了指定能力。

        Args:
            capability: 要检查的能力枚举值。

        Returns:
            能力在声明集合中时返回 True，否则返回 False。
        """

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return capability in self.capabilities


# 业务意图：由核心注册表之外的实现提供的可选模型发现契约。
class ProviderModelDiscovery(Protocol):
    """由核心注册表之外的实现提供的可选模型发现契约。"""

    # 业务意图：异步返回供应商支持的模型标识符。
    async def list_models(self) -> tuple[str, ...]:
        """异步返回供应商支持的模型标识符。"""

        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：从供应商原生响应提取用量证据的可选契约。
class ProviderUsageEvidenceExtractor(Protocol):
    """从供应商原生响应提取用量证据的可选契约。"""

    # 业务意图：提取供应商原生证据；缺少可确认数据时返回 None，不自行估算。
    def extract(self, payload: object) -> object | None:
        """提取供应商原生证据；缺少可确认数据时返回 None，不自行估算。"""

        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 准备 _OPENAI_CHAT，作为当前流程的中间状态或输出数据。
_OPENAI_CHAT = ("openai_chat",)
# 调用 frozenset 获取 _API_KEY_INFERENCE，供后续业务分支继续处理。
_API_KEY_INFERENCE = frozenset(
    {
        ProviderCapability.API_KEY_AUTH,
        ProviderCapability.INFERENCE,
    }
)

# 准备 _DESCRIPTORS，作为当前流程的中间状态或输出数据。
_DESCRIPTORS = {
    "deepseek": BuiltinProviderDescriptor(
        code="deepseek",
        provider_code="deepseek",
        name="DeepSeek",
        api_base_url="https://api.deepseek.com",
        provider_type="openai_api",
        protocols=_OPENAI_CHAT,
        capabilities=_API_KEY_INFERENCE | {ProviderCapability.MODEL_DISCOVERY, ProviderCapability.BALANCE_QUERY},
        quota_source_preset_code="deepseek_balance",
    ),
    "opencode_go": BuiltinProviderDescriptor(
        code="opencode_go",
        provider_code="opencode-go",
        name="OpenCode Go",
        api_base_url="https://opencode.ai/zen/go/v1",
        provider_type="opencode_go",
        protocols=("openai_chat", "openai_responses", "anthropic_messages"),
        capabilities=frozenset(
            {
                ProviderCapability.API_KEY_AUTH,
                ProviderCapability.INFERENCE,
                ProviderCapability.MODEL_DISCOVERY,
                ProviderCapability.QUOTA_QUERY,
                ProviderCapability.SUBSCRIPTION_PRESET,
            }
        ),
        quota_source_preset_code="opencode_go_usage",
        subscription_presets=(
            SubscriptionProductPreset(
                code="go-monthly",
                name="OpenCode Go",
                subscription_amount="10",
                payment_currency="USD",
                billing_interval="monthly",
            ),
        ),
    ),
    "glm": BuiltinProviderDescriptor(
        code="glm",
        provider_code="glm",
        name="GLM",
        api_base_url="https://open.bigmodel.cn/api/paas/v4",
        provider_type="openai_api",
        protocols=_OPENAI_CHAT,
        capabilities=_API_KEY_INFERENCE,
    ),
    "kimi": BuiltinProviderDescriptor(
        code="kimi",
        provider_code="kimi",
        name="Kimi",
        api_base_url="https://api.moonshot.cn/v1",
        provider_type="openai_api",
        protocols=_OPENAI_CHAT,
        capabilities=_API_KEY_INFERENCE,
    ),
    "xiaomi_mimo": BuiltinProviderDescriptor(
        code="xiaomi_mimo",
        provider_code="xiaomi-mimo",
        name="小米 MiMo",
        api_base_url="https://api.xiaomimimo.com/v1",
        provider_type="openai_api",
        protocols=_OPENAI_CHAT,
        capabilities=_API_KEY_INFERENCE,
    ),
    "bailian": BuiltinProviderDescriptor(
        code="bailian",
        provider_code="bailian",
        name="百炼",
        api_base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        provider_type="openai_api",
        protocols=_OPENAI_CHAT,
        capabilities=_API_KEY_INFERENCE,
    ),
}

# 调用 MappingProxyType 获取 BUILTIN_PROVIDER_REGISTRY，供后续业务分支继续处理。
BUILTIN_PROVIDER_REGISTRY = MappingProxyType(_DESCRIPTORS)


# 业务意图：按内置 code 返回 descriptor；没有 code 时按自定义供应商处理并返回 None。
def builtin_provider(code: str | None) -> BuiltinProviderDescriptor | None:
    """按内置 code 返回 descriptor；没有 code 时按自定义供应商处理并返回 None。"""

    # 持久化对象未指定内置 code，表示它不是可由该静态注册表解析的内置供应商。
    if code is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return BUILTIN_PROVIDER_REGISTRY.get(code)


# 业务意图：为管理表单导出不含密钥的内置供应商元数据。
def public_builtin_providers() -> tuple[dict[str, object], ...]:
    """为管理表单导出不含密钥的内置供应商元数据。

    外层遍历每个 descriptor，内层遍历其订阅预设；能力集合转为排序后的字符串，
    使返回值适合序列化和前端展示。
    """

    # 只投影公开元数据；内层推导式把每个订阅预设转换为独立的普通字典。
    return tuple(
        {
            "code": item.code,
            "provider_code": item.provider_code,
            "name": item.name,
            "api_base_url": item.api_base_url,
            "provider_type": item.provider_type,
            "protocols": list(item.protocols),
            "capabilities": sorted(capability.value for capability in item.capabilities),
            "quota_source_preset_code": item.quota_source_preset_code,
            "subscription_presets": [
                {
                    "code": preset.code,
                    "name": preset.name,
                    "subscription_amount": preset.subscription_amount,
                    "payment_currency": preset.payment_currency,
                    "billing_interval": preset.billing_interval,
                    "billing_interval_count": preset.billing_interval_count,
                }
                for preset in item.subscription_presets
            ],
        }
        for item in BUILTIN_PROVIDER_REGISTRY.values()
    )


# 业务意图：从持久化供应商对象读取 builtin_provider_code 并解析 descriptor。
def descriptor_for_provider(provider: Any) -> BuiltinProviderDescriptor | None:
    """从持久化供应商对象读取 builtin_provider_code 并解析 descriptor。

    对缺少该属性或属性值为 None 的对象，解析结果为 None，交由调用方按自定义
    供应商处理。
    """

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return builtin_provider(getattr(provider, "builtin_provider_code", None))


# 业务意图：解析一项能力，同时保留自定义供应商的默认能力策略。
def provider_supports(
    provider: Any,
    capability: ProviderCapability,
    *,
    custom_default: bool = True,
) -> bool:
    """解析一项能力，同时保留自定义供应商的默认能力策略。

    内置供应商必须遵守 descriptor 的明确声明；无法解析 descriptor 的自定义供应商
    则直接使用 custom_default，不在本模块推断额外能力。
    """

    # 调用 descriptor_for_provider 获取 descriptor，供后续业务分支继续处理。
    descriptor = descriptor_for_provider(provider)
    # 已知内置供应商按注册表判断；未知供应商没有声明时沿用调用方给出的默认值。
    return custom_default if descriptor is None else descriptor.supports(capability)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "BUILTIN_PROVIDER_REGISTRY",
    "BuiltinProviderDescriptor",
    "ProviderAuthentication",
    "ProviderCapability",
    "ProviderModelDiscovery",
    "ProviderUsageEvidenceExtractor",
    "SubscriptionProductPreset",
    "builtin_provider",
    "descriptor_for_provider",
    "provider_supports",
    "public_builtin_providers",
]
