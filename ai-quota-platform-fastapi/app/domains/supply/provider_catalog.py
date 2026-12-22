"""供应商模型目录，由供应域维护供应商模型和账户可用性映射。"""

# 模块说明：实现 provider_catalog 的职责、边界和可观察行为。

# 装配 UTC, datetime 依赖，使 provider_catalog 使用标准接口完成其职责
from datetime import UTC, datetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
    func,
)

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base


# 业务意图：上游供应商提供的模型公开元数据及最近同步时间。
class ProviderModel(Base):
    """上游供应商提供的模型公开元数据及最近同步时间。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "provider_models"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("provider_id", "model_name", name="uk_provider_model_name"),
        UniqueConstraint("id", "provider_id", name="uq_provider_models_id_provider"),
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 provider_id，供后续业务分支继续处理。
    provider_id: Mapped[int] = mapped_column(Integer, ForeignKey("providers.id"), nullable=False, index=True)
    # MySQL NO PAD binary comparison preserves upstream case and trailing spaces.
    model_name: Mapped[str] = mapped_column(
        String(255).with_variant(String(255, collation="utf8mb4_0900_bin"), "mysql"), nullable=False, index=True
    )
    # 调用 mapped_column 获取 display_name，供后续业务分支继续处理。
    display_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # 调用 mapped_column 获取 is_active，供后续业务分支继续处理。
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # 调用 mapped_column 获取 availability_status，供后续业务分支继续处理。
    availability_status: Mapped[str] = mapped_column(String(32), nullable=False, default="available")
    # 调用 mapped_column 获取 model_metadata，供后续业务分支继续处理。
    model_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 last_synced_at，供后续业务分支继续处理。
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # 调用 mapped_column 获取 created_at，供后续业务分支继续处理。
    created_at: Mapped[datetime | None] = mapped_column(DateTime, server_default=func.now())
    # 调用 mapped_column 获取 updated_at，供后续业务分支继续处理。
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        server_default=func.now(),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )


# 业务意图：供应商账户与供应商模型之间的能力、发现状态和可用性映射。
class ProviderAccountModel(Base):
    """供应商账户与供应商模型之间的能力、发现状态和可用性映射。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "provider_account_models"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("enterprise_id", "id", name="uq_account_models_enterprise_id"),
        ForeignKeyConstraint(
            ["provider_account_id", "enterprise_id"],
            ["provider_accounts.id", "provider_accounts.enterprise_id"],
            name="fk_account_model_account_enterprise",
        ),
        ForeignKeyConstraint(
            ["provider_account_id", "provider_id"],
            ["provider_accounts.id", "provider_accounts.provider_id"],
            name="fk_account_model_account_provider",
        ),
        ForeignKeyConstraint(
            ["provider_model_id", "provider_id"],
            ["provider_models.id", "provider_models.provider_id"],
            name="fk_account_model_catalog_provider",
        ),
        UniqueConstraint("provider_account_id", "provider_model_id", name="uk_account_provider_model"),
        UniqueConstraint("provider_account_id", "remote_model_id", name="uk_account_remote_model"),
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 经 mapped_column 取得 provider_id，供 provider_catalog 后续步骤使用
    provider_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 经 mapped_column 取得 enterprise_id，供 provider_catalog 后续步骤使用
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 经 mapped_column 取得 endpoint_identity，供 provider_catalog 后续步骤使用
    endpoint_identity: Mapped[str] = mapped_column(String(64), nullable=False)
    # 经 mapped_column 取得 discovery_evidence，供 provider_catalog 后续步骤使用
    discovery_evidence: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 provider_account_id，供后续业务分支继续处理。
    provider_account_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("provider_accounts.id"),
        nullable=False,
        index=True,
    )
    # 调用 mapped_column 获取 provider_model_id，供后续业务分支继续处理。
    provider_model_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("provider_models.id"),
        nullable=False,
        index=True,
    )
    # Account remote identity must not merge IDs that differ only by trailing spaces.
    remote_model_id: Mapped[str] = mapped_column(
        String(255).with_variant(String(255, collation="utf8mb4_0900_bin"), "mysql"), nullable=False
    )
    # 调用 mapped_column 获取 is_active，供后续业务分支继续处理。
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # 调用 mapped_column 获取 is_manually_disabled，供后续业务分支继续处理。
    is_manually_disabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # 调用 mapped_column 获取 discovery_status，供后续业务分支继续处理。
    discovery_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending_review")
    # 调用 mapped_column 获取 capabilities，供后续业务分支继续处理。
    capabilities: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 remote_metadata，供后续业务分支继续处理。
    remote_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 discovered_at，供后续业务分支继续处理。
    discovered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # 调用 mapped_column 获取 last_seen_at，供后续业务分支继续处理。
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # 调用 mapped_column 获取 missing_since，供后续业务分支继续处理。
    missing_since: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # 调用 mapped_column 获取 consecutive_missing，供后续业务分支继续处理。
    consecutive_missing: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["ProviderAccountModel", "ProviderModel"]
