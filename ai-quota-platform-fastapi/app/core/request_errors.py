"""公共请求失败分类：预期拒绝不冒充数据库故障，日志不包含认证材料。"""

# 日志只记录受控原因码、路由模板和请求编号，不记录查询参数或请求体。
import logging

# 装配 re 依赖，使 request_errors 使用标准接口完成其职责
import re

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.exceptions import RequestValidationError

# 装配 HTTPException 依赖，使 request_errors 使用标准接口完成其职责
from starlette.exceptions import HTTPException

# 复用共享边界 app.core.log_context，避免在本模块复制其规则
from app.core.log_context import get_trace_id

# 复用共享边界 app.core.request_logging，避免在本模块复制其规则
from app.core.request_logging import bind_request, record_exception


def exception_details(exc: BaseException) -> tuple[int, str]:
    """只识别显式业务异常类型；未知异常即使带有 status_code 也保持 500。"""

    # 延迟导入避免公共异常、响应和领域初始化形成循环依赖。
    from app.core.exceptions import BusinessError

    # 复用共享边界 app.core.request_body，避免在本模块复制其规则
    from app.core.request_body import InputBoundaryError

    # 复用共享边界 app.domains.platform.licensing_crypto，避免在本模块复制其规则
    from app.domains.platform.licensing_crypto import LicensingError

    # 复用共享边界 app.domains.supply.api_support，避免在本模块复制其规则
    from app.domains.supply.api_support import SupplyApiError

    # 不用任意对象的同名属性决定是否抑制 ERROR。
    if isinstance(exc, HTTPException):
        # 为 exception_details 固定 (status, reason) 的成员与顺序，后续处理以此集合为边界
        status, reason = exc.status_code, exc.detail
    # 依据 isinstance、exc、BusinessError 区分处理路径，保证 exception_details 只执行适用分支
    elif isinstance(exc, BusinessError):
        # 为 exception_details 固定 (status, reason) 的成员与顺序，后续处理以此集合为边界
        status, reason = exc.code, exc.raw_message
    # 依据 isinstance、exc、LicensingError 区分处理路径，保证 exception_details 只执行适用分支
    elif isinstance(exc, LicensingError):
        # 为 exception_details 固定 (status, reason) 的成员与顺序，后续处理以此集合为边界
        status, reason = exc.status_code, exc.code
    # 依据 isinstance、exc、InputBoundaryError、SupplyApiError 区分处理路径，保证 exception_details 只执行适用分支
    elif isinstance(exc, (InputBoundaryError, SupplyApiError)):
        # 已注册的输入和供给边界也是预期拒绝；其 5xx 不得随之降级。
        status, reason = exc.status_code, exc.code
    # 依据 isinstance、exc、RequestValidationError 区分处理路径，保证 exception_details 只执行适用分支
    elif isinstance(exc, RequestValidationError):
        # 请求校验详情可能包含密码等字段，公共日志只保留固定分类。
        status, reason = 422, "request_validation_failed"
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 exception_details 固定 (status, reason) 的成员与顺序，后续处理以此集合为边界
        status, reason = 500, type(exc).__name__
    # 业务文案可能含用户输入；公共日志只接受有限长度的稳定标识。
    safe_reason = (
        reason if isinstance(reason, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", reason) else type(exc).__name__
    )
    # 将 status、safe_reason 交还调用方，作为 exception_details 的处理结果
    return status, safe_reason


def is_expected_rejection(exc: BaseException) -> bool:
    """已知 4xx 才属于预期拒绝；授权服务故障及数据库异常保留 ERROR。"""
    # 许可证失效是业务拒绝，验签资源或检查服务不可用是 5xx。
    return 400 <= exception_details(exc)[0] < 500


def log_request_exception(request: Request, exc: Exception) -> None:
    """在 HTTP 异常边界记录一次可定位诊断，不改变状态码、协议头或回滚。"""
    # 路由模板隐藏 SSO ticket 等路径参数，trace 与客户端响应保持一致。
    status, reason = exception_details(exc)
    # Record safe field locations/types for validation failures, never Pydantic's input/ctx values.
    if isinstance(exc, RequestValidationError):

        # 复用共享边界 app.core.request_logging，避免在本模块复制其规则
        from app.core.request_logging import log_event

        # 调用 log_event 完成 log_request_exception 此阶段的边界操作
        log_event(
            "request.validation",
            level=logging.WARNING,
            errors=[
                {"location": [str(part)[:64] for part in item["loc"]], "type": item["type"]}
                for item in exc.errors()[:20]
            ],
        )
        # 调用 bind_request 完成 log_request_exception 此阶段的边界操作
        bind_request(stage="validation")
    # The final boundary knows the effective HTTP status, including adapters that remap the source status.
    if record_exception(status, reason, exc):
        # 在 log_request_exception 此路径结束处理，避免落入后续不适用的操作
        return
    # 经 getattr 取得 route，供 log_request_exception 后续步骤使用
    route = getattr(request.scope.get("route"), "path", "<unmatched>")
    # 保存 trace_id 的阶段状态，供 log_request_exception 后续判断与输出复用
    trace_id = getattr(request.state, "trace_id", None) or get_trace_id() or "-"
    # 经 is_expected_rejection 取得 expected，供 log_request_exception 后续步骤使用
    expected = is_expected_rejection(exc)
    # 保存 level 的阶段状态，供 log_request_exception 后续判断与输出复用
    level = logging.INFO if expected and status == 401 else logging.WARNING if expected else logging.ERROR
    # 只有真实故障保留异常链；401/403 等拒绝无需 traceback。
    logging.getLogger("app.request_errors").log(
        level,
        "request %s method=%s route=%s status=%s reason=%s trace_id=%s",
        "rejected" if expected else "failed",
        request.method,
        route,
        status,
        reason,
        trace_id,
        exc_info=None if expected else (type(exc), exc, exc.__traceback__),
    )
