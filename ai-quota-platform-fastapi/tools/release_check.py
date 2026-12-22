"""One local/CI entry point for candidate validation and traceable release evidence."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 argparse 依赖，使 release_check 使用标准接口完成其职责
import argparse

# 装配 UTC, datetime 依赖，使 release_check 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 json 依赖，使 release_check 使用标准接口完成其职责
import json

# 装配 os 依赖，使 release_check 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 release_check 使用标准接口完成其职责
from pathlib import Path

# 装配 shutil 依赖，使 release_check 使用标准接口完成其职责
import shutil

# 装配 subprocess 依赖，使 release_check 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 release_check 使用标准接口完成其职责
import sys

# 装配 time 依赖，使 release_check 使用标准接口完成其职责
import time

# 装配 Any 依赖，使 release_check 使用标准接口完成其职责
from typing import Any

# 装配 ET 依赖，使 release_check 使用标准接口完成其职责
import xml.etree.ElementTree as ET


# 依据 sys.path、str、Path(…).resolve(…).parents、Path(…).resolve、Path 区分处理路径，保证 release_check 只执行适用分支
if str(Path(__file__).resolve().parents[1]) not in sys.path:
    # 调用 sys.path.insert 完成 release_check 此阶段的边界操作
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# 复用共享边界 tools.release_support，避免在本模块复制其规则
from tools.release_support import ROOT, digest, source_snapshot, timestamp, write_json


# systemd/cgroup 的真实部署演练不在托管 CI 中强行启动；POSIX 权限用例必须在 Linux 运行。
POSIX_PERMISSION_TEST = "test.unit.test_credential_config.test_posix_secret_file_requires_owner_only_permissions"
# 保存 SYSTEMD_OOM_TEST 的阶段状态，供 release_check 后续判断与输出复用
SYSTEMD_OOM_TEST = "test.integration.test_capacity_recovery.test_linux_oom_restart_preserves_single_settlement"


def allowed_test_skips(*, platform: str | None = None, systemd_oom: bool | None = None) -> set[str]:
    """Allow only unavailable platform checks and the explicitly deferred host exercise."""
    # 启用真实 Linux OOM 验收后不得再把该用例的 skip 当作通过。
    platform = sys.platform if platform is None else platform
    # 保存 systemd_oom 的阶段状态，供 allowed_test_skips 后续判断与输出复用
    systemd_oom = os.environ.get("BUSTOKEN_R05_SYSTEMD_OOM") == "1" if systemd_oom is None else systemd_oom
    # 保存 allowed 的阶段状态，供 allowed_test_skips 后续判断与输出复用
    allowed = {POSIX_PERMISSION_TEST} if platform == "win32" else set()
    # 依据 systemd_oom、platform.startswith 区分处理路径，保证 allowed_test_skips 只执行适用分支
    if not platform.startswith("linux") or not systemd_oom:
        # 通过 allowed.add 维护 allowed_test_skips 的阶段集合，使后续成员处理基于最新状态
        allowed.add(SYSTEMD_OOM_TEST)
    # 将 allowed 交还调用方，作为 allowed_test_skips 的处理结果
    return allowed


def test_outcome(path: Path) -> dict[str, Any]:
    """Read actual JUnit cases; missing, failed or unexpectedly skipped tests cannot pass."""
    # 不能仅凭 pytest 退出码或空报告宣布完整回归通过。
    tree = ET.parse(path)
    # 经 list 取得 cases，供 test_outcome 后续步骤使用
    cases = list(tree.iter("testcase"))
    # 为 test_outcome 固定 skipped 的成员与顺序，后续处理以此集合为边界
    skipped = []
    # 保存 failures 的阶段状态，供 test_outcome 后续判断与输出复用
    failures = 0
    # 逐轮处理 cases，使 test_outcome 按声明的范围推进
    for case in cases:
        # 依据 case.find 区分处理路径，保证 test_outcome 只执行适用分支
        if case.find("failure") is not None or case.find("error") is not None:
            # 推进 failures 的累计状态，让后续判定包含本轮处理结果
            failures += 1
        # 经 case.find 取得 skip，供 test_outcome 后续步骤使用
        skip = case.find("skipped")
        # 依据 skip 区分处理路径，保证 test_outcome 只执行适用分支
        if skip is not None:
            # 通过 skipped.append 维护 test_outcome 的阶段集合，使后续成员处理基于最新状态
            skipped.append({"id": case.get("classname", "") + "." + case.get("name", ""),
                            "reason": skip.get("message", "")})
    # 经 allowed_test_skips 取得 allowed，供 test_outcome 后续步骤使用
    allowed = allowed_test_skips()
    # 按此处筛选与映射规则准备 unexpected，限定后续处理的数据范围
    unexpected = [case for case in skipped if case["id"] not in allowed]
    # 将 failures、skipped、unexpected、len、cases 交还调用方，作为 test_outcome 的处理结果
    return {"tests": len(cases), "passed": len(cases) - len(skipped) - failures, "failures": failures,
            "skipped": skipped, "unexpected_skips": unexpected, "valid": bool(cases) and failures == 0 and not unexpected}


def commands(output: Path, *, full: bool) -> list[tuple[str, Path, list[str]]]:
    """Keep one portable command list for developer workstations and CI agents."""
    # 不自动安装或升级依赖；安装固定锁是显式准备步骤。
    python = sys.executable
    # 保存 node 的阶段状态，供 commands 后续判断与输出复用
    node = shutil.which("node") or "node"
    # 为 commands 固定 checks 的成员与顺序，后续处理以此集合为边界
    checks = [
        ("dependencies", ROOT, [python, "-m", "app.dependencies", "--dev", "--strict", "--json"]),
        ("pip-check", ROOT, [python, "-m", "pip", "check"]),
        # 版本与 SQL 清单必须在后续构建前一致；贡献检查另传已审核 base-ref 核验补丁递增。
        ("release-version", ROOT, [python, "tools/check_release_version.py"]),
        ("node-locks", ROOT, [python, "tools/audit_dependencies.py", "--check-installed"]),
        ("ruff", ROOT, [python, "-m", "ruff", "check", "app", "tools/release_support.py",
                       "tools/release_check.py", "tools/audit_source.py", "tools/audit_dependencies.py",
                       "tools/build_distribution.py", "tools/verify_distribution.py",
                       "tools/check_compiled_distribution.py",
                       "ci/github_actions.py", "test/support/recovery_mysql.py", "test/support/redis_server.py"]),
        ("mypy", ROOT, [python, "-m", "mypy", "app"]),
        ("schema", ROOT, [python, "tools/render_schema.py", "--check"]),
        ("seeds", ROOT, [python, "tools/validate_seed_sql.py"]),
        ("fullstack", ROOT, [python, "tools/validate_fullstack_release.py"]),
        ("tool-tests", ROOT, [python, "-m", "pytest", "test/unit/test_release_hardening_tools.py", "test/unit/test_github_actions.py", "test/unit/test_compiled_distribution.py", "test/unit/test_release_version.py", "-q", "-o", "addopts="]),
        ("frontend", ROOT / "frontend", [node, "scripts/run-smoke.mjs"]),
        ("frontend-build", ROOT / "frontend", [node, "node_modules/vite/bin/vite.js", "build"]),
        ("browser", ROOT / "frontend", [node, "scripts/browser-roles.mjs"]),
        ("docs", ROOT / "docs", [node, "build.mjs", "--check"]),
        ("flowcharts", ROOT / "docs/flowcharts", [node, "render.mjs", "--check"]),
        ("source-audit", ROOT, [python, "tools/audit_source.py", "--output", str(output / "source-audit.json")]),
        ("dependency-audit", ROOT, [python, "tools/audit_dependencies.py", "--output", str(output / "dependencies")]),
    ]
    # 依据 full 区分处理路径，保证 commands 只执行适用分支
    if full:
        # 通过 checks.append 维护 commands 的阶段集合，使后续成员处理基于最新状态
        checks.append(("backend", ROOT, [
            python, "-m", "pytest", "test/unit", "test/integration", "-q", "-o", "addopts=",
            "--cov=app", f"--cov-report=json:{output / 'coverage.json'}",
            f"--cov-report=xml:{output / 'coverage.xml'}", "--cov-report=term", "--cov-fail-under=80",
            f"--junitxml={output / 'backend.xml'}",
        ]))
    # 将 checks 交还调用方，作为 commands 的处理结果
    return checks


def run_checks(output: Path, *, full: bool, require_clean: bool = False) -> dict[str, Any]:
    """Execute every selected gate and bind its exit status to the exact candidate."""
    # 每次建立新的证据目录，拒绝混用上一次成功日志。
    output.mkdir(parents=True, exist_ok=False)
    # 经 source_snapshot 取得 before，供 run_checks 后续步骤使用
    before = source_snapshot()
    # 为 run_checks 固定 report 的成员与顺序，后续处理以此集合为边界
    report: dict[str, Any] = {"started_at": timestamp(), "mode": "full" if full else "quick",
                              "candidate": before, "checks": [], "passed": False}
    # 依据 require_clean、before 区分处理路径，保证 run_checks 只执行适用分支
    if require_clean and before["dirty"]:
        # 保存 report['error'] 的阶段状态，供 run_checks 后续判断与输出复用
        report["error"] = "A clean committed candidate was requested but the worktree is dirty"
        # 调用 write_json 完成 run_checks 此阶段的边界操作
        write_json(output / "manifest.json", report)
        # 将 report 交还调用方，作为 run_checks 的处理结果
        return report
    # 经 dict 取得 env，供 run_checks 后续步骤使用
    env = dict(os.environ, PYTHON=sys.executable, PYTHONUTF8="1")
    # Ubuntu 和开发机均执行隔离 MySQL 回归，缺少依赖必须失败而不是静默跳过。
    env.update(RUN_ISOLATED_MYSQL="1", BUSTOKEN_RUN_MYSQL_SCHEMA_TEST="1")
    # 依据 os.name 区分处理路径，保证 run_checks 只执行适用分支
    if os.name == "nt":
        # 保存 edge 的阶段状态，供 run_checks 后续判断与输出复用
        edge = Path(os.environ.get("PROGRAMFILES(X86)", "")) / "Microsoft/Edge/Application/msedge.exe"
        # 依据 edge.is_file 区分处理路径，保证 run_checks 只执行适用分支
        if edge.is_file():
            # 通过 env.setdefault 维护 run_checks 的阶段集合，使后续成员处理基于最新状态
            env.setdefault("FLOWCHART_BROWSER", str(edge))
    # 经 str 取得 env['COVERAGE_FILE']，供 run_checks 后续步骤使用
    env["COVERAGE_FILE"] = str(output / ".coverage")
    # 逐轮处理 commands、output、full，使 run_checks 按声明的范围推进
    for name, cwd, args in commands(output, full=full):
        # 为 started 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
        started = time.monotonic()
        # 通过 print 交付 run_checks 的输出，使调用方或后续步骤取得结果
        print(f"Running {name}", flush=True)
        # 保存 log_path 的阶段状态，供 run_checks 后续判断与输出复用
        log_path = output / f"{name}.log"
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 把资源使用限定在 log_path.open('w', encoding='utf-8') 内，退出时交还上下文管理器收尾
            with log_path.open("w", encoding="utf-8") as log:
                # 经 subprocess.run 取得 process，供 run_checks 后续步骤使用
                process = subprocess.run(args, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT,
                                         timeout=7200 if name == "backend" else 900, check=False)
            # 保存 code 的阶段状态，供 run_checks 后续判断与输出复用
            code = process.returncode
        # 捕获此处列出的异常，按该分支的规则处理失败
        except (OSError, subprocess.TimeoutExpired) as error:
            # 失败类型进入记录，不把包含主机配置的异常正文输出到公共终端。
            code = -1
            # 把资源使用限定在 log_path.open('a', encoding='utf-8') 内，退出时交还上下文管理器收尾
            with log_path.open("a", encoding="utf-8") as log:
                # 通过 log.write 交付 run_checks 的输出，使调用方或后续步骤取得结果
                log.write("\n" + type(error).__name__ + "\n")
        # 通过 report[索引].append 维护 run_checks 的阶段集合，使后续成员处理基于最新状态
        report["checks"].append({"name": name, "exit_code": code, "seconds": round(time.monotonic() - started, 2),
                                 "log": log_path.name, "log_sha256": digest(log_path.read_bytes())})
        # 调用 write_json 完成 run_checks 此阶段的边界操作
        write_json(output / "manifest.json", report)
    # 经 source_snapshot 取得 after，供 run_checks 后续步骤使用
    after = source_snapshot()
    # 保存 report['sources_unchanged'] 的阶段状态，供 run_checks 后续判断与输出复用
    report["sources_unchanged"] = before["files"] == after["files"]
    # 经 timestamp 取得 report['finished_at']，供 run_checks 后续步骤使用
    report["finished_at"] = timestamp()
    # 按查询约定提取 successful，让后续逻辑区分空结果和实际记录
    successful = all(check["exit_code"] == 0 for check in report["checks"])
    # 依据 full 区分处理路径，保证 run_checks 只执行适用分支
    if full:
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 经 test_outcome 取得 report['tests']，供 run_checks 后续步骤使用
            report["tests"] = test_outcome(output / "backend.xml")
            # 恢复 coverage 的结构化输入，后续逻辑只处理解析后的数据形状
            coverage = json.loads((output / "coverage.json").read_text(encoding="utf-8"))
            # 保存 report['coverage_percent'] 的阶段状态，供 run_checks 后续判断与输出复用
            report["coverage_percent"] = coverage["totals"]["percent_covered"]
            # 保存 successful 的阶段状态，供 run_checks 后续判断与输出复用
            successful = successful and report["tests"]["valid"] and report["coverage_percent"] >= 80
        # 捕获此处列出的异常，按该分支的规则处理失败
        except (OSError, ValueError, KeyError, ET.ParseError) as error:
            # 保存 report['evidence_error'] 的阶段状态，供 run_checks 后续判断与输出复用
            report["evidence_error"] = type(error).__name__
            # 保存 successful 的阶段状态，供 run_checks 后续判断与输出复用
            successful = False
    # 快速检查通过不等同完整发布通过；字段明确区分。
    report["passed"] = successful and report["sources_unchanged"]
    # 保存 report['full_validation_passed'] 的阶段状态，供 run_checks 后续判断与输出复用
    report["full_validation_passed"] = full and report["passed"]
    # 保存 report['deferred_environment_acceptance'] 的阶段状态，供 run_checks 后续判断与输出复用
    report["deferred_environment_acceptance"] = "docs/operations/beta-acceptance.md"
    # 调用 write_json 完成 run_checks 此阶段的边界操作
    write_json(output / "manifest.json", report)
    # 将 report 交还调用方，作为 run_checks 的处理结果
    return report


def main() -> int:
    """Run full checks by default; quick mode deliberately omits full backend coverage."""
    # CLI 只检查和生成本地证据，不发布、提交、推送或部署。
    parser = argparse.ArgumentParser(description=__doc__)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--quick", action="store_true", help="validate all other gates without claiming full regression")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--require-clean", action="store_true")
    # 保存 default 的阶段状态，供 main 后续判断与输出复用
    default = ROOT / "var/local-hardening" / ("release-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ"))
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--output", type=Path, default=default)
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args()
    # 经 run_checks 取得 report，供 main 后续步骤使用
    report = run_checks(args.output.resolve(), full=not args.quick, require_clean=args.require_clean)
    # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
    print(json.dumps({"passed": report["passed"], "full_validation_passed": report.get("full_validation_passed", False),
                      "manifest": str(args.output / "manifest.json")}))
    # 将 report 交还调用方，作为 main 的处理结果
    return 0 if report["passed"] else 1


# 用 __name__ 守住此处前置约束，不满足合法路径时立即拒绝继续
if __name__ == "__main__":
    # 终止 release_check 此条失败路径，将异常交给调用方决定后续处理
    raise SystemExit(main())
