"""Explicit one-time beta reset. This module is never imported by normal deployment."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 importlib 依赖，使 reset_beta 使用标准接口完成其职责
import importlib

# 装配 os 依赖，使 reset_beta 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 reset_beta 使用标准接口完成其职责
from pathlib import Path

# 装配 socket 依赖，使 reset_beta 使用标准接口完成其职责
import socket

# 装配 sys 依赖，使 reset_beta 使用标准接口完成其职责
import sys

# 装配 TYPE_CHECKING, cast 依赖，使 reset_beta 使用标准接口完成其职责
from typing import TYPE_CHECKING, cast


# 依据 TYPE_CHECKING、__package__ 区分处理路径，保证 reset_beta 只执行适用分支
if TYPE_CHECKING or __package__:

    # 装配 common 依赖，使 reset_beta 使用标准接口完成其职责
    from . import linux_deploy as common

    # 装配 APP, FORMAT, IDENTIFIER, SHA_RE, SQL, TLS_REFERENCE_FILES, UTC, Any, DeploymentError, application_environment,…
    from .linux_deploy import (
        APP,
        FORMAT,
        IDENTIFIER,
        SHA_RE,
        SQL,
        TLS_REFERENCE_FILES,
        UTC,
        Any,
        DeploymentError,
        application_environment,
        argparse,
        atomic_json,
        command,
        configure_split_layout,
        current_release,
        datetime,
        digest,
        discover,
        effective_worker_jobs,
        encode,
        fcntl,
        file_digest,
        git,
        git_file,
        hashlib,
        json,
        now,
        parse_environment,
        path_layout,
        private_file,
        pwd,
        re,
        read_environment,
        require,
        review_plan,
        shlex,
        shutil,
        signal,
        stage_progress,
        systemctl,
        time,
        ui,
        unit_info,
        urlparse,
        uuid,
        validate_consumer_coverage,
        validate_service_roles,
        worker_job_contract,
    )
# 前面的条件未命中，或受保护步骤正常完成时，执行此分支
else:

    # 装配 common 依赖，使 reset_beta 使用标准接口完成其职责
    import linux_deploy as common  # type: ignore[import-not-found, no-redef]

    # 装配 APP, FORMAT, IDENTIFIER, SHA_RE, SQL, TLS_REFERENCE_FILES, UTC, Any, DeploymentError, application_environment,…
    from linux_deploy import (  # type: ignore[import-not-found, no-redef]
        APP,
        FORMAT,
        IDENTIFIER,
        SHA_RE,
        SQL,
        TLS_REFERENCE_FILES,
        UTC,
        Any,
        DeploymentError,
        application_environment,
        argparse,
        atomic_json,
        command,
        configure_split_layout,
        current_release,
        datetime,
        digest,
        discover,
        effective_worker_jobs,
        encode,
        fcntl,
        file_digest,
        git,
        git_file,
        hashlib,
        json,
        now,
        parse_environment,
        path_layout,
        private_file,
        pwd,
        re,
        read_environment,
        require,
        review_plan,
        shlex,
        shutil,
        signal,
        stage_progress,
        systemctl,
        time,
        ui,
        unit_info,
        urlparse,
        uuid,
        validate_consumer_coverage,
        validate_service_roles,
        worker_job_contract,
    )

# Shared names intentionally retain a small import-compatible interface for the reset controller.
LANGUAGE = "zh"

# 为 reset_beta 固定 SERVICE_ENTRIES 的成员与顺序，后续处理以此集合为边界
SERVICE_ENTRIES = {**common.SERVICE_ENTRIES, "api": "app.main:app"}
# 为 reset_beta 固定 HTTP_ROLES 的成员与顺序，后续处理以此集合为边界
HTTP_ROLES = {*common.HTTP_ROLES, "api"}


def current_split_profile(config: dict[str, Any]) -> dict[str, Any]:
    """Keep private selectors and the management port; convert only the target service layout."""
    # 恢复 target 的结构化输入，后续逻辑只处理解析后的数据形状
    target: dict[str, Any] = json.loads(json.dumps(config))
    # 依据 set、target.get(…).values、target.get 区分处理路径，保证 current_split_profile 只执行适用分支
    if set(target.get("service_roles", {}).values()) != {"management", "gateway", "audit", "audit-consumer", "poller"}:
        # 经 urlparse 取得 address，供 current_split_profile 后续步骤使用
        address = urlparse(config["health_url"])
        # 保存 port 的阶段状态，供 current_split_profile 后续判断与输出复用
        port = address.port or 8000
        # 在 current_split_profile 继续前校验此处约束，失败即停止当前操作
        require(
            address.hostname in {"127.0.0.1", "localhost"} and 1024 <= port <= 65533,
            "Choose an IPv4 loopback management port with room for gateway and audit",
        )
        # 调用 configure_split_layout 完成 current_split_profile 此阶段的边界操作
        configure_split_layout(target)
        # 逐轮处理 enumerate、target，使 current_split_profile 按声明的范围推进
        for index, name in enumerate(target["api_services"]):
            # 保存 target['service_health_urls'][name] 的阶段状态，供 current_split_profile 后续判断与输出复用
            target["service_health_urls"][name] = f"http://127.0.0.1:{port + index}/health/ready"
        # 保存 target['health_url'] 的阶段状态，供 current_split_profile 后续判断与输出复用
        target["health_url"] = target["service_health_urls"][target["api_services"][0]]
    # 经 sorted 取得 target['retired_services']，供 current_split_profile 后续步骤使用
    target["retired_services"] = sorted(
        (set(config.get("retired_services", [])) | set(config["api_services"] + config["poller_services"]))
        - set(target["api_services"] + target["poller_services"])
    )
    # 保存 target['create_services'] 的阶段状态，供 current_split_profile 后续判断与输出复用
    target["create_services"] = True
    # 通过 target.pop 维护 current_split_profile 的阶段集合，使后续成员处理基于最新状态
    target.pop("legacy", None)
    # 通过 target.pop 维护 current_split_profile 的阶段集合，使后续成员处理基于最新状态
    target.pop("backup_paths", None)
    # 调用 validate_service_roles 完成 current_split_profile 此阶段的边界操作
    validate_service_roles(target)
    # 将 target 交还调用方，作为 current_split_profile 的处理结果
    return target


def cleanup_module() -> Any:
    """The bootstrap supplies this helper from the same fixed Git object as the runner."""
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将 importlib.import_module 交还调用方，作为 cleanup_module 的处理结果
        return importlib.import_module("beta_reset_cleanup")
    # 捕获此处列出的异常，按该分支的规则处理失败
    except ImportError:
        # 将 importlib.import_module 交还调用方，作为 cleanup_module 的处理结果
        return importlib.import_module("tools.beta_reset_cleanup")


# 定义函数 require_reset_scope，接收 mode, database, redis_db, reset_database, reset_redis_…
def require_reset_scope(
    mode: str,
    database: str,
    redis_db: int,
    reset_database: str | None,
    reset_redis_db: int | None,
    *,
    allow_unspecified: bool = False,
) -> None:
    # 在 require_reset_scope 继续前校验此处约束，失败即停止当前操作
    require(
        bool(IDENTIFIER.fullmatch(database))
        and database.lower() not in {"mysql", "sys", "information_schema", "performance_schema"},
        "System/non-application database is forbidden",
    )
    # 在 require_reset_scope 继续前校验此处约束，失败即停止当前操作
    require(
        mode in {"install", "rebuild"},
        "Legacy upgrade is retired. Use install for an empty database or explicit rebuild; no reset was performed",
    )
    # 依据 mode 区分处理路径，保证 require_reset_scope 只执行适用分支
    if mode == "rebuild":
        # 在 require_reset_scope 继续前校验此处约束，失败即停止当前操作
        require(
            (allow_unspecified and reset_database is None) or reset_database == database,
            "Rebuild requires --reset-database " + database,
        )
        # 在 require_reset_scope 继续前校验此处约束，失败即停止当前操作
        require(
            (allow_unspecified and reset_redis_db is None) or reset_redis_db == redis_db,
            "Rebuild requires --reset-redis-db "
            + str(redis_db)
            + "; this confirms the selected Redis logical database belongs exclusively to this application",
        )
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 在 require_reset_scope 继续前校验此处约束，失败即停止当前操作
        require(reset_database is None and reset_redis_db is None, "Reset flags apply only to rebuild")


def tracked_source_files(repo: Path) -> dict[str, str]:
    """Only unchanged regular HEAD blobs may bypass automatic sensitive-directory names."""
    # 为 tracked_source_files 固定 result 的成员与顺序，后续处理以此集合为边界
    result = {}
    # 逐轮处理 git(…).split、git、repo，使 tracked_source_files 按声明的范围推进
    for row in git(repo, "ls-tree", "-r", "-z", "HEAD").split(b"\0"):
        # 依据 row 区分处理路径，保证 tracked_source_files 只执行适用分支
        if not row:
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 经 row.split 取得 (metadata, raw_name)，供 tracked_source_files 后续步骤使用
        metadata, raw_name = row.split(b"\t", 1)
        # 经 metadata.decode(…).split 取得 (mode, kind, oid)，供 tracked_source_files 后续步骤使用
        mode, kind, oid = metadata.decode().split()
        # 依据 mode、kind 区分处理路径，保证 tracked_source_files 只执行适用分支
        if mode not in {"100644", "100755"} or kind != "blob":
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 保存 path 的阶段状态，供 tracked_source_files 后续判断与输出复用
        path = repo / os.fsdecode(raw_name)
        # 依据 path.is_symlink、path.is_file 区分处理路径，保证 tracked_source_files 只执行适用分支
        if not path.is_file() or path.is_symlink():
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 保存 raw 的本次读取快照，后续校验以同一份输入为准
        raw = path.read_bytes()
        # 保存 framed 的阶段状态，供 tracked_source_files 后续判断与输出复用
        framed = b"blob " + str(len(raw)).encode() + b"\0" + raw
        # 保存 actual 的阶段状态，供 tracked_source_files 后续判断与输出复用
        actual = hashlib.sha1(framed).hexdigest() if len(oid) == 40 else hashlib.sha256(framed).hexdigest()
        # 依据 actual、oid 区分处理路径，保证 tracked_source_files 只执行适用分支
        if actual == oid:
            # 经 digest 取得 result[str(path)]，供 tracked_source_files 后续步骤使用
            result[str(path)] = digest(raw)
    # 将 result 交还调用方，作为 tracked_source_files 的处理结果
    return result


def verify_target_secret_boundaries(repo: Path, revision: str, plan: dict[str, Any]) -> None:
    """A Git reset may restore public source, but may never overwrite a preserved secret/reference."""
    # 按此处筛选与映射规则准备 protected，限定后续处理的数据范围
    protected = {Path(row[key]) for row in plan["protected"] for key in ("path", "resolved")}
    # 通过 protected.update 维护 verify_target_secret_boundaries 的阶段集合，使后续成员处理基于最新状态
    protected.update(Path(path) for key in ("root_links", "protected_links") for path in plan.get(key, []))
    # 逐轮处理 git(…).split、git、repo、revision，使 verify_target_secret_boundaries 按声明的范围推进
    for name in git(repo, "ls-tree", "-r", "--name-only", "-z", revision).split(b"\0"):
        # 依据 name 区分处理路径，保证 verify_target_secret_boundaries 只执行适用分支
        if not name:
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 保存 target 的阶段状态，供 verify_target_secret_boundaries 后续判断与输出复用
        target = repo / os.fsdecode(name)
        # 在 verify_target_secret_boundaries 继续前校验此处约束，失败即停止当前操作
        require(
            not any(target == item or target.is_relative_to(item) or item.is_relative_to(target) for item in protected),
            "Target tracked path collides with preserved private material: " + str(target),
        )


def deployment_cleanup(config: dict[str, Any], repo: Path, config_path: Path | None, run_id: str) -> dict[str, Any]:
    """Clean the selected project and explicit app-owned data roots, preserving every secret and reference."""
    # 保存 app 的阶段状态，供 deployment_cleanup 后续判断与输出复用
    app = repo / APP
    # 经 application_environment 取得 env，供 deployment_cleanup 后续步骤使用
    env = application_environment(Path(config["environment_file"]))
    # 经 Path 取得 state，供 deployment_cleanup 后续步骤使用
    state = Path(config["state_dir"])
    # 为 deployment_cleanup 固定 roots 的成员与顺序，后续处理以此集合为边界
    roots = [repo, state, *[Path(config[key]) for key in ("venv", "frontend_dist")]]
    # 逐轮处理 此处限定的输入，使 deployment_cleanup 按声明的范围推进
    for key in (
        "REQUEST_AUDIT_SPOOL_DIRECTORY",
        "SCHEDULED_TASK_LOG_DIRECTORY",
        "UPLOAD_DIR",
        "CONTENT_INTEGRITY_ANCHOR_DIRECTORY",
        "EXPORT_OUTPUT_DIRECTORY",
        "BRAND_ASSET_OBJECT_ROOT",
        "ARCHIVE_COLD_ROOT",
        "AUDIT_COMPLIANCE_REPORT_ROOT",
    ):
        # 依据 env.get、key 区分处理路径，保证 deployment_cleanup 只执行适用分支
        if env.get(key):
            # 经 Path 取得 path，供 deployment_cleanup 后续步骤使用
            path = Path(env[key])
            # 保存 path 的阶段状态，供 deployment_cleanup 后续判断与输出复用
            path = path if path.is_absolute() else app / path
            # 在 deployment_cleanup 继续前校验此处约束，失败即停止当前操作
            require(
                path != app and path != repo and not repo.is_relative_to(path),
                "Application data path cannot select a project ancestor: " + key,
            )
            # 依据 path.exists、path.resolve(…).is_relative_to、repo.resolve、path.res… 区分处理路径，保证 deployment_cleanup 只执行适用分支
            if path.exists() and not path.resolve().is_relative_to(repo.resolve()):
                # 在 deployment_cleanup 继续前校验此处约束，失败即停止当前操作
                require(
                    path.stat().st_uid in {0, pwd.getpwnam(config["runtime_user"]).pw_uid}
                    and path.stat().st_mode & 0o002 == 0,
                    "External application data root has an unreviewed owner or world-write permission: " + key,
                )
            # 通过 roots.append 维护 deployment_cleanup 的阶段集合，使后续成员处理基于最新状态
            roots.append(path)
    # 按此处筛选与映射规则准备 protected，限定后续处理的数据范围
    protected = [Path(config[key]) for key in ("environment_file", "mysql_defaults_file")]
    # 推进 protected 的累计状态，让后续判定包含本轮处理结果
    protected += [
        repo / ".git",
        state / "deploy.lock",
        state / "runs" / run_id,
        state / "runtime" / run_id,
    ]
    # 依据 config_path 区分处理路径，保证 deployment_cleanup 只执行适用分支
    if config_path is not None:
        # 通过 protected.append 维护 deployment_cleanup 的阶段集合，使后续成员处理基于最新状态
        protected.append(config_path)
    # 推进 protected 的累计状态，让后续判定包含本轮处理结果
    protected += [
        app / "frontend" / name for name in (".env", ".env.local", ".env.production", ".env.production.local")
    ]
    # 通过 protected.append 维护 deployment_cleanup 的阶段集合，使后续成员处理基于最新状态
    protected.append(app / ".env")
    # 逐轮处理 env.items，使 deployment_cleanup 按声明的范围推进
    for key, value in env.items():
        # 依据 value、key、any、key.upper(…).endswith、TLS_REFERENCE_FILES 区分处理路径，保证 deployment_cleanup 只执行适用分支
        if (
            value
            and key not in TLS_REFERENCE_FILES | {"SSL_CERT_DIR"}
            and any(marker in key.upper() for marker in ("KEY", "CERT", "CREDENTIAL", "VAULT", "SECRET"))
            and key.upper().endswith(("_FILE", "_PATH", "_DIRECTORY", "_DIR"))
        ):
            # 经 Path 取得 path，供 deployment_cleanup 后续步骤使用
            path = Path(value)
            # 通过 protected.append 维护 deployment_cleanup 的阶段集合，使后续成员处理基于最新状态
            protected.append(path if path.is_absolute() else app / path)
    # 逐轮处理 TLS_REFERENCE_FILES，使 deployment_cleanup 按声明的范围推进
    for key in TLS_REFERENCE_FILES | {"SSL_CERT_DIR"}:
        # 经 env.get 取得 tls_value，供 deployment_cleanup 后续步骤使用
        tls_value = env.get(key)
        # 依据 tls_value 区分处理路径，保证 deployment_cleanup 只执行适用分支
        if not tls_value:
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 保存 paths 的阶段状态，供 deployment_cleanup 后续判断与输出复用
        paths = tls_value.split(os.pathsep) if key == "SSL_CERT_DIR" else [tls_value]
        # 在 deployment_cleanup 继续前校验此处约束，失败即停止当前操作
        require(
            all(paths),
            "SSL_CERT_DIR contains an empty path component; configure explicit certificate directories before cleanup",
        )
        # 逐轮处理 paths，使 deployment_cleanup 按声明的范围推进
        for value_path in paths:
            # 经 Path 取得 path，供 deployment_cleanup 后续步骤使用
            path = Path(value_path)
            # 通过 protected.append 维护 deployment_cleanup 的阶段集合，使后续成员处理基于最新状态
            protected.append(path if path.is_absolute() else app / path)
    # Keep nested artifact roots explicit: their directories/links must survive the full-project sweep.
    return cast(
        dict[str, Any],
        cleanup_module().plan_cleanup(list(dict.fromkeys(roots)), protected, source_files=tracked_source_files(repo)),
    )


def persist_token_cutoff(path: Path, *, expected_sha256: str | None = None) -> int:
    """Append only the non-secret authentication epoch, preserving existing bytes and symlink/inode identity."""
    # 经 path.resolve 取得 resolved，供 persist_token_cutoff 后续步骤使用
    resolved = path.resolve(strict=True)
    # 经 os.open 取得 descriptor，供 persist_token_cutoff 后续步骤使用
    descriptor = os.open(resolved, os.O_RDWR | os.O_APPEND | os.O_NOFOLLOW)
    # 把资源使用限定在 os.fdopen(descriptor, 'r+b') 内，退出时交还上下文管理器收尾
    with os.fdopen(descriptor, "r+b") as output:
        # 调用 fcntl.flock 完成 persist_token_cutoff 此阶段的边界操作
        fcntl.flock(output.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        # 保存 original 的本次读取快照，后续校验以同一份输入为准
        original = output.read()
        # 在 persist_token_cutoff 继续前校验此处约束，失败即停止当前操作
        require(
            expected_sha256 is None or digest(original) == expected_sha256,
            "Environment changed before authentication cutoff",
        )
        # 经 parse_environment 取得 before，供 persist_token_cutoff 后续步骤使用
        before = parse_environment(original)
        # 在 persist_token_cutoff 继续前校验此处约束，失败即停止当前操作
        require(
            not any(key.upper() == "AUTH_TOKEN_NOT_BEFORE" and key != "AUTH_TOKEN_NOT_BEFORE" for key in before),
            "Use the canonical AUTH_TOKEN_NOT_BEFORE spelling before rebuild",
        )
        # 经 max 取得 cutoff，供 persist_token_cutoff 后续步骤使用
        cutoff = max(int(time.time()) + 1, int(before.get("AUTH_TOKEN_NOT_BEFORE", "0")))
        # 经 JoinedStr.encode 取得 addition，供 persist_token_cutoff 后续步骤使用
        addition = f"\n\nAUTH_TOKEN_NOT_BEFORE={cutoff}\n".encode()
        # 经 parse_environment 取得 after，供 persist_token_cutoff 后续步骤使用
        after = parse_environment(original + addition)
        # 在 persist_token_cutoff 继续前校验此处约束，失败即停止当前操作
        require(
            after == {**before, "AUTH_TOKEN_NOT_BEFORE": str(cutoff)},
            "Environment has an unfinished quote/continuation; resolve it before appending authentication cutoff",
        )
        # 在 persist_token_cutoff 继续前校验此处约束，失败即停止当前操作
        require(
            path.resolve(strict=True) == resolved and resolved.stat().st_ino == os.fstat(output.fileno()).st_ino,
            "Environment link or file identity changed",
        )
        # 通过 output.write 交付 persist_token_cutoff 的输出，使调用方或后续步骤取得结果
        output.write(addition)
        # 调用 output.flush 执行其约定操作
        output.flush()
        # 调用 os.fsync 完成 persist_token_cutoff 此阶段的边界操作
        os.fsync(output.fileno())
    # 在 persist_token_cutoff 继续前校验此处约束，失败即停止当前操作
    require(read_environment(path) == after, "Effective authentication cutoff did not persist")
    # 将 cutoff 交还调用方，作为 persist_token_cutoff 的处理结果
    return cutoff


# 定义函数 load_config，接收 path, repo
def load_config(path: Path, repo: Path) -> dict[str, Any]:
    # 将 common.load_config、path、repo 交还调用方，作为 load_config 的处理结果
    return common.load_config(path, repo, role_validator=lambda config: None)


# 定义函数 service_role，接收 config, name
def service_role(config: dict[str, Any], name: str) -> str:
    # 将 cast、str、config.get(…).get、name、config.get 交还调用方，作为 service_role 的处理结果
    return cast(str, config.get("service_roles", {}).get(name, "api" if name in config["api_services"] else "poller"))


class ResetDeployment(common.Deployment):
    """Reviewed old-site inventory followed by an explicitly authorized full reset."""

    def no_unmanaged_writers(self, *, stopped: bool = False) -> None:
        """Reject unregistered nohup/other-manager processes without killing anything by name."""
        # 逐轮处理 Path(…).iterdir、Path，使 no_unmanaged_writers 按声明的范围推进
        for entry in Path("/proc").iterdir():
            # 依据 entry.name.isdigit 区分处理路径，保证 no_unmanaged_writers 只执行适用分支
            if not entry.name.isdigit():
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 依据 BinOp.resolve、self.app.resolve、entry 区分处理路径，保证 no_unmanaged_writers 只执行适用分支
                if (entry / "cwd").resolve() != self.app.resolve():
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
                # 经 BinOp.read_bytes(…).decode(…).split 取得 parts，供 no_unmanaged_writers 后续步骤使用
                parts = (entry / "cmdline").read_bytes().decode(errors="replace").split("\x00")
                # 依据 any、entry、parts、SERVICE_ENTRIES.values 区分处理路径，保证 no_unmanaged_writers 只执行适用分支
                if not any(entry in parts for entry in SERVICE_ENTRIES.values()):
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
                # 保存 groups 的本次读取快照，后续校验以同一份输入为准
                groups = (entry / "cgroup").read_text()
                # 在 no_unmanaged_writers 继续前校验此处约束，失败即停止当前操作
                require(
                    not stopped
                    and any("/" + name in groups for name in self.units + self.config.get("retired_services", [])),
                    f"Unmanaged or still-running application writer PID {entry.name}; stop/adopt it explicitly",
                )
            # 捕获此处列出的异常，按该分支的规则处理失败
            except (FileNotFoundError, ProcessLookupError):
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 捕获此处列出的异常，按该分支的规则处理失败
            except PermissionError as error:
                # 终止 no_unmanaged_writers 此条失败路径，将异常交给调用方决定后续处理
                raise DeploymentError(
                    "Cannot inspect application processes; run deployment preflight as root"
                ) from error

    def preflight(
        self,
        mode: str = "rebuild",
        *,
        reset_database: str | None = None,
        reset_redis_db: int | None = None,
        retry_run: str | None = None,
    ) -> dict[str, Any]:
        """Read a current full-install plan; old versions/data are never migration inputs."""
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(retry_run is None, "Beta reset has no retry/resume; use a new explicitly authorized apply")
        # 调用 common.publication_boundaries 完成 preflight 此阶段的边界操作
        common.publication_boundaries(self.config, self.repo, config_path=self.config_path)
        # 经 read_environment 取得 env，供 preflight 后续步骤使用
        env = read_environment(Path(self.config["environment_file"]))
        # 为 preflight 固定 (username, password) 的成员与顺序，后续处理以此集合为边界
        username, password = env.get("INIT_ADMIN_USERNAME", ""), env.get("INIT_ADMIN_PASSWORD", "")
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(
            bool(username) and username == username.strip() and len(username) <= 50 and bool(password),
            "Current empty-schema bootstrap requires INIT_ADMIN_USERNAME and INIT_ADMIN_PASSWORD in "
            + self.config["environment_file"]
            + "; values are not displayed",
        )
        # 经 int 取得 redis_db，供 preflight 后续步骤使用
        redis_db = int(env.get("REDIS_DB", "0"))
        # 调用 require_reset_scope 完成 preflight 此阶段的边界操作
        require_reset_scope(mode, self.db.name, redis_db, reset_database, reset_redis_db, allow_unspecified=True)
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(SHA_RE.fullmatch(self.revision), "Use a fixed full target commit")
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(self.config_path is not None, "Keep the original explicit profile path for deployment")
        # 核对 self.config_path 满足 preflight 的预期契约
        assert self.config_path is not None
        # 调用 self.check_version_metadata 完成 preflight 此阶段的边界操作
        self.check_version_metadata()
        # 逐轮处理 此处限定的输入，使 preflight 按声明的范围推进
        for executable in ("git", "mysql", "systemctl", "node", "npm", "runuser", "cp", "curl"):
            # 在 preflight 继续前校验此处约束，失败即停止当前操作
            require(shutil.which(executable), "Install host prerequisite: " + executable)
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(Path(self.config["python"]).is_file(), "Configured Python is missing")
        # 恢复 interpreter 的结构化输入，后续逻辑只处理解析后的数据形状
        interpreter = json.loads(
            command(
                [
                    self.config["python"],
                    "-c",
                    "import sys,json; print(json.dumps({'version':list(sys.version_info[:2]),'executable':sys._base_executable,'prefix':sys.base_prefix}))",
                ],
                label="Bootstrap Python identity",
            ).decode()
        )
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(tuple(interpreter["version"]) >= (3, 12), "Python >= 3.12 is required")
        # 经 Path(…).resolve 取得 bootstrap_python，供 preflight 后续步骤使用
        bootstrap_python = Path(interpreter["executable"]).resolve(strict=True)
        # 经 Path(…).resolve 取得 bootstrap_prefix，供 preflight 后续步骤使用
        bootstrap_prefix = Path(interpreter["prefix"]).resolve(strict=True)
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(
            git(self.repo, "rev-parse", "--show-toplevel").decode().strip() == str(self.repo),
            "Select the exact Git repository root",
        )
        # 经 git(…).decode(…).strip 取得 head，供 preflight 后续步骤使用
        head = git(self.repo, "rev-parse", "HEAD").decode().strip()
        # 经 current_release 取得 target，供 preflight 后续步骤使用
        target = current_release(self.repo, self.revision)
        # 经 current_split_profile 取得 profile，供 preflight 后续步骤使用
        profile = current_split_profile(self.config)
        # 经 common.Deployment 取得 renderer，供 preflight 后续步骤使用
        renderer = common.Deployment(profile, self.repo, self.revision, self.bootstrap)
        # 逐轮处理 renderer.units，使 preflight 按声明的范围推进
        for name in renderer.units:
            renderer.service_unit(name)  # Reject unsupported systemd path quoting before cleanup/reset.
        # 调用 validate_consumer_coverage 完成 preflight 此阶段的边界操作
        validate_consumer_coverage(profile, target["version"], env)
        # 经 worker_job_contract 取得 contract，供 preflight 后续步骤使用
        contract = worker_job_contract(self.repo, self.revision)
        # 经 set 取得 covered，供 preflight 后续步骤使用
        covered = set()
        # 逐轮处理 profile，使 preflight 按声明的范围推进
        for name in profile["poller_services"]:
            # 通过 covered.update 维护 preflight 的阶段集合，使后续成员处理基于最新状态
            covered.update(effective_worker_jobs(service_role(profile, name), env, None, contract, name))
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(
            (contract["audit"] | {"gateway-settlement"}) <= covered,
            "Update the original environment's worker allow/deny lists for current split consumers before rebuilding",
        )
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(
            self.config.get("frontend_health_url"),
            "Set frontend_health_url to verify the existing local static HTTP endpoint",
        )
        # 经 urlparse 取得 frontend_url，供 preflight 后续步骤使用
        frontend_url = urlparse(self.config["frontend_health_url"])
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(
            not frontend_url.username
            and not frontend_url.password
            and not frontend_url.query
            and not frontend_url.fragment,
            "Frontend probe URL must not contain credentials, query parameters or fragments",
        )
        # 保存 local_env 的阶段状态，供 preflight 后续判断与输出复用
        local_env = self.app / ".env"
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(
            not local_env.exists() or file_digest(local_env) == file_digest(Path(self.config["environment_file"])),
            "Checkout .env differs from the configured environment; preserve and review it",
        )
        # 保存 run_id 的阶段状态，供 preflight 后续判断与输出复用
        run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:12]
        # 经 self.current_service_snapshot 取得 snapshot，供 preflight 后续步骤使用
        snapshot = self.current_service_snapshot(profile)
        # 经 set 取得 owned_ports，供 preflight 后续步骤使用
        owned_ports = set()
        # 逐轮处理 snapshot.items，使 preflight 按声明的范围推进
        for name, item in snapshot.items():
            # 依据 item 区分处理路径，保证 preflight 只执行适用分支
            if item["active"]:
                # 经 re.search 取得 match，供 preflight 后续步骤使用
                match = re.search(r"--port(?:=|\s+)([0-9]+)(?:\s|;|$)", unit_info(name).get("ExecStart", ""))
                # 依据 match 区分处理路径，保证 preflight 只执行适用分支
                if match:
                    # 通过 owned_ports.add 维护 preflight 的阶段集合，使后续成员处理基于最新状态
                    owned_ports.add(int(match.group(1)))
        # 逐轮处理 profile[索引].values、profile，使 preflight 按声明的范围推进
        for address in profile["service_health_urls"].values():
            # 保存 port 的阶段状态，供 preflight 后续判断与输出复用
            port = urlparse(address).port
            # 依据 port、owned_ports 区分处理路径，保证 preflight 只执行适用分支
            if port not in owned_ports:
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 把资源使用限定在 socket.socket(socket.AF_INET, socket.SOCK_STREAM) 内，退出时交还上下文管理器收尾
                    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
                        # 调用 probe.bind 完成 preflight 此阶段的边界操作
                        probe.bind(("127.0.0.1", port))
                # 捕获此处列出的异常，按该分支的规则处理失败
                except OSError as error:
                    # 终止 preflight 此条失败路径，将异常交给调用方决定后续处理
                    raise DeploymentError("Target loopback port is occupied: " + str(port)) from error
        # 调用 self.no_unmanaged_writers 完成 preflight 此阶段的边界操作
        self.no_unmanaged_writers()
        # 经 self.db.identity 取得 identity，供 preflight 后续步骤使用
        identity = self.db.identity()
        # 经 self.state 取得 old，供 preflight 后续步骤使用
        old = self.state()
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(
            not old or not old.get("database_identity") or old["database_identity"] == identity,
            "Database server identity differs from existing deployment metadata",
        )
        # 经 self.db.structure 取得 structure，供 preflight 后续步骤使用
        structure = self.db.structure()
        # 依据 mode 区分处理路径，保证 preflight 只执行适用分支
        if mode == "install":
            # 在 preflight 继续前校验此处约束，失败即停止当前操作
            require(
                not structure["tables"] and not any(item["active"] for item in snapshot.values()),
                "Install requires an empty application database and stopped application services; use explicit rebuild",
            )
        # 保存 interpreter 的阶段状态，供 preflight 后续判断与输出复用
        interpreter = Path(self.config["venv"]) / "bin/python"
        # A brand-new host may lack redis dependencies. apply verifies using its prepared venv before stop/reset.
        redis_state = (
            self.redis_probe()
            if interpreter.is_file()
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else {"database": redis_db, "verification": "required after preparation before any reset"}
        )
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(redis_state["database"] == redis_db, "Effective Redis database differs from selected configuration")
        # 依据 mode、redis_state 区分处理路径，保证 preflight 只执行适用分支
        if mode == "install" and "dbsize" in redis_state:
            # 在 preflight 继续前校验此处约束，失败即停止当前操作
            require(redis_state["dbsize"] == 0, "Install requires an empty Redis logical database")
        # 经 self.environment_parameter_diff 取得 environment_parameters，供 preflight 后续步骤使用
        environment_parameters = self.environment_parameter_diff()
        # 经 self.frontend_files 取得 files，供 preflight 后续步骤使用
        files = self.frontend_files()
        # 经 git_file(…).decode 取得 nginx，供 preflight 后续步骤使用
        nginx = git_file(
            self.repo, self.revision, APP + "/docs/operations/examples/nginx-service-routing.conf"
        ).decode()
        # 逐轮处理 此处限定的输入，使 preflight 按声明的范围推进
        for role in ("management", "gateway", "audit"):
            # 经 next 取得 name，供 preflight 后续步骤使用
            name = next(name for name, value in profile["service_roles"].items() if value == role)
            # 经 re.sub 取得 nginx，供 preflight 后续步骤使用
            nginx = re.sub(
                r"(upstream bustoken_" + role + r" \{ server 127\.0\.0\.1:)\d+",
                r"\g<1>" + str(urlparse(profile["service_health_urls"][name]).port),
                nginx,
            )
        # 经 deployment_cleanup 取得 cleanup，供 preflight 后续步骤使用
        cleanup = deployment_cleanup(self.config, self.repo, self.config_path, run_id)
        # 调用 verify_target_secret_boundaries 完成 preflight 此阶段的边界操作
        verify_target_secret_boundaries(self.repo, self.revision, cleanup)
        # 在 preflight 继续前校验此处约束，失败即停止当前操作
        require(
            not any(
                bootstrap_python.is_relative_to(Path(root["resolved"]))
                or bootstrap_prefix.is_relative_to(Path(root["resolved"]))
                or Path(self.config["python"]).is_relative_to(Path(root["path"]))
                for root in cleanup["roots"]
            ),
            "The configured Python path/base interpreter/standard library is inside a cleanup root; configure an external system Python before rebuilding",
        )
        # 将 FORMAT、mode、run_id、self.revision、target 交还调用方，作为 preflight 的处理结果
        return {
            "format_version": FORMAT,
            "operation": "current-full-install",
            "mode": mode,
            "run_id": run_id,
            "project_dir": str(self.repo),
            "target_commit": self.revision,
            "target_version": target["version"],
            "target_release": target,
            "bootstrap_python": str(bootstrap_python),
            "target_configuration": profile,
            "initialize_database": True,
            "head_before": head,
            "checkout_branch": git(self.repo, "rev-parse", "--abbrev-ref", "HEAD").decode().strip(),
            "database_identity": identity,
            "database_existed": self.db.exists(),
            "database_action": "drop selected application schema and apply current full + seed"
            if mode == "rebuild"
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else "current full + seed into empty schema",
            "reset_database": reset_database,
            "reset_redis_db": reset_redis_db,
            "redis": redis_state,
            "required_apply_flags": ["--reset-database", self.db.name, "--reset-redis-db", str(redis_db)]
            if mode == "rebuild"
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else [],
            "redis_action": "FLUSHDB of this application-exclusive logical database only"
            if mode == "rebuild"
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else "require empty logical database",
            "services": snapshot,
            "old_units": sorted(set(self.units) | set(self.config.get("retired_services", []))),
            "target_units": profile["api_services"] + profile["poller_services"],
            "artifact_layouts": {key: path_layout(Path(self.config[key])) for key in ("venv", "frontend_dist")},
            "cleanup": cleanup,
            "protected_services": ["nginx", "mysql"],
            "nginx_manual_merge": nginx,
            "rebuild_venv": True,
            "rebuild_frontend": True,
            "backup": "none; destructive rebuild has no automatic rollback",
            "frontend_files": files,
            "frontend_environment_sha256": digest(encode(files)),
            "environment_parameters": environment_parameters,
            "config_sha256": digest(encode(self.config)),
            "profile_file_sha256": file_digest(self.config_path),
            "database_schema_sha256": digest(encode(structure)),
        }

    def install_services(self) -> None:
        """Retire reviewed old application units and publish the five current roles only."""
        # 逐轮处理 self.run[索引][索引].items、self.run，使 install_services 按声明的范围推进
        for name, previous in self.run["plan"]["services"].items():
            # 经 unit_info 取得 info，供 install_services 后续步骤使用
            info = unit_info(name)
            # 依据 previous 区分处理路径，保证 install_services 只执行适用分支
            if previous["missing"]:
                # 在 install_services 继续前校验此处约束，失败即停止当前操作
                require(
                    info.get("LoadState") == "not-found" and not (Path("/etc/systemd/system") / name).exists(),
                    "An unreviewed unit appeared: " + name,
                )
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 按此处筛选与映射规则准备 binding，限定后续处理的数据范围
                binding = {
                    key: value for key, value in info.items() if key not in {"MainPID", "ActiveState", "SubState"}
                }
                # 在 install_services 继续前校验此处约束，失败即停止当前操作
                require(
                    digest(encode(binding)) == previous["fingerprint"],
                    "A service binding changed before publication: " + name,
                )
        # 逐轮处理 self.run，使 install_services 按声明的范围推进
        for name in self.run["plan"]["old_units"]:
            # 依据 name、self.units、self.run 区分处理路径，保证 install_services 只执行适用分支
            if name not in self.units and not self.run["plan"]["services"][name]["missing"]:
                # 调用 systemctl 完成 install_services 此阶段的边界操作
                systemctl("disable", name)
        # 逐轮处理 self.units，使 install_services 按声明的范围推进
        for name in self.units:
            # 保存 path 的阶段状态，供 install_services 后续判断与输出复用
            path = Path("/etc/systemd/system") / name
            # 在 install_services 继续前校验此处约束，失败即停止当前操作
            require(not path.is_symlink(), "Target unit is a symlink; review it manually: " + name)
            # All existing units were fingerprinted before stopping; unrelated units were rejected.
            path.write_text(self.service_unit(name))
            # 调用 os.chmod 完成 install_services 此阶段的边界操作
            os.chmod(path, 0o644)
        # 调用 command 完成 install_services 此阶段的边界操作
        command(
            ["systemd-analyze", "verify", *[str(Path("/etc/systemd/system") / name) for name in self.units]],
            label="current split units",
            log=self.log,
        )
        # 调用 systemctl 完成 install_services 此阶段的边界操作
        systemctl("daemon-reload")

    def activate(self) -> None:
        """Publish current artifacts and start all five roles after a verified full schema."""
        # 核对 self.run_dir 满足 activate 的预期契约
        assert self.run_dir is not None
        # 调用 self.check_lock 完成 activate 此阶段的边界操作
        self.check_lock()
        # 调用 self.validate_checkout 完成 activate 此阶段的边界操作
        self.validate_checkout()
        # 调用 self.checkpoint 完成 activate 此阶段的边界操作
        self.checkpoint("activating")
        # 调用 verify_target_secret_boundaries 完成 activate 此阶段的边界操作
        verify_target_secret_boundaries(self.repo, self.revision, self.run["final_cleanup"])
        # 调用 git 完成 activate 此阶段的边界操作
        git(self.repo, "reset", "--hard", self.revision)
        # 依据 BinOp.exists、self.app 区分处理路径，保证 activate 只执行适用分支
        if not (self.app / ".env").exists():
            # 调用 BinOp.symlink_to 完成 activate 此阶段的边界操作
            (self.app / ".env").symlink_to(self.config["environment_file"])
        # 逐轮处理 此处限定的输入，使 activate 按声明的范围推进
        for key in ("venv", "frontend_dist"):
            # 调用 self.publish_artifact 完成 activate 此阶段的边界操作
            self.publish_artifact(key, self.run["new_venv" if key == "venv" else "new_frontend"])
        # 调用 self.verify_frontend 完成 activate 此阶段的边界操作
        self.verify_frontend()
        # 保存 self.config 的阶段状态，供 activate 后续判断与输出复用
        self.config = self.run["plan"]["target_configuration"]
        # 保存 self.units 的阶段状态，供 activate 后续判断与输出复用
        self.units = self.config["api_services"] + self.config["poller_services"]
        # 调用 self.install_services 完成 activate 此阶段的边界操作
        self.install_services()
        # 在 activate 继续前校验此处约束，失败即停止当前操作
        require(self.config_path is not None, "Original profile path is required")
        # 核对 self.config_path 满足 activate 的预期契约
        assert self.config_path is not None
        # 在 activate 继续前校验此处约束，失败即停止当前操作
        require(
            file_digest(self.config_path) == self.run["plan"]["profile_file_sha256"],
            "Profile changed before publication",
        )
        # 调用 atomic_json 完成 activate 此阶段的边界操作
        atomic_json(self.config_path, self.config)
        # 调用 self.checkpoint 完成 activate 此阶段的边界操作
        self.checkpoint("bootstrapping")
        # 调用 self.app_command 完成 activate 此阶段的边界操作
        self.app_command(["-m", "app.bootstrap"], timeout=180, label="current application bootstrap")
        # 经 self.service_snapshot 取得 snapshots，供 activate 后续步骤使用
        snapshots = self.service_snapshot("install")
        # 调用 self.validate_worker_job_coverage 完成 activate 此阶段的边界操作
        self.validate_worker_job_coverage("install", self.run["plan"]["target_version"], snapshots)
        # 调用 self.worker_check 完成 activate 此阶段的边界操作
        self.worker_check("--check", services=self.units)
        # 调用 self.verify_spool 完成 activate 此阶段的边界操作
        self.verify_spool()
        # 逐轮处理 time.time、self.run.get，使 activate 按声明的范围推进
        while time.time() < self.run.get("auth_token_not_before", 0):
            # 调用 time.sleep 完成 activate 此阶段的边界操作
            time.sleep(max(0, min(1, self.run["auth_token_not_before"] - time.time())))
        # 调用 self.checkpoint 完成 activate 此阶段的边界操作
        self.checkpoint("starting", startup_at=now())
        # 逐轮处理 sorted、self.units、HTTP_ROLES、service_role、self.config，使 activate 按声明的范围推进
        for name in sorted(self.units, key=lambda name: service_role(self.config, name) in HTTP_ROLES):
            # 调用 systemctl 完成 activate 此阶段的边界操作
            systemctl("start", name)
        # 调用 self.checkpoint 完成 activate 此阶段的边界操作
        self.checkpoint("health_check")
        # 保存 deadline 的阶段状态，供 activate 后续判断与输出复用
        deadline = time.monotonic() + self.config.get("health_timeout", 120)
        # 逐轮处理 deadline、time.monotonic，使 activate 按声明的范围推进
        while time.monotonic() < deadline:
            # 依据 self.http_ready、self.run 区分处理路径，保证 activate 只执行适用分支
            if self.http_ready(self.run["plan"]["target_version"]):
                # 结束当前循环，继续执行循环后的步骤
                break
            # 调用 time.sleep 完成 activate 此阶段的边界操作
            time.sleep(1)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 终止 activate 此条失败路径，将异常交给调用方决定后续处理
            raise DeploymentError("Current split HTTP readiness/version timed out")
        # 在 activate 继续前校验此处约束，失败即停止当前操作
        require(all(unit_info(name).get("ActiveState") == "active" for name in self.units), "A split role is inactive")
        # 调用 self.worker_check 完成 activate 此阶段的边界操作
        self.worker_check("--health", startup_at=self.run["startup_at"], services=self.units)
        # 调用 self.verify_frontend 完成 activate 此阶段的边界操作
        self.verify_frontend()
        # 调用 systemctl 完成 activate 此阶段的边界操作
        systemctl("enable", *self.units)
        # 保存 state 的阶段状态，供 activate 后续判断与输出复用
        state = self.run["state"]
        # 通过 state.update 维护 activate 的阶段集合，使后续成员处理基于最新状态
        state.update(
            application_version=self.run["plan"]["target_version"],
            application_commit=self.revision,
            pending_run=None,
            last_phase="completed",
            last_run=self.run["id"],
            deployed_at=now(),
            environment_sha256=self.run["environment_sha256"],
        )
        # 通过 self.run.update 维护 activate 的阶段集合，使后续成员处理基于最新状态
        self.run.update(phase="completed", completed_at=now())
        # 调用 atomic_json 完成 activate 此阶段的边界操作
        atomic_json(self.run_dir / "run.json", self.run)
        # 调用 atomic_json 完成 activate 此阶段的边界操作
        atomic_json(self.state_file, state)
        # 调用 stage_progress 完成 activate 此阶段的边界操作
        stage_progress("completed", self.run["id"])
        # 通过 print 交付 activate 的输出，使调用方或后续步骤取得结果
        print(
            ui(
                "当前版本全量部署完成；Nginx 分流需按计划手工合并。",
                "Current full deployment completed; merge the planned Nginx routing manually.",
            )
        )

    def apply(
        self,
        mode: str = "rebuild",
        *,
        reset_database: str | None = None,
        reset_redis_db: int | None = None,
        retry_run: str | None = None,
    ) -> None:
        """One no-backup full-install pipeline. A failed reset is never resumed or automatically replayed."""
        # 在 apply 继续前校验此处约束，失败即停止当前操作
        require(retry_run is None, "Beta reset has no retry/resume; use a new explicitly authorized apply")
        # Authorization is checked before lock acquisition or any journal/service/database change.
        env = read_environment(Path(self.config["environment_file"]))
        # 调用 require_reset_scope 完成 apply 此阶段的边界操作
        require_reset_scope(mode, self.db.name, int(env.get("REDIS_DB", "0")), reset_database, reset_redis_db)
        # 在 apply 继续前校验此处约束，失败即停止当前操作
        require(self.config_path is not None, "Original profile path is required")
        # 核对 self.config_path 满足 apply 的预期契约
        assert self.config_path is not None
        # 在 self.locked() 的协调范围内处理共享状态，避免未受控的并发交错
        with self.locked():
            # 经 self.preflight 取得 plan，供 apply 后续步骤使用
            plan = self.preflight(mode, reset_database=reset_database, reset_redis_db=reset_redis_db)
            # 通过 print 交付 apply 的输出，使调用方或后续步骤取得结果
            print(json.dumps(review_plan(plan), ensure_ascii=False, indent=2))
            # 保存 run_id 的阶段状态，供 apply 后续判断与输出复用
            run_id = plan["run_id"]
            # 保存 self.run_dir 的阶段状态，供 apply 后续判断与输出复用
            self.run_dir = self.state_dir / "runs" / run_id
            # 调用 self.run_dir.mkdir 完成 apply 此阶段的边界操作
            self.run_dir.mkdir(parents=True, mode=0o700)
            # 保存 self.log 的阶段状态，供 apply 后续判断与输出复用
            self.log = self.run_dir / "commands.log"
            # 保存 self.db.log 的阶段状态，供 apply 后续判断与输出复用
            self.db.log = self.log
            # 为 apply 固定 self.run 的成员与顺序，后续处理以此集合为边界
            self.run = {
                "format_version": FORMAT,
                "operation": "current-full-install",
                "id": run_id,
                "plan": plan,
                "state": {
                    "format_version": FORMAT,
                    "project_dir": str(self.repo),
                    "database_identity": plan["database_identity"],
                },
                "environment_sha256": plan["environment_parameters"]["environment_sha256"],
                "created_at": now(),
                "services_touched": False,
                "database_changed": False,
                "backup": "none",
            }
            # 调用 self.checkpoint 完成 apply 此阶段的边界操作
            self.checkpoint("planned")
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 调用 self.prepare 完成 apply 此阶段的边界操作
                self.prepare()
                # 调用 self.check_lock 完成 apply 此阶段的边界操作
                self.check_lock()
                # 调用 self.validate_checkout 完成 apply 此阶段的边界操作
                self.validate_checkout()
                # 在 apply 继续前校验此处约束，失败即停止当前操作
                require(
                    file_digest(self.config_path) == plan["profile_file_sha256"], "Profile changed during preparation"
                )
                # 在 apply 继续前校验此处约束，失败即停止当前操作
                require(
                    file_digest(Path(self.config["environment_file"])) == self.run["environment_sha256"],
                    "Environment changed during preparation",
                )
                # 在 apply 继续前校验此处约束，失败即停止当前操作
                require(
                    self.frontend_files() == plan["frontend_files"], "Frontend configuration changed during preparation"
                )
                # 在 apply 继续前校验此处约束，失败即停止当前操作
                require(
                    self.current_service_snapshot(plan["target_configuration"]) == plan["services"],
                    "Application services changed during preparation",
                )
                # 在 apply 继续前校验此处约束，失败即停止当前操作
                require(self.db.identity() == plan["database_identity"], "Database server changed during preparation")
                # 在 apply 继续前校验此处约束，失败即停止当前操作
                require(
                    self.db.fingerprint() == plan["database_schema_sha256"],
                    "Database structure changed during preparation",
                )
                # 调用 self.no_unmanaged_writers 完成 apply 此阶段的边界操作
                self.no_unmanaged_writers()
                # 保存 prepared 的阶段状态，供 apply 后续判断与输出复用
                prepared = Path(self.run["runtime"]) / "source" / APP
                # 保存 python 的阶段状态，供 apply 后续判断与输出复用
                python = Path(self.run["new_venv"]) / "bin/python"
                # 经 self.redis_probe 取得 redis_state，供 apply 后续步骤使用
                redis_state = self.redis_probe(
                    python=python, directory=prepared, expected=plan["redis"] if "run_id" in plan["redis"] else None
                )
                # 在 apply 继续前校验此处约束，失败即停止当前操作
                require(redis_state["database"] == int(env.get("REDIS_DB", "0")), "Redis selection changed")
                # 依据 mode 区分处理路径，保证 apply 只执行适用分支
                if mode == "install":
                    # 在 apply 继续前校验此处约束，失败即停止当前操作
                    require(redis_state["dbsize"] == 0, "Install requires empty Redis")
                # 调用 self.checkpoint 完成 apply 此阶段的边界操作
                self.checkpoint("stopping", services_touched=True)
                # 完成 self.stop 的资源收尾，避免 apply 结束后继续占用该资源
                self.stop()
                # 逐轮处理 plan[索引].items、plan，使 apply 按声明的范围推进
                for name, item in plan["services"].items():
                    # 依据 item 区分处理路径，保证 apply 只执行适用分支
                    if not item["missing"]:
                        # 调用 systemctl 完成 apply 此阶段的边界操作
                        systemctl("disable", name)
                # 经 persist_token_cutoff 取得 cutoff，供 apply 后续步骤使用
                cutoff = persist_token_cutoff(
                    Path(self.config["environment_file"]), expected_sha256=self.run["environment_sha256"]
                )
                # 经 file_digest 取得 self.run['environment_sha256']，供 apply 后续步骤使用
                self.run["environment_sha256"] = file_digest(Path(self.config["environment_file"]))
                # 调用 self.checkpoint 完成 apply 此阶段的边界操作
                self.checkpoint("authentication_cutoff", auth_token_not_before=cutoff)
                # 调用 self.check_lock 完成 apply 此阶段的边界操作
                self.check_lock()
                # 在 apply 继续前校验此处约束，失败即停止当前操作
                require(self.db.identity() == plan["database_identity"], "Database identity changed before reset")
                # 调用 self.checkpoint 完成 apply 此阶段的边界操作
                self.checkpoint("cleaning")
                # 经 cleanup_module(…).refresh_cleanup 取得 final_cleanup，供 apply 后续步骤使用
                final_cleanup = cleanup_module().refresh_cleanup(plan["cleanup"])
                # 调用 verify_target_secret_boundaries 完成 apply 此阶段的边界操作
                verify_target_secret_boundaries(self.repo, self.revision, final_cleanup)
                # 保存 self.run['final_cleanup'] 的阶段状态，供 apply 后续判断与输出复用
                self.run["final_cleanup"] = final_cleanup
                # 调用 atomic_json 完成 apply 此阶段的边界操作
                atomic_json(self.run_dir / "run.json", self.run)
                # 调用 cleanup_module(…).execute_cleanup 完成 apply 此阶段的边界操作
                cleanup_module().execute_cleanup(final_cleanup)
                # Artifact roots retain their identities; their old contents have intentionally been discarded.
                self.run["artifacts"] = {
                    key: {"kind": "in-place-v2", "layout": layout, "mutation_started": False}
                    for key, layout in plan["artifact_layouts"].items()
                }
                # 调用 self.install_database 完成 apply 此阶段的边界操作
                self.install_database(redis_state, prepared, python)
                # 调用 self.activate 完成 apply 此阶段的边界操作
                self.activate()
            # 捕获此处列出的异常，按该分支的规则处理失败
            except BaseException as error:
                # 调用 self.failed 完成 apply 此阶段的边界操作
                self.failed(error)
                # 终止 apply 此条失败路径，将异常交给调用方决定后续处理
                raise

    def install_database(
        self, redis_state: dict[str, Any] | None = None, prepared: Path | None = None, python: Path | None = None
    ) -> None:
        """Execute only the explicitly confirmed current full schema, never a historical increment."""
        # 在 install_database 继续前校验此处约束，失败即停止当前操作
        require(
            redis_state is not None and prepared is not None and python is not None,
            "Reset requires its explicit verified preparation context",
        )
        # 核对 redis_state、prepared、python 满足 install_database 的预期契约
        assert redis_state is not None and prepared is not None and python is not None
        # 保存 plan 的阶段状态，供 install_database 后续判断与输出复用
        plan = self.run["plan"]
        # 保存 mode 的阶段状态，供 install_database 后续判断与输出复用
        mode = plan["mode"]
        # 调用 require_reset_scope 完成 install_database 此阶段的边界操作
        require_reset_scope(mode, self.db.name, redis_state["database"], plan["reset_database"], plan["reset_redis_db"])
        # 调用 self.check_lock 完成 install_database 此阶段的边界操作
        self.check_lock()
        # 在 install_database 继续前校验此处约束，失败即停止当前操作
        require(self.db.identity() == plan["database_identity"], "Database identity changed before full initialization")
        # 调用 self.checkpoint 完成 install_database 此阶段的边界操作
        self.checkpoint("database_running", database_changed=True)
        # 依据 mode 区分处理路径，保证 install_database 只执行适用分支
        if mode == "rebuild":
            # 调用 self.redis_probe 完成 install_database 此阶段的边界操作
            self.redis_probe(python=python, directory=prepared, reset=True, expected=redis_state)
            # 调用 self.db.sql 完成 install_database 此阶段的边界操作
            self.db.sql(f"DROP DATABASE IF EXISTS `{self.db.name}`")
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 在 install_database 继续前校验此处约束，失败即停止当前操作
            require(not self.db.structure()["tables"], "Install database is no longer empty")
            # 在 install_database 继续前校验此处约束，失败即停止当前操作
            require(
                self.redis_probe(python=python, directory=prepared, expected=redis_state)["dbsize"] == 0,
                "Install Redis is no longer empty",
            )
        # 逐轮处理 此处限定的输入，使 install_database 按声明的范围推进
        for filename in ("full/initial_schema.sql", "seed/seed_data_full.sql"):
            # 调用 self.db.execute_release 完成 install_database 此阶段的边界操作
            self.db.execute_release(git_file(self.repo, self.revision, SQL + "/" + filename).decode(), self.db.name)
        # 调用 self.verify_structure 完成 install_database 此阶段的边界操作
        self.verify_structure(self.run["target_structure"], label="Current full schema")
        # 通过 self.run[索引].update 维护 install_database 的阶段集合，使后续成员处理基于最新状态
        self.run["state"].update(
            database_version=plan["target_version"],
            schema_sha256=self.db.fingerprint(),
            full_schema_baseline={"version": plan["target_version"], "sha256": plan["target_release"]["full_sha256"]},
            migrations=[],
        )
        # 调用 self.checkpoint 完成 install_database 此阶段的边界操作
        self.checkpoint("database_verified", database_verified=True)

    def current_service_snapshot(self, target: dict[str, Any]) -> dict[str, Any]:
        """Inspect only this checkout's explicitly selected source/target units, including stopped old roles."""
        # 保存 names 的阶段状态，供 current_service_snapshot 后续判断与输出复用
        names = (
            set(self.units)
            | set(self.config.get("retired_services", []))
            | set(target["api_services"] + target["poller_services"])
        )
        # 经 discover 取得 found，供 current_service_snapshot 后续步骤使用
        found = discover(self.repo)
        # 在 current_service_snapshot 继续前校验此处约束，失败即停止当前操作
        require(
            not {item["name"] for item in found} - names,
            "Unregistered application services exist; review the profile before rebuild",
        )
        # 为 current_service_snapshot 固定 result 的成员与顺序，后续处理以此集合为边界
        result: dict[str, Any] = {}
        # 逐轮处理 sorted、names，使 current_service_snapshot 按声明的范围推进
        for name in sorted(names):
            # 经 unit_info 取得 info，供 current_service_snapshot 后续步骤使用
            info = unit_info(name)
            # 依据 info.get 区分处理路径，保证 current_service_snapshot 只执行适用分支
            if info.get("LoadState") == "not-found":
                # 为 current_service_snapshot 固定 result[name] 的成员与顺序，后续处理以此集合为边界
                result[name] = {"missing": True, "active": False, "fingerprint": None}
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 在 current_service_snapshot 继续前校验此处约束，失败即停止当前操作
            require(
                info.get("LoadState") == "loaded"
                and Path(info.get("WorkingDirectory", "/")).resolve() == self.app.resolve(),
                "Service name belongs to another application or cannot be loaded: " + name,
            )
            # 在 current_service_snapshot 继续前校验此处约束，失败即停止当前操作
            require((info.get("User") or "root") == self.user, "Service runtime user differs: " + name)
            # 在 current_service_snapshot 继续前校验此处约束，失败即停止当前操作
            require(
                any(entry in info.get("ExecStart", "") for entry in SERVICE_ENTRIES.values()),
                "Unrecognized application service entry: " + name,
            )
            # 按查询约定提取 files，让后续逻辑区分空结果和实际记录
            files = re.findall(r"(\S+)\s+\(ignore_errors=(?:yes|no)\)", info.get("EnvironmentFiles", ""))
            # 在 current_service_snapshot 继续前校验此处约束，失败即停止当前操作
            require(
                files
                and all(Path(path).resolve() == Path(self.config["environment_file"]).resolve() for path in files),
                "Review the effective environment file for " + name,
            )
            # 经 read_environment 取得 environment，供 current_service_snapshot 后续步骤使用
            environment = read_environment(Path(self.config["environment_file"]))
            # 逐轮处理 shlex.split、info.get，使 current_service_snapshot 按声明的范围推进
            for item in shlex.split(info.get("Environment", "")):
                # 经 item.partition 取得 (key, _, value)，供 current_service_snapshot 后续步骤使用
                key, _, value = item.partition("=")
                # 在 current_service_snapshot 继续前校验此处约束，失败即停止当前操作
                require(
                    key in {"PYTHONUNBUFFERED", "PYTHONDONTWRITEBYTECODE", "BUSTOKEN_PROCESS_ROLE"}
                    or environment.get(key) == value,
                    "Inline service setting is not preserved in the selected environment file: " + name + "/" + key,
                )
            # 经 systemctl(…).decode 取得 special，供 current_service_snapshot 后续步骤使用
            special = systemctl(
                "show",
                "--property=LoadCredential,LoadCredentialEncrypted,SetCredential,SetCredentialEncrypted,ImportCredential,PassEnvironment,UnsetEnvironment",
                name,
            ).decode()
            # 逐轮处理 special.splitlines，使 current_service_snapshot 按声明的范围推进
            for line in special.splitlines():
                # 经 line.partition 取得 (field, _, value)，供 current_service_snapshot 后续步骤使用
                field, _, value = line.partition("=")
                # 在 current_service_snapshot 继续前校验此处约束，失败即停止当前操作
                require(
                    not value or (field == "UnsetEnvironment" and set(shlex.split(value)) <= {"BUSTOKEN_PROCESS_ROLE"}),
                    "Review credential/inherited environment directives before replacing unit: " + name + "/" + field,
                )
            # 在 current_service_snapshot 继续前校验此处约束，失败即停止当前操作
            require(
                not info.get("TriggeredBy") and info.get("KillMode") in {"control-group", "mixed"},
                "Review automatic triggers and KillMode for " + name,
            )
            # 在 current_service_snapshot 继续前校验此处约束，失败即停止当前操作
            require(info.get("ActiveState") in {"active", "inactive", "failed"}, "Service is transitioning: " + name)
            # 依据 name、target 区分处理路径，保证 current_service_snapshot 只执行适用分支
            if name in target["api_services"] + target["poller_services"]:
                # 在 current_service_snapshot 继续前校验此处约束，失败即停止当前操作
                require(
                    not info.get("DropInPaths") and info.get("FragmentPath") == "/etc/systemd/system/" + name,
                    "Target unit has custom fragments/drop-ins; choose unused target unit names: " + name,
                )
            # 按此处筛选与映射规则准备 binding，限定后续处理的数据范围
            binding = {key: value for key, value in info.items() if key not in {"MainPID", "ActiveState", "SubState"}}
            # 为 current_service_snapshot 固定 result[name] 的成员与顺序，后续处理以此集合为边界
            result[name] = {
                "missing": False,
                "active": info["ActiveState"] == "active",
                "fingerprint": digest(encode(binding)),
            }
        # 将 result 交还调用方，作为 current_service_snapshot 的处理结果
        return result

    def redis_probe(
        self,
        *,
        python: Path | None = None,
        directory: Path | None = None,
        reset: bool = False,
        expected: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Inspect/reset exactly the configured logical database; never emit credentials or key names."""
        # 固定 code 的完整文本契约，避免处理时改变原有语法或占位符
        code = """import json,os,sys
try:
 import redis
 from app.core.config import settings as s
 r=redis.Redis(host=s.REDIS_HOST,port=s.REDIS_PORT,db=s.REDIS_DB,password=s.REDIS_PASSWORD or None,socket_timeout=5,socket_connect_timeout=5)
 info=r.info('server'); cluster=r.info('cluster')
 assert not cluster.get('cluster_enabled',0)
 value={'run_id':info['run_id'],'database':s.REDIS_DB,'dbsize':r.dbsize()}
 expected=json.loads(sys.argv[1])
 if expected:
  assert value['run_id']==expected['run_id'] and value['database']==expected['database']
 if sys.argv[2]=='reset':
  assert expected
  r.flushdb(asynchronous=False)
  assert r.dbsize()==0
  value['dbsize']=0
 print(json.dumps(value)); r.close()
except Exception:
 print('Redis identity/reset validation failed; no credentials or key values are shown',file=sys.stderr)
 sys.exit(1)
"""
        # 经 self.app_command 取得 output，供 redis_probe 后续步骤使用
        output = self.app_command(
            ["-c", code, json.dumps(expected or {}), "reset" if reset else "inspect"],
            python=python,
            directory=directory,
            label="selected Redis database",
        )
        # 恢复 value 的结构化输入，后续逻辑只处理解析后的数据形状
        value: dict[str, Any] = json.loads(output.decode().splitlines()[-1])
        # 在 redis_probe 继续前校验此处约束，失败即停止当前操作
        require(isinstance(value.get("run_id"), str) and bool(value["run_id"]), "Redis server identity unavailable")
        # 将 value 交还调用方，作为 redis_probe 的处理结果
        return value


def main() -> int:
    """Current install/rebuild only; historical actions never silently become destructive operations."""
    # 明确修改模块级状态 LANGUAGE
    global LANGUAGE
    # 经 argparse.ArgumentParser 取得 language_parser，供 main 后续步骤使用
    language_parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    language_parser.add_argument("--lang", choices=("zh", "en"), default="zh")
    # 保存 LANGUAGE 的阶段状态，供 main 后续判断与输出复用
    LANGUAGE = language_parser.parse_known_args()[0].lang
    # 保存 common.LANGUAGE 的阶段状态，供 main 后续判断与输出复用
    common.LANGUAGE = LANGUAGE
    # 经 argparse.ArgumentParser 取得 parser，供 main 后续步骤使用
    parser = argparse.ArgumentParser(
        description="Current Bustoken full installation and explicit no-backup rebuild", allow_abbrev=False
    )
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("action")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--lang", choices=("zh", "en"), default="zh")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--repo", required=True, type=Path)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--config", type=Path)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--ref", default="origin/main")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--fetch", action="store_true")
    # 调用 parser.set_defaults 完成 main 此阶段的边界操作
    parser.set_defaults(mode="rebuild")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--reset-database")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--reset-redis-db", type=int)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--runner-ref", required=True, help=argparse.SUPPRESS)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--bootstrap-copy", required=True, type=Path, help=argparse.SUPPRESS)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--version-check", type=Path, help=argparse.SUPPRESS)
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 在 main 继续前校验此处约束，失败即停止当前操作
        require(sys.platform == "linux", "This entry supports Linux only")
        # 在 main 继续前校验此处约束，失败即停止当前操作
        require(
            args.action in {"inspect", "status", "plan", "apply", "health", "logs"},
            "Legacy upgrade/adopt/resume/rollback/repair commands are retired. Inspect the failed journal; a new explicit rebuild has no backup or automatic recovery",
        )
        # 在 main 继续前校验此处约束，失败即停止当前操作
        require(args.mode in {"install", "rebuild"}, "Legacy upgrade is retired; choose install or explicit rebuild")
        # 在 main 继续前校验此处约束，失败即停止当前操作
        require(
            (args.reset_database is None and args.reset_redis_db is None) or args.action in {"plan", "apply"},
            "Reset selectors apply only to plan/apply",
        )

        # 定义函数 interrupted，接收 signum, _frame
        def interrupted(signum: int, _frame: Any) -> None:
            # 终止 interrupted 此条失败路径，将异常交给调用方决定后续处理
            raise DeploymentError(f"Deployment interrupted by signal {signum}")

        # 逐轮处理 signal.SIGTERM、signal.SIGHUP，使 main 按声明的范围推进
        for signum in (signal.SIGTERM, signal.SIGHUP):
            # 调用 signal.signal 完成 main 此阶段的边界操作
            signal.signal(signum, interrupted)
        # 经 args.repo.resolve 取得 repo，供 main 后续步骤使用
        repo = args.repo.resolve()
        # 依据 args.action 区分处理路径，保证 main 只执行适用分支
        if args.action == "inspect":
            # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
            print(
                json.dumps(
                    {
                        "project_dir": str(repo),
                        "checkout_commit": git(repo, "rev-parse", "HEAD").decode().strip(),
                        "services": discover(repo),
                        "deployment_policy": "current full install or explicit rebuild; no old-data migration",
                    },
                    indent=2,
                )
            )
            # 将 此分支约定的值 交还调用方，作为 main 的处理结果
            return 0
        # 在 main 继续前校验此处约束，失败即停止当前操作
        require(args.config and args.config.is_absolute(), "Supply the original absolute --config path")
        # 经 load_config 取得 config，供 main 后续步骤使用
        config = load_config(args.config, repo)
        # 保存 checked 的阶段状态，供 main 后续判断与输出复用
        checked = None
        # 依据 args.version_check 区分处理路径，保证 main 只执行适用分支
        if args.version_check:
            # 调用 private_file 完成 main 此阶段的边界操作
            private_file(args.version_check)
            # 恢复 checked 的结构化输入，后续逻辑只处理解析后的数据形状
            checked = json.loads(args.version_check.read_text())
        # 经 ResetDeployment 取得 deploy，供 main 后续步骤使用
        deploy = ResetDeployment(
            config, repo, args.runner_ref, args.bootstrap_copy, config_path=args.config, version_check=checked
        )
        # 依据 args.action 区分处理路径，保证 main 只执行适用分支
        if args.action == "status":
            # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
            print(json.dumps(deploy.state() or {"status": "not_installed"}, indent=2))
            # 将 此分支约定的值 交还调用方，作为 main 的处理结果
            return 0
        # 依据 args.action 区分处理路径，保证 main 只执行适用分支
        if args.action == "logs":
            # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
            print(
                command(
                    [
                        "journalctl",
                        "--no-pager",
                        "-n",
                        "200",
                        *[item for name in deploy.units for item in ("-u", name)],
                    ],
                    label="application journals",
                ).decode(errors="replace")
            )
            # 将 此分支约定的值 交还调用方，作为 main 的处理结果
            return 0
        # 依据 args.action 区分处理路径，保证 main 只执行适用分支
        if args.action == "health":
            # 在 main 继续前校验此处约束，失败即停止当前操作
            require(
                set(config.get("service_roles", {}).values())
                == {"management", "gateway", "audit", "audit-consumer", "poller"},
                "Current health requires the five-role profile",
            )
            # 经 deploy.state 取得 state，供 main 后续步骤使用
            state = deploy.state()
            # 在 main 继续前校验此处约束，失败即停止当前操作
            require(
                state and state.get("application_version") and not state.get("pending_run"),
                "Application installation is incomplete",
            )
            # 核对 state 满足 main 的预期契约
            assert state is not None
            # 在 main 继续前校验此处约束，失败即停止当前操作
            require(deploy.http_ready(state["application_version"]), "Split HTTP readiness failed")
            # 调用 deploy.worker_check 完成 main 此阶段的边界操作
            deploy.worker_check("--health")
            # 调用 deploy.verify_spool 完成 main 此阶段的边界操作
            deploy.verify_spool()
            # 调用 deploy.verify_frontend 完成 main 此阶段的边界操作
            deploy.verify_frontend()
            # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
            print(json.dumps({"status": "healthy", "services": deploy.units}))
            # 将 此分支约定的值 交还调用方，作为 main 的处理结果
            return 0
        # 依据 args.action 区分处理路径，保证 main 只执行适用分支
        if args.action == "plan":
            # 经 deploy.preflight 取得 plan，供 main 后续步骤使用
            plan = deploy.preflight(args.mode, reset_database=args.reset_database, reset_redis_db=args.reset_redis_db)
            # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
            print(json.dumps(review_plan(plan), ensure_ascii=False, indent=2))
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 调用 deploy.apply 完成 main 此阶段的边界操作
            deploy.apply(args.mode, reset_database=args.reset_database, reset_redis_db=args.reset_redis_db)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (DeploymentError, KeyError, ValueError, OSError, KeyboardInterrupt) as error:
        # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
        print(ui("部署已拒绝或失败：", "Deployment refused/failed: ") + str(error), file=sys.stderr)
        # 将 此分支约定的值 交还调用方，作为 main 的处理结果
        return 1
    # 将 此分支约定的值 交还调用方，作为 main 的处理结果
    return 0


# 用 __name__ 守住此处前置约束，不满足合法路径时立即拒绝继续
if __name__ == "__main__":
    # 终止 reset_beta 此条失败路径，将异常交给调用方决定后续处理
    raise SystemExit(main())
