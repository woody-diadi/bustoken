"""错误帧解析复用的协议、等待清理与实际 ASGI 发送证据回归。"""

# 使用事件屏障与弱引用检查等待和释放，不依赖网络、数据库或计时阈值。
import asyncio

# 装配 AsyncIterator 依赖，使 test_sse_error_parse_reuse 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 aclosing 依赖，使 test_sse_error_parse_reuse 使用标准接口完成其职责
from contextlib import aclosing

# 装配 gc 依赖，使 test_sse_error_parse_reuse 使用标准接口完成其职责
import gc

# 装配 SimpleNamespace 依赖，使 test_sse_error_parse_reuse 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_sse_error_parse_reuse 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock, Mock 依赖，使 test_sse_error_parse_reuse 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 装配 ReferenceType, ref 依赖，使 test_sse_error_parse_reuse 使用标准接口完成其职责
from weakref import ReferenceType, ref

# 装配 pytest 依赖，使 test_sse_error_parse_reuse 使用标准接口完成其职责
import pytest

# 装配 Message, Receive, Scope, Send 依赖，使 test_sse_error_parse_reuse 使用标准接口完成其职责
from starlette.types import Message, Receive, Scope, Send

# 保留真实分类、映射和审计中间件，仅替换规则加载和持久化的外部边界。
from app.core.log_context import trace_id_context

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import proxy_api

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit, response_capture

# 复用真实实现 app.domains.integrations.request_audit_middleware，避免在本模块复制其规则
from app.domains.integrations.request_audit_middleware import RequestAuditMiddleware

# 复用真实实现 app.domains.supply.error_mapping，避免在本模块复制其规则
from app.domains.supply.error_mapping import MessageRule, ResponseErrorMapper


# 同一流固定企业、供应商和规则快照；正常正文不得进入错误证据。
_MAPPER = ResponseErrorMapper(7, 9, (MessageRule(3, "exact", "busy", "retry later"),))
# 为 sse_error_parse_reuse 准备 _NORMAL 场景数据
_NORMAL = b'data: {"choices":[{"delta":{"content":"normal content"}}]}\n\n'
# 为 sse_error_parse_reuse 准备 _ERROR 场景数据
_ERROR = b'data: {"error":{"message":"busy"}}\n\n'


async def _chunks(parts: list[bytes]) -> AsyncIterator[bytes]:
    """按传入顺序提供合成分片。"""
    # 原样保留分片与空片，避免夹具代替生产代码完成事件组装。
    for part in parts:
        # 向调用方逐项交付 part
        yield part


# 具名顶层 message、空对象和非 JSON 的分支依赖 named_error，不能只传 payload。
@pytest.mark.parametrize(
    ("event", "expected"),
    [
        (_ERROR, {"error": {"message": "retry later"}}),
        (
            b'event: error\ndata: {"type":"error","error":{"message":"busy"}}\n\n',
            {"type": "error", "error": {"message": "retry later"}},
        ),
        (
            b'event: response.failed\ndata: {"response":{"error":{"message":"busy"}}}\n\n',
            {"response": {"error": {"message": "retry later"}}},
        ),
        (b'event:error\ndata: {"message":"busy"}\n\n', {"message": "retry later"}),
        (b"event:error\ndata: busy\n\n", {"type": "error", "error": {"message": "retry later"}}),
        (b"event:error\ndata: null\n\n", {"type": "error", "error": {"message": "null"}}),
        (b"event:error\ndata: {}\n\n", {}),
        (b'data: {"\\u0065rror":{"message":"busy"}}\n\n', {"error": {"message": "retry later"}}),
    ],
)
async def test_each_event_is_classified_once_without_changing_error_semantics(
    monkeypatch: pytest.MonkeyPatch, event: bytes, expected: dict[str, Any]
) -> None:
    """一次分类仍支持三协议及特殊错误，并沿用整流唯一规则快照。"""
    # 只计装饰层调用；客户端发送后的分类有不同证据时点，不计入此次数。
    classify = Mock(wraps=proxy_api.sse_error_payload)
    # 为 each_event_is_classified_once_without_changing_error_semantics 准备 (lookup, observe) 场景数据
    lookup, observe = AsyncMock(return_value=_MAPPER), Mock()
    # 为 each_event_is_classified_once_without_changing_error_semantics 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "sse_error_payload", classify)
    # 为 each_event_is_classified_once_without_changing_error_semantics 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "load_mapper", lookup)
    # 为 each_event_is_classified_once_without_changing_error_semantics 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(request_audit, "observe_upstream_response", observe)
    # 错误分片进入真实事件组装，重复帧用来验证规则快照和解析对象均无跨事件污染。
    parts = [_NORMAL, event[:9], b"", event[9:], event]
    # 把资源使用限定在 trace_id_context('parse-once') 内，退出时交还上下文管理器收尾
    with trace_id_context("parse-once"):
        # 按此处筛选与映射规则准备 output，限定后续处理的数据范围
        output = [value async for value in proxy_api._traced_sse_chunks(_chunks(parts), enterprise_id=7, provider_id=9)]
    # 核对 _NORMAL、output 满足 each_event_is_classified_once_without_changing_error_semantics 的预期契约
    assert output[0] == _NORMAL and output[1] == output[2]
    # 核对 expected、response_capture.sse_error_payload、output 满足 each_event_is_classified_once_without_changing_error_sem…
    assert response_capture.sse_error_payload(output[1])[0] == {**expected, "trace_id": "parse-once"}
    # 核对 each_event_is_classified_once_without_changing_error_semantics 的调用或失败契约，防止仅返回成功而漏验副作用
    lookup.assert_awaited_once_with(7, 9)
    # 核对 observe.call_count 满足 each_event_is_classified_once_without_changing_error_semantics 的预期契约
    assert observe.call_count == 2
    # 正常帧一次、每个错误帧一次；原版会在映射入口再次解析两个错误帧。
    assert [call.args[0] for call in classify.call_args_list] == [_NORMAL, event, event]


@pytest.mark.parametrize("outcome", ["success", "cancel", "failure"])
async def test_pending_rule_lookup_closes_source_and_releases_parsed_payload(
    monkeypatch: pytest.MonkeyPatch, outcome: str
) -> None:
    """首次规则等待结束、失败或取消后，解析对象不进入长生命周期状态。"""

    # 弱引用不持有正文；替换为普通 dict 的子类只用于观察释放。
    class ObservedPayload(dict[str, Any]):
        """允许弱引用观察已解析对象的生命周期。"""

    # 为 pending_rule_lookup_closes_source_and_releases_parsed_payload 准备 parsed_refs 场景数据
    parsed_refs: list[ReferenceType[ObservedPayload]] = []
    # 为 pending_rule_lookup_closes_source_and_releases_parsed_payload 准备 classifier 场景数据
    classifier = proxy_api.sse_error_payload

    def classify(event: bytes) -> tuple[dict[str, Any] | None, bool]:
        """委托原分类器并记录顶层解析对象的弱引用。"""
        # 不缓存结果，避免测试本身延长解析对象的生命。
        payload, named_error = classifier(event)
        # 根据 payload 识别可提前完成的路径，避免继续执行后续步骤
        if payload is None:
            # 将 named_error 交还调用方，作为 classify 的处理结果
            return None, named_error
        # 保留 observed 的实际执行结果，供 classify 核对行为
        observed = ObservedPayload(payload)
        # 通过 parsed_refs.append 维护 classify 的阶段集合，使后续成员处理基于最新状态
        parsed_refs.append(ref(observed))
        # 将 observed、named_error 交还调用方，作为 classify 的处理结果
        return observed, named_error

    # 屏障让取消准确发生在规则加载期间，无需慢网络或 sleep。
    started, proceed = asyncio.Event(), asyncio.Event()
    # 为 pending_rule_lookup_closes_source_and_releases_parsed_payload 准备 closed 场景数据
    closed = False
    # 为 pending_rule_lookup_closes_source_and_releases_parsed_payload 准备 consumed 场景数据
    consumed: list[int] = []

    async def lookup(enterprise_id: int | None, provider_id: int | None) -> ResponseErrorMapper:
        """冻结相同租户身份，并由测试选择成功或异常退出。"""
        # 取消必须终止当前等待，不能随后恢复映射或消费下一帧。
        assert (enterprise_id, provider_id) == (7, 9)
        # 调用 started.set 完成 lookup 此阶段的边界操作
        started.set()
        # 等待 proceed.wait 完成 lookup 此阶段的边界操作
        await proceed.wait()
        # 用 outcome 守住此处前置约束，不满足合法路径时立即拒绝继续
        if outcome == "failure":
            # 终止 lookup 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("synthetic lookup failure")
        # 将 _MAPPER 交还调用方，作为 lookup 的处理结果
        return _MAPPER

    async def source() -> AsyncIterator[bytes]:
        """记录真实外层包装是否关闭来源及提前读取下一帧。"""
        # finally 代表上游流资源归还，成功 yield 后也必须保留背压。
        nonlocal closed
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 逐轮处理 range，使 source 按声明的范围推进
            for index in range(2):
                # 通过 consumed.append 维护 source 的阶段集合，使后续成员处理基于最新状态
                consumed.append(index)
                # 向调用方逐项交付 _ERROR
                yield _ERROR
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 为 source 准备 closed 场景数据
            closed = True

    # 不让错误收尾访问真实持久化；日志替身避免测试日志持有异常 traceback。
    emit, observe = AsyncMock(), Mock()
    # 为 pending_rule_lookup_closes_source_and_releases_parsed_payload 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "sse_error_payload", classify)
    # 为 pending_rule_lookup_closes_source_and_releases_parsed_payload 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "load_mapper", lookup)
    # 为 pending_rule_lookup_closes_source_and_releases_parsed_payload 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(request_audit, "emit", emit)
    # 为 pending_rule_lookup_closes_source_and_releases_parsed_payload 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(request_audit, "observe_upstream_response", observe)
    # 为 pending_rule_lookup_closes_source_and_releases_parsed_payload 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api.logger, "exception", Mock())
    # 为 pending_rule_lookup_closes_source_and_releases_parsed_payload 准备 stream 场景数据
    stream = proxy_api._stream_bytes_with_errors(
        SimpleNamespace(enterprise_id=7, provider_id=9, iter_bytes=source), "openai_chat"
    )
    # 有界等待只用作死锁保护；业务顺序由 started/proceed 明确决定。
    consumer = asyncio.create_task(anext(stream))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 asyncio.wait_for 完成 test_pending_rule_lookup_closes_source_and_releases_parsed_payload 此阶段的边界操作
        await asyncio.wait_for(started.wait(), timeout=2)
        # 核对 consumed、consumer.done 满足 pending_rule_lookup_closes_source_and_releases_parsed_payload 的预期契约
        assert not consumer.done() and consumed == [0]
        # 核对 pending_rule_lookup_closes_source_and_releases_parsed_payload 的调用或失败契约，防止仅返回成功而漏验副作用
        observe.assert_not_called()
        # 依据 outcome 区分处理路径，保证 test_pending_rule_lookup_closes_source_and_releases_parsed_payload 只执行适用分支
        if outcome == "cancel":
            # 调用 consumer.cancel 完成 test_pending_rule_lookup_closes_source_and_releases_parsed_payload 此阶段的边界操作
            consumer.cancel()
            # 即使调用方保留取消 traceback，规则加载帧也应主动释放解析对象。
            with pytest.raises(asyncio.CancelledError) as cancelled:
                # 求值 await consumer
                await consumer
            # 核对 cancelled.value.__traceback__ 满足 pending_rule_lookup_closes_source_and_releases_parsed_payload 的预期契约
            assert cancelled.value.__traceback__ is not None
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 调用 proceed.set 完成 test_pending_rule_lookup_closes_source_and_releases_parsed_payload 此阶段的边界操作
            proceed.set()
            # 为 pending_rule_lookup_closes_source_and_releases_parsed_payload 准备 event 场景数据
            event = await asyncio.wait_for(consumer, timeout=2)
            # 核对 outcome、event 满足 pending_rule_lookup_closes_source_and_releases_parsed_payload 的预期契约
            assert (b"retry later" in event) if outcome == "success" else (b"gateway_stream_failed" in event)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 测试断言失败时也回收消费者和迭代器，避免影响下一项用例。
        consumer.cancel()
        # 等待 asyncio.gather 完成 test_pending_rule_lookup_closes_source_and_releases_parsed_payload 此阶段的边界操作
        await asyncio.gather(consumer, return_exceptions=True)
        # 完成 stream.aclose 的资源收尾，避免 test_pending_rule_lookup_closes_source_and_releases_parsed_payload 结束后继续占用该资源
        await stream.aclose()
    # 核对 closed、consumed 满足 pending_rule_lookup_closes_source_and_releases_parsed_payload 的预期契约
    assert closed and consumed == [0]
    # 依据 outcome 区分处理路径，保证 test_pending_rule_lookup_closes_source_and_releases_parsed_payload 只执行适用分支
    if outcome == "cancel":
        # 核对 pending_rule_lookup_closes_source_and_releases_parsed_payload 的调用或失败契约，防止仅返回成功而漏验副作用
        observe.assert_not_called()
        # 核对 pending_rule_lookup_closes_source_and_releases_parsed_payload 的调用或失败契约，防止仅返回成功而漏验副作用
        emit.assert_not_awaited()
    # 依据 outcome 区分处理路径，保证 test_pending_rule_lookup_closes_source_and_releases_parsed_payload 只执行适用分支
    elif outcome == "failure":
        # 核对 pending_rule_lookup_closes_source_and_releases_parsed_payload 的调用或失败契约，防止仅返回成功而漏验副作用
        emit.assert_awaited_once_with(gateway_status="failed", reason="gateway_stream_failed")
        # 核对 observe.call_count、observe.call_args.args 满足 pending_rule_lookup_closes_source_and_releases_parsed_payload…
        assert observe.call_count == 1 and b"gateway_stream_failed" in observe.call_args.args[0]
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 pending_rule_lookup_closes_source_and_releases_parsed_payload 的调用或失败契约，防止仅返回成功而漏验副作用
        emit.assert_not_awaited()
        # 核对 observe.call_count、observe.call_args.args 满足 pending_rule_lookup_closes_source_and_releases_parsed_payload…
        assert observe.call_count == 1 and b'"busy"' in observe.call_args.args[0]
    # 丢弃已处理异常的 Task 后，闭合流不能继续保留本次解析对象。
    del consumer
    # 调用 gc.collect 完成 test_pending_rule_lookup_closes_source_and_releases_parsed_payload 此阶段的边界操作
    gc.collect()
    # 核对 parsed_refs、all、reference 满足 pending_rule_lookup_closes_source_and_releases_parsed_payload 的预期契约
    assert parsed_refs and all(reference() is None for reference in parsed_refs)


@pytest.mark.parametrize("send_fails", [False, True])
async def test_client_error_evidence_still_requires_successful_asgi_send(
    monkeypatch: pytest.MonkeyPatch, send_fails: bool
) -> None:
    """真实审计中间件仅在 send 接受映射后的错误时记录客户端正文。"""
    # 实际 emit 生成独立终态快照，只替换持久化以隔离数据库和磁盘。
    persist = AsyncMock()
    # 为 client_error_evidence_still_requires_successful_asgi_send 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(request_audit, "persist", persist)
    # 为 client_error_evidence_still_requires_successful_asgi_send 准备 accepted 场景数据
    accepted: list[bytes] = []
    # 为 client_error_evidence_still_requires_successful_asgi_send 准备 client_classify 场景数据
    client_classify = Mock(wraps=response_capture.sse_error_payload)
    # 为 client_error_evidence_still_requires_successful_asgi_send 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(response_capture, "sse_error_payload", client_classify)

    async def source() -> AsyncIterator[bytes]:
        """先发送普通内容，再触发一次供应商错误。"""
        # 正常正文虽实际发送，仍不得被错误审计留存。
        yield _NORMAL
        # 向调用方逐项交付 _ERROR
        yield _ERROR

    async def app(_scope: Scope, _receive: Receive, send: Send) -> None:
        """把真实流包装接入真实审计中间件的 send。"""
        # 不经过 HTTP 传输；send 的成功与失败由接收端明确返回。
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"text/event-stream")]})
        # 把资源使用限定在 aclosing(proxy_api._stream_bytes_with_errors(Simp… 内，退出时交还上下文管理器收尾
        async with aclosing(
            proxy_api._stream_bytes_with_errors(SimpleNamespace(iter_bytes=source), "openai_chat", _MAPPER)
        ) as stream:
            # 逐轮处理 stream，使 app 按声明的范围推进
            async for event in stream:
                # 等待 send 完成 app 此阶段的边界操作
                await send({"type": "http.response.body", "body": event, "more_body": True})
        # 等待 send 完成 app 此阶段的边界操作
        await send({"type": "http.response.body", "body": b"", "more_body": False})

    async def receive() -> Message:
        """本例只验证响应链，无请求体或外部套接字。"""
        # 返回合法 ASGI 请求消息，避免将不存在的断连注入成功分支。
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: Message) -> None:
        """让普通内容成功，仅在指定的错误帧上模拟断连。"""
        # 抛出时不加入 accepted，严格区分生成内容与已被 ASGI 接受内容。
        if message["type"] == "http.response.body" and message.get("body"):
            # 为 send 准备 body 场景数据
            body = message["body"]
            # 用 send_fails、body 守住此处前置约束，不满足合法路径时立即拒绝继续
            if send_fails and b"retry later" in body:
                # 终止 send 此条失败路径，将异常交给调用方决定后续处理
                raise OSError("synthetic client disconnect")
            # 通过 accepted.append 维护 send 的阶段集合，使后续成员处理基于最新状态
            accepted.append(body)

    # 使用审计实际覆盖的数据面入口；无需路由鉴权或上游网络。
    scope: Scope = {"type": "http", "method": "POST", "path": "/v1/chat/completions"}
    # 把资源使用限定在 trace_id_context('audit-parse-once') 内，退出时交还上下文管理器收尾
    with trace_id_context("audit-parse-once"):
        # 依据 send_fails 区分处理路径，保证 test_client_error_evidence_still_requires_successful_asgi_send 只执行适用分支
        if send_fails:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 client_error_evidence_still_requires_successful_asgi_send 通过
            with pytest.raises(OSError, match="synthetic client disconnect"):
                # 等待 RequestAuditMiddleware(…) 完成 test_client_error_evidence_still_requires_successful_asgi_send 此阶段的边界…
                await RequestAuditMiddleware(app)(scope, receive, send)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 等待 RequestAuditMiddleware(…) 完成 test_client_error_evidence_still_requires_successful_asgi_send 此阶段的边界操作
            await RequestAuditMiddleware(app)(scope, receive, send)
    # 上游记录映射前错误；客户端记录只能来自 send 成功后的独立分类。
    final = persist.call_args.args[0]
    # 核对 final 满足 client_error_evidence_still_requires_successful_asgi_send 的预期契约
    assert final["mapped_rule_ids"] == [3] and final["response_provider_id"] == 9
    # 核对 final 满足 client_error_evidence_still_requires_successful_asgi_send 的预期契约
    assert '"message":"busy"' in final["upstream_response"]["body"]
    # 核对 str、final 满足 client_error_evidence_still_requires_successful_asgi_send 的预期契约
    assert "normal content" not in str(final)
    # 依据 send_fails 区分处理路径，保证 test_client_error_evidence_still_requires_successful_asgi_send 只执行适用分支
    if send_fails:
        # 核对 final 满足 client_error_evidence_still_requires_successful_asgi_send 的预期契约
        assert final["status"] == "disconnected" and final["client_response"] is None
        # 核对 final 满足 client_error_evidence_still_requires_successful_asgi_send 的预期契约
        assert final["upstream_response"]["complete"] is False
        # 核对 accepted、client_classify.call_count、_NORMAL 满足 client_error_evidence_still_requires_successful_asgi_send 的…
        assert accepted == [_NORMAL] and client_classify.call_count == 1
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # Successful ASGI delivery of an explicit error completes transport, but the business outcome is failed.
        assert final["status"] == "failed" and len(accepted) == 2
        # 核对 accepted[索引].decode、final、accepted 满足 client_error_evidence_still_requires_successful_asgi_send 的预期契约
        assert final["client_response"]["body"] == accepted[1].decode()
        # 核对 client_classify.call_count、final 满足 client_error_evidence_still_requires_successful_asgi_send 的预期契约
        assert final["client_response"]["complete"] is True and client_classify.call_count == 2
