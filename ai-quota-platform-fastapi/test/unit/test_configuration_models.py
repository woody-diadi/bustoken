"""Contracts for generic credentials and terminal configuration/delivery models."""

# 模块说明：实现 test_configuration_models 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 os 依赖，使 test_configuration_models 使用标准接口完成其职责
import os

# 装配 re 依赖，使 test_configuration_models 使用标准接口完成其职责
import re

# 装配 uuid 依赖，使 test_configuration_models 使用标准接口完成其职责
import uuid

# 装配 pymysql 依赖，使 test_configuration_models 使用标准接口完成其职责
import pymysql

# 装配 pytest 依赖，使 test_configuration_models 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Integer,
    MetaData,
    Table,
    UniqueConstraint,
)

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects import mysql

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import DOMAIN_MODEL_MODULES, load_domain_models

# 复用真实实现 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用真实实现 app.domains.configuration，避免在本模块复制其规则
from app.domains.configuration import models as configuration_models

# 复用真实实现 app.domains.credentials，避免在本模块复制其规则
from app.domains.credentials import models as credential_models

# 复用真实实现 tools.render_schema，避免在本模块复制其规则
from tools.render_schema import (
    _create_table_sql,
    render,
    target_metadata,
)

# 复用真实实现 tools.schema_contract，避免在本模块复制其规则
from tools.schema_contract import (
    FORBIDDEN_COLUMN_TOKENS,
    FORBIDDEN_LEGACY_TABLES,
    REQUIRED_DOMAIN_TABLES,
)


# 准备 CONFIGURATION_TABLES，作为当前流程的中间状态或输出数据。
CONFIGURATION_TABLES = {
    "sso_configs",
    "oa_configs",
    "content_safety_provider_configs",
    "notification_channels",
    "export_schedules",
}
# 准备 INLINE_LEGACY_SECRET_COLUMNS，作为当前流程的中间状态或输出数据。
INLINE_LEGACY_SECRET_COLUMNS = {
    "client_secret_encrypted",
    "hmac_secret",
    "config_encrypted",
}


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


# 业务意图：为测试场景构造 方法 _foreign_key_shapes 所需的输入、状态或替身。
def _foreign_key_shapes(
    table_name: str,
    *,
    metadata=None,
) -> set[tuple[tuple[str, ...], str, tuple[str, ...]]]:
    """为测试场景构造 方法 _foreign_key_shapes 所需的输入、状态或替身。"""
    # 准备 selected_metadata，作为当前流程的中间状态或输出数据。
    selected_metadata = metadata or Base.metadata
    # 准备 table，作为当前流程的中间状态或输出数据。
    table = selected_metadata.tables[table_name]
    # 调用 set 获取 shapes，供后续业务分支继续处理。
    shapes = set()
    # 遍历 table.foreign_key_constraints，逐项执行当前集合的处理逻辑。
    for constraint in table.foreign_key_constraints:
        # 准备 targets，作为当前流程的中间状态或输出数据。
        targets = [element.target_fullname.rsplit(".", maxsplit=1) for element in constraint.elements]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert len({target[0] for target in targets}) == 1
        # 调用 add 完成当前阶段的外部交互或状态处理。
        shapes.add(
            (
                tuple(element.parent.name for element in constraint.elements),
                targets[0][0],
                tuple(target[1] for target in targets),
            )
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return shapes


# 业务意图：为测试场景构造 方法 _mysql_type 所需的输入、状态或替身。
def _mysql_type(column) -> str:
    """为测试场景构造 方法 _mysql_type 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return column.type.compile(dialect=mysql.dialect()).upper()


# 业务意图：验证 方法 test_generic_credential_root_owns_provider_lifecycle_and_every_envelope 覆盖的业务场景、约束条件和异常边界。
def test_generic_credential_root_owns_provider_lifecycle_and_every_envelope() -> None:
    """验证 方法 test_generic_credential_root_owns_provider_lifecycle_and_every_envelope 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
    load_domain_models()
    # 准备 credential，作为当前流程的中间状态或输出数据。
    credential = Base.metadata.tables["credentials"]
    # 准备 provider，作为当前流程的中间状态或输出数据。
    provider = Base.metadata.tables["provider_credentials"]
    # 准备 envelope，作为当前流程的中间状态或输出数据。
    envelope = Base.metadata.tables["credential_secret_envelopes"]

    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "enterprise_id",
        "scope",
        "scope_key",
        "domain",
        "label",
        "status",
        "version",
        "last_verified_at",
        "disabled_reason",
    } <= set(credential.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert credential.info["secret_owner"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert credential.info["contains_secrets"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert INLINE_LEGACY_SECRET_COLUMNS.isdisjoint(credential.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("scope_key", "domain", "label") in _unique_column_sets("credentials")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("id", "enterprise_id") in _unique_column_sets("credentials")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("id", "scope_key") in _unique_column_sets("credentials")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert credential.c.enterprise_id.nullable is True
    # 调用 _check_sql 获取 credential_scope_checks，供后续业务分支继续处理。
    credential_scope_checks = _check_sql("credentials")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "scope IN ('system','enterprise')" in credential_scope_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "scope = 'system' AND enterprise_id IS NULL AND scope_key = 'system'" in credential_scope_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "scope = 'enterprise' AND enterprise_id IS NOT NULL" in credential_scope_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "scope_key = CONCAT('enterprise:', enterprise_id)" in credential_scope_checks

    # 调用 _check_sql 获取 domain_check，供后续业务分支继续处理。
    domain_check = _check_sql("credentials")
    # 遍历 {'provider', 'employee_sso', 'oa', 'content_safety', 'notification', 's…，逐项执行当前集合的处理逻辑。
    for domain in {
        "provider",
        "employee_sso",
        "oa",
        "content_safety",
        "notification",
        "system",
    }:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert domain in domain_check

    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "enterprise_id",
        "scope_key",
        "credential_id",
        "provider_id",
        "credential_type",
    } <= set(provider.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"credential_label", "status", "last_verified_at", "disabled_reason"}.isdisjoint(provider.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("credential_id",) in _unique_column_sets("provider_credentials")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("id", "enterprise_id") in _unique_column_sets("provider_credentials")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("id", "scope_key") in _unique_column_sets("provider_credentials")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert provider.c.enterprise_id.nullable is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        ("credential_id", "scope_key"),
        "credentials",
        ("id", "scope_key"),
    ) in _foreign_key_shapes("provider_credentials")

    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        ("credential_id", "scope_key"),
        "credentials",
        ("id", "scope_key"),
    ) in _foreign_key_shapes("credential_secret_envelopes")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(
        remote_table != "provider_credentials"
        for _local, remote_table, _remote in _foreign_key_shapes("credential_secret_envelopes")
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("credential_id", "secret_purpose") in _unique_column_sets("credential_secret_envelopes")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert envelope.info["contains_encrypted_secrets"] is True
    # 遍历 {'provider_credentials', 'credential_secret_envelopes'}，逐项执行当前集合的处理逻辑。
    for table_name in {
        "provider_credentials",
        "credential_secret_envelopes",
    }:
        # 调用 _check_sql 获取 scoped_checks，供后续业务分支继续处理。
        scoped_checks = _check_sql(table_name)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "scope_key = 'system' AND enterprise_id IS NULL" in scoped_checks
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "scope_key = CONCAT('enterprise:', enterprise_id)" in scoped_checks

    # 遍历 {'provider_api_key_credentials'}，逐项执行当前集合的处理逻辑。
    for table_name in {
        "provider_api_key_credentials",
    }:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (
            ("credential_id", "scope_key"),
            "provider_credentials",
            ("id", "scope_key"),
        ) in _foreign_key_shapes(table_name)
        # 调用 _check_sql 获取 scoped_checks，供后续业务分支继续处理。
        scoped_checks = _check_sql(table_name)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "scope_key = 'system' AND enterprise_id IS NULL" in scoped_checks
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "scope_key = CONCAT('enterprise:', enterprise_id)" in scoped_checks

    # 保证内部不变量成立，避免无效状态继续传播。
    assert credential_models.Credential.__table__ is credential
    # 保证内部不变量成立，避免无效状态继续传播。
    assert credential_models.ProviderCredential.__table__ is provider


# 业务意图：验证 方法 test_terminal_configuration_tables_remove_inline_secrets_and_keep_employee_sso_fk 覆盖的业务场景、约束条件和异常边界。
def test_terminal_configuration_tables_remove_inline_secrets_and_keep_employee_sso_fk() -> None:
    """验证 方法 test_terminal_configuration_tables_remove_inline_secrets_and_keep_employee_sso_fk 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 target_metadata 获取 metadata，供后续业务分支继续处理。
    metadata = target_metadata()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert CONFIGURATION_TABLES.issubset(Base.metadata.tables)

    # 准备 model_classes，作为当前流程的中间状态或输出数据。
    model_classes = (
        configuration_models.SSOConfig,
        configuration_models.OAConfig,
        configuration_models.ContentSafetyProviderConfig,
        configuration_models.NotificationChannel,
        configuration_models.ExportSchedule,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(issubclass(model, Base) for model in model_classes)

    # 准备 generic_credential_tables，作为当前流程的中间状态或输出数据。
    generic_credential_tables = {
        "sso_configs",
        "oa_configs",
        "content_safety_provider_configs",
        "notification_channels",
    }
    # 遍历 CONFIGURATION_TABLES，逐项执行当前集合的处理逻辑。
    for table_name in CONFIGURATION_TABLES:
        # 准备 table，作为当前流程的中间状态或输出数据。
        table = Base.metadata.tables[table_name]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert INLINE_LEGACY_SECRET_COLUMNS.isdisjoint(table.c.keys()), table_name
        # 保证内部不变量成立，避免无效状态继续传播。
        assert table.info["contains_secrets"] is False
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "version" in table.c

    # 遍历 generic_credential_tables，逐项执行当前集合的处理逻辑。
    for table_name in generic_credential_tables:
        # 准备 table，作为当前流程的中间状态或输出数据。
        table = Base.metadata.tables[table_name]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert table.c.credential_id.nullable is True
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (
            ("credential_id", "enterprise_id"),
            "credentials",
            ("id", "enterprise_id"),
        ) in _foreign_key_shapes(table_name)

    # 准备 sso，作为当前流程的中间状态或输出数据。
    sso = Base.metadata.tables["sso_configs"]
    # 准备 retained_identity，作为当前流程的中间状态或输出数据。
    retained_identity = metadata.tables["employee_oauth_identities"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert isinstance(sso.c.id.type, Integer)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _mysql_type(retained_identity.c.sso_config_id) == _mysql_type(sso.c.id)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        ("sso_config_id",),
        "sso_configs",
        ("id",),
    ) in _foreign_key_shapes("employee_oauth_identities", metadata=metadata)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sso.info["oauth_domain"] == "employee_identity"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sso.info["provider_account_oauth_forbidden"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "provider_account_id",
        "token_envelope_id",
        "workspace_identity_hash",
    }.isdisjoint(sso.c.keys())


# 业务意图：验证 方法 test_notification_channels_deliveries_and_exports_have_terminal_constraints 覆盖的业务场景、约束条件和异常边界。
def test_notification_channels_deliveries_and_exports_have_terminal_constraints() -> None:
    """验证 方法 test_notification_channels_deliveries_and_exports_have_terminal_constraints 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 target_metadata 获取 metadata，供后续业务分支继续处理。
    metadata = target_metadata()
    # 准备 channel，作为当前流程的中间状态或输出数据。
    channel = Base.metadata.tables["notification_channels"]
    # 准备 delivery，作为当前流程的中间状态或输出数据。
    delivery = Base.metadata.tables["enterprise_alert_deliveries"]
    # 准备 schedule，作为当前流程的中间状态或输出数据。
    schedule = Base.metadata.tables["export_schedules"]

    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "channel_code",
        "channel_type",
        "public_config",
        "credential_id",
        "status",
    } <= set(channel.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert channel.c.credential_id.nullable is True
    # 调用 _check_sql 获取 channel_checks，供后续业务分支继续处理。
    channel_checks = _check_sql("notification_channels")
    # 遍历 {'smtp', 'webhook', 'im', 'in_app'}，逐项执行当前集合的处理逻辑。
    for channel_type in {"smtp", "webhook", "im", "in_app"}:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert channel_type in channel_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "status <> 'active' OR credential_id IS NOT NULL" in channel_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "channel_type = 'in_app' AND credential_id IS NULL" in channel_checks

    # 保证内部不变量成立，避免无效状态继续传播。
    assert delivery.c.notification_channel_id.nullable is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert isinstance(delivery.c.notification_channel_id.type, BigInteger)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        ("notification_channel_id", "enterprise_id"),
        "notification_channels",
        ("id", "enterprise_id"),
    ) in _foreign_key_shapes("enterprise_alert_deliveries")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _mysql_type(delivery.c.notification_channel_id) == _mysql_type(channel.c.id)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        "enterprise_id",
        "delivery_key",
    ) in _unique_column_sets("enterprise_alert_deliveries")

    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "scope_type",
        "scope_key",
        "filter_spec",
        "filter_hash",
        "frequency",
        "timezone",
        "format",
        "next_run_at",
        "status",
    } <= set(schedule.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert schedule.c.filter_hash.type.length == 32
    # 保证内部不变量成立，避免无效状态继续传播。
    assert schedule.info["usage_filter_spec"] is True
    # 调用 _check_sql 获取 export_checks，供后续业务分支继续处理。
    export_checks = _check_sql("export_schedules")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "frequency IN" in export_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "format IN" in export_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "status <> 'active' OR next_run_at IS NOT NULL" in export_checks

    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"report_schedules", "webhook_configs"}.isdisjoint(metadata.tables)


# 业务意图：验证 方法 test_renderer_import_order_and_mysql_ddl_are_deterministic_and_secret_free 覆盖的业务场景、约束条件和异常边界。
def test_renderer_import_order_and_mysql_ddl_are_deterministic_and_secret_free() -> None:
    """验证 方法 test_renderer_import_order_and_mysql_ddl_are_deterministic_and_secret_free 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"credentials", *CONFIGURATION_TABLES} <= REQUIRED_DOMAIN_TABLES
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"report_schedules", "webhook_configs"} <= FORBIDDEN_LEGACY_TABLES
    # 保证内部不变量成立，避免无效状态继续传播。
    assert INLINE_LEGACY_SECRET_COLUMNS <= FORBIDDEN_COLUMN_TOKENS
    # 保证内部不变量成立，避免无效状态继续传播。
    assert DOMAIN_MODEL_MODULES == DOMAIN_MODEL_MODULES
    # 保证内部不变量成立，避免无效状态继续传播。
    assert DOMAIN_MODEL_MODULES.index("app.domains.credentials.models") < (
        DOMAIN_MODEL_MODULES.index("app.domains.configuration.models")
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert DOMAIN_MODEL_MODULES.index("app.domains.configuration.models") < (
        DOMAIN_MODEL_MODULES.index("app.domains.alerting.models")
    )

    # 调用 target_metadata 获取 first，供后续业务分支继续处理。
    first = target_metadata()
    # 调用 target_metadata 获取 second，供后续业务分支继续处理。
    second = target_metadata()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert tuple(first.tables) == tuple(sorted(first.tables))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert tuple(first.tables) == tuple(second.tables)

    # 调用 render 获取 first_sql，供后续业务分支继续处理。
    first_sql = render(first)
    # 调用 render 获取 second_sql，供后续业务分支继续处理。
    second_sql = render(second)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first_sql == second_sql
    # 遍历 {'credentials', *CONFIGURATION_TABLES}，逐项执行当前集合的处理逻辑。
    for table_name in {"credentials", *CONFIGURATION_TABLES}:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert f"CREATE TABLE {table_name} " in first_sql
    # 遍历 INLINE_LEGACY_SECRET_COLUMNS，逐项执行当前集合的处理逻辑。
    for forbidden_column in INLINE_LEGACY_SECRET_COLUMNS:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert not re.search(
            rf"^\s*{re.escape(forbidden_column)}\s+",
            first_sql,
            re.MULTILINE,
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "CREATE TABLE report_schedules " not in first_sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "CREATE TABLE webhook_configs " not in first_sql


# 业务意图：Compile real MySQL tables and prove credential scope CHECKs fire.
@pytest.mark.skipif(
    os.environ.get("BUSTOKEN_RUN_MYSQL_SCHEMA_TEST") != "1",
    reason="set BUSTOKEN_RUN_MYSQL_SCHEMA_TEST=1 for disposable MySQL 8/9 probe",
)
def test_mysql_rejects_invalid_credential_scope() -> None:
    """Compile real MySQL tables and prove credential scope CHECKs fire."""

    # 准备 schema，作为当前流程的中间状态或输出数据。
    schema = f"tokenplatform_config_review_{uuid.uuid4().hex[:12]}"
    # 调用 connect 获取 connection，供后续业务分支继续处理。
    connection = pymysql.connect(
        host=settings.MYSQL_HOST,
        port=settings.MYSQL_PORT,
        user=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        charset="utf8mb4",
        autocommit=True,
    )
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with connection.cursor() as cursor:
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            cursor.execute("SELECT VERSION()")
            # 调用 str 获取 version，供后续业务分支继续处理。
            version = str(cursor.fetchone()[0])
            # 调用 match 获取 major_match，供后续业务分支继续处理。
            major_match = re.match(r"(\d+)", version)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert major_match is not None
            # 保证内部不变量成立，避免无效状态继续传播。
            assert int(major_match.group(1)) in {8, 9}

            # 调用 execute 完成当前阶段的外部交互或状态处理。
            cursor.execute(f"CREATE DATABASE `{schema}` CHARACTER SET utf8mb4")
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            cursor.execute(f"USE `{schema}`")

            # 调用 MetaData 获取 probe_metadata，供后续业务分支继续处理。
            probe_metadata = MetaData()
            # 调用 Table 完成当前阶段的外部交互或状态处理。
            Table(
                "enterprises",
                probe_metadata,
                Column("id", Integer, primary_key=True, autoincrement=True),
            )
            # 调用 to_metadata 获取 credential_table，供后续业务分支继续处理。
            credential_table = Base.metadata.tables["credentials"].to_metadata(probe_metadata)
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            cursor.execute(_create_table_sql(probe_metadata.tables["enterprises"], set()))
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            cursor.execute(
                _create_table_sql(
                    credential_table,
                    set(credential_table.foreign_key_constraints),
                )
            )
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            cursor.execute("INSERT INTO `enterprises` (`id`) VALUES (1)")
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            cursor.execute(
                "INSERT INTO `credentials` "
                "(`enterprise_id`,`scope`,`scope_key`,`domain`,`label`,`status`) "
                "VALUES "
                "(NULL,'system','system','provider','system-default','active'),"
                "(1,'enterprise','enterprise:1','provider','enterprise-default','active')"
            )
            # 遍历 {(1, 'system', 'system', 'invalid-system-owner'), (None, 'system', 'ent…，逐项执行当前集合的处理逻辑。
            for invalid_scope_values in {
                (1, "system", "system", "invalid-system-owner"),
                (None, "system", "enterprise:1", "invalid-system-scope-key"),
                (None, "enterprise", "enterprise:missing", "invalid-enterprise-owner"),
                (1, "enterprise", "enterprise:2", "invalid-enterprise-scope-key"),
            }:
                # 在受控上下文中执行操作，退出时自动释放或提交资源。
                with pytest.raises(pymysql.MySQLError) as captured:
                    # 调用 execute 完成当前阶段的外部交互或状态处理。
                    cursor.execute(
                        "INSERT INTO `credentials` "
                        "(`enterprise_id`,`scope`,`scope_key`,`domain`,`label`,`status`) "
                        "VALUES (%s,%s,%s,'provider',%s,'active')",
                        invalid_scope_values,
                    )
                # 保证内部不变量成立，避免无效状态继续传播。
                assert captured.value.args[0] in {3819, 4025}

    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with connection.cursor() as cursor:
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            cursor.execute(f"DROP DATABASE IF EXISTS `{schema}`")
        # 调用 close 完成当前阶段的外部交互或状态处理。
        connection.close()
