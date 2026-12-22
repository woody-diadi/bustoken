"""Shared HTTP-boundary helpers for tenant-scoped domain APIs.

The helpers in this module deliberately contain no business rules.  They only
normalise API responses, validate primitive input, and enforce the common
enterprise scope rule used by the management routers.

HTTP 边界辅助：只做响应规范化、原语校验和企业范围强制，不含业务规则。
"""

# 模块说明：实现 api_support 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Any, Literal, overload 依赖，使 api_support 使用标准接口完成其职责
from typing import Any, Literal, overload

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse

# 复用共享边界 app.core.api_response，避免在本模块复制其规则
from app.core.api_response import error_response as build_error_response

# 复用共享边界 app.core.api_response，避免在本模块复制其规则
from app.core.api_response import request_id as request_id

# 复用共享边界 app.core.api_response，避免在本模块复制其规则
from app.core.api_response import response as response

# 复用共享边界 app.core.enterprise_scope，避免在本模块复制其规则
from app.core.enterprise_scope import EnterpriseScopeError, resolve_enterprise_scope

# 复用共享边界 app.core.transaction，避免在本模块复制其规则
from app.core.transaction import commit_and_refresh as commit

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import public_columns

# 复用共享边界 app.utils.serialization，避免在本模块复制其规则
from app.utils.serialization import json_value as json_value

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import db_datetime as db_datetime

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_now as utc_now

# 复用共享边界 app.utils.validation，避免在本模块复制其规则
from app.utils.validation import positive_int as validate_positive_int

# 复用共享边界 app.utils.validation，避免在本模块复制其规则
from app.utils.validation import text_value as validate_text


# 调用 frozenset 获取 SYSTEM_ADMIN_ROLES，供后续业务分支继续处理。
SYSTEM_ADMIN_ROLES = frozenset({"admin"})
# 调用 frozenset 获取 ENTERPRISE_FINANCE_ROLES，供后续业务分支继续处理。
ENTERPRISE_FINANCE_ROLES = frozenset({"admin", "enterprise_owner", "finance_admin"})
# 调用 frozenset 获取 OPERATIONS_ROLES，供后续业务分支继续处理。
OPERATIONS_ROLES = frozenset({"admin", "enterprise_owner", "finance_admin", "operations_admin"})
# 准备 COST_VISIBLE_ROLES，作为当前流程的中间状态或输出数据。
COST_VISIBLE_ROLES = ENTERPRISE_FINANCE_ROLES | {"operations_admin"}


# 业务意图：Stable validation or authorization failure at an HTTP boundary.
class ApiBoundaryError(RuntimeError):
    """Stable validation or authorization failure at an HTTP boundary."""

    # 业务意图：记录稳定错误码与 HTTP 状态，默认 message 由 code 派生。
    def __init__(self, code: str, message: str | None = None, *, status_code: int = 400) -> None:
        """记录稳定错误码与 HTTP 状态，默认 message 由 code 派生。"""

        # 准备 self.code，作为当前流程的中间状态或输出数据。
        self.code = code
        # 准备 self.message，作为当前流程的中间状态或输出数据。
        self.message = message or code.replace("_", " ")
        # 准备 self.status_code，作为当前流程的中间状态或输出数据。
        self.status_code = status_code
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(self.message)


# 业务意图：Export public ORM columns through the management JSON format.
def public_model(model: Any, *, hidden: set[str] | frozenset[str] = frozenset()) -> dict[str, Any]:
    """Export public ORM columns through the management JSON format."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return public_columns(model, hidden=hidden, serializer=json_value)


# 业务意图：把 ApiBoundaryError 或其他异常映射为统一错误信封。
def error_response(
    request: Request,
    error: Exception | str,
    message: str | None = None,
    status_code: int | None = None,
) -> JSONResponse:
    """把 ApiBoundaryError 或其他异常映射为统一错误信封。"""

    # 复用共享边界 app.core.response，避免在本模块复制其规则
    from app.core.response import _current_language

    # 复用共享边界 app.i18n，避免在本模块复制其规则
    from app.i18n import resolve_error_message

    # 根据 isinstance(error, ApiBoundaryError) 选择对应业务分支。
    if isinstance(error, ApiBoundaryError):
        # 准备 code，作为当前流程的中间状态或输出数据。
        code = error.code
        # 准备 text，作为当前流程的中间状态或输出数据。
        text = error.message
        # 准备 status，作为当前流程的中间状态或输出数据。
        status = error.status_code
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 str 获取 code，供后续业务分支继续处理。
        code = str(error)
        # 准备 text，作为当前流程的中间状态或输出数据。
        text = message or code.replace("_", " ")
        # 准备 status，作为当前流程的中间状态或输出数据。
        status = status_code or 400
    # 调用 resolve_error_message 获取 text，供后续业务分支继续处理。
    text = resolve_error_message(code, lang=_current_language.get(None), fallback=text)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return build_error_response(request, code, text, status_code=status)


# 业务意图：Adapt common integer validation to this API's stable error type.
def positive_int(value: Any, field: str) -> int:
    """Adapt common integer validation to this API's stable error type."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return validate_positive_int(value, field)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("invalid_request", str(exc), status_code=400) from None


# 业务意图：Adapt shared text validation without changing optional and whitespace rules.
@overload
def text_value(value: Any, field: str, *, required: Literal[True] = True, maximum: int = 255) -> str: ...


# 非必填或动态开关保留可空返回，必填成功分支返回确定值。
@overload
def text_value(value: Any, field: str, *, required: bool, maximum: int = 255) -> str | None: ...


def text_value(value: Any, field: str, *, required: bool = True, maximum: int = 255) -> str | None:
    """Adapt shared text validation without changing optional and whitespace rules."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return validate_text(value, field, required=required, maximum=maximum)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("invalid_request", str(exc), status_code=400) from None


# 业务意图：判断是否系统管理员角色。
def is_admin(user: Any) -> bool:
    """判断是否系统管理员角色。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return getattr(user, "role", None) in SYSTEM_ADMIN_ROLES


# 业务意图：Resolve tenant ownership and retain the management API's error contract.
@overload
def enterprise_scope(user: Any, requested: int | None, *, required: Literal[True] = True) -> int: ...


# 非必填或动态开关保留可空返回，必填成功分支返回确定值。
@overload
def enterprise_scope(user: Any, requested: int | None, *, required: bool) -> int | None: ...


def enterprise_scope(user: Any, requested: int | None, *, required: bool = True) -> int | None:
    """Resolve tenant ownership and retain the management API's error contract."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return resolve_enterprise_scope(user, requested, required=required)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except EnterpriseScopeError as exc:
        # 准备 (code, message, status)，作为当前流程的中间状态或输出数据。
        code, message, status = {
            "selection": ("enterprise_selection_required", "system administrator must select an enterprise", 400),
            "missing": ("enterprise_scope_missing", "authenticated user has no enterprise scope", 403),
            "forbidden": ("enterprise_scope_forbidden", "enterprise scope cannot be overridden", 403),
        }[exc.reason]
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError(code, message, status_code=status) from None


# 业务意图：角色不在允许集合时抛出 403。
def require_roles(user: Any, roles: set[str] | frozenset[str], *, code: str = "permission_denied") -> None:
    """角色不在允许集合时抛出 403。"""

    # 根据 getattr(user, 'role', None) not in roles 选择对应业务分支。
    if getattr(user, "role", None) not in roles:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError(code, "the requested capability is not granted", status_code=403)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "COST_VISIBLE_ROLES",
    "ENTERPRISE_FINANCE_ROLES",
    "OPERATIONS_ROLES",
    "SYSTEM_ADMIN_ROLES",
    "ApiBoundaryError",
    "commit",
    "db_datetime",
    "enterprise_scope",
    "error_response",
    "is_admin",
    "json_value",
    "positive_int",
    "public_model",
    "request_id",
    "require_roles",
    "response",
    "text_value",
    "utc_now",
]
