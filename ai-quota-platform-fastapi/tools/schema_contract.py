"""Static contract checks for the MySQL release baseline."""

# 模块说明：实现 schema_contract 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Path 依赖，使 schema_contract 使用标准接口完成其职责
from pathlib import Path

# 装配 re 依赖，使 schema_contract 使用标准接口完成其职责
import re

# 装配 sys 依赖，使 schema_contract 使用标准接口完成其职责
import sys


# 准备 PROJECT_ROOT，作为当前流程的中间状态或输出数据。
PROJECT_ROOT = Path(__file__).resolve().parents[1]
# 根据 str(PROJECT_ROOT) not in sys.path 选择对应业务分支。
if str(PROJECT_ROOT) not in sys.path:
    # 调用 insert 完成当前阶段的外部交互或状态处理。
    sys.path.insert(0, str(PROJECT_ROOT))

# 复用共享边界 tools.quota_eq_be00_contract，避免在本模块复制其规则
from tools.quota_eq_be00_contract import (  # noqa: E402, I001
    DELETE_TABLE_DECISIONS,
    EXCLUDED_TARGET_TABLES,
    LEGACY_FIELD_DECISIONS,
    TARGET_SCHEMA_CONTRACTS,
)

# 准备 FULL_DDL，作为当前流程的中间状态或输出数据。
FULL_DDL = PROJECT_ROOT / "docs/sql/full/initial_schema.sql"
# 准备 PRODUCTION_SEED，作为当前流程的中间状态或输出数据。
PRODUCTION_SEED = PROJECT_ROOT / "docs/sql/seed/seed_data_full.sql"
# 准备 INCREMENTAL_DIR，作为当前流程的中间状态或输出数据。
INCREMENTAL_DIR = PROJECT_ROOT / "docs/sql/incremental"

# 准备 REMOVED_DOMAIN_TABLES，作为当前流程的中间状态或输出数据。
REMOVED_DOMAIN_TABLES = {
    "canonical_models",
    "canonical_model_billing_profiles",
    "canonical_model_billing_dimensions",
    "model_aliases",
    # 1.12.3 统一模型用量计费，原生次数与积分账本不再存在。
    "credit_subscription_usage_events",
    "request_subscription_usage_events",
    "account_quota_window_epochs",
    "account_window_capacity_estimates",
    "account_window_capacity_valuations",
    "provider_credit_balance_projections",
    "provider_credit_consumption_entries",
    "provider_credit_cost_allocations",
    "provider_credit_products",
    "provider_credit_purchase_lots",
}

# 准备 REQUIRED_DOMAIN_TABLES，作为当前流程的中间状态或输出数据。
REQUIRED_DOMAIN_TABLES = {
    "access_key_issuances",
    "access_keys",
    "account_health_hourly",
    "account_leases",
    "account_pool_memberships",
    "account_pools",
    "account_quota_observations",
    "account_quota_poll_states",
    "account_quota_windows",
    "account_window_guardrail_policies",
    "account_window_reservations",
    "active_subject_daily",
    "aggregation_watermarks",
    "approval_records",
    "approval_requests",
    "approval_template_steps",
    "approval_templates",
    "archive_manifests",
    "audit_chain_heads",
    "audit_compliance_report_jobs",
    "audit_integrity_verification_runs",
    "audit_logs",
    "audit_logs_archive",
    "audit_outbox_events",
    "background_task_runs",
    "brand_assets",
    "brand_profile_versions",
    "brand_profiles",
    "enterprise_brand_domains",
    "model_collections",
    "model_collection_sources",
    "cel_rules",
    "content_detection_rules",
    "content_safety_policies",
    "content_safety_provider_configs",
    "content_validation_events",
    "content_event_chain_heads",
    "content_review_calls",
    "request_audit_entries",
    "request_audit_events",
    "credential_secret_envelopes",
    "credentials",
    "departments",
    "employee_oauth_identities",
    "enterprise_alert_deliveries",
    "enterprise_alert_events",
    "enterprise_alert_inbox_items",
    "enterprise_alert_policies",
    "enterprise_alert_recipients",
    "delivery_tests",
    "enterprise_fx_rate_versions",
    "enterprises",
    "export_schedules",
    "financial_budget_periods",
    "gateway_requests",
    "ip_whitelist",
    # 部署授权行不进入种子；结构检查覆盖完整签名文件的持久化载体。
    "licensing_installations",
    "masking_rules",
    "collection_aliases",
    "collection_operations",
    "models_dev_import_receipts",
    "local_inference_model_syncs",
    "local_inference_network_policies",
    "notification_channels",
    "oa_configs",
    "oa_offboard_logs",
    "operation_reason_codes",
    "outbox_events",
    "project_department_allocations",
    "project_department_daily",
    "project_quota_closure_lines",
    "project_quota_closures",
    "projects",
    "provider_account_cost_rate_lines",
    "provider_account_cost_versions",
    "provider_account_models",
    "provider_accounts",
    "provider_api_key_credentials",
    "provider_attempts",
    "provider_configuration_drafts",
    "provider_configuration_operations",
    # 企业供应商 message 映射是独立控制面表，必须参与启动和发布结构检查。
    "provider_error_mappings",
    "provider_credentials",
    "provider_models",
    "provider_quota_sources",
    "provider_statement_items",
    "provider_usage_cap_policies",
    "provider_usage_cap_policy_lines",
    "provider_usage_cap_projections",
    "provider_usage_cap_reservations",
    "providers",
    "provider_subscription_product_versions",
    "provider_subscription_products",
    "quota_accounts",
    "quota_assessment_exemption_allocations",
    "quota_balance_projections",
    "quota_cycle_policies",
    "quota_cycle_waiting_requests",
    "quota_cycles",
    "quota_ledger_entries",
    "quota_reservation_events",
    "quota_reservations",
    "quota_transactions",
    "reconciliation_batches",
    "reconciliation_matches",
    "request_cost_projections",
    "roles",
    "routing_policies",
    "sso_configs",
    "sticky_bindings",
    "subscription_billing_cycles",
    # 容量观测和四档结果独立于请求扣额账本。
    "subscription_capacity_cycles",
    "subscription_capacity_estimates",
    "subscription_cost_periods",
    "sla_operation_jobs",
    "token_blacklist",
    "usage_cost_entries",
    "usage_cost_projections",
    "usage_daily",
    "usage_hourly",
    "usage_record_archives",
    "usage_records",
    "usage_statement_lines",
    "usage_statements",
    "quota_eq_model_rates",
    "quota_eq_conversion_rate_versions",
    "quota_eq_rate_catalogs",
    "quota_eq_pricing_rule_versions",
    "quota_eq_valuation_policies",
    "user_preferences",
    "users",
}

# 准备 FORBIDDEN_LEGACY_TABLES，作为当前流程的中间状态或输出数据。
FORBIDDEN_LEGACY_TABLES = {
    # PAYG now shares original prices and stores supplier calendars in immutable headers.
    "quota_eq_pricing_rule_rate_lines",
    "quota_eq_pricing_rule_time_modifiers",
    "quota_eq_rate_time_modifiers",

    # 未接入业务的结构只保留在历史升级夹具，禁止重新进入建库交付。
    "agent_identities",
    "credential_key_registry",
    "reconciliation_watermarks",
    "system_configs",
    "global_rules",
    "masking_rule_files",
    "rate_limit_logs",
    "brand_configs",
    "subscription_pools",
    "pool_members",
    "quotas",
    "usage_logs",
    "usage_logs_archive",
    "monthly_budgets",
    "monthly_bills",
    "bill_details",
    "billing_scripts",
    "cost_allocations",
    "quota_limits",
    "quota_limit_events",
    "quota_reset_logs",
    "report_schedules",
    "alert_events",
    "alert_rules",
    "metric_snapshots",
    "notification_deliveries",
    "webhook_configs",
    *DELETE_TABLE_DECISIONS,
    *EXCLUDED_TARGET_TABLES,
    *REMOVED_DOMAIN_TABLES,
}

# 准备 TARGET_TABLE_REQUIRED_COLUMNS，作为当前流程的中间状态或输出数据。
TARGET_TABLE_REQUIRED_COLUMNS = {
    contract.table: frozenset(contract.required_columns) for contract in TARGET_SCHEMA_CONTRACTS
}
# 经 frozenset 取得 TARGET_TABLE_REQUIRED_COLUMNS['models_dev_import_recei…，供 schema_contract 后续步骤使用
TARGET_TABLE_REQUIRED_COLUMNS["models_dev_import_receipts"] = frozenset({
    "id", "enterprise_id", "preview_token", "actor_user_id", "payload", "created_at",
})
# 推进 TARGET_TABLE_REQUIRED_COLUMNS['quota_eq_pricing_rule_v… 的累计状态，让后续判定包含本轮处理结果
TARGET_TABLE_REQUIRED_COLUMNS["quota_eq_pricing_rule_versions"] |= {"tier_pricing"}

# 准备 FORBIDDEN_TABLE_COLUMNS，作为当前流程的中间状态或输出数据。
FORBIDDEN_TABLE_COLUMNS = {
    table: frozenset(column for column, decision in decisions.items() if decision.action == "delete")
    for table, decisions in LEGACY_FIELD_DECISIONS.items()
}

# 准备 FORBIDDEN_COLUMN_TOKENS，作为当前流程的中间状态或输出数据。
FORBIDDEN_COLUMN_TOKENS = {
    "api_key_encrypted",
    "billing_mode",
    "cost_center_code",
    "estimated_quota",
    "used_quota",
    "customer_charge",
    "client_secret_encrypted",
    "config_encrypted",
    "gross_margin",
    "hmac_secret",
    "tax_amount",
}

# 准备 FORBIDDEN_SECRET_COLUMNS，作为当前流程的中间状态或输出数据。
FORBIDDEN_SECRET_COLUMNS = {
    "access_token_encrypted",
    "api_key_encrypted",
    "client_secret_encrypted",
    "config_encrypted",
    "hmac_secret",
    "id_token_encrypted",
    "refresh_token_encrypted",
    "smtp_password",
}

# 准备 REQUIRED_MONEY_COLUMNS，作为当前流程的中间状态或输出数据。
REQUIRED_MONEY_COLUMNS = {
    # 估算输入与结果和账本使用同等 Decimal 精度。
    ("subscription_capacity_cycles", "baseline_remaining"),
    ("subscription_capacity_cycles", "total_native"),
    ("subscription_capacity_cycles", "last_remaining"),
    ("subscription_capacity_estimates", "consumed_fraction"),
    ("subscription_capacity_estimates", "sample_native"),
    ("subscription_capacity_estimates", "sample_quota_eq"),
    ("subscription_capacity_estimates", "estimated_total_quota_eq"),

    ("account_window_reservations", "confirmed_quota_eq"),
    ("account_window_reservations", "estimated_quota_eq"),
    ("account_window_reservations", "overrun_quota_eq"),
    ("enterprise_fx_rate_versions", "rate"),
    ("financial_budget_periods", "planned_amount"),
    # OA 审计金额必须与回收账本使用相同的 DECIMAL(24,12)。
    ("oa_offboard_logs", "released_quota"),
    ("provider_account_cost_rate_lines", "settlement_unit_rate"),
    ("provider_account_cost_rate_lines", "unit_size"),
    ("provider_account_cost_versions", "minimum_charge"),
    ("provider_account_cost_versions", "subscription_fee_amount"),
    ("provider_subscription_product_versions", "subscription_amount"),
    ("quota_eq_conversion_rate_versions", "rate"),
    ("quota_eq_pricing_rule_versions", "absolute_tolerance"),
    ("quota_eq_pricing_rule_versions", "minimum_native_charge"),
    ("quota_eq_pricing_rule_versions", "native_to_quota_eq_rate"),
    ("quota_eq_pricing_rule_versions", "upstream_billing_multiplier"),
    ("provider_usage_cap_projections", "effective_cap_quota_eq"),
    ("provider_usage_cap_projections", "inflight_quota_eq"),
    ("provider_usage_cap_projections", "regular_cap_quota_eq"),
    ("provider_usage_cap_projections", "settled_quota_eq"),
    ("provider_usage_cap_reservations", "authorized_quota_eq"),
    ("provider_usage_cap_reservations", "overrun_quota_eq"),
    ("provider_usage_cap_reservations", "released_quota_eq"),
    ("provider_usage_cap_reservations", "settled_quota_eq"),
    ("quota_assessment_exemption_allocations", "allocated_exempt_quota_eq"),
    ("quota_assessment_exemption_allocations", "candidate_exempt_quota_eq"),
    ("quota_balance_projections", "available_quota_eq"),
    ("quota_balance_projections", "credited_quota_eq"),
    ("quota_balance_projections", "debited_quota_eq"),
    ("quota_balance_projections", "reserved_quota_eq"),
    ("quota_cycle_policies", "allocation_quota_eq"),
    ("quota_cycles", "reservation_liability_quota_eq"),
    ("quota_ledger_entries", "quota_eq_amount"),
    ("quota_reservation_events", "reserved_delta_quota_eq"),
    ("quota_reservation_events", "settled_delta_quota_eq"),
    ("quota_reservations", "authorized_quota_eq"),
    ("quota_reservations", "estimated_quota_eq"),
    ("quota_reservations", "remaining_reserved_quota_eq"),
    ("quota_reservations", "settled_quota_eq"),
    ("quota_transactions", "quota_eq_amount"),
    ("request_cost_projections", "recognized_base_cost"),
    ("request_cost_projections", "statement_confirmed_base_cost"),
    ("subscription_billing_cycles", "allocated_base_cost"),
    ("subscription_billing_cycles", "base_fee_amount"),
    ("subscription_billing_cycles", "fx_rate_to_base"),
    ("subscription_billing_cycles", "idle_base_cost"),
    ("subscription_billing_cycles", "original_fee_amount"),
    ("subscription_billing_cycles", "total_usage_quota_eq"),
    ("subscription_cost_periods", "allocated_base_cost"),
    ("subscription_cost_periods", "idle_base_cost"),
    ("subscription_cost_periods", "recognition_base_amount"),
    ("subscription_cost_periods", "total_usage_quota_eq"),
    ("usage_cost_entries", "base_amount"),
    ("usage_cost_entries", "settlement_amount"),
    ("usage_cost_entries", "quota_eq_amount"),
    ("usage_cost_projections", "recognized_base_cost"),
    ("usage_cost_projections", "statement_confirmed_base_cost"),
    ("usage_records", "quota_eq_amount"),
    # 原价金额属于高精度计费字段，发布结构必须维持统一 DECIMAL 精度。
    ("quota_eq_model_rates", "price_amount"),
}

# 准备 NON_FINANCIAL_FLOAT_COLUMNS，作为当前流程的中间状态或输出数据。
NON_FINANCIAL_FLOAT_COLUMNS = {
    ("content_safety_policies", "llm_temperature"),
}

# 调用 compile 获取 CREATE_TABLE_RE，供后续业务分支继续处理。
CREATE_TABLE_RE = re.compile(
    r"CREATE\s+TABLE\s+`?(?P<name>[A-Za-z0-9_]+)`?\s*"
    r"\((?P<body>[^;]*)\)\s*[^;]*?\bENGINE=",
    re.IGNORECASE | re.DOTALL,
)
# 准备 COLUMN_RE_TEMPLATE，作为当前流程的中间状态或输出数据。
COLUMN_RE_TEMPLATE = (
    r"(?:`{column}`|(?<![A-Za-z0-9_]){column})\s+"
    r"(?P<type>[A-Z]+(?:\(\d+(?:,\s*\d+)?\))?)"
)


# 业务意图：为维护工具提供 方法 _table_bodies 的输入处理、校验或结果生成。
def _table_bodies(sql: str) -> dict[str, str]:
    """为维护工具提供 方法 _table_bodies 的输入处理、校验或结果生成。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {match.group("name"): match.group("body") for match in CREATE_TABLE_RE.finditer(sql)}


# 业务意图：为维护工具提供 方法 _column_type 的输入处理、校验或结果生成。
def _column_type(body: str, column: str) -> str | None:
    """为维护工具提供 方法 _column_type 的输入处理、校验或结果生成。"""
    # 调用 search 获取 match，供后续业务分支继续处理。
    match = re.search(COLUMN_RE_TEMPLATE.format(column=re.escape(column)), body, re.IGNORECASE)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return match.group("type").upper().replace(" ", "") if match else None


# 业务意图：校验 方法 validate_schema 负责的输入或发布约束，并在不满足时报告失败。
def validate_schema() -> list[str]:
    """校验 方法 validate_schema 负责的输入或发布约束，并在不满足时报告失败。"""
    # 准备 errors，作为当前流程的中间状态或输出数据。
    errors: list[str] = []
    # 遍历 (FULL_DDL, PRODUCTION_SEED)，逐项执行当前集合的处理逻辑。
    for path in (FULL_DDL, PRODUCTION_SEED):
        # 根据 not path.exists() 选择对应业务分支。
        if not path.exists():
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(f"missing release artifact: {path.relative_to(PROJECT_ROOT)}")
    # 根据 errors 选择对应业务分支。
    if errors:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return errors

    # 调用 read_text 获取 sql，供后续业务分支继续处理。
    sql = FULL_DDL.read_text(encoding="utf-8")
    # 调用 _table_bodies 获取 bodies，供后续业务分支继续处理。
    bodies = _table_bodies(sql)
    # 调用 set 获取 tables，供后续业务分支继续处理。
    tables = set(bodies)
    # 调用 sorted 获取 missing，供后续业务分支继续处理。
    missing = sorted(REQUIRED_DOMAIN_TABLES - tables)
    # 调用 sorted 获取 unexpected，供后续业务分支继续处理。
    unexpected = sorted(tables - REQUIRED_DOMAIN_TABLES)
    # 调用 sorted 获取 forbidden，供后续业务分支继续处理。
    forbidden = sorted(FORBIDDEN_LEGACY_TABLES & tables)
    # 根据 missing 选择对应业务分支。
    if missing:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append(f"DDL misses required tables: {missing}")
    # 根据 unexpected 选择对应业务分支。
    if unexpected:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append(f"DDL contains tables outside the frozen baseline: {unexpected}")
    # 根据 forbidden 选择对应业务分支。
    if forbidden:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append(f"DDL contains forbidden legacy tables: {forbidden}")
    # 根据 'alembic_version' in tables 选择对应业务分支。
    if "alembic_version" in tables:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append("DDL must not contain Alembic bookkeeping")

    # 根据 re.search('CREATE\\s+TABLE\\s+IF\\s+NOT\\s+EXISTS', sql, re.IGNORECASE) 选择对应业务分支。
    if re.search(r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS", sql, re.IGNORECASE):
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append("DDL must fail on a non-empty schema; IF NOT EXISTS is forbidden")
    # 根据 re.search('(?m)^\\s*DROP\\s+TABLE', sql, re.IGNORECASE) 选择对应业务分支。
    if re.search(r"(?m)^\s*DROP\s+TABLE", sql, re.IGNORECASE):
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append("DDL must not hide drift with DROP TABLE")
    # 根据 re.search('(?m)^\\s*ALTER\\s+TABLE', sql, re.IGNORECASE) 选择对应业务分支。
    if re.search(r"(?m)^\s*ALTER\s+TABLE", sql, re.IGNORECASE):
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append("DDL must create every foreign key inline; ALTER TABLE is forbidden")
    # 根据 'requires an empty schema' not in sql 选择对应业务分支。
    if "requires an empty schema" not in sql:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append("DDL has no empty-schema guard")
    # 根据 'CREATE DATABASE' not in sql or 'USE `tokenplatform`' not in sql 选择对应业务分支。
    if "CREATE DATABASE" not in sql or "USE `tokenplatform`" not in sql:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append("DDL must be a complete install script for tokenplatform")

    # 遍历 sorted(FORBIDDEN_COLUMN_TOKENS)，逐项执行当前集合的处理逻辑。
    for token in sorted(FORBIDDEN_COLUMN_TOKENS):
        # 根据 any((re.search(f'(?m)^\\s*`?{re.escape(token)}`?\\s+', body, re.IGNORECASE) for t… 选择对应业务分支。
        if any(
            re.search(rf"(?m)^\s*`?{re.escape(token)}`?\s+", body, re.IGNORECASE)
            for table, body in bodies.items()
            if table in REQUIRED_DOMAIN_TABLES
        ):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(f"DDL contains forbidden legacy/commercial column: {token}")

    # 1.12.5 追加价格导入回执，保持当前已审核的新增/重建表契约数量。
    if len(TARGET_TABLE_REQUIRED_COLUMNS) != 40:
        # 通过 errors.append 维护 validate_schema 的阶段集合，使后续成员处理基于最新状态
        errors.append(
            "target table contract must contain exactly 40 collection-era add/rebuild tables, "
            f"found {len(TARGET_TABLE_REQUIRED_COLUMNS)}"
        )
    # 遍历 sorted(TARGET_TABLE_REQUIRED_COLUMNS.items())，逐项执行当前集合的处理逻辑。
    for table, required_columns in sorted(TARGET_TABLE_REQUIRED_COLUMNS.items()):
        # 调用 get 获取 body，供后续业务分支继续处理。
        body = bodies.get(table)
        # 根据 body is None 选择对应业务分支。
        if body is None:
            # 根据当前条件调整循环控制流。
            continue
        # 调用 sorted 获取 missing_columns，供后续业务分支继续处理。
        missing_columns = sorted(column for column in required_columns if _column_type(body, column) is None)
        # 根据 missing_columns 选择对应业务分支。
        if missing_columns:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(f"{table} misses target columns: {missing_columns}")

    # 遍历 sorted(FORBIDDEN_TABLE_COLUMNS.items())，逐项执行当前集合的处理逻辑。
    for table, forbidden_columns in sorted(FORBIDDEN_TABLE_COLUMNS.items()):
        # 调用 get 获取 body，供后续业务分支继续处理。
        body = bodies.get(table)
        # 根据 body is None 选择对应业务分支。
        if body is None:
            # 根据当前条件调整循环控制流。
            continue
        # 调用 sorted 获取 present_columns，供后续业务分支继续处理。
        present_columns = sorted(column for column in forbidden_columns if _column_type(body, column) is not None)
        # 根据 present_columns 选择对应业务分支。
        if present_columns:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(f"{table} retains forbidden legacy columns: {present_columns}")

    # 遍历 sorted(FORBIDDEN_SECRET_COLUMNS)，逐项执行当前集合的处理逻辑。
    for token in sorted(FORBIDDEN_SECRET_COLUMNS):
        # 根据 any((re.search(f'(?m)^\\s*`?{re.escape(token)}`?\\s+', body, re.IGNORECASE) for b… 选择对应业务分支。
        if any(re.search(rf"(?m)^\s*`?{re.escape(token)}`?\s+", body, re.IGNORECASE) for body in bodies.values()):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(f"DDL contains a forbidden legacy secret column: {token}")

    # 遍历 sorted(REQUIRED_DOMAIN_TABLES & tables)，逐项执行当前集合的处理逻辑。
    for table in sorted(REQUIRED_DOMAIN_TABLES & tables):
        # 遍历 re.finditer('(?m)^\\s*`?([A-Za-z0-9_]+)`?\\s+(FLOAT|DOUBLE|REAL)\\b', b…，逐项执行当前集合的处理逻辑。
        for match in re.finditer(
            r"(?m)^\s*`?([A-Za-z0-9_]+)`?\s+(FLOAT|DOUBLE|REAL)\b",
            bodies[table],
            re.IGNORECASE,
        ):
            # 调用 group 获取 column，供后续业务分支继续处理。
            column = match.group(1)
            # 根据 (table, column) not in NON_FINANCIAL_FLOAT_COLUMNS 选择对应业务分支。
            if (table, column) not in NON_FINANCIAL_FLOAT_COLUMNS:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                errors.append(f"domain table contains floating-point column: {table}.{column}")

    # 遍历 sorted(REQUIRED_MONEY_COLUMNS)，逐项执行当前集合的处理逻辑。
    for table, column in sorted(REQUIRED_MONEY_COLUMNS):
        # 调用 get 获取 body，供后续业务分支继续处理。
        body = bodies.get(table)
        # 根据 body is None 选择对应业务分支。
        if body is None:
            # 根据当前条件调整循环控制流。
            continue
        # 调用 _column_type 获取 actual，供后续业务分支继续处理。
        actual = _column_type(body, column)
        # 根据 actual != 'DECIMAL(24,12)' 选择对应业务分支。
        if actual != "DECIMAL(24,12)":
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(f"{table}.{column} must be DECIMAL(24,12), found {actual}")

    # 遍历 bodies.items()，逐项执行当前集合的处理逻辑。
    for table, body in bodies.items():
        # 遍历 re.finditer('(?m)^\\s*`?([A-Za-z0-9_]+_(?:at|from|until))`?\\s+([A-Z]+(…，逐项执行当前集合的处理逻辑。
        for match in re.finditer(
            r"(?m)^\s*`?([A-Za-z0-9_]+_(?:at|from|until))`?\s+"
            r"([A-Z]+(?:\(\d+\))?)",
            body,
            re.IGNORECASE,
        ):
            # 准备 (column, actual)，作为当前流程的中间状态或输出数据。
            column, actual = match.group(1), match.group(2).upper()
            # 根据 actual.startswith(('DATE', 'TIME')) and actual not in {'DATETIME(6)', 'DATE'} 选择对应业务分支。
            if actual.startswith(("DATE", "TIME")) and actual not in {"DATETIME(6)", "DATE"}:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                errors.append(f"{table}.{column} must use UTC DATETIME(6) or an explicit DATE, found {actual}")

    # 准备 incremental_files，作为当前流程的中间状态或输出数据。
    incremental_files = sorted(INCREMENTAL_DIR.glob("*.sql")) if INCREMENTAL_DIR.exists() else []
    # 根据 incremental_files 选择对应业务分支。
    if incremental_files:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append("historical incremental SQL remains: " + ", ".join(path.name for path in incremental_files))
    # 调用 sorted 获取 old_full，供后续业务分支继续处理。
    old_full = sorted(path.name for path in FULL_DDL.parent.glob("*.sql") if path.name != FULL_DDL.name)
    # 根据 old_full 选择对应业务分支。
    if old_full:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append(f"historical full SQL remains in release directory: {old_full}")

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return errors


# 业务意图：执行 方法 main 对应的维护工具入口，处理输入并报告结果。
def main() -> int:
    """执行 方法 main 对应的维护工具入口，处理输入并报告结果。"""
    # 调用 validate_schema 获取 errors，供后续业务分支继续处理。
    errors = validate_schema()
    # 根据 errors 选择对应业务分支。
    if errors:
        # 调用 print 完成当前阶段的外部交互或状态处理。
        print("\n".join(errors))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return 1
    # 调用 print 完成当前阶段的外部交互或状态处理。
    print(f"Schema contract passed ({len(REQUIRED_DOMAIN_TABLES)} required domain tables)")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return 0


# 根据 __name__ == '__main__' 选择对应业务分支。
if __name__ == "__main__":
    # 显式终止当前流程并向上层传递可识别的错误。
    raise SystemExit(main())
