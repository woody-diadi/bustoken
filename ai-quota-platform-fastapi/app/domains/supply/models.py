"""供应域 ORM 模型：上游供应商、路由池、配额窗口、硬上限和本地推理资源。"""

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
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects.mysql import VARBINARY

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import AmountType, TimestampMixin, UtcDateTime, VersionMixin


# 准备 SUPPLY_SCOPE_CHECK，作为当前流程的中间状态或输出数据。
SUPPLY_SCOPE_CHECK = "scope IN ('system','enterprise')"
# 这些约束字符串由 SQLAlchemy 交给数据库执行；scope、enterprise_id 与 scope_key 必须保持同一归属。
SUPPLY_SCOPE_OWNER_CHECK = """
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
# 准备 WINDOW_SOURCE_CHECK，作为当前流程的中间状态或输出数据。
WINDOW_SOURCE_CHECK = "source IN ('active_http','response_header','manual')"
# 准备 WINDOW_QUALITY_CHECK，作为当前流程的中间状态或输出数据。
WINDOW_QUALITY_CHECK = "quality IN ('exact','partial','derived','manual','unknown')"
# 窗口来源/质量的枚举同时约束主动采集、响应头采样和人工修正的证据口径。


class Provider(TimestampMixin, VersionMixin, Base):
    """供应商协议和控制面配置，不在本模型中保存密钥等秘密。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "providers"
    # 唯一键把供应商 code 限定在同一 scope 内；检查约束同时保护归属、状态和探测参数范围。
    __table_args__ = (
        UniqueConstraint("id", "scope_key", name="uq_providers_id_scope"),
        UniqueConstraint("scope_key", "code", name="uq_providers_scope_code"),
        CheckConstraint("scope = 'enterprise'", name="providers_scope"),
        CheckConstraint(SUPPLY_SCOPE_OWNER_CHECK, name="providers_scope_owner"),
        CheckConstraint("status IN ('active','disabled')", name="providers_status"),
        CheckConstraint("request_timeout_ms BETWEEN 100 AND 300000", name="providers_request_timeout"),
        CheckConstraint("probe_recovery_minutes BETWEEN 1 AND 1440", name="providers_probe_recovery_minutes"),
        Index("ix_providers_enterprise_status", "enterprise_id", "status"),
        {"info": {"domain": "supply", "contains_secrets": False}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 scope，供后续业务分支继续处理。
    scope: Mapped[str] = mapped_column(String(16), nullable=False, default="enterprise")
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 code，供后续业务分支继续处理。
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 name，供后续业务分支继续处理。
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 api_base_url，供后续业务分支继续处理。
    api_base_url: Mapped[str] = mapped_column(String(512), nullable=False)
    # 调用 mapped_column 获取 provider_type，供后续业务分支继续处理。
    provider_type: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 builtin_provider_code，供后续业务分支继续处理。
    builtin_provider_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 adapter_config，供后续业务分支继续处理。
    adapter_config: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 request_timeout_ms，供后续业务分支继续处理。
    request_timeout_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=30000)
    # 这些字段只服务本地推理健康检查，不触发远程账户恢复。
    probe_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    # 调用 mapped_column 获取 probe_recovery_minutes，供后续业务分支继续处理。
    probe_recovery_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=10, server_default="10")
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")


# 业务意图：逻辑路由账户池；它是供应调度容器，不是治理域内部额度账户。
class AccountPool(TimestampMixin, VersionMixin, Base):
    """逻辑路由账户池；它是供应调度容器，不是治理域内部额度账户。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "account_pools"
    # provider 和 fallback_pool 的复合外键把池限制在同一供应商及 scope，防止跨资源回退。
    __table_args__ = (
        UniqueConstraint("id", "scope_key", name="uq_account_pools_id_scope"),
        UniqueConstraint("id", "provider_id", "scope_key", name="uq_account_pools_id_provider_scope"),
        UniqueConstraint("scope_key", "provider_id", "code", name="uq_account_pools_scope_provider_code"),
        ForeignKeyConstraint(
            ["provider_id", "provider_scope_key"],
            ["providers.id", "providers.scope_key"],
            name="fk_account_pools_provider_scope",
        ),
        ForeignKeyConstraint(
            ["fallback_pool_id", "provider_id", "scope_key"],
            ["account_pools.id", "account_pools.provider_id", "account_pools.scope_key"],
            name="fk_account_pools_fallback_scope",
        ),
        CheckConstraint("scope = 'enterprise'", name="ck_account_pools_scope"),
        CheckConstraint(SUPPLY_SCOPE_OWNER_CHECK, name="ck_account_pools_scope_owner"),
        CheckConstraint(
            "routing_policy IN ('priority','weighted','least_connections','smart')",
            name="ck_account_pools_routing_policy",
        ),
        CheckConstraint("status IN ('active','disabled')", name="ck_account_pools_status"),
        Index("ix_account_pools_enterprise_status", "enterprise_id", "status"),
        {"info": {"domain": "supply"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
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
    # 调用 mapped_column 获取 routing_policy，供后续业务分支继续处理。
    routing_policy: Mapped[str] = mapped_column(String(32), nullable=False, default="priority")
    # 调用 mapped_column 获取 supported_models，供后续业务分支继续处理。
    supported_models: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 fallback_pool_id，供后续业务分支继续处理。
    fallback_pool_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")


# 业务意图：面向系统或企业 scope 的版本化路由策略，目标是一个账户池。
class RoutingPolicy(TimestampMixin, VersionMixin, Base):
    """面向系统或企业 scope 的版本化路由策略，目标是一个账户池。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "routing_policies"
    # 策略 revision、发布版本和状态共同描述可编辑草稿与已发布路由；priority 只决定评估顺序。
    __table_args__ = (
        ForeignKeyConstraint(
            ["enterprise_id", "collection_id"],
            ["model_collections.enterprise_id", "model_collections.id"],
            name="fk_routing_collection_owner",
        ),
        UniqueConstraint(
            "scope_key",
            "code",
            "revision",
            name="uq_routing_policies_scope_code_revision",
        ),
        ForeignKeyConstraint(
            ["target_pool_id", "target_provider_id", "scope_key"],
            ["account_pools.id", "account_pools.provider_id", "account_pools.scope_key"],
            name="fk_routing_policies_target_pool",
        ),
        CheckConstraint(
            "condition_type IN ('model','access_key','default')",
            name="ck_routing_policies_condition",
        ),
        CheckConstraint("traffic_percent BETWEEN 1 AND 100", name="ck_routing_policies_traffic"),
        CheckConstraint(
            "scope_type = 'enterprise'",
            name="ck_routing_policies_scope_type",
        ),
        CheckConstraint(
            "status IN ('draft','active','disabled','retired')",
            name="ck_routing_policies_status",
        ),
        CheckConstraint("revision > 0", name="ck_routing_policies_revision"),
        Index(
            "ix_routing_policies_match",
            "scope_key",
            "collection_id",
            "status",
            "priority",
        ),
        {"info": {"domain": "supply", "priority_semantics": "evaluation_order_only"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("enterprises.id"),
        nullable=True,
    )
    # 经 mapped_column 取得 collection_id，供 models 后续步骤使用
    collection_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("model_collections.id"), nullable=False)
    # 经 mapped_column 取得 targets，供 models 后续步骤使用
    targets: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 scope_type，供后续业务分支继续处理。
    scope_type: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 code，供后续业务分支继续处理。
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 name，供后续业务分支继续处理。
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 revision，供后续业务分支继续处理。
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # 调用 mapped_column 获取 enabled，供后续业务分支继续处理。
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # 调用 mapped_column 获取 priority，供后续业务分支继续处理。
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    # 调用 mapped_column 获取 condition_type，供后续业务分支继续处理。
    condition_type: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 condition_config，供后续业务分支继续处理。
    condition_config: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 target_pool_id，供后续业务分支继续处理。
    target_pool_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 target_provider_id，供后续业务分支继续处理。
    target_provider_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 traffic_percent，供后续业务分支继续处理。
    traffic_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    # 调用 mapped_column 获取 published_at，供后续业务分支继续处理。
    published_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 published_by_user_id，供后续业务分支继续处理。
    published_by_user_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
    )


class ProviderAccount(TimestampMixin, VersionMixin, Base):
    """可调度的上游账户；供应可用性与治理计费模式分别保存。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "provider_accounts"
    # 复合外键保证账户、凭据、配额来源和本地网络策略都与账户 scope 对齐。
    __table_args__ = (
        UniqueConstraint("id", "scope_key", name="uq_provider_accounts_id_scope"),
        UniqueConstraint("id", "enterprise_id", name="uq_provider_accounts_id_enterprise"),
        UniqueConstraint("id", "provider_id", name="uq_provider_accounts_id_provider"),
        UniqueConstraint("id", "provider_id", "scope_key", name="uq_provider_accounts_id_provider_scope"),
        UniqueConstraint("scope_key", "provider_id", "account_label", name="uq_provider_accounts_scope_label"),
        ForeignKeyConstraint(
            ["provider_id", "provider_scope_key"],
            ["providers.id", "providers.scope_key"],
            name="fk_provider_accounts_provider_scope",
        ),
        ForeignKeyConstraint(
            ["subscription_product_id", "provider_id", "scope_key"],
            [
                "provider_subscription_products.id",
                "provider_subscription_products.provider_id",
                "provider_subscription_products.scope_key",
            ],
            name="fk_provider_accounts_subscription_product",
        ),
        ForeignKeyConstraint(
            ["credential_id", "scope_key"],
            ["provider_credentials.id", "provider_credentials.scope_key"],
            name="fk_provider_accounts_credential_scope",
        ),
        ForeignKeyConstraint(
            ["quota_source_id", "quota_source_scope_key"],
            ["provider_quota_sources.id", "provider_quota_sources.scope_key"],
            name="fk_provider_accounts_quota_source_scope",
        ),
        ForeignKeyConstraint(
            ["network_policy_id", "scope_key"],
            ["local_inference_network_policies.id", "local_inference_network_policies.scope_key"],
            name="fk_provider_accounts_local_network_policy_scope",
        ),
        CheckConstraint("scope = 'enterprise'", name="provider_accounts_scope"),
        CheckConstraint(SUPPLY_SCOPE_OWNER_CHECK, name="provider_accounts_scope_owner"),
        CheckConstraint(
            "availability_mode IN ('quota_windows','prepaid_balance','unlimited')",
            name="provider_accounts_availability_mode",
        ),
        CheckConstraint("auth_scheme IN ('api_key','none')", name="provider_accounts_auth_scheme"),
        CheckConstraint(
            "(auth_scheme = 'none' AND credential_id IS NULL) OR "
            "(auth_scheme = 'api_key' AND credential_id IS NOT NULL)",
            name="provider_accounts_auth_credential",
        ),
        CheckConstraint(
            "manual_status IN ('enabled','disabled','reauth_required','credential_unreadable')",
            name="provider_accounts_manual_status",
        ),
        CheckConstraint(
            "governance_mode IN ('payg','exempt')",
            name="provider_accounts_governance_mode",
        ),
        CheckConstraint(
            "(governance_mode = 'exempt' AND governance_exemption_reason IS NOT NULL "
            "AND governance_exemption_approved_by_user_id IS NOT NULL "
            "AND governance_exemption_approved_at IS NOT NULL) OR "
            "(governance_mode = 'payg' AND governance_exemption_reason IS NULL "
            "AND governance_exemption_approved_by_user_id IS NULL "
            "AND governance_exemption_approved_at IS NULL)",
            name="provider_accounts_governance_exemption",
        ),
        CheckConstraint("max_concurrency > 0", name="provider_accounts_concurrency"),
        CheckConstraint("priority >= 0", name="provider_accounts_priority"),
        CheckConstraint("weight > 0", name="provider_accounts_weight"),
        CheckConstraint("unknown_usage_sla_seconds > 0", name="provider_accounts_unknown_sla"),
        CheckConstraint(
            "(quota_source_id IS NULL AND quota_source_scope_key IS NULL) OR "
            "(quota_source_id IS NOT NULL AND quota_source_scope_key IS NOT NULL)",
            name="provider_accounts_quota_source_reference",
        ),
        CheckConstraint(
            "availability_mode <> 'unlimited' OR quota_source_id IS NULL",
            name="provider_accounts_unlimited_has_no_quota_source",
        ),
        CheckConstraint(
            "last_probe_status IN ('unknown','healthy','degraded','unavailable','unauthorized','protocol_mismatch')",
            name="provider_accounts_last_probe_status",
        ),
        CheckConstraint(
            "(scope = 'system' AND system_zero_cost_approved_by_user_id IS NOT NULL "
            "AND system_zero_cost_approved_at IS NOT NULL "
            "AND system_zero_cost_reason IS NOT NULL AND system_zero_cost_purpose IS NOT NULL) OR "
            "(scope = 'enterprise' AND system_zero_cost_approved_by_user_id IS NULL "
            "AND system_zero_cost_approved_at IS NULL AND system_zero_cost_reason IS NULL "
            "AND system_zero_cost_purpose IS NULL)",
            name="provider_accounts_system_zero_cost",
        ),
        Index("ix_provider_accounts_enterprise_manual", "enterprise_id", "manual_status"),
        Index("ix_provider_accounts_provider_mode", "provider_id", "availability_mode"),
        Index("ix_provider_accounts_probe_claim", "probe_claim_expires_at", "id"),
        CheckConstraint(
            "(probe_claim_token IS NULL AND probe_claim_expires_at IS NULL) OR "
            "(probe_claim_token IS NOT NULL AND probe_claim_expires_at IS NOT NULL)",
            name="provider_accounts_probe_claim_pair",
        ),
        {"info": {"domain": "supply", "contains_secrets": False}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 scope，供后续业务分支继续处理。
    scope: Mapped[str] = mapped_column(String(16), nullable=False, default="system")
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 provider_id，供后续业务分支继续处理。
    provider_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 provider_scope_key，供后续业务分支继续处理。
    provider_scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 account_label，供后续业务分支继续处理。
    account_label: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 base_url，供后续业务分支继续处理。
    base_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # 调用 mapped_column 获取 availability_mode，供后续业务分支继续处理。
    availability_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 subscription_product_id，供后续业务分支继续处理。
    subscription_product_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 purchase_tier，供后续业务分支继续处理。
    purchase_tier: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 auth_scheme，供后续业务分支继续处理。
    auth_scheme: Mapped[str] = mapped_column(String(32), nullable=False)
    # 经 mapped_column 取得 credential_generation，供 models 后续步骤使用
    credential_generation: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # 调用 mapped_column 获取 credential_id，供后续业务分支继续处理。
    credential_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 quota_source_id，供后续业务分支继续处理。
    quota_source_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 quota_source_scope_key，供后续业务分支继续处理。
    quota_source_scope_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # 调用 mapped_column 获取 network_policy_id，供后续业务分支继续处理。
    network_policy_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 manual_status，供后续业务分支继续处理。
    manual_status: Mapped[str] = mapped_column(String(24), nullable=False, default="enabled")
    # 调用 mapped_column 获取 max_concurrency，供后续业务分支继续处理。
    max_concurrency: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # 调用 mapped_column 获取 priority，供后续业务分支继续处理。
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    # 调用 mapped_column 获取 weight，供后续业务分支继续处理。
    weight: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False, default=Decimal("1"))
    # 调用 mapped_column 获取 evidence_mode，供后续业务分支继续处理。
    evidence_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="response_usage")
    # 调用 mapped_column 获取 governance_mode，供后续业务分支继续处理。
    governance_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="payg", server_default="payg")
    # The chosen supplier quota resource controls informational capacity sampling, never request charging.
    capacity_estimation_config: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 governance_exemption_reason，供后续业务分支继续处理。
    governance_exemption_reason: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # 调用 mapped_column 获取 governance_exemption_approved_by_user_id，供后续业务分支继续处理。
    governance_exemption_approved_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True
    )
    # 调用 mapped_column 获取 governance_exemption_approved_at，供后续业务分支继续处理。
    governance_exemption_approved_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 system_zero_cost_approved_by_user_id，供后续业务分支继续处理。
    system_zero_cost_approved_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True
    )
    # 调用 mapped_column 获取 system_zero_cost_approved_at，供后续业务分支继续处理。
    system_zero_cost_approved_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 system_zero_cost_reason，供后续业务分支继续处理。
    system_zero_cost_reason: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # 调用 mapped_column 获取 system_zero_cost_purpose，供后续业务分支继续处理。
    system_zero_cost_purpose: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # 调用 mapped_column 获取 unknown_usage_sla_seconds，供后续业务分支继续处理。
    unknown_usage_sla_seconds: Mapped[int] = mapped_column(
        Integer, nullable=False, default=86400, server_default="86400"
    )
    # 调用 mapped_column 获取 unknown_usage_policy_version，供后续业务分支继续处理。
    unknown_usage_policy_version: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 last_probe_status，供后续业务分支继续处理。
    last_probe_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unknown", server_default="unknown"
    )
    # 调用 mapped_column 获取 last_probe_at，供后续业务分支继续处理。
    last_probe_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 last_probe_latency_ms，供后续业务分支继续处理。
    last_probe_latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 last_probe_code，供后续业务分支继续处理。
    last_probe_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 last_probe_message，供后续业务分支继续处理。
    last_probe_message: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # 调用 mapped_column 获取 probe_claim_token，供后续业务分支继续处理。
    probe_claim_token: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 probe_claim_expires_at，供后续业务分支继续处理。
    probe_claim_expires_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# 业务意图：逻辑路由池与供应商账户之间的多对多成员关系。
class AccountPoolMembership(TimestampMixin, VersionMixin, Base):
    """逻辑路由池与供应商账户之间的多对多成员关系。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "account_pool_memberships"
    # 同一池只能有一条账户成员关系；覆盖值为空时沿用账户默认 priority/weight。
    __table_args__ = (
        UniqueConstraint("pool_id", "account_id", "scope_key", name="uq_account_pool_membership"),
        ForeignKeyConstraint(
            ["pool_id", "provider_id", "scope_key"],
            ["account_pools.id", "account_pools.provider_id", "account_pools.scope_key"],
            ondelete="CASCADE",
            name="fk_pool_memberships_pool_scope",
        ),
        ForeignKeyConstraint(
            ["account_id", "provider_id", "scope_key"],
            ["provider_accounts.id", "provider_accounts.provider_id", "provider_accounts.scope_key"],
            ondelete="CASCADE",
            name="fk_pool_memberships_account_scope",
        ),
        CheckConstraint("scope = 'enterprise'", name="ck_pool_memberships_scope"),
        CheckConstraint(SUPPLY_SCOPE_OWNER_CHECK, name="ck_pool_memberships_scope_owner"),
        CheckConstraint(
            "priority_override IS NULL OR priority_override >= 0",
            name="ck_pool_membership_priority",
        ),
        CheckConstraint("weight_override IS NULL OR weight_override > 0", name="ck_pool_membership_weight"),
        Index("ix_account_pool_memberships_account_enabled", "account_id", "enabled"),
        {"info": {"domain": "supply"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 scope，供后续业务分支继续处理。
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 provider_id，供后续业务分支继续处理。
    provider_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 pool_id，供后续业务分支继续处理。
    pool_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 account_id，供后续业务分支继续处理。
    account_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 enabled，供后续业务分支继续处理。
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    # 调用 mapped_column 获取 priority_override，供后续业务分支继续处理。
    priority_override: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 weight_override，供后续业务分支继续处理。
    weight_override: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)


# 业务意图：可由兼容供应商账户共享的声明式配额来源配置。
class ProviderQuotaSource(TimestampMixin, VersionMixin, Base):
    """可由兼容供应商账户共享的声明式配额来源配置。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "provider_quota_sources"
    # 同一供应商的企业默认项由配置 API 持有供应商行锁后维护。
    is_default: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="0", comment="企业供应商默认查询配置"
    )
    # 采集模式、资源类型、解析器和认证方式由数据库约束组合兼容性，避免生成不可执行来源。
    __table_args__ = (
        UniqueConstraint("id", "scope_key", name="uq_provider_quota_sources_id_scope"),
        UniqueConstraint("scope_key", "provider_id", "name", name="uq_provider_quota_sources_name"),
        ForeignKeyConstraint(
            ["provider_id", "provider_scope_key"],
            ["providers.id", "providers.scope_key"],
            name="fk_provider_quota_sources_provider_scope",
        ),
        CheckConstraint(SUPPLY_SCOPE_CHECK, name="ck_provider_quota_sources_scope"),
        CheckConstraint(SUPPLY_SCOPE_OWNER_CHECK, name="ck_provider_quota_sources_owner"),
        CheckConstraint(
            "resource_mode IN ('prepaid_balance','quota_windows')",
            name="ck_provider_quota_sources_resource_mode",
        ),
        CheckConstraint(
            "acquisition_mode = 'active_http'",
            name="ck_provider_quota_sources_acquisition_mode",
        ),
        # 系统旧配置仅保留归档数据；数据库也禁止其启用。
        CheckConstraint("enabled = 0 OR scope = 'enterprise'", name="enterprise_execution"),
        CheckConstraint(
            "auth_scheme IN ('none','bearer_api_key','x_api_key')",
            name="ck_provider_quota_sources_auth_scheme",
        ),
        CheckConstraint("timeout_ms BETWEEN 100 AND 30000", name="ck_provider_quota_sources_timeout"),
        CheckConstraint(
            "max_response_bytes BETWEEN 1 AND 1048576",
            name="ck_provider_quota_sources_response_size",
        ),
        CheckConstraint(
            "poll_interval_seconds BETWEEN 60 AND 604800",
            name="ck_provider_quota_sources_poll_interval",
        ),
        CheckConstraint(
            "freshness_grace_seconds BETWEEN 0 AND 604800",
            name="ck_provider_quota_sources_freshness_grace",
        ),
        CheckConstraint(
            "failure_retry_min_seconds BETWEEN 10 AND 86400 "
            "AND failure_retry_max_seconds BETWEEN failure_retry_min_seconds AND 604800",
            name="ck_provider_quota_sources_failure_retry",
        ),
        CheckConstraint(
            "jitter_ratio >= 0 AND jitter_ratio <= 0.5",
            name="ck_provider_quota_sources_jitter",
        ),
        CheckConstraint(
            "enabled = 0 OR verified_at IS NOT NULL",
            name="ck_provider_quota_sources_verified_before_enable",
        ),
        CheckConstraint(
            "verification_status IN ('untested','verified','failed')",
            name="ck_provider_quota_sources_verification_status",
        ),
        Index(
            "ix_provider_quota_sources_due",
            "enterprise_id",
            "enabled",
            "poll_enabled",
            "provider_id",
        ),
        {"info": {"domain": "supply", "contains_secrets": False}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=True)
    # 调用 mapped_column 获取 scope，供后续业务分支继续处理。
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 provider_id，供后续业务分支继续处理。
    provider_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 provider_scope_key，供后续业务分支继续处理。
    provider_scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 name，供后续业务分支继续处理。
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 preset_code，供后续业务分支继续处理。
    preset_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 resource_mode，供后续业务分支继续处理。
    resource_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 acquisition_mode，供后续业务分支继续处理。
    acquisition_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 auth_scheme，供后续业务分支继续处理。
    auth_scheme: Mapped[str] = mapped_column(String(32), nullable=False, default="none")
    # 调用 mapped_column 获取 request_config，供后续业务分支继续处理。
    request_config: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 response_mapping，供后续业务分支继续处理。
    response_mapping: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 host_allowlist，供后续业务分支继续处理。
    host_allowlist: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 timeout_ms，供后续业务分支继续处理。
    timeout_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=5000)
    # 调用 mapped_column 获取 max_response_bytes，供后续业务分支继续处理。
    max_response_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=262144)
    # 调用 mapped_column 获取 poll_enabled，供后续业务分支继续处理。
    poll_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    # 调用 mapped_column 获取 poll_interval_seconds，供后续业务分支继续处理。
    poll_interval_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=21600)
    # 调用 mapped_column 获取 freshness_grace_seconds，供后续业务分支继续处理。
    freshness_grace_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=900)
    # 调用 mapped_column 获取 failure_retry_min_seconds，供后续业务分支继续处理。
    failure_retry_min_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    # 调用 mapped_column 获取 failure_retry_max_seconds，供后续业务分支继续处理。
    failure_retry_max_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=3600)
    # 调用 mapped_column 获取 jitter_ratio，供后续业务分支继续处理。
    jitter_ratio: Mapped[Decimal] = mapped_column(DECIMAL(4, 3), nullable=False, default=Decimal("0.1"))
    # 调用 mapped_column 获取 verification_status，供后续业务分支继续处理。
    verification_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="untested", server_default="untested"
    )
    # 调用 mapped_column 获取 verified_at，供后续业务分支继续处理。
    verified_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 last_tested_at，供后续业务分支继续处理。
    last_tested_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 last_test_code，供后续业务分支继续处理。
    last_test_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 enabled，供后续业务分支继续处理。
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")


# 业务意图：账户级持久化轮询计划、失败重试状态和 worker 租约。
class AccountQuotaPollState(TimestampMixin, VersionMixin, Base):
    """账户级持久化轮询计划、失败重试状态和 worker 租约。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "account_quota_poll_states"
    # 每个账户每个 scope 只有一个状态行；租约 owner 与过期时间必须成对存在。
    __table_args__ = (
        UniqueConstraint("account_id", "scope_key", name="uq_account_quota_poll_states_account"),
        ForeignKeyConstraint(
            ["account_id", "scope_key"],
            ["provider_accounts.id", "provider_accounts.scope_key"],
            ondelete="CASCADE",
            name="fk_account_quota_poll_states_account_scope",
        ),
        CheckConstraint(SUPPLY_SCOPE_CHECK, name="ck_account_quota_poll_states_scope"),
        CheckConstraint(SUPPLY_SCOPE_OWNER_CHECK, name="ck_account_quota_poll_states_owner"),
        CheckConstraint("consecutive_failures >= 0", name="ck_account_quota_poll_states_failures"),
        CheckConstraint(
            "(lease_owner IS NULL AND lease_expires_at IS NULL) OR "
            "(lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL)",
            name="ck_account_quota_poll_states_lease_pair",
        ),
        Index("ix_account_quota_poll_states_due", "next_poll_at", "lease_expires_at"),
        {"info": {"domain": "supply", "runtime_state": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=True)
    # 调用 mapped_column 获取 scope，供后续业务分支继续处理。
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 account_id，供后续业务分支继续处理。
    account_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 next_poll_at，供后续业务分支继续处理。
    next_poll_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 last_attempt_at，供后续业务分支继续处理。
    last_attempt_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 last_success_at，供后续业务分支继续处理。
    last_success_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 consecutive_failures，供后续业务分支继续处理。
    consecutive_failures: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # 调用 mapped_column 获取 last_error_code，供后续业务分支继续处理。
    last_error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 lease_owner，供后续业务分支继续处理。
    lease_owner: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 lease_expires_at，供后续业务分支继续处理。
    lease_expires_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# 业务意图：直接作用于最新上游窗口投影的安全阈值策略。
class AccountWindowGuardrailPolicy(TimestampMixin, VersionMixin, Base):
    """直接作用于最新上游窗口投影的安全阈值策略。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "account_window_guardrail_policies"
    # 一个账户的每种窗口只有一份护栏；native balance 下限与单位必须同时配置或同时为空。
    __table_args__ = (
        UniqueConstraint("id", "scope_key", name="uq_window_guardrails_id_scope"),
        UniqueConstraint("scope_key", "account_id", "window_type", name="uq_window_guardrails_account"),
        ForeignKeyConstraint(
            ["account_id", "scope_key"],
            ["provider_accounts.id", "provider_accounts.scope_key"],
            name="fk_window_guardrails_account_scope",
        ),
        CheckConstraint(SUPPLY_SCOPE_CHECK, name="ck_window_guardrails_scope"),
        CheckConstraint(SUPPLY_SCOPE_OWNER_CHECK, name="ck_window_guardrails_owner"),
        CheckConstraint(
            "window_type IN ('five_hour','weekly','monthly','balance')",
            name="ck_window_guardrails_type",
        ),
        CheckConstraint(
            "reserve_mode IN ('observed_only','native_balance_only')",
            name="ck_window_guardrails_reserve_mode",
        ),
        CheckConstraint(
            "safety_ratio > 0 AND safety_ratio <= 1",
            name="ck_window_guardrails_safety_ratio",
        ),
        CheckConstraint(
            "(native_balance_floor IS NULL AND native_balance_unit IS NULL) OR "
            "(native_balance_floor IS NOT NULL AND native_balance_floor >= 0 "
            "AND native_balance_unit IS NOT NULL)",
            name="ck_window_guardrails_native_floor",
        ),
        Index("ix_window_guardrails_enabled", "scope_key", "account_id", "enabled"),
        {"info": {"domain": "supply", "uses_latest_projection_only": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=True)
    # 调用 mapped_column 获取 scope，供后续业务分支继续处理。
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 account_id，供后续业务分支继续处理。
    account_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 window_type，供后续业务分支继续处理。
    window_type: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 enabled，供后续业务分支继续处理。
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    # 调用 mapped_column 获取 reserve_mode，供后续业务分支继续处理。
    reserve_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 native_balance_floor，供后续业务分支继续处理。
    native_balance_floor: Mapped[Decimal | None] = mapped_column(AmountType, nullable=True)
    # 调用 mapped_column 获取 native_balance_unit，供后续业务分支继续处理。
    native_balance_unit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 safety_ratio，供后续业务分支继续处理。
    safety_ratio: Mapped[Decimal] = mapped_column(DECIMAL(8, 6), nullable=False)
    # 调用 mapped_column 获取 fallback_only，供后续业务分支继续处理。
    fallback_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    # 调用 mapped_column 获取 configured_at，供后续业务分支继续处理。
    configured_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)


# 业务意图：按治理周期解析的供应商比例硬上限策略版本。
class ProviderUsageCapPolicy(TimestampMixin, VersionMixin, Base):
    """按治理周期解析的供应商比例硬上限策略版本。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "provider_usage_cap_policies"
    # 发布后策略通过 checksum、审批人和发布时间固化；未列出的供应商只能按 deny 处理。
    __table_args__ = (
        UniqueConstraint("enterprise_id", "id", name="uq_provider_cap_policies_enterprise_id"),
        UniqueConstraint(
            "enterprise_id",
            "scope_type",
            "scope_id",
            "version_no",
            name="uq_provider_cap_policies_version",
        ),
        CheckConstraint(
            "scope_type IN ('enterprise','department','access_key')",
            name="provider_cap_policies_scope_type",
        ),
        CheckConstraint("version_no > 0", name="provider_cap_policies_version"),
        CheckConstraint("status IN ('draft','published','retired')", name="provider_cap_policies_status"),
        CheckConstraint("unlisted_provider_mode = 'deny'", name="provider_cap_policies_unlisted_mode"),
        CheckConstraint(
            "(status = 'draft' AND published_at IS NULL) OR "
            "(status IN ('published','retired') AND published_at IS NOT NULL "
            "AND checksum IS NOT NULL AND approved_by_user_id IS NOT NULL)",
            name="provider_cap_policies_publication",
        ),
        Index(
            "ix_provider_cap_policies_resolution",
            "enterprise_id",
            "scope_type",
            "scope_id",
            "status",
            "version_no",
        ),
        {"info": {"domain": "supply", "immutable_after_publish": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 scope_type，供后续业务分支继续处理。
    scope_type: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 scope_id，供后续业务分支继续处理。
    scope_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 version_no，供后续业务分支继续处理。
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    # 调用 mapped_column 获取 effective_from_cycle_key，供后续业务分支继续处理。
    effective_from_cycle_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # 调用 mapped_column 获取 effective_to_cycle_key，供后续业务分支继续处理。
    effective_to_cycle_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # 调用 mapped_column 获取 unlisted_provider_mode，供后续业务分支继续处理。
    unlisted_provider_mode: Mapped[str] = mapped_column(
        String(16), nullable=False, default="deny", server_default="deny"
    )
    # 调用 mapped_column 获取 checksum，供后续业务分支继续处理。
    checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 created_by_user_id，供后续业务分支继续处理。
    created_by_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 调用 mapped_column 获取 approved_by_user_id，供后续业务分支继续处理。
    approved_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    # 调用 mapped_column 获取 published_at，供后续业务分支继续处理。
    published_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# 业务意图：已发布供应商硬上限策略中的一条供应商比例。
class ProviderUsageCapPolicyLine(TimestampMixin, VersionMixin, Base):
    """已发布供应商硬上限策略中的一条供应商比例。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "provider_usage_cap_policy_lines"
    # 同一策略每个供应商只允许一条比例；具体比例范围由数据库限制在 (0, 1]。
    __table_args__ = (
        UniqueConstraint("enterprise_id", "id", name="uq_provider_cap_lines_enterprise_id"),
        UniqueConstraint("policy_id", "provider_id", name="uq_provider_cap_lines_provider"),
        ForeignKeyConstraint(
            ["enterprise_id", "policy_id"],
            ["provider_usage_cap_policies.enterprise_id", "provider_usage_cap_policies.id"],
            name="fk_provider_cap_lines_policy",
        ),
        CheckConstraint("ratio > 0 AND ratio <= 1", name="provider_cap_lines_ratio"),
        Index("ix_provider_cap_lines_policy", "enterprise_id", "policy_id", "provider_id"),
        {"info": {"domain": "supply", "published_sum": "1.000000000000"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 policy_id，供后续业务分支继续处理。
    policy_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 provider_id，供后续业务分支继续处理。
    provider_id: Mapped[int] = mapped_column(Integer, ForeignKey("providers.id"), nullable=False)
    # 调用 mapped_column 获取 ratio，供后续业务分支继续处理。
    ratio: Mapped[Decimal] = mapped_column(DECIMAL(18, 12), nullable=False)


# 业务意图：来自主动刷新或被动响应采样的不可变配额证据。
class AccountQuotaObservation(TimestampMixin, VersionMixin, Base):
    """来自主动刷新或被动响应采样的不可变配额证据。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "account_quota_observations"
    # raw_hash 与抓取时间去重；success 和 error_code 成对约束结果是否成功。
    __table_args__ = (
        UniqueConstraint("id", "scope_key", name="uq_quota_observations_id_scope"),
        UniqueConstraint("scope_key", "account_id", "raw_hash", "fetched_at", name="uq_quota_observation_evidence"),
        ForeignKeyConstraint(
            ["account_id", "scope_key"],
            ["provider_accounts.id", "provider_accounts.scope_key"],
            name="fk_quota_observations_account_scope",
        ),
        CheckConstraint(SUPPLY_SCOPE_CHECK, name="ck_observation_scope"),
        CheckConstraint(SUPPLY_SCOPE_OWNER_CHECK, name="ck_observation_scope_owner"),
        CheckConstraint(WINDOW_SOURCE_CHECK, name="ck_observation_source"),
        CheckConstraint("latency_ms IS NULL OR latency_ms >= 0", name="ck_observation_latency"),
        CheckConstraint(
            "(success = 1 AND error_code IS NULL) OR (success = 0 AND error_code IS NOT NULL)",
            name="ck_observation_result",
        ),
        Index("ix_quota_observation_account_fetched", "account_id", "fetched_at"),
        Index("ix_quota_observation_enterprise_success", "enterprise_id", "success", "fetched_at"),
        {"info": {"domain": "supply", "immutable": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=True)
    # 调用 mapped_column 获取 scope，供后续业务分支继续处理。
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 account_id，供后续业务分支继续处理。
    account_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 source_code，供后续业务分支继续处理。
    source_code: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 fetched_at，供后续业务分支继续处理。
    fetched_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 source，供后续业务分支继续处理。
    source: Mapped[str] = mapped_column(String(24), nullable=False)
    # 调用 mapped_column 获取 raw_hash，供后续业务分支继续处理。
    raw_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 payload_redacted，供后续业务分支继续处理。
    payload_redacted: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 success，供后续业务分支继续处理。
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    # 调用 mapped_column 获取 error_code，供后续业务分支继续处理。
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 latency_ms，供后续业务分支继续处理。
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)


# 业务意图：一个上游原生时间窗口或余额资源的当前投影。
class AccountQuotaWindow(TimestampMixin, VersionMixin, Base):
    """一个上游原生时间窗口或余额资源的当前投影。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "account_quota_windows"
    # 投影保存原生单位和证据质量；非空数值必须满足 limit = used + remaining，过期时间不能早于观测时间。
    __table_args__ = (
        UniqueConstraint("id", "scope_key", name="uq_account_quota_windows_id_scope"),
        UniqueConstraint(
            "scope_key",
            "account_id",
            "window_type",
            "native_resource_code",
            name="uq_account_quota_windows_resource",
        ),
        ForeignKeyConstraint(
            ["account_id", "scope_key"],
            ["provider_accounts.id", "provider_accounts.scope_key"],
            name="fk_account_quota_windows_account_scope",
        ),
        ForeignKeyConstraint(
            ["observation_id", "scope_key"],
            ["account_quota_observations.id", "account_quota_observations.scope_key"],
            name="fk_account_quota_windows_observation_scope",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "reset_count_cycle_id"],
            ["subscription_billing_cycles.enterprise_id", "subscription_billing_cycles.id"],
            name="fk_account_quota_windows_reset_cycle_owner",
        ),
        CheckConstraint(SUPPLY_SCOPE_CHECK, name="ck_account_quota_windows_scope"),
        CheckConstraint(SUPPLY_SCOPE_OWNER_CHECK, name="ck_account_quota_windows_owner"),
        CheckConstraint(
            "window_type IN ('five_hour','weekly','monthly','balance')",
            name="ck_account_quota_windows_type",
        ),
        CheckConstraint(
            "status IN ('available','warning','exhausted','unknown','stale','credential_invalid')",
            name="ck_account_quota_windows_status",
        ),
        CheckConstraint(
            "utilization IS NULL OR (utilization >= 0 AND utilization <= 1)",
            name="ck_account_quota_windows_utilization",
        ),
        CheckConstraint(WINDOW_SOURCE_CHECK, name="ck_account_quota_windows_source"),
        CheckConstraint(WINDOW_QUALITY_CHECK, name="ck_account_quota_windows_quality"),
        CheckConstraint(
            "(limit_value IS NULL OR limit_value >= 0) "
            "AND (used_value IS NULL OR used_value >= 0) "
            "AND (remaining_value IS NULL OR remaining_value >= 0)",
            name="ck_account_quota_windows_values",
        ),
        CheckConstraint(
            "(limit_value IS NULL AND used_value IS NULL AND remaining_value IS NULL) OR unit IS NOT NULL",
            name="ck_account_quota_windows_value_unit",
        ),
        CheckConstraint(
            "unit <> 'percent' OR ((limit_value IS NULL OR limit_value <= 100) "
            "AND (used_value IS NULL OR used_value <= 100) "
            "AND (remaining_value IS NULL OR remaining_value <= 100))",
            name="ck_account_quota_windows_percent",
        ),
        CheckConstraint("stale_at >= observed_at", name="ck_account_quota_windows_stale_order"),
        CheckConstraint(
            "(reset_count_cycle_id IS NULL AND current_cycle_reset_count IS NULL "
            "AND last_reset_marker IS NULL) OR "
            "(window_type = 'weekly' AND reset_count_cycle_id IS NOT NULL "
            "AND current_cycle_reset_count IS NOT NULL AND current_cycle_reset_count >= 0)",
            name="reset_counter",
        ),
        Index(
            "ix_account_quota_windows_schedulable",
            "enterprise_id",
            "status",
            "stale_at",
            "reset_at",
        ),
        {"info": {"domain": "supply", "projection": True, "native_units": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=True)
    # 调用 mapped_column 获取 scope，供后续业务分支继续处理。
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 account_id，供后续业务分支继续处理。
    account_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 observation_id，供后续业务分支继续处理。
    observation_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 window_type，供后续业务分支继续处理。
    window_type: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 native_resource_code，供后续业务分支继续处理。
    native_resource_code: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 limit_value，供后续业务分支继续处理。
    limit_value: Mapped[Decimal | None] = mapped_column(AmountType, nullable=True)
    # 调用 mapped_column 获取 used_value，供后续业务分支继续处理。
    used_value: Mapped[Decimal | None] = mapped_column(AmountType, nullable=True)
    # 调用 mapped_column 获取 remaining_value，供后续业务分支继续处理。
    remaining_value: Mapped[Decimal | None] = mapped_column(AmountType, nullable=True)
    # 调用 mapped_column 获取 utilization，供后续业务分支继续处理。
    utilization: Mapped[Decimal | None] = mapped_column(Numeric(12, 10), nullable=True)
    # 调用 mapped_column 获取 unit，供后续业务分支继续处理。
    unit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 reset_at，供后续业务分支继续处理。
    reset_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 reset_count_cycle_id，供后续业务分支继续处理。
    reset_count_cycle_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 current_cycle_reset_count，供后续业务分支继续处理。
    current_cycle_reset_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 last_reset_marker，供后续业务分支继续处理。
    last_reset_marker: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # 调用 mapped_column 获取 observed_at，供后续业务分支继续处理。
    observed_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 stale_at，供后续业务分支继续处理。
    stale_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 source，供后续业务分支继续处理。
    source: Mapped[str] = mapped_column(String(24), nullable=False)
    # 调用 mapped_column 获取 quality，供后续业务分支继续处理。
    quality: Mapped[str] = mapped_column(String(24), nullable=False)
    # 调用 mapped_column 获取 attributes，供后续业务分支继续处理。
    attributes: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


# 业务意图：一次请求尝试针对适用供应窗口的 QUOTA-EQ 预占记录。
class AccountWindowReservation(TimestampMixin, VersionMixin, Base):
    """一次请求尝试针对适用供应窗口的 QUOTA-EQ 预占记录。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "account_window_reservations"
    # 同一账户、请求尝试和窗口类型只能有一条预占；settlement 后的超额由数据库公式计算。
    __table_args__ = (
        UniqueConstraint("id", "scope_key", name="uq_account_window_reservations_id_scope"),
        UniqueConstraint(
            "scope_key",
            "account_id",
            "request_id",
            "attempt_no",
            "window_type",
            name="uq_account_window_reservations_attempt",
        ),
        ForeignKeyConstraint(
            ["account_id", "scope_key"],
            ["provider_accounts.id", "provider_accounts.scope_key"],
            name="fk_account_window_reservations_account_scope",
        ),
        ForeignKeyConstraint(
            ["policy_id", "scope_key"],
            ["account_window_guardrail_policies.id", "account_window_guardrail_policies.scope_key"],
            name="fk_account_window_reservations_policy_scope",
        ),
        CheckConstraint(SUPPLY_SCOPE_CHECK, name="ck_account_window_reservations_scope"),
        CheckConstraint(SUPPLY_SCOPE_OWNER_CHECK, name="ck_account_window_reservations_owner"),
        CheckConstraint("attempt_no > 0", name="ck_account_window_reservations_attempt_no"),
        CheckConstraint(
            "window_type IN ('five_hour','weekly','monthly','balance')",
            name="ck_account_window_reservations_type",
        ),
        CheckConstraint(
            "estimated_quota_eq >= 0 AND confirmed_quota_eq >= 0 AND overrun_quota_eq >= 0",
            name="ck_account_window_reservations_amounts",
        ),
        CheckConstraint(
            "overrun_quota_eq = GREATEST(confirmed_quota_eq - estimated_quota_eq, 0)",
            name="ck_account_window_reservations_overrun",
        ),
        CheckConstraint(
            "status IN ('reserved','settled','released','expired','late_settled')",
            name="ck_account_window_reservations_status",
        ),
        CheckConstraint("window_ends_at > window_started_at", name="ck_account_window_reservations_interval"),
        Index("ix_account_window_reservations_cleanup", "status", "expires_at", "heartbeat_at", "id"),
        Index(
            "ix_account_window_reservations_account",
            "scope_key",
            "account_id",
            "window_type",
            "status",
        ),
        {"info": {"domain": "supply", "unit": "QUOTA-EQ"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=True)
    # 调用 mapped_column 获取 scope，供后续业务分支继续处理。
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 account_id，供后续业务分支继续处理。
    account_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 policy_id，供后续业务分支继续处理。
    policy_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 policy_version，供后续业务分支继续处理。
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 request_id，供后续业务分支继续处理。
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 attempt_no，供后续业务分支继续处理。
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 window_type，供后续业务分支继续处理。
    window_type: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 estimated_quota_eq，供后续业务分支继续处理。
    estimated_quota_eq: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 confirmed_quota_eq，供后续业务分支继续处理。
    confirmed_quota_eq: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 overrun_quota_eq，供后续业务分支继续处理。
    overrun_quota_eq: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 settlement_quality，供后续业务分支继续处理。
    settlement_quality: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # 调用 mapped_column 获取 window_started_at，供后续业务分支继续处理。
    window_started_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 window_ends_at，供后续业务分支继续处理。
    window_ends_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="reserved")
    # 调用 mapped_column 获取 expires_at，供后续业务分支继续处理。
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 heartbeat_at，供后续业务分支继续处理。
    heartbeat_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 settled_at，供后续业务分支继续处理。
    settled_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 released_at，供后续业务分支继续处理。
    released_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# 业务意图：一次请求尝试针对已解析供应商比例硬上限的预占记录。
class ProviderUsageCapReservation(TimestampMixin, VersionMixin, Base):
    """一次请求尝试针对已解析供应商比例硬上限的预占记录。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "provider_usage_cap_reservations"
    # 快照保存授权时的周期、比例和策略校验值；金额均以 QUOTA-EQ 表示，终态含 late_settled。
    __table_args__ = (
        UniqueConstraint("enterprise_id", "id", name="uq_provider_cap_reservations_enterprise_id"),
        UniqueConstraint(
            "enterprise_id",
            "request_id",
            "attempt_no",
            "provider_id",
            name="uq_provider_cap_reservations_attempt",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "access_key_id"],
            ["access_keys.enterprise_id", "access_keys.id"],
            name="fk_provider_cap_reservations_access_key",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "quota_cycle_id"],
            ["quota_cycles.enterprise_id", "quota_cycles.id"],
            name="fk_provider_cap_reservations_cycle",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "policy_id"],
            ["provider_usage_cap_policies.enterprise_id", "provider_usage_cap_policies.id"],
            name="fk_provider_cap_reservations_policy",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "request_id"],
            ["gateway_requests.enterprise_id", "gateway_requests.request_id"],
            name="fk_provider_cap_reservations_request",
        ),
        CheckConstraint(
            "(policy_mode = 'configured' AND policy_id IS NOT NULL AND policy_checksum IS NOT NULL) OR "
            "(policy_mode = 'default_key_quota' AND policy_id IS NULL AND policy_checksum IS NULL AND ratio_snapshot = 1)",
            name="provider_cap_reservations_policy_mode",
        ),
        CheckConstraint("attempt_no > 0", name="provider_cap_reservations_attempt_no"),
        CheckConstraint("ratio_snapshot > 0 AND ratio_snapshot <= 1", name="provider_cap_reservations_ratio"),
        CheckConstraint(
            "cycle_issued_quota_eq_snapshot >= 0 AND cycle_exemption_quota_eq_snapshot >= 0 "
            "AND cycle_exemption_quota_eq_snapshot <= cycle_issued_quota_eq_snapshot "
            "AND regular_cap_quota_eq_snapshot >= 0 AND effective_cap_quota_eq_snapshot >= 0 "
            "AND authorized_quota_eq >= 0 AND settled_quota_eq >= 0 "
            "AND released_quota_eq >= 0 AND overrun_quota_eq >= 0 "
            "AND candidate_exempt_quota_eq >= 0",
            name="provider_cap_reservations_amounts",
        ),
        CheckConstraint(
            "effective_cap_quota_eq_snapshot >= regular_cap_quota_eq_snapshot",
            name="provider_cap_reservations_effective_cap",
        ),
        CheckConstraint(
            "overrun_quota_eq = GREATEST(settled_quota_eq - authorized_quota_eq, 0)",
            name="provider_cap_reservations_overrun",
        ),
        CheckConstraint(
            "status IN ('reserved','settled','released','late_settled')",
            name="provider_cap_reservations_status",
        ),
        Index(
            "ix_provider_cap_reservations_cycle",
            "enterprise_id",
            "access_key_id",
            "quota_cycle_id",
            "provider_id",
            "status",
        ),
        Index("ix_provider_cap_reservations_cleanup", "status", "expires_at", "id"),
        {"info": {"domain": "supply", "unit": "QUOTA-EQ", "hard_cap": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 access_key_id，供后续业务分支继续处理。
    access_key_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 quota_cycle_id，供后续业务分支继续处理。
    quota_cycle_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 provider_id，供后续业务分支继续处理。
    provider_id: Mapped[int] = mapped_column(Integer, ForeignKey("providers.id"), nullable=False)
    # 调用 mapped_column 获取 request_id，供后续业务分支继续处理。
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 attempt_no，供后续业务分支继续处理。
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 policy_id，供后续业务分支继续处理。
    policy_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 policy_checksum，供后续业务分支继续处理。
    policy_checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 经 mapped_column 取得 policy_mode，供 models 后续步骤使用
    policy_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="configured", server_default="configured")
    # 调用 mapped_column 获取 ratio_snapshot，供后续业务分支继续处理。
    ratio_snapshot: Mapped[Decimal] = mapped_column(DECIMAL(18, 12), nullable=False)
    # 调用 mapped_column 获取 cycle_issued_quota_eq_snapshot，供后续业务分支继续处理。
    cycle_issued_quota_eq_snapshot: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 cycle_exemption_quota_eq_snapshot，供后续业务分支继续处理。
    cycle_exemption_quota_eq_snapshot: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 regular_cap_quota_eq_snapshot，供后续业务分支继续处理。
    regular_cap_quota_eq_snapshot: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 effective_cap_quota_eq_snapshot，供后续业务分支继续处理。
    effective_cap_quota_eq_snapshot: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 authorized_quota_eq，供后续业务分支继续处理。
    authorized_quota_eq: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 settled_quota_eq，供后续业务分支继续处理。
    settled_quota_eq: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 released_quota_eq，供后续业务分支继续处理。
    released_quota_eq: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 overrun_quota_eq，供后续业务分支继续处理。
    overrun_quota_eq: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 candidate_exempt_quota_eq，供后续业务分支继续处理。
    candidate_exempt_quota_eq: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="reserved")
    # 调用 mapped_column 获取 expires_at，供后续业务分支继续处理。
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 settled_at，供后续业务分支继续处理。
    settled_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 released_at，供后续业务分支继续处理。
    released_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# 业务意图：按访问密钥和治理周期可重建的供应商硬上限使用投影。
class ProviderUsageCapProjection(TimestampMixin, VersionMixin, Base):
    """按访问密钥和治理周期可重建的供应商硬上限使用投影。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "provider_usage_cap_projections"
    # 一个 key、周期和 provider 只有一份投影；settled/inflight 与 cap 都以 QUOTA-EQ 累计。
    __table_args__ = (
        CheckConstraint("policy_mode IN ('configured','default_key_quota')", name="provider_cap_projection_policy_mode"),
        UniqueConstraint("enterprise_id", "id", name="uq_provider_cap_projections_enterprise_id"),
        UniqueConstraint(
            "enterprise_id",
            "access_key_id",
            "quota_cycle_id",
            "provider_id",
            name="uq_provider_cap_projections_subject",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "access_key_id"],
            ["access_keys.enterprise_id", "access_keys.id"],
            name="fk_provider_cap_projections_access_key",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "quota_cycle_id"],
            ["quota_cycles.enterprise_id", "quota_cycles.id"],
            name="fk_provider_cap_projections_cycle",
        ),
        CheckConstraint(
            "settled_quota_eq >= 0 AND inflight_quota_eq >= 0 "
            "AND regular_cap_quota_eq >= 0 AND effective_cap_quota_eq >= regular_cap_quota_eq",
            name="provider_cap_projections_amounts",
        ),
        Index(
            "ix_provider_cap_projections_limit",
            "enterprise_id",
            "access_key_id",
            "quota_cycle_id",
            "provider_id",
        ),
        {"info": {"domain": "supply", "projection": True, "unit": "QUOTA-EQ"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 access_key_id，供后续业务分支继续处理。
    access_key_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 quota_cycle_id，供后续业务分支继续处理。
    quota_cycle_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 provider_id，供后续业务分支继续处理。
    provider_id: Mapped[int] = mapped_column(Integer, ForeignKey("providers.id"), nullable=False)
    # 调用 mapped_column 获取 settled_quota_eq，供后续业务分支继续处理。
    settled_quota_eq: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 inflight_quota_eq，供后续业务分支继续处理。
    inflight_quota_eq: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 经 mapped_column 取得 policy_mode，供 models 后续步骤使用
    policy_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="configured", server_default="configured")

    # 调用 mapped_column 获取 regular_cap_quota_eq，供后续业务分支继续处理。
    regular_cap_quota_eq: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 effective_cap_quota_eq，供后续业务分支继续处理。
    effective_cap_quota_eq: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 last_usage_record_id，供后续业务分支继续处理。
    last_usage_record_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("usage_records.id"), nullable=True)
    # 调用 mapped_column 获取 last_reservation_id，供后续业务分支继续处理。
    last_reservation_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("provider_usage_cap_reservations.id"), nullable=True
    )


# 业务意图：跨进程供应商账户并发租约的审计记录。
class AccountLease(TimestampMixin, VersionMixin, Base):
    """跨进程供应商账户并发租约的审计记录。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "account_leases"
    # request_id 与 attempt_no 唯一标识一次尝试；expires_at 必须晚于 acquired_at。
    __table_args__ = (
        UniqueConstraint("scope_key", "request_id", "attempt_no", name="uq_account_lease_attempt"),
        ForeignKeyConstraint(
            ["account_id", "scope_key"],
            ["provider_accounts.id", "provider_accounts.scope_key"],
            name="fk_account_leases_account_scope",
        ),
        CheckConstraint(SUPPLY_SCOPE_CHECK, name="ck_account_leases_scope"),
        CheckConstraint(SUPPLY_SCOPE_OWNER_CHECK, name="ck_account_leases_scope_owner"),
        CheckConstraint("expires_at > acquired_at", name="ck_account_lease_interval"),
        Index("ix_account_leases_account_active", "account_id", "released_at", "expires_at"),
        {"info": {"domain": "supply"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 lease_id，供后续业务分支继续处理。
    lease_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=True)
    # 调用 mapped_column 获取 scope，供后续业务分支继续处理。
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 account_id，供后续业务分支继续处理。
    account_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 request_id，供后续业务分支继续处理。
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 attempt_no，供后续业务分支继续处理。
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 acquired_at，供后续业务分支继续处理。
    acquired_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 expires_at，供后续业务分支继续处理。
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 heartbeat_at，供后续业务分支继续处理。
    heartbeat_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 released_at，供后续业务分支继续处理。
    released_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# 业务意图：会话粘性绑定，但不会绕过账户的硬可调度门槛。
class StickyBinding(TimestampMixin, VersionMixin, Base):
    """会话粘性绑定，但不会绕过账户的硬可调度门槛。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "sticky_bindings"
    # 一个 scope、池和粘性键只有一条绑定；外键级联删除成员时同步移除绑定。
    __table_args__ = (
        UniqueConstraint("scope_key", "pool_id", "sticky_key_hash", name="uq_sticky_binding"),
        ForeignKeyConstraint(
            ["pool_id", "account_id", "scope_key"],
            [
                "account_pool_memberships.pool_id",
                "account_pool_memberships.account_id",
                "account_pool_memberships.scope_key",
            ],
            ondelete="CASCADE",
            name="fk_sticky_bindings_membership_scope",
        ),
        CheckConstraint(SUPPLY_SCOPE_CHECK, name="ck_sticky_bindings_scope"),
        CheckConstraint(SUPPLY_SCOPE_OWNER_CHECK, name="ck_sticky_bindings_scope_owner"),
        CheckConstraint("expires_at > created_at", name="ck_sticky_binding_expiry"),
        Index("ix_sticky_bindings_expiry", "expires_at"),
        {"info": {"domain": "supply"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=True)
    # 调用 mapped_column 获取 scope，供后续业务分支继续处理。
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 pool_id，供后续业务分支继续处理。
    pool_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 sticky_key_hash，供后续业务分支继续处理。
    sticky_key_hash: Mapped[bytes] = mapped_column(VARBINARY(64), nullable=False)
    # 调用 mapped_column 获取 account_id，供后续业务分支继续处理。
    account_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 expires_at，供后续业务分支继续处理。
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)


# 业务意图：本地推理流量的显式目标放行策略。
class LocalInferenceNetworkPolicy(TimestampMixin, VersionMixin, Base):
    """本地推理流量的显式目标放行策略。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "local_inference_network_policies"
    # CIDR、主机、DNS 后缀、端口和 scheme 组成目标白名单，status 控制是否可被账户引用。
    __table_args__ = (
        UniqueConstraint("id", "scope_key", name="uq_local_inference_network_policies_scope"),
        UniqueConstraint("scope_key", "name", name="uq_local_inference_network_policies_name"),
        CheckConstraint(SUPPLY_SCOPE_CHECK, name="ck_local_inference_network_policies_scope"),
        CheckConstraint(
            SUPPLY_SCOPE_OWNER_CHECK,
            name="ck_local_inference_network_policies_scope_owner",
        ),
        CheckConstraint(
            "status IN ('active','disabled')",
            name="ck_local_inference_network_policies_status",
        ),
        Index(
            "ix_local_inference_network_policies_enterprise_status",
            "enterprise_id",
            "status",
        ),
        {"info": {"domain": "supply", "contains_secrets": False}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=True)
    # 调用 mapped_column 获取 scope，供后续业务分支继续处理。
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 name，供后续业务分支继续处理。
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 allowed_cidrs，供后续业务分支继续处理。
    allowed_cidrs: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 allowed_host_patterns，供后续业务分支继续处理。
    allowed_host_patterns: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 allowed_dns_suffixes，供后续业务分支继续处理。
    allowed_dns_suffixes: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 allowed_ports，供后续业务分支继续处理。
    allowed_ports: Mapped[list[int]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 allowed_schemes，供后续业务分支继续处理。
    allowed_schemes: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 allow_loopback，供后续业务分支继续处理。
    allow_loopback: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")


# 业务意图：持久化且可幂等提交的本地模型发现任务。
class LocalInferenceModelSync(TimestampMixin, VersionMixin, Base):
    """持久化且可幂等提交的本地模型发现任务。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "local_inference_model_syncs"
    # idempotency_key 抑制重复排队；claim token 只在 running 状态下与过期时间成对存在。
    __table_args__ = (
        UniqueConstraint("scope_key", "idempotency_key", name="uq_local_inference_model_syncs_idempotency"),
        CheckConstraint(SUPPLY_SCOPE_CHECK, name="ck_local_inference_model_syncs_scope"),
        CheckConstraint(
            SUPPLY_SCOPE_OWNER_CHECK,
            name="ck_local_inference_model_syncs_scope_owner",
        ),
        CheckConstraint(
            "target_type IN ('account','provider','pool')",
            name="ck_local_inference_model_syncs_target",
        ),
        CheckConstraint(
            "status IN ('queued','running','completed','partial','failed')",
            name="ck_local_inference_model_syncs_status",
        ),
        Index("ix_local_inference_model_syncs_queue", "status", "created_at"),
        Index("ix_local_inference_model_syncs_claim", "status", "claim_expires_at"),
        CheckConstraint(
            "(claim_token IS NULL AND claim_expires_at IS NULL) OR "
            "(status = 'running' AND claim_token IS NOT NULL AND claim_expires_at IS NOT NULL)",
            name="local_model_sync_claim_pair",
        ),
        {"info": {"domain": "supply", "contains_secrets": False}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=True)
    # 调用 mapped_column 获取 scope，供后续业务分支继续处理。
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 target_type，供后续业务分支继续处理。
    target_type: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 target_id，供后续业务分支继续处理。
    target_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 requested_by_user_id，供后续业务分支继续处理。
    requested_by_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 调用 mapped_column 获取 idempotency_key，供后续业务分支继续处理。
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued")
    # 调用 mapped_column 获取 claim_token，供后续业务分支继续处理。
    claim_token: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 claim_expires_at，供后续业务分支继续处理。
    claim_expires_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 started_at，供后续业务分支继续处理。
    started_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 finished_at，供后续业务分支继续处理。
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 discovered_count，供后续业务分支继续处理。
    discovered_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # 调用 mapped_column 获取 created_count，供后续业务分支继续处理。
    created_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # 调用 mapped_column 获取 updated_count，供后续业务分支继续处理。
    updated_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # 调用 mapped_column 获取 missing_count，供后续业务分支继续处理。
    missing_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # 调用 mapped_column 获取 failed_count，供后续业务分支继续处理。
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # 调用 mapped_column 获取 unmapped_count，供后续业务分支继续处理。
    unmapped_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # 调用 mapped_column 获取 result_summary，供后续业务分支继续处理。
    result_summary: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 error_code，供后续业务分支继续处理。
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 safe_message，供后续业务分支继续处理。
    safe_message: Mapped[str | None] = mapped_column(String(255), nullable=True)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "AccountLease",
    "AccountPool",
    "AccountPoolMembership",
    "AccountQuotaObservation",
    "AccountQuotaPollState",
    "AccountQuotaWindow",
    "AccountWindowGuardrailPolicy",
    "AccountWindowReservation",
    "LocalInferenceModelSync",
    "LocalInferenceNetworkPolicy",
    "Provider",
    "ProviderAccount",
    "ProviderQuotaSource",
    "ProviderUsageCapPolicy",
    "ProviderUsageCapPolicyLine",
    "ProviderUsageCapProjection",
    "ProviderUsageCapReservation",
    "RoutingPolicy",
    "StickyBinding",
]
