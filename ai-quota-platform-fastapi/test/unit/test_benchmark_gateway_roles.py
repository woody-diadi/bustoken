"""Gateway benchmarks choose their HTTP/database role before any application imports."""

# 装配 os 依赖，使 test_benchmark_gateway_roles 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_benchmark_gateway_roles 使用标准接口完成其职责
from pathlib import Path

# 装配 subprocess 依赖，使 test_benchmark_gateway_roles 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 test_benchmark_gateway_roles 使用标准接口完成其职责
import sys

# 装配 pytest 依赖，使 test_benchmark_gateway_roles 使用标准接口完成其职责
import pytest


# 验证 benchmark_selects_gateway_or_rejects_existing_role 场景，使用独立测试输入和断言
@pytest.mark.parametrize("driver", ["benchmark_gateway_pipeline", "benchmark_gateway_errors"])
@pytest.mark.parametrize("initial", ["unset", "gateway", "management", "management_database"])
def test_benchmark_selects_gateway_or_rejects_existing_role(driver: str, initial: str) -> None:
    # 为 benchmark_selects_gateway_or_rejects_existing_role 准备 root 场景数据
    root = Path(__file__).resolve().parents[2]
    # 为 benchmark_selects_gateway_or_rejects_existing_role 准备 environment 场景数据
    environment = dict(os.environ)
    # 通过 environment.pop 维护 test_benchmark_selects_gateway_or_rejects_existing_role 的阶段集合，使后续成员处理基于最新状态
    environment.pop("BUSTOKEN_PROCESS_ROLE", None)
    # 保留 result 的实际执行结果，供 benchmark_selects_gateway_or_rejects_existing_role 核对行为
    result = subprocess.run(
        [sys.executable, "-c", r'''
import asyncio
import importlib
import os
import sys

name, initial = sys.argv[1:]
if initial in {"gateway", "management"}:
    os.environ["BUSTOKEN_PROCESS_ROLE"] = initial
elif initial == "management_database":
    # Default database initialization fixes management even without an env selector.
    import app.core.database
    assert "BUSTOKEN_PROCESS_ROLE" not in os.environ

class ReachedFixtureConfiguration(Exception):
    pass

class Arguments:
    source_root = os.getcwd()
    def __getattr__(self, name):
        # Stop before fixtures/external I/O while exercising the real serve entry.
        raise ReachedFixtureConfiguration(name)

module = importlib.import_module("tools." + name)
try:
    asyncio.run(module.serve(Arguments()))
except RuntimeError as exc:
    assert initial in {"management", "management_database"}, str(exc)
    assert "role" in str(exc)
except ReachedFixtureConfiguration:
    assert initial in {"unset", "gateway"}
    assert os.environ["BUSTOKEN_PROCESS_ROLE"] == "gateway"
    assert "app.core.database" not in sys.modules
    from app.main import app
    from app.core.database import _PROCESS_ROLE
    assert _PROCESS_ROLE == "gateway"
    assert app.state.service_role == "gateway"
    assert "/v1/chat/completions" in app.openapi()["paths"]
else:
    raise AssertionError("benchmark entry bypassed role/fixture checks")
''', driver, initial],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
    )
    # 核对 result.returncode 满足 benchmark_selects_gateway_or_rejects_existing_role 的预期契约
    assert result.returncode == 0, result.stdout + result.stderr
