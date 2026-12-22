"""Exercise 2FA through HTTP, real authentication and isolated MySQL transactions."""

# 模块说明：实现 test_two_factor_mysql 的职责、边界和可观察行为。

# Resolve historical scripts from the repository archive, independently of the working directory.
import asyncio

# 装配 base64 依赖，使 test_two_factor_mysql 使用标准接口完成其职责
import base64

# 装配 AsyncIterator, Iterator 依赖，使 test_two_factor_mysql 使用标准接口完成其职责
from collections.abc import AsyncIterator, Iterator

# 装配 timedelta 依赖，使 test_two_factor_mysql 使用标准接口完成其职责
from datetime import timedelta

# 装配 json 依赖，使 test_two_factor_mysql 使用标准接口完成其职责
import json

# 装配 AsyncMock 依赖，使 test_two_factor_mysql 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 cryptography 的正式接口处理加密材料与真实性校验
from cryptography.hazmat.primitives import hashes

# 依赖 cryptography 的正式接口处理加密材料与真实性校验
from cryptography.hazmat.primitives.twofactor.totp import TOTP

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_two_factor_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import database as database_module

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用真实实现 app.core.enterprise_context，避免在本模块复制其规则
from app.core.enterprise_context import set_enterprise_context

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import LanguageMiddleware

# 复用真实实现 app.domains.credentials.fakes，避免在本模块复制其规则
from app.domains.credentials.fakes import FakeKeyProvider

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import auth, two_factor, users

# 复用真实实现 app.domains.platform.models.audit_log，避免在本模块复制其规则
from app.domains.platform.models.audit_log import AuditLog

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import two_factor_service as service

# 复用真实实现 app.domains.platform.services.audit_service，避免在本模块复制其规则
from app.domains.platform.services.audit_service import run_audit_outbox_pass

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema


# 复用真实实现 tools.validate_mysql_release，避免在本模块复制其规则


# 准备 PASSWORD，作为当前流程的中间状态或输出数据。
PASSWORD = "Test-password-123"
# 准备 TOTP_TIMESTAMP，作为当前流程的中间状态或输出数据。
TOTP_TIMESTAMP = 1_800_000_000


# 业务意图：Install only into a verified-absent random schema; never touch the business database.
@pytest.fixture(scope="module")
def two_factor_schema() -> Iterator[str]:
    """Install only into a verified-absent random schema; never touch the business database."""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with temporary_acceptance_schema() as schema:
        # 执行当前表达式，保持其副作用和初始化时序。
        yield schema


# 业务意图：Use real sessions, token guards and audit writes; replace only external IP/rate services.
@pytest.fixture
async def api(two_factor_schema: str, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[tuple]:
    """Use real sessions, token guards and audit writes; replace only external IP/rate services."""
    # 调用 _account_engine 获取 engine，供后续业务分支继续处理。
    engine = _account_engine(two_factor_schema)
    # 调用 async_sessionmaker 获取 sessions，供后续业务分支继续处理。
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(database_module, "async_session", sessions)
    # 调用 FakeKeyProvider 获取 provider，供后续业务分支继续处理。
    provider = FakeKeyProvider({"test": bytes(range(32))}, active_key_id="test")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(service, "_credential_key_provider", lambda: provider)
    # Freeze only TOTP's clock so tests can advance codes without expiring JWTs.
    original_matching = service.matching_step
    # 准备 now，作为当前流程的中间状态或输出数据。
    now = [TOTP_TIMESTAMP]
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        service, "matching_step", lambda secret, code, last: original_matching(secret, code, last, timestamp=now[0])
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(auth.AuthService, "get_management_ip_access_error", AsyncMock(return_value=None))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(auth, "rate_limit_check", AsyncMock(return_value=True))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(two_factor, "rate_limit_check", AsyncMock(return_value=True))
    # 调用 set_enterprise_context 完成当前阶段的外部交互或状态处理。
    set_enterprise_context(None, True)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions() as db:
        # 遍历 (await db.scalars(select(User))).all()，逐项执行当前集合的处理逻辑。
        for account in (await db.scalars(select(User))).all():
            # 准备 account.is_active，作为当前流程的中间状态或输出数据。
            account.is_active = True
            # 调用 set_password 完成当前阶段的外部交互或状态处理。
            account.set_password(PASSWORD)
            # 准备 account.failed_login_attempts，作为当前流程的中间状态或输出数据。
            account.failed_login_attempts = 0
            # 准备 account.locked_until，作为当前流程的中间状态或输出数据。
            account.locked_until = None
            # 调用 clear_binding 完成当前阶段的外部交互或状态处理。
            service.clear_binding(account)
        # 遍历 (await db.scalars(select(Enterprise))).all()，逐项执行当前集合的处理逻辑。
        for enterprise in (await db.scalars(select(Enterprise))).all():
            # 准备 enterprise.is_active，作为当前流程的中间状态或输出数据。
            enterprise.is_active = True
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()

    # 业务意图：Provide an independent session and request scope, including after failed requests.
    async def database() -> AsyncIterator[AsyncSession]:
        """Provide an independent session and request scope, including after failed requests."""
        # 调用 set_enterprise_context 完成当前阶段的外部交互或状态处理。
        set_enterprise_context(None, False)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions() as db:
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 执行当前表达式，保持其副作用和初始化时序。
                yield db
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            finally:
                # 调用 set_enterprise_context 完成当前阶段的外部交互或状态处理。
                set_enterprise_context(None, False)

    # 调用 FastAPI 获取 application，供后续业务分支继续处理。
    application = FastAPI()
    # 调用 add_middleware 完成当前阶段的外部交互或状态处理。
    application.add_middleware(LanguageMiddleware)
    # 调用 include_router 完成当前阶段的外部交互或状态处理。
    application.include_router(auth.router, prefix="/api/v1")
    # 调用 include_router 完成当前阶段的外部交互或状态处理。
    application.include_router(users.router)
    # 准备 application.dependency_overrides[get_db]，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[get_db] = database
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
            # 执行当前表达式，保持其副作用和初始化时序。
            yield client, sessions, now
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 set_enterprise_context 完成当前阶段的外部交互或状态处理。
        set_enterprise_context(None, False)
        # 调用 dispose 完成当前阶段的外部交互或状态处理。
        await engine.dispose()


# 业务意图：Log in through the public password endpoint and expose only parsed test data.
async def login(client: httpx.AsyncClient, username: str) -> dict:
    """Log in through the public password endpoint and expose only parsed test data."""
    # 调用 post 获取 response，供后续业务分支继续处理。
    response = await client.post("/api/v1/auth/login", json={"username": username, "password": PASSWORD})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200, response.text
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return response.json()["data"]


# 业务意图：Build an Authorization header from an actual API session.
def headers(session: dict) -> dict[str, str]:
    """Build an Authorization header from an actual API session."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {"Authorization": f"Bearer {session['token']}", "Accept-Language": "en"}


# 业务意图：Generate authenticator codes using the enrollment key delivered over HTTP.
def code(secret: str, now: list[int]) -> str:
    """Generate authenticator codes using the enrollment key delivered over HTTP."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return TOTP(base64.b32decode(secret), 6, hashes.SHA1(), 30).generate(now[0]).decode("ascii")


# 业务意图：Bind using the actual setup and confirmation endpoints.
async def enroll(client: httpx.AsyncClient, session: dict, now: list[int]) -> str:
    """Bind using the actual setup and confirmation endpoints."""
    # 调用 post 获取 setup，供后续业务分支继续处理。
    setup = await client.post("/api/v1/auth/2fa/setup", headers=headers(session), json={"password": PASSWORD})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert setup.status_code == 200, setup.text
    # 保证内部不变量成立，避免无效状态继续传播。
    assert setup.headers["cache-control"] == "no-store"
    # 准备 secret，作为当前流程的中间状态或输出数据。
    secret = setup.json()["data"]["secret"]
    # 调用 post 获取 enabled，供后续业务分支继续处理。
    enabled = await client.post("/api/v1/auth/2fa/enable", headers=headers(session), json={"code": code(secret, now)})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert enabled.status_code == 200, enabled.text
    # 准备 now[0]，作为当前流程的中间状态或输出数据。
    now[0] += 30
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return secret


# 业务意图：Submit the second factor without an access token.
async def verify(client: httpx.AsyncClient, challenge: dict, otp: str) -> httpx.Response:
    """Submit the second factor without an access token."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await client.post(
        "/api/v1/auth/2fa/verify", json={"challenge_token": challenge["challenge_token"], "code": otp}
    )


# 业务意图：Binding, replay, refresh, self-disable and superior reset remain atomic across real requests.
@pytest.mark.asyncio
async def test_enrollment_login_replay_refresh_disable_and_reset(api: tuple) -> None:
    """Binding, replay, refresh, self-disable and superior reset remain atomic across real requests."""
    # 准备 (client, sessions, now)，作为当前流程的中间状态或输出数据。
    client, sessions, now = api
    # 调用 login 获取 original，供后续业务分支继续处理。
    original = await login(client, "employee1")
    # 调用 login 获取 manager，供后续业务分支继续处理。
    manager = await login(client, "dept_admin")
    # 调用 enroll 获取 secret，供后续业务分支继续处理。
    secret = await enroll(client, original, now)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await client.get("/api/v1/auth/profile", headers=headers(original))).status_code == 401
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await client.post("/api/v1/auth/refresh", json={"refresh_token": original["refresh_token"]})
    ).status_code == 401
    # 调用 login 获取 challenge，供后续业务分支继续处理。
    challenge = await login(client, "employee1")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "token" not in challenge and challenge["two_factor_required"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await client.get("/api/v1/auth/profile", headers={"Authorization": f"Bearer {challenge['challenge_token']}"})
    ).status_code == 401
    # 调用 verify 获取 signed_in，供后续业务分支继续处理。
    signed_in = await verify(client, challenge, code(secret, now))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert signed_in.status_code == 200, signed_in.text
    # 准备 current，作为当前流程的中间状态或输出数据。
    current = signed_in.json()["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert current["user"]["two_factor_enabled"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await verify(client, challenge, code(secret, now))).status_code == 401
    # A different, valid challenge cannot reuse the same time-step code.
    other_challenge = await login(client, "employee1")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await verify(client, other_challenge, code(secret, now))).status_code == 400
    # 准备 now[0]，作为当前流程的中间状态或输出数据。
    now[0] += 30
    # 调用 post 获取 refreshed，供后续业务分支继续处理。
    refreshed = await client.post("/api/v1/auth/refresh", json={"refresh_token": current["refresh_token"]})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert refreshed.status_code == 200, refreshed.text
    # A department manager cannot reset a user in a different department.
    denied = await client.post("/api/v1/users/104/2fa/reset", headers=headers(manager), json={"password": PASSWORD})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert denied.status_code == 403
    # 调用 post 获取 reset，供后续业务分支继续处理。
    reset = await client.post("/api/v1/users/103/2fa/reset", headers=headers(manager), json={"password": PASSWORD})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert reset.status_code == 200, reset.text
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await client.get("/api/v1/auth/profile", headers=headers(current))).status_code == 401
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await client.post("/api/v1/auth/refresh", json={"refresh_token": refreshed.json()["data"]["refresh_token"]})
    ).status_code == 401
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await verify(client, other_challenge, code(secret, now))).status_code == 401
    # 调用 login 获取 rebound，供后续业务分支继续处理。
    rebound = await login(client, "employee1")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rebound["user"]["two_factor_enabled"] is False
    # 调用 enroll 获取 new_secret，供后续业务分支继续处理。
    new_secret = await enroll(client, rebound, now)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert new_secret != secret
    # 准备 current，作为当前流程的中间状态或输出数据。
    current = (await verify(client, await login(client, "employee1"), code(new_secret, now))).json()["data"]
    # 准备 now[0]，作为当前流程的中间状态或输出数据。
    now[0] += 30
    # 调用 post 获取 disabled，供后续业务分支继续处理。
    disabled = await client.post(
        "/api/v1/auth/2fa/disable", headers=headers(current), json={"password": PASSWORD, "code": code(new_secret, now)}
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert disabled.status_code == 200, disabled.text
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await client.get("/api/v1/auth/profile", headers=headers(current))).status_code == 401
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "token" in await login(client, "employee1")
    # 调用 set_enterprise_context 完成当前阶段的外部交互或状态处理。
    set_enterprise_context(None, True)
    # 调用 run_audit_outbox_pass 完成当前阶段的外部交互或状态处理。
    await run_audit_outbox_pass()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions() as db:
        # 调用 get 获取 target，供后续业务分支继续处理。
        target = await db.get(User, 103)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert target.totp_secret is None and target.totp_pending_secret is None
        # 调用 list 获取 logs，供后续业务分支继续处理。
        logs = list((await db.scalars(select(AuditLog).where(AuditLog.target_id == 103))).all())
        # 保证内部不变量成立，避免无效状态继续传播。
        assert {"user.2fa.enable", "user.2fa.reset", "user.2fa.disable"} <= {entry.action for entry in logs}
        # 保证内部不变量成立，避免无效状态继续传播。
        assert all(
            secret not in json.dumps(entry.detail) and PASSWORD not in json.dumps(entry.detail) for entry in logs
        )


# 业务意图：Failed verifications survive commits; concurrent redemption produces exactly one session.
@pytest.mark.asyncio
async def test_failures_persist_concurrent_codes_and_pending_expiry(api: tuple) -> None:
    """Failed verifications survive commits; concurrent redemption produces exactly one session."""
    # 准备 (client, sessions, now)，作为当前流程的中间状态或输出数据。
    client, sessions, now = api
    # 调用 login 获取 session，供后续业务分支继续处理。
    session = await login(client, "employee1")
    # 调用 post 获取 setup，供后续业务分支继续处理。
    setup = await client.post("/api/v1/auth/2fa/setup", headers=headers(session), json={"password": PASSWORD})
    # 准备 secret，作为当前流程的中间状态或输出数据。
    secret = setup.json()["data"]["secret"]
    # 调用 set_enterprise_context 完成当前阶段的外部交互或状态处理。
    set_enterprise_context(None, True)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions() as db:
        # 调用 get 获取 account，供后续业务分支继续处理。
        account = await db.get(User, 103)
        # 准备 account.totp_pending_expires_at，作为当前流程的中间状态或输出数据。
        account.totp_pending_expires_at = service.utc_now() - timedelta(seconds=1)
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
    # 调用 post 获取 expired，供后续业务分支继续处理。
    expired = await client.post("/api/v1/auth/2fa/enable", headers=headers(session), json={"code": code(secret, now)})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert expired.status_code == 400
    # 调用 enroll 获取 secret，供后续业务分支继续处理。
    secret = await enroll(client, session, now)
    # 调用 login 获取 challenge，供后续业务分支继续处理。
    challenge = await login(client, "employee1")
    # 调用 decode 获取 unused_wrong，供后续业务分支继续处理。
    unused_wrong = TOTP(b"test-wrong-secret-123", 6, hashes.SHA1(), 30).generate(now[0]).decode()
    # 遍历 range(5)，逐项执行当前集合的处理逻辑。
    for _ in range(5):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (await verify(client, challenge, unused_wrong)).status_code == 400
    # 调用 verify 获取 blocked，供后续业务分支继续处理。
    blocked = await verify(client, await login(client, "employee1"), code(secret, now))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert blocked.json()["data"]["error_code"] == "AUTH_2FA_LOCKED"
    # 调用 set_enterprise_context 完成当前阶段的外部交互或状态处理。
    set_enterprise_context(None, True)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions() as db:
        # 调用 get 获取 account，供后续业务分支继续处理。
        account = await db.get(User, 103)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert account.totp_failed_attempts == 5 and account.totp_locked_until is not None
        # 准备 account.totp_locked_until，作为当前流程的中间状态或输出数据。
        account.totp_locked_until = service.utc_now() - timedelta(seconds=1)
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
    # 准备 (a, b)，作为当前流程的中间状态或输出数据。
    a, b = await login(client, "employee1"), await login(client, "employee1")
    # 调用 gather 获取 responses，供后续业务分支继续处理。
    responses = await asyncio.gather(verify(client, a, code(secret, now)), verify(client, b, code(secret, now)))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sorted(response.status_code for response in responses) == [200, 400]


# 业务意图：Run the real upgrade over seeded legacy users; reject its second execution accurately.
