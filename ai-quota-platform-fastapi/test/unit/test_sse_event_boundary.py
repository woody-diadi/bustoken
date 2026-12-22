"""SSE 纯 LF 边界快路径的兼容性与实际调用量回归，不依赖计时阈值。"""

# 观察真实搜索调用，避免把优化收益误写成不再搜索事件边界。
from collections.abc import AsyncIterator, Buffer

# 装配 product 依赖，使 test_sse_event_boundary 使用标准接口完成其职责
from itertools import product

# 装配 index 依赖，使 test_sse_event_boundary 使用标准接口完成其职责
from operator import index

# 装配 SupportsIndex 依赖，使 test_sse_event_boundary 使用标准接口完成其职责
from typing import SupportsIndex

# 装配 Mock 依赖，使 test_sse_event_boundary 使用标准接口完成其职责
from unittest.mock import Mock

# 参数化和 monkeypatch 仅隔离观察工具，不改生产事件处理结果。
import pytest

# 使用生产中继和捕获器核对实际输入，不替换事件分类逻辑。
from app.domains.accounting import proxy_api

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import response_capture


def test_pure_lf_capture_bypasses_regex(monkeypatch: pytest.MonkeyPatch) -> None:
    """每块一个完整 LF 事件时，捕获器不再调用通用分隔符正则。"""
    # 计入完整事件匹配和消费后的空缓冲检查，仍委托原正则生成结果。
    pattern = Mock(wraps=response_capture.SSE_EVENT_END)
    # 为 pure_lf_capture_bypasses_regex 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(response_capture, "SSE_EVENT_END", pattern)
    # 为 pure_lf_capture_bypasses_regex 准备 capture 场景数据
    capture = response_capture.ResponseCapture(content_type="text/event-stream")
    # 为 pure_lf_capture_bypasses_regex 准备 selector 场景数据
    selector = response_capture.SSEErrorCapture(capture)
    # 普通事件仍逐个分类并丢弃，不能通过不消费输入来满足工作量断言。
    for _ in range(256):
        # 调用 selector.feed 完成 test_pure_lf_capture_bypasses_regex 此阶段的边界操作
        selector.feed(b'data: {"message":"ordinary"}\n\n')
    # 调用 selector.feed 完成 test_pure_lf_capture_bypasses_regex 此阶段的边界操作
    selector.feed(b"", final=True)
    # 核对 capture.snapshot 满足 pure_lf_capture_bypasses_regex 的预期契约
    assert capture.snapshot(complete=True) is None
    # 核对 selector.pending、selector.discarding 满足 pure_lf_capture_bypasses_regex 的预期契约
    assert not selector.pending and not selector.discarding
    # 核对 capture.selection_complete 满足 pure_lf_capture_bypasses_regex 的预期契约
    assert capture.selection_complete
    # 无 CR 后缀改用字节查找，实际字节扫描工作仍然存在。
    assert pattern.search.call_count == 0


def test_boundary_end_matches_original_regex() -> None:
    """穷举短缓冲和非负游标，覆盖三种分隔符的重叠及跨片尾部形状。"""
    # x 代表普通字节；空串、CR/LF 任意组合和超尾游标都保留原终点或 None。
    for size in range(8):
        # 逐轮处理 product、size，使 test_boundary_end_matches_original_regex 按声明的范围推进
        for values in product(b"x\r\n", repeat=size):
            # 为 boundary_end_matches_original_regex 准备 buffer 场景数据
            buffer = bytearray(values)
            # 逐轮处理 range、size，使 test_boundary_end_matches_original_regex 按声明的范围推进
            for start in range(size + 2):
                # 为 boundary_end_matches_original_regex 准备 boundary 场景数据
                boundary = response_capture.SSE_EVENT_END.search(buffer, start)
                # 为 boundary_end_matches_original_regex 准备 expected 场景数据
                expected = boundary.end() if boundary is not None else None
                # 快路径只允许用于已确认无 CR 的后缀，与真实调用方使用同一前置条件。
                actual = response_capture.find_sse_event_end(buffer, start, lf_only=buffer.find(b"\r", start) < 0)
                # 核对 actual、expected 满足 boundary_end_matches_original_regex 的预期契约
                assert actual == expected, (bytes(buffer), start)


class _CRScanBuffer(bytearray):
    """记录每次 CR 检查的输入范围，所有查找与缓冲修改仍使用真实 bytearray。"""

    def __init__(self) -> None:
        """每条流独立记录范围，不跨请求共享状态。"""
        # 不替换切片、前缀删除或 len，避免观察工具掩盖真实事件处理行为。
        super().__init__()
        # 为 __init__ 准备 self.cr_spans 场景数据
        self.cr_spans: list[int] = []

    def find(
        self, sub: Buffer | SupportsIndex, start: SupportsIndex | None = None, end: SupportsIndex | None = None, /
    ) -> int:
        """委托标准字节搜索，仅记录 CR 检查的可搜索范围。"""
        # 生产调用只传非负起点；输入范围不是底层比较次数或 CPU 时间。
        if sub == b"\r":
            # 通过 self.cr_spans.append 维护 find 的阶段集合，使后续成员处理基于最新状态
            self.cr_spans.append((len(self) if end is None else index(end)) - (0 if start is None else index(start)))
        # 将 super(…).find、sub、start、end、super 交还调用方，作为 find 的处理结果
        return super().find(sub, start, end)


# 同片大量小事件与单个大事件多片输入，都不能逐事件或逐片重复全扫旧内容。
@pytest.mark.parametrize("packed", [True, False], ids=["packed-small-events", "fragmented-large-event"])
async def test_lf_stream_cr_checks_stay_linear(monkeypatch: pytest.MonkeyPatch, packed: bool) -> None:
    """中继与捕获器分别按输入分片检查 CR，LF 边界不调用正则。"""
    # 合成正常事件让真实分类器保持透传，无规则查询或正文持久化。
    events = [b"data: {}\n\n"] * 8192 if packed else [b"data: " + b"x" * (65536 - 8) + b"\n\n"]
    # 为 lf_stream_cr_checks_stay_linear 准备 stream 场景数据
    stream = b"".join(events)
    # 为 lf_stream_cr_checks_stay_linear 准备 parts 场景数据
    parts = [stream] if packed else [stream[start : start + 4096] for start in range(0, len(stream), 4096)]
    # 为 lf_stream_cr_checks_stay_linear 准备 (relay_buffer, capture_buffer) 场景数据
    relay_buffer, capture_buffer = _CRScanBuffer(), _CRScanBuffer()
    # 为 lf_stream_cr_checks_stay_linear 准备 pattern 场景数据
    pattern = Mock(wraps=response_capture.SSE_EVENT_END)
    # 替换的只是缓冲计数容器；运行真实中继和独立发送捕获两条路径。
    monkeypatch.setattr(proxy_api, "bytearray", lambda: relay_buffer, raising=False)
    # 为 lf_stream_cr_checks_stay_linear 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(response_capture, "SSE_EVENT_END", pattern)
    # 为 lf_stream_cr_checks_stay_linear 准备 selector 场景数据
    selector = response_capture.SSEErrorCapture(response_capture.ResponseCapture(), pending=capture_buffer)

    async def source() -> AsyncIterator[bytes]:
        """按固定分片送入真实中继，不启动网络连接。"""
        # 两种形状分别保护整片多事件和跨片未完成事件。
        for part in parts:
            # 向调用方逐项交付 part
            yield part

    # 捕获器独立接收相同字节，覆盖其内部 64 KiB 切片处理。
    assert [event async for event in proxy_api._traced_sse_chunks(source())] == events
    # 逐轮处理 parts，使 test_lf_stream_cr_checks_stay_linear 按声明的范围推进
    for part in parts:
        # 调用 selector.feed 完成 test_lf_stream_cr_checks_stay_linear 此阶段的边界操作
        selector.feed(part)
    # 调用 selector.feed 完成 test_lf_stream_cr_checks_stay_linear 此阶段的边界操作
    selector.feed(b"", final=True)
    # 每次追加只检查一次后缀，最多额外回看三个跨片字节。
    capture_parts = sum((len(part) + 65535) // 65536 for part in parts)
    # 逐轮处理 relay_buffer、capture_buffer、capture_parts、len、parts，使 test_lf_stream_cr_checks_stay_linear 按声明的范围推进
    for buffer, pieces in ((relay_buffer, len(parts)), (capture_buffer, capture_parts)):
        # 核对 pieces、len、buffer.cr_spans 满足 lf_stream_cr_checks_stay_linear 的预期契约
        assert len(buffer.cr_spans) == pieces
        # 核对 sum、buffer.cr_spans、len、stream、pieces 满足 lf_stream_cr_checks_stay_linear 的预期契约
        assert sum(buffer.cr_spans) <= len(stream) + 3 * (pieces - 1)
        # 核对 buffer 满足 lf_stream_cr_checks_stay_linear 的预期契约
        assert not buffer
    # 核对 selector.capture.snapshot 满足 lf_stream_cr_checks_stay_linear 的预期契约
    assert selector.capture.snapshot(complete=True) is None
    # 核对 pattern.search.call_count 满足 lf_stream_cr_checks_stay_linear 的预期契约
    assert pattern.search.call_count == 0


async def test_mixed_delimiters_recheck_each_chunk(monkeypatch: pytest.MonkeyPatch) -> None:
    """同片及跨片交替 LF/CRLF/CR 时，不能把纯 LF 结论沿用到下一分片。"""
    # CRLFCRLF、重叠分隔符和无分隔符尾帧沿用基线划分，不规范化输入字节。
    events = [b"data: {}\n\n", b"data: {}\r\n\r\n", b"data: {}\r\r", b"\n\n", b"data: tail"]
    # 为 mixed_delimiters_recheck_each_chunk 准备 stream 场景数据
    stream = b"".join(events)
    # 为 mixed_delimiters_recheck_each_chunk 准备 pattern 场景数据
    pattern = Mock(wraps=response_capture.SSE_EVENT_END)
    # 为 mixed_delimiters_recheck_each_chunk 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(response_capture, "SSE_EVENT_END", pattern)

    async def source(cut: int) -> AsyncIterator[bytes]:
        """依次提供两段原始字节，保留落在分隔符内部的切分。"""
        # 显式绑定切分位置，避免生成器与外围循环共享可变游标。
        yield stream[:cut]
        # 向调用方逐项交付 stream[cut:]
        yield stream[cut:]

    # 遍历全部两段切分点，包括空片，使模式选择与三字节回看共同接受验证。
    for cut in range(len(stream) + 1):
        # 核对 events、event、proxy_api._traced_sse_chunks、source、cut 满足 mixed_delimiters_recheck_each_chunk 的预期契约
        assert [event async for event in proxy_api._traced_sse_chunks(source(cut))] == events
    # 确认含 CR 的实际路径仍进入原正则，而非只对固定 LF 分隔符通过。
    assert pattern.search.call_count > 0
