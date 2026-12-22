"""Verify local node registration against the current release schema and pool prerequisites."""

# 模块说明：实现 test_local_inference_creation_mysql 的职责、边界和可观察行为。

# 装配 AsyncIterator, Iterator 依赖，使 test_local_inference_creation_mysql 使用标准接口完成其职责
from collections.abc import AsyncIterator, Iterator

# 装配 json 依赖，使 test_local_inference_creation_mysql 使用标准接口完成其职责
import json

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Depends, FastAPI, Request

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_local_inference_creation_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import URL

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.domains.platform.models.audit_task，避免在本模块复制其规则
from app.domains.platform.models.audit_task import AuditOutboxEvent

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import local_inference_api as api

# 复用真实实现 app.domains.supply.default_pools，避免在本模块复制其规则
from app.domains.supply.default_pools import ensure_default_pool

# 复用真实实现 app.domains.supply.local_inference_runtime，避免在本模块复制其规则
from app.domains.supply.local_inference_runtime import ControlledHttpClient, ControlledHttpResponse, LocalInferenceError

# 复用真实实现 app.domains.supply.local_inference_service，避免在本模块复制其规则
from app.domains.supply.local_inference_service import process_model_sync

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountPoolMembership, LocalInferenceModelSync, Provider, ProviderAccount

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema


# 业务意图：Create and clean only the fixture's guarded, randomly named database.
@pytest.fixture(scope="module")
def local_schema() -> Iterator[str]:
    """Create and clean only the fixture's guarded, randomly named database."""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with temporary_acceptance_schema() as schema:
        # 执行当前表达式，保持其副作用和初始化时序。
        yield schema


# 业务意图：Save nodes before costing, and preserve explicit pool-entry checks and rollback.
@pytest.mark.parametrize("actor_role", ["enterprise_owner", "admin"])
async def test_local_registration_and_pool_preconditions(local_schema: str, actor_role: str, monkeypatch) -> None:
    """Save nodes before costing, and preserve explicit pool-entry checks and rollback."""
    # 调用 create 获取 url，供后续业务分支继续处理。
    url = URL.create(
        "mysql+aiomysql",
        username=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        host=settings.MYSQL_HOST,
        port=settings.MYSQL_PORT,
        database=local_schema,
    )
    # 调用 create_async_engine 获取 engine，供后续业务分支继续处理。
    engine = create_async_engine(url, hide_parameters=True)
    # 调用 async_sessionmaker 获取 sessions，供后续业务分支继续处理。
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    # 业务意图：Run each HTTP request in a real, independent database transaction.
    async def database() -> AsyncIterator[AsyncSession]:
        """Run each HTTP request in a real, independent database transaction."""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions() as db:
            # 执行当前表达式，保持其副作用和初始化时序。
            yield db

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions() as db:
            # 调用 scalar 获取 user，供后续业务分支继续处理。
            user = await db.scalar(select(User).where(User.role == "enterprise_owner").order_by(User.id).limit(1))
            # 保证内部不变量成立，避免无效状态继续传播。
            assert user is not None and user.enterprise_id is not None
            # 准备 owner，作为当前流程的中间状态或输出数据。
            owner = user.enterprise_id
            # 根据 actor_role == 'admin' 选择对应业务分支。
            if actor_role == "admin":
                # 调用 User 获取 user，供后续业务分支继续处理。
                user = User(username="local-inference-test-admin", password_hash="unused-test-identity", role="admin")
                # 调用 add 完成当前阶段的外部交互或状态处理。
                db.add(user)
                # 调用 commit 完成当前阶段的外部交互或状态处理。
                await db.commit()
        # 准备 user_id，作为当前流程的中间状态或输出数据。
        user_id = user.id
        # 准备 provider_code，作为当前流程的中间状态或输出数据。
        provider_code = f"local-{actor_role.replace('_', '-')}"

        # 业务意图：Match production authentication: the user belongs to the request's shared session.
        async def identity(db: AsyncSession = Depends(api.get_db)) -> User:
            """Match production authentication: the user belongs to the request's shared session."""
            # 调用 get 获取 current_user，供后续业务分支继续处理。
            current_user = await db.get(User, user_id)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert current_user is not None
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return current_user

        # 业务意图：Stub only upstream I/O while retaining the real adapter, database, and audit path.
        async def upstream_response(_client, *, url: str, **_kwargs) -> ControlledHttpResponse:
            """Stub only upstream I/O while retaining the real adapter, database, and audit path."""
            # 根据 url.endswith('/api/version') 选择对应业务分支。
            if url.endswith("/api/version"):
                # 准备 data，作为当前流程的中间状态或输出数据。
                data = {"version": "0.34.0"}
            # 根据 url.endswith('/api/tags') 选择对应业务分支。
            elif url.endswith("/api/tags"):
                # 准备 data，作为当前流程的中间状态或输出数据。
                data = {"models": [{"name": "test-model:latest"}]}
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 保证内部不变量成立，避免无效状态继续传播。
                assert url.endswith("/api/generate")
                # 准备 data，作为当前流程的中间状态或输出数据。
                data = {"response": "ok", "prompt_eval_count": 1, "eval_count": 1}
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return ControlledHttpResponse(
                200, {"content-type": "application/json"}, json.dumps(data).encode(), 1, "127.0.0.1"
            )

        # 准备 safe_error，作为当前流程的中间状态或输出数据。
        safe_error = api._error

        # 业务意图：Expose unexpected failures to pytest instead of hiding them behind the UI's generic message.
        def unexpected_error(request: Request, error: Exception):
            """Expose unexpected failures to pytest instead of hiding them behind the UI's generic message."""
            # 根据 not isinstance(error, LocalInferenceError) 选择对应业务分支。
            if not isinstance(error, LocalInferenceError):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise error
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return safe_error(request, error)

        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        monkeypatch.setattr(ControlledHttpClient, "request", upstream_response)
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        monkeypatch.setattr(api, "_error", unexpected_error)
        # 调用 FastAPI 获取 app，供后续业务分支继续处理。
        app = FastAPI()
        # 调用 include_router 完成当前阶段的外部交互或状态处理。
        app.include_router(api.router)
        # 准备 app.dependency_overrides[api.get_current_user]，作为当前流程的中间状态或输出数据。
        app.dependency_overrides[api.get_current_user] = identity
        # 准备 app.dependency_overrides[api.get_db]，作为当前流程的中间状态或输出数据。
        app.dependency_overrides[api.get_db] = database
        # 准备 prefix，作为当前流程的中间状态或输出数据。
        prefix = "/api/v1/management/local-inference"
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 调用 post 获取 policy，供后续业务分支继续处理。
            policy = await client.post(
                f"{prefix}/network-policies",
                json={
                    "scope": "enterprise",
                    "enterprise_id": owner,
                    "name": provider_code,
                    "allowed_cidrs": ["127.0.0.1/32"],
                    "allowed_ports": [11434],
                    "allowed_schemes": ["http"],
                    "allow_loopback": True,
                },
            )
            # 保证内部不变量成立，避免无效状态继续传播。
            assert policy.status_code == 201, policy.text
            # 准备 provider_payload，作为当前流程的中间状态或输出数据。
            provider_payload = {
                "scope": "enterprise",
                "enterprise_id": owner,
                "name": "Local Ollama",
                "code": provider_code,
                "provider_type": "ollama",
            }
            # Both roles must reject the retired system-provider scope without creating a row.
            rejected = await client.post(f"{prefix}/providers", json=provider_payload | {"scope": "system"})
            # 保证内部不变量成立，避免无效状态继续传播。
            assert rejected.status_code == 422, rejected.text
            # 保证内部不变量成立，避免无效状态继续传播。
            assert any(error["loc"] == ["body", "scope"] for error in rejected.json()["detail"])
            # 根据 actor_role == 'admin' 选择对应业务分支。
            if actor_role == "admin":
                # 调用 post 获取 rejected，供后续业务分支继续处理。
                rejected = await client.post(f"{prefix}/providers", json=provider_payload | {"enterprise_id": None})
                # 保证内部不变量成立，避免无效状态继续传播。
                assert rejected.status_code == 403, rejected.text
                # 平台管理员可读取总览，但不能代建企业供应或使用其凭据。
                rejected = await client.post(f"{prefix}/providers", json=provider_payload)
                # 核对 rejected.status_code 满足 local_registration_and_pool_preconditions 的预期契约
                assert rejected.status_code == 403
                # 为 local_registration_and_pool_preconditions 准备 overview 场景数据
                overview = await client.get(f"{prefix}/providers")
                # 核对 overview.status_code 满足 local_registration_and_pool_preconditions 的预期契约
                assert overview.status_code == 200
                # 在 test_local_registration_and_pool_preconditions 此路径结束处理，避免落入后续不适用的操作
                return
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 保证内部不变量成立，避免无效状态继续传播。
                assert await db.scalar(select(Provider.id).where(Provider.code == provider_code)) is None
            # 调用 post 获取 provider，供后续业务分支继续处理。
            provider = await client.post(
                f"{prefix}/providers",
                json=provider_payload,
            )
            # 保证内部不变量成立，避免无效状态继续传播。
            assert provider.status_code == 201, provider.text
            # 保证内部不变量成立，避免无效状态继续传播。
            assert provider.json()["data"]["enterprise_id"] == owner
            # 保证内部不变量成立，避免无效状态继续传播。
            assert provider.json()["data"]["scope_key"] == f"enterprise:{owner}"
            # 准备 provider_id，作为当前流程的中间状态或输出数据。
            provider_id = provider.json()["data"]["id"]
            # 准备 payload，作为当前流程的中间状态或输出数据。
            payload = {
                "account_label": "node",
                "endpoint": "http://127.0.0.1:11434",
                "network_policy_id": policy.json()["data"]["id"],
                "auth_scheme": "none",
            }
            # 调用 post 获取 created，供后续业务分支继续处理。
            created = await client.post(f"{prefix}/providers/{provider_id}/accounts", json=payload)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert created.status_code == 201, created.text
            # 准备 account_id，作为当前流程的中间状态或输出数据。
            account_id = created.json()["data"]["id"]
            # 遍历 ('diagnostics', 'probe')，逐项执行当前集合的处理逻辑。
            for operation in ("diagnostics", "probe"):
                # 调用 post 获取 diagnostic，供后续业务分支继续处理。
                diagnostic = await client.post(f"{prefix}/accounts/{account_id}/{operation}")
                # 保证内部不变量成立，避免无效状态继续传播。
                assert diagnostic.status_code == 200, diagnostic.text
                # 准备 result，作为当前流程的中间状态或输出数据。
                result = diagnostic.json()["data"]
                # 保证内部不变量成立，避免无效状态继续传播。
                assert result.get("result", result)["status"] == "healthy"
            # 调用 post 获取 queued，供后续业务分支继续处理。
            queued = await client.post(f"{prefix}/accounts/{account_id}/model-syncs")
            # 保证内部不变量成立，避免无效状态继续传播。
            assert queued.status_code == 202, queued.text
            # 准备 task_id，作为当前流程的中间状态或输出数据。
            task_id = queued.json()["data"]["id"]
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with sessions() as db:
                # 调用 get 获取 task，供后续业务分支继续处理。
                task = await db.get(LocalInferenceModelSync, task_id)
                # 保证内部不变量成立，避免无效状态继续传播。
                assert task is not None
                # 调用 process_model_sync 获取 finished，供后续业务分支继续处理。
                finished = await process_model_sync(db, task)
                # 保证内部不变量成立，避免无效状态继续传播。
                assert finished.status == "completed"
                # 保证内部不变量成立，避免无效状态继续传播。
                assert finished.discovered_count == 1
            # 调用 get 获取 matrix，供后续业务分支继续处理。
            matrix = await client.get(f"{prefix}/providers/{provider_id}/model-matrix")
            # 保证内部不变量成立，避免无效状态继续传播。
            assert matrix.status_code == 200, matrix.text
            # 准备 cells，作为当前流程的中间状态或输出数据。
            cells = matrix.json()["data"]["cells"]
            # 保证内部不变量成立，避免无效状态继续传播。
            assert len(cells) == 1
            # 保证内部不变量成立，避免无效状态继续传播。
            assert cells[0]["status"] == "pending_review"
            # 保证内部不变量成立，避免无效状态继续传播。
            assert cells[0]["enabled"] is False
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            mapped = await client.put(
                f"{prefix}/model-bindings/{cells[0]['binding_id']}",
                json={"enabled": True},
            )
            # 保证内部不变量成立，避免无效状态继续传播。
            assert mapped.status_code == 200, mapped.text
            # 调用 post 获取 inference，供后续业务分支继续处理。
            inference = await client.post(
                f"{prefix}/inference-tests",
                json={
                    "account_id": account_id,
                    "model_binding_id": cells[0]["binding_id"],
                    "prompt": "hi",
                    "max_output_tokens": 1,
                },
            )
            # 保证内部不变量成立，避免无效状态继续传播。
            assert inference.status_code == 200, inference.text
            # 保证内部不变量成立，避免无效状态继续传播。
            assert inference.json()["data"]["output"] == "ok"
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with sessions() as db:
                # 调用 get 获取 account，供后续业务分支继续处理。
                account = await db.get(ProviderAccount, account_id)
                # 保证内部不变量成立，避免无效状态继续传播。
                assert account is not None
                # 保证内部不变量成立，避免无效状态继续传播。
                assert account.subscription_product_id is None
                # 保证内部不变量成立，避免无效状态继续传播。
                assert account.base_url == "http://127.0.0.1:11434"
                # 保证内部不变量成立，避免无效状态继续传播。
                assert account.enterprise_id == owner
                # 保证内部不变量成立，避免无效状态继续传播。
                assert account.last_probe_status == "healthy"
                # 调用 list 获取 payloads，供后续业务分支继续处理。
                payloads = list((await db.scalars(select(AuditOutboxEvent.payload))).all())
                # 遍历 ('diagnostic', 'probe', 'inference_test')，逐项执行当前集合的处理逻辑。
                for action in ("diagnostic", "probe", "inference_test"):
                    # 调用 next 获取 audit，供后续业务分支继续处理。
                    audit = next(
                        item
                        for item in payloads
                        if item["action"] == f"local_inference.{action}.run" and item["target_id"] == account_id
                    )
                    # 保证内部不变量成立，避免无效状态继续传播。
                    assert audit["user_id"] == user_id
                    # 保证内部不变量成立，避免无效状态继续传播。
                    assert audit["enterprise_id"] == owner
                # 保证内部不变量成立，避免无效状态继续传播。
                assert (
                    await db.scalar(
                        select(func.count())
                        .select_from(AccountPoolMembership)
                        .where(AccountPoolMembership.account_id == account_id)
                    )
                    == 0
                )
                # 调用 get 获取 provider_row，供后续业务分支继续处理。
                provider_row = await db.get(Provider, provider_id)
                # 保证内部不变量成立，避免无效状态继续传播。
                assert provider_row is not None
                # 调用 ensure_default_pool 获取 pool，供后续业务分支继续处理。
                pool = await ensure_default_pool(db, provider_row)
                # 调用 commit 完成当前阶段的外部交互或状态处理。
                await db.commit()
                # 准备 pool_id，作为当前流程的中间状态或输出数据。
                pool_id = pool.id

            # A newly registered enterprise node has no cost version yet; reject explicit routing without losing it.
            pooled = await client.post(
                f"{prefix}/providers/{provider_id}/accounts",
                json=payload | {"account_label": "pooled-node", "initial_pool_id": pool_id},
            )
            # 保证内部不变量成立，避免无效状态继续传播。
            assert pooled.status_code == 409, pooled.text
            # 保证内部不变量成立，避免无效状态继续传播。
            assert pooled.json()["data"]["error_code"] == "enterprise_provider_cost_version_required"
            # 调用 get 获取 accounts，供后续业务分支继续处理。
            accounts = await client.get(f"{prefix}/providers/{provider_id}/accounts")
            # 保证内部不变量成立，避免无效状态继续传播。
            assert accounts.status_code == 200, accounts.text
            # 保证内部不变量成立，避免无效状态继续传播。
            assert len(accounts.json()["data"]["items"]) == 1
            # 调用 get 获取 listed，供后续业务分支继续处理。
            listed = await client.get(f"{prefix}/providers")
            # 保证内部不变量成立，避免无效状态继续传播。
            assert listed.status_code == 200, listed.text
            # 调用 next 获取 item，供后续业务分支继续处理。
            item = next(row for row in listed.json()["data"]["items"] if row["id"] == provider_id)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert item["node_count"] == 1
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 dispose 完成当前阶段的外部交互或状态处理。
        await engine.dispose()
