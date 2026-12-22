"""CR-08/09/14: exercise tenant edits, SSO binding and credential revocation on real ORM transactions."""

# Runtime fixtures use isolated SQLite files; HTTP identity providers and audit transport are replaced only at I/O edges.
from collections.abc import AsyncIterator

# 装配 asynccontextmanager 依赖，使 test_review_security_regressions 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 装配 UTC, datetime 依赖，使 test_review_security_regressions 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 json 依赖，使 test_review_security_regressions 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_review_security_regressions 使用标准接口完成其职责
from pathlib import Path

# 装配 SimpleNamespace 依赖，使 test_review_security_regressions 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any, cast 依赖，使 test_review_security_regressions 使用标准接口完成其职责
from typing import Any, cast

# 装配 AsyncMock 依赖，使 test_review_security_regressions 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import HTTPException

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_review_security_regressions 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Table, event, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Import registered models and real service/API entry points, including the actual access-token dependency.
from app.core import auth_throttle, deps

# 复用真实实现 app.core.exceptions，避免在本模块复制其规则
from app.core.exceptions import BusinessError

# 复用真实实现 app.core.transaction，避免在本模块复制其规则
from app.core.transaction import transactional_session

# 复用真实实现 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用真实实现 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import SSOConfig

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import Department

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import auth, two_factor, users

# 复用真实实现 app.domains.platform.models.employee_oauth_identity，避免在本模块复制其规则
from app.domains.platform.models.employee_oauth_identity import EmployeeOAuthIdentity

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.platform.models.role，避免在本模块复制其规则
from app.domains.platform.models.role import Role

# 复用真实实现 app.domains.platform.models.token_blacklist，避免在本模块复制其规则
from app.domains.platform.models.token_blacklist import TokenBlacklist

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# Exercise real request validation when different credential entry points share one failure budget.
from app.domains.platform.schemas.auth import ChangePasswordRequest, LoginRequest

# 复用真实实现 app.domains.platform.schemas.user，避免在本模块复制其规则
from app.domains.platform.schemas.user import UserUpdateRequest

# 旧挑战使用真实签名，验证会话版本和密码指纹是否一起失效。
from app.domains.platform.services import two_factor_service

# Admission I/O is isolated only when the emergency-stop test re-enables its synthetic account.
from app.domains.platform.services import user_service as user_service_module

# 复用真实实现 app.domains.platform.services.auth_service，避免在本模块复制其规则
from app.domains.platform.services.auth_service import AuthService

# 复用真实实现 app.domains.platform.services.oauth2_client，避免在本模块复制其规则
from app.domains.platform.services.oauth2_client import OAuth2Client, OAuth2Config, OAuth2Identity, OAuth2TokenSet

# 复用真实实现 app.domains.platform.services.user_service，避免在本模块复制其规则
from app.domains.platform.services.user_service import UserService

# 复用真实实现 app.utils.jwt_utils，避免在本模块复制其规则
from app.utils.jwt_utils import generate_token_pair

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import request


@pytest.fixture
async def security_db(tmp_path: Path) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Create only the tables touched by these workflows without contacting business databases."""
    # Actual commits/rollbacks and identity-map refreshes are essential to reproducing these bugs.
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'security.sqlite'}")

    # 保留模型的 MySQL 字符长度约束，在 SQLite 中提供等价函数。
    @event.listens_for(engine.sync_engine, "connect")
    def sqlite_functions(connection: Any, _record: Any) -> None:
        # 调用 connection.create_function 完成 sqlite_functions 此阶段的边界操作
        connection.create_function("CHAR_LENGTH", 1, len)

    # 为 security_db 准备 factory 场景数据
    factory = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        async with engine.begin() as connection:
            # 等待 connection.run_sync 完成 security_db 此阶段的边界操作
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(
                    sync,
                    tables=[
                        cast(Table, model.__table__)
                        for model in (
                            User,
                            Department,
                            Enterprise,
                            Role,
                            TokenBlacklist,
                            SSOConfig,
                            EmployeeOAuthIdentity,
                        )
                    ],
                )
            )
        # 将数据库操作限定在 factory(), db.begin() 的生命周期内，由上下文完成退出处理
        async with factory() as db, db.begin():
            # Two tenants and three departments distinguish same-tenant moves from cross-tenant injection.
            db.add_all([Enterprise(id=n, name=f"Enterprise {n}", code=f"e{n}") for n in (1, 2)])
            # 调用 db.add_all 完成 security_db 此阶段的边界操作
            db.add_all(
                [
                    Department(id=n, enterprise_id=1 if n < 3 else 2, code=f"d{n}", name=f"Department {n}")
                    for n in (1, 2, 3)
                ]
            )
            # 逐轮处理 此处限定的输入，使 security_db 按声明的范围推进
            for uid, role in ((1, "enterprise_owner"), (2, "employee")):
                # 为 security_db 准备 row 场景数据
                row = User(
                    id=uid,
                    username=f"user{uid}",
                    email=f"user{uid}@example.test",
                    role=role,
                    enterprise_id=1,
                    department_id=1,
                    is_active=True,
                    auth_version=0,
                )
                # 调用 row.set_password 完成 security_db 此阶段的边界操作
                row.set_password("Old-password-1")
                # 通过 db.add 维护 security_db 的阶段集合，使后续成员处理基于最新状态
                db.add(row)
        # 向调用方逐项交付 factory
        yield factory
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Connections must close before pytest removes its temporary directory.
        await engine.dispose()


@pytest.mark.asyncio
async def test_deactivation_revokes_credentials_even_after_reenable(
    security_db: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The existing authorized disable action becomes an irreversible revocation of previously issued credentials."""
    # Use real authorization, database commits and token validators while isolating allowlist/audit transport.
    monkeypatch.setattr(users.AuditService, "log", AsyncMock())
    # 为 deactivation_revokes_credentials_even_after_reenable 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deps, "is_token_blacklisted", AsyncMock(return_value=False))
    # 为 deactivation_revokes_credentials_even_after_reenable 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(AuthService, "get_management_ip_access_error", AsyncMock(return_value=None))
    # 为 deactivation_revokes_credentials_even_after_reenable 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(two_factor, "rate_limit_check", AsyncMock(return_value=True))
    # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
    async with security_db() as db:
        # 为 deactivation_revokes_credentials_even_after_reenable 准备 target 场景数据
        target = await db.get(User, 2)
        # 为 deactivation_revokes_credentials_even_after_reenable 准备 target.totp_secret 场景数据
        target.totp_secret = "synthetic-encrypted-secret"
        # Capture two devices and pending login credentials before the administrator stops the account.
        devices = [await AuthService.create_login_session(db, target) for _ in range(2)]
        # 为 deactivation_revokes_credentials_even_after_reenable 准备 challenge 场景数据
        challenge = two_factor_service.login_challenge(target)["challenge_token"]
        # 为 deactivation_revokes_credentials_even_after_reenable 准备 actor 场景数据
        actor = await db.get(User, 1)
        # 保留 response 的实际执行结果，供 deactivation_revokes_credentials_even_after_reenable 核对行为
        response = await users.update_user(2, UserUpdateRequest(is_active=False), current_user=actor, db=db)
        # 核对 response.status_code 满足 deactivation_revokes_credentials_even_after_reenable 的预期契约
        assert response.status_code == 200
    # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
    async with security_db() as db:
        # 为 deactivation_revokes_credentials_even_after_reenable 准备 target 场景数据
        target = await db.get(User, 2)
        # 核对 target.is_active、target.auth_version 满足 deactivation_revokes_credentials_even_after_reenable 的预期契约
        assert not target.is_active and target.auth_version == 1
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 deactivation_revokes_credentials_even_after_reenable 通过
        with pytest.raises(HTTPException, match="AUTH_USER_DISABLED"):
            # 等待 deps.get_current_user 完成 test_deactivation_revokes_credentials_even_after_reenable 此阶段的边界操作
            await deps.get_current_user(request(), authorization=f"Bearer {devices[0]['token']}", db=db)
    # License admission has separate coverage; enabling here must not restore the previous authentication version.
    monkeypatch.setattr(user_service_module, "lock_user_admission", AsyncMock())
    # 为 deactivation_revokes_credentials_even_after_reenable 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(user_service_module, "require_user_slot", AsyncMock())
    # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
    async with security_db() as db:
        # 等待 UserService.update_user 完成 test_deactivation_revokes_credentials_even_after_reenable 此阶段的边界操作
        await UserService.update_user(db, 2, is_active=True)
    # 逐轮处理 devices，使 test_deactivation_revokes_credentials_even_after_reenable 按声明的范围推进
    for pair in devices:
        # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
        async with security_db() as db:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 deactivation_revokes_credentials_even_after_reenable 通过
            with pytest.raises(HTTPException, match="AUTH_TOKEN_EXPIRED"):
                # 等待 deps.get_current_user 完成 test_deactivation_revokes_credentials_even_after_reenable 此阶段的边界操作
                await deps.get_current_user(request(), authorization=f"Bearer {pair['token']}", db=db)
            # 核对 AuthService.rotate_refresh_token、db、pair 满足 deactivation_revokes_credentials_even_after_reenable 的预期契约
            assert await AuthService.rotate_refresh_token(db, pair["refresh_token"]) is None
    # Even after re-enabling, neither the old second-factor challenge nor an old SSO ticket may issue a new session.
    verify_code = AsyncMock()
    # 为 deactivation_revokes_credentials_even_after_reenable 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(two_factor_service, "verify_code", verify_code)
    # 为 deactivation_revokes_credentials_even_after_reenable 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        auth,
        "get_redis",
        AsyncMock(
            return_value=SimpleNamespace(
                getdel=AsyncMock(return_value=json.dumps({"user_id": 2, "auth_version": 0})),
            )
        ),
    )
    # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
    async with security_db() as db:
        # 保留 response 的实际执行结果，供 deactivation_revokes_credentials_even_after_reenable 核对行为
        response = await two_factor.verify_two_factor_login(
            two_factor.LoginVerification(code="123456", challenge_token=challenge),
            request(),
            db=db,
        )
        # 核对 response.status_code 满足 deactivation_revokes_credentials_even_after_reenable 的预期契约
        assert response.status_code == 401
        # 核对 deactivation_revokes_credentials_even_after_reenable 的调用或失败契约，防止仅返回成功而漏验副作用
        verify_code.assert_not_awaited()
        # 核对 Await.status_code、auth.exchange_sso_ticket、request、db 满足 deactivation_revokes_credentials_even_after_reena…
        assert (await auth.exchange_sso_ticket("old-ticket", request(), db=db)).status_code == 400


@pytest.mark.asyncio
async def test_long_account_history_survives_successful_logins(
    security_db: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Correct user logins between slow guesses cannot clear the independent daily failure observation."""
    # Run the real login route and account counter updates with isolated source policy and a controlled guard clock.
    monkeypatch.setattr(auth, "rate_limit_check", AsyncMock(return_value=True))
    # 为 long_account_history_survives_successful_logins 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(AuthService, "get_management_ip_access_error", AsyncMock(return_value=None))
    # 为 long_account_history_survives_successful_logins 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(auth_throttle.settings, "AUTH_FAILURE_ACCOUNT_LIMIT", 3)
    # 为 long_account_history_survives_successful_logins 准备 clock 场景数据
    clock = [100.0]
    # 为 long_account_history_survives_successful_logins 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(auth_throttle, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    # 逐轮处理 range，使 test_long_account_history_survives_successful_logins 按声明的范围推进
    for _number in range(2):
        # 推进 clock[0] 的累计状态，让后续判定包含本轮处理结果
        clock[0] += 21600
        # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
        async with security_db() as db:
            # 为 long_account_history_survives_successful_logins 准备 failed 场景数据
            failed = await auth.login(request(), LoginRequest(username="user2", password="wrong"), db=db)
            # 核对 failed.status_code 满足 long_account_history_survives_successful_logins 的预期契约
            assert failed.status_code == 401
        # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
        async with security_db() as db:
            # 为 long_account_history_survives_successful_logins 准备 accepted 场景数据
            accepted = await auth.login(request(), LoginRequest(username="user2", password="Old-password-1"), db=db)
            # 核对 accepted.status_code、json.loads、accepted.body 满足 long_account_history_survives_successful_logins 的预期契约
            assert accepted.status_code == 200 and "token" in json.loads(accepted.body)["data"]
    # 推进 clock[0] 的累计状态，让后续判定包含本轮处理结果
    clock[0] += 21600
    # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
    async with security_db() as db:
        # 为 long_account_history_survives_successful_logins 准备 blocked 场景数据
        blocked = await auth.login(request(), LoginRequest(username="user2", password="wrong"), db=db)
        # 核对 blocked.status_code、blocked.headers 满足 long_account_history_survives_successful_logins 的预期契约
        assert blocked.status_code == 429 and blocked.headers["Retry-After"] == "60"
    # The new daily limit caught a pattern that the ordinary five-consecutive-failures counter would allow.
    async with security_db() as db:
        # 为 long_account_history_survives_successful_logins 准备 target 场景数据
        target = await db.get(User, 2)
        # 核对 target.failed_login_attempts、target.is_locked 满足 long_account_history_survives_successful_logins 的预期契约
        assert target.failed_login_attempts == 1 and not target.is_locked()


@pytest.mark.asyncio
async def test_cross_account_login_failures_include_nonexistent_names(
    security_db: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Rotating real and invented usernames cannot stay below every account's consecutive lockout threshold."""
    # Run actual password checks and database writes, isolating only short-rate and management allowlist I/O.
    monkeypatch.setattr(auth, "rate_limit_check", AsyncMock(return_value=True))
    # 为 cross_account_login_failures_include_nonexistent_names 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(AuthService, "get_management_ip_access_error", AsyncMock(return_value=None))
    # 为 cross_account_login_failures_include_nonexistent_names 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(auth_throttle.settings, "AUTH_FAILURE_IP_ACCOUNT_LIMIT", 3)
    # 逐轮处理 此处限定的输入，使 test_cross_account_login_failures_include_nonexistent_names 按声明的范围推进
    for username, expected in (("user2", 401), ("invented-user", 401), ("user1", 429)):
        # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
        async with security_db() as db:
            # 保留 response 的实际执行结果，供 cross_account_login_failures_include_nonexistent_names 核对行为
            response = await auth.login(request(), LoginRequest(username=username, password="wrong"), db=db)
            # 核对 response.status_code、expected 满足 cross_account_login_failures_include_nonexistent_names 的预期契约
            assert response.status_code == expected
    # Each real account is still below its ordinary lockout threshold; source association supplied the denial.
    async with security_db() as db:
        # 逐轮处理 此处限定的输入，使 test_cross_account_login_failures_include_nonexistent_names 按声明的范围推进
        for uid in (1, 2):
            # 为 cross_account_login_failures_include_nonexistent_names 准备 row 场景数据
            row = await db.get(User, uid)
            # 核对 row.failed_login_attempts、row.is_locked 满足 cross_account_login_failures_include_nonexistent_names 的预期契约
            assert row.failed_login_attempts == 1 and not row.is_locked()


@pytest.mark.asyncio
async def test_password_otp_and_old_password_failures_share_one_account_budget(
    security_db: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Changing credential entry points does not grant another daily guessing allowance."""
    # Keep the real guard, validators and transactions active while replacing only cryptographic/allowlist I/O.
    monkeypatch.setattr(auth, "rate_limit_check", AsyncMock(return_value=True))
    # 为 password_otp_and_old_password_failures_share_one_account_budget 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(two_factor, "rate_limit_check", AsyncMock(return_value=True))
    # 为 password_otp_and_old_password_failures_share_one_account_budget 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(AuthService, "get_management_ip_access_error", AsyncMock(return_value=None))
    # 为 password_otp_and_old_password_failures_share_one_account_budget 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(auth_throttle.settings, "AUTH_FAILURE_ACCOUNT_LIMIT", 3)
    # 为 password_otp_and_old_password_failures_share_one_account_budget 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(two_factor_service, "decrypt_secret", AsyncMock(return_value=b"synthetic-secret"))
    # 为 password_otp_and_old_password_failures_share_one_account_budget 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(two_factor_service, "matching_step", lambda *_args: None)
    # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
    async with security_db() as db:
        # 为 password_otp_and_old_password_failures_share_one_account_budget 准备 target 场景数据
        target = await db.get(User, 2)
        # 为 password_otp_and_old_password_failures_share_one_account_budget 准备 target.totp_secret 场景数据
        target.totp_secret = "synthetic-encrypted-secret"
        # 为 password_otp_and_old_password_failures_share_one_account_budget 准备 challenge 场景数据
        challenge = two_factor_service.login_challenge(target)["challenge_token"]
        # 提交事务，使本次数据库变更生效
        await db.commit()
        # 保留 response 的实际执行结果，供 password_otp_and_old_password_failures_share_one_account_budget 核对行为
        response = await auth.change_password(
            request(), ChangePasswordRequest(old_password="wrong", new_password="New-password-2"), target, db
        )
        # 核对 response.status_code 满足 password_otp_and_old_password_failures_share_one_account_budget 的预期契约
        assert response.status_code == 400
    # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
    async with security_db() as db:
        # 保留 response 的实际执行结果，供 password_otp_and_old_password_failures_share_one_account_budget 核对行为
        response = await two_factor.verify_two_factor_login(
            two_factor.LoginVerification(code="123456", challenge_token=challenge), request(), db=db
        )
        # 核对 response.status_code 满足 password_otp_and_old_password_failures_share_one_account_budget 的预期契约
        assert response.status_code == 400
    # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
    async with security_db() as db:
        # 保留 response 的实际执行结果，供 password_otp_and_old_password_failures_share_one_account_budget 核对行为
        response = await auth.login(request(), LoginRequest(username="user2", password="wrong"), db=db)
        # 核对 response.status_code 满足 password_otp_and_old_password_failures_share_one_account_budget 的预期契约
        assert response.status_code == 429
    # Even the authenticated route honors an active cooldown; no password mutation or version revocation occurred.
    async with security_db() as db:
        # 为 password_otp_and_old_password_failures_share_one_account_budget 准备 target 场景数据
        target = await db.get(User, 2)
        # 保留 response 的实际执行结果，供 password_otp_and_old_password_failures_share_one_account_budget 核对行为
        response = await auth.change_password(
            request(), ChangePasswordRequest(old_password="Old-password-1", new_password="New-password-2"), target, db
        )
        # 核对 response.status_code 满足 password_otp_and_old_password_failures_share_one_account_budget 的预期契约
        assert response.status_code == 429
        # 核对 target.check_password、target.auth_version 满足 password_otp_and_old_password_failures_share_one_account_budg…
        assert target.check_password("Old-password-1") and target.auth_version == 0
        # 核对 target.failed_login_attempts、target.totp_failed_attempts 满足 password_otp_and_old_password_failures_share_o…
        assert target.failed_login_attempts == 1 and target.totp_failed_attempts == 1


@pytest.mark.asyncio
async def test_otp_failure_commits_before_guard_storage_overload(
    security_db: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failing shared observation backend cannot roll back the persistent OTP retry budget."""
    # Preserve real OTP failure mutation and transaction ownership; replace only cryptographic I/O and Redis response.
    monkeypatch.setattr(two_factor, "rate_limit_check", AsyncMock(return_value=True))
    # 为 otp_failure_commits_before_guard_storage_overload 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(AuthService, "get_management_ip_access_error", AsyncMock(return_value=None))
    # 为 otp_failure_commits_before_guard_storage_overload 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(auth_throttle, "check_attempt", AsyncMock(return_value=0))
    # 为 otp_failure_commits_before_guard_storage_overload 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(auth_throttle, "record_failure", AsyncMock(side_effect=HTTPException(503, "REDIS_POOL_BUSY")))
    # 为 otp_failure_commits_before_guard_storage_overload 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(two_factor_service, "decrypt_secret", AsyncMock(return_value=b"synthetic-secret"))
    # 为 otp_failure_commits_before_guard_storage_overload 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(two_factor_service, "matching_step", lambda *_args: None)
    # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
    async with security_db() as db:
        # 为 otp_failure_commits_before_guard_storage_overload 准备 target 场景数据
        target = await db.get(User, 2)
        # 为 otp_failure_commits_before_guard_storage_overload 准备 target.totp_secret 场景数据
        target.totp_secret = "synthetic-encrypted-secret"
        # 为 otp_failure_commits_before_guard_storage_overload 准备 challenge 场景数据
        challenge = two_factor_service.login_challenge(target)["challenge_token"]
        # 提交事务，使本次数据库变更生效
        await db.commit()
    # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
    async with security_db() as db:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 otp_failure_commits_before_guard_storage_overload 通过
        with pytest.raises(HTTPException) as failure:
            # 等待 two_factor.verify_two_factor_login 完成 test_otp_failure_commits_before_guard_storage_overload 此阶段的边界操作
            await two_factor.verify_two_factor_login(
                two_factor.LoginVerification(code="123456", challenge_token=challenge),
                request(),
                db=db,
            )
        # 核对 failure.value.status_code 满足 otp_failure_commits_before_guard_storage_overload 的预期契约
        assert failure.value.status_code == 503
    # A new connection must see the failure even though the HTTP operation reported storage overload.
    async with security_db() as db:
        # 核对 Await.totp_failed_attempts、db.get、User 满足 otp_failure_commits_before_guard_storage_overload 的预期契约
        assert (await db.get(User, 2)).totp_failed_attempts == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("actor_role", "changes", "expected"),
    [
        ("enterprise_owner", {"enterprise_id": 2}, 403),
        ("department_admin", {"enterprise_id": 2}, 403),
        ("admin", {"enterprise_id": 2}, 403),
        ("enterprise_owner", {"department_id": 3}, 400),
        ("department_admin", {"department_id": 2}, 403),
        ("enterprise_owner", {"department_id": 2}, 200),
        ("department_admin", {"department_id": 1, "position": "Engineer"}, 200),
    ],
)
async def test_user_edit_checks_resulting_scope(
    security_db: Any,
    monkeypatch: pytest.MonkeyPatch,
    actor_role: str,
    changes: dict[str, Any],
    expected: int,
) -> None:
    """Run actual authorization, user mutation and rollback against two tenant scopes."""
    # Audit persistence has its own tests; keep the security write itself fully real.
    audit = AsyncMock()
    # 为 user_edit_checks_resulting_scope 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(users.AuditService, "log", audit)
    # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
    async with security_db() as db:
        # 为 user_edit_checks_resulting_scope 准备 actor 场景数据
        actor = await db.get(User, 1)
        # 为 user_edit_checks_resulting_scope 准备 actor.role 场景数据
        actor.role = actor_role
        # 提交事务，使本次数据库变更生效
        await db.commit()
        # 保留 result 的实际执行结果，供 user_edit_checks_resulting_scope 核对行为
        result = await users.update_user(2, UserUpdateRequest(**changes), current_user=actor, db=db)
        # 核对 result.status_code、expected 满足 user_edit_checks_resulting_scope 的预期契约
        assert result.status_code == expected, result.body
    # Reopen after the transaction so a mutated in-memory entity cannot make the assertion pass.
    async with security_db() as db:
        # 为 user_edit_checks_resulting_scope 准备 target 场景数据
        target = await db.get(User, 2)
        # 核对 target.enterprise_id 满足 user_edit_checks_resulting_scope 的预期契约
        assert target.enterprise_id == 1
        # 核对 target.department_id、expected、changes.get 满足 user_edit_checks_resulting_scope 的预期契约
        assert target.department_id == (changes.get("department_id", 1) if expected == 200 else 1)
        # 核对 audit.await_count、int、expected 满足 user_edit_checks_resulting_scope 的预期契约
        assert audit.await_count == int(expected == 200)


@pytest.mark.asyncio
async def test_user_edit_rechecks_revoked_actor(security_db: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A previously authorized actor cannot edit after another session revokes it."""
    # 为 user_edit_rechecks_revoked_actor 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(users.AuditService, "log", AsyncMock())
    # 把资源使用限定在 security_db(), security_db() 内，退出时交还上下文管理器收尾
    async with security_db() as stale, security_db() as fresh:
        # 为 user_edit_rechecks_revoked_actor 准备 actor 场景数据
        actor = await stale.get(User, 1)
        # Keep the stale identity-map object while allowing the second transaction to commit.
        await stale.commit()
        # 为 user_edit_rechecks_revoked_actor 准备 changed 场景数据
        changed = await fresh.get(User, 1)
        # 推进 changed.auth_version 的累计状态，让后续判定包含本轮处理结果
        changed.auth_version += 1
        # 调用 fresh.commit 执行其约定操作
        await fresh.commit()
        # 保留 result 的实际执行结果，供 user_edit_rechecks_revoked_actor 核对行为
        result = await users.update_user(
            2, UserUpdateRequest.model_validate({"position": "blocked"}), current_user=actor, db=stale
        )
        # 核对 result.status_code 满足 user_edit_rechecks_revoked_actor 的预期契约
        assert result.status_code == 403
    # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
    async with security_db() as db:
        # 核对 Await.position、db.get、User 满足 user_edit_rechecks_revoked_actor 的预期契约
        assert (await db.get(User, 2)).position is None


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["self", "admin", "simple"])
async def test_password_change_revokes_both_devices(
    security_db: Any, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """Both independently signed access tokens fail the real dependency after any password change entry point."""
    # Redis/IP rules do not participate in the auth_version check and stay isolated.
    monkeypatch.setattr(deps, "is_token_blacklisted", AsyncMock(return_value=False))
    # 为 password_change_revokes_both_devices 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(AuthService, "get_management_ip_access_error", AsyncMock(return_value=None))
    # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
    async with security_db() as db:
        # 为 password_change_revokes_both_devices 准备 row 场景数据
        row = await db.get(User, 2)
        # 两个设备都建立真实刷新状态，同时留下未兑换的第二因素挑战和 SSO 票据。
        row.totp_secret = "inert-encrypted-secret"
        # 按此处筛选与映射规则准备 tokens，限定后续处理的数据范围
        tokens = [await AuthService.create_login_session(db, row) for _ in range(2)]
        # 为 password_change_revokes_both_devices 准备 challenge 场景数据
        challenge = two_factor_service.login_challenge(row)["challenge_token"]
        # 依据 mode 区分处理路径，保证 test_password_change_revokes_both_devices 只执行适用分支
        if mode == "admin":
            # 等待 UserService.update_user 完成 test_password_change_revokes_both_devices 此阶段的边界操作
            await UserService.update_user(db, 2, password="New-password-2")
        # 依据 mode 区分处理路径，保证 test_password_change_revokes_both_devices 只执行适用分支
        elif mode == "simple":
            # 等待 AuthService.change_password 完成 test_password_change_revokes_both_devices 此阶段的边界操作
            await AuthService.change_password(db, row, "New-password-2")
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 等待 AuthService.change_password_and_revoke_tokens 完成 test_password_change_revokes_both_devices 此阶段的边界操作
            await AuthService.change_password_and_revoke_tokens(db, row, "New-password-2")
    # Read from separate sessions to verify committed state, not the service's object cache.
    for pair in tokens:
        # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
        async with security_db() as db:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 password_change_revokes_both_devices 通过
            with pytest.raises(HTTPException) as failure:
                # 等待 deps.get_current_user 完成 test_password_change_revokes_both_devices 此阶段的边界操作
                await deps.get_current_user(request(), authorization=f"Bearer {pair['token']}", db=db)
            # 核对 failure.value.status_code 满足 password_change_revokes_both_devices 的预期契约
            assert failure.value.status_code == 401
            # 核对 failure.value.detail 满足 password_change_revokes_both_devices 的预期契约
            assert failure.value.detail == "AUTH_TOKEN_EXPIRED"
            # 已签发且有数据库记录的刷新凭据也必须失效。
            assert await AuthService.rotate_refresh_token(db, pair["refresh_token"]) is None
    # 挑战和 SSO 票据不能在改密后换出使用新版本的访问令牌。
    monkeypatch.setattr(two_factor, "rate_limit_check", AsyncMock(return_value=True))
    # 为 password_change_revokes_both_devices 准备 verify_code 场景数据
    verify_code = AsyncMock()
    # 为 password_change_revokes_both_devices 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(two_factor_service, "verify_code", verify_code)
    # 为 password_change_revokes_both_devices 准备 redis 场景数据
    redis = SimpleNamespace(getdel=AsyncMock(return_value=json.dumps({"user_id": 2, "auth_version": 0})))
    # 为 password_change_revokes_both_devices 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(auth, "get_redis", AsyncMock(return_value=redis))
    # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
    async with security_db() as db:
        # 保留 response 的实际执行结果，供 password_change_revokes_both_devices 核对行为
        response = await two_factor.verify_two_factor_login(
            two_factor.LoginVerification(code="123456", challenge_token=challenge),
            request(),
            db=db,
        )
        # 核对 response.status_code 满足 password_change_revokes_both_devices 的预期契约
        assert response.status_code == 401
        # 核对 password_change_revokes_both_devices 的调用或失败契约，防止仅返回成功而漏验副作用
        verify_code.assert_not_awaited()
        # 保留 response 的实际执行结果，供 password_change_revokes_both_devices 核对行为
        response = await auth.exchange_sso_ticket("old-ticket", request(), db=db)
        # 核对 response.status_code 满足 password_change_revokes_both_devices 的预期契约
        assert response.status_code == 400
    # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
    async with security_db() as db:
        # 为 password_change_revokes_both_devices 准备 row 场景数据
        row = await db.get(User, 2)
        # 核对 row.auth_version、row.check_password 满足 password_change_revokes_both_devices 的预期契约
        assert row.auth_version == 1 and row.check_password("New-password-2")
        # 为 password_change_revokes_both_devices 准备 new_token 场景数据
        new_token = generate_token_pair(row.id, row.username, row.role, auth_version=row.auth_version)["token"]
        # 核对 Await.id、deps.get_current_user、request、db、new_token 满足 password_change_revokes_both_devices 的预期契约
        assert (await deps.get_current_user(request(), authorization=f"Bearer {new_token}", db=db)).id == 2


@pytest.mark.asyncio
async def test_password_version_rolls_back_and_rejects_stale_changes(security_db: Any) -> None:
    """Password and version roll back together, while a stale session cannot overwrite a completed reset."""
    # 把资源使用限定在 security_db(), security_db() 内，退出时交还上下文管理器收尾
    async with security_db() as stale, security_db() as fresh:
        # 为 password_version_rolls_back_and_rejects_stale_changes 准备 old 场景数据
        old = await stale.get(User, 2)
        # 调用 stale.commit 执行其约定操作
        await stale.commit()
        # 为 password_version_rolls_back_and_rejects_stale_changes 准备 current 场景数据
        current = await fresh.get(User, 2)
        # 等待 AuthService.change_password 完成 test_password_version_rolls_back_and_rejects_stale_changes 此阶段的边界操作
        await AuthService.change_password(fresh, current, "New-password-2")
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 password_version_rolls_back_and_rejects_stale_changes 通过
        with pytest.raises(BusinessError):
            # 等待 AuthService.change_password 完成 test_password_version_rolls_back_and_rejects_stale_changes 此阶段的边界操作
            await AuthService.change_password(stale, old, "Stale-password-3")
    # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
    async with security_db() as db:
        # 为 password_version_rolls_back_and_rejects_stale_changes 准备 row 场景数据
        row = await db.get(User, 2)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 password_version_rolls_back_and_rejects_stale_changes 通过
        with pytest.raises(RuntimeError, match="rollback"):
            # 将数据库操作限定在 transactional_session(db) 的生命周期内，由上下文完成退出处理
            async with transactional_session(db):
                # 等待 AuthService.change_password 完成 test_password_version_rolls_back_and_rejects_stale_changes 此阶段的边界操作
                await AuthService.change_password(db, row, "Rollback-password-4")
                # 终止 test_password_version_rolls_back_and_rejects_stale_changes 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError("rollback")
    # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
    async with security_db() as db:
        # 为 password_version_rolls_back_and_rejects_stale_changes 准备 row 场景数据
        row = await db.get(User, 2)
        # 核对 row.auth_version、row.check_password 满足 password_version_rolls_back_and_rejects_stale_changes 的预期契约
        assert row.auth_version == 1 and row.check_password("New-password-2")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("verified", "role", "bound", "enterprise", "allowed"),
    [
        (None, "employee", False, 1, False),
        (False, "employee", False, 1, False),
        ("true", "employee", False, 1, False),
        (1, "employee", False, 1, False),
        (True, "employee", False, 1, True),
        (True, "admin", False, 1, False),
        (True, "enterprise_owner", False, 1, False),
        (True, "finance_admin", False, 1, False),
        (False, "admin", True, 1, True),
        (True, "employee", True, 2, False),
    ],
)
async def test_sso_callback_requires_verified_email_or_explicit_binding(
    security_db: Any,
    monkeypatch: pytest.MonkeyPatch,
    verified: Any,
    role: str,
    bound: bool,
    enterprise: int,
    allowed: bool,
) -> None:
    """Exercise the actual callback's database binding path using trusted-provider boundary doubles."""
    # 将数据库操作限定在 security_db(), db.begin() 的生命周期内，由上下文完成退出处理
    async with security_db() as db, db.begin():
        # 为 sso_callback_requires_verified_email_or_explicit_binding 准备 row 场景数据
        row = await db.get(User, 2)
        # 为 sso_callback_requires_verified_email_or_explicit_binding 准备 (row.role, row.enterprise_id) 场景数据
        row.role, row.enterprise_id = role, enterprise
        # 通过 db.add 维护 test_sso_callback_requires_verified_email_or_explicit_binding 的阶段集合，使后续成员处理基于最新状态
        db.add(
            SSOConfig(
                id=1,
                enterprise_id=1,
                code="oidc",
                name="Identity",
                client_id="client",
                redirect_uri="https://app.example.test/callback",
            )
        )
        # 依据 bound 区分处理路径，保证 test_sso_callback_requires_verified_email_or_explicit_binding 只执行适用分支
        if bound:
            # 通过 db.add 维护 test_sso_callback_requires_verified_email_or_explicit_binding 的阶段集合，使后续成员处理基于最新状态
            db.add(
                EmployeeOAuthIdentity(
                    user_id=2,
                    sso_config_id=1,
                    subject="subject",
                    email=row.email,
                    last_verified_at=datetime.now(UTC).replace(tzinfo=None),
                )
            )
    # Network validation is tested by OAuth2Client tests; these claims represent its output, not raw client input.
    claims = {"sub": "subject", "email": "user2@example.test", "email_verified": verified}
    # 为 sso_callback_requires_verified_email_or_explicit_binding 准备 client 场景数据
    client = SimpleNamespace(
        timeout_seconds=1,
        resolve_metadata=AsyncMock(return_value={}),
        exchange_code=AsyncMock(return_value=object()),
        identity_from_tokens=AsyncMock(
            return_value=OAuth2Identity(subject="subject", email=claims["email"], claims=claims)
        ),
    )
    # 为 sso_callback_requires_verified_email_or_explicit_binding 准备 redis 场景数据
    redis = SimpleNamespace(
        getdel=AsyncMock(return_value=json.dumps({"provider_id": 1, "verifier": "v", "nonce": "n"})), set=AsyncMock()
    )

    # 定义异步函数 http，接收 _timeout
    @asynccontextmanager
    async def http(_timeout: int) -> AsyncIterator[object]:
        # No outbound request is needed to verify subject/email binding semantics.
        yield object()

    # 为 sso_callback_requires_verified_email_or_explicit_binding 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(auth, "oauth_http_client", http)
    # 为 sso_callback_requires_verified_email_or_explicit_binding 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(auth, "_sso_client", AsyncMock(return_value=client))
    # 为 sso_callback_requires_verified_email_or_explicit_binding 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(auth, "get_redis", AsyncMock(return_value=redis))
    # 为 sso_callback_requires_verified_email_or_explicit_binding 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(AuthService, "get_login_access_error", AsyncMock(return_value=None))
    # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
    async with security_db() as db:
        # 保留 response 的实际执行结果，供 sso_callback_requires_verified_email_or_explicit_binding 核对行为
        response = await auth.complete_sso_login(request(), code="code", state="state", db=db)
        # 核对 response.status_code、allowed 满足 sso_callback_requires_verified_email_or_explicit_binding 的预期契约
        assert response.status_code == (303 if allowed else 403), response.body
    # 把资源使用限定在 security_db() 内，退出时交还上下文管理器收尾
    async with security_db() as db:
        # 按查询约定提取 bindings，让后续逻辑区分空结果和实际记录
        bindings = (await db.scalars(select(EmployeeOAuthIdentity))).all()
        # 核对 len、bindings、int、bound、allowed 满足 sso_callback_requires_verified_email_or_explicit_binding 的预期契约
        assert len(bindings) == int(bound or allowed)
        # 核对 redis.set.await_count、int、allowed 满足 sso_callback_requires_verified_email_or_explicit_binding 的预期契约
        assert redis.set.await_count == int(allowed)


# 邮箱与验证证明必须来自同一份声明；覆盖时不能跨 id_token/userinfo 拼接证明。
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("token_verified", "userinfo", "expected_email", "expected_verified"),
    [
        (True, {}, "first@example.test", True),
        (True, {"email": "second@example.test"}, "second@example.test", False),
        (True, {"email": "second@example.test", "email_verified": False}, "second@example.test", False),
        (False, {"email": "second@example.test", "email_verified": True}, "second@example.test", True),
        (False, {"email_verified": True}, "first@example.test", False),
    ],
)
async def test_sso_email_verification_stays_with_its_claim(
    monkeypatch: pytest.MonkeyPatch,
    token_verified: bool,
    userinfo: dict[str, Any],
    expected_email: str,
    expected_verified: bool,
) -> None:
    """Exercise the actual identity merge while replacing only validated token and remote HTTP boundaries."""
    # 为 sso_email_verification_stays_with_its_claim 准备 client 场景数据
    client = OAuth2Client(OAuth2Config("client", None, "openid email", "https://app.example.test/callback"))
    # 为 sso_email_verification_stays_with_its_claim 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        client,
        "_validate_id_token",
        AsyncMock(
            return_value={
                "sub": "subject",
                "email": "first@example.test",
                "email_verified": token_verified,
            }
        ),
    )
    # 为 sso_email_verification_stays_with_its_claim 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(client, "_validate_https_url", lambda value, _field: value)
    # 为 sso_email_verification_stays_with_its_claim 准备 transport 场景数据
    transport = httpx.MockTransport(lambda _request: httpx.Response(200, json={"sub": "subject", **userinfo}))
    # 把资源使用限定在 httpx.AsyncClient(transport=transport) 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=transport) as http:
        # 为 sso_email_verification_stays_with_its_claim 准备 identity 场景数据
        identity = await client.identity_from_tokens(
            http,
            {"userinfo_endpoint": "https://idp.example.test/userinfo"},
            OAuth2TokenSet("access", None, "signed-token", 60, "Bearer", {}),
            nonce=None,
        )
    # 核对 identity.email、expected_email 满足 sso_email_verification_stays_with_its_claim 的预期契约
    assert identity.email == expected_email
    # 核对 expected_verified、identity.claims 满足 sso_email_verification_stays_with_its_claim 的预期契约
    assert identity.claims["email_verified"] is expected_verified
