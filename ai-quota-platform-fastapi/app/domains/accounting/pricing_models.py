"""Immutable provider-native governance pricing rule models."""

# 模块说明：实现 pricing_models 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 规则头同时服务按量与订阅，时间和金额均使用现有数据库精度契约。
from datetime import datetime

# 装配 Decimal 依赖，使 pricing_models 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any 依赖，使 pricing_models 使用标准接口完成其职责
from typing import Any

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


# 业务意图：Immutable whole-rule version selected after an upstream account is known.
class QuotaEqPricingRuleVersion(TimestampMixin, VersionMixin, Base):
    """Immutable whole-rule version selected after an upstream account is known."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "quota_eq_pricing_rule_versions"
    # 表级约束把 scope、发布状态、模式字段形状和有效区间固定在数据库层。
    __table_args__ = (
        UniqueConstraint("enterprise_id", "id", name="uq_quota_eq_pricing_rules_enterprise_id"),
        UniqueConstraint(
            "enterprise_id",
            "provider_id",
            "scope_type",
            "provider_account_key",
            "version_no",
            name="uq_quota_eq_pricing_rules_scope_version",
        ),
        ForeignKeyConstraint(
            ["provider_account_id", "enterprise_id"],
            ["provider_accounts.id", "provider_accounts.enterprise_id"],
            name="fk_quota_eq_pricing_rules_account_owner",
        ),
        # Keep ordinary subscription charging within the shared pricing path.
        CheckConstraint("scope_type IN ('provider_default','account_contract')", name="quota_eq_pricing_rules_scope_type"),
        # Keep ordinary subscription charging within the shared pricing path.
        CheckConstraint("(scope_type = 'provider_default' AND provider_account_id IS NULL) OR (scope_type = 'account_contract' AND provider_account_id IS NOT NULL)", name="quota_eq_pricing_rules_scope_shape"),
        CheckConstraint("version_no > 0", name="quota_eq_pricing_rules_version"),
        # Keep ordinary subscription charging within the shared pricing path.
        CheckConstraint("pricing_mode IN ('payg','exempt')", name="quota_eq_pricing_rules_mode"),
        # Keep ordinary subscription charging within the shared pricing path.
        CheckConstraint("native_unit_kind IN ('currency','none')", name="quota_eq_pricing_rules_native_unit_kind"),
        CheckConstraint(
            "status IN ('draft','published','retired')",
            name="quota_eq_pricing_rules_status",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_to > effective_from",
            name="quota_eq_pricing_rules_interval",
        ),
        CheckConstraint("native_to_quota_eq_rate >= 0", name="quota_eq_pricing_rules_native_rate"),
        CheckConstraint(
            "upstream_billing_multiplier IS NULL OR upstream_billing_multiplier > 0",
            name="quota_eq_pricing_rules_billing_multiplier",
        ),
        CheckConstraint(
            "minimum_native_charge >= 0",
            name="quota_eq_pricing_rules_minimum_charge",
        ),
        CheckConstraint(
            "native_scale BETWEEN 0 AND 18 AND quota_eq_scale BETWEEN 0 AND 18",
            name="quota_eq_pricing_rules_scale",
        ),
        CheckConstraint(
            "rounding_mode IN ('ROUND_DOWN','ROUND_HALF_EVEN','ROUND_HALF_UP','ROUND_UP')",
            name="quota_eq_pricing_rules_rounding_mode",
        ),
        CheckConstraint(
            "rounding_scope IN ('component','native_total','quota_eq_total')",
            name="quota_eq_pricing_rules_rounding_scope",
        ),
        CheckConstraint("absolute_tolerance >= 0", name="quota_eq_pricing_rules_tolerance"),
        CheckConstraint(
            "(status = 'draft' AND published_at IS NULL AND published_by_user_id IS NULL AND checksum IS NULL) OR "
            "(status IN ('published','retired') AND published_at IS NOT NULL "
            "AND published_by_user_id IS NOT NULL AND checksum IS NOT NULL)",
            name="quota_eq_pricing_rules_publication",
        ),
        # Keep ordinary subscription charging within the shared pricing path.
        CheckConstraint(
            "(pricing_mode = 'payg' AND native_unit_kind = 'currency' AND upstream_billing_multiplier IS NOT NULL AND minimum_native_charge = 0) OR "
            "(pricing_mode = 'exempt' AND native_unit_kind = 'none' AND native_to_quota_eq_rate = 0 AND upstream_billing_multiplier IS NULL "
            "AND minimum_native_charge = 0 AND scope_type = 'account_contract' AND provider_account_id IS NOT NULL)",
            name="quota_eq_pricing_rules_mode_shape"),
        Index(
            "ix_quota_eq_pricing_rules_resolution",
            "enterprise_id",
            "provider_id",
            "status",
            "effective_from",
            "effective_to",
        ),
        {"info": {"domain": "accounting", "immutable_after_publish": True, "whole_rule": True}},
    )

    # identity/scope 字段决定 resolver 的企业、provider 和规则优先级边界。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 provider_id，供后续业务分支继续处理。
    provider_id: Mapped[int] = mapped_column(Integer, ForeignKey("providers.id"), nullable=False)
    # 调用 mapped_column 获取 provider_account_id，供后续业务分支继续处理。
    provider_account_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 provider_account_key，供后续业务分支继续处理。
    provider_account_key: Mapped[int] = mapped_column(
        Integer,
        Computed("COALESCE(provider_account_id, 0)", persisted=True),
        nullable=False,
    )
    # 调用 mapped_column 获取 scope_type，供后续业务分支继续处理。
    scope_type: Mapped[str] = mapped_column(String(24), nullable=False)
    # 调用 mapped_column 获取 version_no，供后续业务分支继续处理。
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 pricing_mode，供后续业务分支继续处理。
    pricing_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 native_unit_kind，供后续业务分支继续处理。
    native_unit_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 native_unit_code，供后续业务分支继续处理。
    native_unit_code: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 native_to_quota_eq_rate，供后续业务分支继续处理。
    native_to_quota_eq_rate: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 upstream_billing_multiplier，供后续业务分支继续处理。
    upstream_billing_multiplier: Mapped[Decimal | None] = mapped_column(AmountType, nullable=True)
    # Supplier calendars belong to this immutable version; account overrides never own a calendar.
    tier_pricing: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # 经 mapped_column 取得 payg_schedule，供 pricing_models 后续步骤使用
    payg_schedule: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # 保留共享规则头的金额字段，PAYG 由模式约束强制为零，不参与原价公式。
    minimum_native_charge: Mapped[Decimal] = mapped_column(
        AmountType,
        nullable=False,
        default=Decimal("0"),
        server_default="0",
    )
    # scale/rounding/formula 与 effective interval 一起冻结计算语义。
    native_scale: Mapped[int] = mapped_column(Integer, nullable=False, default=12, server_default="12")
    # 调用 mapped_column 获取 quota_eq_scale，供后续业务分支继续处理。
    quota_eq_scale: Mapped[int] = mapped_column(Integer, nullable=False, default=12, server_default="12")
    # 调用 mapped_column 获取 rounding_mode，供后续业务分支继续处理。
    rounding_mode: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="ROUND_HALF_UP",
        server_default="ROUND_HALF_UP",
    )
    # 调用 mapped_column 获取 rounding_scope，供后续业务分支继续处理。
    rounding_scope: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="quota_eq_total",
        server_default="quota_eq_total",
    )
    # 调用 mapped_column 获取 absolute_tolerance，供后续业务分支继续处理。
    absolute_tolerance: Mapped[Decimal] = mapped_column(
        AmountType,
        nullable=False,
        default=Decimal("0.000000000001"),
        server_default="0.000000000001",
    )
    # 调用 mapped_column 获取 formula_version，供后续业务分支继续处理。
    formula_version: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 effective_from，供后续业务分支继续处理。
    effective_from: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 effective_to，供后续业务分支继续处理。
    effective_to: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # draft 可编辑；published/retired 通过 checksum 和 published 字段保持不可变。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    # 调用 mapped_column 获取 checksum，供后续业务分支继续处理。
    checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 created_by_user_id，供后续业务分支继续处理。
    created_by_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 调用 mapped_column 获取 published_by_user_id，供后续业务分支继续处理。
    published_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    # 调用 mapped_column 获取 published_at，供后续业务分支继续处理。
    published_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# 只导出规则头；供应商单价与标量峰谷模型已从当前计费模型中移除。
__all__ = ["QuotaEqPricingRuleVersion"]
