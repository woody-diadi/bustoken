"""Contract tests for accounting analytics and alerting model metadata."""

# 模块说明：实现 test_analytics_alerting_models 的职责、边界和可观察行为。

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import BigInteger, CheckConstraint, Date, Numeric, UniqueConstraint

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects.mysql import DATETIME

# 复用真实实现 app.domains.alerting，避免在本模块复制其规则
from app.domains.alerting import models as alerting_models

# 复用真实实现 app.domains.analytics，避免在本模块复制其规则
from app.domains.analytics import models as analytics_models

# 复用真实实现 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base


# 准备 ANALYTICS_TABLES，作为当前流程的中间状态或输出数据。
ANALYTICS_TABLES = {
    "usage_hourly",
    "usage_daily",
    "active_subject_daily",
    "account_health_hourly",
    "project_department_daily",
    "aggregation_watermarks",
    "usage_statements",
    "usage_statement_lines",
}
# 准备 ALERTING_TABLES，作为当前流程的中间状态或输出数据。
ALERTING_TABLES = {
    "enterprise_alert_policies",
    "enterprise_alert_recipients",
    "enterprise_alert_events",
    "enterprise_alert_deliveries",
    "enterprise_alert_inbox_items",
}
# 准备 ALL_TABLES，作为当前流程的中间状态或输出数据。
ALL_TABLES = ANALYTICS_TABLES | ALERTING_TABLES

# 准备 USAGE_MEASURE_TABLES，作为当前流程的中间状态或输出数据。
USAGE_MEASURE_TABLES = {
    "usage_hourly",
    "usage_daily",
    "project_department_daily",
    "usage_statements",
    "usage_statement_lines",
}
# 准备 TOKEN_COLUMNS，作为当前流程的中间状态或输出数据。
TOKEN_COLUMNS = {
    "input_tokens",
    "output_tokens",
    "cache_read_tokens",
    "cache_creation_tokens",
    "reasoning_tokens",
    "total_tokens",
}
# 准备 FRESHNESS_TABLES，作为当前流程的中间状态或输出数据。
FRESHNESS_TABLES = ANALYTICS_TABLES


# 业务意图：为测试场景构造 方法 _unique_column_sets 所需的输入、状态或替身。
def _unique_column_sets(table_name: str) -> set[tuple[str, ...]]:
    """为测试场景构造 方法 _unique_column_sets 所需的输入、状态或替身。"""
    # 准备 table，作为当前流程的中间状态或输出数据。
    table = Base.metadata.tables[table_name]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        tuple(column.name for column in constraint.columns)
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }


# 业务意图：为测试场景构造 方法 _check_sql 所需的输入、状态或替身。
def _check_sql(table_name: str) -> str:
    """为测试场景构造 方法 _check_sql 所需的输入、状态或替身。"""
    # 准备 table，作为当前流程的中间状态或输出数据。
    table = Base.metadata.tables[table_name]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return " ".join(
        str(constraint.sqltext) for constraint in table.constraints if isinstance(constraint, CheckConstraint)
    )


# 业务意图：验证 方法 test_terminal_analytics_and_alerting_tables_are_registered 覆盖的业务场景、约束条件和异常边界。
def test_terminal_analytics_and_alerting_tables_are_registered() -> None:
    """验证 方法 test_terminal_analytics_and_alerting_tables_are_registered 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(Base.metadata.tables).issuperset(ALL_TABLES)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(not table_name.startswith("v" + "2_") for table_name in ALL_TABLES)

    # 准备 model_classes，作为当前流程的中间状态或输出数据。
    model_classes = (
        analytics_models.UsageHourly,
        analytics_models.UsageDaily,
        analytics_models.ActiveSubjectDaily,
        analytics_models.AccountHealthHourly,
        analytics_models.ProjectDepartmentDaily,
        analytics_models.AggregationWatermark,
        analytics_models.UsageStatement,
        analytics_models.UsageStatementLine,
        alerting_models.EnterpriseAlertPolicy,
        alerting_models.EnterpriseAlertRecipient,
        alerting_models.EnterpriseAlertEvent,
        alerting_models.EnterpriseAlertDelivery,
        alerting_models.EnterpriseAlertInboxItem,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(issubclass(model, Base) for model in model_classes)


# 业务意图：验证 方法 test_analytics_scope_filter_identity_and_versions_are_uniform 覆盖的业务场景、约束条件和异常边界。
def test_analytics_scope_filter_identity_and_versions_are_uniform() -> None:
    """验证 方法 test_analytics_scope_filter_identity_and_versions_are_uniform 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 identity_columns，作为当前流程的中间状态或输出数据。
    identity_columns = {"enterprise_id", "scope_type", "scope_key", "dimension_hash", "filter_hash", "version"}
    # 遍历 ANALYTICS_TABLES，逐项执行当前集合的处理逻辑。
    for table_name in ANALYTICS_TABLES:
        # 准备 table，作为当前流程的中间状态或输出数据。
        table = Base.metadata.tables[table_name]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert identity_columns.issubset(table.c.keys()), table_name
        # 保证内部不变量成立，避免无效状态继续传播。
        assert table.c.enterprise_id.nullable is False
        # 保证内部不变量成立，避免无效状态继续传播。
        assert table.c.scope_type.nullable is False
        # 保证内部不变量成立，避免无效状态继续传播。
        assert table.c.scope_key.nullable is False
        # 保证内部不变量成立，避免无效状态继续传播。
        assert table.c.dimension_hash.type.length == 32
        # 保证内部不变量成立，避免无效状态继续传播。
        assert table.c.filter_hash.type.length == 32
        # 保证内部不变量成立，避免无效状态继续传播。
        assert table.c.version.nullable is False
        # 保证内部不变量成立，避免无效状态继续传播。
        assert table.c.version.server_default is not None


# 业务意图：验证 方法 test_usage_buckets_and_token_measure_types_are_explicit 覆盖的业务场景、约束条件和异常边界。
def test_usage_buckets_and_token_measure_types_are_explicit() -> None:
    """验证 方法 test_usage_buckets_and_token_measure_types_are_explicit 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 hourly，作为当前流程的中间状态或输出数据。
    hourly = Base.metadata.tables["usage_hourly"]
    # 准备 daily，作为当前流程的中间状态或输出数据。
    daily = Base.metadata.tables["usage_daily"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert isinstance(hourly.c.bucket_start.type, DATETIME)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert isinstance(hourly.c.bucket_end.type, DATETIME)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert isinstance(daily.c.bucket_date.type, Date)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert hourly.info["bucket"] == "hour"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert daily.info["bucket"] == "day"

    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        "enterprise_id",
        "bucket_start",
        "scope_type",
        "scope_key",
        "dimension_hash",
    ) in _unique_column_sets("usage_hourly")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        "enterprise_id",
        "bucket_date",
        "scope_type",
        "scope_key",
        "dimension_hash",
    ) in _unique_column_sets("usage_daily")

    # 遍历 USAGE_MEASURE_TABLES，逐项执行当前集合的处理逻辑。
    for table_name in USAGE_MEASURE_TABLES:
        # 准备 table，作为当前流程的中间状态或输出数据。
        table = Base.metadata.tables[table_name]
        # 遍历 TOKEN_COLUMNS，逐项执行当前集合的处理逻辑。
        for column_name in TOKEN_COLUMNS:
            # 保证内部不变量成立，避免无效状态继续传播。
            assert isinstance(table.c[column_name].type, BigInteger), f"{table_name}.{column_name}"
        # 准备 quota_eq_type，作为当前流程的中间状态或输出数据。
        quota_eq_type = table.c.quota_eq_amount.type
        # 保证内部不变量成立，避免无效状态继续传播。
        assert isinstance(quota_eq_type, Numeric)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (quota_eq_type.precision, quota_eq_type.scale) == (24, 12)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "currency" not in table.c


# 业务意图：验证 方法 test_freshness_watermark_stale_and_quality_are_never_implicit 覆盖的业务场景、约束条件和异常边界。
def test_freshness_watermark_stale_and_quality_are_never_implicit() -> None:
    """验证 方法 test_freshness_watermark_stale_and_quality_are_never_implicit 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 required，作为当前流程的中间状态或输出数据。
    required = {"watermark_at", "data_fresh_until", "is_stale", "data_quality"}
    # 遍历 FRESHNESS_TABLES，逐项执行当前集合的处理逻辑。
    for table_name in FRESHNESS_TABLES:
        # 准备 table，作为当前流程的中间状态或输出数据。
        table = Base.metadata.tables[table_name]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert required.issubset(table.c.keys()), table_name
        # 调用 _check_sql 获取 checks，供后续业务分支继续处理。
        checks = _check_sql(table_name)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "data_fresh_until <= watermark_at" in checks
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "data_quality IN" in checks

    # 遍历 ALL_TABLES，逐项执行当前集合的处理逻辑。
    for table_name in ALL_TABLES:
        # 遍历 Base.metadata.tables[table_name].c，逐项执行当前集合的处理逻辑。
        for column in Base.metadata.tables[table_name].c:
            # 根据 isinstance(column.type, DATETIME) 选择对应业务分支。
            if isinstance(column.type, DATETIME):
                # 保证内部不变量成立，避免无效状态继续传播。
                assert column.type.fsp == 6, f"{table_name}.{column.name}"


# 业务意图：验证 方法 test_project_matrix_active_subject_and_watermark_keys_support_rebuilds 覆盖的业务场景、约束条件和异常边界。
def test_project_matrix_active_subject_and_watermark_keys_support_rebuilds() -> None:
    """验证 方法 test_project_matrix_active_subject_and_watermark_keys_support_rebuilds 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        "enterprise_id",
        "project_id",
        "department_id",
        "bucket_date",
        "dimension_hash",
    ) in _unique_column_sets("project_department_daily")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        "enterprise_id",
        "bucket_date",
        "subject_type",
        "subject_key",
        "dimension_hash",
    ) in _unique_column_sets("active_subject_daily")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        "enterprise_id",
        "aggregate_name",
        "consumer_name",
        "scope_type",
        "scope_key",
        "filter_hash",
    ) in _unique_column_sets("aggregation_watermarks")

    # 准备 watermark，作为当前流程的中间状态或输出数据。
    watermark = Base.metadata.tables["aggregation_watermarks"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"last_event_id", "last_event_occurred_at", "replay_generation"} <= set(watermark.c.keys())


# 业务意图：验证 方法 test_usage_statements_are_internal_traceable_resource_reports_only 覆盖的业务场景、约束条件和异常边界。
def test_usage_statements_are_internal_traceable_resource_reports_only() -> None:
    """验证 方法 test_usage_statements_are_internal_traceable_resource_reports_only 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 statement，作为当前流程的中间状态或输出数据。
    statement = Base.metadata.tables["usage_statements"]
    # 准备 lines，作为当前流程的中间状态或输出数据。
    lines = Base.metadata.tables["usage_statement_lines"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert statement.info["internal_resource_report"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert lines.info["internal_resource_report"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("enterprise_id", "statement_no") in _unique_column_sets("usage_statements")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("statement_id", "line_no") in _unique_column_sets("usage_statement_lines")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("statement_id", "dimension_hash") in _unique_column_sets("usage_statement_lines")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"source_event_watermark", "period_start", "period_end"} <= set(statement.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"source_record_count", "source_trace_hash", "period_start", "period_end"} <= set(lines.c.keys())

    # 准备 forbidden_commercial_fields，作为当前流程的中间状态或输出数据。
    forbidden_commercial_fields = {
        "customer_charge",
        "charge_amount",
        "revenue",
        "receivable",
        "invoice_amount",
        "discount_amount",
        "tax_amount",
        "provider_cost",
        "upstream_cost",
        "gross_margin",
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert forbidden_commercial_fields.isdisjoint(statement.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert forbidden_commercial_fields.isdisjoint(lines.c.keys())


# 业务意图：验证 方法 test_enterprise_alert_events_deduplicate_and_enforce_lifecycle 覆盖的业务场景、约束条件和异常边界。
def test_enterprise_alert_events_deduplicate_and_enforce_lifecycle() -> None:
    """验证 方法 test_enterprise_alert_events_deduplicate_and_enforce_lifecycle 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("enterprise_id", "fingerprint") in _unique_column_sets("enterprise_alert_events")
    # 调用 _check_sql 获取 checks，供后续业务分支继续处理。
    checks = _check_sql("enterprise_alert_events")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "status IN ('open','ack','resolved')" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "status = 'open'" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "status = 'ack'" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "status = 'resolved'" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "acknowledged_at IS NOT NULL" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "resolved_at IS NOT NULL" in checks


# 业务意图：验证 方法 test_enterprise_alert_recipients_and_deliveries_are_user_owned 覆盖的业务场景、约束条件和异常边界。
def test_enterprise_alert_recipients_and_deliveries_are_user_owned() -> None:
    """验证 方法 test_enterprise_alert_recipients_and_deliveries_are_user_owned 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 recipients，作为当前流程的中间状态或输出数据。
    recipients = Base.metadata.tables["enterprise_alert_recipients"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"policy_id", "user_id", "channel_type", "notification_channel_id"} <= set(recipients.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("policy_id", "channel_type", "user_id") in _unique_column_sets("enterprise_alert_recipients")
    # 准备 delivery，作为当前流程的中间状态或输出数据。
    delivery = Base.metadata.tables["enterprise_alert_deliveries"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("enterprise_id", "delivery_key") in _unique_column_sets("enterprise_alert_deliveries")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"status", "attempt_count", "next_attempt_at", "failure_code"} <= set(delivery.c.keys())
    # 调用 _check_sql 获取 delivery_checks，供后续业务分支继续处理。
    delivery_checks = _check_sql("enterprise_alert_deliveries")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "pending" in delivery_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "claimed" in delivery_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "sent" in delivery_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "failed" in delivery_checks
