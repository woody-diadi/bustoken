"""
统一响应格式模块 - 标准 API 响应封装.

该模块提供了一系列用于构建统一格式 HTTP 响应的辅助函数,确保整个 API
的响应格式保持一致.所有响应均遵循 {code, message, data} 的统一结构,
便于前端进行统一的错误处理和结果解析.涵盖成功,错误,资源不存在,
未授权,权限不足和创建成功等常见场景.

使用方式:
    return success(data=result)
    return error(message='参数错误', code=400)
    return error(message='AUTH_LOGIN_FAILED', code=401)  # 自动翻译错误码
"""

# 模块说明：实现 response 的职责、边界和可观察行为。

# 装配 ContextVar 依赖，使 response 使用标准接口完成其职责
from contextvars import ContextVar

# 装配 Decimal 依赖，使 response 使用标准接口完成其职责
from decimal import Decimal

# 装配 json 依赖，使 response 使用标准接口完成其职责
import json

# 装配 Any 依赖，使 response 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse

# 无 request 参数的错误构造器通过上下文复用入口编号。
from app.core.log_context import get_trace_id

# Bind stable result metadata before localization; the outer observer owns the final log and status.
from app.core.request_logging import record_response, response_metadata

# 复用共享边界 app.i18n，避免在本模块复制其规则
from app.i18n import get_message, is_error_code, resolve_error_message


# 由中间件设置的当前请求语言上下文变量
_current_language: ContextVar[str | None] = ContextVar("current_language", default=None)


def with_trace_id(content: dict[str, Any]) -> dict[str, Any]:
    """Add the current request identifier without mutating protocol or provider payloads."""
    # 请求之外不制造无法对应日志的新编号；实际 HTTP 请求由入口中间件保证存在。
    trace_id = get_trace_id()
    # 将 trace_id、content 交还调用方，作为 with_trace_id 的处理结果
    return {**content, "trace_id": trace_id} if trace_id else content


# 业务意图：把 Decimal 转成 float，避免标准 JSON 无法序列化金额。
class DecimalEncoder(json.JSONEncoder):
    """把 Decimal 转成 float，避免标准 JSON 无法序列化金额。"""

    # 业务意图：Decimal 转 float，其余类型交给父类。
    def default(self, obj: Any) -> Any:
        """Decimal 转 float，其余类型交给父类。"""

        # 根据 isinstance(obj, Decimal) 选择对应业务分支。
        if isinstance(obj, Decimal):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return float(obj)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return super().default(obj)


# 业务意图：禁用 NaN 并保留非 ASCII，避免前端收到非法 JSON。
class SafeJSONResponse(JSONResponse):
    """禁用 NaN 并保留非 ASCII，避免前端收到非法 JSON。"""

    # 业务意图：使用 DecimalEncoder 序列化响应体。
    def render(self, content: Any) -> bytes:
        """使用 DecimalEncoder 序列化响应体。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return json.dumps(content, cls=DecimalEncoder, ensure_ascii=False, allow_nan=False).encode("utf-8")


# 业务意图：返回 HTTP 200 成功响应.
def success(
    data: Any = None,
    message: str = "操作成功",
    lang: str | None = None,
    message_key: str | None = None,
    **kwargs: Any,
) -> JSONResponse:
    """返回 HTTP 200 成功响应.

    用于操作成功完成时的标准响应,可携带任意类型的结果数据.
    前端可根据 code=200 判断操作成功.

    Args:
        data: 响应数据,可为字典,列表或 None
        message: 成功提示信息,默认为"操作成功"
        lang: 语言代码
        message_key: 消息翻译 key（如 "COMMON_SUCCESS"）,优先于 message
        kwargs: 动态参数

    Returns:
        状态码 200 的统一格式 JSONResponse 对象
    """
    # A 200 challenge or feature-unavailable result must retain its business meaning without exposing tokens.
    response_metadata(data, reason=message_key)
    # 根据 message_key 选择对应业务分支。
    if message_key:
        # 根据 lang is None 选择对应业务分支。
        if lang is None:
            # 调用 get 获取 lang，供后续业务分支继续处理。
            lang = _current_language.get(None)
        # 调用 get_message 获取 message，供后续业务分支继续处理。
        message = get_message(key=message_key, lang=lang, category="messages", **kwargs)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SafeJSONResponse(status_code=200, content={"code": 200, "message": message, "data": data})


# 业务意图：返回通用错误响应.
def error(
    message: Any = "服务器内部错误",
    code: int = 500,
    data: Any = None,
    lang: str | None = None,
    **kwargs: Any,
) -> JSONResponse:
    """返回通用错误响应.

    用于处理业务逻辑错误或服务器错误,可自定义错误码和提示信息.
    支持携带额外的错误详情数据.支持错误码自动翻译.

    Args:
        message: 错误提示信息、错误码（如 "AUTH_LOGIN_FAILED"）或 dict（proxy 协议格式）
        code: HTTP 状态码,默认为 500
        data: 额外的错误详情数据（可选）
        lang: 语言代码,为 None 时从请求上下文自动获取
        kwargs: 动态参数,用于错误消息模板填充

    Returns:
        指定状态码的统一格式 JSONResponse 对象
    """
    # Preserve the original machine-readable reason even when the user-facing response is localized.
    reason = (data.get("error_code") if isinstance(data, dict) else None) or message
    # 依据 isinstance、message、dict 区分处理路径，保证 error 只执行适用分支
    if isinstance(message, dict):
        # 经 message.get 取得 detail，供 error 后续步骤使用
        detail = message.get("error")
        # 保存 reason 的阶段状态，供 error 后续判断与输出复用
        reason = detail.get("code") if isinstance(detail, dict) else message.get("code")
    # 调用 record_response 完成 error 此阶段的边界操作
    record_response(code, reason)
    # 保留代理协议的错误字段，仅补本系统的请求追踪编号。
    if isinstance(message, dict):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return JSONResponse(status_code=code, content=with_trace_id(message))

    # 从请求上下文获取语言（中间件已设置）
    if lang is None:
        # 调用 get 获取 lang，供后续业务分支继续处理。
        lang = _current_language.get(None)

    # Error codes (AUTH_LOGIN_FAILED or provider_not_found) are translated.
    if isinstance(message, str) and is_error_code(message):
        # 准备 error_key，作为当前流程的中间状态或输出数据。
        error_key = message
        # 调用 resolve_error_message 获取 translated，供后续业务分支继续处理。
        translated = resolve_error_message(message, lang=lang, **kwargs)
        # 根据 translated != message or message.isupper() 选择对应业务分支。
        if translated != message or message.isupper():
            # 准备 message，作为当前流程的中间状态或输出数据。
            message = translated
            # 根据 data is None 选择对应业务分支。
            if data is None:
                # 准备 data，作为当前流程的中间状态或输出数据。
                data = {"error_code": error_key}
            # 根据 isinstance(data, dict) and 'error_code' not in data 选择对应业务分支。
            elif isinstance(data, dict) and "error_code" not in data:
                # 准备 data，作为当前流程的中间状态或输出数据。
                data = {"error_code": error_key, **data}

    # 限流等前置错误也必须让只读取响应体的客户端拿到日志编号。
    return JSONResponse(status_code=code, content=with_trace_id({"code": code, "message": message, "data": data}))


# 业务意图：返回 HTTP 404 资源不存在响应.
def not_found(message: str = "资源不存在", lang: str | None = None) -> JSONResponse:
    """返回 HTTP 404 资源不存在响应.

    用于请求的资源(如用户,额度记录,审批请求等)在数据库中不存在时.

    Args:
        message: 提示信息,默认为"资源不存在"
        lang: 语言代码

    Returns:
        状态码 404 的统一格式 JSONResponse 对象
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return error(message=message, code=404, lang=lang)


# 业务意图：返回 HTTP 401 未授权响应.
def unauthorized(message: str = "未授权", lang: str | None = None) -> JSONResponse:
    """返回 HTTP 401 未授权响应.

    用于请求未提供有效的认证凭证或凭证已过期时.

    Args:
        message: 提示信息,默认为"未授权"
        lang: 语言代码

    Returns:
        状态码 401 的统一格式 JSONResponse 对象
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return error(message=message, code=401, lang=lang)


# 业务意图：返回 HTTP 403 权限不足响应.
def forbidden(message: str = "权限不足", lang: str | None = None) -> JSONResponse:
    """返回 HTTP 403 权限不足响应.

    用于已认证用户尝试访问其角色权限范围之外的资源时.

    Args:
        message: 提示信息,默认为"权限不足"
        lang: 语言代码

    Returns:
        状态码 403 的统一格式 JSONResponse 对象
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return error(message=message, code=403, lang=lang)


# 业务意图：返回 HTTP 201 创建成功响应.
def created(
    data: Any = None,
    message: str = "创建成功",
    lang: str | None = None,
    message_key: str | None = None,
    **kwargs: Any,
) -> JSONResponse:
    """返回 HTTP 201 创建成功响应.

    用于新资源创建成功的场景,与 success 的区别在于状态码为 201,
    语义上更准确地表达了资源创建的结果.

    Args:
        data: 新创建的资源数据
        message: 提示信息,默认为"创建成功"
        lang: 语言代码
        message_key: 消息翻译 key（如 "COMMON_CREATED"）,优先于 message
        kwargs: 动态参数

    Returns:
        状态码 201 的统一格式 JSONResponse 对象
    """
    # 根据 message_key 选择对应业务分支。
    if message_key:
        # 根据 lang is None 选择对应业务分支。
        if lang is None:
            # 调用 get 获取 lang，供后续业务分支继续处理。
            lang = _current_language.get(None)
        # 调用 get_message 获取 message，供后续业务分支继续处理。
        message = get_message(key=message_key, lang=lang, category="messages", **kwargs)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return JSONResponse(status_code=201, content={"code": 201, "message": message, "data": data})
