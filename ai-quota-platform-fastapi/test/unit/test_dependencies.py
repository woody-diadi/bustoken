"""Behavioral coverage for offline dependency drift and shared startup checks."""

# Use temporary baselines and installed metadata doubles; checks must never contact an index.
from __future__ import annotations

# 装配 AsyncIterator 依赖，使 test_dependencies 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 asynccontextmanager 依赖，使 test_dependencies 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 装配 metadata 依赖，使 test_dependencies 使用标准接口完成其职责
from importlib import metadata

# 装配 json 依赖，使 test_dependencies 使用标准接口完成其职责
import json

# 装配 logging 依赖，使 test_dependencies 使用标准接口完成其职责
import logging

# 装配 Path 依赖，使 test_dependencies 使用标准接口完成其职责
from pathlib import Path

# 装配 subprocess 依赖，使 test_dependencies 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 test_dependencies 使用标准接口完成其职责
import sys

# 装配 SimpleNamespace 依赖，使 test_dependencies 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_dependencies 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 default_environment 依赖，使 test_dependencies 使用标准接口完成其职责
from packaging.markers import default_environment

# 装配 Requirement 依赖，使 test_dependencies 使用标准接口完成其职责
from packaging.requirements import Requirement

# 装配 canonicalize_name 依赖，使 test_dependencies 使用标准接口完成其职责
from packaging.utils import canonicalize_name

# 装配 pytest 依赖，使 test_dependencies 使用标准接口完成其职责
import pytest

# 装配 dependencies 依赖，使 test_dependencies 使用标准接口完成其职责
from app import dependencies


def write_baseline(root: Path, entries: list[str]) -> None:
    """Create a small hashed baseline independently of the real dependency set."""

    # Dummy distribution hashes are sufficient for metadata checks; installers validate archive bytes.
    root.joinpath("pyproject.toml").write_text(
        '[project]\nversion = "1.12.0"\nrequires-python = ">=3.12"\n', encoding="utf-8"
    )
    # 为 write_baseline 准备 text 场景数据
    text = "# Test baseline\n" + "\n".join(f"{entry} --hash=sha256:{'a' * 64}" for entry in entries) + "\n"
    # 逐轮处理 dependencies.LOCKFILES.values，使 write_baseline 按声明的范围推进
    for filename in dependencies.LOCKFILES.values():
        # 通过 root.joinpath(…).write_text 交付 write_baseline 的输出，使调用方或后续步骤取得结果
        root.joinpath(filename).write_text(text, encoding="utf-8")


def installed_versions(monkeypatch: pytest.MonkeyPatch, versions: dict[str, str]) -> None:
    """Provide installed versions without importing any application package."""

    # Unknown packages model genuine missing runtime dependencies.
    def lookup(name: str) -> str:
        # 用 name、versions 守住此处前置约束，不满足合法路径时立即拒绝继续
        if name not in versions:
            # 终止 lookup 此条失败路径，将异常交给调用方决定后续处理
            raise metadata.PackageNotFoundError(name)
        # 将 versions、name 交还调用方，作为 lookup 的处理结果
        return versions[name]

    # 为 installed_versions 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(dependencies.metadata, "version", lookup)


@pytest.mark.parametrize("actual", ["1.0", "1.0.0"])
def test_matching_baseline_is_offline_and_accepts_equivalent_versions(
    actual: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A matching installation requires neither network nor package imports."""

    # Exploding network access would expose accidental latest-version queries.
    import socket

    # 为 matching_baseline_is_offline_and_accepts_equivalent_versions 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: pytest.fail("dependency checks must stay offline"))
    # 调用 write_baseline 完成 test_matching_baseline_is_offline_and_accepts_equivalent_versions 此阶段的边界操作
    write_baseline(tmp_path, ["example==1.0"])
    # 调用 installed_versions 完成 test_matching_baseline_is_offline_and_accepts_equivalent_versions 此阶段的边界操作
    installed_versions(monkeypatch, {"example": actual})
    # 为 matching_baseline_is_offline_and_accepts_equivalent_versions 准备 report 场景数据
    report = dependencies.inspect_dependencies(root=tmp_path)
    # 核对 report.checked、report.issues、report.exit_code 满足 matching_baseline_is_offline_and_accepts_equivalent_versions …
    assert report.checked == 1 and not report.issues and report.exit_code(strict=True) == 0
    # 核对 report.application_version、len、report.baseline 满足 matching_baseline_is_offline_and_accepts_equivalent_versions…
    assert report.application_version == "1.12.0" and len(report.baseline) == 12


@pytest.mark.parametrize("actual", ["0.9", "2.0"])
def test_drift_warns_and_only_explicit_strict_mode_fails(
    actual: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Both older and newer usable versions produce actionable advisory output."""

    # Compare against the released baseline, rather than accepting every newer version.
    write_baseline(tmp_path, ["example==1.0"])
    # 调用 installed_versions 完成 test_drift_warns_and_only_explicit_strict_mode_fails 此阶段的边界操作
    installed_versions(monkeypatch, {"example": actual})
    # 为 drift_warns_and_only_explicit_strict_mode_fails 准备 report 场景数据
    report = dependencies.inspect_dependencies(root=tmp_path)
    # 核对 report.exit_code 满足 drift_warns_and_only_explicit_strict_mode_fails 的预期契约
    assert report.exit_code() == 0 and report.exit_code(strict=True) == 1
    # 为 drift_warns_and_only_explicit_strict_mode_fails 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(dependencies, "inspect_dependencies", lambda **kwargs: report)
    # 调用 dependencies.check_startup_dependencies 完成 test_drift_warns_and_only_explicit_strict_mode_fails 此阶段的边界操作
    dependencies.check_startup_dependencies(logging.getLogger("dependency-test"))
    # 核对 caplog.text、actual 满足 drift_warns_and_only_explicit_strict_mode_fails 的预期契约
    assert f"installed={actual}; expected=1.0" in caplog.text
    # 核对 caplog.text 满足 drift_warns_and_only_explicit_strict_mode_fails 的预期契约
    assert "--require-hashes" in caplog.text


def test_missing_package_is_actionable_without_importing_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A missing required package cannot be reported as harmless version drift."""

    # The same failure policy is used by diagnostics and service startup.
    write_baseline(tmp_path, ["example==1.0"])
    # 调用 installed_versions 完成 test_missing_package_is_actionable_without_importing_it 此阶段的边界操作
    installed_versions(monkeypatch, {})
    # 为 missing_package_is_actionable_without_importing_it 准备 report 场景数据
    report = dependencies.inspect_dependencies(root=tmp_path)
    # 核对 report.issues[索引].installed、report.exit_code、report.issues 满足 missing_package_is_actionable_without_importing_…
    assert report.issues[0].installed is None and report.exit_code() == 2
    # 为 missing_package_is_actionable_without_importing_it 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(dependencies, "inspect_dependencies", lambda **kwargs: report)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 missing_package_is_actionable_without_importing_it 通过
    with pytest.raises(RuntimeError, match=r"python -m app\.dependencies"):
        # 调用 dependencies.check_startup_dependencies 完成 test_missing_package_is_actionable_without_importing_it 此阶段的边界操作
        dependencies.check_startup_dependencies(logging.getLogger("dependency-test"))


@pytest.mark.parametrize(
    ("python", "fails"), [("3.11.9", True), ("3.12.0", False), ("3.13.3", False), ("3.15.0", False)]
)
def test_python_requirement_is_a_minimum(
    python: str, fails: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The baseline never pins users to the development machine's Python minor version."""

    # Use the existing pyproject constraint as the authoritative minimum.
    write_baseline(tmp_path, ["example==1.0"])
    # 调用 installed_versions 完成 test_python_requirement_is_a_minimum 此阶段的边界操作
    installed_versions(monkeypatch, {"example": "1.0"})
    # 为 python_requirement_is_a_minimum 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(dependencies.platform, "python_version", lambda: python)
    # 核对 dependencies.inspect_dependencies(…).has_errors、fails、dependenci… 满足 python_requirement_is_a_minimum 的预期契约
    assert dependencies.inspect_dependencies(root=tmp_path).has_errors is fails


@pytest.mark.parametrize("system", ["win32", "linux"])
def test_platform_markers_do_not_require_other_platform_packages(
    system: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Windows-only and Linux-only packages are selected by standard environment markers."""

    # Simulate the resolver's uvicorn platform split without installing either operating system.
    import packaging.markers

    # 为 platform_markers_do_not_require_other_platform_packages 准备 environment 场景数据
    environment = {**default_environment(), "sys_platform": system}
    # 为 platform_markers_do_not_require_other_platform_packages 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(packaging.markers, "default_environment", lambda: environment)
    # 调用 write_baseline 完成 test_platform_markers_do_not_require_other_platform_packages 此阶段的边界操作
    write_baseline(tmp_path, ["win-only==1.0; sys_platform == 'win32'", "unix-only==2.0; sys_platform != 'win32'"])
    # 调用 installed_versions 完成 test_platform_markers_do_not_require_other_platform_packages 此阶段的边界操作
    installed_versions(monkeypatch, {"win-only": "1.0"} if system == "win32" else {"unix-only": "2.0"})
    # 为 platform_markers_do_not_require_other_platform_packages 准备 report 场景数据
    report = dependencies.inspect_dependencies(root=tmp_path)
    # 核对 report.checked、report.issues 满足 platform_markers_do_not_require_other_platform_packages 的预期契约
    assert report.checked == 1 and not report.issues


@pytest.mark.parametrize("bad", ["", "example>=1.0", "example==1.*", "-r other.txt", "example==1.0\nexample==2.0"])
def test_corrupt_or_unpinned_lock_is_never_reported_as_valid(
    bad: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Truncation, includes, ranges and overlapping conflicting versions fail explicitly."""

    # Exact locks with hashes are required even when installed packages happen to be usable.
    write_baseline(tmp_path, bad.splitlines())
    # 调用 installed_versions 完成 test_corrupt_or_unpinned_lock_is_never_reported_as_valid 此阶段的边界操作
    installed_versions(monkeypatch, {"example": "1.0"})
    # 为 corrupt_or_unpinned_lock_is_never_reported_as_valid 准备 report 场景数据
    report = dependencies.inspect_dependencies(root=tmp_path)
    # 核对 report.has_errors、any、issue.package、report.issues 满足 corrupt_or_unpinned_lock_is_never_reported_as_valid 的预期契约
    assert report.has_errors and any(issue.package == "baseline" for issue in report.issues)


def test_cli_exit_codes_and_json(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """CLI strictness is opt-in and JSON preserves structured evidence."""

    # Profile selection must reach the shared inspector rather than a second version checker.
    profiles: list[str] = []
    # 为 cli_exit_codes_and_json 准备 report 场景数据
    report = dependencies.DependencyReport("dev", issues=[dependencies.DependencyIssue("example", "1.0", "2.0")])

    # 定义函数 inspect，接收 profile
    def inspect(*, profile: str) -> dependencies.DependencyReport:
        # 通过 profiles.append 维护 inspect 的阶段集合，使后续成员处理基于最新状态
        profiles.append(profile)
        # 将 report 交还调用方，作为 inspect 的处理结果
        return report

    # 为 cli_exit_codes_and_json 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(dependencies, "inspect_dependencies", inspect)
    # 核对 dependencies.main 满足 cli_exit_codes_and_json 的预期契约
    assert dependencies.main(["--dev", "--json"]) == 0
    # 恢复 payload 的结构化输入，后续逻辑只处理解析后的数据形状
    payload = json.loads(capsys.readouterr().out)
    # 核对 profiles、payload 满足 cli_exit_codes_and_json 的预期契约
    assert payload["issues"][0]["installed"] == "2.0" and profiles == ["dev"]
    # 核对 dependencies.main 满足 cli_exit_codes_and_json 的预期契约
    assert dependencies.main(["--strict"]) == 1
    # 调用 capsys.readouterr 完成 test_cli_exit_codes_and_json 此阶段的边界操作
    capsys.readouterr()
    # 通过 report.issues.append 维护 test_cli_exit_codes_and_json 的阶段集合，使后续成员处理基于最新状态
    report.issues.append(dependencies.DependencyIssue("missing", "1.0", None, "error"))
    # 核对 dependencies.main 满足 cli_exit_codes_and_json 的预期契约
    assert dependencies.main([]) == 2


def test_diagnostic_runs_on_a_machine_without_site_packages() -> None:
    """An incomplete fresh environment still gets a repair message, without database/config imports."""

    # -S removes third-party packages; module execution must still report the missing bootstrap dependency.
    process = subprocess.run(
        [sys.executable, "-S", "-m", "app.dependencies", "--json"],
        cwd=dependencies.ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    # 核对 process.returncode 满足 diagnostic_runs_on_a_machine_without_site_packages 的预期契约
    assert process.returncode == 2
    # 恢复 result 的结构化输入，后续逻辑只处理解析后的数据形状
    result = json.loads(process.stdout)
    # 核对 process.stderr、result 满足 diagnostic_runs_on_a_machine_without_site_packages 的预期契约
    assert result["issues"][0]["package"] == "packaging" and not process.stderr


@pytest.mark.parametrize("missing", [False, True])
async def test_api_lifespan_uses_common_check_and_preserves_cleanup(
    missing: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real API startup accepts drift, rejects missing packages and always releases resources."""

    # Mock infrastructure only; invoke the actual lifespan and shared checker.
    from app import bootstrap, main

    # 复用真实实现 app.utils，避免在本模块复制其规则
    from app.utils import redis_client

    # 为 api_lifespan_uses_common_check_and_preserves_cleanup 准备 report 场景数据
    report = dependencies.DependencyReport(
        "runtime",
        issues=[
            dependencies.DependencyIssue(
                "example", "1.0", None if missing else "2.0", "error" if missing else "warning"
            )
        ],
    )
    # 为 api_lifespan_uses_common_check_and_preserves_cleanup 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(dependencies, "inspect_dependencies", lambda **kwargs: report)
    # 为 api_lifespan_uses_common_check_and_preserves_cleanup 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main.settings, "validate_production_config", lambda: None)
    # 为 api_lifespan_uses_common_check_and_preserves_cleanup 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main, "configure_scheduled_task_logging", lambda **kwargs: None)
    # 为 api_lifespan_uses_common_check_and_preserves_cleanup 准备 (schema, close, dispose) 场景数据
    schema, close, dispose = AsyncMock(), AsyncMock(), AsyncMock()
    # 为 api_lifespan_uses_common_check_and_preserves_cleanup 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bootstrap, "validate_application_schema", schema)
    # 为 api_lifespan_uses_common_check_and_preserves_cleanup 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "close_redis", close)
    # 为 api_lifespan_uses_common_check_and_preserves_cleanup 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main, "engine", SimpleNamespace(dispose=dispose))

    # 定义异步函数 monitor，封装此处处理步骤
    @asynccontextmanager
    async def monitor(*args: object, **kwargs: object) -> AsyncIterator[None]:
        # Resource sampling is independent of the dependency startup policy.
        yield

    # 为 api_lifespan_uses_common_check_and_preserves_cleanup 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main, "monitor_resources", monitor)
    # 为 api_lifespan_uses_common_check_and_preserves_cleanup 准备 app 场景数据
    app = main.create_app()
    # 依据 missing 区分处理路径，保证 test_api_lifespan_uses_common_check_and_preserves_cleanup 只执行适用分支
    if missing:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 api_lifespan_uses_common_check_and_preserves_cleanup 通过
        with pytest.raises(RuntimeError, match="Dependency baseline"):
            # 把资源使用限定在 main.lifespan(app) 内，退出时交还上下文管理器收尾
            async with main.lifespan(app):
                # 核对 api_lifespan_uses_common_check_and_preserves_cleanup 的调用或失败契约，防止仅返回成功而漏验副作用
                pytest.fail("missing dependencies must not serve requests")
        # 核对 api_lifespan_uses_common_check_and_preserves_cleanup 的调用或失败契约，防止仅返回成功而漏验副作用
        schema.assert_not_awaited()
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 把资源使用限定在 main.lifespan(app) 内，退出时交还上下文管理器收尾
        async with main.lifespan(app):
            # 核对 api_lifespan_uses_common_check_and_preserves_cleanup 的调用或失败契约，防止仅返回成功而漏验副作用
            schema.assert_awaited_once()
    # 核对 api_lifespan_uses_common_check_and_preserves_cleanup 的调用或失败契约，防止仅返回成功而漏验副作用
    close.assert_awaited_once()
    # 核对 api_lifespan_uses_common_check_and_preserves_cleanup 的调用或失败契约，防止仅返回成功而漏验副作用
    dispose.assert_awaited_once()


@pytest.mark.parametrize("mode", ["check", "health", "status"])
async def test_poller_checks_startup_but_not_repeated_probes(mode: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Poller uses the shared check while status/health output remains free of dependency noise."""

    # Stop before preparing database models: only startup/check should have inspected dependencies.
    from app import poller

    # 为 poller_checks_startup_but_not_repeated_probes 准备 calls 场景数据
    calls: list[bool] = []
    # 为 poller_checks_startup_but_not_repeated_probes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(poller, "check_startup_dependencies", lambda logger: calls.append(True))

    # 定义函数 stop，接收 role
    def stop(role: str = "poller") -> None:
        # 核对 role 满足 stop 的预期契约
        assert role == "poller"
        # 终止 stop 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("stop-before-database")

    # 为 poller_checks_startup_but_not_repeated_probes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(poller, "prepare_process", stop)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 poller_checks_startup_but_not_repeated_probes 通过
    with pytest.raises(RuntimeError, match="stop-before-database"):
        # 等待 poller.async_main 完成 test_poller_checks_startup_but_not_repeated_probes 此阶段的边界操作
        await poller.async_main(**{mode: True})
    # 核对 calls、mode 满足 poller_checks_startup_but_not_repeated_probes 的预期契约
    assert calls == ([True] if mode == "check" else [])


@pytest.mark.parametrize("python", ["3.12", "3.13", "3.14", "3.15"])
@pytest.mark.parametrize("system", ["win32", "linux"])
def test_real_locks_match_documented_inputs_and_share_runtime_versions(python: str, system: str) -> None:
    """Both published profiles honor the declared minimums and platform-conditional runtime pins."""

    # Evaluate Windows/Linux marker combinations without claiming either platform was runtime-tested.
    environment = {
        **default_environment(),
        "python_version": python,
        "python_full_version": python + ".0",
        "sys_platform": system,
        "platform_system": "Windows" if system == "win32" else "Linux",
        "platform_machine": "AMD64" if system == "win32" else "x86_64",
    }

    # 定义函数 selected，接收 filename
    def selected(filename: str) -> dict[str, str]:
        # 为 selected 准备 entries 场景数据
        entries: dict[str, str] = {}
        # 逐轮处理 dependencies.locked_requirements、BinOp.read_text、dependencies…，使 selected 按声明的范围推进
        for text in dependencies.locked_requirements((dependencies.ROOT / filename).read_text(encoding="utf-8")):
            # 为 selected 准备 req 场景数据
            req = Requirement(text)
            # 依据 req.marker、req.marker.evaluate、environment 区分处理路径，保证 selected 只执行适用分支
            if req.marker is None or req.marker.evaluate(environment):
                # 为 selected 准备 pins 场景数据
                pins = list(req.specifier)
                # 核对 pins[索引].operator、len、pins 满足 selected 的预期契约
                assert len(pins) == 1 and pins[0].operator == "=="
                # 为 selected 准备 entries[canonicalize_name(req.name)] 场景数据
                entries[canonicalize_name(req.name)] = pins[0].version
        # 将 entries 交还调用方，作为 selected 的处理结果
        return entries

    # 为 real_locks_match_documented_inputs_and_share_runtime_versions 准备 (runtime, dev) 场景数据
    runtime, dev = selected("requirements.txt"), selected("requirements-dev.txt")
    # 核对 runtime.items、dev.items 满足 real_locks_match_documented_inputs_and_share_runtime_versions 的预期契约
    assert runtime.items() <= dev.items()
    # 逐轮处理 runtime、dev，使 test_real_locks_match_documented_inputs_and_share_runtime_versions 按声明的范围推进
    for filename, versions in (("requirements.in", runtime), ("requirements-dev.in", dev)):
        # 逐轮处理 BinOp.read_text(…).splitlines、BinOp.read_text、dependencies.RO…，使 test_real_locks_match_documented_inputs…
        for line in (dependencies.ROOT / filename).read_text(encoding="utf-8").splitlines():
            # 依据 line、line.startswith 区分处理路径，保证 test_real_locks_match_documented_inputs_and_share_runtime_versions 只执行适…
            if not line or line.startswith(("#", "-")):
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 为 real_locks_match_documented_inputs_and_share_runtime_versions 准备 req 场景数据
            req = Requirement(line)
            # 依据 req.marker、req.marker.evaluate、environment 区分处理路径，保证 test_real_locks_match_documented_inputs_and_share…
            if req.marker is None or req.marker.evaluate(environment):
                # 核对 req.specifier.contains、versions、canonicalize_name、req.name 满足 real_locks_match_documented_inputs_a…
                assert req.specifier.contains(versions[canonicalize_name(req.name)]), req.name


async def test_locked_mysql_driver_encodes_binary_credentials() -> None:
    """The reviewed driver combination can encode encrypted bytes without a live database."""

    # This failed with PyMySQL 1.2.3, where aiomysql imports a string instead of the legacy callable.
    import asyncio

    # 装配 parse_qs, urlsplit 依赖，使 test_locked_mysql_driver_encodes_binary_credentials 使用标准接口完成其职责
    from urllib.parse import parse_qs, urlsplit

    # 装配 Connection 依赖，使 test_locked_mysql_driver_encodes_binary_credentials 使用标准接口完成其职责
    from aiomysql.connection import Connection

    # 复用真实实现 app.core.config，避免在本模块复制其规则
    from app.core.config import Settings

    # This compatibility baseline is restricted to the application's explicit utf8mb4 connection.
    assert parse_qs(urlsplit(Settings(_env_file=None, DEBUG=True).database_url).query)["charset"] == ["utf8mb4"]
    # 为 locked_mysql_driver_encodes_binary_credentials 准备 connection 场景数据
    connection = Connection(charset="utf8mb4", loop=asyncio.get_running_loop())
    # 为 locked_mysql_driver_encodes_binary_credentials 准备 encoded 场景数据
    encoded = connection.escape(bytes(range(256)))
    # 核对 isinstance、encoded、str、encoded.startswith、encoded.endswith 满足 locked_mysql_driver_encodes_binary_credentials 的…
    assert isinstance(encoded, str) and encoded.startswith("_binary'") and encoded.endswith("'")


@pytest.mark.parametrize("system", ["win32", "linux"])
def test_manual_install_command_quotes_paths_for_the_platform_shell(
    system: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Manual repair commands remain executable with spaces and quotes in installation paths."""

    # Windows deployment docs use PowerShell, which requires the call operator for quoted executables.
    import shlex

    # 为 manual_install_command_quotes_paths_for_the_platform_shell 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(dependencies.sys, "platform", system)
    # 为 manual_install_command_quotes_paths_for_the_platform_shell 准备 executable 场景数据
    executable = "/opt/Bust token's/python"
    # 为 manual_install_command_quotes_paths_for_the_platform_shell 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(dependencies.sys, "executable", executable)
    # 为 manual_install_command_quotes_paths_for_the_platform_shell 准备 command 场景数据
    command = dependencies.install_command("runtime")
    # 依据 system 区分处理路径，保证 test_manual_install_command_quotes_paths_for_the_platform_shell 只执行适用分支
    if system == "win32":
        # 核对 command.startswith 满足 manual_install_command_quotes_paths_for_the_platform_shell 的预期契约
        assert command.startswith("& '/opt/Bust token''s/python' -m pip ")
        # 核对 command、dependencies.ROOT 满足 manual_install_command_quotes_paths_for_the_platform_shell 的预期契约
        assert f"-r '{dependencies.ROOT / 'requirements.txt'}'" in command
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 shlex.split、command、executable、str、dependencies.ROOT 满足 manual_install_command_quotes_paths_for_the_platfo…
        assert shlex.split(command) == [
            executable,
            "-m",
            "pip",
            "install",
            "--require-hashes",
            "-r",
            str(dependencies.ROOT / "requirements.txt"),
        ]
