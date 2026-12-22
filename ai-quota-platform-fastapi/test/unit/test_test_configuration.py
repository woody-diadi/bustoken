"""Exercise the real test discovery and coverage settings against regression traps."""

# 模块说明：实现 test_test_configuration 的职责、边界和可观察行为。

# Isolate configuration probes in disposable files and child processes.
import json

# 装配 os 依赖，使 test_test_configuration 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_test_configuration 使用标准接口完成其职责
from pathlib import Path

# 装配 runpy 依赖，使 test_test_configuration 使用标准接口完成其职责
import runpy

# 装配 subprocess 依赖，使 test_test_configuration 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 test_test_configuration 使用标准接口完成其职责
import sys

# Exercise the installed coverage engine and the project's actual pytest entry points.
from coverage import Coverage

# 装配 pytest 依赖，使 test_test_configuration 使用标准接口完成其职责
import pytest


# Always load the application configuration rather than a working-directory-specific copy.
ROOT = Path(__file__).resolve().parents[2]


# Each supported invocation must exclude generated tests and discover its intended suite.
@pytest.mark.parametrize("entry", [[], ["test"], ["test/unit"]])
def test_entry_points_ignore_generated_tests(tmp_path: Path, entry: list[str]) -> None:
    """Root, explicit suite and unit invocations share the same collection rules."""
    # Copy the live configuration so stale discovery settings reproduce the original failure.
    (tmp_path / "pyproject.toml").write_text((ROOT / "pyproject.toml").read_text(encoding="utf-8"), encoding="utf-8")
    # Generated directories contain import traps; merely collecting one must fail the child run.
    for directory in ("unit", "integration", "report", "coverage"):
        # 准备 target，作为当前流程的中间状态或输出数据。
        target = tmp_path / "test" / directory
        # 调用 mkdir 完成当前阶段的外部交互或状态处理。
        target.mkdir(parents=True)
        # 准备 code，作为当前流程的中间状态或输出数据。
        code = (
            "def test_example():\n    assert True\n"
            if directory in {"unit", "integration"}
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else "raise RuntimeError('generated file collected')\n"
        )
        # 调用 write_text 完成当前阶段的外部交互或状态处理。
        (target / "test_example.py").write_text(code, encoding="utf-8")
    # Disable plugin autoload to test collection rules independently of application initialization.
    result = subprocess.run(
        [sys.executable, "-m", "pytest", *entry, "--collect-only", "--import-mode=importlib", "-o", "addopts=", "-q"],
        cwd=tmp_path,
        env={**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"},
        capture_output=True,
        text=True,
        check=False,
    )
    # Require the exact intended collection rather than accepting a zero-test success.
    assert result.returncode == 0, result.stdout + result.stderr
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "test/unit/test_example.py::test_example" in result.stdout
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("test/integration/test_example.py::test_example" in result.stdout) == (entry != ["test/unit"])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "test/report/" not in result.stdout and "test/coverage/" not in result.stdout


# 业务意图：Substring exclusions must not hide authentication or error handling code.
def test_coverage_counts_password_and_exception_paths(tmp_path: Path) -> None:
    """Substring exclusions must not hide authentication or error handling code."""
    # This successful rejection exercises both a password-named function and an exception handler.
    source = tmp_path / "coverage_probe.py"
    # 调用 write_text 完成当前阶段的外部交互或状态处理。
    source.write_text(
        "def authenticate(password):\n"
        "    try:\n"
        "        raise ValueError(password)\n"
        "    except Exception:\n"
        "        return False\n"
        "authenticate('bad')\n",
        encoding="utf-8",
    )
    # Use the real exclusion rules without writing over the parent suite's coverage database.
    coverage = Coverage(config_file=str(ROOT / "pyproject.toml"), data_file=None, source=[str(tmp_path)])
    # 调用 start 完成当前阶段的外部交互或状态处理。
    coverage.start()
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 run_path 完成当前阶段的外部交互或状态处理。
        runpy.run_path(str(source))
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # Restore the parent tracer even when the probe itself fails.
        coverage.stop()
    # Executed authentication and failure-handling lines must remain measurable.
    _, statements, excluded, missing, _ = coverage.analysis2(str(source))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert excluded == []
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {1, 3, 4, 5, 6} <= set(statements)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert missing == []


# 业务意图：Both SQL statements and the HTTP response must count after greenlet switches.
def test_coverage_tracks_async_database_routes(tmp_path: Path) -> None:
    """Both SQL statements and the HTTP response must count after greenlet switches."""
    # A real ASGI request must resume after both database awaits and construct its response.
    source = tmp_path / "async_database_probe.py"
    # 调用 write_text 完成当前阶段的外部交互或状态处理。
    source.write_text(
        """import asyncio
import httpx
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

async def operation():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    sessions = async_sessionmaker(engine)
    app = FastAPI()
    @app.get("/read")
    async def read():
        async with sessions() as db:
            first = await db.execute(text("SELECT 1"))
            second = await db.execute(text("SELECT 2"))
            return {"first": first.scalar_one(), "second": second.scalar_one()}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/read")
        assert response.json() == {"first": 1, "second": 2}
    await engine.dispose()

asyncio.run(operation())
""",
        encoding="utf-8",
    )
    # A separate process isolates the probe from pytest-cov's active tracer.
    script = """from coverage import Coverage
import json, runpy, sys
coverage = Coverage(config_file=sys.argv[1], data_file=None, source=[sys.argv[2]], omit=[])
coverage.start()
try:
    runpy.run_path(sys.argv[3], run_name="__main__")
# 处理前置分支未命中后的兜底路径，并完成必要收尾。
finally:
    coverage.stop()
print(json.dumps(coverage.analysis2(sys.argv[3])))
"""
    # The child reads the current concurrency configuration, including SQLAlchemy's greenlets.
    result = subprocess.run(
        [sys.executable, "-c", script, str(ROOT / "pyproject.toml"), str(tmp_path), str(source)],
        capture_output=True,
        text=True,
        check=False,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.returncode == 0, result.stdout + result.stderr
    # Stable probe line numbers expose the resumed SQL/response lines lost by the old tracer setup.
    _, statements, excluded, missing, _ = json.loads(result.stdout)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {14, 15, 16, 19, 20} <= set(statements)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert excluded == []
    # 保证内部不变量成立，避免无效状态继续传播。
    assert missing == [], f"executed ASGI database statements were lost: {missing}"
