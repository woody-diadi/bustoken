"""检测只判断风险；脱敏由独立的前置规则负责。"""

# 模块说明：实现 content_safety_actions 的职责、边界和可观察行为。

# 装配 Any 依赖，使 content_safety_actions 使用标准接口完成其职责
from typing import Any


# 准备 CONTENT_ACTIONS，作为当前流程的中间状态或输出数据。
CONTENT_ACTIONS = ("allow", "block", "mask", "warn", "log")
# 准备 DETECTION_ACTIONS，作为当前流程的中间状态或输出数据。
DETECTION_ACTIONS = ("allow", "block", "warn", "log")
# 准备 RULE_ACTIONS，作为当前流程的中间状态或输出数据。
RULE_ACTIONS = (*DETECTION_ACTIONS, "inherit")
# 准备 _ACTION_PRIORITY，作为当前流程的中间状态或输出数据。
_ACTION_PRIORITY = {"allow": 0, "mask": 1, "log": 2, "warn": 3, "block": 4}


# 业务意图：保留较强的最终处置；mask 仅兜底表达已完成的前置脱敏，不触发检测改写。
def merge_content_action(current: str, incoming: str) -> str:
    """保留较强的最终处置；mask 仅兜底表达已完成的前置脱敏，不触发检测改写。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return max((current, incoming), key=_ACTION_PRIORITY.__getitem__)


# 业务意图：只为明确继承的规则解析默认动作，拒绝检测阶段的内容改写。
def resolve_rule_action(rule: Any, policy: Any, source: str) -> str:
    """只为明确继承的规则解析默认动作，拒绝检测阶段的内容改写。"""
    # 调用 getattr 获取 configured，供后续业务分支继续处理。
    configured = getattr(rule, "action", None)
    # 根据 configured not in RULE_ACTIONS 选择对应业务分支。
    if configured not in RULE_ACTIONS:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("CONTENT_RULE_ACTION_INVALID")
    # 准备 action，作为当前流程的中间状态或输出数据。
    action = configured
    # 根据 configured == 'inherit' 选择对应业务分支。
    if configured == "inherit":
        # 调用 getattr 获取 action，供后续业务分支继续处理。
        action = getattr(policy, "default_action", None)
        # 根据 action not in DETECTION_ACTIONS 选择对应业务分支。
        if action not in DETECTION_ACTIONS:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("CONTENT_DEFAULT_ACTION_INVALID")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return str(action)
