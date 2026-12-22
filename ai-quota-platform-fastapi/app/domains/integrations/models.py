"""Cross-domain mappings for retained content-safety features."""

# 模块说明：实现 models 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime 依赖，使 models 使用标准接口完成其职责
from datetime import datetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import UtcDateTime


# 业务意图：Append-only content-safety event attributed to the new AccessKey.
class ContentValidationEvent(Base):
    """Append-only content-safety event attributed to the new AccessKey."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "content_validation_events"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("enterprise_id", "chain_sequence", name="uq_content_event_chain_sequence"),
        UniqueConstraint("event_uid", name="uq_content_event_uid"),
        Index("ix_content_event_enterprise_created", "enterprise_id", "created_at"),
        Index("ix_content_event_enterprise_stage_created", "enterprise_id", "stage", "created_at"),
        Index("ix_content_event_enterprise_action_created", "enterprise_id", "action", "created_at"),
        Index("ix_content_event_request", "request_id"),
        Index("ix_content_event_user_created", "user_id", "created_at"),
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    # Immutable identity snapshots survive legitimate business-identity deletion.
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 user_id，供后续业务分支继续处理。
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 access_key_id，供后续业务分支继续处理。
    access_key_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 event_uid，供后续业务分支继续处理。
    event_uid: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # 调用 mapped_column 获取 chain_version，供后续业务分支继续处理。
    chain_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 chain_id，供后续业务分支继续处理。
    chain_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # 调用 mapped_column 获取 chain_sequence，供后续业务分支继续处理。
    chain_sequence: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 previous_event_hash，供后续业务分支继续处理。
    previous_event_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 event_hash，供后续业务分支继续处理。
    event_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 request_id，供后续业务分支继续处理。
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 protocol_type，供后续业务分支继续处理。
    protocol_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # 调用 mapped_column 获取 request_model，供后续业务分支继续处理。
    request_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # 调用 mapped_column 获取 stage，供后续业务分支继续处理。
    stage: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 tier，供后续业务分支继续处理。
    tier: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 event_type，供后续业务分支继续处理。
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 rule_id，供后续业务分支继续处理。
    rule_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 provider，供后续业务分支继续处理。
    provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # 调用 mapped_column 获取 decision，供后续业务分支继续处理。
    decision: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # 调用 mapped_column 获取 action，供后续业务分支继续处理。
    action: Mapped[str] = mapped_column(String(16), nullable=False, default="log")
    # 调用 mapped_column 获取 severity，供后续业务分支继续处理。
    severity: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # 调用 mapped_column 获取 content_hash，供后续业务分支继续处理。
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 masked_excerpt，供后续业务分支继续处理。
    masked_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 调用 mapped_column 获取 matched_paths，供后续业务分支继续处理。
    matched_paths: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 llm_sensitive，供后续业务分支继续处理。
    llm_sensitive: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # 调用 mapped_column 获取 llm_response_json，供后续业务分支继续处理。
    llm_response_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 provider_response_json，供后续业务分支继续处理。
    provider_response_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 latency_ms，供后续业务分支继续处理。
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 error_code，供后续业务分支继续处理。
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 error_message，供后续业务分支继续处理。
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 调用 mapped_column 获取 metadata_json，供后续业务分支继续处理。
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 created_at，供后续业务分支继续处理。
    created_at: Mapped[datetime] = mapped_column(
        UtcDateTime,
        nullable=False,
        server_default=func.now(),
    )
