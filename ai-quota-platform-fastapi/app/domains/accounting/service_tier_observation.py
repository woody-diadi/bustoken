"""Protocol observations and downgrade-only billing, independent of live configuration."""

# 装配 Mapping 依赖，使 service_tier_observation 使用标准接口完成其职责
from collections.abc import Mapping

# 装配 Any 依赖，使 service_tier_observation 使用标准接口完成其职责
from typing import Any

# 装配 urlsplit 依赖，使 service_tier_observation 使用标准接口完成其职责
from urllib.parse import urlsplit


# 为 service_tier_observation 固定 _LEVEL 的成员与顺序，后续处理以此集合为边界
_LEVEL = {"flex": 0, "default": 1, "auto": 1, "scale": 1, "priority": 2, "ultrafast": 3}


def response_contract(base_url: str, *, account_type: str) -> str:
    """Trust actual interface identity, never infer official API from API-key authentication."""
    # 经 urlsplit 取得 url，供 response_contract 后续步骤使用
    url = urlsplit(base_url)
    # 根据 url.scheme、url.hostname、url.port 识别可提前完成的路径，避免继续执行后续步骤
    if url.scheme == "https" and url.hostname == "api.openai.com" and url.port in (None, 443):
        # 将 此分支约定的值 交还调用方，作为 response_contract 的处理结果
        return "openai"
    # 根据 account_type、url.scheme、url.hostname 识别可提前完成的路径，避免继续执行后续步骤
    if account_type == "oauth" and url.scheme == "https" and url.hostname in {"chatgpt.com", "chat.openai.com"}:
        # 将 此分支约定的值 交还调用方，作为 response_contract 的处理结果
        return "codex_oauth"
    # 将 此分支约定的值 交还调用方，作为 response_contract 的处理结果
    return "opaque"


# 定义函数 _tier，接收 raw
def _tier(raw: Any) -> str | None:
    # 根据 isinstance、raw、str 识别可提前完成的路径，避免继续执行后续步骤
    if not isinstance(raw, str):
        # 将 此分支约定的值 交还调用方，作为 _tier 的处理结果
        return None
    # 经 raw.strip(…).lower 取得 value，供 _tier 后续步骤使用
    value = raw.strip().lower()
    # 经 Dict.get 取得 value，供 _tier 后续步骤使用
    value = {"fast": "priority", "standard": "default"}.get(value, value)
    # 将 value、_LEVEL 交还调用方，作为 _tier 的处理结果
    return value if value in _LEVEL else None


def _chat_terminal_usage(payload: Mapping[str, Any]) -> bool:
    """Malformed usage cannot turn an intermediate tier echo into final evidence."""
    # 经 payload.get 取得 usage，供 _chat_terminal_usage 后续步骤使用
    usage = payload.get("usage")
    # Null placeholders normalize to zero but do not declare actual final usage.
    if not isinstance(usage, Mapping) or not any(
        usage.get(key) is not None
        for key in ("prompt_tokens", "completion_tokens", "total_tokens", "input_tokens", "output_tokens")
    ):
        # 将 此分支约定的值 交还调用方，作为 _chat_terminal_usage 的处理结果
        return False

    # 复用共享边界 app.domains.accounting.normalization，避免在本模块复制其规则
    from app.domains.accounting.normalization import extract_raw_usage, normalize_raw_usage

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 调用 normalize_raw_usage 完成 _chat_terminal_usage 此阶段的边界操作
        normalize_raw_usage(extract_raw_usage(payload, "openai_chat"))
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (TypeError, ValueError):
        # 将 此分支约定的值 交还调用方，作为 _chat_terminal_usage 的处理结果
        return False
    # 将 此分支约定的值 交还调用方，作为 _chat_terminal_usage 的处理结果
    return True


class ServiceTierObserver:
    """Bounded observation of already-decoded frames; terminal declarations supersede early ones."""

    # 定义函数 __init__，接收 self, protocol
    def __init__(self, protocol: str):
        # 保存 self.protocol 的阶段状态，供 __init__ 后续判断与输出复用
        self.protocol = protocol
        # 经 set 取得 self._early，供 __init__ 后续步骤使用
        self._early: set[str] = set()
        # 经 set 取得 self._terminal，供 __init__ 后续步骤使用
        self._terminal: set[str] = set()
        # 保存 self._unknown 的阶段状态，供 __init__ 后续判断与输出复用
        self._unknown = False
        # 保存 self._terminal_seen 的阶段状态，供 __init__ 后续判断与输出复用
        self._terminal_seen = False
        # 为 __init__ 固定 self._raw 的成员与顺序，后续处理以此集合为边界
        self._raw: list[Any] = []
        # 保存 self._codex_default 的阶段状态，供 __init__ 后续判断与输出复用
        self._codex_default = False

    # 定义函数 observe，接收 self, payload, streaming
    def observe(self, payload: Any, *, streaming: bool = False) -> None:
        # 根据 isinstance、payload、Mapping、self.protocol.startswith 识别可提前完成的路径，避免继续执行后续步骤
        if not isinstance(payload, Mapping) or not self.protocol.startswith("openai_"):
            # 在 observe 此路径结束处理，避免落入后续不适用的操作
            return
        # 保存 terminal 的阶段状态，供 observe 后续判断与输出复用
        terminal = not streaming
        # 依据 streaming、self.protocol 区分处理路径，保证 observe 只执行适用分支
        if self.protocol == "openai_responses" and streaming:
            # Malformed event names are untrusted intermediate data, never stream-fatal evidence.
            event_type = payload.get("type")
            # 根据 event_type、isinstance、str 识别可提前完成的路径，避免继续执行后续步骤
            if not isinstance(event_type, str) or event_type not in {
                "response.completed",
                "response.incomplete",
                "response.failed",
            }:
                # 在 observe 此路径结束处理，避免落入后续不适用的操作
                return
            # 保存 terminal 的阶段状态，供 observe 后续判断与输出复用
            terminal = True
            # 经 payload.get 取得 payload，供 observe 后续步骤使用
            payload = payload.get("response", {})
        # 依据 streaming 区分处理路径，保证 observe 只执行适用分支
        elif streaming:
            # 经 payload.get 取得 choices，供 observe 后续步骤使用
            choices = payload.get("choices")
            # 保存 terminal 的阶段状态，供 observe 后续判断与输出复用
            terminal = _chat_terminal_usage(payload) or any(
                isinstance(choice, Mapping)
                and isinstance(choice.get("finish_reason"), str)
                and choice["finish_reason"] in {"stop", "length", "tool_calls", "content_filter", "function_call"}
                for choice in (choices if isinstance(choices, list) else [])
            )
        # 依据 terminal 区分处理路径，保证 observe 只执行适用分支
        if terminal:
            # 保存 self._terminal_seen 的阶段状态，供 observe 后续判断与输出复用
            self._terminal_seen = True
        # 根据 payload、isinstance、Mapping 识别可提前完成的路径，避免继续执行后续步骤
        if not isinstance(payload, Mapping) or "service_tier" not in payload:
            # 在 observe 此路径结束处理，避免落入后续不适用的操作
            return
        # 保存 raw 的阶段状态，供 observe 后续判断与输出复用
        raw = payload["service_tier"]
        # A bounded diagnostic sample retains unknown/null evidence without storing response content.
        diagnostic = (
            raw[:128]
            if isinstance(raw, str)
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else raw
            if raw is None or isinstance(raw, (bool, int))
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else {"invalid_type": type(raw).__name__}
        )
        # 依据 diagnostic、self._raw、len 区分处理路径，保证 observe 只执行适用分支
        if diagnostic not in self._raw and len(self._raw) < 16:
            # 通过 self._raw.append 维护 observe 的阶段集合，使后续成员处理基于最新状态
            self._raw.append(diagnostic)
        # 经 _tier 取得 tier，供 observe 后续步骤使用
        tier = _tier(raw)
        # 依据 terminal 区分处理路径，保证 observe 只执行适用分支
        if terminal:
            # 保存 self._terminal_seen 的阶段状态，供 observe 后续判断与输出复用
            self._terminal_seen = True
            # 推进 self._unknown 的累计状态，让后续判定包含本轮处理结果
            self._unknown |= tier is None
            # 推进 self._codex_default 的累计状态，让后续判定包含本轮处理结果
            self._codex_default |= isinstance(raw, str) and raw.strip().lower() == "default"
        # 依据 tier 区分处理路径，保证 observe 只执行适用分支
        if tier is not None:
            # 通过 IfExp.add 维护 observe 的阶段集合，使后续成员处理基于最新状态
            (self._terminal if terminal else self._early).add(tier)

    # 定义函数 as_dict，接收 self
    def as_dict(self) -> dict[str, Any]:
        # Only a final protocol declaration establishes a trustworthy billing observation.
        values = self._terminal
        # 保存 conflict 的阶段状态，供 as_dict 后续判断与输出复用
        conflict = len(values) > 1 or (self._terminal_seen and self._unknown)
        # 将 conflict、self._terminal_seen、self._unknown、self._code… 交还调用方，作为 as_dict 的处理结果
        return {
            "tier": next(iter(values)) if len(values) == 1 and not conflict else None,
            "conflict": conflict,
            "terminal": self._terminal_seen,
            "observed": sorted(values),
            "unknown": self._unknown,
            "raw": list(self._raw),
            "codex_default": self._codex_default,
        }


# 定义函数 reconcile_service_tier，接收 outgoing, observation, contract
def reconcile_service_tier(outgoing: str | None, observation: Mapping[str, Any], contract: str) -> tuple[str, str]:
    # 保存 baseline 的阶段状态，供 reconcile_service_tier 后续判断与输出复用
    baseline = _tier(outgoing) or "default"
    # 经 _tier 取得 observed，供 reconcile_service_tier 后续步骤使用
    observed = _tier(observation.get("tier"))
    # 根据 observation.get 识别可提前完成的路径，避免继续执行后续步骤
    if observation.get("conflict"):
        # 将 baseline 交还调用方，作为 reconcile_service_tier 的处理结果
        return baseline, "response_conflict"
    # 根据 observed 识别可提前完成的路径，避免继续执行后续步骤
    if observed is None:
        # 将 baseline 交还调用方，作为 reconcile_service_tier 的处理结果
        return baseline, "outbound_fallback"
    # 根据 contract 识别可提前完成的路径，避免继续执行后续步骤
    if contract not in {"openai", "codex_oauth"}:
        # 将 baseline 交还调用方，作为 reconcile_service_tier 的处理结果
        return baseline, "untrusted_interface"
    # 根据 contract、observed、observation.get 识别可提前完成的路径，避免继续执行后续步骤
    if contract == "codex_oauth" and observed == "default" and observation.get("codex_default", True):
        # 将 baseline 交还调用方，作为 reconcile_service_tier 的处理结果
        return baseline, "codex_oauth_default_exception"
    # 根据 _LEVEL、observed、baseline 识别可提前完成的路径，避免继续执行后续步骤
    if _LEVEL[observed] < _LEVEL[baseline]:
        # 将 observed、_LEVEL 交还调用方，作为 reconcile_service_tier 的处理结果
        return ("default" if _LEVEL[observed] == 1 else observed), "trusted_downgrade"
    # 将 baseline、observed 交还调用方，作为 reconcile_service_tier 的处理结果
    return baseline, "response_confirmed" if observed == baseline else "response_upgrade_ignored"


# 定义函数 frozen_outbound_body，接收 body, pricing_snapshot
def frozen_outbound_body(body: Mapping[str, Any], pricing_snapshot: Mapping[str, Any] | None) -> dict[str, Any]:
    # 经 dict 取得 result，供 frozen_outbound_body 后续步骤使用
    result = dict(body)
    # 经 BoolOp.get 取得 policy，供 frozen_outbound_body 后续步骤使用
    policy = (pricing_snapshot or {}).get("service_tier_policy")
    # 依据 isinstance、policy、Mapping 区分处理路径，保证 frozen_outbound_body 只执行适用分支
    if isinstance(policy, Mapping):
        # 通过 result.pop 维护 frozen_outbound_body 的阶段集合，使后续成员处理基于最新状态
        result.pop("service_tier", None)
        # 依据 policy.get 区分处理路径，保证 frozen_outbound_body 只执行适用分支
        if policy.get("outgoing_present"):
            # 保存 result['service_tier'] 的阶段状态，供 frozen_outbound_body 后续判断与输出复用
            result["service_tier"] = policy["outgoing_tier"]
    # 将 result 交还调用方，作为 frozen_outbound_body 的处理结果
    return result


def public_tier_audit(evidence: Mapping[str, Any]) -> dict[str, Any]:
    """Expose tier decisions without candidate identities, rules, prices or response payloads."""
    # 为 public_tier_audit 固定 allowed 的成员与顺序，后续处理以此集合为边界
    allowed = {
        "client": {"present", "raw", "normalized"},
        "policy": {"action", "policy_version", "outgoing_present", "outgoing_tier", "matched_branch"},
        "response_observation": {"tier", "raw", "conflict", "terminal", "unknown", "observed"},
    }
    # 按此处筛选与映射规则准备 result，限定后续处理的数据范围
    result = {
        key: {name: value for name, value in evidence.get(key, {}).items() if name in names}
        for key, names in allowed.items()
        if isinstance(evidence.get(key), Mapping)
    }
    # 逐轮处理 此处限定的输入，使 public_tier_audit 按声明的范围推进
    for key in ("billing_tier", "reason", "response_contract", "price_source", "tier_multiplier"):
        # 依据 key、evidence 区分处理路径，保证 public_tier_audit 只执行适用分支
        if key in evidence:
            # 保存 result[key] 的阶段状态，供 public_tier_audit 后续判断与输出复用
            result[key] = evidence[key]
    # 将 result 交还调用方，作为 public_tier_audit 的处理结果
    return result


def frozen_endpoint_identity(pricing_snapshot: Mapping[str, Any] | None) -> str | None:
    """Old pre-tier snapshots retain opaque behavior; incomplete tier snapshots require draining."""
    # 保存 snapshot 的阶段状态，供 frozen_endpoint_identity 后续判断与输出复用
    snapshot = pricing_snapshot or {}
    # 经 snapshot.get 取得 identity，供 frozen_endpoint_identity 后续步骤使用
    identity = snapshot.get("endpoint_identity")
    # 根据 identity 识别可提前完成的路径，避免继续执行后续步骤
    if identity is not None:
        # 将 str、identity 交还调用方，作为 frozen_endpoint_identity 的处理结果
        return str(identity)
    # 根据 snapshot 识别可提前完成的路径，避免继续执行后续步骤
    if "service_tier_policy" in snapshot or "response_tier_contract" in snapshot:
        return ""  # An unfinished tier snapshot must never acquire a new endpoint/trust contract.
    # 将 此分支约定的值 交还调用方，作为 frozen_endpoint_identity 的处理结果
    return None
