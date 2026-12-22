"""
============================================
删除操作工具模块
============================================

本模块提供统一的删除操作工具函数，支持物理删除和逻辑删除两种模式。
通过全局配置 settings.DELETE_MODE 控制删除行为：
    - physical: 物理删除，直接从数据库中移除记录
    - logical:  逻辑删除，设置 deleted_at 时间戳标记记录为"已删除"，
                保留数据但查询时自动过滤

逻辑删除适用于需要保留审计痕迹或支持数据恢复的场景，
物理删除适用于数据清理或合规要求需要彻底删除的场景。

使用方式：
    from app.utils.delete_utils import perform_delete
    await perform_delete(db_session, user_object)
"""

# 模块说明：实现 delete_utils 的职责、边界和可观察行为。

# 装配 UTC, datetime 依赖，使 delete_utils 使用标准接口完成其职责
from datetime import UTC, datetime

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings


# 准备 DELETE_MODE_PHYSICAL，作为当前流程的中间状态或输出数据。
DELETE_MODE_PHYSICAL = "physical"
# 准备 DELETE_MODE_LOGICAL，作为当前流程的中间状态或输出数据。
DELETE_MODE_LOGICAL = "logical"


# 业务意图：执行逻辑删除操作。
async def soft_delete(obj) -> None:
    """
    执行逻辑删除操作。

    将数据对象的 deleted_at 字段设置为当前 UTC 时间，标记为已删除状态。
    被逻辑删除的记录在常规查询中会被自动过滤（需模型层支持），
    但数据仍保留在数据库中，支持后续恢复或审计追溯。

    参数说明：
        obj: 数据库模型实例，需包含 deleted_at 属性（datetime 类型）

    返回值：
        无，直接修改传入对象的 deleted_at 属性

    注意：
        - 仅当对象包含 deleted_at 属性时才执行操作
        - 不自动提交事务，需调用方自行处理 session.commit()
    """
    # 根据 hasattr(obj, 'deleted_at') 选择对应业务分支。
    if hasattr(obj, "deleted_at"):
        # 调用 now 获取 obj.deleted_at，供后续业务分支继续处理。
        obj.deleted_at = datetime.now(UTC)


# 业务意图：根据系统配置执行物理或逻辑删除的统一入口。
async def perform_delete(db, obj) -> None:
    """
    根据系统配置执行物理或逻辑删除的统一入口。

    根据 settings.DELETE_MODE 的值决定删除策略：
        - 逻辑删除模式：调用 soft_delete() 设置 deleted_at 时间戳
        - 其他模式（物理删除）：直接调用 db.delete() 从数据库移除记录

    参数说明：
        db: 数据库会话对象（AsyncSession），用于执行数据库操作
        obj: 数据库模型实例，标识要删除的数据记录

    返回值：
        无，操作结果通过传入的 db 会话对象持久化

    注意：
        - 不自动提交事务，调用方需在合适时机执行 session.commit()
        - 物理删除后数据不可恢复，请谨慎使用
    """
    # 根据 settings.DELETE_MODE == DELETE_MODE_LOGICAL 选择对应业务分支。
    if settings.DELETE_MODE == DELETE_MODE_LOGICAL:
        # 调用 soft_delete 完成当前阶段的外部交互或状态处理。
        await soft_delete(obj)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 delete 完成当前阶段的外部交互或状态处理。
        await db.delete(obj)
