"""语言配置模块。"""

# 模块说明：实现 config 的职责、边界和可观察行为。

# 装配 Enum, StrEnum 依赖，使 config 使用标准接口完成其职责
from enum import Enum, StrEnum


# 业务意图：支持的语言枚举。
class Language(StrEnum):
    """支持的语言枚举。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 config 后续判断与输出复用
    __format__ = Enum.__format__
    # 准备 CHINESE，作为当前流程的中间状态或输出数据。
    CHINESE = "zh-CN"
    # 准备 ENGLISH，作为当前流程的中间状态或输出数据。
    ENGLISH = "en"


# 默认语言
DEFAULT_LANGUAGE = Language.CHINESE

# 支持的语言列表
SUPPORTED_LANGUAGES = [Language.CHINESE, Language.ENGLISH]
