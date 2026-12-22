"""Verify shared logging through real handlers, entrypoints and deployment configuration."""

# 模块说明：实现 test_logging_config 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime 依赖，使 test_logging_config 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 StringIO 依赖，使 test_logging_config 使用标准接口完成其职责
from io import StringIO

# 装配 json 依赖，使 test_logging_config 使用标准接口完成其职责
import json

# 装配 logging 依赖，使 test_logging_config 使用标准接口完成其职责
import logging

# 装配 os 依赖，使 test_logging_config 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_logging_config 使用标准接口完成其职责
from pathlib import Path

# 装配 subprocess 依赖，使 test_logging_config 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 test_logging_config 使用标准接口完成其职责
import sys

# 装配 time 依赖，使 test_logging_config 使用标准接口完成其职责
import time

# 装配 pytest 依赖，使 test_logging_config 使用标准接口完成其职责
import pytest

# 复用真实实现 app.core.log_context，避免在本模块复制其规则
from app.core.log_context import get_trace_id, set_trace_id

# 复用真实实现 app.core.logging_config，避免在本模块复制其规则
from app.core.logging_config import LogFormatter


# 业务意图：Run startup checks in isolation so existing test log handlers remain untouched.
def run_python(source: str, *arguments: str) -> subprocess.CompletedProcess[str]:
    """Run startup checks in isolation so existing test log handlers remain untouched."""
    # 子进程和捕获端统一 UTF-8，避免 Windows 的 GBK 解码线程遇到中文日志后丢失 stdout。
    result = subprocess.run(
        [sys.executable, "-B", "-c", source, *arguments],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        timeout=30,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.returncode == 0, result.stderr
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result


# Capture a multibyte message so a platform-default decoder cannot silently break the helper.
def test_subprocess_capture_preserves_unicode_log_messages() -> None:
    """Chinese startup diagnostics survive capture regardless of the host locale."""
    # Keep the subprocess real: the regression is in pipe decoding, not formatter behavior.
    result = run_python("print('启动日志：企业预警配置')")
    # 核对 result.stdout.strip 满足 subprocess_capture_preserves_unicode_log_messages 的预期契约
    assert result.stdout.strip() == "启动日志：企业预警配置"


# 业务意图：The same record keeps percent arguments and one trace field across multiple outputs.
@pytest.mark.parametrize("trace_id", ["", "request-123"])
@pytest.mark.parametrize("role", ["management", "gateway", "audit", "audit-consumer", "poller"])
def test_local_time_milliseconds_and_trace_are_identical_without_mutating_message(
    monkeypatch: pytest.MonkeyPatch, trace_id: str, role: str
) -> None:
    """The same record keeps percent arguments and one trace field across multiple outputs."""

    # 为 local_time_milliseconds_and_trace_are_identical_without_mutating_message 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setenv("BUSTOKEN_PROCESS_ROLE", role)
    # 业务意图：Simulate UTC+8 independently of the test machine's timezone.
    def local_time(timestamp: float) -> time.struct_time:
        """Simulate UTC+8 independently of the test machine's timezone."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return time.gmtime(timestamp + 8 * 3600)

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(logging.Formatter, "converter", staticmethod(local_time))
    # 调用 LogRecord 获取 record，供后续业务分支继续处理。
    record = logging.LogRecord("app.sql", logging.INFO, __file__, 1, "elapsed=%s", (13.74,), None)
    # 调用 timestamp 获取 record.created，供后续业务分支继续处理。
    record.created = datetime(2026, 9, 11, 3, 55, 34, 630000, tzinfo=UTC).timestamp()
    # 准备 record.msecs，作为当前流程的中间状态或输出数据。
    record.msecs = 630
    # 调用 get_trace_id 获取 previous_trace，供后续业务分支继续处理。
    previous_trace = get_trace_id()
    # 准备 streams，作为当前流程的中间状态或输出数据。
    streams = [StringIO(), StringIO()]
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 set_trace_id 完成当前阶段的外部交互或状态处理。
        set_trace_id(trace_id)
        # 遍历 streams，逐项执行当前集合的处理逻辑。
        for stream in streams:
            # 调用 StreamHandler 获取 handler，供后续业务分支继续处理。
            handler = logging.StreamHandler(stream)
            # 调用 setFormatter 完成当前阶段的外部交互或状态处理。
            handler.setFormatter(LogFormatter())
            # 调用 handle 完成当前阶段的外部交互或状态处理。
            handler.handle(record)
            # 调用 close 完成当前阶段的外部交互或状态处理。
            handler.close()
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 set_trace_id 完成当前阶段的外部交互或状态处理。
        set_trace_id(previous_trace)
    # 准备 expected，作为当前流程的中间状态或输出数据。
    # Server local rendering includes the offset so identical instants remain distinguishable across hosts.
    timestamp = datetime.fromtimestamp(record.created, UTC).astimezone().isoformat(sep=" ", timespec="milliseconds")
    # 为 local_time_milliseconds_and_trace_are_identical_without_mutating_message 准备 expected 场景数据
    expected = f"[{timestamp}] INFO | app.sql | [{trace_id or '-'}] elapsed=13.74\n"
    # 保证内部不变量成立，避免无效状态继续传播。
    values = [stream.getvalue() for stream in streams]
    # 核对 values 满足 local_time_milliseconds_and_trace_are_identical_without_mutating_message 的预期契约
    assert values[0] == values[1]
    # 核对 all、value.startswith、values、expected.rstrip 满足 local_time_milliseconds_and_trace_are_identical_without_mutatin…
    assert all(value.startswith(expected.rstrip("\n") + " | ") for value in values)
    # 为 local_time_milliseconds_and_trace_are_identical_without_mutating_message 准备 service 场景数据
    service = "audit" if role == "audit-consumer" else role
    # 核对 all、value、values、service 满足 local_time_milliseconds_and_trace_are_identical_without_mutating_message 的预期契约
    assert all(f'"service_name": "{service}"' in value for value in values)
    # 核对 all、value、values、role 满足 local_time_milliseconds_and_trace_are_identical_without_mutating_message 的预期契约
    assert all(f'"process_role": "{role}"' in value for value in values)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert record.msg == "elapsed=%s" and record.args == (13.74,)


# 业务意图：Reinitializing around server startup retains one handler and full tracebacks.
def test_repeated_initialization_does_not_duplicate_or_lose_exception_logs() -> None:
    """Reinitializing around server startup retains one handler and full tracebacks."""
    # 调用 run_python 获取 result，供后续业务分支继续处理。
    result = run_python("""
import logging
from app.core.logging_config import configure_logging
configure_logging()
original = list(logging.getLogger().handlers)
configure_logging()
assert logging.getLogger().handlers == original and len(original) == 1
try:
    raise ValueError('error-detail')
except ValueError:
    logging.getLogger('app.worker').exception('operation-failed')
""")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.stdout.count("ERROR | app.worker | [-] operation-failed") == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "Traceback (most recent call last)" in result.stdout
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "ValueError: error-detail" in result.stdout


# 业务意图：Exercise startup wiring while substituting only database/business execution.
@pytest.mark.parametrize("entrypoint", ["management", "gateway", "audit", "management_direct", "poller", "bootstrap", "status"])
def test_entrypoints_share_log_fields_and_status_stdout_stays_json(entrypoint: str) -> None:
    """Exercise startup wiring while substituting only database/business execution."""
    # 调用 run_python 获取 result，供后续业务分支继续处理。
    result = run_python(
        """
import importlib
import json
import logging
import sys
entrypoint = sys.argv[1]
if entrypoint == 'management_direct':
    import runpy
    import uvicorn
    def start(app, host, port, reload, workers, log_config):
        # The entrypoint must pass the worker budget without changing shared log routing.
        uvicorn.Config(app, host=host, port=port, reload=reload, workers=workers, log_config=log_config)
        logging.getLogger('app.main').info('entry-ready')
        logging.getLogger('uvicorn.error').info('server-ready')
        logging.getLogger('uvicorn.access').info('access-ready')
    uvicorn.run = start
    runpy.run_module('app.main', run_name='__main__')
elif entrypoint in {'management', 'gateway', 'audit'}:
    import uvicorn
    config = uvicorn.Config('app.'+entrypoint+':app')
    importlib.import_module('app.'+entrypoint)
    logging.getLogger('app.main').info('entry-ready')
    logging.getLogger('uvicorn.error').info('server-ready')
    logging.getLogger('uvicorn.access').info('%s - "%s %s HTTP/%s" %d', '127.0.0.1:123', 'GET', '/', '1.1', 200)
# 处理前置分支未命中后的兜底路径，并完成必要收尾。
else:
    entry = importlib.import_module('app.bootstrap' if entrypoint == 'bootstrap' else 'app.poller')
    async def execute(check=False, status=False, enabled_jobs=None):
        logging.getLogger(entry.__name__).info('entry-ready')
        if status:
            print(json.dumps({'jobs': []}))
    entry.async_main = execute
    sys.argv = [entry.__name__] + (['--status'] if entrypoint == 'status' else [])
    entry.main()
""",
        entrypoint,
    )
    # 根据 entrypoint == 'status' 选择对应业务分支。
    if entrypoint == "status":
        # 保证内部不变量成立，避免无效状态继续传播。
        assert json.loads(result.stdout) == {"jobs": []}
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "INFO | app.poller | [-] entry-ready" in result.stderr
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 准备 name，作为当前流程的中间状态或输出数据。
        name = "app.main" if entrypoint in {"management", "gateway", "audit", "management_direct"} else f"app.{entrypoint}"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert result.stdout.count(f"INFO | {name} | [-] entry-ready") == 1
    # 根据 entrypoint == 'api' 选择对应业务分支。
    if entrypoint in {"management", "gateway", "audit"}:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "INFO | uvicorn.error | [-] server-ready" in result.stderr
        # 保证内部不变量成立，避免无效状态继续传播。
        assert 'INFO | uvicorn.access | [-] 127.0.0.1:123 - "GET / HTTP/1.1" 200' in result.stdout
    # 根据 entrypoint == 'api_direct' 选择对应业务分支。
    elif entrypoint == "management_direct":
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "INFO | uvicorn.error | [-] server-ready" in result.stdout
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "INFO | uvicorn.access | [-] access-ready" in result.stdout


@pytest.mark.parametrize(
    "role,debug,workers,expected,port",
    [
        ("management", False, 3, 3, 8000),
        ("gateway", False, 5, 5, 8000),
        ("management", True, 3, 1, 8000),
        ("gateway", True, 3, 1, 8001),
        ("audit", True, 3, 1, 8002),
    ],
)
def test_direct_api_entrypoint_applies_workers_without_reload_conflict(
    role: str, debug: bool, workers: int, expected: int, port: int
) -> None:
    """Inspect the actual launcher options without opening a network socket."""
    result = run_python(
        """
import json
import os
import runpy
import sys
import uvicorn
os.environ["BUSTOKEN_PROCESS_ROLE"] = sys.argv[1]
from app.core.config import settings

settings.DEBUG = sys.argv[2] == "True"
settings.WEB_CONCURRENCY = int(sys.argv[3])
def start(app, **options):
    print(json.dumps({"app": app, **options}))
uvicorn.run = start
runpy.run_module("app.main", run_name="__main__")
""",
        role,
        str(debug),
        str(workers),
    )
    assert json.loads(result.stdout.splitlines()[-1]) == {
        "app": f"app.{role}:app",
        "workers": expected,
        "reload": debug,
        "host": "127.0.0.1" if debug else "0.0.0.0",
        "port": port,
        "log_config": None,
    }
    assert ("Swagger" in result.stdout) is debug
    assert "tokenplatform" not in result.stdout


# 业务意图：Production file routing and scheduled stdout use the same formatter without duplication.
def test_yaml_file_routes_and_error_levels_survive_shared_initialization(tmp_path: Path) -> None:
    """Production file routing and scheduled stdout use the same formatter without duplication."""
    # 调用 run_python 获取 result，供后续业务分支继续处理。
    result = run_python(
        """
import logging
import logging.config
from pathlib import Path
import sys
import yaml
from app.core.log_context import set_trace_id
from app.core.logging_config import configure_logging
directory = Path(sys.argv[1])
config = yaml.safe_load(Path('logging.yaml').read_text(encoding='utf-8'))
for name, handler in config['handlers'].items():
    if 'filename' in handler:
        handler['filename'] = str(directory / (name + '.log'))
logging.config.dictConfig(config)
original = list(logging.getLogger('app').handlers)
configure_logging()
configure_logging()
assert logging.getLogger('app').handlers == original
assert original[1].level == logging.ERROR
set_trace_id('shared-id')
logging.getLogger('app.example').info('ordinary-event')
logging.getLogger('app.example').error('failed-event')
logging.getLogger('uvicorn.access').info('access-event')
logging.getLogger('app.scheduled_tasks.poller').info('scheduled-event')
logging.shutdown()
""",
        str(tmp_path),
    )
    # 调用 read_text 获取 app_log，供后续业务分支继续处理。
    app_log = (tmp_path / "default.log").read_text(encoding="utf-8")
    # 调用 read_text 获取 error_log，供后续业务分支继续处理。
    error_log = (tmp_path / "error.log").read_text(encoding="utf-8")
    # 调用 read_text 获取 access_log，供后续业务分支继续处理。
    access_log = (tmp_path / "access.log").read_text(encoding="utf-8")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert app_log.count("INFO | app.example | [shared-id] ordinary-event") == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert app_log.count("ERROR | app.example | [shared-id] failed-event") == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "ordinary-event" not in error_log and error_log.count("failed-event") == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "INFO | uvicorn.access | [shared-id] access-event" in access_log
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.stdout.count("INFO | app.scheduled_tasks.poller | [shared-id] scheduled-event") == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "scheduled-event" not in app_log
