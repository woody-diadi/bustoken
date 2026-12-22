"""ASGI lifecycle audit, including early middleware rejects and actual stream completion."""

# 模块说明：实现 request_audit_middleware 的职责、边界和可观察行为。

# 装配 asyncio 依赖，使 request_audit_middleware 使用标准接口完成其职责
import asyncio

# 装配 uuid4 依赖，使 request_audit_middleware 使用标准接口完成其职责
from uuid import uuid4

# 装配 anyio 依赖，使 request_audit_middleware 使用标准接口完成其职责
import anyio

# 装配 ASGIApp, Message, Receive, Scope, Send 依赖，使 request_audit_middleware 使用标准接口完成其职责
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# 响应对照和员工报障均使用入口处同一个追踪编号。
from app.core.log_context import get_trace_id

# Share final business outcomes with file logs without changing HTTP or settlement state.
from app.core.request_logging import bind_request, record_response

# 复用共享边界 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit as audit

# 只选择实际发送的错误帧，普通 SSE 数据不会写入请求记录。
from app.domains.integrations.response_capture import SSEErrorCapture

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import utc_naive_now


# 准备 PATHS，作为当前流程的中间状态或输出数据。
PATHS = {
    "/v1/chat/completions": "openai_chat",
    "/v1/messages": "anthropic_messages",
    "/v1/responses": "openai_responses",
}


# 业务意图：Generate a server arrival ID before authentication and observe the entire response.
class RequestAuditMiddleware:
    """Generate a server arrival ID before authentication and observe the entire response."""

    # 实现 init 的业务逻辑，并保持调用方可观察的行为稳定。
    def __init__(self, app: ASGIApp) -> None:
        # 准备 self.app，作为当前流程的中间状态或输出数据。
        self.app = app

    # 实现 call 的业务逻辑，并保持调用方可观察的行为稳定。
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # 根据 scope['type'] != 'http' or scope.get('path') not in PATHS or scope.get('method')… 选择对应业务分支。
        if scope["type"] != "http" or scope.get("path") not in PATHS or scope.get("method") != "POST":
            # 调用 app 完成当前阶段的外部交互或状态处理。
            await self.app(scope, receive, send)
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 调用 AuditContext 获取 context，供后续业务分支继续处理。
        context = audit.AuditContext(
            {
                "id": uuid4().hex,
                "sequence": 0,
                "trace_id": get_trace_id(),
                "protocol": PATHS[scope["path"]],
                "stage": "arrival",
                "status": "started",
                "streaming": False,
                "replayed": False,
                "created_at": utc_naive_now().isoformat(),
            }
        )
        # 调用 set 获取 token，供后续业务分支继续处理。
        token = audit.current.set(context)
        # The server-generated arrival ID connects file summaries to immutable audit events.
        bind_request(audit_id=context.snapshot["id"])
        # 经 SSEErrorCapture 取得 error_events，供 __call__ 后续步骤使用
        error_events = SSEErrorCapture(context.client_capture)
        # 准备 disconnected, completed，作为当前流程的中间状态或输出数据。
        disconnected = completed = False
        # 准备 status，作为当前流程的中间状态或输出数据。
        status = None

        # 实现 observed receive 的业务逻辑，并保持调用方可观察的行为稳定。
        async def observed_receive() -> Message:
            # 明确当前作用域对外部状态的读写边界。
            nonlocal disconnected
            # 调用 receive 获取 message，供后续业务分支继续处理。
            message = await receive()
            # 根据 message['type'] == 'http.disconnect' and (not completed) 选择对应业务分支。
            if message["type"] == "http.disconnect" and not completed:
                # 准备 disconnected，作为当前流程的中间状态或输出数据。
                disconnected = True
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return message

        # 实现 observed send 的业务逻辑，并保持调用方可观察的行为稳定。
        async def observed_send(message: Message) -> None:
            # 明确当前作用域对外部状态的读写边界。
            nonlocal status, completed, disconnected
            # 根据 message['type'] == 'http.response.start' 选择对应业务分支。
            if message["type"] == "http.response.start":
                # 准备 status，作为当前流程的中间状态或输出数据。
                status = message["status"]
                # 客户端记录使用真实发送的内容类型，不根据上游错误格式猜测。
                headers = dict(message.get("headers", []))
                # 经 headers.get(…).decode 取得 context.client_capture.content_type，供 observed_send 后续步骤使用
                context.client_capture.content_type = headers.get(b"content-type", b"application/json").decode(
                    "latin-1"
                )
                # 准备 message，作为当前流程的中间状态或输出数据。
                message = {
                    **message,
                    "headers": [
                        *message.get("headers", []),
                        (b"x-request-audit-id", context.snapshot["id"].encode()),
                        (b"x-request-audit-recording", b"unavailable" if context.recording_failed else b"durable"),
                        (b"x-request-audit-recording-at", b"response-start"),
                    ],
                }
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 send 完成当前阶段的外部交互或状态处理。
                await send(message)
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except OSError:
                # 准备 disconnected，作为当前流程的中间状态或输出数据。
                disconnected = True
                # 显式终止当前流程并向上层传递可识别的错误。
                raise
            # send 成功后才选择错误内容；正常 HTTP 正文和 SSE 普通帧不进入快照。
            if message["type"] == "http.response.body":
                # 经 message.get 取得 body，供 observed_send 后续步骤使用
                body = message.get("body", b"")
                # 依据 context.client_capture.content_type.startswith 区分处理路径，保证 observed_send 只执行适用分支
                if context.client_capture.content_type.startswith("text/event-stream"):
                    # 调用 error_events.feed 完成 observed_send 此阶段的边界操作
                    error_events.feed(body, final=not message.get("more_body", False))
                # 依据 context.error_response、status 区分处理路径，保证 observed_send 只执行适用分支
                elif (status is not None and status >= 400) or context.error_response:
                    # 通过 context.client_capture.append 维护 observed_send 的阶段集合，使后续成员处理基于最新状态
                    context.client_capture.append(body)
            # 根据 message['type'] == 'http.response.body' and (not message.get('more_body', False)) 选择对应业务分支。
            if message["type"] == "http.response.body" and not message.get("more_body", False):
                # 准备 completed，作为当前流程的中间状态或输出数据。
                completed = True

        # 准备 failure，作为当前流程的中间状态或输出数据。
        failure = None
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 emit 完成当前阶段的外部交互或状态处理。
            await audit.emit()
            # 调用 app 完成当前阶段的外部交互或状态处理。
            await self.app(scope, observed_receive, observed_send)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except BaseException as exc:
            # 准备 failure，作为当前流程的中间状态或输出数据。
            failure = exc
            # 显式终止当前流程并向上层传递可识别的错误。
            raise
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 收尾只分类已成功发送的残余帧，绝不补入生成了但未发出的错误字节。
                error_events.feed(b"", final=True)
                # 准备 reason，作为当前流程的中间状态或输出数据。
                reason: str | None
                # 根据 disconnected or isinstance(failure, (asyncio.CancelledError, GeneratorExit)) 选择对应业务分支。
                if disconnected or isinstance(failure, (asyncio.CancelledError, GeneratorExit)):
                    # 准备 (outcome, reason)，作为当前流程的中间状态或输出数据。
                    outcome, reason = "disconnected", "client_disconnected"
                # 根据 failure is not None or not completed 选择对应业务分支。
                elif failure is not None or not completed:
                    # 准备 (outcome, reason)，作为当前流程的中间状态或输出数据。
                    outcome, reason = "failed", context.snapshot.get("reason") or "response_interrupted"
                # 根据 status is not None and status >= 400 选择对应业务分支。
                elif status is not None and status >= 400:
                    # 准备 (outcome, reason)，作为当前流程的中间状态或输出数据。
                    outcome, reason = (
                        "rejected" if status < 500 else "failed",
                        context.snapshot.get("reason") or context.error_reason or f"http_{status}",
                    )
                # 根据 context.snapshot.get('gateway_status') == 'unknown_usage' 选择对应业务分支。
                elif error_events.error_code is not None or context.error_response:
                    # Error frames override completed transport/accounting; billing remains a separate field.
                    outcome = error_events.error_outcome if error_events.error_code else "failed"
                    # 保存 reason 的阶段状态，供 __call__ 后续判断与输出复用
                    reason = (
                        error_events.error_code
                        or context.error_reason
                        or context.snapshot.get("reason")
                        or "upstream_response_error"
                    )
                # 依据 context.snapshot.get 区分处理路径，保证 __call__ 只执行适用分支
                elif context.snapshot.get("gateway_status") == "unknown_usage":
                    # 准备 (outcome, reason)，作为当前流程的中间状态或输出数据。
                    outcome, reason = "indeterminate", "upstream_usage_unknown"
                # 根据 context.snapshot.get('gateway_status') == 'failed' 选择对应业务分支。
                elif context.snapshot.get("gateway_status") == "failed":
                    # 准备 (outcome, reason)，作为当前流程的中间状态或输出数据。
                    outcome, reason = "failed", context.snapshot.get("reason") or "gateway_failed"
                # 依据 context.settlement_handoff、context.snapshot.get 区分处理路径，保证 __call__ 只执行适用分支
                elif (
                    context.snapshot.get("gateway_status") == "accounting_pending"
                    and context.settlement_handoff is not None
                    and context.settlement_handoff[0] == context.snapshot.get("request_id")
                ):
                    # Successful HTTP delivery plus committed evidence is final
                    # for this response. The financial status remains pending;
                    # ordinary pending/unknown/error/disconnect paths stay distinct.
                    outcome, reason = "completed", context.snapshot.get("reason")
                # 根据 context.snapshot.get('gateway_status') not in {None, 'accounted', 'released'} 选择对应业务分支。
                elif context.snapshot.get("gateway_status") not in {None, "accounted", "released"}:
                    # 准备 (outcome, reason)，作为当前流程的中间状态或输出数据。
                    outcome, reason = "indeterminate", "gateway_result_pending"
                # 处理前置分支未命中后的兜底路径，并完成必要收尾。
                else:
                    # 准备 (outcome, reason)，作为当前流程的中间状态或输出数据。
                    outcome, reason = "completed", context.snapshot.get("reason")
                # 在受控上下文中执行操作，退出时自动释放或提交资源。
                # Only bounded metadata enters file logs; error evidence stays in the audit snapshots.
                reason = reason[:64] if reason else None
                # 调用 record_response 完成 __call__ 此阶段的边界操作
                record_response(status or 500, reason, outcome=outcome)
                # 把资源使用限定在 anyio.CancelScope(shield=True) 内，退出时交还上下文管理器收尾
                with anyio.CancelScope(shield=True):
                    # 调用 emit 完成当前阶段的外部交互或状态处理。
                    await audit.emit(
                        status=outcome,
                        http_status=status or (500 if failure else None),
                        reason=reason,
                        finished_at=utc_naive_now().isoformat(),
                        # 本地拒绝与未处理响应以实际正文作为映射前基线；历史数据不会伪造。
                        upstream_response=(
                            context.upstream_capture if context.upstream_capture.total_bytes else context.client_capture
                        ).snapshot(complete=completed),
                        client_response=context.client_capture.snapshot(complete=completed),
                        response_provider_id=context.response_provider_id,
                        mapped_rule_ids=context.mapped_rule_ids,
                    )
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            finally:
                # 调用 reset 完成当前阶段的外部交互或状态处理。
                audit.current.reset(token)
