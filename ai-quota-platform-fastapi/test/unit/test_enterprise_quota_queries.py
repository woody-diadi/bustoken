"""Enterprise query contract: raw upstream values, immutable templates and tenant boundaries."""

# 使用假 HTTP 与独立对象验证真实运行时，绝不调用供应商或读取本机密钥。
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_enterprise_quota_queries 使用标准接口完成其职责
from decimal import Decimal

# 装配 json 依赖，使 test_enterprise_quota_queries 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_enterprise_quota_queries 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_enterprise_quota_queries 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_enterprise_quota_queries 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import api

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderAccount, ProviderQuotaSource

# 复用真实实现 app.domains.supply.quota_runtime，避免在本模块复制其规则
from app.domains.supply.quota_runtime import (
    AccountQuotaTarget,
    ActiveHttpQuotaSource,
    QuotaCredentialHandle,
    QuotaFetchRequest,
    QuotaObservationStatus,
    QuotaSourceConfigurationError,
    QuotaSourceValidator,
    public_quota_source_presets,
)

# 复用真实实现 app.domains.supply.quota_runtime.fakes，避免在本模块复制其规则
from app.domains.supply.quota_runtime.fakes import FakeQuotaTransport, StaticHostResolver, fake_quota_response

# 复用真实实现 app.domains.supply.quota_runtime.mapping_preview，避免在本模块复制其规则
from app.domains.supply.quota_runtime.mapping_preview import preview_response_mapping

# 复用真实实现 app.domains.supply.quota_runtime.possible_resets，避免在本模块复制其规则
from app.domains.supply.quota_runtime.possible_resets import next_possible_reset_counter

# 复用真实实现 app.domains.supply.quota_runtime.worker，避免在本模块复制其规则
from app.domains.supply.quota_runtime.worker import AccountQuotaRuntimeError, _load_target, quota_source_definition

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import request, user


# 为 enterprise_quota_queries 准备 NOW 场景数据
NOW = datetime(2026, 9, 17, 12, tzinfo=UTC)


def definition(mapping=None):
    """Copy the Go template into a generic enterprise definition."""
    # 为 definition 准备 body 场景数据
    body = {"name": "Enterprise Go", "preset_code": "opencode_go_usage"}
    # 依据 mapping 区分处理路径，保证 definition 只执行适用分支
    if mapping is not None:
        # 为 definition 准备 body['mapping'] 场景数据
        body["mapping"] = mapping
    # 将 api._source_definition、body 交还调用方，作为 definition 的处理结果
    return api._source_definition(body, 7, 1)


async def fetch(payload, mapping=None):
    """Run production extraction with a public-host fake transport."""
    # 为 fetch 准备 source 场景数据
    source = definition(mapping)
    # 为 fetch 准备 transport 场景数据
    transport = FakeQuotaTransport((fake_quota_response(payload, observed_at=NOW),))
    # 为 fetch 准备 runtime 场景数据
    runtime = ActiveHttpQuotaSource(
        source,
        QuotaSourceValidator(StaticHostResolver({"opencode.ai": ("93.184.216.34",)})),
        transport,
        clock=lambda: NOW,
    )
    # 为 fetch 准备 target 场景数据
    target = AccountQuotaTarget("enterprise:7", 41, "go", QuotaCredentialHandle("enterprise:7", 9, "api_key", 1))
    # 将 runtime.fetch、QuotaFetchRequest、target、NOW 交还调用方，作为 fetch 的处理结果
    return await runtime.fetch(QuotaFetchRequest(target, NOW))


@pytest.mark.parametrize("removed", [
    {"preset_code": "anthropic_response_headers"},
    {"preset_code": "openai_codex_response_headers"},
    {"preset_code": "opencode_go_usage", "parser_profile": "anthropic"},
    {"preset_code": "opencode_go_usage", "acquisition_mode": "hybrid"},
])
def test_enterprise_definition_rejects_removed_header_collection(removed):
    """API 定义入口拒绝已退役的模板、解析器和混合采集模式。"""
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 enterprise_definition_rejects_removed_header_collection 通过
    with pytest.raises(QuotaSourceConfigurationError):
        # 调用 api._source_definition 完成 test_enterprise_definition_rejects_removed_header_collection 此阶段的边界操作
        api._source_definition({"name": "Unsupported source", **removed}, 7, 1)


@pytest.mark.asyncio
@pytest.mark.parametrize("percent", [0, 0.5, "41.800", 100])
async def test_go_keeps_upstream_values_without_remaining_or_window_start(percent):
    """Zero and sub-one percentages keep their meaning; a past reset is not rewritten."""
    # 为 go_keeps_upstream_values_without_remaining_or_window_start 准备 reset 场景数据
    reset = (NOW - timedelta(minutes=10)).isoformat()
    # 保留 result 的实际执行结果，供 go_keeps_upstream_values_without_remaining_or_window_start 核对行为
    result = await fetch({"usage": {"rolling": {"percent": percent, "status": "ok", "resetsAt": reset}}})
    # 核对 result.status、QuotaObservationStatus.PARTIAL 满足 go_keeps_upstream_values_without_remaining_or_window_start 的预期…
    assert result.status is QuotaObservationStatus.PARTIAL
    # 为 go_keeps_upstream_values_without_remaining_or_window_start 准备 window 场景数据
    window = result.resources[0]
    # 核对 Decimal、str、percent、window.attributes 满足 go_keeps_upstream_values_without_remaining_or_window_start 的预期契约
    assert Decimal(str(window.attributes["reported_percent"])) == Decimal(str(percent))
    # 核对 window.attributes 满足 go_keeps_upstream_values_without_remaining_or_window_start 的预期契约
    assert window.attributes["reported_status"] == "ok"
    # 核对 window.reset_at、NOW、timedelta 满足 go_keeps_upstream_values_without_remaining_or_window_start 的预期契约
    assert window.reset_at == NOW - timedelta(minutes=10)
    # 核对 window.stale_at、NOW 满足 go_keeps_upstream_values_without_remaining_or_window_start 的预期契约
    assert window.stale_at > NOW
    # 核对 window.limit_value、window.used_value、window.remaining_value 满足 go_keeps_upstream_values_without_remaining_or_w…
    assert window.limit_value is window.used_value is window.remaining_value is None
    # 核对 window.attributes 满足 go_keeps_upstream_values_without_remaining_or_window_start 的预期契约
    assert "window_start" not in window.attributes
    # 新通用快照也不能触发旧的“赠送重置”猜测计数。
    counter = next_possible_reset_counter(
        is_weekly=True, current=window, previous=None, previous_state=None, current_cycle_id=1
    )
    # 核对 counter.count 满足 go_keeps_upstream_values_without_remaining_or_window_start 的预期契约
    assert counter.count is None


@pytest.mark.asyncio
async def test_missing_remaining_is_not_computed_and_independent_upstream_numbers_are_preserved():
    """Neither remaining nor used is derived, and upstream rounding is not corrected."""
    # 为 missing_remaining_is_not_computed_and_independent_upstream_numbers_are_preserved 准备 mapping 场景数据
    mapping = {
        "five_hour.limit_value": {"path": "$.limit", "unit": "request", "type": "number"},
        "five_hour.used_value": {"path": "$.used", "unit": "request", "type": "number"},
        "five_hour.remaining_value": {"path": "$.remaining", "unit": "request", "type": "number"},
    }
    # 保留 result 的实际执行结果，供 missing_remaining_is_not_computed_and_independent_upstream_numbers_are_preserved 核对行为
    result = await fetch({"limit": 100, "used": 30}, mapping)
    # 为 missing_remaining_is_not_computed_and_independent_upstream_numbers_are_preserved 准备 window 场景数据
    window = result.resources[0]
    # 核对 window.limit_value、window.used_value 满足 missing_remaining_is_not_computed_and_independent_upstream_numbers_are…
    assert window.limit_value == 100 and window.used_value == 30
    # 核对 window.remaining_value、window.utilization 满足 missing_remaining_is_not_computed_and_independent_upstream_number…
    assert window.remaining_value is None and window.utilization is None
    # 核对 window.unit 满足 missing_remaining_is_not_computed_and_independent_upstream_numbers_are_preserved 的预期契约
    assert window.unit == "request"
    # 保留 result 的实际执行结果，供 missing_remaining_is_not_computed_and_independent_upstream_numbers_are_preserved 核对行为
    result = await fetch({"limit": 100, "used": 30, "remaining": 69.99}, mapping)
    # 核对 result.resources[索引].remaining_value、Decimal、result.resources 满足 missing_remaining_is_not_computed_and_indepen…
    assert result.resources[0].remaining_value == Decimal("69.99")


@pytest.mark.asyncio
async def test_custom_usage_fields_share_preview_and_runtime_extraction():
    """Typed custom fields retain false, zero, null and missing distinctly."""
    # 为 custom_usage_fields_share_preview_and_runtime_extraction 准备 mapping 场景数据
    mapping = {
        "five_hour.request_count": {"path": "$.count", "label": "请求", "type": "number", "unit": "次"},
        "five_hour.field_active": {"path": "$.active", "type": "boolean"},
        "five_hour.field_nullable": {"path": "$.nullable"},
        "five_hour.field_missing": {"path": "$.missing"},
    }
    # 为 custom_usage_fields_share_preview_and_runtime_extraction 准备 payload 场景数据
    payload = {"count": 0, "active": False, "nullable": None}
    # 为 custom_usage_fields_share_preview_and_runtime_extraction 准备 preview 场景数据
    preview = preview_response_mapping(definition(mapping), payload)
    # 按此处筛选与映射规则准备 fields，限定后续处理的数据范围
    fields = {item["field"]: item for item in preview["fields"]}
    # 核对 fields 满足 custom_usage_fields_share_preview_and_runtime_extraction 的预期契约
    assert fields["request_count"]["found"] and fields["request_count"]["value"] == 0
    # 核对 fields 满足 custom_usage_fields_share_preview_and_runtime_extraction 的预期契约
    assert fields["field_active"]["value"] is False
    # 核对 fields 满足 custom_usage_fields_share_preview_and_runtime_extraction 的预期契约
    assert fields["field_nullable"]["found"] and fields["field_nullable"]["value"] is None
    # 核对 preview、fields 满足 custom_usage_fields_share_preview_and_runtime_extraction 的预期契约
    assert not fields["field_missing"]["found"] and preview["missing_count"] == 1
    # 为 custom_usage_fields_share_preview_and_runtime_extraction 准备 runtime 场景数据
    runtime = await fetch(payload, mapping)
    # 核对 runtime.resources[索引].attributes、runtime.resources 满足 custom_usage_fields_share_preview_and_runtime_extraction…
    assert runtime.resources[0].attributes["reported_request_count"] == 0
    # 核对 runtime.resources[索引].attributes、runtime.resources 满足 custom_usage_fields_share_preview_and_runtime_extraction…
    assert runtime.resources[0].attributes["reported_field_active"] is False


@pytest.mark.parametrize(
    "options",
    [
        {"path": "$.value", "type": "number"},
        {"path": "$.value", "type": "boolean"},
    ],
)
def test_preview_rejects_invalid_typed_values(options):
    """Preview catches the same scalar type failures as collection."""
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 preview_rejects_invalid_typed_values 通过
    with pytest.raises(QuotaSourceConfigurationError):
        # 调用 preview_response_mapping 完成 test_preview_rejects_invalid_typed_values 此阶段的边界操作
        preview_response_mapping(definition({"five_hour.request_count": options}), {"value": {"nested": 1}})


def test_builtin_templates_are_complete_readonly_copies():
    """Editing a returned template cannot mutate the next copy or runtime defaults."""
    # 为 builtin_templates_are_complete_readonly_copies 准备 templates 场景数据
    templates = public_quota_source_presets()
    # 为 builtin_templates_are_complete_readonly_copies 准备 go 场景数据
    go = next(item for item in templates if item["code"] == "opencode_go_usage")
    # 核对 go 满足 builtin_templates_are_complete_readonly_copies 的预期契约
    assert go["readonly"] is True and go["scope"] == "template"
    # 核对 len、go 满足 builtin_templates_are_complete_readonly_copies 的预期契约
    assert len(go["mapping"]) == 9
    # 为 builtin_templates_are_complete_readonly_copies 准备 go['request']['url'] 场景数据
    go["request"]["url"] = "https://changed.example/usage"
    # 为 builtin_templates_are_complete_readonly_copies 准备 go['mapping']['five_hour.percent'] 场景数据
    go["mapping"]["five_hour.percent"]["path"] = "$.other"
    # 核对 definition(…).request.url、definition 满足 builtin_templates_are_complete_readonly_copies 的预期契约
    assert definition().request.url == "https://opencode.ai/zen/go/v1/usage"
    # 核对 definition(…).response_mapping、definition 满足 builtin_templates_are_complete_readonly_copies 的预期契约
    assert definition().response_mapping["five_hour.percent"] == {"path": "$.usage.rolling.percent"}
    assert all(isinstance(entry, dict) and entry["path"] for item in templates for entry in item["mapping"].values())


def test_source_rejects_bare_string_mappings():
    with pytest.raises(QuotaSourceConfigurationError, match="quota_source_mapping_invalid"):
        definition({"five_hour.percent": "$.percent"})


def test_database_roundtrip_keeps_rich_mapping_objects():
    """Stored field recognition options must not be converted into Python repr strings."""
    # 为 database_roundtrip_keeps_rich_mapping_objects 准备 source 场景数据
    source = definition({"five_hour.request_count": {"path": "$.count", "type": "number", "label": "Requests"}})
    # 为 database_roundtrip_keeps_rich_mapping_objects 准备 row 场景数据
    row = ProviderQuotaSource(
        id=1,
        provider_id=7,
        name=source.name,
        version=1,
        resource_mode="quota_windows",
        acquisition_mode="active_http",
        auth_scheme="bearer_api_key",
        request_config={"method": "GET", "url": source.request.url},
        response_mapping=dict(source.response_mapping),
        host_allowlist={"hosts": ["opencode.ai"]},
        poll_enabled=True,
        poll_interval_seconds=1200,
        freshness_grace_seconds=300,
        failure_retry_min_seconds=60,
        failure_retry_max_seconds=3600,
        jitter_ratio=Decimal("0"),
        timeout_ms=5000,
        max_response_bytes=262144,
    )
    # 为 database_roundtrip_keeps_rich_mapping_objects 准备 loaded 场景数据
    loaded = quota_source_definition(row)
    # 核对 loaded.response_mapping、source.response_mapping 满足 database_roundtrip_keeps_rich_mapping_objects 的预期契约
    assert loaded.response_mapping == source.response_mapping
    # 核对 preview_response_mapping、loaded 满足 database_roundtrip_keeps_rich_mapping_objects 的预期契约
    assert preview_response_mapping(loaded, {"count": 2})["fields"][0]["value"] == 2


@pytest.mark.asyncio
async def test_system_configuration_creation_is_rejected_even_for_admin():
    """Platform administrators cannot create enterprise or system business quota sources."""
    # 为 system_configuration_creation_is_rejected_even_for_admin 准备 db 场景数据
    db = SimpleNamespace(rollback=AsyncMock(), execute=AsyncMock())
    # 保留 response 的实际执行结果，供 system_configuration_creation_is_rejected_even_for_admin 核对行为
    response = await api.create_quota_source(
        request(), {"scope": "system", "preset_code": "opencode_go_usage"}, db, user("admin")
    )
    # 核对 response.status_code 满足 system_configuration_creation_is_rejected_even_for_admin 的预期契约
    assert response.status_code == 403
    # 核对 system_configuration_creation_is_rejected_even_for_admin 的调用或失败契约，防止仅返回成功而漏验副作用
    db.execute.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("scope,owner", [("system", None), ("enterprise:8", 8)])
async def test_runtime_refuses_a_source_from_another_scope(scope, owner):
    """Runtime rejects legacy system bindings and cross-enterprise IDs before network I/O."""
    # 为 runtime_refuses_a_source_from_another_scope 准备 account 场景数据
    account = ProviderAccount(
        id=41,
        provider_id=7,
        provider_scope_key="enterprise:7",
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        availability_mode="quota_windows",
        manual_status="enabled",
        quota_source_id=1,
        quota_source_scope_key=scope,
    )
    # 为 runtime_refuses_a_source_from_another_scope 准备 provider 场景数据
    provider = SimpleNamespace(id=7, status="active")
    # 为 runtime_refuses_a_source_from_another_scope 准备 source 场景数据
    source = ProviderQuotaSource(
        id=1,
        provider_id=7,
        resource_mode="quota_windows",
        scope_key=scope,
        scope="system" if owner is None else "enterprise",
        enterprise_id=owner,
    )
    # 为 runtime_refuses_a_source_from_another_scope 准备 db 场景数据
    db = SimpleNamespace(scalar=AsyncMock(side_effect=[account, provider, source]))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 runtime_refuses_a_source_from_another_scope 通过
    with pytest.raises(AccountQuotaRuntimeError) as caught:
        # 等待 _load_target 完成 test_runtime_refuses_a_source_from_another_scope 此阶段的边界操作
        await _load_target(db, 41, "enterprise:7")
    # 核对 caught.value.code 满足 runtime_refuses_a_source_from_another_scope 的预期契约
    assert caught.value.code == "quota_source_not_found"


@pytest.mark.asyncio
async def test_delete_checks_account_references_then_allows_unreferenced_configuration(monkeypatch):
    """In-use deletion returns 409 and never deletes the source."""
    # 为 delete_checks_account_references_then_allows_unreferenced_configuration 准备 source 场景数据
    source = ProviderQuotaSource(id=5, scope="enterprise", scope_key="enterprise:7", enterprise_id=7)
    # 为 delete_checks_account_references_then_allows_unreferenced_configuration 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(api, "_quota_source", AsyncMock(return_value=source))
    # 为 delete_checks_account_references_then_allows_unreferenced_configuration 准备 db 场景数据
    db = SimpleNamespace(scalar=AsyncMock(return_value=1), delete=AsyncMock(), commit=AsyncMock(), rollback=AsyncMock())
    # 保留 response 的实际执行结果，供 delete_checks_account_references_then_allows_unreferenced_configuration 核对行为
    response = await api.delete_quota_source(5, request(), 7, db, user("enterprise_owner"))
    # 核对 response.status_code 满足 delete_checks_account_references_then_allows_unreferenced_configuration 的预期契约
    assert response.status_code == 409
    # 核对 delete_checks_account_references_then_allows_unreferenced_configuration 的调用或失败契约，防止仅返回成功而漏验副作用
    db.delete.assert_not_awaited()
    # 为 delete_checks_account_references_then_allows_unreferenced_configuration 准备 db.scalar.return_value 场景数据
    db.scalar.return_value = 0
    # 保留 response 的实际执行结果，供 delete_checks_account_references_then_allows_unreferenced_configuration 核对行为
    response = await api.delete_quota_source(5, request(), 7, db, user("enterprise_owner"))
    # 核对 response.status_code、json.loads、response.body 满足 delete_checks_account_references_then_allows_unreferenced_con…
    assert response.status_code == 200 and json.loads(response.body)["data"]["deleted"] is True
    # 核对 delete_checks_account_references_then_allows_unreferenced_configuration 的调用或失败契约，防止仅返回成功而漏验副作用
    db.delete.assert_awaited_once_with(source)


def test_retired_plugin_routes_are_not_registered():
    """Official Go usage is accessed through enterprise query routes only."""

    # 复用真实实现 app.main，避免在本模块复制其规则
    from app.main import create_app

    # OpenAPI 展开嵌套路由，避免把框架的内部挂载容器误判为接口缺失。
    routes = set(create_app().openapi()["paths"])
    # 核对 any、route、routes 满足 retired_plugin_routes_are_not_registered 的预期契约
    assert not any("provider-plugins" in route or "/plugin/" in route for route in routes)
    # 核对 routes 满足 retired_plugin_routes_are_not_registered 的预期契约
    assert "/api/v1/provider-accounts/{account_id}/usage-summary" in routes
