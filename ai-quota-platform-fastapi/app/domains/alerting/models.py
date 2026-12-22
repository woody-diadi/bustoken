"""Enterprise-owned alert policy, event, inbox, and delivery persistence."""

# 模块说明：实现 models 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime 依赖，使 models 使用标准接口完成其职责
from datetime import datetime

# 装配 Any 依赖，使 models 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects.mysql import VARBINARY

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import TimestampMixin, UtcDateTime, VersionMixin


# 业务意图：One enterprise instance of a versioned built-in scenario template.
class EnterpriseAlertPolicy(TimestampMixin, VersionMixin, Base):
    """One enterprise instance of a versioned built-in scenario template."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "enterprise_alert_policies"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("enterprise_id", "id", name="uq_enterprise_alert_policies_owner"),
        UniqueConstraint("enterprise_id", "policy_code", name="uq_enterprise_alert_policies_code"),
        CheckConstraint("template_version > 0", name="enterprise_alert_policies_template_version"),
        CheckConstraint(
            "severity IN ('info','warning','critical')",
            name="enterprise_alert_policies_severity",
        ),
        CheckConstraint("cooldown_seconds >= 0", name="enterprise_alert_policies_cooldown"),
        Index(
            "ix_enterprise_alert_policies_enabled",
            "enterprise_id",
            "enabled",
            "scenario_code",
        ),
        {"info": {"domain": "alerting", "scenario_source": "builtin_template"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 policy_code，供后续业务分支继续处理。
    policy_code: Mapped[str] = mapped_column(String(96), nullable=False)
    # 调用 mapped_column 获取 scenario_code，供后续业务分支继续处理。
    scenario_code: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 template_version，供后续业务分支继续处理。
    template_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    # 调用 mapped_column 获取 name，供后续业务分支继续处理。
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 severity，供后续业务分支继续处理。
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="warning")
    # 调用 mapped_column 获取 settings，供后续业务分支继续处理。
    settings: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    # 调用 mapped_column 获取 target_scope，供后续业务分支继续处理。
    target_scope: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    # 调用 mapped_column 获取 cooldown_seconds，供后续业务分支继续处理。
    cooldown_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=86400, server_default="86400")
    # 调用 mapped_column 获取 notify_on_recovery，供后续业务分支继续处理。
    notify_on_recovery: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    # 调用 mapped_column 获取 enabled，供后续业务分支继续处理。
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    # 调用 mapped_column 获取 last_evaluated_at，供后续业务分支继续处理。
    last_evaluated_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 last_error_code，供后续业务分支继续处理。
    last_error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 created_by_user_id，供后续业务分支继续处理。
    created_by_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 调用 mapped_column 获取 updated_by_user_id，供后续业务分支继续处理。
    updated_by_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 调用 mapped_column 获取 deleted_at，供后续业务分支继续处理。
    deleted_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# 业务意图：A concrete enterprise user selected for one policy and channel type.
class EnterpriseAlertRecipient(TimestampMixin, VersionMixin, Base):
    """A concrete enterprise user selected for one policy and channel type."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "enterprise_alert_recipients"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint(
            "policy_id",
            "channel_type",
            "user_id",
            name="uq_enterprise_alert_recipients_binding",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "policy_id"],
            ["enterprise_alert_policies.enterprise_id", "enterprise_alert_policies.id"],
            name="fk_enterprise_alert_recipients_policy",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "user_id"],
            ["users.enterprise_id", "users.id"],
            name="fk_enterprise_alert_recipients_user",
        ),
        ForeignKeyConstraint(
            ["notification_channel_id", "enterprise_id"],
            ["notification_channels.id", "notification_channels.enterprise_id"],
            name="fk_enterprise_alert_recipients_channel",
        ),
        CheckConstraint(
            "channel_type IN ('in_app','email')",
            name="enterprise_alert_recipients_channel_type",
        ),
        CheckConstraint(
            "(channel_type = 'in_app' AND notification_channel_id IS NULL) OR "
            "(channel_type = 'email' AND notification_channel_id IS NOT NULL)",
            name="enterprise_alert_recipients_channel_shape",
        ),
        Index(
            "ix_enterprise_alert_recipients_policy",
            "enterprise_id",
            "policy_id",
            "channel_type",
        ),
        {"info": {"domain": "alerting", "recipient_identity": "enterprise_user"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 policy_id，供后续业务分支继续处理。
    policy_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 user_id，供后续业务分支继续处理。
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 channel_type，供后续业务分支继续处理。
    channel_type: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 notification_channel_id，供后续业务分支继续处理。
    notification_channel_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 enabled，供后续业务分支继续处理。
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")


# 业务意图：Deduplicated lifecycle event emitted by one built-in enterprise scenario.
class EnterpriseAlertEvent(TimestampMixin, VersionMixin, Base):
    """Deduplicated lifecycle event emitted by one built-in enterprise scenario."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "enterprise_alert_events"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("enterprise_id", "id", name="uq_enterprise_alert_events_owner"),
        UniqueConstraint(
            "enterprise_id",
            "fingerprint",
            name="uq_enterprise_alert_events_fingerprint",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "policy_id"],
            ["enterprise_alert_policies.enterprise_id", "enterprise_alert_policies.id"],
            name="fk_enterprise_alert_events_policy",
        ),
        CheckConstraint(
            "subject_type IN ('enterprise','quota_account','financial_budget','provider_account','access_key')",
            name="enterprise_alert_events_subject_type",
        ),
        CheckConstraint(
            "severity IN ('info','warning','critical')",
            name="enterprise_alert_events_severity",
        ),
        CheckConstraint(
            "status IN ('open','ack','resolved')",
            name="enterprise_alert_events_status",
        ),
        CheckConstraint("occurrence_count > 0", name="enterprise_alert_events_occurrence_count"),
        CheckConstraint(
            "(status = 'open' AND acknowledged_at IS NULL AND resolved_at IS NULL) OR "
            "(status = 'ack' AND acknowledged_at IS NOT NULL AND resolved_at IS NULL) OR "
            "(status = 'resolved' AND resolved_at IS NOT NULL)",
            name="enterprise_alert_events_lifecycle",
        ),
        CheckConstraint(
            "acknowledged_at IS NULL OR acknowledged_at >= opened_at",
            name="enterprise_alert_events_ack_order",
        ),
        CheckConstraint(
            "resolved_at IS NULL OR resolved_at >= opened_at",
            name="enterprise_alert_events_resolve_order",
        ),
        CheckConstraint(
            "last_seen_at >= first_seen_at",
            name="enterprise_alert_events_seen_order",
        ),
        Index(
            "ix_enterprise_alert_events_open",
            "enterprise_id",
            "status",
            "severity",
            "last_seen_at",
        ),
        Index(
            "ix_enterprise_alert_events_policy",
            "enterprise_id",
            "policy_id",
            "last_seen_at",
        ),
        {"info": {"domain": "alerting", "evidence": "scenario_specific_json"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 policy_id，供后续业务分支继续处理。
    policy_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 scenario_code，供后续业务分支继续处理。
    scenario_code: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 subject_type，供后续业务分支继续处理。
    subject_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 subject_key，供后续业务分支继续处理。
    subject_key: Mapped[str] = mapped_column(String(160), nullable=False)
    # 调用 mapped_column 获取 fingerprint，供后续业务分支继续处理。
    fingerprint: Mapped[bytes] = mapped_column(VARBINARY(32), nullable=False)
    # 调用 mapped_column 获取 title，供后续业务分支继续处理。
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    # 调用 mapped_column 获取 message，供后续业务分支继续处理。
    message: Mapped[str] = mapped_column(Text, nullable=False)
    # 调用 mapped_column 获取 evidence，供后续业务分支继续处理。
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    # 调用 mapped_column 获取 data_observed_at，供后续业务分支继续处理。
    data_observed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 severity，供后续业务分支继续处理。
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    # 调用 mapped_column 获取 occurrence_count，供后续业务分支继续处理。
    occurrence_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=1, server_default="1")
    # 调用 mapped_column 获取 first_seen_at，供后续业务分支继续处理。
    first_seen_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 last_seen_at，供后续业务分支继续处理。
    last_seen_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 opened_at，供后续业务分支继续处理。
    opened_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 acknowledged_at，供后续业务分支继续处理。
    acknowledged_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 acknowledged_by_user_id，供后续业务分支继续处理。
    acknowledged_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    # 调用 mapped_column 获取 resolved_at，供后续业务分支继续处理。
    resolved_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 resolution_reason，供后续业务分支继续处理。
    resolution_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)


# 业务意图：Retryable per-user delivery; in-app rows are materialized into the inbox.
class EnterpriseAlertDelivery(TimestampMixin, VersionMixin, Base):
    """Retryable per-user delivery; in-app rows are materialized into the inbox."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "enterprise_alert_deliveries"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("enterprise_id", "id", name="uq_enterprise_alert_deliveries_owner"),
        UniqueConstraint(
            "enterprise_id",
            "delivery_key",
            name="uq_enterprise_alert_deliveries_key",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "alert_event_id"],
            ["enterprise_alert_events.enterprise_id", "enterprise_alert_events.id"],
            name="fk_enterprise_alert_deliveries_event",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "recipient_user_id"],
            ["users.enterprise_id", "users.id"],
            name="fk_enterprise_alert_deliveries_user",
        ),
        ForeignKeyConstraint(
            ["notification_channel_id", "enterprise_id"],
            ["notification_channels.id", "notification_channels.enterprise_id"],
            name="fk_enterprise_alert_deliveries_channel",
        ),
        CheckConstraint(
            "channel_type IN ('in_app','email')",
            name="enterprise_alert_deliveries_channel_type",
        ),
        CheckConstraint(
            "notification_kind IN ('opened','reminder','recovered')",
            name="enterprise_alert_deliveries_kind",
        ),
        CheckConstraint(
            "status IN ('pending','claimed','sent','failed','suppressed')",
            name="enterprise_alert_deliveries_status",
        ),
        CheckConstraint("attempt_count >= 0", name="enterprise_alert_deliveries_attempt_count"),
        Index(
            "ix_enterprise_alert_deliveries_retry",
            "enterprise_id",
            "status",
            "next_attempt_at",
        ),
        {"info": {"domain": "alerting", "delivery_identity": "enterprise_user"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 alert_event_id，供后续业务分支继续处理。
    alert_event_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 recipient_user_id，供后续业务分支继续处理。
    recipient_user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 notification_channel_id，供后续业务分支继续处理。
    notification_channel_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 delivery_key，供后续业务分支继续处理。
    delivery_key: Mapped[str] = mapped_column(String(160), nullable=False)
    # 调用 mapped_column 获取 channel_type，供后续业务分支继续处理。
    channel_type: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 notification_kind，供后续业务分支继续处理。
    notification_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 recipient_snapshot，供后续业务分支继续处理。
    recipient_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    # 调用 mapped_column 获取 payload_redacted，供后续业务分支继续处理。
    payload_redacted: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    # 调用 mapped_column 获取 attempt_count，供后续业务分支继续处理。
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 next_attempt_at，供后续业务分支继续处理。
    next_attempt_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 claimed_at，供后续业务分支继续处理。
    claimed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 sent_at，供后续业务分支继续处理。
    sent_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 failure_code，供后续业务分支继续处理。
    failure_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 response_metadata_redacted，供后续业务分支继续处理。
    response_metadata_redacted: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)


# 业务意图：Actual user-visible in-app notification state.
class EnterpriseAlertInboxItem(TimestampMixin, Base):
    """Actual user-visible in-app notification state."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "enterprise_alert_inbox_items"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint(
            "alert_event_id",
            "recipient_user_id",
            "notification_kind",
            name="uq_enterprise_alert_inbox_items_event_user",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "alert_event_id"],
            ["enterprise_alert_events.enterprise_id", "enterprise_alert_events.id"],
            name="fk_enterprise_alert_inbox_items_event",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "recipient_user_id"],
            ["users.enterprise_id", "users.id"],
            name="fk_enterprise_alert_inbox_items_user",
        ),
        CheckConstraint(
            "notification_kind IN ('opened','reminder','recovered')",
            name="enterprise_alert_inbox_items_kind",
        ),
        Index(
            "ix_enterprise_alert_inbox_items_unread",
            "enterprise_id",
            "recipient_user_id",
            "is_read",
            "created_at",
        ),
        {"info": {"domain": "alerting", "user_visible": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 alert_event_id，供后续业务分支继续处理。
    alert_event_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 recipient_user_id，供后续业务分支继续处理。
    recipient_user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 notification_kind，供后续业务分支继续处理。
    notification_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 title，供后续业务分支继续处理。
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    # 调用 mapped_column 获取 message，供后续业务分支继续处理。
    message: Mapped[str] = mapped_column(Text, nullable=False)
    # 调用 mapped_column 获取 is_read，供后续业务分支继续处理。
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    # 调用 mapped_column 获取 read_at，供后续业务分支继续处理。
    read_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# 业务意图：Auditable, secret-free result of a notification or report delivery test.
class DeliveryTest(TimestampMixin, Base):
    """Auditable, secret-free result of a notification or report delivery test."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "delivery_tests"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        CheckConstraint(
            "test_type IN ('channel','channel_draft','schedule','schedule_draft')",
            name="delivery_tests_type",
        ),
        CheckConstraint(
            "status IN ('running','succeeded','failed')",
            name="delivery_tests_status",
        ),
        Index("ix_delivery_tests_enterprise_created", "enterprise_id", "created_at"),
        Index("ix_delivery_tests_rate_limit", "requested_by_user_id", "created_at"),
        {"info": {"domain": "alerting", "contains_secrets": False}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 requested_by_user_id，供后续业务分支继续处理。
    requested_by_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 调用 mapped_column 获取 notification_channel_id，供后续业务分支继续处理。
    notification_channel_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 export_schedule_id，供后续业务分支继续处理。
    export_schedule_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 test_type，供后续业务分支继续处理。
    test_type: Mapped[str] = mapped_column(String(24), nullable=False)
    # 调用 mapped_column 获取 channel_type，供后续业务分支继续处理。
    channel_type: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 target_masked，供后续业务分支继续处理。
    target_masked: Mapped[str] = mapped_column(String(255), nullable=False)
    # 调用 mapped_column 获取 target_hash，供后续业务分支继续处理。
    target_hash: Mapped[bytes] = mapped_column(VARBINARY(32), nullable=False)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="running")
    # 调用 mapped_column 获取 correlation_id，供后续业务分支继续处理。
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    # 调用 mapped_column 获取 stages，供后续业务分支继续处理。
    stages: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    # 调用 mapped_column 获取 result_redacted，供后续业务分支继续处理。
    result_redacted: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 failure_code，供后续业务分支继续处理。
    failure_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 failure_detail，供后续业务分支继续处理。
    failure_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 调用 mapped_column 获取 retryable，供后续业务分支继续处理。
    retryable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    # 调用 mapped_column 获取 duration_ms，供后续业务分支继续处理。
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 completed_at，供后续业务分支继续处理。
    completed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "DeliveryTest",
    "EnterpriseAlertDelivery",
    "EnterpriseAlertEvent",
    "EnterpriseAlertInboxItem",
    "EnterpriseAlertPolicy",
    "EnterpriseAlertRecipient",
]
