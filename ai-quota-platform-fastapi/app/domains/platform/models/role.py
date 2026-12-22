"""Custom functional-role model.

Assignable permissions are generated from front-end navigation and registered
authenticated FastAPI routes.  This model intentionally owns no static
permission registry and no department scope.
"""

# 模块说明：实现 role 的职责、边界和可观察行为。

# 装配 UTC, datetime 依赖，使 role 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Any 依赖，使 role 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint, func

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column, relationship

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# Public timestamps identify UTC and never trigger expired-column lazy loads.
from app.domains.model_support import loaded_column_value

# 复用共享边界 app.domains.platform.permission_catalog，避免在本模块复制其规则
from app.domains.platform.permission_catalog import validate_permission_keys

# 复用共享边界 app.utils.serialization，避免在本模块复制其规则
from app.utils.serialization import json_value


# 业务意图：Validate generated keys while retaining old ``resource.action`` data.
def validate_permissions(permissions: list, available_function_permissions=None) -> bool:
    """Validate generated keys while retaining old ``resource.action`` data."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return validate_permission_keys(
        permissions,
        available_function_permissions=available_function_permissions,
    )


# 业务意图：Functional permissions reusable across users in one enterprise.
class Role(Base):
    """Functional permissions reusable across users in one enterprise.

    ``permissions`` stores generated ``menu.*`` and ``function.*`` keys.
    ``enterprise_id`` owns tenant isolation.  Department data scope belongs to
    ``User.department_id`` and is deliberately not duplicated here.
    """

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "roles"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (UniqueConstraint("code", "enterprise_id", name="uq_role_code_enterprise"),)

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    # 调用 mapped_column 获取 name，供后续业务分支继续处理。
    name: Mapped[str] = mapped_column(String(64), nullable=False, comment="角色名称")
    # 调用 mapped_column 获取 code，供后续业务分支继续处理。
    code: Mapped[str] = mapped_column(String(64), nullable=False, index=True, comment="角色编码，同企业下唯一")
    # 调用 mapped_column 获取 description，供后续业务分支继续处理。
    description: Mapped[str | None] = mapped_column(String(256), nullable=True, comment="描述")
    # 调用 mapped_column 获取 permissions，供后续业务分支继续处理。
    permissions: Mapped[Any | None] = mapped_column(JSON, nullable=True, comment="权限列表(JSON)")
    # 调用 mapped_column 获取 is_system，供后续业务分支继续处理。
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, comment="是否系统内置")
    # 调用 mapped_column 获取 is_active，供后续业务分支继续处理。
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, comment="是否启用")
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("enterprises.id"), nullable=True, index=True, comment="所属企业ID"
    )
    # 调用 mapped_column 获取 created_by，供后续业务分支继续处理。
    created_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True, comment="创建人用户ID"
    )
    # 调用 mapped_column 获取 created_at，供后续业务分支继续处理。
    created_at: Mapped[datetime | None] = mapped_column(DateTime, server_default=func.now(), comment="创建时间")
    # 调用 mapped_column 获取 updated_at，供后续业务分支继续处理。
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        server_default=func.now(),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
        comment="更新时间",
    )
    # 调用 mapped_column 获取 deleted_at，供后续业务分支继续处理。
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True, default=None, comment="软删除时间(NULL表示未删除)"
    )

    # 调用 relationship 获取 enterprise_rel，供后续业务分支继续处理。
    enterprise_rel = relationship("Enterprise", foreign_keys=[enterprise_id], lazy="selectin")
    # 调用 relationship 获取 creator，供后续业务分支继续处理。
    creator = relationship("User", foreign_keys=[created_by], back_populates="created_roles")
    # 调用 relationship 获取 assigned_users，供后续业务分支继续处理。
    assigned_users = relationship("User", foreign_keys="User.custom_role_id", back_populates="custom_role")

    # 业务意图：Serialize the role for API responses.
    def to_dict(self) -> dict:
        """Serialize the role for API responses."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "id": self.id,
            "name": self.name,
            "code": self.code,
            "description": self.description,
            "permissions": self.permissions or [],
            "is_system": self.is_system,
            "is_active": self.is_active,
            "enterprise_id": self.enterprise_id,
            "enterprise_name": self.enterprise_rel.name if self.enterprise_rel else None,
            "created_by": self.created_by,
            "created_at": json_value(loaded_column_value(self, "created_at")),
            "updated_at": json_value(loaded_column_value(self, "updated_at")),
        }
