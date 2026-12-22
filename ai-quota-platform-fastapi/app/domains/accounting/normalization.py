"""
Provider protocol usage extraction and mutually-exclusive normalization.

上游协议用量提取与互斥维度归一化。

负责 OpenAI Chat / Responses / Anthropic Messages 的 usage 字段映射，
并按协议语义消除 cache、reasoning 的双重计数。
"""

# 模块说明：实现 normalization 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Mapping 依赖，使 normalization 使用标准接口完成其职责
from collections.abc import Mapping

# 装配 Decimal 依赖，使 normalization 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any 依赖，使 normalization 使用标准接口完成其职责
from typing import Any

# 复用共享边界 app.core.cache_semantics，避免在本模块复制其规则
from app.core.cache_semantics import (
    normalize_input_tokens,
    normalize_output_tokens,
    semantics_for_protocol,
)

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import (
    USAGE_NORMALIZATION_VERSION,
    NormalizedQuantitySnapshot,
    RawUsageSnapshot,
    UsageNormalizationResult,
)


# 准备 RAW_PARSE_VERSION，作为当前流程的中间状态或输出数据。
RAW_PARSE_VERSION = "raw-usage-v1"
# 调用 frozenset 获取 SUPPORTED_PROTOCOLS，供后续业务分支继续处理。
SUPPORTED_PROTOCOLS = frozenset({"openai_chat", "openai_responses", "anthropic_messages"})


# 业务意图：将任意值安全转为 Mapping；非 Mapping 返回空字典。
def _mapping(value: object) -> Mapping[str, Any]:
    """
    将任意值安全转为 Mapping；非 Mapping 返回空字典。

    解析上游响应时，缺失字段、``null`` 和错误类型都必须按“没有可读对象”
    处理，由调用方决定该缺失是否构成证据不足。

    Args:
        value: 待检查的任意值。

    Returns:
        原 Mapping，或用于安全读取的空字典。
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value if isinstance(value, Mapping) else {}


# 业务意图：解析非负整型计数字段.
def _count(value: object, field_name: str) -> int:
    """
    解析非负整型计数字段.

    Args:
        value: 原始字段值。
        field_name: 字段名，用于错误信息。

    Returns:
        非负整数。

    Raises:
        ValueError: 非法类型、负数或非整数字符串。
    """
    # 缺失的可选计数字段统一按零处理，避免把 None 传入 Decimal/int。
    if value is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return 0
    # bool 是 int 的子类，但在协议中不是合法的数量值；float 也禁止隐式取整。
    if isinstance(value, (bool, float)):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be a non-negative integer")
    # 已经是整数时保留原值，避免字符串格式校验影响正常的 int 输入。
    if isinstance(value, int):
        # 准备 result，作为当前流程的中间状态或输出数据。
        result = value
    # 根据 isinstance(value, str) 选择对应业务分支。
    elif isinstance(value, str):
        # 字符串必须能完整转换为整数，后续还会校验其规范化格式。
        try:
            # 调用 int 获取 result，供后续业务分支继续处理。
            result = int(value)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except ValueError:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError(f"{field_name} must be a non-negative integer") from None
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be a non-negative integer")
    # 负数和带小数/多余格式的字符串都不能作为计数证据。
    if result < 0 or result > 2**63 - 1 or (str(result) != str(value).strip() and not isinstance(value, int)):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be a non-negative integer")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result


# 业务意图：解析可选 HTTP 状态码（100-599）.
def _optional_status(value: object) -> int | None:
    """
    解析可选 HTTP 状态码（100-599）.

    Args:
        value: 原始状态码；None 表示缺失。

    Returns:
        状态码整数或 None。

    Raises:
        ValueError: 超出合法 HTTP 状态范围。
    """
    # 未提供状态码时保留 None，只有实际值才进入整数和范围校验。
    if value is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 调用 _count 获取 status，供后续业务分支继续处理。
    status = _count(value, "response_status")
    # HTTP 状态码的合法区间是闭区间 [100, 599]。
    if not 100 <= status <= 599:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("response_status must be between 100 and 599")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return status


# 业务意图：按协议从响应体提取 usage 对象.
def _usage_payload(payload: Mapping[str, Any], protocol: str) -> Mapping[str, Any]:
    """
    按协议从响应体提取 usage 对象.

    OpenAI Responses 回落到 response.usage；Anthropic 回落到 message.usage。

    Args:
        payload: 上游响应/事件载荷。
        protocol: 协议标识（openai_chat / openai_responses / anthropic_messages）。

    Returns:
        usage 字典。

    Raises:
        ValueError: 找不到 usage 证据。
    """
    # 优先读取标准顶层 usage；不同 SDK 的包装层可能把它放进 response/message。
    usage = _mapping(payload.get("usage"))
    # Responses 协议 usage 可能嵌套在 response 对象内。
    if protocol == "openai_responses" and not usage:
        # 调用 _mapping 获取 usage，供后续业务分支继续处理。
        usage = _mapping(_mapping(payload.get("response")).get("usage"))
    # Anthropic Messages 协议的最终 usage 可能嵌套在 message 对象内。
    if protocol == "anthropic_messages" and not usage:
        # 调用 _mapping 获取 usage，供后续业务分支继续处理。
        usage = _mapping(_mapping(payload.get("message")).get("usage"))
    # 没有 usage 证据时不能猜测消耗量，交由上层按失败/重试策略处理。
    if not usage:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("provider usage evidence is missing")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return usage


# 业务意图：从上游协议载荷提取原始用量快照.
def partial_counters(payload: Any, protocol: str) -> dict[str, Any] | None:
    """Keep numeric evidence for reconciliation without retaining provider text or credentials."""
    if not isinstance(payload, Mapping):
        return None
    try:
        usage = _usage_payload(payload, protocol)
    except ValueError:
        return None
    fields = {
        "input_tokens",
        "output_tokens",
        "prompt_tokens",
        "completion_tokens",
        "total_tokens",
        "cached_tokens",
        "reasoning_tokens",
        "thinking_tokens",
        "cache_read_input_tokens",
        "cache_creation_input_tokens",
        "prompt_cache_hit_tokens",
        "prompt_cache_miss_tokens",
        "request_count",
        "image_count",
        "audio_seconds",
        "cache_creation_tokens",
    }

    def counts(raw: Mapping[str, Any]) -> dict[str, int]:
        return {name: raw[name] for name in fields if type(raw.get(name)) is int and abs(raw[name]) < 2**63}

    result: dict[str, Any] = counts(usage)
    for key in ("prompt_tokens_details", "input_tokens_details", "completion_tokens_details", "output_tokens_details"):
        if isinstance(usage.get(key), Mapping):
            result[key] = counts(usage[key])
    return result or None


def extract_raw_usage(
    payload: Mapping[str, Any],
    protocol: str,
    *,
    evidence_version: str = "1",
    response_status: int | None = None,
) -> RawUsageSnapshot:
    """
    从上游协议载荷提取原始用量快照.

    协议字段映射差异：
    - Anthropic: input_tokens/output_tokens，缓存字段为 cache_*_input_tokens
    - OpenAI Chat/Responses: prompt_tokens/completion_tokens（兼容 input/output_tokens），
      缓存与 reasoning 分别在 prompt_tokens_details / completion_tokens_details

    Args:
        payload: 上游完整或局部 JSON 载荷。
        protocol: 客户端协议类型。
        evidence_version: 证据版本号，用于幂等与审计。
        response_status: 可选 HTTP 状态码。

    Returns:
        RawUsageSnapshot 原始用量快照。

    Raises:
        ValueError: 不支持的协议或字段非法。
    """
    # 协议白名单是字段映射的前置条件，防止未知协议误用 OpenAI 规则。
    if protocol not in SUPPORTED_PROTOCOLS:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"unsupported usage protocol: {protocol}")
    # 调用 _usage_payload 获取 usage，供后续业务分支继续处理。
    usage = _usage_payload(payload, protocol)
    # PAYG uses disjoint input/output quantities. A total cannot establish their prices.
    names = (
        (("input_tokens",), ("output_tokens",))
        if protocol == "anthropic_messages"
        else (
            ("prompt_tokens", "input_tokens"),
            ("completion_tokens", "output_tokens"),
        )
    )
    for aliases in names:
        counts = {_count(usage[key], key) for key in aliases if usage.get(key) is not None}
        if len(counts) != 1 or any(key in usage and usage[key] is None for key in aliases):
            raise ValueError("provider usage dimensions are missing or contradictory")
    for key in ("prompt_tokens_details", "input_tokens_details", "completion_tokens_details", "output_tokens_details"):
        if usage.get(key) is not None and not isinstance(usage[key], Mapping):
            raise ValueError("invalid token details")
    if (
        "prompt_tokens_details" in usage
        and "input_tokens_details" in usage
        and usage["prompt_tokens_details"] != usage["input_tokens_details"]
    ):
        raise ValueError("conflicting input token details")
    if (
        "completion_tokens_details" in usage
        and "output_tokens_details" in usage
        and usage["completion_tokens_details"] != usage["output_tokens_details"]
    ):
        raise ValueError("conflicting output token details")
    # 调用 semantics_for_protocol 获取 semantics，供后续业务分支继续处理。
    semantics = semantics_for_protocol(protocol)

    # Anthropic Messages：顶层 usage 字段命名与 OpenAI 不同。
    if protocol == "anthropic_messages":
        # Anthropic 的缓存、思考量是独立字段，先保留原始维度供语义层处理。
        input_tokens = _count(usage.get("input_tokens"), "input_tokens")
        # 调用 _count 获取 output_tokens，供后续业务分支继续处理。
        output_tokens = _count(usage.get("output_tokens"), "output_tokens")
        # 调用 _count 获取 cache_read_tokens，供后续业务分支继续处理。
        cache_read_tokens = _count(usage.get("cache_read_input_tokens"), "cache_read_input_tokens")
        # 调用 _count 获取 cache_creation_tokens，供后续业务分支继续处理。
        cache_creation_tokens = _count(
            usage.get("cache_creation_input_tokens"),
            "cache_creation_input_tokens",
        )
        # 调用 _count 获取 reasoning_tokens，供后续业务分支继续处理。
        reasoning_tokens = _count(
            usage.get("reasoning_tokens", usage.get("thinking_tokens")),
            "reasoning_tokens",
        )
        # 调用 get 获取 raw_total，供后续业务分支继续处理。
        raw_total = usage.get("total_tokens")
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # OpenAI Chat / Responses：兼容 prompt_* 与 input_* 两套命名。
        input_tokens = _count(
            usage.get("prompt_tokens", usage.get("input_tokens")),
            "input_tokens",
        )
        # 调用 _count 获取 output_tokens，供后续业务分支继续处理。
        output_tokens = _count(
            usage.get("completion_tokens", usage.get("output_tokens")),
            "output_tokens",
        )
        # 调用 _mapping 获取 input_details，供后续业务分支继续处理。
        input_details = _mapping(usage.get("prompt_tokens_details", usage.get("input_tokens_details")))
        # 调用 _mapping 获取 output_details，供后续业务分支继续处理。
        output_details = _mapping(usage.get("completion_tokens_details", usage.get("output_tokens_details")))
        # 调用 _count 获取 cache_read_tokens，供后续业务分支继续处理。
        cache_value = input_details.get("cached_tokens", usage.get("prompt_cache_hit_tokens"))
        if (
            "reasoning_tokens" in output_details
            and "reasoning_tokens" in usage
            and (
                _count(output_details["reasoning_tokens"], "reasoning_tokens")
                != _count(usage["reasoning_tokens"], "reasoning_tokens")
            )
        ):
            raise ValueError("conflicting reasoning token counts")
        # 依据 input_details、usage 区分处理路径，保证 extract_raw_usage 只执行适用分支
        if (
            "cached_tokens" not in input_details
            and "prompt_cache_hit_tokens" not in usage
            and "prompt_cache_miss_tokens" in usage
        ):
            # 保存 cache_value 的阶段状态，供 extract_raw_usage 后续判断与输出复用
            cache_value = input_tokens - _count(usage["prompt_cache_miss_tokens"], "prompt_cache_miss_tokens")
        # 经 _count 取得 cache_read_tokens，供 extract_raw_usage 后续步骤使用
        cache_read_tokens = _count(cache_value, "cached_tokens")
        # DeepSeek reports cache hits/misses beside prompt_tokens, whose total includes both.
        # Conflicting redundant counters are invalid evidence, never a reason to bill cache twice.
        if "prompt_cache_hit_tokens" in usage:
            # 经 _count 取得 hit_tokens，供 extract_raw_usage 后续步骤使用
            hit_tokens = _count(usage["prompt_cache_hit_tokens"], "prompt_cache_hit_tokens")
            # 用 hit_tokens、cache_read_tokens 守住此处前置约束，不满足合法路径时立即拒绝继续
            if hit_tokens != cache_read_tokens:
                # 终止 extract_raw_usage 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("conflicting cache hit quantities")
        # 依据 usage 区分处理路径，保证 extract_raw_usage 只执行适用分支
        if "prompt_cache_miss_tokens" in usage:
            # 经 _count 取得 miss_tokens，供 extract_raw_usage 后续步骤使用
            miss_tokens = _count(usage["prompt_cache_miss_tokens"], "prompt_cache_miss_tokens")
            # 用 input_tokens、miss_tokens、cache_read_tokens 守住此处前置约束，不满足合法路径时立即拒绝继续
            if miss_tokens + cache_read_tokens != input_tokens:
                # 终止 extract_raw_usage 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("cache hit and miss quantities do not match input")
        # 调用 _count 获取 cache_creation_tokens，供后续业务分支继续处理。
        cache_creation_tokens = _count(
            input_details.get("cache_creation_tokens"),
            "cache_creation_tokens",
        )
        # 调用 _count 获取 reasoning_tokens，供后续业务分支继续处理。
        reasoning_tokens = _count(
            output_details.get("reasoning_tokens", usage.get("reasoning_tokens")),
            "reasoning_tokens",
        )
        # 调用 get 获取 raw_total，供后续业务分支继续处理。
        raw_total = usage.get("total_tokens")

    # Responses 的 id/model 可能在外层 response 中，回填后便于审计和幂等关联。
    if raw_total is not None:
        expected = input_tokens + output_tokens
        if not semantics.input_includes_cache_read:
            expected += cache_read_tokens
        if not semantics.input_includes_cache_creation:
            expected += cache_creation_tokens
        if _count(raw_total, "total_tokens") != expected:
            raise ValueError("reported total does not match token dimensions")
    upstream_request_id = payload.get("id")
    # 根据 upstream_request_id is None and protocol == 'openai_responses' 选择对应业务分支。
    if upstream_request_id is None and protocol == "openai_responses":
        # 调用 get 获取 upstream_request_id，供后续业务分支继续处理。
        upstream_request_id = _mapping(payload.get("response")).get("id")
    # 调用 get 获取 upstream_model，供后续业务分支继续处理。
    upstream_model = payload.get("model")
    # 根据 upstream_model is None and protocol == 'openai_responses' 选择对应业务分支。
    if upstream_model is None and protocol == "openai_responses":
        # 调用 get 获取 upstream_model，供后续业务分支继续处理。
        upstream_model = _mapping(payload.get("response")).get("model")

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return RawUsageSnapshot(
        protocol=protocol,
        raw_input_tokens=input_tokens,
        raw_output_tokens=output_tokens,
        raw_cache_read_tokens=cache_read_tokens,
        raw_cache_creation_tokens=cache_creation_tokens,
        raw_reasoning_tokens=reasoning_tokens,
        raw_total_tokens=(_count(raw_total, "total_tokens") if raw_total is not None else None),
        parse_version=RAW_PARSE_VERSION,
        evidence_version=evidence_version,
        upstream_request_id=(str(upstream_request_id) if upstream_request_id is not None else None),
        upstream_reported_model=(str(upstream_model) if upstream_model is not None else None),
        response_status=_optional_status(response_status),
        provider_usage=dict(usage),
        semantics={
            "input_includes_cache_read": semantics.input_includes_cache_read,
            "input_includes_cache_creation": semantics.input_includes_cache_creation,
            "output_includes_reasoning": semantics.output_includes_reasoning,
        },
    )


# 业务意图：将原始用量归一为互斥计费维度.
def normalize_raw_usage(
    raw_usage: RawUsageSnapshot,
    *,
    normalization_version: str = USAGE_NORMALIZATION_VERSION,
) -> UsageNormalizationResult:
    """
    将原始用量归一为互斥计费维度.

    依据协议语义（input 是否含 cache、output 是否含 reasoning）调用
    normalize_input_tokens / normalize_output_tokens，并附带 image/audio 附加量。

    Args:
        raw_usage: 原始用量快照。
        normalization_version: 归一化合约版本，须与当前 USAGE_NORMALIZATION_VERSION 一致。

    Returns:
        UsageNormalizationResult。

    Raises:
        ValueError: 不支持的归一化版本或附加量非法。
    """
    # 持久化结果必须绑定当前合约版本，避免新旧语义混算。
    if normalization_version != USAGE_NORMALIZATION_VERSION:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"unsupported usage normalization version: {normalization_version}")
    # 调用 semantics_for_protocol 获取 semantics，供后续业务分支继续处理。
    semantics = semantics_for_protocol(raw_usage.protocol)
    # 根据协议是否已包含缓存量，消除 input/cache 的重复计数。
    normalized_input = normalize_input_tokens(
        raw_usage.raw_input_tokens,
        raw_usage.raw_cache_read_tokens,
        raw_usage.raw_cache_creation_tokens,
        semantics=semantics,
    )
    # 调用 normalize_output_tokens 获取 normalized_output，供后续业务分支继续处理。
    normalized_output = normalize_output_tokens(
        raw_usage.raw_output_tokens,
        raw_usage.raw_reasoning_tokens,
        semantics=semantics,
    )
    # 准备 provider_usage，作为当前流程的中间状态或输出数据。
    provider_usage = raw_usage.provider_usage
    # 准备 additional，作为当前流程的中间状态或输出数据。
    additional: dict[str, Decimal] = {}
    # 图像数量按整数计费维度保存，不混入 token 总量。
    if provider_usage.get("image_count") is not None:
        # 调用 Decimal 获取 additional['image']，供后续业务分支继续处理。
        additional["image"] = Decimal(_count(provider_usage.get("image_count"), "image_count"))
    # 音频时长允许小数，但不能出现负数。
    if provider_usage.get("audio_seconds") is not None:
        # 调用 Decimal 获取 additional['audio_second']，供后续业务分支继续处理。
        additional["audio_second"] = Decimal(str(provider_usage["audio_seconds"]))
        # 根据 additional['audio_second'] < 0 选择对应业务分支。
        if not additional["audio_second"].is_finite() or additional["audio_second"] < 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("audio_seconds must be non-negative")
    # 经 _count 取得 request_count，供 normalize_raw_usage 后续步骤使用
    request_count = _count(provider_usage.get("request_count", 1), "request_count")
    # 根据 request_count not in {0, 1} 选择对应业务分支。
    if request_count not in {0, 1}:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("request_count must be 0 or 1 per provider attempt")

    # 同时保存原始维度和互斥后的计费维度，供结算与重算校验使用。
    quantities = NormalizedQuantitySnapshot(
        input_tokens=normalized_input,
        output_tokens=normalized_output,
        cache_read_tokens=raw_usage.raw_cache_read_tokens,
        cache_creation_tokens=raw_usage.raw_cache_creation_tokens,
        reasoning_tokens=raw_usage.raw_reasoning_tokens,
        per_request=request_count,
        additional_quantities=additional,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    if raw_usage.raw_total_tokens is not None and raw_usage.raw_total_tokens != quantities.total_tokens:
        raise ValueError("reported total does not match normalized quantities")
    return UsageNormalizationResult(
        raw_usage=raw_usage,
        normalized_quantities=quantities,
        usage_normalization_version=normalization_version,
    )


# 业务意图：提取并归一化上游用量的便捷入口.
def normalize_provider_usage(
    payload: Mapping[str, Any],
    protocol: str,
    *,
    evidence_version: str = "1",
    response_status: int | None = None,
    normalization_version: str = USAGE_NORMALIZATION_VERSION,
) -> UsageNormalizationResult:
    """
    提取并归一化上游用量的便捷入口.

    等价于 extract_raw_usage + normalize_raw_usage。

    Args:
        payload: 上游载荷。
        protocol: 协议类型。
        evidence_version: 证据版本。
        response_status: HTTP 状态。
        normalization_version: 归一化版本。

    Returns:
        UsageNormalizationResult。
    """
    # 组合入口保持提取与归一化的固定顺序，便于调用方统一处理版本错误。
    return normalize_raw_usage(
        extract_raw_usage(
            payload,
            protocol,
            evidence_version=evidence_version,
            response_status=response_status,
        ),
        normalization_version=normalization_version,
    )


# 业务意图：用结果中的 raw_usage 与版本重新计算归一化量.
def recalculate_normalization(result: UsageNormalizationResult) -> NormalizedQuantitySnapshot:
    """
    用结果中的 raw_usage 与版本重新计算归一化量.

    用于校验持久化后的归一化结果是否可复现。

    Args:
        result: 既有归一化结果。

    Returns:
        重新计算的 NormalizedQuantitySnapshot。
    """
    # 准备 raw_usage，作为当前流程的中间状态或输出数据。
    raw_usage = result.raw_usage
    # Persisted usage must reproduce the same protocol quantities for replay integrity.
    recalculated = normalize_raw_usage(raw_usage, normalization_version=result.usage_normalization_version)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return recalculated.normalized_quantities


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "RAW_PARSE_VERSION",
    "SUPPORTED_PROTOCOLS",
    "extract_raw_usage",
    "normalize_provider_usage",
    "normalize_raw_usage",
    "recalculate_normalization",
]
