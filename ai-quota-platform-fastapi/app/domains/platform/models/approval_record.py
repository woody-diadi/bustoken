"""
审批记录模块，定义 ApprovalRecord 模型，映射数据库中的 approval_records 表。

该模型记录审批流程中每一步审批操作的详细信息，形成完整的审批操作审计链。
每条记录包含所属审批请求、步骤序号、审批人、操作行为（通过/拒绝/退回/转交）、
审批意见以及转交目标用户。审批记录按创建时间排序，用于追溯审批流程的完整历史。

字段说明：
    - request_id: 所属审批请求ID
    - step_order: 步骤序号
    - approver_id: 审批人ID
    - action: 操作（approved/rejected/returned/transferred）
    - comment: 审批意见
    - transferred_to: 转交目标用户ID

关联关系：
    - request: 所属的审批请求（多对一）
    - approver: 执行审批操作的用户（多对一）
    - transferred_user: 审批转交的目标用户（多对一）
"""

# 模块说明：实现 approval_record 的职责、边界和可观察行为。

# 装配 datetime 依赖，使 approval_record 使用标准接口完成其职责
from datetime import datetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column, relationship

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# Public timestamps identify UTC and never trigger expired-column lazy loads.
from app.domains.model_support import loaded_column_value

# 复用共享边界 app.utils.serialization，避免在本模块复制其规则
from app.utils.serialization import json_value


# 准备 RECORD_ACTION_APPROVED，作为当前流程的中间状态或输出数据。
RECORD_ACTION_APPROVED = "approved"
# 准备 RECORD_ACTION_REJECTED，作为当前流程的中间状态或输出数据。
RECORD_ACTION_REJECTED = "rejected"
# 准备 RECORD_ACTION_RETURNED，作为当前流程的中间状态或输出数据。
RECORD_ACTION_RETURNED = "returned"
# 准备 RECORD_ACTION_TRANSFERRED，作为当前流程的中间状态或输出数据。
RECORD_ACTION_TRANSFERRED = "transferred"


# 业务意图：审批记录模型，映射数据库中的 approval_records 表。
class ApprovalRecord(Base):
    """
    审批记录模型，映射数据库中的 approval_records 表。

    该模型记录了审批流程中每一步审批操作的详细信息，形成完整的审批操作审计链。
    每条记录包含所属审批请求（request_id）、当前步骤序号（step_order）、审批人
    （approver_id）、操作行为（action，包括：approved-通过、rejected-拒绝、
    returned-退回、transferred-转交）、审批意见（comment）以及转交目标用户
    （transferred_to，当操作为转交时记录目标用户 ID）。审批记录按创建时间排序，
    可用于追溯审批流程的完整历史。

    关联关系：
        - request: 所属的审批请求（多对一）
        - approver: 执行审批操作的用户（多对一）
        - transferred_user: 审批转交的目标用户（多对一）
    """

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "approval_records"

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    # 调用 mapped_column 获取 request_id，供后续业务分支继续处理。
    request_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("approval_requests.id"), nullable=False, index=True, comment="审批请求ID"
    )
    # 调用 mapped_column 获取 step_order，供后续业务分支继续处理。
    step_order: Mapped[int] = mapped_column(Integer, nullable=False, comment="步骤序号")
    # 调用 mapped_column 获取 approver_id，供后续业务分支继续处理。
    approver_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True, comment="审批人ID"
    )
    # 调用 mapped_column 获取 action，供后续业务分支继续处理。
    action: Mapped[str] = mapped_column(
        String(32), nullable=False, comment="操作：approved/rejected/returned/transferred"
    )
    # 调用 mapped_column 获取 comment，供后续业务分支继续处理。
    comment: Mapped[str | None] = mapped_column(Text, comment="审批意见")
    # 调用 mapped_column 获取 transferred_to，供后续业务分支继续处理。
    transferred_to: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True, comment="转交目标用户ID"
    )
    # 调用 mapped_column 获取 operator_ip，供后续业务分支继续处理。
    operator_ip: Mapped[str | None] = mapped_column(String(64), comment="操作人IP地址")
    # 调用 mapped_column 获取 operator_ua，供后续业务分支继续处理。
    operator_ua: Mapped[str | None] = mapped_column(String(256), comment="操作人客户端标识")
    # 调用 mapped_column 获取 created_at，供后续业务分支继续处理。
    created_at: Mapped[datetime | None] = mapped_column(DateTime, server_default=func.now(), comment="创建时间")

    # 调用 relationship 获取 request，供后续业务分支继续处理。
    request = relationship("ApprovalRequest", back_populates="records")
    # 调用 relationship 获取 approver，供后续业务分支继续处理。
    approver = relationship("User", foreign_keys=[approver_id], lazy="selectin")
    # 调用 relationship 获取 transferred_user，供后续业务分支继续处理。
    transferred_user = relationship("User", foreign_keys=[transferred_to], lazy="selectin")

    # 业务意图：将审批记录对象转换为字典形式，用于 API 响应序列化。
    def to_dict(self) -> dict:
        """
        将审批记录对象转换为字典形式，用于 API 响应序列化。

        输出包含审批记录的所有字段以及关联对象（审批人名称和转交目标用户名称）的信息。

        返回：
            dict: 包含审批记录所有公开信息的字典。
        """
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "id": self.id,
            "request_id": self.request_id,
            "step_order": self.step_order,
            "approver_id": self.approver_id,
            "approver_name": self.approver.username if self.approver else None,
            "action": self.action,
            "comment": self.comment,
            "transferred_to": self.transferred_to,
            "transferred_name": self.transferred_user.username if self.transferred_user else None,
            "operator_ip": self.operator_ip,
            "operator_ua": self.operator_ua,
            "created_at": json_value(loaded_column_value(self, "created_at")),
        }
