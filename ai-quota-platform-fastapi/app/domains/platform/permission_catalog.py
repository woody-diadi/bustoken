"""Automatic menu/function permission catalogue helpers.

Function permissions are discovered from authenticated FastAPI routes.  The
front end adds menu permissions from the same navigation definition used by
Vue Router and the sidebar, so role management no longer owns a second,
manually maintained permission list.

Structured permission keys use these namespaces:

* ``menu.<navigation_name>`` for page/menu access.
* ``function.<fastapi_route_name>`` for an authenticated backend operation.

Only generated menu/function permission namespaces are accepted. A custom
role must explicitly grant each protected function.
"""

# 模块说明：实现 permission_catalog 的职责、边界和可观察行为。

# 装配 OrderedDict 依赖，使 permission_catalog 使用标准接口完成其职责
from collections import OrderedDict

# 装配 Iterable 依赖，使 permission_catalog 使用标准接口完成其职责
from collections.abc import Iterable

# 装配 inspect 依赖，使 permission_catalog 使用标准接口完成其职责
import inspect

# 装配 chain 依赖，使 permission_catalog 使用标准接口完成其职责
from itertools import chain

# 装配 re 依赖，使 permission_catalog 使用标准接口完成其职责
import re

# 装配 Any 依赖，使 permission_catalog 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.routing import APIRoute


# 准备 MENU_PERMISSION_PREFIX，作为当前流程的中间状态或输出数据。
MENU_PERMISSION_PREFIX = "menu."
# 准备 FUNCTION_PERMISSION_PREFIX，作为当前流程的中间状态或输出数据。
FUNCTION_PERMISSION_PREFIX = "function."
# 调用 compile 获取 _PERMISSION_KEY_RE，供后续业务分支继续处理。
_PERMISSION_KEY_RE = re.compile(r"^(?:menu|function)\.[A-Za-z][A-Za-z0-9_]*$")
# 准备 _CREATOR_ROLES，作为当前流程的中间状态或输出数据。
_CREATOR_ROLES = {"admin", "enterprise_owner", "department_admin"}
# 准备 _ACCOUNT_SECURITY_FUNCTIONS，作为当前流程的中间状态或输出数据。
_ACCOUNT_SECURITY_FUNCTIONS = {"two_factor_status", "setup_two_factor", "enable_two_factor", "disable_two_factor"}
# Shared availability reads do not grant permission to perform the underlying operations.
_PUBLIC_LICENSING_FUNCTIONS = {"list_licensing_components", "read_licensing_capabilities"}
# 准备 _EMPLOYEE_SELF_SERVICE_FUNCTIONS，作为当前流程的中间状态或输出数据。
_EMPLOYEE_SELF_SERVICE_FUNCTIONS = {
    "approval_catalog",
    "create_request",
    "my_tasks",
    "get_request",
    "cancel_request",
    "pending_tasks",
    "claim_access_key_issuance",
    "list_access_key_issuances",
    "list_access_keys",
}

# 准备 BUILTIN_ROLE_CAPABILITIES，作为当前流程的中间状态或输出数据。
BUILTIN_ROLE_CAPABILITIES = {
    "admin": frozenset({"*"}),
    "enterprise_owner": frozenset(
        {
            "supply:manage",
            "quota:manage",
            "cost:manage",
            "key:authorize",
            "project:end",
            "audit:compliance:read",
            "audit:compliance:run",
            "rate_catalog:view",
            "rate_catalog:draft",
            "rate_catalog:publish",
        }
    ),
    "finance_admin": frozenset(
        {
            "supply:read",
            "quota:manage",
            "cost:manage",
            "rate_catalog:view",
        }
    ),
    "operations_admin": frozenset({"supply:manage", "cost:draft", "audit:compliance:read", "rate_catalog:view"}),
    "department_admin": frozenset({"supply:read", "key:authorize", "rate_catalog:view"}),
    "project_manager": frozenset({"project:allocate-own", "project:adjust-own", "project:end-own"}),
    "employee": frozenset({"key:claim-own", "usage:read-own"}),
}


# 业务意图：Return the built-in capability decision; owner scope is enforced separately.
def role_has_capability(role: str, capability: str) -> bool:
    """Return the built-in capability decision; owner scope is enforced separately."""
    # 调用 get 获取 granted，供后续业务分支继续处理。
    # 管理员的通配权限不能授权企业供给、基础价或采购配置写入。
    if role == "admin" and capability in {
        "supply:manage",
        "rate_catalog:draft",
        "rate_catalog:publish",
        "cost:manage",
        "cost:draft",
    }:
        # 将 此分支约定的值 交还调用方，作为 role_has_capability 的处理结果
        return False
    # 经 BUILTIN_ROLE_CAPABILITIES.get 取得 granted，供 role_has_capability 后续步骤使用
    granted = BUILTIN_ROLE_CAPABILITIES.get(role, frozenset())
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return "*" in granted or capability in granted


# 业务意图：Return the canonical permission key for one front-end navigation item.
def menu_permission_key(navigation_name: str) -> str:
    """Return the canonical permission key for one front-end navigation item."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return f"{MENU_PERMISSION_PREFIX}{navigation_name}"


# 业务意图：Return the canonical permission key for one FastAPI operation.
def function_permission_key(route_name: str) -> str:
    """Return the canonical permission key for one FastAPI operation."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return f"{FUNCTION_PERMISSION_PREFIX}{route_name}"


# 业务意图：Return whether *value* is a well-formed permission key.
def is_permission_key(value: Any) -> bool:
    """Return whether *value* is a well-formed permission key."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return isinstance(value, str) and bool(_PERMISSION_KEY_RE.fullmatch(value))


# 业务意图：Validate role permissions without requiring a hard-coded registry.
def validate_permission_keys(
    permissions: Any,
    *,
    available_function_permissions: Iterable[str] | None = None,
) -> bool:
    """Validate role permissions without requiring a hard-coded registry.

    Function keys are checked against the live FastAPI catalogue when it is
    supplied.  Menu keys are validated structurally because their source of
    truth lives in the front-end navigation module. Other namespaces are rejected.
    """
    # 根据 not isinstance(permissions, list) 选择对应业务分支。
    if not isinstance(permissions, list):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False
    # 根据 len(permissions) != len(set(permissions)) 选择对应业务分支。
    if len(permissions) != len(set(permissions)):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False
    # 根据 not all((is_permission_key(permission) for permission in permissions)) 选择对应业务分支。
    if not all(is_permission_key(permission) for permission in permissions):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False

    # 根据 available_function_permissions is None 选择对应业务分支。
    if available_function_permissions is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return True
    # 调用 set 获取 available，供后续业务分支继续处理。
    available = set(available_function_permissions)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return all(
        not permission.startswith(FUNCTION_PERMISSION_PREFIX) or permission in available for permission in permissions
    )


# 业务意图：Inspect a FastAPI dependency tree for ``get_current_user``.
def _depends_on_current_user(dependant: Any) -> bool:
    """Inspect a FastAPI dependency tree for ``get_current_user``."""
    # 遍历 getattr(dependant, 'dependencies', ())，逐项执行当前集合的处理逻辑。
    for dependency in getattr(dependant, "dependencies", ()):
        # 调用 getattr 获取 call，供后续业务分支继续处理。
        call = getattr(dependency, "call", None)
        # 根据 getattr(call, '__module__', None) == 'app.core.deps' and getattr(call, '__name__'… 选择对应业务分支。
        if (
            getattr(call, "__module__", None) == "app.core.deps"
            and getattr(call, "__name__", None) == "get_current_user"
        ):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return True
        # 根据 _depends_on_current_user(dependency) 选择对应业务分支。
        if _depends_on_current_user(dependency):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return True
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return False


# 业务意图：Return whether the route is protected through the current-user dependency.
def is_authenticated_route(route: Any) -> bool:
    """Return whether the route is protected through the current-user dependency."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _depends_on_current_user(route.dependant)


# 业务意图：按路由摘要、端点 docstring 和函数名顺序生成展示标签。
def _route_label(route: APIRoute) -> str:
    """按路由摘要、端点 docstring 和函数名顺序生成展示标签。"""
    # 根据 route.summary 选择对应业务分支。
    if route.summary:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return route.summary.strip()
    # 准备 doc，作为当前流程的中间状态或输出数据。
    doc = inspect.getdoc(route.endpoint) or ""
    # 调用 next 获取 first_line，供后续业务分支继续处理。
    first_line = next((line.strip() for line in doc.splitlines() if line.strip()), "")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return first_line or route.name.replace("_", " ")


# 业务意图：返回路由的首个非 HEAD/OPTIONS HTTP 方法。
def _route_method(route: Any) -> str:
    """返回路由的首个非 HEAD/OPTIONS HTTP 方法。"""
    # 调用 sorted 获取 methods，供后续业务分支继续处理。
    methods = sorted(set(route.methods or ()) - {"HEAD", "OPTIONS"})
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return methods[0] if methods else ""


# 业务意图：把功能分组标签转换为稳定的权限模块键。
def _module_key(label: str) -> str:
    """把功能分组标签转换为稳定的权限模块键。"""
    # 调用 lower 获取 slug，供后续业务分支继续处理。
    slug = re.sub(r"[^A-Za-z0-9]+", "_", label).strip("_").lower()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return f"functions:{slug or label}"


# 业务意图：Yield concrete API routes from direct and lazily included routers.
def _iter_api_routes(routes: Iterable[Any]) -> Iterable[Any]:
    """Yield concrete API routes from direct and lazily included routers.

    FastAPI 0.139 keeps ``include_router`` entries lazy and exposes their
    concrete routes through ``effective_route_contexts()``.  Use duck typing
    here instead of importing FastAPI's private ``_IncludedRouter`` type so the
    catalogue also continues to work with direct ``APIRoute`` instances.
    """
    # 遍历 routes，逐项执行当前集合的处理逻辑。
    for route in routes:
        # 根据 isinstance(route, APIRoute) 选择对应业务分支。
        if isinstance(route, APIRoute):
            # 执行当前表达式，保持其副作用和初始化时序。
            yield route
            # 根据当前条件调整循环控制流。
            continue

        # 调用 getattr 获取 effective_route_contexts，供后续业务分支继续处理。
        effective_route_contexts = getattr(route, "effective_route_contexts", None)
        # 根据 not callable(effective_route_contexts) 选择对应业务分支。
        if not callable(effective_route_contexts):
            # 根据当前条件调整循环控制流。
            continue
        # 遍历 effective_route_contexts()，逐项执行当前集合的处理逻辑。
        for context in effective_route_contexts():
            # 根据 all((hasattr(context, attribute) for attribute in ('dependant', 'name', 'path'))) 选择对应业务分支。
            if all(hasattr(context, attribute) for attribute in ("dependant", "name", "path")):
                # 执行当前表达式，保持其副作用和初始化时序。
                yield context


# 业务意图：Build a grouped permission catalogue from registered FastAPI routes.
def build_function_permission_catalog(routes: Iterable[Any]) -> dict[str, Any]:
    """Build a grouped permission catalogue from registered FastAPI routes."""
    # 调用 OrderedDict 获取 grouped，供后续业务分支继续处理。
    grouped: OrderedDict[str, list[dict[str, str]]] = OrderedDict()
    # 调用 set 获取 seen，供后续业务分支继续处理。
    seen: set[str] = set()

    # 遍历 _iter_api_routes(routes)，逐项执行当前集合的处理逻辑。
    for route in _iter_api_routes(routes):
        # 根据 not is_authenticated_route(route) 选择对应业务分支。
        if not is_authenticated_route(route) or route.name in _PUBLIC_LICENSING_FUNCTIONS:
            # 根据当前条件调整循环控制流。
            continue
        # 调用 function_permission_key 获取 permission_key，供后续业务分支继续处理。
        permission_key = function_permission_key(route.name)
        # 根据 permission_key in seen 选择对应业务分支。
        if permission_key in seen:
            # 根据当前条件调整循环控制流。
            continue
        # 调用 add 完成当前阶段的外部交互或状态处理。
        seen.add(permission_key)
        # 准备 module_label，作为当前流程的中间状态或输出数据。
        module_label = route.tags[0] if route.tags else "其他功能"
        # 调用 append 完成当前阶段的外部交互或状态处理。
        grouped.setdefault(module_label, []).append(
            {
                "key": permission_key,
                "label": _route_label(route),
                "method": _route_method(route),
                "path": route.path,
                "route_name": route.name,
                "kind": "function",
            }
        )

    # 准备 groups，作为当前流程的中间状态或输出数据。
    groups: list[dict[str, Any]] = [
        {
            "module": _module_key(label),
            "label": label,
            "icon": "Key",
            "kind": "function",
            "children": children,
        }
        for label, children in grouped.items()
    ]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "all_permissions": [child["key"] for group in groups for child in group["children"]],
        "permission_groups": groups,
    }


def build_application_permission_catalog(management_routes: Iterable[Any]) -> dict[str, Any]:
    """Discover assignable actions across services without exposing their HTTP routes.

    The management process owns role administration, but a custom role can also
    restrict audit operations. Public model protocols remain excluded by the
    same current-user dependency filter used for every other function.
    """

    # 复用共享边界 app.domains.accounting.proxy_api，避免在本模块复制其规则
    from app.domains.accounting.proxy_api import router as gateway_router

    # 复用共享边界 app.http_routes，避免在本模块复制其规则
    from app.http_routes import audit_routers, content_safety_router

    # 为 build_application_permission_catalog 固定 other_routers 的成员与顺序，后续处理以此集合为边界
    other_routers = (*audit_routers(), content_safety_router("audit"), gateway_router)
    # 将 build_function_permission_catalog、chain、management_ro… 交还调用方，作为 build_application_permission_catalog 的处理结果
    return build_function_permission_catalog(chain(management_routes, *(router.routes for router in other_routers)))


# 业务意图：Return the live function permissions assignable by a role creator.
def get_creator_max_permissions(creator_role: str, available_permissions: Iterable[str]) -> list[str]:
    """Return the live function permissions assignable by a role creator.

    Custom permissions only restrict a user's built-in role; they never widen
    its tenant/department data scope.  All creator roles can therefore assign
    every discovered function while the existing server-side role and scope
    checks remain authoritative.
    """
    # 根据 creator_role not in _CREATOR_ROLES 选择对应业务分支。
    if creator_role not in _CREATOR_ROLES:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return []
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return list(dict.fromkeys(available_permissions))


# 业务意图：Return permissions from an active custom role, otherwise an empty list.
def effective_custom_permissions(user: Any) -> list[str]:
    """Return permissions from an active custom role, otherwise an empty list."""
    # 根据 not getattr(user, 'custom_role_id', None) 选择对应业务分支。
    if not getattr(user, "custom_role_id", None):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return []
    # 调用 getattr 获取 role，供后续业务分支继续处理。
    role = getattr(user, "custom_role", None)
    # 根据 role is None or not getattr(role, 'is_active', False) or getattr(role, 'deleted_a… 选择对应业务分支。
    if role is None or not getattr(role, "is_active", False) or getattr(role, "deleted_at", None) is not None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return []
    # 调用 getattr 获取 permissions，供后续业务分支继续处理。
    permissions = getattr(role, "permissions", None)
    # 根据 not isinstance(permissions, list) 选择对应业务分支。
    if not isinstance(permissions, list):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return []
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return [permission for permission in permissions if is_permission_key(permission)]


# 业务意图：Apply a custom role as a restriction on an authenticated operation.
def can_access_function(user: Any, route_name: str) -> bool:
    """Require an explicit function grant when a user has an active custom role."""
    # 根据 route_name in _ACCOUNT_SECURITY_FUNCTIONS 选择对应业务分支。
    if route_name in _ACCOUNT_SECURITY_FUNCTIONS or route_name in _PUBLIC_LICENSING_FUNCTIONS:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return True
    # 根据 getattr(user, 'is_admin', lambda: False)() 选择对应业务分支。
    if getattr(user, "is_admin", lambda: False)():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return True
    # 根据 not getattr(user, 'custom_role_id', None) 选择对应业务分支。
    if not getattr(user, "custom_role_id", None):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return True

    # 调用 getattr 获取 role，供后续业务分支继续处理。
    role = getattr(user, "custom_role", None)
    # 根据 role is None or not getattr(role, 'is_active', False) or getattr(role, 'deleted_a… 选择对应业务分支。
    if role is None or not getattr(role, "is_active", False) or getattr(role, "deleted_at", None) is not None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False

    # 根据 getattr(user, 'role', None) == 'employee' and route_name in _EMPLOYEE_SELF_SERVIC… 选择对应业务分支。
    if getattr(user, "role", None) == "employee" and route_name in _EMPLOYEE_SELF_SERVICE_FUNCTIONS:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return True

    # 调用 effective_custom_permissions 获取 permissions，供后续业务分支继续处理。
    permissions = effective_custom_permissions(user)
    if route_name == "export_job_status":
        # The endpoint additionally checks the specific job owner and original export permission.
        return any(
            function_permission_key(name) in permissions
            for name in ("export_usage", "export_audit_logs", "download_compliance_report")
        )
    return function_permission_key(route_name) in permissions
