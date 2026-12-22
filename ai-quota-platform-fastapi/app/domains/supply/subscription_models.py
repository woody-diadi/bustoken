"""供应商持有的订阅产品身份与不可变商业版本模型。"""

# 模块说明：实现 subscription_models 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime 依赖，使 subscription_models 使用标准接口完成其职责
from datetime import datetime

# 装配 Decimal 依赖，使 subscription_models 使用标准接口完成其职责
from decimal import Decimal

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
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


# 准备 _SCOPE_CHECK，作为当前流程的中间状态或输出数据。
_SCOPE_CHECK = "scope IN ('system','enterprise')"
# 准备 _SCOPE_OWNER_CHECK，作为当前流程的中间状态或输出数据。
_SCOPE_OWNER_CHECK = """
(
    scope = 'system'
    AND enterprise_id IS NULL
    AND scope_key = 'system'
)
OR
(
    scope = 'enterprise'
    AND enterprise_id IS NOT NULL
    AND scope_key = CONCAT('enterprise:', enterprise_id)
)
"""


# 业务意图：由供应商账户选择的稳定产品身份。
class ProviderSubscriptionProduct(TimestampMixin, VersionMixin, Base):
    """由供应商账户选择的稳定产品身份。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "provider_subscription_products"
    # 唯一键、范围/状态检查和 provider 外键共同保证普通订阅产品归属合法。
    __table_args__ = (
        UniqueConstraint("id", "provider_id", "scope_key", name="uq_subscription_products_provider_scope"),
        UniqueConstraint(
            "provider_id",
            "scope_key",
            "code",
            name="uq_subscription_products_code",
        ),
        ForeignKeyConstraint(
            ["provider_id", "provider_scope_key"],
            ["providers.id", "providers.scope_key"],
            name="fk_subscription_products_provider_scope",
        ),
        CheckConstraint(_SCOPE_CHECK, name="subscription_products_scope"),
        CheckConstraint(_SCOPE_OWNER_CHECK, name="subscription_products_scope_owner"),
        CheckConstraint(
            "status IN ('active','disabled')",
            name="subscription_products_status",
        ),
        Index(
            "ix_subscription_products_provider_status",
            "provider_id",
            "scope_key",
            "status",
        ),
        {"info": {"domain": "supply", "stable_identity": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("enterprises.id"),
        nullable=True,
    )
    # 调用 mapped_column 获取 scope，供后续业务分支继续处理。
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 provider_id，供后续业务分支继续处理。
    provider_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 provider_scope_key，供后续业务分支继续处理。
    provider_scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 code，供后续业务分支继续处理。
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 name，供后续业务分支继续处理。
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 description，供后续业务分支继续处理。
    description: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # 调用 mapped_column 获取 builtin_product_code，供后续业务分支继续处理。
    builtin_product_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="active",
        server_default="active",
    )
    # 调用 mapped_column 获取 created_by_user_id，供后续业务分支继续处理。
    created_by_user_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
    )


# 业务意图：不可变采购条款；请求扣额使用独立的企业原价目录和供应商倍率。
class ProviderSubscriptionProductVersion(TimestampMixin, VersionMixin, Base):
    """不可变采购条款；请求扣额使用独立的企业原价目录和供应商倍率。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "provider_subscription_product_versions"
    # 版本号、产品归属、金额、账期和发布状态共同约束不可变采购快照。
    __table_args__ = (
        UniqueConstraint("product_id", "version_no", name="uq_subscription_product_versions_number"),
        UniqueConstraint(
            "id",
            "product_id",
            "provider_id",
            "scope_key",
            name="uq_subscription_product_versions_identity",
        ),
        ForeignKeyConstraint(
            ["product_id", "provider_id", "scope_key"],
            [
                "provider_subscription_products.id",
                "provider_subscription_products.provider_id",
                "provider_subscription_products.scope_key",
            ],
            name="fk_subscription_product_versions_product",
        ),
        CheckConstraint(_SCOPE_CHECK, name="subscription_product_versions_scope"),
        CheckConstraint(_SCOPE_OWNER_CHECK, name="subscription_product_versions_scope_owner"),
        CheckConstraint("version_no > 0", name="subscription_product_versions_number"),
        CheckConstraint("subscription_amount > 0", name="subscription_product_versions_amount"),
        CheckConstraint(
            "billing_interval IN ('daily','weekly','monthly','quarterly','yearly','custom')",
            name="subscription_product_versions_interval",
        ),
        CheckConstraint(
            "billing_interval_count > 0",
            name="subscription_product_versions_interval_count",
        ),
        CheckConstraint(
            "status IN ('draft','published','retired')",
            name="subscription_product_versions_status",
        ),
        # Keep ordinary subscription charging within the shared pricing path.
        CheckConstraint(
            "(status = 'draft' AND checksum IS NULL AND published_at IS NULL AND published_by_user_id IS NULL) OR "
            "(status IN ('published','retired') AND checksum IS NOT NULL AND published_at IS NOT NULL AND published_by_user_id IS NOT NULL)",
            name="subscription_product_versions_publication"),
        Index(
            "ix_subscription_product_versions_product_status",
            "product_id",
            "status",
            "version_no",
        ),
        {"info": {"domain": "supply", "immutable_after_publish": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("enterprises.id"),
        nullable=True,
    )
    # 调用 mapped_column 获取 scope，供后续业务分支继续处理。
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 product_id，供后续业务分支继续处理。
    product_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 provider_id，供后续业务分支继续处理。
    provider_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 version_no，供后续业务分支继续处理。
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 subscription_amount，供后续业务分支继续处理。
    subscription_amount: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 payment_currency，供后续业务分支继续处理。
    payment_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    # 调用 mapped_column 获取 billing_interval，供后续业务分支继续处理。
    billing_interval: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 billing_interval_count，供后续业务分支继续处理。
    billing_interval_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
    )
    # 调用 mapped_column 获取 custom_billing_rrule，供后续业务分支继续处理。
    custom_billing_rrule: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    # 调用 mapped_column 获取 formula_version，供后续业务分支继续处理。
    formula_version: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="subscription-product-v1",
        server_default="subscription-product-v1",
    )
    # 调用 mapped_column 获取 source_reference，供后续业务分支继续处理。
    source_reference: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="draft",
        server_default="draft",
    )
    # 调用 mapped_column 获取 checksum，供后续业务分支继续处理。
    checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 created_by_user_id，供后续业务分支继续处理。
    created_by_user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
    )
    # 调用 mapped_column 获取 published_by_user_id，供后续业务分支继续处理。
    published_by_user_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
    )
    # 调用 mapped_column 获取 published_at，供后续业务分支继续处理。
    published_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["ProviderSubscriptionProduct", "ProviderSubscriptionProductVersion"]
