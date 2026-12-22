"""Verify or install a compiled candidate without changing services or databases."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 argparse 依赖，使 verify_distribution 使用标准接口完成其职责
import argparse

# 装配 hashlib 依赖，使 verify_distribution 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 verify_distribution 使用标准接口完成其职责
import json

# 装配 os 依赖，使 verify_distribution 使用标准接口完成其职责
import os

# 装配 Path, PurePosixPath 依赖，使 verify_distribution 使用标准接口完成其职责
from pathlib import Path, PurePosixPath

# 装配 platform 依赖，使 verify_distribution 使用标准接口完成其职责
import platform

# 装配 re 依赖，使 verify_distribution 使用标准接口完成其职责
import re

# 装配 sys 依赖，使 verify_distribution 使用标准接口完成其职责
import sys

# 装配 sysconfig 依赖，使 verify_distribution 使用标准接口完成其职责
import sysconfig

# 装配 tarfile 依赖，使 verify_distribution 使用标准接口完成其职责
import tarfile

# 装配 tempfile 依赖，使 verify_distribution 使用标准接口完成其职责
import tempfile

# 装配 Any 依赖，使 verify_distribution 使用标准接口完成其职责
from typing import Any


# 首个候选沿用现有 Ubuntu CI；不同 OS/架构/ABI 必须另行构建与验收。
TARGET = {"os": "ubuntu", "version": "24.04", "machine": "x86_64", "python": "3.12", "implementation": "cpython"}
# 为 verify_distribution 固定 COMPILED_MODULES 的成员与顺序，后续处理以此集合为边界
COMPILED_MODULES = (
    "app.domains.platform.licensing_catalog",
    "app.domains.platform.licensing_crypto",
    "app.domains.platform.services.licensing_service",
    "app.domains.platform.services.licensing_enforcement",
)
# 保存 MAX_BYTES 的阶段状态，供 verify_distribution 后续判断与输出复用
MAX_BYTES = 256 * 1024 * 1024
# 保存 MAX_FILES 的阶段状态，供 verify_distribution 后续判断与输出复用
MAX_FILES = 10000


def current_target() -> dict[str, str]:
    """Describe the actual execution environment, without reading application configuration."""
    # ABI 与平台来自当前解释器/OS，不由授权文件或安装参数覆盖。
    system = platform.freedesktop_os_release() if sys.platform.startswith("linux") else {}
    # 将 sys.implementation.name、system.get、platform.machine、s… 交还调用方，作为 current_target 的处理结果
    return {
        "os": system.get("ID", ""),
        "version": system.get("VERSION_ID", ""),
        "machine": platform.machine(),
        "python": f"{sys.version_info.major}.{sys.version_info.minor}",
        "implementation": sys.implementation.name,
    }


def require_target(target: dict[str, str], suffix: str) -> None:
    """Reject incompatible candidates before importing extensions or writing installation files."""
    # Python 补丁版本可不同，但 CPython ABI、OS 与 CPU 必须完全匹配。
    if target != TARGET or current_target() != TARGET or suffix != sysconfig.get_config_var("EXT_SUFFIX"):
        # 终止 require_target 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("candidate requires Ubuntu 24.04 / x86_64 / CPython 3.12 with a matching extension ABI")


def safe_name(name: str) -> str:
    """Reject traversal, ambiguous names and runtime/private material from an archive."""
    # 安装包只接收普通相对文件；不能借链接、重复路径或 .env 注入覆盖配置。
    path = PurePosixPath(name)
    # 用 name、path.is_absolute、path.parts、str、any 守住此处前置约束，不满足合法路径时立即拒绝继续
    if (
        not name
        or "\\" in name
        or path.is_absolute()
        or ".." in path.parts
        or str(path) != name
        or (any(part.startswith(".") for part in path.parts) and name != ".env.example")
    ):
        # 终止 safe_name 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("invalid candidate path")
    # 用 any、part、path.parts 守住此处前置约束，不满足合法路径时立即拒绝继续
    if any(
        part in {"var", "logs", "uploads", "__pycache__", "node_modules", "licensing-issuer"} for part in path.parts
    ):
        # 终止 safe_name 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("runtime data is not a distribution resource")
    # 用 path.suffix.lower 守住此处前置约束，不满足合法路径时立即拒绝继续
    if path.suffix.lower() in {".pem", ".key", ".pfx", ".p12", ".pyc", ".db", ".sqlite", ".sqlite3"}:
        # 终止 safe_name 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("private or generated runtime material is not allowed")
    # 将 name 交还调用方，作为 safe_name 的处理结果
    return name


def validate_manifest(raw: bytes) -> dict[str, Any]:
    """Require an explicit file inventory and compiled modules for the declared ABI."""
    # 清单有界且不接受未知格式；摘要校验只证明制品完整性，不替代发行渠道信任。
    if len(raw) > 2 * 1024 * 1024:
        # 终止 validate_manifest 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("candidate manifest is too large")
    # 恢复 manifest 的结构化输入，后续逻辑只处理解析后的数据形状
    manifest = json.loads(raw)
    # 用 isinstance、manifest、dict 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(manifest, dict):
        # 终止 validate_manifest 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("invalid candidate manifest")
    # 用 manifest.get、list、COMPILED_MODULES 守住此处前置约束，不满足合法路径时立即拒绝继续
    if manifest.get("format") != "bustoken-compiled-v1" or manifest.get("compiled_modules") != list(COMPILED_MODULES):
        # 终止 validate_manifest 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("invalid candidate format or compiled module set")
    # 用 isinstance、str、re.fullmatch、manifest.get 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(manifest.get("version"), str) or not re.fullmatch(r"\d+\.\d+\.\d+", manifest["version"]):
        # 终止 validate_manifest 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("invalid candidate application version")
    # 调用 require_target 完成 validate_manifest 此阶段的边界操作
    require_target(manifest["target"], manifest["extension_suffix"])
    # 保存 files 的阶段状态，供 validate_manifest 后续判断与输出复用
    files = manifest["files"]
    # 用 files、MAX_FILES、isinstance、dict、len 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(files, dict) or not files or len(files) > MAX_FILES:
        # 终止 validate_manifest 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("invalid candidate inventory")
    # 逐轮处理 files.items，使 validate_manifest 按声明的范围推进
    for name, digest in files.items():
        # 调用 safe_name 完成 validate_manifest 此阶段的边界操作
        safe_name(name)
        # 用 name、isinstance、digest、str、re.fullmatch 守住此处前置约束，不满足合法路径时立即拒绝继续
        if name == "distribution.json" or not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
            # 终止 validate_manifest 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("invalid candidate digest")
    # 逐轮处理 COMPILED_MODULES，使 validate_manifest 按声明的范围推进
    for module in COMPILED_MODULES:
        # 经 module.replace 取得 stem，供 validate_manifest 后续步骤使用
        stem = module.replace(".", "/")
        # 用 files、stem、manifest 守住此处前置约束，不满足合法路径时立即拒绝继续
        if stem + ".py" in files or stem + manifest["extension_suffix"] not in files:
            # 终止 validate_manifest 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("compiled licensing module is missing or shadowed by source")
    # 为 validate_manifest 固定 required 的成员与顺序，后续处理以此集合为边界
    required = {
        "app/__init__.py",
        ".env.example",
        "INSTALL.md",
        "LICENSE",
        "NOTICE",
        "SOURCE.md",
        "THIRD_PARTY_NOTICES.md",
        "requirements.txt",
        "pyproject.toml",
        "verify_distribution.py",
        "frontend/dist/index.html",
        "app/domains/platform/licensing_resources/public-keys.json",
        "app/domains/platform/licensing_resources/community-policy.json",
    }
    # 用 required、files.keys 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not required <= files.keys():
        # 终止 validate_manifest 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("candidate is missing runtime or trust resources")
    # 将 manifest 交还调用方，作为 validate_manifest 的处理结果
    return manifest


def verify_directory(directory: Path) -> dict[str, Any]:
    """Check an unpacked, unused release tree before creating its virtual environment."""
    # 配置和运行数据应在独立共享目录；验证不初始化部署标识或连接数据库。
    manifest = validate_manifest((directory / "distribution.json").read_bytes())
    # 经 set 取得 actual，供 verify_directory 后续步骤使用
    actual = set()
    # 逐轮处理 directory.rglob，使 verify_directory 按声明的范围推进
    for path in directory.rglob("*"):
        # 用 path.is_symlink 守住此处前置约束，不满足合法路径时立即拒绝继续
        if path.is_symlink():
            # 终止 verify_directory 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("candidate tree contains a link")
        # 依据 path.is_file 区分处理路径，保证 verify_directory 只执行适用分支
        if path.is_file():
            # 通过 actual.add 维护 verify_directory 的阶段集合，使后续成员处理基于最新状态
            actual.add(path.relative_to(directory).as_posix())
    # 用 actual、set、manifest 守住此处前置约束，不满足合法路径时立即拒绝继续
    if actual != set(manifest["files"]) | {"distribution.json"}:
        # 终止 verify_directory 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("candidate file inventory differs from its manifest")
    # 逐轮处理 manifest[索引].items、manifest，使 verify_directory 按声明的范围推进
    for name, expected in manifest["files"].items():
        # 用 expected、hashlib.sha256(…).hexdigest、hashlib.sha256、BinOp.read_b… 守住此处前置约束，不满足合法路径时立即拒绝继续
        if hashlib.sha256((directory / name).read_bytes()).hexdigest() != expected:
            # 终止 verify_directory 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("candidate file digest mismatch")
    # 将 manifest 交还调用方，作为 verify_directory 的处理结果
    return manifest


def install_archive(archive: Path, destination: Path) -> dict[str, Any]:
    """Install only into a new directory after validating every archive member."""
    # 安装/更新均采用并排目录，已有目录、.env、数据和旧发行物不被覆盖。
    if destination.exists() or destination.is_symlink():
        # 终止 install_archive 此条失败路径，将异常交给调用方决定后续处理
        raise FileExistsError("installation destination already exists")
    # 把资源使用限定在 tarfile.open(archive, 'r:gz') 内，退出时交还上下文管理器收尾
    with tarfile.open(archive, "r:gz") as package:
        # 为 install_archive 固定 members 的成员与顺序，后续处理以此集合为边界
        members = []
        # 保存 total 的阶段状态，供 install_archive 后续判断与输出复用
        total = 0
        # 逐轮处理 package，使 install_archive 按声明的范围推进
        for item in package:
            # 推进 total 的累计状态，让后续判定包含本轮处理结果
            total += item.size
            # 用 total、MAX_BYTES、item.size、len、members 守住此处前置约束，不满足合法路径时立即拒绝继续
            if len(members) >= MAX_FILES + 1 or total > MAX_BYTES or item.size < 0:
                # 终止 install_archive 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("candidate archive exceeds resource limits")
            # 用 item.name、item.size 守住此处前置约束，不满足合法路径时立即拒绝继续
            if item.name == "distribution.json" and item.size > 2 * 1024 * 1024:
                # 终止 install_archive 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("candidate manifest is too large")
            # 通过 members.append 维护 install_archive 的阶段集合，使后续成员处理基于最新状态
            members.append(item)
        # 按此处筛选与映射规则准备 names，限定后续处理的数据范围
        names = [safe_name(item.name) for item in members]
        # 用 any、len、names、set、item 守住此处前置约束，不满足合法路径时立即拒绝继续
        if len(set(names)) != len(names) or any(not item.isfile() for item in members):
            # 终止 install_archive 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("candidate archive contains duplicates or non-regular files")
        # 用 names 守住此处前置约束，不满足合法路径时立即拒绝继续
        if "distribution.json" not in names:
            # 终止 install_archive 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("candidate manifest is missing")
        # 经 package.extractfile 取得 resource，供 install_archive 后续步骤使用
        resource = package.extractfile("distribution.json")
        # 核对 resource 满足 install_archive 的预期契约
        assert resource is not None
        # 经 validate_manifest 取得 manifest，供 install_archive 后续步骤使用
        manifest = validate_manifest(resource.read())
        # 用 set、names、manifest 守住此处前置约束，不满足合法路径时立即拒绝继续
        if set(names) != set(manifest["files"]) | {"distribution.json"}:
            # 终止 install_archive 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("candidate archive inventory differs from its manifest")
        # 调用 destination.parent.mkdir 完成 install_archive 此阶段的边界操作
        destination.parent.mkdir(parents=True, exist_ok=True)
        # 临时目录由本次操作独占；失败只清理自己创建的暂存目录。
        with tempfile.TemporaryDirectory(prefix="bustoken-install-", dir=destination.parent) as temporary:
            # 保存 staging 的阶段状态，供 install_archive 后续判断与输出复用
            staging = Path(temporary) / "release"
            # 调用 staging.mkdir 完成 install_archive 此阶段的边界操作
            staging.mkdir()
            # 逐轮处理 members，使 install_archive 按声明的范围推进
            for item in members:
                # 经 package.extractfile 取得 resource，供 install_archive 后续步骤使用
                resource = package.extractfile(item)
                # 核对 resource 满足 install_archive 的预期契约
                assert resource is not None
                # 保存 payload 的本次读取快照，后续校验以同一份输入为准
                payload = resource.read()
                # 用 item.name、hashlib.sha256(…).hexdigest、manifest、hashlib.sha256、pa… 守住此处前置约束，不满足合法路径时立即拒绝继续
                if (
                    item.name != "distribution.json"
                    and hashlib.sha256(payload).hexdigest() != manifest["files"][item.name]
                ):
                    # 终止 install_archive 此条失败路径，将异常交给调用方决定后续处理
                    raise ValueError("candidate archive digest mismatch")
                # 保存 path 的阶段状态，供 install_archive 后续判断与输出复用
                path = staging / item.name
                # 调用 path.parent.mkdir 完成 install_archive 此阶段的边界操作
                path.parent.mkdir(parents=True, exist_ok=True)
                # 通过 path.write_bytes 交付 install_archive 的输出，使调用方或后续步骤取得结果
                path.write_bytes(payload)
                # 调用 path.chmod 完成 install_archive 此阶段的边界操作
                path.chmod(0o644)
            # 调用 verify_directory 完成 install_archive 此阶段的边界操作
            verify_directory(staging)
            # mkdir 独占保留目标名，避免两个并发安装替换彼此或覆盖既有目录。
            destination.mkdir()
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 调用 os.replace 完成 install_archive 此阶段的边界操作
                os.replace(staging, destination)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except OSError:
                # 调用 destination.rmdir 完成 install_archive 此阶段的边界操作
                destination.rmdir()
                # 终止 install_archive 此条失败路径，将异常交给调用方决定后续处理
                raise
    # 将 manifest 交还调用方，作为 install_archive 的处理结果
    return manifest


def main() -> int:
    """Verify a directory or unpack a trusted candidate without activating it."""
    # 默认操作只校验；安装必须给出归档和全新的目标路径。
    parser = argparse.ArgumentParser(description=__doc__)
    # 经 parser.add_mutually_exclusive_group 取得 group，供 main 后续步骤使用
    group = parser.add_mutually_exclusive_group(required=True)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    group.add_argument("--directory", type=Path)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    group.add_argument("--archive", type=Path)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--destination", type=Path)
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 依据 args.archive 区分处理路径，保证 main 只执行适用分支
        if args.archive:
            # 用 args.destination 守住此处前置约束，不满足合法路径时立即拒绝继续
            if args.destination is None:
                # 终止 main 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("--destination is required when installing an archive")
            # 经 install_archive 取得 manifest，供 main 后续步骤使用
            manifest = install_archive(args.archive, args.destination)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 用 args.destination 守住此处前置约束，不满足合法路径时立即拒绝继续
            if args.destination is not None:
                # 终止 main 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("--destination requires --archive")
            # 经 verify_directory 取得 manifest，供 main 后续步骤使用
            manifest = verify_directory(args.directory)
        # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
        print(json.dumps({"verified": True, "version": manifest["version"], "target": manifest["target"]}))
        # 将 此分支约定的值 交还调用方，作为 main 的处理结果
        return 0
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (OSError, ValueError, KeyError, TypeError, tarfile.TarError) as error:
        # 异常正文可能包含本机路径；公开输出只保留失败类型。
        print(f"Candidate validation failed: {type(error).__name__}", file=sys.stderr)
        # 将 此分支约定的值 交还调用方，作为 main 的处理结果
        return 1


# 用 __name__ 守住此处前置约束，不满足合法路径时立即拒绝继续
if __name__ == "__main__":
    # 终止 verify_distribution 此条失败路径，将异常交给调用方决定后续处理
    raise SystemExit(main())
