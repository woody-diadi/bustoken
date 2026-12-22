"""Database-owned QUOTA-EQ currency policy and immutable conversion rates."""

# 模块说明：实现 valuation_models 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime 依赖，使 valuation_models 使用标准接口完成其职责
from datetime import datetime

# 装配 Decimal 依赖，使 valuation_models 使用标准接口完成其职责
from decimal import Decimal

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import AmountType, TimestampMixin, UtcDateTime, VersionMixin


# 部署只允许存在一条估值策略，转换版本则记录跨币种发布历史。
class QuotaEqValuationPolicy(TimestampMixin, VersionMixin, Base):
    """Singleton deployment policy defining the currency represented by QUOTA-EQ."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "quota_eq_valuation_policies"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # id=1 把配置表收敛为 singleton，避免不同基准并存。
        CheckConstraint("id = 1", name="quota_eq_valuation_policy_singleton"),
        CheckConstraint(
            "quota_eq_currency IN ('CNY','USD')",
            name="quota_eq_valuation_policy_currency",
        ),
        {"info": {"domain": "accounting", "database_configuration": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1, server_default="1")
    # 调用 mapped_column 获取 quota_eq_currency，供后续业务分支继续处理。
    quota_eq_currency: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        default="CNY",
        server_default="CNY",
    )
    # 调用 mapped_column 获取 locked_at，供后续业务分支继续处理。
    locked_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 locked_reason，供后续业务分支继续处理。
    locked_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 updated_by_user_id，供后续业务分支继续处理。
    updated_by_user_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
    )


# 业务意图：Immutable administrator-published source-currency conversion rate.
class QuotaEqConversionRateVersion(TimestampMixin, VersionMixin, Base):
    """Immutable administrator-published source-currency conversion rate."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "quota_eq_conversion_rate_versions"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # 同一源币种、QUOTA-EQ 币种对按 version_no 递增，发布版本不可覆盖。
        UniqueConstraint(
            "source_currency",
            "quota_eq_currency",
            "version_no",
            name="uq_quota_eq_conversion_rates_pair_version",
        ),
        CheckConstraint(
            # 转换只允许 CNY/USD 配对且不能发布同币种伪汇率。
            "source_currency IN ('CNY','USD') AND quota_eq_currency IN ('CNY','USD')",
            name="quota_eq_conversion_rates_currencies",
        ),
        CheckConstraint(
            "source_currency <> quota_eq_currency",
            name="quota_eq_conversion_rates_distinct_currency",
        ),
        CheckConstraint("rate > 0", name="quota_eq_conversion_rates_positive"),
        CheckConstraint(
            "status IN ('published','retired')",
            name="quota_eq_conversion_rates_status",
        ),
        CheckConstraint(
            # 生效结束为空表示当前开放版本，否则必须晚于开始时间。
            "effective_to IS NULL OR effective_to > effective_from",
            name="quota_eq_conversion_rates_interval",
        ),
        Index(
            "ix_quota_eq_conversion_rates_current",
            "source_currency",
            "quota_eq_currency",
            "status",
            "effective_from",
            "effective_to",
        ),
        {"info": {"domain": "accounting", "immutable_after_publish": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 source_currency，供后续业务分支继续处理。
    source_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    # 调用 mapped_column 获取 quota_eq_currency，供后续业务分支继续处理。
    quota_eq_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    # 调用 mapped_column 获取 version_no，供后续业务分支继续处理。
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 rate，供后续业务分支继续处理。
    rate: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="published",
        server_default="published",
    )
    # 调用 mapped_column 获取 effective_from，供后续业务分支继续处理。
    effective_from: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 effective_to，供后续业务分支继续处理。
    effective_to: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 source_reference，供后续业务分支继续处理。
    source_reference: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # checksum 将金额、区间和来源引用绑定为可审计的发布证据。
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 created_by_user_id，供后续业务分支继续处理。
    created_by_user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
    )


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["QuotaEqConversionRateVersion", "QuotaEqValuationPolicy"]
