"""Enterprise collection identity and immutable original-price versions."""

# 装配 datetime 依赖，使 rate_models 使用标准接口完成其职责
from datetime import datetime

# 装配 Decimal 依赖，使 rate_models 使用标准接口完成其职责
from decimal import Decimal

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    Computed,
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


# 定义 ModelCollection，集中描述该类型的数据与行为
class ModelCollection(TimestampMixin, VersionMixin, Base):
    # 保存 __tablename__ 的阶段状态，供 rate_models 后续判断与输出复用
    __tablename__ = "model_collections"
    # 为 rate_models 固定 __table_args__ 的成员与顺序，后续处理以此集合为边界
    __table_args__ = (
        UniqueConstraint("enterprise_id", "id", name="uq_collection_owner_id"),
        UniqueConstraint("enterprise_id", "code", name="uq_collection_owner_code"),
        ForeignKeyConstraint(
            ["enterprise_id", "price_catalog_id"],
            ["quota_eq_rate_catalogs.enterprise_id", "quota_eq_rate_catalogs.id"],
            name="fk_collection_price_catalog_owner",
        ),
        CheckConstraint("status IN ('draft','active','disabled')", name="collection_status"),
        {"info": {"domain": "accounting", "enterprise_owned": True}},
    )
    # 经 mapped_column 取得 id，供 rate_models 后续步骤使用
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 经 mapped_column 取得 enterprise_id，供 rate_models 后续步骤使用
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 经 mapped_column 取得 code，供 rate_models 后续步骤使用
    code: Mapped[str] = mapped_column(String(128), nullable=False)
    # 经 mapped_column 取得 price_catalog_id，供 rate_models 后续步骤使用
    price_catalog_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 经 mapped_column 取得 display_name，供 rate_models 后续步骤使用
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    # 经 mapped_column 取得 model_family，供 rate_models 后续步骤使用
    model_family: Mapped[str] = mapped_column(String(64), nullable=False, default="general")
    # 经 mapped_column 取得 status，供 rate_models 后续步骤使用
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")


# 定义 CollectionAlias，集中描述该类型的数据与行为
class CollectionAlias(TimestampMixin, VersionMixin, Base):
    # 保存 __tablename__ 的阶段状态，供 rate_models 后续判断与输出复用
    __tablename__ = "collection_aliases"
    # 为 rate_models 固定 __table_args__ 的成员与顺序，后续处理以此集合为边界
    __table_args__ = (
        UniqueConstraint("enterprise_id", "active_alias", name="uq_collection_alias_owner_name"),
        ForeignKeyConstraint(
            ["enterprise_id", "collection_id"],
            ["model_collections.enterprise_id", "model_collections.id"],
            name="fk_collection_alias_owner",
        ),
        CheckConstraint("status IN ('active','disabled')", name="collection_alias_status"),
        {"info": {"domain": "accounting", "enterprise_owned": True}},
    )
    # 经 mapped_column 取得 id，供 rate_models 后续步骤使用
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 经 mapped_column 取得 enterprise_id，供 rate_models 后续步骤使用
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 经 mapped_column 取得 collection_id，供 rate_models 后续步骤使用
    collection_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 经 mapped_column 取得 alias，供 rate_models 后续步骤使用
    alias: Mapped[str] = mapped_column(String(255), nullable=False)
    # 经 mapped_column 取得 normalized_alias，供 rate_models 后续步骤使用
    normalized_alias: Mapped[str] = mapped_column(String(255).with_variant(String(255, collation="utf8mb4_bin"), "mysql"), nullable=False)
    # 经 mapped_column 取得 status，供 rate_models 后续步骤使用
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    # 经 mapped_column 取得 active_alias，供 rate_models 后续步骤使用
    active_alias: Mapped[str | None] = mapped_column(
        String(255).with_variant(String(255, collation="utf8mb4_bin"), "mysql"),
        Computed("CASE WHEN status = 'active' THEN normalized_alias ELSE NULL END", persisted=True),
        nullable=True,
    )
    # 经 mapped_column 取得 normalization_version，供 rate_models 后续步骤使用
    normalization_version: Mapped[str] = mapped_column(String(32), nullable=False)


# 定义 ModelCollectionSource，集中描述该类型的数据与行为
class ModelCollectionSource(TimestampMixin, VersionMixin, Base):
    # 保存 __tablename__ 的阶段状态，供 rate_models 后续判断与输出复用
    __tablename__ = "model_collection_sources"
    # 为 rate_models 固定 __table_args__ 的成员与顺序，后续处理以此集合为边界
    __table_args__ = (
        UniqueConstraint("collection_id", "account_model_binding_id", name="uq_collection_source_binding"),
        ForeignKeyConstraint(
            ["enterprise_id", "collection_id"],
            ["model_collections.enterprise_id", "model_collections.id"],
            name="fk_collection_source_owner",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "account_model_binding_id"],
            ["provider_account_models.enterprise_id", "provider_account_models.id"],
            name="fk_collection_source_binding_owner",
        ),
        CheckConstraint("status IN ('active','disabled')", name="collection_source_status"),
        {"info": {"domain": "accounting", "enterprise_owned": True}},
    )
    # 经 mapped_column 取得 id，供 rate_models 后续步骤使用
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 经 mapped_column 取得 enterprise_id，供 rate_models 后续步骤使用
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 经 mapped_column 取得 collection_id，供 rate_models 后续步骤使用
    collection_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 经 mapped_column 取得 account_model_binding_id，供 rate_models 后续步骤使用
    account_model_binding_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 经 mapped_column 取得 endpoint_identity，供 rate_models 后续步骤使用
    endpoint_identity: Mapped[str] = mapped_column(String(64), nullable=False)
    # 经 mapped_column 取得 status，供 rate_models 后续步骤使用
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")


class QuotaEqRateCatalog(TimestampMixin, VersionMixin, Base):
    """Immutable published version of an enterprise QUOTA-EQ catalog."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "quota_eq_rate_catalogs"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # 目录是企业拥有的版本化聚合，版本号按企业和目录编码递增。
        CheckConstraint("quota_eq_currency IN ('CNY','USD')", name="quota_eq_catalog_currency"),
        UniqueConstraint(
            "enterprise_id",
            "id",
            name="uq_quota_eq_rate_catalogs_enterprise_id",
        ),
        UniqueConstraint(
            "enterprise_id",
            "catalog_code",
            "version_no",
            name="uq_quota_eq_rate_catalogs_version",
        ),
        CheckConstraint("version_no > 0", name="quota_eq_rate_catalogs_version"),
        CheckConstraint(
            "source_type IN ('official','internal_standard','mixed')",
            name="quota_eq_rate_catalogs_source_type",
        ),
        CheckConstraint(
            "status IN ('draft','published','retired')",
            name="quota_eq_rate_catalogs_status",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_to > effective_from",
            name="quota_eq_rate_catalogs_effective_interval",
        ),
        CheckConstraint(
            # 发布后必须冻结来源、时间区间和校验和，退休只影响未来解析。
            "(status = 'draft' AND published_at IS NULL AND published_by_user_id IS NULL) "
            "OR (status IN ('published','retired') AND published_at IS NOT NULL "
            "AND published_by_user_id IS NOT NULL AND checksum IS NOT NULL)",
            name="quota_eq_rate_catalogs_publication",
        ),
        Index(
            "ix_quota_eq_rate_catalogs_resolution",
            "enterprise_id",
            "status",
            "effective_from",
            "effective_to",
        ),
        {"info": {"domain": "accounting", "enterprise_owned": True, "immutable_after_publish": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("enterprises.id"),
        nullable=False,
    )
    # Reject publishing an outdated draft after another catalog revision has won.
    base_catalog_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 同企业目录使用稳定代码，版本号负责区分每次完整发布。
    catalog_code: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 quota_eq_currency，供后续业务分支继续处理。
    quota_eq_currency: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        default="CNY",
        server_default="CNY",
        comment="部署计价币种；发布后冻结，1 QUOTA-EQ 等于该币种 1 单位",
    )
    # 调用 mapped_column 获取 version_no，供后续业务分支继续处理。
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 name，供后续业务分支继续处理。
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 source_type，供后续业务分支继续处理。
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    # 调用 mapped_column 获取 effective_from，供后续业务分支继续处理。
    effective_from: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 effective_to，供后续业务分支继续处理。
    effective_to: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 checksum，供后续业务分支继续处理。
    checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 published_by_user_id，供后续业务分支继续处理。
    published_by_user_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
    )
    # 调用 mapped_column 获取 published_at，供后续业务分支继续处理。
    published_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# 业务意图：One billable dimension rate in a published QUOTA-EQ catalog.
class QuotaEqModelRate(VersionMixin, Base):
    """An original-currency price; QUOTA-EQ conversion is frozen at request admission."""

    # Enterprise ownership and profile identity are enforced in SQL as well as the importer.
    __tablename__ = "quota_eq_model_rates"
    # 为 rate_models 固定 __table_args__ 的成员与顺序，后续处理以此集合为边界
    __table_args__ = (
        UniqueConstraint(
            "enterprise_id",
            "catalog_id",
            "collection_id",
            "service_tier",
            "usage_dimension",
            name="uq_quota_eq_model_rates_dimension",
        ),
        # 复合外键禁止将价格行挂到其他企业的目录下。
        ForeignKeyConstraint(
            ["enterprise_id", "catalog_id"],
            ["quota_eq_rate_catalogs.enterprise_id", "quota_eq_rate_catalogs.id"],
            name="fk_quota_eq_model_rates_catalog",
        ),
        # SQL 保证画像属于模型；应用校验档位，允许 Priority 复用普通画像。
        ForeignKeyConstraint(
            ["enterprise_id", "collection_id"],
            ["model_collections.enterprise_id", "model_collections.id"],
            name="fk_rates_collection_owner",
        ),
        # 免费价格必须显式为零；分母非零且只允许当前支持的原币种。
        CheckConstraint("unit_size > 0 AND price_amount >= 0", name="quota_eq_model_rates_price"),
        CheckConstraint("currency IN ('CNY','USD')", name="quota_eq_model_rates_currency"),
        # 数量单位随维度固定，不能把 Token 原价误用于图片或音频秒数。
        CheckConstraint(
            "(usage_dimension IN ('input_tokens','output_tokens','cache_read_tokens',"
            "'cache_creation_tokens','reasoning_tokens') AND quantity_unit = 'token') OR "
            "(usage_dimension = 'image' AND quantity_unit = 'image') OR "
            "(usage_dimension = 'audio_second' AND quantity_unit = 'second')",
            name="quota_eq_model_rates_unit_mapping",
        ),
        # 索引对应准入按企业/目录/模型/档位绑定原价的查询路径。
        Index("ix_quota_eq_model_rates_resolution", "enterprise_id", "catalog_id", "collection_id", "service_tier"),
        {"info": {"domain": "accounting", "immutable": True}},
    )
    # Original prices are entered once per model/dimension, with no supplier or account keys.
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 经 mapped_column 取得 enterprise_id，供 rate_models 后续步骤使用
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 经 mapped_column 取得 catalog_id，供 rate_models 后续步骤使用
    catalog_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 公共模型与画像决定可计价维度，供应商和账号不拥有这些基础价格。
    collection_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("model_collections.id"), nullable=False)
    # 经 mapped_column 取得 service_tier，供 rate_models 后续步骤使用
    service_tier: Mapped[str] = mapped_column(String(32), nullable=False)
    # 经 mapped_column 取得 usage_dimension，供 rate_models 后续步骤使用
    usage_dimension: Mapped[str] = mapped_column(String(32), nullable=False)
    # 分母和金额均保持 DECIMAL 精度；currency 是原价币种而非预先换算的内部币。
    quantity_unit: Mapped[str] = mapped_column(String(16), nullable=False)
    # 经 mapped_column 取得 unit_size，供 rate_models 后续步骤使用
    unit_size: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 经 mapped_column 取得 price_amount，供 rate_models 后续步骤使用
    price_amount: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 经 mapped_column 取得 currency，供 rate_models 后续步骤使用
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    # 原价行记录创建时点；实际生效窗口由不可变目录版本承担。
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)


# 元数据与原价模型保留统一注册出口，不再注册旧目录峰谷子表。


class CollectionOperation(TimestampMixin, Base):
    """Durable save receipt; same enterprise token cannot mutate a different command."""

    # 保存 __tablename__ 的阶段状态，供 rate_models 后续判断与输出复用
    __tablename__ = "collection_operations"
    # 为 rate_models 固定 __table_args__ 的成员与顺序，后续处理以此集合为边界
    __table_args__ = (
        UniqueConstraint("enterprise_id", "idempotency_key", name="uq_collection_operation_key"),
        ForeignKeyConstraint(
            ["enterprise_id", "collection_id"],
            ["model_collections.enterprise_id", "model_collections.id"],
            name="fk_collection_operation_owner",
        ),
        {"info": {"domain": "accounting", "enterprise_owned": True}},
    )
    # 经 mapped_column 取得 id，供 rate_models 后续步骤使用
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 经 mapped_column 取得 enterprise_id，供 rate_models 后续步骤使用
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 经 mapped_column 取得 actor_id，供 rate_models 后续步骤使用
    actor_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 经 mapped_column 取得 collection_id，供 rate_models 后续步骤使用
    collection_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 经 mapped_column 取得 idempotency_key，供 rate_models 后续步骤使用
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 经 mapped_column 取得 request_digest，供 rate_models 后续步骤使用
    request_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    # 经 mapped_column 取得 result，供 rate_models 后续步骤使用
    result: Mapped[dict] = mapped_column(JSON, nullable=False)
