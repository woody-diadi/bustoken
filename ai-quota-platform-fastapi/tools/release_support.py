"""Shared source inventory and evidence helpers for local release checks."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime 依赖，使 release_support 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 hashlib 依赖，使 release_support 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 release_support 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 release_support 使用标准接口完成其职责
from pathlib import Path

# 装配 subprocess 依赖，使 release_support 使用标准接口完成其职责
import subprocess

# 装配 Any 依赖，使 release_support 使用标准接口完成其职责
from typing import Any


# 保存 ROOT 的阶段状态，供 release_support 后续判断与输出复用
ROOT = Path(__file__).resolve().parents[1]
# 保存 REPOSITORY 的阶段状态，供 release_support 后续判断与输出复用
REPOSITORY = ROOT.parent


def git(*arguments: str) -> bytes:
    """Read repository state without shell interpolation."""
    # 所有 Git 参数独立传递，避免文件名或 ref 被解释成命令。
    return subprocess.check_output(["git", *arguments], cwd=REPOSITORY, stderr=subprocess.DEVNULL)


def timestamp() -> str:
    """Use an explicit UTC timestamp for reproducible evidence interpretation."""
    # 本机时区不影响扫描和验收记录的排序。
    return datetime.now(UTC).isoformat()


def digest(data: bytes) -> str:
    """Hash exact artifact bytes."""
    # 对制品使用原始字节摘要，不能把内容变化当作行尾差异忽略。
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, value: Any) -> None:
    """Persist a UTF-8 report without exposing values in console logs."""
    # 敏感审查输出由调用方放在忽略目录，终端只报告统计。
    path.parent.mkdir(parents=True, exist_ok=True)
    # 通过 path.write_text 交付 write_json 的输出，使调用方或后续步骤取得结果
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def source_paths(repository: Path = REPOSITORY) -> list[Path]:
    """List tracked and visible new files, excluding ignored runtime data."""
    # 新代码也纳入候选，不把未提交工作树冒充为 HEAD。
    raw = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=repository,
    )
    # 将 sorted、repository、name、name.decode、raw.split 交还调用方，作为 source_paths 的处理结果
    return sorted({repository / name.decode("utf-8") for name in raw.split(b"\0") if name})


def private_path(name: str) -> bool:
    """Recognize runtime and workspace material that must never be exported."""
    # 基于路径组件限制运行目录，同时允许明确命名的配置示例。
    path = Path(name)
    # 按此处筛选与映射规则准备 parts，限定后续处理的数据范围
    parts = {part.lower() for part in path.parts}
    # 经 path.name.lower 取得 base，供 private_path 后续步骤使用
    base = path.name.lower()
    # 为 private_path 固定 forbidden 的成员与顺序，后续处理以此集合为边界
    forbidden = {".git", ".agents", ".codex", "stu", "node_modules", "__pycache__", ".pytest_cache",
                 ".mypy_cache", ".ruff_cache", ".venv", "venv", "archived-file", "uploads", "logs", "runtime", "var",
                 ".sync", "private", "private-tools", "licensing-issuer"}
    # 将 bool、base、base.endswith、parts、forbidden 交还调用方，作为 private_path 的处理结果
    return bool(parts & forbidden) or base in {"license.key", "licensing_issuer.py"} or (
        base.startswith(".env") and not base.endswith((".example", ".sample", ".template"))
    ) or base.endswith((".db", ".sqlite", ".pem", ".p12", ".pfx", ".key", ".log", ".license", ".license.json", ".pkcs8", ".p8"))


def source_snapshot(*, application_only: bool = False) -> dict[str, Any]:
    """Bind evidence to HEAD plus exact visible source hashes and dirty state."""
    # 已暂存删除的运行原件不在 source_paths 中，仍由材料审查单独登记。
    files: dict[str, str] = {}
    # 逐轮处理 source_paths，使 source_snapshot 按声明的范围推进
    for path in source_paths():
        # 经 path.relative_to(…).as_posix 取得 name，供 source_snapshot 后续步骤使用
        name = path.relative_to(REPOSITORY).as_posix()
        # 依据 private_path、name、path.is_file 区分处理路径，保证 source_snapshot 只执行适用分支
        if not path.is_file() or private_path(name):
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 依据 application_only、name.startswith 区分处理路径，保证 source_snapshot 只执行适用分支
        if application_only and not name.startswith("ai-quota-platform-fastapi/app/"):
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 用 path.is_symlink、path.resolve(…).is_relative_to、REPOSITORY.resolv… 守住此处前置约束，不满足合法路径时立即拒绝继续
        if path.is_symlink() or not path.resolve().is_relative_to(REPOSITORY.resolve()):
            # 终止 source_snapshot 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("source snapshot contains an unsafe path")
        # 经 digest 取得 files[name]，供 source_snapshot 后续步骤使用
        files[name] = digest(path.read_bytes())
    # 将 files、git(…).decode(…).strip、bool、digest、git 交还调用方，作为 source_snapshot 的处理结果
    return {
        "head": git("rev-parse", "HEAD").decode().strip(),
        "dirty": bool(git("status", "--porcelain")),
        "files": files,
        "source_sha256": digest(json.dumps(files, sort_keys=True).encode()),
    }
