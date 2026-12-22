"""Enterprise CEL content safety rules."""

# 模块说明：实现 cel_rule 的职责、边界和可观察行为。

# 装配 UTC, datetime 依赖，使 cel_rule 使用标准接口完成其职责
from datetime import UTC, datetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base


# 业务意图：企业级 CEL 内容安全规则及其作用域、动作和启用状态。
class CelRule(Base):
    """企业级 CEL 内容安全规则及其作用域、动作和启用状态。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "cel_rules"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (UniqueConstraint("enterprise_id", "name", name="uk_cel_rule_enterprise_name"),)

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False, index=True)
    # 调用 mapped_column 获取 name，供后续业务分支继续处理。
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    # 调用 mapped_column 获取 description，供后续业务分支继续处理。
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 调用 mapped_column 获取 expression，供后续业务分支继续处理。
    expression: Mapped[str] = mapped_column(Text, nullable=False)
    # 调用 mapped_column 获取 scope，供后续业务分支继续处理。
    scope: Mapped[str] = mapped_column(String(16), nullable=False, default="both")
    # 调用 mapped_column 获取 action，供后续业务分支继续处理。
    action: Mapped[str] = mapped_column(String(16), nullable=False, default="block")
    # 调用 mapped_column 获取 severity，供后续业务分支继续处理。
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    # 调用 mapped_column 获取 priority，供后续业务分支继续处理。
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # 调用 mapped_column 获取 enabled，供后续业务分支继续处理。
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # 调用 mapped_column 获取 created_at，供后续业务分支继续处理。
    created_at: Mapped[datetime | None] = mapped_column(DateTime, server_default=func.now())
    # 调用 mapped_column 获取 updated_at，供后续业务分支继续处理。
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime, server_default=func.now(), onupdate=lambda: datetime.now(UTC).replace(tzinfo=None)
    )
    # 调用 mapped_column 获取 deleted_at，供后续业务分支继续处理。
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
