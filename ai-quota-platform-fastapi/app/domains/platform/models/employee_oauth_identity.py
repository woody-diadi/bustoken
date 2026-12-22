"""Enterprise OAuth identities explicitly bound to local employees."""

# 模块说明：实现 employee_oauth_identity 的职责、边界和可观察行为。

# 装配 UTC, datetime 依赖，使 employee_oauth_identity 使用标准接口完成其职责
from datetime import UTC, datetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint, func

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# Public timestamps identify UTC and never trigger expired-column lazy loads.
from app.domains.model_support import loaded_column_value

# 复用共享边界 app.utils.serialization，避免在本模块复制其规则
from app.utils.serialization import json_value


# 业务意图：A verified enterprise IdP subject that may sign in as one employee.
class EmployeeOAuthIdentity(Base):
    """A verified enterprise IdP subject that may sign in as one employee."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "employee_oauth_identities"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("sso_config_id", "subject", name="uq_employee_oauth_config_subject"),
        UniqueConstraint("sso_config_id", "user_id", name="uq_employee_oauth_config_user"),
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 user_id，供后续业务分支继续处理。
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # 调用 mapped_column 获取 sso_config_id，供后续业务分支继续处理。
    sso_config_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("sso_configs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # 调用 mapped_column 获取 subject，供后续业务分支继续处理。
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    # 调用 mapped_column 获取 email，供后续业务分支继续处理。
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # 调用 mapped_column 获取 bound_at，供后续业务分支继续处理。
    bound_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    # 调用 mapped_column 获取 last_verified_at，供后续业务分支继续处理。
    last_verified_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    # 调用 mapped_column 获取 updated_at，供后续业务分支继续处理。
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )

    # 业务意图：将已绑定的企业 IdP 身份投影为不含内部关联对象的接口字典。
    def to_dict(self) -> dict:
        """将已绑定的企业 IdP 身份投影为不含内部关联对象的接口字典。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "id": self.id,
            "sso_config_id": self.sso_config_id,
            "provider_code": None,
            "provider_name": None,
            "email": self.email,
            "bound_at": json_value(loaded_column_value(self, "bound_at")),
            "last_verified_at": json_value(loaded_column_value(self, "last_verified_at")),
        }
