"""Persistent configuration drafts and immutable batch execution receipts."""

# 模块说明：实现 workspace_models 的职责、边界和可观察行为。

# 装配 Any 依赖，使 workspace_models 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import JSON, CheckConstraint, ForeignKey, ForeignKeyConstraint, Integer, String, UniqueConstraint

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import TimestampMixin, VersionMixin


# 业务意图：Keep unsaved business changes isolated until an explicit apply.
class ProviderConfigurationDraft(TimestampMixin, VersionMixin, Base):
    """Keep unsaved business changes isolated until an explicit apply."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "provider_configuration_drafts"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("id", "enterprise_id", name="uq_provider_configuration_drafts_owner"),
        ForeignKeyConstraint(
            ["provider_id", "provider_scope_key"],
            ["providers.id", "providers.scope_key"],
            name="fk_provider_configuration_drafts_provider_scope",
        ),
        CheckConstraint(
            "provider_scope_key = CONCAT('enterprise:', enterprise_id)", name="ck_provider_configuration_drafts_scope"
        ),
        CheckConstraint("status IN ('draft', 'partial', 'completed')", name="ck_provider_configuration_drafts_status"),
        {"comment": "供应商一体配置草稿", "info": {"domain": "supply"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False, index=True)
    # 调用 mapped_column 获取 provider_id，供后续业务分支继续处理。
    provider_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    # 调用 mapped_column 获取 provider_scope_key，供后续业务分支继续处理。
    provider_scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 created_by_user_id，供后续业务分支继续处理。
    created_by_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 调用 mapped_column 获取 payload，供后续业务分支继续处理。
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, comment="配置载荷或执行结果")
    # 调用 mapped_column 获取 preview，供后续业务分支继续处理。
    preview: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True, comment="变更预览与影响范围")
    # 调用 mapped_column 获取 state_digest，供后续业务分支继续处理。
    state_digest: Mapped[str | None] = mapped_column(String(64), nullable=True, comment="预览状态摘要")
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")


# 业务意图：Record exactly what one idempotent apply did to each account.
class ProviderConfigurationOperation(TimestampMixin, Base):
    """Record exactly what one idempotent apply did to each account."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "provider_configuration_operations"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        ForeignKeyConstraint(
            ["draft_id", "enterprise_id"],
            ["provider_configuration_drafts.id", "provider_configuration_drafts.enterprise_id"],
            name="fk_provider_configuration_operations_draft_owner",
        ),
        CheckConstraint("status IN ('partial', 'completed')", name="ck_provider_configuration_operations_status"),
        CheckConstraint("draft_version > 0", name="ck_provider_configuration_operations_revision"),
        {"comment": "供应商配置执行回执", "info": {"domain": "supply", "immutable_after_publish": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False, index=True)
    # 调用 mapped_column 获取 draft_id，供后续业务分支继续处理。
    draft_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    # 调用 mapped_column 获取 draft_version，供后续业务分支继续处理。
    draft_version: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 applied_by_user_id，供后续业务分支继续处理。
    applied_by_user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, comment="执行人用户ID"
    )
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 result，供后续业务分支继续处理。
    result: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, comment="配置载荷或执行结果")
