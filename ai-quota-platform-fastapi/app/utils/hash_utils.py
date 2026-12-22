"""审计日志写入及热、温、冷存储校验共用的 SHA-256 哈希规范。"""

# 模块说明：实现 hash_utils 的职责、边界和可观察行为。

# 装配 Mapping, Sequence 依赖，使 hash_utils 使用标准接口完成其职责
from collections.abc import Mapping, Sequence

# 装配 UTC, datetime 依赖，使 hash_utils 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 hashlib 依赖，使 hash_utils 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 hash_utils 使用标准接口完成其职责
import json

# 装配 Any 依赖，使 hash_utils 使用标准接口完成其职责
from typing import Any


# 准备 AUDIT_HASH_CANONICALIZATION_VERSION，作为当前流程的中间状态或输出数据。
AUDIT_HASH_CANONICALIZATION_VERSION = "audit-hash-v3"
# 准备 AUDIT_HASH_FIELDS，作为当前流程的中间状态或输出数据。
AUDIT_HASH_FIELDS = (
    "id",
    "user_id",
    "action",
    "target_type",
    "target_id",
    "detail",
    "ip_address",
    "user_agent",
    "response_status",
    "response_time_ms",
    "trace_id",
    "enterprise_id",
    "created_at",
    "is_privileged",
    "resource_type",
    "resource_id",
    "action_detail",
    "comment",
    "prev_hash",
    "canonicalization_version",
)
# 准备 AUDIT_RECORD_FIELDS，作为当前流程的中间状态或输出数据。
AUDIT_RECORD_FIELDS = (*AUDIT_HASH_FIELDS, "log_hash")


# 业务意图：记录不能按当前规范校验；错误码不包含原始审计内容。
class AuditHashError(ValueError):
    """记录不能按当前规范校验；错误码不包含原始审计内容。"""

    # 业务意图：保存可供两种校验入口直接报告的错误码。
    def __init__(self, code: str) -> None:
        """保存可供两种校验入口直接报告的错误码。"""
        # 准备 self.code，作为当前流程的中间状态或输出数据。
        self.code = code
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(code)


# 业务意图：从数据库对象或冷归档映射中读取字段，禁止把缺失字段默认为空值。
def _field_value(record: Any, name: str) -> Any:
    """从数据库对象或冷归档映射中读取字段，禁止把缺失字段默认为空值。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return record[name] if isinstance(record, Mapping) else getattr(record, name)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (KeyError, AttributeError) as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AuditHashError("invalid_hash_payload") from exc


# 业务意图：按 v3 全字段 JSON 规范计算哈希，保留空值及 JSON 类型，时间统一为 UTC。
def compute_log_hash(record: Any) -> str:
    """按 v3 全字段 JSON 规范计算哈希，保留空值及 JSON 类型，时间统一为 UTC。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _field_value 获取 version，供后续业务分支继续处理。
        version = _field_value(record, "canonicalization_version")
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except AuditHashError:
        # 准备 version，作为当前流程的中间状态或输出数据。
        version = None
    # 根据 version != AUDIT_HASH_CANONICALIZATION_VERSION 选择对应业务分支。
    if version != AUDIT_HASH_CANONICALIZATION_VERSION:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AuditHashError("unsupported_hash_version")

    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = {field: _field_value(record, field) for field in AUDIT_HASH_FIELDS}
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 准备 created_at，作为当前流程的中间状态或输出数据。
        created_at = payload["created_at"]
        # 根据 created_at is not None 选择对应业务分支。
        if created_at is not None:
            # 根据 isinstance(created_at, str) 选择对应业务分支。
            if isinstance(created_at, str):
                # 调用 fromisoformat 获取 created_at，供后续业务分支继续处理。
                created_at = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
            # 根据 not isinstance(created_at, datetime) 选择对应业务分支。
            if not isinstance(created_at, datetime):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("invalid audit timestamp")
            # 根据 created_at.tzinfo is None 选择对应业务分支。
            if created_at.tzinfo is None:
                # 调用 replace 获取 created_at，供后续业务分支继续处理。
                created_at = created_at.replace(tzinfo=UTC)
            # 调用 isoformat 获取 payload['created_at']，供后续业务分支继续处理。
            payload["created_at"] = created_at.astimezone(UTC).isoformat(timespec="microseconds")
        # 调用 dumps 获取 serialized，供后续业务分支继续处理。
        serialized = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (TypeError, ValueError, OverflowError) as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AuditHashError("invalid_hash_payload") from exc
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


# 业务意图：校验一条记录，返回不泄露原文的哈希或规范错误，正常时返回 None。
def verify_log_hash(record: Any) -> dict[str, Any] | None:
    """校验一条记录，返回不泄露原文的哈希或规范错误，正常时返回 None。"""
    # 调用 _field_value 获取 log_id，供后续业务分支继续处理。
    log_id = _field_value(record, "id")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 compute_log_hash 获取 recomputed，供后续业务分支继续处理。
        recomputed = compute_log_hash(record)
        # 调用 _field_value 获取 actual_hash，供后续业务分支继续处理。
        actual_hash = _field_value(record, "log_hash")
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except AuditHashError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"log_id": log_id, "error": exc.code}
    # 根据 actual_hash != recomputed 选择对应业务分支。
    if actual_hash != recomputed:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "log_id": log_id,
            "error": "hash_mismatch",
            "expected_hash": recomputed,
            "actual_hash": actual_hash,
        }
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return None


# 业务意图：检查按 ID 排序的审计链，返回首个损坏位置和逐条错误。
def verify_chain_integrity(logs: Sequence[Any]) -> tuple[bool, int | None, list[dict[str, Any]]]:
    """检查按 ID 排序的审计链，返回首个损坏位置和逐条错误。"""
    # 准备 errors，作为当前流程的中间状态或输出数据。
    errors: list[dict[str, Any]] = []
    # 遍历 enumerate(logs)，逐项执行当前集合的处理逻辑。
    for index, log in enumerate(logs):
        # 准备 expected_prev，作为当前流程的中间状态或输出数据。
        expected_prev = logs[index - 1].log_hash if index > 0 else None
        # 根据 log.prev_hash != expected_prev 选择对应业务分支。
        if log.prev_hash != expected_prev:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(
                {
                    "index": index,
                    "log_id": log.id,
                    "error": "prev_hash_mismatch",
                    "expected_prev": expected_prev,
                    "actual_prev": log.prev_hash,
                }
            )
        # 调用 verify_log_hash 获取 hash_error，供后续业务分支继续处理。
        hash_error = verify_log_hash(log)
        # 根据 hash_error is not None 选择对应业务分支。
        if hash_error is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append({"index": index, **hash_error})
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return not errors, errors[0]["index"] if errors else None, errors
