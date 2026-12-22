"""Explicit provider capabilities, never forwarding arbitrary client identity or credentials."""

# 装配 Mapping 依赖，使 protocol_headers 使用标准接口完成其职责
from collections.abc import Mapping

# 装配 re 依赖，使 protocol_headers 使用标准接口完成其职责
import re

# 装配 Any 依赖，使 protocol_headers 使用标准接口完成其职责
from typing import Any


# 经 re.compile 取得 _TOKEN，供 protocol_headers 后续步骤使用
_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.=-]{0,127}\Z")
# 为 protocol_headers 固定 _NAMES 的成员与顺序，后续处理以此集合为边界
_NAMES = {"anthropic-beta": "anthropic_beta", "openai-beta": "openai_beta"}


# 定义函数 validate_protocol_headers，接收 value
def validate_protocol_headers(value: Any) -> dict[str, Any]:
    # 根据 value 识别可提前完成的路径，避免继续执行后续步骤
    if value is None:
        # 将 此分支约定的值 交还调用方，作为 validate_protocol_headers 的处理结果
        return {}
    # 用 isinstance、value、dict、set 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(value, dict) or set(value) - {"anthropic_beta", "openai_beta", "session", "conversation"}:
        # 终止 validate_protocol_headers 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("invalid_protocol_headers_config")
    # 为 validate_protocol_headers 固定 result 的成员与顺序，后续处理以此集合为边界
    result: dict[str, Any] = {}
    # 逐轮处理 此处限定的输入，使 validate_protocol_headers 按声明的范围推进
    for key in ("anthropic_beta", "openai_beta"):
        # 经 value.get 取得 values，供 validate_protocol_headers 后续步骤使用
        values = value.get(key, [])
        # 用 any、isinstance、values、list、len 守住此处前置约束，不满足合法路径时立即拒绝继续
        if (
            not isinstance(values, list)
            or len(values) > 16
            or any(not isinstance(v, str) or not _TOKEN.fullmatch(v) for v in values)
        ):
            # 终止 validate_protocol_headers 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("invalid_protocol_headers_config")
        # 经 sorted 取得 result[key]，供 validate_protocol_headers 后续步骤使用
        result[key] = sorted(set(values))
    # 逐轮处理 此处限定的输入，使 validate_protocol_headers 按声明的范围推进
    for key in ("session", "conversation"):
        # 经 value.get 取得 flag，供 validate_protocol_headers 后续步骤使用
        flag = value.get(key, False)
        # 用 isinstance、flag、bool 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not isinstance(flag, bool):
            # 终止 validate_protocol_headers 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("invalid_protocol_headers_config")
        # 保存 result[key] 的阶段状态，供 validate_protocol_headers 后续判断与输出复用
        result[key] = flag
    # 将 result 交还调用方，作为 validate_protocol_headers 的处理结果
    return result


# 定义函数 requested_headers，接收 headers
def requested_headers(headers: Mapping[str, str]) -> dict[str, str]:
    # 为 requested_headers 固定 result 的成员与顺序，后续处理以此集合为边界
    result = {}
    # 逐轮处理 _NAMES，使 requested_headers 按声明的范围推进
    for name in _NAMES:
        # 经 headers.get 取得 value，供 requested_headers 后续步骤使用
        value = headers.get(name)
        # 依据 value 区分处理路径，保证 requested_headers 只执行适用分支
        if value is None:
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 用 isinstance、value、str 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not isinstance(value, str):
            # 终止 requested_headers 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("invalid_protocol_header")
        # 按此处筛选与映射规则准备 tokens，限定后续处理的数据范围
        tokens = [part.strip() for part in value.split(",")]
        # 用 any、len、value、tokens、token 守住此处前置约束，不满足合法路径时立即拒绝继续
        if len(value) > 2048 or len(tokens) > 16 or any(not _TOKEN.fullmatch(token) for token in tokens):
            # 终止 requested_headers 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("invalid_protocol_header")
        # 经 Constant.join 取得 result[name]，供 requested_headers 后续步骤使用
        result[name] = ",".join(sorted(set(tokens)))
    # 将 result 交还调用方，作为 requested_headers 的处理结果
    return result


# 定义函数 outbound_protocol_headers，接收 config, requested, protocol, session_digest
def outbound_protocol_headers(config: Any, requested: Any, *, protocol: str, session_digest: Any) -> dict[str, str]:
    # 经 validate_protocol_headers 取得 allowed，供 outbound_protocol_headers 后续步骤使用
    allowed = validate_protocol_headers(config)
    # 保存 requested 的阶段状态，供 outbound_protocol_headers 后续判断与输出复用
    requested = requested if isinstance(requested, Mapping) else {}
    # 为 outbound_protocol_headers 固定 result 的成员与顺序，后续处理以此集合为边界
    result = {}
    # 保存 name 的阶段状态，供 outbound_protocol_headers 后续判断与输出复用
    name = "anthropic-beta" if protocol == "anthropic_messages" else "openai-beta"
    # 经 requested.get 取得 value，供 outbound_protocol_headers 后续步骤使用
    value = requested.get(name)
    # 依据 value 区分处理路径，保证 outbound_protocol_headers 只执行适用分支
    if value:
        # 经 requested_headers 取得 parsed，供 outbound_protocol_headers 后续步骤使用
        parsed = requested_headers({name: value})
        # 用 set、parsed[索引].split、allowed.get、_NAMES、name 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not set(parsed[name].split(",")) <= set(allowed.get(_NAMES[name], [])):
            # 终止 outbound_protocol_headers 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("protocol_header_not_allowed")
        # 通过 result.update 维护 outbound_protocol_headers 的阶段集合，使后续成员处理基于最新状态
        result.update(parsed)
    # 依据 isinstance、session_digest、str、re.fullmatch 区分处理路径，保证 outbound_protocol_headers 只执行适用分支
    if isinstance(session_digest, str) and re.fullmatch(r"[0-9a-f]{64}", session_digest):
        # 逐轮处理 此处限定的输入，使 outbound_protocol_headers 按声明的范围推进
        for key, header in (("session", "session_id"), ("conversation", "conversation_id")):
            # 依据 allowed.get、key 区分处理路径，保证 outbound_protocol_headers 只执行适用分支
            if allowed.get(key):
                # 保存 result[header] 的阶段状态，供 outbound_protocol_headers 后续判断与输出复用
                result[header] = "bustoken-" + session_digest
    # 将 result 交还调用方，作为 outbound_protocol_headers 的处理结果
    return result


def frozen_protocol_headers(snapshot: Any) -> dict[str, str]:
    """Defend restored JSON against header injection and newly introduced arbitrary names."""
    # 保存 values 的阶段状态，供 frozen_protocol_headers 后续判断与输出复用
    values = snapshot.get("protocol_headers", {}) if isinstance(snapshot, Mapping) else {}
    # 用 isinstance、values、Mapping、set、_NAMES 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(values, Mapping) or set(values) - {*_NAMES, "session_id", "conversation_id"}:
        # 终止 frozen_protocol_headers 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("invalid_frozen_protocol_headers")
    # 经 requested_headers 取得 beta，供 frozen_protocol_headers 后续步骤使用
    beta = requested_headers({key: value for key, value in values.items() if key in _NAMES})
    # 逐轮处理 此处限定的输入，使 frozen_protocol_headers 按声明的范围推进
    for key in ("session_id", "conversation_id"):
        # 依据 key、values 区分处理路径，保证 frozen_protocol_headers 只执行适用分支
        if key in values:
            # 保存 value 的阶段状态，供 frozen_protocol_headers 后续判断与输出复用
            value = values[key]
            # 用 isinstance、value、str、re.fullmatch 守住此处前置约束，不满足合法路径时立即拒绝继续
            if not isinstance(value, str) or re.fullmatch(r"bustoken-[0-9a-f]{64}", value) is None:
                # 终止 frozen_protocol_headers 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("invalid_frozen_protocol_headers")
            # 保存 beta[key] 的阶段状态，供 frozen_protocol_headers 后续判断与输出复用
            beta[key] = value
    # 将 beta 交还调用方，作为 frozen_protocol_headers 的处理结果
    return beta
