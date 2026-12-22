"""Run signed licensing regressions against installed extensions and an owned MySQL instance."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 argparse 依赖，使 check_compiled_distribution 使用标准接口完成其职责
import argparse

# 装配 hashlib 依赖，使 check_compiled_distribution 使用标准接口完成其职责
import hashlib

# 装配 importlib 依赖，使 check_compiled_distribution 使用标准接口完成其职责
import importlib

# 装配 ExtensionFileLoader 依赖，使 check_compiled_distribution 使用标准接口完成其职责
from importlib.machinery import ExtensionFileLoader

# 装配 importlib.util 依赖，使 check_compiled_distribution 使用标准接口完成其职责
import importlib.util

# 装配 json 依赖，使 check_compiled_distribution 使用标准接口完成其职责
import json

# 装配 os 依赖，使 check_compiled_distribution 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 check_compiled_distribution 使用标准接口完成其职责
from pathlib import Path

# 装配 subprocess 依赖，使 check_compiled_distribution 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 check_compiled_distribution 使用标准接口完成其职责
import sys


# 依据 sys.path、str、Path(…).resolve(…).parents、Path(…).resolve、Path 区分处理路径，保证 check_compiled_distribution 只执行适用分支
if str(Path(__file__).resolve().parents[1]) not in sys.path:
    # 调用 sys.path.insert 完成 check_compiled_distribution 此阶段的边界操作
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# 复用共享边界 tools.release_check，避免在本模块复制其规则
from tools.release_check import test_outcome

# 复用共享边界 tools.release_support，避免在本模块复制其规则
from tools.release_support import ROOT, write_json

# 复用共享边界 tools.verify_distribution，避免在本模块复制其规则
from tools.verify_distribution import COMPILED_MODULES, verify_directory


# 为 check_compiled_distribution 固定 LICENSING_TESTS 的成员与顺序，后续处理以此集合为边界
LICENSING_TESTS = (
    "test/unit/test_licensing_p0.py",
    "test/unit/test_licensing_p1.py",
    "test/unit/test_licensing_p2.py",
    "test/unit/test_licensing_sla.py",
    "test/unit/test_licensing_connections.py",
    "test/integration/test_licensing_mysql.py",
    "test/integration/test_licensing_p2_mysql.py",
    "test/integration/test_licensing_sla_mysql.py",
)


def compiled_origins(directory: Path) -> dict[str, str]:
    """Prove that the imported guard cores come from this release's native extensions."""
    # 先缓存发行包的 app 命名空间；pytest 后续加入测试源码路径不能切回原始核心。
    origins = {}
    # 逐轮处理 COMPILED_MODULES，使 compiled_origins 按声明的范围推进
    for name in COMPILED_MODULES:
        # 经 importlib.import_module 取得 module，供 compiled_origins 后续步骤使用
        module = importlib.import_module(name)
        # 经 Path(…).resolve 取得 path，供 compiled_origins 后续步骤使用
        path = Path(module.__file__).resolve()
        # 用 isinstance、module.__loader__、ExtensionFileLoader、path.is_relativ… 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not isinstance(module.__loader__, ExtensionFileLoader) or not path.is_relative_to(directory):
            # 终止 compiled_origins 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("licensing regression imported source or another release")
        # 经 path.relative_to(…).as_posix 取得 origins[name]，供 compiled_origins 后续步骤使用
        origins[name] = path.relative_to(directory).as_posix()
    # 将 origins 交还调用方，作为 compiled_origins 的处理结果
    return origins


def _worker(directory: Path, output: Path) -> int:
    """Keep the source test harness and installed application in one fresh interpreter."""
    # 此工作进程的配置只能由外层自有 MySQL 上下文传入；测试仍使用真实签名与事务。
    smoke = runtime_smoke(directory, production_only=False)
    # 保存 before 的阶段状态，供 _worker 后续判断与输出复用
    before = smoke["compiled_modules"]

    # 装配 pytest 依赖，使 _worker 使用标准接口完成其职责
    import pytest

    # 经 pytest.main 取得 result，供 _worker 后续步骤使用
    result = pytest.main([
        *(str(ROOT / name) for name in LICENSING_TESTS), "-q", "-o", "addopts=", "--no-cov",
        f"--basetemp={output / 'pytest'}", f"--junitxml={output / 'tests.xml'}",
        f"--html={output / 'tests.html'}",
    ])
    # 用 before、compiled_origins、directory 守住此处前置约束，不满足合法路径时立即拒绝继续
    if before != compiled_origins(directory):
        # 终止 _worker 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("compiled licensing imports changed during regression")
    # 调用 write_json 完成 _worker 此阶段的边界操作
    write_json(output / "origins.json", before)
    # 将 int、result 交还调用方，作为 _worker 的处理结果
    return int(result)


def runtime_smoke(directory: Path, *, production_only: bool) -> dict:
    """Verify startup metadata and the full API contract without running application lifespan."""
    # 从安装包独立加载；运行依赖环境不能靠源码目录或构建/测试工具补齐缺失文件。
    manifest = verify_directory(directory)
    # 用 production_only、any、importlib.util.find_spec、name 守住此处前置约束，不满足合法路径时立即拒绝继续
    if production_only and any(importlib.util.find_spec(name) for name in ("Cython", "pytest")):
        # 终止 runtime_smoke 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("runtime smoke requires a production-only virtual environment")
    # 调用 sys.path.insert 完成 runtime_smoke 此阶段的边界操作
    sys.path.insert(0, str(directory))
    # 经 compiled_origins 取得 origins，供 runtime_smoke 后续步骤使用
    origins = compiled_origins(directory)

    # 复用共享边界 app.dependencies，避免在本模块复制其规则
    from app.dependencies import inspect_dependencies

    # 用 inspect_dependencies(…).exit_code、inspect_dependencies 守住此处前置约束，不满足合法路径时立即拒绝继续
    if inspect_dependencies().exit_code(strict=True) != 0:
        # 终止 runtime_smoke 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("candidate runtime dependency baseline is incomplete or mismatched")

    # 复用共享边界 tools.http_contract，避免在本模块复制其规则
    from tools.http_contract import full_schema

    # 经 full_schema 取得 schema，供 runtime_smoke 后续步骤使用
    schema = full_schema(directory)
    # 用 schema、json.loads、BinOp.read_text、ROOT 守住此处前置约束，不满足合法路径时立即拒绝继续
    if schema != json.loads((ROOT / "docs/openapi/quota_eq_backend_openapi.json").read_text()):
        # 终止 runtime_smoke 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("compiled candidate changed the frozen API contract")
    # 将 production_only、origins、manifest、manifest.get、len 交还调用方，作为 runtime_smoke 的处理结果
    return {"passed": True, "production_dependencies_only": production_only, "version": manifest["version"],
            "source_head": manifest.get("source_head"), "compiled_modules": origins, "openapi_equal": True,
            "paths": len(schema["paths"])}


def run(directory: Path, output: Path) -> dict:
    """Validate a candidate using disposable loopback MySQL, never deployment settings."""
    # 先验证安装树，再创建独立证据目录；不能把旧日志合并为本次通过结果。
    manifest = verify_directory(directory)
    # 调用 output.mkdir 完成 run 此阶段的边界操作
    output.mkdir(parents=True, exist_ok=False)

    # 复用共享边界 test.support.recovery_mysql，避免在本模块复制其规则
    from test.support.recovery_mysql import owned_mysql

    # 为 run 固定 summary 的成员与顺序，后续处理以此集合为边界
    summary = {
        "passed": False,
        "version": manifest["version"],
        "target": manifest["target"],
        "manifest_sha256": hashlib.sha256((directory / "distribution.json").read_bytes()).hexdigest(),
        "source_head": manifest.get("source_head"),
        "source_dirty": manifest.get("source_dirty"),
        "source_sha256": manifest.get("source_sha256"),
    }
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 owned_mysql('BUSTOKEN_COMPILED_MYSQL_PASSWORD') 内，退出时交还上下文管理器收尾
        with owned_mysql("BUSTOKEN_COMPILED_MYSQL_PASSWORD") as database:
            # 覆盖全部数据库连接字段，不继承开发机或客户的业务数据库地址。
            env = dict(os.environ, DEBUG="true", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
                       MYSQL_HOST=database.host, MYSQL_PORT=str(database.port), MYSQL_USER=database.user,
                       MYSQL_PASSWORD="", MYSQL_DB="bustoken_compiled_check", RUN_ISOLATED_MYSQL="1",
                       BUSTOKEN_RUN_MYSQL_SCHEMA_TEST="1", PYTHONPATH=str(ROOT))
            # 保存 command 的阶段状态，供 run 后续判断与输出复用
            command = (
                "from pathlib import Path; import sys; "
                "from tools.check_compiled_distribution import _worker; "
                "sys.exit(_worker(Path(sys.argv[1]), Path(sys.argv[2])))"
            )
            # 把资源使用限定在 (output / 'tests.log').open('w') 内，退出时交还上下文管理器收尾
            with (output / "tests.log").open("w") as log:
                # 经 subprocess.run 取得 process，供 run 后续步骤使用
                process = subprocess.run(
                    [sys.executable, "-B", "-c", command, str(directory), str(output)], cwd=ROOT, env=env,
                    stdout=log, stderr=subprocess.STDOUT, check=False, timeout=900,
                )
            # 经 test_outcome 取得 outcome，供 run 后续步骤使用
            outcome = test_outcome(output / "tests.xml")
            # 调用 verify_directory 完成 run 此阶段的边界操作
            verify_directory(directory)
            # 恢复 origins 的结构化输入，后续逻辑只处理解析后的数据形状
            origins = json.loads((output / "origins.json").read_text())
            # 通过 summary.update 维护 run 的阶段集合，使后续成员处理基于最新状态
            summary.update(tests={name: outcome[name] for name in ("tests", "passed", "failures")},
                           compiled_modules=origins)
            # 保存 summary['passed'] 的阶段状态，供 run 后续判断与输出复用
            summary["passed"] = process.returncode == 0 and outcome["valid"] and not outcome["skipped"]
        # 数据库关闭失败也必须拒绝候选，不能沿用较早的测试成功状态。
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception as error:
        # 通过 summary.update 维护 run 的阶段集合，使后续成员处理基于最新状态
        summary.update(passed=False, error_type=type(error).__name__)
    # 调用 write_json 完成 run 此阶段的边界操作
    write_json(output / "summary.json", summary)
    # 将 summary 交还调用方，作为 run 的处理结果
    return summary


def main() -> int:
    """Write private test evidence and a small publishable candidate summary."""
    # 经 argparse.ArgumentParser 取得 parser，供 main 后续步骤使用
    parser = argparse.ArgumentParser(description=__doc__)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--directory", type=Path, required=True)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--output", type=Path, required=True)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--runtime-only", action="store_true")
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 依据 args.runtime_only 区分处理路径，保证 main 只执行适用分支
        if args.runtime_only:
            # 经 runtime_smoke 取得 summary，供 main 后续步骤使用
            summary = runtime_smoke(args.directory.resolve(), production_only=True)
            # 调用 args.output.mkdir 完成 main 此阶段的边界操作
            args.output.mkdir(parents=True, exist_ok=False)
            # 调用 write_json 完成 main 此阶段的边界操作
            write_json(args.output / "summary.json", summary)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 经 run 取得 summary，供 main 后续步骤使用
            summary = run(args.directory.resolve(), args.output.resolve())
        # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
        print(json.dumps(summary))
        # 将 summary 交还调用方，作为 main 的处理结果
        return 0 if summary["passed"] else 1
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (OSError, ValueError, KeyError, TypeError) as error:
        # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
        print(f"Compiled regression failed: {type(error).__name__}", file=sys.stderr)
        # 将 此分支约定的值 交还调用方，作为 main 的处理结果
        return 1


# 用 __name__ 守住此处前置约束，不满足合法路径时立即拒绝继续
if __name__ == "__main__":
    # 终止 check_compiled_distribution 此条失败路径，将异常交给调用方决定后续处理
    raise SystemExit(main())
