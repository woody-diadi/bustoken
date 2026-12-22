"""Allowlisted client identity and tenant-isolated conversation affinity."""

# ContextVar keeps simultaneous clients isolated; only HMAC digests are persisted.
from collections.abc import Iterator, Mapping

# 装配 contextmanager 依赖，使 client_context 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 ContextVar 依赖，使 client_context 使用标准接口完成其职责
from contextvars import ContextVar

# 装配 hashlib 依赖，使 client_context 使用标准接口完成其职责
import hashlib

# 装配 hmac 依赖，使 client_context 使用标准接口完成其职责
import hmac

# 装配 json 依赖，使 client_context 使用标准接口完成其职责
import json

# 装配 Any 依赖，使 client_context 使用标准接口完成其职责
from typing import Any


# Never copy credentials or cookies into the upstream identity context.
_client_headers: ContextVar[dict[str, str] | None] = ContextVar("gateway_client_headers", default=None)
# 为 client_context 固定 _ALLOWED 的成员与顺序，后续处理以此集合为边界
_ALLOWED = {"user-agent": 256, "x-opencode-session": 256, "x-session-id": 256, "session_id": 256,
            "conversation_id": 256}
# 经 ContextVar 取得 _capability_headers，供 client_context 后续步骤使用
_capability_headers: ContextVar[dict[str, str] | None] = ContextVar("gateway_capability_headers", default=None)


@contextmanager
def forwarding_context(headers: Mapping[str, str]) -> Iterator[None]:
    """Keep bounded printable identity headers for one gateway invocation."""
    # Reject control characters before allowing any supplied value into an HTTP header.
    values = {}
    # 逐轮处理 _ALLOWED.items，使 forwarding_context 按声明的范围推进
    for name, maximum in _ALLOWED.items():
        # 经 headers.get 取得 value，供 forwarding_context 后续步骤使用
        value = headers.get(name, "")
        # 依据 value、maximum、all、len、char 区分处理路径，保证 forwarding_context 只执行适用分支
        if value and len(value) <= maximum and all(32 <= ord(char) < 127 for char in value):
            # 保存 values[name] 的阶段状态，供 forwarding_context 后续判断与输出复用
            values[name] = value
    # Reset even when dispatch raises or is cancelled, avoiding cross-request leakage.
    token = _client_headers.set(values)
    # Preserve invalid capability values for explicit rejection after authentication, never silent downgrade.
    capabilities = _capability_headers.set({name: headers[name] for name in ("openai-beta", "anthropic-beta") if name in headers})
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 空值
        yield
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 _client_headers.reset 完成 forwarding_context 此阶段的边界操作
        _client_headers.reset(token)
        # 调用 _capability_headers.reset 完成 forwarding_context 此阶段的边界操作
        _capability_headers.reset(capabilities)


# 定义函数 client_capability_headers，封装此处处理步骤
def client_capability_headers() -> dict[str, str]:

    # 复用共享边界 app.domains.accounting.protocol_headers，避免在本模块复制其规则
    from app.domains.accounting.protocol_headers import requested_headers
    # 将 requested_headers、_capability_headers.get 交还调用方，作为 client_capability_headers 的处理结果
    return requested_headers(_capability_headers.get() or {})


def conversation_key_hash(
    body: Mapping[str, Any], *, enterprise_id: int, access_key_id: int, protocol: str, model_id: int
) -> bytes | None:
    """Prefer explicit conversation identity, with first-user-message affinity as a fallback."""

    # Authenticate first: even system pools must isolate tenants, access keys and models.
    from app.core.config import settings

    # 保存 supplied 的阶段状态，供 conversation_key_hash 后续判断与输出复用
    supplied = _client_headers.get() or {}
    # 经 body.get 取得 metadata，供 conversation_key_hash 后续步骤使用
    metadata = body.get("metadata")
    # 保存 metadata 的阶段状态，供 conversation_key_hash 后续判断与输出复用
    metadata = metadata if isinstance(metadata, Mapping) else {}
    # 为 conversation_key_hash 固定 identities 的成员与顺序，后续处理以此集合为边界
    identities = [
        supplied.get("x-opencode-session"),
        supplied.get("x-session-id"),
        supplied.get("session_id"),
        supplied.get("conversation_id"),
        body.get("prompt_cache_key"),
        metadata.get("session_id"),
        metadata.get("conversation_id"),
    ]
    # Invalid identifiers do not break otherwise valid requests or become upstream headers.
    identity: Any = next(
        (
            value
            for value in identities
            if isinstance(value, str) and 0 < len(value) <= 256 and all(32 <= ord(char) < 127 for char in value)
        ),
        None,
    )
    # 保存 source 的阶段状态，供 conversation_key_hash 后续判断与输出复用
    source = "session"
    # 依据 identity 区分处理路径，保证 conversation_key_hash 只执行适用分支
    if identity is None:
        # Appending turns preserves the first user message; truncated histories need an explicit ID.
        messages = body.get("messages", body.get("input"))
        # 保存 source 的阶段状态，供 conversation_key_hash 后续判断与输出复用
        source = "first_user_message"
        # 依据 isinstance、messages、str 区分处理路径，保证 conversation_key_hash 只执行适用分支
        if isinstance(messages, str):
            # 保存 identity 的阶段状态，供 conversation_key_hash 后续判断与输出复用
            identity = messages
        # 依据 isinstance、messages、list 区分处理路径，保证 conversation_key_hash 只执行适用分支
        elif isinstance(messages, list):
            # 经 next 取得 identity，供 conversation_key_hash 后续步骤使用
            identity = next(
                (
                    message.get("content")
                    for message in messages
                    if isinstance(message, Mapping) and message.get("role") == "user"
                ),
                None,
            )
        # 根据 identity 识别可提前完成的路径，避免继续执行后续步骤
        if not identity:
            # 将 此分支约定的值 交还调用方，作为 conversation_key_hash 的处理结果
            return None
    # Canonical JSON prevents dictionary ordering from changing the key; never persist plaintext.
    material = json.dumps(
        ["gateway-session-v1", enterprise_id, access_key_id, protocol, model_id, source, identity],
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    # 将 hmac.new(…).digest、hmac.new、material、hashlib.sha256、s… 交还调用方，作为 conversation_key_hash 的处理结果
    return hmac.new(settings.SECRET_KEY.encode("utf-8"), material, hashlib.sha256).digest()


def coding_session_from_snapshot(snapshot: Mapping[str, Any]) -> str | None:
    """Restore a stable upstream session without depending on the original request context."""
    # Old snapshots have no digest; malformed snapshots cannot inject headers.
    value = snapshot.get("sticky_key_hash")
    # 根据 isinstance、value、str、len 识别可提前完成的路径，避免继续执行后续步骤
    if not isinstance(value, str) or len(value) != 64:
        # 将 此分支约定的值 交还调用方，作为 coding_session_from_snapshot 的处理结果
        return None
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 bytes.fromhex 取得 digest，供 coding_session_from_snapshot 后续步骤使用
        digest = bytes.fromhex(value)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except ValueError:
        # 将 此分支约定的值 交还调用方，作为 coding_session_from_snapshot 的处理结果
        return None
    # 将 len、digest、digest.hex 交还调用方，作为 coding_session_from_snapshot 的处理结果
    return f"bustoken-{digest.hex()}" if len(digest) == 32 else None


def coding_client_headers(*, enterprise_id: int, request_id: str, coding_session: str | None = None) -> dict[str, str]:
    """Use the persisted conversation identity or a request-scoped ID, never the raw client session."""
    # Generic HTTP libraries do not identify the coding client.
    supplied = _client_headers.get() or {}
    # 经 supplied.get 取得 user_agent，供 coding_client_headers 后续步骤使用
    user_agent = supplied.get("user-agent", "")
    # 依据 user_agent、user_agent.lower(…).startswith、user_agent.lower 区分处理路径，保证 coding_client_headers 只执行适用分支
    if not user_agent or user_agent.lower().startswith(("python-httpx", "python-requests", "curl/")):
        # 保存 user_agent 的阶段状态，供 coding_client_headers 后续判断与输出复用
        user_agent = "Bustoken-Coding-Gateway/1.0"
    return {
        "user-agent": user_agent,
        "x-opencode-session": coding_session or f"bustoken-{enterprise_id}-{request_id}",
    }
