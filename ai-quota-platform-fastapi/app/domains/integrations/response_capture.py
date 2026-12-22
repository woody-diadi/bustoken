"""Bounded error snapshots; successful model content is never retained by request records."""

# 错误正文只保留有限前缀，SSE 只选取错误帧，不保存先前已输出的正常内容。
from dataclasses import dataclass, field

# 装配 json 依赖，使 response_capture 使用标准接口完成其职责
import json

# 装配 re 依赖，使 response_capture 使用标准接口完成其职责
import re

# 装配 Any 依赖，使 response_capture 使用标准接口完成其职责
from typing import Any

# 捕获与协议中继共用同一事件上限；各请求在创建时冻结自己的预算。
from app.core.config import settings

# Stored diagnostics are redacted without changing any bytes sent to the client.
from app.core.log_safety import safe_error_body

# 复用共享边界 app.core.request_logging，避免在本模块复制其规则
from app.core.request_logging import safe_code


# 含 CR 的后缀继续使用同一匹配顺序，保留混合及重叠分隔符的原行为。
SSE_EVENT_END = re.compile(rb"\r\n\r\n|\n\n|\r\r")


def find_sse_event_end(buffer: bytearray, start: int, *, lf_only: bool) -> int | None:
    """Return the boundary end from a nonnegative cursor; lf_only requires a CR-free suffix."""
    # 调用方每次追加后仅检查一次 CR；无 CR 时唯一可能的事件分隔符是双 LF。
    if lf_only:
        # 经 buffer.find 取得 position，供 find_sse_event_end 后续步骤使用
        position = buffer.find(b"\n\n", start)
        # 将 position 交还调用方，作为 find_sse_event_end 的处理结果
        return position + 2 if position >= 0 else None
    # 含 CR 时保持原正则和绝对终点，预算仍按完整事件字节数判断。
    boundary = SSE_EVENT_END.search(buffer, start)
    # 将 boundary、boundary.end 交还调用方，作为 find_sse_event_end 的处理结果
    return boundary.end() if boundary is not None else None


def is_error_payload(payload: Any) -> bool:
    """Recognize explicit JSON error envelopes without treating normal message fields as errors."""
    # 即使上游错误没有 message，也仍需补 trace_id 并按错误正文留存。
    if not isinstance(payload, dict):
        # 将 此分支约定的值 交还调用方，作为 is_error_payload 的处理结果
        return False
    # 经 payload.get 取得 response，供 is_error_payload 后续步骤使用
    response = payload.get("response")
    # 将 payload.get、isinstance、response、dict、response.get 交还调用方，作为 is_error_payload 的处理结果
    return (
        payload.get("error") is not None
        or payload.get("type") in ("error", "response.failed")
        or (isinstance(response, dict) and response.get("error") is not None)
    )


def sse_error_payload(event: bytes | bytearray) -> tuple[dict[str, Any] | None, bool]:
    """Recognize only explicit protocol errors, including named non-JSON error events."""
    # 普通事件在拆行和复制 data 前返回；具名错误也包含这两个不带引号的标记。
    # 只有 Unicode 转义能隐藏错误标记的字母；普通 JSON 转义不能，宽编码仍由 NUL 保护。
    if b"\\u" not in event and b"\x00" not in event and b"error" not in event and b"response.failed" not in event:
        # 将 此分支约定的值 交还调用方，作为 sse_error_payload 的处理结果
        return None, False
    # trace 装饰、映射和实际发送记录共用同一分类，不把普通 message 或 delta 当错误。
    lines = event.splitlines()
    # 经 Constant.join 取得 data，供 sse_error_payload 后续步骤使用
    data = b"\n".join(line[5:].removeprefix(b" ") for line in lines if line.startswith(b"data:"))
    # 经 any 取得 named_error，供 sse_error_payload 后续步骤使用
    named_error = any(
        line in (b"event: error", b"event:error", b"event: response.failed", b"event:response.failed") for line in lines
    )
    # 仅跳过确定不含错误标记的普通数据；具名、Unicode 转义及宽字符编码继续原解析。
    if (
        not named_error
        and b"\\u" not in data
        and b"\x00" not in data
        and b'"error"' not in data
        and b'"response.failed"' not in data
    ):
        # 将 此分支约定的值 交还调用方，作为 sse_error_payload 的处理结果
        return None, False
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 恢复 payload 的结构化输入，后续逻辑只处理解析后的数据形状
        payload = json.loads(data)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (ValueError, UnicodeDecodeError, RecursionError):
        # 保存 payload 的阶段状态，供 sse_error_payload 后续判断与输出复用
        payload = None
    # 依据 named_error、isinstance、payload、dict 区分处理路径，保证 sse_error_payload 只执行适用分支
    if named_error and not isinstance(payload, dict):
        # 为 sse_error_payload 固定 payload 的成员与顺序，后续处理以此集合为边界
        payload = {"type": "error", "error": {"message": data.decode("utf-8", errors="replace")}}
    # 根据 isinstance、payload、dict、named_error、is_error_payload 识别可提前完成的路径，避免继续执行后续步骤
    if isinstance(payload, dict) and (named_error or is_error_payload(payload)):
        # 将 payload、named_error 交还调用方，作为 sse_error_payload 的处理结果
        return payload, named_error
    # 将 此分支约定的值 交还调用方，作为 sse_error_payload 的处理结果
    return None, False


@dataclass
class ResponseCapture:
    """An error prefix with explicit scope, completeness and truncation metadata."""

    # 字节先累计再解码；正常响应时 data 始终为空，终态写入 NULL。
    data: bytearray = field(default_factory=bytearray)
    # 保存 total_bytes 的阶段状态，供 response_capture 后续判断与输出复用
    total_bytes: int = 0
    # 保存 content_type 的阶段状态，供 response_capture 后续判断与输出复用
    content_type: str = "application/json"
    # 保存 selection_complete 的阶段状态，供 response_capture 后续判断与输出复用
    selection_complete: bool = True
    # 只截断持久化的错误前缀，不改写实际返回给客户端的响应。
    max_bytes: int = field(default_factory=lambda: settings.REQUEST_AUDIT_RESPONSE_MAX_BYTES)

    def append(self, chunk: bytes | bytearray, *, content_type: str | None = None) -> None:
        """Keep a bounded prefix of eligible error content and count its observed bytes."""
        # 两个边界独立计数，断连时不以未发送的上游尾部填补客户端记录。
        if content_type is not None:
            # 保存 self.content_type 的阶段状态，供 append 后续判断与输出复用
            self.content_type = content_type
        # 推进 self.total_bytes 的累计状态，让后续判定包含本轮处理结果
        self.total_bytes += len(chunk)
        # 经 max 取得 remaining，供 append 后续步骤使用
        remaining = max(0, self.max_bytes - len(self.data))
        # 通过 self.data.extend 维护 append 的阶段集合，使后续成员处理基于最新状态
        self.data.extend(chunk[:remaining])

    def snapshot(self, *, complete: bool) -> dict[str, Any] | None:
        """Return no snapshot when there is no error body to retain."""
        # 没有错误正文既不保存正常数据，也不生成容易误认为正常正文已保存的空快照。
        if not self.total_bytes:
            # 将 此分支约定的值 交还调用方，作为 snapshot 的处理结果
            return None
        # Keep original counters while bounding the redacted evidence independently.
        protected = safe_error_body(self.data.decode("utf-8", errors="replace"), self.content_type).encode("utf-8")
        # 将 self.content_type、self.total_bytes、protected[索引].deco… 交还调用方，作为 snapshot 的处理结果
        return {
            "body": protected[: self.max_bytes].decode("utf-8", errors="replace"),
            "content_type": self.content_type,
            "scope": "error_events" if self.content_type.startswith("text/event-stream") else "error_response",
            "total_bytes": self.total_bytes,
            "truncated": self.total_bytes > len(self.data) or len(protected) > self.max_bytes,
            "complete": complete and self.selection_complete,
        }


@dataclass
class SSEErrorCapture:
    """Select error events from bytes actually accepted by ASGI send, across arbitrary chunks."""

    # 最多暂存一个协议事件用于分类；正常事件随即丢弃，不进入持久事件或磁盘兜底。
    capture: ResponseCapture
    # 经 field 取得 pending，供 response_capture 后续步骤使用
    pending: bytearray = field(default_factory=bytearray)
    # 保存 discarding 的阶段状态，供 response_capture 后续判断与输出复用
    discarding: bool = False
    # 一条长流沿用创建时的事件上限，避免处理中途变更截断规则。
    max_event_bytes: int = field(default_factory=lambda: settings.UPSTREAM_SSE_EVENT_MAX_BYTES)
    # 游标仅属于当前捕获器，不改变已有构造参数、表示或比较行为。
    _scan_from: int = field(default=0, init=False, repr=False, compare=False)
    # Transport completion and successful billing do not make an explicit error frame a business success.
    error_code: str | None = None
    # 保存 error_outcome 的阶段状态，供 response_capture 后续判断与输出复用
    error_outcome: str = "failed"

    def _capture_error(self, event: bytes | bytearray) -> None:
        """Retain the first stable error code and the selected error evidence."""
        # 经 sse_error_payload 取得 (payload, _)，供 _capture_error 后续步骤使用
        payload, _ = sse_error_payload(event)
        # 根据 payload 识别可提前完成的路径，避免继续执行后续步骤
        if payload is None:
            # 在 _capture_error 此路径结束处理，避免落入后续不适用的操作
            return
        # 经 payload.get 取得 detail，供 _capture_error 后续步骤使用
        detail = payload.get("error")
        # 依据 isinstance、dict、detail、payload.get 区分处理路径，保证 _capture_error 只执行适用分支
        if not isinstance(detail, dict) and isinstance(payload.get("response"), dict):
            # 经 payload[索引].get 取得 detail，供 _capture_error 后续步骤使用
            detail = payload["response"].get("error")
        # 保存 detail 的阶段状态，供 _capture_error 后续判断与输出复用
        detail = detail if isinstance(detail, dict) else payload
        # 保存 self.error_code 的阶段状态，供 _capture_error 后续判断与输出复用
        self.error_code = self.error_code or safe_code(detail.get("code") or detail.get("type"), "upstream_sse_error")
        # 依据 detail.get 区分处理路径，保证 _capture_error 只执行适用分支
        if detail.get("type") == "content_policy_error":
            # 保存 self.error_outcome 的阶段状态，供 _capture_error 后续判断与输出复用
            self.error_outcome = "rejected"
        # 通过 self.capture.append 维护 _capture_error 的阶段集合，使后续成员处理基于最新状态
        self.capture.append(event)

    def feed(self, chunk: bytes, *, final: bool = False) -> None:
        """Process bounded slices without accumulating a complete response stream."""
        # 分片处理大块发送，避免为选择错误帧另建一个无界的响应副本。
        for start in range(0, len(chunk), 65536):
            # 通过 self.pending.extend 维护 feed 的阶段集合，使后续成员处理基于最新状态
            self.pending.extend(chunk[start : start + 65536])
            # 每个切片只检查未决后缀一次；消费前缀不会引入 CR，避免多事件时反复全扫。
            lf_only = self.pending.find(b"\r", self._scan_from) < 0
            # 只搜索未确认的尾部和新增字节，保留同一分隔符与完整事件处理时点。
            while (end := find_sse_event_end(self.pending, self._scan_from, lf_only=lf_only)) is not None:
                # 完整事件也先检查上限；同一网络 chunk 内到达的超大事件不能绕过保护。
                if end > self.max_event_bytes:
                    # 保存 self.capture.selection_complete 的阶段状态，供 feed 后续判断与输出复用
                    self.capture.selection_complete = False
                # 依据 self.discarding 区分处理路径，保证 feed 只执行适用分支
                elif not self.discarding:
                    # 同步分类不持有输入引用；整缓冲事件直接借用，部分事件只截取一次。
                    event = self.pending if end == len(self.pending) else self.pending[:end]
                    # Classify once, retaining only a stable reason and bounded error bytes.
                    self._capture_error(event)
                # 移除事件后缓冲起点已改变，后续事件和丢弃恢复都必须从零检查。
                del self.pending[:end]
                # 保存 self._scan_from 的阶段状态，供 feed 后续判断与输出复用
                self._scan_from = 0
                # 保存 self.discarding 的阶段状态，供 feed 后续判断与输出复用
                self.discarding = False
            # 观察器不向业务流抛异常；超预算事件跳过并明确标注选择不完整。
            if len(self.pending) > self.max_event_bytes:
                # 保存 self.discarding 的阶段状态，供 feed 后续判断与输出复用
                self.discarding = True
                # 保存 self.capture.selection_complete 的阶段状态，供 feed 后续判断与输出复用
                self.capture.selection_complete = False
                # 保存 self.pending[:] 的阶段状态，供 feed 后续判断与输出复用
                self.pending[:] = self.pending[-3:]
                # 超限截断后旧游标失效，仍检查保留尾部与后续片段组成的分隔符。
                self._scan_from = 0
            # 依据 self.discarding 区分处理路径，保证 feed 只执行适用分支
            elif self.discarding:
                # 持续丢弃时缓冲也会缩短，不能把旧偏移用于新的三字节尾部。
                self.pending[:] = self.pending[-3:]
                # 保存 self._scan_from 的阶段状态，供 feed 后续判断与输出复用
                self._scan_from = 0
            # 依据 self.pending 区分处理路径，保证 feed 只执行适用分支
            elif self.pending:
                # 最长分隔符 CRLFCRLF 为四字节；只回看三字节，空缓冲不做多余计算。
                self._scan_from = max(0, len(self.pending) - 3)
        # 依据 final 区分处理路径，保证 feed 只执行适用分支
        if final:
            # 已发送但未带分隔符的错误尾帧仍属于实际响应；断连完整性由终态标记。
            # 即使末尾没有空行，仍遵守同一事件上限和丢弃状态。
            if self.pending and not self.discarding:
                # 调用 self._capture_error 完成 feed 此阶段的边界操作
                self._capture_error(self.pending)
            # 清空尾帧时一并归零，保持重复结束和再次 feed 的原有行为。
            self.pending.clear()
            # 保存 self._scan_from 的阶段状态，供 feed 后续判断与输出复用
            self._scan_from = 0
