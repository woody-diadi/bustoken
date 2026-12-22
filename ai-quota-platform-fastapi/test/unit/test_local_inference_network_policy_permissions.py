"""Exercise network-policy permissions through HTTP and real tenant-filtered SQL."""

# 模块说明：实现 test_local_inference_network_policy_permissions 的职责、边界和可观察行为。

# 装配 AsyncIterator 依赖，使 test_local_inference_network_policy_permissions 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 Any 依赖，使 test_local_inference_network_policy_permissions 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_local_inference_network_policy_permissions 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_local_inference_network_policy_permissions 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Column, Integer, MetaData, Table, event, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import local_inference_api as api

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import LocalInferenceNetworkPolicy


# 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
load_domain_models()
# 准备 PolicyClient，作为当前流程的中间状态或输出数据。
PolicyClient = tuple[AsyncClient, User, AsyncSession, AsyncMock]
# 准备 POLICY_URL，作为当前流程的中间状态或输出数据。
POLICY_URL = "/api/v1/management/local-inference/network-policies"


# 业务意图：Return an exact-address policy without requiring any network requests.
def policy_body() -> dict[str, Any]:
    """Return an exact-address policy without requiring any network requests."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "scope": "enterprise",
        "name": "inference-node",
        "allowed_cidrs": ["10.0.0.5/32"],
        "allowed_host_patterns": [],
        "allowed_dns_suffixes": [],
        "allowed_ports": [11434],
        "allowed_schemes": ["http"],
        "allow_loopback": False,
        "status": "active",
    }


# 业务意图：Use real routes and an isolated SQLite database; replace identity and audit delivery.
@pytest.fixture
async def policy_client(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[PolicyClient]:
    """Use real routes and an isolated SQLite database; replace identity and audit delivery."""
    # 调用 create_async_engine 获取 engine，供后续业务分支继续处理。
    engine = create_async_engine("sqlite+aiosqlite://")

    # 业务意图：Support the production ownership check without altering mapped models.
    @event.listens_for(engine.sync_engine, "connect")
    def sqlite_functions(connection: Any, _record: Any) -> None:
        """Support the production ownership check without altering mapped models."""
        # 调用 create_function 完成当前阶段的外部交互或状态处理。
        connection.create_function("CONCAT", 2, lambda prefix, value: f"{prefix}{value}")

    # 调用 MetaData 获取 metadata，供后续业务分支继续处理。
    metadata = MetaData()
    # 调用 Table 获取 enterprises，供后续业务分支继续处理。
    enterprises = Table("enterprises", metadata, Column("id", Integer, primary_key=True))
    # 调用 to_metadata 获取 policy_table，供后续业务分支继续处理。
    policy_table = LocalInferenceNetworkPolicy.__table__.to_metadata(metadata)
    # 调用 Integer 获取 policy_table.c.id.type，供后续业务分支继续处理。
    policy_table.c.id.type = Integer()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with engine.begin() as connection:
        # 调用 exec_driver_sql 完成当前阶段的外部交互或状态处理。
        await connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        # 调用 run_sync 完成当前阶段的外部交互或状态处理。
        await connection.run_sync(metadata.create_all)
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await connection.execute(enterprises.insert(), [{"id": 7}, {"id": 8}])

    # 调用 User 获取 user，供后续业务分支继续处理。
    user = User(id=9, username="policy-owner", role="enterprise_owner", enterprise_id=7)
    # 调用 AsyncMock 获取 audit，供后续业务分支继续处理。
    audit = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_audit", audit)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with AsyncSession(engine, expire_on_commit=False) as db:
            # 遍历 ((11, 7), (12, 8), (13, None))，逐项执行当前集合的处理逻辑。
            for policy_id, enterprise_id in ((11, 7), (12, 8), (13, None)):
                # 调用 policy_body 获取 values，供后续业务分支继续处理。
                values = policy_body()
                # 调用 update 完成当前阶段的外部交互或状态处理。
                values.update(
                    id=policy_id,
                    enterprise_id=enterprise_id,
                    scope="enterprise" if enterprise_id else "system",
                    scope_key=f"enterprise:{enterprise_id}" if enterprise_id else "system",
                )
                # 调用 add 完成当前阶段的外部交互或状态处理。
                db.add(LocalInferenceNetworkPolicy(**values))
            # 调用 commit 完成当前阶段的外部交互或状态处理。
            await db.commit()

            # 调用 FastAPI 获取 app，供后续业务分支继续处理。
            app = FastAPI()
            # 调用 include_router 完成当前阶段的外部交互或状态处理。
            app.include_router(api.router)
            # 准备 app.dependency_overrides[api.get_current_user]，作为当前流程的中间状态或输出数据。
            app.dependency_overrides[api.get_current_user] = lambda: user
            # 准备 app.dependency_overrides[api.get_db]，作为当前流程的中间状态或输出数据。
            app.dependency_overrides[api.get_db] = lambda: db
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                # 执行当前表达式，保持其副作用和初始化时序。
                yield client, user, db, audit
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 dispose 完成当前阶段的外部交互或状态处理。
        await engine.dispose()


# 业务意图：Omitted and matching enterprise IDs both persist and audit the authenticated owner.
@pytest.mark.parametrize("enterprise_id", [None, 7])
async def test_owner_creates_policy_in_authenticated_enterprise(
    policy_client: PolicyClient, enterprise_id: int | None
) -> None:
    """Omitted and matching enterprise IDs both persist and audit the authenticated owner."""
    # 准备 (client, _user, db, audit)，作为当前流程的中间状态或输出数据。
    client, _user, db, audit = policy_client
    # 准备 body，作为当前流程的中间状态或输出数据。
    body = policy_body() | {"name": "second-node", "enterprise_id": enterprise_id}
    # 调用 post 获取 response，供后续业务分支继续处理。
    response = await client.post(POLICY_URL, json=body)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 201, response.json()
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = response.json()["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (data["enterprise_id"], data["scope"], data["scope_key"]) == (7, "enterprise", "enterprise:7")
    # 调用 get 获取 row，供后续业务分支继续处理。
    row = await db.get(LocalInferenceNetworkPolicy, data["id"])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row is not None and row.name == "second-node"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert audit.await_args.args[2:] == (
        "local_inference.network_policy.create",
        "local_inference_network_policy",
        row.id,
        7,
    )


# 业务意图：An owner can change the address rules and status only on their own stored policy.
@pytest.mark.parametrize("status", ["active", "disabled"])
async def test_owner_updates_own_policy(policy_client: PolicyClient, status: str) -> None:
    """An owner can change the address rules and status only on their own stored policy."""
    # 准备 (client, _user, db, audit)，作为当前流程的中间状态或输出数据。
    client, _user, db, audit = policy_client
    # 准备 body，作为当前流程的中间状态或输出数据。
    body = policy_body() | {"name": "updated-node", "allowed_ports": [8000], "status": status}
    # 调用 put 获取 response，供后续业务分支继续处理。
    response = await client.put(f"{POLICY_URL}/11", json=body)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200, response.json()
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = response.json()["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (data["name"], data["allowed_ports"], data["status"], data["version"]) == ("updated-node", [8000], status, 2)
    # 调用 expire_all 完成当前阶段的外部交互或状态处理。
    db.expire_all()
    # 调用 get 获取 row，供后续业务分支继续处理。
    row = await db.get(LocalInferenceNetworkPolicy, 11)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row is not None and row.scope_key == "enterprise:7" and row.name == "updated-node"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert audit.await_args.args[2:] == (
        "local_inference.network_policy.update",
        "local_inference_network_policy",
        11,
        7,
    )


# 业务意图：Forged enterprise and system parameters are rejected before any policy write.
@pytest.mark.parametrize("body_changes", [{"enterprise_id": 8}, {"scope": "system"}])
@pytest.mark.parametrize("method", ["POST", "PUT"])
async def test_owner_cannot_forge_another_scope(
    policy_client: PolicyClient, body_changes: dict[str, Any], method: str
) -> None:
    """Forged enterprise and system parameters are rejected before any policy write."""
    # 准备 (client, _user, db, audit)，作为当前流程的中间状态或输出数据。
    client, _user, db, audit = policy_client
    # 准备 url，作为当前流程的中间状态或输出数据。
    url = POLICY_URL if method == "POST" else f"{POLICY_URL}/11"
    # 调用 request 获取 response，供后续业务分支继续处理。
    response = await client.request(method, url, json=policy_body() | body_changes)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 403, response.json()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json()["data"]["error_code"] == "LOCAL_PERMISSION_DENIED"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len((await db.scalars(select(LocalInferenceNetworkPolicy))).all()) == 3
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    audit.assert_not_awaited()


# 业务意图：A valid own-enterprise body cannot bypass the stored row's tenant boundary.
@pytest.mark.parametrize("policy_id", [12, 13, 999])
async def test_owner_cannot_update_foreign_system_or_missing_policy(
    policy_client: PolicyClient, policy_id: int
) -> None:
    """A valid own-enterprise body cannot bypass the stored row's tenant boundary."""
    # 准备 (client, _user, db, audit)，作为当前流程的中间状态或输出数据。
    client, _user, db, audit = policy_client
    # 调用 put 获取 response，供后续业务分支继续处理。
    response = await client.put(f"{POLICY_URL}/{policy_id}", json=policy_body() | {"name": "forged"})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 404, response.json()
    # 调用 all 获取 rows，供后续业务分支继续处理。
    rows = (await db.scalars(select(LocalInferenceNetworkPolicy))).all()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(row.name == "inference-node" and row.version == 1 for row in rows)
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    audit.assert_not_awaited()


# 业务意图：Enterprise readers see only their own rules and cannot change tenant through query parameters.
@pytest.mark.parametrize("role", ["enterprise_owner", "finance_admin", "operations_admin", "department_admin"])
async def test_enterprise_policy_lists_are_isolated(policy_client: PolicyClient, role: str) -> None:
    """Enterprise readers see only their own rules and cannot change tenant through query parameters."""
    # 准备 (client, user, _db, _audit)，作为当前流程的中间状态或输出数据。
    client, user, _db, _audit = policy_client
    # 准备 user.role，作为当前流程的中间状态或输出数据。
    user.role = role
    # 遍历 ({}, {'enterprise_id': 7})，逐项执行当前集合的处理逻辑。
    for params in ({}, {"enterprise_id": 7}):
        # 调用 get 获取 response，供后续业务分支继续处理。
        response = await client.get(POLICY_URL, params=params)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.status_code == 200, response.json()
        # 保证内部不变量成立，避免无效状态继续传播。
        assert [row["id"] for row in response.json()["data"]["items"]] == [11]
    # 调用 get 获取 response，供后续业务分支继续处理。
    response = await client.get(POLICY_URL, params={"enterprise_id": 8})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 403, response.json()


# 业务意图：Opening enterprise policy management does not grant writes to read-only or employee roles.
@pytest.mark.parametrize(
    "role", ["viewer", "employee", "project_manager", "finance_admin", "operations_admin", "department_admin"]
)
async def test_non_managing_roles_cannot_write_policies(policy_client: PolicyClient, role: str) -> None:
    """Opening enterprise policy management does not grant writes to read-only or employee roles."""
    # 准备 (client, user, _db, audit)，作为当前流程的中间状态或输出数据。
    client, user, _db, audit = policy_client
    # 准备 user.role，作为当前流程的中间状态或输出数据。
    user.role = role
    # 调用 post 获取 created，供后续业务分支继续处理。
    created = await client.post(POLICY_URL, json=policy_body())
    # 调用 put 获取 updated，供后续业务分支继续处理。
    updated = await client.put(f"{POLICY_URL}/11", json=policy_body())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert created.status_code == updated.status_code == 403
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    audit.assert_not_awaited()


# 业务意图：A malformed owner identity never falls back to global or system policy access.
async def test_owner_without_enterprise_cannot_read_or_write_policies(policy_client: PolicyClient) -> None:
    """A malformed owner identity never falls back to global or system policy access."""
    # 准备 (client, user, _db, audit)，作为当前流程的中间状态或输出数据。
    client, user, _db, audit = policy_client
    # 准备 user.enterprise_id，作为当前流程的中间状态或输出数据。
    user.enterprise_id = None
    # 准备 responses，作为当前流程的中间状态或输出数据。
    responses = [
        await client.get(POLICY_URL),
        await client.post(POLICY_URL, json=policy_body()),
        await client.put(f"{POLICY_URL}/11", json=policy_body()),
    ]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(response.status_code == 403 for response in responses)
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    audit.assert_not_awaited()


# 业务意图：Administrators retain create/update rights in either explicitly selected resource scope.
@pytest.mark.parametrize("enterprise_id,policy_id", [(7, 11), (8, 12), (None, 13)])
async def test_admin_keeps_enterprise_and_system_management(
    policy_client: PolicyClient, enterprise_id: int | None, policy_id: int
) -> None:
    """Administrators retain create/update rights in either explicitly selected resource scope."""
    # 准备 (client, user, _db, audit)，作为当前流程的中间状态或输出数据。
    client, user, _db, audit = policy_client
    # 准备 user.role，作为当前流程的中间状态或输出数据。
    user.role = "admin"
    # 准备 body，作为当前流程的中间状态或输出数据。
    body = policy_body() | {
        "enterprise_id": enterprise_id,
        "scope": "enterprise" if enterprise_id else "system",
        "name": "admin-created",
    }
    # 调用 post 获取 created，供后续业务分支继续处理。
    created = await client.post(POLICY_URL, json=body)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert created.status_code == 201, created.json()
    # 调用 put 获取 updated，供后续业务分支继续处理。
    updated = await client.put(f"{POLICY_URL}/{policy_id}", json=body | {"name": "admin-updated"})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert updated.status_code == 200, updated.json()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert audit.await_args.args[-1] == enterprise_id


# 业务意图：Admin scope selection and immutable ownership remain enforced after delegation.
async def test_admin_requires_enterprise_and_cannot_move_policies(policy_client: PolicyClient) -> None:
    """Admin scope selection and immutable ownership remain enforced after delegation."""
    # 准备 (client, user, _db, audit)，作为当前流程的中间状态或输出数据。
    client, user, _db, audit = policy_client
    # 准备 user.role，作为当前流程的中间状态或输出数据。
    user.role = "admin"
    # 调用 post 获取 missing，供后续业务分支继续处理。
    missing = await client.post(POLICY_URL, json=policy_body())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert missing.status_code == 400
    # 遍历 ({'enterprise_id': 8}, {'scope': 'system'})，逐项执行当前集合的处理逻辑。
    for body_changes in ({"enterprise_id": 8}, {"scope": "system"}):
        # 调用 put 获取 moved，供后续业务分支继续处理。
        moved = await client.put(f"{POLICY_URL}/11", json=policy_body() | body_changes)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert moved.status_code == 409, moved.json()
        # 保证内部不变量成立，避免无效状态继续传播。
        assert moved.json()["data"]["error_code"] == "LOCAL_NETWORK_POLICY_SCOPE_IMMUTABLE"
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    audit.assert_not_awaited()


# 业务意图：Admin list queries retain the existing all-enterprise and selected-enterprise views.
@pytest.mark.parametrize("enterprise_id,expected", [(None, {11, 12, 13}), (7, {11, 13}), (8, {12, 13})])
async def test_admin_policy_list_preserves_scope_selection(
    policy_client: PolicyClient, enterprise_id: int | None, expected: set[int]
) -> None:
    """Admin list queries retain the existing all-enterprise and selected-enterprise views."""
    # 准备 (client, user, _db, _audit)，作为当前流程的中间状态或输出数据。
    client, user, _db, _audit = policy_client
    # 准备 user.role，作为当前流程的中间状态或输出数据。
    user.role = "admin"
    # 调用 get 获取 response，供后续业务分支继续处理。
    response = await client.get(POLICY_URL, params={} if enterprise_id is None else {"enterprise_id": enterprise_id})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200, response.json()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {row["id"] for row in response.json()["data"]["items"]} == expected


# 业务意图：Delegated owners still cannot save unauthorized loopback or metadata targets.
@pytest.mark.parametrize("cidr", ["127.0.0.1/32", "169.254.169.254/32"])
async def test_delegation_retains_network_validation(policy_client: PolicyClient, cidr: str) -> None:
    """Delegated owners still cannot save unauthorized loopback or metadata targets."""
    # 准备 (client, _user, _db, audit)，作为当前流程的中间状态或输出数据。
    client, _user, _db, audit = policy_client
    # 调用 post 获取 response，供后续业务分支继续处理。
    response = await client.post(POLICY_URL, json=policy_body() | {"allowed_cidrs": [cidr]})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 400, response.json()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    audit.assert_not_awaited()
