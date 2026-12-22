"""Shared supply and credential metadata contracts."""

# 模块说明：实现 test_domain_models 的职责、边界和可观察行为。

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import CheckConstraint, Numeric, UniqueConstraint

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# 复用真实实现 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用真实实现 app.domains.credentials，避免在本模块复制其规则
from app.domains.credentials import models as credential_models

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import models as supply_models


# 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
load_domain_models()


# 准备 SUPPLY_AND_CREDENTIAL_TABLES，作为当前流程的中间状态或输出数据。
SUPPLY_AND_CREDENTIAL_TABLES = {
    "providers",
    "account_pools",
    "routing_policies",
    "provider_accounts",
    "credentials",
    "provider_credentials",
    "provider_api_key_credentials",
    "credential_secret_envelopes",
    "account_pool_memberships",
    "provider_quota_sources",
    "account_quota_poll_states",
    "account_window_guardrail_policies",
    "provider_usage_cap_policies",
    "provider_usage_cap_policy_lines",
    "account_quota_observations",
    "account_quota_windows",
    "account_window_reservations",
    "provider_usage_cap_reservations",
    "provider_usage_cap_projections",
    "account_leases",
    "sticky_bindings",
}


# 业务意图：为测试场景构造 方法 _unique_sets 所需的输入、状态或替身。
def _unique_sets(table_name: str) -> set[tuple[str, ...]]:
    """为测试场景构造 方法 _unique_sets 所需的输入、状态或替身。"""
    # 准备 table，作为当前流程的中间状态或输出数据。
    table = Base.metadata.tables[table_name]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        tuple(constraint.columns.keys()) for constraint in table.constraints if isinstance(constraint, UniqueConstraint)
    }


# 业务意图：为测试场景构造 方法 _checks 所需的输入、状态或替身。
def _checks(table_name: str) -> str:
    """为测试场景构造 方法 _checks 所需的输入、状态或替身。"""
    # 准备 table，作为当前流程的中间状态或输出数据。
    table = Base.metadata.tables[table_name]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return " ".join(
        " ".join(str(constraint.sqltext).split())
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    )


# 业务意图：验证 方法 test_single_registry_contains_supply_and_credential_tables 覆盖的业务场景、约束条件和异常边界。
def test_single_registry_contains_supply_and_credential_tables() -> None:
    """验证 方法 test_single_registry_contains_supply_and_credential_tables 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert User.metadata is Base.metadata
    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(Base.metadata.tables) >= SUPPLY_AND_CREDENTIAL_TABLES


# 业务意图：验证 方法 test_slice_models_use_canonical_base_without_extension 覆盖的业务场景、约束条件和异常边界。
def test_slice_models_use_canonical_base_without_extension() -> None:
    """验证 方法 test_slice_models_use_canonical_base_without_extension 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 models，作为当前流程的中间状态或输出数据。
    models = (
        supply_models.Provider,
        supply_models.AccountPool,
        supply_models.RoutingPolicy,
        supply_models.ProviderAccount,
        supply_models.AccountPoolMembership,
        supply_models.ProviderQuotaSource,
        supply_models.AccountQuotaPollState,
        supply_models.AccountWindowGuardrailPolicy,
        supply_models.ProviderUsageCapPolicy,
        supply_models.ProviderUsageCapPolicyLine,
        supply_models.AccountQuotaObservation,
        supply_models.AccountQuotaWindow,
        supply_models.AccountWindowReservation,
        supply_models.ProviderUsageCapReservation,
        supply_models.ProviderUsageCapProjection,
        supply_models.AccountLease,
        supply_models.StickyBinding,
        credential_models.Credential,
        credential_models.ProviderCredential,
        credential_models.ProviderApiKeyCredential,
        credential_models.CredentialSecretEnvelope,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(issubclass(model, Base) for model in models)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(not model.__table__.info.get("extend_existing") for model in models)


# 业务意图：验证 方法 test_new_supply_amounts_use_decimal_24_12 覆盖的业务场景、约束条件和异常边界。
def test_new_supply_amounts_use_decimal_24_12() -> None:
    """验证 方法 test_new_supply_amounts_use_decimal_24_12 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 amount_columns，作为当前流程的中间状态或输出数据。
    amount_columns = {
        ("account_window_reservations", "estimated_quota_eq"),
        ("account_window_reservations", "confirmed_quota_eq"),
        ("account_window_reservations", "overrun_quota_eq"),
        ("provider_usage_cap_reservations", "authorized_quota_eq"),
        ("provider_usage_cap_reservations", "settled_quota_eq"),
        ("provider_usage_cap_projections", "effective_cap_quota_eq"),
    }
    # 遍历 amount_columns，逐项执行当前集合的处理逻辑。
    for table_name, column_name in amount_columns:
        # 准备 column_type，作为当前流程的中间状态或输出数据。
        column_type = Base.metadata.tables[table_name].c[column_name].type
        # 保证内部不变量成立，避免无效状态继续传播。
        assert isinstance(column_type, Numeric)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (column_type.precision, column_type.scale) == (24, 12)


# 业务意图：验证 方法 test_provider_control_plane_has_public_config_only 覆盖的业务场景、约束条件和异常边界。
def test_provider_control_plane_has_public_config_only() -> None:
    """验证 方法 test_provider_control_plane_has_public_config_only 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 set 获取 provider_columns，供后续业务分支继续处理。
    provider_columns = set(Base.metadata.tables["providers"].c.keys())
    # 调用 set 获取 account_columns，供后续业务分支继续处理。
    account_columns = set(Base.metadata.tables["provider_accounts"].c.keys())

    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"scope", "scope_key", "provider_type", "adapter_config", "status"} <= provider_columns
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "availability_mode",
        "credential_id",
        "auth_scheme",
        "system_zero_cost_approved_by_user_id",
        "unknown_usage_sla_seconds",
    } <= account_columns
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "api_key",
        "api_key_encrypted",
        "access_token",
        "refresh_token",
        "billing_mode",
        "total_quota",
        "used_quota",
    }.isdisjoint(provider_columns | account_columns)


# 业务意图：验证 方法 test_secret_payload_exists_only_in_versioned_envelope 覆盖的业务场景、约束条件和异常边界。
def test_secret_payload_exists_only_in_versioned_envelope() -> None:
    """验证 方法 test_secret_payload_exists_only_in_versioned_envelope 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 set 获取 envelope_columns，供后续业务分支继续处理。
    envelope_columns = set(Base.metadata.tables["credential_secret_envelopes"].c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "credential_id",
        "secret_purpose",
        "encryption_version",
        "algorithm",
        "key_provider",
        "key_id",
        "ciphertext",
        "nonce",
        "wrapped_dek",
        "aad_version",
        "aad_digest",
        "fingerprint_key_id",
        "secret_fingerprint",
    } <= envelope_columns
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("credential_id", "secret_purpose") in _unique_sets("credential_secret_envelopes")

    # 准备 forbidden_secret_columns，作为当前流程的中间状态或输出数据。
    forbidden_secret_columns = {
        "api_key",
        "api_key_encrypted",
        "access_token",
        "refresh_token",
        "id_token",
        "client_secret",
        "ciphertext",
        "wrapped_dek",
    }
    # 遍历 ('credentials', 'providers', 'provider_accounts', 'provider_credentials…，逐项执行当前集合的处理逻辑。
    for table_name in (
        "credentials",
        "providers",
        "provider_accounts",
        "provider_credentials",
        "provider_api_key_credentials",
    ):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert forbidden_secret_columns.isdisjoint(Base.metadata.tables[table_name].c.keys())


# 业务意图：验证 方法 test_idempotency_and_state_machine_constraints_are_explicit 覆盖的业务场景、约束条件和异常边界。
def test_idempotency_and_state_machine_constraints_are_explicit() -> None:
    """验证 方法 test_idempotency_and_state_machine_constraints_are_explicit 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        "scope_key",
        "account_id",
        "request_id",
        "attempt_no",
        "window_type",
    ) in _unique_sets("account_window_reservations")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("scope_key", "request_id", "attempt_no") in _unique_sets("account_leases")

    # 调用 _checks 获取 guardrail_checks，供后续业务分支继续处理。
    guardrail_checks = _checks("account_window_guardrail_policies")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "reserve_mode" in guardrail_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "safety_ratio" in guardrail_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "fallback_only" in Base.metadata.tables["account_window_guardrail_policies"].c

    # 调用 _checks 获取 envelope_checks，供后续业务分支继续处理。
    envelope_checks = _checks("credential_secret_envelopes")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "AES-256-GCM" in envelope_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "OCTET_LENGTH(aad_digest) = 32" in envelope_checks
