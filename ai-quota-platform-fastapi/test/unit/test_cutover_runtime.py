"""Clean-cut runtime contracts for the terminal accounting application."""

# 模块说明：实现 test_cutover_runtime 的职责、边界和可观察行为。

# 装配 Path 依赖，使 test_cutover_runtime 使用标准接口完成其职责
from pathlib import Path

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import api as accounting_api

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderQuotaSource

# 复用真实实现 app.domains.supply.quota_runtime.worker，避免在本模块复制其规则
from app.domains.supply.quota_runtime.worker import quota_source_definition

# 复用真实实现 tools.http_contract，避免在本模块复制其规则
from tools.http_contract import full_schema


# 准备 PROJECT_ROOT，作为当前流程的中间状态或输出数据。
PROJECT_ROOT = Path(__file__).resolve().parents[2]


# 业务意图：验证 方法 test_openapi_exposes_split_v1_domains_and_protocol_routes 覆盖的业务场景、约束条件和异常边界。
def test_openapi_exposes_split_v1_domains_and_protocol_routes() -> None:
    """验证 方法 test_openapi_exposes_split_v1_domains_and_protocol_routes 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 set 获取 paths，供后续业务分支继续处理。
    paths = set(full_schema()["paths"])
    # 准备 required，作为当前流程的中间状态或输出数据。
    required = {
        "/v1/chat/completions",
        "/v1/messages",
        "/v1/responses",
        "/api/v1/providers",
        "/api/v1/quota-accounts",
        "/api/v1/quota-eq-rate-catalogs",
        "/api/v1/costs/overview",
        "/api/v1/usage",
        "/api/v1/analytics/overview",
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert required <= paths
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        not {
            "/api/v1/quota-pools",
            "/api/v1/quota-source-lots",
            "/api/v1/quota-grants",
            "/api/v1/budget-accounts",
            "/api/v1/rates",
        }
        & paths
    )


# 业务意图：验证 方法 test_accounting_router_only_owns_request_and_usage_facts 覆盖的业务场景、约束条件和异常边界。
def test_accounting_router_only_owns_request_and_usage_facts() -> None:
    """验证 方法 test_accounting_router_only_owns_request_and_usage_facts 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 paths，作为当前流程的中间状态或输出数据。
    paths = {route.path for route in accounting_api.router.routes}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert paths == {
        "/api/v1/usage",
        "/api/v1/usage/export",
        "/api/v1/usage/{usage_id}/reconcile",
        "/api/v1/export-jobs/{job_id}",
        "/api/v1/gateway-requests",
        "/api/v1/gateway-requests/{request_id}",
        "/api/v1/provider-attempts",
        "/api/v1/dashboard/overview",
    }


# 业务意图：验证 方法 test_superseded_runtime_modules_are_physically_absent 覆盖的业务场景、约束条件和异常边界。
def test_superseded_runtime_modules_are_physically_absent() -> None:
    """验证 方法 test_superseded_runtime_modules_are_physically_absent 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 removed，作为当前流程的中间状态或输出数据。
    removed = (
        "app/core/services/proxy_service.py",
        "app/core/services/quota_service.py",
        "app/core/services/supply_v2_bridge.py",
        "app/models/provider.py",
        "app/models/provider_account.py",
        "app/models/quota.py",
        "app/models/usage_log.py",
        "app/services/deduction_service.py",
        "app/services/dashboard_service.py",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(not (PROJECT_ROOT / relative).exists() for relative in removed)


# 业务意图：验证 方法 test_quota_source_is_composed_from_persisted_configuration 覆盖的业务场景、约束条件和异常边界。
def test_quota_source_is_composed_from_persisted_configuration() -> None:
    """验证 方法 test_quota_source_is_composed_from_persisted_configuration 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 ProviderQuotaSource 获取 row，供后续业务分支继续处理。
    row = ProviderQuotaSource(
        provider_id=3,
        name="quota_endpoint",
        version=4,
        resource_mode="quota_windows",
        acquisition_mode="active_http",
        auth_scheme="bearer_api_key",
        request_config={
            "method": "GET",
            "url": "https://quota.example.com/v1/usage",
            "headers": {"Accept": "application/json"},
        },
        response_mapping={"weekly.utilization": {"path": "$.limits.weekly.used_ratio"}},
        host_allowlist={"hosts": ["quota.example.com"]},
        timeout_ms=2500,
        max_response_bytes=65536,
        poll_enabled=True,
        poll_interval_seconds=60,
        freshness_grace_seconds=120,
        failure_retry_min_seconds=30,
        failure_retry_max_seconds=300,
        jitter_ratio="0.1",
    )

    # 调用 quota_source_definition 获取 definition，供后续业务分支继续处理。
    definition = quota_source_definition(row)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert definition.provider_id == 3
    # 保证内部不变量成立，避免无效状态继续传播。
    assert definition.request.url == "https://quota.example.com/v1/usage"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert definition.host_allowlist == frozenset({"quota.example.com"})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert definition.poll_policy.failure_retry_max_seconds == 300
