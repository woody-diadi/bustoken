"""
异常处理模块 - 自定义业务异常与全局异常处理器。

该模块定义了应用层级的自定义异常类和对应的异常处理器函数，用于统一
捕获和处理 HTTP 请求生命周期中的各类异常。通过 FastAPI 的异常处理
注册机制，将业务异常、标准 HTTP 异常和未预料的异常分别映射为统一的
JSON 响应格式，确保异常场景下的响应格式与正常响应保持一致。

异常类使用规范：
    - BusinessError: Service 层校验失败使用，全局处理器自动捕获
        raise BusinessError("ENTERPRISE_CODE_EXISTS")
        raise BusinessError("AUTH_PERMISSION_DENIED", code=403)
        raise BusinessError("DEPT_HAS_USERS", user_count=5)  # 错误码自动翻译
"""

# 模块说明：实现 exceptions 的职责、边界和可观察行为。

# 装配 logging 依赖，使 exceptions 使用标准接口完成其职责
import logging

# 装配 Any 依赖，使 exceptions 使用标准接口完成其职责
from typing import Any

# 装配 uuid 依赖，使 exceptions 使用标准接口完成其职责
import uuid

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Request

# 仅为请求输入校验补充分级日志，响应仍委托 FastAPI 保持原有 422 契约。
from fastapi.exception_handlers import request_validation_exception_handler

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.exceptions import RequestValidationError

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse

# 框架路由错误由 Starlette 父类抛出，FastAPI 子类不能覆盖全部 HTTP 错误。
from starlette.exceptions import HTTPException as StarletteHTTPException

# 数据库连接过载只在确认尚未调用模型上游时转换为可重试的繁忙响应。
from app.core.database_overload import GatewayDispatchState, database_overload_code, log_database_overload

# 复用共享边界 app.core.log_context，避免在本模块复制其规则
from app.core.log_context import get_trace_id

# 日志分类与数据库回滚边界共用，避免把认证拒绝写成数据库错误。
from app.core.request_errors import log_request_exception

# 结构化异常与普通错误文案共用入口追踪编号。
from app.core.response import with_trace_id

# 复用共享边界 app.i18n，避免在本模块复制其规则
from app.i18n import get_message


# 业务意图：业务校验异常类，用于 Service 层前置校验失败场景.
class BusinessError(Exception):
    """业务校验异常类，用于 Service 层前置校验失败场景.

    BusinessError 不继承 HTTPException，是纯粹的 Python 异常。
    通过 exception_handler.py 中注册的全局异常处理器自动
    捕获并转换为统一格式的 JSONResponse 错误响应。

    Router 层调用下沉 Service 时无需写 try/except，BusinessError 会被
    处理器自动捕获。如需在 Router 层捕获处理，请使用 e.code 获取状态码：
        try:
            await SomeService.create(db, ...)
        except BusinessError as e:
            return error(str(e), e.code)

    使用示例：
        raise BusinessError("ENTERPRISE_CODE_EXISTS")
        raise BusinessError("AUTH_PERMISSION_DENIED", code=403)
        raise BusinessError("DEPT_HAS_USERS", user_count=5)
    """

    # 业务意图：初始化业务异常.
    def __init__(
        self,
        message: str,
        code: int = 400,
        lang: str | None = None,
        **kwargs: Any,
    ):
        """初始化业务异常.

        Args:
            message: 错误提示信息或错误码（如 "DEPT_HAS_USERS"）
            code: HTTP 状态码/业务错误码，默认为 400
            lang: 语言代码,为 None 时使用默认语言
            kwargs: 动态参数,用于错误消息模板填充
        """
        # 准备 self.raw_message，作为当前流程的中间状态或输出数据。
        self.raw_message = message
        # 准备 self.code，作为当前流程的中间状态或输出数据。
        self.code = code
        # 准备 self.lang，作为当前流程的中间状态或输出数据。
        self.lang = lang
        # 准备 self.kwargs，作为当前流程的中间状态或输出数据。
        self.kwargs = kwargs

        # 如果是错误码，翻译后存储
        if message.isupper() and "_" in message:
            # 调用 get_message 获取 self.message，供后续业务分支继续处理。
            self.message = get_message(key=message, lang=lang, **kwargs)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 准备 self.message，作为当前流程的中间状态或输出数据。
            self.message = message

        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(self.message)


# 业务意图：处理 BusinessError 业务异常.
async def business_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """处理 BusinessError 业务异常.

    将 Service 层抛出的 BusinessError 转换为统一格式的 JSONResponse，
    状态码和错误消息来自异常实例。

    Args:
        request: 导致异常的 HTTP 请求对象
        exc: BusinessError 业务异常实例

    Returns:
        包含错误信息的统一格式 JSONResponse 对象
    """

    # 复用共享边界 app.core.response，避免在本模块复制其规则
    from app.core.response import error

    # 注册接口接收 Exception，只有业务异常才读取其专有字段。
    if not isinstance(exc, BusinessError):
        # 将 error 交还调用方，作为 business_error_handler 的处理结果
        return error("COMMON_SERVER_ERROR", 500)
    # 业务拒绝保留接口和请求编号；业务层显式 5xx 仍记录 ERROR。
    log_request_exception(request, exc)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return error(exc.raw_message, exc.code, lang=exc.lang, **exc.kwargs)


# 业务意图：处理 FastAPI/Starlette 标准 HTTP 异常。
async def http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """处理 FastAPI/Starlette 标准 HTTP 异常。

    将 StarletteHTTPException 及其子类转换为统一格式的 JSON 响应，
    包含状态码、错误消息和空的 data 字段。适用于框架内置的 404、405、
    422 等标准异常场景。

    Args:
        request: 导致异常的 HTTP 请求对象
        exc: StarletteHTTPException 异常实例

    Returns:
        统一格式的 JSONResponse 错误响应对象
    """
    # 同时处理框架的 404/405 和 FastAPI 主动抛出的 HTTP 子类异常。
    if isinstance(exc, StarletteHTTPException):
        # Token 过期和权限拒绝不改变 HTTP 响应，仅按预期拒绝分级记录。
        log_request_exception(request, exc)
        # 准备 detail，作为当前流程的中间状态或输出数据。
        detail = exc.detail
        # 根据 isinstance(detail, str) 选择对应业务分支。
        if isinstance(detail, str):

            # 复用共享边界 app.core.response，避免在本模块复制其规则
            from app.core.response import error

            # 字符串错误继续使用统一翻译与错误码包裹。
            response = error(detail, exc.status_code)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 非字符串 detail 保持原有结构化响应契约。
            response = JSONResponse(
                status_code=exc.status_code,
                content=with_trace_id({"code": exc.status_code, "message": detail, "data": None}),
            )
        # Allow、WWW-Authenticate 等协议头不能在统一响应转换时丢失。
        if exc.headers:
            # 通过 response.headers.update 维护 http_exception_handler 的阶段集合，使后续成员处理基于最新状态
            response.headers.update(exc.headers)
        # 将 response 交还调用方，作为 http_exception_handler 的处理结果
        return response

    # 复用共享边界 app.core.response，避免在本模块复制其规则
    from app.core.response import error

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return error("COMMON_SERVER_ERROR", 500)


# 业务意图：Map supply-boundary errors to a stable JSON response.
async def supply_api_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Map supply-boundary errors to a stable JSON response.

    SupplyApiError is a domain RuntimeError. Without a dedicated handler it
    falls through to global_exception_handler and becomes an opaque 500.
    """

    # 复用共享边界 app.core.response，避免在本模块复制其规则
    from app.core.response import error

    # 供给边界的权限和参数拒绝也采用公共日志，不误记为数据库故障。
    log_request_exception(request, exc)
    # 调用 getattr 获取 status_code，供后续业务分支继续处理。
    status_code = getattr(exc, "status_code", 400)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 int 获取 status_code，供后续业务分支继续处理。
        status_code = int(status_code)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (TypeError, ValueError):
        # 准备 status_code，作为当前流程的中间状态或输出数据。
        status_code = 400
    # 根据 status_code < 400 or status_code >= 500 选择对应业务分支。
    if status_code < 400 or status_code >= 500:
        # 准备 status_code，作为当前流程的中间状态或输出数据。
        status_code = 400
    # 准备 error_code，作为当前流程的中间状态或输出数据。
    error_code = getattr(exc, "code", None) or "invalid_request"

    # 复用共享边界 app.i18n，避免在本模块复制其规则
    from app.i18n import resolve_error_message

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return error(
        resolve_error_message(str(error_code), fallback=str(exc)),
        status_code,
        data={"error_code": error_code},
    )


async def request_validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """保留校验位置、类型和消息，不将输入或校验器上下文复制到响应。"""
    # 内部 Pydantic/响应校验故障不属于此类型，继续由全局 500 处理。
    if not isinstance(exc, RequestValidationError):
        # 终止 request_validation_error_handler 此条失败路径，将异常交给调用方决定后续处理
        raise exc
    # 调用 log_request_exception 完成 request_validation_error_handler 此阶段的边界操作
    log_request_exception(request, exc)
    # Pydantic's input may be a password, token or an entire rejected object.
    # ctx can also retain raw values/exception objects; clients can use msg/type.
    safe_errors = [{key: value for key, value in item.items() if key in {"loc", "type", "msg"}} for item in exc.errors()]
    # 将 request_validation_exception_handler、request、RequestV… 交还调用方，作为 request_validation_error_handler 的处理结果
    return await request_validation_exception_handler(request, RequestValidationError(safe_errors))


# 调用 getLogger 获取 _logger，供后续业务分支继续处理。
_logger = logging.getLogger(__name__)


async def database_overload_handler(request: Request, exc: Exception) -> JSONResponse:
    """Translate known connection pressure while preserving post-dispatch failure semantics."""
    # Registering OperationalError must not reclassify credentials, locks, network failures or bad SQL.
    code = database_overload_code(exc)
    # 根据 code 识别可提前完成的路径，避免继续执行后续步骤
    if code is None:
        # 将 global_exception_handler、request、exc 交还调用方，作为 database_overload_handler 的处理结果
        return await global_exception_handler(request, exc)

    # Reuse model envelopes, localization and trace identifiers from the HTTP boundary renderer.
    from app.core.request_body import GATEWAY_PROTOCOLS, InputBoundaryError, input_error_response

    # 经 getattr 取得 state，供 database_overload_handler 后续步骤使用
    state = getattr(request.state, "gateway_dispatch_state", None)
    # 保存 is_gateway 的阶段状态，供 database_overload_handler 后续判断与输出复用
    is_gateway = request.url.path.rstrip("/") in GATEWAY_PROTOCOLS
    # 依据 is_gateway、state.upstream_started、isinstance、GatewayDispatchState 区分处理路径，保证 database_overload_handler 只执行适用分支
    if is_gateway and (not isinstance(state, GatewayDispatchState) or state.upstream_started):
        # A previous upstream attempt may have consumed quota; do not advertise a safe new retry.
        log_database_overload(exc, phase="after_upstream_or_unknown")
        # 将 global_exception_handler、request、exc 交还调用方，作为 database_overload_handler 的处理结果
        return await global_exception_handler(request, exc)

    # Pool exhaustion and server refusal share the existing headers, protocol and stage guard.
    log_database_overload(exc, phase="before_upstream" if is_gateway else "request")
    # 经 input_error_response 取得 response，供 database_overload_handler 后续步骤使用
    response = input_error_response(request, InputBoundaryError(code, 503))
    # 保存 response.headers['Retry-After'] 的阶段状态，供 database_overload_handler 后续判断与输出复用
    response.headers["Retry-After"] = "1"
    # 保存 response.headers['Cache-Control'] 的阶段状态，供 database_overload_handler 后续判断与输出复用
    response.headers["Cache-Control"] = "no-store"
    # 将 response 交还调用方，作为 database_overload_handler 的处理结果
    return response


# 业务意图：全局兜底异常处理函数，捕获所有未预料的异常。
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """全局兜底异常处理函数，捕获所有未预料的异常。"""
    # 优先复用入口写入的编号，避免异常跨任务传播时重新生成一个无法关联原请求的 ID。
    trace_id = getattr(request.state, "trace_id", None) or get_trace_id() or str(uuid.uuid4())

    # 调用 error 完成当前阶段的外部交互或状态处理。
    # 响应编号直接进入日志，脱离 ASGI except 上下文调用时也保留真实异常链。
    # Defer the stack to completion when available; isolated callers keep the existing diagnostic path.
    from app.core.request_logging import record_exception

    # 依据 record_exception、type(…).__name__、exc、type 区分处理路径，保证 global_exception_handler 只执行适用分支
    if not record_exception(500, type(exc).__name__, exc):
        # 记录 global_exception_handler 此路径的可观察结果，供问题定位与运行追踪使用
        _logger.error(
            "Unhandled error: %s %s trace_id=%s",
            request.method,
            getattr(request.scope.get("route"), "path", "<unmatched>"),
            trace_id,
            exc_info=(type(exc), exc, exc.__traceback__),
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return JSONResponse(
        status_code=500,
        content={"code": 500, "message": get_message("COMMON_SERVER_ERROR"), "data": None, "trace_id": trace_id},
    )
