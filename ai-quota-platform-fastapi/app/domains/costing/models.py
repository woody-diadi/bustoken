"""ORM models for procurement cost, FX, subscriptions, and reconciliation."""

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
    String,
    UniqueConstraint,
)

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import AmountType, TimestampMixin, UtcDateTime, VersionMixin


# 业务意图：Versioned procurement contract for one enterprise provider account.
class ProviderAccountCostVersion(TimestampMixin, VersionMixin, Base):
    """Versioned procurement contract for one enterprise provider account."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "provider_account_cost_versions"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("enterprise_id", "id", name="uq_provider_cost_versions_enterprise_id"),
        UniqueConstraint("provider_account_id", "version_no", name="uq_provider_cost_versions_account_version"),
        ForeignKeyConstraint(
            ["provider_account_id", "enterprise_id"],
            ["provider_accounts.id", "provider_accounts.enterprise_id"],
            name="fk_provider_cost_versions_account_owner",
        ),
        ForeignKeyConstraint(
            ["subscription_product_version_id"],
            ["provider_subscription_product_versions.id"],
            name="fk_provider_cost_versions_subscription_product_version",
        ),
        CheckConstraint(
            "cost_mode IN ('payg','subscription','zero_cost')",
            name="provider_cost_versions_mode",
        ),
        CheckConstraint(
            "pricing_strategy IS NULL OR pricing_strategy IN ('dimension_rates','statement_only')",
            name="provider_cost_versions_strategy",
        ),
        CheckConstraint("status IN ('draft','active','retired')", name="provider_cost_versions_status"),
        CheckConstraint("version_no > 0", name="provider_cost_versions_version_no"),
        CheckConstraint(
            "effective_to IS NULL OR effective_to > effective_from",
            name="provider_cost_versions_interval",
        ),
        CheckConstraint(
            "minimum_charge IS NULL OR minimum_charge >= 0",
            name="provider_cost_versions_minimum_charge",
        ),
        CheckConstraint(
            "(cost_mode = 'payg' AND subscription_product_version_id IS NULL "
            "AND pricing_strategy IS NOT NULL "
            "AND settlement_currency IS NOT NULL AND subscription_fee_amount IS NULL "
            "AND billing_interval IS NULL AND billing_cycle_anchor_at IS NULL) OR "
            "(cost_mode = 'subscription' AND subscription_product_version_id IS NOT NULL "
            "AND pricing_strategy IS NULL "
            "AND settlement_currency IS NOT NULL AND subscription_fee_amount IS NOT NULL "
            "AND billing_interval IS NOT NULL AND billing_interval_count IS NOT NULL "
            "AND billing_cycle_anchor_at IS NOT NULL AND billing_timezone IS NOT NULL "
            "AND recognition_method IS NOT NULL) OR "
            "(cost_mode = 'zero_cost' AND subscription_product_version_id IS NULL "
            "AND pricing_strategy IS NULL "
            "AND settlement_currency IS NULL AND minimum_charge IS NULL "
            "AND subscription_fee_amount IS NULL)",
            name="provider_cost_versions_mode_shape",
        ),
        CheckConstraint(
            "billing_interval IS NULL OR billing_interval IN "
            "('daily','weekly','monthly','quarterly','yearly','custom')",
            name="provider_cost_versions_billing_interval",
        ),
        CheckConstraint(
            "billing_interval_count IS NULL OR billing_interval_count > 0",
            name="provider_cost_versions_interval_count",
        ),
        CheckConstraint(
            "recognition_method IS NULL OR recognition_method IN "
            "('billing_cycle','calendar_month_straight_line','custom_cost_period')",
            name="provider_cost_versions_recognition_method",
        ),
        CheckConstraint(
            "recognition_proration_basis IS NULL OR recognition_proration_basis IN "
            "('equal_calendar_months','actual_service_days','custom')",
            name="provider_cost_versions_proration",
        ),
        CheckConstraint(
            "periodic_cost_breakdown IS NULL OR cost_mode = 'subscription'",
            name="provider_cost_versions_periodic_breakdown",
        ),
        Index(
            "ix_provider_cost_versions_resolution",
            "enterprise_id",
            "provider_account_id",
            "status",
            "effective_from",
            "effective_to",
        ),
        {"info": {"domain": "costing", "immutable_after_activation": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 provider_account_id，供后续业务分支继续处理。
    provider_account_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 subscription_product_version_id，供后续业务分支继续处理。
    subscription_product_version_id: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
    )
    # 调用 mapped_column 获取 version_no，供后续业务分支继续处理。
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 cost_mode，供后续业务分支继续处理。
    cost_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 pricing_strategy，供后续业务分支继续处理。
    pricing_strategy: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # 调用 mapped_column 获取 settlement_currency，供后续业务分支继续处理。
    settlement_currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    # 调用 mapped_column 获取 effective_from，供后续业务分支继续处理。
    effective_from: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 effective_to，供后续业务分支继续处理。
    effective_to: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    # 调用 mapped_column 获取 formula_version，供后续业务分支继续处理。
    formula_version: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 minimum_charge，供后续业务分支继续处理。
    minimum_charge: Mapped[Decimal | None] = mapped_column(AmountType, nullable=True)
    # 调用 mapped_column 获取 subscription_fee_amount，供后续业务分支继续处理。
    subscription_fee_amount: Mapped[Decimal | None] = mapped_column(AmountType, nullable=True)
    # 调用 mapped_column 获取 billing_interval，供后续业务分支继续处理。
    billing_interval: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # 调用 mapped_column 获取 billing_interval_count，供后续业务分支继续处理。
    billing_interval_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 billing_cycle_anchor_at，供后续业务分支继续处理。
    billing_cycle_anchor_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 billing_timezone，供后续业务分支继续处理。
    billing_timezone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 custom_billing_rrule，供后续业务分支继续处理。
    custom_billing_rrule: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    # 调用 mapped_column 获取 recognition_method，供后续业务分支继续处理。
    recognition_method: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # 调用 mapped_column 获取 recognition_proration_basis，供后续业务分支继续处理。
    recognition_proration_basis: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # PAYG/零成本的明细须写 SQL NULL，JSON null 无法通过成本模式约束。
    periodic_cost_breakdown: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    # 调用 mapped_column 获取 created_by_user_id，供后续业务分支继续处理。
    created_by_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 调用 mapped_column 获取 approved_by_user_id，供后续业务分支继续处理。
    approved_by_user_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
    )


# 业务意图：Recoverable reconciliation run with frozen input and matcher version.
class ReconciliationBatch(TimestampMixin, VersionMixin, Base):
    """Recoverable reconciliation run with frozen input and matcher version."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "reconciliation_batches"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("enterprise_id", "batch_key", name="uq_reconciliation_batches_key"),
        UniqueConstraint("enterprise_id", "id", name="uq_reconciliation_batches_enterprise_id"),
        UniqueConstraint(
            "enterprise_id",
            "account_id",
            "source",
            "input_watermark",
            "matcher_rule_version",
            name="uq_reconciliation_batches_replay",
        ),
        ForeignKeyConstraint(
            ["account_id", "enterprise_id"],
            ["provider_accounts.id", "provider_accounts.enterprise_id"],
            name="fk_reconciliation_batches_account_owner",
        ),
        CheckConstraint(
            "status IN ('pending','running','completed','failed','cancelled')",
            name="reconciliation_batches_status",
        ),
        CheckConstraint("period_end > period_start", name="reconciliation_batches_period"),
        CheckConstraint(
            "input_record_count >= 0 AND matched_record_count >= 0 AND adjustment_record_count >= 0",
            name="reconciliation_batches_counts",
        ),
        CheckConstraint(
            "(status IN ('pending','running') AND completed_at IS NULL) OR "
            "(status IN ('completed','failed','cancelled') AND completed_at IS NOT NULL)",
            name="reconciliation_batches_terminal_time",
        ),
        CheckConstraint(
            "completed_at IS NULL OR completed_at >= started_at",
            name="reconciliation_batches_completion_order",
        ),
        Index(
            "ix_reconciliation_batches_account_period",
            "enterprise_id",
            "account_id",
            "period_start",
            "period_end",
        ),
        Index("ix_reconciliation_batches_status_started", "enterprise_id", "status", "started_at"),
        {"info": {"domain": "costing", "recoverable_batch": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 batch_key，供后续业务分支继续处理。
    batch_key: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 provider_id，供后续业务分支继续处理。
    provider_id: Mapped[int] = mapped_column(Integer, ForeignKey("providers.id"), nullable=False)
    # 调用 mapped_column 获取 account_id，供后续业务分支继续处理。
    account_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 source，供后续业务分支继续处理。
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 source_reference，供后续业务分支继续处理。
    source_reference: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # 调用 mapped_column 获取 input_watermark，供后续业务分支继续处理。
    input_watermark: Mapped[str] = mapped_column(String(255), nullable=False)
    # 调用 mapped_column 获取 output_watermark，供后续业务分支继续处理。
    output_watermark: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # 调用 mapped_column 获取 matcher_rule_version，供后续业务分支继续处理。
    matcher_rule_version: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 period_start，供后续业务分支继续处理。
    period_start: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 period_end，供后续业务分支继续处理。
    period_end: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    # 调用 mapped_column 获取 input_record_count，供后续业务分支继续处理。
    input_record_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 matched_record_count，供后续业务分支继续处理。
    matched_record_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 adjustment_record_count，供后续业务分支继续处理。
    adjustment_record_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 started_at，供后续业务分支继续处理。
    started_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 completed_at，供后续业务分支继续处理。
    completed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 last_error_code，供后续业务分支继续处理。
    last_error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)


# 业务意图：Immutable upstream statement, charge, refund, balance, or usage evidence.
class ProviderStatementItem(TimestampMixin, VersionMixin, Base):
    """Immutable upstream statement, charge, refund, balance, or usage evidence."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "provider_statement_items"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("enterprise_id", "id", name="uq_provider_statement_items_enterprise_id"),
        UniqueConstraint("enterprise_id", "account_id", "external_id", name="uq_provider_statement_items_external"),
        UniqueConstraint("enterprise_id", "account_id", "raw_hash", name="uq_provider_statement_items_raw"),
        ForeignKeyConstraint(
            ["enterprise_id", "batch_id"],
            ["reconciliation_batches.enterprise_id", "reconciliation_batches.id"],
            name="fk_provider_statement_items_batch",
        ),
        ForeignKeyConstraint(
            ["account_id", "enterprise_id"],
            ["provider_accounts.id", "provider_accounts.enterprise_id"],
            name="fk_provider_statement_items_account_owner",
        ),
        CheckConstraint("period_end > period_start", name="provider_statement_items_period"),
        CheckConstraint(
            "item_kind IN ('usage','charge','refund','adjustment','balance_observation')",
            name="provider_statement_items_kind",
        ),
        CheckConstraint(
            "evidence_quality IN ('exact','estimated','pending','unknown')",
            name="provider_statement_items_quality",
        ),
        CheckConstraint(
            "(input_tokens IS NULL OR input_tokens >= 0) "
            "AND (output_tokens IS NULL OR output_tokens >= 0) "
            "AND (cache_read_tokens IS NULL OR cache_read_tokens >= 0) "
            "AND (cache_creation_tokens IS NULL OR cache_creation_tokens >= 0) "
            "AND (reasoning_tokens IS NULL OR reasoning_tokens >= 0)",
            name="provider_statement_items_tokens",
        ),
        CheckConstraint(
            "upstream_amount IS NULL OR currency IS NOT NULL",
            name="provider_statement_items_amount_currency",
        ),
        CheckConstraint(
            "confirmed_at IS NULL OR confirmed_at >= observed_at",
            name="provider_statement_items_confirmation_order",
        ),
        Index(
            "ix_provider_statement_items_account_period",
            "enterprise_id",
            "account_id",
            "period_start",
            "period_end",
        ),
        Index(
            "ix_provider_statement_items_provider_observed",
            "enterprise_id",
            "provider_id",
            "observed_at",
        ),
        {"info": {"domain": "costing", "immutable": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 batch_id，供后续业务分支继续处理。
    batch_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 provider_id，供后续业务分支继续处理。
    provider_id: Mapped[int] = mapped_column(Integer, ForeignKey("providers.id"), nullable=False)
    # 调用 mapped_column 获取 account_id，供后续业务分支继续处理。
    account_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 external_id，供后续业务分支继续处理。
    external_id: Mapped[str] = mapped_column(String(255), nullable=False)
    # 调用 mapped_column 获取 item_kind，供后续业务分支继续处理。
    item_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 period_start，供后续业务分支继续处理。
    period_start: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 period_end，供后续业务分支继续处理。
    period_end: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 upstream_usage，供后续业务分支继续处理。
    upstream_usage: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 input_tokens，供后续业务分支继续处理。
    input_tokens: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 output_tokens，供后续业务分支继续处理。
    output_tokens: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 cache_read_tokens，供后续业务分支继续处理。
    cache_read_tokens: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 cache_creation_tokens，供后续业务分支继续处理。
    cache_creation_tokens: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 reasoning_tokens，供后续业务分支继续处理。
    reasoning_tokens: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 upstream_amount，供后续业务分支继续处理。
    upstream_amount: Mapped[Decimal | None] = mapped_column(AmountType, nullable=True)
    # 调用 mapped_column 获取 currency，供后续业务分支继续处理。
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    # 调用 mapped_column 获取 source，供后续业务分支继续处理。
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 source_reference，供后续业务分支继续处理。
    source_reference: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # 调用 mapped_column 获取 raw_hash，供后续业务分支继续处理。
    raw_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 payload_redacted，供后续业务分支继续处理。
    payload_redacted: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 evidence_quality，供后续业务分支继续处理。
    evidence_quality: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 observed_at，供后续业务分支继续处理。
    observed_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 confirmed_at，供后续业务分支继续处理。
    confirmed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 ingested_at，供后续业务分支继续处理。
    ingested_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)


# 业务意图：Immutable statement-to-usage or account-level cost reconciliation fact.
class ReconciliationMatch(TimestampMixin, VersionMixin, Base):
    """Immutable statement-to-usage or account-level cost reconciliation fact."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "reconciliation_matches"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("enterprise_id", "id", name="uq_reconciliation_matches_enterprise_id"),
        UniqueConstraint("enterprise_id", "match_key", name="uq_reconciliation_matches_key"),
        ForeignKeyConstraint(
            ["enterprise_id", "batch_id"],
            ["reconciliation_batches.enterprise_id", "reconciliation_batches.id"],
            name="fk_reconciliation_matches_batch",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "statement_item_id"],
            ["provider_statement_items.enterprise_id", "provider_statement_items.id"],
            name="fk_reconciliation_matches_statement",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "usage_record_id"],
            ["usage_records.enterprise_id", "usage_records.id"],
            name="fk_reconciliation_matches_usage",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "usage_cost_entry_id"],
            ["usage_cost_entries.enterprise_id", "usage_cost_entries.id"],
            name="fk_reconciliation_matches_cost_entry",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "supersedes_match_id"],
            ["reconciliation_matches.enterprise_id", "reconciliation_matches.id"],
            name="fk_reconciliation_matches_supersedes",
        ),
        CheckConstraint(
            "match_quality IN ('exact','estimated','pending','unknown')",
            name="reconciliation_matches_quality",
        ),
        CheckConstraint(
            "status IN ('proposed','confirmed','rejected','superseded')",
            name="reconciliation_matches_status",
        ),
        CheckConstraint(
            "difference_type IN ('payg_statement','subscription_fixed_fee','fx','unallocated','other')",
            name="reconciliation_matches_difference_type",
        ),
        CheckConstraint(
            "allocation_scope IN ('request','account','period')",
            name="reconciliation_matches_allocation_scope",
        ),
        CheckConstraint(
            "(allocation_scope = 'request' AND usage_record_id IS NOT NULL) OR "
            "(allocation_scope IN ('account','period') AND usage_record_id IS NULL)",
            name="reconciliation_matches_usage_scope",
        ),
        CheckConstraint(
            "matched_tokens IS NULL OR matched_tokens >= 0",
            name="reconciliation_matches_tokens",
        ),
        CheckConstraint(
            "(matched_amount IS NULL AND discrepancy IS NULL) OR currency IS NOT NULL",
            name="reconciliation_matches_amount_currency",
        ),
        CheckConstraint(
            "usage_cost_entry_id IS NULL OR status = 'confirmed'",
            name="reconciliation_matches_cost_entry_confirmed",
        ),
        Index(
            "ix_reconciliation_matches_statement_status",
            "statement_item_id",
            "status",
            "matched_at",
        ),
        Index("ix_reconciliation_matches_usage", "usage_record_id", "matched_at"),
        Index(
            "ix_reconciliation_matches_enterprise_quality",
            "enterprise_id",
            "match_quality",
            "matched_at",
        ),
        {"info": {"domain": "costing", "immutable": True, "corrections": "superseding_match"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 batch_id，供后续业务分支继续处理。
    batch_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 match_key，供后续业务分支继续处理。
    match_key: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 statement_item_id，供后续业务分支继续处理。
    statement_item_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 usage_record_id，供后续业务分支继续处理。
    usage_record_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 usage_cost_entry_id，供后续业务分支继续处理。
    usage_cost_entry_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 supersedes_match_id，供后续业务分支继续处理。
    supersedes_match_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 matcher_rule_version，供后续业务分支继续处理。
    matcher_rule_version: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 match_quality，供后续业务分支继续处理。
    match_quality: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 allocation_scope，供后续业务分支继续处理。
    allocation_scope: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 matched_tokens，供后续业务分支继续处理。
    matched_tokens: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 matched_amount，供后续业务分支继续处理。
    matched_amount: Mapped[Decimal | None] = mapped_column(AmountType, nullable=True)
    # 调用 mapped_column 获取 discrepancy，供后续业务分支继续处理。
    discrepancy: Mapped[Decimal | None] = mapped_column(AmountType, nullable=True)
    # 调用 mapped_column 获取 currency，供后续业务分支继续处理。
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    # 调用 mapped_column 获取 difference_type，供后续业务分支继续处理。
    difference_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 note，供后续业务分支继续处理。
    note: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # 调用 mapped_column 获取 evidence_snapshot，供后续业务分支继续处理。
    evidence_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 matched_at，供后续业务分支继续处理。
    matched_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "EnterpriseFxRateVersion",
    "FinancialBudgetPeriod",
    "ProviderAccountCostRateLine",
    "ProviderAccountCostVersion",
    "ProviderStatementItem",
    "ReconciliationBatch",
    "ReconciliationMatch",
    "RequestCostProjection",
    "SubscriptionBillingCycle",
    "SubscriptionCostPeriod",
    "UsageCostEntry",
    "UsageCostProjection",
]


# 业务意图：Real payment or contract cycle for one fixed-subscription account.
class SubscriptionBillingCycle(TimestampMixin, VersionMixin, Base):
    """Real payment or contract cycle for one fixed-subscription account."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "subscription_billing_cycles"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("enterprise_id", "id", name="uq_subscription_cycles_enterprise_id"),
        UniqueConstraint(
            "cost_version_id",
            "period_start",
            "period_end",
            name="uq_subscription_cycles_cost_version_period",
        ),
        ForeignKeyConstraint(
            ["provider_account_id", "enterprise_id"],
            ["provider_accounts.id", "provider_accounts.enterprise_id"],
            name="fk_subscription_cycles_account_owner",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "cost_version_id"],
            ["provider_account_cost_versions.enterprise_id", "provider_account_cost_versions.id"],
            name="fk_subscription_cycles_cost_version",
        ),
        ForeignKeyConstraint(
            ["subscription_product_version_id"],
            ["provider_subscription_product_versions.id"],
            name="fk_subscription_cycles_product_version",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "fx_rate_version_id"],
            ["enterprise_fx_rate_versions.enterprise_id", "enterprise_fx_rate_versions.id"],
            name="fk_subscription_cycles_fx",
        ),
        CheckConstraint("cycle_no > 0", name="subscription_cycles_number"),
        CheckConstraint("period_end > period_start", name="subscription_cycles_interval"),
        CheckConstraint(
            "original_fee_amount >= 0 AND fx_rate_to_base > 0 AND base_fee_amount >= 0 "
            "AND total_usage_quota_eq >= 0 AND allocated_base_cost >= 0 AND idle_base_cost >= 0",
            name="subscription_cycles_amounts",
        ),
        CheckConstraint(
            "allocated_base_cost + idle_base_cost = base_fee_amount",
            name="subscription_cycles_allocation_equation",
        ),
        CheckConstraint(
            "status IN ('open','ready','closing','closed','failed')",
            name="subscription_cycles_status",
        ),
        CheckConstraint("late_arrival_grace_until >= period_end", name="subscription_cycles_grace"),
        CheckConstraint("unresolved_attempt_count_at_close >= 0", name="subscription_cycles_unresolved"),
        Index(
            "ix_subscription_cycles_close",
            "enterprise_id",
            "status",
            "period_end",
            "late_arrival_grace_until",
        ),
        {"info": {"domain": "costing", "allocation_interval": "[start,end)"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 provider_account_id，供后续业务分支继续处理。
    provider_account_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 cost_version_id，供后续业务分支继续处理。
    cost_version_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 subscription_product_version_id，供后续业务分支继续处理。
    subscription_product_version_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 cycle_no，供后续业务分支继续处理。
    cycle_no: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 period_start，供后续业务分支继续处理。
    period_start: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 period_end，供后续业务分支继续处理。
    period_end: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 original_fee_amount，供后续业务分支继续处理。
    original_fee_amount: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 original_fee_currency，供后续业务分支继续处理。
    original_fee_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    # 调用 mapped_column 获取 fx_rate_version_id，供后续业务分支继续处理。
    fx_rate_version_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 fx_rate_to_base，供后续业务分支继续处理。
    fx_rate_to_base: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 base_currency，供后续业务分支继续处理。
    base_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    # 调用 mapped_column 获取 base_fee_amount，供后续业务分支继续处理。
    base_fee_amount: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 total_usage_quota_eq，供后续业务分支继续处理。
    total_usage_quota_eq: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 allocated_base_cost，供后续业务分支继续处理。
    allocated_base_cost: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 idle_base_cost，供后续业务分支继续处理。
    idle_base_cost: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 source_statement_item_id，供后续业务分支继续处理。
    source_statement_item_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    # 调用 mapped_column 获取 late_arrival_grace_until，供后续业务分支继续处理。
    late_arrival_grace_until: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 close_usage_cutoff_id，供后续业务分支继续处理。
    close_usage_cutoff_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 close_cursor_usage_record_id，供后续业务分支继续处理。
    close_cursor_usage_record_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 unresolved_attempt_count_at_close，供后续业务分支继续处理。
    unresolved_attempt_count_at_close: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    # 调用 mapped_column 获取 allocation_formula_version，供后续业务分支继续处理。
    allocation_formula_version: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 rounding_mode，供后续业务分支继续处理。
    rounding_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 rounding_scale，供后续业务分支继续处理。
    rounding_scale: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 closed_at，供后续业务分支继续处理。
    closed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 closed_by_user_id，供后续业务分支继续处理。
    closed_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)






# 业务意图：Formal recognition period for multi-month or custom prepaid subscriptions.
class SubscriptionCostPeriod(TimestampMixin, VersionMixin, Base):
    """Formal recognition period for multi-month or custom prepaid subscriptions."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "subscription_cost_periods"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("enterprise_id", "id", name="uq_subscription_cost_periods_enterprise_id"),
        UniqueConstraint("subscription_cycle_id", "period_no", name="uq_subscription_cost_periods_number"),
        UniqueConstraint(
            "subscription_cycle_id",
            "period_start",
            "period_end",
            name="uq_subscription_cost_periods_interval",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "subscription_cycle_id"],
            ["subscription_billing_cycles.enterprise_id", "subscription_billing_cycles.id"],
            name="fk_subscription_cost_periods_cycle",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "cost_version_id"],
            ["provider_account_cost_versions.enterprise_id", "provider_account_cost_versions.id"],
            name="fk_subscription_cost_periods_cost_version",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "fx_rate_version_id"],
            ["enterprise_fx_rate_versions.enterprise_id", "enterprise_fx_rate_versions.id"],
            name="fk_subscription_cost_periods_fx",
        ),
        CheckConstraint("period_no > 0", name="subscription_cost_periods_number"),
        CheckConstraint("period_end > period_start", name="subscription_cost_periods_interval_check"),
        CheckConstraint(
            "recognition_settlement_amount >= 0 AND fx_rate_to_base > 0 "
            "AND recognition_base_amount >= 0 AND total_usage_quota_eq >= 0 "
            "AND allocated_base_cost >= 0 AND idle_base_cost >= 0",
            name="subscription_cost_periods_amounts",
        ),
        CheckConstraint(
            "unresolved_attempt_count_at_close >= 0",
            name="subscription_cost_periods_unresolved_count",
        ),
        CheckConstraint(
            "allocated_base_cost + idle_base_cost = recognition_base_amount",
            name="subscription_cost_periods_allocation_equation",
        ),
        CheckConstraint(
            "status IN ('open','ready','closing','closed','failed')",
            name="subscription_cost_periods_status",
        ),
        Index(
            "ix_subscription_cost_periods_close",
            "enterprise_id",
            "status",
            "period_end",
            "late_arrival_grace_until",
        ),
        {"info": {"domain": "costing", "formal_recognition_period": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 subscription_cycle_id，供后续业务分支继续处理。
    subscription_cycle_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 period_no，供后续业务分支继续处理。
    period_no: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 cost_version_id，供后续业务分支继续处理。
    cost_version_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 period_start，供后续业务分支继续处理。
    period_start: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 period_end，供后续业务分支继续处理。
    period_end: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 recognition_settlement_amount，供后续业务分支继续处理。
    recognition_settlement_amount: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 settlement_currency，供后续业务分支继续处理。
    settlement_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    # 调用 mapped_column 获取 fx_rate_version_id，供后续业务分支继续处理。
    fx_rate_version_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 fx_rate_to_base，供后续业务分支继续处理。
    fx_rate_to_base: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 recognition_base_amount，供后续业务分支继续处理。
    recognition_base_amount: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 recognition_calculation_snapshot，供后续业务分支继续处理。
    recognition_calculation_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 allocation_formula_version，供后续业务分支继续处理。
    allocation_formula_version: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 total_usage_quota_eq，供后续业务分支继续处理。
    total_usage_quota_eq: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 allocated_base_cost，供后续业务分支继续处理。
    allocated_base_cost: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 idle_base_cost，供后续业务分支继续处理。
    idle_base_cost: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    # 调用 mapped_column 获取 late_arrival_grace_until，供后续业务分支继续处理。
    late_arrival_grace_until: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 close_usage_cutoff_id，供后续业务分支继续处理。
    close_usage_cutoff_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 close_cursor_usage_record_id，供后续业务分支继续处理。
    close_cursor_usage_record_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 unresolved_attempt_count_at_close，供后续业务分支继续处理。
    unresolved_attempt_count_at_close: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    # 调用 mapped_column 获取 closed_at，供后续业务分支继续处理。
    closed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# 业务意图：Immutable debit or credit in the enterprise actual-cost ledger.
class UsageCostEntry(TimestampMixin, VersionMixin, Base):
    """Immutable debit or credit in the enterprise actual-cost ledger."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "usage_cost_entries"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("enterprise_id", "id", name="uq_usage_cost_entries_enterprise_id"),
        UniqueConstraint("enterprise_id", "entry_id", name="uq_usage_cost_entries_entry"),
        UniqueConstraint("enterprise_id", "idempotency_key", name="uq_usage_cost_entries_idempotency"),
        ForeignKeyConstraint(
            ["enterprise_id", "usage_record_id"],
            ["usage_records.enterprise_id", "usage_records.id"],
            name="fk_usage_cost_entries_usage",
        ),
        ForeignKeyConstraint(
            ["provider_account_id", "enterprise_id"],
            ["provider_accounts.id", "provider_accounts.enterprise_id"],
            name="fk_usage_cost_entries_account_owner",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "cost_version_id"],
            ["provider_account_cost_versions.enterprise_id", "provider_account_cost_versions.id"],
            name="fk_usage_cost_entries_cost_version",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "subscription_cycle_id"],
            ["subscription_billing_cycles.enterprise_id", "subscription_billing_cycles.id"],
            name="fk_usage_cost_entries_subscription_cycle",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "subscription_cost_period_id"],
            ["subscription_cost_periods.enterprise_id", "subscription_cost_periods.id"],
            name="fk_usage_cost_entries_cost_period",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "fx_rate_version_id"],
            ["enterprise_fx_rate_versions.enterprise_id", "enterprise_fx_rate_versions.id"],
            name="fk_usage_cost_entries_fx",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "reversal_of_id"],
            ["usage_cost_entries.enterprise_id", "usage_cost_entries.id"],
            name="fk_usage_cost_entries_reversal",
        ),
        CheckConstraint(
            "entry_type IN ('payg_usage','statement_usage','subscription_allocation',"
            "'subscription_idle','zero_quota_eq_unallocated','late_allocation_variance',"
            "'reconciliation_adjustment','reversal')",
            name="usage_cost_entries_type",
        ),
        CheckConstraint("direction IN ('debit','credit')", name="usage_cost_entries_direction"),
        CheckConstraint(
            "settlement_amount >= 0 AND fx_rate_to_base > 0 AND base_amount >= 0",
            name="usage_cost_entries_amounts",
        ),
        CheckConstraint("quota_eq_amount IS NULL OR quota_eq_amount >= 0", name="usage_cost_entries_quota_eq"),
        CheckConstraint(
            "recognition_basis IN ('contract_accrual','subscription_allocation','provider_statement')",
            name="usage_cost_entries_recognition_basis",
        ),
        CheckConstraint(
            "(entry_type = 'reversal' AND reversal_of_id IS NOT NULL) OR "
            "(entry_type <> 'reversal' AND reversal_of_id IS NULL)",
            name="usage_cost_entries_reversal_shape",
        ),
        CheckConstraint(
            "entry_type <> 'late_allocation_variance' OR "
            "(usage_record_id IS NULL AND (subscription_cycle_id IS NOT NULL "
            "OR subscription_cost_period_id IS NOT NULL))",
            name="usage_cost_entries_late_variance",
        ),
        CheckConstraint(
            "reason_code IS NULL OR reason_code IN ("
            "'usage_fact_reversal','late_usage_correction','late_allocation_control_total',"
            "'provider_statement_difference')",
            name="usage_cost_entries_reason_code",
        ),
        Index("ix_usage_cost_entries_usage", "enterprise_id", "usage_record_id", "id"),
        Index(
            "ix_usage_cost_entries_account_time",
            "enterprise_id",
            "provider_account_id",
            "occurred_at",
            "id",
        ),
        Index(
            "ix_usage_cost_entries_subscription",
            "enterprise_id",
            "subscription_cycle_id",
            "subscription_cost_period_id",
            "id",
        ),
        {"info": {"domain": "costing", "immutable": True, "sign_from_direction": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 entry_id，供后续业务分支继续处理。
    entry_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 idempotency_key，供后续业务分支继续处理。
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 payload_hash，供后续业务分支继续处理。
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 usage_record_id，供后续业务分支继续处理。
    usage_record_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 provider_account_id，供后续业务分支继续处理。
    provider_account_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 cost_version_id，供后续业务分支继续处理。
    cost_version_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 subscription_cycle_id，供后续业务分支继续处理。
    subscription_cycle_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 subscription_cost_period_id，供后续业务分支继续处理。
    subscription_cost_period_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 entry_type，供后续业务分支继续处理。
    entry_type: Mapped[str] = mapped_column(String(40), nullable=False)
    # 调用 mapped_column 获取 direction，供后续业务分支继续处理。
    direction: Mapped[str] = mapped_column(String(8), nullable=False)
    # 调用 mapped_column 获取 quota_eq_amount，供后续业务分支继续处理。
    quota_eq_amount: Mapped[Decimal | None] = mapped_column(AmountType, nullable=True)
    # 调用 mapped_column 获取 settlement_amount，供后续业务分支继续处理。
    settlement_amount: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 settlement_currency，供后续业务分支继续处理。
    settlement_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    # 调用 mapped_column 获取 fx_rate_version_id，供后续业务分支继续处理。
    fx_rate_version_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 fx_rate_to_base，供后续业务分支继续处理。
    fx_rate_to_base: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 base_amount，供后续业务分支继续处理。
    base_amount: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 base_currency，供后续业务分支继续处理。
    base_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    # 调用 mapped_column 获取 calculation_snapshot，供后续业务分支继续处理。
    calculation_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 source_statement_item_id，供后续业务分支继续处理。
    source_statement_item_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 recognition_basis，供后续业务分支继续处理。
    recognition_basis: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 reversal_of_id，供后续业务分支继续处理。
    reversal_of_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 reason_code，供后续业务分支继续处理。
    reason_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 approved_by_user_id，供后续业务分支继续处理。
    approved_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    # 调用 mapped_column 获取 occurred_at，供后续业务分支继续处理。
    occurred_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)


# 业务意图：Rebuildable actual-cost query model for one usage fact.
class UsageCostProjection(TimestampMixin, VersionMixin, Base):
    """Rebuildable actual-cost query model for one usage fact."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "usage_cost_projections"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("enterprise_id", "id", name="uq_usage_cost_projections_enterprise_id"),
        UniqueConstraint("enterprise_id", "usage_record_id", name="uq_usage_cost_projections_usage"),
        ForeignKeyConstraint(
            ["enterprise_id", "usage_record_id"],
            ["usage_records.enterprise_id", "usage_records.id"],
            name="fk_usage_cost_projections_usage",
        ),
        CheckConstraint(
            "cost_mode IN ('payg','subscription','zero_cost')",
            name="usage_cost_projections_mode",
        ),
        CheckConstraint(
            "costing_status IN ('pending','valued','failed','not_applicable')",
            name="usage_cost_projections_status",
        ),
        CheckConstraint(
            "reconciliation_status IN ('pending','matched','confirmed','disputed','not_applicable')",
            name="usage_cost_projections_reconciliation",
        ),
        # 全局补偿队列按状态和稳定时间顺序取候选，不依赖请求租户上下文。
        Index("ix_usage_cost_projections_pending", "costing_status", "updated_at", "id"),
        Index("ix_usage_cost_projections_account", "enterprise_id", "provider_account_id", "costing_status"),
        {"info": {"domain": "costing", "projection": True, "signed_net_amounts": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 usage_record_id，供后续业务分支继续处理。
    usage_record_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 provider_account_id，供后续业务分支继续处理。
    provider_account_id: Mapped[int] = mapped_column(Integer, ForeignKey("provider_accounts.id"), nullable=False)
    # 调用 mapped_column 获取 cost_mode，供后续业务分支继续处理。
    cost_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 base_currency，供后续业务分支继续处理。
    base_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    # 调用 mapped_column 获取 recognized_base_cost，供后续业务分支继续处理。
    recognized_base_cost: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 statement_confirmed_base_cost，供后续业务分支继续处理。
    statement_confirmed_base_cost: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 pending_subscription_allocation，供后续业务分支继续处理。
    pending_subscription_allocation: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="0"
    )
    # 调用 mapped_column 获取 reconciliation_status，供后续业务分支继续处理。
    reconciliation_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    # 调用 mapped_column 获取 costing_status，供后续业务分支继续处理。
    costing_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    # 调用 mapped_column 获取 failure_code，供后续业务分支继续处理。
    failure_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 failure_message，供后续业务分支继续处理。
    failure_message: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    # 调用 mapped_column 获取 last_cost_entry_id，供后续业务分支继续处理。
    last_cost_entry_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("usage_cost_entries.id"), nullable=True
    )
    # 调用 mapped_column 获取 last_reconciliation_match_id，供后续业务分支继续处理。
    last_reconciliation_match_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


# 业务意图：Rebuildable cross-attempt actual-cost projection for one logical request.
class RequestCostProjection(TimestampMixin, VersionMixin, Base):
    """Rebuildable cross-attempt actual-cost projection for one logical request."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "request_cost_projections"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("enterprise_id", "id", name="uq_request_cost_projections_enterprise_id"),
        UniqueConstraint("enterprise_id", "request_id", name="uq_request_cost_projections_request"),
        ForeignKeyConstraint(
            ["enterprise_id", "request_id"],
            ["gateway_requests.enterprise_id", "gateway_requests.request_id"],
            name="fk_request_cost_projections_request",
        ),
        CheckConstraint(
            "pending_subscription_allocation_count >= 0",
            name="request_cost_projections_pending_count",
        ),
        CheckConstraint(
            "costing_status IN ('pending','valued','failed','not_applicable')",
            name="request_cost_projections_status",
        ),
        CheckConstraint(
            "reconciliation_status IN ('pending','matched','confirmed','disputed','not_applicable')",
            name="request_cost_projections_reconciliation",
        ),
        Index("ix_request_cost_projections_status", "enterprise_id", "costing_status", "request_id"),
        {"info": {"domain": "costing", "projection": True, "signed_net_amounts": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 request_id，供后续业务分支继续处理。
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 base_currency，供后续业务分支继续处理。
    base_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    # 调用 mapped_column 获取 recognized_base_cost，供后续业务分支继续处理。
    recognized_base_cost: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 statement_confirmed_base_cost，供后续业务分支继续处理。
    statement_confirmed_base_cost: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 pending_subscription_allocation_count，供后续业务分支继续处理。
    pending_subscription_allocation_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    # 调用 mapped_column 获取 costing_status，供后续业务分支继续处理。
    costing_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    # 调用 mapped_column 获取 reconciliation_status，供后续业务分支继续处理。
    reconciliation_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    # 调用 mapped_column 获取 last_cost_entry_id，供后续业务分支继续处理。
    last_cost_entry_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("usage_cost_entries.id"), nullable=True
    )
    # 调用 mapped_column 获取 last_reconciliation_match_id，供后续业务分支继续处理。
    last_reconciliation_match_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 rebuilt_at，供后续业务分支继续处理。
    rebuilt_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# 业务意图：Report-only financial budget that never gates gateway admission.
class FinancialBudgetPeriod(TimestampMixin, VersionMixin, Base):
    """Report-only financial budget that never gates gateway admission."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "financial_budget_periods"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("enterprise_id", "id", name="uq_financial_budget_periods_enterprise_id"),
        UniqueConstraint(
            "enterprise_id",
            "scope_type",
            "scope_key",
            "period_start",
            "period_end",
            name="uq_financial_budget_periods_scope_period",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "department_id"],
            ["departments.enterprise_id", "departments.id"],
            name="fk_financial_budget_periods_department",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "project_id"],
            ["projects.enterprise_id", "projects.id"],
            name="fk_financial_budget_periods_project",
        ),
        CheckConstraint(
            "scope_type IN ('enterprise','department','project')",
            name="financial_budget_periods_scope_type",
        ),
        CheckConstraint(
            "(scope_type = 'enterprise' AND department_id IS NULL AND project_id IS NULL) OR "
            "(scope_type = 'department' AND department_id IS NOT NULL AND project_id IS NULL) OR "
            "(scope_type = 'project' AND department_id IS NULL AND project_id IS NOT NULL)",
            name="financial_budget_periods_scope_subject",
        ),
        CheckConstraint("period_end > period_start", name="financial_budget_periods_interval"),
        CheckConstraint("planned_amount >= 0", name="financial_budget_periods_amount"),
        CheckConstraint("warning_ratio > 0 AND warning_ratio <= 1", name="financial_budget_periods_warning"),
        CheckConstraint("status IN ('draft','active','closed')", name="financial_budget_periods_status"),
        Index(
            "ix_financial_budget_periods_resolution",
            "enterprise_id",
            "scope_type",
            "scope_key",
            "status",
            "period_start",
        ),
        {"info": {"domain": "costing", "gates_gateway": False}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 scope_type，供后续业务分支继续处理。
    scope_type: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 department_id，供后续业务分支继续处理。
    department_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 project_id，供后续业务分支继续处理。
    project_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 period_start，供后续业务分支继续处理。
    period_start: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 period_end，供后续业务分支继续处理。
    period_end: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 base_currency，供后续业务分支继续处理。
    base_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    # 调用 mapped_column 获取 planned_amount，供后续业务分支继续处理。
    planned_amount: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 warning_ratio，供后续业务分支继续处理。
    warning_ratio: Mapped[Decimal] = mapped_column(DECIMAL(8, 6), nullable=False)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    # 调用 mapped_column 获取 created_by_user_id，供后续业务分支继续处理。
    created_by_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 调用 mapped_column 获取 approved_by_user_id，供后续业务分支继续处理。
    approved_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)


# 业务意图：Structured procurement dimension rate for a provider-account cost version.
class ProviderAccountCostRateLine(TimestampMixin, VersionMixin, Base):
    """Structured procurement dimension rate for a provider-account cost version."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "provider_account_cost_rate_lines"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("enterprise_id", "id", name="uq_provider_cost_rate_lines_enterprise_id"),
        UniqueConstraint(
            "cost_version_id",
            "provider_model_key",
            "service_tier",
            "usage_dimension",
            "band_start_key",
            name="uq_provider_cost_rate_lines_dimension",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "cost_version_id"],
            ["provider_account_cost_versions.enterprise_id", "provider_account_cost_versions.id"],
            name="fk_provider_cost_rate_lines_version",
        ),
        CheckConstraint("unit_size > 0", name="provider_cost_rate_lines_unit_size"),
        CheckConstraint("settlement_unit_rate >= 0", name="provider_cost_rate_lines_unit_rate"),
        CheckConstraint(
            "quantity_unit IN ('token','request','image','second')",
            name="provider_cost_rate_lines_quantity_unit",
        ),
        CheckConstraint(
            "band_end_quantity IS NULL OR band_end_quantity > band_start_key",
            name="provider_cost_rate_lines_band",
        ),
        Index("ix_provider_cost_rate_lines_version", "enterprise_id", "cost_version_id"),
        {"info": {"domain": "costing", "immutable": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 cost_version_id，供后续业务分支继续处理。
    cost_version_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 provider_model_id，供后续业务分支继续处理。
    provider_model_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("provider_models.id"), nullable=True)
    # 调用 mapped_column 获取 provider_model_key，供后续业务分支继续处理。
    provider_model_key: Mapped[int] = mapped_column(
        Integer, Computed("COALESCE(provider_model_id, 0)", persisted=True), nullable=False
    )
    # 调用 mapped_column 获取 service_tier，供后续业务分支继续处理。
    service_tier: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 usage_dimension，供后续业务分支继续处理。
    usage_dimension: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 quantity_unit，供后续业务分支继续处理。
    quantity_unit: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 unit_size，供后续业务分支继续处理。
    unit_size: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 settlement_unit_rate，供后续业务分支继续处理。
    settlement_unit_rate: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 band_start_quantity，供后续业务分支继续处理。
    band_start_quantity: Mapped[Decimal | None] = mapped_column(AmountType, nullable=True)
    # 调用 mapped_column 获取 band_start_key，供后续业务分支继续处理。
    band_start_key: Mapped[Decimal] = mapped_column(
        AmountType,
        Computed("COALESCE(band_start_quantity, 0)", persisted=True),
        nullable=False,
    )
    # 调用 mapped_column 获取 band_end_quantity，供后续业务分支继续处理。
    band_end_quantity: Mapped[Decimal | None] = mapped_column(AmountType, nullable=True)


# 业务意图：Published enterprise FX rate used by immutable cost entries.
class EnterpriseFxRateVersion(TimestampMixin, VersionMixin, Base):
    """Published enterprise FX rate used by immutable cost entries."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "enterprise_fx_rate_versions"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("enterprise_id", "id", name="uq_enterprise_fx_versions_enterprise_id"),
        UniqueConstraint(
            "enterprise_id",
            "from_currency",
            "to_currency",
            "version_no",
            name="uq_enterprise_fx_versions_pair_version",
        ),
        CheckConstraint("rate > 0", name="enterprise_fx_versions_rate"),
        CheckConstraint(
            "source_type IN ('manual','provider_statement','finance_system')",
            name="enterprise_fx_versions_source_type",
        ),
        CheckConstraint("status IN ('draft','published','retired')", name="enterprise_fx_versions_status"),
        CheckConstraint(
            "effective_to IS NULL OR effective_to > effective_from",
            name="enterprise_fx_versions_interval",
        ),
        Index(
            "ix_enterprise_fx_versions_resolution",
            "enterprise_id",
            "from_currency",
            "to_currency",
            "status",
            "effective_from",
            "effective_to",
        ),
        {"info": {"domain": "costing", "immutable_after_publish": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 version_no，供后续业务分支继续处理。
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 from_currency，供后续业务分支继续处理。
    from_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    # 调用 mapped_column 获取 to_currency，供后续业务分支继续处理。
    to_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    # 调用 mapped_column 获取 rate，供后续业务分支继续处理。
    rate: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 source_type，供后续业务分支继续处理。
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 source_reference，供后续业务分支继续处理。
    source_reference: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # 调用 mapped_column 获取 effective_from，供后续业务分支继续处理。
    effective_from: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 effective_to，供后续业务分支继续处理。
    effective_to: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    # 调用 mapped_column 获取 created_by_user_id，供后续业务分支继续处理。
    created_by_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
