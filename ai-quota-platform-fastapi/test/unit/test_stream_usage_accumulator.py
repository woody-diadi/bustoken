"""SSE usage and evidence must depend on bytes, not network chunk boundaries."""

# Small deterministic fragments test correctness and scan work without timing or external services.
from collections.abc import AsyncIterator

# 装配 json 依赖，使 test_stream_usage_accumulator 使用标准接口完成其职责
import json

# 装配 Any, SupportsIndex 依赖，使 test_stream_usage_accumulator 使用标准接口完成其职责
from typing import Any, SupportsIndex

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_stream_usage_accumulator 使用标准接口完成其职责
import pytest

# Exercise both the shared parser and its production HTTP response owner.
from app.domains.accounting.gateway import StreamUsageAccumulator

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import ConsumptionDisposition, UpstreamDispatchError

# 复用真实实现 app.domains.accounting.upstream_http，避免在本模块复制其规则
from app.domains.accounting.upstream_http import ProductionHttpByteStream


def data_line(payload: Any, ending: bytes = b"\n") -> bytes:
    """Encode literal Unicode rather than JSON escapes so split code points are exercised."""
    # UTF-8 stays intact until feed receives the chosen network partitions.
    return b"data: " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + ending


def frames(protocol: str) -> list[dict[str, Any]]:
    """Supply distinct intermediate and terminal frames for each supported protocol."""
    # Provider IDs and models contain multibyte characters; numeric token expectations remain explicit.
    identity = {"id": "请求-🙂", "model": "中文模型🙂"}
    # 根据 protocol 识别可提前完成的路径，避免继续执行后续步骤
    if protocol == "anthropic_messages":
        # 将 identity 交还调用方，作为 frames 的处理结果
        return [
            {"type": "message_start", "message": {**identity, "usage": {"input_tokens": 2}}},
            {"type": "message_delta", **identity, "usage": {"output_tokens": 3}},
        ]
    # 根据 protocol 识别可提前完成的路径，避免继续执行后续步骤
    if protocol == "openai_responses":
        # 将 identity 交还调用方，作为 frames 的处理结果
        return [
            {"type": "response.output_text.delta", "delta": "中文🙂", "usage": {"total_tokens": 99}},
            {"type": "response.completed", "response": {**identity, "usage": {"input_tokens": 2, "output_tokens": 3}}},
        ]
    # Empty usage in an intermediate Chat frame must not replace the terminal token report.
    return [
        {"choices": [{"delta": {"content": "中文🙂"}}], "usage": {}},
        {**identity, "usage": {"prompt_tokens": 2, "completion_tokens": 3, "total_tokens": 5}},
    ]


def test_preserves_unicode_split_inside_codepoint() -> None:
    """Reproduce the confirmed loss of the first Chinese character across two chunks."""
    # The source bytes are identical; only the first UTF-8 character's partition changes.
    payload = frames("openai_chat")[-1]
    # 为 preserves_unicode_split_inside_codepoint 准备 wire 场景数据
    wire = data_line(payload)
    # 为 preserves_unicode_split_inside_codepoint 准备 cut 场景数据
    cut = wire.index("中".encode()) + 1
    # 为 preserves_unicode_split_inside_codepoint 准备 accumulator 场景数据
    accumulator = StreamUsageAccumulator("openai_chat")
    # 调用 accumulator.feed 完成 test_preserves_unicode_split_inside_codepoint 此阶段的边界操作
    accumulator.feed(wire[:cut])
    # 调用 accumulator.feed 完成 test_preserves_unicode_split_inside_codepoint 此阶段的边界操作
    accumulator.feed(wire[cut:])
    # 核对 accumulator.payload、payload 满足 preserves_unicode_split_inside_codepoint 的预期契约
    assert accumulator.payload == payload
    # 核对 accumulator.finish 满足 preserves_unicode_split_inside_codepoint 的预期契约
    assert accumulator.finish() is not None


@pytest.mark.parametrize("protocol", ["openai_chat", "openai_responses", "anthropic_messages"])
@pytest.mark.parametrize("ending", [b"\n", b"\r\n"])
@pytest.mark.parametrize("terminated", [False, True])
def test_all_partitions_preserve_usage_and_evidence(protocol: str, ending: bytes, terminated: bool) -> None:
    """Every two-part split and bytewise input must match the complete UTF-8 message."""
    # Comments, empty lines and optional DONE exercise ignored lines without changing usage selection.
    events = frames(protocol)
    if protocol == "anthropic_messages":
        events.append({"type": "message_stop"})
    wire = b": heartbeat" + ending + ending.join(data_line(frame, ending) for frame in events)
    # 为 all_partitions_preserve_usage_and_evidence 准备 wire 场景数据
    wire = wire + ending + b"data: [DONE]" + ending if terminated else wire.removesuffix(ending)
    # 为 all_partitions_preserve_usage_and_evidence 准备 whole 场景数据
    whole = StreamUsageAccumulator(protocol)
    # 调用 whole.feed 完成 test_all_partitions_preserve_usage_and_evidence 此阶段的边界操作
    whole.feed(wire)
    # 为 all_partitions_preserve_usage_and_evidence 准备 expected 场景数据
    expected = whole.finish()
    # 核对 expected、expected.normalized_quantities.total_tokens 满足 all_partitions_preserve_usage_and_evidence 的预期契约
    assert expected is not None and expected.normalized_quantities.total_tokens == 5
    # 核对 whole.payload、events 满足 all_partitions_preserve_usage_and_evidence 的预期契约
    assert whole.payload == events[-1]
    # This is an exhaustive boundary check over one small fixture, not a performance benchmark.
    partitions = [[wire[index : index + 1] for index in range(len(wire))]]
    # 通过 partitions.extend 维护 test_all_partitions_preserve_usage_and_evidence 的阶段集合，使后续成员处理基于最新状态
    partitions.extend([wire[:cut], b"", wire[cut:]] for cut in range(len(wire) + 1))
    # 逐轮处理 partitions，使 test_all_partitions_preserve_usage_and_evidence 按声明的范围推进
    for chunks in partitions:
        # 为 all_partitions_preserve_usage_and_evidence 准备 accumulator 场景数据
        accumulator = StreamUsageAccumulator(protocol)
        # 逐轮处理 chunks，使 test_all_partitions_preserve_usage_and_evidence 按声明的范围推进
        for chunk in chunks:
            # 调用 accumulator.feed 完成 test_all_partitions_preserve_usage_and_evidence 此阶段的边界操作
            accumulator.feed(chunk)
        # 核对 expected、accumulator.finish 满足 all_partitions_preserve_usage_and_evidence 的预期契约
        assert accumulator.finish() == expected
        # 核对 accumulator.payload、events 满足 all_partitions_preserve_usage_and_evidence 的预期契约
        assert accumulator.payload == events[-1]
        # Existing callers may request terminal evidence again; finishing must remain repeatable.
        assert accumulator.finish() == expected


@pytest.mark.parametrize("protocol", ["openai_chat", "openai_responses", "anthropic_messages"])
def test_only_protocol_terminal_frames_produce_usage(protocol: str) -> None:
    """Metadata and incomplete terminal lines cannot prematurely confirm usage."""
    # Preserve each protocol's existing frame selection, including Anthropic's start/delta merge.
    initial, terminal = frames(protocol)
    # 为 only_protocol_terminal_frames_produce_usage 准备 accumulator 场景数据
    accumulator = StreamUsageAccumulator(protocol)
    # 调用 accumulator.feed 完成 test_only_protocol_terminal_frames_produce_usage 此阶段的边界操作
    accumulator.feed(data_line(initial))
    # 为 only_protocol_terminal_frames_produce_usage 准备 initial_usage 场景数据
    assert accumulator.usage is None
    accumulator.feed(data_line(terminal, b""))
    assert accumulator.usage is None
    if protocol == "anthropic_messages":
        accumulator.feed(b'\n\ndata: {"type":"message_stop"}\n\n')
    result = accumulator.finish()
    # 核对 result、result.normalized_quantities.total_tokens 满足 only_protocol_terminal_frames_produce_usage 的预期契约
    assert result is not None and result.normalized_quantities.total_tokens == 5


@pytest.mark.parametrize("chunk_size", [1, 13, 4096])
def test_invalid_lines_and_utf8_keep_existing_tolerance(chunk_size: int) -> None:
    """Malformed lines remain ignorable and truly invalid UTF-8 keeps the existing ignore policy."""
    # Ignored SSE fields, non-object JSON and invalid JSON must not prevent later valid usage.
    prefix = b"event: message\r\nid: 1\n\ndata: []\ndata: null\ndata: {broken}\n"
    # 为 invalid_lines_and_utf8_keep_existing_tolerance 准备 payload 场景数据
    payload = frames("openai_chat")[-1]
    # 为 invalid_lines_and_utf8_keep_existing_tolerance 准备 wire 场景数据
    wire = prefix + data_line(payload).replace(b'"model":', b'\xff"model":')
    # 为 invalid_lines_and_utf8_keep_existing_tolerance 准备 accumulator 场景数据
    accumulator = StreamUsageAccumulator("openai_chat")
    # 逐轮处理 range、chunk_size、len、wire，使 test_invalid_lines_and_utf8_keep_existing_tolerance 按声明的范围推进
    for start in range(0, len(wire), chunk_size):
        # 调用 accumulator.feed 完成 test_invalid_lines_and_utf8_keep_existing_tolerance 此阶段的边界操作
        accumulator.feed(wire[start : start + chunk_size])
    # 保留 result 的实际执行结果，供 invalid_lines_and_utf8_keep_existing_tolerance 核对行为
    result = accumulator.finish()
    # 核对 result、result.normalized_quantities.total_tokens 满足 invalid_lines_and_utf8_keep_existing_tolerance 的预期契约
    assert result is not None and result.normalized_quantities.total_tokens == 5
    # 核对 accumulator.payload、payload 满足 invalid_lines_and_utf8_keep_existing_tolerance 的预期契约
    assert accumulator.payload == payload
    # An incomplete trailing code point remains ignored only at the explicit end of input.
    accumulator.feed(b'data: {"note":"tail\xe4')
    # 核对 result、accumulator.payload、payload、accumulator.finish 满足 invalid_lines_and_utf8_keep_existing_tolerance 的预期契约
    assert accumulator.finish() == result and accumulator.payload == payload


def test_partial_line_continues_after_complete_lines() -> None:
    """Many complete lines and a pending tail share one chunk without losing the next line prefix."""
    # A retained partial prefix is joined with the next chunk, not discarded with consumed lines.
    first = {"usage": {"prompt_tokens": 2, "completion_tokens": 1}, "model": "first"}
    # 为 partial_line_continues_after_complete_lines 准备 last 场景数据
    last = frames("openai_chat")[-1]
    # 为 partial_line_continues_after_complete_lines 准备 last_line 场景数据
    last_line = data_line(last)
    # 为 partial_line_continues_after_complete_lines 准备 accumulator 场景数据
    accumulator = StreamUsageAccumulator("openai_chat")
    # 调用 accumulator.feed 完成 test_partial_line_continues_after_complete_lines 此阶段的边界操作
    accumulator.feed(data_line(first) + b": ignore\n\n" + last_line[:8])
    # 核对 accumulator.payload、first 满足 partial_line_continues_after_complete_lines 的预期契约
    assert accumulator.payload == first
    # 调用 accumulator.feed 完成 test_partial_line_continues_after_complete_lines 此阶段的边界操作
    accumulator.feed(last_line[8:])
    # 核对 accumulator.payload、last 满足 partial_line_continues_after_complete_lines 的预期契约
    assert accumulator.payload == last
    # 保留 result 的实际执行结果，供 partial_line_continues_after_complete_lines 核对行为
    result = accumulator.finish()
    # 核对 result、result.normalized_quantities.total_tokens 满足 partial_line_continues_after_complete_lines 的预期契约
    assert result is not None and result.normalized_quantities.total_tokens == 5


class ScanBuffer(bytearray):
    """Record newline search spans to verify linear scan work without clock measurements."""

    def __init__(self) -> None:
        """Start empty so a byte is counted only when feed actually searches it."""
        # Keep the original bytearray behavior; observation adds no parser decisions.
        super().__init__()
        # 为 __init__ 准备 self.searched_bytes 场景数据
        self.searched_bytes = 0

    def find(self, sub: Any, start: SupportsIndex | None = 0, end: SupportsIndex | None = None) -> int:
        """Count through the first match, or to the end when no newline exists."""
        # Bound the observation by the real search result rather than counting every remaining suffix.
        begin, stop, _ = slice(start, end).indices(len(self))
        # 保留 result 的实际执行结果，供 find 核对行为
        result = super().find(sub, start, end)
        # 推进 self.searched_bytes 的累计状态，让后续判定包含本轮处理结果
        self.searched_bytes += max(0, (result + 1 if result >= 0 else stop) - begin)
        # 将 result 交还调用方，作为 find 的处理结果
        return result


def test_search_work_is_linear_across_fragments_and_complete_lines() -> None:
    """Previously scanned prefixes must not be searched again, even when line removal shifts offsets."""
    # Four incomplete fragments previously searched 6+15+22+33 characters for just 33 input bytes.
    chunks = [b"data: ", b'{"model":', b'"demo",', b'"usage":{}}', b"\n\n: comment\ndata: ", b'{"note":"tail"}\n']
    # 为 search_work_is_linear_across_fragments_and_complete_lines 准备 accumulator 场景数据
    accumulator = StreamUsageAccumulator("openai_chat")
    # 保留 observed 的实际执行结果，供 search_work_is_linear_across_fragments_and_complete_lines 核对行为
    observed = ScanBuffer()
    # 为 search_work_is_linear_across_fragments_and_complete_lines 准备 accumulator._buffer 场景数据
    accumulator._buffer = observed
    # 逐轮处理 chunks，使 test_search_work_is_linear_across_fragments_and_complete_lines 按声明的范围推进
    for chunk in chunks:
        # 调用 accumulator.feed 完成 test_search_work_is_linear_across_fragments_and_complete_lines 此阶段的边界操作
        accumulator.feed(chunk)
    # 核对 accumulator.payload 满足 search_work_is_linear_across_fragments_and_complete_lines 的预期契约
    assert accumulator.payload == {"note": "tail"}
    # 核对 observed.searched_bytes、sum、map、len、chunks 满足 search_work_is_linear_across_fragments_and_complete_lines 的预期契约
    assert observed.searched_bytes == sum(map(len, chunks))
    # 核对 observed 满足 search_work_is_linear_across_fragments_and_complete_lines 的预期契约
    assert not observed


def test_line_failure_does_not_replay_consumed_prefix() -> None:
    """Keep the former consumed-line boundary if protocol handling raises after a complete line."""
    # Malformed Anthropic usage raises during dict conversion; a caller retry must not replay that line.
    accumulator = StreamUsageAccumulator("anthropic_messages")
    # 为 line_failure_does_not_replay_consumed_prefix 准备 (initial, terminal) 场景数据
    initial, terminal = frames("anthropic_messages")
    # 调用 accumulator.feed 完成 test_line_failure_does_not_replay_consumed_prefix 此阶段的边界操作
    accumulator.feed(data_line(initial))
    # 为 line_failure_does_not_replay_consumed_prefix 准备 invalid 场景数据
    invalid = {"type": "message_delta", "usage": 1}
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 line_failure_does_not_replay_consumed_prefix 通过
    accumulator.feed(data_line(invalid) + data_line(terminal))
    accumulator.feed(b'\ndata: {"type":"message_stop"}\n\n')
    assert accumulator.finish() is None


class ChunkStream(httpx.AsyncByteStream):
    """Expose fixture chunks through the production response reader without a network socket."""

    def __init__(self, chunks: list[bytes]) -> None:
        """Retain exact boundaries and record resource closure."""
        # HTTPX must relay these original byte blocks, not re-encode parsed evidence.
        self.chunks = chunks
        # 为 __init__ 准备 self.closed 场景数据
        self.closed = False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        """Yield the finite fixture once."""
        # No timing, concurrency or load generation is involved in this integration check.
        for chunk in self.chunks:
            # 向调用方逐项交付 chunk
            yield chunk

    async def aclose(self) -> None:
        """Allow the response owner to release its transport."""
        # Closure remains observable even when the size guard rejects the response.
        self.closed = True


@pytest.mark.parametrize("protocol", ["openai_chat", "openai_responses", "anthropic_messages"])
@pytest.mark.parametrize("oversized", [False, True])
async def test_production_stream_keeps_bytes_limits_and_completion(protocol: str, oversized: bool) -> None:
    """The real HTTP response wrapper preserves raw bytes, size limits and terminal evidence gating."""
    # Bytewise input includes split Chinese and emoji code points in the production accumulator path.
    events = frames(protocol)
    if protocol == "anthropic_messages":
        events.append({"type": "message_stop"})
    wire = b"".join(data_line(frame) for frame in events)
    # 按此处筛选与映射规则准备 chunks，限定后续处理的数据范围
    chunks = [wire[i : i + 1] for i in range(len(wire))]
    # 为 production_stream_keeps_bytes_limits_and_completion 准备 source 场景数据
    source = ChunkStream(chunks)
    # 保留 response 的实际执行结果，供 production_stream_keeps_bytes_limits_and_completion 核对行为
    response = httpx.Response(200, stream=source, headers={"x-request-id": "synthetic-sse"})
    # 为 production_stream_keeps_bytes_limits_and_completion 准备 stream 场景数据
    stream = ProductionHttpByteStream(
        response=response, protocol=protocol, max_response_bytes=len(wire) - int(oversized)
    )
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Partial reads must never provide successful terminal accounting evidence.
        with pytest.raises(RuntimeError, match="unavailable before completion"):
            # 调用 stream.evidence 完成 test_production_stream_keeps_bytes_limits_and_completion 此阶段的边界操作
            stream.evidence()
        # 依据 oversized 区分处理路径，保证 test_production_stream_keeps_bytes_limits_and_completion 只执行适用分支
        if oversized:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 production_stream_keeps_bytes_limits_and_completion 通过
            with pytest.raises(UpstreamDispatchError) as caught:
                # 按此处筛选与映射规则准备 _，限定后续处理的数据范围
                _ = [chunk async for chunk in stream.iter_bytes()]
            # 核对 caught.value.code 满足 production_stream_keeps_bytes_limits_and_completion 的预期契约
            assert caught.value.code == "upstream_response_too_large"
            # 核对 caught.value.disposition、ConsumptionDisposition.POSSIBLY_CONSUMED 满足 production_stream_keeps_bytes_lim…
            assert caught.value.disposition is ConsumptionDisposition.POSSIBLY_CONSUMED
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 production_stream_keeps_bytes_limits_and_completion 通过
            with pytest.raises(RuntimeError, match="unavailable before completion"):
                # 调用 stream.evidence 完成 test_production_stream_keeps_bytes_limits_and_completion 此阶段的边界操作
                stream.evidence()
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对 chunks、chunk、stream.iter_bytes 满足 production_stream_keeps_bytes_limits_and_completion 的预期契约
            assert [chunk async for chunk in stream.iter_bytes()] == chunks
            # 为 production_stream_keeps_bytes_limits_and_completion 准备 evidence 场景数据
            evidence = stream.evidence()
            # 核对 evidence.payload、events 满足 production_stream_keeps_bytes_limits_and_completion 的预期契约
            assert evidence.payload == events[-1]
            # 核对 evidence.normalization 满足 production_stream_keeps_bytes_limits_and_completion 的预期契约
            assert evidence.normalization is not None
            # 核对 evidence.normalization.normalized_quantities.tota… 满足 production_stream_keeps_bytes_limits_and_complet…
            assert evidence.normalization.normalized_quantities.total_tokens == 5
            # 核对 evidence.disposition、ConsumptionDisposition.USAGE_CONFIRMED 满足 production_stream_keeps_bytes_limits_an…
            assert evidence.disposition is ConsumptionDisposition.USAGE_CONFIRMED
            # 核对 evidence.upstream_request_id 满足 production_stream_keeps_bytes_limits_and_completion 的预期契约
            assert evidence.upstream_request_id == "synthetic-sse"
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Production response ownership is unchanged for both success and oversized input.
        await stream.aclose()
    # 核对 source.closed 满足 production_stream_keeps_bytes_limits_and_completion 的预期契约
    assert source.closed


@pytest.mark.parametrize("chunk_size", [1, 13, 4096])
@pytest.mark.parametrize("had_usage", [False, True])
def test_done_fences_later_usage_and_tier_across_fragments(chunk_size: int, had_usage: bool) -> None:
    """DONE closes billing evidence even when later transport bytes look like valid usage."""
    # Keep malformed-line tolerance separate from a valid protocol terminator.
    before = {**frames("openai_chat")[-1], "service_tier": "priority"}
    # 为 done_fences_later_usage_and_tier_across_fragments 准备 after 场景数据
    after = {"service_tier": "flex", "usage": {"prompt_tokens": 99999, "completion_tokens": 99999}}
    # 为 done_fences_later_usage_and_tier_across_fragments 准备 wire 场景数据
    wire = (data_line(before) if had_usage else b"") + b"data: [DONE]\n\n" + data_line(after)
    # 为 done_fences_later_usage_and_tier_across_fragments 准备 accumulator 场景数据
    accumulator = StreamUsageAccumulator("openai_chat")
    # 逐轮处理 range、chunk_size、len、wire，使 test_done_fences_later_usage_and_tier_across_fragments 按声明的范围推进
    for start in range(0, len(wire), chunk_size):
        # 调用 accumulator.feed 完成 test_done_fences_later_usage_and_tier_across_fragments 此阶段的边界操作
        accumulator.feed(wire[start : start + chunk_size])
    # 保留 result 的实际执行结果，供 done_fences_later_usage_and_tier_across_fragments 核对行为
    result = accumulator.finish()
    # 依据 had_usage 区分处理路径，保证 test_done_fences_later_usage_and_tier_across_fragments 只执行适用分支
    if had_usage:
        # 核对 result、result.normalized_quantities.total_tokens 满足 done_fences_later_usage_and_tier_across_fragments 的预期契约
        assert result is not None and result.normalized_quantities.total_tokens == 5
        # 核对 accumulator.payload、before 满足 done_fences_later_usage_and_tier_across_fragments 的预期契约
        assert accumulator.payload == before
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 result 满足 done_fences_later_usage_and_tier_across_fragments 的预期契约
        assert result is None
        # 核对 accumulator.payload 满足 done_fences_later_usage_and_tier_across_fragments 的预期契约
        assert accumulator.payload is None
    # 核对 had_usage、accumulator.service_tier_observer.as_dict 满足 done_fences_later_usage_and_tier_across_fragments 的预期契约
    assert accumulator.service_tier_observer.as_dict()["tier"] == ("priority" if had_usage else None)
    # 核对 result、accumulator.finish 满足 done_fences_later_usage_and_tier_across_fragments 的预期契约
    assert accumulator.finish() == result


@pytest.mark.parametrize("protocol", ["openai_chat", "openai_responses", "anthropic_messages"])
@pytest.mark.parametrize("ending", [b"\n", b"\r\n"])
@pytest.mark.parametrize("terminated", [False, True])
def test_multiline_data_keeps_usage_unicode_and_terminal_evidence(protocol, ending, terminated):
    """SSE joins data fields with LF before JSON decoding, including final EOF events."""
    # 为 multiline_data_keeps_usage_unicode_and_terminal_evidence 准备 events 场景数据
    events = frames(protocol)
    if protocol == "anthropic_messages":
        events.append({"type": "message_stop"})
    encoded = []
    # 逐轮处理 events，使 test_multiline_data_keeps_usage_unicode_and_terminal_evidence 按声明的范围推进
    for payload in events:
        # 为 multiline_data_keeps_usage_unicode_and_terminal_evidence 准备 lines 场景数据
        lines = json.dumps(payload, ensure_ascii=False, indent=1).encode().splitlines()
        # 通过 encoded.append 维护 test_multiline_data_keeps_usage_unicode_and_terminal_evidence 的阶段集合，使后续成员处理基于最新状态
        encoded.append(ending.join(b"data: " + line for line in lines) + ending * 2)
    # 为 multiline_data_keeps_usage_unicode_and_terminal_evidence 准备 wire 场景数据
    wire = b"".join(encoded)
    # 依据 terminated 区分处理路径，保证 test_multiline_data_keeps_usage_unicode_and_terminal_evidence 只执行适用分支
    if not terminated:
        # 为 multiline_data_keeps_usage_unicode_and_terminal_evidence 准备 wire 场景数据
        wire = wire.removesuffix(ending * 2)
    # 逐轮处理 range、len、wire，使 test_multiline_data_keeps_usage_unicode_and_terminal_evidence 按声明的范围推进
    for cut in range(len(wire) + 1):
        # 为 multiline_data_keeps_usage_unicode_and_terminal_evidence 准备 accumulator 场景数据
        accumulator = StreamUsageAccumulator(protocol)
        # 调用 accumulator.feed 完成 test_multiline_data_keeps_usage_unicode_and_terminal_evidence 此阶段的边界操作
        accumulator.feed(wire[:cut])
        # 调用 accumulator.feed 完成 test_multiline_data_keeps_usage_unicode_and_terminal_evidence 此阶段的边界操作
        accumulator.feed(wire[cut:])
        # 保留 result 的实际执行结果，供 multiline_data_keeps_usage_unicode_and_terminal_evidence 核对行为
        result = accumulator.finish()
        # 核对 result.normalized_quantities.total_tokens 满足 multiline_data_keeps_usage_unicode_and_terminal_evidence 的预期契约
        assert result.normalized_quantities.total_tokens == 5
        # 核对 accumulator.payload、events 满足 multiline_data_keeps_usage_unicode_and_terminal_evidence 的预期契约
        assert accumulator.payload == events[-1]
        # 核对 result、accumulator.finish 满足 multiline_data_keeps_usage_unicode_and_terminal_evidence 的预期契约
        assert accumulator.finish() == result


def test_multiline_decodes_once_at_event_boundary_and_finish_is_idempotent(monkeypatch):
    """An incomplete first line does not cause full-prefix parsing for each following data field."""

    # 复用真实实现 app.domains.accounting，避免在本模块复制其规则
    from app.domains.accounting import gateway

    # 为 multiline_decodes_once_at_event_boundary_and_finish_is_idempotent 准备 wire 场景数据
    wire = b'data: {\ndata: "usage": {\ndata: "prompt_tokens": 2,\ndata: "completion_tokens": 3\ndata: }\ndata: }'
    # 为 multiline_decodes_once_at_event_boundary_and_finish_is_idempotent 准备 decode 场景数据
    decode = gateway.json.loads
    # 为 multiline_decodes_once_at_event_boundary_and_finish_is_idempotent 准备 calls 场景数据
    calls = []

    # 定义函数 counted，接收 payload
    def counted(payload):
        # 通过 calls.append 维护 counted 的阶段集合，使后续成员处理基于最新状态
        calls.append(len(payload))
        # 将 decode、payload 交还调用方，作为 counted 的处理结果
        return decode(payload)

    # 为 multiline_decodes_once_at_event_boundary_and_finish_is_idempotent 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway.json, "loads", counted)
    # 为 multiline_decodes_once_at_event_boundary_and_finish_is_idempotent 准备 accumulator 场景数据
    accumulator = StreamUsageAccumulator("openai_chat")
    # 逐轮处理 wire，使 test_multiline_decodes_once_at_event_boundary_and_finish_is_idempotent 按声明的范围推进
    for byte in wire:
        # 调用 accumulator.feed 完成 test_multiline_decodes_once_at_event_boundary_and_finish_is_idempotent 此阶段的边界操作
        accumulator.feed(bytes([byte]))
    # 核对 calls 满足 multiline_decodes_once_at_event_boundary_and_finish_is_idempotent 的预期契约
    assert calls == [1]
    # 核对 accumulator.finish(…).normalized_quantities.total…、accumulator.f… 满足 multiline_decodes_once_at_event_boundary_…
    assert accumulator.finish().normalized_quantities.total_tokens == 5
    # 核对 len、calls 满足 multiline_decodes_once_at_event_boundary_and_finish_is_idempotent 的预期契约
    assert len(calls) == 2
    # 调用 accumulator.finish 完成 test_multiline_decodes_once_at_event_boundary_and_finish_is_idempotent 此阶段的边界操作
    accumulator.finish()
    # 核对 len、calls 满足 multiline_decodes_once_at_event_boundary_and_finish_is_idempotent 的预期契约
    assert len(calls) == 2


# 验证 usage_partial_data_memory_is_bounded 场景，使用独立测试输入和断言
@pytest.mark.parametrize("multiline", [False, True])
def test_usage_partial_data_memory_is_bounded(monkeypatch, multiline):

    # 复用真实实现 app.domains.accounting，避免在本模块复制其规则
    from app.domains.accounting import gateway

    # 为 usage_partial_data_memory_is_bounded 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway.settings, "UPSTREAM_SSE_EVENT_MAX_BYTES", 32)
    # 为 usage_partial_data_memory_is_bounded 准备 accumulator 场景数据
    accumulator = StreamUsageAccumulator("openai_chat")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 usage_partial_data_memory_is_bounded 通过
    with pytest.raises(ValueError, match="SSE event exceeds"):
        # 依据 multiline 区分处理路径，保证 test_usage_partial_data_memory_is_bounded 只执行适用分支
        if multiline:
            # 调用 accumulator.feed 完成 test_usage_partial_data_memory_is_bounded 此阶段的边界操作
            accumulator.feed(b"data: {\n")
            # 逐轮处理 range，使 test_usage_partial_data_memory_is_bounded 按声明的范围推进
            for _ in range(100):
                # 调用 accumulator.feed 完成 test_usage_partial_data_memory_is_bounded 此阶段的边界操作
                accumulator.feed(b"data:          x\n")
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 逐轮处理 range，使 test_usage_partial_data_memory_is_bounded 按声明的范围推进
            for _ in range(100):
                # 调用 accumulator.feed 完成 test_usage_partial_data_memory_is_bounded 此阶段的边界操作
                accumulator.feed(b"x")
    # 核对 len、accumulator._buffer 满足 usage_partial_data_memory_is_bounded 的预期契约
    assert len(accumulator._buffer) <= 33
    # 核对 accumulator._pending_data_bytes 满足 usage_partial_data_memory_is_bounded 的预期契约
    assert accumulator._pending_data_bytes <= 32


# 验证 malformed_multiline_event_does_not_poison_following_usage 场景，使用独立测试输入和断言
def test_malformed_multiline_event_does_not_poison_following_usage():
    # 为 malformed_multiline_event_does_not_poison_following_usage 准备 accumulator 场景数据
    accumulator = StreamUsageAccumulator("openai_chat")
    # 调用 accumulator.feed 完成 test_malformed_multiline_event_does_not_poison_following_usage 此阶段的边界操作
    accumulator.feed(b"data: {\ndata: malformed\n\n")
    # 调用 accumulator.feed 完成 test_malformed_multiline_event_does_not_poison_following_usage 此阶段的边界操作
    accumulator.feed(data_line(frames("openai_chat")[-1]))
    # 核对 accumulator.finish(…).normalized_quantities.total…、accumulator.f… 满足 malformed_multiline_event_does_not_poison…
    assert accumulator.finish().normalized_quantities.total_tokens == 5
