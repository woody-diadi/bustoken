"""Per-user persisted UI preferences."""

# 模块说明：实现 user_preference 的职责、边界和可观察行为。

# 装配 UTC, datetime 依赖，使 user_preference 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Any 依赖，使 user_preference 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, UniqueConstraint, func

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base


# 业务意图：A namespaced JSON preference owned by one authenticated user.
class UserPreference(Base):
    """A namespaced JSON preference owned by one authenticated user."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "user_preferences"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (UniqueConstraint("user_id", "preference_key", name="uq_user_preferences_user_key"),)

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 user_id，供后续业务分支继续处理。
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 preference_key，供后续业务分支继续处理。
    preference_key: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 preference_value，供后续业务分支继续处理。
    preference_value: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 revision，供后续业务分支继续处理。
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    # 调用 mapped_column 获取 created_at，供后续业务分支继续处理。
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    # 调用 mapped_column 获取 updated_at，供后续业务分支继续处理。
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )
