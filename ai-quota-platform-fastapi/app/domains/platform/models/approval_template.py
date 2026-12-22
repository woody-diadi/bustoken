"""
审批模板模块，定义 ApprovalTemplate 和 ApprovalTemplateStep 模型。

ApprovalTemplate 映射 approval_templates 表，定义审批流程模板，通过编码全局唯一标识，
通过业务类型区分不同审批场景（如额度变更、订阅购买等）。模板明确区分系统级和企业级：
系统级模板的 enterprise_id 为空，可作为所有企业可用的公共流程；企业级模板必须绑定
enterprise_id，只能在所属企业范围内使用。每个模板包含多个审批步骤，支持多企业隔离和软删除。

ApprovalTemplateStep 映射 approval_template_steps 表，定义模板中每个审批步骤的配置，
包括审批人类型、审批人取值、是否并行审批和超时时间。

字段说明（ApprovalTemplate）：
    - name / code: 模板名称和唯一编码
    - biz_type: 业务类型
    - scope_type: 作用范围（system/enterprise）
    - is_active: 是否启用
    - enterprise_id: 所属企业ID

字段说明（ApprovalTemplateStep）：
    - template_id: 关联的模板ID
    - step_order: 步骤序号
    - approver_type / approver_value: 审批人类型和取值
    - is_parallel: 是否并行审批
    - timeout_hours: 超时时间(小时)

关联关系：
    - steps: 模板包含的审批步骤列表（一对多，级联删除）
"""

# 模块说明：实现 approval_template 的职责、边界和可观察行为。

# 装配 UTC, datetime 依赖，使 approval_template 使用标准接口完成其职责
from datetime import UTC, datetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint, func

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column, relationship

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# Public timestamps identify UTC and never trigger expired-column lazy loads.
from app.domains.model_support import loaded_column_value

# 复用共享边界 app.utils.serialization，避免在本模块复制其规则
from app.utils.serialization import json_value


# 业务意图：审批模板模型，映射数据库中的 approval_templates 表。
class ApprovalTemplate(Base):
    """
    审批模板模型，映射数据库中的 approval_templates 表。

    该模型定义了审批流程的模板，是审批系统的核心配置实体。每个模板包含一个或多个
    审批步骤（由 ApprovalTemplateStep 子模型定义），形成一个完整的审批流程。模板
    通过编码（code）全局唯一标识，通过业务类型（biz_type）区分不同的审批场景
    （如额度变更、订阅购买等）。模板可归属于特定企业，实现多企业审批流程的隔离。
    通过 is_active 字段控制模板的启用/禁用状态。支持软删除，通过 deleted_at 字段
    标记已删除的模板。

    关联关系：
        - steps: 模板包含的审批步骤列表，按 step_order 排序，级联删除（一对多）
    """

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "approval_templates"

    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        CheckConstraint(
            "scope_type IN ('system','enterprise')",
            name="ck_approval_templates_scope_type",
        ),
        CheckConstraint(
            "(scope_type = 'system' AND enterprise_id IS NULL) "
            "OR (scope_type = 'enterprise' AND enterprise_id IS NOT NULL)",
            name="ck_approval_templates_scope_enterprise",
        ),
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    # 调用 mapped_column 获取 name，供后续业务分支继续处理。
    name: Mapped[str] = mapped_column(String(128), nullable=False, comment="模板名称")
    # 调用 mapped_column 获取 code，供后续业务分支继续处理。
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True, comment="模板编码，唯一")
    # 调用 mapped_column 获取 description，供后续业务分支继续处理。
    description: Mapped[str | None] = mapped_column(String(512), comment="描述")
    # 调用 mapped_column 获取 biz_type，供后续业务分支继续处理。
    biz_type: Mapped[str] = mapped_column(
        String(64), nullable=False, index=True, comment="业务类型：quota_change=额度变更 budget_override=预算追加"
    )
    # 调用 mapped_column 获取 scope_type，供后续业务分支继续处理。
    scope_type: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="system",
        server_default="system",
        comment="作用范围：system=系统级 enterprise=企业级",
    )
    # 调用 mapped_column 获取 is_active，供后续业务分支继续处理。
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, comment="是否启用")
    # 调用 mapped_column 获取 is_admin_only，供后续业务分支继续处理。
    is_admin_only: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", comment="是否仅管理员可管理"
    )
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
    # 调用 mapped_column 获取 deleted_at，供后续业务分支继续处理。
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True, default=None, comment="软删除时间(NULL表示未删除)"
    )

    # 调用 relationship 获取 steps，供后续业务分支继续处理。
    steps = relationship(
        "ApprovalTemplateStep",
        back_populates="template",
        order_by="ApprovalTemplateStep.step_order",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    # 调用 relationship 获取 enterprise，供后续业务分支继续处理。
    enterprise = relationship("Enterprise", foreign_keys=[enterprise_id], lazy="selectin")

    # 业务意图：将审批模板对象转换为字典形式，用于 API 响应序列化。
    def to_dict(self) -> dict:
        """
        将审批模板对象转换为字典形式，用于 API 响应序列化。

        输出包含模板的基本信息以及关联的所有审批步骤（已按 step_order 排序），
        每个步骤通过其 to_dict 方法转换为字典。

        返回：
            dict: 包含审批模板信息和步骤列表的字典。
        """
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "id": self.id,
            "name": self.name,
            "code": self.code,
            "description": self.description,
            "biz_type": self.biz_type,
            "scope_type": self.scope_type or ("system" if self.enterprise_id is None else "enterprise"),
            "enterprise_name": self.enterprise.name if self.enterprise else None,
            "is_active": self.is_active,
            "is_admin_only": self.is_admin_only,
            "enterprise_id": self.enterprise_id,
            "steps": [s.to_dict() for s in self.steps] if self.steps else [],
            "created_at": json_value(loaded_column_value(self, "created_at")),
            "updated_at": json_value(loaded_column_value(self, "updated_at")),
        }


# 业务意图：审批模板步骤模型，映射数据库中的 approval_template_steps 表。
class ApprovalTemplateStep(Base):
    """审批模板步骤模型，映射数据库中的 approval_template_steps 表。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "approval_template_steps"
    # 一个模板的同一序号只能指向一个步骤，防止直接写库引入会被跳过的审批人。
    __table_args__ = (UniqueConstraint("template_id", "step_order", name="uq_approval_template_steps_template_order"),)

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    # 调用 mapped_column 获取 template_id，供后续业务分支继续处理。
    template_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("approval_templates.id"), nullable=False, index=True, comment="审批模板ID"
    )
    # 调用 mapped_column 获取 step_order，供后续业务分支继续处理。
    step_order: Mapped[int] = mapped_column(Integer, nullable=False, comment="步骤序号")
    # 调用 mapped_column 获取 approver_type，供后续业务分支继续处理。
    approver_type: Mapped[str] = mapped_column(
        String(32), nullable=False, comment="审批人类型：user=指定用户 role=指定角色 department_admin=部门管理员"
    )
    # 调用 mapped_column 获取 approver_value，供后续业务分支继续处理。
    approver_value: Mapped[str] = mapped_column(String(128), nullable=False, comment="审批人取值")
    # 调用 mapped_column 获取 is_parallel，供后续业务分支继续处理。
    is_parallel: Mapped[bool] = mapped_column(Boolean, default=False, comment="是否并行审批")
    # 调用 mapped_column 获取 timeout_hours，供后续业务分支继续处理。
    timeout_hours: Mapped[int | None] = mapped_column(Integer, default=48, comment="超时时间(小时)")
    # 调用 mapped_column 获取 created_at，供后续业务分支继续处理。
    created_at: Mapped[datetime | None] = mapped_column(DateTime, server_default=func.now(), comment="创建时间")

    # 调用 relationship 获取 template，供后续业务分支继续处理。
    template = relationship("ApprovalTemplate", back_populates="steps")

    # 业务意图：将审批模板步骤对象转换为字典形式，用于 API 响应序列化。
    def to_dict(self) -> dict:
        """
        将审批模板步骤对象转换为字典形式，用于 API 响应序列化。

        输出包含步骤的所有字段信息。

        返回：
            dict: 包含审批步骤所有字段的字典。
        """
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "id": self.id,
            "template_id": self.template_id,
            "step_order": self.step_order,
            "approver_type": self.approver_type,
            "approver_value": self.approver_value,
            "is_parallel": self.is_parallel,
            "timeout_hours": self.timeout_hours,
        }
