"""Verify or extract records from manifest-backed V2 cold archive files."""

# 模块说明：实现 archive_tool 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 argparse 依赖，使 archive_tool 使用标准接口完成其职责
import argparse

# 装配 hashlib 依赖，使 archive_tool 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 archive_tool 使用标准接口完成其职责
import json

# 装配 os 依赖，使 archive_tool 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 archive_tool 使用标准接口完成其职责
from pathlib import Path

# 装配 sys 依赖，使 archive_tool 使用标准接口完成其职责
import sys

# 装配 Any 依赖，使 archive_tool 使用标准接口完成其职责
from typing import Any

# 装配 uuid4 依赖，使 archive_tool 使用标准接口完成其职责
from uuid import uuid4


# 准备 PROJECT_ROOT，作为当前流程的中间状态或输出数据。
PROJECT_ROOT = Path(__file__).resolve().parents[1]
# 根据 str(PROJECT_ROOT) not in sys.path 选择对应业务分支。
if str(PROJECT_ROOT) not in sys.path:
    # 调用 insert 完成当前阶段的外部交互或状态处理。
    sys.path.insert(0, str(PROJECT_ROOT))

# 复用共享边界 app.domains.archival.runtime，避免在本模块复制其规则
from app.domains.archival.runtime import verify_cold_payload  # noqa: E402


# 业务意图：为维护工具提供 方法 _digest 的输入处理、校验或结果生成。
def _digest(value: str | None) -> bytes | None:
    """为维护工具提供 方法 _digest 的输入处理、校验或结果生成。"""
    # 根据 value is None 选择对应业务分支。
    if value is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 fromhex 获取 digest，供后续业务分支继续处理。
        digest = bytes.fromhex(value)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise SystemExit("checksum must be hexadecimal") from exc
    # 根据 len(digest) != 32 选择对应业务分支。
    if len(digest) != 32:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise SystemExit("checksum must contain exactly 32 bytes")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return digest


# 业务意图：为维护工具提供 方法 inspect_archive 的输入处理、校验或结果生成。
def inspect_archive(
    path: Path,
    *,
    expected_file_sha256: bytes | None = None,
    expected_content_sha256: bytes | None = None,
) -> tuple[bytes, list[dict[str, Any]]]:
    """为维护工具提供 方法 inspect_archive 的输入处理、校验或结果生成。"""
    # 调用 read_bytes 获取 stored，供后续业务分支继续处理。
    stored = path.read_bytes()
    # 调用 verify_cold_payload 获取 records，供后续业务分支继续处理。
    records = verify_cold_payload(
        stored,
        expected_file_sha256=expected_file_sha256,
        expected_content_sha256=expected_content_sha256,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return stored, records


# 业务意图：按 方法 _write_private_text 的工具约定输出或保存校验结果。
def _write_private_text(path: Path, value: str, *, force: bool) -> None:
    """按 方法 _write_private_text 的工具约定输出或保存校验结果。"""
    # 调用 mkdir 完成当前阶段的外部交互或状态处理。
    path.parent.mkdir(parents=True, exist_ok=True)
    # 调用 encode 获取 encoded，供后续业务分支继续处理。
    encoded = value.encode("utf-8")
    # 根据 not force 选择对应业务分支。
    if not force:
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 open 获取 descriptor，供后续业务分支继续处理。
            descriptor = os.open(
                path,
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o600,
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except FileExistsError:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SystemExit(f"output already exists: {path}; pass --force to replace it") from None
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with os.fdopen(descriptor, "wb") as handle:
            # 调用 write 完成当前阶段的外部交互或状态处理。
            handle.write(encoded)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            handle.flush()
            # 调用 fsync 完成当前阶段的外部交互或状态处理。
            os.fsync(handle.fileno())
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return

    # 调用 with_name 获取 temporary，供后续业务分支继续处理。
    temporary = path.with_name(f".{path.name}.{os.getpid()}.{uuid4().hex}.tmp")
    # 调用 open 获取 descriptor，供后续业务分支继续处理。
    descriptor = os.open(
        temporary,
        os.O_CREAT | os.O_EXCL | os.O_WRONLY,
        0o600,
    )
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with os.fdopen(descriptor, "wb") as handle:
            # 调用 write 完成当前阶段的外部交互或状态处理。
            handle.write(encoded)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            handle.flush()
            # 调用 fsync 完成当前阶段的外部交互或状态处理。
            os.fsync(handle.fileno())
        # 调用 replace 完成当前阶段的外部交互或状态处理。
        os.replace(temporary, path)
        # 调用 chmod 完成当前阶段的外部交互或状态处理。
        os.chmod(path, 0o600)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception:
        # 调用 unlink 完成当前阶段的外部交互或状态处理。
        temporary.unlink(missing_ok=True)
        # 显式终止当前流程并向上层传递可识别的错误。
        raise


# 业务意图：解析或读取 方法 _parser 所需的输入，并整理为后续校验使用的值。
def _parser() -> argparse.ArgumentParser:
    """解析或读取 方法 _parser 所需的输入，并整理为后续校验使用的值。"""
    # 调用 ArgumentParser 获取 parser，供后续业务分支继续处理。
    parser = argparse.ArgumentParser(
        description="Verify and inspect Bustoken V2 NDJSON gzip archives.",
    )
    # 调用 add_subparsers 获取 subparsers，供后续业务分支继续处理。
    subparsers = parser.add_subparsers(dest="command", required=True)
    # 遍历 ('verify', 'extract')，逐项执行当前集合的处理逻辑。
    for command in ("verify", "extract"):
        # 调用 add_parser 获取 child，供后续业务分支继续处理。
        child = subparsers.add_parser(command)
        # 调用 add_argument 完成当前阶段的外部交互或状态处理。
        child.add_argument("path", type=Path)
        # 调用 add_argument 完成当前阶段的外部交互或状态处理。
        child.add_argument("--file-sha256")
        # 调用 add_argument 完成当前阶段的外部交互或状态处理。
        child.add_argument("--content-sha256")
        # 根据 command == 'extract' 选择对应业务分支。
        if command == "extract":
            # 调用 add_argument 完成当前阶段的外部交互或状态处理。
            child.add_argument("--record-id", type=int, required=True)
            # 调用 add_argument 完成当前阶段的外部交互或状态处理。
            child.add_argument("--output", type=Path)
            # 调用 add_argument 完成当前阶段的外部交互或状态处理。
            child.add_argument("--force", action="store_true")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return parser


# 业务意图：执行 方法 main 对应的维护工具入口，处理输入并报告结果。
def main() -> int:
    """执行 方法 main 对应的维护工具入口，处理输入并报告结果。"""
    # 调用 parse_args 获取 args，供后续业务分支继续处理。
    args = _parser().parse_args()
    # 调用 inspect_archive 获取 (stored, records)，供后续业务分支继续处理。
    stored, records = inspect_archive(
        args.path,
        expected_file_sha256=_digest(args.file_sha256),
        expected_content_sha256=_digest(args.content_sha256),
    )
    # 根据 args.command == 'verify' 选择对应业务分支。
    if args.command == "verify":
        # 调用 print 完成当前阶段的外部交互或状态处理。
        print(
            json.dumps(
                {
                    "path": str(args.path),
                    "record_count": len(records),
                    "first_record_id": records[0]["record_id"],
                    "last_record_id": records[-1]["record_id"],
                    "file_sha256": hashlib.sha256(stored).hexdigest(),
                    "status": "verified",
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return 0

    # 调用 next 获取 selected，供后续业务分支继续处理。
    selected = next(
        (item["payload"] for item in records if int(item["record_id"]) == args.record_id),
        None,
    )
    # 根据 selected is None 选择对应业务分支。
    if selected is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise SystemExit(f"record {args.record_id} was not found")
    # 准备 rendered，作为当前流程的中间状态或输出数据。
    rendered = json.dumps(selected, ensure_ascii=False, indent=2) + "\n"
    # 根据 args.output is None 选择对应业务分支。
    if args.output is None:
        # 调用 print 完成当前阶段的外部交互或状态处理。
        print(rendered, end="")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return 0
    # 调用 _write_private_text 完成当前阶段的外部交互或状态处理。
    _write_private_text(args.output, rendered, force=args.force)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return 0


# 根据 __name__ == '__main__' 选择对应业务分支。
if __name__ == "__main__":
    # 显式终止当前流程并向上层传递可识别的错误。
    raise SystemExit(main())
