"""
国际化模块。

提供错误消息和界面文案的多语言支持。
"""

# 模块说明：实现 __init__ 的职责、边界和可观察行为。

# 复用共享边界 app.i18n.config，避免在本模块复制其规则
from app.i18n.config import DEFAULT_LANGUAGE, SUPPORTED_LANGUAGES, Language

# 复用共享边界 app.i18n.translator，避免在本模块复制其规则
from app.i18n.translator import get_message, is_error_code, resolve_error_message


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "DEFAULT_LANGUAGE",
    "SUPPORTED_LANGUAGES",
    "Language",
    "get_message",
    "is_error_code",
    "resolve_error_message",
]
