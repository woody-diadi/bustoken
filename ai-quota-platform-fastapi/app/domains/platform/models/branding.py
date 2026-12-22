"""Versioned enterprise branding models."""

# 模块说明：实现 branding 的职责、边界和可观察行为。

# 装配 datetime 依赖，使 branding 使用标准接口完成其职责
from datetime import datetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import utc_naive_now


# 业务意图：品牌配置聚合根，按平台或企业作用域维护当前草稿和发布版本。
class BrandProfile(Base):
    """品牌配置聚合根，按平台或企业作用域维护当前草稿和发布版本。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "brand_profiles"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("scope_key", name="uq_brand_profiles_scope_key"),
        UniqueConstraint("brand_slug", name="uq_brand_profiles_slug"),
        CheckConstraint(
            "(scope_type = 'platform' AND enterprise_id IS NULL) OR "
            "(scope_type = 'enterprise' AND enterprise_id IS NOT NULL)",
            name="brand_profiles_scope",
        ),
        CheckConstraint("revision >= 0", name="brand_profiles_revision"),
        Index("ix_brand_profiles_enterprise", "enterprise_id"),
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 scope_type，供后续业务分支继续处理。
    scope_type: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("enterprises.id"),
        nullable=True,
    )
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(96), nullable=False)
    # 调用 mapped_column 获取 brand_slug，供后续业务分支继续处理。
    brand_slug: Mapped[str | None] = mapped_column(String(96), nullable=True)
    # 调用 mapped_column 获取 active_version_id，供后续业务分支继续处理。
    active_version_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 draft_version_id，供后续业务分支继续处理。
    draft_version_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 revision，供后续业务分支继续处理。
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # 调用 mapped_column 获取 created_at，供后续业务分支继续处理。
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    # 调用 mapped_column 获取 updated_at，供后续业务分支继续处理。
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=utc_naive_now,
    )


# 业务意图：品牌配置的版本记录，区分草稿与已发布状态。
class BrandProfileVersion(Base):
    """品牌配置的版本记录，区分草稿与已发布状态。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "brand_profile_versions"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("profile_id", "version_no", name="uq_brand_versions_number"),
        CheckConstraint("status IN ('draft','published')", name="brand_versions_status"),
        CheckConstraint("version_no > 0", name="brand_versions_number"),
        Index("ix_brand_versions_profile_status", "profile_id", "status"),
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 profile_id，供后续业务分支继续处理。
    profile_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("brand_profiles.id"),
        nullable=False,
    )
    # 调用 mapped_column 获取 version_no，供后续业务分支继续处理。
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    # 调用 mapped_column 获取 display_name，供后续业务分支继续处理。
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 login_tagline，供后续业务分支继续处理。
    login_tagline: Mapped[str | None] = mapped_column(String(256), nullable=True)
    # 调用 mapped_column 获取 primary_color，供后续业务分支继续处理。
    primary_color: Mapped[str] = mapped_column(String(7), nullable=False, default="#2457D6")
    # 调用 mapped_column 获取 secondary_color，供后续业务分支继续处理。
    secondary_color: Mapped[str] = mapped_column(String(7), nullable=False, default="#163A8A")
    # 调用 mapped_column 获取 copyright_text，供后续业务分支继续处理。
    copyright_text: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # 调用 mapped_column 获取 support_url，供后续业务分支继续处理。
    support_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # 调用 mapped_column 获取 logo_asset_id，供后续业务分支继续处理。
    logo_asset_id: Mapped[int | None] = mapped_column(ForeignKey("brand_assets.id"), nullable=True)
    # 调用 mapped_column 获取 login_background_asset_id，供后续业务分支继续处理。
    login_background_asset_id: Mapped[int | None] = mapped_column(
        ForeignKey("brand_assets.id"),
        nullable=True,
    )
    # 调用 mapped_column 获取 favicon_asset_id，供后续业务分支继续处理。
    favicon_asset_id: Mapped[int | None] = mapped_column(ForeignKey("brand_assets.id"), nullable=True)
    # 调用 mapped_column 获取 edit_idempotency_key，供后续业务分支继续处理。
    edit_idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # 调用 mapped_column 获取 publish_idempotency_key，供后续业务分支继续处理。
    publish_idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # 调用 mapped_column 获取 publish_note，供后续业务分支继续处理。
    publish_note: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # 调用 mapped_column 获取 created_by，供后续业务分支继续处理。
    created_by: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 调用 mapped_column 获取 created_at，供后续业务分支继续处理。
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    # 调用 mapped_column 获取 published_by，供后续业务分支继续处理。
    published_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    # 调用 mapped_column 获取 published_at，供后续业务分支继续处理。
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


# 业务意图：品牌静态资源元数据，记录存储位置、尺寸、哈希和生命周期。
class BrandAsset(Base):
    """品牌静态资源元数据，记录存储位置、尺寸、哈希和生命周期。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "brand_assets"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        CheckConstraint("asset_type IN ('logo','favicon','login_background')", name="brand_assets_type"),
        CheckConstraint("status IN ('ready','active','retired')", name="brand_assets_status"),
        CheckConstraint("byte_size > 0 AND width > 0 AND height > 0", name="brand_assets_dimensions"),
        UniqueConstraint("storage_key", name="uq_brand_assets_storage_key"),
        Index("ix_brand_assets_scope_status", "scope_key", "status"),
        Index("ix_brand_assets_sha256", "sha256"),
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("enterprises.id"),
        nullable=True,
    )
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(96), nullable=False)
    # 调用 mapped_column 获取 asset_type，供后续业务分支继续处理。
    asset_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 storage_key，供后续业务分支继续处理。
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False)
    # 调用 mapped_column 获取 mime_type，供后续业务分支继续处理。
    mime_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 byte_size，供后续业务分支继续处理。
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 width，供后续业务分支继续处理。
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 height，供后续业务分支继续处理。
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 sha256，供后续业务分支继续处理。
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="ready")
    # 调用 mapped_column 获取 created_by，供后续业务分支继续处理。
    created_by: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 调用 mapped_column 获取 created_at，供后续业务分支继续处理。
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    # 调用 mapped_column 获取 retired_at，供后续业务分支继续处理。
    retired_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


# 业务意图：企业品牌域名验证记录，控制待验证、已验证和停用状态。
class EnterpriseBrandDomain(Base):
    """企业品牌域名验证记录，控制待验证、已验证和停用状态。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "enterprise_brand_domains"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("host", name="uq_enterprise_brand_domains_host"),
        CheckConstraint("status IN ('pending','verified','disabled')", name="brand_domains_status"),
        Index("ix_brand_domains_enterprise", "enterprise_id", "status"),
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 host，供后续业务分支继续处理。
    host: Mapped[str] = mapped_column(String(255), nullable=False)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    # 调用 mapped_column 获取 verification_token_hash，供后续业务分支继续处理。
    verification_token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 verification_method，供后续业务分支继续处理。
    verification_method: Mapped[str] = mapped_column(String(16), nullable=False, default="dns_txt")
    # 调用 mapped_column 获取 verified_at，供后续业务分支继续处理。
    verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # 调用 mapped_column 获取 is_primary，供后续业务分支继续处理。
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # 调用 mapped_column 获取 created_by，供后续业务分支继续处理。
    created_by: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 调用 mapped_column 获取 created_at，供后续业务分支继续处理。
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "BrandAsset",
    "BrandProfile",
    "BrandProfileVersion",
    "EnterpriseBrandDomain",
]
