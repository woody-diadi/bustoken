"""Run the complete release gate with disposable native services on hosted Ubuntu."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 argparse 依赖，使 github_actions 使用标准接口完成其职责
import argparse

# 装配 json 依赖，使 github_actions 使用标准接口完成其职责
import json

# 装配 os 依赖，使 github_actions 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 github_actions 使用标准接口完成其职责
from pathlib import Path

# 装配 subprocess 依赖，使 github_actions 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 github_actions 使用标准接口完成其职责
import sys

# 装配 Any 依赖，使 github_actions 使用标准接口完成其职责
from typing import Any

# 构造仅指向本次受控实例的测试 URL，不读取部署连接或拼接口令。
from sqlalchemy.engine import URL


# 直接执行脚本和 pytest 导入均使用同一应用根目录。
if str(Path(__file__).resolve().parents[1]) not in sys.path:
    # 调用 sys.path.insert 完成 github_actions 此阶段的边界操作
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# 复用共享边界 test.support.recovery_mysql，避免在本模块复制其规则
from test.support.recovery_mysql import owned_mysql

# 复用共享边界 test.support.redis_server，避免在本模块复制其规则
from test.support.redis_server import owned_redis

# 复用共享边界 tools.release_check，避免在本模块复制其规则
from tools.release_check import test_outcome

# 复用共享边界 tools.release_support，避免在本模块复制其规则
from tools.release_support import ROOT, write_json


# 本次受影响的历史升级、导出和专用 MySQL 夹具先验证；完整套件仍必须执行。
FOCUSED_TESTS = (
    "test/integration/test_approval_step_mysql.py",
    "test/integration/test_content_integrity_mysql.py",
    "test/integration/test_content_review_usage_mysql.py",
    "test/integration/test_request_audit_mysql.py",
    "test/integration/test_usage_export_mysql.py",
    "test/integration/test_database_cancellation_mysql.py",
    "test/integration/test_provider_cap_policy_batch_mysql.py",
    "test/integration/test_gateway_response_cleanup_mysql.py",
    "test/integration/test_local_provider_listing_batch_mysql.py",
    "test/integration/test_routing_validation_batch_mysql.py",
)


def public_summary(report: dict[str, Any], exit_code: int) -> dict[str, Any]:
    """Export aggregate results without raw logs, source contents or service credentials."""
    # 使用白名单重新构造公开字段，不能直接上传完整 manifest、JUnit 或日志。
    tests = report.get("tests", {})
    # 将 exit_code、report.get(…).get、report.get、name、check 交还调用方，作为 public_summary 的处理结果
    return {
        "passed": exit_code == 0 and report.get("full_validation_passed") is True,
        "exit_code": exit_code,
        "commit": report.get("candidate", {}).get("head"),
        "source_sha256": report.get("candidate", {}).get("source_sha256"),
        "sources_unchanged": report.get("sources_unchanged", False),
        "checks": [
            {"name": check["name"], "exit_code": check["exit_code"], "seconds": check["seconds"]}
            for check in report.get("checks", [])
        ],
        "tests": {name: tests.get(name) for name in ("tests", "passed", "failures")},
        "skipped_tests": [case["id"] for case in tests.get("skipped", [])],
        "unexpected_skips": [case["id"] for case in tests.get("unexpected_skips", [])],
        "coverage_percent": report.get("coverage_percent"),
        "deferred_environment_acceptance": "docs/operations/beta-acceptance.md",
    }


def run(output: Path, summary_path: Path, *, focused: bool = False) -> int:
    """Keep setup, validation and cleanup failures visible in the GitHub job result."""
    # 防止 CI 专用入口误用部署机的现有服务；本地开发继续使用 tools/release_check.py。
    if not sys.platform.startswith("linux") or os.environ.get("GITHUB_ACTIONS") != "true":
        # 终止 run 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("this entry point requires GitHub Actions on Ubuntu")
    # 用 os.environ.get 守住此处前置约束，不满足合法路径时立即拒绝继续
    if os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        # 终止 run 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("this entry point requires a GitHub-hosted runner")

    # 为 run 固定 report 的成员与顺序，后续处理以此集合为边界
    report: dict[str, Any] = {}
    # 保存 exit_code 的阶段状态，供 run 后续判断与输出复用
    exit_code = 1
    # 保存 error_type 的阶段状态，供 run 后续判断与输出复用
    error_type: str | None = None
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 两个上下文只管理自己启动的进程，测试结束或子命令失败都执行同一清理路径。
        with owned_mysql("BUSTOKEN_CI_MYSQL_PASSWORD") as database, owned_redis() as cache:
            # 专用测试会创建临时 schema，必须继续限制在已验证的 IPv4 回环实例。
            if database.host != "127.0.0.1":
                # 终止 run 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError("CI test database must use the owned IPv4 loopback instance")
            # 经 URL.create(…).render_as_string 取得 mysql_test_url，供 run 后续步骤使用
            mysql_test_url = URL.create(
                "mysql+aiomysql",
                username=database.user,
                host=database.host,
                port=database.port,
            ).render_as_string(hide_password=False)
            # 经 dict 取得 env，供 run 后续步骤使用
            env = dict(
                os.environ,
                DEBUG="true",
                PYTHONUTF8="1",
                MYSQL_HOST=database.host,
                MYSQL_PORT=str(database.port),
                MYSQL_USER=database.user,
                MYSQL_PASSWORD="",
                MYSQL_DB="bustoken_ci",
                REDIS_HOST="127.0.0.1",
                REDIS_PORT=str(cache.port),
                REDIS_PASSWORD=cache.password,
                REDIS_DB="0",
                BUSTOKEN_R05_SYSTEMD_OOM="0",
                # 这两组真实 MySQL 测试显式启用，不能以缺少配置的 skip 冒充通过。
                RUN_MYSQL_CLEANUP_TESTS="1",
                RUN_ISOLATED_MYSQL="1",
                BUSTOKEN_RUN_MYSQL_SCHEMA_TEST="1",
                # 使用生产依赖已锁定的 aiomysql，避免专用夹具导入未安装的驱动。
                PY11_CAP_BATCH_MYSQL_URL=mysql_test_url,
                PY0204_MYSQL_URL=mysql_test_url,
                PY11_LOCAL_LIST_MYSQL_URL=mysql_test_url,
                PY11_ROUTING_MYSQL_URL=mysql_test_url,
            )
            # 预检先覆盖本次已知失败，原始完整门禁仍在随后独立执行。
            if focused:
                # 调用 output.mkdir 完成 run 此阶段的边界操作
                output.mkdir(parents=True, exist_ok=False)
                # 原始测试输出只保留在临时 runner；控制台不输出连接详情或断言值。
                with (output / "backend.log").open("w", encoding="utf-8") as log:
                    # 经 subprocess.run 取得 process，供 run 后续步骤使用
                    process = subprocess.run(
                        [
                            sys.executable,
                            "-m",
                            "pytest",
                            *FOCUSED_TESTS,
                            "-q",
                            "-o",
                            "addopts=",
                            f"--junitxml={output / 'backend.xml'}",
                        ],
                        cwd=ROOT,
                        env=env,
                        check=False,
                        stdout=log,
                        stderr=subprocess.STDOUT,
                        timeout=1800,
                    )
                # 退出码、非空 JUnit 和意外 skip 共同决定预检；不能替代完整覆盖率门禁。
                outcome = test_outcome(output / "backend.xml")
                # 保存 exit_code 的阶段状态，供 run 后续判断与输出复用
                exit_code = process.returncode
                # 为 run 固定 report 的成员与顺序，后续处理以此集合为边界
                report = {"tests": outcome, "focused_validation_passed": exit_code == 0 and outcome["valid"]}
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 只把隔离服务交给现有完整门禁，不启动应用部署、不传入服务器凭据。
                process = subprocess.run(
                    [sys.executable, "tools/release_check.py", "--require-clean", "--output", str(output)],
                    cwd=ROOT,
                    env=env,
                    check=False,
                )
                # 保存 exit_code 的阶段状态，供 run 后续判断与输出复用
                exit_code = process.returncode
                # 恢复 report 的结构化输入，后续逻辑只处理解析后的数据形状
                report = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception as error:
        # 初始化、证据读取及退出清理失败一律使流水线失败；终端不输出异常中的连接详情。
        exit_code = 1
        # 保存 error_type 的阶段状态，供 run 后续判断与输出复用
        error_type = type(error).__name__
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 成功与失败都保留小型摘要，原始证据只留在本次临时 runner 的忽略目录。
        summary = public_summary(report, exit_code)
        # 依据 focused 区分处理路径，保证 run 只执行适用分支
        if focused:
            # 只发布预检计数并显式标记范围，不把局部通过称为完整发布通过。
            summary = {
                "passed": exit_code == 0 and report.get("focused_validation_passed") is True,
                "scope": "focused-regressions",
                "full_validation_passed": False,
                "tests": {key: report.get("tests", {}).get(key) for key in ("tests", "passed", "failures")},
                "unexpected_skip_count": len(report.get("tests", {}).get("unexpected_skips", [])),
            }
        # 保存 summary['runner_error_type'] 的阶段状态，供 run 后续判断与输出复用
        summary["runner_error_type"] = error_type
        # 调用 write_json 完成 run 此阶段的边界操作
        write_json(summary_path, summary)
        # 通过 print 交付 run 的输出，使调用方或后续步骤取得结果
        print(json.dumps(summary, ensure_ascii=False), flush=True)
        # 依据 destination、os.environ.get 区分处理路径，保证 run 只执行适用分支
        if destination := os.environ.get("GITHUB_STEP_SUMMARY"):
            # 把资源使用限定在 Path(destination).open('a', encoding='utf-8') 内，退出时交还上下文管理器收尾
            with Path(destination).open("a", encoding="utf-8") as stream:
                # 通过 stream.write 交付 run 的输出，使调用方或后续步骤取得结果
                stream.write("## Ubuntu release checks\n\n~~~json\n")
                # 通过 stream.write 交付 run 的输出，使调用方或后续步骤取得结果
                stream.write(json.dumps(summary, ensure_ascii=False, indent=2))
                # 通过 stream.write 交付 run 的输出，使调用方或后续步骤取得结果
                stream.write("\n~~~\n")
    # 将 summary 交还调用方，作为 run 的处理结果
    return 0 if summary["passed"] else 1


def main() -> int:
    """Use predictable ignored paths so the workflow can collect only the public summary."""
    # release_check 拒绝复用旧证据目录，每次 GitHub job 使用新的检出目录。
    parser = argparse.ArgumentParser(description=__doc__)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--focused", action="store_true")
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args()
    # 保存 evidence 的阶段状态，供 main 后续判断与输出复用
    evidence = ROOT / "var/local-hardening"
    # 根据 args.focused 识别可提前完成的路径，避免继续执行后续步骤
    if args.focused:
        # 将 run、evidence 交还调用方，作为 main 的处理结果
        return run(evidence / "github-focused", evidence / "github-focused-summary.json", focused=True)
    # 将 run、evidence 交还调用方，作为 main 的处理结果
    return run(evidence / "github-release", evidence / "github-summary.json")


# 用 __name__ 守住此处前置约束，不满足合法路径时立即拒绝继续
if __name__ == "__main__":
    # 终止 github_actions 此条失败路径，将异常交给调用方决定后续处理
    raise SystemExit(main())
