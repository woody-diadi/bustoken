"""Generate a recovery bundle key encryption key (KEK) at an explicit private path."""

# 模块说明：实现 generate_database_backup_key 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 argparse 依赖，使 generate_database_backup_key 使用标准接口完成其职责
import argparse

# 装配 base64 依赖，使 generate_database_backup_key 使用标准接口完成其职责
import base64

# 装配 UTC, datetime 依赖，使 generate_database_backup_key 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 hashlib 依赖，使 generate_database_backup_key 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 generate_database_backup_key 使用标准接口完成其职责
import json

# 装配 os 依赖，使 generate_database_backup_key 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 generate_database_backup_key 使用标准接口完成其职责
from pathlib import Path

# 装配 secrets 依赖，使 generate_database_backup_key 使用标准接口完成其职责
import secrets

# 装配 sys 依赖，使 generate_database_backup_key 使用标准接口完成其职责
import sys


# 准备 PROJECT_ROOT，作为当前流程的中间状态或输出数据。
PROJECT_ROOT = Path(__file__).resolve().parents[1]
# 根据 str(PROJECT_ROOT) not in sys.path 选择对应业务分支。
if str(PROJECT_ROOT) not in sys.path:
    # 调用 insert 完成当前阶段的外部交互或状态处理。
    sys.path.insert(0, str(PROJECT_ROOT))

# 复用共享边界 tools.database_backup，避免在本模块复制其规则
from tools.database_backup import (  # noqa: E402
    BACKUP_KEY_METADATA_FORMAT,
    LOCAL_SECRET_ROOT,
    BackupSecurityError,
    _is_within,
    _validate_key_id,
    backup_key_metadata_path,
)


# 业务意图：校验 方法 _validate_output_path 负责的输入或发布约束，并在不满足时报告失败。
def _validate_output_path(output: str | Path) -> Path:
    """校验 方法 _validate_output_path 负责的输入或发布约束，并在不满足时报告失败。"""
    # 调用 expanduser 获取 candidate，供后续业务分支继续处理。
    candidate = Path(output).expanduser()
    # 调用 Path 获取 lexical，供后续业务分支继续处理。
    lexical = Path(os.path.abspath(candidate))
    # 根据 candidate.is_symlink() 选择对应业务分支。
    if candidate.is_symlink():
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError("key output must not be a symbolic link")

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 resolve 获取 resolved，供后续业务分支继续处理。
        resolved = candidate.resolve(strict=False)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except OSError as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError("key output path is not accessible") from exc

    # 调用 resolve 获取 workspace，供后续业务分支继续处理。
    workspace = PROJECT_ROOT.resolve()
    # 调用 resolve 获取 local_secret_root，供后续业务分支继续处理。
    local_secret_root = LOCAL_SECRET_ROOT.resolve()
    # 准备 in_workspace，作为当前流程的中间状态或输出数据。
    in_workspace = _is_within(lexical, workspace) or _is_within(
        resolved,
        workspace,
    )
    # 准备 in_local_secret_root，作为当前流程的中间状态或输出数据。
    in_local_secret_root = _is_within(lexical, local_secret_root) and _is_within(
        resolved,
        local_secret_root,
    )
    # 根据 in_workspace and (not in_local_secret_root) 选择对应业务分支。
    if in_workspace and not in_local_secret_root:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError("key output must live outside Git or under ignored var/secrets")

    # 调用 mkdir 完成当前阶段的外部交互或状态处理。
    resolved.parent.mkdir(parents=True, exist_ok=True)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 resolve 获取 resolved_parent，供后续业务分支继续处理。
        resolved_parent = resolved.parent.resolve(strict=True)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except OSError as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError("key output parent is not accessible") from exc
    # 准备 resolved，作为当前流程的中间状态或输出数据。
    resolved = resolved_parent / resolved.name

    # Recheck after creating the parent so a path race cannot redirect the
    # secret into a tracked workspace directory.
    in_workspace = _is_within(lexical, workspace) or _is_within(
        resolved,
        workspace,
    )
    # 准备 in_local_secret_root，作为当前流程的中间状态或输出数据。
    in_local_secret_root = _is_within(lexical, local_secret_root) and _is_within(
        resolved,
        local_secret_root,
    )
    # 根据 in_workspace and (not in_local_secret_root) 选择对应业务分支。
    if in_workspace and not in_local_secret_root:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError("key output must live outside Git or under ignored var/secrets")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return resolved


# 业务意图：为维护工具提供 方法 _exclusive_write 的输入处理、校验或结果生成。
def _exclusive_write(path: Path, content: bytes) -> None:
    """为维护工具提供 方法 _exclusive_write 的输入处理、校验或结果生成。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 open 获取 descriptor，供后续业务分支继续处理。
        descriptor = os.open(
            path,
            os.O_CREAT | os.O_EXCL | os.O_WRONLY,
            0o600,
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except FileExistsError as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError(f"refusing to overwrite existing file: {path}") from exc
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with os.fdopen(descriptor, "wb", closefd=True) as output:
            # 调用 write 完成当前阶段的外部交互或状态处理。
            output.write(content)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            output.flush()
            # 调用 fsync 完成当前阶段的外部交互或状态处理。
            os.fsync(output.fileno())
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BaseException:
        # 调用 unlink 完成当前阶段的外部交互或状态处理。
        path.unlink(missing_ok=True)
        # 显式终止当前流程并向上层传递可识别的错误。
        raise


# 业务意图：Exclusively create a random base64 key file and non-secret sidecar.
def generate_key_file(
    output: str | Path,
    *,
    key_id: str | None = None,
) -> dict[str, str]:
    """Exclusively create a random base64 key file and non-secret sidecar."""

    # 调用 _validate_output_path 获取 path，供后续业务分支继续处理。
    path = _validate_output_path(output)
    # 调用 backup_key_metadata_path 获取 metadata_path，供后续业务分支继续处理。
    metadata_path = backup_key_metadata_path(path)
    # 根据 path.exists() or metadata_path.exists() 选择对应业务分支。
    if path.exists() or metadata_path.exists():
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError("refusing to overwrite an existing key or metadata")

    # 调用 token_bytes 获取 material，供后续业务分支继续处理。
    material = secrets.token_bytes(32)
    # 调用 hexdigest 获取 digest，供后续业务分支继续处理。
    digest = hashlib.sha256(material).hexdigest()
    # 调用 _validate_key_id 获取 resolved_key_id，供后续业务分支继续处理。
    resolved_key_id = _validate_key_id(key_id or f"backup-kek-sha256-{digest[:20]}")
    # 准备 encoded，作为当前流程的中间状态或输出数据。
    encoded = base64.b64encode(material) + b"\n"
    # 准备 metadata，作为当前流程的中间状态或输出数据。
    metadata = {
        "format": BACKUP_KEY_METADATA_FORMAT,
        "key_id": resolved_key_id,
        "key_sha256": digest,
        "created_at": datetime.now(UTC).isoformat(timespec="microseconds"),
    }

    # 准备 key_created，作为当前流程的中间状态或输出数据。
    key_created = False
    # 准备 metadata_created，作为当前流程的中间状态或输出数据。
    metadata_created = False
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _exclusive_write 完成当前阶段的外部交互或状态处理。
        _exclusive_write(path, encoded)
        # 准备 key_created，作为当前流程的中间状态或输出数据。
        key_created = True
        # 调用 _exclusive_write 完成当前阶段的外部交互或状态处理。
        _exclusive_write(
            metadata_path,
            (
                json.dumps(
                    metadata,
                    ensure_ascii=False,
                    indent=2,
                    sort_keys=True,
                )
                + "\n"
            ).encode("utf-8"),
        )
        # 准备 metadata_created，作为当前流程的中间状态或输出数据。
        metadata_created = True
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BaseException:
        # 根据 metadata_created 选择对应业务分支。
        if metadata_created:
            # 调用 unlink 完成当前阶段的外部交互或状态处理。
            metadata_path.unlink(missing_ok=True)
        # 根据 key_created 选择对应业务分支。
        if key_created:
            # 调用 unlink 完成当前阶段的外部交互或状态处理。
            path.unlink(missing_ok=True)
        # 显式终止当前流程并向上层传递可识别的错误。
        raise
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "key_file": str(path),
        "metadata_file": str(metadata_path),
        "key_id": resolved_key_id,
    }


# 业务意图：解析或读取 方法 _parse_args 所需的输入，并整理为后续校验使用的值。
def _parse_args() -> argparse.Namespace:
    """解析或读取 方法 _parse_args 所需的输入，并整理为后续校验使用的值。"""
    # 调用 ArgumentParser 获取 parser，供后续业务分支继续处理。
    parser = argparse.ArgumentParser(description=__doc__)
    # 调用 add_argument 完成当前阶段的外部交互或状态处理。
    parser.add_argument(
        "--output",
        required=True,
        help="private output file (must not already exist)",
    )
    # 调用 add_argument 完成当前阶段的外部交互或状态处理。
    parser.add_argument(
        "--key-id",
        help="optional non-secret operational identifier",
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return parser.parse_args()


# 业务意图：执行 方法 main 对应的维护工具入口，处理输入并报告结果。
def main() -> int:
    """执行 方法 main 对应的维护工具入口，处理输入并报告结果。"""
    # 调用 _parse_args 获取 args，供后续业务分支继续处理。
    args = _parse_args()
    # 调用 generate_key_file 获取 result，供后续业务分支继续处理。
    result = generate_key_file(args.output, key_id=args.key_id)
    # 调用 print 完成当前阶段的外部交互或状态处理。
    print(json.dumps(result, ensure_ascii=False, indent=2))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return 0


# 根据 __name__ == '__main__' 选择对应业务分支。
if __name__ == "__main__":
    # 显式终止当前流程并向上层传递可识别的错误。
    raise SystemExit(main())
