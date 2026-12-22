"""
企业模块，定义 Enterprise 模型，映射数据库中的 enterprises 表。

该模块实现了多企业架构的核心实体，用于将系统资源和数据进行企业级别的隔离。
每个企业代表一个独立的企业或组织，拥有独立的配置、联系人信息和激活状态，
并通过 code 字段作为全局唯一标识符。

订阅配额池重构（3.36）：
    - 删除旧 subscriptions 关联
    - 新增 subscription_pools 关联关系
    - 新增 pool_members 关联关系

字段说明：
    - name: 企业名称
    - code: 企业编码，全局唯一
    - contact_name / contact_email / contact_phone: 联系人信息
    - config: 企业配置(JSON)，如审批工作流开关
    - is_active: 启用/禁用状态

关联关系：
    - users: 企业下的所有用户（一对多）
    - providers: 企业下的所有供应商（一对多）
    - subscription_pools: 企业下的所有配额池（一对多）
    - pool_members: 企业下的所有池成员（一对多）
    - quotas: 企业下的所有额度分配（一对多）
    - usage_logs: 企业下的所有用量日志（一对多）
    - audit_logs: 企业下的所有审计日志（一对多）
    - departments: 企业下的所有部门（一对多）
"""

# 模块说明：实现 enterprise 的职责、边界和可观察行为。

# 装配 UTC, datetime 依赖，使 enterprise 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Any 依赖，使 enterprise 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, Integer, SmallInteger, String, func

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column, relationship

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# Public instants carry UTC and must not trigger an expired-column database load.
from app.domains.model_support import loaded_column_value

# 复用共享边界 app.utils.serialization，避免在本模块复制其规则
from app.utils.serialization import json_value


# 业务意图：企业模型，映射数据库中的 enterprises 表。
class Enterprise(Base):
    """
    企业模型，映射数据库中的 enterprises 表。

    该模型实现多企业架构的核心实体，用于将系统资源和数据进行企业级别的隔离。
    每个企业代表一个独立的企业或组织，拥有独立的配置（config 字段以 JSON 格式存储，
    例如审批工作流开关等企业级别设置）、联系人信息和激活状态。企业编码（code）全局唯一，
    作为企业的唯一标识符。企业可以管理其下的用户、供应商、订阅、配额、用量日志、
    审计日志、路由规则、全局规则和部门等资源。通过 is_active 字段控制企业的启用/禁用状态。

    关联关系：
        - users: 企业下的所有用户（一对多）
        - providers: 企业下的所有供应商（一对多）
        - subscriptions: 企业下的所有订阅（一对多）
        - quotas: 企业下的所有额度分配（一对多）
        - usage_logs: 企业下的所有用量日志（一对多）
        - audit_logs: 企业下的所有审计日志（一对多）
        - routing_rules: 企业下的所有路由规则（一对多）
        - departments: 企业下的所有部门（一对多）
    """

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "enterprises"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        CheckConstraint("CHAR_LENGTH(base_currency) = 3", name="enterprises_base_currency"),
        CheckConstraint(
            "cost_rounding_scale BETWEEN 0 AND 12",
            name="enterprises_cost_rounding_scale",
        ),
        CheckConstraint(
            "cost_rounding_mode = 'ROUND_HALF_UP'",
            name="enterprises_cost_rounding_mode",
        ),
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    # 调用 mapped_column 获取 name，供后续业务分支继续处理。
    name: Mapped[str] = mapped_column(String(128), nullable=False, comment="企业名称")
    # 调用 mapped_column 获取 code，供后续业务分支继续处理。
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True, comment="企业编码，唯一")
    # 调用 mapped_column 获取 contact_name，供后续业务分支继续处理。
    contact_name: Mapped[str | None] = mapped_column(String(64), comment="联系人")
    # 调用 mapped_column 获取 contact_email，供后续业务分支继续处理。
    contact_email: Mapped[str | None] = mapped_column(String(128), comment="联系邮箱")
    # 调用 mapped_column 获取 contact_phone，供后续业务分支继续处理。
    contact_phone: Mapped[str | None] = mapped_column(String(32), comment="联系电话")
    # 调用 mapped_column 获取 config，供后续业务分支继续处理。
    config: Mapped[Any | None] = mapped_column(JSON, nullable=True, comment="企业配置(JSON)，如审批工作流开关")
    # 调用 mapped_column 获取 base_currency，供后续业务分支继续处理。
    base_currency: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        default="CNY",
        server_default="CNY",
        comment="企业财务本位币",
    )
    # 调用 mapped_column 获取 financial_timezone，供后续业务分支继续处理。
    financial_timezone: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="Asia/Shanghai",
        server_default="Asia/Shanghai",
        comment="财务期间时区",
    )
    # 调用 mapped_column 获取 cost_rounding_scale，供后续业务分支继续处理。
    cost_rounding_scale: Mapped[int] = mapped_column(
        SmallInteger,
        nullable=False,
        default=6,
        server_default="6",
        comment="成本账量化小数位",
    )
    # 调用 mapped_column 获取 cost_rounding_mode，供后续业务分支继续处理。
    cost_rounding_mode: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="ROUND_HALF_UP",
        server_default="ROUND_HALF_UP",
        comment="成本账舍入模式",
    )
    # 调用 mapped_column 获取 is_active，供后续业务分支继续处理。
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, comment="是否启用")
    # 调用 mapped_column 获取 created_at，供后续业务分支继续处理。
    created_at: Mapped[datetime | None] = mapped_column(DateTime, server_default=func.now(), comment="创建时间")
    # 调用 mapped_column 获取 updated_at，供后续业务分支继续处理。
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        server_default=func.now(),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
        comment="更新时间",
    )

    # 调用 relationship 获取 users，供后续业务分支继续处理。
    users = relationship("User", back_populates="enterprise_rel")
    # 调用 relationship 获取 departments，供后续业务分支继续处理。
    departments = relationship("Department", back_populates="enterprise")
    # 调用 relationship 获取 audit_logs，供后续业务分支继续处理。
    audit_logs = relationship("AuditLog", back_populates="enterprise")
    # 调用 relationship 获取 ip_whitelists，供后续业务分支继续处理。
    ip_whitelists = relationship("IpWhitelist", back_populates="enterprise")

    # 业务意图：将企业对象转换为字典形式，用于 API 响应序列化。
    def to_dict(self) -> dict:
        """
        将企业对象转换为字典形式，用于 API 响应序列化。

        输出包含企业的所有字段，配置字典默认以空字典替代 None。

        返回：
            dict: 包含企业所有公开信息的字典。
        """
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "id": self.id,
            "name": self.name,
            "code": self.code,
            "contact_name": self.contact_name,
            "contact_email": self.contact_email,
            "contact_phone": self.contact_phone,
            "config": self.config or {},
            "base_currency": self.base_currency,
            "financial_timezone": self.financial_timezone,
            "cost_rounding_scale": self.cost_rounding_scale,
            "cost_rounding_mode": self.cost_rounding_mode,
            "is_active": self.is_active,
            "created_at": json_value(loaded_column_value(self, "created_at")),
            "updated_at": json_value(loaded_column_value(self, "updated_at")),
        }
