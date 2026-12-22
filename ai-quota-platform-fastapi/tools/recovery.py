"""Backup, verify and restore complete recovery bundles using explicit plans."""

from __future__ import annotations

# 装配 argparse 依赖，使 recovery 使用标准接口完成其职责
import argparse

# 装配 json 依赖，使 recovery 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 recovery 使用标准接口完成其职责
from pathlib import Path

# 装配 sys 依赖，使 recovery 使用标准接口完成其职责
import sys

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import ValidationError

# 复用共享边界 tools.database_backup，避免在本模块复制其规则
from tools.database_backup import BackupSecurityError, load_backup_key

# 复用共享边界 tools.recovery_bundle，避免在本模块复制其规则
from tools.recovery_bundle import create_bundle, restore_bundle, verify_bundle

# 复用共享边界 tools.recovery_plan，避免在本模块复制其规则
from tools.recovery_plan import BackupPlan, RestorePlan, read_metadata


def main(argv: list[str] | None = None) -> int:
    """Execute one explicit operation and emit only non-secret structured evidence."""
    # Backup and restore have separate acknowledgments; verify has no database side effects.
    parser = argparse.ArgumentParser(description=__doc__)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("operation", choices=("backup", "verify", "restore"))
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--plan", type=Path, required=True)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--backup-key-file", type=Path)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--backup-dir", type=Path)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--confirm-quiesced")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--confirm-target")
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args(argv)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 load_backup_key 取得 key，供 main 后续步骤使用
        key = load_backup_key(args.backup_key_file)
        # 经 read_metadata 取得 value，供 main 后续步骤使用
        value = read_metadata(args.plan)
        # 依据 args.operation 区分处理路径，保证 main 只执行适用分支
        if args.operation == "backup":
            # 经 create_bundle 取得 result，供 main 后续步骤使用
            result = create_bundle(BackupPlan.model_validate(value), key, confirm_quiesced=args.confirm_quiesced or "")
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 用 args.backup_dir 守住此处前置约束，不满足合法路径时立即拒绝继续
            if args.backup_dir is None:
                # 终止 main 此条失败路径，将异常交给调用方决定后续处理
                raise BackupSecurityError("--backup-dir is required")
            # 恢复 plan 的结构化输入，后续逻辑只处理解析后的数据形状
            plan = RestorePlan.model_validate(value)
            # 依据 args.operation 区分处理路径，保证 main 只执行适用分支
            if args.operation == "verify":
                # 经 verify_bundle 取得 manifest，供 main 后续步骤使用
                manifest = verify_bundle(args.backup_dir, key, plan.secret_files)
                # 为 main 固定 result 的成员与顺序，后续处理以此集合为边界
                result = {
                    "status": "backup_and_recovery_secrets_verified",
                    "database": manifest["database"],
                    "backup_started_at": manifest["started_at"],
                    "omissions": manifest["omissions"],
                }
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 经 restore_bundle 取得 result，供 main 后续步骤使用
                result = restore_bundle(
                    args.backup_dir,
                    key,
                    plan,
                    confirm_target=args.confirm_target or "",
                )
        # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
        print(json.dumps(result, ensure_ascii=False, indent=2))
        # 将 此分支约定的值 交还调用方，作为 main 的处理结果
        return 0
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception as exc:
        # Database driver/SQL errors may contain source data; never echo their raw messages or traceback.
        message = (
            str(exc) if isinstance(exc, BackupSecurityError) else "operation failed; inspect the private target safely"
        )
        # 依据 isinstance、exc、ValidationError 区分处理路径，保证 main 只执行适用分支
        if isinstance(exc, ValidationError):
            # 保存 message 的阶段状态，供 main 后续判断与输出复用
            message = "invalid recovery plan; check field names, required values and absolute paths"
        # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
        print(json.dumps({"status": "failed", "error_type": type(exc).__name__, "message": message}), file=sys.stderr)
        # 将 此分支约定的值 交还调用方，作为 main 的处理结果
        return 1


# 用 __name__ 守住此处前置约束，不满足合法路径时立即拒绝继续
if __name__ == "__main__":
    # Module execution is explicit; importing tools cannot start a backup or mutate a database.
    raise SystemExit(main())
