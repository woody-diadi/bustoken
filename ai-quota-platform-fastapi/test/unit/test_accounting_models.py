"""Schema contracts for canonical rates and immutable accounting facts."""

# 模块说明：实现 test_accounting_models 的职责、边界和可观察行为。

# 装配 Iterable 依赖，使 test_accounting_models 使用标准接口完成其职责
from collections.abc import Iterable

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKeyConstraint,
    Numeric,
    UniqueConstraint,
)

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects.mysql import DATETIME

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import __all__ as accounting_exports

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, OutboxEvent, ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.accounting.pricing_models，避免在本模块复制其规则
from app.domains.accounting.pricing_models import (
    QuotaEqPricingRuleVersion,
)

# 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import (
    ModelCollection,
    ModelCollectionSource,
    CollectionOperation,
    CollectionAlias,
    QuotaEqModelRate,
    QuotaEqRateCatalog,
)

# 复用真实实现 app.domains.accounting.valuation_models，避免在本模块复制其规则
from app.domains.accounting.valuation_models import (
    QuotaEqConversionRateVersion,
    QuotaEqValuationPolicy,
)

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaReservation


# 准备 ACCOUNTING_MODELS，作为当前流程的中间状态或输出数据。
ACCOUNTING_MODELS = (
    ModelCollection,
    CollectionOperation,
    ModelCollectionSource,
    CollectionAlias,
    QuotaEqRateCatalog,
    QuotaEqModelRate,
    QuotaEqPricingRuleVersion,
    QuotaEqValuationPolicy,
    QuotaEqConversionRateVersion,
    GatewayRequest,
    ProviderAttempt,
    UsageRecord,
    OutboxEvent,
)


# 业务意图：JSON null must not count as a second pricing source under MySQL IS NULL checks.
def test_unused_pricing_snapshot_is_sql_null_for_exclusive_source_constraint() -> None:
    """JSON null must not count as a second pricing source under MySQL IS NULL checks."""

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy.dialects.mysql import dialect

    # 验证唯一治理价格证据的不可变 JSON 处理，避免创建事实后被引用方修改。
    # 当前只有治理快照进入不可变 JSON 校验，旧目录快照字段不再存在。
    for field in ("governance_pricing_snapshot",):
        # 调用 bind_processor 获取 processor，供后续业务分支继续处理。
        processor = UsageRecord.__table__.c[field].type.bind_processor(dialect())
        # 保证内部不变量成立，避免无效状态继续传播。
        assert processor(None) is None
        # 保证内部不变量成立，避免无效状态继续传播。
        assert processor({"rule": 1}) is not None


# 业务意图：为测试场景构造 方法 _checks 所需的输入、状态或替身。
def _checks(model) -> str:
    """为测试场景构造 方法 _checks 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return " ".join(
        " ".join(str(constraint.sqltext).split())
        for constraint in model.__table__.constraints
        if isinstance(constraint, CheckConstraint)
    )


# 业务意图：为测试场景构造 方法 _unique_sets 所需的输入、状态或替身。
def _unique_sets(model) -> set[tuple[str, ...]]:
    """为测试场景构造 方法 _unique_sets 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        tuple(constraint.columns.keys())
        for constraint in model.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    }


# 业务意图：为测试场景构造 方法 _foreign_key_sets 所需的输入、状态或替身。
def _foreign_key_sets(model) -> set[tuple[tuple[str, ...], tuple[str, ...]]]:
    """为测试场景构造 方法 _foreign_key_sets 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        (
            tuple(element.parent.name for element in constraint.elements),
            tuple(element.target_fullname for element in constraint.elements),
        )
        for constraint in model.__table__.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    }


# 业务意图：为测试场景构造 方法 _assert_amount_columns 所需的输入、状态或替身。
def _assert_amount_columns(model, names: Iterable[str]) -> None:
    """为测试场景构造 方法 _assert_amount_columns 所需的输入、状态或替身。"""
    # 遍历 names，逐项执行当前集合的处理逻辑。
    for name in names:
        # 准备 column_type，作为当前流程的中间状态或输出数据。
        column_type = model.__table__.c[name].type
        # 保证内部不变量成立，避免无效状态继续传播。
        assert isinstance(column_type, Numeric), f"{model.__tablename__}.{name}"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (column_type.precision, column_type.scale) == (24, 12)


# 业务意图：验证 方法 test_accounting_exports_only_catalog_and_fact_models 覆盖的业务场景、约束条件和异常边界。
def test_accounting_exports_only_catalog_and_fact_models() -> None:
    """验证 方法 test_accounting_exports_only_catalog_and_fact_models 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(accounting_exports) == {model.__name__ for model in ACCOUNTING_MODELS}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {model.__tablename__ for model in ACCOUNTING_MODELS} == {
        "model_collections",
        "collection_operations",
        "model_collection_sources",
        "collection_aliases",
        "quota_eq_rate_catalogs",
        "quota_eq_model_rates",
        "quota_eq_pricing_rule_versions",
        "quota_eq_valuation_policies",
        "quota_eq_conversion_rate_versions",
        "gateway_requests",
        "provider_attempts",
        "usage_records",
        "outbox_events",
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "RateVersion" not in accounting_exports
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "ProviderStatementItem" not in accounting_exports


# 业务意图：验证 方法 test_catalog_models_freeze_alias_dimension_and_publication_contracts 覆盖的业务场景、约束条件和异常边界。
def test_catalog_models_freeze_alias_dimension_and_publication_contracts() -> None:
    """验证 方法 test_catalog_models_freeze_alias_dimension_and_publication_contracts 覆盖的业务场景、约束条件和异常边界。"""
    # 核对 ModelCollection.__table__.info 满足 catalog_models_freeze_alias_dimension_and_publication_contracts 的预期契约
    assert ModelCollection.__table__.info["enterprise_owned"] is True
    # 核对 _unique_sets、ModelCollection 满足 catalog_models_freeze_alias_dimension_and_publication_contracts 的预期契约
    assert ("enterprise_id", "code") in _unique_sets(ModelCollection)
    # 核对 _unique_sets、CollectionAlias 满足 catalog_models_freeze_alias_dimension_and_publication_contracts 的预期契约
    assert ("enterprise_id", "active_alias") in _unique_sets(CollectionAlias)
    # 核对 _foreign_key_sets、CollectionAlias 满足 catalog_models_freeze_alias_dimension_and_publication_contracts 的预期契约
    assert (("enterprise_id", "collection_id"), ("model_collections.enterprise_id", "model_collections.id")) in _foreign_key_sets(CollectionAlias)
    # 核对 _foreign_key_sets、ModelCollectionSource 满足 catalog_models_freeze_alias_dimension_and_publication_contracts 的预期…
    assert (("enterprise_id", "account_model_binding_id"), ("provider_account_models.enterprise_id", "provider_account_models.id")) in _foreign_key_sets(ModelCollectionSource)
    # 核对 _unique_sets、CollectionOperation 满足 catalog_models_freeze_alias_dimension_and_publication_contracts 的预期契约
    assert ("enterprise_id", "idempotency_key") in _unique_sets(CollectionOperation)
    # 核对 _checks、QuotaEqRateCatalog 满足 catalog_models_freeze_alias_dimension_and_publication_contracts 的预期契约
    assert "source_type IN ('official','internal_standard','mixed')" in _checks(QuotaEqRateCatalog)


# 业务意图：验证 方法 test_quota_eq_catalogs_and_rates_are_enterprise_owned 覆盖的业务场景、约束条件和异常边界。
def test_quota_eq_catalogs_and_rates_are_enterprise_owned() -> None:
    """验证 方法 test_quota_eq_catalogs_and_rates_are_enterprise_owned 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert QuotaEqRateCatalog.__table__.c.enterprise_id.nullable is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert QuotaEqModelRate.__table__.c.enterprise_id.nullable is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("enterprise_id", "catalog_code", "version_no") in _unique_sets(QuotaEqRateCatalog)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("enterprise_id", "id") in _unique_sets(QuotaEqRateCatalog)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        ("enterprise_id", "catalog_id"),
        ("quota_eq_rate_catalogs.enterprise_id", "quota_eq_rate_catalogs.id"),
    ) in _foreign_key_sets(QuotaEqModelRate)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        "enterprise_id",
        "catalog_id",
        "collection_id",
        "service_tier",
        "usage_dimension",
    ) in _unique_sets(QuotaEqModelRate)


# 业务意图：验证 方法 test_quota_eq_time_modifiers_are_enterprise_owned_with_frozen_windows 覆盖的业务场景、约束条件和异常边界。


# 业务意图：验证 方法 test_accounting_and_governance_catalog_references_are_tenant_safe 覆盖的业务场景、约束条件和异常边界。
def test_accounting_and_governance_catalog_references_are_tenant_safe() -> None:
    """验证 方法 test_accounting_and_governance_catalog_references_are_tenant_safe 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 expected，作为当前流程的中间状态或输出数据。
    expected = (
        ("enterprise_id", "quota_eq_rate_catalog_id"),
        ("quota_eq_rate_catalogs.enterprise_id", "quota_eq_rate_catalogs.id"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    # 请求不再保存旧单目录引用，所有候选价格应保存在准入快照中。
    assert "quota_eq_rate_catalog_id" not in GatewayRequest.__table__.c
    # 保证内部不变量成立，避免无效状态继续传播。
    assert expected in _foreign_key_sets(UsageRecord)
    # 保证内部不变量成立，避免无效状态继续传播。
    # 预留必须通过企业复合外键关联计费规则，防止跨租户引用。
    assert (
        ("enterprise_id", "pricing_rule_id"),
        ("quota_eq_pricing_rule_versions.enterprise_id", "quota_eq_pricing_rule_versions.id"),
    ) in _foreign_key_sets(QuotaReservation)


# 业务意图：验证 方法 test_quota_eq_rates_store_complete_conversion_provenance 覆盖的业务场景、约束条件和异常边界。


# 业务意图：验证 方法 test_gateway_request_freezes_admission_identity_and_idempotency 覆盖的业务场景、约束条件和异常边界。
def test_gateway_request_freezes_admission_identity_and_idempotency() -> None:
    """验证 方法 test_gateway_request_freezes_admission_identity_and_idempotency 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 table，作为当前流程的中间状态或输出数据。
    table = GatewayRequest.__table__
    # 调用 _checks 获取 checks，供后续业务分支继续处理。
    checks = _checks(GatewayRequest)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        "enterprise_id",
        "access_key_id",
        "client_type",
        "client_idempotency_key",
    ) in _unique_sets(GatewayRequest)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "received_at",
        "admitted_at",
        "requested_collection_id",
        "collection_alias_id",
        "estimate_snapshot",
        "quota_account_id",
    } <= set(table.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "status = 'waiting_quota_cycle' OR" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert table.info["frozen_after_admission"] is True
    # 调用 _assert_amount_columns 完成当前阶段的外部交互或状态处理。
    _assert_amount_columns(GatewayRequest, ("estimated_quota_eq", "accumulated_quota_eq"))


# 业务意图：验证 方法 test_provider_attempt_preserves_raw_evidence_and_dispatch_cost_version 覆盖的业务场景、约束条件和异常边界。
def test_provider_attempt_preserves_raw_evidence_and_dispatch_cost_version() -> None:
    """验证 方法 test_provider_attempt_preserves_raw_evidence_and_dispatch_cost_version 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 table，作为当前流程的中间状态或输出数据。
    table = ProviderAttempt.__table__
    # 调用 _checks 获取 checks，供后续业务分支继续处理。
    checks = _checks(ProviderAttempt)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("enterprise_id", "request_id", "attempt_no") in _unique_sets(ProviderAttempt)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "served_collection_id",
        "valuation_model_id",
        "raw_input_tokens",
        "raw_output_tokens",
        "raw_cache_read_tokens",
        "raw_cache_creation_tokens",
        "raw_reasoning_tokens",
        "raw_usage_snapshot",
        "raw_usage_hash",
        "usage_normalization_version",
        "cost_version_id_at_dispatch",
        "may_have_consumed",
        "unknown_usage_deadline_at",
    } <= set(table.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "unknown_usage" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "may_have_consumed = 1" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert table.info["immutable_after_terminal"] is True
    # 遍历 ('raw_input_tokens', 'raw_output_tokens', 'raw_cache_read_tokens', 'raw…，逐项执行当前集合的处理逻辑。
    for name in (
        "raw_input_tokens",
        "raw_output_tokens",
        "raw_cache_read_tokens",
        "raw_cache_creation_tokens",
        "raw_reasoning_tokens",
    ):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert isinstance(table.c[name].type, BigInteger)


# 业务意图：验证 方法 test_usage_record_is_immutable_reversal_replacement_fact 覆盖的业务场景、约束条件和异常边界。
def test_usage_record_is_immutable_reversal_replacement_fact() -> None:
    """验证 方法 test_usage_record_is_immutable_reversal_replacement_fact 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 table，作为当前流程的中间状态或输出数据。
    table = UsageRecord.__table__
    # 调用 _checks 获取 checks，供后续业务分支继续处理。
    checks = _checks(UsageRecord)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert table.info["immutable"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert table.info["correction_strategy"] == "reversal_replacement"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "reversal_of_id",
        "replacement_of_id",
        "correction_group_key",
        "requested_collection_id",
        "served_collection_id",
        "valuation_model_id",
        "quota_eq_rate_catalog_id",
        "quota_eq_amount",
        # 不可变账务字段包含统一治理证据，不能在事实创建后覆盖价格来源。
        "governance_pricing_snapshot",
        "raw_usage_snapshot",
        "normalized_quantity_snapshot",
        "usage_normalization_version",
        "valuation_formula_version",
        "quota_reservation_id",
    } <= set(table.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"rate_snapshot", "rate_version_id", "input_rate", "output_rate", "supply_type"}.isdisjoint(table.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "valuation_model_id = requested_collection_id" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "accounting_kind = 'usage'" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "accounting_kind = 'reversal'" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "accounting_kind = 'replacement'" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("enterprise_id", "fact_key") in _unique_sets(UsageRecord)
    # 调用 _assert_amount_columns 完成当前阶段的外部交互或状态处理。
    _assert_amount_columns(UsageRecord, ("quota_eq_amount",))

    # 遍历 ('request_count', 'input_tokens', 'output_tokens', 'cache_read_tokens',…，逐项执行当前集合的处理逻辑。
    for name in (
        "request_count",
        "input_tokens",
        "output_tokens",
        "cache_read_tokens",
        "cache_creation_tokens",
        "reasoning_tokens",
    ):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert isinstance(table.c[name].type, BigInteger)


# 业务意图：验证 方法 test_accounting_timestamps_use_mysql_datetime_6 覆盖的业务场景、约束条件和异常边界。
def test_accounting_timestamps_use_mysql_datetime_6() -> None:
    """验证 方法 test_accounting_timestamps_use_mysql_datetime_6 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 timestamp_columns，作为当前流程的中间状态或输出数据。
    timestamp_columns = {
        GatewayRequest: ("received_at", "admitted_at", "completed_at", "accounted_at"),
        ProviderAttempt: ("prepared_at", "dispatch_started_at", "unknown_usage_deadline_at", "terminal_at"),
        UsageRecord: ("accounted_at", "archived_at"),
        OutboxEvent: ("occurred_at", "available_at", "published_at"),
        CollectionAlias: ("created_at", "updated_at"),
        QuotaEqRateCatalog: ("effective_from", "effective_to", "published_at"),
    }
    # 遍历 timestamp_columns.items()，逐项执行当前集合的处理逻辑。
    for model, names in timestamp_columns.items():
        # 遍历 names，逐项执行当前集合的处理逻辑。
        for name in names:
            # 准备 column_type，作为当前流程的中间状态或输出数据。
            column_type = model.__table__.c[name].type
            # 保证内部不变量成立，避免无效状态继续传播。
            assert isinstance(column_type, DATETIME), f"{model.__tablename__}.{name}"
            # 保证内部不变量成立，避免无效状态继续传播。
            assert column_type.fsp == 6


# 业务意图：验证 方法 test_outbox_event_has_stable_immutable_identity 覆盖的业务场景、约束条件和异常边界。
def test_outbox_event_has_stable_immutable_identity() -> None:
    """验证 方法 test_outbox_event_has_stable_immutable_identity 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("event_id",) in _unique_sets(OutboxEvent)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert OutboxEvent.__table__.info["immutable_identity_payload"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"payload_version", "payload_hash", "payload", "aggregate_version"} <= set(OutboxEvent.__table__.c.keys())


def test_original_prices_have_no_manual_quota_eq_or_supplier_child_prices():
    """The schema enforces a single original-price source and removes old storage."""
    # Shared subscription headers survive; supplier-owned PAYG price tables do not.
    assert {"price_amount", "currency", "unit_size"} <= set(QuotaEqModelRate.__table__.c.keys())
    # 核对 QuotaEqModelRate.__table__.c 满足 original_prices_have_no_manual_quota_eq_or_supplier_child_prices 的预期契约
    assert "quota_eq_rate" not in QuotaEqModelRate.__table__.c
    # 核对 QuotaEqPricingRuleVersion.__table__.c 满足 original_prices_have_no_manual_quota_eq_or_supplier_child_prices 的预期契约
    assert "payg_schedule" in QuotaEqPricingRuleVersion.__table__.c
    # 核对 QuotaEqModelRate.metadata.tables 满足 original_prices_have_no_manual_quota_eq_or_supplier_child_prices 的预期契约
    assert "quota_eq_pricing_rule_rate_lines" not in QuotaEqModelRate.metadata.tables
    # 核对 UsageRecord.__table__.c 满足 original_prices_have_no_manual_quota_eq_or_supplier_child_prices 的预期契约
    assert "quota_eq_rate_snapshot" not in UsageRecord.__table__.c
