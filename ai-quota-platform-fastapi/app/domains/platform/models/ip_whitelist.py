"""
IP白名单模块，定义 IpWhitelist 模型，映射数据库中的 ip_whitelist 表。

该模型用于管理IP白名单配置，支持两种类型：
- proxy_api: 员工API Key调用代理接口的白名单
- admin_login: 后台登录及管理API的白名单（同时用于登录检查和每请求IP检查）

每种类型支持系统级（enterprise_id为NULL）和企业级（enterprise_id不为空）两层配置。
同一企业同类型只能有一条记录。未配置表示不限制，配置后只有指定IP可访问。

字段说明：
    - name: 规则名称
    - whitelist_type: 白名单类型（proxy_api/admin_login）
    - allowed_ips: 允许的IP/网段列表（JSON数组）
    - enterprise_id: 所属企业ID，NULL表示系统级规则
    - description: 描述
    - is_active: 是否启用

关联关系：
    - enterprise: 所属企业（多对一）
"""

# 模块说明：实现 ip_whitelist 的职责、边界和可观察行为。

# 装配 UTC, datetime 依赖，使 ip_whitelist 使用标准接口完成其职责
from datetime import UTC, datetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint, func

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column, relationship

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# Public timestamps identify UTC and never trigger expired-column lazy loads.
from app.domains.model_support import loaded_column_value

# 复用共享边界 app.utils.serialization，避免在本模块复制其规则
from app.utils.serialization import json_value


# 业务意图：IP白名单模型，映射数据库中的 ip_whitelist 表。
class IpWhitelist(Base):
    """
    IP白名单模型，映射数据库中的 ip_whitelist 表。

    用于管理不同场景下的IP访问控制。支持两种白名单类型：
    - proxy_api: 控制员工通过API Key调用代理接口的IP限制
    - admin_login: 控制后台登录及管理API的IP限制（同时用于登录检查和每请求IP检查）

    支持系统级（enterprise_id为NULL）和企业级（enterprise_id不为空）两层配置。
    查询时企业级优先，无企业级配置时使用系统级配置。

    关联关系：
        - enterprise: 所属企业（多对一）
    """

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "ip_whitelist"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (UniqueConstraint("whitelist_type", "enterprise_id", "deleted_at", name="uk_type_enterprise"),)

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    # 调用 mapped_column 获取 name，供后续业务分支继续处理。
    name: Mapped[str] = mapped_column(String(128), nullable=False, comment="规则名称")
    # 调用 mapped_column 获取 whitelist_type，供后续业务分支继续处理。
    whitelist_type: Mapped[str] = mapped_column(
        String(32), nullable=False, index=True, comment="白名单类型: proxy_api=代理API admin_login=管理后台登录"
    )
    # 调用 mapped_column 获取 allowed_ips，供后续业务分支继续处理。
    allowed_ips: Mapped[list] = mapped_column(
        JSON, nullable=False, comment='允许的IP/网段列表，如["192.168.1.0/24","10.0.0.1"]'
    )
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("enterprises.id"), nullable=True, index=True, comment="所属企业ID，NULL表示系统级规则"
    )
    # 调用 mapped_column 获取 description，供后续业务分支继续处理。
    description: Mapped[str | None] = mapped_column(String(256), nullable=True, comment="描述")
    # 调用 mapped_column 获取 is_active，供后续业务分支继续处理。
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, comment="是否启用")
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

    # 调用 relationship 获取 enterprise，供后续业务分支继续处理。
    enterprise = relationship("Enterprise", back_populates="ip_whitelists")

    # 业务意图：将IP白名单对象转换为字典形式，用于 API 响应序列化。
    def to_dict(self) -> dict:
        """
        将IP白名单对象转换为字典形式，用于 API 响应序列化。

        输出包含白名单的所有字段以及关联企业的名称。

        返回：
            dict: 包含IP白名单所有公开信息的字典。
        """
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "id": self.id,
            "name": self.name,
            "whitelist_type": self.whitelist_type,
            "allowed_ips": self.allowed_ips,
            "enterprise_id": self.enterprise_id,
            "enterprise_name": self.enterprise.name if self.enterprise else "系统级",
            "description": self.description,
            "is_active": self.is_active,
            "created_at": json_value(loaded_column_value(self, "created_at")),
            "updated_at": json_value(loaded_column_value(self, "updated_at")),
        }
