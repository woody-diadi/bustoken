"""Plan explicit application-directory cleanup without reading or backing up secrets.

Callers must supply every configured secret/reference path, including future run
journals. Name-based protection is a conservative fallback, not secret discovery.
Deletion is descriptor-relative, never follows a removable symlink, and visits
only the entries recorded by the plan. Stop writers before executing; a reviewed
plan can be refreshed after stopping them without changing its scope. The only
content reads are hashes of explicitly identified, unprotected public source.
"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 hashlib 依赖，使 beta_reset_cleanup 使用标准接口完成其职责
import hashlib

# 装配 os 依赖，使 beta_reset_cleanup 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 beta_reset_cleanup 使用标准接口完成其职责
from pathlib import Path

# 装配 pwd 依赖，使 beta_reset_cleanup 使用标准接口完成其职责
import pwd

# 装配 stat 依赖，使 beta_reset_cleanup 使用标准接口完成其职责
import stat

# 装配 Any 依赖，使 beta_reset_cleanup 使用标准接口完成其职责
from typing import Any


class CleanupError(ValueError):
    """Unsafe scope or a changed filesystem; no automatic retry is appropriate."""


# 为 beta_reset_cleanup 固定 _SHARED_ROOTS 的成员与顺序，后续处理以此集合为边界
_SHARED_ROOTS = {
    "/", "/etc", "/var", "/var/log", "/var/lib", "/var/cache", "/var/spool", "/var/tmp",
    "/run", "/run/user", "/run/secrets", "/tmp", "/home", "/root", "/usr", "/usr/local",
    "/usr/share", "/usr/lib", "/opt", "/srv", "/workspace", "/workspace/shared",
    "/bin", "/sbin", "/lib", "/lib64", "/boot", "/dev", "/proc", "/sys", "/mnt", "/media",
    "/var/log/journal", "/run/log", "/run/log/journal",
}
# 为 beta_reset_cleanup 固定 _SECRET_SUFFIXES 的成员与顺序，后续处理以此集合为边界
_SECRET_SUFFIXES = {".pem", ".key", ".crt", ".cer", ".p12", ".pfx", ".jks", ".keystore"}
# 为 beta_reset_cleanup 固定 _SECRET_NAMES 的成员与顺序，后续处理以此集合为边界
_SECRET_NAMES = {
    ".git", "keys", "certs", "secrets", ".ssh", "credentials", "credential", "secret",
    "password", "passwords", "id_rsa", "id_ed25519", "id_ecdsa", "id_dsa", "private_key",
    "private-key", "deploy.local.json", "credentials.json", "secrets.json",
}
# 按此处筛选与映射规则准备 _SYSTEM_TREES，限定后续处理的数据范围
_SYSTEM_TREES = {
    Path(value) for value in (
        "/usr", "/bin", "/sbin", "/lib", "/lib64", "/boot", "/dev", "/proc", "/sys",
        "/etc/mysql", "/etc/nginx", "/etc/ssl", "/etc/letsencrypt",
        "/var/lib/mysql", "/var/lib/redis", "/var/log/nginx",
    )
}


# 定义函数 _absolute，接收 value
def _absolute(value: Path | str) -> Path:
    # 经 Path 取得 path，供 _absolute 后续步骤使用
    path = Path(value)
    # 用 path.parts、path.is_absolute、str 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not path.is_absolute() or ".." in path.parts or "\x00" in str(path):
        # 终止 _absolute 此条失败路径，将异常交给调用方决定后续处理
        raise CleanupError(f"Cleanup paths must be absolute without '..': {path}")
    # 将 path 交还调用方，作为 _absolute 的处理结果
    return path


# 定义函数 _resolve，接收 path
def _resolve(path: Path) -> Path:
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将 path.resolve 交还调用方，作为 _resolve 的处理结果
        return path.resolve(strict=False)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (OSError, RuntimeError) as error:
        # 终止 _resolve 此条失败路径，将异常交给调用方决定后续处理
        raise CleanupError(f"Cannot resolve cleanup path: {path}") from error


def _resolution_chain(path: Path) -> tuple[Path, set[Path], set[Path]]:
    """Keep every link and traversed directory, including components preceding '..'."""
    # 经 Path 取得 current，供 _resolution_chain 后续步骤使用
    current = Path("/")
    # 经 list 取得 pending，供 _resolution_chain 后续步骤使用
    pending = list(path.parts[1:])
    # 经 set 取得 links，供 _resolution_chain 后续步骤使用
    links: set[Path] = set()
    # 经 set 取得 directories，供 _resolution_chain 后续步骤使用
    directories: set[Path] = set()
    # 保存 hops 的阶段状态，供 _resolution_chain 后续判断与输出复用
    hops = 0
    # 逐轮处理 pending，使 _resolution_chain 按声明的范围推进
    while pending:
        # 经 pending.pop 取得 part，供 _resolution_chain 后续步骤使用
        part = pending.pop(0)
        # 依据 part 区分处理路径，保证 _resolution_chain 只执行适用分支
        if part == "..":
            # 保存 current 的阶段状态，供 _resolution_chain 后续判断与输出复用
            current = current.parent
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 保存 candidate 的阶段状态，供 _resolution_chain 后续判断与输出复用
        candidate = current / part
        # 经 _metadata 取得 metadata，供 _resolution_chain 后续步骤使用
        metadata = _metadata(candidate, identity_only=True)
        # 依据 metadata、stat.S_ISLNK 区分处理路径，保证 _resolution_chain 只执行适用分支
        if metadata is not None and stat.S_ISLNK(metadata["mode"]):
            # 推进 hops 的累计状态，让后续判定包含本轮处理结果
            hops += 1
            # 用 hops 守住此处前置约束，不满足合法路径时立即拒绝继续
            if hops > 40:
                # 终止 _resolution_chain 此条失败路径，将异常交给调用方决定后续处理
                raise CleanupError(f"Too many protected symlink hops: {path}")
            # 通过 links.add 维护 _resolution_chain 的阶段集合，使后续成员处理基于最新状态
            links.add(candidate)
            # 经 Path 取得 target，供 _resolution_chain 后续步骤使用
            target = Path(metadata["target"])
            # 依据 target.is_absolute 区分处理路径，保证 _resolution_chain 只执行适用分支
            if target.is_absolute():
                # 经 Path 取得 current，供 _resolution_chain 后续步骤使用
                current = Path("/")
                # 保存 pending 的阶段状态，供 _resolution_chain 后续判断与输出复用
                pending = list(target.parts[1:]) + pending
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 保存 pending 的阶段状态，供 _resolution_chain 后续判断与输出复用
                pending = list(target.parts) + pending
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 依据 metadata、stat.S_ISDIR 区分处理路径，保证 _resolution_chain 只执行适用分支
        if metadata is not None and stat.S_ISDIR(metadata["mode"]):
            # 通过 directories.add 维护 _resolution_chain 的阶段集合，使后续成员处理基于最新状态
            directories.add(candidate)
        # 用 pending、metadata 守住此处前置约束，不满足合法路径时立即拒绝继续
        elif metadata is not None and pending:
            # 终止 _resolution_chain 此条失败路径，将异常交给调用方决定后续处理
            raise CleanupError(f"Protected path has a non-directory ancestor: {candidate}")
        # 保存 current 的阶段状态，供 _resolution_chain 后续判断与输出复用
        current = candidate
    # 用 current、_resolve、path 守住此处前置约束，不满足合法路径时立即拒绝继续
    if current != _resolve(path):
        # 终止 _resolution_chain 此条失败路径，将异常交给调用方决定后续处理
        raise CleanupError(f"Protected path changed while resolving: {path}")
    # 将 current、links、directories 交还调用方，作为 _resolution_chain 的处理结果
    return current, links, directories


# 定义函数 _metadata，接收 path, identity_only
def _metadata(path: Path, *, identity_only: bool = False) -> dict[str, Any] | None:
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 path.lstat 取得 info，供 _metadata 后续步骤使用
        info = path.lstat()
    # 捕获此处列出的异常，按该分支的规则处理失败
    except FileNotFoundError:
        # 将 此分支约定的值 交还调用方，作为 _metadata 的处理结果
        return None
    # 经 _stat_metadata 取得 result，供 _metadata 后续步骤使用
    result = _stat_metadata(info, identity_only=identity_only)
    # 依据 stat.S_ISLNK、info.st_mode 区分处理路径，保证 _metadata 只执行适用分支
    if stat.S_ISLNK(info.st_mode):
        # 经 os.readlink 取得 result['target']，供 _metadata 后续步骤使用
        result["target"] = os.readlink(path)
    # 将 result 交还调用方，作为 _metadata 的处理结果
    return result


# 定义函数 _stat_metadata，接收 info, identity_only
def _stat_metadata(info: os.stat_result, *, identity_only: bool = False) -> dict[str, Any]:
    # 为 _stat_metadata 固定 result 的成员与顺序，后续处理以此集合为边界
    result = {
        "device": info.st_dev, "inode": info.st_ino, "mode": info.st_mode,
        "uid": info.st_uid, "gid": info.st_gid,
    }
    # 依据 identity_only 区分处理路径，保证 _stat_metadata 只执行适用分支
    if not identity_only:
        # 通过 result.update 维护 _stat_metadata 的阶段集合，使后续成员处理基于最新状态
        result.update(size=info.st_size, mtime_ns=info.st_mtime_ns, ctime_ns=info.st_ctime_ns)
    # 将 result 交还调用方，作为 _stat_metadata 的处理结果
    return result


# 定义函数 _sensitive，接收 path
def _sensitive(path: Path) -> bool:
    # 经 path.name.lower 取得 name，供 _sensitive 后续步骤使用
    name = path.name.lower()
    # 将 name、_SECRET_NAMES、_SECRET_SUFFIXES、name.endswith、pat… 交还调用方，作为 _sensitive 的处理结果
    return (
        name in _SECRET_NAMES
        or path.suffix.lower() in _SECRET_SUFFIXES
        or "keyring" in name
        or name.endswith(".license.json")
        or ((name == ".env" or name.startswith(".env.")) and name != ".env.example")
    )


def _never_source_exception(path: Path) -> bool:
    """Git metadata and secret material never become disposable public source."""
    # 经 path.name.lower 取得 name，供 _never_source_exception 后续步骤使用
    name = path.name.lower()
    # 将 name、_SECRET_SUFFIXES、name.endswith、path.suffix.lower… 交还调用方，作为 _never_source_exception 的处理结果
    return (
        name == ".git" or path.suffix.lower() in _SECRET_SUFFIXES or "keyring" in name
        or name.endswith(".license.json") or name in {"id_rsa", "id_ed25519", "id_ecdsa", "id_dsa"}
        or ((name == ".env" or name.startswith(".env.")) and name != ".env.example")
    )


# 定义函数 _below，接收 path, parents
def _below(path: Path, parents: set[Path]) -> bool:
    # 将 any、parent、parents、path、path.parents 交还调用方，作为 _below 的处理结果
    return any(path == parent or parent in path.parents for parent in parents)


# 定义函数 _root_scope，接收 path
def _root_scope(path: Path) -> None:
    # 按此处筛选与映射规则准备 shared，限定后续处理的数据范围
    shared = {Path(item) for item in _SHARED_ROOTS}
    # 通过 shared.update 维护 _root_scope 的阶段集合，使后续成员处理基于最新状态
    shared.update(Path(user.pw_dir) for user in pwd.getpwall() if user.pw_dir.startswith("/"))
    # Root-level OS trees and user homes cannot become an application cleanup boundary.
    if path in shared or len(path.parts) < 3:
        # 终止 _root_scope 此条失败路径，将异常交给调用方决定后续处理
        raise CleanupError(f"Refusing shared/system cleanup root: {path}")
    # 用 _below、path、_SYSTEM_TREES 守住此处前置约束，不满足合法路径时立即拒绝继续
    if _below(path, _SYSTEM_TREES):
        # 终止 _root_scope 此条失败路径，将异常交给调用方决定后续处理
        raise CleanupError(f"Refusing system/service filesystem cleanup root: {path}")
    # 用 _below、path、Path 守住此处前置约束，不满足合法路径时立即拒绝继续
    if _below(path, {Path("/var/log/journal"), Path("/run/log/journal")}):
        # 终止 _root_scope 此条失败路径，将异常交给调用方决定后续处理
        raise CleanupError(f"Refusing shared system journal cleanup: {path}")


# 定义函数 _guards，接收 paths
def _guards(paths: set[Path]) -> dict[str, dict[str, Any]]:
    # 为 _guards 固定 guards 的成员与顺序，后续处理以此集合为边界
    guards = {}
    # 逐轮处理 paths，使 _guards 按声明的范围推进
    for path in paths:
        # 逐轮处理 path、path.parents，使 _guards 按声明的范围推进
        for item in (path, *path.parents):
            # 经 _metadata 取得 metadata，供 _guards 后续步骤使用
            metadata = _metadata(item, identity_only=True)
            # 依据 metadata 区分处理路径，保证 _guards 只执行适用分支
            if metadata is not None:
                # 保存 guards[str(item)] 的阶段状态，供 _guards 后续判断与输出复用
                guards[str(item)] = metadata
    # 将 dict、sorted、guards.items 交还调用方，作为 _guards 的处理结果
    return dict(sorted(guards.items()))


# 定义函数 _inventory，接收 scan_roots, protected, retained
def _inventory(
    scan_roots: list[Path], protected: set[Path], retained: set[Path],
) -> tuple[dict[str, dict[str, Any]], list[str], dict[str, dict[str, Any]]]:
    # 为 _inventory 固定 entries 的成员与顺序，后续处理以此集合为边界
    entries: dict[str, dict[str, Any]] = {}
    # 为 _inventory 固定 operations 的成员与顺序，后续处理以此集合为边界
    operations: list[str] = []
    # 为 _inventory 固定 directories 的成员与顺序，后续处理以此集合为边界
    directories: dict[str, dict[str, Any]] = {}

    # 定义函数 visit，接收 path, device, covered
    def visit(path: Path, device: int, covered: bool = False) -> None:
        # 根据 _below、path、protected 识别可提前完成的路径，避免继续执行后续步骤
        if _below(path, protected):
            # 在 visit 此路径结束处理，避免落入后续不适用的操作
            return
        # 经 _metadata 取得 metadata，供 visit 后续步骤使用
        metadata = _metadata(path)
        # 用 metadata 守住此处前置约束，不满足合法路径时立即拒绝继续
        if metadata is None:
            # 终止 visit 此条失败路径，将异常交给调用方决定后续处理
            raise CleanupError(f"Cleanup entry disappeared: {path}")
        # 保存 mode 的阶段状态，供 visit 后续判断与输出复用
        mode = metadata["mode"]
        # 用 stat.S_ISDIR、mode、stat.S_ISREG、stat.S_ISLNK 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not (stat.S_ISDIR(mode) or stat.S_ISREG(mode) or stat.S_ISLNK(mode)):
            # 终止 visit 此条失败路径，将异常交给调用方决定后续处理
            raise CleanupError(f"Unsupported cleanup entry type: {path}")
        # 用 device、metadata、path、scan_roots、path.is_mount 守住此处前置约束，不满足合法路径时立即拒绝继续
        if metadata["device"] != device or (path not in scan_roots and path.is_mount()):
            # 终止 visit 此条失败路径，将异常交给调用方决定后续处理
            raise CleanupError(f"Cleanup crosses a mounted filesystem: {path}")
        # 保存 keep 的阶段状态，供 visit 后续判断与输出复用
        keep = path in retained or any(path in item.parents for item in protected | retained)
        # 依据 keep 区分处理路径，保证 visit 只执行适用分支
        if keep:
            # 用 stat.S_ISDIR、mode 守住此处前置约束，不满足合法路径时立即拒绝继续
            if not stat.S_ISDIR(mode):
                # 终止 visit 此条失败路径，将异常交给调用方决定后续处理
                raise CleanupError(f"Protected path has a non-directory ancestor: {path}")
            # 经 _stat_metadata 取得 directories[str(path)]，供 visit 后续步骤使用
            directories[str(path)] = _stat_metadata(path.stat(), identity_only=True)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 保存 entries[str(path)] 的阶段状态，供 visit 后续判断与输出复用
            entries[str(path)] = metadata
            # 依据 covered 区分处理路径，保证 visit 只执行适用分支
            if not covered:
                # 通过 operations.append 维护 visit 的阶段集合，使后续成员处理基于最新状态
                operations.append(str(path))
        # 依据 stat.S_ISDIR、mode 区分处理路径，保证 visit 只执行适用分支
        if stat.S_ISDIR(mode):
            # 逐轮处理 sorted、path.iterdir，使 visit 按声明的范围推进
            for child in sorted(path.iterdir()):
                # 调用 visit 完成 visit 此阶段的边界操作
                visit(child, device, covered or not keep)

    # 逐轮处理 scan_roots，使 _inventory 按声明的范围推进
    for root in scan_roots:
        # 调用 visit 完成 _inventory 此阶段的边界操作
        visit(root, root.stat().st_dev)
    # 将 entries、operations、directories 交还调用方，作为 _inventory 的处理结果
    return entries, operations, directories


def plan_cleanup(
    roots: list[Path], protected: list[Path], source_files: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Record a reviewable no-backup plan; existing root directories are retained."""
    # 经 sorted 取得 requested，供 plan_cleanup 后续步骤使用
    requested = sorted({_absolute(path) for path in roots})
    # 为 plan_cleanup 固定 records 的成员与顺序，后续处理以此集合为边界
    records: list[dict[str, Any]] = []
    # 逐轮处理 requested，使 plan_cleanup 按声明的范围推进
    for path in requested:
        # 经 _resolve 取得 resolved，供 plan_cleanup 后续步骤使用
        resolved = _resolve(path)
        # 调用 _root_scope 完成 plan_cleanup 此阶段的边界操作
        _root_scope(path)
        # 调用 _root_scope 完成 plan_cleanup 此阶段的边界操作
        _root_scope(resolved)
        # 经 _metadata 取得 metadata，供 plan_cleanup 后续步骤使用
        metadata = _metadata(path)
        # 保存 exists 的阶段状态，供 plan_cleanup 后续判断与输出复用
        exists = metadata is not None
        # 用 exists、resolved.is_dir 守住此处前置约束，不满足合法路径时立即拒绝继续
        if exists and not resolved.is_dir():
            # 终止 plan_cleanup 此条失败路径，将异常交给调用方决定后续处理
            raise CleanupError(f"Cleanup root must resolve to a directory: {path}")
        # 通过 records.append 维护 plan_cleanup 的阶段集合，使后续成员处理基于最新状态
        records.append({"path": str(path), "resolved": str(resolved), "exists": exists})
    # 逐轮处理 enumerate、records，使 plan_cleanup 按声明的范围推进
    for index, left in enumerate(records):
        # 逐轮处理 records、index，使 plan_cleanup 按声明的范围推进
        for right in records[index + 1 :]:
            # 为 plan_cleanup 固定 (a, b) 的成员与顺序，后续处理以此集合为边界
            a, b = Path(left["path"]), Path(right["path"])
            # 为 plan_cleanup 固定 (x, y) 的成员与顺序，后续处理以此集合为边界
            x, y = Path(left["resolved"]), Path(right["resolved"])
            # 用 x、y、y.parents、x.parents、a 守住此处前置约束，不满足合法路径时立即拒绝继续
            if (x == y or x in y.parents or y in x.parents) and not (a in b.parents or b in a.parents):
                # 终止 plan_cleanup 此条失败路径，将异常交给调用方决定后续处理
                raise CleanupError(f"Ambiguous cleanup root aliases: {a}, {b}")
    # 按此处筛选与映射规则准备 retained，限定后续处理的数据范围
    retained = {Path(row["resolved"]) for row in records if row["exists"]}
    # 经 sorted 取得 scan_roots，供 plan_cleanup 后续步骤使用
    scan_roots = sorted(path for path in retained if not any(parent in retained for parent in path.parents))
    # 按此处筛选与映射规则准备 protections，限定后续处理的数据范围
    protections = {_absolute(path) for path in protected}
    # 为 plan_cleanup 固定 sources 的成员与顺序，后续处理以此集合为边界
    sources: dict[Path, str] = {}
    # 逐轮处理 BoolOp.items、source_files，使 plan_cleanup 按声明的范围推进
    for name, expected in (source_files or {}).items():
        # 经 _absolute 取得 path，供 plan_cleanup 后续步骤使用
        path = _absolute(name)
        # 用 any、isinstance、expected、str、len 守住此处前置约束，不满足合法路径时立即拒绝继续
        if (
            not isinstance(expected, str) or len(expected) != 64
            or any(char not in "0123456789abcdef" for char in expected)
            or not _below(path, set(scan_roots))
        ):
            # 终止 plan_cleanup 此条失败路径，将异常交给调用方决定后续处理
            raise CleanupError(f"Invalid reviewed public source selector: {path}")
        # Hard secret names and explicit protections win without reading their content.
        if any(_never_source_exception(item) for item in (path, *path.parents)) or _below(path, protections):
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 保存 sources[path] 的阶段状态，供 plan_cleanup 后续判断与输出复用
        sources[path] = expected
    # 按此处筛选与映射规则准备 source_ancestors，限定后续处理的数据范围
    source_ancestors = {parent for path in sources for parent in path.parents}
    # 经 set 取得 source_containers，供 plan_cleanup 后续步骤使用
    source_containers: set[Path] = set()
    # Explicit root aliases survive even when another root includes the link itself.
    root_links = {Path(row["path"]) for row in records if Path(row["path"]).is_symlink()}

    # 定义函数 discover，接收 path, device, private_container
    def discover(path: Path, device: int, private_container: bool = False) -> None:
        # 保存 has_sources 的阶段状态，供 discover 后续判断与输出复用
        has_sources = path in sources or path in source_ancestors
        # 依据 private_container、_sensitive、path 区分处理路径，保证 discover 只执行适用分支
        if _sensitive(path) or private_container:
            # 依据 has_sources、_never_source_exception、path 区分处理路径，保证 discover 只执行适用分支
            if not has_sources or _never_source_exception(path):
                # 通过 protections.add 维护 discover 的阶段集合，使后续成员处理基于最新状态
                protections.add(path)
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 保存 private_container 的阶段状态，供 discover 后续判断与输出复用
                private_container = True
        # 根据 _below、path、protections、path.is_symlink 识别可提前完成的路径，避免继续执行后续步骤
        if _below(path, protections) or path.is_symlink():
            # 在 discover 此路径结束处理，避免落入后续不适用的操作
            return
        # 依据 path.is_dir 区分处理路径，保证 discover 只执行适用分支
        if path.is_dir():
            # 依据 private_container、has_sources 区分处理路径，保证 discover 只执行适用分支
            if private_container and has_sources:
                # 通过 source_containers.add 维护 discover 的阶段集合，使后续成员处理基于最新状态
                source_containers.add(path)
            # 用 path.stat(…).st_dev、device、scan_roots、path.is_mount、path.stat 守住此处前置约束，不满足合法路径时立即拒绝继续
            if path.stat().st_dev != device or (path not in scan_roots and path.is_mount()):
                # 终止 discover 此条失败路径，将异常交给调用方决定后续处理
                raise CleanupError(f"Cleanup crosses a mounted filesystem: {path}")
            # 逐轮处理 sorted、path.iterdir，使 discover 按声明的范围推进
            for child in sorted(path.iterdir()):
                # 调用 discover 完成 discover 此阶段的边界操作
                discover(child, device, private_container)

    # 逐轮处理 scan_roots，使 plan_cleanup 按声明的范围推进
    for root in scan_roots:
        # 调用 discover 完成 plan_cleanup 此阶段的边界操作
        discover(root, root.stat().st_dev)
    # A preserved directory can itself hold references into a removable tree.
    # Walk metadata only and close protection transitively over those references.
    protected_links: set[Path] = set()
    # 经 set 取得 resolution_directories，供 plan_cleanup 后续步骤使用
    resolution_directories: set[Path] = set(source_containers)
    # 经 set 取得 visited_directories，供 plan_cleanup 后续步骤使用
    visited_directories: set[Path] = set()
    # 为 plan_cleanup 固定 resolved_protections 的成员与顺序，后续处理以此集合为边界
    resolved_protections: dict[Path, Path] = {}
    # 经 list 取得 pending_protections，供 plan_cleanup 后续步骤使用
    pending_protections = list(protections)

    # 定义函数 referenced_links，接收 directory
    def referenced_links(directory: Path) -> None:
        # 根据 directory、visited_directories 识别可提前完成的路径，避免继续执行后续步骤
        if directory in visited_directories:
            # 在 referenced_links 此路径结束处理，避免落入后续不适用的操作
            return
        # 通过 visited_directories.add 维护 referenced_links 的阶段集合，使后续成员处理基于最新状态
        visited_directories.add(directory)
        # 逐轮处理 sorted、directory.iterdir，使 referenced_links 按声明的范围推进
        for child in sorted(directory.iterdir()):
            # 经 _metadata 取得 metadata，供 referenced_links 后续步骤使用
            metadata = _metadata(child, identity_only=True)
            # 用 metadata 守住此处前置约束，不满足合法路径时立即拒绝继续
            if metadata is None:
                # 终止 referenced_links 此条失败路径，将异常交给调用方决定后续处理
                raise CleanupError(f"Protected entry disappeared: {child}")
            # 依据 stat.S_ISLNK、metadata 区分处理路径，保证 referenced_links 只执行适用分支
            if stat.S_ISLNK(metadata["mode"]):
                # 通过 pending_protections.append 维护 referenced_links 的阶段集合，使后续成员处理基于最新状态
                pending_protections.append(child)
            # 依据 stat.S_ISDIR、metadata 区分处理路径，保证 referenced_links 只执行适用分支
            elif stat.S_ISDIR(metadata["mode"]):
                # 调用 referenced_links 完成 referenced_links 此阶段的边界操作
                referenced_links(child)

    # 逐轮处理 pending_protections，使 plan_cleanup 按声明的范围推进
    while pending_protections:
        # 经 pending_protections.pop 取得 path，供 plan_cleanup 后续步骤使用
        path = pending_protections.pop()
        # 依据 path、resolved_protections 区分处理路径，保证 plan_cleanup 只执行适用分支
        if path in resolved_protections:
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 经 _resolution_chain 取得 (resolved, links, traversed)，供 plan_cleanup 后续步骤使用
        resolved, links, traversed = _resolution_chain(path)
        # 保存 resolved_protections[path] 的阶段状态，供 plan_cleanup 后续判断与输出复用
        resolved_protections[path] = resolved
        # 通过 protected_links.update 维护 plan_cleanup 的阶段集合，使后续成员处理基于最新状态
        protected_links.update(links)
        # 通过 resolution_directories.update 维护 plan_cleanup 的阶段集合，使后续成员处理基于最新状态
        resolution_directories.update(traversed)
        # 依据 resolved.is_dir 区分处理路径，保证 plan_cleanup 只执行适用分支
        if resolved.is_dir():
            # 调用 referenced_links 完成 plan_cleanup 此阶段的边界操作
            referenced_links(resolved)
    # 逐轮处理 requested，使 plan_cleanup 按声明的范围推进
    for path in requested:
        # 经 _resolution_chain 取得 (_, links, traversed)，供 plan_cleanup 后续步骤使用
        _, links, traversed = _resolution_chain(path)
        # 通过 root_links.update 维护 plan_cleanup 的阶段集合，使后续成员处理基于最新状态
        root_links.update(links)
        # 通过 resolution_directories.update 维护 plan_cleanup 的阶段集合，使后续成员处理基于最新状态
        resolution_directories.update(traversed)
    # 按此处筛选与映射规则准备 protection_records，限定后续处理的数据范围
    protection_records = [
        {"path": str(path), "resolved": str(resolved)}
        for path, resolved in sorted(resolved_protections.items())
    ]
    # 保存 protected_paths 的阶段状态，供 plan_cleanup 后续判断与输出复用
    protected_paths = set(resolved_protections) | set(resolved_protections.values()) | root_links | protected_links
    # Do not implicitly protect a root alias's whole target: that target was explicitly selected for cleanup.
    entries, operations, directories = _inventory(scan_roots, protected_paths, retained | resolution_directories)
    # Reference protection is transitive and stronger than the caller's public-source selector.
    effective_sources = {str(path): expected for path, expected in sources.items() if str(path) in entries}
    # 调用 _verify_source_files 完成 plan_cleanup 此阶段的边界操作
    _verify_source_files(effective_sources, entries)
    # 经 _guards 取得 guards，供 plan_cleanup 后续步骤使用
    guards = _guards(set(requested) | retained | protected_paths | resolution_directories)
    # 将 records、protection_records、effective_sources、guards、d… 交还调用方，作为 plan_cleanup 的处理结果
    return {
        "format_version": 1, "roots": records, "scan_roots": [str(path) for path in scan_roots],
        "protected": protection_records, "root_links": [str(path) for path in sorted(root_links)],
        "protected_links": [str(path) for path in sorted(protected_links)],
        "resolution_directories": [str(path) for path in sorted(resolution_directories)],
        "source_files": effective_sources,
        "guards": guards, "retained_directories": directories, "entries": entries, "remove": operations,
    }


# 定义函数 _verify_guards，接收 plan
def _verify_guards(plan: dict[str, Any]) -> None:
    # 逐轮处理 plan[索引].items、plan，使 _verify_guards 按声明的范围推进
    for path, expected in plan["guards"].items():
        # 用 expected、_metadata、Path、path 守住此处前置约束，不满足合法路径时立即拒绝继续
        if _metadata(Path(path), identity_only=True) != expected:
            # 终止 _verify_guards 此条失败路径，将异常交给调用方决定后续处理
            raise CleanupError(f"Cleanup path identity changed: {path}")
    # 逐轮处理 plan，使 _verify_guards 按声明的范围推进
    for row in [*plan["roots"], *plan["protected"]]:
        # 用 str、row、_resolve、Path 守住此处前置约束，不满足合法路径时立即拒绝继续
        if str(_resolve(Path(row["path"]))) != row["resolved"]:
            # 终止 _verify_guards 此条失败路径，将异常交给调用方决定后续处理
            raise CleanupError(f"Cleanup path resolution changed: {row['path']}")
    # 逐轮处理 plan，使 _verify_guards 按声明的范围推进
    for row in plan["roots"]:
        # 用 row、_metadata、Path 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not row["exists"] and _metadata(Path(row["path"])) is not None:
            # 终止 _verify_guards 此条失败路径，将异常交给调用方决定后续处理
            raise CleanupError(f"Previously absent cleanup root now exists: {row['path']}")


def _verify_protected_references(plan: dict[str, Any]) -> None:
    """New journal files are allowed, but new secret references need a new plan."""
    # 经 set 取得 known_links，供 _verify_protected_references 后续步骤使用
    known_links = set(plan["protected_links"])
    # 经 set 取得 visited，供 _verify_protected_references 后续步骤使用
    visited: set[Path] = set()

    # 定义函数 visit，接收 directory
    def visit(directory: Path) -> None:
        # 根据 directory、visited 识别可提前完成的路径，避免继续执行后续步骤
        if directory in visited:
            # 在 visit 此路径结束处理，避免落入后续不适用的操作
            return
        # 通过 visited.add 维护 visit 的阶段集合，使后续成员处理基于最新状态
        visited.add(directory)
        # 逐轮处理 directory.iterdir，使 visit 按声明的范围推进
        for child in directory.iterdir():
            # 经 _metadata 取得 metadata，供 visit 后续步骤使用
            metadata = _metadata(child, identity_only=True)
            # 用 metadata 守住此处前置约束，不满足合法路径时立即拒绝继续
            if metadata is None:
                # 终止 visit 此条失败路径，将异常交给调用方决定后续处理
                raise CleanupError(f"Protected entry disappeared: {child}")
            # 依据 stat.S_ISLNK、metadata 区分处理路径，保证 visit 只执行适用分支
            if stat.S_ISLNK(metadata["mode"]):
                # 用 known_links、str、child 守住此处前置约束，不满足合法路径时立即拒绝继续
                if str(child) not in known_links:
                    # 终止 visit 此条失败路径，将异常交给调用方决定后续处理
                    raise CleanupError(f"Protected directory gained a symlink: {child}")
            # 依据 stat.S_ISDIR、metadata 区分处理路径，保证 visit 只执行适用分支
            elif stat.S_ISDIR(metadata["mode"]):
                # 调用 visit 完成 visit 此阶段的边界操作
                visit(child)

    # 逐轮处理 plan，使 _verify_protected_references 按声明的范围推进
    for row in plan["protected"]:
        # 经 Path 取得 resolved，供 _verify_protected_references 后续步骤使用
        resolved = Path(row["resolved"])
        # 依据 resolved.is_dir 区分处理路径，保证 _verify_protected_references 只执行适用分支
        if resolved.is_dir():
            # 调用 visit 完成 _verify_protected_references 此阶段的边界操作
            visit(resolved)


def _open_directory(path: Path) -> int:
    """Open every component without following symlinks, retaining the final directory FD."""
    # 经 os.open 取得 descriptor，供 _open_directory 后续步骤使用
    descriptor = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 逐轮处理 path.parts，使 _open_directory 按声明的范围推进
        for part in path.parts[1:]:
            # 经 os.open 取得 child，供 _open_directory 后续步骤使用
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=descriptor)
            # 完成 os.close 的资源收尾，避免 _open_directory 结束后继续占用该资源
            os.close(descriptor)
            # 保存 descriptor 的阶段状态，供 _open_directory 后续判断与输出复用
            descriptor = child
        # 将 descriptor 交还调用方，作为 _open_directory 的处理结果
        return descriptor
    # 捕获此处列出的异常，按该分支的规则处理失败
    except BaseException:
        # 完成 os.close 的资源收尾，避免 _open_directory 结束后继续占用该资源
        os.close(descriptor)
        # 终止 _open_directory 此条失败路径，将异常交给调用方决定后续处理
        raise


def _verify_source_files(sources: dict[str, str], entries: dict[str, dict[str, Any]]) -> None:
    """Read only explicitly reviewed public files, never follow a link to secret bytes."""
    # 逐轮处理 sources.items，使 _verify_source_files 按声明的范围推进
    for name, expected_hash in sources.items():
        # 经 Path 取得 path，供 _verify_source_files 后续步骤使用
        path = Path(name)
        # 保存 expected 的阶段状态，供 _verify_source_files 后续判断与输出复用
        expected = entries[name]
        # 用 stat.S_ISREG、expected 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not stat.S_ISREG(expected["mode"]):
            # 终止 _verify_source_files 此条失败路径，将异常交给调用方决定后续处理
            raise CleanupError(f"Reviewed public source is not a regular file: {path}")
        # 经 _open_directory 取得 parent，供 _verify_source_files 后续步骤使用
        parent = _open_directory(path.parent)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 经 os.open 取得 descriptor，供 _verify_source_files 后续步骤使用
            descriptor = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=parent)
            # 把资源使用限定在 os.fdopen(descriptor, 'rb') 内，退出时交还上下文管理器收尾
            with os.fdopen(descriptor, "rb") as source:
                # 用 expected、_stat_metadata、os.fstat、source.fileno 守住此处前置约束，不满足合法路径时立即拒绝继续
                if _stat_metadata(os.fstat(source.fileno())) != expected:
                    # 终止 _verify_source_files 此条失败路径，将异常交给调用方决定后续处理
                    raise CleanupError(f"Reviewed public source identity changed: {path}")
                # 经 hashlib.file_digest(…).hexdigest 取得 checksum，供 _verify_source_files 后续步骤使用
                checksum = hashlib.file_digest(source, "sha256").hexdigest()
                # 用 checksum、expected_hash、expected、_stat_metadata、os.fstat 守住此处前置约束，不满足合法路径时立即拒绝继续
                if checksum != expected_hash or _stat_metadata(os.fstat(source.fileno())) != expected:
                    # 终止 _verify_source_files 此条失败路径，将异常交给调用方决定后续处理
                    raise CleanupError(f"Reviewed public source content changed: {path}")
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 os.close 的资源收尾，避免 _verify_source_files 结束后继续占用该资源
            os.close(parent)


def refresh_cleanup(plan: dict[str, Any]) -> dict[str, Any]:
    """After writers stop, refresh deletable contents without changing reviewed boundaries.

    Every existing root, protected reference and resolution component keeps its
    identity. Ordinary logs/artifacts may have changed or appeared during review;
    newly discovered secret names add protection, never remove old protection.
    """
    # 用 plan.get 守住此处前置约束，不满足合法路径时立即拒绝继续
    if plan.get("format_version") != 1:
        # 终止 refresh_cleanup 此条失败路径，将异常交给调用方决定后续处理
        raise CleanupError("Unsupported cleanup plan")
    # 调用 _verify_guards 完成 refresh_cleanup 此阶段的边界操作
    _verify_guards(plan)
    # 调用 _verify_source_files 完成 refresh_cleanup 此阶段的边界操作
    _verify_source_files(plan["source_files"], plan["entries"])
    # 经 plan_cleanup 取得 refreshed，供 refresh_cleanup 后续步骤使用
    refreshed = plan_cleanup(
        [Path(row["path"]) for row in plan["roots"]],
        [Path(row[key]) for row in plan["protected"] for key in ("path", "resolved")],
        source_files=plan["source_files"],
    )
    # 调用 _verify_guards 完成 refresh_cleanup 此阶段的边界操作
    _verify_guards(plan)
    # 用 refreshed、plan 守住此处前置约束，不满足合法路径时立即拒绝继续
    if refreshed["roots"] != plan["roots"] or refreshed["scan_roots"] != plan["scan_roots"]:
        # 终止 refresh_cleanup 此条失败路径，将异常交给调用方决定后续处理
        raise CleanupError("Cleanup boundaries changed during refresh")
    # 将 refreshed 交还调用方，作为 refresh_cleanup 的处理结果
    return refreshed


def execute_cleanup(plan: dict[str, Any]) -> None:
    """Recheck the entire plan before deleting; never chase links or erase unplanned entries."""
    # 用 plan.get 守住此处前置约束，不满足合法路径时立即拒绝继续
    if plan.get("format_version") != 1:
        # 终止 execute_cleanup 此条失败路径，将异常交给调用方决定后续处理
        raise CleanupError("Unsupported cleanup plan")
    # 逐轮处理 plan，使 execute_cleanup 按声明的范围推进
    for row in plan["roots"]:
        # 调用 _root_scope 完成 execute_cleanup 此阶段的边界操作
        _root_scope(_absolute(row["path"]))
        # 调用 _root_scope 完成 execute_cleanup 此阶段的边界操作
        _root_scope(_absolute(row["resolved"]))
    # 调用 _verify_guards 完成 execute_cleanup 此阶段的边界操作
    _verify_guards(plan)
    # 调用 _verify_protected_references 完成 execute_cleanup 此阶段的边界操作
    _verify_protected_references(plan)
    # 调用 _verify_source_files 完成 execute_cleanup 此阶段的边界操作
    _verify_source_files(plan["source_files"], plan["entries"])
    # 按此处筛选与映射规则准备 retained，限定后续处理的数据范围
    retained = {Path(row["resolved"]) for row in plan["roots"] if row["exists"]}
    # 经 sorted 取得 expected_roots，供 execute_cleanup 后续步骤使用
    expected_roots = sorted(path for path in retained if not any(parent in retained for parent in path.parents))
    # 用 plan、str、path、expected_roots 守住此处前置约束，不满足合法路径时立即拒绝继续
    if plan["scan_roots"] != [str(path) for path in expected_roots]:
        # 终止 execute_cleanup 此条失败路径，将异常交给调用方决定后续处理
        raise CleanupError("Cleanup scan roots differ from explicit roots")
    # 用 any、name、_sensitive、plan、Path 守住此处前置约束，不满足合法路径时立即拒绝继续
    if any(_sensitive(Path(name)) and name not in plan["source_files"] for name in plan["entries"]):
        # 终止 execute_cleanup 此条失败路径，将异常交给调用方决定后续处理
        raise CleanupError("Cleanup plan includes protected secret/Git names")
    # 按此处筛选与映射规则准备 protected，限定后续处理的数据范围
    protected = {Path(row[key]) for row in plan["protected"] for key in ("path", "resolved")}
    # 通过 protected.update 维护 execute_cleanup 的阶段集合，使后续成员处理基于最新状态
    protected.update(Path(path) for path in plan["root_links"])
    # 通过 protected.update 维护 execute_cleanup 的阶段集合，使后续成员处理基于最新状态
    protected.update(Path(path) for path in plan["protected_links"])
    # 通过 retained.update 维护 execute_cleanup 的阶段集合，使后续成员处理基于最新状态
    retained.update(Path(path) for path in plan["resolution_directories"])
    # 经 _inventory 取得 current，供 execute_cleanup 后续步骤使用
    current = _inventory([Path(path) for path in plan["scan_roots"]], protected, retained)
    # 保存 (entries, operations, directories) 的阶段状态，供 execute_cleanup 后续判断与输出复用
    entries, operations, directories = current
    # 用 entries、operations、any、plan、expected 守住此处前置约束，不满足合法路径时立即拒绝继续
    if (
        entries != plan["entries"]
        or operations != plan["remove"]
        or any(directories.get(path) != expected for path, expected in plan["retained_directories"].items())
        or any(
            path not in plan["retained_directories"] and not any(Path(path) in item.parents for item in protected)
            for path in directories
        )
    ):
        # 终止 execute_cleanup 此条失败路径，将异常交给调用方决定后续处理
        raise CleanupError("Cleanup tree changed since planning")
    # 为 execute_cleanup 固定 children 的成员与顺序，后续处理以此集合为边界
    children: dict[str, list[Path]] = {}
    # 逐轮处理 plan，使 execute_cleanup 按声明的范围推进
    for name in plan["entries"]:
        # 经 Path 取得 path，供 execute_cleanup 后续步骤使用
        path = Path(name)
        # 通过 children.setdefault(…).append 维护 execute_cleanup 的阶段集合，使后续成员处理基于最新状态
        children.setdefault(str(path.parent), []).append(path)

    # 定义函数 remove，接收 path, parent_fd
    def remove(path: Path, parent_fd: int) -> None:
        # 保存 expected 的阶段状态，供 remove 后续判断与输出复用
        expected = plan["entries"][str(path)]
        # 经 os.stat 取得 info，供 remove 后续步骤使用
        info = os.stat(path.name, dir_fd=parent_fd, follow_symlinks=False)
        # 用 _stat_metadata、info、key、value、expected.items 守住此处前置约束，不满足合法路径时立即拒绝继续
        if _stat_metadata(info) != {key: value for key, value in expected.items() if key != "target"}:
            # 终止 remove 此条失败路径，将异常交给调用方决定后续处理
            raise CleanupError(f"Cleanup entry changed: {path}")
        # 依据 stat.S_ISDIR、info.st_mode 区分处理路径，保证 remove 只执行适用分支
        if stat.S_ISDIR(info.st_mode):
            # 经 os.open 取得 descriptor，供 remove 后续步骤使用
            descriptor = os.open(path.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 用 _stat_metadata、info、os.fstat、descriptor 守住此处前置约束，不满足合法路径时立即拒绝继续
                if _stat_metadata(os.fstat(descriptor)) != _stat_metadata(info):
                    # 终止 remove 此条失败路径，将异常交给调用方决定后续处理
                    raise CleanupError(f"Cleanup directory changed: {path}")
                # 经 children.get 取得 expected_children，供 remove 后续步骤使用
                expected_children = children.get(str(path), [])
                # 用 set、child.name、os.listdir、descriptor、expected_children 守住此处前置约束，不满足合法路径时立即拒绝继续
                if set(os.listdir(descriptor)) != {child.name for child in expected_children}:
                    # 终止 remove 此条失败路径，将异常交给调用方决定后续处理
                    raise CleanupError(f"Cleanup directory contents changed: {path}")
                # 逐轮处理 sorted、expected_children，使 remove 按声明的范围推进
                for child in sorted(expected_children):
                    # 调用 remove 完成 remove 此阶段的边界操作
                    remove(child, descriptor)
                # 用 _stat_metadata、info、os.stat、path.name、parent_fd 守住此处前置约束，不满足合法路径时立即拒绝继续
                if _stat_metadata(os.stat(path.name, dir_fd=parent_fd, follow_symlinks=False), identity_only=True) != (
                    _stat_metadata(info, identity_only=True)
                ):
                    # 终止 remove 此条失败路径，将异常交给调用方决定后续处理
                    raise CleanupError(f"Cleanup directory identity changed: {path}")
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 完成 os.close 的资源收尾，避免 remove 结束后继续占用该资源
                os.close(descriptor)
            # 调用 os.rmdir 完成 remove 此阶段的边界操作
            os.rmdir(path.name, dir_fd=parent_fd)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 调用 os.unlink 完成 remove 此阶段的边界操作
            os.unlink(path.name, dir_fd=parent_fd)

    # 逐轮处理 plan，使 execute_cleanup 按声明的范围推进
    for name in plan["remove"]:
        # 调用 _verify_guards 完成 execute_cleanup 此阶段的边界操作
        _verify_guards(plan)
        # 经 Path 取得 path，供 execute_cleanup 后续步骤使用
        path = Path(name)
        # 经 _open_directory 取得 descriptor，供 execute_cleanup 后续步骤使用
        descriptor = _open_directory(path.parent)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 调用 remove 完成 execute_cleanup 此阶段的边界操作
            remove(path, descriptor)
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 os.close 的资源收尾，避免 execute_cleanup 结束后继续占用该资源
            os.close(descriptor)
