"""Subscription capacity observations, independent of request charging."""

# Money and native quota quantities use exact decimals; database timestamps are naive UTC.
from datetime import datetime

# 装配 Decimal 依赖，使 capacity_models 使用标准接口完成其职责
from decimal import Decimal

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import BigInteger, CheckConstraint, ForeignKeyConstraint, Index, Integer, String, UniqueConstraint

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import AmountType, TimestampMixin, UtcDateTime


class SubscriptionCapacityCycle(TimestampMixin, Base):
    """One uninterrupted sample of a supplier-reported package quota resource."""

    # Account ownership and baseline identity prevent cross-tenant or duplicate samples.
    __tablename__ = "subscription_capacity_cycles"
    # 为 capacity_models 固定 __table_args__ 的成员与顺序，后续处理以此集合为边界
    __table_args__ = (
        UniqueConstraint("enterprise_id", "id", name="uq_capacity_cycles_owner"),
        UniqueConstraint("account_id", "baseline_observation_id", name="uq_capacity_cycles_baseline"),
        ForeignKeyConstraint(
            ["account_id", "enterprise_id"],
            ["provider_accounts.id", "provider_accounts.enterprise_id"],
            name="fk_capacity_cycles_account",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "subscription_cycle_id"],
            ["subscription_billing_cycles.enterprise_id", "subscription_billing_cycles.id"],
            name="fk_capacity_cycles_subscription",
        ),
        CheckConstraint(
            "total_native > 0 AND baseline_remaining >= 0 AND baseline_remaining <= total_native",
            name="capacity_cycles_baseline",
        ),
        CheckConstraint("last_remaining >= 0 AND last_remaining <= total_native", name="capacity_cycles_remaining"),
        CheckConstraint("highest_band IN (0,25,50,75,100)", name="capacity_cycles_band"),
        CheckConstraint("status IN ('active','completed','replaced','disabled')", name="capacity_cycles_status"),
        Index("ix_capacity_cycles_account", "enterprise_id", "account_id", "status", "id"),
        {"info": {"domain": "supply"}},
    )

    # All estimates stay attached to the exact account and commercial cycle sampled.
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 经 mapped_column 取得 enterprise_id，供 capacity_models 后续步骤使用
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 经 mapped_column 取得 account_id，供 capacity_models 后续步骤使用
    account_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 经 mapped_column 取得 subscription_cycle_id，供 capacity_models 后续步骤使用
    subscription_cycle_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 经 mapped_column 取得 source_id，供 capacity_models 后续步骤使用
    source_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 经 mapped_column 取得 source_version，供 capacity_models 后续步骤使用
    source_version: Mapped[int] = mapped_column(Integer, nullable=False)
    # 经 mapped_column 取得 window_type，供 capacity_models 后续步骤使用
    window_type: Mapped[str] = mapped_column(String(24), nullable=False)
    # 经 mapped_column 取得 native_resource_code，供 capacity_models 后续步骤使用
    native_resource_code: Mapped[str] = mapped_column(String(128), nullable=False)
    # 经 mapped_column 取得 unit，供 capacity_models 后续步骤使用
    unit: Mapped[str] = mapped_column(String(64), nullable=False)
    # Baselines are observations, not inferred balances or reconstructed historic prices.
    baseline_observation_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 经 mapped_column 取得 baseline_observed_at，供 capacity_models 后续步骤使用
    baseline_observed_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 经 mapped_column 取得 baseline_remaining，供 capacity_models 后续步骤使用
    baseline_remaining: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 经 mapped_column 取得 total_native，供 capacity_models 后续步骤使用
    total_native: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 经 mapped_column 取得 reset_at，供 capacity_models 后续步骤使用
    reset_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # Progress survives poller restarts and also suppresses duplicate crossed-band calculations.
    last_remaining: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 经 mapped_column 取得 last_observed_at，供 capacity_models 后续步骤使用
    last_observed_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 经 mapped_column 取得 highest_band，供 capacity_models 后续步骤使用
    highest_band: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # 经 mapped_column 取得 status，供 capacity_models 后续步骤使用
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")


class SubscriptionCapacityEstimate(TimestampMixin, Base):
    """A single observed band crossing, finalized after its usage has settled."""

    # The unique cycle/band constraint is the durable idempotency boundary.
    __tablename__ = "subscription_capacity_estimates"
    # 为 capacity_models 固定 __table_args__ 的成员与顺序，后续处理以此集合为边界
    __table_args__ = (
        UniqueConstraint("cycle_id", "threshold_percent", name="uq_capacity_estimates_band"),
        ForeignKeyConstraint(
            ["enterprise_id", "cycle_id"],
            ["subscription_capacity_cycles.enterprise_id", "subscription_capacity_cycles.id"],
            name="fk_capacity_estimates_cycle",
        ),
        CheckConstraint("threshold_percent IN (25,50,75,100)", name="capacity_estimates_band"),
        CheckConstraint(
            "consumed_fraction > 0 AND consumed_fraction <= 1 AND sample_native > 0", name="capacity_estimates_sample"
        ),
        CheckConstraint("status IN ('pending','ready','insufficient')", name="capacity_estimates_status"),
        CheckConstraint("pending_attempts >= 0", name="capacity_estimates_pending"),
        CheckConstraint(
            "(status = 'pending' AND sample_quota_eq IS NULL AND estimated_total_quota_eq IS NULL AND finalized_at IS NULL) OR "
            "(status = 'ready' AND sample_quota_eq IS NOT NULL AND estimated_total_quota_eq IS NOT NULL "
            "AND sample_quota_eq >= 0 AND estimated_total_quota_eq >= 0 AND finalized_at IS NOT NULL) OR "
            "(status = 'insufficient' AND sample_quota_eq IS NULL AND estimated_total_quota_eq IS NULL AND finalized_at IS NOT NULL)",
            name="capacity_estimates_result",
        ),
        Index("ix_capacity_estimates_pending", "status", "cycle_id"),
        {"info": {"domain": "supply"}},
    )

    # The trigger observation remains fixed while in-flight accounting catches up.
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 经 mapped_column 取得 enterprise_id，供 capacity_models 后续步骤使用
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 经 mapped_column 取得 cycle_id，供 capacity_models 后续步骤使用
    cycle_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 经 mapped_column 取得 threshold_percent，供 capacity_models 后续步骤使用
    threshold_percent: Mapped[int] = mapped_column(Integer, nullable=False)
    # 经 mapped_column 取得 observation_id，供 capacity_models 后续步骤使用
    observation_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 经 mapped_column 取得 observed_at，供 capacity_models 后续步骤使用
    observed_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 经 mapped_column 取得 consumed_fraction，供 capacity_models 后续步骤使用
    consumed_fraction: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 经 mapped_column 取得 sample_native，供 capacity_models 后续步骤使用
    sample_native: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # Results use already charged QUOTA-EQ; neither catalog revaluation nor a new denomination is involved.
    sample_quota_eq: Mapped[Decimal | None] = mapped_column(AmountType, nullable=True)
    # 经 mapped_column 取得 estimated_total_quota_eq，供 capacity_models 后续步骤使用
    estimated_total_quota_eq: Mapped[Decimal | None] = mapped_column(AmountType, nullable=True)
    # 经 mapped_column 取得 usage_cutoff_id，供 capacity_models 后续步骤使用
    usage_cutoff_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 经 mapped_column 取得 pending_attempts，供 capacity_models 后续步骤使用
    pending_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # 经 mapped_column 取得 status，供 capacity_models 后续步骤使用
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    # 经 mapped_column 取得 finalized_at，供 capacity_models 后续步骤使用
    finalized_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
