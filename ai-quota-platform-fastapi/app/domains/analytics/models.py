"""SQLAlchemy read models for dashboard aggregates and internal statements."""

# 模块说明：实现 models 的职责、边界和可观察行为。

# 装配 date, datetime 依赖，使 models 使用标准接口完成其职责
from datetime import date, datetime

# 装配 Decimal 依赖，使 models 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any 依赖，使 models 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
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
from app.domains.model_support import AmountType, TimestampMixin, UtcDateTime, VersionMixin


# 准备 SCOPE_CHECK，作为当前流程的中间状态或输出数据。
SCOPE_CHECK = (
    "scope_type IN "
    "('enterprise','department','project','user','access_key','provider','provider_account','account_pool','quota_account')"
)
# 准备 QUALITY_CHECK，作为当前流程的中间状态或输出数据。
QUALITY_CHECK = "data_quality IN ('exact','estimated','pending','partial','stale','unknown')"
# 准备 USAGE_MEASURES_CHECK，作为当前流程的中间状态或输出数据。
USAGE_MEASURES_CHECK = (
    "request_count >= 0 AND success_count >= 0 AND error_count >= 0 "
    "AND input_tokens >= 0 AND output_tokens >= 0 AND cache_read_tokens >= 0 "
    "AND cache_creation_tokens >= 0 AND reasoning_tokens >= 0 AND total_tokens >= 0 "
    "AND quota_eq_amount >= 0"
)


# 业务意图：Enterprise-scoped dimensions shared by dashboard, statement, and alert filters.
class AnalyticsScopeMixin:
    """Enterprise-scoped dimensions shared by dashboard, statement, and alert filters."""

    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 scope_type，供后续业务分支继续处理。
    scope_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 dimension_hash，供后续业务分支继续处理。
    dimension_hash: Mapped[bytes] = mapped_column(VARBINARY(32), nullable=False)
    # 调用 mapped_column 获取 filter_hash，供后续业务分支继续处理。
    filter_hash: Mapped[bytes] = mapped_column(VARBINARY(32), nullable=False)
    # 调用 mapped_column 获取 dimensions，供后续业务分支继续处理。
    dimensions: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)


# 业务意图：Watermark and quality fields that make partial aggregate results explicit.
class AnalyticsFreshnessMixin:
    """Watermark and quality fields that make partial aggregate results explicit."""

    # 调用 mapped_column 获取 watermark_at，供后续业务分支继续处理。
    watermark_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 data_fresh_until，供后续业务分支继续处理。
    data_fresh_until: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 is_stale，供后续业务分支继续处理。
    is_stale: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    # 调用 mapped_column 获取 data_quality，供后续业务分支继续处理。
    data_quality: Mapped[str] = mapped_column(String(16), nullable=False)


# 业务意图：Usage value plus separately named actual-cost measures.
class UsageMeasuresMixin:
    """Usage value plus separately named actual-cost measures."""

    # 调用 mapped_column 获取 request_count，供后续业务分支继续处理。
    request_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 success_count，供后续业务分支继续处理。
    success_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 error_count，供后续业务分支继续处理。
    error_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 input_tokens，供后续业务分支继续处理。
    input_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 output_tokens，供后续业务分支继续处理。
    output_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 cache_read_tokens，供后续业务分支继续处理。
    cache_read_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 cache_creation_tokens，供后续业务分支继续处理。
    cache_creation_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 reasoning_tokens，供后续业务分支继续处理。
    reasoning_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 total_tokens，供后续业务分支继续处理。
    total_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 quota_eq_amount，供后续业务分支继续处理。
    quota_eq_amount: Mapped[Decimal] = mapped_column(
        AmountType,
        nullable=False,
        default=Decimal("0"),
        server_default="0",
    )
    # 调用 mapped_column 获取 recognized_base_cost，供后续业务分支继续处理。
    recognized_base_cost: Mapped[Decimal] = mapped_column(
        AmountType,
        nullable=False,
        default=Decimal("0"),
        server_default="0",
    )
    # 调用 mapped_column 获取 statement_confirmed_base_cost，供后续业务分支继续处理。
    statement_confirmed_base_cost: Mapped[Decimal] = mapped_column(
        AmountType,
        nullable=False,
        default=Decimal("0"),
        server_default="0",
    )
    # 调用 mapped_column 获取 base_currency，供后续业务分支继续处理。
    base_currency: Mapped[str | None] = mapped_column(String(3), nullable=True)


# 业务意图：Near-real-time usage aggregate keyed by a UTC hour and FilterSpec.
class UsageHourly(
    AnalyticsScopeMixin,
    AnalyticsFreshnessMixin,
    UsageMeasuresMixin,
    TimestampMixin,
    VersionMixin,
    Base,
):
    """Near-real-time usage aggregate keyed by a UTC hour and FilterSpec."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "usage_hourly"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint(
            "enterprise_id",
            "bucket_start",
            "scope_type",
            "scope_key",
            "dimension_hash",
            name="uq_usage_hourly_bucket_dimension",
        ),
        CheckConstraint(SCOPE_CHECK, name="usage_hourly_scope"),
        CheckConstraint(QUALITY_CHECK, name="usage_hourly_quality"),
        CheckConstraint(USAGE_MEASURES_CHECK, name="usage_hourly_measures"),
        CheckConstraint("bucket_end > bucket_start", name="usage_hourly_bucket"),
        CheckConstraint("data_fresh_until <= watermark_at", name="usage_hourly_freshness"),
        Index("ix_usage_hourly_enterprise_bucket", "enterprise_id", "bucket_start"),
        Index("ix_usage_hourly_filter_bucket", "enterprise_id", "filter_hash", "bucket_start"),
        {"info": {"domain": "analytics", "projection": True, "bucket": "hour"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 bucket_start，供后续业务分支继续处理。
    bucket_start: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 bucket_end，供后续业务分支继续处理。
    bucket_end: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)


# 业务意图：Long-term usage aggregate keyed by a UTC calendar day and FilterSpec.
class UsageDaily(
    AnalyticsScopeMixin,
    AnalyticsFreshnessMixin,
    UsageMeasuresMixin,
    TimestampMixin,
    VersionMixin,
    Base,
):
    """Long-term usage aggregate keyed by a UTC calendar day and FilterSpec."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "usage_daily"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint(
            "enterprise_id",
            "bucket_date",
            "scope_type",
            "scope_key",
            "dimension_hash",
            name="uq_usage_daily_bucket_dimension",
        ),
        CheckConstraint(SCOPE_CHECK, name="usage_daily_scope"),
        CheckConstraint(QUALITY_CHECK, name="usage_daily_quality"),
        CheckConstraint(USAGE_MEASURES_CHECK, name="usage_daily_measures"),
        CheckConstraint("data_fresh_until <= watermark_at", name="usage_daily_freshness"),
        Index("ix_usage_daily_enterprise_bucket", "enterprise_id", "bucket_date"),
        Index("ix_usage_daily_filter_bucket", "enterprise_id", "filter_hash", "bucket_date"),
        {"info": {"domain": "analytics", "projection": True, "bucket": "day"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 bucket_date，供后续业务分支继续处理。
    bucket_date: Mapped[date] = mapped_column(Date, nullable=False)


# 业务意图：One deduplicated active user or access-key subject per day and dimension.
class ActiveSubjectDaily(
    AnalyticsScopeMixin,
    AnalyticsFreshnessMixin,
    TimestampMixin,
    VersionMixin,
    Base,
):
    """One deduplicated active user or access-key subject per day and dimension."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "active_subject_daily"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint(
            "enterprise_id",
            "bucket_date",
            "subject_type",
            "subject_key",
            "dimension_hash",
            name="uq_active_subject_daily_subject",
        ),
        CheckConstraint(SCOPE_CHECK, name="active_subject_daily_scope"),
        CheckConstraint("subject_type IN ('user','access_key')", name="active_subject_daily_subject_type"),
        CheckConstraint(QUALITY_CHECK, name="active_subject_daily_quality"),
        CheckConstraint("request_count > 0", name="active_subject_daily_request_count"),
        CheckConstraint("last_activity_at >= first_activity_at", name="active_subject_daily_activity"),
        CheckConstraint("data_fresh_until <= watermark_at", name="active_subject_daily_freshness"),
        Index("ix_active_subject_daily_enterprise_bucket", "enterprise_id", "bucket_date", "subject_type"),
        Index("ix_active_subject_daily_filter_bucket", "enterprise_id", "filter_hash", "bucket_date"),
        {"info": {"domain": "analytics", "projection": True, "bucket": "day"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 bucket_date，供后续业务分支继续处理。
    bucket_date: Mapped[date] = mapped_column(Date, nullable=False)
    # 调用 mapped_column 获取 subject_type，供后续业务分支继续处理。
    subject_type: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 subject_key，供后续业务分支继续处理。
    subject_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 request_count，供后续业务分支继续处理。
    request_count: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 first_activity_at，供后续业务分支继续处理。
    first_activity_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 last_activity_at，供后续业务分支继续处理。
    last_activity_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)


# 业务意图：Hourly account health, failover, window, and quota-probe quality projection.
class AccountHealthHourly(
    AnalyticsScopeMixin,
    AnalyticsFreshnessMixin,
    TimestampMixin,
    VersionMixin,
    Base,
):
    """Hourly account health, failover, window, and quota-probe quality projection."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "account_health_hourly"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint(
            "enterprise_id",
            "provider_account_id",
            "bucket_start",
            "dimension_hash",
            name="uq_account_health_hourly_account",
        ),
        CheckConstraint(SCOPE_CHECK, name="account_health_hourly_scope"),
        CheckConstraint(QUALITY_CHECK, name="account_health_hourly_quality"),
        CheckConstraint("bucket_end > bucket_start", name="account_health_hourly_bucket"),
        CheckConstraint(
            "request_count >= 0 AND success_count >= 0 AND error_count >= 0 "
            "AND rate_limited_count >= 0 AND failover_count >= 0 AND circuit_open_count >= 0 "
            "AND quota_probe_count >= 0 AND quota_probe_error_count >= 0 "
            "AND latency_total_ms >= 0 AND latency_max_ms >= 0 AND concurrency_peak >= 0",
            name="account_health_hourly_measures",
        ),
        CheckConstraint(
            "(five_hour_utilization IS NULL OR "
            "(five_hour_utilization >= 0 AND five_hour_utilization <= 1)) "
            "AND (weekly_utilization IS NULL OR "
            "(weekly_utilization >= 0 AND weekly_utilization <= 1)) "
            "AND (monthly_utilization IS NULL OR "
            "(monthly_utilization >= 0 AND monthly_utilization <= 1))",
            name="account_health_hourly_utilization",
        ),
        CheckConstraint("data_fresh_until <= watermark_at", name="account_health_hourly_freshness"),
        Index("ix_account_health_hourly_account_bucket", "enterprise_id", "provider_account_id", "bucket_start"),
        Index("ix_account_health_hourly_filter_bucket", "enterprise_id", "filter_hash", "bucket_start"),
        {"info": {"domain": "analytics", "projection": True, "bucket": "hour"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 provider_account_id，供后续业务分支继续处理。
    provider_account_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("provider_accounts.id"),
        nullable=False,
    )
    # 调用 mapped_column 获取 bucket_start，供后续业务分支继续处理。
    bucket_start: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 bucket_end，供后续业务分支继续处理。
    bucket_end: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 request_count，供后续业务分支继续处理。
    request_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 success_count，供后续业务分支继续处理。
    success_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 error_count，供后续业务分支继续处理。
    error_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 rate_limited_count，供后续业务分支继续处理。
    rate_limited_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 failover_count，供后续业务分支继续处理。
    failover_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 circuit_open_count，供后续业务分支继续处理。
    circuit_open_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 quota_probe_count，供后续业务分支继续处理。
    quota_probe_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 quota_probe_error_count，供后续业务分支继续处理。
    quota_probe_error_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 latency_total_ms，供后续业务分支继续处理。
    latency_total_ms: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 latency_max_ms，供后续业务分支继续处理。
    latency_max_ms: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 concurrency_peak，供后续业务分支继续处理。
    concurrency_peak: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 five_hour_utilization，供后续业务分支继续处理。
    five_hour_utilization: Mapped[Decimal | None] = mapped_column(AmountType, nullable=True)
    # 调用 mapped_column 获取 weekly_utilization，供后续业务分支继续处理。
    weekly_utilization: Mapped[Decimal | None] = mapped_column(AmountType, nullable=True)
    # 调用 mapped_column 获取 monthly_utilization，供后续业务分支继续处理。
    monthly_utilization: Mapped[Decimal | None] = mapped_column(AmountType, nullable=True)
    # 调用 mapped_column 获取 earliest_retry_at，供后续业务分支继续处理。
    earliest_retry_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# 业务意图：Durable one-shot SLA probe/report job using shared runtime services.
class SlaOperationJob(TimestampMixin, VersionMixin, Base):
    """Durable one-shot SLA probe/report job using shared runtime services."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "sla_operation_jobs"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("requested_by", "idempotency_key", name="uq_sla_operation_jobs_request"),
        CheckConstraint("job_type IN ('probe','report')", name="sla_operation_jobs_type"),
        CheckConstraint(
            "status IN ('queued','running','succeeded','failed','expired')",
            name="sla_operation_jobs_status",
        ),
        CheckConstraint(
            "target_type IN ('provider_account','account_pool','report')",
            name="sla_operation_jobs_target",
        ),
        CheckConstraint(
            "output_format IS NULL OR output_format IN ('csv','json')",
            name="sla_operation_jobs_format",
        ),
        CheckConstraint(
            "(job_type = 'probe' AND target_type IN ('provider_account','account_pool') "
            "AND target_id IS NOT NULL AND output_format IS NULL) OR "
            "(job_type = 'report' AND target_type = 'report' AND target_id IS NULL "
            "AND output_format IS NOT NULL)",
            name="sla_operation_jobs_shape",
        ),
        Index("ix_sla_operation_jobs_queue", "status", "created_at"),
        Index("ix_sla_operation_jobs_scope_created", "enterprise_id", "job_type", "created_at"),
        {"info": {"domain": "analytics", "async_job": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("enterprises.id"),
        nullable=True,
    )
    # 调用 mapped_column 获取 job_type，供后续业务分支继续处理。
    job_type: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 target_type，供后续业务分支继续处理。
    target_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 target_id，供后续业务分支继续处理。
    target_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued")
    # 调用 mapped_column 获取 idempotency_key，供后续业务分支继续处理。
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 request_hash，供后续业务分支继续处理。
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 requested_by，供后续业务分支继续处理。
    requested_by: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 调用 mapped_column 获取 filter_snapshot，供后续业务分支继续处理。
    filter_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 result_snapshot，供后续业务分支继续处理。
    result_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 output_format，供后续业务分支继续处理。
    output_format: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # 调用 mapped_column 获取 object_key，供后续业务分支继续处理。
    object_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # 调用 mapped_column 获取 file_sha256，供后续业务分支继续处理。
    file_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 error_code，供后续业务分支继续处理。
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 error_detail，供后续业务分支继续处理。
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 调用 mapped_column 获取 started_at，供后续业务分支继续处理。
    started_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 finished_at，供后续业务分支继续处理。
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 expires_at，供后续业务分支继续处理。
    expires_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# 业务意图：Daily project-by-participating-department resource usage matrix.
class ProjectDepartmentDaily(
    AnalyticsScopeMixin,
    AnalyticsFreshnessMixin,
    UsageMeasuresMixin,
    TimestampMixin,
    VersionMixin,
    Base,
):
    """Daily project-by-participating-department resource usage matrix."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "project_department_daily"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint(
            "enterprise_id",
            "project_id",
            "department_id",
            "bucket_date",
            "dimension_hash",
            name="uq_project_department_daily_matrix",
        ),
        CheckConstraint(SCOPE_CHECK, name="project_department_daily_scope"),
        CheckConstraint(QUALITY_CHECK, name="project_department_daily_quality"),
        CheckConstraint(USAGE_MEASURES_CHECK, name="project_department_daily_measures"),
        CheckConstraint("data_fresh_until <= watermark_at", name="project_department_daily_freshness"),
        Index(
            "ix_project_department_daily_project_bucket",
            "enterprise_id",
            "project_id",
            "bucket_date",
        ),
        Index(
            "ix_project_department_daily_department_bucket",
            "enterprise_id",
            "department_id",
            "bucket_date",
        ),
        {"info": {"domain": "analytics", "projection": True, "bucket": "day"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 project_id，供后续业务分支继续处理。
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id"), nullable=False)
    # 调用 mapped_column 获取 department_id，供后续业务分支继续处理。
    department_id: Mapped[int] = mapped_column(Integer, ForeignKey("departments.id"), nullable=False)
    # 调用 mapped_column 获取 bucket_date，供后续业务分支继续处理。
    bucket_date: Mapped[date] = mapped_column(Date, nullable=False)


# 业务意图：Idempotent consumer watermark used to expose complete and stale ranges.
class AggregationWatermark(
    AnalyticsScopeMixin,
    AnalyticsFreshnessMixin,
    TimestampMixin,
    VersionMixin,
    Base,
):
    """Idempotent consumer watermark used to expose complete and stale ranges."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "aggregation_watermarks"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint(
            "enterprise_id",
            "aggregate_name",
            "consumer_name",
            "scope_type",
            "scope_key",
            "filter_hash",
            name="uq_aggregation_watermarks_consumer_scope",
        ),
        CheckConstraint(SCOPE_CHECK, name="aggregation_watermarks_scope"),
        CheckConstraint(QUALITY_CHECK, name="aggregation_watermarks_quality"),
        CheckConstraint("data_fresh_until <= watermark_at", name="aggregation_watermarks_freshness"),
        CheckConstraint("replay_generation >= 0", name="aggregation_watermarks_replay_generation"),
        Index("ix_aggregation_watermarks_stale", "enterprise_id", "is_stale", "data_fresh_until"),
        {"info": {"domain": "analytics", "projection": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 aggregate_name，供后续业务分支继续处理。
    aggregate_name: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 consumer_name，供后续业务分支继续处理。
    consumer_name: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 source_stream，供后续业务分支继续处理。
    source_stream: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 last_event_id，供后续业务分支继续处理。
    last_event_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 last_event_occurred_at，供后续业务分支继续处理。
    last_event_occurred_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 replay_generation，供后续业务分支继续处理。
    replay_generation: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")


# 业务意图：Frozen internal resource-usage report with no commercial-accounting semantics.
class UsageStatement(
    AnalyticsScopeMixin,
    AnalyticsFreshnessMixin,
    UsageMeasuresMixin,
    TimestampMixin,
    VersionMixin,
    Base,
):
    """Frozen internal resource-usage report with no commercial-accounting semantics."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "usage_statements"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("enterprise_id", "statement_no", name="uq_usage_statements_number"),
        UniqueConstraint(
            "enterprise_id",
            "scope_type",
            "scope_key",
            "period_start",
            "period_end",
            "statement_revision",
            name="uq_usage_statements_period_revision",
        ),
        CheckConstraint(SCOPE_CHECK, name="usage_statements_scope"),
        CheckConstraint(QUALITY_CHECK, name="usage_statements_quality"),
        CheckConstraint(USAGE_MEASURES_CHECK, name="usage_statements_measures"),
        CheckConstraint("period_end > period_start", name="usage_statements_period"),
        CheckConstraint(
            "status IN ('draft','frozen','published','superseded')",
            name="usage_statements_status",
        ),
        CheckConstraint("statement_revision > 0", name="usage_statements_revision"),
        CheckConstraint("data_fresh_until <= watermark_at", name="usage_statements_freshness"),
        Index("ix_usage_statements_scope_period", "enterprise_id", "scope_type", "scope_key", "period_start"),
        {"info": {"domain": "analytics", "internal_resource_report": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 statement_no，供后续业务分支继续处理。
    statement_no: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 statement_revision，供后续业务分支继续处理。
    statement_revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    # 调用 mapped_column 获取 period_start，供后续业务分支继续处理。
    period_start: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 period_end，供后续业务分支继续处理。
    period_end: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    # 调用 mapped_column 获取 source_event_watermark，供后续业务分支继续处理。
    source_event_watermark: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 generated_at，供后续业务分支继续处理。
    generated_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 generated_by_user_id，供后续业务分支继续处理。
    generated_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    # 调用 mapped_column 获取 budget_utilization，供后续业务分支继续处理。
    budget_utilization: Mapped[Decimal | None] = mapped_column(AmountType, nullable=True)


# 业务意图：Traceable internal statement line for a single frozen dimension set.
class UsageStatementLine(
    AnalyticsScopeMixin,
    AnalyticsFreshnessMixin,
    UsageMeasuresMixin,
    TimestampMixin,
    VersionMixin,
    Base,
):
    """Traceable internal statement line for a single frozen dimension set."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "usage_statement_lines"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("statement_id", "line_no", name="uq_usage_statement_lines_number"),
        UniqueConstraint(
            "statement_id",
            "dimension_hash",
            name="uq_usage_statement_lines_dimension",
        ),
        CheckConstraint(SCOPE_CHECK, name="usage_statement_lines_scope"),
        CheckConstraint(QUALITY_CHECK, name="usage_statement_lines_quality"),
        CheckConstraint(USAGE_MEASURES_CHECK, name="usage_statement_lines_measures"),
        CheckConstraint("period_end > period_start", name="usage_statement_lines_period"),
        CheckConstraint("line_no > 0", name="usage_statement_lines_line_no"),
        CheckConstraint("data_fresh_until <= watermark_at", name="usage_statement_lines_freshness"),
        Index("ix_usage_statement_lines_statement", "enterprise_id", "statement_id", "line_no"),
        {"info": {"domain": "analytics", "internal_resource_report": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 statement_id，供后续业务分支继续处理。
    statement_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("usage_statements.id", ondelete="CASCADE"),
        nullable=False,
    )
    # 调用 mapped_column 获取 line_no，供后续业务分支继续处理。
    line_no: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 period_start，供后续业务分支继续处理。
    period_start: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 period_end，供后续业务分支继续处理。
    period_end: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 source_record_count，供后续业务分支继续处理。
    source_record_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 source_trace_hash，供后续业务分支继续处理。
    source_trace_hash: Mapped[bytes] = mapped_column(VARBINARY(32), nullable=False)
