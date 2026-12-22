"""真实认证路由、JWT 和内存数据库验证后台各入口的来源策略及令牌状态。"""

# 模块说明：实现 test_management_ip_access 的职责、边界和可观察行为。

# 装配 AsyncIterator 依赖，使 test_management_ip_access 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 asynccontextmanager 依赖，使 test_management_ip_access 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 装配 dataclass 依赖，使 test_management_ip_access 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 datetime 依赖，使 test_management_ip_access 使用标准接口完成其职责
from datetime import datetime

# 装配 json 依赖，使 test_management_ip_access 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_management_ip_access 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_management_ip_access 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_management_ip_access 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 parse_qs, urlsplit 依赖，使 test_management_ip_access 使用标准接口完成其职责
from urllib.parse import parse_qs, urlsplit

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Depends, FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient, Response

# 装配 pytest 依赖，使 test_management_ip_access 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Table, delete, event, func, insert, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# 装配 HTTPException 依赖，使 test_management_ip_access 使用标准接口完成其职责
from starlette.exceptions import HTTPException

# 装配 generate_password_hash 依赖，使 test_management_ip_access 使用标准接口完成其职责
from werkzeug.security import generate_password_hash

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import deps

# 复用真实实现 app.core.cache，避免在本模块复制其规则
from app.core.cache import ip_whitelist_cache

# 复用真实实现 app.core.enterprise_context，避免在本模块复制其规则
from app.core.enterprise_context import set_enterprise_context

# 复用真实实现 app.core.exceptions，避免在本模块复制其规则
from app.core.exceptions import http_exception_handler

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import LanguageMiddleware

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# 复用真实实现 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import SSOConfig

# 复用真实实现 app.domains.platform，避免在本模块复制其规则
from app.domains.platform import permission_catalog

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import auth

# 复用真实实现 app.domains.platform.models.employee_oauth_identity，避免在本模块复制其规则
from app.domains.platform.models.employee_oauth_identity import EmployeeOAuthIdentity

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.platform.models.ip_whitelist，避免在本模块复制其规则
from app.domains.platform.models.ip_whitelist import IpWhitelist

# 复用真实实现 app.domains.platform.models.token_blacklist，避免在本模块复制其规则
from app.domains.platform.models.token_blacklist import TokenBlacklist

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.services.auth_service，避免在本模块复制其规则
from app.domains.platform.services.auth_service import AuthService

# 复用真实实现 app.i18n，避免在本模块复制其规则
from app.i18n import get_message

# 复用真实实现 app.utils.jwt_utils，避免在本模块复制其规则
from app.utils.jwt_utils import verify_token


# 准备 ALLOWED，作为当前流程的中间状态或输出数据。
ALLOWED = ["192.0.2.0/24"]
# 准备 DENIED，作为当前流程的中间状态或输出数据。
DENIED = ["198.51.100.0/24"]
# 准备 SOURCE，作为当前流程的中间状态或输出数据。
SOURCE = "192.0.2.1"
# 准备 PASSWORD，作为当前流程的中间状态或输出数据。
PASSWORD = "ValidPass1"


# 业务意图：共享真实数据库与应用，仅隔离 Redis 传输、IdP 网络和无关功能权限。
@dataclass
class AuthEnvironment:
    """共享真实数据库与应用，仅隔离 Redis 传输、IdP 网络和无关功能权限。"""

    # 准备 db，作为当前流程的中间状态或输出数据。
    db: AsyncSession
    # 准备 app，作为当前流程的中间状态或输出数据。
    app: FastAPI
    # 准备 values，作为当前流程的中间状态或输出数据。
    values: dict[str, str]

    # 业务意图：通过 ASGI 传输传入真实连接来源，None 表示连接来源缺失。
    async def request(self, method: str, path: str, source: str | None = SOURCE, **kwargs: Any) -> Response:
        """通过 ASGI 传输传入真实连接来源，None 表示连接来源缺失。"""
        # 调用 ASGITransport 获取 transport，供后续业务分支继续处理。
        transport = ASGITransport(app=self.app, client=(source, 1234) if source is not None else None)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return await client.request(method, path, **kwargs)

    # 业务意图：提供一次性 OAuth state，执行实际回调和票据写入。
    async def callback(self, source: str | None = SOURCE) -> Response:
        """提供一次性 OAuth state，执行实际回调和票据写入。"""
        # 准备 state，作为当前流程的中间状态或输出数据。
        state = "s" * 32
        # 调用 dumps 获取 self.values[f'employee_sso_state:{state}']，供后续业务分支继续处理。
        self.values[f"employee_sso_state:{state}"] = json.dumps(
            {"provider_id": 1, "verifier": "verifier", "nonce": "nonce"}
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self.request("GET", "/auth/sso/callback", source, params={"code": "code", "state": state})

    # 业务意图：预置一个已登录会话，供已有 Token 的管理请求和刷新回归使用。
    async def session(self) -> dict[str, Any]:
        """预置一个已登录会话，供已有 Token 的管理请求和刷新回归使用。"""
        # 调用 get 获取 user，供后续业务分支继续处理。
        user = await self.db.get(User, 1)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert user is not None
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await AuthService.create_login_session(self.db, user)

    # 业务意图：直接写入规则，允许构造后台校验已经禁止写入的坏配置。
    async def rule(self, ips: list[str], enterprise_id: int | None = None, **kwargs: Any) -> None:
        """直接写入规则，允许构造后台校验已经禁止写入的坏配置。"""
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await self.db.execute(
            insert(IpWhitelist).values(
                name="Rule",
                whitelist_type="admin_login",
                enterprise_id=enterprise_id,
                allowed_ips=ips,
                **kwargs,
            )
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await self.db.commit()

    # 业务意图：读取实际令牌记录数，确认被拒绝的入口没有签发副作用。
    async def token_count(self) -> int:
        """读取实际令牌记录数，确认被拒绝的入口没有签发副作用。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return int(await self.db.scalar(select(func.count()).select_from(TokenBlacklist)) or 0)


# 业务意图：为每个场景创建独立 SQLite 数据库，真实执行用户、规则和令牌读写。
@pytest.fixture
async def env(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AuthEnvironment]:
    """为每个场景创建独立 SQLite 数据库，真实执行用户、规则和令牌读写。"""
    # 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
    load_domain_models()
    # 调用 create_async_engine 获取 engine，供后续业务分支继续处理。
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    # 业务意图：支持企业表中已有的 CHAR_LENGTH 约束，保留原模型结构。
    @event.listens_for(engine.sync_engine, "connect")
    def register_length(connection: Any, _record: Any) -> None:
        """支持企业表中已有的 CHAR_LENGTH 约束，保留原模型结构。"""
        # 调用 create_function 完成当前阶段的外部交互或状态处理。
        connection.create_function("CHAR_LENGTH", 1, len)

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with engine.begin() as connection:
            # 遍历 (Enterprise, User, IpWhitelist, TokenBlacklist, SSOConfig, EmployeeOAut…，逐项执行当前集合的处理逻辑。
            for model in (Enterprise, User, IpWhitelist, TokenBlacklist, SSOConfig, EmployeeOAuthIdentity):
                # 准备 table，作为当前流程的中间状态或输出数据。
                table = model.__table__
                # 保证内部不变量成立，避免无效状态继续传播。
                assert isinstance(table, Table)
                # 调用 run_sync 完成当前阶段的外部交互或状态处理。
                await connection.run_sync(table.create)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with async_sessionmaker(engine, expire_on_commit=False)() as db:
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            await db.execute(
                insert(Enterprise),
                [{"id": 7, "name": "Seven", "code": "seven"}, {"id": 8, "name": "Eight", "code": "eight"}],
            )
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            await db.execute(
                insert(User).values(
                    id=1,
                    username="member",
                    email="member@example.test",
                    role="employee",
                    enterprise_id=7,
                    password_hash=generate_password_hash(PASSWORD, method="pbkdf2:sha256:1000"),
                    is_active=True,
                )
            )
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            await db.execute(
                insert(SSOConfig).values(
                    id=1,
                    enterprise_id=7,
                    code="sso",
                    name="SSO",
                    client_id="client",
                    redirect_uri="http://test/auth/sso/callback",
                    enabled=True,
                )
            )
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            await db.execute(insert(EmployeeOAuthIdentity).values(id=1, user_id=1, sso_config_id=1, subject="subject"))
            # 调用 commit 完成当前阶段的外部交互或状态处理。
            await db.commit()
            # 准备 values，作为当前流程的中间状态或输出数据。
            values: dict[str, str] = {}

            # 业务意图：保存真实序列化值，确认名单与票据继续使用约定 TTL。
            async def set(key: str, value: str, *, ex: int) -> None:
                """保存真实序列化值，确认名单与票据继续使用约定 TTL。"""
                # 保证内部不变量成立，避免无效状态继续传播。
                assert ex in (60, 600)
                # 准备 values[key]，作为当前流程的中间状态或输出数据。
                values[key] = value

            # 调用 SimpleNamespace 获取 redis，供后续业务分支继续处理。
            redis = SimpleNamespace(
                get=AsyncMock(side_effect=values.get),
                getdel=AsyncMock(side_effect=lambda key: values.pop(key, None)),
                set=AsyncMock(side_effect=set),
            )
            # 调用 setattr 完成当前阶段的外部交互或状态处理。
            monkeypatch.setattr(auth, "get_redis", AsyncMock(return_value=redis))
            # 调用 setattr 完成当前阶段的外部交互或状态处理。
            monkeypatch.setattr(ip_whitelist_cache, "get_redis", AsyncMock(return_value=redis))
            # 调用 setattr 完成当前阶段的外部交互或状态处理。
            monkeypatch.setattr(auth, "rate_limit_check", AsyncMock(return_value=True))
            # 调用 setattr 完成当前阶段的外部交互或状态处理。
            monkeypatch.setattr(permission_catalog, "can_access_function", lambda *_args: True)
            # 调用 SimpleNamespace 获取 oauth，供后续业务分支继续处理。
            oauth = SimpleNamespace(
                timeout_seconds=1,
                resolve_metadata=AsyncMock(return_value={}),
                exchange_code=AsyncMock(return_value={}),
                identity_from_tokens=AsyncMock(
                    # 首次邮箱绑定场景提供真实客户端契约要求的同邮箱验证声明。
                    return_value=SimpleNamespace(
                        subject="subject",
                        email="member@example.test",
                        claims={"email": "member@example.test", "email_verified": True},
                    )
                ),
            )
            # 调用 setattr 完成当前阶段的外部交互或状态处理。
            monkeypatch.setattr(auth, "_sso_client", AsyncMock(return_value=oauth))

            # 业务意图：IdP 协议已由独立测试覆盖，此处不发起网络请求。
            @asynccontextmanager
            async def offline_http(_timeout: int) -> AsyncIterator[None]:
                """IdP 协议已由独立测试覆盖，此处不发起网络请求。"""
                # 执行当前表达式，保持其副作用和初始化时序。
                yield None

            # 调用 setattr 完成当前阶段的外部交互或状态处理。
            monkeypatch.setattr(auth, "oauth_http_client", offline_http)
            # 调用 FastAPI 获取 app，供后续业务分支继续处理。
            app = FastAPI()
            # 调用 include_router 完成当前阶段的外部交互或状态处理。
            app.include_router(auth.router)
            # 调用 add_middleware 完成当前阶段的外部交互或状态处理。
            app.add_middleware(LanguageMiddleware)
            # 调用 add_exception_handler 完成当前阶段的外部交互或状态处理。
            app.add_exception_handler(HTTPException, http_exception_handler)
            # 准备 app.dependency_overrides[auth.get_db]，作为当前流程的中间状态或输出数据。
            app.dependency_overrides[auth.get_db] = lambda: db

            # 业务意图：经过真实 get_current_user，保留 JWT、用户状态和白名单检查。
            @app.get("/protected")
            async def protected(user: User = Depends(deps.get_current_user)) -> dict[str, int]:
                """经过真实 get_current_user，保留 JWT、用户状态和白名单检查。"""
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return {"user_id": user.id}

            # 执行当前表达式，保持其副作用和初始化时序。
            yield AuthEnvironment(db, app, values)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 set_enterprise_context 完成当前阶段的外部交互或状态处理。
        set_enterprise_context(None, False)
        # 调用 dispose 完成当前阶段的外部交互或状态处理。
        await engine.dispose()


# 业务意图：相同身份/来源跨五个入口结果一致，实际验证企业优先、系统回退和类型隔离。
@pytest.mark.parametrize(
    ("role", "enterprise_id", "system_ips", "enterprise_ips", "enterprise_state", "source", "passed"),
    [
        ("admin", None, None, None, "active", SOURCE, True),
        ("admin", None, ALLOWED, None, "active", SOURCE, True),
        ("admin", None, DENIED, None, "active", SOURCE, False),
        ("admin", None, [], None, "active", SOURCE, False),
        ("admin", None, [*ALLOWED, "bad"], None, "active", SOURCE, False),
        ("admin", 7, DENIED, ALLOWED, "active", SOURCE, False),
        ("admin", 7, ALLOWED, [], "active", SOURCE, True),
        ("admin", 7, None, DENIED, "active", SOURCE, True),
        ("employee", None, DENIED, None, "active", SOURCE, False),
        ("employee", 7, None, None, "active", SOURCE, True),
        ("employee", 7, DENIED, ALLOWED, "active", SOURCE, True),
        ("enterprise_owner", 7, ALLOWED, DENIED, "active", SOURCE, False),
        ("department_admin", 7, DENIED, ALLOWED, "active", SOURCE, True),
        ("project_manager", 7, DENIED, ALLOWED, "active", SOURCE, True),
        ("finance_admin", 7, ALLOWED, DENIED, "active", SOURCE, False),
        ("operations_admin", 7, ALLOWED, DENIED, "active", SOURCE, False),
        ("employee", 7, DENIED, None, "active", SOURCE, False),
        ("employee", 7, ALLOWED, [], "active", SOURCE, False),
        ("employee", 7, ALLOWED, [*ALLOWED, "bad"], "active", SOURCE, False),
        ("employee", 7, DENIED, ALLOWED, "disabled", SOURCE, False),
        ("employee", 7, DENIED, ALLOWED, "deleted", SOURCE, False),
        ("employee", 7, ALLOWED, DENIED, "disabled", SOURCE, True),
        ("employee", 7, None, DENIED, "disabled", SOURCE, True),
        ("admin", None, ["0.0.0.0/0", "::/0"], None, "active", None, False),
        ("employee", 7, None, ["0.0.0.0/0", "::/0"], "active", None, False),
        ("employee", 7, None, ["0.0.0.0/0", "::/0"], "active", "invalid", False),
        ("admin", None, None, None, "active", None, True),
        ("employee", 7, None, None, "active", None, True),
        ("employee", 7, None, ["2001:db8::/32"], "active", "2001:db8::1", True),
        ("employee", 7, None, ["2001:db8::/32"], "active", SOURCE, False),
    ],
)
async def test_every_management_entry_preserves_policy(
    env: AuthEnvironment,
    role: str,
    enterprise_id: int | None,
    system_ips: list[str] | None,
    enterprise_ips: list[str] | None,
    enterprise_state: str,
    source: str | None,
    passed: bool,
) -> None:
    """验证各入口来源策略；企业 SSO 还必须满足既有绑定的企业归属。"""
    # 调用 execute 完成当前阶段的外部交互或状态处理。
    await env.db.execute(update(User).where(User.id == 1).values(role=role, enterprise_id=enterprise_id))
    # 根据 system_ips is not None 选择对应业务分支。
    if system_ips is not None:
        # 调用 rule 完成当前阶段的外部交互或状态处理。
        await env.rule(system_ips)
    # 根据 enterprise_ips is not None 选择对应业务分支。
    if enterprise_ips is not None:
        # 调用 rule 完成当前阶段的外部交互或状态处理。
        await env.rule(
            enterprise_ips,
            7,
            is_active=enterprise_state != "disabled",
            deleted_at=datetime(2026, 9, 11) if enterprise_state == "deleted" else None,
        )
    # 调用 rule 完成当前阶段的外部交互或状态处理。
    await env.rule(DENIED, 8)
    # 调用 execute 完成当前阶段的外部交互或状态处理。
    await env.db.execute(
        insert(IpWhitelist).values(name="Proxy", whitelist_type="proxy_api", enterprise_id=7, allowed_ips=[])
    )
    # 调用 session 获取 tokens，供后续业务分支继续处理。
    tokens = await env.session()
    # 调用 token_count 获取 before，供后续业务分支继续处理。
    before = await env.token_count()
    # 调用 request 获取 managed，供后续业务分支继续处理。
    managed = await env.request("GET", "/protected", source, headers={"Authorization": f"Bearer {tokens['token']}"})
    # 调用 request 获取 login，供后续业务分支继续处理。
    login = await env.request("POST", "/auth/login", source, json={"username": "member", "password": PASSWORD})
    # 调用 request 获取 refreshed，供后续业务分支继续处理。
    refreshed = await env.request("POST", "/auth/refresh", source, json={"refresh_token": tokens["refresh_token"]})
    # 调用 callback 获取 callback，供后续业务分支继续处理。
    callback = await env.callback(source)
    # 调用 dumps 获取 env.values['employee_sso_ticket:verified-ticket']，供后续业务分支继续处理。
    env.values["employee_sso_ticket:verified-ticket"] = json.dumps(
        {"user_id": 1, "provider_id": 1, "auth_version": 0, "require_two_factor": True}
    )
    # 调用 request 获取 exchanged，供后续业务分支继续处理。
    exchanged = await env.request("POST", "/auth/sso/session/verified-ticket", source)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [response.status_code for response in (managed, login, refreshed)] == (
        [200] * 3 if passed else [403] * 3
    )
    expected_exchange = 200 if enterprise_id == 7 else 404
    assert exchanged.status_code == (expected_exchange if passed else 403)
    if passed and enterprise_id != 7:
        assert exchanged.json()["data"]["error_code"] == "SSO_PROVIDER_NOT_FOUND"
    # 将用户移出企业后，旧 subject 绑定不能跨租户登录，即使来源策略允许。
    assert callback.status_code == (303 if passed and enterprise_id == 7 else 403)
    # 依据 enterprise_id 区分处理路径，保证 test_every_management_entry_preserves_policy 只执行适用分支
    if enterprise_id != 7:
        # 核对 callback.json 满足 every_management_entry_preserves_policy 的预期契约
        assert callback.json()["data"]["error_code"] == "SSO_IDENTITY_NOT_BOUND"
    # 根据 not passed 选择对应业务分支。
    if not passed:
        # 遍历 (managed, login, refreshed, callback, exchanged)，逐项执行当前集合的处理逻辑。
        for response in (managed, login, refreshed, exchanged):
            # 保证内部不变量成立，避免无效状态继续传播。
            assert response.json()["data"]["error_code"] == "AUTH_IP_RESTRICTED"
        # 同企业 SSO 仍必须执行相同的 IP 拒绝规则。
        if enterprise_id == 7:
            # 核对 callback.json 满足 every_management_entry_preserves_policy 的预期契约
            assert callback.json()["data"]["error_code"] == "AUTH_IP_RESTRICTED"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert await env.token_count() == before
        # 保证内部不变量成立，避免无效状态继续传播。
        assert not any(key.startswith("employee_sso_ticket:") for key in env.values)


# 业务意图：回调只保存身份票据并提交身份绑定，兑换一次才写刷新令牌与登录成功状态。
@pytest.mark.parametrize("bound", [True, False])
@pytest.mark.parametrize("auth_version", [0, 7])
async def test_sso_issues_tokens_only_at_successful_exchange(
    env: AuthEnvironment, bound: bool, auth_version: int
) -> None:
    """回调只保存身份票据并提交身份绑定，兑换一次才写刷新令牌与登录成功状态。"""
    # 调用 execute 完成当前阶段的外部交互或状态处理。
    await env.db.execute(update(User).where(User.id == 1).values(failed_login_attempts=2, auth_version=auth_version))
    # 根据 not bound 选择对应业务分支。
    if not bound:
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await env.db.execute(delete(EmployeeOAuthIdentity))
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await env.db.commit()
    # 调用 rule 完成当前阶段的外部交互或状态处理。
    await env.rule(ALLOWED, 7)
    # 调用 callback 获取 callback，供后续业务分支继续处理。
    callback = await env.callback()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert callback.status_code == 303
    # 准备 ticket，作为当前流程的中间状态或输出数据。
    ticket = parse_qs(urlsplit(callback.headers["location"]).query)["sso_ticket"][0]
    # 保证内部不变量成立，避免无效状态继续传播。
    # 票据仅包含可信身份及服务端策略，不提前签发令牌，也不接受客户端选择 2FA。
    assert json.loads(env.values[f"employee_sso_ticket:{ticket}"]) == {
        "user_id": 1,
        "auth_version": auth_version,
        "provider_id": 1,
        "require_two_factor": True,
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await env.token_count() == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await env.db.scalar(select(User.failed_login_attempts).where(User.id == 1)) == 2
    # 调用 expunge_all 完成当前阶段的外部交互或状态处理。
    env.db.expunge_all()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await env.db.scalar(select(func.count()).select_from(EmployeeOAuthIdentity)) == 1
    # 调用 request 获取 response，供后续业务分支继续处理。
    response = await env.request("POST", f"/auth/sso/session/{ticket}")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = response.json()["data"]
    # 遍历 (verify_token(data['token']), verify_token(data['refresh_token'], expec…，逐项执行当前集合的处理逻辑。
    for payload in (verify_token(data["token"]), verify_token(data["refresh_token"], expected_type="refresh")):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert payload is not None
        # 保证内部不变量成立，避免无效状态继续传播。
        assert payload["user_id"] == 1
        # 保证内部不变量成立，避免无效状态继续传播。
        assert payload["auth_version"] == auth_version
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["user"]["role"] == "employee"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await env.token_count() == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await env.db.scalar(select(User.failed_login_attempts).where(User.id == 1)) == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await env.request("POST", f"/auth/sso/session/{ticket}")).status_code == 400
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await env.token_count() == 1


# 业务意图：票据不能绕过回调后的来源、规则或身份状态变化，拒绝时不签发平台令牌。
@pytest.mark.parametrize(
    "changed", ["source", "rule", "disabled_user", "deleted_user", "disabled_enterprise", "role", "auth_version"]
)
async def test_sso_exchange_rechecks_current_access(env: AuthEnvironment, changed: str) -> None:
    """票据不能绕过回调后的来源、规则或身份状态变化，拒绝时不签发平台令牌。"""
    # 调用 rule 完成当前阶段的外部交互或状态处理。
    await env.rule(ALLOWED, 7)
    # 调用 rule 完成当前阶段的外部交互或状态处理。
    await env.rule(DENIED)
    # 调用 callback 获取 callback，供后续业务分支继续处理。
    callback = await env.callback()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert callback.status_code == 303
    # 准备 ticket，作为当前流程的中间状态或输出数据。
    ticket = parse_qs(urlsplit(callback.headers["location"]).query)["sso_ticket"][0]
    # 根据 changed == 'rule' 选择对应业务分支。
    if changed == "rule":
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await env.db.execute(update(IpWhitelist).where(IpWhitelist.enterprise_id == 7).values(allowed_ips=DENIED))
    # 根据 changed == 'disabled_user' 选择对应业务分支。
    elif changed == "disabled_user":
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await env.db.execute(update(User).where(User.id == 1).values(is_active=False))
    # 根据 changed == 'deleted_user' 选择对应业务分支。
    elif changed == "deleted_user":
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await env.db.execute(update(User).where(User.id == 1).values(deleted_at=datetime(2026, 9, 11)))
    # 根据 changed == 'disabled_enterprise' 选择对应业务分支。
    elif changed == "disabled_enterprise":
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await env.db.execute(update(Enterprise).where(Enterprise.id == 7).values(is_active=False))
    # 根据 changed == 'role' 选择对应业务分支。
    elif changed == "role":
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await env.db.execute(update(User).where(User.id == 1).values(role="admin"))
    # 根据 changed == 'auth_version' 选择对应业务分支。
    elif changed == "auth_version":
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await env.db.execute(update(User).where(User.id == 1).values(auth_version=User.auth_version + 1))
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await env.db.commit()
    # 调用 expunge_all 完成当前阶段的外部交互或状态处理。
    env.db.expunge_all()
    # 准备 source，作为当前流程的中间状态或输出数据。
    source = "198.51.100.1" if changed == "source" else SOURCE
    # 调用 request 获取 response，供后续业务分支继续处理。
    response = await env.request("POST", f"/auth/sso/session/{ticket}", source)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == (400 if changed == "auth_version" else 403)
    # 根据 changed == 'auth_version' 选择对应业务分支。
    if changed == "auth_version":
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.json()["data"]["error_code"] == "SSO_TICKET_INVALID"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await env.token_count() == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await env.request("POST", f"/auth/sso/session/{ticket}")).status_code == 400


# 业务意图：来源不允许时旧刷新令牌保持未使用；回到允许来源可正常轮换一次。
async def test_rejected_refresh_does_not_consume_token(env: AuthEnvironment) -> None:
    """来源不允许时旧刷新令牌保持未使用；回到允许来源可正常轮换一次。"""
    # 调用 rule 完成当前阶段的外部交互或状态处理。
    await env.rule(ALLOWED, 7)
    # 调用 session 获取 tokens，供后续业务分支继续处理。
    tokens = await env.session()
    # 调用 verify_token 获取 payload，供后续业务分支继续处理。
    payload = verify_token(tokens["refresh_token"], expected_type="refresh")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload is not None
    # 调用 scalar 获取 original，供后续业务分支继续处理。
    original = await env.db.scalar(select(TokenBlacklist).where(TokenBlacklist.jti == payload["jti"]))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert original is not None and original.used_at is None
    # 调用 request 获取 response，供后续业务分支继续处理。
    response = await env.request(
        "POST", "/auth/refresh", "198.51.100.1", json={"refresh_token": tokens["refresh_token"]}
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 403
    # 调用 refresh 完成当前阶段的外部交互或状态处理。
    await env.db.refresh(original)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert original.used_at is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await env.token_count() == 1
    # 调用 request 获取 response，供后续业务分支继续处理。
    response = await env.request("POST", "/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 调用 refresh 完成当前阶段的外部交互或状态处理。
    await env.db.refresh(original)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert original.used_at is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await env.token_count() == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await env.request("POST", "/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    ).status_code == 401


# 业务意图：异常票据与旧令牌快照格式一律拒绝，不尝试兼容或隐式转换身份。
@pytest.mark.parametrize(
    "raw", [
        "bad-json", "[]", "null", '{"token":"old"}', '{"user_id":true}', '{"user_id":"1"}', '{"user_id":0}',
        '{"user_id":1}', '{"user_id":1,"auth_version":0,"require_two_factor":true}',
        '{"user_id":1,"provider_id":1,"require_two_factor":true}',
        '{"user_id":1,"provider_id":1,"auth_version":0}',
        '{"user_id":1,"provider_id":1,"auth_version":false,"require_two_factor":true}',
        '{"user_id":1,"provider_id":true,"auth_version":0,"require_two_factor":true}',
        '{"user_id":1,"provider_id":1,"auth_version":0,"require_two_factor":"false"}',
    ]
)
async def test_malformed_sso_ticket_cannot_issue_tokens(env: AuthEnvironment, raw: str) -> None:
    """异常票据与旧令牌快照格式一律拒绝，不尝试兼容或隐式转换身份。"""
    # 准备 env.values['employee_sso_ticket:invalid']，作为当前流程的中间状态或输出数据。
    env.values["employee_sso_ticket:invalid"] = raw
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await env.request("POST", "/auth/sso/session/invalid")).status_code == 400
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await env.token_count() == 0


# 业务意图：普通错误响应与认证依赖异常经过实际中间件，返回一致的错误码和语言。
@pytest.mark.parametrize("lang", ["zh-CN", "en"])
async def test_ip_restriction_response_is_consistent_and_translated(env: AuthEnvironment, lang: str) -> None:
    """普通错误响应与认证依赖异常经过实际中间件，返回一致的错误码和语言。"""
    # 调用 rule 完成当前阶段的外部交互或状态处理。
    await env.rule(DENIED, 7)
    # 调用 session 获取 tokens，供后续业务分支继续处理。
    tokens = await env.session()
    # 调用 dumps 获取 env.values['employee_sso_ticket:verified-ticket']，供后续业务分支继续处理。
    env.values["employee_sso_ticket:verified-ticket"] = json.dumps(
        {"user_id": 1, "provider_id": 1, "auth_version": 0, "require_two_factor": True}
    )
    # 准备 headers，作为当前流程的中间状态或输出数据。
    headers = {"Accept-Language": lang, "Authorization": f"Bearer {tokens['token']}"}
    # 准备 responses，作为当前流程的中间状态或输出数据。
    responses = [
        await env.request("GET", "/protected", headers=headers),
        await env.request("POST", "/auth/login", headers=headers, json={"username": "member", "password": PASSWORD}),
        await env.request("POST", "/auth/refresh", headers=headers, json={"refresh_token": tokens["refresh_token"]}),
        await env.request("POST", "/auth/sso/session/verified-ticket", headers=headers),
    ]
    # 遍历 responses，逐项执行当前集合的处理逻辑。
    for response in responses:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.status_code == 403
        # 调用 json 获取 body，供后续业务分支继续处理。
        body = response.json()
        # 保证内部不变量成立，避免无效状态继续传播。
        assert body["data"]["error_code"] == "AUTH_IP_RESTRICTED"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert body["message"] == get_message("AUTH_IP_RESTRICTED", lang=lang)
