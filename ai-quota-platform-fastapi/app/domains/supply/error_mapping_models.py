"""Enterprise-owned provider error message mappings."""

# 独立配置表只定义 message 变换，不包含状态码、错误类型或供应凭据。
from datetime import datetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Boolean, CheckConstraint, ForeignKey, ForeignKeyConstraint, Index, Integer, String, Text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import TimestampMixin, UtcDateTime


class ProviderErrorMapping(TimestampMixin, Base):
    """One exact or regular-expression message rule within a provider and enterprise."""

    # 复合供应商外键和 scope 约束共同防止跨企业配置引用。
    __tablename__ = "provider_error_mappings"
    # 为 error_mapping_models 固定 __table_args__ 的成员与顺序，后续处理以此集合为边界
    __table_args__ = (
        ForeignKeyConstraint(
            ["provider_id", "provider_scope_key"],
            ["providers.id", "providers.scope_key"],
            name="fk_provider_error_mappings_provider",
        ),
        CheckConstraint(
            "provider_scope_key = CONCAT('enterprise:', enterprise_id)", name="provider_error_mapping_scope"
        ),
        CheckConstraint("match_type IN ('exact','regex')", name="provider_error_mapping_match_type"),
        CheckConstraint("priority BETWEEN 0 AND 1000", name="provider_error_mapping_priority"),
        Index("ix_provider_error_mappings_lookup", "enterprise_id", "provider_id", "enabled", "deleted_at"),
        {"comment": "企业供应商错误 message 映射规则", "info": {"domain": "supply", "contains_secrets": False}},
    )
    # 规则归属由已登录企业主和已核对供应商生成，不接受客户端指定企业。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="错误映射规则 ID")
    # 经 mapped_column 取得 enterprise_id，供 error_mapping_models 后续步骤使用
    enterprise_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("enterprises.id"), nullable=False, comment="所属企业 ID"
    )
    # 经 mapped_column 取得 provider_id，供 error_mapping_models 后续步骤使用
    provider_id: Mapped[int] = mapped_column(Integer, nullable=False, comment="实际派发供应商 ID")
    # 经 mapped_column 取得 provider_scope_key，供 error_mapping_models 后续步骤使用
    provider_scope_key: Mapped[str] = mapped_column(String(128), nullable=False, comment="供应商企业范围键")
    # 文案保留空格和大小写；优先级仅决定首个匹配，不允许级联改写。
    name: Mapped[str] = mapped_column(String(128), nullable=False, comment="规则名称")
    # 经 mapped_column 取得 match_type，供 error_mapping_models 后续步骤使用
    match_type: Mapped[str] = mapped_column(String(16), nullable=False, comment="message 匹配方式：exact/regex")
    # 经 mapped_column 取得 pattern，供 error_mapping_models 后续步骤使用
    pattern: Mapped[str] = mapped_column(Text, nullable=False, comment="完全匹配文案或 RE2 正则")
    # 经 mapped_column 取得 replacement，供 error_mapping_models 后续步骤使用
    replacement: Mapped[str] = mapped_column(Text, nullable=False, comment="命中后整个 message 的替换文案")
    # 经 mapped_column 取得 priority，供 error_mapping_models 后续步骤使用
    priority: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0", comment="匹配优先级，数值大者先匹配"
    )
    # 经 mapped_column 取得 enabled，供 error_mapping_models 后续步骤使用
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="1", comment="是否启用规则"
    )
    # 兼容项目物理/逻辑删除策略，历史响应记录不依赖规则继续存在。
    deleted_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True, comment="逻辑删除时间")
