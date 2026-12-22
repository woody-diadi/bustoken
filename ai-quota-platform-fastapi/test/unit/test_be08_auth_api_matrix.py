"""覆盖测试模块 test be08 auth api matrix 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_auth_api_matrix 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 UTC, datetime 依赖，使 test_be08_auth_api_matrix 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 json 依赖，使 test_be08_auth_api_matrix 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_be08_auth_api_matrix 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_be08_auth_api_matrix 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_be08_auth_api_matrix 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import auth

# 复用真实实现 app.domains.platform.schemas.auth，避免在本模块复制其规则
from app.domains.platform.schemas.auth import ChangePasswordRequest, LoginRequest, ResetLockRequest

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import request


# 业务意图：封装测试场景使用的类型 _Result 状态、数据或协议替身。
class _Result:
    """封装测试场景使用的类型 _Result 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, value=None, values=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.value，作为当前流程的中间状态或输出数据。
        self.value = value
        # 调用 list 获取 self.values，供后续业务分支继续处理。
        self.values = list(values)

    # 业务意图：为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。
    def scalar_one_or_none(self):
        """为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.value

    # 业务意图：为测试场景构造 方法 scalars 所需的输入、状态或替身。
    def scalars(self):
        """为测试场景构造 方法 scalars 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 all 所需的输入、状态或替身。
    def all(self):
        """为测试场景构造 方法 all 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.values


# 业务意图：封装测试场景使用的类型 _Session 状态、数据或协议替身。
class _Session:
    """封装测试场景使用的类型 _Session 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, values=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.values，供后续业务分支继续处理。
        self.values = list(values)
        # 准备 self.added，作为当前流程的中间状态或输出数据。
        self.added = []

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 准备 value，作为当前流程的中间状态或输出数据。
        value = self.values.pop(0) if self.values else None
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _Result(value=value)

    # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
    async def scalar(self, _statement):
        """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.values.pop(0) if self.values else None

    # 业务意图：为测试场景构造 方法 get 所需的输入、状态或替身。
    async def get(self, _model, _identity):
        """为测试场景构造 方法 get 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.values.pop(0) if self.values else None

    # 业务意图：为测试场景构造 方法 add 所需的输入、状态或替身。
    def add(self, value):
        """为测试场景构造 方法 add 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.added.append(value)


# 业务意图：封装测试场景使用的类型 _User 状态、数据或协议替身。
class _User:
    """封装测试场景使用的类型 _User 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, *, password="OldPass1", admin=False, active=True):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.id，作为当前流程的中间状态或输出数据。
        self.id = 1
        # 准备 self.username，作为当前流程的中间状态或输出数据。
        self.username = "user"
        # 准备 self.role，作为当前流程的中间状态或输出数据。
        self.role = "admin" if admin else "employee"
        # 准备 self.enterprise_id，作为当前流程的中间状态或输出数据。
        self.enterprise_id = 7
        self.auth_version = 0
        # 准备 self.email，作为当前流程的中间状态或输出数据。
        self.email = "user@example.com"
        # 准备 self.is_active，作为当前流程的中间状态或输出数据。
        self.is_active = active
        # 准备 self.password，作为当前流程的中间状态或输出数据。
        self.password = password

    # 业务意图：为测试场景构造 方法 check_password 所需的输入、状态或替身。
    def check_password(self, value):
        """为测试场景构造 方法 check_password 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value == self.password

    # 业务意图：为测试场景构造 方法 is_admin 所需的输入、状态或替身。
    def is_admin(self):
        """为测试场景构造 方法 is_admin 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.role == "admin"

    # 业务意图：为测试场景构造 方法 to_dict 所需的输入、状态或替身。
    def to_dict(self):
        """为测试场景构造 方法 to_dict 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"id": self.id, "username": self.username}


# 业务意图：为测试场景构造 方法 _body 所需的输入、状态或替身。
def _body(response):
    """为测试场景构造 方法 _body 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return json.loads(response.body)


# 业务意图：验证 方法 test_password_strength_and_profile 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_password_strength_and_profile() -> None:
    """验证 方法 test_password_strength_and_profile 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert auth._password_error("short") == "USER_PASSWORD_TOO_SHORT"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert auth._password_error("lowercase1") == "USER_PASSWORD_NO_UPPER"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert auth._password_error("UPPERCASE1") == "USER_PASSWORD_NO_LOWER"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert auth._password_error("NoDigitsHere") == "USER_PASSWORD_NO_DIGIT"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert auth._password_error("ValidPass1") is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _body(await auth.profile(_User()))["data"]["username"] == "user"


# 业务意图：验证 方法 test_sso_provider_list_start_and_ticket_branches 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_sso_provider_list_start_and_ticket_branches(monkeypatch: pytest.MonkeyPatch) -> None:
    """验证 方法 test_sso_provider_list_start_and_ticket_branches 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 rows，作为当前流程的中间状态或输出数据。
    rows = [SimpleNamespace(id=1, code="oidc", name="OIDC", provider_type="oidc")]

    # 业务意图：封装测试场景使用的类型 ListSession 状态、数据或协议替身。
    class ListSession(_Session):
        """封装测试场景使用的类型 ListSession 状态、数据或协议替身。"""

        # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
        async def execute(self, _statement):
            """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _Result(values=rows)

    # 调用 list_sso_providers 获取 listed，供后续业务分支继续处理。
    listed = await auth.list_sso_providers(ListSession())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _body(listed)["data"]["providers"][0]["code"] == "oidc"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await auth.start_sso_login(1, _Session([None]))).status_code == 404
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(auth, "get_redis", AsyncMock(return_value=None))
    # 调用 SimpleNamespace 获取 config，供后续业务分支继续处理。
    config = SimpleNamespace(id=1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await auth.start_sso_login(1, _Session([config]))).status_code == 503
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await auth.exchange_sso_ticket("ticket", request(), _Session())).status_code == 503

    # 调用 SimpleNamespace 获取 redis，供后续业务分支继续处理。
    redis = SimpleNamespace(getdel=AsyncMock(return_value=None))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(auth, "get_redis", AsyncMock(return_value=redis))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await auth.exchange_sso_ticket("ticket", request(), _Session())).status_code == 400
    # 调用 AsyncMock 获取 redis.getdel，供后续业务分支继续处理。
    provider = SimpleNamespace(id=1, enterprise_id=7, require_two_factor=True)
    ticket = {"user_id": 1, "provider_id": 1, "auth_version": 0, "require_two_factor": True}
    redis.getdel = AsyncMock(return_value=json.dumps(ticket))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(auth.AuthService, "get_login_access_error", AsyncMock(return_value=None))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        auth.AuthService, "create_login_session", AsyncMock(return_value={"token": "t", "refresh_token": "r"})
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await auth.exchange_sso_ticket("ticket", request(), _Session([provider, _User()]))).status_code == 200


# 业务意图：验证 方法 test_login_matrix 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_login_matrix(monkeypatch: pytest.MonkeyPatch) -> None:
    """验证 方法 test_login_matrix 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(auth, "rate_limit_check", AsyncMock(return_value=False))
    # 调用 login 获取 response，供后续业务分支继续处理。
    response = await auth.login(request(), LoginRequest(username="user", password="password"), _Session())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 429
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(auth, "rate_limit_check", AsyncMock(return_value=True))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await auth.login(request(), LoginRequest(username="user", password="password"), _Session([None]))
    ).status_code == 401
    # 调用 _User 获取 user，供后续业务分支继续处理。
    user = _User(password="password")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(auth.AuthService, "get_login_access_error", AsyncMock(return_value="AUTH_IP_RESTRICTED"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await auth.login(request(), LoginRequest(username="user", password="password"), _Session([user]))
    ).status_code == 403
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(auth.AuthService, "get_login_access_error", AsyncMock(return_value=None))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        auth.AuthService,
        "create_login_session",
        AsyncMock(return_value={"token": "access", "refresh_token": "refresh"}),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await auth.login(request(), LoginRequest(username="user", password="password"), _Session([user]))
    ).status_code == 200
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(auth.AuthService, "record_login_failure", AsyncMock())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await auth.login(request(), LoginRequest(username="user", password="wrong"), _Session([user]))
    ).status_code == 401
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    auth.AuthService.record_login_failure.assert_awaited_once()


# 业务意图：验证 方法 test_logout_change_password_reset_and_refresh 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_logout_change_password_reset_and_refresh(monkeypatch: pytest.MonkeyPatch) -> None:
    """验证 方法 test_logout_change_password_reset_and_refresh 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _User 获取 user，供后续业务分支继续处理。
    user = _User()
    # 准备 now，作为当前流程的中间状态或输出数据。
    now = int(datetime.now(UTC).timestamp()) + 3600
    # 准备 payloads，作为当前流程的中间状态或输出数据。
    payloads = {
        "access": {"jti": "a", "exp": now},
        "refresh": {"jti": "r", "exp": now, "family": "family"},
    }
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(auth, "verify_token", lambda _token, expected_type="access": payloads[expected_type])
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(auth.AuthService, "revoke_session", AsyncMock())
    logout_request = request()
    logout_request.state.verified_session = {"user_id": user.id, "jti": "a", "exp": now, "family": "login"}
    assert (await auth.logout(logout_request, user, _Session())).status_code == 200
    assert auth.AuthService.revoke_session.await_args.kwargs["access"]["family"] == "login"
    assert (
        await auth.change_password(
            request(), ChangePasswordRequest(old_password="wrong", new_password="ValidPass2"), user, _Session()
        )
    ).status_code == 400
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await auth.change_password(
            request(), ChangePasswordRequest(old_password="OldPass1", new_password="noupper12"), user, _Session()
        )
    ).status_code == 400
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(auth.AuthService, "change_password_and_revoke_tokens", AsyncMock())
    # 调用 request 获取 changed_request，供后续业务分支继续处理。
    changed_request = request()
    # 准备 changed_request.scope['headers']，作为当前流程的中间状态或输出数据。
    changed_request.scope["headers"] = [(b"authorization", b"Bearer access")]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await auth.change_password(
            changed_request,
            ChangePasswordRequest(old_password="OldPass1", new_password="ValidPass2"),
            user,
            _Session(),
        )
    ).status_code == 200

    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await auth.reset_lock(ResetLockRequest(user_id=1), user, _Session())).status_code == 403
    # 调用 _User 获取 admin，供后续业务分支继续处理。
    admin = _User(admin=True)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(auth.AuthService, "reset_lock", AsyncMock())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await auth.reset_lock(ResetLockRequest(user_id=1), admin, _Session([None]))).status_code == 404
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await auth.reset_lock(ResetLockRequest(user_id=1), admin, _Session([user]))).status_code == 200

    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await auth.refresh_token(request(), {}, _Session())).status_code == 400
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(auth.AuthService, "rotate_refresh_token", AsyncMock(return_value=None))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await auth.refresh_token(request(), {"refresh_token": "bad"}, _Session())).status_code == 401
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(auth, "verify_token", lambda _token, **_kwargs: {"user_id": user.id})
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(auth.AuthService, "get_management_ip_access_error", AsyncMock(return_value=None))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(auth.AuthService, "rotate_refresh_token", AsyncMock(return_value={"token": "new"}))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await auth.refresh_token(
            request(), {"refresh_token": "good"}, _Session([user, SimpleNamespace(is_active=True)])
        )
    ).status_code == 200
