"""语言设置服务模块."""

# 模块说明：实现 language_service 的职责、边界和可观察行为。

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.exceptions，避免在本模块复制其规则
from app.core.exceptions import BusinessError

# 复用共享边界 app.core.transaction，避免在本模块复制其规则
from app.core.transaction import transactional

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.i18n，避免在本模块复制其规则
from app.i18n import SUPPORTED_LANGUAGES


# 业务意图：语言设置服务：提供语言偏好管理操作.
class LanguageService:
    """语言设置服务：提供语言偏好管理操作."""

    # 业务意图：更新用户语言偏好.
    @staticmethod
    @transactional
    async def update_user_language(db: AsyncSession, user_id: int, language: str) -> None:
        """更新用户语言偏好.

        Args:
            db: 异步数据库会话
            user_id: 用户ID
            language: 语言代码

        Raises:
            ValueError: 当语言代码无效时抛出
        """
        # 根据 language not in [lang.value for lang in SUPPORTED_LANGUAGES] 选择对应业务分支。
        if language not in [lang.value for lang in SUPPORTED_LANGUAGES]:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise BusinessError("COMMON_PARAM_ERROR")

        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await db.execute(update(User).where(User.id == user_id).values(preferred_language=language))
