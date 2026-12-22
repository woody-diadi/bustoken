"""Schema contracts for raw supply windows, guardrails, and provider caps."""

# 模块说明：实现 test_supply_models 的职责、边界和可观察行为。

# 装配 Iterable 依赖，使 test_supply_models 使用标准接口完成其职责
from collections.abc import Iterable

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import (
    CheckConstraint,
    ForeignKeyConstraint,
    Numeric,
    UniqueConstraint,
)

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import __all__ as supply_exports

# 新规则表同样属于供给域统一导出，不能成为模型注册盲区。
from app.domains.supply.error_mapping_models import ProviderErrorMapping

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    AccountLease,
    AccountPool,
    AccountPoolMembership,
    AccountQuotaObservation,
    AccountQuotaPollState,
    AccountQuotaWindow,
    AccountWindowGuardrailPolicy,
    AccountWindowReservation,
    LocalInferenceModelSync,
    LocalInferenceNetworkPolicy,
    Provider,
    ProviderAccount,
    ProviderQuotaSource,
    ProviderUsageCapPolicy,
    ProviderUsageCapPolicyLine,
    ProviderUsageCapProjection,
    ProviderUsageCapReservation,
    RoutingPolicy,
    StickyBinding,
)

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel

# 复用真实实现 app.domains.supply.subscription_models，避免在本模块复制其规则
from app.domains.supply.subscription_models import (
    ProviderSubscriptionProduct,
    ProviderSubscriptionProductVersion,
)

# 复用真实实现 app.domains.supply.workspace_models，避免在本模块复制其规则
from app.domains.supply.workspace_models import ProviderConfigurationDraft, ProviderConfigurationOperation


# 准备 SUPPLY_MODELS，作为当前流程的中间状态或输出数据。
SUPPLY_MODELS = (
    ProviderConfigurationDraft,
    ProviderConfigurationOperation,
    ProviderErrorMapping,
    Provider,
    AccountPool,
    RoutingPolicy,
    ProviderAccount,
    AccountPoolMembership,
    ProviderQuotaSource,
    AccountQuotaPollState,
    AccountWindowGuardrailPolicy,
    ProviderUsageCapPolicy,
    ProviderUsageCapPolicyLine,
    AccountQuotaObservation,
    AccountQuotaWindow,
    AccountWindowReservation,
    LocalInferenceModelSync,
    LocalInferenceNetworkPolicy,
    ProviderUsageCapReservation,
    ProviderUsageCapProjection,
    AccountLease,
    StickyBinding,
    ProviderModel,
    ProviderAccountModel,
    ProviderSubscriptionProduct,
    ProviderSubscriptionProductVersion,
)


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


# 业务意图：验证 方法 test_supply_exports_and_tables_have_no_entitlement_families 覆盖的业务场景、约束条件和异常边界。
def test_supply_exports_and_tables_have_no_entitlement_families() -> None:
    """验证 方法 test_supply_exports_and_tables_have_no_entitlement_families 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 expected_names，作为当前流程的中间状态或输出数据。
    expected_names = {model.__name__ for model in SUPPLY_MODELS}
    # 准备 expected_tables，作为当前流程的中间状态或输出数据。
    expected_tables = {model.__tablename__ for model in SUPPLY_MODELS}

    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(supply_exports) == expected_names
    # 保证内部不变量成立，避免无效状态继续传播。
    assert expected_tables == {
        "providers",
        "provider_configuration_drafts",
        "provider_configuration_operations",
        "provider_error_mappings",
        "account_pools",
        "routing_policies",
        "provider_accounts",
        "account_pool_memberships",
        "provider_quota_sources",
        "account_quota_poll_states",
        "account_window_guardrail_policies",
        "provider_usage_cap_policies",
        "provider_usage_cap_policy_lines",
        "account_quota_observations",
        "account_quota_windows",
        "account_window_reservations",
        "local_inference_model_syncs",
        "local_inference_network_policies",
        "provider_usage_cap_reservations",
        "provider_usage_cap_projections",
        "account_leases",
        "sticky_bindings",
        "provider_models",
        "provider_account_models",
        "provider_subscription_products",
        "provider_subscription_product_versions",
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not any("Entitlement" in name or "CapacityProjection" in name for name in supply_exports)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "AccountWindowLimitPolicy" not in supply_exports


# Catalog aggregation cannot authorize a collection; account bindings carry tenant/provider constraints.
def test_provider_catalog_does_not_authorize_collection_identity() -> None:
    """Account capability ownership cannot be inferred from a shared catalog name."""
    # Neither global nor collection identity belongs on the supplier display catalog.
    assert "canonical_model_id" not in ProviderModel.__table__.c
    # 核对 ProviderModel.__table__.c 满足 provider_catalog_does_not_authorize_collection_identity 的预期契约
    assert "collection_id" not in ProviderModel.__table__.c
    # A binding must belong to both the real account's tenant and its provider/model.
    pairs = {tuple((element.parent.name, element.target_fullname) for element in constraint.elements)
             for constraint in ProviderAccountModel.__table__.foreign_key_constraints}
    # 核对 pairs 满足 provider_catalog_does_not_authorize_collection_identity 的预期契约
    assert (("provider_account_id", "provider_accounts.id"),
            ("enterprise_id", "provider_accounts.enterprise_id")) in pairs
    # 核对 pairs 满足 provider_catalog_does_not_authorize_collection_identity 的预期契约
    assert (("provider_model_id", "provider_models.id"),
            ("provider_id", "provider_models.provider_id")) in pairs


# 业务意图：验证 方法 test_supply_scope_and_secrets_contract_is_explicit 覆盖的业务场景、约束条件和异常边界。
def test_supply_scope_and_secrets_contract_is_explicit() -> None:
    """验证 方法 test_supply_scope_and_secrets_contract_is_explicit 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _checks 获取 provider_checks，供后续业务分支继续处理。
    provider_checks = _checks(Provider)
    # 调用 _checks 获取 account_checks，供后续业务分支继续处理。
    account_checks = _checks(ProviderAccount)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert "scope IN ('system','enterprise')" not in provider_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert Provider.__table__.c.enterprise_id.nullable is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "scope = 'enterprise'" in provider_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "system_zero_cost_approved_by_user_id" in account_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "system_zero_cost_approved_at" in account_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "system_zero_cost_reason" in account_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "system_zero_cost_purpose" in account_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert Provider.__table__.info["contains_secrets"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ProviderAccount.__table__.info["contains_secrets"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "api_key",
        "api_key_encrypted",
        "access_token",
        "refresh_token",
        "billing_mode",
        "total_quota",
        "used_quota",
    }.isdisjoint(ProviderAccount.__table__.c.keys())


# 业务意图：验证 方法 test_raw_windows_have_s7_counter_without_inferred_capacity_authority 覆盖的业务场景、约束条件和异常边界。
def test_raw_windows_have_s7_counter_without_inferred_capacity_authority() -> None:
    """验证 方法 test_raw_windows_have_s7_counter_without_inferred_capacity_authority 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 set 获取 window_columns，供后续业务分支继续处理。
    window_columns = set(AccountQuotaWindow.__table__.c.keys())
    # 调用 set 获取 guardrail_columns，供后续业务分支继续处理。
    guardrail_columns = set(AccountWindowGuardrailPolicy.__table__.c.keys())

    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"native_resource_code", "reset_at", "utilization", "remaining_value"} <= window_columns
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"reset_count_cycle_id", "current_cycle_reset_count", "last_reset_marker"} <= window_columns
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "epoch_id",
        "capacity_estimate_id",
        "reset_detected_at",
        "boundary_change_reason",
    }.isdisjoint(window_columns)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"reserve_mode", "safety_ratio", "native_balance_floor", "native_balance_unit"} <= guardrail_columns
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "pinned_capacity_estimate_id",
        "minimum_confidence_score",
        "reset_rule",
    }.isdisjoint(guardrail_columns)
    # 调用 _assert_amount_columns 完成当前阶段的外部交互或状态处理。
    _assert_amount_columns(AccountWindowGuardrailPolicy, ("native_balance_floor",))


# 业务意图：验证 方法 test_window_reservation_is_attempt_idempotent_and_quota_eq_valued 覆盖的业务场景、约束条件和异常边界。
def test_window_reservation_is_attempt_idempotent_and_quota_eq_valued() -> None:
    """验证 方法 test_window_reservation_is_attempt_idempotent_and_quota_eq_valued 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 table，作为当前流程的中间状态或输出数据。
    table = AccountWindowReservation.__table__
    # 调用 _checks 获取 checks，供后续业务分支继续处理。
    checks = _checks(AccountWindowReservation)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("scope_key", "account_id", "request_id", "attempt_no", "window_type") in _unique_sets(
        AccountWindowReservation
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "native_resource_code" not in table.c
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "overrun_quota_eq = GREATEST(confirmed_quota_eq - estimated_quota_eq, 0)" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "settlement_quality" in table.c
    # 保证内部不变量成立，避免无效状态继续传播。
    assert AccountWindowReservation.__table__.info["unit"] == "QUOTA-EQ"
    # 调用 _assert_amount_columns 完成当前阶段的外部交互或状态处理。
    _assert_amount_columns(
        AccountWindowReservation,
        ("estimated_quota_eq", "confirmed_quota_eq", "overrun_quota_eq"),
    )


# 业务意图：验证 方法 test_provider_cap_policy_ratio_and_reservation_are_hard_guards 覆盖的业务场景、约束条件和异常边界。
def test_provider_cap_policy_ratio_and_reservation_are_hard_guards() -> None:
    """验证 方法 test_provider_cap_policy_ratio_and_reservation_are_hard_guards 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _checks 获取 policy_checks，供后续业务分支继续处理。
    policy_checks = _checks(ProviderUsageCapPolicy)
    # 调用 _checks 获取 reservation_checks，供后续业务分支继续处理。
    reservation_checks = _checks(ProviderUsageCapReservation)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert "unlisted_provider_mode" in ProviderUsageCapPolicy.__table__.c
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "ratio" in ProviderUsageCapPolicyLine.__table__.c
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "ratio_snapshot > 0 AND ratio_snapshot <= 1" in reservation_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "effective_cap_quota_eq_snapshot >= regular_cap_quota_eq_snapshot" in reservation_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "overrun_quota_eq = GREATEST(settled_quota_eq - authorized_quota_eq, 0)" in reservation_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ProviderUsageCapPolicy.__table__.info["immutable_after_publish"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ProviderUsageCapReservation.__table__.info["hard_cap"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ProviderUsageCapProjection.__table__.info["projection"] is True
    # 调用 _assert_amount_columns 完成当前阶段的外部交互或状态处理。
    _assert_amount_columns(
        ProviderUsageCapReservation,
        (
            "authorized_quota_eq",
            "settled_quota_eq",
            "released_quota_eq",
            "overrun_quota_eq",
            "candidate_exempt_quota_eq",
        ),
    )
    # 调用 _assert_amount_columns 完成当前阶段的外部交互或状态处理。
    _assert_amount_columns(
        ProviderUsageCapProjection,
        ("settled_quota_eq", "inflight_quota_eq", "regular_cap_quota_eq", "effective_cap_quota_eq"),
    )
    # Policy revision and line ratio are separate required guards; either alone is insufficient.
    assert "version_no > 0" in policy_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "ratio > 0 AND ratio <= 1" in _checks(ProviderUsageCapPolicyLine)


# 业务意图：验证 方法 test_supply_runtime_tables_keep_attempt_and_lease_identity 覆盖的业务场景、约束条件和异常边界。
def test_supply_runtime_tables_keep_attempt_and_lease_identity() -> None:
    """验证 方法 test_supply_runtime_tables_keep_attempt_and_lease_identity 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("scope_key", "request_id", "attempt_no") in _unique_sets(AccountLease)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        "scope_key",
        "account_id",
        "request_id",
        "attempt_no",
        "window_type",
    ) in _unique_sets(AccountWindowReservation)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("scope_key", "pool_id", "sticky_key_hash") in _unique_sets(StickyBinding)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "expires_at > acquired_at" in _checks(AccountLease)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "expires_at > created_at" in _checks(StickyBinding)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"credential_id", "auth_scheme", "quota_source_id", "unknown_usage_sla_seconds"} <= set(
        ProviderAccount.__table__.c.keys()
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("account_id", "scope_key") in _unique_sets(AccountQuotaPollState)
