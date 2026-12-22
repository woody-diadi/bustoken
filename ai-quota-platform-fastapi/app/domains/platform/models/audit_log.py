"""
审计日志模块，定义 AuditLog 模型，映射数据库中的 audit_logs 表。

该模型记录用户在系统中的关键操作历史，用于安全审计和操作追溯。每条日志包含
操作用户、操作类型、操作目标类型和ID、操作详情（JSON）以及操作来源IP地址。
审计日志可归属于特定企业，实现多企业环境下的审计隔离。

字段说明：
    - user_id: 操作用户ID
    - action: 操作类型（如 create、update、delete）
    - target_type: 操作目标类型（如 user、quota、subscription）
    - target_id: 操作目标ID
    - detail: 操作详情(JSON)
    - ip_address: 操作IP
    - user_agent: 客户端标识(User-Agent)
    - response_status: HTTP响应状态码
    - response_time_ms: 响应耗时(毫秒)
    - trace_id: 链路追踪ID
    - enterprise_id: 所属企业ID
    - is_privileged: 是否特权操作（SOC 2 CC6.1）
    - resource_type: 受影响资源类型（SOC 2）
    - resource_id: 受影响资源ID（SOC 2）
    - action_detail: 操作详情描述-人类可读（SOC 2）
    - prev_hash: 前一条日志哈希（SHA-256防篡改）
    - log_hash: 本条日志哈希（SHA-256防篡改）

关联关系：
    - user: 执行操作的用户（多对一）
    - enterprise: 所属企业（多对一）
"""

# 模块说明：实现 audit_log 的职责、边界和可观察行为。

# 装配 datetime 依赖，使 audit_log 使用标准接口完成其职责
from datetime import datetime

# 装配 Any 依赖，使 audit_log 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import JSON, Boolean, ForeignKey, Index, Integer, String, Text, func

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column, relationship

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# Public instants carry UTC and must not trigger an expired-column database load.
from app.domains.model_support import UtcDateTime, loaded_column_value

# 复用共享边界 app.utils.hash_utils，避免在本模块复制其规则
from app.utils.hash_utils import AUDIT_HASH_CANONICALIZATION_VERSION

# 复用共享边界 app.utils.serialization，避免在本模块复制其规则
from app.utils.serialization import json_value


# 业务意图：审计日志模型，映射数据库中的 audit_logs 表。
class AuditLog(Base):
    """
    审计日志模型，映射数据库中的 audit_logs 表。

    该模型记录用户在系统中的关键操作历史，用于安全审计和操作追溯。每条日志包含
    操作用户（user_id）、操作类型（action）、操作目标类型（target_type）、操作目标ID（target_id）、
    操作详情（detail，JSON格式）、操作来源IP（ip_address）、客户端标识（user_agent）、
    HTTP响应状态码（response_status）、响应耗时（response_time_ms）、链路追踪ID（trace_id）。

    SOC 2 合规字段：
    - is_privileged: 标识是否由特权用户（admin/enterprise_owner/department_admin）执行
    - resource_type: 受影响资源类型（如 api_key, quota, config）
    - resource_id: 受影响资源ID
    - action_detail: 人类可读的操作描述

    防篡改字段：
    - prev_hash: 前一条日志的SHA-256哈希
    - log_hash: 本条日志的SHA-256哈希（基于内容+prev_hash计算）

    关联关系：
        - user: 执行操作的用户（多对一）
        - enterprise: 所属企业（多对一）
    """

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "audit_logs"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        Index(
            "ix_audit_logs_enterprise_created",
            "enterprise_id",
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
    created_at: Mapped[datetime | None] = mapped_column(
        UtcDateTime, server_default=func.now(), index=True, comment="创建时间"
    )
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

    # 调用 relationship 获取 user，供后续业务分支继续处理。
    user = relationship("User", back_populates="audit_logs", lazy="selectin")
    # 调用 relationship 获取 enterprise，供后续业务分支继续处理。
    enterprise = relationship("Enterprise", back_populates="audit_logs", lazy="selectin")

    # 业务意图：将审计日志对象转换为字典形式，用于 API 响应序列化。
    def to_dict(self) -> dict:
        """
        将审计日志对象转换为字典形式，用于 API 响应序列化。

        输出包含审计日志的所有字段以及关联用户名称和企业名称。

        返回：
            dict: 包含审计日志所有公开信息的字典。
        """
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "id": self.id,
            "user_id": self.user_id,
            "username": self.user.username if self.user else None,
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
            "enterprise_name": self.enterprise.name if self.enterprise else "系统级",
            "created_at": json_value(loaded_column_value(self, "created_at")),
            # SOC 2 合规字段
            "is_privileged": self.is_privileged,
            "resource_type": self.resource_type,
            "resource_id": self.resource_id,
            "action_detail": self.action_detail,
            "comment": self.comment,
            "prev_hash": self.prev_hash,
            "log_hash": self.log_hash,
            "canonicalization_version": self.canonicalization_version,
        }
