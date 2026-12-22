"""Signed checkpoints on storage administered independently of the application database."""

# 模块说明：实现 content_integrity_anchors 的职责、边界和可观察行为。

# 装配 dataclass, field 依赖，使 content_integrity_anchors 使用标准接口完成其职责
from dataclasses import dataclass, field

# 装配 hashlib 依赖，使 content_integrity_anchors 使用标准接口完成其职责
import hashlib

# 装配 hmac 依赖，使 content_integrity_anchors 使用标准接口完成其职责
import hmac

# 装配 json 依赖，使 content_integrity_anchors 使用标准接口完成其职责
import json

# 装配 os 依赖，使 content_integrity_anchors 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 content_integrity_anchors 使用标准接口完成其职责
from pathlib import Path

# 装配 re 依赖，使 content_integrity_anchors 使用标准接口完成其职责
import re

# 装配 Any 依赖，使 content_integrity_anchors 使用标准接口完成其职责
from typing import Any

# 装配 uuid4 依赖，使 content_integrity_anchors 使用标准接口完成其职责
from uuid import uuid4

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.domains.integrations.content_integrity，避免在本模块复制其规则
from app.domains.integrations.content_integrity import canonical

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import utc_naive_now


# 业务意图：Append-only checkpoint files, with verification keys supplied outside the database.
@dataclass(frozen=True)
class AnchorStore:
    """Append-only checkpoint files, with verification keys supplied outside the database."""

    # 准备 directory，作为当前流程的中间状态或输出数据。
    directory: Path
    # 调用 field 获取 keys，供后续业务分支继续处理。
    keys: dict[str, str] = field(repr=False)
    # 准备 active_key，作为当前流程的中间状态或输出数据。
    active_key: str

    # 业务意图：Read and authenticate every retained checkpoint; invalid files cannot be skipped.
    def read(self, enterprise_id: int) -> list[dict[str, Any]]:
        """Read and authenticate every retained checkpoint; invalid files cannot be skipped."""
        # 根据 not self.directory.is_dir() 选择对应业务分支。
        if not self.directory.is_dir():
            # 显式终止当前流程并向上层传递可识别的错误。
            raise OSError("checkpoint directory unavailable")
        # 准备 records，作为当前流程的中间状态或输出数据。
        records = []
        # 准备 directory，作为当前流程的中间状态或输出数据。
        directory = self.directory / str(enterprise_id)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            with os.scandir(directory) as entries:
                # 调用 sorted 获取 paths，供后续业务分支继续处理。
                paths = sorted(Path(entry.path) for entry in entries if entry.name.endswith(".json"))
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except FileNotFoundError:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return []
        # 遍历 paths，逐项执行当前集合的处理逻辑。
        for path in paths:
            # 根据 path.is_symlink() or path.stat().st_size > 8192 选择对应业务分支。
            if path.is_symlink() or path.stat().st_size > 8192:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("invalid checkpoint file")
            # 调用 loads 获取 record，供后续业务分支继续处理。
            record = json.loads(path.read_text(encoding="utf-8"))
            # 根据 not isinstance(record, dict) 选择对应业务分支。
            if not isinstance(record, dict):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("invalid checkpoint shape")
            # 根据 not {'signature', 'key_id', 'enterprise_id', 'format', 'sequence', 'chain_id', 'b… 选择对应业务分支。
            if (
                not {
                    "signature",
                    "key_id",
                    "enterprise_id",
                    "format",
                    "sequence",
                    "chain_id",
                    "baseline_event_id",
                    "genesis_hash",
                    "event_hash",
                    "checkpointed_at",
                }
                <= record.keys()
            ):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("incomplete checkpoint shape")
            # 调用 pop 获取 signature，供后续业务分支继续处理。
            signature = record.pop("signature", None)
            # 调用 get 获取 key_id，供后续业务分支继续处理。
            key_id = record.get("key_id")
            # 根据 not isinstance(key_id, str) 选择对应业务分支。
            if not isinstance(key_id, str):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("invalid checkpoint key identifier")
            # 调用 get 获取 key，供后续业务分支继续处理。
            key = self.keys.get(key_id)
            # 根据 not key 选择对应业务分支。
            if not key:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise LookupError("checkpoint verification key unavailable")
            # 调用 hexdigest 获取 expected，供后续业务分支继续处理。
            expected = hmac.new(key.encode(), canonical(record), hashlib.sha256).hexdigest()
            # 根据 not isinstance(signature, str) or not hmac.compare_digest(signature, expected) 选择对应业务分支。
            if not isinstance(signature, str) or not hmac.compare_digest(signature, expected):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("checkpoint signature mismatch")
            # 根据 record.get('enterprise_id') != enterprise_id or record.get('format') != 1 选择对应业务分支。
            if record.get("enterprise_id") != enterprise_id or record.get("format") != 1:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("checkpoint identity mismatch")
            # 根据 type(record.get('sequence')) is not int or record['sequence'] < 1 or path.name !=… 选择对应业务分支。
            if (
                type(record.get("sequence")) is not int
                or record["sequence"] < 1
                or path.name != f"{record['sequence']:020d}.json"
                or type(record.get("baseline_event_id")) is not int
                or record["baseline_event_id"] < 0
                or not isinstance(record.get("chain_id"), str)
                or not re.fullmatch(r"[0-9a-f]{32}", record["chain_id"])
                or any(
                    not isinstance(record.get(key), str) or not re.fullmatch(r"[0-9a-f]{64}", record[key])
                    for key in ("genesis_hash", "event_hash")
                )
            ):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("invalid checkpoint boundary")
            # 调用 append 完成当前阶段的外部交互或状态处理。
            records.append(record)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return records

    # 业务意图：Publish a fully fsynced checkpoint without overwriting an existing boundary.
    def write(self, snapshot: dict[str, Any]) -> dict[str, Any]:
        """Publish a fully fsynced checkpoint without overwriting an existing boundary."""
        # 根据 not self.directory.is_dir() 选择对应业务分支。
        if not self.directory.is_dir():
            # 显式终止当前流程并向上层传递可识别的错误。
            raise OSError("checkpoint directory must be provisioned independently")
        # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
        enterprise_id = snapshot["enterprise_id"]
        # 调用 read 获取 existing，供后续业务分支继续处理。
        existing = self.read(enterprise_id)
        # 遍历 existing，逐项执行当前集合的处理逻辑。
        for record in existing:
            # 根据 record['sequence'] == snapshot['sequence'] 选择对应业务分支。
            if record["sequence"] == snapshot["sequence"]:
                # 根据 any((record.get(key) != value for key, value in snapshot.items())) 选择对应业务分支。
                if any(record.get(key) != value for key, value in snapshot.items()):
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise ValueError("checkpoint boundary conflict")
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return record
        # 准备 record，作为当前流程的中间状态或输出数据。
        record = {**snapshot, "format": 1, "key_id": self.active_key, "checkpointed_at": utc_naive_now().isoformat()}
        # 调用 hexdigest 获取 signature，供后续业务分支继续处理。
        signature = hmac.new(self.keys[self.active_key].encode(), canonical(record), hashlib.sha256).hexdigest()
        # 准备 directory，作为当前流程的中间状态或输出数据。
        directory = self.directory / str(enterprise_id)
        # 调用 mkdir 完成当前阶段的外部交互或状态处理。
        directory.mkdir(exist_ok=True)
        # 准备 target，作为当前流程的中间状态或输出数据。
        target = directory / f"{snapshot['sequence']:020d}.json"
        # 准备 temporary，作为当前流程的中间状态或输出数据。
        temporary = directory / f"{uuid4().hex}.tmp"
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            with temporary.open("xb") as output:
                # 调用 write 完成当前阶段的外部交互或状态处理。
                output.write(canonical({**record, "signature": signature}))
                # 调用 flush 完成当前阶段的外部交互或状态处理。
                output.flush()
                # 调用 fsync 完成当前阶段的外部交互或状态处理。
                os.fsync(output.fileno())
            # Hard-link publication is atomic and fails if the final path already exists.
            try:
                # 调用 link 完成当前阶段的外部交互或状态处理。
                os.link(temporary, target)
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except FileExistsError:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return self.write(snapshot)
            # 根据 os.name != 'nt' 选择对应业务分支。
            if os.name != "nt":
                # 调用 open 获取 descriptor，供后续业务分支继续处理。
                descriptor = os.open(directory, os.O_RDONLY)
                # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
                try:
                    # 调用 fsync 完成当前阶段的外部交互或状态处理。
                    os.fsync(descriptor)
                # 处理前置分支未命中后的兜底路径，并完成必要收尾。
                finally:
                    # 调用 close 完成当前阶段的外部交互或状态处理。
                    os.close(descriptor)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 调用 unlink 完成当前阶段的外部交互或状态处理。
            temporary.unlink(missing_ok=True)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return record


# 业务意图：Configuration alone never claims protected storage has actually been provisioned.
def configured_store() -> tuple[AnchorStore | None, str]:
    """Configuration alone never claims protected storage has actually been provisioned."""
    # 准备 directory，作为当前流程的中间状态或输出数据。
    directory = settings.CONTENT_INTEGRITY_ANCHOR_DIRECTORY
    # 调用 get_secret_value 获取 raw_keys，供后续业务分支继续处理。
    raw_keys = settings.CONTENT_INTEGRITY_ANCHOR_KEYS.get_secret_value()
    # 根据 not directory and (not raw_keys) 选择对应业务分支。
    if not directory and not raw_keys:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None, "not_configured"
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 loads 获取 keys，供后续业务分支继续处理。
        keys = json.loads(raw_keys)
        # 根据 not isinstance(keys, dict) or not keys or (not Path(directory).is_absolute()) 选择对应业务分支。
        if not isinstance(keys, dict) or not keys or not Path(directory).is_absolute():
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError
        # 遍历 keys.items()，逐项执行当前集合的处理逻辑。
        for key_id, value in keys.items():
            # 根据 not re.fullmatch('[A-Za-z0-9_-]{1,64}', key_id) or not isinstance(value, str) or… 选择对应业务分支。
            if (
                not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", key_id)
                or not isinstance(value, str)
                or len(value.encode()) < 32
            ):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError
        # 根据 settings.CONTENT_INTEGRITY_ACTIVE_KEY_ID not in keys 选择对应业务分支。
        if settings.CONTENT_INTEGRITY_ACTIVE_KEY_ID not in keys:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (TypeError, ValueError):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None, "misconfigured"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return AnchorStore(Path(directory), keys, settings.CONTENT_INTEGRITY_ACTIVE_KEY_ID), "configured"
