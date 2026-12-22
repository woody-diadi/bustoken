"""Durable audit outbox and per-scope hash-chain head."""

# 模块说明：实现 audit_task 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime 依赖，使 audit_task 使用标准接口完成其职责
from datetime import datetime

# 装配 Any 依赖，使 audit_task 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import TimestampMixin, UtcDateTime, VersionMixin


# 业务意图：A transactional audit intent consumed directly by the Poller.
class AuditOutboxEvent(TimestampMixin, VersionMixin, Base):
    """A transactional audit intent consumed directly by the Poller."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "audit_outbox_events"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("event_id", name="uq_audit_outbox_events_event"),
        CheckConstraint("payload_version > 0", name="audit_outbox_payload_version"),
        CheckConstraint("publish_attempts >= 0", name="audit_outbox_publish_attempts"),
        CheckConstraint(
            "published_at IS NULL OR published_at >= created_at",
            name="audit_outbox_publication_order",
        ),
        CheckConstraint(
            "processed_at IS NULL OR published_at IS NOT NULL",
            name="audit_outbox_processing_order",
        ),
        Index("ix_audit_outbox_ready", "published_at", "available_at", "id"),
        Index("ix_audit_outbox_processed", "processed_at", "id"),
        {"info": {"domain": "platform", "reliability": "transactional_outbox"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 event_id，供后续业务分支继续处理。
    event_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("enterprises.id"),
        nullable=True,
    )
    # 调用 mapped_column 获取 payload_version，供后续业务分支继续处理。
    payload_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    # 调用 mapped_column 获取 payload，供后续业务分支继续处理。
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 available_at，供后续业务分支继续处理。
    available_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 published_at，供后续业务分支继续处理。
    published_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 processed_at，供后续业务分支继续处理。
    processed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 audit_log_id，供后续业务分支继续处理。
    audit_log_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 publish_attempts，供后续业务分支继续处理。
    publish_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 last_error_code，供后续业务分支继续处理。
    last_error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)


# 业务意图：Serialized pointer for one system or enterprise audit hash chain.
class AuditChainHead(TimestampMixin, VersionMixin, Base):
    """Serialized pointer for one system or enterprise audit hash chain."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "audit_chain_heads"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("enterprise_id", name="uq_audit_chain_heads_enterprise"),
        CheckConstraint(
            "(scope_key = 'system' AND enterprise_id IS NULL) OR "
            "(scope_key = CONCAT('enterprise:', enterprise_id) AND enterprise_id IS NOT NULL)",
            name="audit_chain_heads_scope",
        ),
        {"info": {"domain": "platform", "serialization": "row_lock"}},
    )

    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("enterprises.id"),
        nullable=True,
    )
    # 调用 mapped_column 获取 last_audit_id，供后续业务分支继续处理。
    last_audit_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 last_hash，供后续业务分支继续处理。
    last_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["AuditChainHead", "AuditOutboxEvent"]
