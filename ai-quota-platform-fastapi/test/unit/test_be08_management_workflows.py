"""Schema-driven management, storage policy, and tenant-scope workflows."""

# 模块说明：实现 test_be08_management_workflows 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# Execute scoped SQL against independent fixtures rather than checking query text fragments.
import json

# 装配 sqlite3 依赖，使 test_be08_management_workflows 使用标准接口完成其职责
import sqlite3

# Compile the real SQLAlchemy statements for the disposable SQLite probe.
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects import sqlite

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import management_api as api

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider, ProviderAccount

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderModel

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, Session, user


# 业务意图：为测试场景构造 方法 payload 所需的输入、状态或替身。
def payload(response):
    """为测试场景构造 方法 payload 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return json.loads(response.body)


# 业务意图：封装测试场景使用的类型 ScalarSequence 状态、数据或协议替身。
class ScalarSequence(Session):
    """封装测试场景使用的类型 ScalarSequence 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, values, responses=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(responses)
        # 调用 list 获取 self.values，供后续业务分支继续处理。
        self.values = list(values)

    # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
    async def scalar(self, _statement):
        """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.values.pop(0)


# Keep table ownership and expected visibility independent of the implementation's branching.
@pytest.mark.parametrize(
    ("resource_name", "table", "parent", "foreign_key"),
    (
        ("sso-configs", "sso_configs", None, None),
        ("oa-configs", "oa_configs", None, None),
        ("notification-channels", "notification_channels", None, None),
        ("employee-oauth-identities", "employee_oauth_identities", "sso_configs", "sso_config_id"),
        ("provider-models", "provider_models", "providers", "provider_id"),
        ("provider-account-models", "provider_account_models", "provider_accounts", "provider_account_id"),
        ("usage-hourly", "usage_hourly", None, None),
        ("usage-statements", "usage_statements", None, None),
    ),
)
@pytest.mark.parametrize(
    ("role", "enterprise_id", "requested", "expected"),
    [
        ("enterprise_owner", 7, None, [101]),
        ("enterprise_owner", 7, 8, [101]),
        ("enterprise_owner", None, 8, []),
        ("admin", None, 8, [102]),
        ("admin", None, None, [101, 102, 103]),
    ],
)
def test_management_scope_statements_freeze_enterprise_ownership(
    resource_name, table, parent, foreign_key, role, enterprise_id, requested, expected
) -> None:
    """Execute tenant filters and joins against own, foreign and global records."""
    # Preserve the real joins and filters while projecting only the identifier needed for comparison.
    resource = api.RESOURCES[resource_name]
    # 调用 _scope_statement 获取 statement，供后续业务分支继续处理。
    statement = api._scope_statement(resource, user(role, enterprise_id), {"enterprise_id": requested})
    # 准备 identifier，作为当前流程的中间状态或输出数据。
    identifier = statement.selected_columns.id
    # 调用 order_by 获取 statement，供后续业务分支继续处理。
    statement = statement.with_only_columns(identifier, maintain_column_froms=True).order_by(identifier)
    # 调用 str 获取 sql，供后续业务分支继续处理。
    sql = str(statement.compile(dialect=sqlite.dialect(), compile_kwargs={"literal_binds": True}))
    # Only query-relevant columns are needed; full MySQL DDL is covered by integration tests.
    connection = sqlite3.connect(":memory:")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        connection.execute(
            f'CREATE TABLE "{table}" (id INTEGER, enterprise_id INTEGER, "{foreign_key or "unused"}" INTEGER)'
        )
        # 根据 parent 选择对应业务分支。
        if parent:
            # Joined resources inherit enterprise ownership through their provider/account/SSO parent.
            connection.execute(f'CREATE TABLE "{parent}" (id INTEGER, enterprise_id INTEGER)')
            # 调用 executemany 完成当前阶段的外部交互或状态处理。
            connection.executemany(f'INSERT INTO "{parent}" VALUES (?, ?)', [(11, 7), (12, 8), (13, None)])
        # Seed own, foreign and global rows so missing tenant filters produce observable extra records.
        connection.executemany(f'INSERT INTO "{table}" VALUES (?, ?, ?)', [(101, 7, 11), (102, 8, 12), (103, None, 13)])
        # 保证内部不变量成立，避免无效状态继续传播。
        assert [row[0] for row in connection.execute(sql)] == expected
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # Release the disposable probe even when an isolation assertion fails.
        connection.close()


# 业务意图：验证 方法 test_generic_resources_reject_unknown_and_read_only 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_generic_resources_reject_unknown_and_read_only() -> None:
    """验证 方法 test_generic_resources_reject_unknown_and_read_only 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 user 获取 current，供后续业务分支继续处理。
    current = user("admin")
    # 调用 list_resources 获取 unknown，供后续业务分支继续处理。
    unknown = await api.list_resources(
        "missing",
        enterprise_id=None,
        keyword="",
        status=None,
        start_at=None,
        end_at=None,
        page=1,
        per_page=20,
        db=Session(),
        current_user=current,
    )
    # 调用 create_resource 获取 read_only，供后续业务分支继续处理。
    read_only = await api.create_resource("usage-statements", {}, db=Session(), current_user=current)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [payload(item)["code"] for item in (unknown, read_only)] == [404, 403]


# 业务意图：为测试场景构造 方法 enterprise 所需的输入、状态或替身。
def enterprise():
    """为测试场景构造 方法 enterprise 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return Enterprise(
        id=7,
        name="Example",
        code="example",
        is_active=True,
        config={
            "archive_enabled": True,
            "usage_log_retention_days": 30,
            "usage_log_warm_retention_days": 180,
            "audit_log_hot_retention_days": 90,
            "audit_log_warm_retention_days": 365,
            "cold_data_export_path": "",
        },
    )


# 业务意图：验证 方法 test_storage_settings_get_update_status_and_manual_archive 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_storage_settings_get_update_status_and_manual_archive(monkeypatch) -> None:
    """验证 方法 test_storage_settings_get_update_status_and_manual_archive 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 enterprise 获取 company，供后续业务分支继续处理。
    company = enterprise()
    # 调用 user 获取 current，供后续业务分支继续处理。
    current = user("enterprise_owner")
    # 调用 get_storage_settings 获取 read，供后续业务分支继续处理。
    read = await api.get_storage_settings(enterprise_id=None, db=Session(scalar=company), current_user=current)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(read)["data"]["usage_log_retention_days"] == 30

    # 调用 update_storage_settings 获取 updated，供后续业务分支继续处理。
    updated = await api.update_storage_settings(
        {
            "archive_enabled": "false",
            "usage_log_retention_days": 60,
            "usage_log_warm_retention_days": 200,
            "audit_log_hot_retention_days": 120,
            "audit_log_warm_retention_days": 400,
            "cold_data_export_path": "",
        },
        enterprise_id=None,
        db=Session(scalar=company),
        current_user=current,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(updated)["data"]["archive_enabled"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert company.config["audit_log_warm_retention_days"] == 400

    # 调用 get_archive_status 获取 status，供后续业务分支继续处理。
    status = await api.get_archive_status(
        enterprise_id=None,
        db=ScalarSequence((company, None, 2, 3, 4, 5, 6, 7)),
        current_user=current,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(status)["data"]["usage"] == {"hot": 2, "warm": 3, "cold": 4}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(status)["data"]["audit"] == {"hot": 5, "warm": 6, "cold": 7}

    # 业务意图：封装测试场景使用的类型 ArchiveResult 状态、数据或协议替身。
    class ArchiveResult:
        """封装测试场景使用的类型 ArchiveResult 状态、数据或协议替身。"""

        # 业务意图：为测试场景构造 方法 to_dict 所需的输入、状态或替身。
        def to_dict(self):
            """为测试场景构造 方法 to_dict 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return {"enterprise_id": 7, "archived": 9}

    # 业务意图：为测试场景构造 方法 run_archive 所需的输入、状态或替身。
    async def run_archive(enterprise_id):
        """为测试场景构造 方法 run_archive 所需的输入、状态或替身。"""
        # 保证内部不变量成立，避免无效状态继续传播。
        assert enterprise_id == 7
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ArchiveResult()

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "run_archive_for_enterprise", run_archive)
    # 调用 run_archive_now 获取 archived，供后续业务分支继续处理。
    archived = await api.run_archive_now(enterprise_id=None, db=Session(scalar=company), current_user=current)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(archived)["data"]["archived"] == 9


# 业务意图：验证 方法 test_storage_policy_rejects_invalid_tier_order_and_admin_without_scope 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_storage_policy_rejects_invalid_tier_order_and_admin_without_scope() -> None:
    """验证 方法 test_storage_policy_rejects_invalid_tier_order_and_admin_without_scope 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 enterprise 获取 company，供后续业务分支继续处理。
    company = enterprise()
    # 调用 update_storage_settings 获取 invalid，供后续业务分支继续处理。
    invalid = await api.update_storage_settings(
        {"usage_log_retention_days": 200, "usage_log_warm_retention_days": 100},
        enterprise_id=None,
        db=Session(scalar=company),
        current_user=user("enterprise_owner"),
    )
    # 调用 get_storage_settings 获取 missing，供后续业务分支继续处理。
    missing = await api.get_storage_settings(
        enterprise_id=None,
        db=Session(scalar=None),
        current_user=user("admin"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(invalid)["code"] == 400
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(missing)["code"] == 400


# 业务意图：验证 方法 test_provider_model_sync_creates_and_updates_catalog_rows 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_provider_model_sync_creates_and_updates_catalog_rows(monkeypatch) -> None:
    """验证 方法 test_provider_model_sync_creates_and_updates_catalog_rows 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 Provider 获取 provider，供后续业务分支继续处理。
    provider = Provider(
        id=2,
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        code="openai",
        name="OpenAI",
        provider_type="openai",
        api_base_url="https://api.example.test",
        adapter_config={},
        request_timeout_ms=1000,
        status="active",
    )
    # 调用 ProviderAccount 获取 account，供后续业务分支继续处理。
    account = ProviderAccount(
        id=4,
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        provider_id=2,
        provider_scope_key="enterprise:7",
        account_label="primary",
        manual_status="enabled",
        credential_id=5,
        priority=10,
    )
    # 调用 ProviderModel 获取 existing，供后续业务分支继续处理。
    existing = ProviderModel(
        id=8,
        provider_id=2,
        model_name="gpt-existing",
        display_name="Old",
        model_metadata={},
        availability_status="unknown",
        is_active=True,
    )

    # 业务意图：为测试场景构造 方法 fetch 所需的输入、状态或替身。
    async def fetch(_provider, _account, _db):
        """为测试场景构造 方法 fetch 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (
            "https://api.example.test/v1/models",
            [
                {"model_name": "gpt-existing", "display_name": "Existing", "model_metadata": {"id": "gpt-existing"}},
                {"model_name": "gpt-new", "display_name": "New", "model_metadata": {"id": "gpt-new"}},
            ],
        )

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_fetch_provider_models", fetch)
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session((Result((account,)), Result((existing,))))
    # 准备 session.scalar_value，作为当前流程的中间状态或输出数据。
    session.scalar_value = provider
    # Endpoint evidence is captured before I/O and checked against current locked account/provider rows.
    async def current_scalar(statement):
        # 将 account、provider、ProviderAccount、statement.column_des… 交还调用方，作为 current_scalar 的处理结果
        return account if statement.column_descriptions[0]["entity"] is ProviderAccount else provider
    # 为 provider_model_sync_creates_and_updates_catalog_rows 准备 session.scalar 场景数据
    session.scalar = current_scalar
    # 定义异步函数 current_get，接收 model, identity
    async def current_get(model, identity):
        # 将 provider、account、model、Provider 交还调用方，作为 current_get 的处理结果
        return provider if model is Provider else account
    # 为 provider_model_sync_creates_and_updates_catalog_rows 准备 session.get 场景数据
    session.get = current_get

    # 业务意图：No prior account discovery in this fixture.
    async def scalars(_statement):
        """No prior account discovery in this fixture."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Result(())

    # 准备 session.scalars，作为当前流程的中间状态或输出数据。
    session.scalars = scalars
    # 调用 sync_provider_models 获取 response，供后续业务分支继续处理。
    response = await api.sync_provider_models(
        {"provider_id": 2, "account_id": 4},
        db=session,
        current_user=user("enterprise_owner"),
    )
    # 准备 result，作为当前流程的中间状态或输出数据。
    result = payload(response)["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (result["created"], result["updated"], result["count"]) == (1, 1, 2)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert existing.display_name == "Existing"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.added[0].model_name == "gpt-new"
