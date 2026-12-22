"""Protocol-compatible proxy routes backed exclusively by accounting."""

# 模块说明：实现 proxy_api 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# SSE 失败仍需先关闭原始迭代器，再向客户端返回不含内部异常细节的错误事件。
import asyncio

# 装配 AsyncGenerator, AsyncIterator 依赖，使 proxy_api 使用标准接口完成其职责
from collections.abc import AsyncGenerator, AsyncIterator

# 装配 aclosing 依赖，使 proxy_api 使用标准接口完成其职责
from contextlib import aclosing

# 装配 json 依赖，使 proxy_api 使用标准接口完成其职责
import json

# 装配 logging 依赖，使 proxy_api 使用标准接口完成其职责
import logging
import re

# 装配 Any 依赖，使 proxy_api 使用标准接口完成其职责
from typing import Any

# 装配 anyio 依赖，使 proxy_api 使用标准接口完成其职责
import anyio

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse, Response, StreamingResponse

# 装配 ClientDisconnect 依赖，使 proxy_api 使用标准接口完成其职责
from starlette.requests import ClientDisconnect

# 装配 Message, Receive, Scope, Send 依赖，使 proxy_api 使用标准接口完成其职责
from starlette.types import Message, Receive, Scope, Send

# 模型输入先使用公共有界读取，再执行原协议字段校验。
from app.core.config import settings

# HTTP 与实际上游子任务共用阶段标记，避免结算失败被误报为可重试。
from app.core.database_overload import database_overload_code, gateway_dispatch_scope, log_database_overload

# 复用共享边界 app.core.ip_utils，避免在本模块复制其规则
from app.core.ip_utils import get_client_ip

# 复用共享边界 app.core.log_safety，避免在本模块复制其规则
from app.core.log_safety import redact_text, redact_value, safe_error_body

# 复用共享边界 app.core.request_body，避免在本模块复制其规则
from app.core.request_body import InputBoundaryError, input_error_response, read_request_json

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import _current_language, with_trace_id

# Cache load pressure is retryable only before any upstream attempt started.
from app.core.snapshot_cache import SnapshotLoadUnavailable

# 复用共享边界 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import (
    GatewayError,
    GatewayOrchestrator,
    UpstreamResponseError,
)

# Validate protocol values before authentication, quota admission or upstream work can begin.
from app.domains.accounting.gateway_payload import validate_chat_stream_options, validate_protocol_payload

# 复用共享边界 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit

# SSE 追踪与记录共用边界查找和错误识别，正常帧不触发正文留存或配置查询。
from app.domains.integrations.response_capture import (
    find_sse_event_end,
    is_error_payload,
    sse_error_payload,
)

# 复用共享边界 app.domains.runtime，避免在本模块复制其规则
from app.domains.runtime import DomainRuntimeError, build_runtime

# 所有协议共享供应商 message 映射，规则在响应前冻结一次。
from app.domains.supply.error_mapping import ResponseErrorMapper, error_message_paths, load_mapper

# 复用共享边界 app.i18n，避免在本模块复制其规则
from app.i18n import get_message

# An ASGI response retains ownership until all stream cleanup has finished.
from app.utils.task_cleanup import finish_owned


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(tags=["Accounting Gateway"])
# 流已经开始后不能改 HTTP 状态，使用同一追踪上下文记录异常。
logger = logging.getLogger(__name__)


class GatewayStreamingResponse(StreamingResponse):
    """Own a gateway stream through headers, send backpressure and explicit disconnects."""

    def __init__(self, stream: Any, protocol: str) -> None:
        """Keep the existing SSE bytes while retaining the unopened stream's cleanup handle."""
        # A generator that never starts cannot release the already-open upstream by itself.
        self._stream = stream
        # 经 _stream_bytes_with_errors 取得 self._chunks，供 __init__ 后续步骤使用
        self._chunks = _stream_bytes_with_errors(stream, protocol)
        # 调用 super(…).__init__ 完成 __init__ 此阶段的边界操作
        super().__init__(self._chunks, media_type="text/event-stream")

    async def _close(self) -> None:
        """Close nested generators first, then reclaim even a never-consumed gateway stream."""
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 完成 self._chunks.aclose 的资源收尾，避免 _close 结束后继续占用该资源
            await self._chunks.aclose()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Production streams implement aclose; lightweight adapter substitutes may only own an iterator.
            close = getattr(self._stream, "aclose", None)
            # 依据 close 区分处理路径，保证 _close 只执行适用分支
            if close is not None:
                # 等待 close 完成 _close 此阶段的边界操作
                await close()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Watch disconnects on every ASGI version and bound each downstream send wait."""
        # Capture one per-response budget; ongoing streams are not assigned a total-duration limit.
        send_timeout = settings.GATEWAY_SEND_TIMEOUT_SECONDS

        async def bounded_send(message: Message) -> None:
            """Bound blocked headers, chunks and the final frame without buffering ahead."""
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 把资源使用限定在 anyio.fail_after(send_timeout) 内，退出时交还上下文管理器收尾
                with anyio.fail_after(send_timeout):
                    # 等待 send 完成 bounded_send 此阶段的边界操作
                    await send(message)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except TimeoutError:
                # Report a stable reason without logging streamed bytes or client/provider identities.
                logger.warning("Gateway downstream send timed out")
                # 终止 bounded_send 此条失败路径，将异常交给调用方决定后续处理
                raise

        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # ASGI 2.4 send errors alone cannot detect disconnects while waiting for upstream bytes.
            async with anyio.create_task_group() as group:

                async def watch_disconnect() -> None:
                    """Cancel the sender; the response finally still joins all cleanup."""
                    # 等待 self.listen_for_disconnect 完成 watch_disconnect 此阶段的边界操作
                    await self.listen_for_disconnect(receive)
                    # 调用 group.cancel_scope.cancel 完成 watch_disconnect 此阶段的边界操作
                    group.cancel_scope.cancel()

                # 调用 group.start_soon 完成 __call__ 此阶段的边界操作
                group.start_soon(watch_disconnect)
                # 等待 self.stream_response 完成 __call__ 此阶段的边界操作
                await self.stream_response(bounded_send)
                # 调用 group.cancel_scope.cancel 完成 __call__ 此阶段的边界操作
                group.cancel_scope.cancel()
        # 捕获此处列出的异常，按该分支的规则处理失败
        except BaseException as error:
            # Preserve scalar failures without depending on Starlette's private task-group helpers.
            while isinstance(error, BaseExceptionGroup) and len(error.exceptions) == 1:
                # 保存 error 的阶段状态，供 __call__ 后续判断与输出复用
                error = error.exceptions[0]
            # 用 isinstance、error、OSError 守住此处前置约束，不满足合法路径时立即拒绝继续
            if isinstance(error, OSError):
                # 终止 __call__ 此条失败路径，将异常交给调用方决定后续处理
                raise ClientDisconnect() from error
            # 终止 __call__ 此条失败路径，将异常交给调用方决定后续处理
            raise error
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Joining runs after the sender/listener exit, so aclose never races an active __anext__.
            await finish_owned(self._close())
        # FastAPI may attach dependency background work after constructing the response.
        if self.background is not None:
            # 等待 self.background 完成 __call__ 此阶段的边界操作
            await self.background()


# 业务意图：Extract the protocol-specific client credential from the request.
def _api_key(request: Request, protocol: str) -> str:
    """Extract the protocol-specific client credential from the request."""
    # Anthropic uses a dedicated x-api-key header; OpenAI-compatible routes use Bearer.
    if protocol == "anthropic_messages":
        # 调用 strip 获取 value，供后续业务分支继续处理。
        value = request.headers.get("x-api-key", "").strip()
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 get 获取 authorization，供后续业务分支继续处理。
        authorization = request.headers.get("Authorization", "")
        # Only accept the exact Bearer scheme so malformed credentials cannot be forwarded.
        value = authorization[7:].strip() if authorization.startswith("Bearer ") else ""
    # Authentication failures are normalized into a gateway error for all protocols.
    if not value:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GatewayError("missing_access_key", "missing API key", status_code=401)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：Parse and validate the minimal protocol-specific request envelope.
async def _body(request: Request, protocol: str) -> dict[str, Any]:
    """Parse and validate the minimal protocol-specific request envelope."""
    # Invalid JSON is a client error and must not reach runtime construction/upstream IO.
    try:
        # 调用 json 获取 value，供后续业务分支继续处理。
        value = await read_request_json(request, max_bytes=settings.REQUEST_MODEL_MAX_BYTES)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except InputBoundaryError:
        # 容量、编码和超时错误必须保留自己的状态，不能伪装成 JSON 语法错误。
        raise
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (ValueError, RecursionError):
        # 无效 JSON 沿用原有协议错误；取消与断开交给 ASGI 生命周期。
        raise GatewayError("invalid_json", "request body must be valid JSON", status_code=400) from None
    # The gateway expects a JSON object so later field lookups are deterministic.
    if not isinstance(value, dict):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GatewayError("invalid_request_body", "request body must be an object", status_code=400)
    # Python JSON decoding accepts NaN/Infinity and overflowing exponents; reject them as client input errors.
    try:
        # 调用 validate_protocol_payload 完成 _body 此阶段的边界操作
        validate_protocol_payload(value)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except ValueError as exc:
        # Validator messages are static and never include client keys, prompt text or credentials.
        raise GatewayError("invalid_request_body", str(exc), status_code=400) from None
    # All three protocols need a non-empty model selector before routing.
    if not isinstance(value.get("model"), str) or not value["model"].strip():
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GatewayError("model_required", "model is required", status_code=400)
    # Only native JSON booleans select a mode; omitted/null remain non-streaming without rewriting request identity.
    stream = value.get("stream")
    # 用 stream、isinstance、bool 守住此处前置约束，不满足合法路径时立即拒绝继续
    if stream is not None and not isinstance(stream, bool):
        # 终止 _body 此条失败路径，将异常交给调用方决定后续处理
        raise GatewayError("stream_invalid", "stream must be a boolean or null", status_code=400)
    # Reject Chat option structure before runtime/admission, including when stream is omitted or false.
    if protocol == "openai_chat":
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 调用 validate_chat_stream_options 完成 _body 此阶段的边界操作
            validate_chat_stream_options(value.get("stream_options"))
        # 捕获此处列出的异常，按该分支的规则处理失败
        except ValueError as exc:
            # Shared validator messages are static; HTTP clients receive the localized protocol error.
            raise GatewayError("stream_options_invalid", str(exc), status_code=400) from None
    # Chat completions use the OpenAI messages array as their required prompt envelope.
    if protocol == "openai_chat" and not isinstance(value.get("messages"), list):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GatewayError("messages_required", "messages must be an array", status_code=400)
    # Anthropic additionally requires the version header and max_tokens field.
    if protocol == "anthropic_messages":
        # 根据 not request.headers.get('anthropic-version') 选择对应业务分支。
        if not request.headers.get("anthropic-version"):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayError("anthropic_version_required", "anthropic-version is required", status_code=400)
        # 根据 not isinstance(value.get('messages'), list) or 'max_tokens' not in value 选择对应业务分支。
        if not isinstance(value.get("messages"), list) or "max_tokens" not in value:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayError("messages_required", "messages and max_tokens are required", status_code=400)
        # 准备 value['anthropic_version']，作为当前流程的中间状态或输出数据。
        value["anthropic_version"] = request.headers["anthropic-version"]
    # Responses requests use input instead of messages.
    if protocol == "openai_responses" and "input" not in value:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GatewayError("input_required", "input is required", status_code=400)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：Translate an upstream HTTP failure while retaining safe retry metadata.
def _upstream_response(
    error: UpstreamResponseError,
    protocol: str,
    mapper: ResponseErrorMapper | None = None,
) -> JSONResponse:
    """Preserve upstream error details and status while adding the local trace identifier."""
    # JSON 对象保留原厂商字段；文本或非对象错误转换成客户端可读取的错误对象。
    try:
        # 恢复 content 的结构化输入，后续逻辑只处理解析后的数据形状
        content = json.loads(error.body)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (ValueError, UnicodeDecodeError):
        # 保存 content 的阶段状态，供 _upstream_response 后续判断与输出复用
        content = None
    # 依据 isinstance、content、dict 区分处理路径，保证 _upstream_response 只执行适用分支
    if not isinstance(content, dict):
        # 为 _upstream_response 固定 content 的成员与顺序，后续处理以此集合为边界
        content = {
            "error": {
                "message": error.body.decode("utf-8", errors="replace") or get_message("COMMON_SERVER_ERROR"),
                "type": "api_error" if protocol == "anthropic_messages" else "gateway_error",
                "code": "upstream_error",
            }
        }
        # Anthropic 的错误对象要求保留顶层事件类型。
        if protocol == "anthropic_messages":
            # 保存 content['type'] 的阶段状态，供 _upstream_response 后续判断与输出复用
            content["type"] = "error"
    # 只保留既有安全重试头，Content-Length 由新增 trace_id 后的 JSON 重新计算。
    headers = {"X-Bustoken-Accounting-Version": "1"}
    retry_after = error.headers.get("retry-after", "")
    if re.fullmatch(
        r"[0-9]{1,10}|(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun), [0-9]{2} [A-Z][a-z]{2} [0-9]{4} [0-9]{2}:[0-9]{2}:[0-9]{2} GMT",
        retry_after,
    ):
        headers["Retry-After"] = retry_after
    provider_trace = error.headers.get("x-request-id") or error.headers.get("request-id", "")
    if (
        re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", provider_trace)
        and not provider_trace.lower().startswith(("bt2_", "sk-"))
        and redact_text(provider_trace) == provider_trace
    ):
        headers["X-Upstream-Request-Id"] = provider_trace
    # 先形成包含 trace_id 的透传基线，再按最终供应商规则只替换错误文案。
    return _mapped_json_response(with_trace_id(content), error.status_code, headers, mapper or ResponseErrorMapper())


def _mapped_json_response(
    content: Any,
    status_code: int,
    headers: dict[str, str],
    mapper: ResponseErrorMapper,
) -> JSONResponse:
    """Record the passthrough baseline and render only the mapped message for the client."""
    # 使用同一序列化器生成对照，无映射时直接返回基线，避免原文被不同格式重写。
    baseline = JSONResponse(content, status_code=status_code, headers=headers)
    # 经 mapper.apply 取得 (mapped, rule_ids)，供 _mapped_json_response 后续步骤使用
    mapped, rule_ids = mapper.apply(content, http_error=status_code >= 400)
    # 正常正文只传给客户端，供应商标识仍可作为请求元数据记录。
    if context := request_audit.current.get():
        # 保存 context.response_provider_id 的阶段状态，供 _mapped_json_response 后续判断与输出复用
        context.response_provider_id = mapper.provider_id
    # 依据 status_code、is_error_payload、content 区分处理路径，保证 _mapped_json_response 只执行适用分支
    if status_code >= 400 or is_error_payload(content):
        # 调用 request_audit.observe_upstream_response 完成 _mapped_json_response 此阶段的边界操作
        request_audit.observe_upstream_response(
            bytes(baseline.body),
            provider_id=mapper.provider_id,
            mapped_rule_ids=rule_ids,
            status_code=status_code,
        )
        # An upstream may echo the gateway's shared provider key or credentials
        # in diagnostic fields. Keep evidence/mapping intact, redact only the
        # client-facing error, and never inspect normal model output here.
        public_error = redact_value(mapped)
        # 根据 rule_ids、public_error、content 识别可提前完成的路径，避免继续执行后续步骤
        if public_error != content or rule_ids:
            # 将 JSONResponse、public_error、status_code、headers 交还调用方，作为 _mapped_json_response 的处理结果
            return JSONResponse(public_error, status_code=status_code, headers=headers)
    # 将 rule_ids、baseline、JSONResponse、mapped、status_code 交还调用方，作为 _mapped_json_response 的处理结果
    return JSONResponse(mapped, status_code=status_code, headers=headers) if rule_ids else baseline


def _replace_sse_data(lines: list[bytes], payload: dict[str, Any]) -> bytes:
    """Replace the data field while preserving SSE event names, IDs and comments."""
    # 映射和 trace 装饰复用同一原始行列表，各自生成独立证据字节。
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
    # 为 _replace_sse_data 固定 result 的成员与顺序，后续处理以此集合为边界
    result: list[bytes] = []
    # 保存 replaced 的阶段状态，供 _replace_sse_data 后续判断与输出复用
    replaced = False
    # 逐轮处理 lines，使 _replace_sse_data 按声明的范围推进
    for line in lines:
        # 依据 line.startswith 区分处理路径，保证 _replace_sse_data 只执行适用分支
        if line.startswith(b"data:"):
            # 依据 replaced 区分处理路径，保证 _replace_sse_data 只执行适用分支
            if not replaced:
                # 保存 ending 的阶段状态，供 _replace_sse_data 后续判断与输出复用
                ending = b"\r\n" if line.endswith(b"\r\n") else b"\n"
                # 通过 result.append 维护 _replace_sse_data 的阶段集合，使后续成员处理基于最新状态
                result.append(b"data: " + encoded + ending)
                # 保存 replaced 的阶段状态，供 _replace_sse_data 后续判断与输出复用
                replaced = True
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 通过 result.append 维护 _replace_sse_data 的阶段集合，使后续成员处理基于最新状态
            result.append(line)
    # 将 Constant.join、result 交还调用方，作为 _replace_sse_data 的处理结果
    return b"".join(result)


def _mapped_sse_event(
    event: bytes, mapper: ResponseErrorMapper, payload: dict[str, Any], *, named_error: bool
) -> bytes:
    """Observe and map an already classified error without parsing its bytes again."""
    # 复用当前事件的分类结果；仍先补 trace_id，并保留映射前字节作为上游证据。
    payload = with_trace_id(payload)
    # JSON 编码会转义换行，重写 data 不改变其他行；两次渲染可共用原始拆行结果。
    lines = event.splitlines(keepends=True)
    # 经 _replace_sse_data 取得 baseline，供 _mapped_sse_event 后续步骤使用
    baseline = _replace_sse_data(lines, payload)
    # 经 mapper.apply 取得 (transformed, rule_ids)，供 _mapped_sse_event 后续步骤使用
    transformed, rule_ids = mapper.apply(payload, http_error=named_error)
    # 保存 mapped 的阶段状态，供 _mapped_sse_event 后续判断与输出复用
    mapped = _replace_sse_data(lines, transformed) if rule_ids else baseline
    # 调用 request_audit.observe_upstream_response 完成 _mapped_sse_event 此阶段的边界操作
    request_audit.observe_upstream_response(
        baseline,
        content_type="text/event-stream; charset=utf-8",
        provider_id=mapper.provider_id,
        mapped_rule_ids=rule_ids,
    )
    # Error comments/id lines may contain credentials too; normal events never
    # enter this path, so successful SSE bytes remain unchanged.
    return safe_error_body(mapped.decode("utf-8", errors="replace"), "text/event-stream").encode("utf-8")


async def _traced_sse_chunks(
    chunks: AsyncIterator[bytes],
    mapper: ResponseErrorMapper | None = None,
    *,
    enterprise_id: int | None = None,
    provider_id: int | None = None,
) -> AsyncGenerator[bytes, None]:
    """Decorate errors across arbitrary network chunk boundaries without buffering the full stream."""
    # 最多保留一个未结束事件；完整事件立即下发，心跳和正常输出保持原字节。
    # 每条流冻结事件预算；与错误记录捕获使用同一个配置来源。
    max_event_bytes = settings.UPSTREAM_SSE_EVENT_MAX_BYTES
    # 经 bytearray 取得 pending，供 _traced_sse_chunks 后续步骤使用
    pending = bytearray()
    # 游标只跳过已确认没有分隔符的前缀，不改变完整事件的缓冲与发送时点。
    scan_from = 0

    async def decorate(event: bytes) -> bytes:
        """Load one immutable rule snapshot only when the stream actually reports an error."""
        # 正常流完全不读映射配置；首次错误之后固定规则，不按错误帧重复查询。
        nonlocal mapper
        # 每个事件只分类一次；具名错误标志和正文一起传递，不缓存跨事件或请求数据。
        payload, named_error = sse_error_payload(event)
        # 根据 payload 识别可提前完成的路径，避免继续执行后续步骤
        if payload is None:
            # 将 event 交还调用方，作为 decorate 的处理结果
            return event
        # 依据 mapper 区分处理路径，保证 decorate 只执行适用分支
        if mapper is None:
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 异步调用完成后保留 mapper，供 decorate 后续步骤使用
                mapper = await load_mapper(enterprise_id, provider_id)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except BaseException:
                # 失败或取消的 traceback 可能继续存活，不让其额外持有首次解析的正文对象。
                del payload
                # 终止 decorate 此条失败路径，将异常交给调用方决定后续处理
                raise
        # 将 _mapped_sse_event、event、mapper、payload、named_error 交还调用方，作为 decorate 的处理结果
        return _mapped_sse_event(event, mapper, payload, named_error=named_error)

    # 逐轮处理 chunks，使 _traced_sse_chunks 按声明的范围推进
    async for chunk in chunks:
        # 通过 pending.extend 维护 _traced_sse_chunks 的阶段集合，使后续成员处理基于最新状态
        pending.extend(chunk)
        # 只在追加后检查未决后缀；循环仅消费前缀，共用结论避免多事件时重复全扫 CR。
        lf_only = pending.find(b"\r", scan_from) < 0
        # 新分片到达后从上次未决尾部继续查找，避免重复扫描整段旧前缀。
        while (end := find_sse_event_end(pending, scan_from, lf_only=lf_only)) is not None:
            # 用 end、max_event_bytes 守住此处前置约束，不满足合法路径时立即拒绝继续
            if end > max_event_bytes:
                # 终止 _traced_sse_chunks 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("SSE event exceeds the upstream response budget")
            # 经 bytes 取得 event，供 _traced_sse_chunks 后续步骤使用
            event = bytes(pending[:end])
            # 删除 pending[:end]
            del pending[:end]
            # 移除完整事件后偏移已变化，剩余事件必须重新从头检查。
            scan_from = 0
            # 向调用方逐项交付 await decorate(event)
            yield await decorate(event)
        # 当前最长分隔符为 CRLFCRLF（4 字节）；重扫尾部 3 字节以识别跨片边界。
        scan_from = max(0, len(pending) - 3)
        # 用 max_event_bytes、len、pending 守住此处前置约束，不满足合法路径时立即拒绝继续
        if len(pending) > max_event_bytes:
            # 终止 _traced_sse_chunks 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("SSE event exceeds the upstream response budget")
    # 上游无尾部分隔符时仍保留已有字节；若其为错误事件也补同一追踪编号。
    if pending:
        # 向调用方逐项交付 await decorate(bytes(pending))
        yield await decorate(bytes(pending))


async def _stream_bytes_with_errors(
    stream: Any,
    protocol: str,
    mapper: ResponseErrorMapper | None = None,
) -> AsyncGenerator[bytes, None]:
    """Relay SSE content and report system failures with the current trace identifier."""
    # 原始流负责结算和租约释放；包装层在正常、异常及取消路径都等待其关闭。
    disconnected = False
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 aclosing(stream.iter_bytes()), aclosing(_traced_sse_chunks(chunks, mapper, enter… 内，退出时交还上下文管理器收尾
        async with (
            aclosing(stream.iter_bytes()) as chunks,
            aclosing(
                _traced_sse_chunks(
                    chunks,
                    mapper,
                    enterprise_id=getattr(stream, "enterprise_id", None),
                    provider_id=getattr(stream, "provider_id", None),
                )
            ) as events,
        ):
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 逐轮处理 events，使 _stream_bytes_with_errors 按声明的范围推进
                async for event in events:
                    # 向调用方逐项交付 event
                    yield event
            # 捕获此处列出的异常，按该分支的规则处理失败
            except (asyncio.CancelledError, GeneratorExit):
                # 关闭资源的异常不能把真实客户端断连转换成一次新的错误事件发送。
                disconnected = True
                # 终止 _stream_bytes_with_errors 此条失败路径，将异常交给调用方决定后续处理
                raise
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception as exc:
        # 用 disconnected 守住此处前置约束，不满足合法路径时立即拒绝继续
        if disconnected:
            # 终止 _stream_bytes_with_errors 此条失败路径，将异常交给调用方决定后续处理
            raise
        # 开流后的池等待或服务端连接拒绝仅记录诊断，继续已有 SSE 错误和资源收尾流程。
        if database_overload_code(exc) is not None:
            # 调用 log_database_overload 完成 _stream_bytes_with_errors 此阶段的边界操作
            log_database_overload(exc, phase="streaming")
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 其他内部异常保留堆栈诊断，不向客户端暴露异常详情。
            # HTTP headers may already say 200; retain the exception for the final stream result.
            from app.core.request_logging import record_exception

            # 依据 record_exception、exc 区分处理路径，保证 _stream_bytes_with_errors 只执行适用分支
            if not record_exception(500, "gateway_stream_failed", exc):
                # 记录 _stream_bytes_with_errors 此路径的可观察结果，供问题定位与运行追踪使用
                logger.exception("Gateway response stream failed")
        # 等待 request_audit.emit 完成 _stream_bytes_with_errors 此阶段的边界操作
        await request_audit.emit(gateway_status="failed", reason="gateway_stream_failed")
        # 经 get_message 取得 message，供 _stream_bytes_with_errors 后续步骤使用
        message = get_message("COMMON_SERVER_ERROR", lang=_current_language.get(None))
        # 为 _stream_bytes_with_errors 固定 failure 的成员与顺序，后续处理以此集合为边界
        failure = {"message": message, "type": "api_error", "code": "gateway_stream_failed"}
        # 为 _stream_bytes_with_errors 固定 content 的成员与顺序，后续处理以此集合为边界
        content: dict[str, Any] = {"error": failure}
        # Responses 使用顶层错误字段，Anthropic 使用带 type 的嵌套错误对象。
        if protocol == "openai_responses":
            # 为 _stream_bytes_with_errors 固定 content 的成员与顺序，后续处理以此集合为边界
            content = {"type": "error", "code": failure["code"], "message": message}
        # 依据 protocol 区分处理路径，保证 _stream_bytes_with_errors 只执行适用分支
        elif protocol == "anthropic_messages":
            # 保存 content['type'] 的阶段状态，供 _stream_bytes_with_errors 后续判断与输出复用
            content["type"] = "error"
        # 开流后状态码不可更改，用错误事件结束；不追加成功终止标记。
        event = b"" if protocol == "openai_chat" else b"event: error\n"
        # 本地流异常不匹配供应商规则，但仍进入映射前后对照，避免记录遗漏最后错误帧。
        failure_event = event + b"data: " + json.dumps(with_trace_id(content), ensure_ascii=False).encode() + b"\n\n"
        # 调用 request_audit.observe_upstream_response 完成 _stream_bytes_with_errors 此阶段的边界操作
        request_audit.observe_upstream_response(failure_event, content_type="text/event-stream; charset=utf-8")
        # 向调用方逐项交付 failure_event
        yield failure_event


# 业务意图：Render a consistent protocol-shaped error response for domain failures.
def _error_response(error: DomainRuntimeError | GatewayError, protocol: str) -> JSONResponse:
    """Render a consistent protocol-shaped error response for domain failures."""
    # 调用 str 获取 message，供后续业务分支继续处理。
    message = str(error)
    # 调用 getattr 获取 details，供后续业务分支继续处理。
    details = getattr(error, "details", None)
    # 根据 error.code in {'CONTENT_INPUT_TOO_LARGE', 'CONTENT_MAX_CHARS_INVALID', 'CONTENT_M… 选择对应业务分支。
    if error.code in {
        # Invalid stream fields use localized static copy without echoing the submitted value.
        "stream_invalid",
        "stream_options_invalid",
        # 池忙错误属于本地网关状态，提供中英文提示但保留稳定机器码。
        "upstream_pool_busy",
        "account_cooling_down",
        "USER_LIMIT_BACKEND_UNAVAILABLE",
        "CONTENT_INPUT_TOO_LARGE",
        "CONTENT_MAX_CHARS_INVALID",
        "CONTENT_MASK_CONFIGURATION_INVALID",
        "CONTENT_MASK_CONTENT_UNSUPPORTED",
        "CONTENT_PROVIDER_MASK_UNSUPPORTED",
        "CONTENT_RULE_ACTION_INVALID",
        "CONTENT_DEFAULT_ACTION_INVALID",
    }:
        # 调用 get_message 获取 message，供后续业务分支继续处理。
        message = get_message(error.code, lang=_current_language.get(None), **(details or {}))
    # 授权理由使用同一双语目录；缺少翻译时保留稳定错误码，不泄露内部状态。
    elif error.code.startswith("LICENSE_"):
        # 缺失的文案保持错误码，避免返回未经本地化或未经审查的内部信息。
        localized = get_message(error.code, lang=_current_language.get(None), **(details or {}))
        # 依据 localized、error.code 区分处理路径，保证 _error_response 只执行适用分支
        if localized != error.code:
            # 保存 message 的阶段状态，供 _error_response 后续判断与输出复用
            message = localized

    # 准备 content，作为当前流程的中间状态或输出数据。
    # Direct protocol errors bypass exception handlers but still need stable diagnostic reasons.
    from app.core.request_logging import record_response

    # 调用 record_response 完成 _error_response 此阶段的边界操作
    record_response(error.status_code, error.code)
    # 固定 content 的字段类型边界，供构造与后续校验保持一致
    content: dict[str, Any]
    # Anthropic and OpenAI-compatible clients expect different top-level error shapes.
    if protocol == "anthropic_messages":
        # 准备 content，作为当前流程的中间状态或输出数据。
        content = {
            "type": "error",
            "error": {
                "type": "authentication_error" if error.status_code == 401 else "api_error",
                "message": message,
                "code": error.code,
            },
        }
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 准备 content，作为当前流程的中间状态或输出数据。
        content = {
            "error": {
                "message": message,
                "type": "authentication_error" if error.status_code == 401 else "gateway_error",
                "code": error.code,
            }
        }
    # 根据 details 选择对应业务分支。
    if details:
        # 准备 content['error']['details']，作为当前流程的中间状态或输出数据。
        content["error"]["details"] = details
    # 准备 headers，作为当前流程的中间状态或输出数据。
    headers = {"X-Bustoken-Accounting-Version": "1"}
    # User quota failures include a retry hint; other domain failures do not.
    if error.code in {"user_rate_exceeded", "USER_LIMIT_BACKEND_UNAVAILABLE"}:
        # 调用 str 获取 headers['Retry-After']，供后续业务分支继续处理。
        headers["Retry-After"] = str(getattr(error, "retry_after", None) or 60)
    # 依据 error.code 区分处理路径，保证 _error_response 只执行适用分支
    elif error.code in {"upstream_pool_busy", "account_cooling_down"}:
        # 尚未发出的本地池忙允许客户端稍后重试，提示秒数由普通/流式出口共同提供。
        headers["Retry-After"] = str(getattr(error, "retry_after", None) or 1)
    # 保留原协议、状态码和重试语义，错误体补与日志一致的入口编号。
    return JSONResponse(
        content=with_trace_id(content),
        status_code=error.status_code,
        headers=headers,
    )


# 业务意图：Scope allowlisted coding-client headers through both dispatch modes.
async def _dispatch(request: Request, protocol: str) -> Response:
    """Scope allowlisted coding-client headers through both dispatch modes."""

    # 复用共享边界 app.domains.accounting.client_context，避免在本模块复制其规则
    from app.domains.accounting.client_context import forwarding_context

    # 阶段对象保留在请求上，ContextVar 退出后异常处理器仍能识别上游是否开始。
    with forwarding_context(request.headers), gateway_dispatch_scope() as dispatch_state:
        # 保存 request.state.gateway_dispatch_state 的阶段状态，供 _dispatch 后续判断与输出复用
        request.state.gateway_dispatch_state = dispatch_state
        # 将 _dispatch_with_context、request、protocol 交还调用方，作为 _dispatch 的处理结果
        return await _dispatch_with_context(request, protocol)


# 业务意图：Build the runtime, dispatch one request, and map failures to HTTP responses.
async def _dispatch_with_context(request: Request, protocol: str) -> Response:
    """Build the runtime, dispatch one request, and map failures to HTTP responses."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # Validate client input before creating runtime dependencies or touching providers.
        await request_audit.emit(stage="credentials")
        # 调用 _api_key 获取 raw_key，供后续业务分支继续处理。
        raw_key = _api_key(request, protocol)
        # 调用 emit 完成当前阶段的外部交互或状态处理。
        await request_audit.emit(stage="body")
        # 调用 _body 获取 body，供后续业务分支继续处理。
        body = await _body(request, protocol)
        # Derive one explicit mode after validation; keep the original body intact for request hashing.
        streaming = body.get("stream") is True
        # 等待 request_audit.emit 完成 _dispatch_with_context 此阶段的边界操作
        await request_audit.emit(stage="runtime", request_model=body["model"][:128], streaming=streaming)
        # 调用 build_runtime 获取 runtime，供后续业务分支继续处理。
        runtime = await build_runtime()
        # 调用 emit 完成当前阶段的外部交互或状态处理。
        await request_audit.emit(stage="authentication")
        # 调用 GatewayOrchestrator 获取 gateway，供后续业务分支继续处理。
        gateway = GatewayOrchestrator(runtime)
        # 调用 get 获取 idempotency_key，供后续业务分支继续处理。
        idempotency_key = request.headers.get("Idempotency-Key")
        # 调用 get_client_ip 获取 client_ip，供后续业务分支继续处理。
        client_ip = get_client_ip(request)
        # Streaming and non-streaming attempts share admission but differ in response ownership.
        if streaming:
            # 调用 open_stream 获取 stream，供后续业务分支继续处理。
            stream = await gateway.open_stream(
                raw_key=raw_key,
                body=body,
                protocol=protocol,
                idempotency_key=idempotency_key,
                client_ip=client_ip,
            )
            # 正常流不查规则也不保存正文；首次错误时才从共享缓存加载映射。
            if context := request_audit.current.get():
                # 经 getattr 取得 context.response_provider_id，供 _dispatch_with_context 后续步骤使用
                context.response_provider_id = getattr(stream, "provider_id", None)
            # 经 GatewayStreamingResponse 取得 response，供 _dispatch_with_context 后续步骤使用
            response = GatewayStreamingResponse(stream, protocol)
            # 调用 update 完成当前阶段的外部交互或状态处理。
            response.headers.update(
                {
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no",
                    "X-Bustoken-Accounting-Version": "1",
                }
            )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return response
        # Non-streaming dispatch returns the already parsed provider payload and safe headers.
        result = await gateway.handle_non_stream(
            raw_key=raw_key,
            body=body,
            protocol=protocol,
            idempotency_key=idempotency_key,
            client_ip=client_ip,
        )
        # 调用 dict 获取 headers，供后续业务分支继续处理。
        headers = dict(result.headers)
        # 准备 headers['X-Bustoken-Accounting-Version']，作为当前流程的中间状态或输出数据。
        headers["X-Bustoken-Accounting-Version"] = "1"
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        # 正常响应不查询规则；显式错误载荷才按最终供应商加载映射。
        mapper = ResponseErrorMapper(getattr(result, "enterprise_id", None), getattr(result, "provider_id", None))
        # 保存 content 的阶段状态，供 _dispatch_with_context 后续判断与输出复用
        content = result.data
        # 依据 result.status_code、is_error_payload、content 区分处理路径，保证 _dispatch_with_context 只执行适用分支
        if result.status_code >= 400 or is_error_payload(content):
            # 没有 message 的错误仍补追踪和记录，但无需读取文案映射配置。
            if error_message_paths(content, http_error=result.status_code >= 400):
                # 异步调用完成后保留 mapper，供 _dispatch_with_context 后续步骤使用
                mapper = await load_mapper(mapper.enterprise_id, mapper.provider_id)
            # 经 with_trace_id 取得 content，供 _dispatch_with_context 后续步骤使用
            content = with_trace_id(content)
        # 将 _mapped_json_response、content、result.status_code、head… 交还调用方，作为 _dispatch_with_context 的处理结果
        return _mapped_json_response(content, result.status_code, headers, mapper)
    # Preserve provider response bodies/statuses when the adapter has a concrete HTTP error.
    except InputBoundaryError as exc:
        # 输入拒绝发生在 runtime 构建及账务派发之前。
        return input_error_response(request, exc)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except SnapshotLoadUnavailable:
        # Never advertise a safe retry after an earlier attempt may already have consumed quota.
        state = getattr(request.state, "gateway_dispatch_state", None)
        # 用 state.upstream_started 守住此处前置约束，不满足合法路径时立即拒绝继续
        if state is None or state.upstream_started:
            # 终止 _dispatch_with_context 此条失败路径，将异常交给调用方决定后续处理
            raise
        # 等待 request_audit.emit 完成 _dispatch_with_context 此阶段的边界操作
        await request_audit.emit(reason="SNAPSHOT_RELOAD_UNAVAILABLE")
        # 经 input_error_response 取得 overload_response，供 _dispatch_with_context 后续步骤使用
        overload_response = input_error_response(request, InputBoundaryError("SNAPSHOT_RELOAD_UNAVAILABLE", 503))
        # 通过 overload_response.headers.update 维护 _dispatch_with_context 的阶段集合，使后续成员处理基于最新状态
        overload_response.headers.update({"Retry-After": "1", "Cache-Control": "no-store"})
        # 将 overload_response 交还调用方，作为 _dispatch_with_context 的处理结果
        return overload_response
    # 捕获此处列出的异常，按该分支的规则处理失败
    except UpstreamResponseError as exc:
        # 调用 emit 完成当前阶段的外部交互或状态处理。
        # For a protocol error in a 2xx envelope, observe_upstream_response records the sanitized provider code.
        if not 200 <= exc.upstream_status < 300:
            await request_audit.emit(reason="upstream_http_error")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        mapper = await load_mapper(exc.enterprise_id, exc.provider_id)
        # 将 _upstream_response、exc、protocol、mapper 交还调用方，作为 _dispatch_with_context 的处理结果
        return _upstream_response(exc, protocol, mapper)
    # Gateway errors and runtime errors use the requested protocol's error envelope.
    except GatewayError as exc:
        # 调用 emit 完成当前阶段的外部交互或状态处理。
        await request_audit.emit(reason=exc.code[:64])
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error_response(exc, protocol)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except DomainRuntimeError as exc:
        # 调用 emit 完成当前阶段的外部交互或状态处理。
        await request_audit.emit(reason=exc.code[:64])
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error_response(exc, protocol)


# 业务意图：Serve the OpenAI Chat Completions compatibility endpoint.
@router.post(
    "/v1/chat/completions",
    responses={
        403: {"description": "The enabled account count exceeds the active signed license limit."},
        408: {"description": "Request body reception timed out."},
        413: {"description": "Request body exceeds its byte limit or content exceeds the safety character limit."},
        415: {"description": "Compressed request bodies are unsupported; send uncompressed content."},
        429: {"description": "Input admission or user rate limit is busy; follow Retry-After."},
    },
)
async def chat_completions(request: Request) -> Response:
    """Serve the OpenAI Chat Completions compatibility endpoint."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await _dispatch(request, "openai_chat")


# 业务意图：Serve the Anthropic Messages compatibility endpoint.
@router.post(
    "/v1/messages",
    responses={
        403: {"description": "The enabled account count exceeds the active signed license limit."},
        408: {"description": "Request body reception timed out."},
        413: {"description": "Request body exceeds its byte limit or content exceeds the safety character limit."},
        415: {"description": "Compressed request bodies are unsupported; send uncompressed content."},
        429: {"description": "Input admission or user rate limit is busy; follow Retry-After."},
    },
)
async def anthropic_messages(request: Request) -> Response:
    """Serve the Anthropic Messages compatibility endpoint."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await _dispatch(request, "anthropic_messages")


# 业务意图：Serve the OpenAI Responses compatibility endpoint.
@router.post(
    "/v1/responses",
    responses={
        403: {"description": "The enabled account count exceeds the active signed license limit."},
        408: {"description": "Request body reception timed out."},
        413: {"description": "Request body exceeds its byte limit or content exceeds the safety character limit."},
        415: {"description": "Compressed request bodies are unsupported; send uncompressed content."},
        429: {"description": "Input admission or user rate limit is busy; follow Retry-After."},
    },
)
async def openai_responses(request: Request) -> Response:
    """Serve the OpenAI Responses compatibility endpoint."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await _dispatch(request, "openai_responses")


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["router"]
