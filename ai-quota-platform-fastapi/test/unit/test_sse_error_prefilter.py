"""SSE 错误预筛的拆行/解析计数、JSON 兼容性与三协议证据回归。"""

# 用有限合成事件观察真实 JSON 方法，不依赖计时、网络或数据库。
from collections.abc import AsyncIterator, Iterator

# 装配 contextmanager 依赖，使 test_sse_error_prefilter 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 json 依赖，使 test_sse_error_prefilter 使用标准接口完成其职责
import json

# 装配 sys 依赖，使 test_sse_error_prefilter 使用标准接口完成其职责
import sys

# 装配 FrameType 依赖，使 test_sse_error_prefilter 使用标准接口完成其职责
from types import FrameType

# 装配 Any 依赖，使 test_sse_error_prefilter 使用标准接口完成其职责
from typing import Any

# 装配 pytest 依赖，使 test_sse_error_prefilter 使用标准接口完成其职责
import pytest

# 用量观察、映射和发送后捕获分别运行，不能跨证据时点复用判断。
from app.core.log_context import trace_id_context

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import gateway, proxy_api

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit, response_capture

# 复用真实实现 app.domains.supply.error_mapping，避免在本模块复制其规则
from app.domains.supply.error_mapping import MessageRule, ResponseErrorMapper


@contextmanager
def _json_calls(*, preparation: dict[str, int] | None = None) -> Iterator[dict[str, int]]:
    """按实际调用者统计 JSON 与可选的正文准备操作，退出时恢复 profiler。"""
    # 不替换 stdlib 解码器；夹具和断言的 JSON 操作不进入应用计数。
    counts = {"usage": 0, "relay": 0, "audit": 0, "direct": 0}
    # 为 _json_calls 准备 previous 场景数据
    previous = sys.getprofile()
    # 为 _json_calls 准备 json_code 场景数据
    json_code = json.loads.__code__
    # 为 _json_calls 准备 classifier_code 场景数据
    classifier_code = response_capture.sse_error_payload.__code__
    # 为 _json_calls 准备 usage_code 场景数据
    usage_code = gateway.StreamUsageAccumulator._consume_line.__code__
    # Send-side classification now also retains the error reason; it still performs exactly one JSON decode.
    capture_code = response_capture.SSEErrorCapture._capture_error.__code__

    def observe(frame: FrameType, event: str, argument: Any) -> None:
        """只累计指定分类入口的真实方法调用，不测耗时或替换方法。"""
        # 观察内建字节方法，避免用替身绕过真实拆行和拼接成本。
        if event == "c_call" and frame.f_code is classifier_code and preparation is not None:
            # 为 observe 准备 name 场景数据
            name = getattr(argument, "__name__", "")
            # 依据 name、preparation 区分处理路径，保证 observe 只执行适用分支
            if name in preparation:
                # 推进 preparation[name] 的累计状态，让后续判定包含本轮处理结果
                preparation[name] += 1
        # 错误分类的调用栈区分上游装饰与实际发送后的独立捕获。
        if event != "call" or frame.f_code is not json_code or frame.f_back is None:
            # 在 observe 此路径结束处理，避免落入后续不适用的操作
            return
        # 为 observe 准备 caller 场景数据
        caller = frame.f_back
        # 依据 caller.f_code、usage_code 区分处理路径，保证 observe 只执行适用分支
        if caller.f_code is usage_code:
            # 推进 counts['usage'] 的累计状态，让后续判定包含本轮处理结果
            counts["usage"] += 1
        # 依据 caller.f_code、classifier_code 区分处理路径，保证 observe 只执行适用分支
        elif caller.f_code is classifier_code:
            # 为 observe 准备 parent 场景数据
            parent = caller.f_back
            # 为 observe 准备 category 场景数据
            category = (
                "relay"
                if parent is not None and parent.f_code.co_name == "decorate"
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else "audit"
                if parent is not None and parent.f_code is capture_code
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else "direct"
            )
            # 推进 counts[category] 的累计状态，让后续判定包含本轮处理结果
            counts[category] += 1

    # 断言失败或解析异常也要恢复 profiler，避免污染后续用例。
    sys.setprofile(observe)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 counts
        yield counts
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 sys.setprofile 完成 _json_calls 此阶段的边界操作
        sys.setprofile(previous)


# 普通 Unicode、结束标记及本来就无效的正文均没有可识别的错误对象。
@pytest.mark.parametrize(
    "event",
    [
        b'data: {"choices":[{"delta":{"content":"ordinary"}}]}\n\n',
        'data: {"delta":"中文🙂"}\n\n'.encode(),
        b'data: {"delta":\ndata: "ordinary"}\r\n\r\n',
        b"data: [DONE]\n\n",
        b"data: {not-json}\n\n",
        b'data: {"message":"\xff"}\n\n',
        b": heartbeat\n\n",
        b"event: ERROR\ndata: ordinary\n\n",
        # 普通转义不能隐藏错误标记，仍应省去全部错误正文准备。
        b'data: {"delta":"line\\nquote\\""}\n\n',
        b": \\\ndata: {}\n\n",
        # 大普通事件也应在构造行列表和正文副本之前结束分类。
        pytest.param(b'data: {"delta":"' + b"a" * 65536 + b'"}\n\n', id="large-normal-64k"),
    ],
)
def test_ordinary_events_skip_error_json_decode(event: bytes) -> None:
    """明确不可能是错误的事件省去正文准备和完整解码。"""
    # 未识别的大写事件名称继续沿用既有精确匹配行为。
    preparation = {"splitlines": 0, "join": 0}
    # 把资源使用限定在 _json_calls(preparation=preparation) 内，退出时交还上下文管理器收尾
    with _json_calls(preparation=preparation) as counts:
        # 保留 result 的实际执行结果，供 ordinary_events_skip_error_json_decode 核对行为
        result = response_capture.sse_error_payload(event)
    # 核对 result 满足 ordinary_events_skip_error_json_decode 的预期契约
    assert result == (None, False)
    # 核对 counts 满足 ordinary_events_skip_error_json_decode 的预期契约
    assert counts == {"usage": 0, "relay": 0, "audit": 0, "direct": 0}
    # 用工作量约束防止未来把预筛重新移回正文构造之后。
    assert preparation == {"splitlines": 0, "join": 0}


# 原始事件中的可疑字节可能只在注释或非 data 行中，不能直接判错或强制 JSON 解析。
@pytest.mark.parametrize(
    "prefix",
    [b": error\n", b": response.failed\n", b"id: terror\n", b": \\u\n", b": \x00\n"],
)
def test_raw_marker_outside_data_keeps_original_data_prefilter(prefix: bytes) -> None:
    """入口假阳性仍由原 data 预筛裁决，正常正文不进入错误证据。"""
    # 这类事件必须拆行排除头部标记，但无需解析不含错误标记的普通 data。
    preparation = {"splitlines": 0, "join": 0}
    # 把资源使用限定在 _json_calls(preparation=preparation) 内，退出时交还上下文管理器收尾
    with _json_calls(preparation=preparation) as counts:
        # 保留 result 的实际执行结果，供 raw_marker_outside_data_keeps_original_data_prefilter 核对行为
        result = response_capture.sse_error_payload(prefix + b'data: {"delta":"ordinary"}\n\n')
    # 核对 result 满足 raw_marker_outside_data_keeps_original_data_prefilter 的预期契约
    assert result == (None, False)
    # 核对 preparation 满足 raw_marker_outside_data_keeps_original_data_prefilter 的预期契约
    assert preparation == {"splitlines": 1, "join": 1}
    # 核对 counts 满足 raw_marker_outside_data_keeps_original_data_prefilter 的预期契约
    assert counts["direct"] == 0


# data 行之间保留换行；不能漏掉跨行对象，也不能把断开的字段名拼成新错误。
@pytest.mark.parametrize(
    ("event", "expected"),
    [
        (b'data: {"response":\ndata: {"error":{}}}\n\n', {"response": {"error": {}}}),
        (b'data: {"type":\ndata: "response.failed"}\n\n', {"type": "response.failed"}),
        (b'data: {"er\ndata: ror":{}}\n\n', None),
    ],
)
def test_multiline_data_preserves_error_classification(event: bytes, expected: dict[str, Any] | None) -> None:
    """沿用现有多行 data 分类，不以原始标记检查改变 JSON 含义。"""
    # 分类结果直接覆盖合法跨行错误和本来就无效的拆分字段名。
    assert response_capture.sse_error_payload(event) == (expected, False)


# 字面标记只是必要条件；null、重复字段、普通 message 和数组由原分类器裁决。
@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (b'{"message":"error"}', None),
        (b'{"message":"response.failed"}', None),
        (b'{"details":{"error":{}}}', None),
        (b'{"error":null}', None),
        (b'{"error":{},"error":null}', None),
        (b'[{"error":{}}]', None),
        (b'{"error":broken}', None),
        (b'{"error":0}', {"error": 0}),
        (b'{"error":false}', {"error": False}),
        (b'{"error":{}}', {"error": {}}),
        (b'{"type":"error"}', {"type": "error"}),
        (b'{"type":"response.failed"}', {"type": "response.failed"}),
        (b'{"response":{"error":{"message":"busy"}}}', {"response": {"error": {"message": "busy"}}}),
        (b'{"error":null,"error":{}}', {"error": {}}),
        (b'{"message":"\x00"}', None),
    ],
)
def test_ambiguous_or_escaped_data_uses_original_classifier(body: bytes, expected: dict[str, Any] | None) -> None:
    """保守回退保持原 JSON、重复键和错误值语义。"""
    # 有标记或转义仍完整解析一次，不能直接把正文判为错误。
    with _json_calls() as counts:
        # 保留 result 的实际执行结果，供 ambiguous_or_escaped_data_uses_original_classifier 核对行为
        result = response_capture.sse_error_payload(b"data: " + body + b"\n\n")
    # 核对 result、expected 满足 ambiguous_or_escaped_data_uses_original_classifier 的预期契约
    assert result == (expected, False)
    # 核对 counts 满足 ambiguous_or_escaped_data_uses_original_classifier 的预期契约
    assert counts["direct"] == 1


# 任何一个必要字符转义后都失去字面标记，但仍必须识别相同错误。
@pytest.mark.parametrize(
    ("text", "pattern", "expected"),
    [
        ("error", '{"%s":{}}', {"error": {}}),
        ("error", '{"type":"%s"}', {"type": "error"}),
        ("response.failed", '{"type":"%s"}', {"type": "response.failed"}),
    ],
)
def test_each_escaped_error_character_still_classifies(text: str, pattern: str, expected: dict[str, Any]) -> None:
    """逐个字符的 Unicode 转义不能导致漏报。"""
    # 有限遍历覆盖字段名和值，不要求某种供应商固定编码形式。
    for index, character in enumerate(text):
        # 为 each_escaped_error_character_still_classifies 准备 escaped 场景数据
        escaped = text[:index] + f"\\u{ord(character):04x}" + text[index + 1 :]
        # 为 each_escaped_error_character_still_classifies 准备 event 场景数据
        event = b"data: " + (pattern % escaped).encode("ascii") + b"\n\n"
        # 把资源使用限定在 _json_calls() 内，退出时交还上下文管理器收尾
        with _json_calls() as counts:
            # 保留 result 的实际执行结果，供 each_escaped_error_character_still_classifies 核对行为
            result = response_capture.sse_error_payload(event)
        # 核对 result、expected 满足 each_escaped_error_character_still_classifies 的预期契约
        assert result == (expected, False)
        # 核对 counts 满足 each_escaped_error_character_still_classifies 的预期契约
        assert counts["direct"] == 1


# json.loads(bytes) 本来支持宽字符编码；含 NUL 的输入继续原解析。
@pytest.mark.parametrize("encoding", ["utf-16", "utf-16-le", "utf-16-be", "utf-32", "utf-32-le", "utf-32-be"])
@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ('{"error":{"message":"busy"}}', {"error": {"message": "busy"}}),
        ('{"type":"response.failed"}', {"type": "response.failed"}),
        ('{"delta":"ordinary"}', None),
    ],
)
def test_wide_character_json_keeps_bytes_decoder(encoding: str, body: str, expected: dict[str, Any] | None) -> None:
    """UTF-16/32 的真错误与普通事件保持既有分类结果。"""
    # 不先做 UTF-8 decode，否则会改变 json.loads(bytes) 的编码兼容性。
    event = b"data: " + body.encode(encoding) + b"\n\n"
    # 把资源使用限定在 _json_calls() 内，退出时交还上下文管理器收尾
    with _json_calls() as counts:
        # 保留 result 的实际执行结果，供 wide_character_json_keeps_bytes_decoder 核对行为
        result = response_capture.sse_error_payload(event)
    # 核对 result、expected 满足 wide_character_json_keeps_bytes_decoder 的预期契约
    assert result == (expected, False)
    # 核对 counts 满足 wide_character_json_keeps_bytes_decoder 的预期契约
    assert counts["direct"] == 1


# 具名错误即使没有标记也不能预筛；空对象与非 JSON 的 fallback 保持。
@pytest.mark.parametrize("name", [b"event: error", b"event:error", b"event: response.failed", b"event:response.failed"])
@pytest.mark.parametrize(
    ("body", "expected"),
    [(b"{}", {}), (b"busy\xff", {"type": "error", "error": {"message": "busy\ufffd"}})],
)
def test_named_errors_always_keep_original_parse_and_fallback(
    name: bytes, body: bytes, expected: dict[str, Any]
) -> None:
    """精确匹配的两种事件名及空格形式都完整解析。"""
    # 编码错误仍使用原 replace fallback，不引入新的错误正文格式。
    with _json_calls() as counts:
        # 保留 result 的实际执行结果，供 named_errors_always_keep_original_parse_and_fallback 核对行为
        result = response_capture.sse_error_payload(name + b"\ndata: " + body + b"\n\n")
    # 核对 result、expected 满足 named_errors_always_keep_original_parse_and_fallback 的预期契约
    assert result == (expected, True)
    # 核对 counts 满足 named_errors_always_keep_original_parse_and_fallback 的预期契约
    assert counts["direct"] == 1


# 三协议都保留逐 data 行用量与最终证据；同一错误独立通过接收和发送分类。
@pytest.mark.parametrize("protocol", ["openai_chat", "openai_responses", "anthropic_messages"])
@pytest.mark.parametrize("with_error", [False, True])
async def test_ordinary_stream_avoids_error_decodes_without_skipping_usage(protocol: str, with_error: bool) -> None:
    """有限组件流保持输出、用量、映射与两种证据时点。"""
    # 32 条普通 data 后的用量帧也不含错误；Anthropic 额外保留起始输入量。
    normal = (
        {"choices": [{"delta": {"content": "ordinary 中文🙂"}}]}
        if protocol == "openai_chat"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else {"type": "response.output_text.delta", "delta": "ordinary 中文🙂"}
        if protocol == "openai_responses"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "ordinary 中文🙂"}}
    )
    # 为 ordinary_stream_avoids_error_decodes_without_skipping_usage 准备 terminal 场景数据
    terminal = (
        {"usage": {"prompt_tokens": 2, "completion_tokens": 3}}
        if protocol == "openai_chat"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else {"type": "response.completed", "response": {"usage": {"input_tokens": 2, "output_tokens": 3}}}
        if protocol == "openai_responses"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else {"type": "message_delta", "usage": {"output_tokens": 3}}
    )
    # 为 ordinary_stream_avoids_error_decodes_without_skipping_usage 准备 initial 场景数据
    initial = (
        [{"type": "message_start", "message": {"usage": {"input_tokens": 2}}}]
        if protocol == "anthropic_messages"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else []
    )
    # 为 ordinary_stream_avoids_error_decodes_without_skipping_usage 准备 payloads 场景数据
    payloads = [*initial, *[normal for _ in range(32)], terminal]
    if protocol == "anthropic_messages":
        payloads.append({"type": "message_stop"})
    # 为 ordinary_stream_avoids_error_decodes_without_skipping_usage 准备 error 场景数据
    error = b'data: {"error":{"message":"busy"}}\n\n'
    # 为 ordinary_stream_avoids_error_decodes_without_skipping_usage 准备 wire 场景数据
    wire = (
        b"".join(
            b"data: " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode() + b"\n\n"
            for payload in payloads
        )
        + (error if with_error else b"")
        + b"data: [DONE]\n\n"
    )
    # 为 ordinary_stream_avoids_error_decodes_without_skipping_usage 准备 accumulator 场景数据
    accumulator = gateway.StreamUsageAccumulator(protocol)
    # 为 ordinary_stream_avoids_error_decodes_without_skipping_usage 准备 context 场景数据
    context = request_audit.AuditContext({})
    # 为 ordinary_stream_avoids_error_decodes_without_skipping_usage 准备 selector 场景数据
    selector = response_capture.SSEErrorCapture(context.client_capture)
    # 保留 output 的实际执行结果，供 ordinary_stream_avoids_error_decodes_without_skipping_usage 核对行为
    output: list[bytes] = []
    # 同时约束两种证据时点的正文准备次数，普通流不能只在一个调用方优化。
    preparation = {"splitlines": 0, "join": 0}

    async def chunks() -> AsyncIterator[bytes]:
        """按固定小片观察原始用量，并交给实际中继组装事件。"""
        # 此处只模拟接收分片，不替生产扫描器提前拼接或解码。
        for start in range(0, len(wire), 41):
            # 为 chunks 准备 piece 场景数据
            piece = wire[start : start + 41]
            # 调用 accumulator.feed 完成 chunks 此阶段的边界操作
            accumulator.feed(piece)
            # 向调用方逐项交付 piece
            yield piece

    # 组件夹具视每个输出为已接受，真实 ASGI send 成功/失败由已有回归覆盖。
    token = request_audit.current.set(context)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 trace_id_context('prefilter-test'), _json_calls(preparation=preparation) 内，退出时交还上下文管理器收尾
        with trace_id_context("prefilter-test"), _json_calls(preparation=preparation) as counts:
            # 为 ordinary_stream_avoids_error_decodes_without_skipping_usage 准备 mapper 场景数据
            mapper = ResponseErrorMapper(7, 9, (MessageRule(3, "exact", "busy", "retry later"),))
            # 逐轮处理 proxy_api._traced_sse_chunks、mapper、chunks，使 test_ordinary_stream_avoids_error_decodes_without_skipp…
            async for piece in proxy_api._traced_sse_chunks(chunks(), mapper):
                # 通过 output.append 维护 test_ordinary_stream_avoids_error_decodes_without_skipping_usage 的阶段集合，使后续成员处理基于最…
                output.append(piece)
                # 调用 selector.feed 完成 test_ordinary_stream_avoids_error_decodes_without_skipping_usage 此阶段的边界操作
                selector.feed(piece)
            # 调用 selector.feed 完成 test_ordinary_stream_avoids_error_decodes_without_skipping_usage 此阶段的边界操作
            selector.feed(b"", final=True)
            # 为 ordinary_stream_avoids_error_decodes_without_skipping_usage 准备 usage 场景数据
            usage = accumulator.finish()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 出错也释放本次请求上下文，普通正文和解析对象不跨请求保留。
        request_audit.current.reset(token)
    # 核对 usage、usage.normalized_quantities.total_tokens 满足 ordinary_stream_avoids_error_decodes_without_skipping_usage …
    assert usage is not None and usage.normalized_quantities.total_tokens == 5
    # 核对 accumulator.payload、with_error、terminal 满足 ordinary_stream_avoids_error_decodes_without_skipping_usage 的预期契约
    assert accumulator.payload == ({"error": {"message": "busy"}} if with_error else payloads[-1])
    # 核对 counts、int、with_error、len、payloads 满足 ordinary_stream_avoids_error_decodes_without_skipping_usage 的预期契约
    assert counts == {
        "usage": len(payloads) + int(with_error),
        "relay": int(with_error),
        "audit": int(with_error),
        "direct": 0,
    }
    # 每个真实错误仍在转发和发送后独立准备；所有普通事件直接返回。
    assert preparation == {"splitlines": 2 * int(with_error), "join": 2 * int(with_error)}
    # 依据 with_error 区分处理路径，保证 test_ordinary_stream_avoids_error_decodes_without_skipping_usage 只执行适用分支
    if with_error:
        # 上游证据先补 trace 再保留映射前正文，客户端独立捕获映射后帧。
        sent_error = output[-2]
        # 核对 response_capture.sse_error_payload、sent_error 满足 ordinary_stream_avoids_error_decodes_without_skipping_usa…
        assert response_capture.sse_error_payload(sent_error) == (
            {"error": {"message": "retry later"}, "trace_id": "prefilter-test"},
            False,
        )
        # 为 ordinary_stream_avoids_error_decodes_without_skipping_usage 准备 upstream_error 场景数据
        upstream_error = b'data: {"error":{"message":"busy"},"trace_id":"prefilter-test"}\n\n'
        # 核对 context.upstream_capture.data、upstream_error 满足 ordinary_stream_avoids_error_decodes_without_skipping_usag…
        assert context.upstream_capture.data == upstream_error
        # 核对 context.client_capture.data、sent_error 满足 ordinary_stream_avoids_error_decodes_without_skipping_usage 的预期契约
        assert context.client_capture.data == sent_error
        # 核对 context.mapped_rule_ids、context.response_provider_id 满足 ordinary_stream_avoids_error_decodes_without_skipp…
        assert context.mapped_rule_ids == [3] and context.response_provider_id == 9
        # 核对 Constant.join、output、wire.replace、error、sent_error 满足 ordinary_stream_avoids_error_decodes_without_skippin…
        assert b"".join(output) == wire.replace(error, sent_error)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 普通成功流不调用错误映射，也不留存正常模型正文。
        assert b"".join(output) == wire
        # 核对 context.upstream_capture.snapshot 满足 ordinary_stream_avoids_error_decodes_without_skipping_usage 的预期契约
        assert context.upstream_capture.snapshot(complete=True) is None
        # 核对 context.client_capture.snapshot 满足 ordinary_stream_avoids_error_decodes_without_skipping_usage 的预期契约
        assert context.client_capture.snapshot(complete=True) is None
        # 核对 context.mapped_rule_ids、context.response_provider_id 满足 ordinary_stream_avoids_error_decodes_without_skipp…
        assert context.mapped_rule_ids == [] and context.response_provider_id is None
