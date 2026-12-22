"""
FastAPI 依赖注入模块 - 认证与权限校验。

该模块提供了一系列 FastAPI 依赖函数，用于在路由处理函数执行前完成用户
身份认证、角色权限校验和 API Key 验证。通过 FastAPI 的 Depends 机制
声明式地将这些校验逻辑注入到路由中，简化路由函数的实现。

主要依赖：
    - get_current_user: 从 JWT Token 解析当前登录用户（含企业状态检查 + IP 白名单检查）
    - get_current_admin_user: 验证当前用户为管理员
    - require_admin / require_enterprise_owner: 角色权限校验
    - require_roles: 角色权限检查装饰器

安全检查流程（get_current_user）：
    1. JWT 解析 + 黑名单检查
    2. 用户存在性 + 账号禁用检查
    3. 企业禁用检查（enterprise.is_active）
    4. 自定义角色功能权限检查
    5. 每请求 IP 白名单检查（admin_login，管理员系统规则、企业用户企业优先）
"""

# 模块说明：实现 deps 的职责、边界和可观察行为。

# 角色装饰器转发异步调用，返回类型与被装饰函数一致。
from collections.abc import Awaitable, Callable

# 装配 wraps 依赖，使 deps 使用标准接口完成其职责
from functools import wraps

# 装配 logging 依赖，使 deps 使用标准接口完成其职责
import logging

# 装配 Any 依赖，使 deps 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Depends, Header, HTTPException, Request

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.ip_utils，避免在本模块复制其规则
from app.core.ip_utils import get_client_ip

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.i18n，避免在本模块复制其规则
from app.i18n import DEFAULT_LANGUAGE, Language

# 复用共享边界 app.utils.jwt_utils，避免在本模块复制其规则
from app.utils.jwt_utils import is_token_blacklisted, verify_token


# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger(__name__)


# 业务意图：角色权限检查装饰器。
def require_roles[R](*roles: str) -> Callable[[Callable[..., Awaitable[R]]], Callable[..., Awaitable[R]]]:
    """角色权限检查装饰器。

    用于路由函数上，检查当前用户是否拥有指定角色之一。
    替代重复的权限检查代码。

    参数:
        *roles: 允许的角色名称列表

    返回:
        装饰器函数

    使用示例：
        @router.get('/api-keys')
        @require_roles('admin', 'enterprise_owner', 'department_admin')
        async def list_employee_api_keys(current_user=Depends(get_current_user)):
            # 不再需要手动检查权限
            ...
    """

    # 业务意图：为目标处理函数绑定角色校验包装器。
    def decorator(func: Callable[..., Awaitable[R]]) -> Callable[..., Awaitable[R]]:
        """为目标处理函数绑定角色校验包装器。"""

        # 业务意图：校验当前用户命中的角色，并调用原处理函数。
        @wraps(func)
        async def wrapper(*args: Any, current_user: User = Depends(get_current_user), **kwargs: Any) -> R:
            """校验当前用户命中的角色，并调用原处理函数。"""
            # 准备 role_checks，作为当前流程的中间状态或输出数据。
            role_checks = {
                "admin": current_user.is_admin(),
                "enterprise_owner": current_user.is_enterprise_owner(),
                "finance_admin": current_user.is_finance_admin(),
                "operations_admin": current_user.is_operations_admin(),
                "department_admin": current_user.is_department_admin(),
                "project_manager": current_user.is_project_manager(),
                "employee": current_user.is_employee(),
            }
            # 根据 not any((role_checks.get(role, False) for role in roles)) 选择对应业务分支。
            if not any(role_checks.get(role, False) for role in roles):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise HTTPException(status_code=403, detail="AUTH_PERMISSION_DENIED")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return await func(*args, current_user=current_user, **kwargs)

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return wrapper

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return decorator


# 业务意图：从 HTTP 请求头中解析 JWT Token 并获取当前登录用户。
async def get_current_user(
    request: Request,
    authorization: str | None = Header(None),
    db: AsyncSession = Depends(get_db),
) -> User:
    """从 HTTP 请求头中解析 JWT Token 并获取当前登录用户。

    安全检查流程：
        1. 提取并验证 JWT Token（签名、有效期）
        2. 检查 Token 是否在黑名单中（已登出）
        3. 查询用户记录，检查用户是否存在且未被禁用
        4. 检查用户所属企业是否被禁用（新增）
        5. 按当前已注册路由检查自定义角色的功能权限
        6. 按共用后台来源策略检查 admin_login 白名单
        7. 设置企业上下文，返回用户对象

    参数:
        request: FastAPI 请求对象，用于获取客户端 IP
        authorization: HTTP Authorization 请求头，格式为 "Bearer <token>"
        db: 异步数据库会话，由 FastAPI 自动注入

    返回:
        当前登录的用户对象（User 模型实例）

    抛出:
        HTTPException 401: Token 缺失、无效、已过期、已注销、用户不存在/被禁用、企业已禁用
        HTTPException 403: 客户端 IP 不在白名单中
    """
    # 根据 not authorization or not authorization.startswith('Bearer ') 选择对应业务分支。
    if not authorization or not authorization.startswith("Bearer "):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise HTTPException(status_code=401, detail="AUTH_TOKEN_MISSING")
    # 准备 token，作为当前流程的中间状态或输出数据。
    token = authorization.split(" ")[1]
    # 调用 verify_token 获取 payload，供后续业务分支继续处理。
    payload = verify_token(token)
    # 根据 not payload 选择对应业务分支。
    if not payload:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise HTTPException(status_code=401, detail="AUTH_TOKEN_INVALID")
    # 调用 is_token_blacklisted 获取 blacklisted，供后续业务分支继续处理。
    blacklisted = await is_token_blacklisted(db, payload["jti"], payload.get("family"))
    # 根据 blacklisted 选择对应业务分支。
    if blacklisted:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise HTTPException(status_code=401, detail="AUTH_TOKEN_EXPIRED")

    # 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
    from app.domains.platform.models.user import User

    # 调用 execute 获取 result，供后续业务分支继续处理。
    result = await db.execute(select(User).where(User.id == payload.get("user_id"), User.deleted_at.is_(None)))
    # 调用 scalar_one_or_none 获取 user，供后续业务分支继续处理。
    user = result.scalar_one_or_none()
    # 根据 not user 选择对应业务分支。
    if not user:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise HTTPException(status_code=401, detail="USER_NOT_FOUND")

    # A verified token and database identity are safe context even if subsequent policy denies access.
    from app.core.request_logging import bind_request

    # 调用 bind_request 完成 get_current_user 此阶段的边界操作
    bind_request(user_id=user.id, enterprise_id=user.enterprise_id, stage="authentication")
    # 根据 not user.is_active 选择对应业务分支。
    if not user.is_active:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise HTTPException(status_code=401, detail="AUTH_USER_DISABLED")
    if payload.get("auth_version") != (user.auth_version or 0):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise HTTPException(status_code=401, detail="AUTH_TOKEN_EXPIRED")

    # 重新验证数据库中的角色：确保角色变更立即生效
    request.state.verified_session = payload
    jwt_role = payload.get("role")
    # 根据 jwt_role and user.role != jwt_role 选择对应业务分支。
    if jwt_role and user.role != jwt_role:
        # 调用 info 完成当前阶段的外部交互或状态处理。
        logger.info(f"[角色变更检测] 用户 {user.id} JWT角色={jwt_role}, DB角色={user.role}, 使用DB角色")

    # 企业禁用检查：禁用企业后，该企业下所有用户立即失效
    if user.enterprise_id:
        # 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
        from app.domains.platform.models.enterprise import Enterprise

        # 调用 execute 获取 enterprise_result，供后续业务分支继续处理。
        enterprise_result = await db.execute(select(Enterprise).where(Enterprise.id == user.enterprise_id))
        # 调用 scalar_one_or_none 获取 enterprise，供后续业务分支继续处理。
        enterprise = enterprise_result.scalar_one_or_none()
        # 根据 enterprise and (not enterprise.is_active) 选择对应业务分支。
        if enterprise and not enterprise.is_active:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise HTTPException(status_code=401, detail="ENTERPRISE_DISABLED")

    # 自定义角色是内置角色之上的限制层：路由仍执行原有角色/企业/部门
    # 范围检查，这里只拦截未被自定义角色授权的已注册功能。
    route_name = getattr(request.scope.get("route"), "name", "")
    # 根据 route_name 选择对应业务分支。
    if route_name:
        # 复用共享边界 app.domains.platform.permission_catalog，避免在本模块复制其规则
        from app.domains.platform.permission_catalog import can_access_function

        # 根据 not can_access_function(user, route_name) 选择对应业务分支。
        if not can_access_function(user, route_name):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise HTTPException(status_code=403, detail="AUTH_PERMISSION_DENIED")

    # 每请求 IP 白名单检查：防止 Token 泄露后被异地使用
    from app.domains.platform.services.auth_service import AuthService

    # 调用 get_management_ip_access_error 获取 access_error，供后续业务分支继续处理。
    access_error = await AuthService.get_management_ip_access_error(db, user, get_client_ip(request))
    # 根据 access_error 选择对应业务分支。
    if access_error:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise HTTPException(status_code=403, detail=access_error)

    # 复用共享边界 app.core.enterprise_context，避免在本模块复制其规则
    from app.core.enterprise_context import set_enterprise_context

    # 调用 set_enterprise_context 完成当前阶段的外部交互或状态处理。
    set_enterprise_context(user.enterprise_id, user.is_admin())
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return user


# 业务意图：验证当前登录用户是否为系统管理员。
async def get_current_admin_user(current_user: User = Depends(get_current_user)) -> User:
    """验证当前登录用户是否为系统管理员。

    在 get_current_user 的基础上额外检查用户的管理员角色身份。
    用于需要管理员权限才能访问的路由接口。

    参数:
        current_user: 当前登录用户对象，由 get_current_user 注入

    返回:
        当前登录的管理员用户对象

    抛出:
        HTTPException 403: 当前用户不是管理员
    """
    # 根据 not current_user.is_admin() 选择对应业务分支。
    if not current_user.is_admin():
        # 显式终止当前流程并向上层传递可识别的错误。
        raise HTTPException(status_code=403, detail="AUTH_PERMISSION_DENIED")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return current_user


# 业务意图：FastAPI 依赖：要求当前用户为系统管理员。
async def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """FastAPI 依赖：要求当前用户为系统管理员。

    与 get_current_admin_user 功能相同，作为独立的依赖函数提供。
    用于需要管理员权限才能访问的路由接口。

    参数:
        current_user: 当前登录用户对象，由 get_current_user 注入

    返回:
        当前登录的管理员用户对象

    抛出:
        HTTPException 403: 当前用户不是管理员
    """
    # 根据 not current_user.is_admin() 选择对应业务分支。
    if not current_user.is_admin():
        # 显式终止当前流程并向上层传递可识别的错误。
        raise HTTPException(status_code=403, detail="AUTH_PERMISSION_DENIED")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return current_user


# 业务意图：FastAPI 依赖：要求当前用户为企业主账号。
async def require_enterprise_owner(current_user: User = Depends(get_current_user)) -> User:
    """FastAPI 依赖：要求当前用户为企业主账号。

    企业主拥有管理企业内部门、员工和额度的权限。用于企业级管理接口。

    参数:
        current_user: 当前登录用户对象，由 get_current_user 注入

    返回:
        当前登录的企业主用户对象

    抛出:
        HTTPException 403: 当前用户不是企业主
    """
    # 根据 not current_user.is_enterprise_owner() 选择对应业务分支。
    if not current_user.is_enterprise_owner():
        # 显式终止当前流程并向上层传递可识别的错误。
        raise HTTPException(status_code=403, detail="ENTERPRISE_OWNER_ONLY")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return current_user


# 业务意图：FastAPI 依赖：要求当前用户为管理员或企业主。
async def require_admin_or_enterprise_owner(current_user: User = Depends(get_current_user)) -> User:
    """FastAPI 依赖：要求当前用户为管理员或企业主。

    用于同时允许管理员和企业主访问的接口，提供更灵活的角色控制。

    参数:
        current_user: 当前登录用户对象，由 get_current_user 注入

    返回:
        当前登录的用户对象

    抛出:
        HTTPException 403: 当前用户既不是管理员也不是企业主
    """
    # 根据 not current_user.is_admin() and (not current_user.is_enterprise_owner()) 选择对应业务分支。
    if not current_user.is_admin() and not current_user.is_enterprise_owner():
        # 显式终止当前流程并向上层传递可识别的错误。
        raise HTTPException(status_code=403, detail="ADMIN_ONLY")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return current_user


# 业务意图：FastAPI 依赖工厂函数：要求当前用户拥有指定的角色。
async def require_role(role: str) -> Callable[[User], Awaitable[User]]:
    """FastAPI 依赖工厂函数：要求当前用户拥有指定的角色。

    根据传入的角色名称（admin / enterprise_owner / department_admin / employee）
    生成对应的依赖检查函数，通过角色映射表判断用户是否具备相应权限。
    支持灵活的声明式角色控制，便于扩展新角色类型。

    参数:
        role: 角色名称，可选值为 'admin'、'enterprise_owner'、
              'department_admin'、'employee'

    返回:
        依赖检查函数，验证通过后返回当前用户对象

    抛出:
        HTTPException 403: 当前用户不具备指定角色权限
    """

    # 业务意图：检查当前用户是否满足单一角色要求。
    async def _check(current_user: User = Depends(get_current_user)) -> User:
        """检查当前用户是否满足单一角色要求。"""
        # 准备 role_map，作为当前流程的中间状态或输出数据。
        role_map = {
            "admin": current_user.is_admin(),
            "enterprise_owner": current_user.is_enterprise_owner(),
            "finance_admin": current_user.is_finance_admin(),
            "operations_admin": current_user.is_operations_admin(),
            "department_admin": current_user.is_department_admin(),
            "project_manager": current_user.is_project_manager(),
            "employee": current_user.is_employee(),
        }
        # 根据 not role_map.get(role, False) 选择对应业务分支。
        if not role_map.get(role, False):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise HTTPException(status_code=403, detail="AUTH_PERMISSION_DENIED")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return current_user

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _check


# 业务意图：从请求中获取语言偏好。
def get_request_language(request: Request) -> str:
    """
    从请求中获取语言偏好。

    优先级：
    1. 查询参数 ?lang=zh-CN
    2. 请求头 Accept-Language
    3. 默认中文
    """
    # 1. 查询参数
    lang = request.query_params.get("lang")
    # 根据 lang and lang in [language.value for language in Language] 选择对应业务分支。
    if lang and lang in [language.value for language in Language]:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return lang

    # 2. 请求头
    accept_language = request.headers.get("Accept-Language", "")
    # 根据 'en' in accept_language.lower() 选择对应业务分支。
    if "en" in accept_language.lower():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Language.ENGLISH.value

    # 3. 默认
    return DEFAULT_LANGUAGE.value


# 业务意图：获取当前用户的语言偏好。
async def get_current_user_language(request: Request, current_user: User | None = None) -> str:
    """
    获取当前用户的语言偏好。

    优先级：
    1. 用户表存储的语言设置
    2. 请求头或查询参数
    3. 默认中文
    """
    # 如果有用户信息，尝试从用户获取
    if current_user and hasattr(current_user, "preferred_language") and current_user.preferred_language:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return current_user.preferred_language

    # 否则从请求获取
    return get_request_language(request)
