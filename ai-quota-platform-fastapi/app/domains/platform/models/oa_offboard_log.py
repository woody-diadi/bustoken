"""
OA 离职处理日志模块，定义 OAOffboardLog 模型，映射数据库中的 oa_offboard_logs 表。

该模型用于记录 OA 系统发送的离职事件处理结果，支持幂等处理和审计追踪。
每个事件通过 event_id 进行幂等去重，避免重复处理。

字段说明：
    - enterprise_id: 所属企业ID
    - email: 目标用户邮箱
    - user_id: 匹配到的用户ID（未匹配时为 null）
    - event_id: OA 事件ID（幂等去重键）
    - employee_no: 员工工号
    - dept_code: 部门编码
    - reason: 离职原因
    - status: 处理状态（success/user_not_found/already_disabled/error）
    - released_quota: 释放的额度总数
    - keys_disabled: 禁用的 API Key 数量
    - detail: 处理详情（JSON）
    - source_ip: 请求来源 IP

关联关系：
    - enterprise: 所属企业（多对一）
    - user: 匹配到的用户（多对一）
"""

# 模块说明：实现 oa_offboard_log 的职责、边界和可观察行为。

# 日志与账本共享 Decimal 精度，公开值通过公共 JSON 转换器输出。
from datetime import datetime

# 装配 Decimal 依赖，使 oa_offboard_log 使用标准接口完成其职责
from decimal import Decimal

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, UniqueConstraint, func

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column, relationship

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# Public timestamps identify UTC and never trigger expired-column lazy loads.
from app.domains.model_support import ZERO_AMOUNT, AmountType, loaded_column_value

# 复用共享边界 app.utils.serialization，避免在本模块复制其规则
from app.utils.serialization import json_value


# 业务意图：OA 离职处理日志模型，映射数据库中的 oa_offboard_logs 表。
class OAOffboardLog(Base):
    """
    OA 离职处理日志模型，映射数据库中的 oa_offboard_logs 表。

    记录 OA 系统发送的离职事件处理结果，支持幂等处理和审计追踪。

    关联关系：
        - enterprise: 所属企业（多对一）
        - user: 匹配到的用户（多对一）
    """

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "oa_offboard_logs"

    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (UniqueConstraint("enterprise_id", "event_id", name="uq_oa_offboard_enterprise_event"),)

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("enterprises.id", ondelete="CASCADE"), nullable=False, index=True, comment="所属企业ID"
    )
    # 调用 mapped_column 获取 email，供后续业务分支继续处理。
    email: Mapped[str | None] = mapped_column(String(128), nullable=True, comment="目标用户邮箱")
    # 调用 mapped_column 获取 user_id，供后续业务分支继续处理。
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True, comment="匹配到的用户ID"
    )
    # 调用 mapped_column 获取 event_id，供后续业务分支继续处理。
    event_id: Mapped[str] = mapped_column(String(128), nullable=False, comment="OA 事件ID（幂等去重键）")
    # 调用 mapped_column 获取 employee_no，供后续业务分支继续处理。
    employee_no: Mapped[str | None] = mapped_column(String(64), nullable=True, comment="员工工号")
    # 调用 mapped_column 获取 dept_code，供后续业务分支继续处理。
    dept_code: Mapped[str | None] = mapped_column(String(64), nullable=True, comment="部门编码")
    # 调用 mapped_column 获取 reason，供后续业务分支继续处理。
    reason: Mapped[str | None] = mapped_column(String(256), nullable=True, comment="离职原因")
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="success",
        comment="处理状态：success=成功 user_not_found=未找到用户 already_disabled=已禁用 error=异常",
    )
    # 使用账本公共精度，保留历史未知值 NULL；小数回收不得写入整数列。
    released_quota: Mapped[Decimal | None] = mapped_column(
        AmountType, nullable=True, default=ZERO_AMOUNT, comment="释放的额度总数"
    )
    # 调用 mapped_column 获取 keys_disabled，供后续业务分支继续处理。
    keys_disabled: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0, comment="禁用的 API Key 数量")
    # 调用 mapped_column 获取 detail，供后续业务分支继续处理。
    detail: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="处理详情")
    # 调用 mapped_column 获取 source_ip，供后续业务分支继续处理。
    source_ip: Mapped[str | None] = mapped_column(String(64), nullable=True, comment="请求来源 IP")
    # 调用 mapped_column 获取 created_at，供后续业务分支继续处理。
    created_at: Mapped[datetime | None] = mapped_column(DateTime, server_default=func.now(), comment="创建时间")

    # 调用 relationship 获取 enterprise，供后续业务分支继续处理。
    enterprise = relationship("Enterprise", foreign_keys=[enterprise_id])
    # 调用 relationship 获取 user，供后续业务分支继续处理。
    user = relationship("User", foreign_keys=[user_id])

    # 业务意图：将 OA 离职处理日志对象转换为字典形式，用于 API 响应序列化。
    def to_dict(self) -> dict:
        """
        将 OA 离职处理日志对象转换为字典形式，用于 API 响应序列化。

        返回：
            dict: 包含日志所有信息的字典
        """
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "id": self.id,
            "enterprise_id": self.enterprise_id,
            "email": self.email,
            "user_id": self.user_id,
            "username": self.user.username if self.user else None,
            "event_id": self.event_id,
            "employee_no": self.employee_no,
            "dept_code": self.dept_code,
            "reason": self.reason,
            "status": self.status,
            # 与管理查询共用精确 JSON 转换，兼容成功和排空响应且不触发列懒加载。
            "released_quota": json_value(loaded_column_value(self, "released_quota")),
            "keys_disabled": self.keys_disabled,
            "detail": self.detail,
            "source_ip": self.source_ip,
            "created_at": json_value(loaded_column_value(self, "created_at")),
        }
