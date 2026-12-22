"""白名单策略：HTTP/服务写入与数据库、缓存读取的一致性回归。"""

# 模块说明：实现 test_ip_whitelist_policy 的职责、边界和可观察行为。

# 装配 AsyncIterator 依赖，使 test_ip_whitelist_policy 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 datetime 依赖，使 test_ip_whitelist_policy 使用标准接口完成其职责
from datetime import datetime

# 装配 ipaddress 依赖，使 test_ip_whitelist_policy 使用标准接口完成其职责
import ipaddress

# 装配 json 依赖，使 test_ip_whitelist_policy 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_ip_whitelist_policy 使用标准接口完成其职责
from pathlib import Path

# 装配 SimpleNamespace 依赖，使 test_ip_whitelist_policy 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock, Mock 依赖，使 test_ip_whitelist_policy 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_ip_whitelist_policy 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Table, insert, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# 复用真实实现 app.core.cache，避免在本模块复制其规则
from app.core.cache import ip_whitelist_cache

# 复用真实实现 app.core.exceptions，避免在本模块复制其规则
from app.core.exceptions import BusinessError

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import ip_whitelist

# 复用真实实现 app.domains.platform.models.ip_whitelist，避免在本模块复制其规则
from app.domains.platform.models.ip_whitelist import IpWhitelist

# 复用真实实现 app.domains.platform.services.ip_whitelist_service，避免在本模块复制其规则
from app.domains.platform.services.ip_whitelist_service import IpWhitelistService

# 复用真实实现 app.domains.platform.services.security_service，避免在本模块复制其规则
from app.domains.platform.services.security_service import SecurityService

# 复用真实实现 app.i18n，避免在本模块复制其规则
from app.i18n import get_message


# 调用 loads 获取 WHITELIST_CASES，供后续业务分支继续处理。
WHITELIST_CASES = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "ip_whitelist_cases.json").read_text(encoding="utf-8")
)


# 业务意图：提供可以观察提交、回滚和字段变更的写入会话。
@pytest.fixture
def write_db() -> AsyncMock:
    """提供可以观察提交、回滚和字段变更的写入会话。"""
    # 调用 SimpleNamespace 获取 row，供后续业务分支继续处理。
    row = SimpleNamespace(
        id=1,
        name="Proxy",
        whitelist_type="proxy_api",
        enterprise_id=7,
        allowed_ips=["192.0.2.0/24"],
        is_active=True,
        description=None,
    )
    # 准备 row.to_dict，作为当前流程的中间状态或输出数据。
    row.to_dict = lambda: {"id": row.id, "allowed_ips": row.allowed_ips, "is_active": row.is_active}
    # 调用 AsyncMock 获取 db，供后续业务分支继续处理。
    db = AsyncMock(spec=AsyncSession)
    # 调用 Mock 获取 db.execute.return_value，供后续业务分支继续处理。
    db.execute.return_value = Mock(scalar_one_or_none=Mock(return_value=row))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return db


# 业务意图：挂载真实白名单路由，以受控会话验证 HTTP 状态和服务层校验。
@pytest.fixture
async def client(write_db: AsyncMock) -> AsyncIterator[AsyncClient]:
    """挂载真实白名单路由，以受控会话验证 HTTP 状态和服务层校验。"""
    # 调用 FastAPI 获取 app，供后续业务分支继续处理。
    app = FastAPI()
    # 调用 include_router 完成当前阶段的外部交互或状态处理。
    app.include_router(ip_whitelist.router)
    # 调用 SimpleNamespace 获取 actor，供后续业务分支继续处理。
    actor = SimpleNamespace(id=1, is_admin=lambda: True, is_enterprise_owner=lambda: False)
    # 准备 app.dependency_overrides[ip_whitelist.get_db]，作为当前流程的中间状态或输出数据。
    app.dependency_overrides[ip_whitelist.get_db] = lambda: write_db
    # 准备 app.dependency_overrides[ip_whitelist.get_current_user]，作为当前流程的中间状态或输出数据。
    app.dependency_overrides[ip_whitelist.get_current_user] = lambda: actor
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http_client:
        # 执行当前表达式，保持其副作用和初始化时序。
        yield http_client


# 业务意图：即使同时停用规则，显式提交空数组也不能覆盖原名单。
@pytest.mark.parametrize("is_active", [True, False])
async def test_http_create_and_edit_reject_empty_list(
    client: AsyncClient,
    write_db: AsyncMock,
    is_active: bool,
) -> None:
    """即使同时停用规则，显式提交空数组也不能覆盖原名单。"""
    # 调用 scalar_one_or_none 获取 row，供后续业务分支继续处理。
    row = write_db.execute.return_value.scalar_one_or_none()
    # 准备 body，作为当前流程的中间状态或输出数据。
    body = {"allowed_ips": [], "is_active": is_active}
    # 调用 post 获取 created，供后续业务分支继续处理。
    created = await client.post(
        "/api/v1/ip-whitelist",
        json={**body, "name": "Proxy", "whitelist_type": "proxy_api", "enterprise_id": 7},
    )
    # 调用 put 获取 updated，供后续业务分支继续处理。
    updated = await client.put("/api/v1/ip-whitelist/1", json=body)
    # 遍历 (created, updated)，逐项执行当前集合的处理逻辑。
    for response in (created, updated):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.status_code == 400
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.json()["data"]["error_code"] == "WHITELIST_IPS_EMPTY"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.allowed_ips == ["192.0.2.0/24"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.is_active is True
    # 调用 assert_not_called 完成当前阶段的外部交互或状态处理。
    write_db.add.assert_not_called()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    write_db.flush.assert_not_awaited()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    write_db.commit.assert_not_awaited()


# 业务意图：只提交启用开关也必须校验数据库中已有的名单。
async def test_http_cannot_enable_empty_rule(client: AsyncClient, write_db: AsyncMock) -> None:
    """只提交启用开关也必须校验数据库中已有的名单。"""
    # 调用 scalar_one_or_none 获取 row，供后续业务分支继续处理。
    row = write_db.execute.return_value.scalar_one_or_none()
    # 准备 (row.allowed_ips, row.is_active)，作为当前流程的中间状态或输出数据。
    row.allowed_ips, row.is_active = [], False
    # 调用 put 获取 response，供后续业务分支继续处理。
    response = await client.put("/api/v1/ip-whitelist/1", json={"is_active": True})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 400
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json()["data"]["error_code"] == "WHITELIST_IPS_EMPTY"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.is_active is False
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    write_db.flush.assert_not_awaited()
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    write_db.rollback.assert_awaited_once()


# 业务意图：绕过路由直接调用服务也不能写入空名单。
@pytest.mark.parametrize("operation", ["create", "update"])
async def test_direct_service_rejects_empty_list(write_db: AsyncMock, operation: str) -> None:
    """绕过路由直接调用服务也不能写入空名单。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(BusinessError) as caught:
        # 根据 operation == 'create' 选择对应业务分支。
        if operation == "create":
            # 调用 create_whitelist 完成当前阶段的外部交互或状态处理。
            await IpWhitelistService.create_whitelist(
                write_db,
                name="Proxy",
                whitelist_type="proxy_api",
                allowed_ips=[],
                enterprise_id=7,
            )
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 update_whitelist 完成当前阶段的外部交互或状态处理。
            await IpWhitelistService.update_whitelist(write_db, 1, allowed_ips=[], name="Changed")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert caught.value.raw_message == "WHITELIST_IPS_EMPTY"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert write_db.execute.return_value.scalar_one_or_none().name == "Proxy"
    # 调用 assert_not_called 完成当前阶段的外部交互或状态处理。
    write_db.add.assert_not_called()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    write_db.flush.assert_not_awaited()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    write_db.commit.assert_not_awaited()
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    write_db.rollback.assert_awaited_once()


# 业务意图：停用不要求清空名单，修改其他字段及修正名单后启用均能正常提交。
@pytest.mark.parametrize(
    ("original_ips", "changes", "expected_active"),
    [
        (["192.0.2.0/24"], {"name": "Renamed"}, False),
        (["192.0.2.0/24"], {"is_active": True}, True),
        ([], {"is_active": False}, False),
        ([], {"is_active": True, "allowed_ips": ["198.51.100.1"]}, True),
    ],
)
async def test_service_accepts_explicit_disable_or_valid_enable(
    write_db: AsyncMock,
    original_ips: list[str],
    changes: dict,
    expected_active: bool,
) -> None:
    """停用不要求清空名单，修改其他字段及修正名单后启用均能正常提交。"""
    # 调用 scalar_one_or_none 获取 row，供后续业务分支继续处理。
    row = write_db.execute.return_value.scalar_one_or_none()
    # 准备 (row.allowed_ips, row.is_active)，作为当前流程的中间状态或输出数据。
    row.allowed_ips, row.is_active = original_ips, False
    # 调用 update_whitelist 完成当前阶段的外部交互或状态处理。
    await IpWhitelistService.update_whitelist(write_db, 1, **changes)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.allowed_ips == changes.get("allowed_ips", original_ips)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.is_active is expected_active
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    write_db.commit.assert_awaited_once()


# 业务意图：替换 Redis 传输，保留实际缓存编码、解码与未命中处理。
@pytest.fixture
def redis_cache(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """替换 Redis 传输，保留实际缓存编码、解码与未命中处理。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values: dict[str, str] = {}

    # 业务意图：保存缓存原始 JSON，校验正常 TTL。
    async def set(key: str, value: str, *, ex: int) -> None:
        """保存缓存原始 JSON，校验正常 TTL。"""
        # 保证内部不变量成立，避免无效状态继续传播。
        assert ex == ip_whitelist_cache.CACHE_TTL
        # 准备 values[key]，作为当前流程的中间状态或输出数据。
        values[key] = value

    # 调用 SimpleNamespace 获取 redis，供后续业务分支继续处理。
    redis = SimpleNamespace(get=AsyncMock(side_effect=values.get), set=AsyncMock(side_effect=set))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(ip_whitelist_cache, "get_redis", AsyncMock(return_value=redis))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return values


# 业务意图：创建独立内存表以执行真实规则筛选，不连接业务数据库。
@pytest.fixture
async def policy_db() -> AsyncIterator[AsyncSession]:
    """创建独立内存表以执行真实规则筛选，不连接业务数据库。"""
    # 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
    load_domain_models()
    # 调用 create_async_engine 获取 engine，供后续业务分支继续处理。
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 准备 table，作为当前流程的中间状态或输出数据。
        table = IpWhitelist.__table__
        # 保证内部不变量成立，避免无效状态继续传播。
        assert isinstance(table, Table)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with engine.begin() as connection:
            # 调用 run_sync 完成当前阶段的外部交互或状态处理。
            await connection.run_sync(table.create)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            # 执行当前表达式，保持其副作用和初始化时序。
            yield session
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 dispose 完成当前阶段的外部交互或状态处理。
        await engine.dispose()


# 业务意图：使用真实白名单表验证写入，隔离与本测试无关的企业展示和审计表。
@pytest.fixture
async def policy_client(policy_db: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncClient]:
    """使用真实白名单表验证写入，隔离与本测试无关的企业展示和审计表。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        IpWhitelist,
        "to_dict",
        lambda row: {
            "id": row.id,
            "allowed_ips": row.allowed_ips,
            "is_active": row.is_active,
        },
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(ip_whitelist.AuditService, "log", AsyncMock())
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(ip_whitelist_cache, "invalidate_whitelist_cache", AsyncMock())
    # 调用 FastAPI 获取 app，供后续业务分支继续处理。
    app = FastAPI()
    # 调用 include_router 完成当前阶段的外部交互或状态处理。
    app.include_router(ip_whitelist.router)
    # 调用 SimpleNamespace 获取 actor，供后续业务分支继续处理。
    actor = SimpleNamespace(id=1, is_admin=lambda: True, is_enterprise_owner=lambda: False)
    # 准备 app.dependency_overrides[ip_whitelist.get_db]，作为当前流程的中间状态或输出数据。
    app.dependency_overrides[ip_whitelist.get_db] = lambda: policy_db
    # 准备 app.dependency_overrides[ip_whitelist.get_current_user]，作为当前流程的中间状态或输出数据。
    app.dependency_overrides[ip_whitelist.get_current_user] = lambda: actor
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http_client:
        # 执行当前表达式，保持其副作用和初始化时序。
        yield http_client


# 业务意图：通过 HTTP 或直接服务写入后重新查库，实际匹配必须使用规范化后的值。
@pytest.mark.parametrize("entrypoint", ["http", "service"])
async def test_create_and_update_persist_normalized_values(
    policy_db: AsyncSession,
    policy_client: AsyncClient,
    entrypoint: str,
) -> None:
    """通过 HTTP 或直接服务写入后重新查库，实际匹配必须使用规范化后的值。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "name": "Enterprise",
        "whitelist_type": "proxy_api",
        "enterprise_id": 7,
        "allowed_ips": [" 192.0.2.1 ", "192.0.2.1/32", " 2001:0DB8:0:0:0:0:0:1 "],
    }
    # 根据 entrypoint == 'http' 选择对应业务分支。
    if entrypoint == "http":
        # 调用 post 获取 response，供后续业务分支继续处理。
        response = await policy_client.post("/api/v1/ip-whitelist", json=values)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.status_code == 200
        # 准备 created，作为当前流程的中间状态或输出数据。
        created = response.json()["data"]
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 create_whitelist 获取 created，供后续业务分支继续处理。
        created = await IpWhitelistService.create_whitelist(policy_db, **values)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert created["allowed_ips"] == ["192.0.2.1", "2001:db8::1"]
    # 准备 rule_id，作为当前流程的中间状态或输出数据。
    rule_id = created["id"]
    # 调用 expunge_all 完成当前阶段的外部交互或状态处理。
    policy_db.expunge_all()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await policy_db.scalar(select(IpWhitelist.allowed_ips).where(IpWhitelist.id == rule_id))
        == created["allowed_ips"]
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await SecurityService.check_ip_whitelist(policy_db, "proxy_api", "192.0.2.1", 7))["passed"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not (await SecurityService.check_ip_whitelist(policy_db, "proxy_api", "192.0.2.2", 7))["passed"]

    # 准备 changes，作为当前流程的中间状态或输出数据。
    changes = {"allowed_ips": [" 198.51.100.129/24 ", "198.51.100.0/24", " 2001:DB8::2 "]}
    # 根据 entrypoint == 'http' 选择对应业务分支。
    if entrypoint == "http":
        # 调用 put 获取 response，供后续业务分支继续处理。
        response = await policy_client.put(f"/api/v1/ip-whitelist/{rule_id}", json=changes)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.status_code == 200
        # 准备 updated，作为当前流程的中间状态或输出数据。
        updated = response.json()["data"]
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 update_whitelist 获取 updated，供后续业务分支继续处理。
        updated = await IpWhitelistService.update_whitelist(policy_db, rule_id, **changes)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert updated["allowed_ips"] == ["198.51.100.0/24", "2001:db8::2"]
    # 调用 expunge_all 完成当前阶段的外部交互或状态处理。
    policy_db.expunge_all()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await policy_db.scalar(select(IpWhitelist.allowed_ips).where(IpWhitelist.id == rule_id))
        == updated["allowed_ips"]
    )
    # 遍历 ['198.51.100.0', '198.51.100.255', '2001:db8::2']，逐项执行当前集合的处理逻辑。
    for address in ["198.51.100.0", "198.51.100.255", "2001:db8::2"]:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (await SecurityService.check_ip_whitelist(policy_db, "proxy_api", address, 7))["passed"]
    # 遍历 ['198.51.101.0', '192.0.2.1', '2001:db8::1']，逐项执行当前集合的处理逻辑。
    for address in ["198.51.101.0", "192.0.2.1", "2001:db8::1"]:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert not (await SecurityService.check_ip_whitelist(policy_db, "proxy_api", address, 7))["passed"]


# 业务意图：前端 smoke 共用输入在真实 HTTP 接口中得到相同接受/拒绝结果。
@pytest.mark.parametrize("case", WHITELIST_CASES, ids=lambda case: case["id"])
@pytest.mark.parametrize("method", ["post", "put"])
async def test_shared_frontend_cases_use_backend_validation(
    policy_db: AsyncSession,
    policy_client: AsyncClient,
    # 匹配此模式时执行对应分支；守卫条件仍须成立
    case: dict,
    method: str,
) -> None:
    """前端 smoke 共用输入在真实 HTTP 接口中得到相同接受/拒绝结果。"""
    # 根据 method == 'put' 选择对应业务分支。
    if method == "put":
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await policy_db.execute(
            insert(IpWhitelist).values(
                id=7,
                name="Original",
                enterprise_id=7,
                whitelist_type="proxy_api",
                allowed_ips=["198.51.100.42"],
                is_active=True,
            )
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await policy_db.commit()
    # 准备 body，作为当前流程的中间状态或输出数据。
    body = {"name": "Updated", "enterprise_id": 7, "whitelist_type": "proxy_api", "allowed_ips": case["submitted"]}
    # 准备 url，作为当前流程的中间状态或输出数据。
    url = "/api/v1/ip-whitelist/7" if method == "put" else "/api/v1/ip-whitelist"
    # 调用 request 获取 response，供后续业务分支继续处理。
    response = await policy_client.request(method, url, json=body)
    # 根据 case.get('error_code') 选择对应业务分支。
    if case.get("error_code"):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.status_code == 400
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.json()["data"]["error_code"] == case["error_code"]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.json()["message"] == get_message(
            case["error_code"],
            index=case["error_index"],
            ip=case["submitted"][case["error_index"] - 1],
        )
        # 调用 scalar 获取 stored，供后续业务分支继续处理。
        stored = await policy_db.scalar(select(IpWhitelist))
        # 根据 method == 'put' 选择对应业务分支。
        if method == "put":
            # 保证内部不变量成立，避免无效状态继续传播。
            assert stored is not None
            # 保证内部不变量成立，避免无效状态继续传播。
            assert stored.allowed_ips == ["198.51.100.42"]
            # 保证内部不变量成立，避免无效状态继续传播。
            assert stored.name == "Original"
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 保证内部不变量成立，避免无效状态继续传播。
            assert stored is None
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.status_code == 200
        # 准备 saved，作为当前流程的中间状态或输出数据。
        saved = response.json()["data"]
        # 调用 scalar 获取 stored_ips，供后续业务分支继续处理。
        stored_ips = await policy_db.scalar(select(IpWhitelist.allowed_ips).where(IpWhitelist.id == saved["id"]))
        # 保证内部不变量成立，避免无效状态继续传播。
        assert stored_ips == saved["allowed_ips"]
        # IPv4 映射 IPv6 的标准字符串在不同 Python 版本中可能不同，比较地址范围。
        assert [ipaddress.ip_network(item, strict=False) for item in stored_ips] == [
            ipaddress.ip_network(item, strict=False) for item in case["expected_ips"]
        ]


# 业务意图：整单校验失败时不新增记录，也不修改名称或保留前半段合法 IP。
@pytest.mark.parametrize("operation", ["create", "update"])
async def test_service_rejects_partly_invalid_list_without_changing_fields(write_db: AsyncMock, operation: str) -> None:
    """整单校验失败时不新增记录，也不修改名称或保留前半段合法 IP。"""
    # 调用 scalar_one_or_none 获取 row，供后续业务分支继续处理。
    row = write_db.execute.return_value.scalar_one_or_none()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(BusinessError) as caught:
        # 根据 operation == 'create' 选择对应业务分支。
        if operation == "create":
            # 调用 create_whitelist 完成当前阶段的外部交互或状态处理。
            await IpWhitelistService.create_whitelist(
                write_db,
                name="Changed",
                whitelist_type="proxy_api",
                allowed_ips=["198.51.100.1", "bad"],
                enterprise_id=7,
            )
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 update_whitelist 完成当前阶段的外部交互或状态处理。
            await IpWhitelistService.update_whitelist(
                write_db,
                1,
                name="Changed",
                allowed_ips=["198.51.100.1", "bad"],
            )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert caught.value.raw_message == "WHITELIST_IP_INVALID"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.name == "Proxy"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.allowed_ips == ["192.0.2.0/24"]
    # 调用 assert_not_called 完成当前阶段的外部交互或状态处理。
    write_db.add.assert_not_called()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    write_db.flush.assert_not_awaited()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    write_db.commit.assert_not_awaited()
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    write_db.rollback.assert_awaited_once()


# 业务意图：路由传递结构化校验错误参数，拒绝更新后仍保留完整旧配置。
async def test_http_invalid_item_reports_position_and_preserves_rule(client: AsyncClient, write_db: AsyncMock) -> None:
    """路由传递结构化校验错误参数，拒绝更新后仍保留完整旧配置。"""
    # 调用 put 获取 response，供后续业务分支继续处理。
    response = await client.put(
        "/api/v1/ip-whitelist/1",
        json={"name": "Changed", "allowed_ips": ["198.51.100.1", "bad"]},
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 400
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json()["data"]["error_code"] == "WHITELIST_IP_INVALID"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "2" in response.json()["message"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "bad" in response.json()["message"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "{" not in response.json()["message"]
    # 调用 scalar_one_or_none 获取 row，供后续业务分支继续处理。
    row = write_db.execute.return_value.scalar_one_or_none()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.allowed_ips == ["192.0.2.0/24"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.name == "Proxy"
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    write_db.flush.assert_not_awaited()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    write_db.commit.assert_not_awaited()


# 业务意图：无规则、空规则和 IPv4/IPv6 规则在回源与缓存命中后行为一致。
@pytest.mark.parametrize("whitelist_type", ["proxy_api", "admin_login"])
@pytest.mark.parametrize("allowed_ips", [None, [], ["192.0.2.0/24"], ["198.51.100.1"], ["2001:db8::/32"]])
async def test_system_database_and_cache_make_same_decision(
    policy_db: AsyncSession,
    redis_cache: dict[str, str],
    whitelist_type: str,
    allowed_ips: list[str] | None,
) -> None:
    """无规则、空规则和 IPv4/IPv6 规则在回源与缓存命中后行为一致。"""
    # 根据 allowed_ips is not None 选择对应业务分支。
    if allowed_ips is not None:
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await policy_db.execute(
            insert(IpWhitelist).values(
                name="System",
                whitelist_type=whitelist_type,
                allowed_ips=allowed_ips,
                is_active=True,
            )
        )
    # 准备 client_ip，作为当前流程的中间状态或输出数据。
    client_ip = "2001:db8::1" if allowed_ips == ["2001:db8::/32"] else "192.0.2.1"
    # 调用 check_ip_whitelist 获取 first，供后续业务分支继续处理。
    first = await SecurityService.check_ip_whitelist(policy_db, whitelist_type, client_ip)
    # 调用 AsyncMock 获取 cached_db，供后续业务分支继续处理。
    cached_db = AsyncMock(spec=AsyncSession)
    # 调用 check_ip_whitelist 获取 second，供后续业务分支继续处理。
    second = await SecurityService.check_ip_whitelist(cached_db, whitelist_type, client_ip)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first == second
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first["passed"] is (allowed_ips is None or allowed_ips in [["192.0.2.0/24"], ["2001:db8::/32"]])
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    cached_db.execute.assert_not_awaited()
    # 调用 loads 获取 entry，供后续业务分支继续处理。
    entry = json.loads(redis_cache[ip_whitelist_cache.CACHE_PREFIX + whitelist_type])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert entry["rule_exists"] is (allowed_ips is not None)
    # 根据 allowed_ips == [] 选择对应业务分支。
    if allowed_ips == []:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert first["error_code"] == "WHITELIST_CONFIG_EMPTY"


# 业务意图：用真实 SQL 验证企业优先、禁用/删除回退、类型及企业隔离。
@pytest.mark.parametrize(
    ("enterprise_state", "system_ips", "passed"),
    [
        ("absent", None, True),
        ("disabled", None, True),
        ("absent", ["192.0.2.0/24"], True),
        ("disabled", ["198.51.100.1"], False),
        ("deleted", ["198.51.100.1"], False),
        ("absent", [], False),
        ("empty", ["192.0.2.0/24"], False),
        ("empty", None, False),
        ("valid", [], True),
        ("valid", ["198.51.100.1"], True),
        ("absent", ["192.0.2.0/24", "broken"], False),
        ("valid", ["192.0.2.0/24", "broken"], True),
        ("foreign", None, True),
        ("other_type", None, True),
    ],
)
async def test_enterprise_priority_and_fallback(
    policy_db: AsyncSession,
    redis_cache: dict[str, str],
    enterprise_state: str,
    system_ips: list[str] | None,
    passed: bool,
) -> None:
    """用真实 SQL 验证企业优先、禁用/删除回退、类型及企业隔离。"""
    # 根据 system_ips is not None 选择对应业务分支。
    if system_ips is not None:
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await policy_db.execute(
            insert(IpWhitelist).values(
                name="System",
                whitelist_type="proxy_api",
                allowed_ips=system_ips,
                is_active=True,
            )
        )
    # 根据 enterprise_state != 'absent' 选择对应业务分支。
    if enterprise_state != "absent":
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await policy_db.execute(
            insert(IpWhitelist).values(
                name="Enterprise",
                enterprise_id=8 if enterprise_state == "foreign" else 7,
                whitelist_type="admin_login" if enterprise_state == "other_type" else "proxy_api",
                allowed_ips=["192.0.2.0/24"] if enterprise_state == "valid" else [],
                is_active=enterprise_state != "disabled",
                deleted_at=datetime(2026, 9, 11) if enterprise_state == "deleted" else None,
            )
        )
    # 调用 check_ip_whitelist 获取 result，供后续业务分支继续处理。
    result = await SecurityService.check_ip_whitelist(policy_db, "proxy_api", "192.0.2.1", enterprise_id=7)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["passed"] is passed
    # 保证内部不变量成立，避免无效状态继续传播。
    assert redis_cache == {}


# 业务意图：坏配置不能因缓存命中、企业读取或匹配条目顺序而放行。
@pytest.mark.parametrize("whitelist_type", ["proxy_api", "admin_login"])
@pytest.mark.parametrize("enterprise_id", [None, 7])
@pytest.mark.parametrize(
    "allowed_ips",
    [
        ["broken", "192.0.2.0/24"],
        ["192.0.2.0/24", "broken"],
        ["192.0.2.0/24", " "],
        ["192.0.2.0/24", None],
        ["192.0.2.0/24", 1],
        "192.0.2.1",
        None,
    ],
)
async def test_invalid_stored_whitelist_is_denied_on_every_read(
    policy_db: AsyncSession,
    redis_cache: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    whitelist_type: str,
    enterprise_id: int | None,
    allowed_ips,
) -> None:
    """坏配置不能因缓存命中、企业读取或匹配条目顺序而放行。"""
    # 调用 execute 完成当前阶段的外部交互或状态处理。
    await policy_db.execute(
        insert(IpWhitelist).values(
            name="Invalid",
            whitelist_type=whitelist_type,
            enterprise_id=enterprise_id,
            allowed_ips=allowed_ips,
            is_active=True,
        )
    )
    # 调用 check_ip_whitelist 获取 first，供后续业务分支继续处理。
    first = await SecurityService.check_ip_whitelist(policy_db, whitelist_type, "192.0.2.1", enterprise_id)
    # 调用 AsyncMock 获取 execute，供后续业务分支继续处理。
    execute = AsyncMock(wraps=policy_db.execute)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(policy_db, "execute", execute)
    # 调用 check_ip_whitelist 获取 second，供后续业务分支继续处理。
    second = await SecurityService.check_ip_whitelist(policy_db, whitelist_type, "192.0.2.1", enterprise_id)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first == second
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first["passed"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first["error_code"] == "WHITELIST_CONFIG_INVALID"
    # 准备 cache_accepts_shape，作为当前流程的中间状态或输出数据。
    cache_accepts_shape = isinstance(allowed_ips, list) and all(isinstance(item, str) for item in allowed_ips)
    # 根据 enterprise_id is None and cache_accepts_shape 选择对应业务分支。
    if enterprise_id is None and cache_accepts_shape:
        # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
        execute.assert_not_awaited()
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
        execute.assert_awaited_once()
    # 根据 enterprise_id is not None 选择对应业务分支。
    if enterprise_id is not None:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert redis_cache == {}


# 业务意图：停用或删除的系统规则不生效，其缓存也必须标记为无规则。
@pytest.mark.parametrize("state", ["disabled", "deleted"])
async def test_inactive_system_rule_is_cached_as_absent(
    policy_db: AsyncSession,
    redis_cache: dict[str, str],
    state: str,
) -> None:
    """停用或删除的系统规则不生效，其缓存也必须标记为无规则。"""
    # 调用 execute 完成当前阶段的外部交互或状态处理。
    await policy_db.execute(
        insert(IpWhitelist).values(
            name="System",
            whitelist_type="proxy_api",
            allowed_ips=[],
            is_active=state != "disabled",
            deleted_at=datetime(2026, 9, 11) if state == "deleted" else None,
        )
    )
    # 遍历 range(2)，逐项执行当前集合的处理逻辑。
    for _ in range(2):
        # 调用 check_ip_whitelist 获取 result，供后续业务分支继续处理。
        result = await SecurityService.check_ip_whitelist(policy_db, "proxy_api", "192.0.2.1")
        # 保证内部不变量成立，避免无效状态继续传播。
        assert result["passed"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert json.loads(redis_cache[ip_whitelist_cache.CACHE_PREFIX + "proxy_api"])["rule_exists"] is False


# 业务意图：生效规则存在时，缺失或错误的来源 IP 均不能提前放行。
@pytest.mark.parametrize("client_ip", ["", "invalid"])
@pytest.mark.parametrize("allowed_ips", [[], ["192.0.2.0/24"]])
async def test_missing_or_invalid_client_cannot_bypass_active_rule(
    policy_db: AsyncSession,
    redis_cache: dict[str, str],
    client_ip: str,
    allowed_ips: list[str],
) -> None:
    """生效规则存在时，缺失或错误的来源 IP 均不能提前放行。"""
    # 调用 execute 完成当前阶段的外部交互或状态处理。
    await policy_db.execute(
        insert(IpWhitelist).values(
            name="System",
            whitelist_type="proxy_api",
            allowed_ips=allowed_ips,
            is_active=True,
        )
    )
    # 遍历 range(2)，逐项执行当前集合的处理逻辑。
    for _ in range(2):
        # 调用 check_ip_whitelist 获取 result，供后续业务分支继续处理。
        result = await SecurityService.check_ip_whitelist(policy_db, "proxy_api", client_ip)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert result["passed"] is False


# 业务意图：缓存不可用、损坏或写入失败，都不能把数据库的空规则转换成无规则。
@pytest.mark.parametrize("cache_state", ["unavailable", "read_error", "write_error", "malformed"])
async def test_cache_failure_reloads_empty_rule_and_denies(
    policy_db: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    cache_state: str,
) -> None:
    """缓存不可用、损坏或写入失败，都不能把数据库的空规则转换成无规则。"""
    # 调用 execute 完成当前阶段的外部交互或状态处理。
    await policy_db.execute(
        insert(IpWhitelist).values(
            name="System",
            whitelist_type="proxy_api",
            allowed_ips=[],
            is_active=True,
        )
    )
    # 调用 SimpleNamespace 获取 redis，供后续业务分支继续处理。
    redis = SimpleNamespace(get=AsyncMock(return_value=None), set=AsyncMock())
    # 根据 cache_state == 'read_error' 选择对应业务分支。
    if cache_state == "read_error":
        # 调用 RuntimeError 获取 redis.get.side_effect，供后续业务分支继续处理。
        redis.get.side_effect = RuntimeError("cache unavailable")
    # 根据 cache_state == 'write_error' 选择对应业务分支。
    elif cache_state == "write_error":
        # 调用 RuntimeError 获取 redis.set.side_effect，供后续业务分支继续处理。
        redis.set.side_effect = RuntimeError("cache unavailable")
    # 根据 cache_state == 'malformed' 选择对应业务分支。
    elif cache_state == "malformed":
        # 准备 redis.get.return_value，作为当前流程的中间状态或输出数据。
        redis.get.return_value = '{"rule_exists": false, "allowed_ips": ["192.0.2.1"]}'
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        ip_whitelist_cache,
        "get_redis",
        AsyncMock(return_value=None if cache_state == "unavailable" else redis),
    )
    # 调用 check_ip_whitelist 获取 result，供后续业务分支继续处理。
    result = await SecurityService.check_ip_whitelist(policy_db, "proxy_api", "192.0.2.1")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["passed"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["error_code"] == "WHITELIST_CONFIG_EMPTY"


# 业务意图：新增错误码在中英文中均提供可读消息。
@pytest.mark.parametrize("lang", ["zh-CN", "en"])
def test_empty_rule_errors_are_translated(lang: str) -> None:
    """新增错误码在中英文中均提供可读消息。"""
    # 遍历 ('WHITELIST_IPS_EMPTY', 'WHITELIST_CONFIG_EMPTY')，逐项执行当前集合的处理逻辑。
    for key in ("WHITELIST_IPS_EMPTY", "WHITELIST_CONFIG_EMPTY"):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert get_message(key, lang=lang) != key
