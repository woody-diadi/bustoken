"""Compact storage must preserve every frozen candidate, tier and monetary result."""

# Reuse the existing monetary fixture so compact storage is tested against real domain validation.
from copy import deepcopy

# 装配 replace 依赖，使 test_pricing_snapshot 使用标准接口完成其职责
from dataclasses import replace

# 装配 Decimal 依赖，使 test_pricing_snapshot 使用标准接口完成其职责
from decimal import Decimal

# 装配 json 依赖，使 test_pricing_snapshot 使用标准接口完成其职责
import json

# 装配 Any 依赖，使 test_pricing_snapshot 使用标准接口完成其职责
from typing import Any

# 装配 pytest 依赖，使 test_pricing_snapshot 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import NormalizedQuantitySnapshot

# 复用真实实现 app.domains.accounting.gateway_pricing，避免在本模块复制其规则
from app.domains.accounting.gateway_pricing import FrozenAttemptPricing, frozen_usage_snapshot

# 复用真实实现 app.domains.accounting.pricing_snapshot，避免在本模块复制其规则
from app.domains.accounting.pricing_snapshot import (
    expand_admission_route,
    expand_pricing_snapshot,
    pack_admission_routes,
)

# 复用真实实现 test.unit.test_service_tier_pricing，避免在本模块复制其规则
from test.unit.test_service_tier_pricing import AT, quote


def pricing() -> FrozenAttemptPricing:
    """Include independent units and all three lower tiers in the same publication."""
    # Different profiles and units prevent a codec from substituting outbound prices for a lower tier.
    return replace(
        quote("ultrafast", "4"),
        downgrade_quotes={
            "priority": quote("priority", "3"),
            "default": quote("default", "2", profile_id=9, unit_size="1000"),
            "flex": quote("flex", "0"),
        },
    )


def test_compact_quote_roundtrip_preserves_all_tiers_and_money_cap() -> None:
    """Storage changes no expanded field or downward-only valuation."""
    # Both persisted JSON and the restored domain object retain the entire quote tree.
    original = pricing()
    # 恢复 persisted 的结构化输入，后续逻辑只处理解析后的数据形状
    persisted = json.loads(json.dumps(original.to_snapshot()))
    # 为 compact_quote_roundtrip_preserves_all_tiers_and_money_cap 准备 restored 场景数据
    restored = FrozenAttemptPricing.from_snapshot(persisted)
    # 核对 expand_pricing_snapshot、persisted、original.to_json 满足 compact_quote_roundtrip_preserves_all_tiers_and_money_ca…
    assert expand_pricing_snapshot(persisted) == original.to_json()
    # 核对 restored.to_json、original.to_json 满足 compact_quote_roundtrip_preserves_all_tiers_and_money_cap 的预期契约
    assert restored.to_json() == original.to_json()
    # 核对 set、persisted 满足 compact_quote_roundtrip_preserves_all_tiers_and_money_cap 的预期契约
    assert set(persisted["tiers"]) == {"ultrafast", "priority", "default", "flex"}
    # 核对 persisted 满足 compact_quote_roundtrip_preserves_all_tiers_and_money_cap 的预期契约
    assert "downgrade_quotes" not in persisted
    # 核对 len、json.dumps、persisted、original.to_json 满足 compact_quote_roundtrip_preserves_all_tiers_and_money_cap 的预期契约
    assert len(json.dumps(persisted)) < len(json.dumps(original.to_json()))
    # Recompute each independent tier, including an expensive nominal downgrade capped by outbound cost.
    for tier in persisted["tiers"]:
        # 为 compact_quote_roundtrip_preserves_all_tiers_and_money_cap 准备 parameters 场景数据
        parameters = dict(evidence={}, occurred_at=AT, billing_service_tier=tier)
        # 为 compact_quote_roundtrip_preserves_all_tiers_and_money_cap 准备 expected 场景数据
        expected = original.value_actual(NormalizedQuantitySnapshot(1000000, 0), **parameters)
        # 保留 actual 的实际执行结果，供 compact_quote_roundtrip_preserves_all_tiers_and_money_cap 核对行为
        actual = restored.value_actual(NormalizedQuantitySnapshot(1000000, 0), **parameters)
        # 核对 actual.to_json、expected.to_json 满足 compact_quote_roundtrip_preserves_all_tiers_and_money_cap 的预期契约
        assert actual.to_json() == expected.to_json()
    # 核对 restored.value_actual(…).quota_eq_amount、Decimal、restored.value_… 满足 compact_quote_roundtrip_preserves_all_tie…
    assert restored.value_actual(
        NormalizedQuantitySnapshot(1000000, 0), evidence={}, occurred_at=AT, billing_service_tier="default"
    ).quota_eq_amount <= Decimal("4")


def test_admission_pool_preserves_distinct_candidates_and_blocked_routes() -> None:
    """Request-local sharing must not change account identity or route policy/header evidence."""
    # Identical prices across accounts share materials, but never share route identity.
    first = pricing()
    # 为 admission_pool_preserves_distinct_candidates_and_blocked_routes 准备 second 场景数据
    second = replace(
        first,
        provider_account_id=6,
        downgrade_quotes={key: replace(value, provider_account_id=6) for key, value in first.downgrade_quotes.items()},
    )
    # 为 admission_pool_preserves_distinct_candidates_and_blocked_routes 准备 routes 场景数据
    routes = {
        "2:5:6": {"mode": "payg", "pricing": first.to_json(), "protocol_headers": {"openai-beta": "responses=v1"}},
        "2:6:6": {"mode": "payg", "pricing": second.to_json(), "service_tier_policy": {"action": "allow"}},
        "2:7:6": {"mode": "payg", "service_tier_policy": {"action": "block", "block_message": "policy"}},
    }
    # 为 admission_pool_preserves_distinct_candidates_and_blocked_routes 准备 packed 场景数据
    packed = pack_admission_routes(routes)
    # 核对 len、packed、first.to_snapshot 满足 admission_pool_preserves_distinct_candidates_and_blocked_routes 的预期契约
    assert len(packed["materials"]) == len(first.to_snapshot()["materials"])
    # 逐轮处理 routes.items，使 test_admission_pool_preserves_distinct_candidates_and_blocked_routes 按声明的范围推进
    for key, expected in routes.items():
        # 核对 expected、expand_admission_route、packed、key 满足 admission_pool_preserves_distinct_candidates_and_blocked_rou…
        assert expand_admission_route(packed, key) == expected
    # Restored mutable JSON must not alias another candidate or its stored material table.
    expanded = expand_admission_route(packed, "2:5:6")
    # 为 admission_pool_preserves_distinct_candidates_and_blocked_routes 准备 expanded['pricing']['pricing_rule']['rate_li…
    expanded["pricing"]["pricing_rule"]["rate_lines"][0]["unit_price"] = "999"
    # 核对 expand_admission_route、packed、routes 满足 admission_pool_preserves_distinct_candidates_and_blocked_routes 的预期契约
    assert expand_admission_route(packed, "2:5:6") == routes["2:5:6"]
    # 核对 expand_admission_route、packed、routes 满足 admission_pool_preserves_distinct_candidates_and_blocked_routes 的预期契约
    assert expand_admission_route(packed, "2:6:6") == routes["2:6:6"]


def mutable_admission_routes() -> dict[str, Any]:
    """Include aliased nested JSON to exercise the codec's ownership boundary."""
    # Codec extension fields deliberately remain nested; domain identity projections remain scalars.
    shared = {"evidence": [{"labels": ["original"]}]}
    # 为 mutable_admission_routes 准备 routes 场景数据
    routes: dict[str, Any] = {}
    # 为 mutable_admission_routes 准备 first 场景数据
    first = pricing()
    # 逐轮处理 此处限定的输入，使 mutable_admission_routes 按声明的范围推进
    for account_id in (5, 6):
        # 为 mutable_admission_routes 准备 candidate 场景数据
        candidate = replace(
            first,
            provider_account_id=account_id,
            downgrade_quotes={
                tier: replace(quote, provider_account_id=account_id)
                for tier, quote in first.downgrade_quotes.items()
            },
        ).to_json()
        # 逐轮处理 candidate、candidate[索引].values，使 mutable_admission_routes 按声明的范围推进
        for frozen_quote in (candidate, *candidate["downgrade_quotes"].values()):
            # 为 mutable_admission_routes 准备 frozen_quote['route']['audit_extension'] 场景数据
            frozen_quote["route"]["audit_extension"] = shared
            # 为 mutable_admission_routes 准备 frozen_quote['estimate']['audit_extension'] 场景数据
            frozen_quote["estimate"]["audit_extension"] = shared
        # 为 mutable_admission_routes 准备 routes[f'2:{account_id}:6'] 场景数据
        routes[f"2:{account_id}:6"] = {
            "mode": "payg",
            "pricing": candidate,
            "audit_extension": shared,
        }
    # 为 mutable_admission_routes 准备 routes['2:7:6'] 场景数据
    routes["2:7:6"] = {"mode": "payg", "service_tier_policy": {"action": "block", "evidence": shared}}
    # 将 routes 交还调用方，作为 mutable_admission_routes 的处理结果
    return routes


def test_admission_packing_detaches_from_later_input_mutations() -> None:
    """Mutating caller-owned JSON after packing cannot rewrite persisted evidence."""
    # 为 admission_packing_detaches_from_later_input_mutations 准备 routes 场景数据
    routes = mutable_admission_routes()
    # 为 admission_packing_detaches_from_later_input_mutations 准备 packed 场景数据
    packed = pack_admission_routes(routes)
    # 为 admission_packing_detaches_from_later_input_mutations 准备 expected 场景数据
    expected = deepcopy(packed)
    # One shared object exercises route, remaining estimate, envelope and blocked evidence together.
    routes["2:5:6"]["audit_extension"]["evidence"][0]["labels"].append("changed")
    # 为 admission_packing_detaches_from_later_input_mutations 准备 quote 场景数据
    quote = routes["2:5:6"]["pricing"]
    # 推进 quote['pricing_rule']['enterprise_id'] 的累计状态，让后续判定包含本轮处理结果
    quote["pricing_rule"]["enterprise_id"] += 1
    # 为 admission_packing_detaches_from_later_input_mutations 准备 quote['pricing_rule']['rate_lines'][0]['unit_price'] 场…
    quote["pricing_rule"]["rate_lines"][0]["unit_price"] = "999"
    # 为 admission_packing_detaches_from_later_input_mutations 准备 quote['estimate']['catalog_snapshot']['changed'] 场景数据
    quote["estimate"]["catalog_snapshot"]["changed"] = ["input"]
    # 为 admission_packing_detaches_from_later_input_mutations 准备 quote['downgrade_quotes']['flex']['estimate']['billabl…
    quote["downgrade_quotes"]["flex"]["estimate"]["billable_usage"]["changed"] = ["input"]
    # 核对 packed、expected 满足 admission_packing_detaches_from_later_input_mutations 的预期契约
    assert packed == expected


def test_admission_packed_mutations_cannot_change_input_or_other_route_evidence() -> None:
    """Packed output owns its data, while distinct route evidence remains independent."""
    # 为 admission_packed_mutations_cannot_change_input_or_other_route_evidence 准备 routes 场景数据
    routes = mutable_admission_routes()
    # 为 admission_packed_mutations_cannot_change_input_or_other_route_evidence 准备 expected_input 场景数据
    expected_input = deepcopy(routes)
    # 为 admission_packed_mutations_cannot_change_input_or_other_route_evidence 准备 packed 场景数据
    packed = pack_admission_routes(routes)
    # 为 admission_packed_mutations_cannot_change_input_or_other_route_evidence 准备 expected_other 场景数据
    expected_other = deepcopy(packed["routes"]["2:6:6"])
    # 为 admission_packed_mutations_cannot_change_input_or_other_route_evidence 准备 first 场景数据
    first = packed["routes"]["2:5:6"]
    # Non-interned evidence must not alias another candidate, another tier, or a blocked route.
    first["pricing"]["route"]["audit_extension"]["evidence"][0]["labels"].append("route")
    # 推进 first['pricing']['pricing_rule']['enterprise_id'] 的累计状态，让后续判定包含本轮处理结果
    first["pricing"]["pricing_rule"]["enterprise_id"] += 1
    # 为 admission_packed_mutations_cannot_change_input_or_other_route_evidence 准备 outbound_evidence 场景数据
    outbound_evidence = first["pricing"]["tiers"]["ultrafast"]["estimate"]["audit_extension"]
    # 通过 outbound_evidence[索引][索引][索引].append 维护 test_admission_packed_mutations_cannot_change_input_or_other_route_evi…
    outbound_evidence["evidence"][0]["labels"].append("estimate")
    # 通过 first[索引][索引][索引][索引].append 维护 test_admission_packed_mutations_cannot_change_input_or_other_route_evidence 的阶…
    first["audit_extension"]["evidence"][0]["labels"].append("envelope")
    # 为 admission_packed_mutations_cannot_change_input_or_other_route_evidence 准备 lower_evidence 场景数据
    lower_evidence = first["pricing"]["tiers"]["flex"]["estimate"]["audit_extension"]
    # 核对 lower_evidence 满足 admission_packed_mutations_cannot_change_input_or_other_route_evidence 的预期契约
    assert lower_evidence["evidence"][0]["labels"] == ["original"]
    # 核对 expected_other、packed 满足 admission_packed_mutations_cannot_change_input_or_other_route_evidence 的预期契约
    assert packed["routes"]["2:6:6"] == expected_other
    # 核对 expected_input、packed 满足 admission_packed_mutations_cannot_change_input_or_other_route_evidence 的预期契约
    assert packed["routes"]["2:7:6"] == expected_input["2:7:6"]
    # Shared packed materials intentionally affect their references, but must never alias caller input.
    packed["materials"][first["pricing"]["tiers"]["ultrafast"]["catalog_ref"]]["changed"] = ["output"]
    # 为 admission_packed_mutations_cannot_change_input_or_other_route_evidence 准备 blocked_evidence 场景数据
    blocked_evidence = packed["routes"]["2:7:6"]["service_tier_policy"]["evidence"]
    # 通过 blocked_evidence[索引][索引][索引].append 维护 test_admission_packed_mutations_cannot_change_input_or_other_route_evid…
    blocked_evidence["evidence"][0]["labels"].append("blocked")
    # 核对 routes、expected_input 满足 admission_packed_mutations_cannot_change_input_or_other_route_evidence 的预期契约
    assert routes == expected_input


def test_restored_candidate_mutations_leave_all_stored_candidates_and_tiers_unchanged() -> None:
    """Expanded mutable quotes cannot contaminate stored or separately restored evidence."""
    # 为 restored_candidate_mutations_leave_all_stored_candidates_and_tiers_unchanged 准备 routes 场景数据
    routes = mutable_admission_routes()
    # 为 restored_candidate_mutations_leave_all_stored_candidates_and_tiers_unchanged 准备 packed 场景数据
    packed = pack_admission_routes(routes)
    # 为 restored_candidate_mutations_leave_all_stored_candidates_and_tiers_unchanged 准备 expected 场景数据
    expected = deepcopy(packed)
    # 为 restored_candidate_mutations_leave_all_stored_candidates_and_tiers_unchanged 准备 restored 场景数据
    restored = expand_admission_route(packed, "2:5:6")
    # 为 restored_candidate_mutations_leave_all_stored_candidates_and_tiers_unchanged 准备 quote 场景数据
    quote = restored["pricing"]
    # Exercise both interned material and nested evidence retained directly on each quote.
    quote["pricing_rule"]["rate_lines"][0]["unit_price"] = "999"
    # 通过 quote[索引][索引][索引][索引][索引].append 维护 test_restored_candidate_mutations_leave_all_stored_candidates_and_tiers_un…
    quote["estimate"]["audit_extension"]["evidence"][0]["labels"].append("changed")
    # 为 restored_candidate_mutations_leave_all_stored_candidates_and_tiers_unchanged 准备 quote['downgrade_quotes']['flex…
    quote["downgrade_quotes"]["flex"]["estimate"]["catalog_snapshot"]["changed"] = ["restored"]
    # 通过 restored[索引][索引][索引][索引].append 维护 test_restored_candidate_mutations_leave_all_stored_candidates_and_tiers_unc…
    restored["audit_extension"]["evidence"][0]["labels"].append("changed")
    # 核对 packed、expected 满足 restored_candidate_mutations_leave_all_stored_candidates_and_tiers_unchanged 的预期契约
    assert packed == expected
    # 逐轮处理 routes.items，使 test_restored_candidate_mutations_leave_all_stored_candidates_and_tiers_unchanged 按声明的范围推进
    for key, original in routes.items():
        # 核对 original、expand_admission_route、packed、key 满足 restored_candidate_mutations_leave_all_stored_candidates_and…
        assert expand_admission_route(packed, key) == original


@pytest.mark.parametrize("reference", [-1, True, "0", 1000000])
def test_invalid_local_material_references_fail_closed(reference: object) -> None:
    """References are bounded integer indexes, not Python-coercible indexes or database keys."""
    # A damaged reference cannot select the last quote or alias a bool to material one.
    stored = pricing().to_snapshot()
    # 为 invalid_local_material_references_fail_closed 准备 stored['tiers']['ultrafast']['rule_ref'] 场景数据
    stored["tiers"]["ultrafast"]["rule_ref"] = reference
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 invalid_local_material_references_fail_closed 通过
    with pytest.raises(ValueError, match="material reference"):
        # 调用 FrozenAttemptPricing.from_snapshot 完成 test_invalid_local_material_references_fail_closed 此阶段的边界操作
        FrozenAttemptPricing.from_snapshot(stored)


def test_old_persisted_json_and_tampered_projection_or_estimate_are_rejected() -> None:
    """There is one stored format and unchanged integrity checks after expansion."""
    # Expanded domain JSON is intentionally not accepted at any persistent restore boundary.
    original = pricing()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 old_persisted_json_and_tampered_projection_or_estimate_are_rejected 通过
    with pytest.raises(ValueError, match="snapshot format"):
        # 调用 FrozenAttemptPricing.from_snapshot 完成 test_old_persisted_json_and_tampered_projection_or_estimate_are_reje…
        FrozenAttemptPricing.from_snapshot(original.to_json())
    # 为 old_persisted_json_and_tampered_projection_or_estimate_are_rejected 准备 stored 场景数据
    stored = original.to_snapshot()
    # 为 old_persisted_json_and_tampered_projection_or_estimate_are_rejected 准备 damaged 场景数据
    damaged = deepcopy(stored)
    # 推进 damaged['pricing_rule']['enterprise_id'] 的累计状态，让后续判定包含本轮处理结果
    damaged["pricing_rule"]["enterprise_id"] += 1
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 old_persisted_json_and_tampered_projection_or_estimate_are_rejected 通过
    with pytest.raises(ValueError, match="projection mismatch"):
        # 调用 FrozenAttemptPricing.from_snapshot 完成 test_old_persisted_json_and_tampered_projection_or_estimate_are_reje…
        FrozenAttemptPricing.from_snapshot(damaged)
    # 为 old_persisted_json_and_tampered_projection_or_estimate_are_rejected 准备 damaged 场景数据
    damaged = deepcopy(stored)
    # 为 old_persisted_json_and_tampered_projection_or_estimate_are_rejected 准备 damaged['tiers']['default']['estimate'][…
    damaged["tiers"]["default"]["estimate"]["quota_eq_amount"] = "999"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 old_persisted_json_and_tampered_projection_or_estimate_are_rejected 通过
    with pytest.raises(RuntimeError, match="integrity"):
        # 调用 FrozenAttemptPricing.from_snapshot 完成 test_old_persisted_json_and_tampered_projection_or_estimate_are_reje…
        FrozenAttemptPricing.from_snapshot(damaged)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 old_persisted_json_and_tampered_projection_or_estimate_are_rejected 通过
    with pytest.raises(ValueError, match="snapshot format"):
        # 调用 expand_admission_route 完成 test_old_persisted_json_and_tampered_projection_or_estimate_are_rejected 此阶段的边界操作
        expand_admission_route({"2:5:6": {"pricing": original.to_json()}}, "2:5:6")


def test_usage_envelope_keeps_all_unused_downgrades_for_audit() -> None:
    """No historical usage evidence is trimmed by the storage refactor."""
    # Usage carries the same self-contained contract, not a foreign key to a request or shared catalog.
    original = pricing()
    # 为 usage_envelope_keeps_all_unused_downgrades_for_audit 准备 valuation 场景数据
    valuation = original.value_actual(
        NormalizedQuantitySnapshot(1000, 0), evidence={}, occurred_at=AT, billing_service_tier="priority"
    )
    # 为 usage_envelope_keeps_all_unused_downgrades_for_audit 准备 usage 场景数据
    usage = frozen_usage_snapshot(original, valuation)
    # 核对 FrozenAttemptPricing.from_snapshot(…).to_json、original.to_json、F… 满足 usage_envelope_keeps_all_unused_downgrade…
    assert FrozenAttemptPricing.from_snapshot(usage["attempt_pricing"]).to_json() == original.to_json()
    # 核对 usage、valuation.to_json 满足 usage_envelope_keeps_all_unused_downgrades_for_audit 的预期契约
    assert usage["actual_valuation"] == valuation.to_json()


def test_audit_source_reads_only_selected_catalog_and_tolerates_absent_quotes() -> None:
    """Optional presentation metadata must not turn a diagnostic-only failure into a 500."""

    # The helper is deliberately not a monetary decoder and never uses live prices.
    from app.domains.accounting.pricing_snapshot import pricing_snapshot_price_source

    # 核对 pricing_snapshot_price_source 满足 audit_source_reads_only_selected_catalog_and_tolerates_absent_quotes 的预期契约
    assert pricing_snapshot_price_source({"routing_diagnostic": {"reason": "no_active_binding"}}) is None
    # 为 audit_source_reads_only_selected_catalog_and_tolerates_absent_quotes 准备 stored 场景数据
    stored = pricing().to_snapshot()
    # 为 audit_source_reads_only_selected_catalog_and_tolerates_absent_quotes 准备 reference 场景数据
    reference = stored["tiers"]["ultrafast"]["catalog_ref"]
    # 为 audit_source_reads_only_selected_catalog_and_tolerates_absent_quotes 准备 stored['materials'][reference]['tier_pr…
    stored["materials"][reference]["tier_price_source"] = "explicit"
    # 核对 pricing_snapshot_price_source、stored 满足 audit_source_reads_only_selected_catalog_and_tolerates_absent_quotes 的…
    assert pricing_snapshot_price_source(stored) == "explicit"
    # Invalid catalog references are unknown in audit, but remain fatal at settlement restore.
    stored["tiers"]["ultrafast"]["catalog_ref"] = -1
    # 核对 pricing_snapshot_price_source、stored 满足 audit_source_reads_only_selected_catalog_and_tolerates_absent_quotes 的…
    assert pricing_snapshot_price_source(stored) is None
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 audit_source_reads_only_selected_catalog_and_tolerates_absent_quotes 通过
    with pytest.raises(ValueError):
        # 调用 FrozenAttemptPricing.from_snapshot 完成 test_audit_source_reads_only_selected_catalog_and_tolerates_absent_q…
        FrozenAttemptPricing.from_snapshot(stored)
