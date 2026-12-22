"""Check release declarations and plan versioned SQL without touching a database."""

# The planner uses only committed metadata; execution must separately verify the actual database.
from __future__ import annotations

# 装配 argparse 依赖，使 check_release_version 使用标准接口完成其职责
import argparse

# 装配 ast 依赖，使 check_release_version 使用标准接口完成其职责
import ast

# 装配 hashlib 依赖，使 check_release_version 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 check_release_version 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 check_release_version 使用标准接口完成其职责
from pathlib import Path

# 装配 re 依赖，使 check_release_version 使用标准接口完成其职责
import re

# 装配 subprocess 依赖，使 check_release_version 使用标准接口完成其职责
import subprocess

# 装配 tomllib 依赖，使 check_release_version 使用标准接口完成其职责
import tomllib


# Resolve relative to the tool so a deployment wrapper need not share its working directory.
ROOT = Path(__file__).resolve().parents[1]


def version(value: str) -> tuple[int, int, int]:
    """Parse release versions numerically, rejecting ambiguous or prerelease labels."""
    # Optional display prefixes never affect ordering; 1.12.10 must sort after 1.12.9.
    if not re.fullmatch(r"[vV]?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", value):
        # 终止 version 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError(f"invalid release version: {value!r}")
    # 按此处筛选与映射规则准备 (major, minor, patch)，限定后续处理的数据范围
    major, minor, patch = (int(part) for part in value.lstrip("vV").split("."))
    # 将 major、minor、patch 交还调用方，作为 version 的处理结果
    return major, minor, patch


# Cache releases describe rebuildable payload contracts, never live coordination state.
CACHE_VERSION_PATH = "app/core/redis_cache_versions.py"


def cache_versions(source: str, current: tuple[int, int, int]) -> dict[str, str]:
    """Read a literal inventory without importing application code or executing declarations."""
    # Restrict the entire module, not just the matching assignment, so executable companions fail closed.
    try:
        # 保存 nodes 的阶段状态，供 cache_versions 后续判断与输出复用
        nodes = ast.parse(source).body
    # 捕获此处列出的异常，按该分支的规则处理失败
    except SyntaxError as error:
        # 终止 cache_versions 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("invalid Redis cache version declaration") from error
    # 依据 nodes、isinstance、ast.Expr、nodes[索引].value、ast.Constant 区分处理路径，保证 cache_versions 只执行适用分支
    if nodes and isinstance(nodes[0], ast.Expr) and isinstance(nodes[0].value, ast.Constant) and isinstance(nodes[0].value.value, str):
        # 保存 nodes 的阶段状态，供 cache_versions 后续判断与输出复用
        nodes = nodes[1:]
    # 用 len、nodes 守住此处前置约束，不满足合法路径时立即拒绝继续
    if len(nodes) != 1:
        # 终止 cache_versions 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("Redis cache versions require one literal declaration")
    # 保存 node 的阶段状态，供 cache_versions 后续判断与输出复用
    node = nodes[0]
    # 依据 isinstance、node、ast.Assign、len、node.targets 区分处理路径，保证 cache_versions 只执行适用分支
    if isinstance(node, ast.Assign) and len(node.targets) == 1:
        # 为 cache_versions 固定 (target, value) 的成员与顺序，后续处理以此集合为边界
        target, value = node.targets[0], node.value
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 终止 cache_versions 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("Redis cache versions require a literal assignment")
    # 用 target.id、isinstance、ast.Name、value、ast.Dict 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(target, ast.Name) or target.id != "REDIS_CACHE_VERSIONS" or not isinstance(value, ast.Dict):
        # 终止 cache_versions 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("Redis cache versions require a literal dictionary")
    # 为 cache_versions 固定 result 的成员与顺序，后续处理以此集合为边界
    result: dict[str, str] = {}
    # Inspect entries individually: literal_eval(dict) would silently discard duplicate names.
    for key, item in zip(value.keys, value.values, strict=True):
        # 用 isinstance、key、ast.Constant、key.value、str 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not isinstance(key, ast.Constant) or not isinstance(key.value, str) or not re.fullmatch(r"[a-z][a-z0-9_]*", key.value):
            # 终止 cache_versions 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("invalid Redis cache name")
        # 用 key.value、result 守住此处前置约束，不满足合法路径时立即拒绝继续
        if key.value in result:
            # 终止 cache_versions 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("duplicate Redis cache name")
        # 用 isinstance、item、ast.Constant、item.value、str 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not isinstance(item, ast.Constant) or not isinstance(item.value, str) or not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", item.value):
            # 终止 cache_versions 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("Redis cache versions must be canonical release strings")
        # 经 version 取得 parts，供 cache_versions 后续步骤使用
        parts = version(item.value)
        # 用 parts、current 守住此处前置约束，不满足合法路径时立即拒绝继续
        if parts[:2] != current[:2] or parts > current:
            # 终止 cache_versions 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("Redis cache version must belong to the current series and not exceed the release")
        # 保存 result[key.value] 的阶段状态，供 cache_versions 后续判断与输出复用
        result[key.value] = item.value
    # 将 result 交还调用方，作为 cache_versions 的处理结果
    return result


def check(root: Path = ROOT, *, base_ref: str | None = None) -> dict:
    """Verify current declarations, registered increments and optional SQL release history."""
    # pyproject is the release authority; environment-overridden display values are not database state.
    current = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    # 经 version 取得 current_parts，供 check 后续步骤使用
    current_parts = version(current)
    # 经 cache_versions 取得 caches，供 check 后续步骤使用
    caches = cache_versions((root / CACHE_VERSION_PATH).read_text(encoding="utf-8"), current_parts)
    # 恢复 frontend 的结构化输入，后续逻辑只处理解析后的数据形状
    frontend = json.loads((root / "frontend/package.json").read_text(encoding="utf-8"))
    # 恢复 lock 的结构化输入，后续逻辑只处理解析后的数据形状
    lock = json.loads((root / "frontend/package-lock.json").read_text(encoding="utf-8"))
    # 恢复 documentation 的结构化输入，后续逻辑只处理解析后的数据形状
    documentation = json.loads((root / "docs/documentation.json").read_text(encoding="utf-8"))
    # 恢复 contract 的结构化输入，后续逻辑只处理解析后的数据形状
    contract = json.loads((root / "docs/openapi/quota_eq_backend_openapi.json").read_text(encoding="utf-8"))
    # 经 ast.parse 取得 config，供 check 后续步骤使用
    config = ast.parse((root / "app/core/config.py").read_text(encoding="utf-8"))
    # 按此处筛选与映射规则准备 defaults，限定后续处理的数据范围
    defaults = [ast.literal_eval(node.value) for node in ast.walk(config)
                if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
                and node.target.id == "APP_VERSION" and node.value is not None]
    # 为 check 固定 declarations 的成员与顺序，后续处理以此集合为边界
    declarations = [frontend["version"], lock["version"], lock["packages"][""]["version"],
                    documentation["version"], contract["info"]["version"], *defaults]
    # 用 any、len、defaults、value、current 守住此处前置约束，不满足合法路径时立即拒绝继续
    if len(defaults) != 1 or any(value != current for value in declarations):
        # 终止 check 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("application, runtime, frontend, OpenAPI and documentation versions must match")
    # Every active SQL file is registered by exact name and digest; archived SQL is never globbed.
    directory = root / "migrations"
    # 恢复 manifest 的结构化输入，后续逻辑只处理解析后的数据形状
    manifest = json.loads((root / "release-migrations.json").read_text(encoding="utf-8"))
    # 用 manifest 守住此处前置约束，不满足合法路径时立即拒绝继续
    if manifest["format_version"] != 1:
        # 终止 check 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("unsupported migration manifest format")
    # 经 version 取得 minimum，供 check 后续步骤使用
    minimum = version(manifest["minimum_supported_version"])
    # 用 minimum、current_parts 守住此处前置约束，不满足合法路径时立即拒绝继续
    if minimum[:2] != current_parts[:2] or minimum > current_parts:
        # 终止 check 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("migration baseline must belong to the current release series")
    # 用 manifest、current_parts 守住此处前置约束，不满足合法路径时立即拒绝继续
    if manifest["automatic_series"] != f"{current_parts[0]}.{current_parts[1]}":
        # 终止 check 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("automatic update series differs from the application release")
    # 保存 migrations 的阶段状态，供 check 后续判断与输出复用
    migrations = manifest["migrations"]
    # 为 check 固定 (seen_versions, seen_files) 的成员与顺序，后续处理以此集合为边界
    seen_versions, seen_files = set(), set()
    # 保存 previous 的阶段状态，供 check 后续判断与输出复用
    previous = minimum
    # 逐轮处理 migrations，使 check 按声明的范围推进
    for migration in migrations:
        # 经 version 取得 target，供 check 后续步骤使用
        target = version(migration["version"])
        # 保存 filename 的阶段状态，供 check 后续判断与输出复用
        filename = migration["file"]
        # 保存 expected_name 的阶段状态，供 check 后续判断与输出复用
        expected_name = rf"v{re.escape(migration['version'])}__[a-z0-9_]+\.sql"
        # 用 re.fullmatch、expected_name、filename、target、current_parts 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not re.fullmatch(expected_name, filename) or target[:2] != current_parts[:2]:
            # 终止 check 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("migration filename or release series is invalid")
        # 用 target、seen_versions、filename、seen_files、previous 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not previous < target <= current_parts or target in seen_versions or filename in seen_files:
            # 终止 check 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("migration versions must be unique, ordered and within the supported interval")
        # 保存 path 的阶段状态，供 check 后续判断与输出复用
        path = directory / filename
        # 用 path.is_symlink、hashlib.sha256(…).hexdigest、migration、hashlib.sh… 守住此处前置约束，不满足合法路径时立即拒绝继续
        if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != migration["sha256"]:
            # 终止 check 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError(f"migration checksum mismatch: {filename}")
        # 用 bool、migration.get、type 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not migration.get("baseline") or type(migration.get("code_only_rollback")) is not bool:
            # 终止 check 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("migration baseline and rollback contract are required")
        # 依据 migration.get 区分处理路径，保证 check 只执行适用分支
        if migration.get("conditional_bridge"):
            raise ValueError("conditional migration bridges are not supported")
        seen_versions.add(target)
        # 通过 seen_files.add 维护 check 的阶段集合，使后续成员处理基于最新状态
        seen_files.add(filename)
        # 保存 previous 的阶段状态，供 check 后续判断与输出复用
        previous = target
    # 用 seen_files、path.name、directory.glob 守住此处前置约束，不满足合法路径时立即拒绝继续
    if {path.name for path in directory.glob("*.sql")} != seen_files:
        # 终止 check 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("unregistered or missing active SQL migration")
    # Fresh schema declarations cannot masquerade as executed or duplicate migrations.
    fresh_releases = manifest.get("fresh_schema_only_releases", [])
    # 经 set 取得 fresh_versions，供 check 后续步骤使用
    fresh_versions = set()
    # 逐轮处理 fresh_releases，使 check 按声明的范围推进
    for release in fresh_releases:
        # 经 version 取得 release_version，供 check 后续步骤使用
        release_version = version(release["version"])
        # 用 release_version、fresh_versions、seen_versions、minimum、current_par… 守住此处前置约束，不满足合法路径时立即拒绝继续
        if (release_version in fresh_versions or release_version in seen_versions
                or not minimum < release_version <= current_parts or not release.get("reason")):
            # 终止 check 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("invalid fresh-schema-only release declaration")
        # 通过 fresh_versions.add 维护 check 的阶段集合，使后续成员处理基于最新状态
        fresh_versions.add(release_version)
    # An explicit reviewed base lets contribution checks detect SQL changes hidden under the old version.
    if base_ref is not None:
        # 保存 repository 的阶段状态，供 check 后续判断与输出复用
        repository = root.parent
        # 经 subprocess.check_output(…).strip 取得 base，供 check 后续步骤使用
        base = subprocess.check_output(
            ["git", "rev-parse", "--verify", "--end-of-options", base_ref + "^{commit}"],
            cwd=repository, text=True,
        ).strip()
        # 经 subprocess.check_output 取得 before，供 check 后续步骤使用
        before = subprocess.check_output(
            ["git", "show", f"{base}:{root.name}/pyproject.toml"], cwd=repository, text=True,
        )
        # 经 version 取得 old_version，供 check 后续步骤使用
        old_version = version(tomllib.loads(before)["project"]["version"])
        # 经 subprocess.check_output(…).splitlines 取得 changed，供 check 后续步骤使用
        changed = subprocess.check_output(
            ["git", "diff", "--name-only", base, "--", f"{root.name}/docs/sql/full", f"{root.name}/docs/sql/seed", f"{root.name}/migrations"],
            cwd=repository, text=True,
        ).splitlines()
        # 经 subprocess.check_output(…).splitlines 取得 untracked，供 check 后续步骤使用
        untracked = subprocess.check_output(
            ["git", "ls-files", "--others", "--exclude-standard", "--", f"{root.name}/docs/sql/full", f"{root.name}/docs/sql/seed", f"{root.name}/migrations"],
            cwd=repository, text=True,
        ).splitlines()
        cache_path = f"{root.name}/{CACHE_VERSION_PATH}"
        try:
            old_source = subprocess.check_output(
                ["git", "show", f"{base}:{cache_path}"], cwd=repository, text=True,
            )
        except subprocess.CalledProcessError as exc:
            raise ValueError("reviewed base requires a Redis cache inventory") from exc
        old_caches = cache_versions(old_source, old_version)
        # 逐轮处理 caches.items，使 check 按声明的范围推进
        for name, cache_release in caches.items():
            previous_release = old_caches.get(name)
            # 依据 previous_release、cache_release 区分处理路径，保证 check 只执行适用分支
            if previous_release == cache_release:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 用 previous_release、version、cache_release 守住此处前置约束，不满足合法路径时立即拒绝继续
            if previous_release is not None and version(cache_release) < version(previous_release):
                # 终止 check 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("Redis cache versions cannot move backwards")
            if not old_version < version(cache_release) <= current_parts:
                # 终止 check 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("Redis cache changes require a higher patch release than the reviewed base")
        # 经 any 取得 sql_changed，供 check 后续步骤使用
        sql_changed = any(path.endswith(".sql") for path in changed + untracked)
        # 用 current_parts、old_version 守住此处前置约束，不满足合法路径时立即拒绝继续
        if current_parts[:2] != old_version[:2]:
            # 终止 check 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("major/minor release transitions require a separately reviewed release policy")
        # 用 current_parts、old_version、sql_changed 守住此处前置约束，不满足合法路径时立即拒绝继续
        if current_parts < old_version or (sql_changed and current_parts <= old_version):
            # 终止 check 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("SQL changes require a higher patch release than the reviewed base")
    # 将 current、manifest 交还调用方，作为 check 的处理结果
    return {"version": current, **manifest}


def plan(current: str, target: str, manifest: dict) -> list[dict]:
    """Select registered migrations by version interval without asserting database readiness."""
    # The caller supplies verified installed database state, not the code checkout or HTTP display version.
    before, after = version(current), version(target)
    # 用 before、after、manifest 守住此处前置约束，不满足合法路径时立即拒绝继续
    if before[:2] != after[:2] or f"{after[0]}.{after[1]}" != manifest["automatic_series"]:
        # 终止 plan 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("automatic upgrades cannot cross major/minor release series")
    # 用 before、after、version、manifest 守住此处前置约束，不满足合法路径时立即拒绝继续
    if before < version(manifest["minimum_supported_version"]) or after > version(manifest["version"]):
        # 终止 plan 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("version is outside the supported migration interval")
    # 用 after、before 守住此处前置约束，不满足合法路径时立即拒绝继续
    if after < before:
        # 终止 plan 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("downgrades require a separate recovery plan")
    # Do not return an empty upgrade plan for an incompatible fresh-only target.
    if any(before < version(release["version"]) <= after
           for release in manifest.get("fresh_schema_only_releases", [])):
        # 终止 plan 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("target interval contains a fresh-schema-only release; no existing-database upgrade is supplied")
    # 将 migration、manifest、before、after、version 交还调用方，作为 plan 的处理结果
    return [migration for migration in manifest["migrations"]
            if before < version(migration["version"]) <= after
            and not migration.get("conditional_bridge")]


def main() -> int:
    """Expose consistency checks and a read-only plan for future deployment integration."""
    # No SQL execution, service changes, network access or version-state writes occur in this command.
    parser = argparse.ArgumentParser(description=__doc__)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--base-ref", help="reviewed Git base used to enforce the SQL patch-version rule")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--from-version", help="verified installed database version; selects a read-only plan")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--to-version", help="target version, defaulting to the current release")
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 check 取得 manifest，供 main 后续步骤使用
        manifest = check(base_ref=args.base_ref)
        # 用 args.to_version、args.from_version 守住此处前置约束，不满足合法路径时立即拒绝继续
        if args.to_version and not args.from_version:
            # 终止 main 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("--to-version requires --from-version")
        # 为 main 固定 result 的成员与顺序，后续处理以此集合为边界
        result = {"version": manifest["version"], "status": "metadata_validated"}
        # 依据 args.from_version 区分处理路径，保证 main 只执行适用分支
        if args.from_version:
            # 经 plan 取得 result['migrations']，供 main 后续步骤使用
            result["migrations"] = plan(args.from_version, args.to_version or manifest["version"], manifest)
            # 保存 result['database_verification_required'] 的阶段状态，供 main 后续判断与输出复用
            result["database_verification_required"] = True
        # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
        print(json.dumps(result, ensure_ascii=False, indent=2))
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as error:
        # 调用 parser.exit 完成 main 此阶段的边界操作
        parser.exit(1, f"Release version check failed: {error}\n")
    # 将 此分支约定的值 交还调用方，作为 main 的处理结果
    return 0


# 用 __name__ 守住此处前置约束，不满足合法路径时立即拒绝继续
if __name__ == "__main__":
    # 终止 check_release_version 此条失败路径，将异常交给调用方决定后续处理
    raise SystemExit(main())
