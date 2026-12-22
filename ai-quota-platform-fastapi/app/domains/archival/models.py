"""Durable metadata and payload storage for warm and cold archives."""

# 模块说明：实现 models 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime 依赖，使 models 使用标准接口完成其职责
from datetime import datetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects.mysql import LONGBLOB, VARBINARY

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import TimestampMixin, UtcDateTime


# 调用 with_variant 获取 ArchivePayloadType，供后续业务分支继续处理。
ArchivePayloadType = LargeBinary().with_variant(LONGBLOB(), "mysql")
# 调用 with_variant 获取 ArchiveIdType，供后续业务分支继续处理。
ArchiveIdType = BigInteger().with_variant(Integer(), "sqlite")


# 业务意图：Verified cold-file manifest used for recovery and operational audit.
class ArchiveManifest(TimestampMixin, Base):
    """Verified cold-file manifest used for recovery and operational audit."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "archive_manifests"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("object_key_hash", name="uq_archive_manifests_object_key_hash"),
        CheckConstraint(
            "record_type IN ('usage_record','audit_log')",
            name="archive_manifests_record_type",
        ),
        CheckConstraint(
            "storage_backend IN ('filesystem')",
            name="archive_manifests_storage_backend",
        ),
        CheckConstraint(
            "status IN ('completed')",
            name="archive_manifests_status",
        ),
        CheckConstraint(
            "record_count > 0 AND payload_bytes > 0 AND stored_bytes > 0",
            name="archive_manifests_sizes",
        ),
        Index(
            "ix_archive_manifests_enterprise_type_time",
            "enterprise_id",
            "record_type",
            "source_ended_at",
        ),
        Index(
            "ix_archive_manifests_enterprise_completed",
            "enterprise_id",
            "completed_at",
        ),
        {"info": {"domain": "archival", "immutable": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("enterprises.id"),
        nullable=True,
    )
    # 调用 mapped_column 获取 record_type，供后续业务分支继续处理。
    record_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 storage_backend，供后续业务分支继续处理。
    storage_backend: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="filesystem",
        server_default="filesystem",
    )
    # 调用 mapped_column 获取 object_key，供后续业务分支继续处理。
    object_key: Mapped[str] = mapped_column(Text, nullable=False)
    # 调用 mapped_column 获取 object_key_hash，供后续业务分支继续处理。
    object_key_hash: Mapped[bytes] = mapped_column(VARBINARY(32), nullable=False)
    # 调用 mapped_column 获取 file_sha256，供后续业务分支继续处理。
    file_sha256: Mapped[bytes] = mapped_column(VARBINARY(32), nullable=False)
    # 调用 mapped_column 获取 content_sha256，供后续业务分支继续处理。
    content_sha256: Mapped[bytes] = mapped_column(VARBINARY(32), nullable=False)
    # 调用 mapped_column 获取 record_count，供后续业务分支继续处理。
    record_count: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 first_record_id，供后续业务分支继续处理。
    first_record_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 last_record_id，供后续业务分支继续处理。
    last_record_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 source_started_at，供后续业务分支继续处理。
    source_started_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 source_ended_at，供后续业务分支继续处理。
    source_ended_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 payload_bytes，供后续业务分支继续处理。
    payload_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 stored_bytes，供后续业务分支继续处理。
    stored_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="completed",
        server_default="completed",
    )
    # 调用 mapped_column 获取 completed_at，供后续业务分支继续处理。
    completed_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)


# 业务意图：Compressed full-fidelity payload for a stable UsageRecord index row.
class UsageRecordArchive(TimestampMixin, Base):
    """Compressed full-fidelity payload for a stable UsageRecord index row."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "usage_record_archives"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint(
            "usage_record_id",
            name="uq_usage_record_archives_usage_record",
        ),
        CheckConstraint(
            "storage_tier IN ('warm','cold')",
            name="usage_record_archives_storage_tier",
        ),
        CheckConstraint(
            """
            (
                storage_tier = 'warm'
                AND compressed_payload IS NOT NULL
                AND manifest_id IS NULL
                AND cold_exported_at IS NULL
            )
            OR
            (
                storage_tier = 'cold'
                AND compressed_payload IS NULL
                AND manifest_id IS NOT NULL
                AND cold_exported_at IS NOT NULL
            )
            """,
            name="usage_record_archives_payload_location",
        ),
        CheckConstraint(
            "payload_bytes > 0 AND stored_bytes > 0",
            name="usage_record_archives_sizes",
        ),
        Index(
            "ix_usage_record_archives_enterprise_tier_time",
            "enterprise_id",
            "storage_tier",
            "source_accounted_at",
        ),
        {"info": {"domain": "archival", "immutable_payload": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(
        ArchiveIdType,
        primary_key=True,
        autoincrement=True,
    )
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("enterprises.id"),
        nullable=False,
    )
    # 调用 mapped_column 获取 usage_record_id，供后续业务分支继续处理。
    usage_record_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("usage_records.id"),
        nullable=False,
    )
    # 调用 mapped_column 获取 source_accounted_at，供后续业务分支继续处理。
    source_accounted_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 storage_tier，供后续业务分支继续处理。
    storage_tier: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="warm",
        server_default="warm",
    )
    # 调用 mapped_column 获取 archive_schema_version，供后续业务分支继续处理。
    archive_schema_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
    )
    # 调用 mapped_column 获取 compressed_payload，供后续业务分支继续处理。
    compressed_payload: Mapped[bytes | None] = mapped_column(
        ArchivePayloadType,
        nullable=True,
    )
    # 调用 mapped_column 获取 payload_sha256，供后续业务分支继续处理。
    payload_sha256: Mapped[bytes] = mapped_column(VARBINARY(32), nullable=False)
    # 调用 mapped_column 获取 payload_bytes，供后续业务分支继续处理。
    payload_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 stored_bytes，供后续业务分支继续处理。
    stored_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 manifest_id，供后续业务分支继续处理。
    manifest_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("archive_manifests.id"),
        nullable=True,
    )
    # 调用 mapped_column 获取 cold_exported_at，供后续业务分支继续处理。
    cold_exported_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
