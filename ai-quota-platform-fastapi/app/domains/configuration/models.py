"""Public configuration models with generic credential ownership."""

# 模块说明：实现 models 的职责、边界和可观察行为。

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


# 准备 EXPORT_SCOPE_CHECK，作为当前流程的中间状态或输出数据。
EXPORT_SCOPE_CHECK = (
    "scope_type IN "
    "('enterprise','department','project','user','access_key','provider',"
    "'provider_account','account_pool','quota_account')"
)


# 业务意图：Employee OAuth2/OIDC public settings; never provider-account OAuth.
class SSOConfig(TimestampMixin, VersionMixin, Base):
    """Employee OAuth2/OIDC public settings; never provider-account OAuth."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "sso_configs"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint(
            "enterprise_id",
            "code",
            name="uq_sso_configs_enterprise_code",
        ),
        ForeignKeyConstraint(
            ["credential_id", "enterprise_id"],
            ["credentials.id", "credentials.enterprise_id"],
            name="fk_sso_configs_credential_owner",
        ),
        CheckConstraint(
            "provider_type IN ('oauth','oauth2','oidc')",
            name="sso_configs_provider_type",
        ),
        CheckConstraint("priority >= 0", name="sso_configs_priority"),
        Index("ix_sso_configs_enterprise_enabled", "enterprise_id", "enabled", "priority"),
        {
            "info": {
                "domain": "configuration",
                "contains_secrets": False,
                "oauth_domain": "employee_identity",
                "provider_account_oauth_forbidden": True,
            }
        },
    )

    # INTEGER is retained deliberately: employee_oauth_identities.sso_config_id
    # remains an unaffected INTEGER foreign key in the clean-cut baseline.
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("enterprises.id", ondelete="CASCADE"),
        nullable=False,
    )
    # 调用 mapped_column 获取 credential_id，供后续业务分支继续处理。
    credential_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 provider_type，供后续业务分支继续处理。
    provider_type: Mapped[str] = mapped_column(String(16), nullable=False, default="oidc")
    # 调用 mapped_column 获取 code，供后续业务分支继续处理。
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 name，供后续业务分支继续处理。
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 client_id，供后续业务分支继续处理。
    client_id: Mapped[str] = mapped_column(String(255), nullable=False)
    # 调用 mapped_column 获取 scopes，供后续业务分支继续处理。
    scopes: Mapped[str] = mapped_column(
        String(512),
        nullable=False,
        default="openid profile email",
    )
    # 调用 mapped_column 获取 redirect_uri，供后续业务分支继续处理。
    redirect_uri: Mapped[str] = mapped_column(String(1024), nullable=False)
    # 调用 mapped_column 获取 issuer_url，供后续业务分支继续处理。
    issuer_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    # 调用 mapped_column 获取 discovery_url，供后续业务分支继续处理。
    discovery_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    # 调用 mapped_column 获取 authorization_endpoint，供后续业务分支继续处理。
    authorization_endpoint: Mapped[str | None] = mapped_column(
        String(1024),
        nullable=True,
    )
    # 调用 mapped_column 获取 token_endpoint，供后续业务分支继续处理。
    token_endpoint: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    # 调用 mapped_column 获取 userinfo_endpoint，供后续业务分支继续处理。
    userinfo_endpoint: Mapped[str | None] = mapped_column(
        String(1024),
        nullable=True,
    )
    # 调用 mapped_column 获取 jwks_uri，供后续业务分支继续处理。
    jwks_uri: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    # 调用 mapped_column 获取 subject_claim，供后续业务分支继续处理。
    subject_claim: Mapped[str] = mapped_column(String(64), nullable=False, default="sub")
    # 调用 mapped_column 获取 email_claim，供后续业务分支继续处理。
    email_claim: Mapped[str] = mapped_column(String(64), nullable=False, default="email")
    # 默认维持已绑定账号的二次验证；仅管理员配置的 SSO 流程可以显式关闭。
    require_two_factor: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="1", comment="SSO 登录验证已绑定的双因素认证"
    )
    # 调用 mapped_column 获取 enabled，供后续业务分支继续处理。
    enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="1",
    )
    # 调用 mapped_column 获取 priority，供后续业务分支继续处理。
    priority: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )


# 业务意图：Enterprise OA webhook verification settings without an inline HMAC secret.
class OAConfig(TimestampMixin, VersionMixin, Base):
    """Enterprise OA webhook verification settings without an inline HMAC secret."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "oa_configs"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("enterprise_id", name="uq_oa_configs_enterprise"),
        ForeignKeyConstraint(
            ["credential_id", "enterprise_id"],
            ["credentials.id", "credentials.enterprise_id"],
            name="fk_oa_configs_credential_owner",
        ),
        Index("ix_oa_configs_enterprise_active", "enterprise_id", "is_active"),
        {"info": {"domain": "configuration", "contains_secrets": False}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("enterprises.id", ondelete="CASCADE"),
        nullable=False,
    )
    # 调用 mapped_column 获取 credential_id，供后续业务分支继续处理。
    credential_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 name，供后续业务分支继续处理。
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 allowed_ips，供后续业务分支继续处理。
    allowed_ips: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 is_active，供后续业务分支继续处理。
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="0",
    )


# 业务意图：Public cloud/local content-safety adapter settings without secret blobs.
class ContentSafetyProviderConfig(TimestampMixin, VersionMixin, Base):
    """Public cloud/local content-safety adapter settings without secret blobs."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "content_safety_provider_configs"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint(
            "enterprise_id",
            "provider",
            name="uq_content_safety_provider_configs_enterprise_provider",
        ),
        ForeignKeyConstraint(
            ["credential_id", "enterprise_id"],
            ["credentials.id", "credentials.enterprise_id"],
            name="fk_content_safety_provider_configs_credential_owner",
        ),
        CheckConstraint(
            "CHAR_LENGTH(provider) > 0",
            name="content_safety_provider_configs_provider",
        ),
        Index(
            "ix_content_safety_provider_configs_enterprise_enabled",
            "enterprise_id",
            "enabled",
        ),
        {"info": {"domain": "configuration", "contains_secrets": False}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("enterprises.id", ondelete="CASCADE"),
        nullable=False,
    )
    # 调用 mapped_column 获取 credential_id，供后续业务分支继续处理。
    credential_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 provider，供后续业务分支继续处理。
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 public_config，供后续业务分支继续处理。
    public_config: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 enabled，供后续业务分支继续处理。
    enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="0",
    )
    # 调用 mapped_column 获取 deleted_at，供后续业务分支继续处理。
    deleted_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# 业务意图：Public SMTP/Webhook/IM/in-app routing with generic secret ownership.
class NotificationChannel(TimestampMixin, VersionMixin, Base):
    """Public SMTP/Webhook/IM/in-app routing with generic secret ownership."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "notification_channels"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint(
            "enterprise_id",
            "channel_code",
            name="uq_notification_channels_enterprise_code",
        ),
        UniqueConstraint(
            "id",
            "enterprise_id",
            name="uq_notification_channels_id_enterprise",
        ),
        ForeignKeyConstraint(
            ["credential_id", "enterprise_id"],
            ["credentials.id", "credentials.enterprise_id"],
            name="fk_notification_channels_credential_owner",
        ),
        CheckConstraint(
            "channel_type IN ('smtp','webhook','im','in_app')",
            name="notification_channels_type",
        ),
        CheckConstraint(
            "status IN ('active','disabled','unhealthy')",
            name="notification_channels_status",
        ),
        CheckConstraint(
            "(channel_type = 'in_app' AND credential_id IS NULL) OR "
            "(channel_type <> 'in_app' "
            "AND (status <> 'active' OR credential_id IS NOT NULL))",
            name="notification_channels_active_credential",
        ),
        Index(
            "ix_notification_channels_enterprise_status",
            "enterprise_id",
            "status",
            "channel_type",
        ),
        {
            "info": {
                "domain": "configuration",
                "contains_secrets": False,
                "public_config_only": True,
            }
        },
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 credential_id，供后续业务分支继续处理。
    credential_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 channel_code，供后续业务分支继续处理。
    channel_code: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 name，供后续业务分支继续处理。
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 channel_type，供后续业务分支继续处理。
    channel_type: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 public_config，供后续业务分支继续处理。
    public_config: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 event_types，供后续业务分支继续处理。
    event_types: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="disabled",
    )
    # 调用 mapped_column 获取 last_health_at，供后续业务分支继续处理。
    last_health_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# 业务意图：Scheduled UsageFilterSpec export with deterministic filter identity.
class ExportSchedule(TimestampMixin, VersionMixin, Base):
    """Scheduled UsageFilterSpec export with deterministic filter identity."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "export_schedules"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint(
            "enterprise_id",
            "schedule_code",
            name="uq_export_schedules_enterprise_code",
        ),
        ForeignKeyConstraint(
            ["notification_channel_id", "enterprise_id"],
            ["notification_channels.id", "notification_channels.enterprise_id"],
            name="fk_export_schedules_notification_channel",
        ),
        CheckConstraint(EXPORT_SCOPE_CHECK, name="export_schedules_scope"),
        CheckConstraint(
            "frequency IN ('hourly','daily','weekly','monthly')",
            name="export_schedules_frequency",
        ),
        CheckConstraint(
            "format IN ('csv','xlsx','json')",
            name="export_schedules_format",
        ),
        CheckConstraint(
            "status IN ('active','paused','disabled','error')",
            name="export_schedules_status",
        ),
        CheckConstraint(
            "CHAR_LENGTH(timezone) > 0",
            name="export_schedules_timezone",
        ),
        CheckConstraint(
            "status <> 'active' OR next_run_at IS NOT NULL",
            name="export_schedules_active_next_run",
        ),
        Index(
            "ix_export_schedules_due",
            "status",
            "next_run_at",
            "enterprise_id",
        ),
        Index(
            "ix_export_schedules_filter",
            "enterprise_id",
            "filter_hash",
        ),
        {
            "info": {
                "domain": "configuration",
                "contains_secrets": False,
                "usage_filter_spec": True,
            }
        },
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 notification_channel_id，供后续业务分支继续处理。
    notification_channel_id: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
    )
    # 调用 mapped_column 获取 schedule_code，供后续业务分支继续处理。
    schedule_code: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 name，供后续业务分支继续处理。
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 scope_type，供后续业务分支继续处理。
    scope_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 filter_spec，供后续业务分支继续处理。
    filter_spec: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 filter_hash，供后续业务分支继续处理。
    filter_hash: Mapped[bytes] = mapped_column(VARBINARY(32), nullable=False)
    # 调用 mapped_column 获取 frequency，供后续业务分支继续处理。
    frequency: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 schedule_spec，供后续业务分支继续处理。
    schedule_spec: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 timezone，供后续业务分支继续处理。
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 format，供后续业务分支继续处理。
    format: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 next_run_at，供后续业务分支继续处理。
    next_run_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 last_run_at，供后续业务分支继续处理。
    last_run_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="disabled",
    )
    # 调用 mapped_column 获取 last_error_code，供后续业务分支继续处理。
    last_error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
