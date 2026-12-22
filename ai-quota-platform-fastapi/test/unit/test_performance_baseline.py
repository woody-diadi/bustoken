"""The baseline must preserve paired demand and reject incomplete capacity claims."""

# All tests operate on small synthetic plans, without network, credentials or database setup.
import math

# 装配 pytest 依赖，使 test_performance_baseline 使用标准接口完成其职责
import pytest

# 复用真实实现 tools.performance_baseline，避免在本模块复制其规则
from tools.performance_baseline import EVIDENCE_FIELDS, build_plan, schedule, validate_result


def test_matrix_pairing_does_not_depend_on_stream_duration_or_idempotency() -> None:
    """All eight variants share the exact demand plan; ramps preserve later phase arrivals."""
    # 为 matrix_pairing_does_not_depend_on_stream_duration_or_idempotency 准备 bundle 场景数据
    bundle = build_plan([1, 2, 3], [2, 3], 8)
    # 核对 len、bundle 满足 matrix_pairing_does_not_depend_on_stream_duration_or_idempotency 的预期契约
    assert len(bundle["runs"]) == 72 and not bundle["formal_eligible"]
    # 逐轮处理 bundle[索引].items、bundle，使 test_matrix_pairing_does_not_depend_on_stream_duration_or_idempotency 按声明的范围推进
    for plan_id, plan in bundle["plans"].items():
        # 按此处筛选与映射规则准备 paired，限定后续处理的数据范围
        paired = [run for run in bundle["runs"] if run["plan_id"] == plan_id]
        # 核对 all、len、paired、run 满足 matrix_pairing_does_not_depend_on_stream_duration_or_idempotency 的预期契约
        assert len(paired) == 8 and all(run["user_cap"] == 5 for run in paired)
        # 依据 plan_id 区分处理路径，保证 test_matrix_pairing_does_not_depend_on_stream_duration_or_idempotency 只执行适用分支
        if "continuous" in plan_id:
            # 核对 all、event、plan 满足 matrix_pairing_does_not_depend_on_stream_duration_or_idempotency 的预期契约
            assert all(event["user"] < 2 for event in plan["events"] if event["at_seconds"] < 8)
    # 核对 schedule 满足 matrix_pairing_does_not_depend_on_stream_duration_or_idempotency 的预期契约
    assert schedule(1, 3, 8) == schedule(1, 3, 8)
    # 核对 schedule 满足 matrix_pairing_does_not_depend_on_stream_duration_or_idempotency 的预期契约
    assert schedule(1, 3, 8) != schedule(2, 3, 8)


@pytest.mark.parametrize(
    "seeds,users,seconds", [([1, 1], [1], 1), ([1], [3, 2], 1), ([1], [0], 1), ([1], [1], math.nan)]
)
def test_plan_rejects_invalid_or_unbounded_inputs(seeds: list[int], users: list[int], seconds: float) -> None:
    """Reject invalid controls before schedule allocation."""
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 plan_rejects_invalid_or_unbounded_inputs 通过
    with pytest.raises(ValueError):
        # 调用 build_plan 完成 test_plan_rejects_invalid_or_unbounded_inputs 此阶段的边界操作
        build_plan(seeds, users, seconds)


def test_missing_billing_or_skipped_demand_cannot_be_claimed_as_fixed_success() -> None:
    """HTTP success alone does not establish strict accounting success or demand coverage."""
    # 为 missing_billing_or_skipped_demand_cannot_be_claimed_as_fixed_success 准备 run 场景数据
    run = build_plan([1], [2], 600)["runs"][0]
    # 保留 result 的实际执行结果，供 missing_billing_or_skipped_demand_cannot_be_claimed_as_fixed_success 核对行为
    result = {
        **run,
        **dict.fromkeys(EVIDENCE_FIELDS, "synthetic-evidence"),
        "demand_sha256": "hash",
        "demand": 100,
        "user_cap_skipped": 20,
        "driver_skipped": 0,
        "sent": 80,
        "strict_success": 80,
        "errors": 0,
        "natural_drain": True,
        "billing_verified": False,
        "terminal_audit_verified": True,
        "liability_cleared": True,
        "queue_drained": True,
        "send_window_seconds": 600,
        "ttfb_p95_seconds": 1,
        "full_p95_seconds": 13,
    }
    # 为 missing_billing_or_skipped_demand_cannot_be_claimed_as_fixed_success 准备 issues 场景数据
    issues = validate_result(run, result, "hash")
    # 核对 issues 满足 missing_billing_or_skipped_demand_cannot_be_claimed_as_fixed_success 的预期契约
    assert "slo:strict_success_over_demand" in issues and "unverified:billing_verified" in issues
    # A run cannot be repaired by changing its denominator without accounting for every demand.
    result.update(demand=80, user_cap_skipped=0, billing_verified=True)
    # 核对 validate_result、run、result 满足 missing_billing_or_skipped_demand_cannot_be_claimed_as_fixed_success 的预期契约
    assert validate_result(run, result, "hash") == []
    # 保留 result['send_window_seconds'] 的实际执行结果，供 missing_billing_or_skipped_demand_cannot_be_claimed_as_fixed_success 核…
    result["send_window_seconds"] = 15
    # 核对 validate_result、run、result 满足 missing_billing_or_skipped_demand_cannot_be_claimed_as_fixed_success 的预期契约
    assert "shortened_send_window" in validate_result(run, result, "hash")


def test_infinite_latency_is_missing_evidence_not_a_pass() -> None:
    """NaN or infinity cannot silently bypass an SLO comparison."""
    # 为 infinite_latency_is_missing_evidence_not_a_pass 准备 run 场景数据
    run = build_plan([1], [1], 1)["runs"][0]
    # 为 infinite_latency_is_missing_evidence_not_a_pass 准备 issues 场景数据
    issues = validate_result(run, {"full_p95_seconds": math.nan}, "hash")
    # 核对 issues 满足 infinite_latency_is_missing_evidence_not_a_pass 的预期契约
    assert "missing_or_invalid:full_p95_seconds" in issues


def test_empty_ramp_phases_cannot_inherit_successful_global_averages() -> None:
    """Missing per-phase evidence cannot pass through the global summary fallback."""
    # 为 empty_ramp_phases_cannot_inherit_successful_global_averages 准备 bundle 场景数据
    bundle = build_plan([1], [1, 2], 1)
    # 为 empty_ramp_phases_cannot_inherit_successful_global_averages 准备 run 场景数据
    run = next(run for run in bundle["runs"] if run["trajectory"] == "continuous")
    # 为 empty_ramp_phases_cannot_inherit_successful_global_averages 准备 issues 场景数据
    issues = validate_result(run, {"phases": [{}, {}]}, "hash")
    # 核对 issues 满足 empty_ramp_phases_cannot_inherit_successful_global_averages 的预期契约
    assert "phase:1:missing_cohort_evidence" in issues
    # 核对 issues 满足 empty_ramp_phases_cannot_inherit_successful_global_averages 的预期契约
    assert "phase:2:missing_cohort_evidence" in issues


def test_reported_demand_must_match_saved_schedule() -> None:
    """A consistent but smaller denominator still misrepresents the immutable demand plan."""
    # 为 reported_demand_must_match_saved_schedule 准备 run 场景数据
    run = build_plan([1], [1], 1)["runs"][0]
    # 保留 result 的实际执行结果，供 reported_demand_must_match_saved_schedule 核对行为
    result = {"demand": 1, "user_cap_skipped": 0, "driver_skipped": 0, "sent": 1, "strict_success": 1, "errors": 0}
    # 核对 validate_result、run、result 满足 reported_demand_must_match_saved_schedule 的预期契约
    assert "mismatch:demand_count" in validate_result(run, result, "hash", demand_count=2)
