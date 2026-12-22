"""SSE 转发游标的分隔符、字节透传、错误观察、预算与背压回归。"""

# 所有场景串行使用合成字节；操作范围计数不作为耗时或吞吐测量。
from collections.abc import AsyncIterator, Iterator

# 装配 aclosing 依赖，使 test_sse_relay_scanning 使用标准接口完成其职责
from contextlib import aclosing

# 装配 SimpleNamespace 依赖，使 test_sse_relay_scanning 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock, Mock 依赖，使 test_sse_relay_scanning 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 装配 pytest 依赖，使 test_sse_relay_scanning 使用标准接口完成其职责
import pytest

# 保留真实转发、错误映射与追踪，只替换配置查询及审计观察的外部边界。
from app.core.log_context import trace_id_context

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import proxy_api

# 复用真实实现 app.domains.supply.error_mapping，避免在本模块复制其规则
from app.domains.supply.error_mapping import MessageRule, ResponseErrorMapper


async def chunks(parts: list[bytes]) -> AsyncIterator[bytes]:
    """按指定边界提供字节，不合并分片或额外访问外部资源。"""
    # 空片也必须经过真实转发入口，保护游标在未增加数据时的状态。
    for part in parts:
        # 向调用方逐项交付 part
        yield part


def partitions(payload: bytes) -> Iterator[list[bytes]]:
    """覆盖所有两段切分点以及逐字节输入，包含空片。"""
    # 两段切分遍历协议与 UTF-8 的每个边界；逐字节场景验证连续推进。
    for cut in range(len(payload) + 1):
        # 向调用方逐项交付 [payload[:cut], b'', payload[cut:]]
        yield [payload[:cut], b"", payload[cut:]]
    # 向调用方逐项交付 [bytes([value]) for value in payload]
    yield [bytes([value]) for value in payload]


@pytest.mark.parametrize("ending", [b"\n", b"\r\n", b"\r"])
@pytest.mark.parametrize("tail", [b"", b"data: invalid-utf8-\xff-tail"])
async def test_normal_events_preserve_bytes_at_every_split(
    monkeypatch: pytest.MonkeyPatch, ending: bytes, tail: bytes
) -> None:
    """三种分隔符、中文、emoji 和无分隔符尾帧保持原始字节与事件边界。"""
    # 正常帧无需映射配置，也不应进入上游错误审计。
    lookup, observe = AsyncMock(), Mock()
    # 为 normal_events_preserve_bytes_at_every_split 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "load_mapper", lookup)
    # 为 normal_events_preserve_bytes_at_every_split 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api.request_audit, "observe_upstream_response", observe)
    # 为 normal_events_preserve_bytes_at_every_split 准备 events 场景数据
    events = [
        b": heartbeat" + ending * 2,
        'data: {"choices":[{"delta":{"content":"中文🙂"}}]}'.encode() + ending * 2,
        b"data: [DONE]" + ending * 2,
    ]
    # 比较逐次产出的事件列表，避免只比较拼接字节而漏掉错误拆帧。
    expected = [*events, *([tail] if tail else [])]
    # 逐轮处理 partitions、Constant.join、expected，使 test_normal_events_preserve_bytes_at_every_split 按声明的范围推进
    for parts in partitions(b"".join(expected)):
        # 核对 expected、event、proxy_api._traced_sse_chunks、chunks、parts 满足 normal_events_preserve_bytes_at_every_split 的预…
        assert [event async for event in proxy_api._traced_sse_chunks(chunks(parts))] == expected
    # 核对 normal_events_preserve_bytes_at_every_split 的调用或失败契约，防止仅返回成功而漏验副作用
    lookup.assert_not_awaited()
    # 核对 normal_events_preserve_bytes_at_every_split 的调用或失败契约，防止仅返回成功而漏验副作用
    observe.assert_not_called()


@pytest.mark.parametrize("ending", [b"\n", b"\r\n"])
async def test_fragmented_errors_keep_mapping_snapshot_and_upstream_evidence(
    monkeypatch: pytest.MonkeyPatch, ending: bytes
) -> None:
    """跨片错误仍先记录带 trace 的原文，再发送映射内容，整流只加载一次规则。"""
    # 使用真实不可变规则，固定追踪号以逐字节比较映射前后的错误事件。
    mapper = ResponseErrorMapper(7, 9, (MessageRule(3, "exact", "busy", "稍后重试"),))
    # 为 fragmented_errors_keep_mapping_snapshot_and_upstream_evidence 准备 (lookup, observe) 场景数据
    lookup, observe = AsyncMock(return_value=mapper), Mock()
    # 为 fragmented_errors_keep_mapping_snapshot_and_upstream_evidence 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "load_mapper", lookup)
    # 为 fragmented_errors_keep_mapping_snapshot_and_upstream_evidence 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api.request_audit, "observe_upstream_response", observe)
    # 为 fragmented_errors_keep_mapping_snapshot_and_upstream_evidence 准备 prefix 场景数据
    prefix = b"event: error" + ending + b"id: e1" + ending
    # 为 fragmented_errors_keep_mapping_snapshot_and_upstream_evidence 准备 raw 场景数据
    raw = prefix + b'data: {"error":{"message":"busy"}}' + ending * 2
    # 为 fragmented_errors_keep_mapping_snapshot_and_upstream_evidence 准备 baseline 场景数据
    baseline = prefix + b'data: {"error":{"message":"busy"},"trace_id":"trace-relay"}' + ending * 2
    # 为 fragmented_errors_keep_mapping_snapshot_and_upstream_evidence 准备 mapped 场景数据
    mapped = baseline.replace(b'"busy"', '"稍后重试"'.encode())
    # 为 fragmented_errors_keep_mapping_snapshot_and_upstream_evidence 准备 normal 场景数据
    normal = b": heartbeat" + ending * 2
    # 每种分片独立开始一条流，验证首次错误后复用规则且正常帧原样透传。
    with trace_id_context("trace-relay"):
        # 逐轮处理 partitions、raw、normal，使 test_fragmented_errors_keep_mapping_snapshot_and_upstream_evidence 按声明的范围推进
        for parts in partitions(normal + raw + raw):
            # 调用 lookup.reset_mock 完成 test_fragmented_errors_keep_mapping_snapshot_and_upstream_evidence 此阶段的边界操作
            lookup.reset_mock()
            # 调用 observe.reset_mock 完成 test_fragmented_errors_keep_mapping_snapshot_and_upstream_evidence 此阶段的边界操作
            observe.reset_mock()
            # 按此处筛选与映射规则准备 actual，限定后续处理的数据范围
            actual = [
                event async for event in proxy_api._traced_sse_chunks(chunks(parts), enterprise_id=7, provider_id=9)
            ]
            # 核对 actual、normal、mapped 满足 fragmented_errors_keep_mapping_snapshot_and_upstream_evidence 的预期契约
            assert actual == [normal, mapped, mapped]
            # 核对 fragmented_errors_keep_mapping_snapshot_and_upstream_evidence 的调用或失败契约，防止仅返回成功而漏验副作用
            lookup.assert_awaited_once_with(7, 9)
            # 核对 observe.call_count 满足 fragmented_errors_keep_mapping_snapshot_and_upstream_evidence 的预期契约
            assert observe.call_count == 2
            # 逐轮处理 observe.call_args_list，使 test_fragmented_errors_keep_mapping_snapshot_and_upstream_evidence 按声明的范围推进
            for call in observe.call_args_list:
                # 核对 call.args、baseline 满足 fragmented_errors_keep_mapping_snapshot_and_upstream_evidence 的预期契约
                assert call.args == (baseline,)
                # 核对 call.kwargs 满足 fragmented_errors_keep_mapping_snapshot_and_upstream_evidence 的预期契约
                assert call.kwargs == {
                    "content_type": "text/event-stream; charset=utf-8",
                    "provider_id": 9,
                    "mapped_rule_ids": [3],
                }


@pytest.mark.parametrize("size", [1, 7, 4096])
@pytest.mark.parametrize("terminated", [False, True])
async def test_event_budget_counts_full_buffer_after_cursor_advances(
    monkeypatch: pytest.MonkeyPatch, size: int, terminated: bool
) -> None:
    """预算始终检查完整事件而非新后缀，恰好上限通过、多一个字节拒绝。"""
    # 先输出正常小事件，再检查后续事件，验证移除前缀后的游标重置。
    monkeypatch.setattr(proxy_api.settings, "UPSTREAM_SSE_EVENT_MAX_BYTES", 32)
    # 为 event_budget_counts_full_buffer_after_cursor_advances 准备 first 场景数据
    first = b"data: ok\n\n"
    # 为 event_budget_counts_full_buffer_after_cursor_advances 准备 suffix 场景数据
    suffix = b"\r\n\r\n" if terminated else b""
    # 逐轮处理 此处限定的输入，使 test_event_budget_counts_full_buffer_after_cursor_advances 按声明的范围推进
    for length in (32, 33):
        # 为 event_budget_counts_full_buffer_after_cursor_advances 准备 body 场景数据
        body = b"data: " + b"x" * (length - 6 - len(suffix)) + suffix
        # 为 event_budget_counts_full_buffer_after_cursor_advances 准备 data 场景数据
        data = first + body
        # 按此处筛选与映射规则准备 parts，限定后续处理的数据范围
        parts = [data[start : start + size] for start in range(0, len(data), size)]
        # 保留 output 的实际执行结果，供 event_budget_counts_full_buffer_after_cursor_advances 核对行为
        output = []
        # 同一保护适用于一次到齐、长分片、逐字节以及缺失尾部分隔符。
        if length == 33:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 event_budget_counts_full_buffer_after_cursor_advances 通过
            with pytest.raises(ValueError, match="SSE event exceeds the upstream response budget"):
                # 逐轮处理 proxy_api._traced_sse_chunks、chunks、parts，使 test_event_budget_counts_full_buffer_after_cursor_ad…
                async for event in proxy_api._traced_sse_chunks(chunks(parts)):
                    # 通过 output.append 维护 test_event_budget_counts_full_buffer_after_cursor_advances 的阶段集合，使后续成员处理基于最新状态
                    output.append(event)
            # 核对 output、first 满足 event_budget_counts_full_buffer_after_cursor_advances 的预期契约
            assert output == [first]
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对 event、first、body、proxy_api._traced_sse_chunks、chunks 满足 event_budget_counts_full_buffer_after_cursor_a…
            assert [event async for event in proxy_api._traced_sse_chunks(chunks(parts))] == [first, body]


async def test_relay_yields_complete_event_before_reading_more_and_closes_source() -> None:
    """消费完整事件后保留背压，客户端关闭时释放来源并丢弃未完成尾部。"""
    # 首个事件跨片，第三片只在客户端继续读取后才允许被消费。
    first = b"data: first\r\n\r\n"
    # 为 relay_yields_complete_event_before_reading_more_and_closes_source 准备 consumed 场景数据
    consumed: list[int] = []
    # 为 relay_yields_complete_event_before_reading_more_and_closes_source 准备 closed 场景数据
    closed = False

    async def source() -> AsyncIterator[bytes]:
        """记录读取及关闭，不依赖睡眠或网络速度判断背压。"""
        # finally 模拟真实上游资源的关闭责任。
        nonlocal closed
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 逐轮处理 enumerate、first，使 source 按声明的范围推进
            for index, part in enumerate((first[:-1], first[-1:] + b"data: partial", b"\n\n")):
                # 通过 consumed.append 维护 source 的阶段集合，使后续成员处理基于最新状态
                consumed.append(index)
                # 向调用方逐项交付 part
                yield part
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 为 source 准备 closed 场景数据
            closed = True

    # 使用实际外层包装，验证嵌套 aclosing 在 yield 处被关闭时仍正确收尾。
    async with aclosing(
        proxy_api._stream_bytes_with_errors(SimpleNamespace(iter_bytes=source), "openai_chat")
    ) as stream:
        # 核对 first、anext、stream 满足 relay_yields_complete_event_before_reading_more_and_closes_source 的预期契约
        assert await anext(stream) == first
        # 核对 consumed 满足 relay_yields_complete_event_before_reading_more_and_closes_source 的预期契约
        assert consumed == [0, 1]
    # 核对 closed、consumed 满足 relay_yields_complete_event_before_reading_more_and_closes_source 的预期契约
    assert closed and consumed == [0, 1]


async def test_fragment_search_range_stays_linear(monkeypatch: pytest.MonkeyPatch) -> None:
    """一个事件跨多片时不再反复搜索整段旧前缀；只计搜索输入范围。"""
    # 64 KiB 合成事件分 16 片，属于有限功能场景，不测量运行耗时。
    prefix, suffix = b'data: {"choices":[{"delta":{"content":"', b'"}}]}\n\n'
    # 为 fragment_search_range_stays_linear 准备 payload 场景数据
    payload = prefix + b"a" * (65536 - len(prefix) - len(suffix)) + suffix
    # 按此处筛选与映射规则准备 parts，限定后续处理的数据范围
    parts = [payload[start : start + 4096] for start in range(0, len(payload), 4096)]
    # 为 fragment_search_range_stays_linear 准备 find_end 场景数据
    find_end = proxy_api.find_sse_event_end
    # 为 fragment_search_range_stays_linear 准备 spans 场景数据
    spans: list[int] = []

    def search(data: bytearray, pos: int, *, lf_only: bool) -> int | None:
        """委托真实边界查找，只记录传入的搜索范围。"""
        # 此值不是字节或正则内部比较次数，也不包含每片一次的 CR 检查。
        spans.append(len(data) - pos)
        # 将 find_end、data、pos、lf_only 交还调用方，作为 search 的处理结果
        return find_end(data, pos, lf_only=lf_only)

    # 搜索范围应为完整数据加少量跨片边界回看，而非逐片增长的前缀和。
    monkeypatch.setattr(proxy_api, "find_sse_event_end", search)
    # 核对 event、payload、proxy_api._traced_sse_chunks、chunks、parts 满足 fragment_search_range_stays_linear 的预期契约
    assert [event async for event in proxy_api._traced_sse_chunks(chunks(parts))] == [payload]
    # 核对 len、spans、parts 满足 fragment_search_range_stays_linear 的预期契约
    assert len(spans) == len(parts) + 1
    # 核对 sum、spans、len、payload、parts 满足 fragment_search_range_stays_linear 的预期契约
    assert sum(spans) <= len(payload) + 3 * (len(parts) - 1)
