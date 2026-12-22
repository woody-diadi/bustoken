"""Independent processes must enforce route, task, resource and trace ownership."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 test_service_roles 使用标准接口完成其职责
import asyncio

# 装配 json 依赖，使 test_service_roles 使用标准接口完成其职责
import json

# 装配 os 依赖，使 test_service_roles 使用标准接口完成其职责
import os

# 装配 subprocess 依赖，使 test_service_roles 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 test_service_roles 使用标准接口完成其职责
import sys

# 装配 pytest 依赖，使 test_service_roles 使用标准接口完成其职责
import pytest

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import Settings

# 复用真实实现 app.core.event_context，避免在本模块复制其规则
from app.core.event_context import event_context, event_envelope, event_identity

# 复用真实实现 app.core.log_context，避免在本模块复制其规则
from app.core.log_context import get_trace_id, trace_id_context


# 定义函数 _process，接收 source
def _process(source: str, *arguments: str) -> dict:
    # 按此处筛选与映射规则准备 env，限定后续处理的数据范围
    env = {key: value for key, value in os.environ.items() if key != "BUSTOKEN_PROCESS_ROLE"}
    # 保留 result 的实际执行结果，供 _process 核对行为
    result = subprocess.run(
        [sys.executable, "-c", source, *arguments], text=True, capture_output=True, env=env, timeout=30
    )
    # 核对 result.returncode 满足 _process 的预期契约
    assert result.returncode == 0, result.stderr
    # 将 json.loads、result.stdout.splitlines 交还调用方，作为 _process 的处理结果
    return json.loads(result.stdout.splitlines()[-1])


# 验证 http_roles_partition_existing_urls_and_budgets 场景，使用独立测试输入和断言
def test_http_roles_partition_existing_urls_and_budgets() -> None:
    # 为 http_roles_partition_existing_urls_and_budgets 准备 snapshots 场景数据
    snapshots = {}
    # 逐轮处理 此处限定的输入，使 test_http_roles_partition_existing_urls_and_budgets 按声明的范围推进
    for role in ("main", "management", "gateway", "audit"):
        # 为 http_roles_partition_existing_urls_and_budgets 准备 snapshots[role] 场景数据
        snapshots[role] = _process(
            """
import importlib, json, sys
module = importlib.import_module("app." + sys.argv[1])
from app.core.database import _POOL_BUDGET, request_audit_engine
from app.domains import runtime
if sys.argv[1] in {'main', 'management'}:
    from app.domains.platform.permission_catalog import build_application_permission_catalog
    permissions = build_application_permission_catalog(module.app.routes)['all_permissions']
    assert 'function.list_audit_logs' in permissions
paths = set(module.app.openapi()["paths"]) - {"/health/live", "/health/ready"}
print(json.dumps({"paths": sorted(paths), "budget": _POOL_BUDGET.total,
                  "audit_pool": request_audit_engine is not None, "gateway_runtime": runtime._gateway_runtime_builder is not None,
                  "audit_middleware": module.app.state.request_audit_enabled}))
""",
            role,
        )
    # 按此处筛选与映射规则准备 (default, management, gateway, audit)，限定后续处理的数据范围
    default, management, gateway, audit = (set(snapshots[key]["paths"]) for key in snapshots)
    # 核对 default、management 满足 http_roles_partition_existing_urls_and_budgets 的预期契约
    assert default == management
    # 核对 management、gateway、audit 满足 http_roles_partition_existing_urls_and_budgets 的预期契约
    assert not (management & gateway or management & audit or gateway & audit)
    # 核对 gateway 满足 http_roles_partition_existing_urls_and_budgets 的预期契约
    assert "/v1/chat/completions" in gateway
    # 核对 audit 满足 http_roles_partition_existing_urls_and_budgets 的预期契约
    assert "/api/v1/content-safety/events" in audit
    # 核对 management 满足 http_roles_partition_existing_urls_and_budgets 的预期契约
    assert "/api/v1/content-safety/workspace" in management
    # 核对 management 满足 http_roles_partition_existing_urls_and_budgets 的预期契约
    assert "/api/v1/enterprise-overdraft-policy" in management
    # 核对 snapshots 满足 http_roles_partition_existing_urls_and_budgets 的预期契约
    assert not snapshots["management"]["audit_pool"] and not snapshots["audit"]["audit_pool"]
    # 核对 snapshots 满足 http_roles_partition_existing_urls_and_budgets 的预期契约
    assert snapshots["gateway"]["audit_middleware"]
    # 核对 snapshots 满足 http_roles_partition_existing_urls_and_budgets 的预期契约
    assert not snapshots["audit"]["audit_middleware"]
    # 核对 snapshots 满足 http_roles_partition_existing_urls_and_budgets 的预期契约
    assert not snapshots["management"]["gateway_runtime"] and not snapshots["audit"]["gateway_runtime"]
    # The five independently budgeted roles retain their established total ceiling.
    settings = Settings(DEBUG=True)
    # 为 http_roles_partition_existing_urls_and_budgets 准备 total 场景数据
    total = sum(snapshots[key]["budget"] for key in ("management", "gateway", "audit"))
    # 推进 total 的累计状态，让后续判定包含本轮处理结果
    total += sum(
        settings.database_pool_budget(role, separate_audit=False, separate_licensing=True).total
        for role in ("audit-consumer", "poller")
    )
    # 核对 total 满足 http_roles_partition_existing_urls_and_budgets 的预期契约
    assert total == 42


# 验证 background_roles_partition_jobs_and_reject_cross_role_overrides 场景，使用独立测试输入和断言
def test_background_roles_partition_jobs_and_reject_cross_role_overrides() -> None:

    # 复用真实实现 app.background.registry，避免在本模块复制其规则
    from app.background.registry import AUDIT_JOBS, get_jobs

    # 为 background_roles_partition_jobs_and_reject_cross_role_overrides 准备 settings 场景数据
    settings = Settings(DEBUG=True)
    # 为 background_roles_partition_jobs_and_reject_cross_role_overrides 准备 business 场景数据
    business = get_jobs(settings)
    # 为 background_roles_partition_jobs_and_reject_cross_role_overrides 准备 audit 场景数据
    audit = get_jobs(settings, role="audit-consumer")
    # 核对 len、business、audit 满足 background_roles_partition_jobs_and_reject_cross_role_overrides 的预期契约
    assert len(business) == 17 and len(audit) == 4
    # 核对 AUDIT_JOBS、job.name、audit 满足 background_roles_partition_jobs_and_reject_cross_role_overrides 的预期契约
    assert {job.name for job in audit} == AUDIT_JOBS
    # 核对 all、job.enabled、business、audit 满足 background_roles_partition_jobs_and_reject_cross_role_overrides 的预期契约
    assert all(job.enabled for job in business + audit)
    # 核对 Settings.model_fields 满足 background_roles_partition_jobs_and_reject_cross_role_overrides 的预期契约
    assert "POLLER_LEGACY_COMBINED" not in Settings.model_fields
    # 核对 AUDIT_JOBS、job.name、business 满足 background_roles_partition_jobs_and_reject_cross_role_overrides 的预期契约
    assert not ({job.name for job in business} & AUDIT_JOBS)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 background_roles_partition_jobs_and_reject_cross_role_overrides 通过
    with pytest.raises(ValueError, match="ownership"):
        # 调用 get_jobs 完成 test_background_roles_partition_jobs_and_reject_cross_role_overrides 此阶段的边界操作
        get_jobs(settings.model_copy(update={"POLLER_ENABLED_JOBS": "audit-outbox"}))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 background_roles_partition_jobs_and_reject_cross_role_overrides 通过
    with pytest.raises(ValueError, match="ownership"):
        # 调用 get_jobs 完成 test_background_roles_partition_jobs_and_reject_cross_role_overrides 此阶段的边界操作
        get_jobs(
            settings.model_copy(update={"AUDIT_CONSUMER_ENABLED_JOBS": "gateway-settlement"}), role="audit-consumer"
        )


# 验证 event_context_isolated_for_parallel_items_and_missing_historical_trace 场景，使用独立测试输入和断言
async def test_event_context_isolated_for_parallel_items_and_missing_historical_trace() -> None:
    # 定义异步函数 item，接收 trace
    async def item(trace: str | None) -> tuple[str, dict]:
        # 为 item 准备 payload 场景数据
        payload = {"request_id": "r-" + str(trace), "event_id": "event-" + str(trace)}
        # 依据 trace 区分处理路径，保证 item 只执行适用分支
        if trace:
            # 为 item 准备 payload['trace_id'] 场景数据
            payload["trace_id"] = trace
        # 把资源使用限定在 event_context(payload) 内，退出时交还上下文管理器收尾
        with event_context(payload):
            # 等待 asyncio.sleep 完成 item 此阶段的边界操作
            await asyncio.sleep(0)
            # 将 get_trace_id、event_identity 交还调用方，作为 item 的处理结果
            return get_trace_id(), event_identity()

    # 把资源使用限定在 trace_id_context('batch-parent') 内，退出时交还上下文管理器收尾
    with trace_id_context("batch-parent"):
        # 为 event_context_isolated_for_parallel_items_and_missing_historical_trace 准备 (first, second, historical) 场景数据
        first, second, historical = await asyncio.gather(item("first"), item("second"), item(None))
        # 核对 get_trace_id 满足 event_context_isolated_for_parallel_items_and_missing_historical_trace 的预期契约
        assert get_trace_id() == "batch-parent"
        # 核对 event_identity 满足 event_context_isolated_for_parallel_items_and_missing_historical_trace 的预期契约
        assert event_identity() == {}
    # 核对 first、second 满足 event_context_isolated_for_parallel_items_and_missing_historical_trace 的预期契约
    assert first[0] == "first" and second[0] == "second"
    # 核对 historical 满足 event_context_isolated_for_parallel_items_and_missing_historical_trace 的预期契约
    assert historical[0] == "" and historical[1]["trace_missing"]
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 event_context_isolated_for_parallel_items_and_missing_historical_trace 通过
    with pytest.raises(ValueError, match="schema_version"), event_context({"schema_version": 2}):
        # 此分支无需额外操作，保留合法的空语句体
        pass


# 验证 event_envelope_keeps_original_trace_and_explicit_identity 场景，使用独立测试输入和断言
def test_event_envelope_keeps_original_trace_and_explicit_identity() -> None:
    # 把资源使用限定在 trace_id_context('original') 内，退出时交还上下文管理器收尾
    with trace_id_context("original"):
        # 为 event_envelope_keeps_original_trace_and_explicit_identity 准备 event 场景数据
        event = event_envelope(
            event_id="stable",
            event_type="gateway.settlement.requested",
            request_id="request",
            enterprise_id=42,
            payload={"reference": "usage-1"},
        )
    # 核对 event 满足 event_envelope_keeps_original_trace_and_explicit_identity 的预期契约
    assert event["trace_id"] == "original"
    # 核对 event 满足 event_envelope_keeps_original_trace_and_explicit_identity 的预期契约
    assert event["schema_version"] == 1 and event["event_id"] == "stable"
    # 核对 event 满足 event_envelope_keeps_original_trace_and_explicit_identity 的预期契约
    assert event["producer_service"] and event["producer_instance"]


# 验证 lifespan_initializes_only_owned_clients 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "role, expected",
    [
        ("gateway", {"upstream", "safety", "vault", "audit"}),
        ("management", {"safety", "vault"}),
        ("audit", set()),
    ],
)
async def test_lifespan_initializes_only_owned_clients(role, expected, monkeypatch) -> None:

    # 装配 asynccontextmanager 依赖，使 test_lifespan_initializes_only_owned_clients 使用标准接口完成其职责
    from contextlib import asynccontextmanager

    # 装配 SimpleNamespace 依赖，使 test_lifespan_initializes_only_owned_clients 使用标准接口完成其职责
    from types import SimpleNamespace

    # 装配 AsyncMock 依赖，使 test_lifespan_initializes_only_owned_clients 使用标准接口完成其职责
    from unittest.mock import AsyncMock

    # 装配 bootstrap, main 依赖，使 test_lifespan_initializes_only_owned_clients 使用标准接口完成其职责
    from app import bootstrap, main

    # 复用真实实现 app.domains.integrations，避免在本模块复制其规则
    from app.domains.integrations import request_audit

    # 复用真实实现 app.utils，避免在本模块复制其规则
    from app.utils import content_safety_client, redis_client, upstream_client, vault_client

    # 为 lifespan_initializes_only_owned_clients 准备 (entered, exited) 场景数据
    entered, exited = set(), set()

    # 定义函数 owned，接收 name
    def owned(name):
        # 定义异步函数 context，封装此处处理步骤
        @asynccontextmanager
        async def context():
            # 通过 entered.add 维护 context 的阶段集合，使后续成员处理基于最新状态
            entered.add(name)
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 向调用方逐项交付 空值
                yield
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 通过 exited.add 维护 context 的阶段集合，使后续成员处理基于最新状态
                exited.add(name)

        # 将 context 交还调用方，作为 owned 的处理结果
        return context

    # 为 lifespan_initializes_only_owned_clients 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main, "PROCESS_ROLE", role)
    # 为 lifespan_initializes_only_owned_clients 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main.settings, "validate_production_config", lambda: None)
    # 为 lifespan_initializes_only_owned_clients 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main, "check_startup_dependencies", lambda logger: None)
    # 为 lifespan_initializes_only_owned_clients 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main, "configure_scheduled_task_logging", lambda **kwargs: None)
    # 为 lifespan_initializes_only_owned_clients 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bootstrap, "validate_application_schema", AsyncMock())
    # 为 lifespan_initializes_only_owned_clients 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "close_redis", AsyncMock())
    # 为 lifespan_initializes_only_owned_clients 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr("app.core.database_cleanup.dispose_database_engines", AsyncMock())
    # 为 lifespan_initializes_only_owned_clients 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(upstream_client, "upstream_http_lifespan", owned("upstream"))
    # 为 lifespan_initializes_only_owned_clients 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(content_safety_client, "content_safety_http_lifespan", owned("safety"))
    # 为 lifespan_initializes_only_owned_clients 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(vault_client, "vault_http_lifespan", owned("vault"))
    # 为 lifespan_initializes_only_owned_clients 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(request_audit, "audit_delivery", owned("audit"))
    # 为 lifespan_initializes_only_owned_clients 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main, "monitor_resources", lambda *args, **kwargs: owned("monitor")())
    # 为 lifespan_initializes_only_owned_clients 准备 readiness 场景数据
    readiness = main.health.Readiness(AsyncMock(), AsyncMock(), timeout=1, cache_seconds=0)
    # 把资源使用限定在 main.lifespan(SimpleNamespace(state=SimpleNamespa… 内，退出时交还上下文管理器收尾
    async with main.lifespan(SimpleNamespace(state=SimpleNamespace(readiness=readiness))):
        # 核对 entered、expected 满足 lifespan_initializes_only_owned_clients 的预期契约
        assert entered == expected | {"monitor"}
        # 核对 readiness.phase 满足 lifespan_initializes_only_owned_clients 的预期契约
        assert readiness.phase == "ready"
    # 核对 exited、entered、readiness.phase 满足 lifespan_initializes_only_owned_clients 的预期契约
    assert exited == entered and readiness.phase == "stopping"


# 验证 audit_recording_failure_is_informational_for_gateway_readiness 场景，使用独立测试输入和断言
async def test_audit_recording_failure_is_informational_for_gateway_readiness(monkeypatch) -> None:

    # 装配 SimpleNamespace 依赖，使 test_audit_recording_failure_is_informational_for_gateway_readiness 使用标准接口完成其职责
    from types import SimpleNamespace

    # 装配 AsyncMock 依赖，使 test_audit_recording_failure_is_informational_for_gateway_readiness 使用标准接口完成其职责
    from unittest.mock import AsyncMock

    # 装配 Request 依赖，使 test_audit_recording_failure_is_informational_for_gateway_readiness 使用标准接口完成其职责
    from starlette.requests import Request

    # 复用真实实现 app.core，避免在本模块复制其规则
    from app.core import health

    # 复用真实实现 app.domains.integrations，避免在本模块复制其规则
    from app.domains.integrations import request_audit_monitor

    # 为 audit_recording_failure_is_informational_for_gateway_readiness 准备 readiness 场景数据
    readiness = health.Readiness(AsyncMock(), AsyncMock(), timeout=1, cache_seconds=0)
    # 调用 readiness.mark_started 完成 test_audit_recording_failure_is_informational_for_gateway_readiness 此阶段的边界操作
    readiness.mark_started()
    # 为 audit_recording_failure_is_informational_for_gateway_readiness 准备 app 场景数据
    app = SimpleNamespace(version="test", state=SimpleNamespace(service_role="gateway", readiness=readiness))

    # 定义函数 snapshot，接收 include_spool
    def snapshot(*, include_spool):
        # 核对 include_spool 满足 snapshot 的预期契约
        assert not include_spool
        # 将 此分支约定的值 交还调用方，作为 snapshot 的处理结果
        return {
            "recording": "unavailable",
            "counts": {"gaps": 2},
            "instance_id": "safe-producer-generation",
            "last_gap": {"request_id": "private"},
        }

    # 为 audit_recording_failure_is_informational_for_gateway_readiness 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(request_audit_monitor, "audit_health_snapshot", snapshot)
    # 保留 response 的实际执行结果，供 audit_recording_failure_is_informational_for_gateway_readiness 核对行为
    response = await health.ready_check(Request({"type": "http", "app": app}))
    # 恢复 payload 的结构化输入，后续逻辑只处理解析后的数据形状
    payload = json.loads(response.body)
    # 核对 response.status_code 满足 audit_recording_failure_is_informational_for_gateway_readiness 的预期契约
    assert response.status_code == 200
    # 核对 payload 满足 audit_recording_failure_is_informational_for_gateway_readiness 的预期契约
    assert payload["data"]["audit_recording"] == {
        "recording": "unavailable",
        "counts": {"gaps": 2},
        "producer_instance_id": "safe-producer-generation",
    }
    # 核对 response.body.decode 满足 audit_recording_failure_is_informational_for_gateway_readiness 的预期契约
    assert "private" not in response.body.decode()
    # 完成 readiness.close 的资源收尾，避免 test_audit_recording_failure_is_informational_for_gateway_readiness 结束后继续占用该资源
    await readiness.close()


# 验证 audit_consumer_rejects_misspelled_job_independently_of_poller_wildcard 场景，使用独立测试输入和断言
def test_audit_consumer_rejects_misspelled_job_independently_of_poller_wildcard() -> None:

    # 复用真实实现 app.background.registry，避免在本模块复制其规则
    from app.background.registry import get_jobs

    # 核对此路径按约定抛出异常，避免把无错误返回误判为 audit_consumer_rejects_misspelled_job_independently_of_poller_wildcard 通过
    with pytest.raises(ValueError, match="Unknown Poller job"):
        # 调用 get_jobs 完成 test_audit_consumer_rejects_misspelled_job_independently_of_poller_wildcard 此阶段的边界操作
        get_jobs(
            Settings(
                DEBUG=True,
                POLLER_ENABLED_JOBS="*",
                AUDIT_CONSUMER_ENABLED_JOBS="request-adu it",
            ),
            role="audit-consumer",
        )


# 验证 removed_combined_role_rejected_before_database_or_http_initialization 场景，使用独立测试输入和断言
def test_removed_combined_role_rejected_before_database_or_http_initialization() -> None:
    # 保留 result 的实际执行结果，供 removed_combined_role_rejected_before_database_or_http_initialization 核对行为
    result = _process("""
import importlib, json, os, sys
from app.core.service_role import HTTP_ROLES, PROCESS_ROLES, process_role, select_process_role
assert process_role() == 'management'
assert HTTP_ROLES == {'management', 'gateway', 'audit'}
assert PROCESS_ROLES == {'management', 'gateway', 'audit', 'poller', 'audit-consumer'}
try:
    select_process_role('api')
except ValueError:
    pass
else:
    raise AssertionError('combined role accepted')
os.environ['BUSTOKEN_PROCESS_ROLE'] = 'api'
try:
    importlib.import_module('app.main')
except ValueError:
    pass
else:
    raise AssertionError('combined HTTP application initialized')
assert 'app.core.database' not in sys.modules
print(json.dumps({'rejected': True}))
""")
    # 核对 result 满足 removed_combined_role_rejected_before_database_or_http_initialization 的预期契约
    assert result == {"rejected": True}


# 验证 removed_combined_role_cannot_obtain_a_database_budget 场景，使用独立测试输入和断言
def test_removed_combined_role_cannot_obtain_a_database_budget() -> None:
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 removed_combined_role_cannot_obtain_a_database_budget 通过
    with pytest.raises(ValueError, match="Unknown database pool role"):
        # 调用 Settings(…).database_pool_budget 完成 test_removed_combined_role_cannot_obtain_a_database_budget 此阶段的边界操作
        Settings(DEBUG=True).database_pool_budget("api", separate_audit=True)
