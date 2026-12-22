"""Versioned, metadata-only event identity shared by producers and consumers."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Iterator, Mapping 依赖，使 event_context 使用标准接口完成其职责
from collections.abc import Iterator, Mapping

# 装配 contextmanager 依赖，使 event_context 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 ContextVar 依赖，使 event_context 使用标准接口完成其职责
from contextvars import ContextVar

# 装配 UTC, datetime 依赖，使 event_context 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Any 依赖，使 event_context 使用标准接口完成其职责
from typing import Any

# 复用共享边界 app.core.log_context，避免在本模块复制其规则
from app.core.log_context import get_trace_id, trace_id_context

# 复用共享边界 app.core.service_role，避免在本模块复制其规则
from app.core.service_role import service_identity


# 保存 EVENT_SCHEMA_VERSION 的阶段状态，供 event_context 后续判断与输出复用
EVENT_SCHEMA_VERSION = 1
# 经 ContextVar 取得 _identity，供 event_context 后续步骤使用
_identity: ContextVar[dict[str, Any] | None] = ContextVar("event_identity", default=None)
# 为 event_context 固定 _IDENTITY_FIELDS 的成员与顺序，后续处理以此集合为边界
_IDENTITY_FIELDS = ("request_id", "attempt_no", "provider_attempt_id", "event_id", "enterprise_id")


def event_identity() -> dict[str, Any]:
    """Return a copy containing only identifiers, never the event payload."""
    # 将 dict、_identity.get 交还调用方，作为 event_identity 的处理结果
    return dict(_identity.get() or {})


def event_envelope(
    *,
    event_id: str,
    event_type: str,
    request_id: str | None,
    enterprise_id: int | None,
    payload: Mapping[str, Any],
    trace_id: str | None = None,
    attempt_no: int | None = None,
    occurred_at: str | None = None,
) -> dict[str, Any]:
    """Create once at production; persist this exact identity across delivery retries."""
    # 用 event_id、event_type 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not event_id or not event_type:
        # 终止 event_envelope 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("event_id and event_type are required")
    # 经 service_identity 取得 producer，供 event_envelope 后续步骤使用
    producer = service_identity()
    # 保存 original_trace 的阶段状态，供 event_envelope 后续判断与输出复用
    original_trace = get_trace_id() if trace_id is None else trace_id
    # 将 EVENT_SCHEMA_VERSION、event_id、event_type、original_tra… 交还调用方，作为 event_envelope 的处理结果
    return {
        "schema_version": EVENT_SCHEMA_VERSION,
        "event_id": event_id,
        "event_type": event_type,
        "trace_id": original_trace,
        "trace_missing": not bool(original_trace),
        "request_id": request_id,
        "enterprise_id": enterprise_id,
        "attempt_no": attempt_no,
        "producer_service": producer["service_name"],
        "producer_instance": producer["instance_id"],
        "occurred_at": occurred_at or datetime.now(UTC).isoformat(),
        "payload": dict(payload),
    }


@contextmanager
def event_context(envelope: Mapping[str, Any]) -> Iterator[None]:
    """Restore each item's original trace; historical missing traces stay explicitly missing."""
    # 经 envelope.get 取得 version，供 event_context 后续步骤使用
    version = envelope.get("schema_version", 1)
    # 用 version、EVENT_SCHEMA_VERSION 守住此处前置约束，不满足合法路径时立即拒绝继续
    if version != EVENT_SCHEMA_VERSION:
        # 终止 event_context 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError(f"Unsupported event schema_version: {version}")
    # 经 envelope.get 取得 trace，供 event_context 后续步骤使用
    trace = envelope.get("trace_id")
    # 保存 trace 的阶段状态，供 event_context 后续判断与输出复用
    trace = trace if isinstance(trace, str) else ""
    # 按此处筛选与映射规则准备 metadata，限定后续处理的数据范围
    metadata = {key: envelope[key] for key in _IDENTITY_FIELDS if envelope.get(key) is not None}
    # 保存 metadata['trace_missing'] 的阶段状态，供 event_context 后续判断与输出复用
    metadata["trace_missing"] = not bool(trace)
    # 经 _identity.set 取得 token，供 event_context 后续步骤使用
    token = _identity.set(metadata)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 trace_id_context(trace) 内，退出时交还上下文管理器收尾
        with trace_id_context(trace):
            # 向调用方逐项交付 空值
            yield
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 _identity.reset 完成 event_context 此阶段的边界操作
        _identity.reset(token)
