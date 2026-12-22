"""
审计日志归档模块，定义 AuditLogArchive 模型，映射数据库中的 audit_logs_archive 表。

该表用于存储超过保留期限的审计日志数据，与 audit_logs 表结构相同，
增加 archive_date 字段标识归档时间。

归档策略：
- 热数据（90 天内）：保留在 audit_logs 原表
- 温数据（90 天-1 年）：归档到 audit_logs_archive 表
- 冷数据（1 年+）：写入带校验清单的 NDJSON gzip 冷文件

字段说明：
    - 与 audit_logs 表相同
    - archive_date: 归档时间
"""

# 模块说明：实现 audit_log_archive 的职责、边界和可观察行为。

# 装配 datetime 依赖，使 audit_log_archive 使用标准接口完成其职责
from datetime import datetime

# 装配 Any 依赖，使 audit_log_archive 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects.mysql import VARBINARY

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column, relationship

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# Public timestamps identify UTC and never trigger expired-column lazy loads.
from app.domains.model_support import UtcDateTime, loaded_column_value

# 复用共享边界 app.utils.hash_utils，避免在本模块复制其规则
from app.utils.hash_utils import AUDIT_HASH_CANONICALIZATION_VERSION

# 复用共享边界 app.utils.serialization，避免在本模块复制其规则
from app.utils.serialization import json_value


# 业务意图：审计日志归档模型，映射数据库中的 audit_logs_archive 表。
class AuditLogArchive(Base):
    """
    审计日志归档模型，映射数据库中的 audit_logs_archive 表。

    该模型用于存储超过保留期限的审计日志数据，与 audit_logs 表结构相同，
    增加 archive_date 字段标识归档时间。归档表用于长期存储历史审计数据，
    支持按时间范围查询和合规报告生成。
    """

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "audit_logs_archive"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        CheckConstraint(
            "storage_tier IN ('warm','cold')",
            name="audit_logs_archive_storage_tier",
        ),
        CheckConstraint(
            """
            (
                storage_tier = 'warm'
                AND manifest_id IS NULL
                AND payload_sha256 IS NULL
                AND cold_exported_at IS NULL
            )
            OR
            (
                storage_tier = 'cold'
                AND manifest_id IS NOT NULL
                AND payload_sha256 IS NOT NULL
                AND cold_exported_at IS NOT NULL
            )
            """,
            name="audit_logs_archive_manifest",
        ),
        Index(
            "ix_audit_logs_archive_enterprise_tier_created",
            "enterprise_id",
            "storage_tier",
            "created_at",
        ),
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    # 调用 mapped_column 获取 user_id，供后续业务分支继续处理。
    user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), index=True, comment="操作用户ID")
    # 调用 mapped_column 获取 action，供后续业务分支继续处理。
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True, comment="操作类型")
    # 调用 mapped_column 获取 target_type，供后续业务分支继续处理。
    target_type: Mapped[str | None] = mapped_column(String(64), comment="操作目标类型")
    # 调用 mapped_column 获取 target_id，供后续业务分支继续处理。
    target_id: Mapped[int | None] = mapped_column(Integer, comment="操作目标ID")
    # 调用 mapped_column 获取 detail，供后续业务分支继续处理。
    detail: Mapped[Any | None] = mapped_column(JSON, comment="操作详情(JSON)")
    # 调用 mapped_column 获取 ip_address，供后续业务分支继续处理。
    ip_address: Mapped[str | None] = mapped_column(String(64), comment="操作IP")
    # 调用 mapped_column 获取 user_agent，供后续业务分支继续处理。
    user_agent: Mapped[str | None] = mapped_column(String(256), comment="客户端标识(User-Agent)")
    # 调用 mapped_column 获取 response_status，供后续业务分支继续处理。
    response_status: Mapped[int | None] = mapped_column(Integer, comment="HTTP响应状态码")
    # 调用 mapped_column 获取 response_time_ms，供后续业务分支继续处理。
    response_time_ms: Mapped[int | None] = mapped_column(Integer, comment="响应耗时(毫秒)")
    # 调用 mapped_column 获取 trace_id，供后续业务分支继续处理。
    trace_id: Mapped[str | None] = mapped_column(String(64), index=True, comment="链路追踪ID")
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("enterprises.id"), nullable=True, index=True, comment="所属企业ID"
    )
    # 调用 mapped_column 获取 created_at，供后续业务分支继续处理。
    created_at: Mapped[datetime | None] = mapped_column(UtcDateTime, index=True, comment="原始创建时间")
    # SOC 2 合规字段
    is_privileged: Mapped[bool] = mapped_column(Boolean, default=False, index=True, comment="是否特权操作")
    # 调用 mapped_column 获取 resource_type，供后续业务分支继续处理。
    resource_type: Mapped[str | None] = mapped_column(String(64), comment="受影响资源类型")
    # 调用 mapped_column 获取 resource_id，供后续业务分支继续处理。
    resource_id: Mapped[str | None] = mapped_column(String(128), comment="受影响资源ID")
    # 调用 mapped_column 获取 action_detail，供后续业务分支继续处理。
    action_detail: Mapped[str | None] = mapped_column(Text, comment="操作详情描述(人类可读)")
    # 调用 mapped_column 获取 comment，供后续业务分支继续处理。
    comment: Mapped[str | None] = mapped_column(Text, comment="操作注释")
    # 防篡改哈希链
    prev_hash: Mapped[str | None] = mapped_column(String(64), comment="前一条日志哈希(SHA-256)")
    # 调用 mapped_column 获取 log_hash，供后续业务分支继续处理。
    log_hash: Mapped[str | None] = mapped_column(String(64), index=True, comment="本条日志哈希(SHA-256)")
    # 调用 mapped_column 获取 canonicalization_version，供后续业务分支继续处理。
    canonicalization_version: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=AUDIT_HASH_CANONICALIZATION_VERSION,
        server_default=AUDIT_HASH_CANONICALIZATION_VERSION,
        comment="哈希载荷规范版本",
    )
    # 归档时间
    archive_date: Mapped[datetime | None] = mapped_column(
        DateTime, server_default=func.now(), index=True, comment="归档时间"
    )
    # 调用 mapped_column 获取 storage_tier，供后续业务分支继续处理。
    storage_tier: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="warm",
        server_default="warm",
        comment="存储层级",
    )
    # 调用 mapped_column 获取 manifest_id，供后续业务分支继续处理。
    manifest_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("archive_manifests.id"),
        nullable=True,
        comment="冷存储清单ID",
    )
    # 调用 mapped_column 获取 payload_sha256，供后续业务分支继续处理。
    payload_sha256: Mapped[bytes | None] = mapped_column(
        VARBINARY(32),
        nullable=True,
        comment="完整归档载荷摘要",
    )
    # 调用 mapped_column 获取 cold_exported_at，供后续业务分支继续处理。
    cold_exported_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
        comment="冷存储导出时间",
    )

    # 关系定义
    user = relationship("User", foreign_keys=[user_id], lazy="select")
    # 调用 relationship 获取 enterprise，供后续业务分支继续处理。
    enterprise = relationship("Enterprise", foreign_keys=[enterprise_id], lazy="select")

    # 业务意图：将归档审计日志对象转换为字典形式，用于 API 响应序列化。
    def to_dict(self) -> dict:
        """
        将归档审计日志对象转换为字典形式，用于 API 响应序列化。

        返回：
            dict: 包含归档审计日志所有公开信息的字典。
        """
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "id": self.id,
            "user_id": self.user_id,
            "username": None,
            "action": self.action,
            "target_type": self.target_type,
            "target_id": self.target_id,
            "detail": self.detail,
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
            "response_status": self.response_status,
            "response_time_ms": self.response_time_ms,
            "trace_id": self.trace_id,
            "enterprise_id": self.enterprise_id,
            "enterprise_name": None,
            "created_at": json_value(loaded_column_value(self, "created_at")),
            "is_privileged": self.is_privileged,
            "resource_type": self.resource_type,
            "resource_id": self.resource_id,
            "action_detail": self.action_detail,
            "comment": self.comment,
            "prev_hash": self.prev_hash,
            "log_hash": self.log_hash,
            "canonicalization_version": self.canonicalization_version,
            "archive_date": json_value(loaded_column_value(self, "archive_date")),
            "storage_tier": self.storage_tier,
            "manifest_id": self.manifest_id,
            "cold_exported_at": (json_value(loaded_column_value(self, "cold_exported_at"))),
            "is_archived": True,
        }
