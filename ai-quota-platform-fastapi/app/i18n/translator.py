"""翻译函数模块。"""

# 模块说明：实现 translator 的职责、边界和可观察行为。

# 装配 suppress 依赖，使 translator 使用标准接口完成其职责
from contextlib import suppress

# 装配 re 依赖，使 translator 使用标准接口完成其职责
import re

# 装配 Any 依赖，使 translator 使用标准接口完成其职责
from typing import Any

# 复用共享边界 app.i18n.config，避免在本模块复制其规则
from app.i18n.config import DEFAULT_LANGUAGE, Language

# 复用共享边界 app.i18n.loader，避免在本模块复制其规则
from app.i18n.loader import locale_loader


# 业务意图：获取翻译后的消息。
def get_message(key: str, lang: str | None = None, category: str = "errors", **kwargs: Any) -> str:
    """
    获取翻译后的消息。

    Args:
        key: 错误码，如 "AUTH_LOGIN_FAILED"
        lang: 语言代码，默认使用DEFAULT_LANGUAGE
        category: 文件类别
        kwargs: 动态参数，如 user_count=5

    Returns:
        翻译后的消息，如果找不到则返回key本身
    """
    # 根据 lang is None 选择对应业务分支。
    if lang is None:
        # 准备 lang，作为当前流程的中间状态或输出数据。
        lang = DEFAULT_LANGUAGE.value

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 Language 获取 language，供后续业务分支继续处理。
        language = Language(lang)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError:
        # 准备 language，作为当前流程的中间状态或输出数据。
        language = DEFAULT_LANGUAGE

    # 调用 load 获取 translations，供后续业务分支继续处理。
    translations = locale_loader.load(language, category)
    # 调用 get 获取 message，供后续业务分支继续处理。
    message = translations.get(key, key)

    # 支持参数插值
    if kwargs:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with suppress(KeyError, IndexError):
            # 调用 format 获取 message，供后续业务分支继续处理。
            message = message.format(**kwargs)

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return message


# 调用 compile 获取 _ERROR_CODE_RE，供后续业务分支继续处理。
_ERROR_CODE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*_[A-Za-z0-9_]+$")


# 业务意图：Return True when value looks like a snake_case error code.
def is_error_code(value: str) -> bool:
    """Return True when value looks like a snake_case error code."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return bool(isinstance(value, str) and _ERROR_CODE_RE.fullmatch(value))


# 业务意图：Translate a snake_case error code; otherwise return the original text.
def resolve_error_message(
    code_or_message: str,
    lang: str | None = None,
    fallback: str | None = None,
    **kwargs: Any,
) -> str:
    """Translate a snake_case error code; otherwise return the original text.

    `provider_not_found` and `PROVIDER_NOT_FOUND` share the same locale entry.
    Strings with spaces are treated as ready-made messages.
    Missing translations fall back to `fallback`, then the original value.
    """
    # 根据 not is_error_code(code_or_message) 选择对应业务分支。
    if not is_error_code(code_or_message):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return code_or_message if isinstance(code_or_message, str) else str(code_or_message)

    # 调用 upper 获取 key，供后续业务分支继续处理。
    key = code_or_message.upper()
    # 调用 get_message 获取 translated，供后续业务分支继续处理。
    translated = get_message(key, lang=lang, **kwargs)
    # 根据 translated != key 选择对应业务分支。
    if translated != key:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return translated
    # 根据 fallback 选择对应业务分支。
    if fallback:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return fallback
    # 根据 code_or_message.isupper() 选择对应业务分支。
    if code_or_message.isupper():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return key
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return code_or_message
