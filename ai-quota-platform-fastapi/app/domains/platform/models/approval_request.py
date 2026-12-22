"""
审批请求模块，定义 ApprovalRequest 模型，映射数据库中的 approval_requests 表。

该模型表示用户发起的一个审批请求，是审批流程的运行实例。每个请求关联一个
审批模板，按照模板定义的步骤顺序进行流转，包含申请人、标题、业务类型和
业务详情等信息。请求状态包括待审批、已通过、已拒绝和已取消。

字段说明：
    - template_id: 关联的审批模板ID
    - applicant_id: 申请人ID
    - title: 审批标题
    - description: 描述
    - biz_type: 业务类型
    - biz_detail: 业务详情(JSON)
    - status: 状态（pending/approved/rejected/cancelled）
    - current_step: 当前审批步骤
    - enterprise_id: 所属企业ID
    - completed_at: 审批完成时间

关联关系：
    - template: 关联的审批模板（多对一）
    - applicant: 申请人用户（多对一）
    - records: 该请求的审批操作记录列表（一对多，级联删除）
"""

# 模块说明：实现 approval_request 的职责、边界和可观察行为。

# 装配 UTC, datetime 依赖，使 approval_request 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Any 依赖，使 approval_request 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, func

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column, relationship

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# Public timestamps identify UTC and never trigger expired-column lazy loads.
from app.domains.model_support import loaded_column_value

# 复用共享边界 app.utils.serialization，避免在本模块复制其规则
from app.utils.serialization import json_value


# 业务意图：审批请求模型，映射数据库中的 approval_requests 表。
class ApprovalRequest(Base):
    """
    审批请求模型，映射数据库中的 approval_requests 表。

    该模型表示用户发起的一个审批请求，是审批流程的运行实例。每个审批请求关联一个
    审批模板（template_id），按照模板定义的步骤顺序进行流转。请求包含申请人信息
    （applicant_id）、标题（title）、描述（description）、业务类型（biz_type）和
    业务详情（biz_detail，以 JSON 格式存储审批相关的业务数据）。请求状态（status）
    包括：pending（待审批）、approved（已通过）、rejected（已拒绝）、cancelled（已取消）。
    current_step 字段记录当前所处的审批步骤序号。请求可归属于特定企业。completed_at
    记录审批完成的时间。

    关联关系：
        - template: 关联的审批模板（多对一）
        - applicant: 申请人用户（多对一）
        - records: 该请求的审批操作记录列表，按创建时间排序，级联删除（一对多）
    """

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "approval_requests"

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    # 调用 mapped_column 获取 template_id，供后续业务分支继续处理。
    template_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("approval_templates.id"), nullable=False, index=True, comment="审批模板ID"
    )
    # 调用 mapped_column 获取 applicant_id，供后续业务分支继续处理。
    applicant_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True, comment="申请人ID"
    )
    # 调用 mapped_column 获取 title，供后续业务分支继续处理。
    title: Mapped[str] = mapped_column(String(256), nullable=False, comment="审批标题")
    # 调用 mapped_column 获取 description，供后续业务分支继续处理。
    description: Mapped[str | None] = mapped_column(String(1024), comment="描述")
    # 调用 mapped_column 获取 biz_type，供后续业务分支继续处理。
    biz_type: Mapped[str] = mapped_column(
        String(64), nullable=False, index=True, comment="业务类型：quota_change=额度变更 budget_override=预算追加"
    )
    # 调用 mapped_column 获取 biz_detail，供后续业务分支继续处理。
    biz_detail: Mapped[Any | None] = mapped_column(JSON, comment="业务详情(JSON)")
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(
        String(32),
        default="pending",
        index=True,
        comment="状态：pending=待审批 approved=已通过 rejected=已拒绝 cancelled=已取消",
    )
    # 调用 mapped_column 获取 current_step，供后续业务分支继续处理。
    current_step: Mapped[int | None] = mapped_column(Integer, default=1, comment="当前审批步骤")
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("enterprises.id"), nullable=True, index=True, comment="所属企业ID"
    )
    # 调用 mapped_column 获取 created_at，供后续业务分支继续处理。
    created_at: Mapped[datetime | None] = mapped_column(DateTime, server_default=func.now(), comment="创建时间")
    # 调用 mapped_column 获取 updated_at，供后续业务分支继续处理。
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        server_default=func.now(),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
        comment="更新时间",
    )
    # 调用 mapped_column 获取 completed_at，供后续业务分支继续处理。
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="完成时间")

    # 调用 relationship 获取 template，供后续业务分支继续处理。
    template = relationship("ApprovalTemplate", lazy="selectin")
    # 调用 relationship 获取 applicant，供后续业务分支继续处理。
    applicant = relationship("User", foreign_keys=[applicant_id], lazy="selectin")
    # 调用 relationship 获取 records，供后续业务分支继续处理。
    records = relationship(
        "ApprovalRecord",
        back_populates="request",
        order_by="ApprovalRecord.created_at",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    # 业务意图：将审批请求对象转换为字典形式，用于 API 响应序列化。
    def to_dict(self) -> dict:
        """
        将审批请求对象转换为字典形式，用于 API 响应序列化。

        输出包含审批请求的所有字段以及关联对象（模板名称和申请人名称）的信息，
        同时包含审批记录列表（按创建时间排序），每个记录通过其 to_dict 方法转换。

        返回：
            dict: 包含审批请求所有公开信息和关联记录的字典。
        """
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "id": self.id,
            "template_id": self.template_id,
            "template_name": self.template.name if self.template else None,
            "applicant_id": self.applicant_id,
            "applicant_name": self.applicant.username if self.applicant else None,
            "title": self.title,
            "description": self.description,
            "biz_type": self.biz_type,
            "biz_detail": self.biz_detail,
            "status": self.status,
            "current_step": self.current_step,
            "enterprise_id": self.enterprise_id,
            "records": [r.to_dict() for r in self.records] if self.records else [],
            "created_at": json_value(loaded_column_value(self, "created_at")),
            "updated_at": json_value(loaded_column_value(self, "updated_at")),
            "completed_at": json_value(loaded_column_value(self, "completed_at")),
        }
