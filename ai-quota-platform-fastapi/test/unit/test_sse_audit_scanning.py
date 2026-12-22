"""SSE 审计扫描的线性工作量、字节边界和实际发送证据回归，不使用计时阈值。"""

# 合成字节和边界查找计数器用于功能验证，不连接网络或业务数据库。
import asyncio

# 装配 json 依赖，使 test_sse_audit_scanning 使用标准接口完成其职责
import json

# 装配 AsyncMock 依赖，使 test_sse_audit_scanning 使用标准接口完成其职责
from unittest.mock import AsyncMock

# pytest 和 ASGI 类型用于本机功能回归，不创建 HTTP 服务。
import pytest

# 装配 Message, Receive, Scope, Send 依赖，使 test_sse_audit_scanning 使用标准接口完成其职责
from starlette.types import Message, Receive, Scope, Send

# 使用真实捕获器、中间件与 emit，仅在 ASGI 回归中替换持久化边界。
from app.domains.integrations import request_audit, response_capture

# 复用真实实现 app.domains.integrations.request_audit_middleware，避免在本模块复制其规则
from app.domains.integrations.request_audit_middleware import RequestAuditMiddleware

# 复用真实实现 app.domains.integrations.response_capture，避免在本模块复制其规则
from app.domains.integrations.response_capture import ResponseCapture, SSEErrorCapture


# 快照必须声明 SSE 错误事件范围，不能把普通正文记为完整响应证据。
_CONTENT_TYPE = "text/event-stream; charset=utf-8"


def _selector(*, event_budget: int = 16 * 1024 * 1024, prefix_budget: int = 1024 * 1024) -> SSEErrorCapture:
    """创建独立捕获器，显式预算避免测试依赖本机部署配置。"""
    # 每个实例独立持有正文前缀和未完成事件，不共享请求状态。
    return SSEErrorCapture(
        ResponseCapture(content_type=_CONTENT_TYPE, max_bytes=prefix_budget), max_event_bytes=event_budget
    )


def _event(payload: dict[str, object], delimiter: bytes = b"\n\n", *, name: str | None = None) -> bytes:
    """生成保留 Unicode 和指定行结束方式的合法 JSON 事件。"""
    # event 行采用与空行分隔符一致的行结束方式，测试不得提前规范化字节。
    line_break = b"\r\n" if delimiter == b"\r\n\r\n" else delimiter[:1]
    # 为 _event 准备 named 场景数据
    named = b"" if name is None else b"event: " + name.encode() + line_break
    # 明确帧边界，便于逐字节核对实际保留的原始错误事件。
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    # 将 delimiter、data、named 交还调用方，作为 _event 的处理结果
    return named + b"data: " + data + delimiter


def _sized_event(size: int, *, error: bool) -> bytes:
    """生成精确长度的 ASCII 事件，用于工作量上界和预算边界检查。"""
    # 正常 delta 和显式错误都只在末尾有分隔符，重复扫描无法被中间空行掩盖。
    if error:
        # 为 _sized_event 准备 (prefix, suffix) 场景数据
        prefix, suffix = b'data: {"error":{"message":"', b'"}}\n\n'
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 _sized_event 准备 (prefix, suffix) 场景数据
        prefix, suffix = b'data: {"choices":[{"delta":{"content":"', b'"}}]}\n\n'
    # 固定总字节数作为计数分母，不以 JSON 字符数替代 UTF-8 字节预算。
    assert size >= len(prefix) + len(suffix)
    # 将 suffix、prefix、size、len 交还调用方，作为 _sized_event 的处理结果
    return prefix + b"x" * (size - len(prefix) - len(suffix)) + suffix


def _assert_capture(
    selector: SSEErrorCapture, expected: bytes, *, selection_complete: bool = True, completed: bool = True
) -> None:
    """核对实际错误字节、累计大小以及对外快照的完整性含义。"""
    # 正常正文和丢弃事件不能占用错误前缀或贡献错误字节数。
    capture = selector.capture
    # 核对 bytes、capture.data、expected、capture.max_bytes 满足 _assert_capture 的预期契约
    assert bytes(capture.data) == expected[: capture.max_bytes]
    # 核对 capture.total_bytes、len、expected 满足 _assert_capture 的预期契约
    assert capture.total_bytes == len(expected)
    # 核对 capture.selection_complete、selection_complete 满足 _assert_capture 的预期契约
    assert capture.selection_complete is selection_complete
    # 未选择到错误正文时，保持终态记录为 NULL。
    snapshot = capture.snapshot(complete=completed)
    # 依据 expected 区分处理路径，保证 _assert_capture 只执行适用分支
    if not expected:
        # 核对 snapshot 满足 _assert_capture 的预期契约
        assert snapshot is None
        # 在 _assert_capture 此路径结束处理，避免落入后续不适用的操作
        return
    # 解码和截断属于快照语义；扫描优化不得改写原始字节或伪造完整发送。
    assert snapshot == {
        "body": expected[: capture.max_bytes].decode("utf-8", errors="replace"),
        "content_type": _CONTENT_TYPE,
        "scope": "error_events",
        "total_bytes": len(expected),
        "truncated": len(expected) > capture.max_bytes,
        "complete": completed and selection_complete,
    }


# 一个大 ASGI body 的内部切片与多个小 body 都必须保持线性搜索范围。
@pytest.mark.parametrize("chunk_size", [1024 * 1024, 4096])
@pytest.mark.parametrize("error", [False, True], ids=["normal", "error"])
def test_large_event_search_work_is_linear(monkeypatch: pytest.MonkeyPatch, chunk_size: int, error: bool) -> None:
    """跳过已确认前缀，同时保留一次完整事件分类与有界错误前缀。"""
    # 边界查找和分类器均委托真实实现，以计数取代不稳定的耗时阈值。
    find_end = response_capture.find_sse_event_end
    # 为 large_event_search_work_is_linear 准备 ranges 场景数据
    ranges: list[tuple[int, int]] = []
    # 为 large_event_search_work_is_linear 准备 classifier 场景数据
    classifier = response_capture.sse_error_payload
    # 为 large_event_search_work_is_linear 准备 classified 场景数据
    classified: list[bytes] = []

    def classify(event: bytes | bytearray) -> tuple[dict[str, object] | None, bool]:
        """保存调用时的字节快照，避免真实缓冲被消费后污染测试观察值。"""
        # 观察器自己复制，生产分类器保持同步借用输入而不保留其引用。
        classified.append(bytes(event))
        # 将 classifier、event 交还调用方，作为 classify 的处理结果
        return classifier(event)

    def search(buffer: bytearray, pos: int, *, lf_only: bool) -> int | None:
        """记录逻辑搜索范围，不把范围总和当作内部比较次数。"""
        # 空缓冲检查也计入；每片一次的 CR 检查由独立工作量用例约束。
        ranges.append((pos, len(buffer)))
        # 将 find_end、buffer、pos、lf_only 交还调用方，作为 search 的处理结果
        return find_end(buffer, pos, lf_only=lf_only)

    # 观察生产调用点，确保字节快路径仍遵守原跨片游标上界。
    monkeypatch.setattr(response_capture, "find_sse_event_end", search)
    # 为 large_event_search_work_is_linear 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(response_capture, "sse_error_payload", classify)
    # 1 MiB 单事件即使一次交给 feed，也会经历内部 64 KiB 切片。
    event = _sized_event(1024 * 1024, error=error)
    # 为 large_event_search_work_is_linear 准备 selector 场景数据
    selector = _selector(prefix_budget=97)
    # 逐轮处理 range、chunk_size、len、event，使 test_large_event_search_work_is_linear 按声明的范围推进
    for start in range(0, len(event), chunk_size):
        # 调用 selector.feed 完成 test_large_event_search_work_is_linear 此阶段的边界操作
        selector.feed(event[start : start + chunk_size])
    # 调用 selector.feed 完成 test_large_event_search_work_is_linear 此阶段的边界操作
    selector.feed(b"", final=True)
    # 正常事件只分类不保留，错误事件保留同一前缀和完整累计字节数。
    _assert_capture(selector, event if error else b"")
    # 核对 classified、event 满足 large_event_search_work_is_linear 的预期契约
    assert classified == [event]
    # 核对 selector.pending 满足 large_event_search_work_is_linear 的预期契约
    assert not selector.pending
    # 每段最多重扫三个未决尾字节；原版从零开始会显著突破这个线性上界。
    pieces = len(event) // min(chunk_size, 65536)
    # 核对 len、ranges、pieces 满足 large_event_search_work_is_linear 的预期契约
    assert len(ranges) == pieces + 1
    # 核对 sum、len、event、length、start 满足 large_event_search_work_is_linear 的预期契约
    assert sum(length - start for start, length in ranges) <= len(event) + 3 * (pieces - 1)


# 三种分隔符和三种协议错误形状都保留事件名称、Unicode 及原始字节。
@pytest.mark.parametrize("delimiter", [b"\n\n", b"\r\n\r\n", b"\r\r"], ids=["lf", "crlf", "cr"])
@pytest.mark.parametrize(
    ("name", "payload"),
    [
        (None, {"error": {"message": "中文🙂"}}),
        ("error", {"type": "error", "error": {"type": "overloaded_error", "message": "中文🙂"}}),
        ("response.failed", {"type": "response.failed", "response": {"error": {"message": "中文🙂"}}}),
    ],
    ids=["openai-chat", "anthropic", "openai-responses"],
)
def test_protocol_errors_survive_every_split(delimiter: bytes, name: str | None, payload: dict[str, object]) -> None:
    """所有两段切分点及逐字节输入都选择同一错误，普通正文不进入审计。"""
    # 前后普通事件验证消费一个事件后，后续事件从新的缓冲起点继续识别。
    normal = _event({"choices": [{"delta": {"content": "私有正常正文"}}]}, delimiter)
    # 为 protocol_errors_survive_every_split 准备 error 场景数据
    error = _event(payload, delimiter, name=name)
    # 为 protocol_errors_survive_every_split 准备 stream 场景数据
    stream = normal + error + normal + b"data: [DONE]" + delimiter
    # 每个切分使用独立捕获器，空片不能提前结束或丢失跨片分隔符。
    for cut in range(len(stream) + 1):
        # 为 protocol_errors_survive_every_split 准备 selector 场景数据
        selector = _selector()
        # 调用 selector.feed 完成 test_protocol_errors_survive_every_split 此阶段的边界操作
        selector.feed(stream[:cut])
        # 调用 selector.feed 完成 test_protocol_errors_survive_every_split 此阶段的边界操作
        selector.feed(b"")
        # 调用 selector.feed 完成 test_protocol_errors_survive_every_split 此阶段的边界操作
        selector.feed(stream[cut:], final=True)
        # 调用 _assert_capture 完成 test_protocol_errors_survive_every_split 此阶段的边界操作
        _assert_capture(selector, error)
        # 核对 selector.pending 满足 protocol_errors_survive_every_split 的预期契约
        assert not selector.pending
    # 字节粒度同时覆盖四字节分隔符和 UTF-8 中文/emoji 内部边界。
    selector = _selector()
    # 逐轮处理 stream，使 test_protocol_errors_survive_every_split 按声明的范围推进
    for value in stream:
        # 调用 selector.feed 完成 test_protocol_errors_survive_every_split 此阶段的边界操作
        selector.feed(bytes((value,)))
    # 调用 selector.feed 完成 test_protocol_errors_survive_every_split 此阶段的边界操作
    selector.feed(b"", final=True)
    # 调用 _assert_capture 完成 test_protocol_errors_survive_every_split 此阶段的边界操作
    _assert_capture(selector, error)


# 分类规则保持原兼容范围，包括具名非 JSON、转义字段名和多行 data。
@pytest.mark.parametrize(
    ("event", "is_error"),
    [
        (b'data: {"message":"ordinary"}\n\n', False),
        (b'data: {"error":null}\n\n', False),
        (b"data: null\n\n", False),
        (b"data: {not-json}\n\n", False),
        (b"data: [DONE]\n\n", False),
        (b"event:error\ndata: not JSON\n\n", True),
        (b"event: response.failed\ndata: null\n\n", True),
        (b'data: {"\\u0065rror":{"message":"escaped"}}\n\n', True),
        (b'data: {"error":\ndata: {"message":"multiline"}}\n\n', True),
        (b"event:error\ndata: \xff\n\n", True),
    ],
)
def test_special_error_classification_keeps_original_bytes(event: bytes, is_error: bool) -> None:
    """逐字节输入不改变既有错误判断或非法 UTF-8 的证据解码策略。"""
    # 不提前解码或合并 data 行，分类和字节选择均由生产函数完成。
    selector = _selector()
    # 逐轮处理 event，使 test_special_error_classification_keeps_original_bytes 按声明的范围推进
    for value in event:
        # 调用 selector.feed 完成 test_special_error_classification_keeps_original_bytes 此阶段的边界操作
        selector.feed(bytes((value,)))
    # 调用 selector.feed 完成 test_special_error_classification_keeps_original_bytes 此阶段的边界操作
    selector.feed(b"", final=True)
    # 调用 _assert_capture 完成 test_special_error_classification_keeps_original_bytes 此阶段的边界操作
    _assert_capture(selector, event if is_error else b"")


# 超限可发生在完整 body 或未完成事件中，两种情况都需继续选择后续合法错误。
@pytest.mark.parametrize("delimiter", [b"\n\n", b"\r\n\r\n", b"\r\r"])
@pytest.mark.parametrize("chunk_size", [1, 17, 65536])
def test_oversize_discard_resumes_at_next_event(delimiter: bytes, chunk_size: int) -> None:
    """截断缓冲后不会沿用旧搜索起点，也不会把丢弃内容拼到下一错误。"""
    # 独立前缀预算只影响快照长度，不能代替完整事件预算。
    selector = _selector(event_budget=80, prefix_budget=23)
    # 为 oversize_discard_resumes_at_next_event 准备 normal 场景数据
    normal = _event({"choices": [{"delta": {"content": "private"}}]}, delimiter)
    # 为 oversize_discard_resumes_at_next_event 准备 oversized 场景数据
    oversized = _event({"error": {"message": "x" * 200}}, delimiter)
    # 为 oversize_discard_resumes_at_next_event 准备 valid 场景数据
    valid = _event({"error": {"message": "valid"}}, delimiter)
    # 为 oversize_discard_resumes_at_next_event 准备 stream 场景数据
    stream = normal + oversized + valid
    # 逐片和完整 body 覆盖 discarding、跨片分隔符和前缀移除后的连续处理。
    for start in range(0, len(stream), chunk_size):
        # 调用 selector.feed 完成 test_oversize_discard_resumes_at_next_event 此阶段的边界操作
        selector.feed(stream[start : start + chunk_size])
    # 调用 selector.feed 完成 test_oversize_discard_resumes_at_next_event 此阶段的边界操作
    selector.feed(b"", final=True)
    # 调用 _assert_capture 完成 test_oversize_discard_resumes_at_next_event 此阶段的边界操作
    _assert_capture(selector, valid, selection_complete=False)
    # 核对 selector.pending、selector.discarding 满足 oversize_discard_resumes_at_next_event 的预期契约
    assert not selector.pending and not selector.discarding


# 匹配位置必须继续使用整个事件的绝对偏移，不能因 pos 非零而缩小预算分母。
@pytest.mark.parametrize("budget_delta", [-1, 0, 1])
@pytest.mark.parametrize("chunk_size", [7, 65536])
def test_event_budget_counts_whole_event(budget_delta: int, chunk_size: int) -> None:
    """恰好上限可选取，超过一字节仍丢弃并标记选择不完整。"""
    # 小分片先形成非零扫描游标，再让完整事件边界触发原上限判断。
    event = _sized_event(96, error=True)
    # 为 event_budget_counts_whole_event 准备 selector 场景数据
    selector = _selector(event_budget=len(event) + budget_delta)
    # 逐轮处理 range、chunk_size、len、event，使 test_event_budget_counts_whole_event 按声明的范围推进
    for start in range(0, len(event), chunk_size):
        # 调用 selector.feed 完成 test_event_budget_counts_whole_event 此阶段的边界操作
        selector.feed(event[start : start + chunk_size])
    # 调用 selector.feed 完成 test_event_budget_counts_whole_event 此阶段的边界操作
    selector.feed(b"", final=True)
    # 调用 _assert_capture 完成 test_event_budget_counts_whole_event 此阶段的边界操作
    _assert_capture(selector, event if budget_delta >= 0 else b"", selection_complete=budget_delta >= 0)
    # 核对 selector.pending 满足 event_budget_counts_whole_event 的预期契约
    assert not selector.pending


def test_oversized_unterminated_tail_is_not_captured() -> None:
    """结束冲刷不能重新选取此前已超限丢弃的无分隔符错误。"""
    # 首片先推进搜索起点，次片超限后必须保留丢弃状态直到结束。
    event = _sized_event(128, error=True)[:-2]
    # 为 oversized_unterminated_tail_is_not_captured 准备 selector 场景数据
    selector = _selector(event_budget=64)
    # 调用 selector.feed 完成 test_oversized_unterminated_tail_is_not_captured 此阶段的边界操作
    selector.feed(event[:40])
    # 调用 selector.feed 完成 test_oversized_unterminated_tail_is_not_captured 此阶段的边界操作
    selector.feed(event[40:])
    # 调用 selector.feed 完成 test_oversized_unterminated_tail_is_not_captured 此阶段的边界操作
    selector.feed(b"", final=True)
    # 调用 _assert_capture 完成 test_oversized_unterminated_tail_is_not_captured 此阶段的边界操作
    _assert_capture(selector, b"", selection_complete=False)
    # 核对 selector.pending 满足 oversized_unterminated_tail_is_not_captured 的预期契约
    assert not selector.pending


def test_finalization_clears_cursor_and_remains_idempotent() -> None:
    """无分隔符尾帧只记录一次，清空后后续事件不会被旧偏移跳过。"""
    # 尾帧推进游标到比后续事件更大的位置，使漏重置能被字节结果识别。
    tail = _sized_event(96, error=True)[:-2]
    # 为 finalization_clears_cursor_and_remains_idempotent 准备 selector 场景数据
    selector = _selector()
    # 调用 selector.feed 完成 test_finalization_clears_cursor_and_remains_idempotent 此阶段的边界操作
    selector.feed(tail[:40])
    # 调用 selector.feed 完成 test_finalization_clears_cursor_and_remains_idempotent 此阶段的边界操作
    selector.feed(tail[40:], final=True)
    # 调用 selector.feed 完成 test_finalization_clears_cursor_and_remains_idempotent 此阶段的边界操作
    selector.feed(b"", final=True)
    # 调用 _assert_capture 完成 test_finalization_clears_cursor_and_remains_idempotent 此阶段的边界操作
    _assert_capture(selector, tail)
    # 保留现有类的再次 feed 行为；普通帧消费后仍需正确选择新错误。
    following = _event({"error": {"message": "next"}})
    # 调用 selector.feed 完成 test_finalization_clears_cursor_and_remains_idempotent 此阶段的边界操作
    selector.feed(b"data: {}\n\n" + following, final=True)
    # 调用 _assert_capture 完成 test_finalization_clears_cursor_and_remains_idempotent 此阶段的边界操作
    _assert_capture(selector, tail + following)
    # 核对 selector.pending 满足 finalization_clears_cursor_and_remains_idempotent 的预期契约
    assert not selector.pending


def test_error_prefix_can_end_inside_utf8_character() -> None:
    """游标只处理分隔符，错误前缀仍按字节截断并使用既有 replace 解码。"""
    # 截断在中文首字节内部，不得为获得合法 UTF-8 改写前缀预算。
    event = _event({"error": {"message": "中文🙂"}})
    # 为 error_prefix_can_end_inside_utf8_character 准备 budget 场景数据
    budget = event.index("中".encode()) + 1
    # 为 error_prefix_can_end_inside_utf8_character 准备 selector 场景数据
    selector = _selector(prefix_budget=budget)
    # 调用 selector.feed 完成 test_error_prefix_can_end_inside_utf8_character 此阶段的边界操作
    selector.feed(event[:budget])
    # 调用 selector.feed 完成 test_error_prefix_can_end_inside_utf8_character 此阶段的边界操作
    selector.feed(event[budget:], final=True)
    # 调用 _assert_capture 完成 test_error_prefix_can_end_inside_utf8_character 此阶段的边界操作
    _assert_capture(selector, event)


def test_existing_constructor_can_seed_pending_tail() -> None:
    """私有游标不改变原位置参数或已有缓冲的首次解析。"""
    # 模拟已有调用方传入未完成错误，后续分隔符必须从其缓冲起点搜索。
    event = _event({"error": {"message": "seed"}})
    # 为 existing_constructor_can_seed_pending_tail 准备 capture 场景数据
    capture = ResponseCapture(content_type=_CONTENT_TYPE)
    # 为 existing_constructor_can_seed_pending_tail 准备 selector 场景数据
    selector = SSEErrorCapture(capture, bytearray(event[:-2]), False, len(event))
    # 调用 selector.feed 完成 test_existing_constructor_can_seed_pending_tail 此阶段的边界操作
    selector.feed(event[-2:], final=True)
    # 调用 _assert_capture 完成 test_existing_constructor_can_seed_pending_tail 此阶段的边界操作
    _assert_capture(selector, event)


def test_interleaved_captures_keep_independent_event_state() -> None:
    """两条流交替处理半帧时，不共享扫描位置或错误正文。"""
    # 不同长度和分片位置让跨实例共享状态无法偶然得到相同结果。
    first, second = _selector(), _selector()
    # 为 interleaved_captures_keep_independent_event_state 准备 (first_event, second_event) 场景数据
    first_event, second_event = _sized_event(96, error=True), _event({"error": {"message": "other"}})
    # 调用 first.feed 完成 test_interleaved_captures_keep_independent_event_state 此阶段的边界操作
    first.feed(first_event[:75])
    # 调用 second.feed 完成 test_interleaved_captures_keep_independent_event_state 此阶段的边界操作
    second.feed(second_event[:7])
    # 调用 first.feed 完成 test_interleaved_captures_keep_independent_event_state 此阶段的边界操作
    first.feed(first_event[75:], final=True)
    # 调用 second.feed 完成 test_interleaved_captures_keep_independent_event_state 此阶段的边界操作
    second.feed(second_event[7:], final=True)
    # 调用 _assert_capture 完成 test_interleaved_captures_keep_independent_event_state 此阶段的边界操作
    _assert_capture(first, first_event)
    # 调用 _assert_capture 完成 test_interleaved_captures_keep_independent_event_state 此阶段的边界操作
    _assert_capture(second, second_event)


# 三个数据面入口共享发送审计；断连时只允许选择实际已被 send 接受的尾帧字节。
@pytest.mark.parametrize("path", ["/v1/chat/completions", "/v1/messages", "/v1/responses"])
@pytest.mark.parametrize("outcome", ["success", "disconnect", "cancel"])
async def test_large_error_audit_keeps_asgi_send_boundary(
    monkeypatch: pytest.MonkeyPatch, path: str, outcome: str
) -> None:
    """真实中间件在大错误末尾发送失败时不补造分隔符，取消仍沿原终态传播。"""
    # 持久化替身保留真实 emit 的序号、独立快照和收尾，不访问业务数据库或磁盘。
    persist = AsyncMock()
    # 为 large_error_audit_keeps_asgi_send_boundary 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(request_audit, "persist", persist)
    # 为 large_error_audit_keeps_asgi_send_boundary 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(response_capture.settings, "REQUEST_AUDIT_RESPONSE_MAX_BYTES", 64)
    # 为 large_error_audit_keeps_asgi_send_boundary 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(response_capture.settings, "UPSTREAM_SSE_EVENT_MAX_BYTES", 256 * 1024)
    # 为 large_error_audit_keeps_asgi_send_boundary 准备 normal 场景数据
    normal = _event({"choices": [{"delta": {"content": "private normal body"}}]})
    # 为 large_error_audit_keeps_asgi_send_boundary 准备 error 场景数据
    error = _sized_event(128 * 1024, error=True)
    # 为 large_error_audit_keeps_asgi_send_boundary 准备 accepted 场景数据
    accepted: list[bytes] = []

    async def app(_scope: Scope, _receive: Receive, send: Send) -> None:
        """发送正常帧和大错误正文，再单独发送尾部分隔符。"""
        # 大正文内部会切成两段，末尾两个字节必须在 send 成功后才能进入捕获器。
        await send(
            {"type": "http.response.start", "status": 200, "headers": [(b"content-type", _CONTENT_TYPE.encode())]}
        )
        # 逐轮处理 normal、error，使 app 按声明的范围推进
        for body in (normal, error[:-2], error[-2:]):
            # 等待 send 完成 app 此阶段的边界操作
            await send({"type": "http.response.body", "body": body, "more_body": True})
        # 等待 send 完成 app 此阶段的边界操作
        await send({"type": "http.response.body", "body": b"", "more_body": False})

    async def receive() -> Message:
        """提供合法的空请求消息，本例没有网络或请求体读取。"""
        # 不额外注入断连，由实际发送返回值决定响应终态。
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: Message) -> None:
        """接受大错误 JSON 正文，仅对其末尾分隔符选择失败或取消。"""
        # 抛出时不加入 accepted，确保测试不会把生成的尾部当作已发送字节。
        if message["type"] == "http.response.body" and message.get("body"):
            # 为 send 准备 body 场景数据
            body = message["body"]
            # 用 body、outcome、error 守住此处前置约束，不满足合法路径时立即拒绝继续
            if body == error[-2:] and outcome == "disconnect":
                # 终止 send 此条失败路径，将异常交给调用方决定后续处理
                raise OSError("synthetic client disconnect")
            # 用 body、outcome、error 守住此处前置约束，不满足合法路径时立即拒绝继续
            if body == error[-2:] and outcome == "cancel":
                # 终止 send 此条失败路径，将异常交给调用方决定后续处理
                raise asyncio.CancelledError
            # 通过 accepted.append 维护 send 的阶段集合，使后续成员处理基于最新状态
            accepted.append(body)

    # 通过真实审计中间件检查完整发送、失败传播和取消收尾；不启动 HTTP 服务。
    scope: Scope = {"type": "http", "method": "POST", "path": path}
    # 依据 outcome 区分处理路径，保证 test_large_error_audit_keeps_asgi_send_boundary 只执行适用分支
    if outcome == "success":
        # 等待 RequestAuditMiddleware(…) 完成 test_large_error_audit_keeps_asgi_send_boundary 此阶段的边界操作
        await RequestAuditMiddleware(app)(scope, receive, send)
    # 依据 outcome 区分处理路径，保证 test_large_error_audit_keeps_asgi_send_boundary 只执行适用分支
    elif outcome == "disconnect":
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 large_error_audit_keeps_asgi_send_boundary 通过
        with pytest.raises(OSError, match="synthetic client disconnect"):
            # 等待 RequestAuditMiddleware(…) 完成 test_large_error_audit_keeps_asgi_send_boundary 此阶段的边界操作
            await RequestAuditMiddleware(app)(scope, receive, send)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 large_error_audit_keeps_asgi_send_boundary 通过
        with pytest.raises(asyncio.CancelledError):
            # 等待 RequestAuditMiddleware(…) 完成 test_large_error_audit_keeps_asgi_send_boundary 此阶段的边界操作
            await RequestAuditMiddleware(app)(scope, receive, send)
    # 失败后收尾仍可选择已发送的合法 JSON 尾帧，但不能补入未发送的空行。
    expected = error if outcome == "success" else error[:-2]
    # 核对 Constant.join、accepted、normal、expected 满足 large_error_audit_keeps_asgi_send_boundary 的预期契约
    assert b"".join(accepted) == normal + expected
    # 为 large_error_audit_keeps_asgi_send_boundary 准备 final 场景数据
    final = persist.call_args.args[0]
    # A successfully delivered error frame is a failed business response, independently of transport completion.
    assert final["status"] == ("failed" if outcome == "success" else "disconnected")
    # 核对 final、_CONTENT_TYPE、expected[索引].decode、len、expected 满足 large_error_audit_keeps_asgi_send_boundary 的预期契约
    assert final["client_response"] == {
        "body": expected[:64].decode(),
        "content_type": _CONTENT_TYPE,
        "scope": "error_events",
        "total_bytes": len(expected),
        "truncated": True,
        "complete": outcome == "success",
    }
    # 正常正文不进入终态错误快照，初始及最终持久化快照也不能相互污染。
    assert "private normal body" not in str(final)
    # 核对 persist.call_args_list[索引].args、persist.call_args_list 满足 large_error_audit_keeps_asgi_send_boundary 的预期契约
    assert "client_response" not in persist.call_args_list[0].args[0]
