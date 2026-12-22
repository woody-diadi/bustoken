"""Real HTTP/SQLite tier projections retain narrow privacy and authorization boundaries."""

# 装配 datetime 依赖，使 test_request_audit_service_tier 使用标准接口完成其职责
from datetime import datetime

# 装配 json 依赖，使 test_request_audit_service_tier 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_request_audit_service_tier 使用标准接口完成其职责
from pathlib import Path

# 装配 SimpleNamespace 依赖，使 test_request_audit_service_tier 使用标准接口完成其职责
from types import SimpleNamespace

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_request_audit_service_tier 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import JSON, DateTime

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit_api as api

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEntry

# 复用真实实现 test.unit.test_request_audit，避免在本模块复制其规则
from test.unit.test_request_audit import audit_db as audit_db


# 为 request_audit_service_tier 准备 PRIVATE 场景数据
PRIVATE = "TIER_AUDIT_PRIVATE_SENTINEL"
# 为 request_audit_service_tier 准备 CLIENT 场景数据
CLIENT = {"present": True, "raw": "priority", "normalized": "priority"}
# 为 request_audit_service_tier 准备 POLICY 场景数据
POLICY = {"action": "force", "policy_version": 4, "outgoing_present": True,
          "outgoing_tier": "priority", "matched_branch": "present"}
# 保留 OBSERVED 的实际执行结果，供 request_audit_service_tier 核对行为
OBSERVED = {"tier": "default", "raw": "default", "conflict": False,
            "terminal": True, "unknown": False, "observed": True}


def fixture_model(model):
    """Reuse known-valid accounting rows, converting fixture SQL JSON/dates for SQLite."""
    # 恢复 records 的结构化输入，后续逻辑只处理解析后的数据形状
    records = json.loads((Path(__file__).resolve().parents[1] / "fixtures/mysql_acceptance_records.json").read_text())
    # 为 fixture_model 准备 values 场景数据
    values = dict(records[model.__tablename__][0])
    # 逐轮处理 model.__table__.columns，使 fixture_model 按声明的范围推进
    for column in model.__table__.columns:
        # 为 fixture_model 准备 value 场景数据
        value = values.get(column.name)
        # 依据 value、isinstance、column.type、JSON、str 区分处理路径，保证 fixture_model 只执行适用分支
        if value is not None and isinstance(column.type, JSON) and isinstance(value, str):
            # 恢复 values[column.name] 的结构化输入，后续逻辑只处理解析后的数据形状
            values[column.name] = json.loads(value)
        # 依据 value、isinstance、column.type、DateTime、str 区分处理路径，保证 fixture_model 只执行适用分支
        elif value is not None and isinstance(column.type, DateTime) and isinstance(value, str):
            # 为 fixture_model 准备 values[column.name] 场景数据
            values[column.name] = datetime.fromisoformat(value)
    # 将 model、values 交还调用方，作为 fixture_model 的处理结果
    return model(**values)


# 定义异步函数 seed，接收 factory, historical
async def seed(factory, *, historical=False):
    # 按此处筛选与映射规则准备 (gateway, attempt, usage)，限定后续处理的数据范围
    gateway, attempt, usage = [fixture_model(model) for model in (GatewayRequest, ProviderAttempt, UsageRecord)]
    # 为 seed 准备 gateway.estimate_snapshot 场景数据
    gateway.estimate_snapshot = {} if historical else {
        "client_service_tier": {**CLIENT, "candidate_id": PRIVATE},
        "rejected_service_tier_policy": {**POLICY, "rule": PRIVATE},
        "outbound_body": PRIVATE, "candidate_prices": PRIVATE,
    }
    # 为 seed 准备 attempt.pricing_snapshot 场景数据
    attempt.pricing_snapshot = {} if historical else {
        "format": "frozen-pricing-1", "route": {"service_tier": "priority", "candidate_id": PRIVATE},
        "materials": [{"tier_price_source": "catalog", "prices": PRIVATE}],
        "tiers": {"priority": {"catalog_ref": 0}},
        "service_tier_policy": {**POLICY, "candidate_id": PRIVATE},
        "response_tier_contract": "trusted", "credential_identity": PRIVATE,
    }
    # 为 seed 准备 attempt.raw_usage_snapshot 场景数据
    attempt.raw_usage_snapshot = {} if historical else {
        "service_tier_observation": {**OBSERVED, "response_body": PRIVATE}, "raw_response": PRIVATE,
    }
    # 为 seed 准备 usage.evidence_snapshot 场景数据
    usage.evidence_snapshot = {} if historical else {
        "service_tier": {"client": {**CLIENT, "candidate_id": PRIVATE},
                         "policy": {**POLICY, "rule": PRIVATE},
                         "response_observation": {**OBSERVED, "response_body": PRIVATE},
                         "billing_tier": "default", "reason": "response_downgrade",
                         "response_contract": "trusted", "price_source": "catalog", "tier_multiplier": "1",
                         "cost": PRIVATE},
        "raw_response": PRIVATE, "supplier_cost": PRIVATE,
    }
    # 为 seed 准备 now 场景数据
    now = datetime(2026, 10, 24)
    # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
    async with factory() as db:
        # 调用 db.add_all 完成 seed 此阶段的边界操作
        db.add_all([gateway, attempt, usage, RequestAuditEntry(
            id="a" * 32, sequence=1, enterprise_id=gateway.enterprise_id,
            request_id=gateway.request_id, protocol="openai_chat", streaming=True,
            stage="settlement", status="completed", created_at=now, updated_at=now,
        )])
        # 提交事务，使本次数据库变更生效
        await db.commit()
    # 将 gateway.enterprise_id 交还调用方，作为 seed 的处理结果
    return gateway.enterprise_id


# 定义函数 application，接收 factory, role, enterprise_id
def application(factory, *, role="enterprise_owner", enterprise_id=1):
    # 为 application 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 application 此阶段的边界操作
    app.include_router(api.router)

    # 定义异步函数 database，封装此处处理步骤
    async def database():
        # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
        async with factory() as db:
            # 向调用方逐项交付 db
            yield db

    # Keep the actual role dependency; override only authenticated identity and DB.
    app.dependency_overrides[api.get_db] = database
    # 为 application 绑定 app.dependency_overrides[get_current_user] 回调，使后续调用复用同一处理规则
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        role=role, enterprise_id=enterprise_id,
        is_admin=lambda: role == "admin", is_enterprise_owner=lambda: role == "enterprise_owner",
    )
    # 将 app 交还调用方，作为 application 的处理结果
    return app


# 验证 detail_exposes_only_public_tier_evidence 场景，使用独立测试输入和断言
@pytest.mark.parametrize("role", ["admin", "enterprise_owner"])
async def test_detail_exposes_only_public_tier_evidence(audit_db, role):
    # 为 detail_exposes_only_public_tier_evidence 准备 owner 场景数据
    owner = await seed(audit_db)
    # 为 detail_exposes_only_public_tier_evidence 准备 app 场景数据
    app = application(audit_db, role=role, enterprise_id=owner)
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 保留 response 的实际执行结果，供 detail_exposes_only_public_tier_evidence 核对行为
        response = await client.get("/api/v1/request-audit/" + "a" * 32)
    # 核对 response.status_code 满足 detail_exposes_only_public_tier_evidence 的预期契约
    assert response.status_code == 200
    # 为 detail_exposes_only_public_tier_evidence 准备 data 场景数据
    data = response.json()["data"]
    # 核对 CLIENT、POLICY、data 满足 detail_exposes_only_public_tier_evidence 的预期契约
    assert data["gateway_request"]["service_tier_audit"] == {"client": CLIENT, "policy": POLICY}
    # 核对 POLICY、OBSERVED、data 满足 detail_exposes_only_public_tier_evidence 的预期契约
    assert data["attempts"][0]["service_tier_audit"] == {
        "policy": POLICY, "response_observation": OBSERVED, "response_contract": "trusted", "price_source": "catalog",
    }
    # 核对 CLIENT、POLICY、OBSERVED、data 满足 detail_exposes_only_public_tier_evidence 的预期契约
    assert data["usage_facts"][0]["service_tier_audit"] == {
        "client": CLIENT, "policy": POLICY, "response_observation": OBSERVED,
        "billing_tier": "default", "reason": "response_downgrade", "response_contract": "trusted",
        "price_source": "catalog", "tier_multiplier": "1",
    }
    # 核对 PRIVATE、response.text 满足 detail_exposes_only_public_tier_evidence 的预期契约
    assert PRIVATE not in response.text
    # 逐轮处理 data，使 test_detail_exposes_only_public_tier_evidence 按声明的范围推进
    for record in (data["gateway_request"], data["attempts"][0], data["usage_facts"][0]):
        # 核对 record.keys 满足 detail_exposes_only_public_tier_evidence 的预期契约
        assert not {"estimate_snapshot", "pricing_snapshot", "evidence_snapshot", "raw_usage_snapshot",
                    "routing_candidate_snapshot", "cost_version_id_at_dispatch"} & record.keys()


# 验证 detail_historical_missing_tiers_stay_unknown 场景，使用独立测试输入和断言
async def test_detail_historical_missing_tiers_stay_unknown(audit_db):
    # 为 detail_historical_missing_tiers_stay_unknown 准备 owner 场景数据
    owner = await seed(audit_db, historical=True)
    # 为 detail_historical_missing_tiers_stay_unknown 准备 app 场景数据
    app = application(audit_db, enterprise_id=owner)
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 保留 response 的实际执行结果，供 detail_historical_missing_tiers_stay_unknown 核对行为
        response = await client.get("/api/v1/request-audit/" + "a" * 32)
    # 核对 response.status_code 满足 detail_historical_missing_tiers_stay_unknown 的预期契约
    assert response.status_code == 200
    # 为 detail_historical_missing_tiers_stay_unknown 准备 data 场景数据
    data = response.json()["data"]
    # 核对 data 满足 detail_historical_missing_tiers_stay_unknown 的预期契约
    assert data["gateway_request"]["service_tier_audit"] == {}
    # 核对 data 满足 detail_historical_missing_tiers_stay_unknown 的预期契约
    assert data["usage_facts"][0]["service_tier_audit"] == {}
    # 核对 data 满足 detail_historical_missing_tiers_stay_unknown 的预期契约
    assert data["attempts"][0]["service_tier_audit"] == {"response_contract": None, "price_source": None}


# 验证 detail_tier_evidence_keeps_tenant_and_role_guards 场景，使用独立测试输入和断言
@pytest.mark.parametrize("role,foreign,expected", [
    ("enterprise_owner", True, 404), ("employee", False, 403), ("department_manager", False, 403),
])
async def test_detail_tier_evidence_keeps_tenant_and_role_guards(audit_db, role, foreign, expected):
    # 为 detail_tier_evidence_keeps_tenant_and_role_guards 准备 owner 场景数据
    owner = await seed(audit_db)
    # 为 detail_tier_evidence_keeps_tenant_and_role_guards 准备 app 场景数据
    app = application(audit_db, role=role, enterprise_id=owner + 1 if foreign else owner)
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 保留 response 的实际执行结果，供 detail_tier_evidence_keeps_tenant_and_role_guards 核对行为
        response = await client.get("/api/v1/request-audit/" + "a" * 32, params={"enterprise_id": owner})
    # 核对 response.status_code、expected 满足 detail_tier_evidence_keeps_tenant_and_role_guards 的预期契约
    assert response.status_code == expected
    # 核对 response.text 满足 detail_tier_evidence_keeps_tenant_and_role_guards 的预期契约
    assert "service_tier_audit" not in response.text
    # 核对 PRIVATE、response.text 满足 detail_tier_evidence_keeps_tenant_and_role_guards 的预期契约
    assert PRIVATE not in response.text
