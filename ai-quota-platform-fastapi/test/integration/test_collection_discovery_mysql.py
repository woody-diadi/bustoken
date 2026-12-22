"""Account-specific no-auth discovery uses real ownership queries and durable evidence."""

# 装配 SimpleNamespace 依赖，使 test_collection_discovery_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_collection_discovery_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import require_admin_or_enterprise_owner

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import management_api

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel

# 复用真实实现 test.support.collection_mysql，避免在本模块复制其规则
from test.support.collection_mysql import async_database, collection_database, collection_fixture


@pytest.mark.asyncio
async def test_no_auth_discovery_is_account_scoped_pending_and_preserves_manual_disable(monkeypatch):
    """Public/free sources require no invented key and cannot authorize another account."""
    # 把资源使用限定在 collection_database() 内，退出时交还上下文管理器收尾
    with collection_database() as database:
        # 为 no_auth_discovery_is_account_scoped_pending_and_preserves_manual_disable 准备 fixture 场景数据
        fixture = collection_fixture(database)
        # 为 no_auth_discovery_is_account_scoped_pending_and_preserves_manual_disable 准备 (engine, sessions) 场景数据
        engine, sessions = async_database(database)
        # 为 no_auth_discovery_is_account_scoped_pending_and_preserves_manual_disable 准备 app 场景数据
        app = FastAPI()
        # 调用 app.include_router 完成 test_no_auth_discovery_is_account_scoped_pending_and_preserves_manual_disable 此阶段的边界…
        app.include_router(management_api.router)
        # 为 no_auth_discovery_is_account_scoped_pending_and_preserves_manual_disable 准备 principal 场景数据
        principal = SimpleNamespace(id=7101, enterprise_id=7101, role="enterprise_owner", is_admin=lambda: False)
        # 为 no_auth_discovery_is_account_scoped_pending_and_preserves_manual_disable 准备 seen 场景数据
        seen = []

        # 定义异步函数 database_session，封装此处处理步骤
        async def database_session():
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 向调用方逐项交付 db
                yield db

        # Only the upstream transport is controlled; authorization, account query and evidence persistence are real.
        async def discovered(provider, account, db):
            # 核对 account.credential_id、account.auth_scheme 满足 discovered 的预期契约
            assert account.credential_id is None and account.auth_scheme == "none"
            # 核对 management_api._provider_sync_auth、db、account 满足 discovered 的预期契约
            assert await management_api._provider_sync_auth(db, account) == ({}, {})
            # 通过 seen.append 维护 discovered 的阶段集合，使后续成员处理基于最新状态
            seen.append(account.id)
            # 将 此分支约定的值 交还调用方，作为 discovered 的处理结果
            return "https://controlled.example/models", [
                {"model_name": " Raw/Model ", "display_name": "Raw model", "model_metadata": {}}
            ]

        # 为 no_auth_discovery_is_account_scoped_pending_and_preserves_manual_disable 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(management_api, "_fetch_provider_models", discovered)
        # 为 no_auth_discovery_is_account_scoped_pending_and_preserves_manual_disable 准备 app.dependency_overrides[get_db…
        app.dependency_overrides[get_db] = database_session
        # 为 test_no_auth_discovery_is_account_scoped_pending_and_preserves_manual_disable 绑定 app.dependency_overrides[r…
        app.dependency_overrides[require_admin_or_enterprise_owner] = lambda: principal
        # 为 no_auth_discovery_is_account_scoped_pending_and_preserves_manual_disable 准备 body 场景数据
        body = {"provider_id": fixture.provider.id, "account_id": fixture.accounts[0].id}
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://isolated") as client:
                # 保留 response 的实际执行结果，供 no_auth_discovery_is_account_scoped_pending_and_preserves_manual_disable 核对行为
                response = await client.post("/api/v1/management/provider-models/sync", json=body)
                # 核对 response.status_code 满足 no_auth_discovery_is_account_scoped_pending_and_preserves_manual_disable 的…
                assert response.status_code == 200, response.text
                # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
                async with sessions.begin() as db:
                    # 按查询约定提取 bindings，让后续逻辑区分空结果和实际记录
                    bindings = (
                        await db.scalars(
                            select(ProviderAccountModel).where(ProviderAccountModel.remote_model_id == " Raw/Model ")
                        )
                    ).all()
                    # 核对 len、bindings 满足 no_auth_discovery_is_account_scoped_pending_and_preserves_manual_disable 的预期契约
                    assert len(bindings) == 1
                    # 为 no_auth_discovery_is_account_scoped_pending_and_preserves_manual_disable 准备 binding 场景数据
                    binding = bindings[0]
                    # 核对 binding.provider_account_id、fixture.accounts[索引].id、fixture.acco… 满足 no_auth_discovery_is_acco…
                    assert binding.provider_account_id == fixture.accounts[0].id
                    # 核对 binding.discovery_status、binding.is_active 满足 no_auth_discovery_is_account_scoped_pending_and_…
                    assert binding.discovery_status == "pending_review" and not binding.is_active
                    # 核对 binding.discovery_evidence、binding.endpoint_identity 满足 no_auth_discovery_is_account_scoped_pe…
                    assert binding.discovery_evidence and binding.endpoint_identity
                    # 为 no_auth_discovery_is_account_scoped_pending_and_preserves_manual_disable 准备 binding.is_manually…
                    binding.is_manually_disabled = True
                # 保留 response 的实际执行结果，供 no_auth_discovery_is_account_scoped_pending_and_preserves_manual_disable 核对行为
                response = await client.post("/api/v1/management/provider-models/sync", json=body)
                # 核对 response.status_code 满足 no_auth_discovery_is_account_scoped_pending_and_preserves_manual_disable 的…
                assert response.status_code == 200, response.text
                # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
                async with sessions() as db:
                    # 为 no_auth_discovery_is_account_scoped_pending_and_preserves_manual_disable 准备 unchanged 场景数据
                    unchanged = await db.get(ProviderAccountModel, binding.id)
                    # 核对 unchanged.is_manually_disabled、unchanged.is_active 满足 no_auth_discovery_is_account_scoped_pend…
                    assert unchanged.is_manually_disabled and not unchanged.is_active
                # 为 no_auth_discovery_is_account_scoped_pending_and_preserves_manual_disable 准备 principal.role 场景数据
                principal.role = "admin"
                # 为 test_no_auth_discovery_is_account_scoped_pending_and_preserves_manual_disable 绑定 principal.is_admin…
                principal.is_admin = lambda: True
                # 核对 Await.status_code、client.post、body 满足 no_auth_discovery_is_account_scoped_pending_and_preserves_ma…
                assert (await client.post("/api/v1/management/provider-models/sync", json=body)).status_code == 403
                # 核对 seen、fixture.accounts[索引].id、fixture.accounts 满足 no_auth_discovery_is_account_scoped_pending_and_p…
                assert seen == [fixture.accounts[0].id, fixture.accounts[0].id]
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 test_no_auth_discovery_is_account_scoped_pending_and_preserves_manual_disable …
            await engine.dispose()
