"""Enterprise scope, persistence, edit races and audit atomicity in disposable MySQL."""

# 装配 asyncio 依赖，使 test_account_health_policy_mysql 使用标准接口完成其职责
import asyncio

# 装配 SimpleNamespace 依赖，使 test_account_health_policy_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_account_health_policy_mysql 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_account_health_policy_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.core.exceptions，避免在本模块复制其规则
from app.core.exceptions import supply_api_error_handler

# 复用真实实现 app.domains.accounting.service_tier_policy_api，避免在本模块复制其规则
from app.domains.accounting.service_tier_policy_api import router as tier_router

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.supply.account_health_api，避免在本模块复制其规则
from app.domains.supply.account_health_api import router

# 复用真实实现 app.domains.supply.account_health_policy，避免在本模块复制其规则
from app.domains.supply.account_health_policy import initial_settings, load_policy

# 复用真实实现 app.domains.supply.api_support，避免在本模块复制其规则
from app.domains.supply.api_support import SupplyApiError

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import account_schema as account_schema


# 为 account_health_policy_mysql 准备 pytestmark 场景数据
pytestmark = [pytest.mark.integration, pytest.mark.asyncio]
# 为 account_health_policy_mysql 准备 TARGET 场景数据
TARGET = "/api/v1/account-health-policy"


# 定义异步函数 policy_client，接收 account_schema
@pytest.fixture
async def policy_client(account_schema):
    # 为 policy_client 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 policy_client 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 policy_client 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 policy_client 此阶段的边界操作
    app.include_router(router)
    # 调用 app.include_router 完成 policy_client 此阶段的边界操作
    app.include_router(tier_router, prefix="/api/v1/management")
    # 调用 app.add_exception_handler 完成 policy_client 此阶段的边界操作
    app.add_exception_handler(SupplyApiError, supply_api_error_handler)
    # 为 policy_client 准备 actor 场景数据
    actor = SimpleNamespace(id=100, enterprise_id=1, role="enterprise_owner")
    # 为 policy_client 绑定 actor.is_admin 回调，使后续调用复用同一处理规则
    actor.is_admin = lambda: actor.role == "admin"
    # 为 policy_client 绑定 actor.is_enterprise_owner 回调，使后续调用复用同一处理规则
    actor.is_enterprise_owner = lambda: actor.role == "enterprise_owner"

    # 定义异步函数 database，封装此处处理步骤
    async def database():
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 向调用方逐项交付 db
            yield db

    # 为 policy_client 准备 app.dependency_overrides[get_db] 场景数据
    app.dependency_overrides[get_db] = database
    # 为 policy_client 绑定 app.dependency_overrides[get_current_user] 回调，使后续调用复用同一处理规则
    app.dependency_overrides[get_current_user] = lambda: actor
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
        ) as client:
            # 向调用方逐项交付 (client, sessions, actor)
            yield client, sessions, actor
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 policy_client 结束后继续占用该资源
        await engine.dispose()


# 验证 saved_policy_survives_sessions_and_other_config_writes 场景，使用独立测试输入和断言
async def test_saved_policy_survives_sessions_and_other_config_writes(policy_client, monkeypatch):
    # 为 saved_policy_survives_sessions_and_other_config_writes 准备 (client, sessions, _) 场景数据
    client, sessions, _ = policy_client
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as db:
        # 为 saved_policy_survives_sessions_and_other_config_writes 准备 enterprise 场景数据
        enterprise = await db.get(Enterprise, 1)
        # 为 saved_policy_survives_sessions_and_other_config_writes 准备 enterprise.config 场景数据
        enterprise.config = {"preserved_section": {"nested": [1, 2]}}
    # 为 saved_policy_survives_sessions_and_other_config_writes 准备 initial 场景数据
    initial = (await client.get(TARGET)).json()["data"]
    # 核对 initial 满足 saved_policy_survives_sessions_and_other_config_writes 的预期契约
    assert initial["version"] == 0 and not initial["configured"]
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as db:
        assert await load_policy(db, 1) is None  # GET did not silently enable protection.
    # 为 saved_policy_survives_sessions_and_other_config_writes 准备 payload 场景数据
    payload = {"expected_version": 0, "settings": {**initial["settings"], "failure_threshold": 7}}
    # Independent settings share a row lock and preserve each other's JSON sections.
    saved, tier = await asyncio.gather(
        client.put(TARGET, json=payload),
        client.put("/api/v1/management/service-tier-policy", json={"expected_version": 0, "rules": []}),
    )
    # 核对 saved.status_code、tier.status_code 满足 saved_policy_survives_sessions_and_other_config_writes 的预期契约
    assert saved.status_code == tier.status_code == 200
    # 核对 saved.json 满足 saved_policy_survives_sessions_and_other_config_writes 的预期契约
    assert saved.json()["data"]["version"] == 1
    # 核对 Await.json、saved.json、client.get、TARGET 满足 saved_policy_survives_sessions_and_other_config_writes 的预期契约
    assert (await client.get(TARGET)).json()["data"] == saved.json()["data"]
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as db:
        # 为 saved_policy_survives_sessions_and_other_config_writes 准备 policy 场景数据
        policy = await load_policy(db, 1)
        # 核对 policy.failure_threshold、policy.version 满足 saved_policy_survives_sessions_and_other_config_writes 的预期契约
        assert policy.failure_threshold == 7 and policy.version == 1
        # 为 saved_policy_survives_sessions_and_other_config_writes 准备 config 场景数据
        config = (await db.get(Enterprise, 1)).config
        # 核对 config 满足 saved_policy_survives_sessions_and_other_config_writes 的预期契约
        assert config["preserved_section"] == {"nested": [1, 2]}
        # 核对 config 满足 saved_policy_survives_sessions_and_other_config_writes 的预期契约
        assert config["service_tier_policy"]["version"] == 1
    # 为 saved_policy_survives_sessions_and_other_config_writes 准备 payload['expected_version'] 场景数据
    payload["expected_version"] = 1
    # 核对 Await.json、client.put、TARGET、payload 满足 saved_policy_survives_sessions_and_other_config_writes 的预期契约
    assert (await client.put(TARGET, json=payload)).json()["data"]["version"] == 1
    # 为 saved_policy_survives_sessions_and_other_config_writes 准备 payload['settings']['failure_threshold'] 场景数据
    payload["settings"]["failure_threshold"] = 8
    # 把资源使用限定在 monkeypatch.context() 内，退出时交还上下文管理器收尾
    with monkeypatch.context() as patch:
        # 为 saved_policy_survives_sessions_and_other_config_writes 替换此处依赖，使测试输入和外部副作用可控
        patch.setattr(
            "app.domains.supply.account_health_api.AuditService.log", AsyncMock(side_effect=RuntimeError("audit down"))
        )
        # 核对 Await.status_code、client.put、TARGET、payload 满足 saved_policy_survives_sessions_and_other_config_writes 的预期契约
        assert (await client.put(TARGET, json=payload)).status_code == 500
    # 核对 Await.json、client.get、TARGET 满足 saved_policy_survives_sessions_and_other_config_writes 的预期契约
    assert (await client.get(TARGET)).json()["data"]["settings"]["failure_threshold"] == 7
    # Concurrent editors cannot overwrite a newer revision.
    responses = await asyncio.gather(*(client.put(TARGET, json=payload) for _ in range(4)))
    # 核对 sorted、response.status_code、responses 满足 saved_policy_survives_sessions_and_other_config_writes 的预期契约
    assert sorted(response.status_code for response in responses) == [200, 409, 409, 409]
    # A gateway transaction with an older RR view still observes a committed edit.
    async with sessions() as reader:
        # 等待 reader.scalar 完成 test_saved_policy_survives_sessions_and_other_config_writes 此阶段的边界操作
        await reader.scalar(select(Enterprise.config).where(Enterprise.id == 1))
        # 为 saved_policy_survives_sessions_and_other_config_writes 准备 payload['expected_version'] 场景数据
        payload["expected_version"] = 2
        # 为 saved_policy_survives_sessions_and_other_config_writes 准备 payload['settings']['enabled'] 场景数据
        payload["settings"]["enabled"] = False
        # 核对 Await.status_code、client.put、TARGET、payload 满足 saved_policy_survives_sessions_and_other_config_writes 的预期契约
        assert (await client.put(TARGET, json=payload)).status_code == 200
        # 核对 Await.enabled、load_policy、reader 满足 saved_policy_survives_sessions_and_other_config_writes 的预期契约
        assert not (await load_policy(reader, 1)).enabled


# 验证 scope_permissions_and_validation 场景，使用独立测试输入和断言
async def test_scope_permissions_and_validation(policy_client):
    # 为 scope_permissions_and_validation 准备 (client, sessions, actor) 场景数据
    client, sessions, actor = policy_client
    # 生成 settings 的传输或持久化表示，保持边界上的数据形状明确
    settings = initial_settings().model_dump()
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as db:
        # 为 scope_permissions_and_validation 准备 other 场景数据
        other = Enterprise(name="Health other", code="health-other")
        # 通过 db.add 维护 test_scope_permissions_and_validation 的阶段集合，使后续成员处理基于最新状态
        db.add(other)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 为 scope_permissions_and_validation 准备 other_id 场景数据
        other_id = other.id
    # 逐轮处理 此处限定的输入，使 test_scope_permissions_and_validation 按声明的范围推进
    for role in (
        "enterprise_owner",
        "operations_admin",
        "finance_admin",
        "department_admin",
        "admin",
        "employee",
        "project_manager",
    ):
        # 为 scope_permissions_and_validation 准备 actor.role 场景数据
        actor.role = role
        # 为 scope_permissions_and_validation 准备 query 场景数据
        query = {"enterprise_id": 1} if role == "admin" else {}
        # 为 scope_permissions_and_validation 准备 can_read 场景数据
        can_read = role not in {"employee", "project_manager"}
        # 核对 Await.status_code、can_read、client.get、TARGET、query 满足 scope_permissions_and_validation 的预期契约
        assert (await client.get(TARGET, params=query)).status_code == (200 if can_read else 403)
        # 保留 response 的实际执行结果，供 scope_permissions_and_validation 核对行为
        response = await client.put(TARGET, params=query, json={"expected_version": 0, "settings": settings})
        # 依据 role 区分处理路径，保证 test_scope_permissions_and_validation 只执行适用分支
        if role == "enterprise_owner":
            # 核对 response.status_code 满足 scope_permissions_and_validation 的预期契约
            assert response.status_code == 200
        # 依据 role 区分处理路径，保证 test_scope_permissions_and_validation 只执行适用分支
        elif role == "operations_admin":
            assert response.status_code == 409  # Authorized, but stale revision.
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对 response.status_code 满足 scope_permissions_and_validation 的预期契约
            assert response.status_code == 403
    # 为 scope_permissions_and_validation 准备 actor.role 场景数据
    actor.role = "enterprise_owner"
    # 逐轮处理 此处限定的输入，使 test_scope_permissions_and_validation 按声明的范围推进
    for method in ("GET", "PUT"):
        # 保留 response 的实际执行结果，供 scope_permissions_and_validation 核对行为
        response = await client.request(
            method,
            TARGET,
            params={"enterprise_id": other_id},
            **({"json": {"expected_version": 0, "settings": settings}} if method == "PUT" else {}),
        )
        # 核对 response.status_code 满足 scope_permissions_and_validation 的预期契约
        assert response.status_code == 403
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as db:
        # 核对 load_policy、db、other_id 满足 scope_permissions_and_validation 的预期契约
        assert await load_policy(db, other_id) is None
    # 逐轮处理 此处限定的输入，使 test_scope_permissions_and_validation 按声明的范围推进
    for change in (
        {"failure_threshold": 0},
        {"enabled": "false"},
        {"failure_threshold": True},
        {"cooldown_seconds": 90, "max_cooldown_seconds": 60},
        {"state_retention_seconds": 1},
        {"probe_lease_seconds": 1, "redis_timeout_ms": 1000},
        {"unexpected": 1},
    ):
        # 保留 response 的实际执行结果，供 scope_permissions_and_validation 核对行为
        response = await client.put(TARGET, json={"expected_version": 1, "settings": {**settings, **change}})
        # 核对 response.status_code 满足 scope_permissions_and_validation 的预期契约
        assert response.status_code == 422
    # 为 scope_permissions_and_validation 准备 actor.role 场景数据
    actor.role = "admin"
    # 核对 Await.status_code、client.get、TARGET 满足 scope_permissions_and_validation 的预期契约
    assert (await client.get(TARGET)).status_code == 400
    # 核对 Await.status_code、client.get、TARGET 满足 scope_permissions_and_validation 的预期契约
    assert (await client.get(TARGET, params={"enterprise_id": 99999999})).status_code == 404


# 验证 storage_settings_writer_refreshes_config_before_merging 场景，使用独立测试输入和断言
async def test_storage_settings_writer_refreshes_config_before_merging(policy_client):

    # 复用真实实现 app.domains.management_api，避免在本模块复制其规则
    from app.domains.management_api import _storage_enterprise

    # 为 storage_settings_writer_refreshes_config_before_merging 准备 (client, sessions, actor) 场景数据
    client, sessions, actor = policy_client
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as storage_writer:
        # 为 storage_settings_writer_refreshes_config_before_merging 准备 old 场景数据
        old = await storage_writer.get(Enterprise, 1)
        # An edit to another section commits after this writer's initial ORM/RR view.
        response = await client.put(TARGET, json={"expected_version": 0, "settings": initial_settings().model_dump()})
        # 核对 response.status_code 满足 storage_settings_writer_refreshes_config_before_merging 的预期契约
        assert response.status_code == 200
        # 为 storage_settings_writer_refreshes_config_before_merging 准备 current 场景数据
        current = await _storage_enterprise(storage_writer, actor, None, lock=True)
        # 核对 current、old、current.config 满足 storage_settings_writer_refreshes_config_before_merging 的预期契约
        assert current is old and current.config["account_health"]["version"] == 1
        # 为 storage_settings_writer_refreshes_config_before_merging 准备 current.config 场景数据
        current.config = {**current.config, "archive_enabled": False}
        # 调用 storage_writer.commit 执行其约定操作
        await storage_writer.commit()
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as verifier:
        # 核对 Await.version、load_policy、verifier 满足 storage_settings_writer_refreshes_config_before_merging 的预期契约
        assert (await load_policy(verifier, 1)).version == 1
        # 核对 Await.config、verifier.get、Enterprise 满足 storage_settings_writer_refreshes_config_before_merging 的预期契约
        assert (await verifier.get(Enterprise, 1)).config["archive_enabled"] is False
