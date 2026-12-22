"""Protocol-level tier evidence must never upgrade a frozen charge."""

# 装配 json 依赖，使 test_service_tier_observation 使用标准接口完成其职责
import json

# 装配 pytest 依赖，使 test_service_tier_observation 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import StreamUsageAccumulator

# 复用真实实现 app.domains.accounting.service_tier_observation，避免在本模块复制其规则
from app.domains.accounting.service_tier_observation import (
    ServiceTierObserver,
    frozen_outbound_body,
    reconcile_service_tier,
    response_contract,
)


# 验证 downgrade_only 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "outgoing,response,contract,expected",
    [
        ("priority", "default", "openai", "default"),
        ("priority", "default", "codex_oauth", "priority"),
        ("priority", "flex", "codex_oauth", "flex"),
        ("priority", "standard", "codex_oauth", "default"),
        (None, "priority", "openai", "default"),
        ("priority", "default", "opaque", "priority"),
        ("ultrafast", "priority", "openai", "priority"),
        ("priority", "scale", "openai", "default"),
        ("priority", None, "openai", "priority"),
        ("priority", "unknown", "openai", "priority"),
    ],
)
def test_downgrade_only(outgoing, response, contract, expected):
    # 为 downgrade_only 准备 observer 场景数据
    observer = ServiceTierObserver("openai_chat")
    # 调用 observer.observe 完成 test_downgrade_only 此阶段的边界操作
    observer.observe({"service_tier": response})
    # 核对 expected、reconcile_service_tier、outgoing、contract、observer.as_di… 满足 downgrade_only 的预期契约
    assert reconcile_service_tier(outgoing, observer.as_dict(), contract)[0] == expected


# 验证 responses_uses_terminal_and_ignores_created 场景，使用独立测试输入和断言
def test_responses_uses_terminal_and_ignores_created():
    # 为 responses_uses_terminal_and_ignores_created 准备 accumulator 场景数据
    accumulator = StreamUsageAccumulator("openai_responses")
    # 逐轮处理 此处限定的输入，使 test_responses_uses_terminal_and_ignores_created 按声明的范围推进
    for event, tier in [("response.created", "priority"), ("response.completed", "default")]:
        # 为 responses_uses_terminal_and_ignores_created 准备 payload 场景数据
        payload = {"type": event, "response": {"service_tier": tier}}
        # 为 responses_uses_terminal_and_ignores_created 准备 wire 场景数据
        wire = ("data: " + json.dumps(payload) + "\n\n").encode()
        # 逐轮处理 wire，使 test_responses_uses_terminal_and_ignores_created 按声明的范围推进
        for byte in wire:
            # 调用 accumulator.feed 完成 test_responses_uses_terminal_and_ignores_created 此阶段的边界操作
            accumulator.feed(bytes([byte]))
    # 核对 accumulator.service_tier_observer.as_dict 满足 responses_uses_terminal_and_ignores_created 的预期契约
    assert accumulator.service_tier_observer.as_dict()["tier"] == "default"
    # 核对 accumulator.service_tier_observer.as_dict 满足 responses_uses_terminal_and_ignores_created 的预期契约
    assert accumulator.service_tier_observer.as_dict()["raw"] == ["default"]


# 验证 chat_terminal_supersedes_early_but_conflicting_terminal_is_unknown 场景，使用独立测试输入和断言
def test_chat_terminal_supersedes_early_but_conflicting_terminal_is_unknown():
    # 为 chat_terminal_supersedes_early_but_conflicting_terminal_is_unknown 准备 observer 场景数据
    observer = ServiceTierObserver("openai_chat")
    # 调用 observer.observe 完成 test_chat_terminal_supersedes_early_but_conflicting_terminal_is_unknown 此阶段的边界操作
    observer.observe({"service_tier": "priority", "choices": []}, streaming=True)
    # 调用 observer.observe 完成 test_chat_terminal_supersedes_early_but_conflicting_terminal_is_unknown 此阶段的边界操作
    observer.observe({"service_tier": "default", "usage": {"prompt_tokens": 1, "completion_tokens": 0}}, streaming=True)
    # 核对 observer.as_dict 满足 chat_terminal_supersedes_early_but_conflicting_terminal_is_unknown 的预期契约
    assert observer.as_dict()["tier"] == "default"
    # 调用 observer.observe 完成 test_chat_terminal_supersedes_early_but_conflicting_terminal_is_unknown 此阶段的边界操作
    observer.observe({"service_tier": "flex", "usage": {"prompt_tokens": 1, "completion_tokens": 0}}, streaming=True)
    # 核对 observer.as_dict 满足 chat_terminal_supersedes_early_but_conflicting_terminal_is_unknown 的预期契约
    assert observer.as_dict()["conflict"] is True
    # 核对 reconcile_service_tier、observer.as_dict 满足 chat_terminal_supersedes_early_but_conflicting_terminal_is_unknown …
    assert reconcile_service_tier("priority", observer.as_dict(), "openai") == ("priority", "response_conflict")


# 验证 unknown_terminal_retains_raw_and_falls_back 场景，使用独立测试输入和断言
def test_unknown_terminal_retains_raw_and_falls_back():
    # 为 unknown_terminal_retains_raw_and_falls_back 准备 observer 场景数据
    observer = ServiceTierObserver("openai_chat")
    # 调用 observer.observe 完成 test_unknown_terminal_retains_raw_and_falls_back 此阶段的边界操作
    observer.observe({"service_tier": "priority"}, streaming=True)
    # 调用 observer.observe 完成 test_unknown_terminal_retains_raw_and_falls_back 此阶段的边界操作
    observer.observe({"service_tier": "provider_custom", "usage": {"total_tokens": 1}}, streaming=True)
    # 核对 observer.as_dict 满足 unknown_terminal_retains_raw_and_falls_back 的预期契约
    assert observer.as_dict()["tier"] is None
    # 核对 observer.as_dict 满足 unknown_terminal_retains_raw_and_falls_back 的预期契约
    assert "provider_custom" in observer.as_dict()["raw"]


# 验证 no_early_responses_declaration 场景，使用独立测试输入和断言
def test_no_early_responses_declaration():
    # 为 no_early_responses_declaration 准备 observer 场景数据
    observer = ServiceTierObserver("openai_responses")
    # 调用 observer.observe 完成 test_no_early_responses_declaration 此阶段的边界操作
    observer.observe({"type": "response.created", "response": {"service_tier": "default"}}, streaming=True)
    # 核对 observer.as_dict 满足 no_early_responses_declaration 的预期契约
    assert observer.as_dict()["tier"] is None


# 验证 trust_is_interface_identity_not_authentication 场景，使用独立测试输入和断言
def test_trust_is_interface_identity_not_authentication():
    # 核对 response_contract 满足 trust_is_interface_identity_not_authentication 的预期契约
    assert response_contract("https://api.openai.com/v1", account_type="apikey") == "openai"
    # 逐轮处理 此处限定的输入，使 test_trust_is_interface_identity_not_authentication 按声明的范围推进
    for url in ["http://api.openai.com", "https://api.openai.com.proxy.test", "https://proxy.test/v1"]:
        # 核对 response_contract、url 满足 trust_is_interface_identity_not_authentication 的预期契约
        assert response_contract(url, account_type="apikey") == "opaque"
    # 核对 response_contract 满足 trust_is_interface_identity_not_authentication 的预期契约
    assert response_contract("https://chatgpt.com/backend-api", account_type="oauth") == "codex_oauth"
    # 核对 response_contract 满足 trust_is_interface_identity_not_authentication 的预期契约
    assert response_contract("https://chatgpt.com/backend-api", account_type="apikey") == "opaque"


# 验证 frozen_policy_rewrites_without_mutating_caller 场景，使用独立测试输入和断言
@pytest.mark.parametrize("present,tier", [(False, None), (True, "priority"), (True, "default")])
def test_frozen_policy_rewrites_without_mutating_caller(present, tier):
    # 为 frozen_policy_rewrites_without_mutating_caller 准备 body 场景数据
    body = {"model": "m", "service_tier": "fast"}
    # 为 frozen_policy_rewrites_without_mutating_caller 准备 adapted 场景数据
    adapted = frozen_outbound_body(body, {"service_tier_policy": {"outgoing_present": present, "outgoing_tier": tier}})
    # 核对 present、adapted 满足 frozen_policy_rewrites_without_mutating_caller 的预期契约
    assert ("service_tier" in adapted) is present
    # 依据 present 区分处理路径，保证 test_frozen_policy_rewrites_without_mutating_caller 只执行适用分支
    if present:
        # 核对 tier、adapted 满足 frozen_policy_rewrites_without_mutating_caller 的预期契约
        assert adapted["service_tier"] == tier
    # 核对 body 满足 frozen_policy_rewrites_without_mutating_caller 的预期契约
    assert body["service_tier"] == "fast"


# 验证 chat_early_tier_without_final_declaration_does_not_downgrade 场景，使用独立测试输入和断言
def test_chat_early_tier_without_final_declaration_does_not_downgrade():
    # 为 chat_early_tier_without_final_declaration_does_not_downgrade 准备 observer 场景数据
    observer = ServiceTierObserver("openai_chat")
    # 调用 observer.observe 完成 test_chat_early_tier_without_final_declaration_does_not_downgrade 此阶段的边界操作
    observer.observe({"service_tier": "default"}, streaming=True)
    # 调用 observer.observe 完成 test_chat_early_tier_without_final_declaration_does_not_downgrade 此阶段的边界操作
    observer.observe({"usage": {"total_tokens": 1}}, streaming=True)
    # 核对 observer.as_dict 满足 chat_early_tier_without_final_declaration_does_not_downgrade 的预期契约
    assert observer.as_dict()["tier"] is None
    # 核对 reconcile_service_tier、observer.as_dict 满足 chat_early_tier_without_final_declaration_does_not_downgrade 的预期契约
    assert reconcile_service_tier("priority", observer.as_dict(), "openai")[0] == "priority"


# 验证 endpoint_identity_legacy_and_incomplete_tier_snapshots 场景，使用独立测试输入和断言
def test_endpoint_identity_legacy_and_incomplete_tier_snapshots():

    # 复用真实实现 app.domains.accounting.service_tier_observation，避免在本模块复制其规则
    from app.domains.accounting.service_tier_observation import frozen_endpoint_identity

    # 核对 frozen_endpoint_identity 满足 endpoint_identity_legacy_and_incomplete_tier_snapshots 的预期契约
    assert frozen_endpoint_identity({"route": {"service_tier": "default"}}) is None
    # 核对 frozen_endpoint_identity 满足 endpoint_identity_legacy_and_incomplete_tier_snapshots 的预期契约
    assert frozen_endpoint_identity({"response_tier_contract": "openai"}) == ""
    # 核对 frozen_endpoint_identity 满足 endpoint_identity_legacy_and_incomplete_tier_snapshots 的预期契约
    assert frozen_endpoint_identity({"service_tier_policy": {}}) == ""
    # 核对 frozen_endpoint_identity 满足 endpoint_identity_legacy_and_incomplete_tier_snapshots 的预期契约
    assert frozen_endpoint_identity({"endpoint_identity": "abc"}) == "abc"


# 验证 malformed_chat_usage_cannot_authorize_tier_downgrade 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "usage", ["malformed", True, 1, [1], {"unexpected": 1}, {"prompt_tokens": -1}, {"prompt_tokens": True}]
)
def test_malformed_chat_usage_cannot_authorize_tier_downgrade(usage):
    # 为 malformed_chat_usage_cannot_authorize_tier_downgrade 准备 observer 场景数据
    observer = ServiceTierObserver("openai_chat")
    # 调用 observer.observe 完成 test_malformed_chat_usage_cannot_authorize_tier_downgrade 此阶段的边界操作
    observer.observe({"service_tier": "default", "usage": usage}, streaming=True)
    # 调用 observer.observe 完成 test_malformed_chat_usage_cannot_authorize_tier_downgrade 此阶段的边界操作
    observer.observe({"usage": {"prompt_tokens": 10, "completion_tokens": 2}}, streaming=True)
    # 核对 reconcile_service_tier、observer.as_dict 满足 malformed_chat_usage_cannot_authorize_tier_downgrade 的预期契约
    assert reconcile_service_tier("priority", observer.as_dict(), "openai")[0] == "priority"


# 验证 malformed_chat_finish_reason_is_not_terminal 场景，使用独立测试输入和断言
@pytest.mark.parametrize("reason", [False, 0, {}, [], "unknown_reason"])
def test_malformed_chat_finish_reason_is_not_terminal(reason):
    # 为 malformed_chat_finish_reason_is_not_terminal 准备 observer 场景数据
    observer = ServiceTierObserver("openai_chat")
    # 调用 observer.observe 完成 test_malformed_chat_finish_reason_is_not_terminal 此阶段的边界操作
    observer.observe({"service_tier": "flex", "choices": [{"finish_reason": reason}]}, streaming=True)
    # 调用 observer.observe 完成 test_malformed_chat_finish_reason_is_not_terminal 此阶段的边界操作
    observer.observe({"usage": {"prompt_tokens": 10, "completion_tokens": 2}}, streaming=True)
    # 核对 reconcile_service_tier、observer.as_dict 满足 malformed_chat_finish_reason_is_not_terminal 的预期契约
    assert reconcile_service_tier("priority", observer.as_dict(), "openai")[0] == "priority"


# 验证 done_fences_tier_and_usage_evidence_without_reparsing_trailing_frames 场景，使用独立测试输入和断言
def test_done_fences_tier_and_usage_evidence_without_reparsing_trailing_frames():
    # 为 done_fences_tier_and_usage_evidence_without_reparsing_trailing_frames 准备 accumulator 场景数据
    accumulator = StreamUsageAccumulator("openai_chat")
    # 为 done_fences_tier_and_usage_evidence_without_reparsing_trailing_frames 准备 frames 场景数据
    frames = [
        {"usage": {"prompt_tokens": 10, "completion_tokens": 2}},
        "[DONE]",
        {"service_tier": "flex", "usage": {"prompt_tokens": 99999, "completion_tokens": 99999}},
    ]
    # 逐轮处理 frames，使 test_done_fences_tier_and_usage_evidence_without_reparsing_trailing_frames 按声明的范围推进
    for frame in frames:
        # 为 done_fences_tier_and_usage_evidence_without_reparsing_trailing_frames 准备 payload 场景数据
        payload = frame if isinstance(frame, str) else json.dumps(frame)
        # 调用 accumulator.feed 完成 test_done_fences_tier_and_usage_evidence_without_reparsing_trailing_frames 此阶段的边界操作
        accumulator.feed(f"data: {payload}\n\n".encode())
    # 为 done_fences_tier_and_usage_evidence_without_reparsing_trailing_frames 准备 usage 场景数据
    usage = accumulator.finish()
    # 核对 usage.normalized_quantities.input_tokens 满足 done_fences_tier_and_usage_evidence_without_reparsing_trailing_fra…
    assert usage.normalized_quantities.input_tokens == 10
    # 核对 usage.normalized_quantities.output_tokens 满足 done_fences_tier_and_usage_evidence_without_reparsing_trailing_fr…
    assert usage.normalized_quantities.output_tokens == 2
    # 核对 reconcile_service_tier、accumulator.service_tier_observer.as_dict 满足 done_fences_tier_and_usage_evidence_withou…
    assert reconcile_service_tier("priority", accumulator.service_tier_observer.as_dict(), "openai")[0] == "priority"


# 验证 chat_usage_aliases_remain_valid_terminal_evidence 场景，使用独立测试输入和断言
def test_chat_usage_aliases_remain_valid_terminal_evidence():
    # 为 chat_usage_aliases_remain_valid_terminal_evidence 准备 observer 场景数据
    observer = ServiceTierObserver("openai_chat")
    # 调用 observer.observe 完成 test_chat_usage_aliases_remain_valid_terminal_evidence 此阶段的边界操作
    observer.observe({"service_tier": "default", "usage": {"input_tokens": 10, "output_tokens": 2}}, streaming=True)
    # 核对 reconcile_service_tier、observer.as_dict 满足 chat_usage_aliases_remain_valid_terminal_evidence 的预期契约
    assert reconcile_service_tier("priority", observer.as_dict(), "openai") == ("default", "trusted_downgrade")


# 验证 responses_malformed_event_type_does_not_abort_valid_following_usage 场景，使用独立测试输入和断言
@pytest.mark.parametrize("event_type", [[], {}, True, 1, None])
@pytest.mark.parametrize("performance_enabled", [False, True])
def test_responses_malformed_event_type_does_not_abort_valid_following_usage(
    event_type, performance_enabled, monkeypatch
):

    # 复用真实实现 app.core，避免在本模块复制其规则
    from app.core import performance

    # Turning on telemetry must not alter malformed-frame tolerance or final usage.
    monkeypatch.setattr(performance, "enabled", lambda: performance_enabled)
    # 为 responses_malformed_event_type_does_not_abort_valid_following_usage 准备 accumulator 场景数据
    accumulator = StreamUsageAccumulator("openai_responses")
    # 为 responses_malformed_event_type_does_not_abort_valid_following_usage 准备 frames 场景数据
    frames = [
        {"type": event_type, "response": {"service_tier": "flex"}},
        {
            "type": "response.completed",
            "response": {"service_tier": "default", "usage": {"input_tokens": 10, "output_tokens": 2}},
        },
    ]
    # 逐轮处理 frames，使 test_responses_malformed_event_type_does_not_abort_valid_following_usage 按声明的范围推进
    for frame in frames:
        # 调用 accumulator.feed 完成 test_responses_malformed_event_type_does_not_abort_valid_following_usage 此阶段的边界操作
        accumulator.feed(("data: " + json.dumps(frame) + "\n\n").encode())
    # 核对 accumulator.finish(…).normalized_quantities.input…、accumulator.f… 满足 responses_malformed_event_type_does_not_a…
    assert accumulator.finish().normalized_quantities.input_tokens == 10
    # 核对 reconcile_service_tier、accumulator.service_tier_observer.as_dict 满足 responses_malformed_event_type_does_not_ab…
    assert reconcile_service_tier("priority", accumulator.service_tier_observer.as_dict(), "openai")[0] == "default"


# 验证 null_chat_usage_placeholder_does_not_declare_final_tier 场景，使用独立测试输入和断言
@pytest.mark.parametrize("key", ["prompt_tokens", "completion_tokens", "total_tokens", "input_tokens", "output_tokens"])
def test_null_chat_usage_placeholder_does_not_declare_final_tier(key):
    # 为 null_chat_usage_placeholder_does_not_declare_final_tier 准备 observer 场景数据
    observer = ServiceTierObserver("openai_chat")
    # 调用 observer.observe 完成 test_null_chat_usage_placeholder_does_not_declare_final_tier 此阶段的边界操作
    observer.observe({"service_tier": "flex", "usage": {key: None}}, streaming=True)
    # 调用 observer.observe 完成 test_null_chat_usage_placeholder_does_not_declare_final_tier 此阶段的边界操作
    observer.observe({"usage": {"prompt_tokens": 10, "completion_tokens": 2}}, streaming=True)
    # 核对 reconcile_service_tier、observer.as_dict 满足 null_chat_usage_placeholder_does_not_declare_final_tier 的预期契约
    assert reconcile_service_tier("priority", observer.as_dict(), "openai")[0] == "priority"


# 验证 explicit_zero_chat_usage_is_valid_terminal_evidence 场景，使用独立测试输入和断言
def test_explicit_zero_chat_usage_is_valid_terminal_evidence():
    # 为 explicit_zero_chat_usage_is_valid_terminal_evidence 准备 observer 场景数据
    observer = ServiceTierObserver("openai_chat")
    # 调用 observer.observe 完成 test_explicit_zero_chat_usage_is_valid_terminal_evidence 此阶段的边界操作
    for incomplete in ({"prompt_tokens": 0}, {"total_tokens": 1}):
        observer.observe({"service_tier": "flex", "usage": incomplete}, streaming=True)
        assert reconcile_service_tier("priority", observer.as_dict(), "openai")[0] == "priority"
    observer.observe({"service_tier": "flex", "usage": {"prompt_tokens": 0, "completion_tokens": 0}}, streaming=True)
    # 核对 reconcile_service_tier、observer.as_dict 满足 explicit_zero_chat_usage_is_valid_terminal_evidence 的预期契约
    assert reconcile_service_tier("priority", observer.as_dict(), "openai")[0] == "flex"
