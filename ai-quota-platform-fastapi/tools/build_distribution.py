"""Build the first Ubuntu compiled licensing candidate from the current source."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 argparse 依赖，使 build_distribution 使用标准接口完成其职责
import argparse

# 装配 gzip 依赖，使 build_distribution 使用标准接口完成其职责
import gzip

# 装配 hashlib 依赖，使 build_distribution 使用标准接口完成其职责
import hashlib

# 装配 version 依赖，使 build_distribution 使用标准接口完成其职责
from importlib.metadata import version

# 装配 json 依赖，使 build_distribution 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 build_distribution 使用标准接口完成其职责
from pathlib import Path

# 装配 shutil 依赖，使 build_distribution 使用标准接口完成其职责
import shutil

# 装配 subprocess 依赖，使 build_distribution 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 build_distribution 使用标准接口完成其职责
import sys

# 装配 sysconfig 依赖，使 build_distribution 使用标准接口完成其职责
import sysconfig

# 装配 tarfile 依赖，使 build_distribution 使用标准接口完成其职责
import tarfile

# 装配 tempfile 依赖，使 build_distribution 使用标准接口完成其职责
import tempfile

# 装配 tomllib 依赖，使 build_distribution 使用标准接口完成其职责
import tomllib


# 依据 sys.path、str、Path(…).resolve(…).parents、Path(…).resolve、Path 区分处理路径，保证 build_distribution 只执行适用分支
if str(Path(__file__).resolve().parents[1]) not in sys.path:
    # 调用 sys.path.insert 完成 build_distribution 此阶段的边界操作
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# 复用共享边界 tools.verify_distribution，避免在本模块复制其规则
from tools.verify_distribution import COMPILED_MODULES, TARGET, current_target, require_target, verify_directory


# 保存 ROOT 的阶段状态，供 build_distribution 后续判断与输出复用
ROOT = Path(__file__).resolve().parents[1]
# 为 build_distribution 固定 BUILD_VERSIONS 的成员与顺序，后续处理以此集合为边界
BUILD_VERSIONS = {"Cython": "3.2.4", "setuptools": "84.1.0"}


def compile_licensing(staging: Path, scratch: Path) -> None:
    """Compile ordinary Python classes/functions while retaining introspection and annotations."""

    # Cython 只在构建环境安装；编译中间文件和私钥不进入运行目录或源码树。
    from Cython.Build import cythonize

    # 装配 Distribution, Extension 依赖，使 compile_licensing 使用标准接口完成其职责
    from setuptools import Distribution, Extension

    # 用 any、expected、version、name、BUILD_VERSIONS.items 守住此处前置约束，不满足合法路径时立即拒绝继续
    if any(version(name) != expected for name, expected in BUILD_VERSIONS.items()):
        # 终止 compile_licensing 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("install the exact requirements-build.txt before compiling")
    # 按此处筛选与映射规则准备 extensions，限定后续处理的数据范围
    extensions = [
        Extension(module, [str(ROOT / (module.replace(".", "/") + ".py"))], extra_compile_args=["-O2", "-g0"])
        for module in COMPILED_MODULES
    ]
    # 经 cythonize 取得 compiled，供 compile_licensing 后续步骤使用
    compiled = cythonize(
        extensions,
        build_dir=str(scratch / "generated"),
        compiler_directives={"language_level": "3", "binding": True, "annotation_typing": False},
    )
    # 经 Distribution 取得 distribution，供 compile_licensing 后续步骤使用
    distribution = Distribution({"name": "bustoken-licensing-build", "packages": [], "ext_modules": compiled})
    # 经 distribution.get_command_obj 取得 command，供 compile_licensing 后续步骤使用
    command = distribution.get_command_obj("build_ext")
    # 经 str 取得 command.build_lib，供 compile_licensing 后续步骤使用
    command.build_lib = str(staging)
    # 经 str 取得 command.build_temp，供 compile_licensing 后续步骤使用
    command.build_temp = str(scratch / "objects")
    # 调用 distribution.run_command 完成 compile_licensing 此阶段的边界操作
    distribution.run_command("build_ext")
    # 运行包只保留扩展；全部原始 Python 代码仍在公开仓库中提供。
    for module in COMPILED_MODULES:
        # 调用 BinOp.unlink 完成 compile_licensing 此阶段的边界操作
        (staging / (module.replace(".", "/") + ".py")).unlink()


def runtime_files() -> list[tuple[Path, str]]:
    """Select tracked application resources and explicit distribution inputs only."""
    # 不复制整个工作区：Git、测试、.env、签发工具、缓存和运行数据都不属于安装包。
    tracked = subprocess.check_output(["git", "ls-files", "-z", "app"], cwd=ROOT).decode().split("\0")
    # 按此处筛选与映射规则准备 selected，限定后续处理的数据范围
    selected = [(ROOT / name, name) for name in tracked if name]
    # 为 runtime_files 固定 explicit 的成员与顺序，后续处理以此集合为边界
    explicit = [
        (ROOT / "requirements.txt", "requirements.txt"),
        (ROOT / "pyproject.toml", "pyproject.toml"),
        (ROOT / "release-migrations.json", "release-migrations.json"),
        (ROOT / ".env.example", ".env.example"),
        (ROOT / "tools/verify_distribution.py", "verify_distribution.py"),
        # Ship the documented 1.12.9 recovery and DB-independent alert entrypoints.
        (ROOT / "tools/__init__.py", "tools/__init__.py"),
        (ROOT / "tools/gateway_settlement.py", "tools/gateway_settlement.py"),
        (ROOT / "tools/audit_recording_alerts.py", "tools/audit_recording_alerts.py"),
                (ROOT / "docs/operations/settlement-recovery.md", "docs/operations/settlement-recovery.md"),
        (ROOT / "docs/operations/audit-recording-alerts.md", "docs/operations/audit-recording-alerts.md"),
        (ROOT / "docs/operations/examples/nginx-service-routing.conf", "docs/operations/examples/nginx-service-routing.conf"),
        # 安装后的管理员可直接阅读已确认试用、续期、增购及零宽限恢复流程。
        (ROOT / "docs/operations/licensing-lifecycle.md", "docs/operations/licensing-lifecycle.md"),
        (ROOT / "docs/en/operations/licensing-lifecycle.md", "docs/en/operations/licensing-lifecycle.md"),
        (ROOT / "docs/operations/compiled-distribution.md", "docs/operations/compiled-distribution.md"),
        (ROOT / "docs/en/operations/compiled-distribution.md", "docs/en/operations/compiled-distribution.md"),
        (ROOT.parent / "LICENSE", "LICENSE"),
        (ROOT.parent / "NOTICE", "NOTICE"),
        (ROOT.parent / "THIRD_PARTY_NOTICES.md", "THIRD_PARTY_NOTICES.md"),
        (ROOT / "security/build-tools/Cython/LICENSE.txt", "licenses/Cython/LICENSE.txt"),
        (ROOT / "security/build-tools/Cython/COPYING.txt", "licenses/Cython/COPYING.txt"),
    ]
    # 通过 selected.extend 维护 runtime_files 的阶段集合，使后续成员处理基于最新状态
    selected.extend(explicit)
    # 逐轮处理 此处限定的输入，使 runtime_files 按声明的范围推进
    for directory in ("frontend/dist", "docs/sql/full", "docs/sql/seed", "migrations"):
        # 通过 selected.extend 维护 runtime_files 的阶段集合，使后续成员处理基于最新状态
        selected.extend(
            (path, path.relative_to(ROOT).as_posix()) for path in (ROOT / directory).rglob("*") if path.is_file()
        )
    # 保持根级第三方通知中既有仓库链接可在安装包内解析，保留逐包原许可。
    for directory in ("security/dependencies", "security/build-tools/Cython"):
        # 通过 selected.extend 维护 runtime_files 的阶段集合，使后续成员处理基于最新状态
        selected.extend(
            (path, "ai-quota-platform-fastapi/" + path.relative_to(ROOT).as_posix())
            for path in (ROOT / directory).rglob("*") if path.is_file()
        )
    # 用 BinOp.is_file、ROOT 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not (ROOT / "frontend/dist/index.html").is_file():
        # 终止 runtime_files 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("build the locked frontend before packaging")
    # 用 any、selected、path.is_symlink、_、path.is_file 守住此处前置约束，不满足合法路径时立即拒绝继续
    if any(path.is_symlink() or not path.is_file() for path, _ in selected):
        # 终止 runtime_files 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("distribution sources must be existing regular files")
    # 将 sorted、selected、item 交还调用方，作为 runtime_files 的处理结果
    return sorted(selected, key=lambda item: item[1])


def build(output: Path) -> Path:
    """Create an inventoried archive without mutating source, trust resources or application version."""
    # 只在目标 OS/ABI 内编译；不能给其他机器的二进制贴上 Ubuntu 标签。
    suffix = sysconfig.get_config_var("EXT_SUFFIX")
    # 调用 require_target 完成 build 此阶段的边界操作
    require_target(current_target(), suffix)
    # 经 runtime_files 取得 inputs，供 build 后续步骤使用
    inputs = runtime_files()
    # 按此处筛选与映射规则准备 original，限定后续处理的数据范围
    original = {name: hashlib.sha256(path.read_bytes()).hexdigest() for path, name in inputs}
    # 经 hashlib.sha256(…).hexdigest 取得 source_digest，供 build 后续步骤使用
    source_digest = hashlib.sha256(json.dumps(original, sort_keys=True).encode()).hexdigest()
    # 保存 app_version 的阶段状态，供 build 后续判断与输出复用
    app_version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    # 经 subprocess.check_output(…).strip 取得 head，供 build 后续步骤使用
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    # 经 bool 取得 dirty，供 build 后续步骤使用
    dirty = bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True))
    # 按此处筛选与映射规则准备 build_sources，限定后续处理的数据范围
    build_sources = {
        name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        for name in ("tools/build_distribution.py", "requirements-build.txt", "pyproject.toml")
    }
    # 调用 output.mkdir 完成 build 此阶段的边界操作
    output.mkdir(parents=True, exist_ok=True)
    # 保存 archive 的阶段状态，供 build 后续判断与输出复用
    archive = output / f"bustoken-{app_version}-ubuntu24.04-x86_64-cp312-{source_digest[:12]}.tar.gz"
    # 经 archive.with_suffix 取得 checksum，供 build 后续步骤使用
    checksum = archive.with_suffix(archive.suffix + ".sha256")
    # 用 archive.exists、archive.is_symlink、checksum.exists、checksum.is_sy… 守住此处前置约束，不满足合法路径时立即拒绝继续
    if archive.exists() or archive.is_symlink() or checksum.exists() or checksum.is_symlink():
        # 终止 build 此条失败路径，将异常交给调用方决定后续处理
        raise FileExistsError("candidate archive already exists")
    # 把资源使用限定在 tempfile.TemporaryDirectory(prefix='bustoken-buil… 内，退出时交还上下文管理器收尾
    with tempfile.TemporaryDirectory(prefix="bustoken-build-") as temporary:
        # 经 Path 取得 scratch，供 build 后续步骤使用
        scratch = Path(temporary)
        # 保存 staging 的阶段状态，供 build 后续判断与输出复用
        staging = scratch / "release"
        # 调用 staging.mkdir 完成 build 此阶段的边界操作
        staging.mkdir()
        # 逐轮处理 inputs，使 build 按声明的范围推进
        for source, name in inputs:
            # 保存 destination 的阶段状态，供 build 后续判断与输出复用
            destination = staging / name
            # 调用 destination.parent.mkdir 完成 build 此阶段的边界操作
            destination.parent.mkdir(parents=True, exist_ok=True)
            # 调用 shutil.copyfile 完成 build 此阶段的边界操作
            shutil.copyfile(source, destination)
        (staging / "SOURCE.md").write_text(
            "# Corresponding Source\n\n"
            "Source: https://github.com/woody-diadi/bustoken\n\n"
            f"Build revision: {head}\nWorking tree changed: {dirty}\n\n"
            "Provide the exact matching source snapshot and build scripts alongside this archive. "
            "An upstream revision alone does not cover unpublished modifications. "
            "Compiled licensing modules remain covered by AGPL-3.0-only.\n",
            encoding="utf-8",
        )
        # Root entry links must resolve from the installed root, in both languages.
        (staging / "INSTALL.md").write_text(
            "# Bustoken installation / 安装指南\n\n"
            "[中文](docs/operations/compiled-distribution.md) · "
            "[English](docs/en/operations/compiled-distribution.md)\n",
            encoding="utf-8",
        )
        # 调用 compile_licensing 完成 build 此阶段的边界操作
        compile_licensing(staging, scratch)
        # 经 sorted 取得 payload，供 build 后续步骤使用
        payload = sorted(path for path in staging.rglob("*") if path.is_file())
        # 按此处筛选与映射规则准备 inventory，限定后续处理的数据范围
        inventory = {
            path.relative_to(staging).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in payload
        }
        # 为 build 固定 manifest 的成员与顺序，后续处理以此集合为边界
        manifest = {
            "format": "bustoken-compiled-v1",
            "version": app_version,
            "target": TARGET,
            "extension_suffix": suffix,
            "compiled_modules": list(COMPILED_MODULES),
            "build_tools": BUILD_VERSIONS,
            "source_head": head,
            "source_dirty": dirty,
            "source_sha256": source_digest,
            "build_sources": build_sources,
            "files": inventory,
        }
        # 通过 BinOp.write_text 交付 build 的输出，使调用方或后续步骤取得结果
        (staging / "distribution.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        # 调用 verify_directory 完成 build 此阶段的边界操作
        verify_directory(staging)
        # 每次压缩使用固定元数据；独占创建归档，不覆盖另一候选或旧发行包。
        try:
            # 把资源使用限定在 archive.open('xb'), gzip.GzipFile(fileobj=archive_stream, mode='wb', …, tarfile.open(fileobj=com…
            with (
                archive.open("xb") as archive_stream,
                gzip.GzipFile(fileobj=archive_stream, mode="wb", filename="", mtime=0) as compressed,
                tarfile.open(fileobj=compressed, mode="w") as package,
            ):
                # 逐轮处理 sorted、path、staging.rglob、path.is_file，使 build 按声明的范围推进
                for path in sorted(path for path in staging.rglob("*") if path.is_file()):
                    # 经 package.gettarinfo 取得 info，供 build 后续步骤使用
                    info = package.gettarinfo(str(path), arcname=path.relative_to(staging).as_posix())
                    # 保存 info.uid, info.gid, info.mtime 的阶段状态，供 build 后续判断与输出复用
                    info.uid = info.gid = info.mtime = 0
                    # 保存 info.uname, info.gname 的阶段状态，供 build 后续判断与输出复用
                    info.uname = info.gname = ""
                    # 保存 info.mode 的阶段状态，供 build 后续判断与输出复用
                    info.mode = 0o644
                    # 把资源使用限定在 path.open('rb') 内，退出时交还上下文管理器收尾
                    with path.open("rb") as data:
                        # 调用 package.addfile 完成 build 此阶段的边界操作
                        package.addfile(info, data)
            # 用 original、name、hashlib.sha256(…).hexdigest、inputs、path 守住此处前置约束，不满足合法路径时立即拒绝继续
            if original != {name: hashlib.sha256(path.read_bytes()).hexdigest() for path, name in inputs}:
                # 终止 build 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("distribution inputs changed during compilation")
            # 用 build_sources、name、hashlib.sha256(…).hexdigest、hashlib.sha256、Bi… 守住此处前置约束，不满足合法路径时立即拒绝继续
            if build_sources != {
                name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in build_sources
            }:
                # 终止 build 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("build tools changed during compilation")
        # 捕获此处列出的异常，按该分支的规则处理失败
        except Exception:
            # 调用 archive.unlink 完成 build 此阶段的边界操作
            archive.unlink(missing_ok=True)
            # 终止 build 此条失败路径，将异常交给调用方决定后续处理
            raise
    # 仅输出制品路径与 SHA-256，不读取部署配置或签发私钥。
    with checksum.open("x") as checksum_stream:
        # 通过 checksum_stream.write 交付 build 的输出，使调用方或后续步骤取得结果
        checksum_stream.write(hashlib.sha256(archive.read_bytes()).hexdigest() + "  " + archive.name + "\n")
    # 将 archive 交还调用方，作为 build 的处理结果
    return archive


def main() -> int:
    """Build a local candidate; this command never publishes or activates it."""
    # 发行候选默认进入 Git 忽略的 dist；调用方可指定独立交付目录。
    parser = argparse.ArgumentParser(description=__doc__)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
        print(build(args.output.resolve()))
        # 将 此分支约定的值 交还调用方，作为 main 的处理结果
        return 0
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception as error:
        # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
        print(f"Candidate build failed: {type(error).__name__}", file=sys.stderr)
        # 将 此分支约定的值 交还调用方，作为 main 的处理结果
        return 1


# 用 __name__ 守住此处前置约束，不满足合法路径时立即拒绝继续
if __name__ == "__main__":
    # 终止 build_distribution 此条失败路径，将异常交给调用方决定后续处理
    raise SystemExit(main())
