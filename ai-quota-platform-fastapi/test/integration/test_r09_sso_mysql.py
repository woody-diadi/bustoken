"""R09 SSO 本地验收：真实 MySQL/Redis，IdP 的 HTTP 响应完全在进程内模拟。"""

# URL/state 解析和上下文清理均在测试进程中完成，不启动真实浏览器认证。
from collections.abc import AsyncIterator

# 装配 asynccontextmanager 依赖，使 test_r09_sso_mysql 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 装配 dataclass 依赖，使 test_r09_sso_mysql 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 Any 依赖，使 test_r09_sso_mysql 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_r09_sso_mysql 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 parse_qs, urlparse 依赖，使 test_r09_sso_mysql 使用标准接口完成其职责
from urllib.parse import parse_qs, urlparse

# 装配 uuid4 依赖，使 test_r09_sso_mysql 使用标准接口完成其职责
from uuid import uuid4

# Redis 仅访问随机前缀键；HTTP 只允许 ASGI 与 MockTransport。
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 依赖 jwt 的正式接口处理登录令牌的签名和载荷
import jwt

# 装配 pytest 依赖，使 test_r09_sso_mysql 使用标准接口完成其职责
import pytest

# 装配 pytest_asyncio 依赖，使 test_r09_sso_mysql 使用标准接口完成其职责
import pytest_asyncio

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
from redis.asyncio import Redis

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用真实实现 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import SSOConfig

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import auth

# 复用真实实现 app.domains.platform.models.employee_oauth_identity，避免在本模块复制其规则
from app.domains.platform.models.employee_oauth_identity import EmployeeOAuthIdentity

# 跨企业撤销用例只在隔离库建立另一个合法租户。
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.platform.models.token_blacklist，避免在本模块复制其规则
from app.domains.platform.models.token_blacklist import TokenBlacklist

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.services.oauth2_client，避免在本模块复制其规则
from app.domains.platform.services.oauth2_client import OAuth2Client

# 复用真实实现 test.integration.test_r09_local_acceptance，避免在本模块复制其规则
from test.integration.test_r09_local_acceptance import (
    LocalFlow,
)

# 复用真实实现 test.integration.test_r09_local_acceptance，避免在本模块复制其规则
from test.integration.test_r09_local_acceptance import (
    local_flow as local_flow,
)

# 复用真实实现 test.integration.test_r09_local_acceptance，避免在本模块复制其规则
from test.integration.test_r09_local_acceptance import (
    local_schema as local_schema,
)

# 复用真实实现 test.support.component_licensing，避免在本模块复制其规则
from test.support.component_licensing import install_component_license

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import Issuer

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import issuer as issuer


class ScopedRedis:
    """真实 Redis 操作保持原始 TTL/GETDEL 语义，仅隔离本次测试键名。"""

    def __init__(self, client: Redis) -> None:
        """为当前用例创建独立前缀并登记自己写入的键。"""
        # 不使用 flushdb 或扫描删除，避免触碰其他会话的数据。
        self.client = client
        # 为 __init__ 准备 self.prefix 场景数据
        self.prefix = f"r09-sso:{uuid4().hex}:"
        # 为 __init__ 准备 self.keys 场景数据
        self.keys: set[str] = set()

    async def set(self, key: str, value: str, *, ex: int) -> None:
        """真实写入带过期时间的键，并保留精确清理清单。"""
        # 使用 SET EX 避免测试自身新增已弃用接口，TTL 与生产 SETEX 一致。
        scoped = self.prefix + key
        # 通过 self.keys.add 维护 set 的阶段集合，使后续成员处理基于最新状态
        self.keys.add(scoped)
        # 等待 self.client.set 完成 set 此阶段的边界操作
        await self.client.set(scoped, value, ex=ex)

    async def getdel(self, key: str) -> str | None:
        """真实原子读取并删除单次使用的 state 或 ticket。"""
        # 即使同一键被重复读取也不会从本地缓存返回旧身份。
        return await self.client.getdel(self.prefix + key)


@dataclass
class SSOFlow:
    """收集本地模拟 IdP 和真实存储的验收上下文。"""

    # 固定 flow 的字段类型边界，供构造与后续校验保持一致
    flow: LocalFlow
    # 固定 client 的字段类型边界，供构造与后续校验保持一致
    client: httpx.AsyncClient
    # 固定 config_id 的字段类型边界，供构造与后续校验保持一致
    config_id: int
    # 固定 redis 的字段类型边界，供构造与后续校验保持一致
    redis: ScopedRedis
    # 固定 claims 的字段类型边界，供构造与后续校验保持一致
    claims: dict[str, Any]
    # 固定 requests 的字段类型边界，供构造与后续校验保持一致
    requests: list[str]


@pytest_asyncio.fixture
async def sso_flow(local_flow: LocalFlow, issuer: Issuer, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[SSOFlow]:
    """保留完整登录路由与 OAuth 解析，仅隔离网络和存储目标。"""
    # 所有主机均为不可解析测试域，URL 验证替身拒绝意外外部目标。
    origin = "https://idp.r09.invalid"
    # 为 sso_flow 准备 claims 场景数据
    claims: dict[str, Any] = {"sub": "r09-employee", "email": "employee1@example.com", "email_verified": True}
    # 为 sso_flow 准备 requests 场景数据
    requests: list[str] = []

    def validate_url(_self: OAuth2Client, url: str | None, _field: str) -> str | None:
        """禁止生产 DNS 检查外呼，只接收本用例的模拟 IdP 地址。"""
        # 空的可选 JWKS 地址符合生产配置约定；所有非空目标必须属于测试域。
        assert not url or url.startswith(origin + "/")
        # 将 url 交还调用方，作为 validate_url 的处理结果
        return url

    def idp(request: httpx.Request) -> httpx.Response:
        """模拟 IdP 换码和用户信息响应，任何额外请求立即失败。"""
        # 仍使用生产 OAuth 客户端构造请求、解析响应和校验身份字段。
        requests.append(request.url.path)
        # 依据 request.url.path 区分处理路径，保证 idp 只执行适用分支
        if request.url.path == "/token":
            # 为 idp 准备 form 场景数据
            form = parse_qs(request.content.decode())
            # 核对 form 满足 idp 的预期契约
            assert form["code"] == ["r09-code"] and form["code_verifier"][0]
            # 将 httpx.Response 交还调用方，作为 idp 的处理结果
            return httpx.Response(200, json={"access_token": "r09-local-only", "token_type": "Bearer"})
        # 核对 request.url.path 满足 idp 的预期契约
        assert request.url.path == "/userinfo"
        # 核对 request.headers 满足 idp 的预期契约
        assert request.headers["authorization"] == "Bearer r09-local-only"
        # 将 httpx.Response、claims 交还调用方，作为 idp 的处理结果
        return httpx.Response(200, json=claims)

    @asynccontextmanager
    async def mock_http(_timeout: float) -> AsyncIterator[httpx.AsyncClient]:
        """用强制 MockTransport 替代外部 HTTPS 客户端。"""
        # 不存在默认网络回退，任何请求都由上面的处理器接收。
        async with httpx.AsyncClient(transport=httpx.MockTransport(idp)) as client:
            # 向调用方逐项交付 client
            yield client

    async def isolated_db() -> AsyncIterator[AsyncSession]:
        """SSO 使用自己的实际数据库依赖，不覆盖身份认证函数。"""
        # 回调身份绑定和会话建立仍由生产事务管理执行。
        async with local_flow.sessions() as db:
            # 向调用方逐项交付 db
            yield db

    # 使用测试专用签名材料，不读取或输出真实 IdP 凭据。
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", "r09-local-jwt-signing-key-only-32-characters")
    # 为 sso_flow 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "JWT_REFRESH_SECRET_KEY", "r09-local-refresh-signing-key-only-32-characters")
    # 为 sso_flow 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(OAuth2Client, "_validate_https_url", validate_url)
    # 为 sso_flow 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(auth, "oauth_http_client", mock_http)
    # 为 sso_flow 准备 client 场景数据
    client = Redis(
        host=settings.REDIS_HOST,
        port=settings.REDIS_PORT,
        db=settings.REDIS_DB,
        password=settings.REDIS_PASSWORD,
        decode_responses=True,
    )
    # 为 sso_flow 准备 scoped 场景数据
    scoped = ScopedRedis(client)
    # 为 sso_flow 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(auth, "get_redis", AsyncMock(return_value=scoped))
    # 为 sso_flow 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 sso_flow 此阶段的边界操作
    app.include_router(auth.router, prefix="/api/v1")
    # 为 sso_flow 准备 app.dependency_overrides[get_db] 场景数据
    app.dependency_overrides[get_db] = isolated_db
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 数据库为当前测试独占；SSO 配置无 client_secret，只走本地模拟 HTTP。
        await client.ping()
        # 只授予本验收需要的 SSO 组件，登录路径仍执行真实签名与动作守卫。
        await install_component_license(local_flow.sessions, issuer, monkeypatch, components=("integrations.sso",))
        # 将数据库操作限定在 local_flow.sessions.begin() 的生命周期内，由上下文完成退出处理
        async with local_flow.sessions.begin() as db:
            # 为 sso_flow 准备 config 场景数据
            config = SSOConfig(
                enterprise_id=1,
                code=uuid4().hex,
                name="R09 local SSO",
                provider_type="oauth2",
                client_id="r09-client",
                redirect_uri="https://app.r09.invalid/api/v1/auth/sso/callback",
                authorization_endpoint=origin + "/authorize",
                token_endpoint=origin + "/token",
                userinfo_endpoint=origin + "/userinfo",
                enabled=True,
            )
            # 通过 db.add 维护 sso_flow 的阶段集合，使后续成员处理基于最新状态
            db.add(config)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 为 sso_flow 准备 config_id 场景数据
            config_id = config.id
        # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://r09.invalid") as browser:
            # 向调用方逐项交付 SSOFlow(local_flow, browser, config_id, scoped, claims, requests)
            yield SSOFlow(local_flow, browser, config_id, scoped, claims, requests)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 只删除明确登记的当前用例键；失败情况下也关闭连接，不扫描其他键。
        if scoped.keys:
            # 等待 client.delete 完成 sso_flow 此阶段的边界操作
            await client.delete(*scoped.keys)
        # 完成 client.aclose 的资源收尾，避免 sso_flow 结束后继续占用该资源
        await client.aclose()


async def start_login(flow: SSOFlow) -> str:
    """执行登录起始端点并核对真实 Redis 的 state TTL。"""
    # 授权 URL 仅解析，绝不访问模拟之外的浏览器或 IdP。
    response = await flow.client.get(f"/api/v1/auth/sso/{flow.config_id}/login/start")
    # 核对 response.status_code 满足 start_login 的预期契约
    assert response.status_code == 200, response.text
    # 为 start_login 准备 state 场景数据
    state = parse_qs(urlparse(response.json()["data"]["authorization_url"]).query)["state"][0]
    # 为 start_login 准备 ttl 场景数据
    ttl = await flow.redis.client.ttl(flow.redis.prefix + f"employee_sso_state:{state}")
    # 核对 ttl 满足 start_login 的预期契约
    assert 0 < ttl <= 600
    # 将 state 交还调用方，作为 start_login 的处理结果
    return state


async def callback(flow: SSOFlow, state: str) -> httpx.Response:
    """将模拟授权码交回生产回调端点。"""
    # 不自动跟随前端 URL，只检查 303 中的一次性 ticket。
    return await flow.client.get("/api/v1/auth/sso/callback", params={"state": state, "code": "r09-code"})


@pytest.mark.asyncio
async def test_sso_login_persists_identity_and_consumes_state_and_ticket(sso_flow: SSOFlow) -> None:
    """从起始登录到 JWT、绑定记录及重复拒绝形成完整本地链路。"""
    # 真实数据库决定用户身份与权限，不以 IdP 自报角色代替本地用户。
    flow = sso_flow
    # 为 sso_login_persists_identity_and_consumes_state_and_ticket 准备 flow.claims['role'] 场景数据
    flow.claims["role"] = "admin"
    # 为 sso_login_persists_identity_and_consumes_state_and_ticket 准备 state 场景数据
    state = await start_login(flow)
    # 保留 response 的实际执行结果，供 sso_login_persists_identity_and_consumes_state_and_ticket 核对行为
    response = await callback(flow, state)
    # 核对 response.status_code 满足 sso_login_persists_identity_and_consumes_state_and_ticket 的预期契约
    assert response.status_code == 303, response.text
    # 为 sso_login_persists_identity_and_consumes_state_and_ticket 准备 ticket 场景数据
    ticket = parse_qs(urlparse(response.headers["location"]).query)["sso_ticket"][0]
    # 核对 flow.redis.client.ttl、flow.redis.prefix、ticket 满足 sso_login_persists_identity_and_consumes_state_and_ticket 的预…
    assert 0 < await flow.redis.client.ttl(flow.redis.prefix + f"employee_sso_ticket:{ticket}") <= 60
    # 核对 Await.status_code、callback、flow、state 满足 sso_login_persists_identity_and_consumes_state_and_ticket 的预期契约
    assert (await callback(flow, state)).status_code == 400
    # 为 sso_login_persists_identity_and_consumes_state_and_ticket 准备 session 场景数据
    session = await flow.client.post(f"/api/v1/auth/sso/session/{ticket}")
    # 核对 session.status_code 满足 sso_login_persists_identity_and_consumes_state_and_ticket 的预期契约
    assert session.status_code == 200, session.text
    # 为 sso_login_persists_identity_and_consumes_state_and_ticket 准备 data 场景数据
    data = session.json()["data"]
    # 核对 data 满足 sso_login_persists_identity_and_consumes_state_and_ticket 的预期契约
    assert data["user"]["id"] == 103 and data["user"]["role"] == "employee"
    # 为 sso_login_persists_identity_and_consumes_state_and_ticket 准备 decoded 场景数据
    decoded = jwt.decode(data["token"], settings.JWT_SECRET_KEY, algorithms=["HS256"])
    # 核对 decoded 满足 sso_login_persists_identity_and_consumes_state_and_ticket 的预期契约
    assert decoded["role"] == "employee" and decoded["enterprise_id"] == 1
    # 核对 Await.status_code、flow.client.post、ticket 满足 sso_login_persists_identity_and_consumes_state_and_ticket 的预期契约
    assert (await flow.client.post(f"/api/v1/auth/sso/session/{ticket}")).status_code == 400
    # 使用新会话证明绑定和 refresh 状态已经提交，重复回调没有再次向模拟 IdP 换码。
    async with flow.flow.sessions() as db:
        # 为 sso_login_persists_identity_and_consumes_state_and_ticket 准备 binding 场景数据
        binding = await db.scalar(
            select(EmployeeOAuthIdentity).where(EmployeeOAuthIdentity.sso_config_id == flow.config_id)
        )
        # 核对 binding、binding.user_id 满足 sso_login_persists_identity_and_consumes_state_and_ticket 的预期契约
        assert binding is not None and binding.user_id == 103
        # 核对 db.scalar、select(…).select_from(…).where、TokenBlacklist.user_id、… 满足 sso_login_persists_identity_and_consu…
        assert (
            await db.scalar(select(func.count()).select_from(TokenBlacklist).where(TokenBlacklist.user_id == 103)) == 1
        )
    # 核对 flow.requests 满足 sso_login_persists_identity_and_consumes_state_and_ticket 的预期契约
    assert flow.requests == ["/token", "/userinfo"]


@pytest.mark.asyncio
async def test_disabled_sso_provider_is_hidden_and_rejects_inflight_callback(sso_flow: SSOFlow) -> None:
    """停用入口后，已获取 state 的登录也不能继续创建身份或会话。"""
    # 先获取合法 state，再停用配置，覆盖浏览器已打开企业登录页的情况。
    flow = sso_flow
    # 为 disabled_sso_provider_is_hidden_and_rejects_inflight_callback 准备 state 场景数据
    state = await start_login(flow)
    # 将数据库操作限定在 flow.flow.sessions.begin() 的生命周期内，由上下文完成退出处理
    async with flow.flow.sessions.begin() as db:
        # 等待 db.execute 完成 test_disabled_sso_provider_is_hidden_and_rejects_inflight_callback 此阶段的边界操作
        await db.execute(update(SSOConfig).where(SSOConfig.id == flow.config_id).values(enabled=False))
    # 为 disabled_sso_provider_is_hidden_and_rejects_inflight_callback 准备 listed 场景数据
    listed = await flow.client.get("/api/v1/auth/sso/providers")
    # 核对 listed.status_code、listed.json 满足 disabled_sso_provider_is_hidden_and_rejects_inflight_callback 的预期契约
    assert listed.status_code == 200 and listed.json()["data"]["providers"] == []
    # 核对 Await.status_code、flow.client.get、flow.config_id 满足 disabled_sso_provider_is_hidden_and_rejects_inflight_callb…
    assert (await flow.client.get(f"/api/v1/auth/sso/{flow.config_id}/login/start")).status_code == 404
    # 核对 Await.status_code、callback、flow、state 满足 disabled_sso_provider_is_hidden_and_rejects_inflight_callback 的预期契约
    assert (await callback(flow, state)).status_code == 404
    # 核对 flow.requests 满足 disabled_sso_provider_is_hidden_and_rejects_inflight_callback 的预期契约
    assert flow.requests == []
    # 将数据库操作限定在 flow.flow.sessions() 的生命周期内，由上下文完成退出处理
    async with flow.flow.sessions() as db:
        # 核对 db.scalar、select(…).select_from、EmployeeOAuthIdentity、select、fun… 满足 disabled_sso_provider_is_hidden_and_r…
        assert await db.scalar(select(func.count()).select_from(EmployeeOAuthIdentity)) == 0


@pytest.mark.asyncio
async def test_disabled_user_cannot_exchange_issued_sso_ticket(sso_flow: SSOFlow) -> None:
    """回调成功后用户被停用，票据兑换仍重新校验用户状态。"""
    # 不通过测试身份依赖换取会话，完整执行生产 ticket 兑换路径。
    flow = sso_flow
    # 保留 response 的实际执行结果，供 disabled_user_cannot_exchange_issued_sso_ticket 核对行为
    response = await callback(flow, await start_login(flow))
    # 核对 response.status_code 满足 disabled_user_cannot_exchange_issued_sso_ticket 的预期契约
    assert response.status_code == 303, response.text
    # 为 disabled_user_cannot_exchange_issued_sso_ticket 准备 ticket 场景数据
    ticket = parse_qs(urlparse(response.headers["location"]).query)["sso_ticket"][0]
    # 将数据库操作限定在 flow.flow.sessions.begin() 的生命周期内，由上下文完成退出处理
    async with flow.flow.sessions.begin() as db:
        # 等待 db.execute 完成 test_disabled_user_cannot_exchange_issued_sso_ticket 此阶段的边界操作
        await db.execute(update(User).where(User.id == 103).values(is_active=False))
    # 核对 Await.status_code、flow.client.post、ticket 满足 disabled_user_cannot_exchange_issued_sso_ticket 的预期契约
    assert (await flow.client.post(f"/api/v1/auth/sso/session/{ticket}")).status_code == 403
    # 核对 Await.status_code、flow.client.post、ticket 满足 disabled_user_cannot_exchange_issued_sso_ticket 的预期契约
    assert (await flow.client.post(f"/api/v1/auth/sso/session/{ticket}")).status_code == 400
    # 将数据库操作限定在 flow.flow.sessions() 的生命周期内，由上下文完成退出处理
    async with flow.flow.sessions() as db:
        # 核对 db.scalar、select(…).select_from(…).where、TokenBlacklist.user_id、… 满足 disabled_user_cannot_exchange_issued_…
        assert (
            await db.scalar(select(func.count()).select_from(TokenBlacklist).where(TokenBlacklist.user_id == 103)) == 0
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("email, verified", [("employee1@example.com", False), ("owner@example.com", True)])
async def test_unverified_or_privileged_email_cannot_auto_bind(
    sso_flow: SSOFlow,
    email: str,
    verified: bool,
) -> None:
    """未验证邮箱与管理员邮箱不能自动绑定为本地登录身份。"""
    # 对 IdP 声明使用负例，确保跨边界身份匹配未绕过本地授权规则。
    flow = sso_flow
    # 通过 flow.claims.update 维护 test_unverified_or_privileged_email_cannot_auto_bind 的阶段集合，使后续成员处理基于最新状态
    flow.claims.update(email=email, email_verified=verified)
    # 保留 response 的实际执行结果，供 unverified_or_privileged_email_cannot_auto_bind 核对行为
    response = await callback(flow, await start_login(flow))
    # 核对 response.status_code 满足 unverified_or_privileged_email_cannot_auto_bind 的预期契约
    assert response.status_code == 403, response.text
    # 将数据库操作限定在 flow.flow.sessions() 的生命周期内，由上下文完成退出处理
    async with flow.flow.sessions() as db:
        # 核对 db.scalar、select(…).select_from、EmployeeOAuthIdentity、select、fun… 满足 unverified_or_privileged_email_cannot…
        assert await db.scalar(select(func.count()).select_from(EmployeeOAuthIdentity)) == 0
        # 核对 db.scalar、select(…).select_from、TokenBlacklist、select、func.count 满足 unverified_or_privileged_email_cannot_…
        assert await db.scalar(select(func.count()).select_from(TokenBlacklist)) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "initial_policy,current_policy,challenge",
    [
        (True, True, True),
        (False, False, False),
        (False, True, True),
        (True, False, True),
    ],
)
async def test_sso_ticket_uses_trusted_two_factor_policy(
    sso_flow: SSOFlow, initial_policy: bool, current_policy: bool, challenge: bool
) -> None:
    """真实匿名 SSO 全链路使用票据与当前配置，不能通过请求体关闭 2FA。"""
    # 这里只验证绑定状态与挑战分支；不生成真实密钥，也不替换登录会话写入。
    flow = sso_flow
    # 将数据库操作限定在 flow.flow.sessions.begin() 的生命周期内，由上下文完成退出处理
    async with flow.flow.sessions.begin() as db:
        # 等待 db.execute 完成 test_sso_ticket_uses_trusted_two_factor_policy 此阶段的边界操作
        await db.execute(update(User).where(User.id == 103).values(totp_secret="inert-test-binding"))
        # 等待 db.execute 完成 test_sso_ticket_uses_trusted_two_factor_policy 此阶段的边界操作
        await db.execute(
            update(SSOConfig).where(SSOConfig.id == flow.config_id).values(require_two_factor=initial_policy)
        )
    # 保留 response 的实际执行结果，供 sso_ticket_uses_trusted_two_factor_policy 核对行为
    response = await callback(flow, await start_login(flow))
    # 核对 response.status_code 满足 sso_ticket_uses_trusted_two_factor_policy 的预期契约
    assert response.status_code == 303, response.text
    # 为 sso_ticket_uses_trusted_two_factor_policy 准备 ticket 场景数据
    ticket = parse_qs(urlparse(response.headers["location"]).query)["sso_ticket"][0]
    # 策略在 IdP 回调和票据兑换间变化，严格的一侧仍然生效。
    async with flow.flow.sessions.begin() as db:
        # 等待 db.execute 完成 test_sso_ticket_uses_trusted_two_factor_policy 此阶段的边界操作
        await db.execute(
            update(SSOConfig).where(SSOConfig.id == flow.config_id).values(require_two_factor=current_policy)
        )
    # 保留 response 的实际执行结果，供 sso_ticket_uses_trusted_two_factor_policy 核对行为
    response = await flow.client.post(f"/api/v1/auth/sso/session/{ticket}", json={"require_two_factor": False})
    # 核对 response.status_code 满足 sso_ticket_uses_trusted_two_factor_policy 的预期契约
    assert response.status_code == 200, response.text
    # 核对 challenge、response.json(…)[索引].get、response.json 满足 sso_ticket_uses_trusted_two_factor_policy 的预期契约
    assert response.json()["data"].get("two_factor_required", False) is challenge
    # 发出挑战时不得提前创建 refresh 会话，一次性票据在两种分支都不能重放。
    assert (await flow.client.post(f"/api/v1/auth/sso/session/{ticket}")).status_code == 400
    # 将数据库操作限定在 flow.flow.sessions() 的生命周期内，由上下文完成退出处理
    async with flow.flow.sessions() as db:
        # 为 sso_ticket_uses_trusted_two_factor_policy 准备 sessions 场景数据
        sessions = await db.scalar(
            select(func.count()).select_from(TokenBlacklist).where(TokenBlacklist.user_id == 103)
        )
        # 核对 sessions、challenge 满足 sso_ticket_uses_trusted_two_factor_policy 的预期契约
        assert sessions == (0 if challenge else 1)


@pytest.mark.asyncio
@pytest.mark.parametrize("provider_change", [{"enabled": False}, {"enterprise_id": 2}])
async def test_issued_sso_ticket_rechecks_provider_scope(sso_flow: SSOFlow, provider_change: dict) -> None:
    """已签票据不能绕过后续提供方停用，也不能在提供方变更企业后登录。"""
    # 回调成功并不代表票据未来始终有效，兑换必须再次核对配置和账号所属企业。
    flow = sso_flow
    # 保留 response 的实际执行结果，供 issued_sso_ticket_rechecks_provider_scope 核对行为
    response = await callback(flow, await start_login(flow))
    # 核对 response.status_code 满足 issued_sso_ticket_rechecks_provider_scope 的预期契约
    assert response.status_code == 303, response.text
    # 为 issued_sso_ticket_rechecks_provider_scope 准备 ticket 场景数据
    ticket = parse_qs(urlparse(response.headers["location"]).query)["sso_ticket"][0]
    # 将数据库操作限定在 flow.flow.sessions.begin() 的生命周期内，由上下文完成退出处理
    async with flow.flow.sessions.begin() as db:
        # 满足真实外键再迁移提供方，确保拒绝来自兑换的企业边界而非测试造数失败。
        if provider_change.get("enterprise_id"):
            # 通过 db.add 维护 test_issued_sso_ticket_rechecks_provider_scope 的阶段集合，使后续成员处理基于最新状态
            db.add(Enterprise(id=2, code="sso-other-tenant", name="Other SSO tenant", is_active=True))
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
        # 等待 db.execute 完成 test_issued_sso_ticket_rechecks_provider_scope 此阶段的边界操作
        await db.execute(update(SSOConfig).where(SSOConfig.id == flow.config_id).values(**provider_change))
    # 保留 response 的实际执行结果，供 issued_sso_ticket_rechecks_provider_scope 核对行为
    response = await flow.client.post(f"/api/v1/auth/sso/session/{ticket}")
    # 核对 response.status_code 满足 issued_sso_ticket_rechecks_provider_scope 的预期契约
    assert response.status_code == 404, response.text
    # 拒绝没有会话写入，也不会使已消费票据重新可用。
    assert (await flow.client.post(f"/api/v1/auth/sso/session/{ticket}")).status_code == 400
    # 将数据库操作限定在 flow.flow.sessions() 的生命周期内，由上下文完成退出处理
    async with flow.flow.sessions() as db:
        # 核对 db.scalar、select(…).select_from(…).where、TokenBlacklist.user_id、… 满足 issued_sso_ticket_rechecks_provider_s…
        assert (
            await db.scalar(select(func.count()).select_from(TokenBlacklist).where(TokenBlacklist.user_id == 103)) == 0
        )
