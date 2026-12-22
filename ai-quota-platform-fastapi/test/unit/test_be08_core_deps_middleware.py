"""覆盖测试模块 test be08 core deps middleware 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_core_deps_middleware 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 SimpleNamespace 依赖，使 test_be08_core_deps_middleware 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_be08_core_deps_middleware 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import HTTPException

# 装配 pytest 依赖，使 test_be08_core_deps_middleware 使用标准接口完成其职责
import pytest

# 装配 Request 依赖，使 test_be08_core_deps_middleware 使用标准接口完成其职责
from starlette.requests import Request

# 装配 JSONResponse 依赖，使 test_be08_core_deps_middleware 使用标准接口完成其职责
from starlette.responses import JSONResponse

# 追踪现在直接覆盖 ASGI 生命周期，测试通过真实响应事件检查响应头。
from starlette.types import Receive, Scope, Send

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import deps

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import (
    GlobalRateLimitMiddleware,
    HTTPSRedirectMiddleware,
    LanguageMiddleware,
    OperationCommentMiddleware,
    RequestLogMiddleware,
    SecurityHeadersMiddleware,
    TraceMiddleware,
)

# 复用真实实现 test.support.asgi_middleware，避免在本模块复制其规则
from test.support.asgi_middleware import dispatch


# 业务意图：封装测试场景使用的类型 _Result 状态、数据或协议替身。
class _Result:
    """封装测试场景使用的类型 _Result 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, value=None):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.value，作为当前流程的中间状态或输出数据。
        self.value = value

    # 业务意图：为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。
    def scalar_one_or_none(self):
        """为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.value


# 业务意图：封装测试场景使用的类型 _Session 状态、数据或协议替身。
class _Session:
    """封装测试场景使用的类型 _Session 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, values=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.values，供后续业务分支继续处理。
        self.values = list(values)

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _Result(self.values.pop(0))


# 业务意图：为测试场景构造 方法 _request 所需的输入、状态或替身。
def _request(
    path="/api/v1/test",
    *,
    method="GET",
    headers=(),
    scheme="https",
    route_name="",
    query=b"",
    body=b"",
):
    """为测试场景构造 方法 _request 所需的输入、状态或替身。"""
    # 准备 sent，作为当前流程的中间状态或输出数据。
    sent = False

    # 业务意图：为测试场景构造 方法 receive 所需的输入、状态或替身。
    async def receive():
        """为测试场景构造 方法 receive 所需的输入、状态或替身。"""
        # 明确当前作用域对外部状态的读写边界。
        nonlocal sent
        # 根据 sent 选择对应业务分支。
        if sent:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return {"type": "http.disconnect"}
        # 准备 sent，作为当前流程的中间状态或输出数据。
        sent = True
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"type": "http.request", "body": body, "more_body": False}

    # 准备 scope，作为当前流程的中间状态或输出数据。
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": method,
        "scheme": scheme,
        "path": path,
        "raw_path": path.encode(),
        "query_string": query,
        "headers": [(k.lower().encode(), v.encode()) for k, v in headers],
        "client": ("198.51.100.10", 1234),
        "server": ("example.test", 443),
        "route": SimpleNamespace(name=route_name, path=path),
    }
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return Request(scope, receive)


# 业务意图：封装测试场景使用的类型 _User 状态、数据或协议替身。
class _User:
    """封装测试场景使用的类型 _User 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, role="admin", *, enterprise_id=None, active=True):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.id，作为当前流程的中间状态或输出数据。
        self.id = 1
        # 准备 self.username，作为当前流程的中间状态或输出数据。
        self.username = "user"
        # 准备 self.role，作为当前流程的中间状态或输出数据。
        self.role = role
        # 准备 self.enterprise_id，作为当前流程的中间状态或输出数据。
        self.enterprise_id = enterprise_id
        # 准备 self.is_active，作为当前流程的中间状态或输出数据。
        self.is_active = active
        self.auth_version = 0
        # 准备 self.preferred_language，作为当前流程的中间状态或输出数据。
        self.preferred_language = None

    # 业务意图：为测试场景构造 方法 is_admin 所需的输入、状态或替身。
    def is_admin(self):
        """为测试场景构造 方法 is_admin 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.role == "admin"

    # 业务意图：为测试场景构造 方法 is_enterprise_owner 所需的输入、状态或替身。
    def is_enterprise_owner(self):
        """为测试场景构造 方法 is_enterprise_owner 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.role == "enterprise_owner"

    # 业务意图：为测试场景构造 方法 is_finance_admin 所需的输入、状态或替身。
    def is_finance_admin(self):
        """为测试场景构造 方法 is_finance_admin 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.role == "finance_admin"

    # 业务意图：为测试场景构造 方法 is_operations_admin 所需的输入、状态或替身。
    def is_operations_admin(self):
        """为测试场景构造 方法 is_operations_admin 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.role == "operations_admin"

    # 业务意图：为测试场景构造 方法 is_department_admin 所需的输入、状态或替身。
    def is_department_admin(self):
        """为测试场景构造 方法 is_department_admin 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.role == "department_admin"

    # 业务意图：为测试场景构造 方法 is_project_manager 所需的输入、状态或替身。
    def is_project_manager(self):
        """为测试场景构造 方法 is_project_manager 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.role == "project_manager"

    # 业务意图：为测试场景构造 方法 is_employee 所需的输入、状态或替身。
    def is_employee(self):
        """为测试场景构造 方法 is_employee 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.role == "employee"


# 业务意图：验证 方法 test_role_dependencies_and_decorator_matrix 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_role_dependencies_and_decorator_matrix() -> None:
    """验证 方法 test_role_dependencies_and_decorator_matrix 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _User 获取 admin，供后续业务分支继续处理。
    admin = _User()
    # 调用 _User 获取 employee，供后续业务分支继续处理。
    employee = _User("employee")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await deps.get_current_admin_user(admin) is admin
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await deps.require_admin(admin) is admin
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await deps.require_enterprise_owner(_User("enterprise_owner"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await deps.require_admin_or_enterprise_owner(admin)
    # 遍历 [(deps.get_current_admin_user, employee), (deps.require_admin, employee…，逐项执行当前集合的处理逻辑。
    for function, user in [
        (deps.get_current_admin_user, employee),
        (deps.require_admin, employee),
        (deps.require_enterprise_owner, employee),
        (deps.require_admin_or_enterprise_owner, employee),
    ]:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(HTTPException):
            # 调用 function 完成当前阶段的外部交互或状态处理。
            await function(user)

    # 调用 require_role 获取 checker，供后续业务分支继续处理。
    checker = await deps.require_role("employee")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await checker(employee) is employee
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(HTTPException):
        # 调用 checker 完成当前阶段的外部交互或状态处理。
        await checker(admin)

    # 业务意图：为测试场景构造 方法 protected 所需的输入、状态或替身。
    @deps.require_roles("admin", "finance_admin")
    async def protected(*, current_user):
        """为测试场景构造 方法 protected 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return current_user.role

    # 保证内部不变量成立，避免无效状态继续传播。
    assert await protected(current_user=admin) == "admin"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(HTTPException):
        # 调用 protected 完成当前阶段的外部交互或状态处理。
        await protected(current_user=employee)


# 业务意图：验证 方法 test_get_current_user_error_and_success_pipeline 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_get_current_user_error_and_success_pipeline(monkeypatch: pytest.MonkeyPatch) -> None:
    """验证 方法 test_get_current_user_error_and_success_pipeline 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _request 获取 request，供后续业务分支继续处理。
    request = _request(route_name="profile")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(HTTPException, match="AUTH_TOKEN_MISSING"):
        # 调用 get_current_user 完成当前阶段的外部交互或状态处理。
        await deps.get_current_user(request, None, _Session())
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(deps, "verify_token", lambda _token: None)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(HTTPException, match="AUTH_TOKEN_INVALID"):
        # 调用 get_current_user 完成当前阶段的外部交互或状态处理。
        await deps.get_current_user(request, "Bearer bad", _Session())

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(deps, "verify_token", lambda _token: {"jti": "jti", "user_id": 1, "role": "admin", "auth_version": 0})
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(deps, "is_token_blacklisted", AsyncMock(return_value=True))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(HTTPException, match="AUTH_TOKEN_EXPIRED"):
        # 调用 get_current_user 完成当前阶段的外部交互或状态处理。
        await deps.get_current_user(request, "Bearer token", _Session())
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(deps, "is_token_blacklisted", AsyncMock(return_value=False))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(HTTPException, match="USER_NOT_FOUND"):
        # 调用 get_current_user 完成当前阶段的外部交互或状态处理。
        await deps.get_current_user(request, "Bearer token", _Session([None]))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(HTTPException, match="AUTH_USER_DISABLED"):
        # 调用 get_current_user 完成当前阶段的外部交互或状态处理。
        await deps.get_current_user(request, "Bearer token", _Session([_User(active=False)]))

    # 调用 _User 获取 user，供后续业务分支继续处理。
    user = _User("employee", enterprise_id=7)
    # 调用 SimpleNamespace 获取 disabled_enterprise，供后续业务分支继续处理。
    disabled_enterprise = SimpleNamespace(is_active=False)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(HTTPException, match="ENTERPRISE_DISABLED"):
        # 调用 get_current_user 完成当前阶段的外部交互或状态处理。
        await deps.get_current_user(request, "Bearer token", _Session([user, disabled_enterprise]))

    # 复用真实实现 app.domains.platform，避免在本模块复制其规则
    from app.domains.platform import permission_catalog

    # 复用真实实现 app.domains.platform.services.security_service，避免在本模块复制其规则
    from app.domains.platform.services.security_service import SecurityService

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(permission_catalog, "can_access_function", lambda *_a: True)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(SecurityService, "check_ip_whitelist", AsyncMock(return_value={"passed": True}))
    # 调用 SimpleNamespace 获取 active_enterprise，供后续业务分支继续处理。
    active_enterprise = SimpleNamespace(is_active=True)
    # 调用 get_current_user 获取 result，供后续业务分支继续处理。
    result = await deps.get_current_user(request, "Bearer token", _Session([user, active_enterprise]))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result is user
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(permission_catalog, "can_access_function", lambda *_a: False)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(HTTPException, match="AUTH_PERMISSION_DENIED"):
        # 调用 get_current_user 完成当前阶段的外部交互或状态处理。
        await deps.get_current_user(request, "Bearer token", _Session([user, active_enterprise]))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(permission_catalog, "can_access_function", lambda *_a: True)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(SecurityService, "check_ip_whitelist", AsyncMock(return_value={"passed": False}))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(HTTPException, match="AUTH_IP_RESTRICTED"):
        # 调用 get_current_user 完成当前阶段的外部交互或状态处理。
        await deps.get_current_user(request, "Bearer token", _Session([user, active_enterprise]))


# 业务意图：验证 方法 test_request_language_precedence 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_request_language_precedence() -> None:
    """验证 方法 test_request_language_precedence 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert deps.get_request_language(_request(query=b"lang=en")) == "en"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert deps.get_request_language(_request(headers=(("Accept-Language", "en"),))) == "en"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert deps.get_request_language(_request())
    # 调用 _User 获取 user，供后续业务分支继续处理。
    user = _User()
    # 准备 user.preferred_language，作为当前流程的中间状态或输出数据。
    user.preferred_language = "en"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await deps.get_current_user_language(_request(), user) == "en"


# 业务意图：为测试场景构造 方法 _next 所需的输入、状态或替身。
async def _next(_request):
    """为测试场景构造 方法 _next 所需的输入、状态或替身。"""
    # 调用 JSONResponse 获取 response，供后续业务分支继续处理。
    response = JSONResponse({"ok": True})
    # 准备 response.headers['Server']，作为当前流程的中间状态或输出数据。
    response.headers["Server"] = "test"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return response


# 业务意图：验证 方法 test_language_https_security_trace_and_log_middlewares 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_language_https_security_trace_and_log_middlewares() -> None:
    """验证 方法 test_language_https_security_trace_and_log_middlewares 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 app，供后续业务分支继续处理。
    # 调用 dispatch 获取 response，供后续业务分支继续处理。
    response = await dispatch(LanguageMiddleware, _request(query=b"lang=en-US"), _next)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 调用 dispatch 完成当前阶段的外部交互或状态处理。
    await dispatch(LanguageMiddleware, _request(headers=(("Accept-Language", "en"),)), _next)
    # 调用 dispatch 完成当前阶段的外部交互或状态处理。
    await dispatch(LanguageMiddleware, _request(), _next)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await dispatch(HTTPSRedirectMiddleware, _request(scheme="https"), _next)).status_code == 200
    # 调用 dispatch 获取 redirected，供后续业务分支继续处理。
    redirected = await dispatch(HTTPSRedirectMiddleware, _request(scheme="http"), _next)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert redirected.status_code == 301 and redirected.headers["location"].startswith("https://")

    # 调用 dispatch 获取 secure，供后续业务分支继续处理。
    secure = await dispatch(SecurityHeadersMiddleware, _request(), _next)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert secure.headers["X-Frame-Options"] == "DENY" and "server" not in secure.headers

    async def trace_app(scope: Scope, receive: Receive, send: Send) -> None:
        """Return a real ASGI response through the outer trace wrapper."""
        # 不依赖 BaseHTTPMiddleware.dispatch，覆盖实际发送响应头的时机。
        await JSONResponse({})(scope, receive, send)

    # 为 language_https_security_trace_and_log_middlewares 准备 traced_send 场景数据
    traced_send = AsyncMock()
    # 为 language_https_security_trace_and_log_middlewares 准备 traced_scope 场景数据
    traced_scope = _request(headers=(("X-Trace-ID", "trace-1"),)).scope
    # 等待 TraceMiddleware(…) 完成 test_language_https_security_trace_and_log_middlewares 此阶段的边界操作
    await TraceMiddleware(trace_app)(traced_scope, AsyncMock(), traced_send)
    # 核对 dict、traced_send.await_args_list[索引].args、traced_send.await_args… 满足 language_https_security_trace_and_log_mid…
    assert dict(traced_send.await_args_list[0].args[0]["headers"])[b"x-trace-id"] == b"trace-1"
    # 调用 _request 获取 logged_request，供后续业务分支继续处理。
    logged_request = _request(headers=(("user-agent", "agent"),))
    # 调用 dispatch 完成当前阶段的外部交互或状态处理。
    await dispatch(RequestLogMiddleware, logged_request, _next)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert logged_request.state.response_status == 200


# 业务意图：验证 方法 test_rate_limit_and_operation_comment 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_rate_limit_and_operation_comment(monkeypatch: pytest.MonkeyPatch) -> None:
    """验证 方法 test_rate_limit_and_operation_comment 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 app，供后续业务分支继续处理。
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await dispatch(GlobalRateLimitMiddleware, _request(path="/docs"), _next)).status_code == 200

    # 复用真实实现 app.utils，避免在本模块复制其规则
    from app.utils import redis_client

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(redis_client, "rate_limit_check", AsyncMock(return_value=True))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await dispatch(GlobalRateLimitMiddleware, _request(), _next)).status_code == 200
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(redis_client, "rate_limit_check", AsyncMock(return_value=False))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await dispatch(GlobalRateLimitMiddleware, _request(), _next)).status_code == 429

    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await dispatch(OperationCommentMiddleware, _request(method="GET"), _next)).status_code == 200
    # 调用 dispatch 获取 missing，供后续业务分支继续处理。
    missing = await dispatch(OperationCommentMiddleware, _request(method="POST", body=b"{}"), _next)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert missing.status_code == 400
    # 调用 dispatch 获取 valid，供后续业务分支继续处理。
    valid = await dispatch(OperationCommentMiddleware, _request(method="POST", body=b'{"comment":"approved"}'), _next)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert valid.status_code == 200
    # 调用 _request 获取 header_valid，供后续业务分支继续处理。
    header_valid = _request(
        method="POST",
        headers=(("X-Operation-Comment", "create user"),),
        body=b"{}",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await dispatch(OperationCommentMiddleware, header_valid, _next)).status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert header_valid.state.operation_comment == "create user"
    # 调用 dispatch 获取 excluded，供后续业务分支继续处理。
    excluded = await dispatch(
        OperationCommentMiddleware, _request(path="/api/v1/auth/login", method="POST", body=b"{}"), _next
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert excluded.status_code == 200
