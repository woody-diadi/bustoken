"""Supply API adapters over shared primitives.

The domain retains its error codes, authorization policy and serialization
profile while depending on common infrastructure rather than another API.
"""

# 模块说明：实现 api_support 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Any 依赖，使 api_support 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse

# 复用共享边界 app.core.api_response，避免在本模块复制其规则
from app.core.api_response import error_response as build_error_response

# 复用共享边界 app.core.api_response，避免在本模块复制其规则
from app.core.api_response import request_id as _request_id

# 复用共享边界 app.core.api_response，避免在本模块复制其规则
from app.core.api_response import response as build_response

# 复用共享边界 app.core.enterprise_scope，避免在本模块复制其规则
from app.core.enterprise_scope import EnterpriseScopeError, resolve_enterprise_scope

# 复用共享边界 app.core.transaction，避免在本模块复制其规则
from app.core.transaction import commit_and_refresh as _commit

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import public_columns

# 复用共享边界 app.utils.serialization，避免在本模块复制其规则
from app.utils.serialization import json_value as serialize_json

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import db_datetime as db_datetime

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_now as utc_now

# 复用共享边界 app.utils.validation，避免在本模块复制其规则
from app.utils.validation import positive_int as validate_positive_int

# 复用共享边界 app.utils.validation，避免在本模块复制其规则
from app.utils.validation import text_value as validate_text


# 准备 _ADMIN_ROLES，作为当前流程的中间状态或输出数据。
_ADMIN_ROLES = {"admin"}
# 准备 _CONFIGURATION_ROLES，作为当前流程的中间状态或输出数据。
_CONFIGURATION_ROLES = {"enterprise_owner", "finance_admin", "operations_admin"}

# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "SupplyApiError",
    "_commit",
    "_enterprise_id",
    "_error",
    "_is_admin",
    "_is_configuration_manager",
    "_json_value",
    "_positive",
    "_public",
    "_request_id",
    "_response",
    "_scope_predicate",
    "_text",
    "db_datetime",
    "utc_now",
]


# 业务意图：供应 API 边界上的稳定校验或授权错误。
class SupplyApiError(RuntimeError):
    """供应 API 边界上的稳定校验或授权错误。"""

    # 业务意图：初始化供应 API 错误。
    def __init__(self, code: str, message: str, *, status_code: int = 409) -> None:
        """初始化供应 API 错误。

        Args:
            code: 稳定错误码。
            message: 人类可读说明。
            status_code: HTTP 状态码，默认 409。
        """
        # 准备 self.code，作为当前流程的中间状态或输出数据。
        self.code = code
        # 准备 self.status_code，作为当前流程的中间状态或输出数据。
        self.status_code = status_code
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(message)


# 业务意图：Preserve the supply API's existing Decimal, timestamp and container format.
def _json_value(value: Any) -> Any:
    """Preserve the supply API's existing Decimal, timestamp and container format."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return serialize_json(value, decimal_format=None, time_iso=False)


# 业务意图：Export loaded public columns without implicit ORM I/O.
def _public(model: Any, *, hidden: set[str] | None = None) -> dict[str, Any]:
    """Export loaded public columns without implicit ORM I/O."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return public_columns(model, serializer=_json_value, hidden=hidden)


# 业务意图：Build a supply response with the existing serialization profile.
def _response(request: Request, data: Any, *, status_code: int = 200) -> JSONResponse:
    """Build a supply response with the existing serialization profile."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return build_response(request, data, status_code=status_code, serializer=_json_value)


# 业务意图：构造供应域统一错误 JSON 响应。
def _error(request: Request, code: str, message: str, status_code: int = 400) -> JSONResponse:
    """构造供应域统一错误 JSON 响应。

    Args:
        request: FastAPI Request。
        code: 业务错误码（放入 data.error_code）。
        message: 错误消息。
        status_code: HTTP 状态码，默认 400。

    Returns:
        JSONResponse。
    """

    # 复用共享边界 app.core.response，避免在本模块复制其规则
    from app.core.response import _current_language

    # 复用共享边界 app.i18n，避免在本模块复制其规则
    from app.i18n import resolve_error_message

    # 调用 resolve_error_message 获取 message，供后续业务分支继续处理。
    message = resolve_error_message(code, lang=_current_language.get(None), fallback=message)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return build_error_response(request, code, message, status_code=status_code, serializer=_json_value)


# 业务意图：Adapt common integer validation to this API's stable error type.
def _positive(value: Any, field: str) -> int:
    """Adapt common integer validation to this API's stable error type."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return validate_positive_int(value, field)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise SupplyApiError("invalid_request", str(exc), status_code=400) from None


# 业务意图：Adapt shared text validation without changing optional and whitespace rules.
def _text(value: Any, field: str, *, required: bool = True, maximum: int = 255) -> str | None:
    """Adapt shared text validation without changing optional and whitespace rules."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return validate_text(value, field, required=required, maximum=maximum)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise SupplyApiError("invalid_request", str(exc), status_code=400) from None


# 业务意图：判断用户是否为系统管理员角色。
def _is_admin(user: Any) -> bool:
    """判断用户是否为系统管理员角色。

    Args:
        user: 当前用户对象。

    Returns:
        True 表示 admin。
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return user.role in _ADMIN_ROLES


# 业务意图：判断用户是否具备供应配置管理权限。
def _is_configuration_manager(user: Any) -> bool:
    """判断用户是否具备供应配置管理权限。

    含 admin / enterprise_owner / finance_admin / operations_admin。

    Args:
        user: 当前用户对象。

    Returns:
        True 表示可进行配置类写操作。
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return user.role in _CONFIGURATION_ROLES


# 业务意图：Retain supply's strict owner type and domain-specific scope errors.
def _enterprise_id(user: Any, requested: int | None, *, required: bool = True) -> int | None:
    """Retain supply's strict owner type and domain-specific scope errors."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return resolve_enterprise_scope(user, requested, required=required, integer_owner=True)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except EnterpriseScopeError as exc:
        # 准备 (code, message, status)，作为当前流程的中间状态或输出数据。
        code, message, status = {
            "selection": ("enterprise_selection_required", "system administrator must select a enterprise", 400),
            "missing": ("enterprise_scope_missing", "authenticated user has no enterprise", 403),
            "forbidden": ("permission_denied", "enterprise scope cannot be overridden", 403),
        }[exc.reason]
        # 显式终止当前流程并向上层传递可识别的错误。
        raise SupplyApiError(code, message, status_code=status) from None


# 业务意图：构造 scope_key 与 enterprise 归属的查询谓词。
def _scope_predicate(model: Any, enterprise_id: int | None) -> tuple[Any, Any]:
    """构造 scope_key 与 enterprise 归属的查询谓词。

    Args:
        model: 含 scope_key/enterprise_id 列的模型类。
        enterprise_id: 目标企业；None 表示 system scope。

    Returns:
        (scope_key 条件, owner 条件) 二元组，可直接解包进 where。
    """
    # None 代表 system scope，具体企业使用稳定的 enterprise:<id> 字符串键。
    scope_key = "system" if enterprise_id is None else f"enterprise:{enterprise_id}"
    # system 按 NULL owner 匹配，企业 scope 按具体 enterprise_id 相等匹配。
    owner_clause = model.enterprise_id.is_(None) if enterprise_id is None else model.enterprise_id == enterprise_id
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return model.scope_key == scope_key, owner_clause
