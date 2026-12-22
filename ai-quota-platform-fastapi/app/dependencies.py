"""Offline dependency baseline checks shared by API, Poller and the diagnostic CLI."""

# Keep bootstrap diagnostics importable even when application dependencies are missing.
from __future__ import annotations

# 装配 argparse 依赖，使 dependencies 使用标准接口完成其职责
import argparse

# 装配 asdict, dataclass, field 依赖，使 dependencies 使用标准接口完成其职责
from dataclasses import asdict, dataclass, field

# 装配 hashlib 依赖，使 dependencies 使用标准接口完成其职责
import hashlib

# 装配 metadata 依赖，使 dependencies 使用标准接口完成其职责
from importlib import metadata

# 装配 json 依赖，使 dependencies 使用标准接口完成其职责
import json

# 装配 logging 依赖，使 dependencies 使用标准接口完成其职责
import logging

# 装配 Path 依赖，使 dependencies 使用标准接口完成其职责
from pathlib import Path

# 装配 platform 依赖，使 dependencies 使用标准接口完成其职责
import platform

# 装配 re 依赖，使 dependencies 使用标准接口完成其职责
import re

# 装配 shlex 依赖，使 dependencies 使用标准接口完成其职责
import shlex

# 装配 sys 依赖，使 dependencies 使用标准接口完成其职责
import sys

# 装配 tomllib 依赖，使 dependencies 使用标准接口完成其职责
import tomllib


# Resolve from this module so services and CLI need not share the same working directory.
ROOT = Path(__file__).resolve().parents[1]
# 为 dependencies 固定 LOCKFILES 的成员与顺序，后续处理以此集合为边界
LOCKFILES = {"runtime": "requirements.txt", "dev": "requirements-dev.txt"}


@dataclass(frozen=True)
class DependencyIssue:
    """Describe one actionable baseline difference without importing the package."""

    # Missing packages and invalid baselines are errors; version drift alone is a warning.
    package: str
    # 固定 expected 的字段类型边界，供构造与后续校验保持一致
    expected: str
    # 固定 installed 的字段类型边界，供构造与后续校验保持一致
    installed: str | None
    # 保存 severity 的阶段状态，供 dependencies 后续判断与输出复用
    severity: str = "warning"


@dataclass
class DependencyReport:
    """Carry the same dependency evidence to startup logs and CLI output."""

    # The lock digest identifies dependency-only updates within the same application version.
    profile: str
    # 保存 application_version 的阶段状态，供 dependencies 后续判断与输出复用
    application_version: str = "unknown"
    # 保存 baseline 的阶段状态，供 dependencies 后续判断与输出复用
    baseline: str = "unknown"
    # 经 field 取得 python，供 dependencies 后续步骤使用
    python: str = field(default_factory=lambda: platform.python_version())
    # 保存 checked 的阶段状态，供 dependencies 后续判断与输出复用
    checked: int = 0
    # 经 field 取得 issues，供 dependencies 后续步骤使用
    issues: list[DependencyIssue] = field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        """Return whether the environment or baseline is incomplete."""

        # Version drift stays advisory unless the caller explicitly asks for strict verification.
        return any(issue.severity == "error" for issue in self.issues)

    def exit_code(self, *, strict: bool = False) -> int:
        """Return 0 for usable, 1 for strict drift, or 2 for an incomplete environment."""

        # Keep configuration errors distinguishable from a usable non-baseline installation.
        if self.has_errors:
            # 将 此分支约定的值 交还调用方，作为 exit_code 的处理结果
            return 2
        # 将 strict、self.issues 交还调用方，作为 exit_code 的处理结果
        return 1 if strict and self.issues else 0


def locked_requirements(text: str) -> list[str]:
    """Read exact hashed requirements, rejecting unsupported or unpinned lock entries."""

    # uv emits continued hash lines; strip comments only after reconstructing logical lines.
    logical = text.replace("\\\r\n", " ").replace("\\\n", " ")
    # 为 locked_requirements 固定 requirements 的成员与顺序，后续处理以此集合为边界
    requirements: list[str] = []
    # 逐轮处理 logical.splitlines，使 locked_requirements 按声明的范围推进
    for raw in logical.splitlines():
        # 经 raw.split(…)[索引].strip 取得 line，供 locked_requirements 后续步骤使用
        line = raw.split("#", 1)[0].strip()
        # 依据 line 区分处理路径，保证 locked_requirements 只执行适用分支
        if not line:
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # Install files must remain self-contained and hash checked, with no hidden includes/options.
        if not re.search(r"\s--hash=sha256:[0-9a-f]{64}(?:\s|$)", line):
            # 终止 locked_requirements 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("each lock entry must have a SHA-256 distribution hash")
        # 经 re.sub(…).strip 取得 requirement，供 locked_requirements 后续步骤使用
        requirement = re.sub(r"\s+--hash=sha256:[0-9a-f]{64}", "", line).strip()
        # 通过 requirements.append 维护 locked_requirements 的阶段集合，使后续成员处理基于最新状态
        requirements.append(requirement)
    # An empty or truncated file cannot establish a verified baseline.
    if not requirements:
        # 终止 locked_requirements 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("dependency lock is empty")
    # 将 requirements 交还调用方，作为 locked_requirements 的处理结果
    return requirements


def inspect_dependencies(*, profile: str = "runtime", root: Path = ROOT) -> DependencyReport:
    """Compare installed metadata with the bundled baseline without network or environment changes."""

    # Invalid caller input is a programming error, rather than an alternate path to read arbitrary files.
    if profile not in LOCKFILES:
        # 终止 inspect_dependencies 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError(f"unknown dependency profile: {profile}")
    # 经 DependencyReport 取得 report，供 inspect_dependencies 后续步骤使用
    report = DependencyReport(profile=profile)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:

        # packaging interprets standard Python/platform markers; do not invent a partial marker parser.
        from packaging.requirements import Requirement

        # 装配 SpecifierSet 依赖，使 inspect_dependencies 使用标准接口完成其职责
        from packaging.specifiers import SpecifierSet

        # 装配 canonicalize_name 依赖，使 inspect_dependencies 使用标准接口完成其职责
        from packaging.utils import canonicalize_name

        # 装配 Version 依赖，使 inspect_dependencies 使用标准接口完成其职责
        from packaging.version import Version

        # Read the project's existing minimum Python requirement; no device-specific interpreter pin.
        project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        # 保存 report.application_version 的阶段状态，供 inspect_dependencies 后续判断与输出复用
        report.application_version = project["version"]
        # 保存 minimum_python 的阶段状态，供 inspect_dependencies 后续判断与输出复用
        minimum_python = project["requires-python"]
        # 依据 SpecifierSet(…).contains、report.python、SpecifierSet、minimum_pyth… 区分处理路径，保证 inspect_dependencies 只执行适用分支
        if not SpecifierSet(minimum_python).contains(report.python):
            # 通过 report.issues.append 维护 inspect_dependencies 的阶段集合，使后续成员处理基于最新状态
            report.issues.append(DependencyIssue("Python", minimum_python, report.python, "error"))
        # 保存 text 的本次读取快照，后续校验以同一份输入为准
        text = (root / LOCKFILES[profile]).read_text(encoding="utf-8")
        # 保存 report.baseline 的阶段状态，供 inspect_dependencies 后续判断与输出复用
        report.baseline = hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()[:12]
        # 为 inspect_dependencies 固定 selected 的成员与顺序，后续处理以此集合为边界
        selected: dict[str, str] = {}
        # 逐轮处理 locked_requirements、text，使 inspect_dependencies 按声明的范围推进
        for line in locked_requirements(text):
            # 经 Requirement 取得 requirement，供 inspect_dependencies 后续步骤使用
            requirement = Requirement(line)
            # 经 list 取得 pins，供 inspect_dependencies 后续步骤使用
            pins = list(requirement.specifier)
            # Only exact versions are a baseline; URL, wildcard and editable dependencies need review.
            if requirement.url or len(pins) != 1 or pins[0].operator != "==" or "*" in pins[0].version:
                # 终止 inspect_dependencies 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("dependency lock must contain exact versions")
            # 依据 requirement.marker、requirement.marker.evaluate 区分处理路径，保证 inspect_dependencies 只执行适用分支
            if requirement.marker and not requirement.marker.evaluate():
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 经 str 取得 name，供 inspect_dependencies 后续步骤使用
            name = str(canonicalize_name(requirement.name))
            # 保存 expected 的阶段状态，供 inspect_dependencies 后续判断与输出复用
            expected = pins[0].version
            # Overlapping platform conditions must not silently select the last conflicting version.
            if name in selected and selected[name] != expected:
                # 终止 inspect_dependencies 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError(f"conflicting active versions for {name}")
            # 保存 selected[name] 的阶段状态，供 inspect_dependencies 后续判断与输出复用
            selected[name] = expected
        # 逐轮处理 sorted、selected.items，使 inspect_dependencies 按声明的范围推进
        for name, expected in sorted(selected.items()):
            # 推进 report.checked 的累计状态，让后续判定包含本轮处理结果
            report.checked += 1
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 经 metadata.version 取得 installed，供 inspect_dependencies 后续步骤使用
                installed = metadata.version(name)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except metadata.PackageNotFoundError:
                # 通过 report.issues.append 维护 inspect_dependencies 的阶段集合，使后续成员处理基于最新状态
                report.issues.append(DependencyIssue(name, expected, None, "error"))
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # PEP 440-equivalent spelling is accepted; newer and older deviations both remain visible.
            if Version(installed) != Version(expected):
                # 通过 report.issues.append 维护 inspect_dependencies 的阶段集合，使后续成员处理基于最新状态
                report.issues.append(DependencyIssue(name, expected, installed))
    # 捕获此处列出的异常，按该分支的规则处理失败
    except ImportError:
        # A clean machine can still get an actionable CLI result before packaging is installed.
        report.issues.append(DependencyIssue("packaging", "install the dependency lock", None, "error"))
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (OSError, ValueError, KeyError, TypeError) as error:
        # Missing/malformed deployment files cannot be reported as a successful dependency check.
        report.issues.append(
            DependencyIssue("baseline", "valid bundled lock and pyproject.toml", type(error).__name__, "error")
        )
    # 将 report 交还调用方，作为 inspect_dependencies 的处理结果
    return report


def install_command(profile: str) -> str:
    """Return an explicit manual repair command for the selected profile."""

    # Windows deployment uses PowerShell: quoted executable paths require its call operator.
    lock = str(ROOT / LOCKFILES[profile])
    # 依据 sys.platform 区分处理路径，保证 install_command 只执行适用分支
    if sys.platform == "win32":
        # 经 sys.executable.replace 取得 executable，供 install_command 后续步骤使用
        executable = sys.executable.replace("'", "''")
        # 经 lock.replace 取得 quoted_lock，供 install_command 后续步骤使用
        quoted_lock = lock.replace("'", "''")
        # 将 executable、quoted_lock 交还调用方，作为 install_command 的处理结果
        return f"& '{executable}' -m pip install --require-hashes -r '{quoted_lock}'"
    # POSIX quoting must also preserve apostrophes and spaces without shell expansion.
    return f"{shlex.quote(sys.executable)} -m pip install --require-hashes -r {shlex.quote(lock)}"


def report_lines(report: DependencyReport) -> list[str]:
    """Format a bounded offline diagnostic without environment variables or credentials."""

    # The same wording is used in service logs and CLI, keeping support instructions consistent.
    state = "error" if report.has_errors else "warning" if report.issues else "ok"
    # 为 report_lines 固定 lines 的成员与顺序，后续处理以此集合为边界
    lines = [
        f"Dependency baseline: {state}; Bustoken {report.application_version}; "
        f"{report.profile}={report.baseline}; Python {report.python}; checked={report.checked}"
    ]
    # 通过 lines.extend 维护 report_lines 的阶段集合，使后续成员处理基于最新状态
    lines.extend(
        f"{issue.severity.upper()} {issue.package}: installed={issue.installed or 'missing'}; expected={issue.expected}"
        for issue in report.issues
    )
    # 依据 report.issues 区分处理路径，保证 report_lines 只执行适用分支
    if report.issues:
        # 通过 lines.append 维护 report_lines 的阶段集合，使后续成员处理基于最新状态
        lines.append(f"Install manually: {install_command(report.profile)}")
    # 将 lines 交还调用方，作为 report_lines 的处理结果
    return lines


def check_startup_dependencies(logger: logging.Logger) -> None:
    """Warn about runtime version drift and reject genuinely incomplete installations."""

    # Execute once at process startup, never per request or health probe, and never auto-install anything.
    report = inspect_dependencies()
    # 逐轮处理 report_lines、report，使 check_startup_dependencies 按声明的范围推进
    for line in report_lines(report):
        # 依据 report.has_errors 区分处理路径，保证 check_startup_dependencies 只执行适用分支
        if report.has_errors:
            # 记录 check_startup_dependencies 此路径的可观察结果，供问题定位与运行追踪使用
            logger.error("%s", line)
        # 依据 report.issues 区分处理路径，保证 check_startup_dependencies 只执行适用分支
        elif report.issues:
            # 记录 check_startup_dependencies 此路径的可观察结果，供问题定位与运行追踪使用
            logger.warning("%s", line)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 记录 check_startup_dependencies 此路径的可观察结果，供问题定位与运行追踪使用
            logger.info("%s", line)
    # 用 report.has_errors 守住此处前置约束，不满足合法路径时立即拒绝继续
    if report.has_errors:
        # 终止 check_startup_dependencies 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("Dependency baseline check failed; run python -m app.dependencies for details")


def main(argv: list[str] | None = None) -> int:
    """Run the standalone offline check without importing configuration, database or API modules."""

    # Default mode is advisory; strict mode is an explicit acceptance check, not the startup policy.
    parser = argparse.ArgumentParser(description=__doc__)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--dev", action="store_true", help="also inspect the development/test dependency baseline")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--strict", action="store_true", help="exit 1 for version drift (missing dependencies exit 2)")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--json", action="store_true", help="print machine-readable dependency evidence")
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args(argv)
    # 经 inspect_dependencies 取得 report，供 main 后续步骤使用
    report = inspect_dependencies(profile="dev" if args.dev else "runtime")
    # 依据 args.json 区分处理路径，保证 main 只执行适用分支
    if args.json:
        # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
        print(json.dumps(asdict(report), ensure_ascii=False, indent=2))
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
        print("\n".join(report_lines(report)))
    # 将 report.exit_code、args.strict 交还调用方，作为 main 的处理结果
    return report.exit_code(strict=args.strict)


# Importing the shared checker has no startup side effects.
if __name__ == "__main__":
    # 终止 dependencies 此条失败路径，将异常交给调用方决定后续处理
    raise SystemExit(main())
