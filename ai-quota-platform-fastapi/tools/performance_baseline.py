"""Create reproducible 01 matrices and reject incomparable/incomplete benchmark evidence.

Run `python -m tools.performance_baseline plan --output test/report/performance-01`.
This tool creates a protocol bundle; it does not deploy, seed databases or send traffic.
"""

# The protocol is independent of the application, its credentials and optional diagnostics.
from __future__ import annotations

# 装配 argparse 依赖，使 performance_baseline 使用标准接口完成其职责
import argparse

# 装配 hashlib 依赖，使 performance_baseline 使用标准接口完成其职责
import hashlib

# 装配 itertools 依赖，使 performance_baseline 使用标准接口完成其职责
import itertools

# 装配 json 依赖，使 performance_baseline 使用标准接口完成其职责
import json

# 装配 math 依赖，使 performance_baseline 使用标准接口完成其职责
import math

# 装配 Path 依赖，使 performance_baseline 使用标准接口完成其职责
from pathlib import Path

# 装配 random 依赖，使 performance_baseline 使用标准接口完成其职责
import random

# 装配 subprocess 依赖，使 performance_baseline 使用标准接口完成其职责
import subprocess

# 装配 Any, cast 依赖，使 performance_baseline 使用标准接口完成其职责
from typing import Any, cast


# Paired runs freeze every axis except duration/event density/idempotency/trajectory.
MODELS = ("fixed12", "mixed")
# 为 performance_baseline 固定 HERTZ 的成员与顺序，后续处理以此集合为边界
HERTZ = (1, 10)
# 为 performance_baseline 固定 IDEMPOTENCY 的成员与顺序，后续处理以此集合为边界
IDEMPOTENCY = ("absent", "unique")
# 为 performance_baseline 固定 EVIDENCE_FIELDS 的成员与顺序，后续处理以此集合为边界
EVIDENCE_FIELDS = (
    "code_snapshot_sha256",
    "effective_config_sha256",
    "dataset_snapshot_sha256",
    "resource_scope_sha256",
    "key_scope_sha256",
    "network_path",
    "warmup_seconds",
    "cache_condition",
)


def digest(value: Any) -> str:
    """Hash canonical JSON so paired plans and results can be compared byte-independently."""
    # Reject NaN: non-finite measurements cannot become valid evidence.
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def schedule(seed: int, users: int, seconds: float) -> list[dict[str, Any]]:
    """Generate a common open-loop plan with independent arrival and duration random streams."""
    # Conditional exponential(scale=2), [0.5,10], Binomial(5,0.2); no completion-dependent refill.
    arrivals, durations = random.Random(f"arrivals:{seed}"), random.Random(f"durations:{seed}")
    # 为 schedule 固定 events 的成员与顺序，后续处理以此集合为边界
    events: list[dict[str, Any]] = []
    # 逐轮处理 range、users，使 schedule 按声明的范围推进
    for user in range(users):
        # 保存 at 的阶段状态，供 schedule 后续判断与输出复用
        at = 0.0
        # 逐轮处理 此处限定的输入，使 schedule 按声明的范围推进
        while True:
            # 保存 at 的阶段状态，供 schedule 后续判断与输出复用
            at = at - 2 * math.log(math.exp(-0.5 / 2) - arrivals.random() * (math.exp(-0.5 / 2) - math.exp(-10 / 2)))
            # 依据 at、seconds 区分处理路径，保证 schedule 只执行适用分支
            if at >= seconds:
                # 结束当前循环，继续执行循环后的步骤
                break
            # 逐轮处理 range、sum、_、arrivals.random，使 schedule 按声明的范围推进
            for _ in range(sum(arrivals.random() < 0.2 for _ in range(5))):
                # Draw the mixed duration even for fixed runs, keeping arrival plans identical across the matrix.
                draw = durations.random()
                # 保存 (low, high) 的阶段状态，供 schedule 后续判断与输出复用
                low, high = (2, 5) if draw < 0.5 else (8, 15) if draw < 0.9 else (30, 60)
                # 通过 events.append 维护 schedule 的阶段集合，使后续成员处理基于最新状态
                events.append(
                    {"at_seconds": round(at, 6), "user": user, "mixed_seconds": round(durations.uniform(low, high), 6)}
                )
    # Stable ties retain the original draw order; drivers enforce the five-in-flight cap at dispatch time.
    return sorted(events, key=lambda event: event["at_seconds"])


def build_plan(seeds: list[int], users: list[int], seconds: float) -> dict[str, Any]:
    """Describe independent steps and continuous ramps without resetting in-flight work."""
    # Refuse degenerate inputs before allocating potentially large demand schedules.
    if len(set(seeds)) != len(seeds) or not seeds or len(seeds) > 20:
        # 终止 build_plan 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("provide 1..20 distinct seeds")
    # 用 users、sorted、set 守住此处前置约束，不满足合法路径时立即拒绝继续
    if users != sorted(set(users)) or not users or users[0] < 1 or users[-1] > 200:
        # 终止 build_plan 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("users must be strictly increasing in 1..200")
    # 用 math.isfinite、seconds 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not math.isfinite(seconds) or not 0 < seconds <= 3600:
        # 终止 build_plan 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("seconds must be finite and in (0,3600]")
    # 为 build_plan 固定 plans 的成员与顺序，后续处理以此集合为边界
    plans: dict[str, Any] = {}
    # 为 build_plan 固定 runs 的成员与顺序，后续处理以此集合为边界
    runs: list[dict[str, Any]] = []
    # 逐轮处理 seeds，使 build_plan 按声明的范围推进
    for seed in seeds:
        # One long schedule is shared across all variants; user activation is filtered at each phase boundary.
        demand = schedule(seed, users[-1], seconds * len(users))
        # 按此处筛选与映射规则准备 continuous，限定后续处理的数据范围
        continuous = [
            event for event in demand if event["user"] < users[min(int(event["at_seconds"] / seconds), len(users) - 1)]
        ]
        # 逐轮处理 此处限定的输入，使 build_plan 按声明的范围推进
        for trajectory in ("independent", "continuous"):
            # 保存 groups 的阶段状态，供 build_plan 后续判断与输出复用
            groups = [[size] for size in users] if trajectory == "independent" else [users]
            # 逐轮处理 groups，使 build_plan 按声明的范围推进
            for steps in groups:
                # 保存 selected 的阶段状态，供 build_plan 后续判断与输出复用
                selected = (
                    [event for event in demand if event["at_seconds"] < seconds and event["user"] < steps[0]]
                    if trajectory == "independent"
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else continuous
                )
                # 保存 plan_id 的阶段状态，供 build_plan 后续判断与输出复用
                plan_id = f"s{seed}-{trajectory}-{'-'.join(map(str, steps))}"
                # 为 build_plan 固定 plans[plan_id] 的成员与顺序，后续处理以此集合为边界
                plans[plan_id] = {"sha256": digest(selected), "events": selected}
                # 逐轮处理 itertools.product、MODELS、HERTZ、IDEMPOTENCY，使 build_plan 按声明的范围推进
                for model, hz, idempotency in itertools.product(MODELS, HERTZ, IDEMPOTENCY):
                    # 通过 runs.append 维护 build_plan 的阶段集合，使后续成员处理基于最新状态
                    runs.append(
                        {
                            "run_id": f"{plan_id}-{model}-{hz}hz-{idempotency}",
                            "plan_id": plan_id,
                            "seed": seed,
                            "trajectory": trajectory,
                            "users": steps,
                            "model": model,
                            "event_hz": hz,
                            "idempotency": idempotency,
                            "seconds_per_step": seconds,
                            "user_cap": 5,
                            "drain": "after_each_run_only",
                            "warmup_in_measurement": False,
                        }
                    )
    # 将 seeds、runs、plans、list、EVIDENCE_FIELDS 交还调用方，作为 build_plan 的处理结果
    return {
        "schema_version": 1,
        "status": "planned_not_measured",
        "seeds": seeds,
        "runs": runs,
        "plans": plans,
        "formal_eligible": len(seeds) >= 3 and seconds >= 600 and len(users) >= 2,
        "arrival_model": "conditional_exponential_scale2_[0.5,10]; binomial(5,0.2); open_loop_no_refill",
        "protocol_note": "New controlled arrival protocol. Original reports, including completion refill, remain separate.",
        "mixed_model": "0.5*uniform(2,5)+0.4*uniform(8,15)+0.1*uniform(30,60)",
        "required_evidence": list(EVIDENCE_FIELDS),
        "minimum_send_hours": sum(run["seconds_per_step"] * len(run["users"]) for run in runs) / 3600,
    }


def capture_source(output: Path) -> dict[str, Any]:
    """Save HEAD, full tracked patch and non-ignored untracked source in a private output directory."""
    # Git runs read-only; output must be ignored so it cannot recursively include its own evidence bundle.
    root = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())
    # 经 output.resolve(…).relative_to 取得 relative，供 capture_source 后续步骤使用
    relative = output.resolve().relative_to(root.resolve())
    # 用 subprocess.run(…).returncode、subprocess.run、root、str、relative 守住此处前置约束，不满足合法路径时立即拒绝继续
    if subprocess.run(["git", "check-ignore", "-q", str(relative / "manifest.json")], cwd=root).returncode != 0:
        # 终止 capture_source 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("output must be inside an ignored repository directory")
    # 经 subprocess.check_output 取得 patch，供 capture_source 后续步骤使用
    patch = subprocess.check_output(["git", "diff", "HEAD", "--binary", "--no-ext-diff"], cwd=root)
    # Include untracked source in a separate archive; ignored credentials and build artifacts stay excluded.
    names = (
        subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard", "-z"], cwd=root)
        .decode()
        .split("\0")
    )
    # 为 capture_source 固定 untracked 的成员与顺序，后续处理以此集合为边界
    untracked = {}
    # 逐轮处理 filter、names，使 capture_source 按声明的范围推进
    for name in filter(None, names):
        # 保存 path 的阶段状态，供 capture_source 后续判断与输出复用
        path = root / name
        # 用 path.is_symlink、path.is_file 守住此处前置约束，不满足合法路径时立即拒绝继续
        if path.is_symlink() or not path.is_file():
            # 终止 capture_source 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("untracked evidence must contain regular files")
        # 经 path.read_bytes(…).hex 取得 untracked[name]，供 capture_source 后续步骤使用
        untracked[name] = path.read_bytes().hex()
    # 调用 output.mkdir 完成 capture_source 此阶段的边界操作
    output.mkdir(parents=True, exist_ok=False)
    # 通过 BinOp.write_bytes 交付 capture_source 的输出，使调用方或后续步骤取得结果
    (output / "worktree.patch").write_bytes(patch)
    # 通过 BinOp.write_text 交付 capture_source 的输出，使调用方或后续步骤取得结果
    (output / "untracked.json").write_text(json.dumps(untracked), encoding="utf-8")
    # 经 subprocess.check_output(…).strip 取得 head，供 capture_source 后续步骤使用
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    # 将 head、hashlib.sha256(…).hexdigest、digest、untracked、has… 交还调用方，作为 capture_source 的处理结果
    return {"commit": head, "patch_sha256": hashlib.sha256(patch).hexdigest(), "untracked_sha256": digest(untracked)}


def queued_latency_issues(result: dict[str, Any]) -> list[str]:
    """Allow twenty-second first content only for requests with measured server queue admission."""
    # Missing per-request evidence cannot be repaired by changing an aggregate latency threshold.
    rows = result.get("rows")
    # 根据 isinstance、rows、list 识别可提前完成的路径，避免继续执行后续步骤
    if not isinstance(rows, list):
        # 将 此分支约定的值 交还调用方，作为 queued_latency_issues 的处理结果
        return ["missing:queue_latency_rows"]
    # 按此处筛选与映射规则准备 successes，限定后续处理的数据范围
    successes = [row for row in rows if row.get("disposition") == "sent" and row.get("strict_success") is True]
    # 根据 successes、len、result.get 识别可提前完成的路径，避免继续执行后续步骤
    if not successes or len(successes) != result.get("strict_success"):
        # 将 此分支约定的值 交还调用方，作为 queued_latency_issues 的处理结果
        return ["mismatch:queue_latency_successes"]
    # 经 set 取得 issues，供 queued_latency_issues 后续步骤使用
    issues: set[str] = set()
    # 为 queued_latency_issues 固定 nonqueued 的成员与顺序，后续处理以此集合为边界
    nonqueued: list[float] = []
    # 逐轮处理 successes，使 queued_latency_issues 按声明的范围推进
    for row in successes:
        # Boolean queue metadata and finite end-to-end content time are both mandatory.
        queued, latency = row.get("input_queued"), row.get("content_ttft_seconds")
        # 依据 bool、isinstance、latency、type、queued 区分处理路径，保证 queued_latency_issues 只执行适用分支
        if type(queued) is not bool or not isinstance(latency, (int, float)) or isinstance(latency, bool):
            # 通过 issues.add 维护 queued_latency_issues 的阶段集合，使后续成员处理基于最新状态
            issues.add("missing:queue_latency_evidence")
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 依据 latency、math.isfinite 区分处理路径，保证 queued_latency_issues 只执行适用分支
        if not math.isfinite(latency) or latency < 0:
            # 通过 issues.add 维护 queued_latency_issues 的阶段集合，使后续成员处理基于最新状态
            issues.add("invalid:queue_content_latency")
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 依据 queued 区分处理路径，保证 queued_latency_issues 只执行适用分支
        if queued:
            # Queue duration is corroborating evidence; it never resets or reduces the twenty-second clock.
            wait = row.get("queue_wait_seconds")
            # 依据 isinstance、wait、bool、math.isfinite、latency 区分处理路径，保证 queued_latency_issues 只执行适用分支
            if (
                not isinstance(wait, (int, float))
                or isinstance(wait, bool)
                or not math.isfinite(wait)
                or wait < 0
                or wait > latency + 0.001
            ):
                # 通过 issues.add 维护 queued_latency_issues 的阶段集合，使后续成员处理基于最新状态
                issues.add("invalid:queue_wait_evidence")
            # 依据 latency 区分处理路径，保证 queued_latency_issues 只执行适用分支
            if latency > 20:
                # 通过 issues.add 维护 queued_latency_issues 的阶段集合，使后续成员处理基于最新状态
                issues.add("slo:queued_content_ttft_20_seconds")
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 通过 nonqueued.append 维护 queued_latency_issues 的阶段集合，使后续成员处理基于最新状态
            nonqueued.append(float(latency))
    # Requests that never queued retain the original five-second p99 objective.
    if nonqueued and sorted(nonqueued)[math.ceil(len(nonqueued) * 0.99) - 1] >= 5:
        # 通过 issues.add 维护 queued_latency_issues 的阶段集合，使后续成员处理基于最新状态
        issues.add("slo:nonqueued_content_ttft_p99_seconds")
    # 将 sorted、issues 交还调用方，作为 queued_latency_issues 的处理结果
    return sorted(issues)


def validate_result(
    run: dict[str, Any],
    result: dict[str, Any],
    demand_hash: str,
    demand_count: int | None = None,
) -> list[str]:
    """Check evidence completeness and the original model's SLO; do not manufacture missing measurements."""
    # 为 validate_result 固定 issues 的成员与顺序，后续处理以此集合为边界
    issues = []
    # A result must name the precise plan, including idempotency and continuous/independent trajectory.
    for name in ("run_id", "seed", "trajectory", "model", "event_hz", "idempotency", "users", "user_cap"):
        # 依据 result.get、name、run 区分处理路径，保证 validate_result 只执行适用分支
        if result.get(name) != run[name]:
            # 通过 issues.append 维护 validate_result 的阶段集合，使后续成员处理基于最新状态
            issues.append(f"mismatch:{name}")
    # 依据 demand_hash、result.get 区分处理路径，保证 validate_result 只执行适用分支
    if result.get("demand_sha256") != demand_hash:
        # 通过 issues.append 维护 validate_result 的阶段集合，使后续成员处理基于最新状态
        issues.append("mismatch:demand_sha256")
    # 逐轮处理 EVIDENCE_FIELDS，使 validate_result 按声明的范围推进
    for name in EVIDENCE_FIELDS:
        # 依据 result.get、name 区分处理路径，保证 validate_result 只执行适用分支
        if result.get(name) is None or result.get(name) == "":
            # 通过 issues.append 维护 validate_result 的阶段集合，使后续成员处理基于最新状态
            issues.append(f"missing:{name}")
    # Require all demand dispositions, including driver-side misses; sent success cannot hide skipped users.
    counts = [
        result.get(key) for key in ("demand", "user_cap_skipped", "driver_skipped", "sent", "strict_success", "errors")
    ]
    # 按查询约定提取 valid_counts，让后续逻辑区分空结果和实际记录
    valid_counts = all(isinstance(value, int) and not isinstance(value, bool) and value >= 0 for value in counts)
    # 依据 valid_counts 区分处理路径，保证 validate_result 只执行适用分支
    if not valid_counts:
        # 通过 issues.append 维护 validate_result 的阶段集合，使后续成员处理基于最新状态
        issues.append("invalid:counts")
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 经 cast 取得 (demand, capped, driver, sent, success, errors)，供 validate_result 后续步骤使用
        demand, capped, driver, sent, success, errors = cast(list[int], counts)
        # A reported denominator must also match the immutable saved demand schedule.
        if demand_count is not None and demand != demand_count:
            # 通过 issues.append 维护 validate_result 的阶段集合，使后续成员处理基于最新状态
            issues.append("mismatch:demand_count")
        # 依据 demand、sent、success、errors、capped 区分处理路径，保证 validate_result 只执行适用分支
        if demand != capped + driver + sent or sent != success + errors or demand == 0 or sent == 0:
            # 通过 issues.append 维护 validate_result 的阶段集合，使后续成员处理基于最新状态
            issues.append("invalid:count_conservation")
        # 依据 driver 区分处理路径，保证 validate_result 只执行适用分支
        if driver:
            # 通过 issues.append 维护 validate_result 的阶段集合，使后续成员处理基于最新状态
            issues.append("driver_failed_to_offer_plan")
        # 依据 run、success、max、demand 区分处理路径，保证 validate_result 只执行适用分支
        if run["model"] == "fixed12" and success / max(demand, 1) < 0.99:
            # 通过 issues.append 维护 validate_result 的阶段集合，使后续成员处理基于最新状态
            issues.append("slo:strict_success_over_demand")
        # 依据 run、errors、max、sent 区分处理路径，保证 validate_result 只执行适用分支
        if run["model"] == "mixed" and errors / max(sent, 1) >= 0.05:
            # 通过 issues.append 维护 validate_result 的阶段集合，使后续成员处理基于最新状态
            issues.append("slo:errors_over_sent")
    # Client EOF is not settlement or durable audit; each must be independently verified after drain.
    for name in ("natural_drain", "billing_verified", "terminal_audit_verified", "liability_cleared", "queue_drained"):
        # 依据 result.get、name 区分处理路径，保证 validate_result 只执行适用分支
        if result.get(name) is not True:
            # 通过 issues.append 维护 validate_result 的阶段集合，使后续成员处理基于最新状态
            issues.append(f"unverified:{name}")
    # 保存 expected_seconds 的阶段状态，供 validate_result 后续判断与输出复用
    expected_seconds = run["seconds_per_step"] * len(run["users"])
    # 经 result.get 取得 window，供 validate_result 后续步骤使用
    window = result.get("send_window_seconds")
    # 依据 isinstance、window、bool、expected_seconds、math.isfinite 区分处理路径，保证 validate_result 只执行适用分支
    if (
        not isinstance(window, (int, float))
        or isinstance(window, bool)
        or not math.isfinite(window)
        or window < expected_seconds
    ):
        # 通过 issues.append 维护 validate_result 的阶段集合，使后续成员处理基于最新状态
        issues.append("shortened_send_window")
    # 保存 thresholds 的阶段状态，供 validate_result 后续判断与输出复用
    thresholds = (
        {"ttfb_p95_seconds": 5, "full_p95_seconds": 17}
        if run["model"] == "fixed12"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else {"content_ttft_p99_seconds": 5, "full_p95_seconds": 60}
    )
    # The explicitly selected queue policy changes only first-content eligibility, never other safety/SLO gates.
    queued_policy = run.get("queue_policy") == "bounded_input_v1" and run["model"] == "mixed"
    # 依据 queued_policy 区分处理路径，保证 validate_result 只执行适用分支
    if queued_policy:
        # 通过 issues.extend 维护 validate_result 的阶段集合，使后续成员处理基于最新状态
        issues.extend(queued_latency_issues(result))
    # 逐轮处理 thresholds.items，使 validate_result 按声明的范围推进
    for name, limit in thresholds.items():
        # 依据 queued_policy、name 区分处理路径，保证 validate_result 只执行适用分支
        if queued_policy and name == "content_ttft_p99_seconds":
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 经 result.get 取得 value，供 validate_result 后续步骤使用
        value = result.get(name)
        # 依据 isinstance、value、bool、math.isfinite、int 区分处理路径，保证 validate_result 只执行适用分支
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or value < 0:
            # 通过 issues.append 维护 validate_result 的阶段集合，使后续成员处理基于最新状态
            issues.append(f"missing_or_invalid:{name}")
        # 依据 value、limit、run 区分处理路径，保证 validate_result 只执行适用分支
        elif value > limit or (run["model"] == "mixed" and value == limit):
            # 通过 issues.append 维护 validate_result 的阶段集合，使后续成员处理基于最新状态
            issues.append(f"slo:{name}")
    # Continuous ramps require phase/cohort evidence: a good average must not conceal a failing step.
    if run["trajectory"] == "continuous":
        # 经 result.get 取得 phases，供 validate_result 后续步骤使用
        phases = result.get("phases", [])
        # 依据 isinstance、phases、list、len、run 区分处理路径，保证 validate_result 只执行适用分支
        if not isinstance(phases, list) or len(phases) != len(run["users"]):
            # 通过 issues.append 维护 validate_result 的阶段集合，使后续成员处理基于最新状态
            issues.append("missing:continuous_phase_evidence")
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # Each cohort must carry its own counts and latency samples; global averages cannot fill missing phases.
            phase_fields = {
                "demand",
                "user_cap_skipped",
                "driver_skipped",
                "sent",
                "strict_success",
                "errors",
                "send_window_seconds",
                *thresholds,
            }
            # 逐轮处理 zip、phases、run，使 validate_result 按声明的范围推进
            for size, phase in zip(run["users"], phases, strict=True):
                # 依据 phase_fields、isinstance、phase、dict、phase.keys 区分处理路径，保证 validate_result 只执行适用分支
                if not isinstance(phase, dict) or phase_fields - phase.keys() or phase.get("users") != [size]:
                    # 通过 issues.append 维护 validate_result 的阶段集合，使后续成员处理基于最新状态
                    issues.append(f"phase:{size}:missing_cohort_evidence")
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
                # 为 validate_result 固定 phase_run 的成员与顺序，后续处理以此集合为边界
                phase_run = {**run, "trajectory": "independent", "users": [size]}
                # Global drain verification applies after the last phase; phase cohorts still need separate metrics.
                phase_result = (
                    {**result, **phase, "trajectory": "independent", "users": [size]} if isinstance(phase, dict) else {}
                )
                # 经 validate_result 取得 phase_issues，供 validate_result 后续步骤使用
                phase_issues = validate_result(phase_run, phase_result, demand_hash)
                # 通过 issues.extend 维护 validate_result 的阶段集合，使后续成员处理基于最新状态
                issues.extend(f"phase:{size}:{issue}" for issue in phase_issues)
            # Cohorts partition arrivals, even though earlier in-flight requests can complete in a later phase.
            for name in ("demand", "user_cap_skipped", "driver_skipped", "sent", "strict_success", "errors"):
                # 按此处筛选与映射规则准备 values，限定后续处理的数据范围
                values = [phase.get(name) if isinstance(phase, dict) else None for phase in phases]
                # 依据 all、value、values、isinstance、int 区分处理路径，保证 validate_result 只执行适用分支
                if not all(isinstance(value, int) and not isinstance(value, bool) for value in values):
                    # 通过 issues.append 维护 validate_result 的阶段集合，使后续成员处理基于最新状态
                    issues.append(f"phase_counts_invalid:{name}")
                # 依据 sum、result.get、name、cast、values 区分处理路径，保证 validate_result 只执行适用分支
                elif sum(cast(list[int], values)) != result.get(name):
                    # 通过 issues.append 维护 validate_result 的阶段集合，使后续成员处理基于最新状态
                    issues.append(f"phase_counts_not_conserved:{name}")
    # 将 issues 交还调用方，作为 validate_result 的处理结果
    return issues


def main() -> None:
    """Create a private planning bundle or validate a complete result collection."""
    # This CLI deliberately requires explicit files and never discovers service credentials.
    parser = argparse.ArgumentParser(description=__doc__)
    # 经 parser.add_subparsers 取得 commands，供 main 后续步骤使用
    commands = parser.add_subparsers(dest="command", required=True)
    # 经 commands.add_parser 取得 plan，供 main 后续步骤使用
    plan = commands.add_parser("plan")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    plan.add_argument("--output", required=True, type=Path)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    plan.add_argument("--seeds", nargs="+", type=int, default=[20261004, 20261005, 20261006])
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    plan.add_argument("--users", nargs="+", type=int, default=[25, 30, 32])
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    plan.add_argument("--seconds", type=float, default=600)
    # 经 commands.add_parser 取得 check，供 main 后续步骤使用
    check = commands.add_parser("validate")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    check.add_argument("manifest", type=Path)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    check.add_argument("results", type=Path)
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args()
    # 依据 args.command 区分处理路径，保证 main 只执行适用分支
    if args.command == "plan":
        # 经 build_plan 取得 bundle，供 main 后续步骤使用
        bundle = build_plan(args.seeds, args.users, args.seconds)
        # 经 capture_source 取得 bundle['source']，供 main 后续步骤使用
        bundle["source"] = capture_source(args.output)
        # 通过 BinOp.write_text 交付 main 的输出，使调用方或后续步骤取得结果
        (args.output / "manifest.json").write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")
        # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
        print(
            json.dumps(
                {
                    "runs": len(bundle["runs"]),
                    "minimum_send_hours": bundle["minimum_send_hours"],
                    "status": bundle["status"],
                }
            )
        )
        # 在 main 此路径结束处理，避免落入后续不适用的操作
        return
    # 恢复 bundle 的结构化输入，后续逻辑只处理解析后的数据形状
    bundle = json.loads(args.manifest.read_text(encoding="utf-8"))
    # 恢复 results 的结构化输入，后续逻辑只处理解析后的数据形状
    results = json.loads(args.results.read_text(encoding="utf-8"))
    # Duplicates and missing matrix cells invalidate the entire comparison.
    by_id = {item["run_id"]: item for item in results}
    # 保存 issues 的阶段状态，供 main 后续判断与输出复用
    issues = [] if len(by_id) == len(results) else ["duplicate_run_ids"]
    # 依据 by_id.keys、run、bundle 区分处理路径，保证 main 只执行适用分支
    if by_id.keys() - {run["run_id"] for run in bundle["runs"]}:
        # 通过 issues.append 维护 main 的阶段集合，使后续成员处理基于最新状态
        issues.append("unknown_run_ids")
    # 依据 bundle 区分处理路径，保证 main 只执行适用分支
    if not bundle["formal_eligible"]:
        # 通过 issues.append 维护 main 的阶段集合，使后续成员处理基于最新状态
        issues.append("matrix_not_formal_eligible")
    # 经 set 取得 evidence，供 main 后续步骤使用
    evidence = set()
    # 逐轮处理 bundle，使 main 按声明的范围推进
    for run in bundle["runs"]:
        # 经 by_id.get 取得 result，供 main 后续步骤使用
        result = by_id.get(run["run_id"], {})
        # The reported code must match this bundle, not merely agree with other potentially stale results.
        if result.get("code_snapshot_sha256") != digest(bundle["source"]):
            # 通过 issues.append 维护 main 的阶段集合，使后续成员处理基于最新状态
            issues.append(f"{run['run_id']}:mismatch:code_snapshot_sha256")
        # 保存 demand 的阶段状态，供 main 后续判断与输出复用
        demand = bundle["plans"][run["plan_id"]]
        # 通过 issues.extend 维护 main 的阶段集合，使后续成员处理基于最新状态
        issues.extend(
            f"{run['run_id']}:{issue}"
            for issue in validate_result(run, result, demand["sha256"], len(demand["events"]))
        )
        # 通过 evidence.add 维护 main 的阶段集合，使后续成员处理基于最新状态
        evidence.add(digest({key: result.get(key) for key in EVIDENCE_FIELDS}))
    # 依据 len、evidence 区分处理路径，保证 main 只执行适用分支
    if len(evidence) != 1:
        # 通过 issues.append 维护 main 的阶段集合，使后续成员处理基于最新状态
        issues.append("uncontrolled_environment_or_dataset_changes")
    # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
    print(json.dumps({"passed": not issues, "issues": issues}, ensure_ascii=False, indent=2))
    # 终止 main 此条失败路径，将异常交给调用方决定后续处理
    raise SystemExit(bool(issues))


# Importing the module cannot create files or initiate a test run.
if __name__ == "__main__":
    # 调用 main 完成 performance_baseline 此阶段的边界操作
    main()
