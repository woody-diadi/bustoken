"""Provider rules, tenant authorization and recorded client responses through real ASGI."""

# Tests use disposable SQLite tables and synthetic HTTP upstreams; no live provider is called.
from __future__ import annotations

# 装配 AsyncIterator 依赖，使 test_provider_error_mapping 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 deepcopy 依赖，使 test_provider_error_mapping 使用标准接口完成其职责
from copy import deepcopy

# 装配 json 依赖，使 test_provider_error_mapping 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_provider_error_mapping 使用标准接口完成其职责
from pathlib import Path

# 装配 SimpleNamespace 依赖，使 test_provider_error_mapping 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_provider_error_mapping 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_provider_error_mapping 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 捕获预算与生产配置一致，不依赖已移除的固定大小常量。
from app.core.config import settings

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import TraceMiddleware

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import proxy_api

# 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import GatewayResponse, UpstreamResponseError

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit as audit

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit_api

# 复用真实实现 app.domains.integrations.request_audit_middleware，避免在本模块复制其规则
from app.domains.integrations.request_audit_middleware import RequestAuditMiddleware

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEvent

# 复用真实实现 app.domains.integrations.response_capture，避免在本模块复制其规则
from app.domains.integrations.response_capture import ResponseCapture

# 复用真实实现 app.domains.platform.models，避免在本模块复制其规则
from app.domains.platform.models import User

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import error_mapping as mapping

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import error_mapping_api as api

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import error_mapping_cache as cache

# 复用真实实现 app.domains.supply.error_mapping_models，避免在本模块复制其规则
from app.domains.supply.error_mapping_models import ProviderErrorMapping

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider

# 复用真实实现 test.integration.test_gateway_trace_id，避免在本模块复制其规则
from test.integration.test_gateway_trace_id import PROTOCOLS, request_options

# 复用真实实现 test.unit.test_request_audit，避免在本模块复制其规则
from test.unit.test_request_audit import audit_db as audit_db

# 复用真实实现 test.unit.test_request_audit，避免在本模块复制其规则
from test.unit.test_request_audit import rows


# The UI and runtime use these same ordinary messages without status/type substitutions.
BASE = "/api/v1/provider-error-mappings"
# 为 provider_error_mapping 准备 DRAFT 场景数据
DRAFT = {
    "provider_id": 11,
    "name": "quota message",
    "match_type": "exact",
    "pattern": "余额不足",
    "replacement": "请联系企业管理员",
    "priority": 10,
    "enabled": True,
}


@pytest.fixture(autouse=True)
def isolated_mapping_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep unit tests isolated from real Redis and each other's fallback state."""
    # Redis 行为由独立真实进程验收；本组接口测试只使用自己的数据库与降级缓存。
    monkeypatch.setattr(cache, "get_redis", AsyncMock(return_value=None))
    # 为 isolated_mapping_cache 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(cache, "mapping_cache", cache.ErrorMappingCache())


@pytest.fixture
async def mapping_db(
    audit_db: async_sessionmaker, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[async_sessionmaker]:
    """Extend the durable audit fixture with real provider and mapping tables."""
    # SQLite receives only the CONCAT compatibility function; MySQL constraints have separate real tests.
    engine = audit_db.kw["bind"]
    # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
    async with engine.begin() as connection:
        # 等待 connection.run_sync 完成 mapping_db 此阶段的边界操作
        await connection.run_sync(
            lambda sync: sync.connection.dbapi_connection.create_function(
                "CONCAT", -1, lambda *values: "".join(str(value) for value in values)
            )
        )
        # 等待 connection.run_sync 完成 mapping_db 此阶段的边界操作
        await connection.run_sync(Provider.__table__.create)
        # 等待 connection.run_sync 完成 mapping_db 此阶段的边界操作
        await connection.run_sync(ProviderErrorMapping.__table__.create)
    # 把资源使用限定在 audit_db() 内，退出时交还上下文管理器收尾
    async with audit_db() as db:
        # 逐轮处理 此处限定的输入，使 mapping_db 按声明的范围推进
        for identity, enterprise in ((11, 7), (12, 7), (21, 8)):
            # 通过 db.add 维护 mapping_db 的阶段集合，使后续成员处理基于最新状态
            db.add(
                Provider(
                    id=identity,
                    enterprise_id=enterprise,
                    scope="enterprise",
                    scope_key=f"enterprise:{enterprise}",
                    code=f"provider-{identity}",
                    name=f"Provider {identity}",
                    provider_type="openai",
                    api_base_url="https://synthetic.invalid",
                )
            )
        # 提交事务，使本次数据库变更生效
        await db.commit()
    # 为 mapping_db 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(mapping, "async_session", audit_db)
    # 向调用方逐项交付 audit_db
    yield audit_db


@pytest.fixture
async def client(mapping_db: async_sessionmaker) -> AsyncIterator[httpx.AsyncClient]:
    """Mount real rules, proxy and audit routes with owner authentication."""
    # Only authentication and external runtime construction are replaced, never API scope or the matcher.
    app = FastAPI()
    # 逐轮处理 api.router、proxy_api.router、request_audit_api.router，使 client 按声明的范围推进
    for router in (api.router, proxy_api.router, request_audit_api.router):
        # 调用 app.include_router 完成 client 此阶段的边界操作
        app.include_router(router)
    # 调用 app.add_middleware 完成 client 此阶段的边界操作
    app.add_middleware(RequestAuditMiddleware)
    # 调用 app.add_middleware 完成 client 此阶段的边界操作
    app.add_middleware(TraceMiddleware)

    async def database() -> AsyncIterator:
        """Supply independent sessions to each real route."""
        # Sessions own their transaction boundaries exactly as in production.
        async with mapping_db() as db:
            # 向调用方逐项交付 db
            yield db

    # 为 client 准备 app.dependency_overrides[api.get_db] 场景数据
    app.dependency_overrides[api.get_db] = database
    # 为 client 绑定 app.dependency_overrides[get_current_user] 回调，使后续调用复用同一处理规则
    app.dependency_overrides[get_current_user] = lambda: User(id=1, role="enterprise_owner", enterprise_id=7)
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://mapping.test") as value:
        # 为 client 准备 value.test_app 场景数据
        value.test_app = app
        # 向调用方逐项交付 value
        yield value


def test_only_error_messages_change_and_original_evidence_is_immutable() -> None:
    """Only explicit error paths change; code, type, trace and accounting evidence are preserved."""
    # A regex hit replaces the whole message literally; replacement syntax is intentionally not expanded.
    rule = mapping.MessageRule(1, "regex", "不足", "联系 $1 管理员", mapping.compile_pattern("不足"))
    # 为 only_error_messages_change_and_original_evidence_is_immutable 准备 mapper 场景数据
    mapper = mapping.ResponseErrorMapper(
        7, 11, (rule, mapping.MessageRule(2, "exact", "联系 $1 管理员", "must not chain"))
    )
    # 为 only_error_messages_change_and_original_evidence_is_immutable 准备 original 场景数据
    original = {
        "error": {"message": "余额不足", "code": "不足", "type": "不足"},
        "trace_id": "trace",
        "choices": [{"message": {"content": "余额不足"}}],
        "message": "余额不足",
        "response": {"error": {"message": "余额不足", "code": "original"}},
    }
    # 为 only_error_messages_change_and_original_evidence_is_immutable 准备 saved 场景数据
    saved = deepcopy(original)
    # 保留 (result, matches) 的实际执行结果，供 only_error_messages_change_and_original_evidence_is_immutable 核对行为
    result, matches = mapper.apply(original)
    # 核对 matches、original、saved、result 满足 only_error_messages_change_and_original_evidence_is_immutable 的预期契约
    assert matches == [1] and original == saved and result is not original
    # 核对 result 满足 only_error_messages_change_and_original_evidence_is_immutable 的预期契约
    assert result["error"] == {"message": "联系 $1 管理员", "code": "不足", "type": "不足"}
    # 核对 result 满足 only_error_messages_change_and_original_evidence_is_immutable 的预期契约
    assert result["response"]["error"]["message"] == "联系 $1 管理员"
    # 核对 result、original 满足 only_error_messages_change_and_original_evidence_is_immutable 的预期契约
    assert result["choices"] == original["choices"] and result["message"] == "余额不足"
    # 核对 result 满足 only_error_messages_change_and_original_evidence_is_immutable 的预期契约
    assert result["trace_id"] == "trace"


@pytest.mark.parametrize("message", ["low balance ", "LOW BALANCE", "balance low", ""])
def test_exact_miss_preserves_the_original_object(message: str) -> None:
    """An exact match is sensitive to whitespace and case, and misses do not reserialize content."""
    # Exact matching must not become a substring search or implicit normalization.
    value = {"error": {"message": message}}
    # 为 exact_miss_preserves_the_original_object 准备 mapper 场景数据
    mapper = mapping.ResponseErrorMapper(7, 11, (mapping.MessageRule(1, "exact", "low balance", "mapped"),))
    # 保留 (result, matches) 的实际执行结果，供 exact_miss_preserves_the_original_object 核对行为
    result, matches = mapper.apply(value)
    # 核对 result、value、matches 满足 exact_miss_preserves_the_original_object 的预期契约
    assert result is value and matches == []


@pytest.mark.parametrize("pattern", ["[", "(?<=x)y", "(x)\\1"])
async def test_invalid_regex_cannot_be_saved_or_previewed(client: httpx.AsyncClient, pattern: str) -> None:
    """Use the actual runtime regex engine for both draft preview and saving."""
    # Unsupported backtracking constructs are rejected before persistence.
    for suffix, extra in (("", {}), ("/preview", {"message": "x"})):
        # 保留 response 的实际执行结果，供 invalid_regex_cannot_be_saved_or_previewed 核对行为
        response = await client.post(BASE + suffix, json={**DRAFT, "match_type": "regex", "pattern": pattern, **extra})
        # 核对 response.status_code、response.text 满足 invalid_regex_cannot_be_saved_or_previewed 的预期契约
        assert response.status_code == 400 and "ERROR_MAPPING_INVALID_REGEX" in response.text
    # 核对 Await.json、client.get、BASE 满足 invalid_regex_cannot_be_saved_or_previewed 的预期契约
    assert (await client.get(BASE)).json()["data"]["total"] == 0


async def test_owner_crud_preview_and_strict_contract(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exercise create/update/preview/delete without permitting enterprise or protocol overrides."""
    # Provider choices and the list are filtered independently by the server.
    assert [p["id"] for p in (await client.get(BASE + "/providers")).json()["data"]["items"]] == [11, 12]
    # 为 owner_crud_preview_and_strict_contract 准备 preview 场景数据
    preview = await client.post(BASE + "/preview", json={**DRAFT, "message": "余额不足"})
    # 核对 preview.json 满足 owner_crud_preview_and_strict_contract 的预期契约
    assert preview.json()["data"] == {"matched": True, "original_message": "余额不足", "message": "请联系企业管理员"}
    # 为 owner_crud_preview_and_strict_contract 准备 created 场景数据
    created = await client.post(BASE, json=DRAFT)
    # 核对 created.status_code 满足 owner_crud_preview_and_strict_contract 的预期契约
    assert created.status_code == 201
    # 为 owner_crud_preview_and_strict_contract 准备 rule 场景数据
    rule = created.json()["data"]
    # 核对 rule 满足 owner_crud_preview_and_strict_contract 的预期契约
    assert rule["enterprise_id"] == 7 and "provider_scope_key" not in rule
    # 为 owner_crud_preview_and_strict_contract 准备 changed 场景数据
    changed = await client.put(f"{BASE}/{rule['id']}", json={**DRAFT, "enabled": False, "replacement": "新文案"})
    # 核对 changed.status_code、changed.json 满足 owner_crud_preview_and_strict_contract 的预期契约
    assert changed.status_code == 200 and changed.json()["data"]["enabled"] is False
    # 核对 Await.rules、mapping.load_mapper 满足 owner_crud_preview_and_strict_contract 的预期契约
    assert not (await mapping.load_mapper(7, 11)).rules
    # 核对 Await.status_code、client.put、BASE、DRAFT、rule 满足 owner_crud_preview_and_strict_contract 的预期契约
    assert (await client.put(f"{BASE}/{rule['id']}", json={**DRAFT, "provider_id": 12})).status_code == 400
    # Code/type/status/enterprise cannot silently become editable fields.
    for extra in ({"code": "new"}, {"type": "new"}, {"status_code": 200}, {"enterprise_id": 8}):
        # 核对 Await.status_code、client.post、BASE、DRAFT、extra 满足 owner_crud_preview_and_strict_contract 的预期契约
        assert (await client.post(BASE, json={**DRAFT, **extra})).status_code == 422
    # 为 owner_crud_preview_and_strict_contract 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(api.settings, "DELETE_MODE", "logical")
    # 核对 Await.status_code、client.delete、BASE、rule 满足 owner_crud_preview_and_strict_contract 的预期契约
    assert (await client.delete(f"{BASE}/{rule['id']}")).status_code == 200
    # 核对 Await.json、client.get、BASE 满足 owner_crud_preview_and_strict_contract 的预期契约
    assert (await client.get(BASE)).json()["data"]["items"] == []
    # 核对 Await.status_code、client.put、DRAFT、BASE、rule 满足 owner_crud_preview_and_strict_contract 的预期契约
    assert (await client.put(f"{BASE}/{rule['id']}", json=DRAFT)).status_code == 404


@pytest.mark.parametrize(
    "role", ["admin", "finance_admin", "operations_admin", "department_admin", "project_manager", "employee"]
)
async def test_every_mapping_operation_requires_the_enterprise_owner(client: httpx.AsyncClient, role: str) -> None:
    """Platform administrator status must not bypass the explicitly owner-only feature."""
    # Test every route, including read-only provider choices and draft previews.
    client.test_app.dependency_overrides[get_current_user] = lambda: User(id=2, role=role, enterprise_id=7)
    # 逐轮处理 BASE、DRAFT，使 test_every_mapping_operation_requires_the_enterprise_owner 按声明的范围推进
    for method, path, body in [
        ("GET", BASE, None),
        ("GET", BASE + "/providers", None),
        ("POST", BASE, DRAFT),
        ("POST", BASE + "/preview", {**DRAFT, "message": "余额不足"}),
        ("PUT", BASE + "/1", DRAFT),
        ("DELETE", BASE + "/1", None),
    ]:
        # 核对 Await.status_code、client.request、method、path、body 满足 every_mapping_operation_requires_the_enterprise_owner…
        assert (await client.request(method, path, json=body)).status_code == 403


async def test_cross_enterprise_and_provider_rules_never_apply(
    client: httpx.AsyncClient, mapping_db: async_sessionmaker
) -> None:
    """Foreign IDs cannot be enumerated, changed or used to map a response."""
    # Saving for another enterprise's provider and filtering by it both return an indistinguishable 404.
    assert (await client.post(BASE, json={**DRAFT, "provider_id": 21})).status_code == 404
    # 核对 Await.status_code、client.get、BASE 满足 cross_enterprise_and_provider_rules_never_apply 的预期契约
    assert (await client.get(BASE, params={"provider_id": 21})).status_code == 404
    # 为 cross_enterprise_and_provider_rules_never_apply 准备 created 场景数据
    created = (await client.post(BASE, json=DRAFT)).json()["data"]
    # 核对 Await.rules、mapping.load_mapper 满足 cross_enterprise_and_provider_rules_never_apply 的预期契约
    assert not (await mapping.load_mapper(7, 12)).rules
    # 核对 Await.rules、mapping.load_mapper 满足 cross_enterprise_and_provider_rules_never_apply 的预期契约
    assert not (await mapping.load_mapper(8, 11)).rules
    # 核对 Await.rules[索引].id、created、Await.rules、mapping.load_mapper 满足 cross_enterprise_and_provider_rules_never_apply …
    assert (await mapping.load_mapper(7, 11)).rules[0].id == created["id"]
    # 为 test_cross_enterprise_and_provider_rules_never_apply 绑定 client.test_app.dependency_overrides[get_current_user] …
    client.test_app.dependency_overrides[get_current_user] = lambda: User(
        id=2, role="enterprise_owner", enterprise_id=8
    )
    # 核对 Await.json、client.get、BASE 满足 cross_enterprise_and_provider_rules_never_apply 的预期契约
    assert (await client.get(BASE)).json()["data"]["items"] == []
    # 逐轮处理 此处限定的输入，使 test_cross_enterprise_and_provider_rules_never_apply 按声明的范围推进
    for method in ("PUT", "DELETE"):
        # 核对 Await.status_code、client.request、method、BASE、DRAFT 满足 cross_enterprise_and_provider_rules_never_apply 的预期契约
        assert (
            await client.request(method, f"{BASE}/{created['id']}", json=DRAFT if method == "PUT" else None)
        ).status_code == 404


async def test_priority_ties_and_rule_limit(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Read ordering and first-hit semantics agree, including tied priorities."""
    # Older rules win ties even if an exact rule was added after a regular expression.
    monkeypatch.setattr(api, "MAX_RULES", 3)
    # 为 priority_ties_and_rule_limit 准备 first 场景数据
    first = (await client.post(BASE, json={**DRAFT, "priority": 1})).json()["data"]
    # 为 priority_ties_and_rule_limit 准备 winner 场景数据
    winner = (
        await client.post(
            BASE, json={**DRAFT, "priority": 20, "match_type": "regex", "pattern": "不足", "replacement": "winner"}
        )
    ).json()["data"]
    # 为 priority_ties_and_rule_limit 准备 last 场景数据
    last = (await client.post(BASE, json={**DRAFT, "priority": 20, "replacement": "late"})).json()["data"]
    # 核对 Await.status_code、client.post、BASE、DRAFT 满足 priority_ties_and_rule_limit 的预期契约
    assert (await client.post(BASE, json=DRAFT)).status_code == 409
    # 核对 r、winner、last、first、Await.json 满足 priority_ties_and_rule_limit 的预期契约
    assert [r["id"] for r in (await client.get(BASE)).json()["data"]["items"]] == [
        winner["id"],
        last["id"],
        first["id"],
    ]
    # 保留 (result, ids) 的实际执行结果，供 priority_ties_and_rule_limit 核对行为
    result, ids = (await mapping.load_mapper(7, 11)).apply({"error": {"message": "余额不足"}})
    # 核对 ids、result、winner 满足 priority_ties_and_rule_limit 的预期契约
    assert result["error"]["message"] == "winner" and ids == [winner["id"]]


@pytest.mark.parametrize(("path", "protocol"), PROTOCOLS)
@pytest.mark.parametrize(
    "mode", ["mapped", "miss", "other_provider", "success", "text_error", "open_error", "semantic_error", "no_message"]
)
async def test_json_response_and_durable_snapshots(
    client: httpx.AsyncClient,
    mapping_db: async_sessionmaker,
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    protocol: str,
    mode: str,
) -> None:
    """The HTTP client, durable event, projection and owner detail agree on the final response."""
    # Real saved rules are loaded using identities supplied by the dispatched attempt.
    rule = (await client.post(BASE, json=DRAFT)).json()["data"]
    # 为 json_response_and_durable_snapshots 准备 original 场景数据
    original = {
        "error": {"message": "余额不足" if mode != "miss" else "different", "code": "quota", "type": "upstream"},
        "vendor_detail": 9,
    }
    # 为 json_response_and_durable_snapshots 准备 provider 场景数据
    provider = 12 if mode == "other_provider" else 11

    async def handle(**kwargs: object) -> GatewayResponse:
        """Provide an actual provider error or successful result at the dispatch boundary."""
        # Audit identity comes from authentication, never from a client-selected enterprise field.
        await audit.emit(enterprise_id=7, stage="upstream")
        # 根据 mode 识别可提前完成的路径，避免继续执行后续步骤
        if mode == "success":
            # 将 GatewayResponse、provider 交还调用方，作为 handle 的处理结果
            return GatewayResponse(data={"message": "余额不足", "choices": []}, enterprise_id=7, provider_id=provider)
        # 依据 mode 区分处理路径，保证 handle 只执行适用分支
        if mode in {"semantic_error", "no_message"}:
            # 为 handle 准备 payload 场景数据
            payload = original if mode == "semantic_error" else {"type": "error", "error": {"code": "quota"}}
            # 将 GatewayResponse、payload、provider 交还调用方，作为 handle 的处理结果
            return GatewayResponse(data=payload, enterprise_id=7, provider_id=provider)
        # 为 handle 准备 raw 场景数据
        raw = "余额不足".encode() if mode == "text_error" else json.dumps(original, ensure_ascii=False).encode()
        # 终止 handle 此条失败路径，将异常交给调用方决定后续处理
        raise UpstreamResponseError(429, raw, {"retry-after": "7"}, enterprise_id=7, provider_id=provider)

    # 为 json_response_and_durable_snapshots 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "build_runtime", AsyncMock(return_value={}))
    # 为 json_response_and_durable_snapshots 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        proxy_api, "GatewayOrchestrator", lambda _: SimpleNamespace(handle_non_stream=handle, open_stream=handle)
    )
    # 保留 response 的实际执行结果，供 json_response_and_durable_snapshots 核对行为
    response = await client.post(path, **request_options(protocol, stream=mode == "open_error"))
    # 核对 response.status_code、mode 满足 json_response_and_durable_snapshots 的预期契约
    assert response.status_code == (200 if mode in {"success", "semantic_error", "no_message"} else 429)
    # 依据 mode 区分处理路径，保证 test_json_response_and_durable_snapshots 只执行适用分支
    if mode != "success":
        # 依据 mode 区分处理路径，保证 test_json_response_and_durable_snapshots 只执行适用分支
        if mode not in {"semantic_error", "no_message"}:
            # 核对 response.headers 满足 json_response_and_durable_snapshots 的预期契约
            assert response.headers["retry-after"] == "7"
        # 核对 response.headers、response.json 满足 json_response_and_durable_snapshots 的预期契约
        assert response.json()["trace_id"] == response.headers["x-trace-id"]
    # 等待 audit.run_request_audit_pass 完成 test_json_response_and_durable_snapshots 此阶段的边界操作
    await audit.run_request_audit_pass()
    # 为 json_response_and_durable_snapshots 准备 (entry,) 场景数据
    (entry,) = await rows(mapping_db)
    # 为 json_response_and_durable_snapshots 准备 mapped 场景数据
    mapped = mode in {"mapped", "text_error", "open_error", "semantic_error"}
    # 依据 mode 区分处理路径，保证 test_json_response_and_durable_snapshots 只执行适用分支
    if mode == "success":
        # 普通 message 不是错误，成功正文在两个字段及事件日志中都必须缺席。
        assert entry.client_response is None and entry.upstream_response is None
        # 核对 all、event、event.snapshot.get、rows、mapping_db 满足 json_response_and_durable_snapshots 的预期契约
        assert all(event.snapshot.get("client_response") is None for event in await rows(mapping_db, RequestAuditEvent))
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 response.text、entry.client_response 满足 json_response_and_durable_snapshots 的预期契约
        assert entry.client_response["body"] == response.text and entry.client_response["complete"] is True
    # 核对 entry.trace_id、entry.response_provider_id、provider、response.head… 满足 json_response_and_durable_snapshots 的预期契约
    assert entry.trace_id == response.headers["x-trace-id"] and entry.response_provider_id == provider
    # 核对 entry.mapped_rule_ids、mapped、rule 满足 json_response_and_durable_snapshots 的预期契约
    assert entry.mapped_rule_ids == ([rule["id"]] if mapped else [])
    # 依据 mapped 区分处理路径，保证 test_json_response_and_durable_snapshots 只执行适用分支
    if mapped:
        # 核对 json.loads、entry.upstream_response 满足 json_response_and_durable_snapshots 的预期契约
        assert json.loads(entry.upstream_response["body"])["error"]["message"] == "余额不足"
        # 核对 response.json 满足 json_response_and_durable_snapshots 的预期契约
        assert response.json()["error"]["message"] == "请联系企业管理员"
        # 核对 entry.client_response、entry.upstream_response 满足 json_response_and_durable_snapshots 的预期契约
        assert entry.client_response != entry.upstream_response
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 entry.client_response、entry.upstream_response 满足 json_response_and_durable_snapshots 的预期契约
        assert entry.client_response == entry.upstream_response
    # 依据 mode 区分处理路径，保证 test_json_response_and_durable_snapshots 只执行适用分支
    if mode not in {"success", "text_error", "no_message"}:
        # 核对 response.json 满足 json_response_and_durable_snapshots 的预期契约
        assert response.json()["error"]["code"] == "quota" and response.json()["error"]["type"] == "upstream"
        # 核对 response.json 满足 json_response_and_durable_snapshots 的预期契约
        assert response.json()["vendor_detail"] == 9
    # Editing rules after dispatch cannot rewrite existing response records.
    await client.put(f"{BASE}/{rule['id']}", json={**DRAFT, "replacement": "later"})
    # 为 json_response_and_durable_snapshots 准备 detail 场景数据
    detail = (await client.get(f"/api/v1/request-audit/{entry.id}")).json()["data"]
    # 核对 entry.client_response、detail 满足 json_response_and_durable_snapshots 的预期契约
    assert detail["response"]["client"] == entry.client_response
    # 核对 detail 满足 json_response_and_durable_snapshots 的预期契约
    assert "client_response" not in detail["entry"]
    # 核对 all、event、detail 满足 json_response_and_durable_snapshots 的预期契约
    assert all("client_response" not in event and "upstream_response" not in event for event in detail["timeline"])
    # 为 test_json_response_and_durable_snapshots 绑定 client.test_app.dependency_overrides[get_current_user] 回调，使后续调用复用同一…
    client.test_app.dependency_overrides[get_current_user] = lambda: User(
        id=2, role="enterprise_owner", enterprise_id=8
    )
    # 核对 Await.status_code、client.get、entry.id 满足 json_response_and_durable_snapshots 的预期契约
    assert (await client.get(f"/api/v1/request-audit/{entry.id}?enterprise_id=7")).status_code == 404
    # 为 test_json_response_and_durable_snapshots 绑定 client.test_app.dependency_overrides[get_current_user] 回调，使后续调用复用同一…
    client.test_app.dependency_overrides[get_current_user] = lambda: User(id=3, role="admin")
    # 核对 Await.json、client.get、entry.id 满足 json_response_and_durable_snapshots 的预期契约
    assert (await client.get(f"/api/v1/request-audit/{entry.id}")).json()["data"]["response"] is None


@pytest.mark.parametrize(("path", "protocol"), PROTOCOLS)
@pytest.mark.parametrize("hit", [True, False])
async def test_split_sse_messages_match_and_preserve_events(
    client: httpx.AsyncClient,
    mapping_db: async_sessionmaker,
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    protocol: str,
    hit: bool,
) -> None:
    """One-byte chunks, UTF-8 and SSE metadata survive mapping and durable recording."""
    # Match the declared protocol's real error envelope, including Responses' nested failed response.
    await client.post(BASE, json=DRAFT)
    # 为 split_sse_messages_match_and_preserve_events 准备 error 场景数据
    error = {"message": "余额不足" if hit else "different", "code": "quota", "type": "upstream"}
    # 为 split_sse_messages_match_and_preserve_events 准备 payload 场景数据
    payload = {"error": error}
    # 为 split_sse_messages_match_and_preserve_events 准备 event_name 场景数据
    event_name = "error"
    # 依据 protocol 区分处理路径，保证 test_split_sse_messages_match_and_preserve_events 只执行适用分支
    if protocol == "openai_responses":
        # 为 split_sse_messages_match_and_preserve_events 准备 payload 场景数据
        payload = {"type": "response.failed", "response": {"error": error, "id": "response-one"}}
        # 为 split_sse_messages_match_and_preserve_events 准备 event_name 场景数据
        event_name = "response.failed"
    # 依据 protocol 区分处理路径，保证 test_split_sse_messages_match_and_preserve_events 只执行适用分支
    elif protocol == "anthropic_messages":
        # 为 split_sse_messages_match_and_preserve_events 准备 payload['type'] 场景数据
        payload["type"] = "error"
    # 为 split_sse_messages_match_and_preserve_events 准备 first 场景数据
    first = b': heartbeat\r\ndata: {"choices":[{"delta":{"content":"ok"}}]}\r\n\r\n'
    # 为 split_sse_messages_match_and_preserve_events 准备 raw 场景数据
    raw = (
        first
        + f"event: {event_name}\r\nid: 17\r\nretry: 700\r\ndata: ".encode()
        + json.dumps(payload, ensure_ascii=False).encode()
        + b"\r\n\r\n"
    )

    async def chunks() -> AsyncIterator[bytes]:
        """Split even multibyte characters across transport reads."""
        # The stream parser must wait for complete events without modifying normal events.
        for byte in raw:
            # 向调用方逐项交付 bytes([byte])
            yield bytes([byte])

    async def open_stream(**kwargs: object) -> SimpleNamespace:
        """Return stream ownership metadata from the final selected provider."""
        # Production has the same immutable enterprise/provider properties on its live stream.
        await audit.emit(enterprise_id=7, stage="upstream")
        # 将 SimpleNamespace、chunks 交还调用方，作为 open_stream 的处理结果
        return SimpleNamespace(enterprise_id=7, provider_id=11, iter_bytes=chunks)

    # 为 split_sse_messages_match_and_preserve_events 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "build_runtime", AsyncMock(return_value={}))
    # 为 split_sse_messages_match_and_preserve_events 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "GatewayOrchestrator", lambda _: SimpleNamespace(open_stream=open_stream))
    # 保留 response 的实际执行结果，供 split_sse_messages_match_and_preserve_events 核对行为
    response = await client.post(path, **request_options(protocol, stream=True))
    # 等待 audit.run_request_audit_pass 完成 test_split_sse_messages_match_and_preserve_events 此阶段的边界操作
    await audit.run_request_audit_pass()
    # 为 split_sse_messages_match_and_preserve_events 准备 (entry,) 场景数据
    (entry,) = await rows(mapping_db)
    # 核对 response.content.startswith、first 满足 split_sse_messages_match_and_preserve_events 的预期契约
    assert response.content.startswith(first) and b"id: 17\r\nretry: 700\r\n" in response.content
    # 正常前缀确实发给客户端，但数据库只保留后面的错误帧。
    assert entry.client_response["body"] == response.text[len(first.decode()):]
    # 核对 entry.client_response 满足 split_sse_messages_match_and_preserve_events 的预期契约
    assert entry.client_response["scope"] == "error_events"
    # 核对 json.dumps、event.snapshot、rows、mapping_db、RequestAuditEvent 满足 split_sse_messages_match_and_preserve_events 的预…
    assert "heartbeat" not in json.dumps([event.snapshot for event in await rows(mapping_db, RequestAuditEvent)])
    # 核对 entry.upstream_response、entry.client_response 满足 split_sse_messages_match_and_preserve_events 的预期契约
    assert entry.upstream_response["content_type"] == entry.client_response["content_type"]
    # 核对 entry.client_response、entry.upstream_response、hit 满足 split_sse_messages_match_and_preserve_events 的预期契约
    assert (entry.client_response == entry.upstream_response) is (not hit)
    # 恢复 event 的结构化输入，后续逻辑只处理解析后的数据形状
    event = json.loads([line[6:] for line in response.text.splitlines() if line.startswith("data: ")][-1])
    # 为 split_sse_messages_match_and_preserve_events 准备 target 场景数据
    target = event["response"]["error"] if protocol == "openai_responses" else event["error"]
    # 核对 target、error、hit 满足 split_sse_messages_match_and_preserve_events 的预期契约
    assert target == {**error, "message": "请联系企业管理员" if hit else "different"}
    # 核对 event、response.headers 满足 split_sse_messages_match_and_preserve_events 的预期契约
    assert event["trace_id"] == response.headers["x-trace-id"]


def test_capture_is_bounded_and_utf8_chunks_are_joined() -> None:
    """Large responses are explicit prefixes and byte counts never imply a complete record."""
    # Network chunk boundaries must not corrupt multibyte characters in the stored response.
    capture = ResponseCapture()
    # 逐轮处理 Constant.encode，使 test_capture_is_bounded_and_utf8_chunks_are_joined 按声明的范围推进
    for byte in "错误".encode():
        # 通过 capture.append 维护 test_capture_is_bounded_and_utf8_chunks_are_joined 的阶段集合，使后续成员处理基于最新状态
        capture.append(bytes([byte]))
    # 核对 capture.snapshot 满足 capture_is_bounded_and_utf8_chunks_are_joined 的预期契约
    assert capture.snapshot(complete=True)["body"] == "错误"
    # 通过 capture.append 维护 test_capture_is_bounded_and_utf8_chunks_are_joined 的阶段集合，使后续成员处理基于最新状态
    capture.append(b"x" * settings.REQUEST_AUDIT_RESPONSE_MAX_BYTES)
    # 为 capture_is_bounded_and_utf8_chunks_are_joined 准备 snapshot 场景数据
    snapshot = capture.snapshot(complete=False)
    # 核对 snapshot 满足 capture_is_bounded_and_utf8_chunks_are_joined 的预期契约
    assert snapshot["truncated"] is True and snapshot["complete"] is False
    # 核对 snapshot、settings.REQUEST_AUDIT_RESPONSE_MAX_BYTES、len、Constant.… 满足 capture_is_bounded_and_utf8_chunks_are_jo…
    assert snapshot["total_bytes"] == settings.REQUEST_AUDIT_RESPONSE_MAX_BYTES + len("错误".encode())
    # 核对 settings.REQUEST_AUDIT_RESPONSE_MAX_BYTES、len、capture.data 满足 capture_is_bounded_and_utf8_chunks_are_joined 的预…
    assert len(capture.data) == settings.REQUEST_AUDIT_RESPONSE_MAX_BYTES


async def test_mapping_lookup_failure_keeps_upstream_response(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unavailable configuration must not replace a provider error with a local 500."""
    # No request body or configured pattern is logged on this fail-open path.
    monkeypatch.setattr(mapping, "async_session", lambda: (_ for _ in ()).throw(ConnectionError("private")))
    # 为 mapping_lookup_failure_keeps_upstream_response 准备 mapper 场景数据
    mapper = await mapping.load_mapper(7, 11)
    # 为 mapping_lookup_failure_keeps_upstream_response 准备 value 场景数据
    value = {"error": {"message": "original"}}
    # 核对 mapper.apply、value 满足 mapping_lookup_failure_keeps_upstream_response 的预期契约
    assert mapper.apply(value) == (value, [])


async def test_system_failure_records_the_final_500_body(
    mapping_db: async_sessionmaker,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A framework-generated error body must be observed before audit finalization."""

    # 装配 main 依赖，使 test_system_failure_records_the_final_500_body 使用标准接口完成其职责
    from app import main

    # 复用真实实现 app.core，避免在本模块复制其规则
    from app.core import capacity

    # 复用真实实现 app.utils，避免在本模块复制其规则
    from app.utils import redis_client

    # Exercise the actual outer stack, since a plain FastAPI fixture would hide this ordering bug.
    monkeypatch.setattr(main, "PROCESS_ROLE", "gateway")
    # 为 system_failure_records_the_final_500_body 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main.settings, "DEBUG", False)
    # 为 system_failure_records_the_final_500_body 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(capacity, "request_capacity", capacity.RequestCapacity())
    # 为 system_failure_records_the_final_500_body 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "rate_limit_check", AsyncMock(return_value=True))
    # 为 system_failure_records_the_final_500_body 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "build_runtime", AsyncMock(return_value={}))

    async def broken(**kwargs: object) -> None:
        """Fail after authentication but before a response has been rendered."""
        # This is a local failure, so the two snapshots must still be identical.
        await audit.emit(enterprise_id=7, stage="upstream")
        # 终止 broken 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("private implementation failure")

    # 为 system_failure_records_the_final_500_body 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "GatewayOrchestrator", lambda _: SimpleNamespace(handle_non_stream=broken))
    # 为 system_failure_records_the_final_500_body 准备 app 场景数据
    app = main.create_app()
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, raise_app_exceptions=False), base_url="https://test"
    ) as http:
        # 保留 response 的实际执行结果，供 system_failure_records_the_final_500_body 核对行为
        response = await http.post("/v1/chat/completions", **request_options("openai_chat"))
    # 等待 audit.run_request_audit_pass 完成 test_system_failure_records_the_final_500_body 此阶段的边界操作
    await audit.run_request_audit_pass()
    # 为 system_failure_records_the_final_500_body 准备 (entry,) 场景数据
    (entry,) = await rows(mapping_db)
    # 核对 response.status_code、entry.status 满足 system_failure_records_the_final_500_body 的预期契约
    assert response.status_code == 500 and entry.status == "failed"
    # 核对 entry.trace_id、response.headers、response.json 满足 system_failure_records_the_final_500_body 的预期契约
    assert response.json()["trace_id"] == entry.trace_id == response.headers["x-trace-id"]
    # 核对 response.text、entry.client_response 满足 system_failure_records_the_final_500_body 的预期契约
    assert entry.client_response["body"] == response.text
    # 核对 entry.client_response、entry.upstream_response 满足 system_failure_records_the_final_500_body 的预期契约
    assert entry.client_response == entry.upstream_response
    # 核对 entry.client_response 满足 system_failure_records_the_final_500_body 的预期契约
    assert entry.client_response["complete"] is True
    # 核对 response.text 满足 system_failure_records_the_final_500_body 的预期契约
    assert "private implementation failure" not in response.text



@pytest.mark.parametrize(("path", "protocol"), PROTOCOLS)
@pytest.mark.parametrize("mode", ["json", "sse", "sse_local_failure"])
@pytest.mark.parametrize("spool", [False, True])
async def test_normal_content_never_enters_database_or_disk_fallback(
    client: httpx.AsyncClient,
    mapping_db: async_sessionmaker,
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    protocol: str,
    mode: str,
    spool: bool,
) -> None:
    """Successful content stays transient, including prefixes before a later streaming failure."""
    # 用唯一标记同时核对持久事件、投影和数据库故障时的磁盘事件，而不只核对详情接口。
    private = "PRIVATE_MODEL_RESPONSE"
    # 为 normal_content_never_enters_database_or_disk_fallback 准备 normal_event 场景数据
    normal_event = f'data: {{"choices":[{{"delta":{{"content":"{private}"}}}}]}}\n\n'.encode()
    # 为 normal_content_never_enters_database_or_disk_fallback 准备 lookup 场景数据
    lookup = AsyncMock(side_effect=AssertionError("normal content must not load mapping rules"))
    # 为 normal_content_never_enters_database_or_disk_fallback 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "load_mapper", lookup)

    async def chunks() -> AsyncIterator[bytes]:
        """Emit normal content, optionally followed by a local transport failure."""
        # 本地异常应另发错误帧，已发出的正常前缀仍不得留存。
        yield normal_event
        # 用 mode 守住此处前置约束，不满足合法路径时立即拒绝继续
        if mode == "sse_local_failure":
            # 终止 chunks 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("PRIVATE_INTERNAL_FAILURE")
        # 向调用方逐项交付 b'data: [DONE]\n\n'
        yield b"data: [DONE]\n\n"

    async def handle(**kwargs: object) -> object:
        """Supply a provider identity while leaving response recording to the real middleware."""
        # 身份和用量仍属于允许保存的元数据，不与正文一同移除。
        await audit.emit(enterprise_id=7, stage="upstream", streaming=mode != "json")
        # 根据 mode 识别可提前完成的路径，避免继续执行后续步骤
        if mode == "json":
            # 将 GatewayResponse、private 交还调用方，作为 handle 的处理结果
            return GatewayResponse(data={"message": private, "choices": []}, enterprise_id=7, provider_id=11)
        # 将 SimpleNamespace、chunks 交还调用方，作为 handle 的处理结果
        return SimpleNamespace(enterprise_id=7, provider_id=11, iter_bytes=chunks)

    # 为 normal_content_never_enters_database_or_disk_fallback 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "build_runtime", AsyncMock(return_value={}))
    # 为 normal_content_never_enters_database_or_disk_fallback 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        proxy_api, "GatewayOrchestrator", lambda _: SimpleNamespace(handle_non_stream=handle, open_stream=handle)
    )
    # 把资源使用限定在 monkeypatch.context() 内，退出时交还上下文管理器收尾
    with monkeypatch.context() as delivery:
        # 依据 spool 区分处理路径，保证 test_normal_content_never_enters_database_or_disk_fallback 只执行适用分支
        if spool:
            # 为 normal_content_never_enters_database_or_disk_fallback 替换此处依赖，使测试输入和外部副作用可控
            delivery.setattr(audit, "persist", AsyncMock(side_effect=ConnectionError("isolated database outage")))
        # 保留 response 的实际执行结果，供 normal_content_never_enters_database_or_disk_fallback 核对行为
        response = await client.post(path, **request_options(protocol, stream=mode != "json"))
    # 核对 response.status_code、private、response.text 满足 normal_content_never_enters_database_or_disk_fallback 的预期契约
    assert response.status_code == 200 and private in response.text
    # 核对 normal_content_never_enters_database_or_disk_fallback 的调用或失败契约，防止仅返回成功而漏验副作用
    lookup.assert_not_awaited()
    # 为 normal_content_never_enters_database_or_disk_fallback 准备 files 场景数据
    files = list(Path(audit.settings.REQUEST_AUDIT_SPOOL_DIRECTORY).glob("*.json"))
    # 核对 spool、bool、files 满足 normal_content_never_enters_database_or_disk_fallback 的预期契约
    assert bool(files) is spool
    # 核对 Constant.join、file.read_text、files 满足 normal_content_never_enters_database_or_disk_fallback 的预期契约
    assert "PRIVATE_" not in "".join(file.read_text(encoding="utf-8") for file in files)
    # 等待 audit.run_request_audit_pass 完成 test_normal_content_never_enters_database_or_disk_fallback 此阶段的边界操作
    await audit.run_request_audit_pass()
    # 为 normal_content_never_enters_database_or_disk_fallback 准备 (entry,) 场景数据
    (entry,) = await rows(mapping_db)
    # 核对 entry.response_provider_id 满足 normal_content_never_enters_database_or_disk_fallback 的预期契约
    assert entry.response_provider_id == 11
    # 按此处筛选与映射规则准备 snapshots，限定后续处理的数据范围
    snapshots = [event.snapshot for event in await rows(mapping_db, RequestAuditEvent)]
    # 核对 json.dumps、snapshots 满足 normal_content_never_enters_database_or_disk_fallback 的预期契约
    assert "PRIVATE_" not in json.dumps(snapshots)
    # 核对 json.dumps、entry.upstream_response、entry.client_response 满足 normal_content_never_enters_database_or_disk_fallb…
    assert "PRIVATE_" not in json.dumps([entry.upstream_response, entry.client_response])
    # 依据 mode 区分处理路径，保证 test_normal_content_never_enters_database_or_disk_fallback 只执行适用分支
    if mode == "sse_local_failure":
        # 核对 entry.client_response 满足 normal_content_never_enters_database_or_disk_fallback 的预期契约
        assert entry.client_response["scope"] == "error_events"
        # 核对 entry.client_response 满足 normal_content_never_enters_database_or_disk_fallback 的预期契约
        assert "gateway_stream_failed" in entry.client_response["body"]
        # 核对 entry.client_response、entry.upstream_response 满足 normal_content_never_enters_database_or_disk_fallback 的预期…
        assert entry.client_response == entry.upstream_response
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 entry.client_response、entry.upstream_response 满足 normal_content_never_enters_database_or_disk_fallback 的预期…
        assert entry.client_response is None and entry.upstream_response is None
