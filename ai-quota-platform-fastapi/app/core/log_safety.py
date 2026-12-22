"""Bounded diagnostic redaction shared by file logs and stored error snapshots."""

# Keep this module independent of HTTP/database initialization so every handler can use it.
from __future__ import annotations

# 装配 json 依赖，使 log_safety 使用标准接口完成其职责
import json

# 装配 re 依赖，使 log_safety 使用标准接口完成其职责
import re

# 装配 Any 依赖，使 log_safety 使用标准接口完成其职责
from typing import Any

# 装配 urlsplit, urlunsplit 依赖，使 log_safety 使用标准接口完成其职责
from urllib.parse import urlsplit, urlunsplit


# Credentials and model input are never useful diagnostic fields, including nested error echoes.
_PRIVATE_KEY = re.compile(
    r"^(?:authorization|proxy_authorization|cookie|set_cookie|(?:old_|new_|current_)?password|passwd|password_hash|"
    r"(?:x_)?api_?key|access_?key|secret|client_secret|totp_secret|totp_pending_secret|totp|otp|two_factor_code|recovery_code|"
    r"token|access_token|refresh_token|challenge_token|session_token|sso_ticket|ticket|"
    r"messages|prompt|input|output|request_body|response_body|credentials)$",
    re.IGNORECASE,
)
# 经 re.compile 取得 _URL，供 log_safety 后续步骤使用
_URL = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
# 经 re.compile 取得 _TICKET_PATH，供 log_safety 后续步骤使用
_TICKET_PATH = re.compile(r"(/auth/sso/session/)[^/?#\s\"']+", re.IGNORECASE)
# 经 re.compile 取得 _AUTH，供 log_safety 后续步骤使用
_AUTH = re.compile(r"\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]+", re.IGNORECASE)
# 经 re.compile 取得 _JWT，供 log_safety 后续步骤使用
_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b")
# 经 re.compile 取得 _PROVIDER_KEY，供 log_safety 后续步骤使用
_PROVIDER_KEY = re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{12,}\b")
# Locate complete JSON field names even when an upstream body was truncated inside its value.
_JSON_FIELD = re.compile(r'("(?:\\.|[^"\\])*")\s*:')
# SQLAlchemy parameters can contain positional secrets without field labels; retain SQL/stack, mask the values.
_SQL_PARAMETERS = re.compile(r"\[parameters:.*?(?:\](?=\r?\n|$)|$)", re.IGNORECASE | re.DOTALL)
# 经 re.compile 取得 _SECRET_VALUE，供 log_safety 后续步骤使用
_SECRET_VALUE = re.compile(
    r"(?P<key>\b(?:(?:old_|new_|current_)?password(?:_hash)?|passwd|api[_-]?key|access[_-]?key|client[_-]?secret|"
    r"totp[_-]?(?:pending[_-]?)?secret|totp|otp|two_factor_code|recovery_code|refresh[_-]?token|access[_-]?token|challenge[_-]?token|"
    r"session[_-]?token|sso[_-]?ticket|secret|token|ticket|authorization|cookie)\b)"
    r"(?P<separator>[\"']?\s*[:=]\s*)"
    r"(?:\"[^\"]*(?:\"|$)|'[^']*(?:'|$)|[^\s,;&}\]]+)",
    re.IGNORECASE,
)


def safe_url(value: str) -> str:
    """Keep destination identity without userinfo, query credentials or one-time path tickets."""
    # Parse failures must not break logging or fall back to the unsafe original URL.
    try:
        # 经 urlsplit 取得 parts，供 safe_url 后续步骤使用
        parts = urlsplit(value)
        # 保存 host 的阶段状态，供 safe_url 后续判断与输出复用
        host = parts.netloc.rsplit("@", 1)[-1]
        # 经 _TICKET_PATH.sub 取得 path，供 safe_url 后续步骤使用
        path = _TICKET_PATH.sub(r"\1{ticket}", parts.path)
        # 将 urlunsplit、parts.scheme、host、path 交还调用方，作为 safe_url 的处理结果
        return urlunsplit((parts.scheme, host, path, "", ""))[:512]
    # 捕获此处列出的异常，按该分支的规则处理失败
    except ValueError:
        # 将 此分支约定的值 交还调用方，作为 safe_url 的处理结果
        return "<invalid-url>"


def redact_text(value: str, *, limit: int = 65536) -> str:
    """Remove common credential representations before limiting diagnostic text."""
    # Bound regex work, including malformed/truncated provider responses; redact before final truncation.
    text = value[: max(limit * 2, 4096)]
    # 经 _SQL_PARAMETERS.sub 取得 text，供 redact_text 后续步骤使用
    text = _SQL_PARAMETERS.sub("[parameters: REDACTED]", text)
    # 经 _URL.sub 取得 text，供 redact_text 后续步骤使用
    text = _URL.sub(lambda match: safe_url(match.group()), text)
    # 经 _TICKET_PATH.sub 取得 text，供 redact_text 后续步骤使用
    text = _TICKET_PATH.sub(r"\1{ticket}", text)
    # 经 _AUTH.sub 取得 text，供 redact_text 后续步骤使用
    text = _AUTH.sub(r"\1 [REDACTED]", text)
    # 经 _JWT.sub 取得 text，供 redact_text 后续步骤使用
    text = _JWT.sub("[REDACTED]", text)
    # 经 _PROVIDER_KEY.sub 取得 text，供 redact_text 后续步骤使用
    text = _PROVIDER_KEY.sub("[REDACTED]", text)
    # 经 _SECRET_VALUE.sub 取得 text，供 redact_text 后续步骤使用
    text = _SECRET_VALUE.sub(lambda match: match["key"] + match["separator"] + '"[REDACTED]"', text)
    # 将 text、limit、len、value、max 交还调用方，作为 redact_text 的处理结果
    return text[:limit] + ("...[truncated]" if len(text) > limit or len(value) > max(limit * 2, 4096) else "")


def redact_value(value: Any, *, depth: int = 0) -> Any:
    """Redact bounded JSON-shaped diagnostics without serializing arbitrary objects."""
    # Deep or oversized attacker-controlled error documents cannot make logging recurse indefinitely.
    if depth >= 16:
        # 将 此分支约定的值 交还调用方，作为 redact_value 的处理结果
        return "[TRUNCATED]"
    # 根据 isinstance、value、dict 识别可提前完成的路径，避免继续执行后续步骤
    if isinstance(value, dict):
        # 将 str、key、_PRIVATE_KEY.fullmatch、redact_value、item 交还调用方，作为 redact_value 的处理结果
        return {
            str(key): "[REDACTED]"
            if _PRIVATE_KEY.fullmatch(str(key).replace("-", "_"))
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else redact_value(item, depth=depth + 1)
            for key, item in list(value.items())[:256]
        }
    # 根据 isinstance、value、list 识别可提前完成的路径，避免继续执行后续步骤
    if isinstance(value, list):
        # 将 redact_value、item、value、depth 交还调用方，作为 redact_value 的处理结果
        return [redact_value(item, depth=depth + 1) for item in value[:256]]
    # 根据 isinstance、value、str 识别可提前完成的路径，避免继续执行后续步骤
    if isinstance(value, str):
        # 将 redact_text、value 交还调用方，作为 redact_value 的处理结果
        return redact_text(value)
    # 将 value、type(…).__name__、isinstance、type、bool 交还调用方，作为 redact_value 的处理结果
    return value if value is None or isinstance(value, (bool, int, float)) else type(value).__name__


def safe_error_body(body: str, content_type: str) -> str:
    """Preserve harmless error formatting while redacting JSON, SSE and plain-text credentials."""

    # Only retained error content reaches this function; normal model responses are never inspected here.
    def clean_json(text: str) -> str:
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 恢复 original 的结构化输入，后续逻辑只处理解析后的数据形状
            original = json.loads(text)
            # 经 redact_value 取得 cleaned，供 clean_json 后续步骤使用
            cleaned = redact_value(original)
            # 将 text、original、cleaned、json.dumps 交还调用方，作为 clean_json 的处理结果
            return text if original == cleaned else json.dumps(cleaned, ensure_ascii=False)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except (ValueError, RecursionError):
            # A truncated nested prompt/credential cannot safely be recovered with scalar-value regexes.
            # Retain the diagnostic prefix and discard the incomplete private field and its remaining tail.
            if text.lstrip().startswith(("{", "[")):
                # 逐轮处理 _JSON_FIELD.finditer、text，使 clean_json 按声明的范围推进
                for match in _JSON_FIELD.finditer(text):
                    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                    try:
                        # 恢复 key 的结构化输入，后续逻辑只处理解析后的数据形状
                        key = json.loads(match[1])
                    # 捕获此处列出的异常，按该分支的规则处理失败
                    except ValueError:
                        # 跳过本轮剩余步骤，继续处理下一个循环成员
                        continue
                    # 依据 _PRIVATE_KEY.fullmatch、key.replace 区分处理路径，保证 clean_json 只执行适用分支
                    if _PRIVATE_KEY.fullmatch(key.replace("-", "_")):
                        # 保存 text 的阶段状态，供 clean_json 后续判断与输出复用
                        text = text[: match.end()] + ' "[REDACTED: incomplete document]"'
                        # 结束当前循环，继续执行循环后的步骤
                        break
            # 将 redact_text、text、max、len 交还调用方，作为 clean_json 的处理结果
            return redact_text(text, limit=max(1, len(text)))

    # Parse multiline data together, while preserving harmless original bytes and all three SSE delimiters.
    if content_type.startswith("text/event-stream"):
        # 经 re.split 取得 parts，供 safe_error_body 后续步骤使用
        parts = re.split(r"(\r\n\r\n|\n\n|\r\r)", body)
        # 逐轮处理 range、len、parts，使 safe_error_body 按声明的范围推进
        for index in range(0, len(parts), 2):
            # 经 parts[索引].splitlines 取得 lines，供 safe_error_body 后续步骤使用
            lines = parts[index].splitlines(keepends=True)
            # 按此处筛选与映射规则准备 positions，限定后续处理的数据范围
            positions = [i for i, line in enumerate(lines) if line.startswith("data:")]
            # 经 Constant.join 取得 original，供 safe_error_body 后续步骤使用
            original = "\n".join(lines[i][5:].removeprefix(" ").rstrip("\r\n") for i in positions)
            # 经 clean_json 取得 cleaned，供 safe_error_body 后续步骤使用
            cleaned = clean_json(original)
            # 依据 positions、cleaned、original 区分处理路径，保证 safe_error_body 只执行适用分支
            if cleaned != original and positions:
                # 保存 first 的阶段状态，供 safe_error_body 后续判断与输出复用
                first = positions[0]
                # 保存 ending 的阶段状态，供 safe_error_body 后续判断与输出复用
                ending = lines[first][len(lines[first].rstrip("\r\n")) :]
                # 保存 lines[first] 的阶段状态，供 safe_error_body 后续判断与输出复用
                lines[first] = "data: " + cleaned + ending
                # 逐轮处理 positions，使 safe_error_body 按声明的范围推进
                for position in positions[1:]:
                    # 保存 lines[position] 的阶段状态，供 safe_error_body 后续判断与输出复用
                    lines[position] = ""
            # SSE comments/id/event lines are not JSON, but can still echo a credential in provider diagnostics.
            parts[index] = "".join(line if i in positions else redact_text(line) for i, line in enumerate(lines))
        # 将 Constant.join、parts 交还调用方，作为 safe_error_body 的处理结果
        return "".join(parts)
    # 将 clean_json、body 交还调用方，作为 safe_error_body 的处理结果
    return clean_json(body)
