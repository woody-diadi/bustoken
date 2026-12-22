"""Rebuilt identities must never inherit JWTs signed for deleted users."""

# 装配 UTC, datetime 依赖，使 test_auth_rebuild_epoch 使用标准接口完成其职责
from datetime import UTC, datetime
import secrets

# 装配 SimpleNamespace 依赖，使 test_auth_rebuild_epoch 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_auth_rebuild_epoch 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import HTTPException

# 依赖 jwt 的正式接口处理登录令牌的签名和载荷
import jwt

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import ValidationError

# 装配 pytest 依赖，使 test_auth_rebuild_epoch 使用标准接口完成其职责
import pytest

# 装配 Request 依赖，使 test_auth_rebuild_epoch 使用标准接口完成其职责
from starlette.requests import Request

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import deps

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import Settings

# 复用真实实现 app.domains.platform.services.auth_service，避免在本模块复制其规则
from app.domains.platform.services.auth_service import AuthService

# 复用真实实现 app.utils，避免在本模块复制其规则
from app.utils import jwt_utils


# 定义函数 epoch，接收 monkeypatch
@pytest.fixture
def epoch(monkeypatch):
    # 为 epoch 准备 cutoff 场景数据
    cutoff = int(datetime.now(UTC).timestamp()) - 60
    # 为 epoch 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(jwt_utils.settings, "AUTH_TOKEN_NOT_BEFORE", cutoff)
    # 为 epoch 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(jwt_utils.settings, "JWT_SECRET_KEY", "test-only-rebuild-access-key-0123456789")
    # 为 epoch 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(jwt_utils.settings, "JWT_REFRESH_SECRET_KEY", "test-only-rebuild-refresh-key-0123456789")
    # 将 cutoff 交还调用方，作为 epoch 的处理结果
    return cutoff


# 定义函数 signed_token，接收 epoch, token_type
def signed_token(epoch, token_type="access", **claims):
    # 为 signed_token 准备 payload 场景数据
    payload = {
        "jti": "old-user-token",
        "user_id": 1,
        "role": "employee",
        "auth_version": 0,
        "iat": epoch,
        "exp": epoch + 3600,
        "type": token_type,
        "family": "old-family",
        "pwd_fp": jwt_utils.password_fingerprint(None),
    }
    # 通过 payload.update 维护 signed_token 的阶段集合，使后续成员处理基于最新状态
    payload.update(claims)
    # 为 signed_token 准备 key 场景数据
    key = jwt_utils.settings.JWT_REFRESH_SECRET_KEY if token_type == "refresh" else jwt_utils.settings.JWT_SECRET_KEY
    # 将 jwt.encode、payload、key 交还调用方，作为 signed_token 的处理结果
    return jwt.encode(payload, key, algorithm="HS256")


@pytest.mark.asyncio
@pytest.mark.parametrize("new_role", ["admin", "employee"])
async def test_old_token_cannot_authenticate_reused_identity(epoch, monkeypatch, new_role):
    """The same key, user ID and reset auth_version used to resolve the new user."""
    # 为 old_token_cannot_authenticate_reused_identity 准备 new_user 场景数据
    new_user = SimpleNamespace(
        id=1,
        role=new_role,
        auth_version=0,
        is_active=True,
        enterprise_id=None,
        is_admin=lambda: new_role == "admin",
    )
    # 为 old_token_cannot_authenticate_reused_identity 准备 session 场景数据
    session = SimpleNamespace(execute=AsyncMock(return_value=SimpleNamespace(scalar_one_or_none=lambda: new_user)))
    # 为 old_token_cannot_authenticate_reused_identity 准备 blacklist 场景数据
    blacklist = AsyncMock(return_value=False)
    # 为 old_token_cannot_authenticate_reused_identity 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deps, "is_token_blacklisted", blacklist)
    # 为 old_token_cannot_authenticate_reused_identity 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(AuthService, "get_management_ip_access_error", AsyncMock(return_value=None))
    # 为 old_token_cannot_authenticate_reused_identity 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr("app.core.enterprise_context.set_enterprise_context", lambda *_: None)
    # 为 old_token_cannot_authenticate_reused_identity 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr("app.core.request_logging.bind_request", lambda **_: None)
    # 为 old_token_cannot_authenticate_reused_identity 准备 request 场景数据
    request = Request({"type": "http", "headers": [], "client": ("127.0.0.1", 1234)})
    # 为 old_token_cannot_authenticate_reused_identity 准备 old_token 场景数据
    old_token = signed_token(epoch - 1)

    # Demonstrate the actual ID reuse path with the pre-rebuild/default policy.
    monkeypatch.setattr(jwt_utils.settings, "AUTH_TOKEN_NOT_BEFORE", 0)
    # 核对 new_user、deps.get_current_user、request、session、old_token 满足 old_token_cannot_authenticate_reused_identity 的预期契约
    assert await deps.get_current_user(request, f"Bearer {old_token}", session) is new_user
    # 为 old_token_cannot_authenticate_reused_identity 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(jwt_utils.settings, "AUTH_TOKEN_NOT_BEFORE", epoch)
    # 调用 session.execute.reset_mock 完成 test_old_token_cannot_authenticate_reused_identity 此阶段的边界操作
    session.execute.reset_mock()
    # 调用 blacklist.reset_mock 完成 test_old_token_cannot_authenticate_reused_identity 此阶段的边界操作
    blacklist.reset_mock()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 old_token_cannot_authenticate_reused_identity 通过
    with pytest.raises(HTTPException) as rejected:
        # 等待 deps.get_current_user 完成 test_old_token_cannot_authenticate_reused_identity 此阶段的边界操作
        await deps.get_current_user(request, f"Bearer {old_token}", session)
    # 核对 rejected.value.status_code、rejected.value.detail 满足 old_token_cannot_authenticate_reused_identity 的预期契约
    assert (rejected.value.status_code, rejected.value.detail) == (401, "AUTH_TOKEN_INVALID")
    # 核对 old_token_cannot_authenticate_reused_identity 的调用或失败契约，防止仅返回成功而漏验副作用
    session.execute.assert_not_awaited()
    # 核对 old_token_cannot_authenticate_reused_identity 的调用或失败契约，防止仅返回成功而漏验副作用
    blacklist.assert_not_awaited()

    # 为 old_token_cannot_authenticate_reused_identity 准备 new_token 场景数据
    new_token = jwt_utils.generate_token(1, "new-user", new_role)
    # 核对 new_user、deps.get_current_user、request、session、new_token 满足 old_token_cannot_authenticate_reused_identity 的预期契约
    assert await deps.get_current_user(request, f"Bearer {new_token}", session) is new_user


# 验证 old_refresh_rejected_before_reused_user_or_empty_blacklist 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_old_refresh_rejected_before_reused_user_or_empty_blacklist(epoch):
    # 为 old_refresh_rejected_before_reused_user_or_empty_blacklist 准备 session 场景数据
    session = SimpleNamespace(execute=AsyncMock())
    # 核对 jwt_utils.rotate_refresh_token、session、signed_token、epoch 满足 old_refresh_rejected_before_reused_user_or_empty_…
    assert await jwt_utils.rotate_refresh_token(session, signed_token(epoch - 1, "refresh")) is None
    # 核对 old_refresh_rejected_before_reused_user_or_empty_blacklist 的调用或失败契约，防止仅返回成功而漏验副作用
    session.execute.assert_not_awaited()


# 验证 positive_epoch_rejects_invalid_issued_at 场景，使用独立测试输入和断言
@pytest.mark.parametrize("token_type", ["access", "refresh", "two_factor"])
@pytest.mark.parametrize("iat", [None, True, "123", "invalid", 123.5, [], {}, float("inf"), float("nan"), -1])
def test_positive_epoch_rejects_invalid_issued_at(epoch, token_type, iat):
    # 核对 jwt_utils.verify_token、token_type、signed_token、epoch、iat 满足 positive_epoch_rejects_invalid_issued_at 的预期契约
    assert jwt_utils.verify_token(signed_token(epoch, token_type, iat=iat), token_type) is None


# 验证 epoch_does_not_coerce_strings_or_fractional_issued_at 场景，使用独立测试输入和断言
@pytest.mark.parametrize("token_type", ["access", "refresh", "two_factor"])
def test_epoch_does_not_coerce_strings_or_fractional_issued_at(epoch, token_type):
    # 逐轮处理 str、epoch，使 test_epoch_does_not_coerce_strings_or_fractional_issued_at 按声明的范围推进
    for issued_at in (str(epoch), epoch + 0.5):
        # 核对 jwt_utils.verify_token、token_type、signed_token、epoch、issued_at 满足 epoch_does_not_coerce_strings_or_fractio…
        assert jwt_utils.verify_token(signed_token(epoch, token_type, iat=issued_at), token_type) is None


@pytest.mark.parametrize("token_type", ["access", "refresh", "two_factor"])
@pytest.mark.parametrize("field", ["iat", "auth_version", "jti", "exp", "user_id"])
def test_only_current_token_shape_is_accepted(epoch, monkeypatch, token_type, field):
    key = jwt_utils.settings.JWT_REFRESH_SECRET_KEY if token_type == "refresh" else jwt_utils.settings.JWT_SECRET_KEY
    payload = {"jti": "session", "iat": epoch, "exp": epoch + 3600, "type": token_type, "auth_version": 0, "user_id": 1}
    del payload[field]
    token = jwt.encode(payload, key, algorithm="HS256")
    assert jwt_utils.verify_token(token, token_type) is None
    monkeypatch.setattr(jwt_utils.settings, "AUTH_TOKEN_NOT_BEFORE", 0)
    assert jwt_utils.verify_token(token, token_type) is None


@pytest.mark.parametrize("version", [None, True, "0", -1])
def test_auth_version_requires_a_nonnegative_integer(epoch, version):
    assert jwt_utils.verify_token(signed_token(epoch, auth_version=version)) is None


def test_refresh_pair_uses_only_the_independent_refresh_key(epoch, monkeypatch):
    pair = jwt_utils.generate_token_pair(1, "user", "employee", auth_version=1)
    settings = jwt_utils.settings
    refresh = pair["refresh_token"]
    assert jwt_utils.verify_token(refresh, "refresh")["auth_version"] == 1
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", secrets.token_urlsafe(48))
    assert jwt_utils.verify_token(refresh, "refresh")["auth_version"] == 1
    monkeypatch.setattr(settings, "JWT_REFRESH_SECRET_KEY", secrets.token_urlsafe(48))
    assert jwt_utils.verify_token(refresh, "refresh") is None
    monkeypatch.setattr(settings, "JWT_REFRESH_SECRET_KEY", "")
    with pytest.raises(ValueError, match="JWT_REFRESH_SECRET_KEY"):
        jwt_utils.generate_token_pair(1, "user", "employee")


# 验证 second_boundary_and_current_issuers 场景，使用独立测试输入和断言
def test_second_boundary_and_current_issuers(epoch, monkeypatch):
    # Rebuild selects stop-second + 1: every token issued during the old second fails.
    assert jwt_utils.verify_token(signed_token(epoch - 1)) is None
    # 核对 epoch、jwt_utils.verify_token、signed_token 满足 second_boundary_and_current_issuers 的预期契约
    assert jwt_utils.verify_token(signed_token(epoch))["iat"] == epoch

    # 定义 AtCutoff，集中描述该类型的数据与行为
    class AtCutoff(datetime):
        # 定义函数 now，接收 cls, tz
        @classmethod
        def now(cls, tz=None):
            # 将 datetime.fromtimestamp、epoch、tz 交还调用方，作为 now 的处理结果
            return datetime.fromtimestamp(epoch, tz=tz)

    # 为 second_boundary_and_current_issuers 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(jwt_utils, "datetime", AtCutoff)
    # 为 second_boundary_and_current_issuers 准备 pair 场景数据
    pair = jwt_utils.generate_token_pair(1, "new-admin", "admin")
    # 核对 epoch、jwt_utils.verify_token、pair 满足 second_boundary_and_current_issuers 的预期契约
    assert jwt_utils.verify_token(pair["token"])["iat"] == epoch
    # 核对 epoch、jwt_utils.verify_token、pair 满足 second_boundary_and_current_issuers 的预期契约
    assert jwt_utils.verify_token(pair["refresh_token"], "refresh")["iat"] == epoch


# 验证 future_cutoff_never_futures_dates_tokens_or_accepts_future_iat 场景，使用独立测试输入和断言
def test_future_cutoff_never_futures_dates_tokens_or_accepts_future_iat(epoch, monkeypatch):
    # 为 future_cutoff_never_futures_dates_tokens_or_accepts_future_iat 准备 future 场景数据
    future = int(datetime.now(UTC).timestamp()) + 3600
    # 为 future_cutoff_never_futures_dates_tokens_or_accepts_future_iat 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(jwt_utils.settings, "AUTH_TOKEN_NOT_BEFORE", future)
    # 为 future_cutoff_never_futures_dates_tokens_or_accepts_future_iat 准备 pair 场景数据
    pair = jwt_utils.generate_token_pair(1, "new-admin", "admin")
    # 逐轮处理 此处限定的输入，使 test_future_cutoff_never_futures_dates_tokens_or_accepts_future_iat 按声明的范围推进
    for key, token_type in (("token", "access"), ("refresh_token", "refresh")):
        # 核对 future、jwt.decode、pair、key 满足 future_cutoff_never_futures_dates_tokens_or_accepts_future_iat 的预期契约
        assert jwt.decode(pair[key], options={"verify_signature": False})["iat"] < future
        # 核对 jwt_utils.verify_token、token_type、pair、key 满足 future_cutoff_never_futures_dates_tokens_or_accepts_future_i…
        assert jwt_utils.verify_token(pair[key], token_type) is None
        # 核对 jwt_utils.verify_token、token_type、signed_token、future 满足 future_cutoff_never_futures_dates_tokens_or_accep…
        assert jwt_utils.verify_token(signed_token(future, token_type), token_type) is None


# 验证 signature_expiry_and_type_guards_remain_active 场景，使用独立测试输入和断言
def test_signature_expiry_and_type_guards_remain_active(epoch):
    # 为 signature_expiry_and_type_guards_remain_active 准备 expired 场景数据
    expired = signed_token(epoch, exp=epoch - 1)
    # 为 signature_expiry_and_type_guards_remain_active 准备 wrong_key 场景数据
    wrong_key = jwt.encode(
        {"type": "access", "iat": epoch, "exp": epoch + 3600},
        "test-only-wrong-rebuild-signing-key-0123456789",
        algorithm="HS256",
    )
    # 核对 jwt_utils.verify_token、expired 满足 signature_expiry_and_type_guards_remain_active 的预期契约
    assert jwt_utils.verify_token(expired) is None
    # 核对 jwt_utils.verify_token、wrong_key 满足 signature_expiry_and_type_guards_remain_active 的预期契约
    assert jwt_utils.verify_token(wrong_key) is None
    # 核对 jwt_utils.verify_token、signed_token、epoch 满足 signature_expiry_and_type_guards_remain_active 的预期契约
    assert jwt_utils.verify_token(signed_token(epoch, "two_factor")) is None
    # 核对 jwt_utils.verify_token、signed_token、epoch 满足 signature_expiry_and_type_guards_remain_active 的预期契约
    assert jwt_utils.verify_token(signed_token(epoch), "refresh") is None


# 验证 epoch_config_defaults_to_zero_and_rejects_negative 场景，使用独立测试输入和断言
def test_epoch_config_defaults_to_zero_and_rejects_negative(monkeypatch):
    # 为 epoch_config_defaults_to_zero_and_rejects_negative 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.delenv("AUTH_TOKEN_NOT_BEFORE", raising=False)
    # 核对 Settings(…).AUTH_TOKEN_NOT_BEFORE、Settings 满足 epoch_config_defaults_to_zero_and_rejects_negative 的预期契约
    assert Settings(_env_file=None).AUTH_TOKEN_NOT_BEFORE == 0
    # 为 epoch_config_defaults_to_zero_and_rejects_negative 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setenv("AUTH_TOKEN_NOT_BEFORE", "1234567890")
    # 核对 Settings(…).AUTH_TOKEN_NOT_BEFORE、Settings 满足 epoch_config_defaults_to_zero_and_rejects_negative 的预期契约
    assert Settings(_env_file=None).AUTH_TOKEN_NOT_BEFORE == 1234567890
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 epoch_config_defaults_to_zero_and_rejects_negative 通过
    with pytest.raises(ValidationError):
        # 调用 Settings 完成 test_epoch_config_defaults_to_zero_and_rejects_negative 此阶段的边界操作
        Settings(_env_file=None, AUTH_TOKEN_NOT_BEFORE=-1)
