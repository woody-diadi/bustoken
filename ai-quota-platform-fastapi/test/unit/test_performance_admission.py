"""Admission tuning cannot promote larger limits from incomplete or incomparable evidence."""

# Synthetic metrics validate the decision boundary without deploying or calling a provider.
from copy import deepcopy

# 装配 Any 依赖，使 test_performance_admission 使用标准接口完成其职责
from typing import Any

# 装配 pytest 依赖，使 test_performance_admission 使用标准接口完成其职责
import pytest

# 复用真实实现 tools.performance_admission，避免在本模块复制其规则
from tools.performance_admission import (
    FIXED_INPUT,
    METRICS,
    admission_plan,
    compare,
    memory_guard,
    reconcile_early_rejections,
)

# 复用真实实现 tools.performance_baseline，避免在本模块复制其规则
from tools.performance_baseline import EVIDENCE_FIELDS, digest


def evidence() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Build complete formal-shaped paired cohorts with a controlled BodyBusy improvement."""
    # 为 evidence 准备 bundle 场景数据
    bundle = admission_plan([1, 2, 3], [1, 2], 600)
    # 为 evidence 准备 bundle['source'] 场景数据
    bundle["source"] = {"commit": "test"}
    # 保留 results 的实际执行结果，供 evidence 核对行为
    results = []
    # 逐轮处理 bundle，使 evidence 按声明的范围推进
    for run in bundle["runs"]:
        # Demand counts match the immutable schedule, including uninterrupted ramp cohorts.
        plan = bundle["plans"][run["plan_id"]]
        # 为 evidence 准备 demand 场景数据
        demand = len(plan["events"])
        # 为 evidence 准备 busy 场景数据
        busy = 1 if run["input_limit"] == 8 else 0
        # 保留 result 的实际执行结果，供 evidence 核对行为
        result = {
            **run,
            **dict.fromkeys(EVIDENCE_FIELDS, "fixed"),
            "code_snapshot_sha256": digest(bundle["source"]),
            "comparison_config_sha256": "fixed",
            "demand_sha256": plan["sha256"],
            "demand": demand,
            "sent": demand,
            "strict_success": demand - busy,
            "errors": busy,
            "user_cap_skipped": 0,
            "driver_skipped": 0,
            "send_window_seconds": 600 * len(run["users"]),
            "content_ttft_p99_seconds": 1,
            "full_p95_seconds": 45,
            "natural_drain": True,
            "billing_verified": True,
            "terminal_audit_verified": True,
            "liability_cleared": True,
            "queue_drained": True,
            "runtime_config": {**FIXED_INPUT, "workers": 3, "REQUEST_BODY_MAX_CONCURRENT": run["input_limit"]},
            "worker_metrics": [
                {
                    "pid": pid,
                    "limit": run["input_limit"],
                    "byte_limit": FIXED_INPUT["REQUEST_BODY_MAX_BUFFERED_BYTES"],
                    "acquired": demand - busy if pid == 1 else 0,
                    "busy": busy if pid == 1 else 0,
                    "peak_active": 1,
                    "peak_reserved_bytes": 512,
                }
                for pid in (1, 2, 3)
            ],
            "admission_metrics": {
                **dict.fromkeys(METRICS, 1),
                "body_busy": busy,
                "deadlocks_delta": 0,
                "unknown_usage": 0,
            },
            "memory_within_budget": True,
        }
        # 依据 run 区分处理路径，保证 evidence 只执行适用分支
        if run["trajectory"] == "continuous":
            # 保留 result['phases'] 的实际执行结果，供 evidence 核对行为
            result["phases"] = []
            # 逐轮处理 enumerate、run，使 evidence 按声明的范围推进
            for index, users in enumerate(run["users"]):
                # The first cohort contains the sole synthetic rejection; counts still sum to the run.
                n = sum(int(event["at_seconds"] / 600) == index for event in plan["events"])
                # 为 evidence 准备 rejected 场景数据
                rejected = busy if index == 0 else 0
                # 通过 result[索引].append 维护 evidence 的阶段集合，使后续成员处理基于最新状态
                result["phases"].append(
                    {
                        "users": [users],
                        "demand": n,
                        "sent": n,
                        "strict_success": n - rejected,
                        "errors": rejected,
                        "user_cap_skipped": 0,
                        "driver_skipped": 0,
                        "send_window_seconds": 600,
                        "content_ttft_p99_seconds": 1,
                        "full_p95_seconds": 45,
                    }
                )
        # 通过 results.append 维护 evidence 的阶段集合，使后续成员处理基于最新状态
        results.append(result)
    # 将 bundle、results 交还调用方，作为 evidence 的处理结果
    return bundle, results


def test_plans_share_arrivals_and_balance_candidate_order() -> None:
    """Only preparation slots change; each seed starts with a different limit."""
    # 为 plans_share_arrivals_and_balance_candidate_order 准备 bundle 场景数据
    bundle = admission_plan([1, 2, 3], [25, 30, 32], 600)
    # 核对 len、bundle 满足 plans_share_arrivals_and_balance_candidate_order 的预期契约
    assert len(bundle["runs"]) == 36 and bundle["minimum_send_hours"] == 9
    # 逐轮处理 enumerate、bundle，使 test_plans_share_arrivals_and_balance_candidate_order 按声明的范围推进
    for index, seed in enumerate(bundle["seeds"]):
        # 按此处筛选与映射规则准备 runs，限定后续处理的数据范围
        runs = [run for run in bundle["runs"] if run["seed"] == seed]
        # 核对 index、runs 满足 plans_share_arrivals_and_balance_candidate_order 的预期契约
        assert runs[0]["input_limit"] == (8, 12, 16)[index]
        # 核对 len、run、runs 满足 plans_share_arrivals_and_balance_candidate_order 的预期契约
        assert len({run["plan_id"] for run in runs}) == 4


def test_complete_evidence_selects_smallest_proven_limit() -> None:
    """Sixteen is not preferred when twelve already achieves the same verified benefit."""
    # 保留 (bundle, results) 的实际执行结果，供 complete_evidence_selects_smallest_proven_limit 核对行为
    bundle, results = evidence()
    # 为 complete_evidence_selects_smallest_proven_limit 准备 report 场景数据
    report = compare(bundle, results)
    # 核对 report 满足 complete_evidence_selects_smallest_proven_limit 的预期契约
    assert report["formal_valid"] and report["recommended_limit"] == 12


@pytest.mark.parametrize(
    "defect", ["missing", "duplicate", "pilot", "config", "worker", "liability", "nan", "deadlock", "counter"]
)
def test_missing_or_unsafe_evidence_never_promotes(defect: str) -> None:
    """Each safety/comparability condition independently blocks a capacity claim."""
    # 保留 (bundle, results) 的实际执行结果，供 missing_or_unsafe_evidence_never_promotes 核对行为
    bundle, results = evidence()
    # 依据 defect 区分处理路径，保证 test_missing_or_unsafe_evidence_never_promotes 只执行适用分支
    if defect == "missing":
        # 通过 results.pop 维护 test_missing_or_unsafe_evidence_never_promotes 的阶段集合，使后续成员处理基于最新状态
        results.pop()
    # 依据 defect 区分处理路径，保证 test_missing_or_unsafe_evidence_never_promotes 只执行适用分支
    elif defect == "duplicate":
        # 通过 results.append 维护 test_missing_or_unsafe_evidence_never_promotes 的阶段集合，使后续成员处理基于最新状态
        results.append(deepcopy(results[0]))
    # 依据 defect 区分处理路径，保证 test_missing_or_unsafe_evidence_never_promotes 只执行适用分支
    elif defect == "pilot":
        # 为 missing_or_unsafe_evidence_never_promotes 准备 bundle['formal_eligible'] 场景数据
        bundle["formal_eligible"] = False
    # 依据 defect 区分处理路径，保证 test_missing_or_unsafe_evidence_never_promotes 只执行适用分支
    elif defect == "config":
        # 保留 results[0]['comparison_config_sha256'] 的实际执行结果，供 missing_or_unsafe_evidence_never_promotes 核对行为
        results[0]["comparison_config_sha256"] = "changed_pool"
    # 依据 defect 区分处理路径，保证 test_missing_or_unsafe_evidence_never_promotes 只执行适用分支
    elif defect == "worker":
        # 通过 results[索引][索引].pop 维护 test_missing_or_unsafe_evidence_never_promotes 的阶段集合，使后续成员处理基于最新状态
        results[0]["worker_metrics"].pop()
    # 依据 defect 区分处理路径，保证 test_missing_or_unsafe_evidence_never_promotes 只执行适用分支
    elif defect == "liability":
        # 保留 results[0]['liability_cleared'] 的实际执行结果，供 missing_or_unsafe_evidence_never_promotes 核对行为
        results[0]["liability_cleared"] = False
    # 依据 defect 区分处理路径，保证 test_missing_or_unsafe_evidence_never_promotes 只执行适用分支
    elif defect == "nan":
        # 保留 results[0]['admission_metrics'][METRICS[0]] 的实际执行结果，供 missing_or_unsafe_evidence_never_promotes 核对行为
        results[0]["admission_metrics"][METRICS[0]] = float("nan")
    # 依据 defect 区分处理路径，保证 test_missing_or_unsafe_evidence_never_promotes 只执行适用分支
    elif defect == "deadlock":
        # 保留 results[0]['admission_metrics']['deadlocks_delta'] 的实际执行结果，供 missing_or_unsafe_evidence_never_promotes 核对行为
        results[0]["admission_metrics"]["deadlocks_delta"] = 1
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 推进 results[0]['worker_metrics'][0]['acquired'] 的累计状态，让后续判定包含本轮处理结果
        results[0]["worker_metrics"][0]["acquired"] -= 1
    # 为 missing_or_unsafe_evidence_never_promotes 准备 report 场景数据
    report = compare(bundle, results)
    # 核对 report 满足 missing_or_unsafe_evidence_never_promotes 的预期契约
    assert not report["formal_valid"] and report["recommended_limit"] == 8


def test_zero_rejections_or_latency_regression_cannot_justify_more_slots() -> None:
    """A larger limit needs both a rejection benefit and nonregressing paired latency."""
    # 保留 (bundle, results) 的实际执行结果，供 zero_rejections_or_latency_regression_cannot_justify_more_slots 核对行为
    bundle, results = evidence()
    # 逐轮处理 results，使 test_zero_rejections_or_latency_regression_cannot_justify_more_slots 按声明的范围推进
    for result in results:
        # 依据 result 区分处理路径，保证 test_zero_rejections_or_latency_regression_cannot_justify_more_slots 只执行适用分支
        if result["input_limit"] != 8:
            # 保留 result['admission_metrics']['content_ttft_p99_seconds'] 的实际执行结果，供 zero_rejections_or_latency_regressio…
            result["admission_metrics"]["content_ttft_p99_seconds"] = 2
    # 核对 compare、bundle、results 满足 zero_rejections_or_latency_regression_cannot_justify_more_slots 的预期契约
    assert compare(bundle, results)["recommended_limit"] == 8

    # Removing all BodyBusy also removes the reason to increase the default, even with equal timing.
    for result in results:
        # 保留 result['admission_metrics']['content_ttft_p99_seconds'] 的实际执行结果，供 zero_rejections_or_latency_regression_ca…
        result["admission_metrics"]["content_ttft_p99_seconds"] = 1
        # 保留 result['admission_metrics']['body_busy'] 的实际执行结果，供 zero_rejections_or_latency_regression_cannot_justify_mo…
        result["admission_metrics"]["body_busy"] = 0
        # 逐轮处理 result，使 test_zero_rejections_or_latency_regression_cannot_justify_more_slots 按声明的范围推进
        for worker in result["worker_metrics"]:
            # 推进 worker['acquired'] 的累计状态，让后续判定包含本轮处理结果
            worker["acquired"] += worker["busy"]
            # 为 zero_rejections_or_latency_regression_cannot_justify_more_slots 准备 worker['busy'] 场景数据
            worker["busy"] = 0
    # 核对 compare、bundle、results 满足 zero_rejections_or_latency_regression_cannot_justify_more_slots 的预期契约
    assert compare(bundle, results)["recommended_limit"] == 8


@pytest.mark.parametrize("defect", [None, "missing", "duplicate", "unfinished", "billable", "wrong_code", "pending"])
def test_preauth_rejections_require_exact_durable_evidence(defect: str | None) -> None:
    """An HTTP 429 alone never proves audit durability or absence of a billable gateway request."""
    # 保留 result 的实际执行结果，供 preauth_rejections_require_exact_durable_evidence 核对行为
    result = {"rows": [{"trace_hash": "trace", "disposition": "sent", "status": 429, "strict_success": False}]}
    # 为 preauth_rejections_require_exact_durable_evidence 准备 snapshot 场景数据
    snapshot = {
        "facts": [],
        "counts": dict.fromkeys(
            [
                "balance_mismatch",
                "quota_remaining",
                "provider_cap_remaining",
                "leases_remaining",
                "gateway_unfinished",
                "audit_pending",
                "outbox_pending",
            ],
            0,
        ),
    }
    # 为 preauth_rejections_require_exact_durable_evidence 准备 fact 场景数据
    fact = {
        "trace_hash": "trace",
        "http_status": 429,
        "audit_finished": True,
        "audit_status": "rejected",
        "enterprise_id": None,
        "request_id": None,
        "complete": True,
        "truncated": False,
        "code": "REQUEST_BODY_BUSY",
    }
    # 为 preauth_rejections_require_exact_durable_evidence 准备 early 场景数据
    early = [fact]
    # 依据 defect 区分处理路径，保证 test_preauth_rejections_require_exact_durable_evidence 只执行适用分支
    if defect == "missing":
        # 为 preauth_rejections_require_exact_durable_evidence 准备 early 场景数据
        early = []
    # 依据 defect 区分处理路径，保证 test_preauth_rejections_require_exact_durable_evidence 只执行适用分支
    elif defect == "duplicate":
        # 通过 early.append 维护 test_preauth_rejections_require_exact_durable_evidence 的阶段集合，使后续成员处理基于最新状态
        early.append(dict(fact))
    # 依据 defect 区分处理路径，保证 test_preauth_rejections_require_exact_durable_evidence 只执行适用分支
    elif defect == "unfinished":
        # 为 preauth_rejections_require_exact_durable_evidence 准备 fact['audit_finished'] 场景数据
        fact["audit_finished"] = False
    # 依据 defect 区分处理路径，保证 test_preauth_rejections_require_exact_durable_evidence 只执行适用分支
    elif defect == "billable":
        # 为 preauth_rejections_require_exact_durable_evidence 准备 fact['request_id'] 场景数据
        fact["request_id"] = "gateway-request"
    # 依据 defect 区分处理路径，保证 test_preauth_rejections_require_exact_durable_evidence 只执行适用分支
    elif defect == "wrong_code":
        # 为 preauth_rejections_require_exact_durable_evidence 准备 fact['code'] 场景数据
        fact["code"] = "UNKNOWN"
    # 为 preauth_rejections_require_exact_durable_evidence 准备 checked 场景数据
    checked = reconcile_early_rejections(result, snapshot, early, int(defect == "pending"))
    # 核对 all、defect、checked、name 满足 preauth_rejections_require_exact_durable_evidence 的预期契约
    assert all(checked[name] for name in ["billing_verified", "terminal_audit_verified", "queue_drained"]) is (
        defect is None
    )


@pytest.mark.parametrize("defect", [None, "dirty", "pressure", "oom", "budget", "missing"])
def test_memory_guard_preserves_cache_and_pressure_distinction(defect: str | None) -> None:
    """Large clean cache alone is not an OOM signal; dirty pages, stalls and missing data never disappear."""
    # 为 memory_guard_preserves_cache_and_pressure_distinction 准备 sample 场景数据
    sample = {
        "at_unix": 1,
        "memory_bytes": 950,
        "memory_max": 1000,
        "inactive_file": 500,
        "file_dirty": 0,
        "file_writeback": 0,
        "oom": 0,
        "oom_kill": 0,
        "psi_full_usec": 0,
    }
    # 为 memory_guard_preserves_cache_and_pressure_distinction 准备 samples 场景数据
    samples = [sample, {**sample, "at_unix": 11}]
    # 依据 defect 区分处理路径，保证 test_memory_guard_preserves_cache_and_pressure_distinction 只执行适用分支
    if defect == "dirty":
        # 为 memory_guard_preserves_cache_and_pressure_distinction 准备 samples[1]['file_dirty'] 场景数据
        samples[1]["file_dirty"] = 500
    # 依据 defect 区分处理路径，保证 test_memory_guard_preserves_cache_and_pressure_distinction 只执行适用分支
    elif defect == "pressure":
        # 为 memory_guard_preserves_cache_and_pressure_distinction 准备 samples[1]['psi_full_usec'] 场景数据
        samples[1]["psi_full_usec"] = 200000
    # 依据 defect 区分处理路径，保证 test_memory_guard_preserves_cache_and_pressure_distinction 只执行适用分支
    elif defect == "oom":
        # 为 memory_guard_preserves_cache_and_pressure_distinction 准备 samples[1]['oom'] 场景数据
        samples[1]["oom"] = 1
    # 依据 defect 区分处理路径，保证 test_memory_guard_preserves_cache_and_pressure_distinction 只执行适用分支
    elif defect == "budget":
        # 为 memory_guard_preserves_cache_and_pressure_distinction 准备 samples[1]['memory_max'] 场景数据
        samples[1]["memory_max"] = 1200
    # 依据 defect 区分处理路径，保证 test_memory_guard_preserves_cache_and_pressure_distinction 只执行适用分支
    elif defect == "missing":
        # 通过 samples[索引].pop 维护 test_memory_guard_preserves_cache_and_pressure_distinction 的阶段集合，使后续成员处理基于最新状态
        samples[1].pop("inactive_file")
    # 依据 defect 区分处理路径，保证 test_memory_guard_preserves_cache_and_pressure_distinction 只执行适用分支
    if defect in {"budget", "missing"}:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 memory_guard_preserves_cache_and_pressure_distinction 通过
        with pytest.raises(ValueError):
            # 调用 memory_guard 完成 test_memory_guard_preserves_cache_and_pressure_distinction 此阶段的边界操作
            memory_guard(samples)
        # 在 test_memory_guard_preserves_cache_and_pressure_distinction 此路径结束处理，避免落入后续不适用的操作
        return
    # 保留 result 的实际执行结果，供 memory_guard_preserves_cache_and_pressure_distinction 核对行为
    result = memory_guard(samples)
    # 核对 result 满足 memory_guard_preserves_cache_and_pressure_distinction 的预期契约
    assert result["memory_peak_bytes"] == 950
    # 核对 result、defect 满足 memory_guard_preserves_cache_and_pressure_distinction 的预期契约
    assert result["memory_within_budget"] is (defect is None)
