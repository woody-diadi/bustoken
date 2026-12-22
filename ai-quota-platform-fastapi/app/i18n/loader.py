"""语言文件加载器，支持缓存。"""

# 模块说明：实现 loader 的职责、边界和可观察行为。

# 装配 json 依赖，使 loader 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 loader 使用标准接口完成其职责
from pathlib import Path

# 复用共享边界 app.i18n.config，避免在本模块复制其规则
from app.i18n.config import DEFAULT_LANGUAGE, Language


# 业务意图：语言文件加载器。
class LocaleLoader:
    """语言文件加载器。"""

    # 业务意图：初始化语言文件目录和翻译缓存。
    def __init__(self):
        """初始化语言文件目录和翻译缓存。"""
        # 准备 self._cache，作为当前流程的中间状态或输出数据。
        self._cache: dict[str, dict[str, str]] = {}
        # 准备 self._locales_dir，作为当前流程的中间状态或输出数据。
        self._locales_dir = Path(__file__).parent / "locales"

    # 业务意图：加载语言文件。
    def load(self, lang: Language, category: str = "errors") -> dict[str, str]:
        """
        加载语言文件。

        Args:
            lang: 语言代码
            category: 文件类别（errors/messages）

        Returns:
            翻译字典
        """
        # 准备 cache_key，作为当前流程的中间状态或输出数据。
        cache_key = f"{lang.value}:{category}"
        # 根据 cache_key in self._cache 选择对应业务分支。
        if cache_key in self._cache:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._cache[cache_key]

        # 准备 file_path，作为当前流程的中间状态或输出数据。
        file_path = self._locales_dir / lang.value / f"{category}.json"
        # 根据 not file_path.exists() 选择对应业务分支。
        if not file_path.exists():
            # 回退到默认语言
            file_path = self._locales_dir / DEFAULT_LANGUAGE.value / f"{category}.json"

        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            with open(file_path, encoding="utf-8") as f:
                # 调用 load 获取 data，供后续业务分支继续处理。
                data: dict[str, str] = json.load(f)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (FileNotFoundError, json.JSONDecodeError):
            # 准备 data，作为当前流程的中间状态或输出数据。
            data = {}

        # 准备 self._cache[cache_key]，作为当前流程的中间状态或输出数据。
        self._cache[cache_key] = data
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return data

    # 业务意图：清除缓存，用于热更新语言文件。
    def clear_cache(self):
        """清除缓存，用于热更新语言文件。"""
        # 调用 clear 完成当前阶段的外部交互或状态处理。
        self._cache.clear()


# 全局实例
locale_loader = LocaleLoader()
