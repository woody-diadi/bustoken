"""HTTP contracts for enterprise alert template and policy control.

企业告警模板与策略的 HTTP 契约。
"""

# 模块说明：实现 schemas 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Any, Literal 依赖，使 schemas 使用标准接口完成其职责
from typing import Any, Literal

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, Field, field_validator


# 业务意图：一条收件人绑定：站内信或邮件，对应一组用户。
class RecipientBindingInput(BaseModel):
    """一条收件人绑定：站内信或邮件，对应一组用户。"""

    # 准备 channel_type，作为当前流程的中间状态或输出数据。
    channel_type: Literal["in_app", "email"]
    # 调用 Field 获取 user_ids，供后续业务分支继续处理。
    user_ids: list[int] = Field(default_factory=list, max_length=500)
    # 调用 Field 获取 notification_channel_id，供后续业务分支继续处理。
    notification_channel_id: int | None = Field(default=None, gt=0)

    # 业务意图：拒绝 bool/非正数，并按首次出现顺序去重。
    @field_validator("user_ids")
    @classmethod
    def unique_positive_user_ids(cls, values: list[int]) -> list[int]:
        """拒绝 bool/非正数，并按首次出现顺序去重。"""
        # 根据 any((isinstance(value, bool) or value <= 0 for value in values)) 选择对应业务分支。
        if any(isinstance(value, bool) or value <= 0 for value in values):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("recipient user ids must be positive")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return list(dict.fromkeys(values))


# 业务意图：创建企业告警策略的请求体。
class EnterpriseAlertPolicyCreate(BaseModel):
    """创建企业告警策略的请求体。

    cooldown_seconds 默认 86400（24 小时），上限 31536000（365 天），用作 reminder 去抖窗口。enabled 默认 False，创建后需显式启用。recipients 最多 2 条，对应内置场景支持的 in_app + email。
    """

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 scenario_code，供后续业务分支继续处理。
    scenario_code: str = Field(min_length=1, max_length=64)
    # 调用 Field 获取 name，供后续业务分支继续处理。
    name: str | None = Field(default=None, max_length=128)
    # 准备 severity，作为当前流程的中间状态或输出数据。
    severity: Literal["info", "warning", "critical"] | None = None
    # 准备 settings，作为当前流程的中间状态或输出数据。
    settings: dict[str, Any] | None = None
    # 默认冷却 24 小时；上限 365 天，用作 reminder 去抖窗口。
    cooldown_seconds: int = Field(default=86400, ge=0, le=31_536_000)
    # 准备 notify_on_recovery，作为当前流程的中间状态或输出数据。
    notify_on_recovery: bool = True
    # 准备 enabled，作为当前流程的中间状态或输出数据。
    enabled: bool = False
    # 调用 Field 获取 recipients，供后续业务分支继续处理。
    recipients: list[RecipientBindingInput] = Field(default_factory=list, max_length=2)


# 业务意图：更新企业告警策略；None 字段表示保持原值。
class EnterpriseAlertPolicyUpdate(BaseModel):
    """更新企业告警策略；None 字段表示保持原值。"""

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 name，供后续业务分支继续处理。
    name: str | None = Field(default=None, min_length=1, max_length=128)
    # 准备 severity，作为当前流程的中间状态或输出数据。
    severity: Literal["info", "warning", "critical"] | None = None
    # 准备 settings，作为当前流程的中间状态或输出数据。
    settings: dict[str, Any] | None = None
    # 调用 Field 获取 cooldown_seconds，供后续业务分支继续处理。
    cooldown_seconds: int | None = Field(default=None, ge=0, le=31_536_000)
    # 准备 notify_on_recovery，作为当前流程的中间状态或输出数据。
    notify_on_recovery: bool | None = None
    # 准备 enabled，作为当前流程的中间状态或输出数据。
    enabled: bool | None = None
    # 调用 Field 获取 recipients，供后续业务分支继续处理。
    recipients: list[RecipientBindingInput] | None = Field(default=None, max_length=2)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "EnterpriseAlertPolicyCreate",
    "EnterpriseAlertPolicyUpdate",
    "RecipientBindingInput",
]
