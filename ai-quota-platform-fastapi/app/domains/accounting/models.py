"""Immutable request, provider-attempt, usage, and outbox facts."""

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


# 所有归一化 token 数量都必须非负，UsageRecord 与相关约束复用这一片段。
TOKEN_COLUMNS_NONNEGATIVE = """
input_tokens >= 0
AND output_tokens >= 0
AND cache_read_tokens >= 0
AND cache_creation_tokens >= 0
AND reasoning_tokens >= 0
"""


# GatewayRequest 是一次逻辑请求的准入容器，准入后冻结身份、路由和估值快照。
class GatewayRequest(TimestampMixin, VersionMixin, Base):
    """Logical request with admission identities and policy snapshots frozen."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "gateway_requests"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # request_id 和企业内幂等键共同保证重试不会产生第二个逻辑请求。
        UniqueConstraint("request_id", name="uq_gateway_requests_request_id"),
        UniqueConstraint("enterprise_id", "id", name="uq_gateway_requests_enterprise_id"),
        UniqueConstraint("enterprise_id", "request_id", name="uq_gateway_requests_enterprise_request"),
        UniqueConstraint(
            "enterprise_id",
            "access_key_id",
            "client_type",
            "client_idempotency_key",
            name="uq_gateway_requests_client_idempotency",
        ),
        ForeignKeyConstraint(
            # 复合外键把访问密钥限制在同一企业，避免跨租户引用。
            ["enterprise_id", "access_key_id"],
            ["access_keys.enterprise_id", "access_keys.id"],
            name="fk_gateway_requests_access_key",
        ),
        ForeignKeyConstraint(
            # department/project 作用域均携带 enterprise_id，数据库层再次落实隔离。
            ["enterprise_id", "department_id"],
            ["departments.enterprise_id", "departments.id"],
            name="fk_gateway_requests_department",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "project_id"],
            ["projects.enterprise_id", "projects.id"],
            name="fk_gateway_requests_project",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "project_department_allocation_id"],
            ["project_department_allocations.enterprise_id", "project_department_allocations.id"],
            name="fk_gateway_requests_project_department",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "quota_account_id"],
            ["quota_accounts.enterprise_id", "quota_accounts.id"],
            name="fk_gateway_requests_quota_account",
        ),
        CheckConstraint("accounting_kind = 'usage'", name="gateway_requests_accounting_kind"),
        CheckConstraint(
            "accounting_scope IN ('department','project')",
            name="gateway_requests_accounting_scope",
        ),
        CheckConstraint(
            # accounting_scope 决定 subject 字段的互斥形状，项目必须带分配记录。
            "(accounting_scope = 'department' AND department_id IS NOT NULL "
            "AND project_id IS NULL AND project_department_allocation_id IS NULL) OR "
            "(accounting_scope = 'project' AND department_id IS NULL "
            "AND project_id IS NOT NULL AND project_department_allocation_id IS NOT NULL)",
            name="gateway_requests_scope_subject",
        ),
        CheckConstraint(
            # 状态集合对应准入、上游执行和最终记账的生命周期。
            "status IN ('waiting_quota_cycle','admitted','reserved','upstream_running','accounting_pending',"
            "'accounted','unknown_usage','released','failed')",
            name="gateway_requests_status",
        ),
        CheckConstraint("estimated_quota_eq IS NULL OR estimated_quota_eq >= 0", name="gateway_requests_estimate"),
        CheckConstraint("accumulated_quota_eq >= 0", name="gateway_requests_accumulated"),
        CheckConstraint("billable_attempt_count >= 0", name="gateway_requests_attempt_count"),
        CheckConstraint(
            "admitted_at IS NULL OR admitted_at >= received_at",
            name="gateway_requests_admission_order",
        ),
        CheckConstraint(
            "completed_at IS NULL OR completed_at >= received_at",
            name="gateway_requests_completion_order",
        ),
        CheckConstraint(
            # 一旦离开等待态，准入身份、估值、配额和路由快照必须成套存在。
            "status = 'waiting_quota_cycle' OR (admitted_at IS NOT NULL "
            "AND requested_collection_id IS NOT NULL AND collection_alias_id IS NOT NULL "
            "AND normalized_service_tier IS NOT NULL AND estimate_snapshot IS NOT NULL "
            "AND quota_account_id IS NOT NULL AND routing_policy_id IS NOT NULL "
            "AND routing_policy_version IS NOT NULL AND routing_candidate_snapshot IS NOT NULL)",
            name="gateway_requests_admission_bundle",
        ),
        Index("ix_gateway_requests_enterprise_status", "enterprise_id", "status", "received_at"),
        # Global backlog/recovery scans have no tenant predicate; avoid scanning the tenant-leading index.
        Index("ix_gateway_requests_status_received", "status", "received_at"),
        Index(
            # 常用查询按企业、作用域、请求模型和时间切分，避免扫描跨租户事实。
            "ix_gateway_requests_scope_received",
            "enterprise_id",
            "accounting_scope",
            "department_id",
            "project_id",
            "received_at",
        ),
        Index(
            "ix_gateway_requests_requested_model",
            "enterprise_id",
            "requested_collection_id",
            "received_at",
        ),
        {"info": {"domain": "accounting", "frozen_after_admission": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # request_id 是对外稳定标识，数据库自增 id 只承担内部排序和关联。
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 client_idempotency_key，供后续业务分支继续处理。
    client_idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # 调用 mapped_column 获取 request_payload_hash，供后续业务分支继续处理。
    request_payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 accounting_kind，供后续业务分支继续处理。
    accounting_kind: Mapped[str] = mapped_column(String(16), nullable=False, default="usage")
    # 调用 mapped_column 获取 user_id，供后续业务分支继续处理。
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 调用 mapped_column 获取 user_primary_department_id，供后续业务分支继续处理。
    user_primary_department_id: Mapped[int] = mapped_column(Integer, ForeignKey("departments.id"), nullable=False)
    # 调用 mapped_column 获取 access_key_id，供后续业务分支继续处理。
    access_key_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 accounting_scope，供后续业务分支继续处理。
    accounting_scope: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 department_id，供后续业务分支继续处理。
    department_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 project_id，供后续业务分支继续处理。
    project_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 project_department_allocation_id，供后续业务分支继续处理。
    project_department_allocation_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 scope_snapshot，供后续业务分支继续处理。
    scope_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # 下面的请求身份字段在准入时写入，后续不随用户或目录变化而回算。
    client_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 requested_model_raw，供后续业务分支继续处理。
    requested_model_raw: Mapped[str] = mapped_column(String(255), nullable=False)
    # 调用 mapped_column 获取 requested_collection_id，供后续业务分支继续处理。
    requested_collection_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("model_collections.id"), nullable=True
    )
    # 调用 mapped_column 获取 collection_alias_id，供后续业务分支继续处理。
    collection_alias_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("collection_aliases.id"), nullable=True
    )
    # 调用 mapped_column 获取 normalized_service_tier，供后续业务分支继续处理。
    normalized_service_tier: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # 估值和候选路由快照绑定同一次准入，供重试与审计复现。
    estimate_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 estimated_quota_eq，供后续业务分支继续处理。
    estimated_quota_eq: Mapped[Decimal | None] = mapped_column(AmountType, nullable=True)
    # 调用 mapped_column 获取 routing_policy_id，供后续业务分支继续处理。
    routing_policy_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("routing_policies.id"),
        nullable=True,
    )
    # 调用 mapped_column 获取 routing_policy_version，供后续业务分支继续处理。
    routing_policy_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 routing_candidate_snapshot，供后续业务分支继续处理。
    routing_candidate_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 quota_account_id，供后续业务分支继续处理。
    quota_account_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 stream，供后续业务分支继续处理。
    stream: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    # 调用 mapped_column 获取 accumulated_quota_eq，供后续业务分支继续处理。
    accumulated_quota_eq: Mapped[Decimal] = mapped_column(
        AmountType, nullable=False, default=Decimal("0"), server_default="0"
    )
    # 调用 mapped_column 获取 billable_attempt_count，供后续业务分支继续处理。
    billable_attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # status 与时间戳共同描述请求生命周期，累计金额只允许单调增加。
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="waiting_quota_cycle")
    # 调用 mapped_column 获取 failure_code，供后续业务分支继续处理。
    failure_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 received_at，供后续业务分支继续处理。
    received_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 admitted_at，供后续业务分支继续处理。
    admitted_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 completed_at，供后续业务分支继续处理。
    completed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 accounted_at，供后续业务分支继续处理。
    accounted_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# ProviderAttempt 是可重试的上游边界，保留调度、原始用量和不确定消费证据。
class ProviderAttempt(TimestampMixin, VersionMixin, Base):
    """One durable upstream dispatch boundary and its raw evidence."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "provider_attempts"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # 同一请求的 attempt_no 递增且唯一，所有租户关联都使用复合键。
        UniqueConstraint("enterprise_id", "id", name="uq_provider_attempts_enterprise_id"),
        UniqueConstraint("enterprise_id", "request_id", "attempt_no", name="uq_provider_attempts_request_no"),
        ForeignKeyConstraint(
            ["enterprise_id", "request_id"],
            ["gateway_requests.enterprise_id", "gateway_requests.request_id"],
            name="fk_provider_attempts_request",
        ),
        ForeignKeyConstraint(
            ["provider_id", "provider_scope_key"],
            ["providers.id", "providers.scope_key"],
            name="fk_provider_attempts_provider_scope",
        ),
        ForeignKeyConstraint(
            ["account_id", "account_scope_key"],
            ["provider_accounts.id", "provider_accounts.scope_key"],
            name="fk_provider_attempts_account_scope",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "quota_reservation_id"],
            ["quota_reservations.enterprise_id", "quota_reservations.id"],
            name="fk_provider_attempts_quota_reservation",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "quota_eq_pricing_rule_id"],
            ["quota_eq_pricing_rule_versions.enterprise_id", "quota_eq_pricing_rule_versions.id"],
            name="fk_provider_attempts_pricing_rule",
        ),
        CheckConstraint("attempt_no > 0", name="provider_attempts_attempt_no"),
        CheckConstraint(
            # 状态区分首字节前失败、部分成功、未知用量和可取消阶段。
            "status IN ('prepared','dispatching','succeeded','failed_pre_first_byte',"
            "'failed_post_first_byte','partial','unknown_usage','cancelled')",
            name="provider_attempts_status",
        ),
        CheckConstraint(
            "cost_resolution_status IN ('pending','resolved','missing','not_applicable')",
            name="provider_attempts_cost_resolution",
        ),
        CheckConstraint(
            "usage_quality IS NULL OR usage_quality IN ('exact','estimated','pending','unknown')",
            name="provider_attempts_usage_quality",
        ),
        CheckConstraint(
            "dispatch_started_at IS NULL OR dispatch_started_at >= prepared_at",
            name="provider_attempts_dispatch_order",
        ),
        CheckConstraint(
            "terminal_at IS NULL OR terminal_at >= prepared_at",
            name="provider_attempts_terminal_order",
        ),
        CheckConstraint(
            "unknown_usage_deadline_at IS NULL OR may_have_consumed = 1",
            name="provider_attempts_unknown_deadline",
        ),
        CheckConstraint(
            # pricing bundle 要么整体为空（兼容历史），要么完整绑定预约和规则快照。
            "(quota_reservation_id IS NULL AND quota_eq_pricing_rule_id IS NULL "
            "AND pricing_rule_checksum IS NULL "
            "AND (pricing_snapshot IS NULL OR JSON_TYPE(pricing_snapshot) IN ('NULL','null')) "
            "AND estimated_quota_eq IS NULL) OR "
            "(quota_reservation_id IS NOT NULL AND quota_eq_pricing_rule_id IS NOT NULL "
            "AND pricing_rule_checksum IS NOT NULL AND pricing_snapshot IS NOT NULL "
            "AND JSON_TYPE(pricing_snapshot) NOT IN ('NULL','null') "
            "AND estimated_quota_eq >= 0)",
            name="provider_attempts_pricing_bundle",
        ),
        Index("ix_provider_attempts_request", "enterprise_id", "request_id", "attempt_no"),
        Index("ix_provider_attempts_response", "enterprise_id", "upstream_response_id"),
        Index(
            "ix_provider_attempts_settlement",
            "settlement_status",
            "settlement_next_attempt_at",
            "settlement_lease_until",
        ),
        Index(
            # 未知用量轮询按截止时间和 id 排序，账户状态索引服务于对账查询。
            "ix_provider_attempts_unknown_usage",
            "status",
            "unknown_usage_deadline_at",
            "id",
        ),
        Index("ix_provider_attempts_account_status", "account_id", "status", "prepared_at"),
        # 四档估算按账号和观测区间汇总已发出的尝试，避免扫描账号全部历史。
        Index("ix_provider_attempts_capacity_sample", "enterprise_id", "account_id", "dispatch_started_at"),
        {"info": {"domain": "accounting", "immutable_after_terminal": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 request_id，供后续业务分支继续处理。
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 attempt_no，供后续业务分支继续处理。
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 provider_id，供后续业务分支继续处理。
    provider_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 provider_scope_key，供后续业务分支继续处理。
    provider_scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 account_id，供后续业务分支继续处理。
    account_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 account_scope_key，供后续业务分支继续处理。
    account_scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 provider_model_id，供后续业务分支继续处理。
    provider_model_id: Mapped[int] = mapped_column(Integer, ForeignKey("provider_models.id"), nullable=False)
    # 经 mapped_column 取得 target_pool_id，供 models 后续步骤使用
    target_pool_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("account_pools.id"), nullable=False)
    # 经 mapped_column 取得 route_target_id，供 models 后续步骤使用
    route_target_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # 经 mapped_column 取得 collection_version，供 models 后续步骤使用
    collection_version: Mapped[int] = mapped_column(Integer, nullable=False)
    # 经 mapped_column 取得 account_model_binding_id，供 models 后续步骤使用
    account_model_binding_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("provider_account_models.id"), nullable=False
    )
    # 经 mapped_column 取得 collection_source_id，供 models 后续步骤使用
    collection_source_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("model_collection_sources.id"), nullable=False
    )
    # 经 mapped_column 取得 remote_model_id，供 models 后续步骤使用
    remote_model_id: Mapped[str] = mapped_column(
        String(255).with_variant(String(255, collation="utf8mb4_0900_bin"), "mysql"), nullable=False
    )
    # 调用 mapped_column 获取 served_collection_id，供后续业务分支继续处理。
    served_collection_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("model_collections.id"), nullable=False)
    # 调用 mapped_column 获取 valuation_model_id，供后续业务分支继续处理。
    valuation_model_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("model_collections.id"), nullable=False)
    # Nullable only for immutable pre-S3 history; every newly dispatched attempt
    # is written with the complete route-bound pricing bundle in one transaction.
    quota_reservation_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 quota_eq_pricing_rule_id，供后续业务分支继续处理。
    quota_eq_pricing_rule_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 pricing_rule_checksum，供后续业务分支继续处理。
    pricing_rule_checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 预约、治理规则 checksum 与估值快照必须作为同一 dispatch 契约保存。
    pricing_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 estimated_quota_eq，供后续业务分支继续处理。
    estimated_quota_eq: Mapped[Decimal | None] = mapped_column(AmountType, nullable=True)
    # 调用 mapped_column 获取 upstream_request_id，供后续业务分支继续处理。
    upstream_request_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Responses body ID is distinct from the HTTP request identifier. Historical rows stay NULL.
    upstream_response_id: Mapped[str | None] = mapped_column(
        String(255).with_variant(String(255, collation="utf8mb4_bin"), "mysql"), nullable=True
    )
    # 调用 mapped_column 获取 upstream_reported_model，供后续业务分支继续处理。
    upstream_reported_model: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="prepared")
    # 调用 mapped_column 获取 status_code，供后续业务分支继续处理。
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 latency_ms，供后续业务分支继续处理。
    latency_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 first_byte_received，供后续业务分支继续处理。
    first_byte_received: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    # 调用 mapped_column 获取 raw_input_tokens，供后续业务分支继续处理。
    raw_input_tokens: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 raw_output_tokens，供后续业务分支继续处理。
    raw_output_tokens: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 raw_cache_read_tokens，供后续业务分支继续处理。
    raw_cache_read_tokens: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 raw_cache_creation_tokens，供后续业务分支继续处理。
    raw_cache_creation_tokens: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 raw_reasoning_tokens，供后续业务分支继续处理。
    raw_reasoning_tokens: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 usage_quality，供后续业务分支继续处理。
    usage_quality: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # 原始用量和规范化版本是后续生成 UsageRecord 的唯一证据输入。
    raw_usage_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 raw_usage_hash，供后续业务分支继续处理。
    raw_usage_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 usage_normalization_version，供后续业务分支继续处理。
    usage_normalization_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # 调用 mapped_column 获取 cost_version_id_at_dispatch，供后续业务分支继续处理。
    cost_version_id_at_dispatch: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("provider_account_cost_versions.id"), nullable=True
    )
    # 调用 mapped_column 获取 cost_resolution_status，供后续业务分支继续处理。
    cost_resolution_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    # 调用 mapped_column 获取 may_have_consumed，供后续业务分支继续处理。
    may_have_consumed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    # 调用 mapped_column 获取 reconciliation_required，供后续业务分支继续处理。
    reconciliation_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    # may_have_consumed 与 unknown deadline 支撑上游无响应时的保守对账。
    upstream_idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # 调用 mapped_column 获取 outbound_payload_hash，供后续业务分支继续处理。
    outbound_payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 error_code，供后续业务分支继续处理。
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 error_summary，供后续业务分支继续处理。
    error_summary: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    # 调用 mapped_column 获取 prepared_at，供后续业务分支继续处理。
    prepared_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 dispatch_started_at，供后续业务分支继续处理。
    dispatch_started_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 first_byte_at，供后续业务分支继续处理。
    first_byte_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 unknown_usage_deadline_at，供后续业务分支继续处理。
    unknown_usage_deadline_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 heartbeat_at，供后续业务分支继续处理。
    heartbeat_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 terminal_at，供后续业务分支继续处理。
    terminal_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)

    # Durable normal settlement queue; permanent failures retain the original financial responsibility.
    settlement_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # 经 mapped_column 取得 settlement_attempts，供 models 后续步骤使用
    settlement_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # 经 mapped_column 取得 settlement_next_attempt_at，供 models 后续步骤使用
    settlement_next_attempt_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 经 mapped_column 取得 settlement_lease_until，供 models 后续步骤使用
    settlement_lease_until: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 经 mapped_column 取得 settlement_last_error，供 models 后续步骤使用
    settlement_last_error: Mapped[str | None] = mapped_column(String(255), nullable=True)


# UsageRecord 是不可变的规范化计费事实，纠错通过 reversal/replacement 追加完成。
class UsageRecord(TimestampMixin, VersionMixin, Base):
    """One immutable normalized and QUOTA-EQ-valued provider-attempt fact."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "usage_records"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # fact_key、primary_attempt_key 和纠错引用共同防止重复记账。
        UniqueConstraint("enterprise_id", "id", name="uq_usage_records_enterprise_id"),
        UniqueConstraint("enterprise_id", "fact_key", name="uq_usage_records_fact_key"),
        UniqueConstraint("enterprise_id", "primary_attempt_key", name="uq_usage_records_primary_attempt"),
        UniqueConstraint("enterprise_id", "reversal_of_id", name="uq_usage_records_reversal"),
        UniqueConstraint("enterprise_id", "replacement_of_id", name="uq_usage_records_replacement"),
        ForeignKeyConstraint(
            ["enterprise_id", "request_id"],
            ["gateway_requests.enterprise_id", "gateway_requests.request_id"],
            name="fk_usage_records_request",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "provider_attempt_id"],
            ["provider_attempts.enterprise_id", "provider_attempts.id"],
            name="fk_usage_records_attempt",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "access_key_id"],
            ["access_keys.enterprise_id", "access_keys.id"],
            name="fk_usage_records_access_key",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "department_id"],
            ["departments.enterprise_id", "departments.id"],
            name="fk_usage_records_department",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "project_id"],
            ["projects.enterprise_id", "projects.id"],
            name="fk_usage_records_project",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "project_department_allocation_id"],
            ["project_department_allocations.enterprise_id", "project_department_allocations.id"],
            name="fk_usage_records_project_department",
        ),
        ForeignKeyConstraint(
            ["provider_id", "provider_scope_key"],
            ["providers.id", "providers.scope_key"],
            name="fk_usage_records_provider_scope",
        ),
        ForeignKeyConstraint(
            ["provider_account_id", "account_scope_key"],
            ["provider_accounts.id", "provider_accounts.scope_key"],
            name="fk_usage_records_account_scope",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "quota_reservation_id"],
            ["quota_reservations.enterprise_id", "quota_reservations.id"],
            name="fk_usage_records_quota_reservation",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "reversal_of_id"],
            ["usage_records.enterprise_id", "usage_records.id"],
            name="fk_usage_records_reversal",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "replacement_of_id"],
            ["usage_records.enterprise_id", "usage_records.id"],
            name="fk_usage_records_replacement",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "quota_eq_rate_catalog_id"],
            ["quota_eq_rate_catalogs.enterprise_id", "quota_eq_rate_catalogs.id"],
            name="fk_usage_records_rate_catalog",
        ),
        ForeignKeyConstraint(
            ["enterprise_id", "quota_eq_pricing_rule_id"],
            ["quota_eq_pricing_rule_versions.enterprise_id", "quota_eq_pricing_rule_versions.id"],
            name="fk_usage_records_pricing_rule",
        ),
        CheckConstraint(
            "accounting_kind IN ('usage','reversal','replacement')",
            name="usage_records_accounting_kind",
        ),
        CheckConstraint(
            # accounting_kind 决定 reversal_of/replacement_of 的唯一合法形状。
            "(accounting_kind = 'usage' AND reversal_of_id IS NULL AND replacement_of_id IS NULL) "
            "OR (accounting_kind = 'reversal' AND reversal_of_id IS NOT NULL "
            "AND replacement_of_id IS NULL) OR "
            "(accounting_kind = 'replacement' AND reversal_of_id IS NULL "
            "AND replacement_of_id IS NOT NULL)",
            name="usage_records_correction_shape",
        ),
        CheckConstraint(
            "accounting_scope IN ('department','project')",
            name="usage_records_accounting_scope",
        ),
        CheckConstraint(
            # 部门和项目作用域互斥，项目事实必须保留对应分配快照。
            "(accounting_scope = 'department' AND department_id IS NOT NULL "
            "AND project_id IS NULL AND project_department_allocation_id IS NULL) OR "
            "(accounting_scope = 'project' AND department_id IS NULL "
            "AND project_id IS NOT NULL AND project_department_allocation_id IS NOT NULL)",
            name="usage_records_scope_subject",
        ),
        CheckConstraint(TOKEN_COLUMNS_NONNEGATIVE, name="usage_records_token_quantities"),
        CheckConstraint("request_count >= 0", name="usage_records_request_count"),
        CheckConstraint("quota_eq_amount >= 0", name="usage_records_quota_eq_amount"),
        CheckConstraint(
            # PAYG catalog evidence and subscription evidence share a single frozen pricing contract.
            "quota_eq_pricing_rule_id IS NOT NULL AND governance_pricing_snapshot IS NOT NULL",
            name="usage_records_pricing_source",
        ),
        CheckConstraint("usage_quality IN ('exact','estimated')", name="usage_records_usage_quality"),
        CheckConstraint(
            "evidence_mode IN ('response_usage','vendor_statement','balance_delta','hybrid')",
            name="usage_records_evidence_mode",
        ),
        CheckConstraint(
            "valuation_model_id = requested_collection_id",
            name="usage_records_requested_valuation_identity",
        ),
        CheckConstraint("archive_tier IN ('hot','warm','cold')", name="usage_records_archive_tier"),
        # 企业小时/日聚合按时间和主键分页，避免扫描该企业全部历史。
        Index("ix_usage_records_enterprise_time", "enterprise_id", "accounted_at", "id"),
        Index("ix_usage_records_request", "enterprise_id", "request_id", "accounted_at", "id"),
        Index(
            # 查询索引围绕请求、作用域、估值模型和归档层级组织，均以企业为首键。
            "ix_usage_records_scope_time",
            "enterprise_id",
            "accounting_scope",
            "department_id",
            "project_id",
            "accounted_at",
        ),
        Index(
            "ix_usage_records_valuation_model",
            "enterprise_id",
            "valuation_model_id",
            "accounted_at",
        ),
        Index("ix_usage_records_archive", "archive_tier", "accounted_at", "id"),
        {"info": {"domain": "accounting", "immutable": True, "correction_strategy": "reversal_replacement"}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 request_id，供后续业务分支继续处理。
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 provider_attempt_id，供后续业务分支继续处理。
    provider_attempt_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 accounting_kind，供后续业务分支继续处理。
    accounting_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 primary_attempt_key，供后续业务分支继续处理。
    primary_attempt_key: Mapped[int | None] = mapped_column(
        BigInteger,
        Computed(
            "CASE WHEN accounting_kind = 'usage' THEN provider_attempt_id ELSE NULL END",
            persisted=True,
        ),
        nullable=True,
    )
    # fact_key 是幂等记账身份，纠错事实仍保留自己的不可变 payload hash。
    fact_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 fact_payload_hash，供后续业务分支继续处理。
    fact_payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 reversal_of_id，供后续业务分支继续处理。
    reversal_of_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 replacement_of_id，供后续业务分支继续处理。
    replacement_of_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 correction_group_key，供后续业务分支继续处理。
    correction_group_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # 调用 mapped_column 获取 user_id，供后续业务分支继续处理。
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    # 调用 mapped_column 获取 user_primary_department_id，供后续业务分支继续处理。
    user_primary_department_id: Mapped[int] = mapped_column(Integer, ForeignKey("departments.id"), nullable=False)
    # 调用 mapped_column 获取 access_key_id，供后续业务分支继续处理。
    access_key_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 accounting_scope，供后续业务分支继续处理。
    accounting_scope: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 department_id，供后续业务分支继续处理。
    department_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 project_id，供后续业务分支继续处理。
    project_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 project_department_allocation_id，供后续业务分支继续处理。
    project_department_allocation_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 路由、模型和计费来源快照共同描述事实生成时的完整上下文。
    scope_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 provider_id，供后续业务分支继续处理。
    provider_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 provider_scope_key，供后续业务分支继续处理。
    provider_scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 provider_account_id，供后续业务分支继续处理。
    provider_account_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 account_scope_key，供后续业务分支继续处理。
    account_scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 client_type，供后续业务分支继续处理。
    client_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # 经 mapped_column 取得 target_pool_id，供 models 后续步骤使用
    target_pool_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("account_pools.id"), nullable=False)
    # 经 mapped_column 取得 route_target_id，供 models 后续步骤使用
    route_target_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # 经 mapped_column 取得 collection_version，供 models 后续步骤使用
    collection_version: Mapped[int] = mapped_column(Integer, nullable=False)
    # 经 mapped_column 取得 account_model_binding_id，供 models 后续步骤使用
    account_model_binding_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("provider_account_models.id"), nullable=False
    )
    # 经 mapped_column 取得 remote_model_id，供 models 后续步骤使用
    remote_model_id: Mapped[str] = mapped_column(
        String(255).with_variant(String(255, collation="utf8mb4_0900_bin"), "mysql"), nullable=False
    )
    # 调用 mapped_column 获取 routing_snapshot，供后续业务分支继续处理。
    routing_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 requested_model_raw，供后续业务分支继续处理。
    requested_model_raw: Mapped[str] = mapped_column(String(255), nullable=False)
    # 调用 mapped_column 获取 requested_collection_id，供后续业务分支继续处理。
    requested_collection_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("model_collections.id"), nullable=False)
    # 调用 mapped_column 获取 served_collection_id，供后续业务分支继续处理。
    served_collection_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("model_collections.id"), nullable=False)
    # 调用 mapped_column 获取 valuation_model_id，供后续业务分支继续处理。
    valuation_model_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("model_collections.id"), nullable=False)
    # 调用 mapped_column 获取 normalized_service_tier，供后续业务分支继续处理。
    normalized_service_tier: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 collection_alias_id，供后续业务分支继续处理。
    collection_alias_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("collection_aliases.id"), nullable=False)
    # 调用 mapped_column 获取 quota_eq_rate_catalog_id，供后续业务分支继续处理。
    quota_eq_rate_catalog_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 quota_eq_pricing_rule_id，供后续业务分支继续处理。
    quota_eq_pricing_rule_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 调用 mapped_column 获取 stream，供后续业务分支继续处理。
    stream: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    # 调用 mapped_column 获取 request_count，供后续业务分支继续处理。
    request_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=1, server_default="1")
    # 调用 mapped_column 获取 input_tokens，供后续业务分支继续处理。
    input_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 output_tokens，供后续业务分支继续处理。
    output_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 cache_read_tokens，供后续业务分支继续处理。
    cache_read_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 cache_creation_tokens，供后续业务分支继续处理。
    cache_creation_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 reasoning_tokens，供后续业务分支继续处理。
    reasoning_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 additional_usage，供后续业务分支继续处理。
    additional_usage: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 usage_quality，供后续业务分支继续处理。
    usage_quality: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 evidence_mode，供后续业务分支继续处理。
    evidence_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 evidence_snapshot，供后续业务分支继续处理。
    evidence_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # 金额必须与 normalized_quantity_snapshot 和对应 pricing snapshot 成套保存。
    quota_eq_amount: Mapped[Decimal] = mapped_column(AmountType, nullable=False)
    # 调用 mapped_column 获取 governance_pricing_snapshot，供后续业务分支继续处理。
    governance_pricing_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    # 调用 mapped_column 获取 raw_usage_snapshot，供后续业务分支继续处理。
    raw_usage_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 normalized_quantity_snapshot，供后续业务分支继续处理。
    normalized_quantity_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 usage_normalization_version，供后续业务分支继续处理。
    usage_normalization_version: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 valuation_formula_version，供后续业务分支继续处理。
    valuation_formula_version: Mapped[str] = mapped_column(String(32), nullable=False)
    # quota_reservation_id 连接事实与已扣减的配额保留，accounted_at 记录落账时刻。
    quota_reservation_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 accounted_at，供后续业务分支继续处理。
    accounted_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 archive_tier，供后续业务分支继续处理。
    archive_tier: Mapped[str] = mapped_column(String(16), nullable=False, default="hot", server_default="hot")
    # 调用 mapped_column 获取 archived_at，供后续业务分支继续处理。
    archived_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# OutboxEvent 把事务内事实变化转成可重试发布的事件，身份和 payload 不可变。
class OutboxEvent(TimestampMixin, VersionMixin, Base):
    """Transactional event with immutable identity and mutable delivery state."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "outbox_events"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        # event_id 保证同一事件只创建一次，published_at 只描述投递状态变化。
        UniqueConstraint("event_id", name="uq_outbox_events_event"),
        UniqueConstraint("enterprise_id", "id", name="uq_outbox_events_enterprise_id"),
        CheckConstraint("publish_attempts >= 0", name="outbox_events_publish_attempts"),
        CheckConstraint("payload_version > 0", name="outbox_events_payload_version"),
        CheckConstraint(
            # 发布时间不能早于事件发生时间，避免时间线倒置。
            "published_at IS NULL OR published_at >= occurred_at",
            name="outbox_events_publication_order",
        ),
        # dispatch 索引优先定位未发布且已到 available_at 的事件。
        Index("ix_outbox_events_dispatch", "published_at", "available_at", "id"),
        Index(
            "ix_outbox_events_aggregate",
            "enterprise_id",
            "aggregate_type",
            "aggregate_id",
            "occurred_at",
        ),
        Index(
            "ix_outbox_events_type_occurred",
            "enterprise_id",
            "event_type",
            "occurred_at",
        ),
        {"info": {"domain": "accounting", "immutable_identity_payload": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 event_id，供后续业务分支继续处理。
    event_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False)
    # 调用 mapped_column 获取 aggregate_type，供后续业务分支继续处理。
    aggregate_type: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 aggregate_id，供后续业务分支继续处理。
    aggregate_id: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 aggregate_version，供后续业务分支继续处理。
    aggregate_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 调用 mapped_column 获取 event_type，供后续业务分支继续处理。
    event_type: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 payload_version，供后续业务分支继续处理。
    payload_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    # payload_hash 与 payload_version 让消费者可以校验事件内容和兼容级别。
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 payload，供后续业务分支继续处理。
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 occurred_at，供后续业务分支继续处理。
    occurred_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 available_at，供后续业务分支继续处理。
    available_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 published_at，供后续业务分支继续处理。
    published_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 投递失败只增加尝试次数并记录最后错误，不修改事件身份或 payload。
    publish_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 last_error_code，供后续业务分支继续处理。
    last_error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["GatewayRequest", "OutboxEvent", "ProviderAttempt", "UsageRecord"]
