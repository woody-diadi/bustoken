"""Unit contracts for schema-driven configuration management."""

# 模块说明：实现 test_management_api 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 SimpleNamespace 依赖，使 test_management_api 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_management_api 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_management_api 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import management_api

# 复用真实实现 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import SSOConfig

# 复用真实实现 app.domains.management_api，避免在本模块复制其规则
from app.domains.management_api import (
    _MODEL_SYNC_MAX_RESPONSE_BYTES,
    RESOURCES,
    _fetch_provider_models,
    _read_bounded_model_response,
    _reference_id,
    _scope_statement,
    _storage_settings,
)

# 复用真实实现 app.domains.platform.models.employee_oauth_identity，避免在本模块复制其规则
from app.domains.platform.models.employee_oauth_identity import EmployeeOAuthIdentity

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider, ProviderAccount

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel

# 复用真实实现 app.domains.supply.quota_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.quota_runtime.contracts import QuotaTransportSecurityError


# 业务意图：验证 方法 test_employee_identity_query_is_scoped_through_sso_enterprise 覆盖的业务场景、约束条件和异常边界。
def test_employee_identity_query_is_scoped_through_sso_enterprise() -> None:
    """验证 方法 test_employee_identity_query_is_scoped_through_sso_enterprise 覆盖的业务场景、约束条件和异常边界。"""

    # 业务意图：封装测试场景使用的类型 EnterpriseOwner 状态、数据或协议替身。
    class EnterpriseOwner:
        """封装测试场景使用的类型 EnterpriseOwner 状态、数据或协议替身。"""

        # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
        enterprise_id = 7

        # 业务意图：为测试场景构造 方法 is_admin 所需的输入、状态或替身。
        @staticmethod
        def is_admin() -> bool:
            """为测试场景构造 方法 is_admin 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return False

    # 调用 _scope_statement 获取 statement，供后续业务分支继续处理。
    statement = _scope_statement(
        RESOURCES["employee-oauth-identities"],
        EnterpriseOwner(),
    )

    # 调用 lower 获取 sql，供后续业务分支继续处理。
    sql = str(statement).lower()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert EmployeeOAuthIdentity.__tablename__ in sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert SSOConfig.__tablename__ in sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "sso_configs.enterprise_id =" in sql


# 业务意图：验证 方法 test_provider_catalog_queries_are_scoped_through_owned_supply_resources 覆盖的业务场景、约束条件和异常边界。
def test_provider_catalog_queries_are_scoped_through_owned_supply_resources() -> None:
    """验证 方法 test_provider_catalog_queries_are_scoped_through_owned_supply_resources 覆盖的业务场景、约束条件和异常边界。"""

    # 业务意图：封装测试场景使用的类型 EnterpriseOwner 状态、数据或协议替身。
    class EnterpriseOwner:
        """封装测试场景使用的类型 EnterpriseOwner 状态、数据或协议替身。"""

        # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
        enterprise_id = 7

        # 业务意图：为测试场景构造 方法 is_admin 所需的输入、状态或替身。
        @staticmethod
        def is_admin() -> bool:
            """为测试场景构造 方法 is_admin 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return False

    # 调用 lower 获取 provider_models，供后续业务分支继续处理。
    provider_models = str(_scope_statement(RESOURCES["provider-models"], EnterpriseOwner())).lower()
    # 调用 lower 获取 account_models，供后续业务分支继续处理。
    account_models = str(_scope_statement(RESOURCES["provider-account-models"], EnterpriseOwner())).lower()

    # 保证内部不变量成立，避免无效状态继续传播。
    assert ProviderModel.__tablename__ in provider_models
    # 保证内部不变量成立，避免无效状态继续传播。
    assert Provider.__tablename__ in provider_models
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "providers.enterprise_id =" in provider_models
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ProviderAccountModel.__tablename__ in account_models
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ProviderAccount.__tablename__ in account_models
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "provider_accounts.enterprise_id =" in account_models


# 业务意图：验证 方法 test_reference_ids_reject_raw_or_invalid_values 覆盖的业务场景、约束条件和异常边界。
def test_reference_ids_reject_raw_or_invalid_values() -> None:
    """验证 方法 test_reference_ids_reject_raw_or_invalid_values 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _reference_id({"provider_id": "12"}, "provider_id") == 12
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _reference_id({"provider_id": "provider-12"}, "provider_id") is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _reference_id({"provider_id": 0}, "provider_id") is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _reference_id({}, "provider_id") is None


# 业务意图：An account can only bind a model owned by its own enterprise and provider.
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "account,model,expected",
    [
        ((4, 7, 1001), (9, None, 1001, "system"), False),
        ((4, 7, 1001), (9, 7, 1001, "enterprise"), True),
        ((4, 7, 1001), (9, 8, 1001, "enterprise"), False),
        ((4, 7, 1001), (9, None, 1002, "system"), False),
        ((4, 7, 1001), (9, None, 1001, "enterprise"), False),
        (None, (9, None, 1001, "system"), False),
    ],
)
async def test_account_model_binding_requires_same_provider_and_enterprise(account, model, expected):
    """An account can only bind a model owned by its own enterprise and provider."""
    # 准备 statements，作为当前流程的中间状态或输出数据。
    statements = []

    # 验证 execute 场景，覆盖预期结果与失败语义。
    async def execute(statement):
        # 调用 append 完成当前阶段的外部交互或状态处理。
        statements.append(statement)
        # 准备 row，作为当前流程的中间状态或输出数据。
        row = account if len(statements) == 1 else model
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SimpleNamespace(first=lambda: row)

    # 调用 SimpleNamespace 获取 db，供后续业务分支继续处理。
    db = SimpleNamespace(execute=AsyncMock(side_effect=execute))
    # 调用 SimpleNamespace 获取 owner，供后续业务分支继续处理。
    owner = SimpleNamespace(enterprise_id=7, is_admin=lambda: False)
    # 调用 _references_allowed 获取 result，供后续业务分支继续处理。
    result = await management_api._references_allowed(
        db,
        RESOURCES["provider-account-models"],
        owner,
        {"provider_account_id": 4, "provider_model_id": 9},
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result is expected
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "provider_accounts.enterprise_id =" in str(statements[0]).lower()


# 业务意图：验证 方法 test_provider_model_sync_rejects_oversized_response_while_streaming 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_provider_model_sync_rejects_oversized_response_while_streaming() -> None:
    """验证 方法 test_provider_model_sync_rejects_oversized_response_while_streaming 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 Response 获取 response，供后续业务分支继续处理。
    response = httpx.Response(
        200,
        content=b"x" * (_MODEL_SYNC_MAX_RESPONSE_BYTES + 1),
    )

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="供应商模型接口响应过大"):
        # 调用 _read_bounded_model_response 完成当前阶段的外部交互或状态处理。
        await _read_bounded_model_response(response)


# 业务意图：验证 方法 test_provider_model_sync_sanitizes_blocked_destination 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_provider_model_sync_sanitizes_blocked_destination(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_provider_model_sync_sanitizes_blocked_destination 覆盖的业务场景、约束条件和异常边界。"""

    # 业务意图：为测试场景构造 方法 reject_destination 所需的输入、状态或替身。
    async def reject_destination(_hostname: str) -> set[str]:
        """为测试场景构造 方法 reject_destination 所需的输入、状态或替身。"""
        # 显式终止当前流程并向上层传递可识别的错误。
        raise QuotaTransportSecurityError()

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        management_api,
        "_resolve_public_ips",
        reject_destination,
    )
    # 调用 Provider 获取 provider，供后续业务分支继续处理。
    provider = Provider(
        api_base_url="https://models.example.test/v1",
        adapter_config={},
        request_timeout_ms=1000,
    )
    # 调用 ProviderAccount 获取 account，供后续业务分支继续处理。
    account = ProviderAccount(base_url=None)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="供应商模型接口地址不可访问"):
        # 调用 _fetch_provider_models 完成当前阶段的外部交互或状态处理。
        await _fetch_provider_models(provider, account, None)


# 业务意图：验证 方法 test_storage_settings_restore_defaults_without_dropping_enterprise_config 覆盖的业务场景、约束条件和异常边界。
def test_storage_settings_restore_defaults_without_dropping_enterprise_config() -> None:
    """验证 方法 test_storage_settings_restore_defaults_without_dropping_enterprise_config 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 Enterprise 获取 enterprise，供后续业务分支继续处理。
    enterprise = Enterprise(
        id=9,
        name="示例企业",
        code="demo",
        config={"approval_enabled": True, "usage_log_retention_days": 60},
        is_active=True,
    )

    # 调用 _storage_settings 获取 settings，供后续业务分支继续处理。
    settings = _storage_settings(enterprise)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert settings == {
        "enterprise_id": 9,
        "archive_enabled": True,
        "usage_log_retention_days": 60,
        "usage_log_warm_retention_days": 180,
        "audit_log_hot_retention_days": 90,
        "audit_log_warm_retention_days": 365,
        "cold_data_export_path": "",
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert enterprise.config["approval_enabled"] is True


# 业务意图：验证 方法 test_storage_settings_normalize_archive_values 覆盖的业务场景、约束条件和异常边界。
def test_storage_settings_normalize_archive_values() -> None:
    """验证 方法 test_storage_settings_normalize_archive_values 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 Enterprise 获取 enterprise，供后续业务分支继续处理。
    enterprise = Enterprise(
        id=10,
        name="归档配置企业",
        code="archive",
        config={
            "archive_enabled": "false",
            "usage_log_retention_days": "365",
            "cold_data_export_path": "usage-archive",
        },
        is_active=True,
    )

    # 调用 _storage_settings 获取 settings，供后续业务分支继续处理。
    settings = _storage_settings(enterprise)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert settings["archive_enabled"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert settings["usage_log_retention_days"] == 365
    # 保证内部不变量成立，避免无效状态继续传播。
    assert settings["usage_log_warm_retention_days"] == 366
    # 保证内部不变量成立，避免无效状态继续传播。
    assert settings["cold_data_export_path"] == "usage-archive"
