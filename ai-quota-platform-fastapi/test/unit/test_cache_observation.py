"""Cache diagnostics distinguish native zero, missing evidence, partial streams and routing decisions."""

# 装配 deepcopy 依赖，使 test_cache_observation 使用标准接口完成其职责
from copy import deepcopy

# 装配 json 依赖，使 test_cache_observation 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_cache_observation 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_cache_observation 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_cache_observation 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import api, gateway_production

# 复用真实实现 app.domains.accounting.cache_observation，避免在本模块复制其规则
from app.domains.accounting.cache_observation import (
    attempt_cache_observation,
    cache_observation,
    routing_diagnostics,
    summarize_attempt_cache,
)

# 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import StreamUsageAccumulator

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.accounting.normalization，避免在本模块复制其规则
from app.domains.accounting.normalization import extract_raw_usage, normalize_raw_usage

# 复用真实实现 app.domains.accounting.schemas，避免在本模块复制其规则
from app.domains.accounting.schemas import CacheObservationRead, CacheSummaryRead, RoutingDiagnosticRead

# 复用真实实现 test.unit.test_be08_gateway_production_lifecycle，避免在本模块复制其规则
from test.unit.test_be08_gateway_production_lifecycle import NOW, _lifecycle

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, Session, request, user

# 复用真实实现 test.unit.test_gateway_stickiness，避免在本模块复制其规则
from test.unit.test_gateway_stickiness import selection_fixture


# 定义函数 native，接收 protocol, cached, total
def native(protocol="openai_chat", *, cached=40, total=100):
    # 依据 protocol 区分处理路径，保证 native 只执行适用分支
    if protocol == "anthropic_messages":
        # 为 native 准备 usage 场景数据
        usage = {"input_tokens": 50, "cache_read_input_tokens": cached,
                 "cache_creation_input_tokens": 10, "output_tokens": 1}
    # 依据 protocol 区分处理路径，保证 native 只执行适用分支
    elif protocol == "openai_responses":
        # 为 native 准备 usage 场景数据
        usage = {"input_tokens": total, "input_tokens_details": {"cached_tokens": cached}, "output_tokens": 1}
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 native 准备 usage 场景数据
        usage = {"prompt_tokens": total, "prompt_tokens_details": {"cached_tokens": cached}, "completion_tokens": 1}
    # 将 extract_raw_usage(…).to_json、extract_raw_usage、protoc… 交还调用方，作为 native 的处理结果
    return extract_raw_usage({"usage": usage}, protocol).to_json()


# 验证 protocol_denominators_match_mutually_exclusive_normalized_quantities 场景，使用独立测试输入和断言
@pytest.mark.parametrize("protocol", ["openai_chat", "openai_responses", "anthropic_messages"])
def test_protocol_denominators_match_mutually_exclusive_normalized_quantities(protocol):
    # 为 protocol_denominators_match_mutually_exclusive_normalized_quantities 准备 raw 场景数据
    raw = native(protocol)
    # 保留 observed 的实际执行结果，供 protocol_denominators_match_mutually_exclusive_normalized_quantities 核对行为
    observed = cache_observation(raw, quality="exact")
    # 为 protocol_denominators_match_mutually_exclusive_normalized_quantities 准备 parsed 场景数据
    parsed = extract_raw_usage({"usage": raw["provider_usage"]}, protocol)
    # 为 protocol_denominators_match_mutually_exclusive_normalized_quantities 准备 quantities 场景数据
    quantities = normalize_raw_usage(parsed).normalized_quantities
    # 核对 observed、protocol 满足 protocol_denominators_match_mutually_exclusive_normalized_quantities 的预期契约
    assert observed == {"status": "known", "reason": "reported", "cache_read_tokens": 40,
                        "total_input_tokens": 100, "read_ratio": 0.4, "cache_read_field_present": True,
                        "cache_write_field_present": protocol == "anthropic_messages",
                        "cache_write_tokens": 10 if protocol == "anthropic_messages" else None}
    # 核对 observed、quantities.cache_creation_tokens、quantities.input_token… 满足 protocol_denominators_match_mutually_excl…
    assert observed["total_input_tokens"] == quantities.input_tokens + quantities.cache_read_tokens + quantities.cache_creation_tokens
    # 调用 CacheObservationRead.model_validate 完成 test_protocol_denominators_match_mutually_exclusive_normalized_quantiti…
    CacheObservationRead.model_validate(observed)


# 验证 native_zero_is_miss_but_missing_cache_field_is_unknown_even_when_raw_defaults_zero 场景，使用独立测试输入和断言
def test_native_zero_is_miss_but_missing_cache_field_is_unknown_even_when_raw_defaults_zero():
    # 为 native_zero_is_miss_but_missing_cache_field_is_unknown_even_when_raw_defaults_zero 准备 zero 场景数据
    zero = cache_observation(native(cached=0), quality="exact")
    # 核对 zero 满足 native_zero_is_miss_but_missing_cache_field_is_unknown_even_when_raw_defaults_zero 的预期契约
    assert zero["status"] == "known" and zero["read_ratio"] == 0
    # 为 native_zero_is_miss_but_missing_cache_field_is_unknown_even_when_raw_defaults_zero 准备 raw 场景数据
    raw = extract_raw_usage({"usage": {"prompt_tokens": 100, "completion_tokens": 1}}, "openai_chat").to_json()
    # 核对 raw 满足 native_zero_is_miss_but_missing_cache_field_is_unknown_even_when_raw_defaults_zero 的预期契约
    assert raw["raw_cache_read_tokens"] == 0
    # 为 native_zero_is_miss_but_missing_cache_field_is_unknown_even_when_raw_defaults_zero 准备 missing 场景数据
    missing = cache_observation(raw, quality="exact")
    # 核对 missing 满足 native_zero_is_miss_but_missing_cache_field_is_unknown_even_when_raw_defaults_zero 的预期契约
    assert missing["status"] == "unknown" and missing["reason"] == "missing_cache_field"
    # 核对 missing 满足 native_zero_is_miss_but_missing_cache_field_is_unknown_even_when_raw_defaults_zero 的预期契约
    assert missing["cache_read_tokens"] is missing["total_input_tokens"] is missing["read_ratio"] is None
    # 核对 cache_observation、native 满足 native_zero_is_miss_but_missing_cache_field_is_unknown_even_when_raw_defaults_zero…
    assert cache_observation(native(total=0, cached=0), quality="exact")["read_ratio"] is None


# 验证 invalid_native_count_is_not_treated_as_cache_miss 场景，使用独立测试输入和断言
@pytest.mark.parametrize("bad", [True, -1, 3.2, "invalid", {}, []])
def test_invalid_native_count_is_not_treated_as_cache_miss(bad):
    # 为 invalid_native_count_is_not_treated_as_cache_miss 准备 raw 场景数据
    raw = native()
    # 为 invalid_native_count_is_not_treated_as_cache_miss 准备 raw['provider_usage']['prompt_tokens_details']['cached… 场景…
    raw["provider_usage"]["prompt_tokens_details"]["cached_tokens"] = bad
    # 核对 cache_observation、raw 满足 invalid_native_count_is_not_treated_as_cache_miss 的预期契约
    assert cache_observation(raw, quality="exact")["reason"] == "invalid_usage"


# 验证 missing_historical_evidence_and_estimates_stay_unknown 场景，使用独立测试输入和断言
def test_missing_historical_evidence_and_estimates_stay_unknown():
    # 核对 cache_observation 满足 missing_historical_evidence_and_estimates_stay_unknown 的预期契约
    assert cache_observation({"raw_cache_read_tokens": 40}, quality="exact")["reason"] == "missing_usage"
    # 核对 cache_observation、native 满足 missing_historical_evidence_and_estimates_stay_unknown 的预期契约
    assert cache_observation(native(), quality="estimated")["reason"] == "not_exact"
    # 为 missing_historical_evidence_and_estimates_stay_unknown 准备 raw 场景数据
    raw = native()
    # 删除 raw['provider_usage']['prompt_tokens']
    del raw["provider_usage"]["prompt_tokens"]
    # 核对 cache_observation、raw 满足 missing_historical_evidence_and_estimates_stay_unknown 的预期契约
    assert cache_observation(raw, quality="exact")["reason"] == "missing_input_field"
    # 为 missing_historical_evidence_and_estimates_stay_unknown 准备 raw['protocol'] 场景数据
    raw["protocol"] = []
    # 核对 cache_observation、raw 满足 missing_historical_evidence_and_estimates_stay_unknown 的预期契约
    assert cache_observation(raw, quality="exact")["reason"] == "unsupported_protocol"


# 验证 stream_merged_native_usage_keeps_cache_presence_and_partial_attempt_stays_unknown 场景，使用独立测试输入和断言
def test_stream_merged_native_usage_keeps_cache_presence_and_partial_attempt_stays_unknown():
    # 为 stream_merged_native_usage_keeps_cache_presence_and_partial_attempt_stays_unknown 准备 accumulator 场景数据
    accumulator = StreamUsageAccumulator("anthropic_messages")
    # 逐轮处理 native，使 test_stream_merged_native_usage_keeps_cache_presence_and_partial_attempt_stays_unknown 按声明的范围推进
    for frame in [
        {"type": "message_start", "message": {"usage": native("anthropic_messages")["provider_usage"]}},
        {"type": "message_delta", "usage": {"output_tokens": 5}},
        {"type": "message_stop"},
    ]:
        # 调用 accumulator.feed 完成 test_stream_merged_native_usage_keeps_cache_presence_and_partial_attempt_stays_unknown…
        accumulator.feed(("data: " + json.dumps(frame) + "\n\n").encode())
    # 为 stream_merged_native_usage_keeps_cache_presence_and_partial_attempt_stays_unknown 准备 normalization 场景数据
    normalization = accumulator.finish()
    # 为 stream_merged_native_usage_keeps_cache_presence_and_partial_attempt_stays_unknown 准备 raw 场景数据
    raw = normalization.raw_usage.to_json()
    # 为 stream_merged_native_usage_keeps_cache_presence_and_partial_attempt_stays_unknown 准备 attempt 场景数据
    attempt = SimpleNamespace(raw_usage_snapshot=raw, usage_quality="exact", status="unknown_usage")
    # 核对 attempt_cache_observation、attempt 满足 stream_merged_native_usage_keeps_cache_presence_and_partial_attempt_stays…
    assert attempt_cache_observation(attempt)["reason"] == "incomplete_attempt"
    # 为 stream_merged_native_usage_keeps_cache_presence_and_partial_attempt_stays_unknown 准备 attempt.status 场景数据
    attempt.status = "succeeded"
    # 核对 attempt_cache_observation、attempt 满足 stream_merged_native_usage_keeps_cache_presence_and_partial_attempt_stays…
    assert attempt_cache_observation(attempt)["read_ratio"] == 0.4


# 验证 multi_attempt_summary_uses_known_subset_and_includes_unknown_in_coverage 场景，使用独立测试输入和断言
def test_multi_attempt_summary_uses_known_subset_and_includes_unknown_in_coverage():
    # 为 multi_attempt_summary_uses_known_subset_and_includes_unknown_in_coverage 准备 attempts 场景数据
    attempts = [
        SimpleNamespace(status="succeeded", usage_quality="exact", raw_usage_snapshot=native()),
        SimpleNamespace(status="succeeded", usage_quality="exact", raw_usage_snapshot=native(cached=0)),
        SimpleNamespace(status="unknown_usage", usage_quality="exact", raw_usage_snapshot=native(total=1000)),
        SimpleNamespace(status="succeeded", usage_quality="exact", raw_usage_snapshot={"raw_cache_read_tokens": 0}),
    ]
    # 为 multi_attempt_summary_uses_known_subset_and_includes_unknown_in_coverage 准备 summary 场景数据
    summary = summarize_attempt_cache(attempts)
    # 核对 summary 满足 multi_attempt_summary_uses_known_subset_and_includes_unknown_in_coverage 的预期契约
    assert summary == {"basis": "attempt", "attempts": 4, "known_attempts": 2, "unknown_attempts": 2,
                       "coverage_ratio": 0.5, "cache_read_tokens": 40, "total_input_tokens": 200, "read_ratio": 0.2}
    # 调用 CacheSummaryRead.model_validate 完成 test_multi_attempt_summary_uses_known_subset_and_includes_unknown_in_covera…
    CacheSummaryRead.model_validate(summary)
    # 核对 summarize_attempt_cache 满足 multi_attempt_summary_uses_known_subset_and_includes_unknown_in_coverage 的预期契约
    assert summarize_attempt_cache([])["coverage_ratio"] is None
    # 核对 summarize_attempt_cache、attempts 满足 multi_attempt_summary_uses_known_subset_and_includes_unknown_in_coverage 的…
    assert summarize_attempt_cache(attempts[2:])["read_ratio"] is None


# 验证 cache_evidence_obeys_existing_supply_visibility 场景，使用独立测试输入和断言
@pytest.mark.parametrize("role", ["employee", "department_admin", "project_manager", "finance_admin"])
def test_cache_evidence_obeys_existing_supply_visibility(role):
    # 为 cache_evidence_obeys_existing_supply_visibility 准备 attempt 场景数据
    attempt = ProviderAttempt(status="succeeded", usage_quality="exact", raw_usage_snapshot=native())
    # 为 cache_evidence_obeys_existing_supply_visibility 准备 usage 场景数据
    usage = UsageRecord(usage_quality="exact", raw_usage_snapshot=native())
    # 为 cache_evidence_obeys_existing_supply_visibility 准备 principal 场景数据
    principal = user(role)
    # 核对 api._usage_payload、usage、principal 满足 cache_evidence_obeys_existing_supply_visibility 的预期契约
    assert api._usage_payload(usage, principal)["cache_observation"]["read_ratio"] == 0.4
    # 为 cache_evidence_obeys_existing_supply_visibility 准备 observation 场景数据
    observation = api._attempt_payload(attempt, principal)["cache_observation"]
    # 依据 role 区分处理路径，保证 test_cache_evidence_obeys_existing_supply_visibility 只执行适用分支
    if role == "finance_admin":
        # 核对 observation 满足 cache_evidence_obeys_existing_supply_visibility 的预期契约
        assert observation["read_ratio"] == 0.4
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 observation 满足 cache_evidence_obeys_existing_supply_visibility 的预期契约
        assert observation is None


# 验证 request_detail_cost_role_only_and_no_extra_queries 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["employee", "finance_admin"])
async def test_request_detail_cost_role_only_and_no_extra_queries(monkeypatch, role):
    # 为 request_detail_cost_role_only_and_no_extra_queries 准备 gateway 场景数据
    gateway = SimpleNamespace(id=1, enterprise_id=7, request_id="req-1", routing_candidate_snapshot=None)
    # 为 request_detail_cost_role_only_and_no_extra_queries 准备 attempt 场景数据
    attempt = ProviderAttempt(id=2, attempt_no=1, status="succeeded", usage_quality="exact",
                              raw_usage_snapshot=native(), pricing_snapshot={"routing_diagnostic": {"reason": "affinity_retained"}})
    # 为 request_detail_cost_role_only_and_no_extra_queries 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(api, "_request_payload", lambda row, principal: {"id": row.id})
    # 为 request_detail_cost_role_only_and_no_extra_queries 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(api, "_request_projection_map", AsyncMock(return_value={}))
    # 为 request_detail_cost_role_only_and_no_extra_queries 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(api, "_usage_projection_map", AsyncMock(return_value={}))
    # 为 request_detail_cost_role_only_and_no_extra_queries 准备 db 场景数据
    db = Session([Result([gateway]), Result([attempt]), Result([])])
    # 保留 response 的实际执行结果，供 request_detail_cost_role_only_and_no_extra_queries 核对行为
    response = await api.gateway_request_detail("req-1", request(), None, db, user(role))
    # 为 request_detail_cost_role_only_and_no_extra_queries 准备 data 场景数据
    data = json.loads(response.body)["data"]
    # 依据 role 区分处理路径，保证 test_request_detail_cost_role_only_and_no_extra_queries 只执行适用分支
    if role == "employee":
        # 核对 data 满足 request_detail_cost_role_only_and_no_extra_queries 的预期契约
        assert data["cache_summary"] is data["routing_diagnostics"] is None
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 data 满足 request_detail_cost_role_only_and_no_extra_queries 的预期契约
        assert data["cache_summary"]["read_ratio"] == 0.4
        # 核对 data 满足 request_detail_cost_role_only_and_no_extra_queries 的预期契约
        assert data["routing_diagnostics"] == [{"attempt_no": 1, "reason": "affinity_retained"}]


# 验证 selection_diagnostics_preserve_routing_and_frozen_candidate_hash 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize("binding,used,disabled,has_key,reason,selected", [
    (6, (), False, True, "affinity_retained", 6),
    (None, (), False, True, "no_active_binding", 3),
    (None, (), False, False, "no_affinity_key", 3),
    (6, (6,), False, True, "retry_excluded_binding", 3),
    (6, (), True, True, "bound_account_unavailable", 3),
    (99, (), False, True, "bound_account_not_candidate", 3),
    (None, (3,), False, True, "retry_failover", 6),
])
async def test_selection_diagnostics_preserve_routing_and_frozen_candidate_hash(
    monkeypatch, binding, used, disabled, has_key, reason, selected,
):
    # 为 selection_diagnostics_preserve_routing_and_frozen_candidate_hash 准备 (gateway, accounts, sessions) 场景数据
    gateway, accounts, sessions = selection_fixture()
    # 依据 has_key 区分处理路径，保证 test_selection_diagnostics_preserve_routing_and_frozen_candidate_hash 只执行适用分支
    if not has_key:
        # 通过 gateway.routing_candidate_snapshot.pop 维护 test_selection_diagnostics_preserve_routing_and_frozen_candidate…
        gateway.routing_candidate_snapshot.pop("sticky_key_hash")
    # 为 selection_diagnostics_preserve_routing_and_frozen_candidate_hash 准备 original 场景数据
    original = deepcopy(gateway.routing_candidate_snapshot)
    # 为 selection_diagnostics_preserve_routing_and_frozen_candidate_hash 准备 accounts[6].manual_status 场景数据
    accounts[6].manual_status = "disabled" if disabled else "enabled"
    # 为 selection_diagnostics_preserve_routing_and_frozen_candidate_hash 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway_production, "load_sticky_account_id", AsyncMock(return_value=binding))
    # 为 selection_diagnostics_preserve_routing_and_frozen_candidate_hash 准备 diagnostic 场景数据
    diagnostic = {}
    # 为 selection_diagnostics_preserve_routing_and_frozen_candidate_hash 准备 candidate 场景数据
    candidate = await _lifecycle()._select_candidate(sessions(used), gateway, 2 if used else 1, at=NOW, diagnostic=diagnostic)
    # 核对 selected、candidate 满足 selection_diagnostics_preserve_routing_and_frozen_candidate_hash 的预期契约
    assert candidate["provider_account_id"] == selected
    # 核对 diagnostic、reason 满足 selection_diagnostics_preserve_routing_and_frozen_candidate_hash 的预期契约
    assert diagnostic == {"reason": reason}
    # 核对 gateway.routing_candidate_snapshot、original 满足 selection_diagnostics_preserve_routing_and_frozen_candidate_has…
    assert gateway.routing_candidate_snapshot == original
    # 为 selection_diagnostics_preserve_routing_and_frozen_candidate_hash 准备 attempt 场景数据
    attempt = SimpleNamespace(attempt_no=1, pricing_snapshot={"routing_diagnostic": {**diagnostic, "secret": "never public"}})
    # 保留 result 的实际执行结果，供 selection_diagnostics_preserve_routing_and_frozen_candidate_hash 核对行为
    result = routing_diagnostics([attempt])
    # 核对 result、reason 满足 selection_diagnostics_preserve_routing_and_frozen_candidate_hash 的预期契约
    assert result == [{"attempt_no": 1, "reason": reason}]
    # 调用 RoutingDiagnosticRead.model_validate 完成 test_selection_diagnostics_preserve_routing_and_frozen_candidate_hash …
    RoutingDiagnosticRead.model_validate(result[0])


# 验证 legacy_and_unknown_routing_snapshots_do_not_invent_affinity 场景，使用独立测试输入和断言
def test_legacy_and_unknown_routing_snapshots_do_not_invent_affinity():
    # 逐轮处理 此处限定的输入，使 test_legacy_and_unknown_routing_snapshots_do_not_invent_affinity 按声明的范围推进
    for value in [None, {}, {"routing_diagnostic": {"reason": "untrusted-secret"}},
                  {"routing_diagnostic": {"reason": []}}]:
        # 核对 routing_diagnostics、SimpleNamespace、value 满足 legacy_and_unknown_routing_snapshots_do_not_invent_affinity 的…
        assert routing_diagnostics([SimpleNamespace(attempt_no=1, pricing_snapshot=value)]) == [
            {"attempt_no": 1, "reason": "unknown"},
        ]


# 验证 deepseek_native_cache_evidence_is_known 场景，使用独立测试输入和断言
@pytest.mark.parametrize("counts", [
    {"prompt_cache_hit_tokens": 800, "prompt_cache_miss_tokens": 200},
    {"prompt_cache_hit_tokens": 800},
    {"prompt_cache_miss_tokens": 200},
])
def test_deepseek_native_cache_evidence_is_known(counts):
    # 保留 result 的实际执行结果，供 deepseek_native_cache_evidence_is_known 核对行为
    result = cache_observation(
        {"protocol": "openai_chat", "provider_usage": {"prompt_tokens": 1000, **counts}}, quality="exact"
    )
    # 核对 result 满足 deepseek_native_cache_evidence_is_known 的预期契约
    assert result["status"] == "known"
    # 核对 result 满足 deepseek_native_cache_evidence_is_known 的预期契约
    assert result["cache_read_field_present"] is True
    # 核对 result 满足 deepseek_native_cache_evidence_is_known 的预期契约
    assert result["cache_read_tokens"] == 800
    # 核对 result 满足 deepseek_native_cache_evidence_is_known 的预期契约
    assert result["total_input_tokens"] == 1000
    # 核对 result 满足 deepseek_native_cache_evidence_is_known 的预期契约
    assert result["read_ratio"] == 0.8
