"""Management API envelopes; domain adapters retain localization and wire formats."""

# 模块说明：实现 api_response 的职责、边界和可观察行为。

# 装配 Callable 依赖，使 api_response 使用标准接口完成其职责
from collections.abc import Callable

# 装配 Any 依赖，使 api_response 使用标准接口完成其职责
from typing import Any

# 装配 uuid 依赖，使 api_response 使用标准接口完成其职责
import uuid

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse

# Shared metadata covers management/supply adapters as well as the legacy response envelope.
from app.core.request_logging import response_metadata

# 复用共享边界 app.utils.serialization，避免在本模块复制其规则
from app.utils.serialization import json_value


# 业务意图：Reuse the middleware trace identifier, or generate a fresh response identifier.
def request_id(request: Request) -> str:
    """Reuse the middleware trace identifier, or generate a fresh response identifier."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return str(getattr(request.state, "trace_id", None) or uuid.uuid4().hex)


# 业务意图：Build an envelope and matching trace header without altering protocol payloads.
def response(
    request: Request,
    data: Any,
    *,
    status_code: int = 200,
    message: str = "ok",
    serializer: Callable[[Any], Any] = json_value,
    trace_id: str | None = None,
    include_request_id: bool = True,
) -> JSONResponse:
    """Build an envelope and matching trace header without altering protocol payloads."""
    # Copy only known result flags/counts; this never logs serialized response bodies.
    response_metadata(data, status_code)
    # 准备 trace_id，作为当前流程的中间状态或输出数据。
    trace_id = request_id(request) if trace_id is None else trace_id
    # 准备 content，作为当前流程的中间状态或输出数据。
    content = {"code": status_code, "message": message, "data": serializer(data)}
    # 根据 include_request_id 选择对应业务分支。
    if include_request_id:
        # 准备 content['request_id']，作为当前流程的中间状态或输出数据。
        content["request_id"] = trace_id
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return JSONResponse(status_code=status_code, content=content, headers={"X-Trace-ID": trace_id})


# 业务意图：Preserve explicit retryability and details; default only absent error semantics.
def error_response(
    request: Request,
    code: str,
    message: str,
    *,
    status_code: int = 400,
    details: Any = None,
    retryable: bool | None = None,
    serializer: Callable[[Any], Any] = json_value,
    trace_id: str | None = None,
    include_request_id: bool = True,
) -> JSONResponse:
    """Preserve explicit retryability and details; default only absent error semantics."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return response(
        request,
        {
            "error_code": code,
            "details": {} if details is None else details,
            "retryable": status_code >= 500 if retryable is None else retryable,
        },
        status_code=status_code,
        message=message,
        serializer=serializer,
        trace_id=trace_id,
        include_request_id=include_request_id,
    )
