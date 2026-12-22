"""供实时路由和仿真共用的确定性策略评估逻辑。"""

# 模块说明：实现 routing_service 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Iterable, Mapping 依赖，使 routing_service 使用标准接口完成其职责
from collections.abc import Iterable, Mapping

# 装配 dataclass 依赖，使 routing_service 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 hashlib 依赖，使 routing_service 使用标准接口完成其职责
import hashlib

# 装配 Protocol 依赖，使 routing_service 使用标准接口完成其职责
from typing import Protocol


# 业务意图：定义类型 RoutingPolicyLike 相关的领域状态、数据契约或服务边界。
class RoutingPolicyLike(Protocol):
    """定义类型 RoutingPolicyLike 相关的领域状态、数据契约或服务边界。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int | None
    # 准备 code，作为当前流程的中间状态或输出数据。
    code: str
    # 准备 revision，作为当前流程的中间状态或输出数据。
    revision: int
    # 准备 priority，作为当前流程的中间状态或输出数据。
    priority: int
    # 准备 condition_type，作为当前流程的中间状态或输出数据。
    condition_type: str
    # 准备 condition_config，作为当前流程的中间状态或输出数据。
    condition_config: Mapping[str, object]
    # 准备 target_pool_id，作为当前流程的中间状态或输出数据。
    target_pool_id: int
    # 准备 target_provider_id，作为当前流程的中间状态或输出数据。
    target_provider_id: int
    # 准备 traffic_percent，作为当前流程的中间状态或输出数据。
    traffic_percent: int


# 业务意图：一项策略决策及按评估顺序记录的可解释排除原因。
@dataclass(frozen=True)
class PolicyEvaluation:
    """一项策略决策及按评估顺序记录的可解释排除原因。"""

    # 准备 matched，作为当前流程的中间状态或输出数据。
    matched: RoutingPolicyLike | None
    # 准备 excluded，作为当前流程的中间状态或输出数据。
    excluded: tuple[dict[str, object], ...]


# 业务意图：生成路由策略的确定性排序键：优先级高者先行，再按文档化规则稳定打破平局。
def policy_sort_key(policy: RoutingPolicyLike) -> tuple[object, ...]:
    """生成路由策略的确定性排序键：优先级高者先行，再按文档化规则稳定打破平局。"""

    # 负号让更高 priority/revision 排在前面；code 升序和 id 升序保证同值时结果可复现。
    return (
        -int(policy.priority),
        str(policy.code),
        -int(policy.revision),
        int(policy.id or 0),
    )


# 业务意图：只计算已批准的结构化条件，并返回是否命中及未命中原因。
def policy_matches(
    policy: RoutingPolicyLike,
    *,
    model: str,
    access_key_id: int | None,
) -> tuple[bool, str | None]:
    """只计算已批准的结构化条件，并返回是否命中及未命中原因。"""

    # 非字典配置不能解释为条件参数，按空配置处理，后续分支会给出未命中原因。
    config = policy.condition_config if isinstance(policy.condition_config, Mapping) else {}
    # default 不依赖请求字段，任何请求都命中该条件。
    if policy.condition_type == "default":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return True, None
    # model 条件只读取显式配置的调用别名列表。
    if policy.condition_type == "model":
        # 调用 get 获取 configured，供后续业务分支继续处理。
        configured = config.get("models")
        # 准备 models，作为当前流程的中间状态或输出数据。
        models = {str(item) for item in configured} if isinstance(configured, (list, tuple, set, frozenset)) else set()
        # 返回精确命中结果；不命中时交给调用方记录可解释的排除原因。
        return (model in models, None if model in models else "model_not_matched")
    # access_key 条件仅接受正整数 ID，忽略非法项后按当前请求 key 精确判断。
    if policy.condition_type == "access_key":
        # 调用 get 获取 configured，供后续业务分支继续处理。
        configured = config.get("access_key_ids")
        # 准备 allowed，作为当前流程的中间状态或输出数据。
        allowed = (
            {int(item) for item in configured if isinstance(item, int) and not isinstance(item, bool) and item > 0}
            if isinstance(configured, (list, tuple, set, frozenset))
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else set()
        )
        # 没有请求 key 或 key 不在白名单中时结束为未命中。
        matched = access_key_id is not None and access_key_id in allowed
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return matched, None if matched else "access_key_not_matched"
    # 未登记的条件类型不执行动态表达式，直接返回不支持原因。
    return False, "condition_type_not_supported"


# 业务意图：按确定性顺序选择策略，并记录此前每条策略被排除的原因。
def evaluate_policies(
    policies: Iterable[RoutingPolicyLike],
    *,
    model: str,
    access_key_id: int | None,
    entropy_key: str,
) -> PolicyEvaluation:
    """按确定性顺序选择策略，并记录此前每条策略被排除的原因。"""

    # 准备 excluded，作为当前流程的中间状态或输出数据。
    excluded: list[dict[str, object]] = []
    # 按稳定排序逐条评估；首个条件命中且流量抽样通过的策略立即成为结果。
    for policy in sorted(policies, key=policy_sort_key):
        # 调用 policy_matches 获取 (matched, reason)，供后续业务分支继续处理。
        matched, reason = policy_matches(
            policy,
            model=model,
            access_key_id=access_key_id,
        )
        # 条件不匹配时记录原因并继续看下一条候选策略。
        if not matched:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            excluded.append({"policy_id": policy.id, "code": policy.code, "reason": reason})
            # 根据当前条件调整循环控制流。
            continue
        # 使用请求特征和策略版本生成稳定抽样值，确保同一请求在重复评估时结果一致。
        sample = (
            int.from_bytes(
                hashlib.sha256(f"{entropy_key}:{model}:{policy.code}:{policy.revision}".encode()).digest()[:4],
                "big",
            )
            % 100
        )
        # sample 达到流量百分比阈值时，该策略被旁路，继续尝试后续策略。
        if sample >= int(policy.traffic_percent):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            excluded.append(
                {
                    "policy_id": policy.id,
                    "code": policy.code,
                    "reason": "traffic_sample_excluded",
                    "sample": sample,
                }
            )
            # 根据当前条件调整循环控制流。
            continue
        # 当前策略既满足条件又通过流量抽样，结束扫描并返回命中与已记录排除项。
        return PolicyEvaluation(matched=policy, excluded=tuple(excluded))
    # 所有候选都未命中或被流量抽样排除，返回无命中结果及完整排除说明。
    return PolicyEvaluation(matched=None, excluded=tuple(excluded))
