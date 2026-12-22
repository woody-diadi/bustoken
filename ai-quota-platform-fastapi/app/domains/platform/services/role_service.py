"""
角色管理服务模块.

该模块提供角色的增删改查（CRUD）写操作，包括创建角色、更新角色、删除角色等功能。
所有方法均使用 @transactional 装饰器确保数据库事务一致性。

主要功能:
    - 创建角色：支持角色名称、描述、权限等配置
    - 更新角色：支持部分字段更新
    - 删除角色：支持物理删除和逻辑删除

使用方式:
    from app.domains.platform.services.role_service import RoleService
    result = await RoleService.create_role(db, name="自定义角色")
"""

# 模块说明：实现 role_service 的职责、边界和可观察行为。

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.exceptions，避免在本模块复制其规则
from app.core.exceptions import BusinessError

# 复用共享边界 app.core.transaction，避免在本模块复制其规则
from app.core.transaction import transactional

# 复用共享边界 app.domains.platform.models.role，避免在本模块复制其规则
from app.domains.platform.models.role import Role

# 复用共享边界 app.domains.platform.permission_catalog，避免在本模块复制其规则
from app.domains.platform.permission_catalog import validate_permission_keys


# 业务意图：角色管理写操作服务.
class RoleService:
    """角色管理写操作服务.

    提供角色的增删改查（CRUD）写操作，所有方法均为静态方法。

    Attributes:
        无实例属性，所有方法均为静态方法
    """

    # 业务意图：创建新角色.
    @staticmethod
    @transactional
    async def create_role(db: AsyncSession, *, name: str, **kwargs) -> dict:
        """创建新角色.

        Args:
            db: 异步数据库会话，用于执行数据库操作
            name: 角色名称
            **kwargs: 可选参数，包括:
                - code: 角色编码
                - description: 角色描述
                - permissions: 权限列表，默认为空列表
                - is_system: 是否系统角色，默认为 False
                - is_active: 是否启用，默认为 True
                - enterprise_id: 企业ID
                - created_by: 创建人用户ID

        Returns:
            dict: 创建成功的角色信息（字典格式）
        """
        # 调用 Role 获取 role，供后续业务分支继续处理。
        role = Role(
            name=name,
            code=kwargs.get("code"),
            description=kwargs.get("description"),
            permissions=RoleService._validate_permissions(kwargs.get("permissions", [])),
            is_system=kwargs.get("is_system", False),
            is_active=kwargs.get("is_active", True),
            enterprise_id=kwargs.get("enterprise_id"),
            created_by=kwargs.get("created_by"),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(role)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 调用 refresh 完成当前阶段的外部交互或状态处理。
        await db.refresh(role)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return role.to_dict() if hasattr(role, "to_dict") else {"id": role.id, "name": role.name}

    # 业务意图：更新角色信息.
    @staticmethod
    @transactional
    async def update_role(db: AsyncSession, role_id: int, **kwargs) -> dict:
        """更新角色信息.

        支持部分字段更新，仅更新 kwargs 中提供的字段。

        Args:
            db: 异步数据库会话，用于执行数据库操作
            role_id: 角色ID
            **kwargs: 可选参数，包括:
                - name: 角色名称
                - description: 角色描述
                - permissions: 权限列表
                - is_active: 是否启用

        Returns:
            dict: 更新后的角色信息（字典格式）

        Raises:
            BusinessError: 当角色不存在时抛出（错误码404）
        """
        # 调用 execute 获取 r，供后续业务分支继续处理。
        r = await db.execute(select(Role).where(Role.id == role_id))
        # 调用 scalar_one_or_none 获取 role，供后续业务分支继续处理。
        role = r.scalar_one_or_none()
        # 根据 not role 选择对应业务分支。
        if not role:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise BusinessError("ROLE_NOT_FOUND", 404)
        # 遍历 ('name', 'description', 'permissions', 'is_active')，逐项执行当前集合的处理逻辑。
        for field in ("name", "description", "permissions", "is_active"):
            # 根据 field in kwargs 选择对应业务分支。
            if field in kwargs:
                # 准备 value，作为当前流程的中间状态或输出数据。
                value = kwargs[field]
                # 根据 field == 'permissions' 选择对应业务分支。
                if field == "permissions":
                    # 调用 _validate_permissions 获取 value，供后续业务分支继续处理。
                    value = RoleService._validate_permissions(value)
                # 调用 setattr 完成当前阶段的外部交互或状态处理。
                setattr(role, field, value)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 调用 refresh 完成当前阶段的外部交互或状态处理。
        await db.refresh(role)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return role.to_dict() if hasattr(role, "to_dict") else {"id": role.id, "name": role.name}

    # 业务意图：删除角色.
    @staticmethod
    @transactional
    async def delete_role(db: AsyncSession, role_id: int) -> dict:
        """删除角色.

        根据 DELETE_MODE 配置执行物理删除或逻辑删除。

        Args:
            db: 异步数据库会话，用于执行数据库操作
            role_id: 角色ID

        Returns:
            dict: 包含以下字段的字典:
                - id (int): 被删除的角色ID

        Raises:
            BusinessError: 当角色不存在时抛出（错误码404）
        """
        # 调用 execute 获取 r，供后续业务分支继续处理。
        r = await db.execute(select(Role).where(Role.id == role_id))
        # 调用 scalar_one_or_none 获取 role，供后续业务分支继续处理。
        role = r.scalar_one_or_none()
        # 根据 not role 选择对应业务分支。
        if not role:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise BusinessError("ROLE_NOT_FOUND", 404)

        # 复用共享边界 app.utils.delete_utils，避免在本模块复制其规则
        from app.utils.delete_utils import perform_delete

        # 调用 perform_delete 完成当前阶段的外部交互或状态处理。
        await perform_delete(db, role)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"id": role_id}

    # 业务意图：Reject malformed permission names and duplicate entries.
    @staticmethod
    def _validate_permissions(permissions: list[str]) -> list[str]:
        """Reject malformed permission names and duplicate entries."""
        # 根据 not validate_permission_keys(permissions) 选择对应业务分支。
        if not validate_permission_keys(permissions):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise BusinessError("ROLE_PERMISSION_INVALID", 400)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return permissions
