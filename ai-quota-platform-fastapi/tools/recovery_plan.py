"""Typed recovery plans and filesystem boundaries for offline backup tools."""

# Plans contain locations and environment-variable names; secret values stay in external files.
from __future__ import annotations

# 装配 Mapping 依赖，使 recovery_plan 使用标准接口完成其职责
from collections.abc import Mapping

# 装配 hashlib 依赖，使 recovery_plan 使用标准接口完成其职责
import hashlib

# 装配 hmac 依赖，使 recovery_plan 使用标准接口完成其职责
import hmac

# 装配 json 依赖，使 recovery_plan 使用标准接口完成其职责
import json

# 装配 os 依赖，使 recovery_plan 使用标准接口完成其职责
import os

# 装配 Path, PurePosixPath 依赖，使 recovery_plan 使用标准接口完成其职责
from pathlib import Path, PurePosixPath

# 装配 re 依赖，使 recovery_plan 使用标准接口完成其职责
import re

# 装配 Any, Literal 依赖，使 recovery_plan 使用标准接口完成其职责
from typing import Any, Literal

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, ConfigDict, Field, model_validator

# 复用共享边界 tools.database_backup，避免在本模块复制其规则
from tools.database_backup import PROJECT_ROOT, BackupKey, BackupSecurityError, MySQLConnection


# Bound metadata independently of database/file sizes; bulk payloads are always streamed.
MAX_METADATA_BYTES = 16 * 1024 * 1024
# 保存 MAX_FILES 的阶段状态，供 recovery_plan 后续判断与输出复用
MAX_FILES = 100000
# 经 frozenset 取得 RESOURCE_NAMES，供 recovery_plan 后续步骤使用
RESOURCE_NAMES = frozenset(
    {"brand_assets", "request_audit_spool", "archives", "audit_checkpoints", "bill_originals", "deployment_config"}
)
# 经 re.compile 取得 LABEL，供 recovery_plan 后续步骤使用
LABEL = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


class StrictModel(BaseModel):
    """Reject misspelled or silently ignored operational settings."""

    # Explicit plans must not silently fall back after a configuration typo.
    model_config = ConfigDict(extra="forbid")


class Endpoint(StrictModel):
    """A MySQL endpoint whose password is resolved only at execution time."""

    # Source and target configurations are separate objects and never mutate app settings.
    host: str = Field(min_length=1)
    # 经 Field 取得 port，供 recovery_plan 后续步骤使用
    port: int = Field(ge=1, le=65535)
    # 经 Field 取得 user，供 recovery_plan 后续步骤使用
    user: str = Field(min_length=1)
    # 经 Field 取得 database，供 recovery_plan 后续步骤使用
    database: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
    # 经 Field 取得 password_env，供 recovery_plan 后续步骤使用
    password_env: str = Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
    # 远程数据库必须验证服务端证书身份，避免备份数据经明文网络传输。
    ssl_ca: Path | None = None

    def connection(self) -> MySQLConnection:
        """Resolve the explicitly named credential without printing its value."""
        # A missing variable differs from an intentionally empty local test password.
        if self.password_env not in os.environ:
            # 终止 connection 此条失败路径，将异常交给调用方决定后续处理
            raise BackupSecurityError("database password environment variable is missing")
        # 用 self.host、self.ssl_ca 守住此处前置约束，不满足合法路径时立即拒绝继续
        if self.host not in {"127.0.0.1", "::1", "localhost"} and self.ssl_ca is None:
            # 终止 connection 此条失败路径，将异常交给调用方决定后续处理
            raise BackupSecurityError("remote MySQL endpoints require ssl_ca with verified server identity")
        # 保存 ca 的阶段状态，供 connection 后续判断与输出复用
        ca = str(safe_path(self.ssl_ca, must_exist=True)) if self.ssl_ca is not None else None
        # 将 MySQLConnection、self.host、self.port、self.user、ca 交还调用方，作为 connection 的处理结果
        return MySQLConnection(self.host, self.port, self.user, os.environ[self.password_env], ca)


class Resource(StrictModel):
    """An included directory or an explicitly recorded reason for absence."""

    # Omission is reviewable, including features not enabled in the deployment.
    path: Path | None = None
    # 保存 omitted_reason 的阶段状态，供 recovery_plan 后续判断与输出复用
    omitted_reason: str | None = None

    @model_validator(mode="after")
    def validate_choice(self) -> Resource:
        """Require exactly one of an absolute directory and a meaningful omission."""
        # Missing directories must never be interpreted as empty successful backups.
        if (self.path is None) == (not self.omitted_reason):
            # 终止 validate_choice 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("resource needs either path or omitted_reason")
        # 依据 self.path 区分处理路径，保证 validate_choice 只执行适用分支
        if self.path is not None:
            # 调用 safe_path 完成 validate_choice 此阶段的边界操作
            safe_path(self.path, must_exist=True)
            # 用 self.path.is_dir 守住此处前置约束，不满足合法路径时立即拒绝继续
            if not self.path.is_dir():
                # 终止 validate_choice 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("resource path must be a directory")
        # 将 self 交还调用方，作为 validate_choice 的处理结果
        return self


class SecretCopy(StrictModel):
    """Separately held runtime secret material and its recovery copy."""

    # Neither file is packed into the ordinary data backup.
    source: Path
    # 固定 recovery_copy 的字段类型边界，供构造与后续校验保持一致
    recovery_copy: Path


class BackupPlan(StrictModel):
    """The explicit material scope for a maintenance-window backup."""

    # Revision identifies matching application code; SQL structure is fingerprinted separately.
    format: Literal["bustoken-backup-plan/v1"]
    # 固定 source 的字段类型边界，供构造与后续校验保持一致
    source: Endpoint
    # 固定 output_directory 的字段类型边界，供构造与后续校验保持一致
    output_directory: Path
    # 固定 backup_key_recovery_file 的字段类型边界，供构造与后续校验保持一致
    backup_key_recovery_file: Path
    # 经 Field 取得 code_revision，供 recovery_plan 后续步骤使用
    code_revision: str = Field(pattern=r"^[0-9a-f]{40}$")
    # 固定 resources 的字段类型边界，供构造与后续校验保持一致
    resources: dict[str, Resource]
    # 固定 secrets 的字段类型边界，供构造与后续校验保持一致
    secrets: dict[str, SecretCopy]
    # 经 Field 取得 max_total_bytes，供 recovery_plan 后续步骤使用
    max_total_bytes: int = Field(default=512 * 1024**3, ge=1024)

    @model_validator(mode="after")
    def validate_scope(self) -> BackupPlan:
        """Require every material category and a separately held runtime configuration."""
        # The effective environment captures historical pepper/signing versions, not just active ones.
        if set(self.resources) != RESOURCE_NAMES:
            # 终止 validate_scope 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("all six resource categories must be declared")
        # 用 self.secrets、any、x、LABEL.fullmatch 守住此处前置约束，不满足合法路径时立即拒绝继续
        if "application_env" not in self.secrets or any(not LABEL.fullmatch(x) for x in self.secrets):
            # 终止 validate_scope 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("secrets must include application_env and use safe labels")
        # 调用 safe_path 完成 validate_scope 此阶段的边界操作
        safe_path(self.output_directory, must_exist=True)
        # 用 self.output_directory.is_dir 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not self.output_directory.is_dir():
            # 终止 validate_scope 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("backup output must be a pre-provisioned directory")
        # 将 self 交还调用方，作为 validate_scope 的处理结果
        return self


class RestorePlan(StrictModel):
    """An independently provisioned endpoint and a new, unpublished file destination."""

    # Requiring the server UUID stops host aliases or a stale connection file selecting the source.
    format: Literal["bustoken-restore-plan/v1"]
    # 固定 target 的字段类型边界，供构造与后续校验保持一致
    target: Endpoint
    # 经 Field 取得 expected_server_uuid，供 recovery_plan 后续步骤使用
    expected_server_uuid: str = Field(pattern=r"^[0-9a-fA-F-]{36}$")
    # 固定 destination_directory 的字段类型边界，供构造与后续校验保持一致
    destination_directory: Path
    # 固定 secret_files 的字段类型边界，供构造与后续校验保持一致
    secret_files: dict[str, Path]


def safe_path(path: Path, *, must_exist: bool) -> Path:
    """Reject relative paths, symlinks and Windows junctions in every path component."""
    # Filesystem redirects must not escape the operator's reviewed location.
    if not path.is_absolute():
        # 终止 safe_path 此条失败路径，将异常交给调用方决定后续处理
        raise BackupSecurityError("an absolute filesystem path is required")
    # 逐轮处理 path、path.parents，使 safe_path 按声明的范围推进
    for component in (path, *path.parents):
        # 用 component.is_symlink、component.is_junction 守住此处前置约束，不满足合法路径时立即拒绝继续
        if component.is_symlink() or component.is_junction():
            # 终止 safe_path 此条失败路径，将异常交给调用方决定后续处理
            raise BackupSecurityError("symlinks and junctions are not permitted")
    # 经 path.resolve 取得 resolved，供 safe_path 后续步骤使用
    resolved = path.resolve(strict=must_exist)
    # 用 must_exist、resolved.is_file、resolved.is_dir 守住此处前置约束，不满足合法路径时立即拒绝继续
    if must_exist and not (resolved.is_file() or resolved.is_dir()):
        # 终止 safe_path 此条失败路径，将异常交给调用方决定后续处理
        raise BackupSecurityError("only regular files and directories are supported")
    # 将 resolved 交还调用方，作为 safe_path 的处理结果
    return resolved


def disjoint(left: Path, right: Path) -> bool:
    """Return whether locations cannot contain or overwrite one another."""
    # Path containment works for both Windows and POSIX after resolution.
    return not (left.is_relative_to(right) or right.is_relative_to(left))


def require_external(path: Path) -> None:
    """Keep production artifacts outside the full repository and public upload tree."""
    # The Git root is one level above the backend; its siblings are also source-controlled.
    if not disjoint(path, PROJECT_ROOT.parent.resolve()):
        # 终止 require_external 此条失败路径，将异常交给调用方决定后续处理
        raise BackupSecurityError("production backup/restore directory must be outside the repository")


def portable_relative(value: str) -> PurePosixPath:
    """Accept only portable regular-file relative names, never drives or path traversal."""
    # Windows device names, ADS, trailing dots and case aliases need explicit rejection.
    path = PurePosixPath(value)
    # 用 value、path.is_absolute、str 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not value or path.is_absolute() or str(path) != value:
        # 终止 portable_relative 此条失败路径，将异常交给调用方决定后续处理
        raise BackupSecurityError("invalid relative file path")
    # 逐轮处理 path.parts，使 portable_relative 按声明的范围推进
    for part in path.parts:
        # 用 part、any、part.endswith、c 守住此处前置约束，不满足合法路径时立即拒绝继续
        if part in {".", ".."} or any(c in part for c in '\\:*?"<>|') or part.endswith((" ", ".")):
            # 终止 portable_relative 此条失败路径，将异常交给调用方决定后续处理
            raise BackupSecurityError("unsafe relative file path")
        # 用 any、re.fullmatch、part、c、ord 守住此处前置约束，不满足合法路径时立即拒绝继续
        if any(ord(c) < 32 for c in part) or re.fullmatch(
            r"(?i)(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\..*)?", part
        ):
            # 终止 portable_relative 此条失败路径，将异常交给调用方决定后续处理
            raise BackupSecurityError("nonportable relative file path")
    # 将 path 交还调用方，作为 portable_relative 的处理结果
    return path


def read_metadata(path: Path) -> dict[str, Any]:
    """Read bounded object metadata without accepting duplicate JSON members."""

    # Duplicate fields can make a reviewer and the parser interpret a plan differently.
    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        # 为 unique 固定 result 的成员与顺序，后续处理以此集合为边界
        result: dict[str, Any] = {}
        # 逐轮处理 pairs，使 unique 按声明的范围推进
        for name, value in pairs:
            # 用 name、result 守住此处前置约束，不满足合法路径时立即拒绝继续
            if name in result:
                # 终止 unique 此条失败路径，将异常交给调用方决定后续处理
                raise BackupSecurityError("duplicate JSON member")
            # 保存 result[name] 的阶段状态，供 unique 后续判断与输出复用
            result[name] = value
        # 将 result 交还调用方，作为 unique 的处理结果
        return result

    # Read one byte beyond the cap rather than trusting stat alone.
    with safe_path(path, must_exist=True).open("rb") as source:
        # 保存 payload 的本次读取快照，后续校验以同一份输入为准
        payload = source.read(MAX_METADATA_BYTES + 1)
    # 用 MAX_METADATA_BYTES、len、payload 守住此处前置约束，不满足合法路径时立即拒绝继续
    if len(payload) > MAX_METADATA_BYTES:
        # 终止 read_metadata 此条失败路径，将异常交给调用方决定后续处理
        raise BackupSecurityError("metadata size limit exceeded")
    # 恢复 value 的结构化输入，后续逻辑只处理解析后的数据形状
    value = json.loads(payload, object_pairs_hook=unique)
    # 用 isinstance、value、dict 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(value, dict):
        # 终止 read_metadata 此条失败路径，将异常交给调用方决定后续处理
        raise BackupSecurityError("metadata must be an object")
    # 将 value 交还调用方，作为 read_metadata 的处理结果
    return value


def canonical(value: Mapping[str, Any]) -> bytes:
    """Encode signed metadata deterministically without leaking runtime objects."""
    # Strict JSON excludes NaN/Infinity and accidental non-JSON values.
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def secret_fingerprint(path: Path, key: BackupKey) -> str:
    """Compare external secret copies using a domain-separated keyed fingerprint."""
    # A keyed digest avoids publishing an offline dictionary-checking oracle for weak secret files.
    digest = hmac.new(key.material, b"bustoken-recovery-secret/v1\0", hashlib.sha256)
    # 保存 total 的阶段状态，供 secret_fingerprint 后续判断与输出复用
    total = 0
    # 把资源使用限定在 safe_path(path, must_exist=True).open('rb') 内，退出时交还上下文管理器收尾
    with safe_path(path, must_exist=True).open("rb") as source:
        # 逐轮处理 chunk、source.read，使 secret_fingerprint 按声明的范围推进
        while chunk := source.read(1024 * 1024):
            # 推进 total 的累计状态，让后续判定包含本轮处理结果
            total += len(chunk)
            # 用 total、MAX_METADATA_BYTES 守住此处前置约束，不满足合法路径时立即拒绝继续
            if total > MAX_METADATA_BYTES:
                # 终止 secret_fingerprint 此条失败路径，将异常交给调用方决定后续处理
                raise BackupSecurityError("secret file is unexpectedly large")
            # 通过 digest.update 维护 secret_fingerprint 的阶段集合，使后续成员处理基于最新状态
            digest.update(chunk)
    # 将 digest.hexdigest 交还调用方，作为 secret_fingerprint 的处理结果
    return digest.hexdigest()


def validate_secret_copies(plan: BackupPlan, key: BackupKey) -> dict[str, str]:
    """Verify separately held recovery material before reading database data."""
    # Both copies must be outside backup output; aliases/hard links are not independent copies.
    result = {}
    # 经 plan.output_directory.resolve 取得 output，供 validate_secret_copies 后续步骤使用
    output = plan.output_directory.resolve()
    # 逐轮处理 plan.secrets.items，使 validate_secret_copies 按声明的范围推进
    for label, item in plan.secrets.items():
        # 经 safe_path 取得 source，供 validate_secret_copies 后续步骤使用
        source = safe_path(item.source, must_exist=True)
        # 经 safe_path 取得 copy，供 validate_secret_copies 后续步骤使用
        copy = safe_path(item.recovery_copy, must_exist=True)
        # 用 source.samefile、copy、disjoint、output 守住此处前置约束，不满足合法路径时立即拒绝继续
        if source.samefile(copy) or not disjoint(source, output) or not disjoint(copy, output):
            # 终止 validate_secret_copies 此条失败路径，将异常交给调用方决定后续处理
            raise BackupSecurityError("secret recovery copies must be separate from source and backup output")
        # 经 secret_fingerprint 取得 fingerprint，供 validate_secret_copies 后续步骤使用
        fingerprint = secret_fingerprint(source, key)
        # 用 hmac.compare_digest、fingerprint、secret_fingerprint、copy、key 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not hmac.compare_digest(fingerprint, secret_fingerprint(copy, key)):
            # 终止 validate_secret_copies 此条失败路径，将异常交给调用方决定后续处理
            raise BackupSecurityError("external secret recovery copy does not match")
        # 保存 result[label] 的阶段状态，供 validate_secret_copies 后续判断与输出复用
        result[label] = fingerprint
    # 将 result 交还调用方，作为 validate_secret_copies 的处理结果
    return result
