"""
Live production streaming over the durable gateway state machine.

网关 SSE/流式响应中继与终态收尾。

流式与非流式的核心差异：用量在流结束后才可最终结算；断连/取消需进入 unknown 恢复路径。
"""

# 模块说明：实现 gateway_streaming 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 gateway_streaming 使用标准接口完成其职责
import asyncio

# 显式关闭嵌套异步生成器，避免断连后等待事件循环回收。
from collections.abc import AsyncGenerator

# 装配 aclosing 依赖，使 gateway_streaming 使用标准接口完成其职责
from contextlib import aclosing

# 装配 json 依赖，使 gateway_streaming 使用标准接口完成其职责
import json

# 装配 Any 依赖，使 gateway_streaming 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# Optional timing retains only fixed labels and identifier digests.
from app.core import performance

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 本地策略拒绝也是客户端错误事件，必须携带当前请求的日志编号。
from app.core.response import with_trace_id

# 开流失败保留真实上游 HTTP 错误，统一由代理出口补充本次请求的追踪编号。
from app.domains.accounting.gateway import GatewayError, UpstreamResponseError, dispatch_budget

# 复用共享边界 app.domains.accounting.gateway_admission，避免在本模块复制其规则
from app.domains.accounting.gateway_admission import GatewayAdmissionResult

# 流式开流和中继使用同一任务持有周期续租责任。
from app.domains.accounting.gateway_heartbeat import PeriodicHeartbeat

# 复用共享边界 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import (
    RETRY_TARGET_UNAVAILABLE,
    ConsumptionDisposition,
    GatewayAttemptState,
    GatewayStateError,
    GatewayStateMachine,
    RequestLifecycleStatus,
    UpstreamDispatchCommand,
    UpstreamDispatchError,
    # Freeze at the upstream boundary, before output validation or cleanup changes elapsed time.
    finish_attempt_timing,
)

# 复用共享边界 app.domains.integrations.content_safety，避免在本模块复制其规则
from app.domains.integrations.content_safety import (
    ContentSafetyRejectedError,
    record_stream_validation_skip,
    stream_output_validation_enabled,
    validate_content,
)

# Cleanup tasks remain joined by the stream owner, including repeated disconnect cancellation.
from app.utils.task_cleanup import finish_owned


# 业务意图：将一个响应载荷编码为 SSE data 事件，并追加 ``[DONE]`` 结束事件。
def _sse_payload(payload: Any) -> bytes:
    """将一个响应载荷编码为 SSE data 事件，并追加 ``[DONE]`` 结束事件。

    Args:
        payload: 可由 ``json.dumps`` 序列化的响应载荷。

    Returns:
        包含 JSON data 事件和结束事件的 UTF-8 字节串。
    """
    # 保留非 ASCII 字符并使用紧凑分隔符，避免无关空白改变传输内容。
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
    # 用空行分隔两个 SSE 事件，明确告知客户端当前响应流已经结束。
    return b"data: " + encoded + b"\n\ndata: [DONE]\n\n"


# 业务意图：构造包含内容策略错误对象的 SSE data 帧。
def _policy_error_event(code: str) -> bytes:
    """构造包含内容策略错误对象的 SSE data 帧。

    Args:
        code: 下游用于识别策略结果的错误码。

    Returns:
        经过 ``_sse_payload`` 编码、包含错误对象和 ``[DONE]`` 的字节串。
    """
    # 保持错误事件使用与普通响应相同的 SSE 封装，客户端可以按同一流协议读取。
    return _sse_payload(
        with_trace_id(
            {
                "error": {
                    "message": "content policy rejected the upstream response",
                    "type": "content_policy_error",
                    "code": code,
                }
            }
        )
    )


# 业务意图：Relay exact upstream chunks and durably settle every terminal path.
class LiveGatewayStream:
    """
    Relay exact upstream chunks and durably settle every terminal path.

    实时网关流：中继上游 SSE/字节并在终态触发结算或 unknown。

    ``iter_bytes`` 只负责流传输和终态分流；用量证据的解释、持久化和额度结算由
    ``GatewayStateMachine`` 负责。流结束时还要关闭上游句柄并释放用户限流租约。
    """

    # 业务意图：绑定上游流、状态机、当前 request/attempt、准入上下文和限流租约。
    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        machine: GatewayStateMachine,
        upstream_stream: Any,
        request: Any,
        attempt: GatewayAttemptState,
        admission: GatewayAdmissionResult,
        protocol: str,
        limiter: Any,
        heartbeat_seconds: float | None = None,
    ) -> None:
        """绑定上游流、状态机、当前 request/attempt、准入上下文和限流租约。"""
        # 准备 self._session_factory，作为当前流程的中间状态或输出数据。
        self._session_factory = session_factory
        # 准备 self._machine，作为当前流程的中间状态或输出数据。
        self._machine = machine
        # 准备 self._upstream，作为当前流程的中间状态或输出数据。
        self._upstream = upstream_stream
        # 准备 self._request，作为当前流程的中间状态或输出数据。
        self._request = request
        # 准备 self._attempt，作为当前流程的中间状态或输出数据。
        self._attempt = attempt
        # 准备 self._admission，作为当前流程的中间状态或输出数据。
        self._admission = admission
        # 准备 self._protocol，作为当前流程的中间状态或输出数据。
        self._protocol = protocol
        # 准备 self._limiter，作为当前流程的中间状态或输出数据。
        self._limiter = limiter
        # 准备 self._heartbeat_seconds，作为当前流程的中间状态或输出数据。
        # 不按 chunk 到达重置心跳；普通与流式使用统一配置，显式注入仍优先。
        self._heartbeat_seconds = (
            settings.GATEWAY_HEARTBEAT_INTERVAL_SECONDS if heartbeat_seconds is None else heartbeat_seconds
        )
        # 独立任务跨越开流、持续输出和客户端背压，直到终态前显式停止。
        self._keepalive = PeriodicHeartbeat(self._heartbeat, interval=self._heartbeat_seconds)
        # 准备 self._finalized，作为当前流程的中间状态或输出数据。
        self._finalized = False
        # 准备 self._released，作为当前流程的中间状态或输出数据。
        self._released = False
        # One terminal cleanup owner survives cancellation and is shared by response/iterator closure.
        self._close_task: asyncio.Task[None] | None = None
        # 保存 self._disconnect_task 的阶段状态，供 __init__ 后续判断与输出复用
        self._disconnect_task: asyncio.Task[None] | None = None

    @property
    def enterprise_id(self) -> int | None:
        """Expose the authenticated attempt scope for response mapping."""
        return self._attempt.enterprise_id

    @property
    def provider_id(self) -> int | None:
        """Expose the provider that actually owns this stream."""
        # 重试换号后使用最终流的供应商身份，不沿用第一轮候选供应商。
        return self._attempt.provider_id

    # Time the existing boundary without changing its transaction or exception semantics.
    @performance.timed("upstream.open")
    async def open(self, command: UpstreamDispatchCommand) -> None:
        """等待上游开流时即续租，成功后将同一心跳任务交给字节中继。"""

        async def acquire_upstream() -> None:
            """Adopt the returned handle before the I/O task completes or its parent is cancelled."""
            # A completed open can race cancellation of keepalive.wait; never discard its successful result.
            self._upstream = await self._machine.open_upstream_stream(command)

        # 网络发送权已由 prepare_stream_attempt 持久化，等待响应头也占用并发槽。
        self._keepalive.start()
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 self._keepalive.wait 完成 open 此阶段的边界操作
            await self._keepalive.wait(acquire_upstream())
            # 调用 self._keepalive.check 完成 open 此阶段的边界操作
            self._keepalive.check()
        # 捕获此处列出的异常，按该分支的规则处理失败
        except BaseException:
            # Failed opens also have an observed duration, independent of heartbeat cleanup.
            self._attempt = finish_attempt_timing(self._attempt)
            # 开流失败由适配器决定重试或 unknown；任何分流前必须停掉旧心跳。
            await self._keepalive.stop()
            # 终止 open 此条失败路径，将异常交给调用方决定后续处理
            raise

    async def _close_upstream(self) -> None:
        """只有已取得上游句柄时才关闭网络流。"""
        # 等待响应头期间尚无句柄，网络协程由 keepalive.wait 负责取消和回收。
        if self._upstream is not None:
            # 完成 self._upstream.aclose 的资源收尾，避免 _close_upstream 结束后继续占用该资源
            await self._upstream.aclose()

    # 业务意图：按输出校验配置中继流，并在成功、上游失败或客户端断连时进入对应收尾路径。
    async def iter_bytes(self) -> AsyncGenerator[bytes, None]:
        """按输出校验配置中继流，并在成功、上游失败或客户端断连时进入对应收尾路径。

        启用输出校验时先收集完整字节流，校验通过或产生策略错误事件后才开始回放；
        未启用时边读取边转发。成功读取结束调用 ``_complete``，已识别的
        ``UpstreamDispatchError`` 调用 ``_fail``，取消或其他异常调用 ``_disconnect``。

        Yields:
            经校验路径或实时中继路径得到的响应字节块。
        """
        # 直接构造的流在开始消费时启动；适配器开流时已启动的任务保持连续运行。
        self._keepalive.start()
        # 将读取、校验和状态机终态处理放入同一异常分流范围，确保资源最终进入清理。
        try:
            # 调用 _validation_enabled 获取 validate_output，供后续业务分支继续处理。
            validate_output = await self._validation_enabled()
            # 开启输出策略校验时必须先完整缓冲，避免把未校验的半流发送给客户端。
            if validate_output:
                # 调用 _buffer_validated_stream 获取 chunks，供后续业务分支继续处理。
                chunks = await self._buffer_validated_stream()
                # 缓冲/校验完成后才写入成功终态；策略错误事件也会沿用该终态处理。
                await self._complete()
                # 按原始顺序回放校验路径产出的每个字节块。
                for chunk in chunks:
                    # 执行当前表达式，保持其副作用和初始化时序。
                    yield chunk
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 未启用输出校验时，边等待上游边把非空块交给响应层。
                async with aclosing(self._relay_chunks()) as relay:
                    # 外层在 yield 处关闭时也要显式关闭内层中继。
                    async for chunk in relay:
                        # 向调用方逐项交付 chunk
                        yield chunk
                # 上游读取结束后，心跳在成功结算之前停止。
                await self._complete()
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except asyncio.CancelledError:
            # 当前任务被取消通常表示客户端断连；先尝试断连收尾，收尾正常完成后再传播取消。
            await self._disconnect()
            # 显式终止当前流程并向上层传递可识别的错误。
            raise
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except UpstreamDispatchError as error:
            # 上游已明确分类的派发错误交给状态机判断可消费性，收尾正常完成后保留原异常。
            await self._fail(error)
            # 显式终止当前流程并向上层传递可识别的错误。
            raise
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except BaseException:
            # 其他异常（包括生成器关闭）无法在这里确认用量，进入断连恢复路径；收尾异常按实际结果传播。
            await self._disconnect()
            # 显式终止当前流程并向上层传递可识别的错误。
            raise
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # The response also closes never-started streams; both paths join the same cleanup owner.
            await self.aclose()

    async def aclose(self) -> None:
        """Join terminal recovery, upstream close and lease release before returning ownership."""
        # Creating the task before the first await prevents competing callers from duplicating cleanup.
        if self._close_task is None:
            # 经 asyncio.create_task 取得 self._close_task，供 aclose 后续步骤使用
            self._close_task = asyncio.create_task(self._close(), name="gateway-stream-close")
        # 等待 finish_owned 完成 aclose 此阶段的边界操作
        await finish_owned(self._close_task)

    async def _close(self) -> None:
        """Release every owned resource even when one cleanup operation fails."""
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # A never-consumed response still crossed the send fence and must retain unknown liability.
            await self._disconnect()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 等待 self._close_upstream 完成 _close 此阶段的边界操作
                await self._close_upstream()
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 等待 self.release 完成 _close 此阶段的边界操作
                await self.release()

    async def _relay_chunks(self) -> AsyncGenerator[bytes, None]:
        """按原始边界中继字节；续租计时独立于读取速度和下游背压。"""
        # 每次只启动一个读取，心跳失败或取消时 wait 会先取消并等待该读取退出。
        async with aclosing(self._upstream.iter_bytes().__aiter__()) as iterator:
            # 逐轮处理 此处限定的输入，使 _relay_chunks 按声明的范围推进
            while True:
                # 调用 self._keepalive.check 完成 _relay_chunks 此阶段的边界操作
                self._keepalive.check()
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 异步调用完成后保留 chunk，供 _relay_chunks 后续步骤使用
                    chunk = await self._keepalive.wait(iterator.__anext__())
                # 捕获此处列出的异常，按该分支的规则处理失败
                except StopAsyncIteration:
                    # End timing before buffered output validation or settlement begins.
                    self._attempt = finish_attempt_timing(self._attempt)
                    # 读取结束与续租失败同时发生时不能进入成功结算。
                    self._keepalive.check()
                    # 结束当前循环，继续执行循环后的步骤
                    break
                # 捕获此处列出的异常，按该分支的规则处理失败
                except BaseException:
                    # Freeze before the upstream iterator's own asynchronous close can add delay.
                    self._attempt = finish_attempt_timing(self._attempt)
                    # 终止 _relay_chunks 此条失败路径，将异常交给调用方决定后续处理
                    raise
                # A downstream disconnect can occur while suspended at yield, before the next read.
                try:
                    # 调用 self._keepalive.check 完成 _relay_chunks 此阶段的边界操作
                    self._keepalive.check()
                    # 依据 chunk 区分处理路径，保证 _relay_chunks 只执行适用分支
                    if chunk:
                        # 向调用方逐项交付 chunk
                        yield chunk
                # 捕获此处列出的异常，按该分支的规则处理失败
                except BaseException:
                    # 经 finish_attempt_timing 取得 self._attempt，供 _relay_chunks 后续步骤使用
                    self._attempt = finish_attempt_timing(self._attempt)
                    # 终止 _relay_chunks 此条失败路径，将异常交给调用方决定后续处理
                    raise

    # 业务意图：缓冲完整上游流、按企业策略校验后返回可回放的字节块。
    async def _buffer_validated_stream(self) -> list[bytes]:
        """缓冲完整上游流、按企业策略校验后返回可回放的字节块。

        超过配置字节上限时继续读完并返回策略错误事件；内容被策略阻断时提交校验事件，
        返回错误 SSE，而不是把未校验的上游半包交给客户端；校验通过时仍回放原始块。

        Returns:
            原始字节块、策略错误事件或超限错误事件组成的回放列表。
        """
        # 准备 chunks，作为当前流程的中间状态或输出数据。
        chunks: list[bytes] = []
        # 准备 size，作为当前流程的中间状态或输出数据。
        size = 0
        # 准备 too_large，作为当前流程的中间状态或输出数据。
        too_large = False
        # 逐块读取上游并累计字节数；超限后仍需消费中继以完成上游迭代和资源清理。
        try:
            # 遍历 self._relay_chunks()，逐项执行当前集合的处理逻辑。
            # 缓冲失败或策略异常退出时也等待底层迭代器关闭。
            async with aclosing(self._relay_chunks()) as relay:
                # 逐轮处理 relay，使 _buffer_validated_stream 按声明的范围推进
                async for chunk in relay:
                    # 调用 len 获取 size，供后续业务分支继续处理。
                    size += len(chunk)
                    # 累计大小超过配置上限后丢弃此前缓存，后续块也不再加入列表。
                    if size > settings.CONTENT_SAFETY_STREAM_MAX_BYTES:
                        # 调用 clear 完成当前阶段的外部交互或状态处理。
                        chunks.clear()
                        # 准备 too_large，作为当前流程的中间状态或输出数据。
                        too_large = True
                    # 尚未超限时保存原始块；too_large 为真后通过此分支保护避免继续累积内存。
                    elif not too_large:
                        # 调用 append 完成当前阶段的外部交互或状态处理。
                        chunks.append(chunk)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except BaseException:
            # 调用 _record_validation_skip 完成当前阶段的外部交互或状态处理。
            await self._record_validation_skip("stream_interrupted")
            # 显式终止当前流程并向上层传递可识别的错误。
            raise
        # 超限不进入内容校验，返回一个可直接发送的策略错误事件。
        if too_large:
            # 调用 _record_validation_skip 完成当前阶段的外部交互或状态处理。
            await self._record_validation_skip("stream_too_large")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return [_policy_error_event("content_stream_too_large")]
        # 未超限时按原顺序拼接完整流，供内容策略以 UTF-8 替换解码后的文本检查。
        raw = b"".join(chunks)
        # 会话上下文管理数据库会话；校验事件的提交由本方法显式完成。
        async with self._session_factory() as session:
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 以准入身份、请求、协议、模型和 output 阶段信息记录这次流式输出校验。
                await validate_content(
                    session,
                    enterprise_id=int(self._admission.authenticated.key.enterprise_id),
                    user_id=int(self._admission.authenticated.user.id),
                    access_key_id=int(self._admission.authenticated.key.id),
                    request_id=self._request.request_id,
                    protocol=self._protocol,
                    model=str(self._admission.outbound_body.get("model") or ""),
                    stage="output",
                    value=raw.decode("utf-8", errors="replace"),
                )
                # 通过校验后提交可能写入的校验事件，再回放原始块。
                await session.commit()
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except ContentSafetyRejectedError as error:
                # block 仍会先提交拒绝事件，然后用策略错误码替代上游内容回放。
                await session.commit()
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return [_policy_error_event(error.reason_code)]
        # 校验通过且事务提交完成，返回原始块供 iter_bytes 按顺序回放。
        return chunks

    # 业务意图：查询当前企业是否要求流式响应先缓冲再进行 output 内容校验。
    async def _validation_enabled(self) -> bool:
        """查询当前企业是否要求流式响应先缓冲再进行 output 内容校验。"""

        # 复用共享边界 app.domains.integrations.content_safety_coverage，避免在本模块复制其规则
        from app.domains.integrations.content_safety_coverage import output_validation_available

        # 根据 output_validation_available 识别可提前完成的路径，避免继续执行后续步骤
        if not output_validation_available():
            # 将 stream_output_validation_enabled、int、self._admission.… 交还调用方，作为 _validation_enabled 的处理结果
            return await stream_output_validation_enabled(
                None,
                enterprise_id=int(self._admission.authenticated.key.enterprise_id),
                audit_context=self._content_audit_context(),
            )
        # 每次流请求读取当前企业启用且未逻辑删除的策略配置。
        async with self._session_factory() as session:
            # 调用 stream_output_validation_enabled 获取 enabled，供后续业务分支继续处理。
            enabled = await stream_output_validation_enabled(
                session,
                enterprise_id=int(self._admission.authenticated.key.enterprise_id),
                audit_context=self._content_audit_context(),
            )
            # 根据 not enabled 选择对应业务分支。
            if not enabled:
                # 调用 commit 完成当前阶段的外部交互或状态处理。
                await session.commit()
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return enabled

    # 业务意图：复用当前请求身份关联输出阶段，不生成另一条请求 ID。
    def _content_audit_context(self) -> dict[str, Any]:
        """复用当前请求身份关联输出阶段，不生成另一条请求 ID。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "user_id": int(self._admission.authenticated.user.id),
            "access_key_id": int(self._admission.authenticated.key.id),
            "request_id": self._request.request_id,
            "protocol": self._protocol,
            "model": str(self._admission.outbound_body.get("model") or ""),
        }

    # 业务意图：输出未进入评估器时仍提交一条带原因的阶段事件。
    async def _record_validation_skip(self, reason: str) -> None:
        """输出未进入评估器时仍提交一条带原因的阶段事件。"""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._session_factory() as session:
            # 调用 record_stream_validation_skip 完成当前阶段的外部交互或状态处理。
            await record_stream_validation_skip(
                session,
                enterprise_id=int(self._admission.authenticated.key.enterprise_id),
                reason=reason,
                audit_context=self._content_audit_context(),
            )
            # 调用 commit 完成当前阶段的外部交互或状态处理。
            await session.commit()

    async def _heartbeat(self) -> None:
        """续租全部责任；失败时立刻关闭上游并将异常留给请求收尾。"""
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # PeriodicHeartbeat supplies the single deadline; its cancellation must still close a stalled upstream.
            self._attempt = await self._machine.heartbeat(self._attempt)
            # 依据 self._limiter 区分处理路径，保证 _heartbeat 只执行适用分支
            if self._limiter is not None:
                # 等待 self._limiter.renew 完成 _heartbeat 此阶段的边界操作
                await self._limiter.renew(self._admission.user_limit_lease)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except (Exception, asyncio.CancelledError):
            # 客户端背压可能暂停生成器；独立任务仍必须及时停止供应商输出。
            await self._close_upstream()
            # 终止 _heartbeat 此条失败路径，将异常交给调用方决定后续处理
            raise

    # 业务意图：把正常结束时收集的上游证据交给状态机，执行持久化和额度结算。
    # Time the existing boundary without changing its transaction or exception semantics.
    @performance.timed("stream.settle")
    async def _complete(self) -> None:
        """把正常结束时收集的上游证据交给状态机，执行持久化和额度结算。"""
        # 同一流可能因多层收尾重复进入；已终态时不重复结算或改变状态。
        if self._finalized:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 先确认续租正常，再收回任务；结算期间不再写入活跃心跳。
        self._keepalive.check()
        # 完成 self._keepalive.stop 的资源收尾，避免 _complete 结束后继续占用该资源
        await self._keepalive.stop()
        # A renewal failing during cooperative stop cannot become a successful accounting completion.
        self._keepalive.check()
        # 保存 self._finalized 的阶段状态，供 _complete 后续判断与输出复用
        self._finalized = True

        # 状态机负责从证据提取 usage、持久化证据并按 final_attempt 结算预冻结额度。
        from app.domains.integrations import request_audit

        # 调用 emit 完成当前阶段的外部交互或状态处理。
        await request_audit.emit(stage="settlement")
        # 调用 complete_stream_attempt 获取 result，供后续业务分支继续处理。
        result = await self._machine.complete_stream_attempt(
            self._request,
            self._attempt,
            self._upstream.evidence(),
            final_attempt=True,
        )
        # Completion returned after durable accounting; terminal audit follows separately.
        performance.mark("settlement.done")
        # 根据 result is not None 选择对应业务分支。
        if result is not None:
            # 调用 emit 完成当前阶段的外部交互或状态处理。
            await request_audit.emit(gateway_status=result.request.status.value)

    # 业务意图：把已分类的上游派发错误交给状态机，按消费处置决定失败或 unknown 收尾。
    # Time the existing boundary without changing its transaction or exception semantics.
    @performance.timed("stream.fail")
    async def _fail(self, error: UpstreamDispatchError) -> None:
        """把已分类的上游派发错误交给状态机，按消费处置决定失败或 unknown 收尾。"""
        # Freeze before awaiting cleanup; a concurrent heartbeat shares this same timer.
        self._attempt = finish_attempt_timing(self._attempt)
        # 上游错误收尾不能与旧心跳并发修改 attempt。
        await self._keepalive.stop()
        # 已经完成过终态处理时不再次改写 request/attempt 状态。
        if self._finalized:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 准备 self._finalized，作为当前流程的中间状态或输出数据。
        self._finalized = True
        # 状态机根据 error.disposition 和 retryable 保存可确认的未消费结果，或标记 unknown_usage。
        await self._machine.fail_stream_attempt(
            self._request,
            self._attempt,
            error,
            final_attempt=True,
        )

    # 业务意图：处理客户端断连：尝试关闭当前上游句柄，再由状态机尝试取消并保留不确定责任。
    async def _disconnect(self) -> None:
        """处理客户端断连：尝试关闭当前上游句柄，再由状态机尝试取消并保留不确定责任。"""
        # Recovery has its own owner; repeated cancellation cannot skip the durable unknown transition.
        if self._disconnect_task is None and not self._finalized:
            # 经 asyncio.create_task 取得 self._disconnect_task，供 _disconnect 后续步骤使用
            self._disconnect_task = asyncio.create_task(self._disconnect_owned(), name="gateway-stream-disconnect")
        # 依据 self._disconnect_task 区分处理路径，保证 _disconnect 只执行适用分支
        if self._disconnect_task is not None:
            # 等待 finish_owned 完成 _disconnect 此阶段的边界操作
            await finish_owned(self._disconnect_task)

    # Time the existing boundary without changing its transaction or exception semantics.
    @performance.timed("stream.disconnect")
    async def _disconnect_owned(self) -> None:
        """Stop renewal before applying the existing cancellation evidence rules."""
        # Closing/cancelling the upstream may itself wait, so measure the observed interruption first.
        self._attempt = finish_attempt_timing(self._attempt)
        # 回收心跳后再处理取消证据，避免释放租约后仍收到一次续期。
        await self._keepalive.stop()
        # 重复的取消、生成器关闭或 finally 不应再次执行断连收尾。
        if self._finalized:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 准备 self._finalized，作为当前流程的中间状态或输出数据。
        self._finalized = True
        # 关闭句柄失败也不能跳过取消证据处理，否则失效 attempt 会遗留活跃状态。
        try:
            # 等待 self._close_upstream 完成 _disconnect_owned 此阶段的边界操作
            await self._close_upstream()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 等待 self._machine.disconnect_stream_attempt 完成 _disconnect_owned 此阶段的边界操作
            await self._machine.disconnect_stream_attempt(self._request, self._attempt)

    # 业务意图：至多调用一次外部接口释放用户限流租约；上游句柄由 ``iter_bytes`` 的 finally 关闭。
    async def release(self) -> None:
        """至多调用一次外部接口释放用户限流租约；上游句柄由 ``iter_bytes`` 的 finally 关闭。"""
        # 未开始消费就释放的流也必须结束开流阶段移交的心跳任务。
        await self._keepalive.stop()
        # 多条异常和 finally 路径可能同时调用 release，只有第一次执行外部释放。
        if self._released:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 准备 self._released，作为当前流程的中间状态或输出数据。
        self._released = True
        # 未配置用户限流器时没有需要释放的租约。
        # 标志在调用前设置；外部释放若抛错会向上传播，后续调用也不会自动重试。
        if self._limiter is not None:
            # 调用 release 完成当前阶段的外部交互或状态处理。
            await self._limiter.release(self._admission.user_limit_lease)


# 业务意图：Admit, fence, retry stream-open failures, then transfer byte ownership.
class ProductionGatewayStreamAdapter:
    """
    Admit, fence, retry stream-open failures, then transfer byte ownership.

    流式生产适配器：完成准入、状态机 admit、开流重试后移交 LiveGatewayStream。

    只有成功返回 ``LiveGatewayStream`` 后，响应流的上游句柄和限流租约才交给该对象负责；
    适配器自身异常路径只释放准入阶段占用的用户限流租约。
    """

    # 业务意图：注入准入服务、状态机、数据库会话工厂和用户限流器。
    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        admission: Any,
        machine: GatewayStateMachine,
        user_request_limiter: Any,
        heartbeat_seconds: float | None = None,
    ) -> None:
        """注入准入服务、状态机、数据库会话工厂和用户限流器。"""
        # 准备 self._session_factory，作为当前流程的中间状态或输出数据。
        self._session_factory = session_factory
        # 准备 self._admission，作为当前流程的中间状态或输出数据。
        self._admission = admission
        # 准备 self._machine，作为当前流程的中间状态或输出数据。
        self._machine = machine
        # 准备 self._limiter，作为当前流程的中间状态或输出数据。
        self._limiter = user_request_limiter
        # 开流和输出必须使用同一周期，不能在移交时重置计时。
        # 不按 chunk 到达重置心跳；普通与流式使用统一配置，显式注入仍优先。
        self._heartbeat_seconds = (
            settings.GATEWAY_HEARTBEAT_INTERVAL_SECONDS if heartbeat_seconds is None else heartbeat_seconds
        )

    # 业务意图：执行流式请求准入、状态创建、开流重试，并返回拥有上游字节流的对象。
    async def __call__(
        self,
        *,
        raw_key: str,
        body: dict[str, Any],
        protocol: str,
        idempotency_key: str | None,
        client_ip: str | None,
        **_kwargs: Any,
    ) -> LiveGatewayStream:
        """执行流式请求准入、状态创建、开流重试，并返回拥有上游字节流的对象。

        准入服务负责 raw key 鉴权、输入校验、额度预冻结和路由快照；本方法负责把准入结果
        交给状态机、拒绝重放/关窗请求，并只在 stream-open 阶段对可重试错误切换 attempt。
        返回 ``LiveGatewayStream`` 后，字节中继、终态结算和资源释放由该对象负责。
        """
        # 准备 admission，作为当前流程的中间状态或输出数据。
        admission: GatewayAdmissionResult | None = None
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 准入复制请求体并以 stream=True 执行鉴权、内容校验、限流和预冻结流程。
            admission = await self._admission(
                raw_key=raw_key,
                body=dict(body),
                protocol=protocol,
                idempotency_key=idempotency_key,
                client_ip=client_ip,
                stream=True,
            )
            # 准备 request，作为当前流程的中间状态或输出数据。
            request = admission.replay_request
            # replay_request 非空表示幂等键命中了已有请求；否则需要用 command 创建状态机请求。
            replayed = request is not None

            # 复用共享边界 app.domains.integrations，避免在本模块复制其规则
            from app.domains.integrations import request_audit

            # 调用 emit 完成当前阶段的外部交互或状态处理。
            await request_audit.emit(stage="admission")
            # 没有重放请求时必须存在 command；缺失表示准入实现与适配器契约不一致。
            if request is None:
                # 根据 admission.command is None 选择对应业务分支。
                if admission.command is None:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise GatewayError("gateway_admission_contract_invalid", status_code=503)
                # 调用 admit 获取 (request, replayed)，供后续业务分支继续处理。
                request, replayed = await self._machine.admit(admission.command)
            # 调用 emit 完成当前阶段的外部交互或状态处理。
            await request_audit.emit(
                request_id=request.request_id, replayed=replayed, gateway_status=request.status.value, stage="upstream"
            )
            # 重放请求不取得新的网络发送权，避免同一幂等请求并发重复发送。
            if replayed and request.failure_code in {
                "quota_cycle_wait_timed_out",
                "quota_cycle_wait_cancelled",
                "quota_cycle_quote_changed",
            }:
                raise GatewayError(request.failure_code, status_code=409)
            if replayed:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayError("idempotent_request_in_progress", status_code=409)
            # 配额周期正在关闭时拒绝新的流式 attempt，不进入账户选择和上游开流。
            if request.status is RequestLifecycleStatus.WAITING_QUOTA_CYCLE:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayError("quota_cycle_closing", status_code=409)
            # 有 admission_context 时使用其可计费 attempt 上限；缺失时保守地只允许一次。
            previous: UpstreamResponseError | None = None
            max_attempts = dispatch_budget(request)
            for attempt_no in range(request.billable_attempt_count + 1, max_attempts + 1):
                # 调用 prepare_stream_attempt 获取 (attempt, command, attempt_replayed)，供后续业务分支继续处理。
                try:
                    attempt, command, attempt_replayed = await self._machine.prepare_stream_attempt(
                        request,
                        attempt_no=attempt_no,
                        outbound_body=admission.outbound_body,
                        protocol=protocol,
                    )
                except GatewayStateError as error:
                    if previous is not None and error.code in RETRY_TARGET_UNAVAILABLE:
                        raise previous from None
                    raise
                previous = None
                if attempt_replayed or command is None:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise GatewayError("idempotent_request_in_progress", status_code=409)
                # 在开流前建立责任持有者，使响应头等待和后续中继共享同一心跳。
                live = LiveGatewayStream(
                    session_factory=self._session_factory,
                    machine=self._machine,
                    upstream_stream=None,
                    request=request,
                    attempt=attempt,
                    admission=admission,
                    protocol=protocol,
                    limiter=self._limiter,
                    heartbeat_seconds=self._heartbeat_seconds,
                )
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 等待 live.open 完成 __call__ 此阶段的边界操作
                    await live.open(command)
                # 捕获当前阶段的失败并按统一错误语义向上层传递。
                except UpstreamDispatchError as error:
                    # 开流失败先由状态机记录消费处置，再根据 retryable 和剩余 attempt 决定是否重试。
                    result = await self._machine.fail_stream_attempt(
                        request,
                        live._attempt,
                        error,
                        final_attempt=attempt_no == max_attempts,
                    )
                    # 准备 request，作为当前流程的中间状态或输出数据。
                    request = result.request
                    # Retryability alone does not prove safety: a 408/5xx may
                    # already have consumed usage. Respect the durable outcome
                    # before preparing another attempt or replacing its error.
                    safe_to_retry = (
                        error.disposition
                        in {
                            ConsumptionDisposition.CONFIRMED_NO_USAGE,
                            ConsumptionDisposition.CANCELLED_NO_USAGE,
                        }
                        and request.status is RequestLifecycleStatus.ADMITTED
                    )
                    # 保存 will_retry 的阶段状态，供 __call__ 后续判断与输出复用
                    will_retry = safe_to_retry and error.retryable and attempt_no < max_attempts

                    # 复用共享边界 app.core.request_logging，避免在本模块复制其规则
                    from app.core.request_logging import log_event

                    # 调用 log_event 完成 __call__ 此阶段的边界操作
                    log_event(
                        "upstream.retry_decision",
                        request_id=request.request_id,
                        attempt_no=attempt_no,
                        reason=error.code,
                        retryable=error.retryable,
                        will_retry=will_retry,
                        decision=(
                            "retry_scheduled"
                            if will_retry
                            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                            else "consumption_uncertain"
                            if request.status is RequestLifecycleStatus.UNKNOWN_USAGE
                            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                            else "retry_budget_exhausted"
                            if error.retryable
                            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                            else "attempt_terminal"
                        ),
                    )
                    if error.upstream_status_code is not None and error.upstream_body is not None:
                        previous = UpstreamResponseError(
                            error.upstream_status_code,
                            error.upstream_body,
                            error.upstream_headers,
                            enterprise_id=live.enterprise_id,
                            provider_id=live.provider_id,
                        )
                    if will_retry:
                        continue
                    if previous is not None:
                        raise previous from None
                    # 未获得上游错误响应时才将内部 unknown_usage 转为本地网关错误。
                    if result.request.status is RequestLifecycleStatus.UNKNOWN_USAGE:
                        # 显式终止当前流程并向上层传递可识别的错误。
                        raise GatewayError("upstream_usage_unknown", status_code=502) from None
                    # 其他开流失败转成网关错误；隐藏底层异常链以保持对外错误码稳定。
                    # 开流前的本地池饱和与普通派发保持一致；已成功的会话绑定不变。
                    temporary_unavailable = error.code in {"upstream_pool_busy", "account_cooling_down"}
                    # 终止 __call__ 此条失败路径，将异常交给调用方决定后续处理
                    raise GatewayError(
                        error.code,
                        status_code=503 if temporary_unavailable else 502,
                        retry_after=1 if temporary_unavailable else None,
                    ) from None
                # 捕获此处列出的异常，按该分支的规则处理失败
                except BaseException:
                    # 取消或续租失败同样可能已经消费，停止心跳后沿用断连收尾保留责任。
                    await live._disconnect()
                    # 终止 __call__ 此条失败路径，将异常交给调用方决定后续处理
                    raise
                # 原样移交已经运行的心跳，慢客户端首次读取前也不会丢失续租。
                return live
            # 循环没有返回通常表示 attempt 范围为空或所有路径未产生可用上游流。
            raise GatewayError("gateway_attempt_unavailable", status_code=503)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except GatewayStateError as error:
            # 状态机契约错误转换为对外 GatewayError，并释放适配器阶段的限流租约。
            await self._release(admission)
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayError(error.code, str(error), status_code=error.status_code) from None
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except BaseException:
            # 其他异常（包括取消）也必须释放尚未移交给 LiveGatewayStream 的准入租约。
            await self._release(admission)
            # 显式终止当前流程并向上层传递可识别的错误。
            raise

    # 业务意图：在适配器异常路径释放准入阶段占用的用户限流租约。
    async def _release(self, admission: GatewayAdmissionResult | None) -> None:
        """在适配器异常路径释放准入阶段占用的用户限流租约。"""
        # 准入未完成或未注入限流器时没有可释放的租约。
        if admission is not None and self._limiter is not None:
            # 调用 release 完成当前阶段的外部交互或状态处理。
            await self._limiter.release(admission.user_limit_lease)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "LiveGatewayStream",
    "ProductionGatewayStreamAdapter",
]
