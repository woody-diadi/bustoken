"""ORM models for QUOTA-EQ governance, access keys, and project attribution."""

# 模块说明：实现 models 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime 依赖，使 models 使用标准接口完成其职责
from datetime import datetime

# 装配 Decimal 依赖，使 models 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any 依赖，使 models 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import (
    DECIMAL,
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
)

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects.mysql import VARBINARY

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column, relationship

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import AmountType, TimestampMixin, UtcDateTime, VersionMixin


# Department 是组织树轴；额度不直接挂在部门行，而通过 QuotaAccount 管理。
class Department(TimestampMixin, VersionMixin, Base):
    """Stable organization axis; quota values live in quota accounts."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "departments"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # 企业复合唯一键和自引用外键共同保证组织树不跨租户。
        UniqueConstraint("enterprise_id", "id", name="uq_departments_enterprise_id"),
        UniqueConstraint("enterprise_id", "code", name="uq_departments_enterprise_code"),
        ForeignKeyConstraint(
            ["enterprise_id", "parent_department_id"],
            ["departments.enterprise_id", "departments.id"],
            name="fk_departments_enterprise_parent",
        ),
        CheckConstraint("status IN ('active','disabled','archived')", name="departments_status"),
        # 常用列表按企业/状态或父节点建立索引。
        Index("ix_departments_enterprise_status", "enterprise_id", "status"),
        Index("ix_departments_enterprise_parent", "enterprise_id", "parent_department_id"),
        {"info": {"domain": "governance", "contains_quota_values": False}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 code，供后续业务分支继续处理。
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 name，供后续业务分支继续处理。
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 parent_department_id，供后续业务分支继续处理。
    parent_department_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 admin_user_id，供后续业务分支继续处理。
    admin_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")

    # 调用 relationship 获取 enterprise，供后续业务分支继续处理。
    enterprise = relationship("Enterprise", back_populates="departments")
    # 调用 relationship 获取 users，供后续业务分支继续处理。
    users = relationship("User", foreign_keys="User.department_id", back_populates="department")
    # 调用 relationship 获取 admin，供后续业务分支继续处理。
    admin = relationship("User", foreign_keys=[admin_user_id], back_populates="administered_departments")


# Project 是企业内的资金归属主体，经理变更通过 successor project 表达。
class Project(TimestampMixin, VersionMixin, Base):
    """Enterprise project with an immutable manager once funded."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "projects"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # 项目 code 和 predecessor 在企业内唯一，防止重复继任链。
        UniqueConstraint("enterprise_id", "id", name="uq_projects_enterprise_id"),
        UniqueConstraint("enterprise_id", "code", name="uq_projects_enterprise_code"),
        UniqueConstraint("enterprise_id", "predecessor_project_id", name="uq_projects_predecessor"),
        ForeignKeyConstraint(
            ["enterprise_id", "predecessor_project_id"],
            ["projects.enterprise_id", "projects.id"],
            name="fk_projects_predecessor",
        ),
        CheckConstraint(
            "lifecycle IN ('planned','active','closing','completed','cancelled','archived')",
            name="projects_lifecycle",
        ),
        CheckConstraint(
            # end_at 为空表示尚未结束，否则必须晚于 start_at。
            "end_at IS NULL OR start_at IS NULL OR end_at > start_at",
            name="projects_lifecycle_interval",
        ),
        Index("ix_projects_enterprise_lifecycle", "enterprise_id", "lifecycle"),
        Index("ix_projects_manager_lifecycle", "enterprise_id", "project_manager_id", "lifecycle"),
        {"info": {"domain": "governance", "manager_change": "successor_project"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 code，供后续业务分支继续处理。
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 name，供后续业务分支继续处理。
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 project_manager_id，供后续业务分支继续处理。
    project_manager_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 调用 mapped_column 获取 predecessor_project_id，供后续业务分支继续处理。
    predecessor_project_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 lifecycle，供后续业务分支继续处理。
    lifecycle: Mapped[str] = mapped_column(String(24), nullable=False, default="planned")
    # 调用 mapped_column 获取 start_at，供后续业务分支继续处理。
    start_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 end_at，供后续业务分支继续处理。
    end_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 description，供后续业务分支继续处理。
    description: Mapped[str | None] = mapped_column(String(1024), nullable=True)


# ProjectDepartmentAllocation 只记录项目到部门的版本化归属，不反向持有账户指针。
class ProjectDepartmentAllocation(TimestampMixin, VersionMixin, Base):
    """Versioned project-to-department attribution without a reverse account pointer."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "project_department_allocations"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # 同一项目/部门可有多个历史版本，但每个 allocation_version 只能出现一次。
        UniqueConstraint(
            "enterprise_id",
            "project_id",
            "department_id",
            "allocation_version",
            name="uq_project_department_allocations_version",
        ),
        UniqueConstraint("enterprise_id", "id", name="uq_project_department_allocations_enterprise_id"),
        ForeignKeyConstraint(
            ["enterprise_id", "project_id"],
            ["projects.enterprise_id", "projects.id"],
            name="fk_project_department_allocations_project",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "department_id"],
            ["departments.enterprise_id", "departments.id"],
            name="fk_project_department_allocations_department",
        ),
        CheckConstraint(
            "status IN ('initializing','active','frozen','reclaimed','closed')",
            name="project_department_allocations_status",
        ),
        CheckConstraint(
            # valid_until 为空代表持续有效，否则必须晚于 valid_from。
            "valid_until IS NULL OR valid_until > valid_from",
            name="project_department_allocations_interval",
        ),
        CheckConstraint("allocation_version > 0", name="project_department_allocations_version"),
        Index(
            "ix_project_department_allocations_department_status",
            "enterprise_id",
            "department_id",
            "status",
        ),
        {"info": {"domain": "governance", "contains_quota_values": False}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 project_id，供后续业务分支继续处理。
    project_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 department_id，供后续业务分支继续处理。
    department_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 allocation_version，供后续业务分支继续处理。
    allocation_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="initializing")
    # 调用 mapped_column 获取 valid_from，供后续业务分支继续处理。
    valid_from: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 valid_until，供后续业务分支继续处理。
    valid_until: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# AccessKey 是带一次性 claim 和撤销排空生命周期的治理凭证，明文永不落库。
class AccessKey(TimestampMixin, VersionMixin, Base):
    """Governance access key with a one-time claim and revocation drain lifecycle."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "access_keys"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # key_hash 是全局幂等身份，scope 外键均携带企业键。
        UniqueConstraint("enterprise_id", "id", name="uq_access_keys_enterprise_id"),
        UniqueConstraint("key_hash", name="uq_access_keys_key_hash"),
        ForeignKeyConstraint(
            ["enterprise_id", "department_id"],
            ["departments.enterprise_id", "departments.id"],
            name="fk_access_keys_department",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "project_id"],
            ["projects.enterprise_id", "projects.id"],
            name="fk_access_keys_project",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "project_department_allocation_id"],
            ["project_department_allocations.enterprise_id", "project_department_allocations.id"],
            name="fk_access_keys_project_department",
        ),
        CheckConstraint("scope_type IN ('department','project')", name="access_keys_scope_type"),
        CheckConstraint(
            # department/project 两种范围互斥，项目范围必须绑定分配版本。
            "(scope_type = 'department' AND department_id IS NOT NULL "
            "AND project_id IS NULL AND project_department_allocation_id IS NULL) OR "
            "(scope_type = 'project' AND department_id IS NULL "
            "AND project_id IS NOT NULL AND project_department_allocation_id IS NOT NULL)",
            name="access_keys_scope_subject",
        ),
        CheckConstraint(
            "status IN ('pending_claim','active','disabled','revoking','revoked','expired')",
            name="access_keys_status",
        ),
        CheckConstraint(
            # pending_claim 不保存任何密钥材料；claim 后必须形成完整 secret bundle。
            "(status = 'pending_claim' AND key_prefix IS NULL AND key_hash IS NULL "
            "AND hash_version IS NULL AND pepper_key_id IS NULL) OR "
            "(status <> 'pending_claim' AND key_prefix IS NOT NULL AND key_hash IS NOT NULL "
            "AND hash_version IS NOT NULL AND pepper_key_id IS NOT NULL)",
            name="access_keys_secret_bundle",
        ),
        Index("ix_access_keys_owner_status", "enterprise_id", "owner_user_id", "status"),
        Index("ix_access_keys_scope_status", "enterprise_id", "scope_type", "status"),
        # Prefix lookup still verifies the full HMAC and current owner/enterprise state on every request.
        Index("ix_access_keys_prefix_status", "key_prefix", "status"),
        {"info": {"domain": "governance", "secret_plaintext_stored": False}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 owner_user_id，供后续业务分支继续处理。
    owner_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 调用 mapped_column 获取 issuer_user_id，供后续业务分支继续处理。
    issuer_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 调用 mapped_column 获取 name，供后续业务分支继续处理。
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    # 只有前缀、hash、hash_version 和 pepper_key_id，没有明文密钥字段。
    key_prefix: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # 调用 mapped_column 获取 key_hash，供后续业务分支继续处理。
    key_hash: Mapped[bytes | None] = mapped_column(VARBINARY(64), nullable=True)
    # 调用 mapped_column 获取 hash_version，供后续业务分支继续处理。
    hash_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 pepper_key_id，供后续业务分支继续处理。
    pepper_key_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # 调用 mapped_column 获取 scope_type，供后续业务分支继续处理。
    scope_type: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 department_id，供后续业务分支继续处理。
    department_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 project_id，供后续业务分支继续处理。
    project_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 project_department_allocation_id，供后续业务分支继续处理。
    project_department_allocation_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 allowed_client_types，供后续业务分支继续处理。
    allowed_client_types: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    # 调用 mapped_column 获取 request_policy，供后续业务分支继续处理。
    request_policy: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending_claim")
    # 调用 mapped_column 获取 expires_at，供后续业务分支继续处理。
    expires_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 claimed_at，供后续业务分支继续处理。
    claimed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 last_rotated_at，供后续业务分支继续处理。
    last_rotated_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 revocation_reason，供后续业务分支继续处理。
    revocation_reason: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # 调用 mapped_column 获取 revoked_at，供后续业务分支继续处理。
    revoked_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 expired_at，供后续业务分支继续处理。
    expired_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# QuotaAccount 是单一 QUOTA-EQ 单位的治理账户，余额由台账和 projection 派生。
class QuotaAccount(TimestampMixin, VersionMixin, Base):
    """Single-unit QUOTA-EQ governance account for one immutable business subject."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "quota_accounts"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # subject_key 保证同一企业的业务主体只拥有一个账户身份。
        UniqueConstraint("enterprise_id", "id", name="uq_quota_accounts_enterprise_id"),
        UniqueConstraint("enterprise_id", "code", name="uq_quota_accounts_enterprise_code"),
        UniqueConstraint("enterprise_id", "subject_key", name="uq_quota_accounts_enterprise_subject"),
        UniqueConstraint("enterprise_id", "access_key_id", name="uq_quota_accounts_access_key"),
        UniqueConstraint(
            "enterprise_id",
            "project_department_allocation_id",
            name="uq_quota_accounts_project_department",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "parent_quota_account_id"],
            ["quota_accounts.enterprise_id", "quota_accounts.id"],
            name="fk_quota_accounts_parent",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "department_id"],
            ["departments.enterprise_id", "departments.id"],
            name="fk_quota_accounts_department",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "project_id"],
            ["projects.enterprise_id", "projects.id"],
            name="fk_quota_accounts_project",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "project_department_allocation_id"],
            ["project_department_allocations.enterprise_id", "project_department_allocations.id"],
            name="fk_quota_accounts_project_department",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "access_key_id"],
            ["access_keys.enterprise_id", "access_keys.id"],
            name="fk_quota_accounts_access_key",
        ),
        CheckConstraint(
            "scope_type IN ('enterprise','department','project_manager','project','project_department','access_key')",
            name="quota_accounts_scope_type",
        ),
        CheckConstraint(
            # scope_type 与 department/project/user/access_key 字段严格一一对应。
            "(scope_type = 'enterprise' AND department_id IS NULL AND project_id IS NULL "
            "AND project_department_allocation_id IS NULL AND user_id IS NULL "
            "AND access_key_id IS NULL) OR "
            "(scope_type = 'department' AND department_id IS NOT NULL AND project_id IS NULL "
            "AND project_department_allocation_id IS NULL AND user_id IS NULL "
            "AND access_key_id IS NULL) OR "
            "(scope_type = 'project_manager' AND department_id IS NULL AND project_id IS NULL "
            "AND project_department_allocation_id IS NULL AND user_id IS NOT NULL "
            "AND access_key_id IS NULL) OR "
            "(scope_type = 'project' AND department_id IS NULL AND project_id IS NOT NULL "
            "AND project_department_allocation_id IS NULL AND user_id IS NULL "
            "AND access_key_id IS NULL) OR "
            "(scope_type = 'project_department' AND department_id IS NULL AND project_id IS NULL "
            "AND project_department_allocation_id IS NOT NULL AND user_id IS NULL "
            "AND access_key_id IS NULL) OR "
            "(scope_type = 'access_key' AND department_id IS NULL AND project_id IS NULL "
            "AND project_department_allocation_id IS NULL AND user_id IS NULL "
            "AND access_key_id IS NOT NULL)",
            name="quota_accounts_scope_subject",
        ),
        CheckConstraint("warning_threshold_ratio BETWEEN 0 AND 1", name="quota_accounts_warning_ratio"),
        # parent 在首次台账入账后不可替换，保证额度层级历史可追溯。
        CheckConstraint("status IN ('active','disabled','closed')", name="quota_accounts_status"),
        Index("ix_quota_accounts_scope", "enterprise_id", "scope_type", "status"),
        Index("ix_quota_accounts_parent", "enterprise_id", "parent_quota_account_id"),
        {"info": {"domain": "governance", "unit": "QUOTA-EQ", "parent_immutable_after_posting": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 code，供后续业务分支继续处理。
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 name，供后续业务分支继续处理。
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 scope_type，供后续业务分支继续处理。
    scope_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # subject_key 是业务主体的稳定键，parent 记录合法的层级资金来源。
    subject_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 parent_quota_account_id，供后续业务分支继续处理。
    parent_quota_account_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 department_id，供后续业务分支继续处理。
    department_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 project_id，供后续业务分支继续处理。
    project_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 project_department_allocation_id，供后续业务分支继续处理。
    project_department_allocation_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 user_id，供后续业务分支继续处理。
    user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    # 调用 mapped_column 获取 access_key_id，供后续业务分支继续处理。
    access_key_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 warning_threshold_ratio，供后续业务分支继续处理。
    warning_threshold_ratio: Mapped[Decimal] = mapped_column(
        DECIMAL(8, 6),
        nullable=False,
        default=Decimal("0.800000"),
        server_default="0.800000",
    )
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")


# QuotaCyclePolicy 定义按日历周期从合法父账户拨款的规则。
class QuotaCyclePolicy(TimestampMixin, VersionMixin, Base):
    """Calendar policy that funds one quota account from its legal parent."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "quota_cycle_policies"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # 一个企业账户只能有一条启用中的周期策略。
        UniqueConstraint("enterprise_id", "id", name="uq_quota_cycle_policies_enterprise_id"),
        UniqueConstraint("enterprise_id", "enabled_account_key", name="uq_quota_cycle_policies_enabled_account"),
        ForeignKeyConstraint(
            ["enterprise_id", "quota_account_id"],
            ["quota_accounts.enterprise_id", "quota_accounts.id"],
            name="fk_quota_cycle_policies_account",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "funding_quota_account_id"],
            ["quota_accounts.enterprise_id", "quota_accounts.id"],
            name="fk_quota_cycle_policies_funding",
        ),
        CheckConstraint(
            "period_type IN ('daily','weekly','monthly','quarterly','yearly','custom')",
            name="quota_cycle_policies_period_type",
        ),
        CheckConstraint("allocation_quota_eq >= 0", name="quota_cycle_policies_allocation"),
        CheckConstraint("anchor_day IS NULL OR anchor_day BETWEEN 1 AND 31", name="quota_cycle_policies_day"),
        CheckConstraint("anchor_hour BETWEEN 0 AND 23", name="quota_cycle_policies_hour"),
        CheckConstraint("anchor_minute BETWEEN 0 AND 59", name="quota_cycle_policies_minute"),
        CheckConstraint(
            "anchor_month IS NULL OR anchor_month BETWEEN 1 AND 12",
            name="quota_cycle_policies_month",
        ),
        CheckConstraint(
            "anchor_weekday IS NULL OR anchor_weekday BETWEEN 0 AND 6",
            name="quota_cycle_policies_weekday",
        ),
        CheckConstraint(
            # custom 周期必须提供 RRULE，标准周期不能夹带自定义规则。
            "(period_type = 'custom' AND custom_rrule IS NOT NULL) OR "
            "(period_type <> 'custom' AND custom_rrule IS NULL)",
            name="quota_cycle_policies_custom_rule",
        ),
        # worker 按 enabled/next_cycle_at 找到待运行策略。
        Index("ix_quota_cycle_policies_due", "enabled", "next_cycle_at", "id"),
        {"info": {"domain": "governance", "calendar_interval": "[start,end)"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 quota_account_id，供后续业务分支继续处理。
    quota_account_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 funding_quota_account_id，供后续业务分支继续处理。
    funding_quota_account_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 period_type，供后续业务分支继续处理。
    period_type: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 timezone，供后续业务分支继续处理。
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 anchor_day，供后续业务分支继续处理。
    anchor_day: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    # 调用 mapped_column 获取 anchor_hour，供后续业务分支继续处理。
    anchor_hour: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 anchor_minute，供后续业务分支继续处理。
    anchor_minute: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 anchor_month，供后续业务分支继续处理。
    anchor_month: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    # 调用 mapped_column 获取 anchor_weekday，供后续业务分支继续处理。
    anchor_weekday: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    # 调用 mapped_column 获取 custom_rrule，供后续业务分支继续处理。
    custom_rrule: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    # 调用 mapped_column 获取 calendar_rule_version，供后续业务分支继续处理。
    calendar_rule_version: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 allocation_quota_eq，供后续业务分支继续处理。
    allocation_quota_eq: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 queue_enabled，供后续业务分支继续处理。
    queue_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    # 调用 mapped_column 获取 enabled，供后续业务分支继续处理。
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    # 调用 mapped_column 获取 enabled_account_key，供后续业务分支继续处理。
    enabled_account_key: Mapped[int | None] = mapped_column(
        # 计算列只为启用策略生成唯一键，禁用后允许历史策略保留。
        BigInteger,
        Computed("CASE WHEN enabled = 1 THEN quota_account_id ELSE NULL END", persisted=True),
        nullable=True,
    )
    # 调用 mapped_column 获取 next_cycle_at，供后续业务分支继续处理。
    next_cycle_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 last_cycle_at，供后续业务分支继续处理。
    last_cycle_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# QuotaCycle 是一个治理账户的可审计资金周期，记录拨款、过期和待结算负债。
class QuotaCycle(TimestampMixin, VersionMixin, Base):
    """Auditable funding period for one governance account."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "quota_cycles"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # 同一策略的 cycle_key 幂等，避免 worker 重复创建相同周期。
        UniqueConstraint("enterprise_id", "id", name="uq_quota_cycles_enterprise_id"),
        UniqueConstraint("enterprise_id", "policy_id", "cycle_key", name="uq_quota_cycles_policy_key"),
        ForeignKeyConstraint(
            ["enterprise_id", "policy_id"],
            ["quota_cycle_policies.enterprise_id", "quota_cycle_policies.id"],
            name="fk_quota_cycles_policy",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "quota_account_id"],
            ["quota_accounts.enterprise_id", "quota_accounts.id"],
            name="fk_quota_cycles_account",
        ),
        CheckConstraint("period_end > period_start", name="quota_cycles_interval"),
        CheckConstraint(
            # 周期各类金额均为非负，释放/迟到结算另行累计而不改写历史拨款。
            "credited_quota_eq >= 0 AND expired_quota_eq >= 0 "
            "AND reservation_liability_quota_eq >= 0 AND released_after_close_quota_eq >= 0 "
            "AND late_settled_quota_eq >= 0",
            name="quota_cycles_amounts",
        ),
        CheckConstraint(
            # 状态区分排队、资金阻塞、开启、活跃、关闭及失败恢复阶段。
            "status IN ('scheduled','funding_blocked','opening','active','closing','closed',"
            "'closed_with_pending_liability','failed')",
            name="quota_cycles_status",
        ),
        Index(
            "ix_quota_cycles_account_period",
            "enterprise_id",
            "quota_account_id",
            "period_start",
            "period_end",
        ),
        Index("ix_quota_cycles_status", "status", "period_end", "id"),
        {"info": {"domain": "governance", "calendar_interval": "[start,end)"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 policy_id，供后续业务分支继续处理。
    policy_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 quota_account_id，供后续业务分支继续处理。
    quota_account_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 cycle_key，供后续业务分支继续处理。
    cycle_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 period_start，供后续业务分支继续处理。
    period_start: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 period_end，供后续业务分支继续处理。
    period_end: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 credited_quota_eq，供后续业务分支继续处理。
    credited_quota_eq: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 expired_quota_eq，供后续业务分支继续处理。
    expired_quota_eq: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="scheduled")
    # 调用 mapped_column 获取 reservation_liability_quota_eq，供后续业务分支继续处理。
    reservation_liability_quota_eq: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 released_after_close_quota_eq，供后续业务分支继续处理。
    released_after_close_quota_eq: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 late_settled_quota_eq，供后续业务分支继续处理。
    late_settled_quota_eq: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 started_at，供后续业务分支继续处理。
    started_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 completed_at，供后续业务分支继续处理。
    completed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 error_code，供后续业务分支继续处理。
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 error_message，供后续业务分支继续处理。
    error_message: Mapped[str | None] = mapped_column(String(1024), nullable=True)


# QuotaCycleWaitingRequest 是周期边界期间的 FIFO 请求票据，释放后必须重试或结束。
class QuotaCycleWaitingRequest(TimestampMixin, VersionMixin, Base):
    """FIFO request ticket blocked only during a quota-cycle boundary."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "quota_cycle_waiting_requests"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # request 和 sequence_no 分别保证每个请求唯一、队列顺序唯一。
        UniqueConstraint("enterprise_id", "id", name="uq_quota_cycle_waiting_enterprise_id"),
        UniqueConstraint("quota_cycle_id", "request_id", name="uq_quota_cycle_waiting_request"),
        UniqueConstraint("quota_cycle_id", "sequence_no", name="uq_quota_cycle_waiting_sequence"),
        UniqueConstraint("enterprise_id", "active_wait_key", name="uq_quota_cycle_waiting_active_request"),
        ForeignKeyConstraint(
            ["enterprise_id", "quota_cycle_id"],
            ["quota_cycles.enterprise_id", "quota_cycles.id"],
            name="fk_quota_cycle_waiting_blocking_cycle",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "released_to_quota_cycle_id"],
            ["quota_cycles.enterprise_id", "quota_cycles.id"],
            name="fk_quota_cycle_waiting_release_cycle",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "request_id"],
            ["gateway_requests.enterprise_id", "gateway_requests.request_id"],
            name="fk_quota_cycle_waiting_request",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "access_key_id"],
            ["access_keys.enterprise_id", "access_keys.id"],
            name="fk_quota_cycle_waiting_access_key",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "quota_account_id"],
            ["quota_accounts.enterprise_id", "quota_accounts.id"],
            name="fk_quota_cycle_waiting_account",
        ),
        CheckConstraint(
            # waiting/released/retry_required 等状态描述等待票据的完整生命周期。
            "state IN ('waiting','released','retry_required','timed_out','cancelled','failed')",
            name="quota_cycle_waiting_state",
        ),
        Index("ix_quota_cycle_waiting_fifo", "quota_cycle_id", "state", "sequence_no"),
        Index("ix_quota_cycle_waiting_deadline", "state", "deadline_at", "id"),
        {"info": {"domain": "governance", "fifo": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 quota_cycle_id，供后续业务分支继续处理。
    quota_cycle_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 released_to_quota_cycle_id，供后续业务分支继续处理。
    released_to_quota_cycle_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 request_id，供后续业务分支继续处理。
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 access_key_id，供后续业务分支继续处理。
    access_key_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 quota_account_id，供后续业务分支继续处理。
    quota_account_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 quota_account_version，供后续业务分支继续处理。
    quota_account_version: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 sequence_no，供后续业务分支继续处理。
    sequence_no: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 state，供后续业务分支继续处理。
    state: Mapped[str] = mapped_column(String(24), nullable=False, default="waiting")
    # 调用 mapped_column 获取 active_wait_key，供后续业务分支继续处理。
    active_wait_key: Mapped[str | None] = mapped_column(
        # 只有 waiting 状态生成 active key，同一请求不能同时排队两次。
        String(64),
        Computed("CASE WHEN state = 'waiting' THEN request_id ELSE NULL END", persisted=True),
        nullable=True,
    )
    # 调用 mapped_column 获取 request_metadata，供后续业务分支继续处理。
    request_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    # 调用 mapped_column 获取 request_payload_hash，供后续业务分支继续处理。
    request_payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 deadline_at，供后续业务分支继续处理。
    deadline_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 released_at，供后续业务分支继续处理。
    released_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 failure_code，供后续业务分支继续处理。
    failure_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 failure_message，供后续业务分支继续处理。
    failure_message: Mapped[str | None] = mapped_column(String(1024), nullable=True)


# QuotaReservation 是路由到具体 attempt 的 QUOTA-EQ 授权，结算通过事件追加。
class QuotaReservation(TimestampMixin, VersionMixin, Base):
    """One route-specific QUOTA-EQ authorization for one provider attempt."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "quota_reservations"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # 同一企业的 request + attempt_no 只能有一笔保留。
        UniqueConstraint("enterprise_id", "id", name="uq_quota_reservations_enterprise_id"),
        UniqueConstraint(
            "enterprise_id",
            "request_id",
            "attempt_no",
            name="uq_quota_reservations_request_attempt",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "request_id"],
            ["gateway_requests.enterprise_id", "gateway_requests.request_id"],
            name="fk_quota_reservations_request",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "quota_account_id"],
            ["quota_accounts.enterprise_id", "quota_accounts.id"],
            name="fk_quota_reservations_account",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "access_key_id"],
            ["access_keys.enterprise_id", "access_keys.id"],
            name="fk_quota_reservations_access_key",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "quota_cycle_id"],
            ["quota_cycles.enterprise_id", "quota_cycles.id"],
            name="fk_quota_reservations_cycle",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "pricing_rule_id"],
            ["quota_eq_pricing_rule_versions.enterprise_id", "quota_eq_pricing_rule_versions.id"],
            name="fk_quota_reservations_pricing_rule",
        ),
        CheckConstraint(
            # 预留、已结算、未释放和超额金额必须满足非负及方程约束。
            "estimated_quota_eq >= 0 AND authorized_quota_eq >= estimated_quota_eq "
            "AND settled_quota_eq >= 0 AND remaining_reserved_quota_eq >= 0 "
            "AND released_unused_quota_eq >= 0 AND overrun_quota_eq >= 0",
            name="quota_reservations_amounts",
        ),
        CheckConstraint(
            # 每笔预留必须携带完整供应商路由及准入冻结的计费规则身份。
            "attempt_no IS NOT NULL AND attempt_no > 0 AND pricing_rule_id IS NOT NULL "
            "AND pricing_rule_checksum IS NOT NULL AND provider_id IS NOT NULL "
            "AND provider_account_id IS NOT NULL AND provider_model_id IS NOT NULL",
            name="quota_reservations_pricing_source",
        ),
        CheckConstraint("max_billable_attempts > 0", name="quota_reservations_attempts"),
        CheckConstraint(
            # overrun 只能由 settled 超过 authorized 产生，不能被手工写入。
            "overrun_quota_eq = GREATEST(settled_quota_eq - authorized_quota_eq, 0)",
            name="quota_reservations_overrun_equation",
        ),
        CheckConstraint(
            "status IN ('active','partially_settled','settled','released','expired','late_settled')",
            name="quota_reservations_status",
        ),
        CheckConstraint(
            # release_reason 受限于统一枚举，便于清理 worker 和审计解释。
            "release_reason IS NULL OR release_reason IN "
            "('request_terminal','reservation_expired','gateway_no_usage',"
            "'stream_usage_missing','client_cancelled','stream_transport_failed',"
            "'confirmed_no_usage','ttl')",
            name="quota_reservations_release_reason",
        ),
        Index("ix_quota_reservations_cleanup", "status", "expires_at", "heartbeat_at", "id"),
        Index("ix_quota_reservations_account", "enterprise_id", "quota_account_id", "status"),
        {"info": {"domain": "governance", "unit": "QUOTA-EQ", "one_per_attempt": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 request_id，供后续业务分支继续处理。
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # NULL 表示不可变的 S3 之前请求级历史；新 reservation 必须带正 attempt_no 和完整路由。
    attempt_no: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    # 调用 mapped_column 获取 quota_account_id，供后续业务分支继续处理。
    quota_account_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 access_key_id，供后续业务分支继续处理。
    access_key_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 quota_cycle_id，供后续业务分支继续处理。
    quota_cycle_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 pricing_rule_id，供后续业务分支继续处理。
    pricing_rule_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 pricing_rule_checksum，供后续业务分支继续处理。
    pricing_rule_checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 provider_id，供后续业务分支继续处理。
    provider_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("providers.id"),
        nullable=True,
    )
    # 调用 mapped_column 获取 provider_account_id，供后续业务分支继续处理。
    provider_account_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("provider_accounts.id"),
        nullable=True,
    )
    # 调用 mapped_column 获取 provider_model_id，供后续业务分支继续处理。
    provider_model_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("provider_models.id"),
        nullable=True,
    )
    # 调用 mapped_column 获取 requested_collection_id，供后续业务分支继续处理。
    requested_collection_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("model_collections.id"), nullable=False)
    # 调用 mapped_column 获取 estimate_valuation_policy，供后续业务分支继续处理。
    estimate_valuation_policy: Mapped[str] = mapped_column(String(32), nullable=False, default="requested_model")
    # 调用 mapped_column 获取 estimate_valuation_model_id，供后续业务分支继续处理。
    estimate_valuation_model_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("model_collections.id"), nullable=True
    )
    # 调用 mapped_column 获取 service_tier，供后续业务分支继续处理。
    service_tier: Mapped[str] = mapped_column(String(32), nullable=False)
    # estimate_snapshot 固化准入时的估值输入，后续结算只使用这笔授权的身份。
    estimate_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 estimated_quota_eq，供后续业务分支继续处理。
    estimated_quota_eq: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 authorized_quota_eq，供后续业务分支继续处理。
    authorized_quota_eq: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 retry_reservation_policy，供后续业务分支继续处理。
    retry_reservation_policy: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 max_billable_attempts，供后续业务分支继续处理。
    max_billable_attempts: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    # 调用 mapped_column 获取 settled_quota_eq，供后续业务分支继续处理。
    settled_quota_eq: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 remaining_reserved_quota_eq，供后续业务分支继续处理。
    remaining_reserved_quota_eq: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 released_unused_quota_eq，供后续业务分支继续处理。
    released_unused_quota_eq: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 overrun_quota_eq，供后续业务分支继续处理。
    overrun_quota_eq: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # status 与 settled/released/overrun 金额共同描述保留责任的生命周期。
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")
    # 调用 mapped_column 获取 expires_at，供后续业务分支继续处理。
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 heartbeat_at，供后续业务分支继续处理。
    heartbeat_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 settled_at，供后续业务分支继续处理。
    settled_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 released_at，供后续业务分支继续处理。
    released_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 release_reason，供后续业务分支继续处理。
    release_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)


# OperationReasonCode 是企业级财务操作字典项，物理删除关闭以保留历史引用。
class OperationReasonCode(TimestampMixin, VersionMixin, Base):
    """Enterprise-scoped selectable reason for a governed financial operation."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "operation_reason_codes"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # 企业/场景/code 唯一；active_default_key 保证每个场景最多一个默认项。
        UniqueConstraint("enterprise_id", "id", name="uq_operation_reason_codes_enterprise_id"),
        UniqueConstraint("enterprise_id", "id", "scene", name="uq_operation_reason_codes_enterprise_id_scene"),
        UniqueConstraint("enterprise_id", "scene", "code", name="uq_operation_reason_codes_enterprise_scene_code"),
        UniqueConstraint("active_default_key", name="uq_operation_reason_codes_active_default"),
        CheckConstraint(
            # 场景和备注策略使用固定枚举，供服务层做一致的原因解析。
            "scene IN ('quota_allocation','quota_reclaim','quota_adjustment_credit',"
            "'quota_adjustment_debit','quota_grant','project_quota_allocation',"
            "'project_quota_adjustment_credit','project_quota_adjustment_debit',"
            "'project_department_allocation','project_close')",
            name="operation_reason_codes_scene",
        ),
        CheckConstraint(
            "note_policy IN ('optional','required','forbidden')",
            name="operation_reason_codes_note_policy",
        ),
        CheckConstraint("status IN ('active','inactive')", name="operation_reason_codes_status"),
        # inactive 原因不能保留默认标记。
        CheckConstraint("is_default = 0 OR status = 'active'", name="operation_reason_codes_default_active"),
        CheckConstraint("code REGEXP '^[a-z][a-z0-9_]{1,63}$'", name="operation_reason_codes_code"),
        CheckConstraint("sort_order >= 0", name="operation_reason_codes_sort_order"),
        CheckConstraint(
            "CHAR_LENGTH(TRIM(name_zh_cn)) > 0",
            name="operation_reason_codes_name_zh_cn",
        ),
        Index(
            "ix_operation_reason_codes_list",
            "enterprise_id",
            "scene",
            "status",
            "sort_order",
            "id",
        ),
        Index("ix_operation_reason_codes_keyword", "enterprise_id", "code", "name_zh_cn"),
        {"info": {"domain": "governance", "physical_delete": False}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 scene，供后续业务分支继续处理。
    scene: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 code，供后续业务分支继续处理。
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 name_zh_cn，供后续业务分支继续处理。
    name_zh_cn: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 name_en，供后续业务分支继续处理。
    name_en: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # 调用 mapped_column 获取 description，供后续业务分支继续处理。
    description: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # 调用 mapped_column 获取 note_policy，供后续业务分支继续处理。
    note_policy: Mapped[str] = mapped_column(String(16), nullable=False, default="optional", server_default="optional")
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active", server_default="active")
    # 调用 mapped_column 获取 is_default，供后续业务分支继续处理。
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    # 调用 mapped_column 获取 sort_order，供后续业务分支继续处理。
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 active_default_key，供后续业务分支继续处理。
    active_default_key: Mapped[str | None] = mapped_column(
        # 仅 active + default 生成计算键，inactive 项可保留历史而不占默认槽位。
        String(96),
        Computed(
            "CASE WHEN status = 'active' AND is_default = 1 THEN CONCAT(enterprise_id, ':', scene) ELSE NULL END",
            persisted=True,
        ),
        nullable=True,
    )
    # 调用 mapped_column 获取 created_by_user_id，供后续业务分支继续处理。
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    # 调用 mapped_column 获取 updated_by_user_id，供后续业务分支继续处理。
    updated_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)


# QuotaTransaction 是额度资金移动的不可变幂等头，明细方向由 QuotaLedgerEntry 表达。
class QuotaTransaction(TimestampMixin, VersionMixin, Base):
    """Immutable idempotent header for one QUOTA-EQ funds movement."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "quota_transactions"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # transaction_no、idempotency_key、usage_record/source_event 分别覆盖不同幂等入口。
        UniqueConstraint("enterprise_id", "id", name="uq_quota_transactions_enterprise_id"),
        UniqueConstraint("enterprise_id", "transaction_no", name="uq_quota_transactions_no"),
        UniqueConstraint("enterprise_id", "idempotency_key", name="uq_quota_transactions_idempotency"),
        UniqueConstraint(
            "enterprise_id",
            "business_type",
            "source_event_id",
            name="uq_quota_transactions_grant_source",
        ),
        UniqueConstraint("enterprise_id", "usage_record_id", name="uq_quota_transactions_usage"),
        ForeignKeyConstraint(
            ["enterprise_id", "source_quota_account_id"],
            ["quota_accounts.enterprise_id", "quota_accounts.id"],
            name="fk_quota_transactions_source",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "target_quota_account_id"],
            ["quota_accounts.enterprise_id", "quota_accounts.id"],
            name="fk_quota_transactions_target",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "usage_record_id"],
            ["usage_records.enterprise_id", "usage_records.id"],
            name="fk_quota_transactions_usage",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "reservation_id"],
            ["quota_reservations.enterprise_id", "quota_reservations.id"],
            name="fk_quota_transactions_reservation",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "quota_cycle_id"],
            ["quota_cycles.enterprise_id", "quota_cycles.id"],
            name="fk_quota_transactions_cycle",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "reversal_of_id"],
            ["quota_transactions.enterprise_id", "quota_transactions.id"],
            name="fk_quota_transactions_reversal",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "operation_reason_id", "operation_reason_scene"],
            [
                "operation_reason_codes.enterprise_id",
                "operation_reason_codes.id",
                "operation_reason_codes.scene",
            ],
            name="fk_quota_transactions_operation_reason",
        ),
        CheckConstraint("quota_eq_amount > 0", name="quota_transactions_amount"),
        CheckConstraint(
            # 交易类型集合区分周期拨款、分配、结算、回收、调账和增发。
            "transaction_type IN ('period_credit','manual_credit','allocation','usage_settlement',"
            "'reclaim','expiry','adjustment','reversal','late_usage_settlement','quota_grant')",
            name="quota_transactions_type",
        ),
        CheckConstraint(
            "actor_type IN ('user','system','worker','approval')",
            name="quota_transactions_actor",
        ),
        CheckConstraint(
            "event_code IN ('access_key_issuance','access_key_return',"
            "'operator_quota_allocation','operator_quota_reclaim',"
            "'operator_quota_adjustment_credit','operator_quota_adjustment_debit',"
            "'approved_manual_credit','temporary_discount_grant',"
            "'service_compensation_grant','manual_entitlement_grant',"
            "'project_allocation','project_adjustment_credit',"
            "'project_adjustment_debit','project_department_initial',"
            "'project_department_allocation','project_department_reclaim','project_reclaim',"
            "'quota_cycle_credit','quota_cycle_allocation','cycle_expiry',"
            "'cycle_post_close_release_expiry','usage_settlement',"
            "'late_usage_settlement','usage_settlement_reversal')",
            name="quota_transactions_event_code",
        ),
        CheckConstraint(
            "(operation_reason_id IS NULL AND operation_reason_scene IS NULL) OR "
            "(operation_reason_id IS NOT NULL AND operation_reason_scene IS NOT NULL)",
            name="quota_transactions_operation_reason_pair",
        ),
        CheckConstraint(
            # quota_grant 必须有业务类型和 source_event，其余交易不能伪造增发来源。
            "(transaction_type = 'quota_grant' "
            "AND business_type IN "
            "('temporary_discount','service_compensation','manual_entitlement') "
            "AND source_event_id IS NOT NULL) OR "
            "(transaction_type <> 'quota_grant' AND business_type IS NULL "
            "AND source_event_id IS NULL)",
            name="quota_transactions_grant_source",
        ),
        CheckConstraint(
            # provider cap 豁免必须带批准人、时间和策略版本，且不影响实际成本。
            "provider_cap_exempt = 0 OR (provider_cap_base_included = 1 "
            "AND assessment_exempt = 1 AND exemption_policy_version IS NOT NULL "
            "AND approved_by_user_id IS NOT NULL AND approved_at IS NOT NULL)",
            name="quota_transactions_exemption",
        ),
        CheckConstraint(
            # source/target 的有无由交易类型决定，保证资金流向形状可审计。
            "(transaction_type IN ('allocation','reclaim') AND source_quota_account_id IS NOT NULL "
            "AND target_quota_account_id IS NOT NULL) OR "
            "(transaction_type IN ('period_credit','manual_credit','quota_grant') "
            "AND source_quota_account_id IS NULL AND target_quota_account_id IS NOT NULL) OR "
            "(transaction_type IN ('usage_settlement','late_usage_settlement','expiry') "
            "AND source_quota_account_id IS NOT NULL AND target_quota_account_id IS NULL) OR "
            "transaction_type IN ('adjustment','reversal')",
            name="quota_transactions_shape",
        ),
        Index(
            "ix_quota_transactions_account_time",
            "enterprise_id",
            "source_quota_account_id",
            "occurred_at",
        ),
        Index("ix_quota_transactions_cycle", "enterprise_id", "quota_cycle_id", "occurred_at"),
        Index(
            "ix_quota_transactions_operation_reason_time",
            "enterprise_id",
            "operation_reason_id",
            "occurred_at",
        ),
        {"info": {"domain": "governance", "immutable": True, "unit": "QUOTA-EQ"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 transaction_no，供后续业务分支继续处理。
    transaction_no: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 idempotency_key，供后续业务分支继续处理。
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # payload_hash 覆盖交易业务载荷，配合 idempotency_key 防止重复或篡改。
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 transaction_type，供后续业务分支继续处理。
    transaction_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 business_type，供后续业务分支继续处理。
    business_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # 调用 mapped_column 获取 source_event_id，供后续业务分支继续处理。
    source_event_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # 调用 mapped_column 获取 source_quota_account_id，供后续业务分支继续处理。
    source_quota_account_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 target_quota_account_id，供后续业务分支继续处理。
    target_quota_account_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 quota_eq_amount，供后续业务分支继续处理。
    quota_eq_amount: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 request_id，供后续业务分支继续处理。
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 usage_record_id，供后续业务分支继续处理。
    usage_record_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 reservation_id，供后续业务分支继续处理。
    reservation_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 quota_cycle_id，供后续业务分支继续处理。
    quota_cycle_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 operator_user_id，供后续业务分支继续处理。
    operator_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    # 调用 mapped_column 获取 actor_type，供后续业务分支继续处理。
    actor_type: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 event_code，供后续业务分支继续处理。
    event_code: Mapped[str] = mapped_column(String(64), nullable=False)
    # operation_reason_id/scene 成对保存，确保台账引用的原因不会因字典变化而歧义。
    operation_reason_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 operation_reason_scene，供后续业务分支继续处理。
    operation_reason_scene: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 note，供后续业务分支继续处理。
    note: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # 调用 mapped_column 获取 provider_cap_base_included，供后续业务分支继续处理。
    provider_cap_base_included: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    # 调用 mapped_column 获取 provider_cap_exempt，供后续业务分支继续处理。
    provider_cap_exempt: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    # 调用 mapped_column 获取 assessment_exempt，供后续业务分支继续处理。
    assessment_exempt: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    # 调用 mapped_column 获取 exemption_policy_version，供后续业务分支继续处理。
    exemption_policy_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # 调用 mapped_column 获取 approved_by_user_id，供后续业务分支继续处理。
    approved_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    # 调用 mapped_column 获取 approved_at，供后续业务分支继续处理。
    approved_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 reversal_of_id，供后续业务分支继续处理。
    reversal_of_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 occurred_at，供后续业务分支继续处理。
    occurred_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)


# QuotaLedgerEntry 是一笔不可变交易的借/贷明细，金额始终为正并由 direction 区分。
class QuotaLedgerEntry(TimestampMixin, VersionMixin, Base):
    """Immutable debit or credit generated by a quota transaction."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "quota_ledger_entries"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # 同一交易最多两条明细，entry_no 保证重放顺序稳定。
        UniqueConstraint("enterprise_id", "id", name="uq_quota_ledger_entries_enterprise_id"),
        UniqueConstraint("transaction_id", "entry_no", name="uq_quota_ledger_entries_entry"),
        ForeignKeyConstraint(
            ["enterprise_id", "transaction_id"],
            ["quota_transactions.enterprise_id", "quota_transactions.id"],
            name="fk_quota_ledger_entries_transaction",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "quota_account_id"],
            ["quota_accounts.enterprise_id", "quota_accounts.id"],
            name="fk_quota_ledger_entries_account",
        ),
        CheckConstraint("entry_no IN (1,2)", name="quota_ledger_entries_entry_no"),
        CheckConstraint("direction IN ('credit','debit')", name="quota_ledger_entries_direction"),
        CheckConstraint("quota_eq_amount > 0", name="quota_ledger_entries_amount"),
        Index("ix_quota_ledger_entries_replay", "enterprise_id", "quota_account_id", "id"),
        {"info": {"domain": "governance", "immutable": True, "unit": "QUOTA-EQ"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 transaction_id，供后续业务分支继续处理。
    transaction_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 quota_account_id，供后续业务分支继续处理。
    quota_account_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 entry_no，供后续业务分支继续处理。
    entry_no: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    # 调用 mapped_column 获取 direction，供后续业务分支继续处理。
    direction: Mapped[str] = mapped_column(String(8), nullable=False)
    # 调用 mapped_column 获取 quota_eq_amount，供后续业务分支继续处理。
    quota_eq_amount: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 occurred_at，供后续业务分支继续处理。
    occurred_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)


# QuotaReservationEvent 追加记录 reservation 负债变化，可据此重建 active liability。
class QuotaReservationEvent(TimestampMixin, VersionMixin, Base):
    """Append-only reservation delta used to rebuild active liabilities."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "quota_reservation_events"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # event_key 与 reservation/transaction 复合键共同保障预留事件幂等。
        UniqueConstraint("enterprise_id", "id", name="uq_quota_reservation_events_enterprise_id"),
        UniqueConstraint("enterprise_id", "event_key", name="uq_quota_reservation_events_key"),
        UniqueConstraint(
            "enterprise_id",
            "reservation_id",
            "quota_transaction_id",
            name="uq_quota_reservation_events_transaction",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "reservation_id"],
            ["quota_reservations.enterprise_id", "quota_reservations.id"],
            name="fk_quota_reservation_events_reservation",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "usage_record_id"],
            ["usage_records.enterprise_id", "usage_records.id"],
            name="fk_quota_reservation_events_usage",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "quota_transaction_id"],
            ["quota_transactions.enterprise_id", "quota_transactions.id"],
            name="fk_quota_reservation_events_transaction",
        ),
        CheckConstraint(
            "event_type IN ('reserved','reservation_increased','settlement_applied',"
            "'settlement_reversed','unused_released','expired','late_settlement_applied')",
            name="quota_reservation_events_type",
        ),
        CheckConstraint(
            # 已结算金额非零时必须关联额度交易，防止无台账的隐式扣款。
            "settled_delta_quota_eq = 0 OR quota_transaction_id IS NOT NULL",
            name="quota_reservation_events_settlement_transaction",
        ),
        Index("ix_quota_reservation_events_replay", "enterprise_id", "reservation_id", "id"),
        {"info": {"domain": "governance", "immutable": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 reservation_id，供后续业务分支继续处理。
    reservation_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 event_key，供后续业务分支继续处理。
    event_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 payload_hash，供后续业务分支继续处理。
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 event_type，供后续业务分支继续处理。
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 reserved_delta_quota_eq，供后续业务分支继续处理。
    reserved_delta_quota_eq: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 settled_delta_quota_eq，供后续业务分支继续处理。
    settled_delta_quota_eq: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 usage_record_id，供后续业务分支继续处理。
    usage_record_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 quota_transaction_id，供后续业务分支继续处理。
    quota_transaction_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 from_status，供后续业务分支继续处理。
    from_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    # 调用 mapped_column 获取 to_status，供后续业务分支继续处理。
    to_status: Mapped[str] = mapped_column(String(24), nullable=False)
    # 调用 mapped_column 获取 occurred_at，供后续业务分支继续处理。
    occurred_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)


# QuotaBalanceProjection 是可重建余额投影，等式由 credited/debited/reserved 三项决定。
class QuotaBalanceProjection(TimestampMixin, VersionMixin, Base):
    """Rebuildable QUOTA-EQ balance from ledger and reservation events."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "quota_balance_projections"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # 每个企业账户只维护一份 projection，余额不作为不可变事实来源。
        UniqueConstraint("enterprise_id", "id", name="uq_quota_balance_projections_enterprise_id"),
        UniqueConstraint("enterprise_id", "quota_account_id", name="uq_quota_balance_projections_account"),
        ForeignKeyConstraint(
            ["enterprise_id", "quota_account_id"],
            ["quota_accounts.enterprise_id", "quota_accounts.id"],
            name="fk_quota_balance_projections_account",
        ),
        CheckConstraint(
            "credited_quota_eq >= 0 AND debited_quota_eq >= 0 AND reserved_quota_eq >= 0",
            name="quota_balance_projections_amounts",
        ),
        CheckConstraint(
            # available = credited - debited - reserved，保证投影可以被账本重建。
            "available_quota_eq = credited_quota_eq - debited_quota_eq - reserved_quota_eq",
            name="quota_balance_projections_equation",
        ),
        CheckConstraint(
            # overdrawn 标记必须与 available 的正负一致。
            "(overdrawn = 1 AND available_quota_eq < 0) OR (overdrawn = 0 AND available_quota_eq >= 0)",
            name="quota_balance_projections_overdrawn",
        ),
        Index(
            "ix_quota_balance_projections_overdrawn",
            "enterprise_id",
            "overdrawn",
            "available_quota_eq",
        ),
        {"info": {"domain": "governance", "projection": True, "unit": "QUOTA-EQ"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 quota_account_id，供后续业务分支继续处理。
    quota_account_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 credited_quota_eq，供后续业务分支继续处理。
    credited_quota_eq: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 debited_quota_eq，供后续业务分支继续处理。
    debited_quota_eq: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 reserved_quota_eq，供后续业务分支继续处理。
    reserved_quota_eq: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # available 与三类累计额共同构成可读余额快照，定期可由事件重建。
    available_quota_eq: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 overdrawn，供后续业务分支继续处理。
    overdrawn: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    # 调用 mapped_column 获取 last_ledger_entry_id，供后续业务分支继续处理。
    last_ledger_entry_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("quota_ledger_entries.id"), nullable=True
    )
    # 调用 mapped_column 获取 last_reservation_event_id，供后续业务分支继续处理。
    last_reservation_event_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("quota_reservation_events.id"), nullable=True
    )
    # 调用 mapped_column 获取 rebuilt_at，供后续业务分支继续处理。
    rebuilt_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# AccessKeyIssuance 记录一次额度支持的密钥授权，claim/cancel/expire 只能终结一次。
class AccessKeyIssuance(TimestampMixin, VersionMixin, Base):
    """One quota-backed access-key authorization claimable exactly once."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "access_key_issuances"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # access_key、key account 和企业范围唯一键共同实现一次性授权。
        UniqueConstraint("enterprise_id", "id", name="uq_access_key_issuances_enterprise_id"),
        UniqueConstraint("enterprise_id", "access_key_id", name="uq_access_key_issuances_access_key"),
        UniqueConstraint("enterprise_id", "key_quota_account_id", name="uq_access_key_issuances_key_account"),
        ForeignKeyConstraint(
            ["enterprise_id", "access_key_id"],
            ["access_keys.enterprise_id", "access_keys.id"],
            name="fk_access_key_issuances_access_key",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "source_quota_account_id"],
            ["quota_accounts.enterprise_id", "quota_accounts.id"],
            name="fk_access_key_issuances_source_account",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "key_quota_account_id"],
            ["quota_accounts.enterprise_id", "quota_accounts.id"],
            name="fk_access_key_issuances_key_account",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "allocation_transaction_id"],
            ["quota_transactions.enterprise_id", "quota_transactions.id"],
            name="fk_access_key_issuances_allocation",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "return_transaction_id"],
            ["quota_transactions.enterprise_id", "quota_transactions.id"],
            name="fk_access_key_issuances_return",
        ),
        CheckConstraint("allocated_quota_eq > 0", name="access_key_issuances_amount"),
        CheckConstraint(
            # pending/claimed/cancelled/expired 构成授权 claim 生命周期。
            "status IN ('pending','claimed','cancelled','expired')",
            name="access_key_issuances_status",
        ),
        CheckConstraint("claim_expires_at > created_at", name="access_key_issuances_claim_expiry"),
        Index("ix_access_key_issuances_owner_status", "enterprise_id", "owner_user_id", "status"),
        Index("ix_access_key_issuances_expiry", "status", "claim_expires_at", "id"),
        {"info": {"domain": "governance", "claim_once": True, "contains_secrets": False}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 access_key_id，供后续业务分支继续处理。
    access_key_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 owner_user_id，供后续业务分支继续处理。
    owner_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 调用 mapped_column 获取 authorized_by_user_id，供后续业务分支继续处理。
    authorized_by_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 调用 mapped_column 获取 claimed_by_user_id，供后续业务分支继续处理。
    claimed_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    # 调用 mapped_column 获取 source_quota_account_id，供后续业务分支继续处理。
    source_quota_account_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 key_quota_account_id，供后续业务分支继续处理。
    key_quota_account_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 allocated_quota_eq，供后续业务分支继续处理。
    allocated_quota_eq: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 allocation_transaction_id，供后续业务分支继续处理。
    allocation_transaction_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 return_transaction_id，供后续业务分支继续处理。
    return_transaction_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 claim_expires_at，供后续业务分支继续处理。
    claim_expires_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    # 调用 mapped_column 获取 claimed_at，供后续业务分支继续处理。
    claimed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 cancelled_at，供后续业务分支继续处理。
    cancelled_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 expired_at，供后续业务分支继续处理。
    expired_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 cancel_reason，供后续业务分支继续处理。
    cancel_reason: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # 调用 mapped_column 获取 terminal_operator_user_id，供后续业务分支继续处理。
    terminal_operator_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)


# ProjectQuotaClosure 是项目关停的 exactly-once 排空与回收操作。
class ProjectQuotaClosure(TimestampMixin, VersionMixin, Base):
    """Exactly-once draining and reclaim operation for a project."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "project_quota_closures"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # 项目和幂等键各自唯一，确保关闭任务不会重复生成回收流水。
        UniqueConstraint("enterprise_id", "id", name="uq_project_quota_closures_enterprise_id"),
        UniqueConstraint("enterprise_id", "project_id", name="uq_project_quota_closures_project"),
        UniqueConstraint("enterprise_id", "idempotency_key", name="uq_project_quota_closures_idempotency"),
        ForeignKeyConstraint(
            ["enterprise_id", "project_id"],
            ["projects.enterprise_id", "projects.id"],
            name="fk_project_quota_closures_project",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "project_quota_account_id"],
            ["quota_accounts.enterprise_id", "quota_accounts.id"],
            name="fk_project_quota_closures_project_account",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "target_parent_quota_account_id"],
            ["quota_accounts.enterprise_id", "quota_accounts.id"],
            name="fk_project_quota_closures_parent_account",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "operation_reason_id", "operation_reason_scene"],
            [
                "operation_reason_codes.enterprise_id",
                "operation_reason_codes.id",
                "operation_reason_codes.scene",
            ],
            name="fk_project_quota_closures_operation_reason",
        ),
        CheckConstraint(
            # 关闭原因固定属于 project_close 场景，状态由 worker 推进。
            "operation_reason_scene = 'project_close'",
            name="reason_scene",
        ),
        CheckConstraint(
            "status IN ('pending','draining','processing','completed','failed')",
            name="project_quota_closures_status",
        ),
        Index("ix_project_quota_closures_status", "enterprise_id", "status", "created_at"),
        Index(
            "ix_project_quota_closures_operation_reason_time",
            "enterprise_id",
            "operation_reason_id",
            "created_at",
        ),
        {"info": {"domain": "governance", "exactly_once": True, "drains_liability": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 project_id，供后续业务分支继续处理。
    project_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 project_quota_account_id，供后续业务分支继续处理。
    project_quota_account_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 target_parent_quota_account_id，供后续业务分支继续处理。
    target_parent_quota_account_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    # 调用 mapped_column 获取 operator_user_id，供后续业务分支继续处理。
    operator_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 调用 mapped_column 获取 idempotency_key，供后续业务分支继续处理。
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 payload_hash，供后续业务分支继续处理。
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 operation_reason_id，供后续业务分支继续处理。
    operation_reason_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 operation_reason_scene，供后续业务分支继续处理。
    operation_reason_scene: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 note，供后续业务分支继续处理。
    note: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # 调用 mapped_column 获取 started_at，供后续业务分支继续处理。
    started_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 completed_at，供后续业务分支继续处理。
    completed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 failure_reason，供后续业务分支继续处理。
    failure_reason: Mapped[str | None] = mapped_column(String(1024), nullable=True)


# ProjectQuotaClosureLine 是关闭操作中从各来源账户回收到固定父账户的明细。
class ProjectQuotaClosureLine(TimestampMixin, VersionMixin, Base):
    """One fixed-parent QUOTA-EQ reclaim step in a project closure."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "project_quota_closure_lines"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # 一个关闭任务对同一来源账户只生成一条回收明细。
        UniqueConstraint("enterprise_id", "id", name="uq_project_quota_closure_lines_enterprise_id"),
        UniqueConstraint("closure_id", "source_quota_account_id", name="uq_project_quota_closure_lines_source"),
        ForeignKeyConstraint(
            ["enterprise_id", "closure_id"],
            ["project_quota_closures.enterprise_id", "project_quota_closures.id"],
            name="fk_project_quota_closure_lines_closure",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "source_quota_account_id"],
            ["quota_accounts.enterprise_id", "quota_accounts.id"],
            name="fk_project_quota_closure_lines_source",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "target_quota_account_id"],
            ["quota_accounts.enterprise_id", "quota_accounts.id"],
            name="fk_project_quota_closure_lines_target",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "reclaim_transaction_id"],
            ["quota_transactions.enterprise_id", "quota_transactions.id"],
            name="fk_project_quota_closure_lines_reclaim",
        ),
        CheckConstraint(
            # source available、returned、settled、reserved 全部保留为非负快照。
            "source_available_quota_eq >= 0 AND returned_quota_eq >= 0 "
            "AND settled_quota_eq >= 0 AND reserved_quota_eq >= 0",
            name="project_quota_closure_lines_amounts",
        ),
        Index("ix_project_quota_closure_lines_closure", "enterprise_id", "closure_id"),
        {"info": {"domain": "governance", "unit": "QUOTA-EQ"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 closure_id，供后续业务分支继续处理。
    closure_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 source_quota_account_id，供后续业务分支继续处理。
    source_quota_account_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 target_quota_account_id，供后续业务分支继续处理。
    target_quota_account_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 source_available_quota_eq，供后续业务分支继续处理。
    source_available_quota_eq: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 returned_quota_eq，供后续业务分支继续处理。
    returned_quota_eq: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 settled_quota_eq，供后续业务分支继续处理。
    settled_quota_eq: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 reserved_quota_eq，供后续业务分支继续处理。
    reserved_quota_eq: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 reclaim_transaction_id，供后续业务分支继续处理。
    reclaim_transaction_id: Mapped[int] = mapped_column(BigInteger, nullable=False)


# QuotaAssessmentExemptionAllocation 只做豁免报告分配，不改变实际供应商成本。
class QuotaAssessmentExemptionAllocation(TimestampMixin, VersionMixin, Base):
    """Report-only allocation of approved exemption to candidate usage."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "quota_assessment_exemption_allocations"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # 同一豁免交易对同一 usage 只能分配一次，顺序由 allocation_order 记录。
        UniqueConstraint("enterprise_id", "id", name="uq_quota_assessment_exempt_enterprise_id"),
        UniqueConstraint(
            "enterprise_id",
            "exemption_transaction_id",
            "usage_record_id",
            name="uq_quota_assessment_exempt_usage",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "exemption_transaction_id"],
            ["quota_transactions.enterprise_id", "quota_transactions.id"],
            name="fk_quota_assessment_exempt_transaction",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "access_key_id"],
            ["access_keys.enterprise_id", "access_keys.id"],
            name="fk_quota_assessment_exempt_access_key",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "quota_cycle_id"],
            ["quota_cycles.enterprise_id", "quota_cycles.id"],
            name="fk_quota_assessment_exempt_cycle",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "usage_record_id"],
            ["usage_records.enterprise_id", "usage_records.id"],
            name="fk_quota_assessment_exempt_usage",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "provider_usage_cap_reservation_id"],
            ["provider_usage_cap_reservations.enterprise_id", "provider_usage_cap_reservations.id"],
            name="fk_quota_assessment_exempt_cap_reservation",
        ),
        CheckConstraint(
            # 分配金额不能超过候选豁免额，比例保持在 [0,1]。
            "candidate_exempt_quota_eq > 0 AND allocated_exempt_quota_eq >= 0 "
            "AND allocated_exempt_quota_eq <= candidate_exempt_quota_eq",
            name="quota_assessment_exempt_amounts",
        ),
        CheckConstraint("allocation_ratio BETWEEN 0 AND 1", name="quota_assessment_exempt_ratio"),
        Index(
            "ix_quota_assessment_exempt_cycle",
            "enterprise_id",
            "access_key_id",
            "quota_cycle_id",
            "allocation_order",
        ),
        {"info": {"domain": "governance", "projection": True, "affects_actual_cost": False}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 exemption_transaction_id，供后续业务分支继续处理。
    exemption_transaction_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 access_key_id，供后续业务分支继续处理。
    access_key_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 quota_cycle_id，供后续业务分支继续处理。
    quota_cycle_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 usage_record_id，供后续业务分支继续处理。
    usage_record_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 provider_usage_cap_reservation_id，供后续业务分支继续处理。
    provider_usage_cap_reservation_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 candidate_exempt_quota_eq，供后续业务分支继续处理。
    candidate_exempt_quota_eq: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 allocated_exempt_quota_eq，供后续业务分支继续处理。
    allocated_exempt_quota_eq: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 allocation_ratio，供后续业务分支继续处理。
    allocation_ratio: Mapped[Decimal] = mapped_column(DECIMAL(18, 12), nullable=False)
    # 调用 mapped_column 获取 allocation_order，供后续业务分支继续处理。
    allocation_order: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 formula_version，供后续业务分支继续处理。
    formula_version: Mapped[str] = mapped_column(String(32), nullable=False)
    # calculation_snapshot 固化候选金额、公式版本和排序依据，便于报告复核。
    calculation_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "AccessKey",
    "AccessKeyIssuance",
    "Department",
    "OperationReasonCode",
    "Project",
    "ProjectDepartmentAllocation",
    "ProjectQuotaClosure",
    "ProjectQuotaClosureLine",
    "QuotaAccount",
    "QuotaAssessmentExemptionAllocation",
    "QuotaBalanceProjection",
    "QuotaCycle",
    "QuotaCyclePolicy",
    "QuotaCycleWaitingRequest",
    "QuotaLedgerEntry",
    "QuotaReservation",
    "QuotaReservationEvent",
    "QuotaTransaction",
]
