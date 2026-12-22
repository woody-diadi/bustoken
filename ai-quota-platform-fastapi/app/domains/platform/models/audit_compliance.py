"""Persistent jobs for audit integrity verification and compliance reports."""

# 模块说明：实现 audit_compliance 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime 依赖，使 audit_compliance 使用标准接口完成其职责
from datetime import datetime

# 装配 Any 依赖，使 audit_compliance 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import TimestampMixin, UtcDateTime


# 业务意图：Durable parameter snapshot and result for one chain verification.
class AuditIntegrityVerificationRun(TimestampMixin, Base):
    """Durable parameter snapshot and result for one chain verification."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "audit_integrity_verification_runs"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint(
            "requested_by",
            "idempotency_key",
            name="uq_audit_integrity_runs_request_key",
        ),
        CheckConstraint(
            "(chain_scope = 'system' AND enterprise_id IS NULL) OR "
            "(chain_scope = 'enterprise' AND enterprise_id IS NOT NULL)",
            name="audit_integrity_runs_scope",
        ),
        CheckConstraint(
            "status IN ('queued','running','passed','failed','incomplete','error','cancelled')",
            name="audit_integrity_runs_status",
        ),
        CheckConstraint(
            "end_at IS NULL OR start_at IS NULL OR end_at > start_at",
            name="audit_integrity_runs_range",
        ),
        CheckConstraint(
            "total_records >= 0 AND hot_records >= 0 AND warm_records >= 0 "
            "AND cold_records >= 0 AND broken_records >= 0 "
            "AND manifest_errors >= 0 AND archive_read_errors >= 0",
            name="audit_integrity_runs_counts",
        ),
        Index(
            "ix_audit_integrity_runs_scope_created",
            "chain_scope",
            "enterprise_id",
            "created_at",
        ),
        Index("ix_audit_integrity_runs_status_created", "status", "created_at"),
        Index("ix_audit_integrity_runs_requester_created", "requested_by", "created_at"),
        {"info": {"domain": "platform", "parameters_immutable": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("enterprises.id"),
        nullable=True,
    )
    # 调用 mapped_column 获取 chain_scope，供后续业务分支继续处理。
    chain_scope: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 idempotency_key，供后续业务分支继续处理。
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 payload_hash，供后续业务分支继续处理。
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 canonicalization_version，供后续业务分支继续处理。
    canonicalization_version: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 include_archived，供后续业务分支继续处理。
    include_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # 调用 mapped_column 获取 start_at，供后续业务分支继续处理。
    start_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 end_at，供后续业务分支继续处理。
    end_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 scope_snapshot，供后续业务分支继续处理。
    scope_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 predecessor_hash，供后续业务分支继续处理。
    predecessor_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 successor_hash，供后续业务分支继续处理。
    successor_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued")
    # 调用 mapped_column 获取 total_records，供后续业务分支继续处理。
    total_records: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    # 调用 mapped_column 获取 hot_records，供后续业务分支继续处理。
    hot_records: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    # 调用 mapped_column 获取 warm_records，供后续业务分支继续处理。
    warm_records: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    # 调用 mapped_column 获取 cold_records，供后续业务分支继续处理。
    cold_records: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    # 调用 mapped_column 获取 broken_records，供后续业务分支继续处理。
    broken_records: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    # 调用 mapped_column 获取 manifest_errors，供后续业务分支继续处理。
    manifest_errors: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    # 调用 mapped_column 获取 archive_read_errors，供后续业务分支继续处理。
    archive_read_errors: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    # 调用 mapped_column 获取 result_detail，供后续业务分支继续处理。
    result_detail: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 error_detail，供后续业务分支继续处理。
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 调用 mapped_column 获取 requested_by，供后续业务分支继续处理。
    requested_by: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 调用 mapped_column 获取 started_at，供后续业务分支继续处理。
    started_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 finished_at，供后续业务分支继续处理。
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 retry_of，供后续业务分支继续处理。
    retry_of: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("audit_integrity_verification_runs.id"),
        nullable=True,
    )


# 业务意图：Durable asynchronous CSV report job and authenticated file reference.
class AuditComplianceReportJob(TimestampMixin, Base):
    """Durable asynchronous CSV report job and authenticated file reference."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "audit_compliance_report_jobs"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint(
            "requested_by",
            "idempotency_key",
            name="uq_audit_compliance_reports_request_key",
        ),
        CheckConstraint(
            "(scope_type IN ('system','platform') AND enterprise_id IS NULL) OR "
            "(scope_type = 'enterprise' AND enterprise_id IS NOT NULL)",
            name="audit_compliance_reports_scope",
        ),
        CheckConstraint(
            "report_type IN ('access_control','privileged_operations','risk_access')",
            name="audit_compliance_reports_type",
        ),
        CheckConstraint(
            "status IN ('queued','running','completed','error','cancelled','expired')",
            name="audit_compliance_reports_status",
        ),
        CheckConstraint("row_count >= 0", name="audit_compliance_reports_rows"),
        Index(
            "ix_audit_compliance_reports_scope_created",
            "scope_type",
            "enterprise_id",
            "created_at",
        ),
        Index("ix_audit_compliance_reports_status_created", "status", "created_at"),
        Index("ix_audit_compliance_reports_expiry", "status", "expires_at"),
        Index("ix_audit_compliance_reports_requester_created", "requested_by", "created_at"),
        {"info": {"domain": "platform", "parameters_immutable": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    # 调用 mapped_column 获取 report_type，供后续业务分支继续处理。
    report_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 scope_type，供后续业务分支继续处理。
    scope_type: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("enterprises.id"),
        nullable=True,
    )
    # 调用 mapped_column 获取 idempotency_key，供后续业务分支继续处理。
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 payload_hash，供后续业务分支继续处理。
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 filter_snapshot，供后续业务分支继续处理。
    filter_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued")
    # 调用 mapped_column 获取 row_count，供后续业务分支继续处理。
    row_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    # 调用 mapped_column 获取 file_key，供后续业务分支继续处理。
    file_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # 调用 mapped_column 获取 file_sha256，供后续业务分支继续处理。
    file_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 requested_by，供后续业务分支继续处理。
    requested_by: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 调用 mapped_column 获取 expires_at，供后续业务分支继续处理。
    expires_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 error_detail，供后续业务分支继续处理。
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 调用 mapped_column 获取 started_at，供后续业务分支继续处理。
    started_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 finished_at，供后续业务分支继续处理。
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 retry_of，供后续业务分支继续处理。
    retry_of: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("audit_compliance_report_jobs.id"),
        nullable=True,
    )
