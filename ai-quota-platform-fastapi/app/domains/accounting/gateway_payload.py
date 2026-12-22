"""Validate and hash protocol JSON independently of persisted financial snapshots."""

# Native JSON encoding retains numeric types; financial Decimal rules stay in contracts.py.
from collections.abc import Mapping

# 装配 hashlib 依赖，使 gateway_payload 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 gateway_payload 使用标准接口完成其职责
import json

# 装配 math 依赖，使 gateway_payload 使用标准接口完成其职责
import math

# 装配 Any 依赖，使 gateway_payload 使用标准接口完成其职责
from typing import Any


# Retain the existing client nesting budget without counting our outbound version envelope.
_MAX_JSON_DEPTH = 12


def _validate_json_value(value: Any, *, depth: int) -> None:
    """Reject unsupported protocol values with messages that never reflect client content."""
    # Stop deep and cyclic structures before recursion or serialization consumes unbounded work.
    if depth > _MAX_JSON_DEPTH:
        # 终止 _validate_json_value 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("request body exceeds the supported JSON nesting depth")
    # JSON null, booleans and integers preserve their exact type and representation.
    if value is None or isinstance(value, (bool, int)):
        # 在 _validate_json_value 此路径结束处理，避免落入后续不适用的操作
        return
    # JSON text must be UTF-8 encodable; escaped lone surrogates cannot form a stable digest.
    if isinstance(value, str):
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 调用 value.encode 完成 _validate_json_value 此阶段的边界操作
            value.encode("utf-8")
        # 捕获此处列出的异常，按该分支的规则处理失败
        except UnicodeEncodeError:
            # 终止 _validate_json_value 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("request body must contain valid Unicode text") from None
        # 在 _validate_json_value 此路径结束处理，避免落入后续不适用的操作
        return
    # Inference parameters may use finite floats, while NaN and infinities are invalid JSON numbers.
    if isinstance(value, float):
        # 用 math.isfinite、value 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not math.isfinite(value):
            # 终止 _validate_json_value 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("request body numbers must be finite")
        # 在 _validate_json_value 此路径结束处理，避免落入后续不适用的操作
        return
    # Arbitrary string keys belong to the protocol; snapshot privacy rules must not rewrite them.
    if isinstance(value, dict):
        # 逐轮处理 value.items，使 _validate_json_value 按声明的范围推进
        for key, item in value.items():
            # 用 isinstance、key、str 守住此处前置约束，不满足合法路径时立即拒绝继续
            if not isinstance(key, str):
                # 终止 _validate_json_value 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("request body JSON object keys must be strings")
            # Key text needs Unicode validation but does not add another structural level.
            _validate_json_value(key, depth=depth)
            # 调用 _validate_json_value 完成 _validate_json_value 此阶段的边界操作
            _validate_json_value(item, depth=depth + 1)
        # 在 _validate_json_value 此路径结束处理，避免落入后续不适用的操作
        return
    # Validate every array element, including nested floats, instead of inspecting top-level fields only.
    if isinstance(value, list):
        # 逐轮处理 value，使 _validate_json_value 按声明的范围推进
        for item in value:
            # 调用 _validate_json_value 完成 _validate_json_value 此阶段的边界操作
            _validate_json_value(item, depth=depth + 1)
        # 在 _validate_json_value 此路径结束处理，避免落入后续不适用的操作
        return
    # Never coerce Python-only values with default=str: that would alias distinct request identities.
    raise ValueError("request body must contain only JSON values")


def validate_protocol_payload(body: Any) -> None:
    """Validate one model request before runtime construction or upstream dispatch."""
    # Request roots are objects; valid scalar/array JSON is not a protocol request envelope.
    if not isinstance(body, dict):
        # 终止 validate_protocol_payload 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("request body must be an object")
    # 调用 _validate_json_value 完成 validate_protocol_payload 此阶段的边界操作
    _validate_json_value(body, depth=0)


def validate_chat_stream_options(options: Any) -> None:
    """Validate Chat-owned option types without normalizing or mutating request identity."""
    # Omitted/null options retain their existing meaning; arrays and falsy scalars are not objects.
    if options is None:
        # 在 validate_chat_stream_options 此路径结束处理，避免落入后续不适用的操作
        return
    # 用 isinstance、options、dict 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(options, dict):
        # 终止 validate_chat_stream_options 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("stream_options must be an object or null")
    # Only validate the switch owned by this adapter; preserve vendor extension fields unchanged.
    include_usage = options.get("include_usage")
    # 用 include_usage、isinstance、bool 守住此处前置约束，不满足合法路径时立即拒绝继续
    if include_usage is not None and not isinstance(include_usage, bool):
        # 终止 validate_chat_stream_options 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("stream_options.include_usage must be a boolean or null")


def protocol_payload_hash(body: Mapping[str, Any], *, outbound: bool = False) -> str:
    """Return a compatible digest of finite protocol JSON without persisting its contents."""
    # Copy only the envelope and validate without mutating or stringifying caller-owned values.
    payload = dict(body)
    # 调用 validate_protocol_payload 完成 protocol_payload_hash 此阶段的边界操作
    validate_protocol_payload(payload)
    # Keep the existing version-one outbound wrapper because its digest participates in upstream retry keys.
    if outbound:
        # 为 protocol_payload_hash 固定 payload 的成员与顺序，后续处理以此集合为边界
        payload = {"outbound": payload, "version": 1}
    # Preserve legacy bytes for previously accepted JSON; allow_nan=False is an additional encoder guard.
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    # 将 hashlib.sha256(…).hexdigest、hashlib.sha256、encoded.en… 交还调用方，作为 protocol_payload_hash 的处理结果
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()
