"""Plan and evaluate checklist 03 admission limits without changing application defaults."""

# Reuse the established arrival, SLO and source contracts; only the preparation slot limit varies.
from __future__ import annotations

# 装配 argparse 依赖，使 performance_admission 使用标准接口完成其职责
import argparse

# 装配 defaultdict 依赖，使 performance_admission 使用标准接口完成其职责
from collections import defaultdict

# 装配 json 依赖，使 performance_admission 使用标准接口完成其职责
import json

# 装配 math 依赖，使 performance_admission 使用标准接口完成其职责
import math

# 装配 Path 依赖，使 performance_admission 使用标准接口完成其职责
from pathlib import Path

# 装配 Any 依赖，使 performance_admission 使用标准接口完成其职责
from typing import Any

# 复用共享边界 tools.performance_baseline，避免在本模块复制其规则
from tools.performance_baseline import EVIDENCE_FIELDS, build_plan, capture_source, digest, validate_result


# These input protections are fixed across every candidate, independent of SSE lifetime.
LIMITS = (8, 12, 16)
# 为 performance_admission 固定 FIXED_INPUT 的成员与顺序，后续处理以此集合为边界
FIXED_INPUT = {
    "REQUEST_MODEL_MAX_BYTES": 4 * 1024 * 1024,
    "REQUEST_BODY_MAX_BUFFERED_BYTES": 128 * 1024 * 1024,
    "REQUEST_BODY_TIMEOUT_SECONDS": 30,
}
# 为 performance_admission 固定 METRICS 的成员与顺序，后续处理以此集合为边界
METRICS = (
    "content_ttft_p99_seconds",
    "success_extra_p95_seconds",
    "cpu_seconds_per_success",
    "memory_peak_bytes",
    "working_set_peak_bytes",
    "pool_wait_mean_seconds",
    "row_lock_ms_per_success",
)


def memory_guard(samples: list[dict[str, Any]]) -> dict[str, Any]:
    """Separate recorded total memory from a conservative working-set estimate and actual pressure."""
    # Kernel memory.current includes file cache. Inactive file pages are only a reclaim candidate, not free RAM.
    # Keep all dirty/writeback pages in the estimate; OOM and PSI remain independent mandatory guards.
    # Reference: https://docs.kernel.org/admin-guide/cgroup-v2.html#memory-interface-files
    if len(samples) < 2:
        # 终止 memory_guard 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("memory_guard_requires_bracketing_samples")
    # 为 memory_guard 固定 required 的成员与顺序，后续处理以此集合为边界
    required = (
        "at_unix",
        "memory_bytes",
        "memory_max",
        "inactive_file",
        "file_dirty",
        "file_writeback",
        "oom",
        "oom_kill",
        "psi_full_usec",
    )
    # 用 any、sample、samples、key、required 守住此处前置约束，不满足合法路径时立即拒绝继续
    if any(
        not isinstance(sample.get(key), (int, float)) or not math.isfinite(sample[key]) or sample[key] < 0
        for sample in samples
        for key in required
    ):
        # 终止 memory_guard 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("memory_guard_invalid_sample")
    # 为 memory_guard 固定 (first, last) 的成员与顺序，后续处理以此集合为边界
    first, last = samples[0], samples[-1]
    # 保存 elapsed 的阶段状态，供 memory_guard 后续判断与输出复用
    elapsed = last["at_unix"] - first["at_unix"]
    # 用 elapsed、any、sample、samples、first 守住此处前置约束，不满足合法路径时立即拒绝继续
    if elapsed <= 0 or any(sample["memory_max"] != first["memory_max"] for sample in samples):
        # 终止 memory_guard 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("memory_guard_changed_budget_or_time")
    # This is explicitly an estimate. Do not subtract active cache, dirty pages, kernel memory or slab.
    estimates = [
        max(
            0,
            sample["memory_bytes"] - max(0, sample["inactive_file"] - sample["file_dirty"] - sample["file_writeback"]),
        )
        for sample in samples
    ]
    # 保存 pressure 的阶段状态，供 memory_guard 后续判断与输出复用
    pressure = (last["psi_full_usec"] - first["psi_full_usec"]) / 1e6 / elapsed
    # 按查询约定提取 clean，让后续逻辑区分空结果和实际记录
    clean = all(sample["oom"] == first["oom"] and sample["oom_kill"] == first["oom_kill"] for sample in samples)
    # 将 pressure、max、estimates、clean、all 交还调用方，作为 memory_guard 的处理结果
    return {
        "memory_peak_bytes": max(sample["memory_bytes"] for sample in samples),
        "working_set_peak_bytes": max(estimates),
        "memory_full_stall_fraction": pressure,
        "memory_within_budget": clean
        and 0 <= pressure < 0.01
        and max(estimates) < 0.9 * first["memory_max"]
        and all(sample["memory_bytes"] <= sample["memory_max"] for sample in samples),
    }


def admission_plan(seeds: list[int], users: list[int], seconds: float) -> dict[str, Any]:
    """Pair mixed/10 Hz/unique-key independent runs and uninterrupted ramps across three limits."""
    # 经 build_plan 取得 original，供 admission_plan 后续步骤使用
    original = build_plan(seeds, users, seconds)
    # 为 admission_plan 固定 runs 的成员与顺序，后续处理以此集合为边界
    runs = []
    # 逐轮处理 original，使 admission_plan 按声明的范围推进
    for run in original["runs"]:
        # Stream length, event density, user cap and client behavior stay identical within a comparison.
        if (run["model"], run["event_hz"], run["idempotency"]) != ("mixed", 10, "unique"):
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 保存 offset 的阶段状态，供 admission_plan 后续判断与输出复用
        offset = seeds.index(run["seed"]) % len(LIMITS)
        # 保存 order 的阶段状态，供 admission_plan 后续判断与输出复用
        order = LIMITS[offset:] + LIMITS[:offset]
        # 逐轮处理 order，使 admission_plan 按声明的范围推进
        for limit in order:
            # 通过 runs.append 维护 admission_plan 的阶段集合，使后续成员处理基于最新状态
            runs.append({**run, "input_limit": limit, "run_id": f"{run['run_id']}-input{limit}"})
    # 将 original、FIXED_INPUT、runs、sum、run 交还调用方，作为 admission_plan 的处理结果
    return {
        **original,
        "kind": "performance_admission_03",
        "workers": 3,
        "fixed_input": FIXED_INPUT,
        "runs": runs,
        "minimum_send_hours": sum(run["seconds_per_step"] * len(run["users"]) for run in runs) / 3600,
        "decision_policy": "keep 8 unless all formal pairs pass SLO, reduce BodyBusy and show no measured regression",
    }


def reconcile_early_rejections(
    result: dict[str, Any], snapshot: dict[str, Any], early: list[dict[str, Any]], pending: int
) -> dict[str, Any]:
    """Certify pre-auth input rejection only from its exact finished, nonbillable audit entry."""

    # Late import keeps planning independent of database credentials and application settings.
    from tools.performance_audit import reconcile

    # 经 defaultdict 取得 by_trace，供 reconcile_early_rejections 后续步骤使用
    by_trace: dict[str, list[dict[str, Any]]] = defaultdict(list)
    # 逐轮处理 early，使 reconcile_early_rejections 按声明的范围推进
    for fact in early:
        # 通过 by_trace[索引].append 维护 reconcile_early_rejections 的阶段集合，使后续成员处理基于最新状态
        by_trace[fact["trace_hash"]].append(fact)
    # 为 reconcile_early_rejections 固定 (remaining, proven, queued_rejections) 的成员与顺序，后续处理以此集合为边界
    remaining, proven, queued_rejections = [], 0, 0
    # 逐轮处理 result，使 reconcile_early_rejections 按声明的范围推进
    for row in result["rows"]:
        # 经 by_trace.get 取得 matches，供 reconcile_early_rejections 后续步骤使用
        matches = by_trace.get(row.get("trace_hash"), [])
        # 保存 fact 的阶段状态，供 reconcile_early_rejections 后续判断与输出复用
        fact = matches[0] if len(matches) == 1 else {}
        # Never exempt an unrecorded, truncated, authenticated or otherwise unexplained failure from reconciliation.
        if (
            row.get("disposition") == "sent"
            and row.get("status") == 429
            and not row.get("strict_success")
            and len(matches) == 1
            and fact.get("http_status") == 429
            and fact.get("audit_finished")
            and fact.get("audit_status") == "rejected"
            and fact.get("enterprise_id") is None
            and fact.get("request_id") is None
            and fact.get("complete")
            and not fact.get("truncated")
            and fact.get("code") in {"REQUEST_BODY_BUSY", "REQUEST_INPUT_QUEUE_FULL", "REQUEST_INPUT_QUEUE_TIMEOUT"}
        ):
            # Queue errors remain failures in the SLO denominator; this verifies only their lack of billing.
            row["error_code"] = fact["code"]
            # 推进 proven 的累计状态，让后续判定包含本轮处理结果
            proven += int(fact["code"] == "REQUEST_BODY_BUSY")
            # 推进 queued_rejections 的累计状态，让后续判定包含本轮处理结果
            queued_rejections += int(fact["code"] != "REQUEST_BODY_BUSY")
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 通过 remaining.append 维护 reconcile_early_rejections 的阶段集合，使后续成员处理基于最新状态
            remaining.append(row)
    # 经 reconcile 取得 checked，供 reconcile_early_rejections 后续步骤使用
    checked = reconcile({**result, "rows": remaining}, snapshot)
    # Pending anonymous arrivals remain a durability failure even when successful tenant requests have drained.
    checked["queue_drained"] = checked["queue_drained"] and pending == 0
    # 将 checked、proven、queued_rejections、pending 交还调用方，作为 reconcile_early_rejections 的处理结果
    return {
        **checked,
        "verified_bodybusy_rejections": proven,
        "verified_input_queue_rejections": queued_rejections,
        "anonymous_audit_pending": pending,
    }


def case_issues(bundle: dict[str, Any], run: dict[str, Any], result: dict[str, Any]) -> list[str]:
    """Require actual worker/config/resource evidence in addition to HTTP and financial correctness."""
    # 保存 plan 的阶段状态，供 case_issues 后续判断与输出复用
    plan = bundle["plans"][run["plan_id"]]
    # 经 validate_result 取得 issues，供 case_issues 后续步骤使用
    issues = validate_result(run, result, plan["sha256"], len(plan["events"]))
    # A requested value is not evidence that restarted workers actually used it.
    if result.get("input_limit") != run["input_limit"]:
        # 通过 issues.append 维护 case_issues 的阶段集合，使后续成员处理基于最新状态
        issues.append("mismatch:input_limit")
    # 经 result.get 取得 runtime，供 case_issues 后续步骤使用
    runtime = result.get("runtime_config", {})
    # 依据 any、value、runtime.get、key、FIXED_INPUT.items 区分处理路径，保证 case_issues 只执行适用分支
    if any(runtime.get(key) != value for key, value in FIXED_INPUT.items()):
        # 通过 issues.append 维护 case_issues 的阶段集合，使后续成员处理基于最新状态
        issues.append("mismatch:input_protection")
    # 依据 runtime.get、run 区分处理路径，保证 case_issues 只执行适用分支
    if runtime.get("workers") != 3 or runtime.get("REQUEST_BODY_MAX_CONCURRENT") != run["input_limit"]:
        # 通过 issues.append 维护 case_issues 的阶段集合，使后续成员处理基于最新状态
        issues.append("mismatch:worker_configuration")
    # 依据 result.get 区分处理路径，保证 case_issues 只执行适用分支
    if not result.get("comparison_config_sha256"):
        # 通过 issues.append 维护 case_issues 的阶段集合，使后续成员处理基于最新状态
        issues.append("missing:comparison_config_sha256")
    # 依据 result.get、digest、bundle.get 区分处理路径，保证 case_issues 只执行适用分支
    if result.get("code_snapshot_sha256") != digest(bundle.get("source", {})):
        # 通过 issues.append 维护 case_issues 的阶段集合，使后续成员处理基于最新状态
        issues.append("mismatch:source")
    # 经 result.get 取得 workers，供 case_issues 后续步骤使用
    workers = result.get("worker_metrics", [])
    # 依据 len、workers、worker.get 区分处理路径，保证 case_issues 只执行适用分支
    if len(workers) != 3 or len({worker.get("pid") for worker in workers}) != 3:
        # 通过 issues.append 维护 case_issues 的阶段集合，使后续成员处理基于最新状态
        issues.append("missing:three_distinct_workers")
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # Counter deltas bracket the complete sending/drain interval; resets or missing baselines are invalid.
        for worker in workers:
            # 依据 worker.get、run、FIXED_INPUT 区分处理路径，保证 case_issues 只执行适用分支
            if (
                worker.get("limit") != run["input_limit"]
                or worker.get("byte_limit") != FIXED_INPUT["REQUEST_BODY_MAX_BUFFERED_BYTES"]
            ):
                # 通过 issues.append 维护 case_issues 的阶段集合，使后续成员处理基于最新状态
                issues.append("mismatch:observed_worker_limit")
            # 逐轮处理 此处限定的输入，使 case_issues 按声明的范围推进
            for name in ("acquired", "busy", "peak_active", "peak_reserved_bytes"):
                # 经 worker.get 取得 value，供 case_issues 后续步骤使用
                value = worker.get(name)
                # 依据 isinstance、value、bool、int 区分处理路径，保证 case_issues 只执行适用分支
                if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                    # 通过 issues.append 维护 case_issues 的阶段集合，使后续成员处理基于最新状态
                    issues.append(f"missing_or_invalid:worker_{name}")
    # 经 result.get 取得 metrics，供 case_issues 后续步骤使用
    metrics = result.get("admission_metrics", {})
    # All synthetic POSTs either acquire input or hit this exact fail-fast boundary; missing deltas cannot pass.
    if workers and all(
        isinstance(worker.get("busy"), int) and isinstance(worker.get("acquired"), int) for worker in workers
    ):
        # 依据 sum、metrics.get、worker、workers 区分处理路径，保证 case_issues 只执行适用分支
        if sum(worker["busy"] for worker in workers) != metrics.get("body_busy"):
            # 通过 issues.append 维护 case_issues 的阶段集合，使后续成员处理基于最新状态
            issues.append("mismatch:bodybusy_count")
        # 依据 sum、result.get、worker、workers 区分处理路径，保证 case_issues 只执行适用分支
        if sum(worker["busy"] + worker["acquired"] for worker in workers) != result.get("sent"):
            # 通过 issues.append 维护 case_issues 的阶段集合，使后续成员处理基于最新状态
            issues.append("mismatch:input_count_conservation")
    # 逐轮处理 METRICS，使 case_issues 按声明的范围推进
    for name in (*METRICS, "body_busy", "deadlocks_delta", "unknown_usage"):
        # 经 metrics.get 取得 value，供 case_issues 后续步骤使用
        value = metrics.get(name)
        # 依据 isinstance、value、bool、math.isfinite、int 区分处理路径，保证 case_issues 只执行适用分支
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or value < 0:
            # 通过 issues.append 维护 case_issues 的阶段集合，使后续成员处理基于最新状态
            issues.append(f"missing_or_invalid:{name}")
    # More admission must never hide liabilities, new deadlocks or memory exhaustion behind successful HTTP.
    if metrics.get("unknown_usage") != 0 or metrics.get("deadlocks_delta") != 0:
        # 通过 issues.append 维护 case_issues 的阶段集合，使后续成员处理基于最新状态
        issues.append("unsafe:database_outcome")
    # 依据 result.get 区分处理路径，保证 case_issues 只执行适用分支
    if result.get("memory_within_budget") is not True:
        # 通过 issues.append 维护 case_issues 的阶段集合，使后续成员处理基于最新状态
        issues.append("unsafe:memory_budget")
    # 将 sorted、set、issues 交还调用方，作为 case_issues 的处理结果
    return sorted(set(issues))


def compare(bundle: dict[str, Any], results: list[dict[str, Any]]) -> dict[str, Any]:
    """Prefer the smallest limit and refuse promotion on missing, incomparable or worse evidence."""
    # 按此处筛选与映射规则准备 by_id，限定后续处理的数据范围
    by_id = {result["run_id"]: result for result in results}
    # 按此处筛选与映射规则准备 expected，限定后续处理的数据范围
    expected = {run["run_id"] for run in bundle["runs"]}
    # 为 compare 固定 issues 的成员与顺序，后续处理以此集合为边界
    issues = []
    # 依据 expected、len、by_id、results、set 区分处理路径，保证 compare 只执行适用分支
    if len(by_id) != len(results) or set(by_id) != expected:
        # 通过 issues.append 维护 compare 的阶段集合，使后续成员处理基于最新状态
        issues.append("incomplete_or_duplicate_matrix")
    # 依据 bundle.get 区分处理路径，保证 compare 只执行适用分支
    if not bundle.get("formal_eligible"):
        # 通过 issues.append 维护 compare 的阶段集合，使后续成员处理基于最新状态
        issues.append("pilot_not_formal_acceptance")
    # 经 defaultdict 取得 groups，供 compare 后续步骤使用
    groups: dict[str, dict[int, dict[str, Any]]] = defaultdict(dict)
    # 为 compare 固定 cases 的成员与顺序，后续处理以此集合为边界
    cases = []
    # Full effective config differs intentionally; its normalized fingerprint must differ only by input limit.
    stable_fields = tuple(name for name in EVIDENCE_FIELDS if name != "effective_config_sha256")
    # 经 set 取得 fingerprints，供 compare 后续步骤使用
    fingerprints = set()
    # 逐轮处理 bundle，使 compare 按声明的范围推进
    for run in bundle["runs"]:
        # 经 by_id.get 取得 result，供 compare 后续步骤使用
        result = by_id.get(run["run_id"], {})
        # 经 case_issues 取得 found，供 compare 后续步骤使用
        found = case_issues(bundle, run, result)
        # 通过 cases.append 维护 compare 的阶段集合，使后续成员处理基于最新状态
        cases.append({"run_id": run["run_id"], "issues": found})
        # 依据 found 区分处理路径，保证 compare 只执行适用分支
        if found:
            # 通过 issues.append 维护 compare 的阶段集合，使后续成员处理基于最新状态
            issues.append("invalid_case:" + run["run_id"])
        # 通过 fingerprints.add 维护 compare 的阶段集合，使后续成员处理基于最新状态
        fingerprints.add(digest({name: result.get(name) for name in (*stable_fields, "comparison_config_sha256")}))
        # 保存 groups[run['plan_id']][run['input_limit']] 的阶段状态，供 compare 后续判断与输出复用
        groups[run["plan_id"]][run["input_limit"]] = result
    # 依据 len、fingerprints 区分处理路径，保证 compare 只执行适用分支
    if len(fingerprints) != 1:
        # 通过 issues.append 维护 compare 的阶段集合，使后续成员处理基于最新状态
        issues.append("uncontrolled_environment_change")
    # 为 compare 固定 candidates 的成员与顺序，后续处理以此集合为边界
    candidates = []
    # 逐轮处理 LIMITS，使 compare 按声明的范围推进
    for limit in LIMITS[1:]:
        # 为 compare 固定 reasons 的成员与顺序，后续处理以此集合为边界
        reasons = []
        # 保存 reduced 的阶段状态，供 compare 后续判断与输出复用
        reduced = False
        # 逐轮处理 groups.values，使 compare 按声明的范围推进
        for group in groups.values():
            # 经 group[索引].get 取得 baseline，供 compare 后续步骤使用
            baseline = group[8].get("admission_metrics", {})
            # 经 group[索引].get 取得 candidate，供 compare 后续步骤使用
            candidate = group[limit].get("admission_metrics", {})
            # Compare all paired cohorts. Zero baseline rejections cannot demonstrate a benefit from extra slots.
            if any(
                not isinstance(values.get(name), (int, float)) or not math.isfinite(values[name])
                for values in (baseline, candidate)
                for name in (*METRICS, "body_busy")
            ):
                # 通过 reasons.append 维护 compare 的阶段集合，使后续成员处理基于最新状态
                reasons.append("missing_metrics")
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 依据 candidate、baseline 区分处理路径，保证 compare 只执行适用分支
            if candidate["body_busy"] > baseline["body_busy"]:
                # 通过 reasons.append 维护 compare 的阶段集合，使后续成员处理基于最新状态
                reasons.append("body_busy_increased")
            # 保存 reduced 的阶段状态，供 compare 后续判断与输出复用
            reduced = reduced or candidate["body_busy"] < baseline["body_busy"]
            # 通过 reasons.extend 维护 compare 的阶段集合，使后续成员处理基于最新状态
            reasons.extend("increased:" + name for name in METRICS if candidate[name] > baseline[name])
            # A good overall ramp percentile must not hide a slower individual cohort below the absolute SLO.
            for old, new in zip(group[8].get("phases", []), group[limit].get("phases", []), strict=False):
                # 依据 new.get、math.inf、old.get 区分处理路径，保证 compare 只执行适用分支
                if new.get("content_ttft_p99_seconds", math.inf) > old.get("content_ttft_p99_seconds", 0):
                    # 通过 reasons.append 维护 compare 的阶段集合，使后续成员处理基于最新状态
                    reasons.append("increased:ramp_cohort_ttft")
        # 依据 reduced 区分处理路径，保证 compare 只执行适用分支
        if not reduced:
            # 通过 reasons.append 维护 compare 的阶段集合，使后续成员处理基于最新状态
            reasons.append("no_demonstrated_bodybusy_reduction")
        # 通过 candidates.append 维护 compare 的阶段集合，使后续成员处理基于最新状态
        candidates.append({"limit": limit, "eligible": not issues and not reasons, "reasons": sorted(set(reasons))})
    # Strict comparisons are deliberately conservative: a noisy or incomplete run retains 8, not a guessed gain.
    selected = next((candidate["limit"] for candidate in candidates if candidate["eligible"]), 8)
    # 将 selected、candidates、cases、expected、issues 交还调用方，作为 compare 的处理结果
    return {
        "complete": set(by_id) == expected,
        "formal_valid": not issues,
        "recommended_limit": selected,
        "issues": sorted(set(issues)),
        "candidates": candidates,
        "cases": cases,
    }


def main() -> None:
    """Write a private plan or evaluate saved measurements; never alter services or database state."""
    # 经 argparse.ArgumentParser 取得 parser，供 main 后续步骤使用
    parser = argparse.ArgumentParser(description=__doc__)
    # 经 parser.add_subparsers 取得 commands，供 main 后续步骤使用
    commands = parser.add_subparsers(dest="command", required=True)
    # 经 commands.add_parser 取得 plan，供 main 后续步骤使用
    plan = commands.add_parser("plan")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    plan.add_argument("--output", type=Path, required=True)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    plan.add_argument("--seeds", nargs="+", type=int, default=[20261004, 20261005, 20261006])
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    plan.add_argument("--users", nargs="+", type=int, default=[25, 30, 32])
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    plan.add_argument("--seconds", type=float, default=600)
    # 经 commands.add_parser 取得 check，供 main 后续步骤使用
    check = commands.add_parser("compare")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    check.add_argument("manifest", type=Path)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    check.add_argument("results", type=Path)
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args()
    # 依据 args.command 区分处理路径，保证 main 只执行适用分支
    if args.command == "plan":
        # 经 admission_plan 取得 bundle，供 main 后续步骤使用
        bundle = admission_plan(args.seeds, args.users, args.seconds)
        # 经 capture_source 取得 bundle['source']，供 main 后续步骤使用
        bundle["source"] = capture_source(args.output)
        # 通过 BinOp.write_text 交付 main 的输出，使调用方或后续步骤取得结果
        (args.output / "manifest.json").write_text(json.dumps(bundle, indent=2), encoding="utf-8")
        # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
        print(json.dumps({"runs": len(bundle["runs"]), "minimum_send_hours": bundle["minimum_send_hours"]}))
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
        print(
            json.dumps(compare(json.loads(args.manifest.read_text()), json.loads(args.results.read_text())), indent=2)
        )


# Importing the planner has no deployment, network or filesystem side effects.
if __name__ == "__main__":
    # 调用 main 完成 performance_admission 此阶段的边界操作
    main()
