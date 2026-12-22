"""Read-only cache evidence and bounded routing diagnostics; never infer a miss from defaults."""

# 装配 Mapping, Sequence 依赖，使 cache_observation 使用标准接口完成其职责
from collections.abc import Mapping, Sequence

# 装配 suppress 依赖，使 cache_observation 使用标准接口完成其职责
from contextlib import suppress

# 装配 Any 依赖，使 cache_observation 使用标准接口完成其职责
from typing import Any


def prefix_fingerprint(body: Mapping[str, Any], *, enterprise_id: int, access_key_id: int, protocol: str) -> str:
    """Private fingerprint of declared static prefix material, not a tokenizer/cache-key claim."""

    # 装配 hashlib 依赖，使 prefix_fingerprint 使用标准接口完成其职责
    import hashlib

    # 装配 hmac 依赖，使 prefix_fingerprint 使用标准接口完成其职责
    import hmac

    # 装配 json 依赖，使 prefix_fingerprint 使用标准接口完成其职责
    import json

    # 复用共享边界 app.core.config，避免在本模块复制其规则
    from app.core.config import settings

    # 按此处筛选与映射规则准备 prefix，限定后续处理的数据范围
    prefix = {key: body[key] for key in ("system", "instructions", "tools") if key in body}
    # 依据 isinstance、list、body.get 区分处理路径，保证 prefix_fingerprint 只执行适用分支
    if isinstance(body.get("messages"), list):
        # 按此处筛选与映射规则准备 prefix['system_messages']，限定后续处理的数据范围
        prefix["system_messages"] = [
            item
            for item in body["messages"]
            if isinstance(item, Mapping) and item.get("role") in {"system", "developer"}
        ]
    # 经 json.dumps(…).encode 取得 encoded，供 prefix_fingerprint 后续步骤使用
    encoded = json.dumps(
        ["static-prefix-v1", enterprise_id, access_key_id, protocol, prefix],
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode()
    # 将 hmac.new(…).hexdigest、hmac.new、encoded、hashlib.sha256… 交还调用方，作为 prefix_fingerprint 的处理结果
    return hmac.new(settings.SECRET_KEY.encode(), encoded, hashlib.sha256).hexdigest()


# 经 frozenset 取得 ROUTING_REASONS，供 cache_observation 后续步骤使用
ROUTING_REASONS = frozenset(
    {
        "response_continuation",
        "affinity_retained",
        "no_affinity_key",
        "no_active_binding",
        "retry_excluded_binding",
        "bound_account_unavailable",
        "bound_account_not_candidate",
        "retry_failover",
    }
)


# 定义函数 _count，接收 value
def _count(value: Any) -> int:
    # 用 isinstance、value、bool 守住此处前置约束，不满足合法路径时立即拒绝继续
    if isinstance(value, bool):
        # 终止 _count 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("invalid count")
    # 依据 isinstance、value、str、value.isascii、value.isdecimal 区分处理路径，保证 _count 只执行适用分支
    if isinstance(value, str) and len(value) <= 19 and value.isascii() and value.isdecimal():
        # 经 int 取得 value，供 _count 后续步骤使用
        value = int(value)
    # 用 value、isinstance、int 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(value, int) or value < 0 or value > 9999999999999999999:
        # 终止 _count 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("invalid count")
    # 将 value 交还调用方，作为 _count 的处理结果
    return value


def cache_observation(snapshot: Any, *, quality: str | None, complete: bool = True) -> dict[str, Any]:
    """Use native provider field presence, not raw/normalized counters defaulted to zero.

    Anthropic creation counters are optional protocol fields (omission means no writes).
    OpenAI input already includes cached tokens; Anthropic input excludes reads/writes.
    """
    # 保存 native 的阶段状态，供 cache_observation 后续判断与输出复用
    native = snapshot.get("provider_usage") if isinstance(snapshot, Mapping) else None
    # 为 cache_observation 固定 fields 的成员与顺序，后续处理以此集合为边界
    fields: dict[str, Any] = {
        "cache_read_field_present": None,
        "cache_write_field_present": None,
        "cache_write_tokens": None,
    }
    # 依据 isinstance、native、Mapping 区分处理路径，保证 cache_observation 只执行适用分支
    if isinstance(native, Mapping):
        # 依据 snapshot.get 区分处理路径，保证 cache_observation 只执行适用分支
        if snapshot.get("protocol") == "anthropic_messages":
            # 保存 fields['cache_read_field_present'] 的阶段状态，供 cache_observation 后续判断与输出复用
            fields["cache_read_field_present"] = "cache_read_input_tokens" in native
            # 保存 fields['cache_write_field_present'] 的阶段状态，供 cache_observation 后续判断与输出复用
            fields["cache_write_field_present"] = "cache_creation_input_tokens" in native
            # 依据 complete、fields、quality 区分处理路径，保证 cache_observation 只执行适用分支
            if fields["cache_write_field_present"] and complete and quality == "exact":
                # 把资源使用限定在 suppress(ValueError, TypeError) 内，退出时交还上下文管理器收尾
                with suppress(ValueError, TypeError):
                    # 经 _count 取得 fields['cache_write_tokens']，供 cache_observation 后续步骤使用
                    fields["cache_write_tokens"] = _count(native["cache_creation_input_tokens"])
        # 依据 isinstance、str、snapshot.get 区分处理路径，保证 cache_observation 只执行适用分支
        elif isinstance(snapshot.get("protocol"), str) and snapshot.get("protocol") in {
            "openai_chat",
            "openai_responses",
        }:
            # 经 native.get 取得 details，供 cache_observation 后续步骤使用
            details = native.get("prompt_tokens_details", native.get("input_tokens_details"))
            # 保存 fields['cache_read_field_present'] 的阶段状态，供 cache_observation 后续判断与输出复用
            fields["cache_read_field_present"] = (
                (isinstance(details, Mapping) and "cached_tokens" in details)
                or "prompt_cache_hit_tokens" in native
                or "prompt_cache_miss_tokens" in native
            )
            # 保存 fields['cache_write_field_present'] 的阶段状态，供 cache_observation 后续判断与输出复用
            fields["cache_write_field_present"] = False

    # 定义函数 unknown，接收 reason
    def unknown(reason: str) -> dict[str, Any]:
        # 将 fields、reason 交还调用方，作为 unknown 的处理结果
        return {
            **fields,
            "status": "unknown",
            "reason": reason,
            "cache_read_tokens": None,
            "total_input_tokens": None,
            "read_ratio": None,
        }

    # 根据 complete 识别可提前完成的路径，避免继续执行后续步骤
    if not complete:
        # 将 unknown 交还调用方，作为 cache_observation 的处理结果
        return unknown("incomplete_attempt")
    # 根据 quality 识别可提前完成的路径，避免继续执行后续步骤
    if quality != "exact":
        # 将 unknown 交还调用方，作为 cache_observation 的处理结果
        return unknown("not_exact")
    # 根据 isinstance、snapshot、Mapping、snapshot.get 识别可提前完成的路径，避免继续执行后续步骤
    if not isinstance(snapshot, Mapping) or not isinstance(snapshot.get("provider_usage"), Mapping):
        # 将 unknown 交还调用方，作为 cache_observation 的处理结果
        return unknown("missing_usage")
    # 保存 usage 的阶段状态，供 cache_observation 后续判断与输出复用
    usage = snapshot["provider_usage"]
    # 经 snapshot.get 取得 protocol，供 cache_observation 后续步骤使用
    protocol = snapshot.get("protocol")
    # 依据 protocol 区分处理路径，保证 cache_observation 只执行适用分支
    if protocol == "anthropic_messages":
        # 经 usage.get 取得 cache，供 cache_observation 后续步骤使用
        cache = usage.get("cache_read_input_tokens")
        # 经 usage.get 取得 raw_input，供 cache_observation 后续步骤使用
        raw_input = usage.get("input_tokens")
    # 依据 isinstance、protocol、str 区分处理路径，保证 cache_observation 只执行适用分支
    elif isinstance(protocol, str) and protocol in {"openai_chat", "openai_responses"}:
        # 经 usage.get 取得 details，供 cache_observation 后续步骤使用
        details = usage.get("prompt_tokens_details", usage.get("input_tokens_details"))
        # 保存 cache 的阶段状态，供 cache_observation 后续判断与输出复用
        cache = (
            details["cached_tokens"]
            if isinstance(details, Mapping) and "cached_tokens" in details
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else usage.get("prompt_cache_hit_tokens")
        )
        # 经 usage.get 取得 raw_input，供 cache_observation 后续步骤使用
        raw_input = usage.get("prompt_tokens", usage.get("input_tokens"))
        # 依据 usage、isinstance、details、Mapping 区分处理路径，保证 cache_observation 只执行适用分支
        if (
            not (isinstance(details, Mapping) and "cached_tokens" in details)
            and "prompt_cache_hit_tokens" not in usage
            and "prompt_cache_miss_tokens" in usage
        ):
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 保存 cache 的阶段状态，供 cache_observation 后续判断与输出复用
                cache = _count(raw_input) - _count(usage["prompt_cache_miss_tokens"])
            # 捕获此处列出的异常，按该分支的规则处理失败
            except (ValueError, TypeError):
                # 将 unknown 交还调用方，作为 cache_observation 的处理结果
                return unknown("invalid_usage")
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 将 unknown 交还调用方，作为 cache_observation 的处理结果
        return unknown("unsupported_protocol")
    # 根据 cache 识别可提前完成的路径，避免继续执行后续步骤
    if cache is None:
        # 将 unknown 交还调用方，作为 cache_observation 的处理结果
        return unknown("missing_cache_field")
    # 根据 raw_input 识别可提前完成的路径，避免继续执行后续步骤
    if raw_input is None:
        # 将 unknown 交还调用方，作为 cache_observation 的处理结果
        return unknown("missing_input_field")
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 _count 取得 read，供 cache_observation 后续步骤使用
        read = _count(cache)
        # 经 _count 取得 total，供 cache_observation 后续步骤使用
        total = _count(raw_input)
        # 依据 protocol 区分处理路径，保证 cache_observation 只执行适用分支
        if protocol == "anthropic_messages":
            # 推进 total 的累计状态，让后续判定包含本轮处理结果
            total += read + _count(usage.get("cache_creation_input_tokens", 0))
        # 根据 read、total 识别可提前完成的路径，避免继续执行后续步骤
        elif read > total:
            # 将 unknown 交还调用方，作为 cache_observation 的处理结果
            return unknown("invalid_usage")
        # 依据 protocol 区分处理路径，保证 cache_observation 只执行适用分支
        elif protocol in {"openai_chat", "openai_responses"}:
            # 根据 usage、read、_count 识别可提前完成的路径，避免继续执行后续步骤
            if "prompt_cache_hit_tokens" in usage and _count(usage["prompt_cache_hit_tokens"]) != read:
                # 将 unknown 交还调用方，作为 cache_observation 的处理结果
                return unknown("invalid_usage")
            # 根据 usage、total、read、_count 识别可提前完成的路径，避免继续执行后续步骤
            if "prompt_cache_miss_tokens" in usage and _count(usage["prompt_cache_miss_tokens"]) + read != total:
                # 将 unknown 交还调用方，作为 cache_observation 的处理结果
                return unknown("invalid_usage")
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (ValueError, TypeError):
        # 将 unknown 交还调用方，作为 cache_observation 的处理结果
        return unknown("invalid_usage")
    # 将 fields、read、total 交还调用方，作为 cache_observation 的处理结果
    return {
        **fields,
        "status": "known",
        "reason": "reported",
        "cache_read_tokens": read,
        "total_input_tokens": total,
        "read_ratio": read / total if total else None,
    }


# 定义函数 attempt_cache_observation，接收 attempt
def attempt_cache_observation(attempt: Any) -> dict[str, Any]:
    # Partial streams and in-flight attempts cannot become confirmed observations.
    return cache_observation(
        getattr(attempt, "raw_usage_snapshot", None),
        quality=getattr(attempt, "usage_quality", None),
        complete=getattr(attempt, "status", None) == "succeeded",
    )


def summarize_attempt_cache(attempts: Sequence[Any]) -> dict[str, Any]:
    """All persisted attempts form coverage; only complete, known evidence forms the ratio."""
    # 按此处筛选与映射规则准备 observations，限定后续处理的数据范围
    observations = [attempt_cache_observation(attempt) for attempt in attempts]
    # 按此处筛选与映射规则准备 known，限定后续处理的数据范围
    known = [item for item in observations if item["status"] == "known"]
    # 经 sum 取得 read，供 summarize_attempt_cache 后续步骤使用
    read = sum(item["cache_read_tokens"] for item in known)
    # 经 sum 取得 total，供 summarize_attempt_cache 后续步骤使用
    total = sum(item["total_input_tokens"] for item in known)
    # 将 read、total、len、attempts、known 交还调用方，作为 summarize_attempt_cache 的处理结果
    return {
        "basis": "attempt",
        "attempts": len(attempts),
        "known_attempts": len(known),
        "unknown_attempts": len(attempts) - len(known),
        "coverage_ratio": len(known) / len(attempts) if attempts else None,
        "cache_read_tokens": read,
        "total_input_tokens": total,
        "read_ratio": read / total if total else None,
    }


def routing_diagnostics(
    attempts: Sequence[Any], *, request_snapshot: Any = None, enterprise_id: int | None = None
) -> list[dict[str, Any]]:
    """Only scoped HMACs and measured timings; account grouping is not a provider cache domain."""

    # 装配 hashlib 依赖，使 routing_diagnostics 使用标准接口完成其职责
    import hashlib

    # 装配 hmac 依赖，使 routing_diagnostics 使用标准接口完成其职责
    import hmac

    # 装配 math 依赖，使 routing_diagnostics 使用标准接口完成其职责
    import math

    # 装配 re 依赖，使 routing_diagnostics 使用标准接口完成其职责
    import re

    # 复用共享边界 app.core.config，避免在本模块复制其规则
    from app.core.config import settings

    # 保存 snapshot 的阶段状态，供 routing_diagnostics 后续判断与输出复用
    snapshot = request_snapshot if isinstance(request_snapshot, Mapping) else {}

    # 定义函数 digest，接收 value
    def digest(value: Any) -> str | None:
        # 将 value、isinstance、str、re.fullmatch 交还调用方，作为 digest 的处理结果
        return value if isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) else None

    # 定义函数 duration，接收 value
    def duration(value: Any) -> float | None:
        # 将 float、value、isinstance、math.isfinite、int 交还调用方，作为 duration 的处理结果
        return (
            float(value)
            if isinstance(value, (float, int)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None
        )

    # 为 routing_diagnostics 固定 result 的成员与顺序，后续处理以此集合为边界
    result = []
    # 逐轮处理 attempts，使 routing_diagnostics 按声明的范围推进
    for attempt in attempts:
        # 经 getattr 取得 pricing，供 routing_diagnostics 后续步骤使用
        pricing = getattr(attempt, "pricing_snapshot", None)
        # 保存 diagnosis 的阶段状态，供 routing_diagnostics 后续判断与输出复用
        diagnosis = pricing.get("routing_diagnostic") if isinstance(pricing, Mapping) else None
        # 保存 reason 的阶段状态，供 routing_diagnostics 后续判断与输出复用
        reason = diagnosis.get("reason") if isinstance(diagnosis, Mapping) else None
        # 保存 timing 的阶段状态，供 routing_diagnostics 后续判断与输出复用
        timing = pricing.get("cache_timing") if isinstance(pricing, Mapping) else None
        # 经 getattr 取得 account，供 routing_diagnostics 后续步骤使用
        account = getattr(attempt, "account_id", None)
        # 保存 account_hmac 的阶段状态，供 routing_diagnostics 后续判断与输出复用
        account_hmac = (
            None
            if enterprise_id is None or account is None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else hmac.new(
                settings.SECRET_KEY.encode(), f"account-group-v1:{enterprise_id}:{account}".encode(), hashlib.sha256
            ).hexdigest()
        )
        # 为 routing_diagnostics 固定 item 的成员与顺序，后续处理以此集合为边界
        item: dict[str, Any] = {
            "attempt_no": attempt.attempt_no,
            "reason": reason if isinstance(reason, str) and reason in ROUTING_REASONS else "unknown",
        }
        # 依据 timing、request_snapshot、diagnosis 区分处理路径，保证 routing_diagnostics 只执行适用分支
        if request_snapshot is not None or (diagnosis and "selection_ms" in diagnosis) or timing:
            # 通过 item.update 维护 routing_diagnostics 的阶段集合，使后续成员处理基于最新状态
            item.update(
                session_hmac=digest(snapshot.get("sticky_key_hash")),
                prefix_hmac=digest(snapshot.get("prefix_hmac")),
                account_group_hmac=account_hmac,
                selection_ms=duration(diagnosis.get("selection_ms")) if isinstance(diagnosis, Mapping) else None,
                ttft_ms=duration(timing.get("ttft_ms")) if isinstance(timing, Mapping) else None,
            )
        # 通过 result.append 维护 routing_diagnostics 的阶段集合，使后续成员处理基于最新状态
        result.append(item)
    # 将 result 交还调用方，作为 routing_diagnostics 的处理结果
    return result


def is_content_event(payload: Mapping[str, Any], protocol: str) -> bool:
    """Recognize first streamed text/tool content; role/usage/ping frames are not tokens."""
    # 依据 protocol 区分处理路径，保证 is_content_event 只执行适用分支
    if protocol == "openai_chat":
        # 经 payload.get 取得 choices，供 is_content_event 后续步骤使用
        choices = payload.get("choices")
        # 将 isinstance、choices、list、any、choice 交还调用方，作为 is_content_event 的处理结果
        return isinstance(choices, list) and any(
            isinstance(choice, Mapping)
            and isinstance(delta := choice.get("delta"), Mapping)
            and bool(delta.get("content") or delta.get("tool_calls") or delta.get("function_call"))
            for choice in choices
        )
    # 依据 protocol 区分处理路径，保证 is_content_event 只执行适用分支
    if protocol == "anthropic_messages":
        # 经 payload.get 取得 delta，供 is_content_event 后续步骤使用
        delta = payload.get("delta")
        # 将 isinstance、delta、Mapping、bool、payload.get 交还调用方，作为 is_content_event 的处理结果
        return (
            payload.get("type") == "content_block_delta"
            and isinstance(delta, Mapping)
            and bool(delta.get("text") or delta.get("partial_json") or delta.get("thinking"))
        )
    # 经 payload.get 取得 event，供 is_content_event 后续步骤使用
    event = payload.get("type")
    # 将 protocol、isinstance、event、str、bool 交还调用方，作为 is_content_event 的处理结果
    return (
        protocol == "openai_responses"
        and isinstance(event, str)
        and event in {"response.output_text.delta", "response.function_call_arguments.delta"}
        and bool(payload.get("delta"))
    )
