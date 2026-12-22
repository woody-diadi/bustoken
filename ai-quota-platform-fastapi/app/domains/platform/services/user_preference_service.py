"""Persistence operations for authenticated user preferences.

登录用户偏好持久化服务。

按 user_id + preference_key 读写 JSON 偏好。当前调用方是
app.domains.platform.api.preferences 的 dashboard 布局接口
（GET/PUT/DELETE /api/v1/user/preferences/dashboard）。
"""

# 模块说明：实现 user_preference_service 的职责、边界和可观察行为。

# 装配 Any 依赖，使 user_preference_service 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.transaction，避免在本模块复制其规则
from app.core.transaction import transactional

# 复用共享边界 app.domains.platform.models.user_preference，避免在本模块复制其规则
from app.domains.platform.models.user_preference import UserPreference


# 业务意图：Read and mutate preferences scoped to one user.
class UserPreferenceService:
    """Read and mutate preferences scoped to one user.

    按单一用户隔离读写偏好记录，不处理跨用户查询。
    """

    # 业务意图：读取指定用户的一条偏好。
    @staticmethod
    async def get(db: AsyncSession, user_id: int, preference_key: str) -> UserPreference | None:
        """读取指定用户的一条偏好。

        调用方：GET /api/v1/user/preferences/dashboard，以及本服务的 set/delete。

        Args:
            db: 异步数据库会话。
            user_id: 偏好所属用户 ID。
            preference_key: 偏好键；当前 API 固定使用 dashboard。

        Returns:
            匹配的 UserPreference；不存在时返回 None。
        """
        # 调用 execute 获取 result，供后续业务分支继续处理。
        result = await db.execute(
            select(UserPreference).where(
                UserPreference.user_id == user_id,
                UserPreference.preference_key == preference_key,
            )
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return result.scalar_one_or_none()

    # 业务意图：创建或覆盖指定偏好，并递增 revision。
    @staticmethod
    @transactional
    async def set(
        db: AsyncSession,
        *,
        user_id: int,
        enterprise_id: int | None,
        preference_key: str,
        value: dict[str, Any],
    ) -> UserPreference:
        """创建或覆盖指定偏好，并递增 revision。

        调用方：PUT /api/v1/user/preferences/dashboard。
        记录不存在时插入 revision=1；已存在则覆盖 value，并把 enterprise_id
        同步为当前用户所属企业。

        Args:
            db: 异步数据库会话。
            user_id: 偏好所属用户 ID。
            enterprise_id: 用户当前企业 ID，允许为 None。
            preference_key: 偏好键。
            value: 已由 API 校验过大小的 JSON 对象。

        Returns:
            持久化后的 UserPreference。
        """
        # 调用 get 获取 preference，供后续业务分支继续处理。
        preference = await UserPreferenceService.get(db, user_id, preference_key)
        # 根据 preference is None 选择对应业务分支。
        if preference is None:
            # 调用 UserPreference 获取 preference，供后续业务分支继续处理。
            preference = UserPreference(
                user_id=user_id,
                enterprise_id=enterprise_id,
                preference_key=preference_key,
                preference_value=value,
                revision=1,
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            db.add(preference)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 准备 preference.enterprise_id，作为当前流程的中间状态或输出数据。
            preference.enterprise_id = enterprise_id
            # 准备 preference.preference_value，作为当前流程的中间状态或输出数据。
            preference.preference_value = value
            # 准备 preference.revision，作为当前流程的中间状态或输出数据。
            preference.revision += 1
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 先取回 MySQL 生成的时间列，避免事务提交后序列化触发异步懒加载。
        await db.refresh(preference)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return preference

    # 业务意图：物理删除指定偏好。
    @staticmethod
    @transactional
    async def delete(db: AsyncSession, user_id: int, preference_key: str) -> bool:
        """物理删除指定偏好。

        调用方：DELETE /api/v1/user/preferences/dashboard。
        记录不存在时返回 False，不视为错误。

        Args:
            db: 异步数据库会话。
            user_id: 偏好所属用户 ID。
            preference_key: 偏好键。

        Returns:
            删除成功为 True；记录不存在为 False。
        """
        # 调用 get 获取 preference，供后续业务分支继续处理。
        preference = await UserPreferenceService.get(db, user_id, preference_key)
        # 根据 preference is None 选择对应业务分支。
        if preference is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return False
        # 调用 delete 完成当前阶段的外部交互或状态处理。
        await db.delete(preference)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return True
