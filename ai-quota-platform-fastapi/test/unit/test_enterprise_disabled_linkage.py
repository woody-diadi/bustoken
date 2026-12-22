"""Disabled-enterprise linkage tests.

A disabled enterprise must stop costing money and emitting external traffic:
proxy API keys, subscription billing, quota cycles and every scheduled worker
pass must skip its data.
"""

# 模块说明：实现 test_enterprise_disabled_linkage 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime 依赖，使 test_enterprise_disabled_linkage 使用标准接口完成其职责
from datetime import datetime

# 装配 hashlib 依赖，使 test_enterprise_disabled_linkage 使用标准接口完成其职责
import hashlib

# 装配 hmac 依赖，使 test_enterprise_disabled_linkage 使用标准接口完成其职责
import hmac

# 装配 json 依赖，使 test_enterprise_disabled_linkage 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_enterprise_disabled_linkage 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_enterprise_disabled_linkage 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.alerting.runtime，避免在本模块复制其规则
from app.domains.alerting.runtime import run_enterprise_alerting_pass

# 复用真实实现 app.domains.background_runtime，避免在本模块复制其规则
from app.domains.background_runtime import (
    run_export_schedule_pass,
)

# 复用真实实现 app.domains.costing.lifecycle，避免在本模块复制其规则
from app.domains.costing.lifecycle import SqlAlchemySubscriptionLifecycle

# 复用真实实现 app.domains.governance.reset_runtime，避免在本模块复制其规则
from app.domains.governance.reset_runtime import _due_cycle_policies

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import auth as auth_api

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.platform.services.auth_service，避免在本模块复制其规则
from app.domains.platform.services.auth_service import AuthService

# 复用真实实现 app.domains.runtime，避免在本模块复制其规则
from app.domains.runtime import AccessKeyAuthenticator, DomainRuntimeError

# 复用真实实现 app.domains.supply.quota_runtime，避免在本模块复制其规则
from app.domains.supply.quota_runtime import worker as quota_worker_module

# 复用真实实现 app.domains.supply.quota_runtime.worker，避免在本模块复制其规则
from app.domains.supply.quota_runtime.worker import run_account_quota_poll_pass

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import request as _request


# 业务意图：Captures statements; every query returns empty rows.
class _StatementSession:
    """Captures statements; every query returns empty rows."""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.statements，作为当前流程的中间状态或输出数据。
        self.statements = []
        # 准备 self.commits，作为当前流程的中间状态或输出数据。
        self.commits = 0

    # 业务意图：为测试场景构造 方法 __aenter__ 所需的输入、状态或替身。
    async def __aenter__(self):
        """为测试场景构造 方法 __aenter__ 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 __aexit__ 所需的输入、状态或替身。
    async def __aexit__(self, *exc):
        """为测试场景构造 方法 __aexit__ 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.statements.append(statement)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SimpleNamespace(
            scalars=lambda: SimpleNamespace(all=lambda: []),
            all=lambda: [],
        )

    # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
    async def scalars(self, statement):
        return (await self.execute(statement)).scalars()

    async def scalar(self, statement):
        """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.statements.append(statement)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 业务意图：为测试场景构造 方法 commit 所需的输入、状态或替身。
    async def commit(self):
        """为测试场景构造 方法 commit 所需的输入、状态或替身。"""
        # 准备 self.commits，作为当前流程的中间状态或输出数据。
        self.commits += 1

    # 业务意图：为测试场景构造 方法 rollback 所需的输入、状态或替身。
    async def rollback(self):
        """为测试场景构造 方法 rollback 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 业务意图：为测试场景构造 方法 refresh 所需的输入、状态或替身。
    async def refresh(self, model):
        """为测试场景构造 方法 refresh 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None


# 业务意图：封装测试场景使用的类型 _StatusSession 状态、数据或协议替身。
class _StatusSession(_StatementSession):
    """封装测试场景使用的类型 _StatusSession 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, row):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__()
        # 准备 self.row，作为当前流程的中间状态或输出数据。
        self.row = row

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.statements.append(statement)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SimpleNamespace(first=lambda: self.row)


# 业务意图：为测试场景构造 方法 _assert_filters_disabled_enterprises 所需的输入、状态或替身。
def _assert_filters_disabled_enterprises(statement) -> None:
    """为测试场景构造 方法 _assert_filters_disabled_enterprises 所需的输入、状态或替身。"""
    # 调用 str 获取 sql，供后续业务分支继续处理。
    sql = str(statement)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "enterprises" in sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "is_active" in sql


# 业务意图：为测试场景构造 方法 _assert_filters_disabled_providers 所需的输入、状态或替身。
def _assert_filters_disabled_providers(statement) -> None:
    """为测试场景构造 方法 _assert_filters_disabled_providers 所需的输入、状态或替身。"""
    # 调用 str 获取 sql，供后续业务分支继续处理。
    sql = str(statement)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "providers" in sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "providers.status" in sql


# 业务意图：为测试场景构造 方法 _assert_filters_disabled_accounts 所需的输入、状态或替身。
def _assert_filters_disabled_accounts(statement) -> None:
    """为测试场景构造 方法 _assert_filters_disabled_accounts 所需的输入、状态或替身。"""
    # 调用 str 获取 sql，供后续业务分支继续处理。
    sql = str(statement)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "provider_accounts.manual_status" in sql


# 业务意图：为测试场景构造 方法 _raw_key 所需的输入、状态或替身。
def _raw_key() -> bytes:
    """为测试场景构造 方法 _raw_key 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return b"k" * 32


# 业务意图：为测试场景构造 方法 _key 所需的输入、状态或替身。
def _key() -> SimpleNamespace:
    """为测试场景构造 方法 _key 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(
        key_prefix=_raw_key()[:16],
        status="active",
        expires_at=None,
        pepper_key_id="pepper-1",
        key_hash=hmac.new(b"pepper-1", b"", hashlib.sha256).digest(),
        owner_user_id=9,
        enterprise_id=7,
        scope_type="department",
        department_id=3,
        project_id=None,
        allowed_client_types=None,
    )


# 业务意图：封装测试场景使用的类型 _Keyring 状态、数据或协议替身。
class _Keyring:
    """封装测试场景使用的类型 _Keyring 状态、数据或协议替身。"""

    # 业务意图：为测试场景构造 方法 digest 所需的输入、状态或替身。
    def digest(self, raw_key: str, *, key_id: str) -> bytes:
        """为测试场景构造 方法 digest 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return hmac.new(key_id.encode(), b"", hashlib.sha256).digest()


# 业务意图：封装测试场景使用的类型 _AuthSession 状态、数据或协议替身。
class _AuthSession:
    """封装测试场景使用的类型 _AuthSession 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, results=(), gets=None):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.results，供后续业务分支继续处理。
        self.results = list(results)
        # 调用 dict 获取 self.gets，供后续业务分支继续处理。
        self.gets = dict(gets or {})

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.results.pop(0) if self.results else Result()

    # 业务意图：为测试场景构造 方法 get 所需的输入、状态或替身。
    async def get(self, model, identity):
        """为测试场景构造 方法 get 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.gets.get((model, identity)) or self.gets.get(identity)


# 业务意图：为测试场景构造 方法 _user 所需的输入、状态或替身。
def _user() -> SimpleNamespace:
    """为测试场景构造 方法 _user 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(id=9, enterprise_id=7, is_active=True)


# ----------------------------------------------------------------------
# C1: login / SSO / refresh must reject disabled enterprises
# ----------------------------------------------------------------------


class _LoginSession:
    """封装测试场景使用的类型 _LoginSession 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, user, enterprise):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.user，作为当前流程的中间状态或输出数据。
        self.user = user
        # 准备 self.enterprise，作为当前流程的中间状态或输出数据。
        self.enterprise = enterprise

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Result([self.user])

    # 业务意图：为测试场景构造 方法 get 所需的输入、状态或替身。
    async def get(self, model, identity):
        """为测试场景构造 方法 get 所需的输入、状态或替身。"""
        # 根据 model is Enterprise 选择对应业务分支。
        if model is Enterprise:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self.enterprise
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.user


# 业务意图：为测试场景构造 方法 _login_user 所需的输入、状态或替身。
def _login_user():
    """为测试场景构造 方法 _login_user 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(
        id=9,
        enterprise_id=7,
        is_active=True,
        is_locked=lambda: False,
        is_admin=lambda: False,
    )


# 业务意图：为测试场景构造 方法 _allow_rate_limit 所需的输入、状态或替身。
async def _allow_rate_limit(*_args, **_kwargs):
    """为测试场景构造 方法 _allow_rate_limit 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return True


# 业务意图：为测试场景构造 方法 _check_ip_passed 所需的输入、状态或替身。
async def _check_ip_passed(*_args, **_kwargs):
    """为测试场景构造 方法 _check_ip_passed 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {"passed": True}


# 业务意图：验证 方法 test_login_access_error_rejects_disabled_enterprise 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_login_access_error_rejects_disabled_enterprise() -> None:
    """验证 方法 test_login_access_error_rejects_disabled_enterprise 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _LoginSession 获取 session，供后续业务分支继续处理。
    session = _LoginSession(_login_user(), SimpleNamespace(is_active=False))
    # 调用 get_login_access_error 获取 error_key，供后续业务分支继续处理。
    error_key = await AuthService.get_login_access_error(session, _login_user(), "1.2.3.4")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error_key == "ENTERPRISE_DISABLED"


# 业务意图：验证 方法 test_login_access_error_allows_active_enterprise 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_login_access_error_allows_active_enterprise(monkeypatch) -> None:
    """验证 方法 test_login_access_error_allows_active_enterprise 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        "app.domains.platform.services.security_service.SecurityService.check_ip_whitelist",
        _check_ip_passed,
    )
    # 调用 _LoginSession 获取 session，供后续业务分支继续处理。
    session = _LoginSession(_login_user(), SimpleNamespace(is_active=True))
    # 调用 get_login_access_error 获取 error_key，供后续业务分支继续处理。
    error_key = await AuthService.get_login_access_error(session, _login_user(), "1.2.3.4")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error_key is None


# 业务意图：验证 方法 test_login_endpoint_rejects_disabled_enterprise 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_login_endpoint_rejects_disabled_enterprise(monkeypatch) -> None:
    """验证 方法 test_login_endpoint_rejects_disabled_enterprise 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(auth_api, "rate_limit_check", _allow_rate_limit)

    # 复用真实实现 app.domains.platform.schemas.auth，避免在本模块复制其规则
    from app.domains.platform.schemas.auth import LoginRequest

    # 调用 login 获取 response，供后续业务分支继续处理。
    response = await auth_api.login(
        _request(),
        LoginRequest(username="user", password="secret"),
        _LoginSession(_login_user(), SimpleNamespace(is_active=False)),
    )
    # 调用 loads 获取 body，供后续业务分支继续处理。
    body = json.loads(response.body)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert body["code"] == 401
    # 保证内部不变量成立，避免无效状态继续传播。
    assert body["data"]["error_code"] == "ENTERPRISE_DISABLED"


# 业务意图：验证 方法 test_refresh_endpoint_rejects_disabled_enterprise 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_refresh_endpoint_rejects_disabled_enterprise(monkeypatch) -> None:
    """验证 方法 test_refresh_endpoint_rejects_disabled_enterprise 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(auth_api, "verify_token", lambda _token, **kwargs: {"user_id": 9})
    # 调用 refresh_token 获取 response，供后续业务分支继续处理。
    response = await auth_api.refresh_token(
        _request(),
        {"refresh_token": "stale-token"},
        _LoginSession(_login_user(), SimpleNamespace(is_active=False)),
    )
    # 调用 loads 获取 body，供后续业务分支继续处理。
    body = json.loads(response.body)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert body["code"] == 401
    # 保证内部不变量成立，避免无效状态继续传播。
    assert body["data"]["error_code"] == "ENTERPRISE_DISABLED"


# ----------------------------------------------------------------------
# A1: proxy channel — AccessKeyAuthenticator must reject disabled enterprises
# ----------------------------------------------------------------------


@pytest.mark.asyncio
async def test_access_key_authenticator_rejects_disabled_enterprise() -> None:
    """验证 方法 test_access_key_authenticator_rejects_disabled_enterprise 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _key 获取 key，供后续业务分支继续处理。
    key = _key()
    # 调用 _AuthSession 获取 session，供后续业务分支继续处理。
    session = _AuthSession(
        results=(Result([(key, _user(), SimpleNamespace(is_active=False))]),),
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(DomainRuntimeError) as exc:
        # 调用 authenticate 完成当前阶段的外部交互或状态处理。
        await AccessKeyAuthenticator(_Keyring()).authenticate(session, str(_raw_key()))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert exc.value.code == "enterprise_disabled"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert exc.value.status_code == 401


# 业务意图：验证 方法 test_access_key_authenticator_accepts_active_enterprise 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_access_key_authenticator_accepts_active_enterprise() -> None:
    """验证 方法 test_access_key_authenticator_accepts_active_enterprise 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _key 获取 key，供后续业务分支继续处理。
    key = _key()
    # 调用 _AuthSession 获取 session，供后续业务分支继续处理。
    session = _AuthSession(
        results=(Result([(key, _user(), SimpleNamespace(is_active=True))]),),
    )
    # 调用 authenticate 获取 authenticated，供后续业务分支继续处理。
    authenticated = await AccessKeyAuthenticator(_Keyring()).authenticate(session, str(_raw_key()))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert authenticated.key is key


# ----------------------------------------------------------------------
# A2: subscription billing must skip disabled enterprises
# ----------------------------------------------------------------------


@pytest.mark.asyncio
async def test_due_schedules_filters_disabled_enterprises() -> None:
    """验证 方法 test_due_schedules_filters_disabled_enterprises 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _StatementSession 获取 session，供后续业务分支继续处理。
    session = _StatementSession()
    # 调用 SqlAlchemySubscriptionLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = SqlAlchemySubscriptionLifecycle(
        lambda: session,
        late_arrival_grace_seconds=0,
    )
    # 调用 due_schedules 获取 schedules，供后续业务分支继续处理。
    schedules = await lifecycle.due_schedules(through=datetime.now().astimezone())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert schedules == ()
    # 调用 _assert_filters_disabled_enterprises 完成当前阶段的外部交互或状态处理。
    _assert_filters_disabled_enterprises(session.statements[0])


# 业务意图：封装测试场景使用的类型 _AppendContext 状态、数据或协议替身。
class _AppendContext:
    """封装测试场景使用的类型 _AppendContext 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, session):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.session，作为当前流程的中间状态或输出数据。
        self.session = session

    # 业务意图：为测试场景构造 方法 __aenter__ 所需的输入、状态或替身。
    async def __aenter__(self):
        """为测试场景构造 方法 __aenter__ 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.session

    # 业务意图：为测试场景构造 方法 __aexit__ 所需的输入、状态或替身。
    async def __aexit__(self, *exc):
        """为测试场景构造 方法 __aexit__ 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False


# 业务意图：封装测试场景使用的类型 _AppendSession 状态、数据或协议替身。
class _AppendSession:
    """封装测试场景使用的类型 _AppendSession 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, version, enterprise):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.version，作为当前流程的中间状态或输出数据。
        self.version = version
        # 准备 self.enterprise，作为当前流程的中间状态或输出数据。
        self.enterprise = enterprise

    # 业务意图：为测试场景构造 方法 __aenter__ 所需的输入、状态或替身。
    async def __aenter__(self):
        """为测试场景构造 方法 __aenter__ 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 __aexit__ 所需的输入、状态或替身。
    async def __aexit__(self, *exc):
        """为测试场景构造 方法 __aexit__ 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False

    # 业务意图：为测试场景构造 方法 begin 所需的输入、状态或替身。
    def begin(self):
        """为测试场景构造 方法 begin 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _AppendContext(self)

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SimpleNamespace(scalar_one_or_none=lambda: self.version)

    # 业务意图：为测试场景构造 方法 get 所需的输入、状态或替身。
    async def get(self, model, identity):
        """为测试场景构造 方法 get 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.enterprise


# 业务意图：验证 方法 test_append_cycles_skips_disabled_enterprise 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_append_cycles_skips_disabled_enterprise() -> None:
    """验证 方法 test_append_cycles_skips_disabled_enterprise 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 version，供后续业务分支继续处理。
    version = SimpleNamespace(
        id=1,
        status="active",
        cost_mode="subscription",
        enterprise_id=7,
    )
    # 调用 SimpleNamespace 获取 schedule，供后续业务分支继续处理。
    schedule = SimpleNamespace(cost_version_id=1)
    # 调用 SqlAlchemySubscriptionLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = SqlAlchemySubscriptionLifecycle(
        lambda: _AppendSession(version, SimpleNamespace(is_active=False)),
        late_arrival_grace_seconds=0,
    )
    # 调用 append_cycles 获取 created，供后续业务分支继续处理。
    created = await lifecycle.append_cycles(schedule, ())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert created == 0


# ----------------------------------------------------------------------
# A3: quota cycle settlement must skip disabled enterprises
# ----------------------------------------------------------------------


@pytest.mark.asyncio
async def test_due_cycle_policies_filters_disabled_enterprises() -> None:
    """验证 方法 test_due_cycle_policies_filters_disabled_enterprises 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _StatementSession 获取 session，供后续业务分支继续处理。
    session = _StatementSession()
    # 调用 _due_cycle_policies 获取 policies，供后续业务分支继续处理。
    policies = await _due_cycle_policies(session, datetime.now())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert policies == []
    # 调用 _assert_filters_disabled_enterprises 完成当前阶段的外部交互或状态处理。
    _assert_filters_disabled_enterprises(session.statements[0])


# ----------------------------------------------------------------------
# B: scheduled workers must skip disabled enterprises
# ----------------------------------------------------------------------


@pytest.mark.asyncio
async def test_account_quota_poll_pass_filters_disabled_enterprises(monkeypatch) -> None:
    """验证 方法 test_account_quota_poll_pass_filters_disabled_enterprises 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _StatementSession 获取 session，供后续业务分支继续处理。
    session = _StatementSession()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(quota_worker_module, "async_session", lambda: session)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await run_account_quota_poll_pass() == 0
    # 调用 _assert_filters_disabled_enterprises 完成当前阶段的外部交互或状态处理。
    _assert_filters_disabled_enterprises(session.statements[0])
    # 调用 _assert_filters_disabled_providers 完成当前阶段的外部交互或状态处理。
    _assert_filters_disabled_providers(session.statements[0])


# 业务意图：验证 方法 test_enterprise_alerting_pass_filters_disabled_enterprises 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_enterprise_alerting_pass_filters_disabled_enterprises(monkeypatch) -> None:
    """验证 方法 test_enterprise_alerting_pass_filters_disabled_enterprises 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _StatementSession 获取 session，供后续业务分支继续处理。
    session = _StatementSession()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr("app.domains.alerting.runtime.async_session", lambda: session)
    # 调用 run_enterprise_alerting_pass 获取 result，供后续业务分支继续处理。
    result = await run_enterprise_alerting_pass()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["policies"] == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["evaluated"] == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["skipped"] == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["failed"] == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["opened"] == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["emails_sent"] == 0
    # 调用 _assert_filters_disabled_enterprises 完成当前阶段的外部交互或状态处理。
    assert "delivery_test" in str(session.statements[0])
    _assert_filters_disabled_enterprises(session.statements[1])


# 业务意图：验证 方法 test_export_schedule_pass_filters_disabled_enterprises 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_export_schedule_pass_filters_disabled_enterprises(monkeypatch) -> None:
    """验证 方法 test_export_schedule_pass_filters_disabled_enterprises 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _StatementSession 获取 session，供后续业务分支继续处理。
    session = _StatementSession()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr("app.domains.background_runtime.async_session", lambda: session)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await run_export_schedule_pass() == 0
    # 调用 _assert_filters_disabled_enterprises 完成当前阶段的外部交互或状态处理。
    _assert_filters_disabled_enterprises(session.statements[0])
