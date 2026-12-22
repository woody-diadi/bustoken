"""Real SQL transactional HTTP boundary acceptance; synthetic authenticated principals."""

# 装配 asyncio 依赖，使 test_collection_http_mysql 使用标准接口完成其职责
import asyncio

# 装配 UTC, datetime 依赖，使 test_collection_http_mysql 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 SimpleNamespace 依赖，使 test_collection_http_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_collection_http_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.domains.accounting.rate_api，避免在本模块复制其规则
from app.domains.accounting.rate_api import router

# 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import ModelCollection

# 复用真实实现 app.domains.accounting.rate_resolver，避免在本模块复制其规则
from app.domains.accounting.rate_resolver import SqlAlchemyRateCatalogSource, normalize_model_alias

# 复用真实实现 test.support.collection_mysql，避免在本模块复制其规则
from test.support.collection_mysql import async_database, collection_database, collection_fixture


# 验证 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly():
    # 把资源使用限定在 collection_database() 内，退出时交还上下文管理器收尾
    with collection_database() as database:
        # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 fixture 场景数据
        fixture = collection_fixture(database)
        # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 (engine, sessions) 场景数据
        engine, sessions = async_database(database)
        # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 app 场景数据
        app = FastAPI()
        # 调用 app.include_router 完成 test_owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 此阶段的边界操作
        app.include_router(router)
        # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 principal 场景数据
        principal = SimpleNamespace(
            id=7101, enterprise_id=7101, role="enterprise_owner", custom_role_id=None, custom_permissions=None
        )
        # 为 test_owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 绑定 principal.is_admin 回调，使后续调用复用同一处理规则
        principal.is_admin = lambda: principal.role == "admin"

        # 定义异步函数 db_dependency，封装此处处理步骤
        async def db_dependency():
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 向调用方逐项交付 db
                yield db

        # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 app.dependency_overrides[get_db] 场景数据
        app.dependency_overrides[get_db] = db_dependency
        # 为 test_owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 绑定 app.dependency_overrides[get_curre…
        app.dependency_overrides[get_current_user] = lambda: principal
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://isolated") as client:
                # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 payload 场景数据
                payload = {
                    "display_name": "Enterprise collection",
                    "aliases": ["  SHARED  ", "second-name"],
                    "source_binding_ids": [fixture.bindings[0].id],
                    "prices": {},
                    "currency": "CNY",
                    "enable": True,
                    "route_targets": [{"provider_id": fixture.provider.id, "pool_id": fixture.pools[0].id}],
                    "idempotency_key": "atomic-create",
                }
                # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 (enabled, concurrent) 场景数据
                enabled, concurrent = await asyncio.gather(
                    client.post("/api/v1/model-collections", json=payload),
                    client.post("/api/v1/model-collections", json=payload),
                )
                # 核对 concurrent.status_code 满足 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 的预期契约
                assert concurrent.status_code == 200, concurrent.text
                # 核对 concurrent.json、enabled.json 满足 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 的…
                assert concurrent.json()["data"] == enabled.json()["data"]
                # 核对 enabled.status_code 满足 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 的预期契约
                assert enabled.status_code == 200, enabled.text
                # 保留 result 的实际执行结果，供 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 核对行为
                result = enabled.json()["data"]
                # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 identity 场景数据
                identity = result["id"]
                # 核对 result 满足 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 的预期契约
                assert result["status"] == "active"
                # 核对 all、v、float、result[索引][索引].values、result 满足 owner_atomic_enable_alias_isolation_conflicts_and_admi…
                assert all(float(v["price"]) == 0 for v in result["price_plan"]["prices"].values())
                # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 replay 场景数据
                replay = await client.post("/api/v1/model-collections", json=payload)
                # 核对 replay.status_code 满足 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 的预期契约
                assert replay.status_code == 200, replay.text
                # 核对 result、replay.json 满足 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 的预期契约
                assert replay.json()["data"] == result
                # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 changed 场景数据
                changed = await client.post("/api/v1/model-collections", json={**payload, "display_name": "Changed"})
                # 核对 changed.status_code 满足 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 的预期契约
                assert changed.status_code == 409, changed.text
                # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 conflict 场景数据
                conflict = await client.post(
                    "/api/v1/model-collections", json={"display_name": "duplicate", "aliases": ["shared"]}
                )
                # 核对 conflict.status_code 满足 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 的预期契约
                assert conflict.status_code == 409, conflict.text
                # Missing price plan rejects enable and rolls back both identity and alias.
                invalid = await client.post(
                    "/api/v1/model-collections",
                    json={
                        k: v
                        for k, v in {**payload, "aliases": ["rollback"], "idempotency_key": "rollback"}.items()
                        if k != "prices"
                    },
                )
                # 核对 invalid.status_code 满足 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 的预期契约
                assert invalid.status_code == 409, invalid.text
                # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
                async with sessions() as db:
                    # 核对 db.scalar、select(…).select_from(…).where、ModelCollection.display… 满足 owner_atomic_enable_alias…
                    assert (
                        await db.scalar(
                            select(func.count())
                            .select_from(ModelCollection)
                            .where(ModelCollection.display_name == "Enterprise collection")
                        )
                        == 1
                    )
                    # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 rows 场景数据
                    rows = await SqlAlchemyRateCatalogSource(db, 7101).find_aliases(
                        normalize_model_alias(" SHARED "), "openai", datetime.now(UTC)
                    )
                    # 核对 rows[索引].collection_id、identity、len、rows 满足 owner_atomic_enable_alias_isolation_conflicts_and_…
                    assert len(rows) == 1 and rows[0].collection_id == identity
                    # 核对 SqlAlchemyRateCatalogSource(…).find_aliases、datetime.now、UTC、Sql… 满足 owner_atomic_enable_alias…
                    assert (
                        await SqlAlchemyRateCatalogSource(db, 7102).find_aliases("shared", "openai", datetime.now(UTC))
                        == []
                    )
                # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 renamed 场景数据
                renamed = await client.put(
                    f"/api/v1/model-collections/{identity}",
                    json={"expected_version": result["version"], "aliases": ["renamed", "second-name"]},
                )
                # 核对 renamed.status_code 满足 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 的预期契约
                assert renamed.status_code == 200, renamed.text
                # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 updated 场景数据
                updated = renamed.json()["data"]
                # 核对 identity、updated、result 满足 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 的预期契约
                assert (
                    updated["id"] == identity
                    and updated["price_plan"] == result["price_plan"]
                    and updated["route_targets"] == result["route_targets"]
                )
                # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 stale 场景数据
                stale = await client.put(
                    f"/api/v1/model-collections/{identity}",
                    json={"expected_version": result["version"], "display_name": "stale"},
                )
                # 核对 stale.status_code 满足 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 的预期契约
                assert stale.status_code == 409, stale.text
                # Two independent transactions editing the same version cannot overwrite each other.
                edits = await asyncio.gather(
                    *(
                        client.put(
                            f"/api/v1/model-collections/{identity}",
                            json={"expected_version": updated["version"], "display_name": name},
                        )
                        for name in ("Concurrent A", "Concurrent B")
                    )
                )
                # 核对 sorted、response.status_code、edits 满足 owner_atomic_enable_alias_isolation_conflicts_and_admin_reado…
                assert sorted(response.status_code for response in edits) == [200, 409]
                # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 winner 场景数据
                winner = next(response.json()["data"] for response in edits if response.status_code == 200)
                # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 current 场景数据
                current = await client.get(f"/api/v1/model-collections/{identity}")
                # 核对 winner、current.json 满足 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 的预期契约
                assert current.json()["data"]["display_name"] == winner["display_name"]
                # 核对 winner、current.json 满足 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 的预期契约
                assert current.json()["data"]["version"] == winner["version"]
                # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 principal.id 场景数据
                principal.id = 7102
                # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 principal.enterprise_id 场景数据
                principal.enterprise_id = 7102
                # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 other 场景数据
                other = await client.post(
                    "/api/v1/model-collections", json={"display_name": "Other enterprise", "aliases": ["renamed"]}
                )
                # 核对 other.status_code 满足 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 的预期契约
                assert other.status_code == 200, other.text
                # 核对 identity、other.json 满足 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 的预期契约
                assert other.json()["data"]["id"] != identity
                # 核对 Await.status_code、client.get、identity 满足 owner_atomic_enable_alias_isolation_conflicts_and_admin_r…
                assert (await client.get(f"/api/v1/model-collections/{identity}")).status_code == 404
                # 核对 Await.status_code、client.get 满足 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 的…
                assert (
                    await client.get("/api/v1/model-collections", params={"enterprise_id": 7101})
                ).status_code == 403
                # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 foreign 场景数据
                foreign = await client.post(
                    "/api/v1/model-collections",
                    json={"display_name": "foreign source", "source_binding_ids": [fixture.bindings[0].id]},
                )
                # 核对 foreign.status_code 满足 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 的预期契约
                assert foreign.status_code == 404, foreign.text
                # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 principal.role 场景数据
                principal.role = "admin"
                # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 principal.enterprise_id 场景数据
                principal.enterprise_id = None
                # 核对 Await.status_code、client.get、identity 满足 owner_atomic_enable_alias_isolation_conflicts_and_admin_r…
                assert (
                    await client.get(f"/api/v1/model-collections/{identity}", params={"enterprise_id": 7101})
                ).status_code == 200
                # 为 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 准备 forbidden 场景数据
                forbidden = await client.post(
                    "/api/v1/model-collections", json={"enterprise_id": 7101, "display_name": "admin write"}
                )
                # 核对 forbidden.status_code 满足 owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 的预期契约
                assert forbidden.status_code == 403, forbidden.text
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 test_owner_atomic_enable_alias_isolation_conflicts_and_admin_readonly 结束后继续占用该…
            await engine.dispose()


@pytest.mark.asyncio
async def test_actual_password_login_and_jwt_scope_on_collection_routes():
    """Use the real password, session, JWT and tenant middleware dependencies."""

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy.orm import Session

    # 复用真实实现 app.domains.platform.api.auth，避免在本模块复制其规则
    from app.domains.platform.api.auth import router as auth_router

    # 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
    from app.domains.platform.models.user import User

    # 把资源使用限定在 collection_database() 内，退出时交还上下文管理器收尾
    with collection_database() as database:
        # 调用 collection_fixture 完成 test_actual_password_login_and_jwt_scope_on_collection_routes 此阶段的边界操作
        collection_fixture(database)
        # 将数据库操作限定在 Session(database) 的生命周期内，由上下文完成退出处理
        with Session(database) as db:
            # 为 actual_password_login_and_jwt_scope_on_collection_routes 准备 owner 场景数据
            owner = db.get(User, 7101)
            # 调用 owner.set_password 完成 test_actual_password_login_and_jwt_scope_on_collection_routes 此阶段的边界操作
            owner.set_password("Isolated-test-login-2026!")
            # 为 actual_password_login_and_jwt_scope_on_collection_routes 准备 admin 场景数据
            admin = User(username="collection-platform-admin", role="admin", enterprise_id=None, is_active=True)
            # 调用 admin.set_password 完成 test_actual_password_login_and_jwt_scope_on_collection_routes 此阶段的边界操作
            admin.set_password("Isolated-test-login-2026!")
            # 通过 db.add 维护 test_actual_password_login_and_jwt_scope_on_collection_routes 的阶段集合，使后续成员处理基于最新状态
            db.add(admin)
            # 提交事务，使本次数据库变更生效
            db.commit()
        # 为 actual_password_login_and_jwt_scope_on_collection_routes 准备 (engine, sessions) 场景数据
        engine, sessions = async_database(database)
        # 为 actual_password_login_and_jwt_scope_on_collection_routes 准备 app 场景数据
        app = FastAPI()
        # 调用 app.include_router 完成 test_actual_password_login_and_jwt_scope_on_collection_routes 此阶段的边界操作
        app.include_router(router)
        # 调用 app.include_router 完成 test_actual_password_login_and_jwt_scope_on_collection_routes 此阶段的边界操作
        app.include_router(auth_router, prefix="/api/v1")

        # 定义异步函数 db_dependency，封装此处处理步骤
        async def db_dependency():
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 向调用方逐项交付 db
                yield db

        # 为 actual_password_login_and_jwt_scope_on_collection_routes 准备 app.dependency_overrides[get_db] 场景数据
        app.dependency_overrides[get_db] = db_dependency
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://isolated") as client:
                # 核对 Await.status_code、client.get 满足 actual_password_login_and_jwt_scope_on_collection_routes 的预期契约
                assert (await client.get("/api/v1/model-collections")).status_code == 401
                # 为 actual_password_login_and_jwt_scope_on_collection_routes 准备 login 场景数据
                login = await client.post(
                    "/api/v1/auth/login",
                    json={"username": "collection-owner-x", "password": "Isolated-test-login-2026!"},
                )
                # 核对 login.status_code 满足 actual_password_login_and_jwt_scope_on_collection_routes 的预期契约
                assert login.status_code == 200, login.text
                # 为 actual_password_login_and_jwt_scope_on_collection_routes 准备 client.headers['Authorization'] 场景数据
                client.headers["Authorization"] = "Bearer " + login.json()["data"]["token"]
                # 为 actual_password_login_and_jwt_scope_on_collection_routes 准备 saved 场景数据
                saved = await client.post(
                    "/api/v1/model-collections",
                    json={"display_name": "Authenticated owner", "aliases": ["owner-login"]},
                )
                # 核对 saved.status_code 满足 actual_password_login_and_jwt_scope_on_collection_routes 的预期契约
                assert saved.status_code == 200, saved.text
                # 核对 saved.json 满足 actual_password_login_and_jwt_scope_on_collection_routes 的预期契约
                assert saved.json()["data"]["enterprise_id"] == 7101
                # 为 actual_password_login_and_jwt_scope_on_collection_routes 准备 denied 场景数据
                denied = await client.post(
                    "/api/v1/model-collections", json={"enterprise_id": 7102, "display_name": "forbidden tenant"}
                )
                # 核对 denied.status_code 满足 actual_password_login_and_jwt_scope_on_collection_routes 的预期契约
                assert denied.status_code == 403, denied.text
                # 为 actual_password_login_and_jwt_scope_on_collection_routes 准备 login 场景数据
                login = await client.post(
                    "/api/v1/auth/login",
                    json={"username": "collection-platform-admin", "password": "Isolated-test-login-2026!"},
                )
                # 核对 login.status_code 满足 actual_password_login_and_jwt_scope_on_collection_routes 的预期契约
                assert login.status_code == 200, login.text
                # 为 actual_password_login_and_jwt_scope_on_collection_routes 准备 client.headers['Authorization'] 场景数据
                client.headers["Authorization"] = "Bearer " + login.json()["data"]["token"]
                # 为 actual_password_login_and_jwt_scope_on_collection_routes 准备 viewed 场景数据
                viewed = await client.get("/api/v1/model-collections", params={"enterprise_id": 7101})
                # 核对 viewed.status_code 满足 actual_password_login_and_jwt_scope_on_collection_routes 的预期契约
                assert viewed.status_code == 200, viewed.text
                # 为 actual_password_login_and_jwt_scope_on_collection_routes 准备 denied 场景数据
                denied = await client.post(
                    "/api/v1/model-collections", json={"enterprise_id": 7101, "display_name": "admin bypass"}
                )
                # 核对 denied.status_code 满足 actual_password_login_and_jwt_scope_on_collection_routes 的预期契约
                assert denied.status_code == 403, denied.text
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 test_actual_password_login_and_jwt_scope_on_collection_routes 结束后继续占用该资源
            await engine.dispose()


# 验证 source_preview_requires_fresh_explicit_confirmation 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_source_preview_requires_fresh_explicit_confirmation():

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import update

    # 复用真实实现 app.domains.accounting.collections，避免在本模块复制其规则
    from app.domains.accounting.collections import CollectionService, CollectionSourceRule, CollectionWrite

    # 复用真实实现 app.domains.api_support，避免在本模块复制其规则
    from app.domains.api_support import ApiBoundaryError

    # 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
    from app.domains.supply.models import AccountPoolMembership

    # 把资源使用限定在 collection_database() 内，退出时交还上下文管理器收尾
    with collection_database() as database:
        # 为 source_preview_requires_fresh_explicit_confirmation 准备 fixture 场景数据
        fixture = collection_fixture(database)
        # 为 source_preview_requires_fresh_explicit_confirmation 准备 (engine, sessions) 场景数据
        engine, sessions = async_database(database)
        # 为 source_preview_requires_fresh_explicit_confirmation 准备 rule 场景数据
        rule = CollectionSourceRule(provider_id=fixture.provider.id, pool_id=fixture.pools[0].id, remote_model_id="sol")
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 source_preview_requires_fresh_explicit_confirmation 准备 preview 场景数据
                preview = await CollectionService(db).preview_sources(7101, [rule])
                # 核对 len、preview 满足 source_preview_requires_fresh_explicit_confirmation 的预期契约
                assert len(preview["source_binding_ids"]) == 2
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 等待 db.execute 完成 test_source_preview_requires_fresh_explicit_confirmation 此阶段的边界操作
                await db.execute(
                    update(AccountPoolMembership)
                    .where(
                        AccountPoolMembership.pool_id == fixture.pools[0].id,
                        AccountPoolMembership.account_id == fixture.accounts[1].id,
                    )
                    .values(enabled=False)
                )
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 核对此路径按约定抛出异常，避免把无错误返回误判为 source_preview_requires_fresh_explicit_confirmation 通过
                with pytest.raises(ApiBoundaryError, match="collection source preview stale"):
                    # 等待 CollectionService(…).save 完成 test_source_preview_requires_fresh_explicit_confirmation 此阶段的边界操作
                    await CollectionService(db).save(
                        7101,
                        7101,
                        CollectionWrite(
                            display_name="Stale",
                            source_rules=[rule],
                            source_preview_digest=preview["source_preview_digest"],
                        ),
                    )
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 为 source_preview_requires_fresh_explicit_confirmation 准备 fresh 场景数据
                fresh = await CollectionService(db).preview_sources(7101, [rule])
                # 核对 len、fresh 满足 source_preview_requires_fresh_explicit_confirmation 的预期契约
                assert len(fresh["source_binding_ids"]) == 1
                # 为 source_preview_requires_fresh_explicit_confirmation 准备 collection 场景数据
                collection = await CollectionService(db).save(
                    7101,
                    7101,
                    CollectionWrite(
                        display_name="Explicit rule",
                        source_rules=[rule],
                        source_preview_digest=fresh["source_preview_digest"],
                    ),
                )
                # 为 source_preview_requires_fresh_explicit_confirmation 准备 identity 场景数据
                identity = collection.id
            # Later pool entry is a separate fact and must not silently expand saved collection grouping.
            async with sessions.begin() as db:
                # 等待 db.execute 完成 test_source_preview_requires_fresh_explicit_confirmation 此阶段的边界操作
                await db.execute(
                    update(AccountPoolMembership)
                    .where(
                        AccountPoolMembership.pool_id == fixture.pools[0].id,
                        AccountPoolMembership.account_id == fixture.accounts[1].id,
                    )
                    .values(enabled=True)
                )
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 source_preview_requires_fresh_explicit_confirmation 准备 detail 场景数据
                detail = await CollectionService(db).detail(await CollectionService(db).get(7101, identity))
                # 核对 len、detail 满足 source_preview_requires_fresh_explicit_confirmation 的预期契约
                assert len(detail["sources"]) == 1
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 test_source_preview_requires_fresh_explicit_confirmation 结束后继续占用该资源
            await engine.dispose()
